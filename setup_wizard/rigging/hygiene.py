"""Rig hygiene helpers: prune invalid drivers and dangling bone constraints.

Runs safely scoped to a single generated Rigify armature without touching any
other objects, materials, or node groups in the scene.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Set

_POSE_BONE_PATH_RE = re.compile(r'pose\.bones\[(?:"([^"]+)"|\'([^\']+)\')\]')


def _extract_pose_bone_refs(data_path: str) -> Iterable[str]:
    if not data_path or "pose.bones[" not in data_path:
        return ()
    refs = []
    for m in _POSE_BONE_PATH_RE.finditer(data_path):
        name = m.group(1) or m.group(2)
        if name:
            refs.append(name)
    return refs


def _is_driver_broken(fc: Any, rig: Any, valid_bones: Set[str]) -> bool:
    try:
        if not fc.is_valid:
            return True
    except Exception:
        return True

    data_path = getattr(fc, "data_path", "") or ""
    for bname in _extract_pose_bone_refs(data_path):
        if bname not in valid_bones:
            return True

    driver = getattr(fc, "driver", None)
    if driver is None:
        return False

    for var in getattr(driver, "variables", ()) or ():
        for tgt in getattr(var, "targets", ()) or ():
            tgt_id = getattr(tgt, "id", None)
            if tgt_id != rig:
                continue
            bt = getattr(tgt, "bone_target", "") or ""
            if bt and bt not in valid_bones:
                return True
            t_path = getattr(tgt, "data_path", "") or ""
            for bname in _extract_pose_bone_refs(t_path):
                if bname not in valid_bones:
                    return True
    return False


def prune_invalid_rig_drivers(rig: Any) -> int:
    """Remove invalid or dangling pose-bone drivers on ``rig`` and ``rig.data``."""
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0
    valid_bones: Set[str] = set(pose_bones.keys())
    removed = 0

    for owner in (rig, getattr(rig, "data", None)):
        anim_data = getattr(owner, "animation_data", None)
        if anim_data is None:
            continue
        drivers = getattr(anim_data, "drivers", None)
        if drivers is None:
            continue
        for fc in list(drivers):
            if _is_driver_broken(fc, rig, valid_bones):
                try:
                    drivers.remove(fc)
                    removed += 1
                except Exception:
                    pass
    return removed


def prune_dangling_bone_constraints(rig: Any) -> int:
    """Remove constraints (or Armature targets) on ``rig`` pointing to deleted bones."""
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0
    valid_bones: Set[str] = set(pose_bones.keys())
    removed = 0

    for pb in pose_bones:
        constraints = getattr(pb, "constraints", None)
        if constraints is None:
            continue
        for con in list(constraints):
            if getattr(con, "type", None) == "ARMATURE":
                targets = getattr(con, "targets", None)
                if targets is None:
                    continue
                for tgt in list(targets):
                    if getattr(tgt, "target", None) == rig:
                        sub = getattr(tgt, "subtarget", "") or ""
                        if sub and sub not in valid_bones:
                            try:
                                targets.remove(tgt)
                                removed += 1
                            except Exception:
                                pass
            else:
                if getattr(con, "target", None) == rig:
                    sub = getattr(con, "subtarget", "") or ""
                    if sub and sub not in valid_bones:
                        try:
                            constraints.remove(con)
                            removed += 1
                        except Exception:
                            pass
    return removed


def run_rig_hygiene(rig: Any) -> Dict[str, int]:
    """Prune dangling bone constraints first, then invalid/dangling drivers on ``rig``."""
    constraints_pruned = prune_dangling_bone_constraints(rig)
    drivers_pruned = prune_invalid_rig_drivers(rig)
    return {
        "constraints_pruned": constraints_pruned,
        "drivers_pruned": drivers_pruned,
    }
