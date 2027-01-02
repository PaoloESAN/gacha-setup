"""Unified RigConfig resolution and uniform application across all humanoid rigs."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional, Sequence

from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import RigConfig
from setup_wizard.core.user_store import UserConfigStore


def resolve_active_rig_config(
    context: Any = None,
    *,
    user_store: Optional[UserConfigStore] = None,
) -> RigConfig:
    """Resolve the active ``RigConfig`` from worker snapshot or user store + scene props."""
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is not None:
        raw_json = scene.get("gacha_active_rig_config_json") if hasattr(scene, "get") else None
        if raw_json:
            try:
                return RigConfig.from_dict(json.loads(str(raw_json)))
            except Exception:
                pass

    store = user_store or UserConfigStore()
    cfg = store.load_rig_config()

    if scene is not None:
        props = getattr(scene, "character_rigger_props", None)
        if props is not None:
            from setup_wizard.services.isolation.job_payload import (
                merge_scene_rigger_props_into_rig_config,
            )

            overrides: Dict[str, Any] = {}
            for key in (
                "use_arm_ik_poles",
                "use_leg_ik_poles",
                "allow_arm_ik_stretch",
                "allow_leg_ik_stretch",
                "add_children_of_constraints",
                "use_head_tracker",
                "set_up_lighting_panel",
                "enable_hair_clothes_physics",
                "hair_physics_influence",
                "clothes_physics_influence",
            ):
                if hasattr(props, key):
                    overrides[key] = getattr(props, key)
            cfg = merge_scene_rigger_props_into_rig_config(cfg, overrides)

    return cfg


def apply_collection_visibility(rig: Any, visible_collections: Sequence[str]) -> int:
    """Set Blender 4.0+ bone collection visibility uniformly from ``visible_collections``."""
    arm_data = getattr(rig, "data", None)
    collections = getattr(arm_data, "collections", None)
    if collections is None:
        return 0

    wanted = {str(name) for name in visible_collections}
    if "Torso" in wanted:
        wanted.add("Torso (IK)")
    if "Lighting" in wanted:
        wanted.add("Light Panel")
    if "Face" in wanted:
        wanted.add("Face (Primary)")
    if "Face (Detail)" in wanted:
        wanted.add("Face (Secondary)")
        wanted.add("Facerig Detail")

    updated = 0
    for coll in collections:
        should_show = coll.name in wanted
        if coll.is_visible != should_show:
            coll.is_visible = should_show
            updated += 1
    return updated


def _set_pb_prop_if_exists(pb: Any, key: str, value: Any) -> bool:
    if pb is None or key not in pb:
        return False
    pb[key] = value
    return True


def apply_rig_config_to_armature(
    rig: Any,
    config: RigConfig,
    *,
    game_id: str = "",
    hub: Optional[RegistryHub] = None,
) -> Dict[str, int]:
    """Apply a single ``RigConfig`` uniformly to any generated Rigify humanoid armature."""
    counts = {"limb_props": 0, "collections": 0, "widgets": 0}
    if rig is None or getattr(rig, "type", None) != "ARMATURE":
        return counts

    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return counts

    # Arms (IK/FK, pole vector, stretch, parent switches)
    for side in ("L", "R"):
        arm_pb = pose_bones.get(f"upper_arm_parent.{side}")
        if arm_pb is not None:
            if _set_pb_prop_if_exists(arm_pb, "pole_vector", bool(config.use_arm_ik_poles)):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(arm_pb, "IK_FK", float(config.arm_ik_fk_default)):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(arm_pb, "IK_Stretch", 1.0 if config.allow_arm_ik_stretch else 0.0):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(arm_pb, "IK_parent", int(config.arm_ik_parent)):
                counts["limb_props"] += 1
            eff_arm_pole = int(config.arm_pole_parent) if int(config.arm_pole_parent) >= 0 else (int(config.pole_parent) if int(config.pole_parent) > 0 else -1)
            if eff_arm_pole >= 0:
                if _set_pb_prop_if_exists(arm_pb, "pole_parent", eff_arm_pole):
                    counts["limb_props"] += 1

        leg_pb = pose_bones.get(f"thigh_parent.{side}")
        if leg_pb is not None:
            if _set_pb_prop_if_exists(leg_pb, "pole_vector", bool(config.use_leg_ik_poles)):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(leg_pb, "IK_FK", float(config.leg_ik_fk_default)):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(leg_pb, "IK_Stretch", 1.0 if config.allow_leg_ik_stretch else 0.0):
                counts["limb_props"] += 1
            if _set_pb_prop_if_exists(leg_pb, "IK_parent", int(config.leg_ik_parent)):
                counts["limb_props"] += 1
            eff_leg_pole = int(config.leg_pole_parent) if int(config.leg_pole_parent) >= 0 else (int(config.pole_parent) if int(config.pole_parent) > 0 else -1)
            if eff_leg_pole >= 0:
                if _set_pb_prop_if_exists(leg_pb, "pole_parent", eff_leg_pole):
                    counts["limb_props"] += 1

    # Head / Neck follow
    torso_pb = pose_bones.get("torso")
    if torso_pb is not None:
        if _set_pb_prop_if_exists(torso_pb, "head_follow", float(config.head_follow_default)):
            counts["limb_props"] += 1
        if _set_pb_prop_if_exists(torso_pb, "neck_follow", float(config.neck_follow_default)):
            counts["limb_props"] += 1

    # Auto shoulders & plate-settings follow toggles
    plate_pb = pose_bones.get("plate-settings")
    if plate_pb is not None:
        if _set_pb_prop_if_exists(
            plate_pb,
            "Toggle Shoulder Constraints",
            1.0 if config.enable_auto_shoulders else 0.0,
        ):
            counts["limb_props"] += 1
        if _set_pb_prop_if_exists(plate_pb, "Head Follow", float(config.head_follow_default)):
            counts["limb_props"] += 1
        if _set_pb_prop_if_exists(plate_pb, "Neck Follow", float(config.neck_follow_default)):
            counts["limb_props"] += 1
        if _set_pb_prop_if_exists(plate_pb, "Use Head Controller", 1.0 if config.use_head_tracker else 0.0):
            counts["limb_props"] += 1

    # Bone collection default visibility
    if config.default_visible_collections:
        counts["collections"] = apply_collection_visibility(rig, config.default_visible_collections)

    # WidgetPack / overrides (Bangboo retains specialized non-humanoid widgets)
    is_bangboo = bool(getattr(rig, "data", None) and rig.data.get("bangboo_widget_unit"))
    if not is_bangboo:
        from setup_wizard.rigging.widget_packs import apply_widget_pack_to_rig

        counts["widgets"] = apply_widget_pack_to_rig(
            rig,
            config.widget_pack_id,
            widget_overrides=config.widget_overrides,
            hub=hub,
        )

    # Unified finger master curl drivers (X=.03, Y=.02, lock_scale=(False, False, True))
    if not is_bangboo and hasattr(rig, "driver_add") and getattr(getattr(rig, "data", None), "bones", None) is not None:
        from setup_wizard.rigging.post_rigify_passes import (
            setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
        )

        counts["finger_drivers"] = setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips(
            rig,
            verify_curl_polarity=True,
        )

    # Rig hygiene: prune dangling constraints & invalid/missing-bone drivers
    if getattr(getattr(rig, "data", None), "bones", None) is not None:
        from setup_wizard.rigging.hygiene import run_rig_hygiene

        h = run_rig_hygiene(rig)
        counts["hygiene"] = int(h.get("constraints_pruned", 0)) + int(h.get("drivers_pruned", 0))

    try:
        rig["gacha_rig_config_applied"] = True
        if game_id:
            rig["gacha_game"] = game_id
    except Exception:
        pass
    return counts
