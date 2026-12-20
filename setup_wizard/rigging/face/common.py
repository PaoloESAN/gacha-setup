"""Shared helper utilities extracted from duplicated face-rig modules."""

from __future__ import annotations

from typing import Iterable, Optional, Sequence, Tuple


def pick_primary_key(available_keys: Iterable[str], candidates: Sequence[str]) -> Optional[str]:
    """Return the first matching shape-key name from ``candidates`` (case-insensitive fallback)."""
    key_list = list(available_keys)
    key_set = set(key_list)
    for cand in candidates:
        if cand in key_set:
            return cand
    low_map = {k.lower(): k for k in key_list}
    for cand in candidates:
        hit = low_map.get(cand.lower())
        if hit is not None:
            return hit
    return None


def find_armature_and_head(objects: Iterable[object], head_names: Sequence[str] = ("head", "Bip001 Head")):
    """Locate the primary armature and head bone name from ``objects``."""
    arm = next((o for o in objects if getattr(o, "type", None) == "ARMATURE"), None)
    if arm is None or getattr(arm, "data", None) is None:
        return None, None
    bones = arm.data.bones
    for name in head_names:
        if name in bones:
            return arm, name
    for bone in bones:
        if "head" in bone.name.lower():
            return arm, bone.name
    return arm, None


def get_face_metrics(mesh_obj) -> Tuple[Tuple[float, float, float], float]:
    """Return ``(center_xyz, height)`` bounding metrics for ``mesh_obj``."""
    verts = getattr(getattr(mesh_obj, "data", None), "vertices", ())
    if not verts:
        return (0.0, 0.0, 0.0), 0.2
    xs = [v.co[0] for v in verts]
    ys = [v.co[1] for v in verts]
    zs = [v.co[2] for v in verts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    height = max(max(zs) - min(zs), 1e-4)
    return (cx, cy, cz), float(height)


def purge_previous_bones(armature, prefixes: Sequence[str]) -> int:
    """Remove existing edit/pose bones matching ``prefixes`` in a single EDIT pass."""
    if armature is None or not prefixes:
        return 0
    import bpy

    prev_active = bpy.context.view_layer.objects.active
    removed = 0
    try:
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode="EDIT")
        ebs = armature.data.edit_bones
        to_remove = [eb for eb in list(ebs) if any(eb.name.startswith(p) for p in prefixes)]
        for eb in to_remove:
            ebs.remove(eb)
            removed += 1
    finally:
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
            if prev_active is not None:
                bpy.context.view_layer.objects.active = prev_active
        except Exception:
            pass
    return removed
