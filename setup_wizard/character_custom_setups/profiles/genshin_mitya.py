"""Genshin Impact: Mitya (Avatar_Boy_Catalyst_Mitya) custom character setup profile.

Re-parents the flared wrist sleeve cuffs (``Bone_SleeveA01_L/R``) from
``DEF-forearm.L/R`` to ``DEF-hand.L/R`` so the cuffs follow wrist twist and
hand bends cleanly without the hand clipping through the sleeve, while leaving
the cape/shawl hierarchy untouched on ``DEF-spine.003``.
"""

from __future__ import annotations

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


MITYA_PROFILE_ID = "genshin_mitya"


def _is_mitya_armature(armature) -> bool:
    if not armature or getattr(armature, "type", None) != "ARMATURE" or not armature.data:
        return False

    bone_names = set(armature.data.bones.keys())
    if "DEF-hand.L" not in bone_names or "Bone_SleeveA01_L" not in bone_names:
        return False

    if any("mitya" in bn.lower() for bn in bone_names):
        return True
    if "mitya" in armature.name.lower():
        return True
    if "mitya" in str(armature.get("gacha_character", "")).lower():
        return True
    if str(armature.get("gacha_character_profile", "")).lower() == MITYA_PROFILE_ID:
        return True

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        is_child = obj.parent == armature or any(
            m.type == "ARMATURE" and m.object == armature for m in obj.modifiers
        )
        if not is_child:
            continue
        if "mitya" in obj.name.lower():
            return True
        for slot in getattr(obj, "material_slots", ()) or ():
            if slot and slot.material and "mitya" in slot.material.name.lower():
                return True
    return False


def fix_mitya_cloth_rig(armature, force: bool = False) -> int:
    """Re-parents Mitya's wrist sleeve cuffs (Bone_SleeveA01_L/R) to DEF-hand.L/R."""
    if not armature or armature.type != "ARMATURE" or not armature.data:
        return 0
    if not force and not _is_mitya_armature(armature):
        return 0

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = armature.mode if armature.mode in ("OBJECT", "EDIT", "POSE") else "OBJECT"
    updated = 0

    try:
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.objects.active = armature
        armature.select_set(True)

        bpy.ops.object.mode_set(mode="EDIT")
        ebs = armature.data.edit_bones
        for side in ("L", "R"):
            hand_eb = ebs.get(f"DEF-hand.{side}")
            sleeve_eb = ebs.get(f"Bone_SleeveA01_{side}")
            if sleeve_eb is not None and hand_eb is not None:
                if sleeve_eb.parent != hand_eb:
                    sleeve_eb.use_connect = False
                    sleeve_eb.parent = hand_eb
                    updated += 1
    except Exception as exc:
        print(f"[GI Mitya] Warning applying sleeve follow fix: {exc}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
        if prev_active:
            bpy.context.view_layer.objects.active = prev_active

    if updated:
        print(f"[GI Mitya] Re-parented {updated} sleeve cuff bone(s) to DEF-hand on '{armature.name}'.")
    return updated


def _apply_mitya_cloth_rig_fix(ctx: CharacterSetupContext) -> None:
    if ctx.armature is not None and ctx.armature.type == "ARMATURE":
        fix_mitya_cloth_rig(ctx.armature, force=True)
        return
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            fix_mitya_cloth_rig(obj)


MITYA_PROFILE = register_profile(
    CharacterSetupProfile(
        id=MITYA_PROFILE_ID,
        display_name="Mitya",
        aliases=("mitya", "avatar_boy_catalyst_mitya"),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_finish_setup=_apply_mitya_cloth_rig_fix,
    )
)
