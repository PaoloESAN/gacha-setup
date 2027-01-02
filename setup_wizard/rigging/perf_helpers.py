"""High-leverage rigging performance helpers.

Replaces known hot bottlenecks from the legacy rig scripts:
- 30x view_layer.update() finger-curl probe -> analytical cross/dot sign (0 updates)
- O(V*G) try/except vg.weight(v.index) loops -> single-pass v.groups iteration
- 6-7 sequential bpy.ops.wm.append calls -> single bpy.data.libraries.load batch
- Per-shapekey append_slider + join + 4x mode_set loop -> single EDIT-mode bone batch
"""

from __future__ import annotations

from typing import Any, List, Sequence, Tuple


def _vec_sub(a, b) -> Tuple[float, float, float]:
    return (float(a[0]) - float(b[0]), float(a[1]) - float(b[1]), float(a[2]) - float(b[2]))


def _vec_cross(a, b) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vec_dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def compute_finger_curl_sign_analytical(
    master_head,
    master_tail,
    master_x_axis,
    child_head,
    child_tail,
    palm_normal,
) -> float:
    """Return ``+1.0`` or ``-1.0`` curl rotation polarity with ZERO depsgraph updates.

    Uses the instantaneous velocity direction ``cross(master_x_axis, r)`` for a
    positive local-X rotation and compares it with ``palm_normal``.
    """
    r = _vec_sub(child_tail, master_head)
    x_axis = (float(master_x_axis[0]), float(master_x_axis[1]), float(master_x_axis[2]))
    tangent = _vec_cross(x_axis, r)
    pnorm = (float(palm_normal[0]), float(palm_normal[1]), float(palm_normal[2]))
    return 1.0 if _vec_dot(tangent, pnorm) >= 0.0 else -1.0


def merge_vertex_groups_fast(
    mesh_obj: Any,
    src_name: str,
    dst_name: str,
    *,
    remove_src: bool = True,
) -> int:
    """Merge vertex group ``src_name`` into ``dst_name`` in a single O(V) pass over ``v.groups``."""
    vgroups = getattr(mesh_obj, "vertex_groups", None)
    mesh_data = getattr(mesh_obj, "data", None)
    if vgroups is None or mesh_data is None:
        return 0

    src_vg = vgroups.get(src_name)
    if src_vg is None:
        return 0
    dst_vg = vgroups.get(dst_name)
    if dst_vg is None:
        dst_vg = vgroups.new(name=dst_name)

    src_idx = src_vg.index
    dst_idx = dst_vg.index
    merged = 0

    for vert in mesh_data.vertices:
        src_w = 0.0
        dst_w = 0.0
        has_src = False
        for g in vert.groups:
            if g.group == src_idx:
                src_w = g.weight
                has_src = True
            elif g.group == dst_idx:
                dst_w = g.weight
        if has_src and src_w > 0.0:
            dst_vg.add([vert.index], min(1.0, dst_w + src_w), "REPLACE")
            merged += 1

    if remove_src:
        vgroups.remove(src_vg)
    return merged


def batch_load_rootshape_collections(
    blend_path: str,
    collection_names: Sequence[str],
    *,
    link_to_scene: bool = False,
    object_names: Sequence[str] = (),
) -> List[Any]:
    """Load multiple collections (and optional standalone objects) from a ``.blend`` in ONE ``libraries.load`` pass."""
    import bpy

    wanted_colls = set(collection_names or ())
    wanted_objs = set(object_names or ())
    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        if wanted_colls:
            data_to.collections = [name for name in data_from.collections if name in wanted_colls]
        if wanted_objs:
            data_to.objects = [name for name in data_from.objects if name in wanted_objs]

    loaded = [c for c in (getattr(data_to, "collections", None) or ()) if c is not None]
    if link_to_scene:
        scene = getattr(bpy.context, "scene", None)
        root_coll = getattr(scene, "collection", None) if scene else None
        if root_coll is not None:
            for coll in loaded:
                try:
                    if coll.name not in root_coll.children:
                        root_coll.children.link(coll)
                except Exception:
                    pass
    return loaded


def build_shapekey_slider_bones_batch(
    armature: Any,
    slider_specs: Sequence[Tuple[str, Tuple[float, float, float], float]],
    parent_bone_name: str = "",
) -> List[str]:
    """Create all shape-key slider bones in ONE EDIT-mode pass (0 appends, 0 joins)."""
    import bpy

    if armature is None or not slider_specs:
        return []

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = getattr(prev_active, "mode", "OBJECT") if prev_active else "OBJECT"
    created: List[str] = []

    try:
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode="EDIT")
        ebs = armature.data.edit_bones
        parent_eb = ebs.get(parent_bone_name) if parent_bone_name else None

        for bone_name, head_xyz, length in slider_specs:
            eb = ebs.get(bone_name) or ebs.new(bone_name)
            hx, hy, hz = float(head_xyz[0]), float(head_xyz[1]), float(head_xyz[2])
            eb.head = (hx, hy, hz)
            eb.tail = (hx, hy, hz + float(length))
            eb.use_deform = False
            if parent_eb is not None:
                eb.parent = parent_eb
            created.append(eb.name)
    finally:
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
            if prev_active is not None:
                bpy.context.view_layer.objects.active = prev_active
                if prev_mode != "OBJECT":
                    bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            pass

    return created
