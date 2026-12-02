"""Genshin Impact: Nicole custom character setup profile.

1. Welds the 6 loose detached eye-area patches on Nicole's outer Face_Eye overlay
   shell (without touching the inner face shell or shape keys) so Genshin's
   ``setup_face_expressions`` detects the closed face overlay and installs
   facial expressions cleanly.
2. Assigns a packed 2-column highlight texture to the first image texture node
   (``Highlight Mask``) of Nicole's Eye Highlight material so it aligns with her
   pupil highlight UVs:
     - Left column (U < 0.5): white
     - Right column, top half (U >= 0.5, V >= 0.5): deeper brown (star)
     - Right column, bottom half (U >= 0.5, V < 0.5): lighter/medium brown (dot)
"""

from __future__ import annotations

from typing import Optional, Set

import bmesh
import bpy
from mathutils.kdtree import KDTree

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


NICOLE_PROFILE_ID = "genshin_nicole"
NICOLE_HIGHLIGHT_IMAGE_NAME = "Nicole_Eye_Highlight_Color"
NICOLE_HIGHLIGHT_OPAQUE_MASK_NAME = "Nicole_Eye_Highlight_Opaque_Mask"
NICOLE_HIGHLIGHT_COLOR_NODE_NAME = "Nicole Eye Highlight Color"

# Nicole's Pupil highlight islands sit in the bottom-right corner of UV0:
#   - Left 2 circles (big + small dots): U in [0.813, 0.850]
#   - Center 4-point star:               U in [0.960, 0.992], V in [0.191, 0.223]
#   - Right circle:                      U in [0.973, 0.996], V in [0.003, 0.026]
# Splitting at U = 0.90625 (x = 232/256) and V = 0.109375 (y = 28/256) gives a
# wide safety margin around every island in sRGB:
_COLOR_LEFT_WHITE = (1.0, 1.0, 1.0, 1.0)
_COLOR_STAR_DARK_PURPLE = (0.34, 0.15, 0.22, 1.0)
_COLOR_RIGHT_BROWN = (0.76, 0.34, 0.26, 1.0)


def _is_nicole_object(obj) -> bool:
    if not obj:
        return False
    arm = getattr(obj, "parent", None)
    if not arm or getattr(arm, "type", None) != "ARMATURE":
        find_arm = getattr(obj, "find_armature", None)
        arm = find_arm() if callable(find_arm) else None
    names = [
        getattr(obj, "name", ""),
        getattr(getattr(obj, "data", None), "name", ""),
        getattr(arm, "name", "") if arm else "",
        str(arm.get("gacha_character", "")) if arm and hasattr(arm, "get") else "",
    ]
    if any("nicole" in str(n).lower() for n in names if n):
        return True
    for slot in getattr(obj, "material_slots", ()) or ():
        mat = slot.material
        if mat:
            orig = str(mat.get("_original_material_name", "")) if hasattr(mat, "get") else ""
            if "nicole" in f"{mat.name} {orig}".lower():
                return True
    return False


def _collect_nicole_meshes(ctx: CharacterSetupContext):
    meshes = [m for m in (getattr(ctx, "meshes", None) or ()) if m and getattr(m, "type", None) == "MESH"]
    nicole_meshes = [m for m in meshes if _is_nicole_object(m)]
    if nicole_meshes:
        return nicole_meshes
    # Fallback: if char_dir matched Nicole and no other character is in the scene,
    # include meshes attached to ctx.armature.
    if ctx.armature is not None:
        return [
            m for m in meshes
            if m.parent == ctx.armature or (hasattr(m, "find_armature") and m.find_armature() == ctx.armature)
        ]
    return meshes


def weld_nicole_face_overlay_loose_faces(obj, dist: float = 1e-4) -> bool:
    """Welds detached loose faces onto Nicole's outer Face_Eye overlay shell.

    Preserves the inner face shell, all other eye components, and all shape keys.
    Idempotent: returns False if no loose patches need welding.
    """
    if not obj or getattr(obj, "type", None) != "MESH" or not obj.data or not obj.data.polygons:
        return False

    from setup_wizard.utils.genshin_face_expressions import _bounds, _components

    mesh = obj.data
    comps = sorted(_components(mesh), key=lambda c: len(c[1]), reverse=True)
    if len(comps) < 2:
        return False

    # Find the pair of overlapping large face shells (outer + inner) with matching bounds.
    large = []
    for verts, polys in comps:
        if len(verts) < 150 or len(polys) < 250:
            continue
        mats = {mesh.polygons[i].material_index for i in polys}
        if len(mats) != 1:
            continue
        b = _bounds([mesh.vertices[i].co for i in verts])
        large.append((verts, polys, b))

    outer = inner = None
    for i, cand_a in enumerate(large):
        for cand_b in large[i + 1:]:
            scale = max(hi - lo for lo, hi in cand_a[2])
            delta = max(
                abs(a - b)
                for pair_a, pair_b in zip(cand_a[2], cand_b[2])
                for a, b in zip(pair_a, pair_b)
            )
            if scale > 0 and delta < scale * 0.005:
                outer, inner = cand_a, cand_b
                break
        if outer is not None:
            break

    if outer is None or inner is None:
        return False

    outer_verts = outer[0]
    inner_verts = inner[0]

    kd_outer = KDTree(len(outer_verts))
    for idx, vi in enumerate(outer_verts):
        kd_outer.insert(mesh.vertices[vi].co, idx)
    kd_outer.balance()

    kd_inner = KDTree(len(inner_verts))
    for idx, vi in enumerate(inner_verts):
        kd_inner.insert(mesh.vertices[vi].co, idx)
    kd_inner.balance()

    target_verts = set(outer_verts)
    loose_count = 0
    for verts, polys in comps:
        if verts is outer_verts or verts is inner_verts:
            continue
        if len(polys) >= len(inner[1]):
            continue
        near_outer = sum(1 for vi in verts if kd_outer.find(mesh.vertices[vi].co)[2] < dist)
        near_inner = sum(1 for vi in verts if kd_inner.find(mesh.vertices[vi].co)[2] < dist)
        if near_outer > 0 and near_inner == 0:
            target_verts.update(verts)
            loose_count += len(polys)

    if loose_count == 0:
        return False

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm_verts = [bm.verts[i] for i in target_verts if i < len(bm.verts)]
        bmesh.ops.remove_doubles(bm, verts=bm_verts, dist=dist)
        bm.to_mesh(mesh)
    finally:
        bm.free()

    mesh.update()
    print(f"[NICOLE] Welded {loose_count} loose overlay polygons onto {obj.name}")
    return True


def get_or_create_nicole_highlight_texture():
    """Creates (or reuses) a packed 256x256 color texture aligned to Nicole's Pupil highlight UVs.

    - Left two circles (U < 0.906): white
    - Center 4-point star (U >= 0.906, V >= 0.109): dark purple-brown
    - Right circle (U >= 0.906, V < 0.109): warm brown
    """
    img = bpy.data.images.get(NICOLE_HIGHLIGHT_IMAGE_NAME)
    width, height = 256, 256
    if img is None or tuple(img.size) != (width, height):
        if img is not None:
            try:
                bpy.data.images.remove(img)
            except Exception:
                pass
        img = bpy.data.images.new(
            name=NICOLE_HIGHLIGHT_IMAGE_NAME,
            width=width,
            height=height,
            alpha=True,
        )

    split_x = 232  # U = 0.90625 (midpoint between 0.850 and 0.960)
    split_y = 28   # V = 0.109375 (midpoint between 0.026 and 0.191)

    # Blender Image.pixels is bottom-to-top (y=0 is V=0.0 bottom, y=height-1 is V=1.0 top).
    bottom_row = list(_COLOR_LEFT_WHITE) * split_x + list(_COLOR_RIGHT_BROWN) * (width - split_x)
    top_row = list(_COLOR_LEFT_WHITE) * split_x + list(_COLOR_STAR_DARK_PURPLE) * (width - split_x)
    pixels = bottom_row * split_y + top_row * (height - split_y)

    try:
        img.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    try:
        img.alpha_mode = "STRAIGHT"
    except Exception:
        pass

    img.pixels.foreach_set(pixels)
    img.update()
    try:
        img.pack()
    except Exception:
        pass
    return img


def _get_or_create_opaque_white_mask():
    img = bpy.data.images.get(NICOLE_HIGHLIGHT_OPAQUE_MASK_NAME)
    if img is None or tuple(img.size) != (2, 2):
        if img is not None:
            try:
                bpy.data.images.remove(img)
            except Exception:
                pass
        img = bpy.data.images.new(name=NICOLE_HIGHLIGHT_OPAQUE_MASK_NAME, width=2, height=2, alpha=True)
    img.pixels.foreach_set([1.0, 1.0, 1.0, 1.0] * 4)
    img.update()
    try:
        img.pack()
    except Exception:
        pass
    return img


def _is_nicole_highlight_material(mat, nicole_mesh_materials: Optional[Set[object]] = None) -> bool:
    if not mat or not getattr(mat, "use_nodes", False) or not getattr(mat, "node_tree", None):
        return False
    orig = str(mat.get("_original_material_name", "")) if hasattr(mat, "get") else ""
    combined = f"{mat.name} {orig}".lower()
    if "outline" in combined:
        return False
    if "highlight" not in combined:
        return False
    if "nicole" in combined:
        return True
    if nicole_mesh_materials and mat in nicole_mesh_materials:
        return True
    return False


def apply_nicole_eye_highlight_texture(mat) -> bool:
    """Wires Nicole's UV-aligned highlight color texture directly into Emission.Color
    while keeping Highlight Mask opaque white so all 4 highlight meshes stay solid."""
    nt = getattr(mat, "node_tree", None)
    if not nt:
        return False

    color_img = get_or_create_nicole_highlight_texture()
    opaque_mask = _get_or_create_opaque_white_mask()

    # Keep the existing Highlight Mask node opaque white so Color Ramp.002 outputs 1.0
    tex_nodes = [n for n in nt.nodes if n.type == "TEX_IMAGE" and n.name != NICOLE_HIGHLIGHT_COLOR_NODE_NAME]
    mask_node = next(
        (
            n for n in tex_nodes
            if any(k in f"{n.name} {getattr(n, 'label', '')}".lower() for k in ("highlight", "eyelight"))
        ),
        None,
    ) or (min(tex_nodes, key=lambda n: n.location.x) if tex_nodes else None)

    if mask_node is not None:
        mask_node.image = opaque_mask

    emission = next((n for n in nt.nodes if n.type == "EMISSION"), None)
    if emission is not None:
        color_node = nt.nodes.get(NICOLE_HIGHLIGHT_COLOR_NODE_NAME)
        if color_node is None:
            color_node = nt.nodes.new("ShaderNodeTexImage")
            color_node.name = NICOLE_HIGHLIGHT_COLOR_NODE_NAME
            color_node.label = "Nicole Eye Highlight Color"
            color_node.location = (emission.location.x - 320.0, emission.location.y + 180.0)
        color_node.image = color_img
        color_node.interpolation = "Closest"

        em_col = emission.inputs.get("Color")
        if em_col is not None:
            if em_col.is_linked and em_col.links[0].from_node == color_node:
                return False
            for link in list(em_col.links):
                nt.links.remove(link)
            nt.links.new(color_node.outputs["Color"], em_col)
    elif mask_node is not None:
        mask_node.image = color_img
        mask_node.interpolation = "Closest"
    else:
        return False

    if hasattr(nt, "update_tag"):
        nt.update_tag()
    print(f"[NICOLE] Wired UV-aligned highlight color texture into {mat.name}")
    return True


def _apply_nicole_setup(ctx: CharacterSetupContext, ensure_expressions: bool = False) -> None:
    nicole_meshes = _collect_nicole_meshes(ctx)

    # 1. Weld loose faces on Nicole's Face / Face_Eye overlay shell
    for mesh_obj in nicole_meshes:
        low = mesh_obj.name.lower()
        if "face" in low and "star" not in low:
            weld_nicole_face_overlay_loose_faces(mesh_obj)

    # 2. Assign 3-stripe texture to Nicole's Eye Highlight material (isolating if shared)
    nicole_mesh_mats: Set[object] = set()
    for mesh_obj in nicole_meshes:
        for slot in getattr(mesh_obj, "material_slots", ()) or ():
            if slot and slot.material:
                nicole_mesh_mats.add(slot.material)

    non_nicole_mats: Set[object] = set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj in nicole_meshes:
            continue
        for slot in getattr(obj, "material_slots", ()) or ():
            if slot and slot.material:
                non_nicole_mats.add(slot.material)

    processed_mats: Set[object] = set()
    for mesh_obj in nicole_meshes:
        for slot in getattr(mesh_obj, "material_slots", ()) or ():
            mat = slot.material
            if not mat or mat in processed_mats:
                continue
            if not _is_nicole_highlight_material(mat, nicole_mesh_materials=nicole_mesh_mats):
                continue
            # Never mutate a Highlight material shared with another character
            if mat in non_nicole_mats and "nicole" not in mat.name.lower():
                isolated = mat.copy()
                isolated.name = f"{mat.name} (Nicole)"
                slot.material = isolated
                mat = isolated
            apply_nicole_eye_highlight_texture(mat)
            processed_mats.add(mat)

    # Also catch any Nicole-named Highlight material not yet processed
    for mat in list(bpy.data.materials):
        if mat in processed_mats:
            continue
        if _is_nicole_highlight_material(mat, nicole_mesh_materials=None):
            apply_nicole_eye_highlight_texture(mat)
            processed_mats.add(mat)

    # 3. During finish_setup, ensure facial expressions are installed if not yet present
    if ensure_expressions and ctx.armature is not None:
        try:
            from setup_wizard.utils.genshin_face_expressions import (
                expression_nodes,
                setup_face_expressions,
            )
            if next(expression_nodes(ctx.armature), None) is None:
                setup_face_expressions(ctx.armature)
        except Exception as exc:
            print(f"[NICOLE] Notice setting up face expressions: {exc}")


def _on_after_materials(ctx: CharacterSetupContext) -> None:
    _apply_nicole_setup(ctx, ensure_expressions=False)


def _on_finish_setup(ctx: CharacterSetupContext) -> None:
    _apply_nicole_setup(ctx, ensure_expressions=True)


NICOLE_PROFILE = register_profile(
    CharacterSetupProfile(
        id=NICOLE_PROFILE_ID,
        display_name="Nicole",
        aliases=("nicole",),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_after_materials=_on_after_materials,
        on_finish_setup=_on_finish_setup,
    )
)
