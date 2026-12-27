"""Scoped character material/node-group resolution and production pipeline wiring.

Pure-Python importable (zero top-level ``bpy`` imports) and strictly free of
global ``bpy.data.materials`` / ``bpy.data.node_groups`` sweeps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.core.context import SetupContext
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.materials.classifier import MaterialClassifier
from setup_wizard.materials.defaults_store import (
    apply_resolved_defaults_to_character,
    resolve_shader_defaults,
)
from setup_wizard.materials.isolation import (
    _collect_character_materials,
    isolate_character_shader_resources,
)
from setup_wizard.materials.json_parser import index_image_files, index_material_jsons
from setup_wizard.materials.texture_binder import (
    TextureResolverEngine,
    bind_textures_to_material,
)

_HELPER_OBJ_PREFIXES = ("wgt", "wgts", "colorwheel", "lightpanel")
_HELPER_OBJ_SUBSTRINGS = (
    "color wheel",
    "color_wheel",
    "colorwheel",
    "light panel",
    "light_panel",
    "lightpanel",
    "lighting panel",
    "lighting_panel",
    "facerig",
    "face_panel",
    "face panel",
    "face plate",
    "face_plate",
    "hue wheel",
    "hue_wheel",
    "fresnel",
)
_HELPER_COLL_SUBSTRINGS = (
    "wgts",
    "widget",
    "lighting panel",
    "lighting_panel",
    "facerig",
    "face rig",
)
_RECORDED_TEMPLATE_MATERIAL_NAMES: List[str] = []
_RECORDED_TEMPLATE_NODE_GROUP_NAMES: List[str] = []


def record_template_materials(names: Iterable[str]) -> None:
    """Record material template names appended from shader ``.blend`` files."""
    seen = set(_RECORDED_TEMPLATE_MATERIAL_NAMES)
    for raw in names or ():
        name = str(raw or "").strip()
        if name and name not in seen:
            _RECORDED_TEMPLATE_MATERIAL_NAMES.append(name)
            seen.add(name)


def iter_template_materials() -> List[Any]:
    """Resolve recorded shader template materials via single-key lookups (no global loop)."""
    if not _RECORDED_TEMPLATE_MATERIAL_NAMES:
        return []
    import bpy

    mats: List[Any] = []
    for name in _RECORDED_TEMPLATE_MATERIAL_NAMES:
        mat = bpy.data.materials.get(name)
        if mat is not None:
            mats.append(mat)
    return mats


def record_template_node_groups(names: Iterable[str]) -> None:
    """Record node-group template names appended from shader/outline ``.blend`` files."""
    seen = set(_RECORDED_TEMPLATE_NODE_GROUP_NAMES)
    for raw in names or ():
        name = str(raw or "").strip()
        if name and name not in seen:
            _RECORDED_TEMPLATE_NODE_GROUP_NAMES.append(name)
            seen.add(name)


def iter_template_node_groups() -> List[Any]:
    """Resolve recorded template node groups via single-key lookups (no global loop)."""
    if not _RECORDED_TEMPLATE_NODE_GROUP_NAMES:
        return []
    import bpy

    groups: List[Any] = []
    for name in _RECORDED_TEMPLATE_NODE_GROUP_NAMES:
        ng = bpy.data.node_groups.get(name)
        if ng is not None:
            groups.append(ng)
    return groups


def _is_helper_obj(obj: Any) -> bool:
    name_low = (getattr(obj, "name", "") or "").lower()
    if name_low.startswith(_HELPER_OBJ_PREFIXES):
        return True
    if any(tok in name_low for tok in _HELPER_OBJ_SUBSTRINGS):
        return True
    parent_bone = (getattr(obj, "parent_bone", "") or "").lower()
    if parent_bone and any(tok in parent_bone for tok in ("lighting", "light panel", "fresnel", "color wheel")):
        return True
    for coll in getattr(obj, "users_collection", ()) or ():
        cname = (getattr(coll, "name", "") or "").lower()
        if any(tok in cname for tok in _HELPER_COLL_SUBSTRINGS):
            return True
    return False


def _find_armature_for_object(obj: Any) -> Any:
    if obj is None:
        return None
    if getattr(obj, "type", None) == "ARMATURE":
        return obj
    parent = getattr(obj, "parent", None)
    if parent is not None and getattr(parent, "type", None) == "ARMATURE":
        return parent
    for mod in getattr(obj, "modifiers", ()) or ():
        if getattr(mod, "type", None) == "ARMATURE" and getattr(mod, "object", None) is not None:
            return mod.object
    return None


def _collect_node_groups_from_materials(materials: Sequence[Any]) -> List[Any]:
    visited = set()
    groups: List[Any] = []

    def _walk(tree: Any) -> None:
        if tree is None:
            return
        tid = id(tree)
        if tid in visited:
            return
        visited.add(tid)
        for node in getattr(tree, "nodes", ()) or ():
            if getattr(node, "type", None) == "GROUP":
                nt = getattr(node, "node_tree", None)
                if nt is not None:
                    if id(nt) not in visited:
                        groups.append(nt)
                    _walk(nt)

    for mat in materials:
        if getattr(mat, "use_nodes", False) and getattr(mat, "node_tree", None):
            _walk(mat.node_tree)
    return groups


@dataclass
class CharacterMaterialScope:
    armature: Any = None
    meshes: List[Any] = field(default_factory=list)
    materials: List[Any] = field(default_factory=list)
    node_groups: List[Any] = field(default_factory=list)


def resolve_active_character_scope(
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
) -> CharacterMaterialScope:
    """Resolve the active character's armature, bound meshes, materials, and node groups."""
    if context is None:
        try:
            import bpy

            context = bpy.context
        except Exception:
            context = None

    scene = getattr(context, "scene", None) if context is not None else None
    scene_objects = list(getattr(scene, "objects", ()) or ())
    if not scene_objects:
        try:
            import bpy

            scene_objects = list(getattr(bpy.data, "objects", ()) or ())
        except Exception:
            scene_objects = []

    target_arm = armature
    if target_arm is None and context is not None:
        target_arm = _find_armature_for_object(getattr(context, "active_object", None))
        if target_arm is None:
            for sel in getattr(context, "selected_objects", ()) or ():
                target_arm = _find_armature_for_object(sel)
                if target_arm is not None:
                    break
        if target_arm is None:
            arm_candidates = [
                o for o in scene_objects if getattr(o, "type", None) == "ARMATURE" and not _is_helper_obj(o)
            ]
            if arm_candidates:
                # Prefer generated Rigify rigs, then the most recently appended armature
                rig_cands = [o for o in arm_candidates if (getattr(o, "name", "") or "").endswith("Rig")]
                target_arm = rig_cands[-1] if rig_cands else arm_candidates[-1]

    if meshes is not None:
        target_meshes = [m for m in meshes if m is not None and getattr(m, "type", None) == "MESH"]
    else:
        non_helper_meshes = [
            o for o in scene_objects if getattr(o, "type", None) == "MESH" and not _is_helper_obj(o)
        ]
        if target_arm is not None:
            bound = [
                m
                for m in non_helper_meshes
                if getattr(m, "parent", None) is target_arm
                or any(
                    getattr(mod, "type", None) == "ARMATURE" and getattr(mod, "object", None) is target_arm
                    for mod in getattr(m, "modifiers", ()) or ()
                )
            ]
            target_meshes = bound if bound else non_helper_meshes
        else:
            target_meshes = non_helper_meshes

    mats = _collect_character_materials(target_meshes)
    groups = _collect_node_groups_from_materials(mats)
    seen_group_ids = {id(g) for g in groups}
    for mesh in target_meshes:
        for mod in getattr(mesh, "modifiers", ()) or ():
            if getattr(mod, "type", None) == "NODES":
                ng = getattr(mod, "node_group", None)
                if ng is not None and id(ng) not in seen_group_ids:
                    groups.append(ng)
                    seen_group_ids.add(id(ng))
    return CharacterMaterialScope(
        armature=target_arm,
        meshes=target_meshes,
        materials=mats,
        node_groups=groups,
    )


def iter_scoped_materials(
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
) -> List[Any]:
    """Return materials attached strictly to the active character's meshes."""
    return resolve_active_character_scope(context, armature=armature, meshes=meshes).materials


def iter_scoped_material_names(
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
) -> List[str]:
    """Return deduplicated material names and stamped original names for the active character."""
    names: List[str] = []
    seen = set()

    def _add(raw: Any) -> None:
        if not raw:
            return
        s = str(raw).strip()
        if s and s not in seen:
            seen.add(s)
            names.append(s)

    for mat in iter_scoped_materials(context, armature=armature, meshes=meshes):
        _add(getattr(mat, "name", ""))
        if hasattr(mat, "get"):
            _add(mat.get("_original_material_name", ""))
            for orig in mat.get("_original_material_names", ()) or ():
                _add(orig)
    return names


def iter_scoped_node_groups(
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
) -> List[Any]:
    """Return shader and geometry node groups reachable strictly from the active character."""
    return resolve_active_character_scope(context, armature=armature, meshes=meshes).node_groups


def _extract_material_values_from_modifier(mod: Any) -> List[Any]:
    """Duck-type extract any Material-like values assigned to a ``NODES`` modifier."""
    found: List[Any] = []
    if getattr(mod, "type", None) != "NODES":
        return found

    def _maybe_add(val: Any) -> None:
        if val is not None and hasattr(val, "name") and hasattr(val, "node_tree"):
            found.append(val)

    props = getattr(mod, "properties", None)
    inputs = getattr(props, "inputs", None) if props is not None else None
    if inputs is not None and hasattr(inputs, "keys"):
        try:
            for k in inputs.keys():
                item = inputs[k] if hasattr(inputs, "__getitem__") else getattr(inputs, k, None)
                _maybe_add(getattr(item, "value", None))
        except Exception:
            pass
    if hasattr(mod, "keys"):
        try:
            for k in mod.keys():
                _maybe_add(mod[k])
        except Exception:
            pass
    return found


def iter_scoped_outline_materials(
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
    include_templates: bool = True,
) -> List[Any]:
    """Return outline materials scoped to the active character (no global ``bpy.data.materials`` sweep)."""
    scope = resolve_active_character_scope(context, armature=armature, meshes=meshes)
    result: List[Any] = []
    seen = set()

    def _add(mat: Any) -> None:
        if mat is not None and id(mat) not in seen:
            seen.add(id(mat))
            result.append(mat)

    for mat in scope.materials:
        name = (getattr(mat, "name", "") or "").lower()
        if "outline" in name:
            _add(mat)

    for mesh in scope.meshes:
        for mod in getattr(mesh, "modifiers", ()) or ():
            for mat in _extract_material_values_from_modifier(mod):
                _add(mat)

    try:
        import bpy
    except Exception:
        bpy = None

    if bpy is not None:
        for mat in scope.materials:
            m_name = getattr(mat, "name", "") or ""
            if not m_name:
                continue
            for suffix in (" Outlines", " Outline", "Outlines", "Outline", " Night Soul Outlines"):
                cand = bpy.data.materials.get(f"{m_name}{suffix}")
                if cand is not None:
                    _add(cand)
            if m_name.startswith("WW - "):
                base_p = m_name[5:]
                cand = bpy.data.materials.get(f"WW - Outlines {base_p}")
                if cand is not None:
                    _add(cand)

    if include_templates:
        for mat in iter_template_materials():
            _add(mat)

    return result


def find_scoped_node_group(
    names: Sequence[str],
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
) -> Any:
    """Find a node group on the active character (supports isolated ``.001`` copies)."""
    groups = iter_scoped_node_groups(context, armature=armature, meshes=meshes)
    for target in names:
        for ng in groups:
            ng_name = getattr(ng, "name", "")
            if ng_name == target or ng_name.startswith(f"{target}."):
                return ng
    try:
        import bpy

        for target in names:
            hit = bpy.data.node_groups.get(target)
            if hit is not None:
                return hit
    except Exception:
        pass
    return None


def apply_extension_material_rules(
    game_id: str,
    shader_id: str,
    scope: CharacterMaterialScope,
    *,
    character_dir: str = "",
    hub: Optional[RegistryHub] = None,
) -> int:
    """Apply registered extension ``MaterialRule`` template swaps strictly to ``scope.meshes``."""
    target_hub = hub or get_registry_hub()
    rules = target_hub.material_rules_for(game_id, shader_id)
    if not rules or not scope.meshes:
        return 0

    import bpy

    classifier = MaterialClassifier(target_hub)
    json_index = index_material_jsons(character_dir) if character_dir else {}
    swapped = 0

    for mesh in scope.meshes:
        mesh_name = getattr(mesh, "name", "")
        for slot in getattr(mesh, "material_slots", ()) or ():
            mat = getattr(slot, "material", None)
            if mat is None:
                continue
            mat_name = getattr(mat, "name", "")
            parsed = json_index.get(mat_name.lower())
            match = classifier.classify(game_id, shader_id, mat_name, mesh_name=mesh_name, parsed_json=parsed)
            if match is None or not match.rule.target_template_material:
                continue
            template = bpy.data.materials.get(match.rule.target_template_material)
            if template is None:
                continue
            slot.material = template.copy()
            slot.material.name = mat_name
            swapped += 1
    return swapped


def apply_extension_texture_resolvers(
    game_id: str,
    shader_id: str,
    scope: CharacterMaterialScope,
    *,
    character_dir: str = "",
    hub: Optional[RegistryHub] = None,
) -> int:
    """Apply registered ``TextureResolverSpec`` entries strictly to ``scope.materials``."""
    if not character_dir or not scope.materials:
        return 0
    target_hub = hub or get_registry_hub()
    specs = target_hub.texture_resolvers_for(game_id, shader_id)
    if not specs:
        return 0

    image_index = index_image_files(character_dir)
    if not image_index:
        return 0
    json_index = index_material_jsons(character_dir)
    engine = TextureResolverEngine(target_hub)
    total_bound = 0

    for mat in scope.materials:
        mat_name = getattr(mat, "name", "")
        parsed = json_index.get(mat_name.lower())
        resolved = engine.resolve_for_material(
            game_id,
            shader_id,
            mat_name,
            image_index,
            parsed_json=parsed,
        )
        if resolved:
            total_bound += bind_textures_to_material(mat, resolved)
    return total_bound


def finalize_character_shader_defaults(
    game_id: str,
    shader_id: str,
    context: Any = None,
    *,
    armature: Any = None,
    meshes: Optional[Sequence[Any]] = None,
    isolate: bool = False,
    copy_unowned: bool = False,
    locked_only: bool = False,
    hub: Optional[RegistryHub] = None,
    user_store: Optional[UserConfigStore] = None,
) -> Dict[str, int]:
    """Optionally isolate mutable node groups and apply 5-layer protected shader defaults."""
    scope = resolve_active_character_scope(context, armature=armature, meshes=meshes)
    isolated_count = 0
    if isolate and scope.armature is not None and scope.meshes:
        isolated = isolate_character_shader_resources(
            scope.armature,
            scope.meshes,
            copy_unowned=copy_unowned,
        )
        isolated_count = len(isolated)
        scope.node_groups = _collect_node_groups_from_materials(scope.materials)

    resolved = resolve_shader_defaults(game_id, shader_id, hub=hub, user_store=user_store)
    if locked_only:
        resolved = {k: v for k, v in resolved.items() if v.locked}
    if not resolved:
        return {"isolated": isolated_count, "defaults_applied": 0}

    ctx = SetupContext(
        game_id=game_id,
        shader_id=shader_id,
        armature=scope.armature,
        meshes=scope.meshes,
        isolated_node_groups=scope.node_groups,
    )
    applied = apply_resolved_defaults_to_character(ctx, resolved)
    return {"isolated": isolated_count, "defaults_applied": applied}
