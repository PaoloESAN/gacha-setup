"""Genshin Impact: Ennaios custom character profile.

Parents Bone_Flower01_R to DEF-shoulder.R and adds a partial Copy Rotation
from DEF-upper_arm.R so the shoulder feather/flower follows arm movement
without clipping into the shoulder pad.
"""

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


def _fix_ennaios_shoulder_flower(ctx: CharacterSetupContext) -> None:
    """Attach Bone_Flower01_R/L to the shoulder/upper arm on generated rigs."""
    armatures = []
    if ctx.armature and getattr(ctx.armature, "type", None) == "ARMATURE":
        armatures.append(ctx.armature)
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE" and obj not in armatures:
            if any(b.name.startswith("Bone_Flower01_") for b in obj.data.bones) and (
                "DEF-shoulder.R" in obj.data.bones or "DEF-shoulder.L" in obj.data.bones
            ):
                armatures.append(obj)

    for rig in armatures:
        prev_active = bpy.context.view_layer.objects.active
        prev_mode = rig.mode
        try:
            bpy.context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="EDIT")
            eb = rig.data.edit_bones
            sides_updated = []
            for side in ("R", "L"):
                flower = eb.get(f"Bone_Flower01_{side}")
                shoulder = eb.get(f"DEF-shoulder.{side}")
                if flower and shoulder:
                    flower.use_connect = False
                    flower.parent = shoulder
                    sides_updated.append(side)

            bpy.ops.object.mode_set(mode="POSE")
            for side in sides_updated:
                pb = rig.pose.bones.get(f"Bone_Flower01_{side}")
                upper_arm_name = f"DEF-upper_arm.{side}"
                con_name = f"Follow_UpperArm_{side}"
                if pb and upper_arm_name in rig.pose.bones and con_name not in pb.constraints:
                    c = pb.constraints.new("COPY_ROTATION")
                    c.name = con_name
                    c.target = rig
                    c.subtarget = upper_arm_name
                    c.target_space = "LOCAL_OWNER_ORIENT"
                    c.owner_space = "LOCAL"
                    c.mix_mode = "BEFORE"
                    c.influence = 0.45
        finally:
            try:
                if rig.mode != prev_mode:
                    bpy.ops.object.mode_set(mode=prev_mode)
            except Exception:
                pass
            if prev_active:
                bpy.context.view_layer.objects.active = prev_active


ENNAIOS_PROFILE = register_profile(
    CharacterSetupProfile(
        id="genshin_ennaios",
        display_name="Ennaios",
        aliases=("ennaios",),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_finish_setup=_fix_ennaios_shoulder_flower,
    )
)
