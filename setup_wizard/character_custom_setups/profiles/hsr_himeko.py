"""Honkai: Star Rail: Himeko custom character setup profile.

Fixes Himeko's coat/jacket sleeve bone chain (Scapula__JNT.R/L, Shoulder__JNT.R/L,
ShoulderPart1_R_JNT, Elbow_R_JNT) which sits in a duplicate ``_JNT`` hierarchy under
``Chest_M_JNT`` and otherwise stays frozen when posing the Rigify arms.
"""

from __future__ import annotations

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


HIMEKO_PROFILE_ID = "hsr_himeko"


# Mapping of duplicate _JNT arm/coat proxy bones -> target Rigify DEF parent bone(s)
_HSR_JNT_ARM_PARENT_MAP = (
    (("Scapula__JNT.R", "Scapula_R_JNT"), ("DEF-shoulder.R",)),
    (("Scapula__JNT.L", "Scapula_L_JNT"), ("DEF-shoulder.L",)),
    (("Shoulder__JNT.R", "Shoulder_R_JNT"), ("DEF-upper_arm.R",)),
    (("Shoulder__JNT.L", "Shoulder_L_JNT"), ("DEF-upper_arm.L",)),
    (("ShoulderPart1_R_JNT", "ShoulderPart1__JNT.R"), ("DEF-upper_arm.R.001", "DEF-upper_arm.R")),
    (("ShoulderPart1_L_JNT", "ShoulderPart1__JNT.L"), ("DEF-upper_arm.L.001", "DEF-upper_arm.L")),
    (("Elbow_R_JNT", "Elbow__JNT.R"), ("DEF-forearm.R",)),
    (("Elbow_L_JNT", "Elbow__JNT.L"), ("DEF-forearm.L",)),
    # Flared right-arm sleeve cuff chains sit below the elbow and must bend with the forearm
    (("SleeveRA1_JNT", "SleeveRB1_JNT", "SleeveRC1_JNT", "SleeveRD1_JNT", "SleeveRE1_JNT", "SleeveRF1_JNT"), ("Elbow_R_JNT", "Elbow__JNT.R", "DEF-forearm.R")),
)


def fix_hsr_jnt_arm_parenting(armature) -> int:
    """Re-parent duplicate _JNT arm/coat proxy bones to their Rigify DEF arm bones."""
    if not armature or armature.type != 'ARMATURE' or not armature.data:
        return 0

    # Quick check before toggling Edit Mode
    bone_names = set(armature.data.bones.keys())
    has_any = any(
        any(src in bone_names for src in srcs)
        for srcs, _ in _HSR_JNT_ARM_PARENT_MAP
    )
    if not has_any:
        return 0

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = armature.mode if armature.mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT'
    reparented = 0
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.objects.active = armature
        armature.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        ebs = armature.data.edit_bones
        for srcs, targets in _HSR_JNT_ARM_PARENT_MAP:
            target_eb = next((ebs.get(t) for t in targets if ebs.get(t) is not None), None)
            if target_eb is None:
                continue
            for src_name in srcs:
                src_eb = ebs.get(src_name)
                if src_eb is not None and src_eb.parent != target_eb:
                    src_eb.use_connect = False
                    src_eb.parent = target_eb
                    reparented += 1
    except Exception as exc:
        print(f"[HSR Himeko] Warning while re-parenting _JNT coat bones: {exc}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
        if prev_active:
            bpy.context.view_layer.objects.active = prev_active

    if reparented:
        print(f"[HSR Himeko] Re-parented {reparented} _JNT coat/arm bone(s) to Rigify DEF arm bones on '{armature.name}'.")
    return reparented


def _apply_himeko_jacket_fix(ctx: CharacterSetupContext) -> None:
    if ctx is not None and ctx.armature is not None:
        fix_hsr_jnt_arm_parenting(ctx.armature)
        return
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            fix_hsr_jnt_arm_parenting(obj)


HIMEKO_PROFILE = CharacterSetupProfile(
    id=HIMEKO_PROFILE_ID,
    display_name="Himeko",
    game_types=(GameType.HONKAI_STAR_RAIL.name,),
    aliases=("himeko", "jizi"),
    on_finish_setup=_apply_himeko_jacket_fix,
)

register_profile(HIMEKO_PROFILE)
