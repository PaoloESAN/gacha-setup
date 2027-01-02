"""Character-scoped in-place optimizer and performance mode toggles for Silver Palace shaders.

Optimizes both newly set up characters and already-saved .blend files (e.g. legacy SP setups):
  - Fast Shader Mode: removes BSDF_DIFFUSE + ShaderToRGB from SP Light Probe (~6x faster EEVEE compile).
  - Lazy Rain / Wetness: swaps SP Wet Surface between a 3-node dry pass-through and full procedural rain.
  - Legacy Shader Cleanup: replaces BSDF_GLOSSY + ShaderToRGB in SP Fabric / SP Metal / SP Skin Highlight
    with fast analytic specular, strips unused SP * Debug internals, and removes duplicate SP Light Probe
    inside SP Neck Blend.
"""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
import bpy

from . import lighting, rain, skin, surfaces
from .session import _active


_DEBUG_GROUPS = frozenset({
    "SP Surface Debug",
    "SP Skin Debug",
    "SP Face Debug",
    "SP Hair Debug",
    "SP Eye Debug",
})


def _iter_armature_meshes(arm):
    if not arm:
        return []
    seen = set()
    meshes = []
    for obj in getattr(arm, "children_recursive", ()) or ():
        if obj.type == "MESH" and obj not in seen:
            seen.add(obj)
            meshes.append(obj)
    # Also check objects sharing the same collection or using an ARMATURE modifier pointing to arm.
    for col in getattr(arm, "users_collection", ()) or ():
        for obj in col.all_objects:
            if obj.type != "MESH" or obj in seen:
                continue
            if obj.parent == arm or any(
                m.type == "ARMATURE" and m.object == arm for m in obj.modifiers
            ):
                seen.add(obj)
                meshes.append(obj)
    return meshes


def _collect_materials(arm, materials=None):
    if materials is not None:
        return [m for m in materials if m and m.use_nodes and m.node_tree]
    seen = set()
    result = []
    for obj in _iter_armature_meshes(arm):
        for slot in obj.material_slots:
            mat = slot.material
            if mat and mat.use_nodes and mat.node_tree and mat not in seen:
                seen.add(mat)
                result.append(mat)
    return result


def collect_character_trees(arm, materials=None):
    """Return (materials, groups_by_sp_name, all_trees) reachable strictly from `arm`."""
    mats = _collect_materials(arm, materials=materials)
    visited = set()
    groups = {}
    all_trees = []

    def _walk(nt):
        if nt is None or nt in visited:
            return
        visited.add(nt)
        all_trees.append(nt)
        sp_name = nt.get("_sp_group")
        if sp_name:
            groups[sp_name] = nt
        for node in nt.nodes:
            if node.type == "GROUP" and node.node_tree is not None:
                _walk(node.node_tree)

    for mat in mats:
        _walk(mat.node_tree)
    return mats, groups, all_trees


@contextmanager
def _scoped_building(control, groups):
    token = _active.set(SimpleNamespace(control=control, groups=dict(groups)))
    try:
        yield _active.get()
    finally:
        _active.reset(token)


def _copy_default(sock):
    val = getattr(sock, "default_value", None)
    if val is None:
        return None
    try:
        return tuple(val)
    except TypeError:
        return val


def _restore_default(sock, val):
    if val is None or not hasattr(sock, "default_value"):
        return
    try:
        sock.default_value = val
    except Exception:
        pass


def _swap_group_tree(all_trees, old_ng, new_ng):
    """Replace all references to `old_ng` with `new_ng` across `all_trees`, preserving links & defaults."""
    if old_ng is None or new_ng is None or old_ng == new_ng:
        return 0
    swapped = 0
    for tree in list(all_trees):
        if tree == old_ng or tree == new_ng:
            continue
        try:
            nodes = tree.nodes
        except ReferenceError:
            continue
        for node in nodes:
            if node.type != "GROUP" or node.node_tree != old_ng:
                continue
            in_links = []
            defaults = {}
            for inp in node.inputs:
                if inp.is_linked:
                    for lk in list(inp.links):
                        in_links.append((lk.from_socket, inp.name))
                else:
                    defaults[inp.name] = _copy_default(inp)
            out_links = []
            for out in node.outputs:
                for lk in list(out.links):
                    out_links.append((out.name, lk.to_socket))

            node.node_tree = new_ng

            for name, val in defaults.items():
                dst = node.inputs.get(name)
                if dst is not None and not dst.is_linked:
                    _restore_default(dst, val)
            for src_sock, dst_name in in_links:
                dst = node.inputs.get(dst_name)
                if dst is not None:
                    tree.links.new(src_sock, dst)
            for src_name, dst_sock in out_links:
                src = node.outputs.get(src_name)
                if src is not None:
                    tree.links.new(src, dst_sock)
            swapped += 1

    old_name = old_ng.name
    if old_ng in all_trees:
        all_trees.remove(old_ng)
    if new_ng not in all_trees:
        all_trees.append(new_ng)
    if old_ng.users == 0:
        bpy.data.node_groups.remove(old_ng)
        new_ng.name = old_name
    new_ng.update_tag()
    return swapped


def _has_shader_to_rgb(ng):
    return bool(ng and any(n.type == "SHADERTORGB" for n in ng.nodes))


def is_fast_probe(arm, materials=None):
    """Return True if the character's SP Light Probe skips BSDF_DIFFUSE + ShaderToRGB."""
    _, groups, _ = collect_character_trees(arm, materials=materials)
    probe = groups.get("SP Light Probe")
    if probe is None:
        return True
    return not _has_shader_to_rgb(probe)


def set_fast_probe(arm, fast: bool = True, materials=None):
    """Ensure this character's SP Light Probe uses the pure LightDir graph (zero ShaderToRGB)."""
    ctrl = arm.get("_sp_control") if arm else None
    if not ctrl:
        return False
    _, groups, all_trees = collect_character_trees(arm, materials=materials)
    old_ng = groups.get("SP Light Probe")
    if old_ng is None or not _has_shader_to_rgb(old_ng):
        return False
    with _scoped_building(ctrl, groups):
        new_ng = lighting.build_light_probe()
    _swap_group_tree(all_trees, old_ng, new_ng)
    return True


def is_rain_enabled(arm, materials=None):
    """Return True if the character's SP Wet Surface contains the full procedural rain graph."""
    _, groups, _ = collect_character_trees(arm, materials=materials)
    wet = groups.get("SP Wet Surface")
    if wet is None:
        return False
    return any(n.type in ("TEX_NOISE", "TEX_VORONOI") for n in wet.nodes)


def set_rain_enabled(arm, enabled: bool, materials=None):
    """Toggle SP Wet Surface between 3-node dry pass-through and full procedural rain."""
    ctrl = arm.get("_sp_control") if arm else None
    if not ctrl:
        return False
    _, groups, all_trees = collect_character_trees(arm, materials=materials)
    old_ng = groups.get("SP Wet Surface")
    if old_ng is None:
        return False
    currently_on = any(n.type in ("TEX_NOISE", "TEX_VORONOI") for n in old_ng.nodes)
    if currently_on == bool(enabled):
        return False
    with _scoped_building(ctrl, groups):
        new_ng = rain.build_rain(enabled=bool(enabled))
    _swap_group_tree(all_trees, old_ng, new_ng)
    return True


def _strip_debug_group_inplace(ng):
    """Replace a debug node group's heavy internal graph with a 2-node constant On=0 pass-through."""
    if len(ng.nodes) <= 4:
        return False
    if ng.animation_data:
        ng.animation_data_clear()
    ng.nodes.clear()
    ng.nodes.new("NodeGroupInput").location = (-400, 0)
    gout = ng.nodes.new("NodeGroupOutput")
    gout.location = (200, 0)
    on_sock = gout.inputs.get("On")
    if on_sock is not None:
        val = ng.nodes.new("ShaderNodeValue")
        val.outputs[0].default_value = 0.0
        ng.links.new(val.outputs[0], on_sock)
    view_sock = gout.inputs.get("View")
    if view_sock is not None and hasattr(view_sock, "default_value"):
        try:
            view_sock.default_value = (0.0, 0.0, 0.0, 1.0)
        except Exception:
            pass
    ng["_sp_debug_stripped"] = True
    ng.update_tag()
    return True


def _strip_neck_blend_probe_inplace(ng):
    """Replace duplicate SP Light Probe inside SP Neck Blend with a direct SP_LightDir reader."""
    probe_nodes = [
        n for n in ng.nodes
        if n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == "SP Light Probe"
    ]
    if not probe_nodes:
        return False
    for pnode in probe_nodes:
        out_sock = pnode.outputs.get("Light Dir")
        targets = [lk.to_socket for lk in out_sock.links] if out_sock else []
        at = ng.nodes.new("ShaderNodeAttribute")
        at.attribute_type = "GEOMETRY"
        at.attribute_name = "SP_LightDir"
        at.location = (pnode.location.x - 400, pnode.location.y)

        vlen = ng.nodes.new("ShaderNodeVectorMath")
        vlen.operation = "LENGTH"
        ng.links.new(at.outputs["Vector"], vlen.inputs[0])

        gt = ng.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        ng.links.new(vlen.outputs["Value"], gt.inputs[0])
        gt.inputs[1].default_value = 0.001

        mix = ng.nodes.new("ShaderNodeMix")
        mix.data_type = "VECTOR"
        ng.links.new(gt.outputs[0], mix.inputs["Factor"])
        mix.inputs["A"].default_value = (0.35, -0.8, 0.48)
        ng.links.new(at.outputs["Vector"], mix.inputs["B"])

        norm = ng.nodes.new("ShaderNodeVectorMath")
        norm.operation = "NORMALIZE"
        ng.links.new(mix.outputs["Result"], norm.inputs[0])

        for dst in targets:
            ng.links.new(norm.outputs["Vector"], dst)
        ng.nodes.remove(pnode)
    ng.update_tag()
    return True


def needs_legacy_optimization(arm, materials=None):
    """Return True if this character still has unoptimized legacy SP shader nodes."""
    _, groups, _ = collect_character_trees(arm, materials=materials)
    if not groups:
        return False
    for name in ("SP Fabric", "SP Metal", "SP Skin Highlight"):
        if _has_shader_to_rgb(groups.get(name)):
            return True
    neck = groups.get("SP Neck Blend")
    if neck and any(
        n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == "SP Light Probe"
        for n in neck.nodes
    ):
        return True
    for name in _DEBUG_GROUPS:
        ng = groups.get(name)
        if ng and len(ng.nodes) > 4:
            return True
    return False


def optimize_character_shaders(arm, *, fast_probe=True, disable_dry_rain=True, materials=None):
    """Optimize an SP character's shaders in-place (safe for both new and legacy .blend files)."""
    ctrl = arm.get("_sp_control") if arm else None
    if not ctrl:
        return {"groups_optimized": [], "shader_to_rgb_before": 0, "shader_to_rgb_after": 0}

    _, groups, all_trees = collect_character_trees(arm, materials=materials)
    s2rgb_before = sum(1 for t in all_trees for n in t.nodes if n.type == "SHADERTORGB")
    optimized = []

    # 1. Strip heavy SP * Debug internals -> 2-node constant On=0 pass-through.
    for name in _DEBUG_GROUPS:
        ng = groups.get(name)
        if ng and _strip_debug_group_inplace(ng):
            optimized.append(name)

    # 2. Remove duplicate SP Light Probe inside SP Neck Blend.
    neck = groups.get("SP Neck Blend")
    if neck and _strip_neck_blend_probe_inplace(neck):
        optimized.append("SP Neck Blend")

    # 3. Replace BSDF_GLOSSY + ShaderToRGB in SP Fabric, SP Metal, SP Skin Highlight with analytic specular.
    for name, builder in (
        ("SP Fabric", surfaces.build_fabric),
        ("SP Metal", surfaces.build_metal),
        ("SP Skin Highlight", skin.build_skin_highlight),
    ):
        old_ng = groups.get(name)
        if old_ng and _has_shader_to_rgb(old_ng):
            with _scoped_building(ctrl, groups):
                new_ng = builder()
            _swap_group_tree(all_trees, old_ng, new_ng)
            groups[name] = new_ng
            # Wire Light Dir / Key Color from SP Master Shader / SP Body Skin if present.
            if name == "SP Fabric":
                _connect_fabric_light(groups.get("SP Master Shader"), new_ng)
            elif name == "SP Skin Highlight":
                _connect_skin_highlight_light(groups.get("SP Body Skin"), new_ng)
            optimized.append(name)

    # 4. Fast Shader Mode on SP Light Probe.
    if fast_probe and set_fast_probe(arm, True, materials=materials):
        optimized.append("SP Light Probe")

    # 5. Disable procedural SP Wet Surface when currently dry.
    is_dry = float(ctrl.get("SP_Rain", 0.0)) <= 0.0 and float(ctrl.get("SP_Residual_Wetness", 0.0)) <= 0.0
    if disable_dry_rain and is_dry and set_rain_enabled(arm, False, materials=materials):
        optimized.append("SP Wet Surface")

    _, _, all_trees_after = collect_character_trees(arm, materials=materials)
    s2rgb_after = sum(1 for t in all_trees_after for n in t.nodes if n.type == "SHADERTORGB")
    ctrl.update_tag()
    return {
        "groups_optimized": optimized,
        "shader_to_rgb_before": s2rgb_before,
        "shader_to_rgb_after": s2rgb_after,
    }


def _connect_fabric_light(master_ng, fabric_ng):
    if not master_ng or not fabric_ng:
        return
    light_setup = next(
        (n for n in master_ng.nodes if n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == "SP Light Setup"),
        None,
    )
    if not light_setup:
        return
    for node in master_ng.nodes:
        if node.type == "GROUP" and node.node_tree == fabric_ng:
            for sock_name in ("Light Dir", "Key Color"):
                dst = node.inputs.get(sock_name)
                src = light_setup.outputs.get(sock_name)
                if dst and src and not dst.is_linked:
                    master_ng.links.new(src, dst)


def _connect_skin_highlight_light(skin_ng, hl_ng):
    if not skin_ng or not hl_ng:
        return
    light_setup = next(
        (n for n in skin_ng.nodes if n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == "SP Light Setup"),
        None,
    )
    if not light_setup:
        return
    for node in skin_ng.nodes:
        if node.type == "GROUP" and node.node_tree == hl_ng:
            for sock_name in ("Light Dir", "Key Color"):
                dst = node.inputs.get(sock_name)
                src = light_setup.outputs.get(sock_name)
                if dst and src and not dst.is_linked:
                    skin_ng.links.new(src, dst)
