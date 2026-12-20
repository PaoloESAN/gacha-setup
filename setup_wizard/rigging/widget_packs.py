"""Unified WidgetPack loader and role-based widget overrides.

All humanoid rigs share Genshin Impact's ``RootShape.blend`` (``default_genshin``)
as the default WidgetPack. External extensions may register alternative ``.blend``
or procedural WidgetPacks.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub

ROLE_BONE_PATTERNS: Mapping[str, Tuple[str, ...]] = {
    "root": ("root",),
    "torso": ("torso",),
    "hand_ik": ("hand_ik.L", "hand_ik.R"),
    "foot_ik": ("foot_ik.L", "foot_ik.R"),
    "pole_arm": ("upper_arm_ik_target.L", "upper_arm_ik_target.R"),
    "pole_leg": ("thigh_ik_target.L", "thigh_ik_target.R"),
    "head_controller": ("head-controller", "head"),
    "eyes": ("eyes", "eye.L", "eye.R"),
    "shoulder": ("shoulder.L", "shoulder.R"),
    "breast": ("breast.L", "breast.R"),
    "props": ("prop.L", "prop.R"),
}


def batch_load_blend_objects(
    blend_path: str,
    object_names: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Load objects from ``blend_path`` in a SINGLE ``bpy.data.libraries.load`` call."""
    import bpy

    loaded: Dict[str, Any] = {}
    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        if object_names is None:
            wanted = list(data_from.objects)
        else:
            wanted_set = set(object_names)
            wanted = [name for name in data_from.objects if name in wanted_set]
        data_to.objects = wanted

    for obj in data_to.objects:
        if obj is not None:
            loaded[obj.name] = obj
    return loaded


def apply_widget_pack_to_rig(
    rig: Any,
    pack_id: str = "default_genshin",
    *,
    widget_overrides: Optional[Mapping[str, Mapping[str, Any]]] = None,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Apply a registered WidgetPack and/or per-role overrides onto ``rig``."""
    target_hub = hub or get_registry_hub()
    pack = target_hub.widget_packs.get(pack_id)
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

    updated = 0

    if pack is not None and pack.source_type == "procedural" and callable(pack.generator):
        try:
            pack.generator(rig)
            updated += 1
        except Exception as exc:
            print(f"[WIDGET PACK] Error running procedural pack '{pack_id}': {exc}")
    elif pack is not None and pack.source_type == "blend" and pack.blend_path and pack.role_map:
        needed_names = list(dict.fromkeys(pack.role_map.values()))
        try:
            loaded_objs = batch_load_blend_objects(pack.blend_path, needed_names)
        except Exception as exc:
            print(f"[WIDGET PACK] Error loading blend pack '{pack_id}': {exc}")
            loaded_objs = {}
        for role, shape_name in pack.role_map.items():
            shape_obj = loaded_objs.get(shape_name)
            if shape_obj is None:
                continue
            for bone_name in ROLE_BONE_PATTERNS.get(role, (role,)):
                pb = pose_bones.get(bone_name)
                if pb is not None:
                    pb.custom_shape = shape_obj
                    updated += 1

    # Apply per-role overrides (scale / translation / rotation_euler)
    for role, cfg in (widget_overrides or {}).items():
        bone_names = ROLE_BONE_PATTERNS.get(role, (role,))
        for bone_name in bone_names:
            pb = pose_bones.get(bone_name)
            if pb is None:
                continue
            if "scale" in cfg and hasattr(pb, "custom_shape_scale_xyz"):
                s = cfg["scale"]
                if isinstance(s, (int, float)):
                    pb.custom_shape_scale_xyz = (float(s), float(s), float(s))
                elif isinstance(s, (list, tuple)) and len(s) >= 3:
                    pb.custom_shape_scale_xyz = (float(s[0]), float(s[1]), float(s[2]))
                updated += 1
            if "translation" in cfg and hasattr(pb, "custom_shape_translation"):
                t = cfg["translation"]
                if isinstance(t, (list, tuple)) and len(t) >= 3:
                    pb.custom_shape_translation = (float(t[0]), float(t[1]), float(t[2]))
                    updated += 1
            if "rotation_euler" in cfg and hasattr(pb, "custom_shape_rotation_euler"):
                r = cfg["rotation_euler"]
                if isinstance(r, (list, tuple)) and len(r) >= 3:
                    pb.custom_shape_rotation_euler = (float(r[0]), float(r[1]), float(r[2]))
                    updated += 1

    return updated
