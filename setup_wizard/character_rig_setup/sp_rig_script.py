"""Silver Palace (SP) Character Rigging Script.

Maps Silver Palace's UE5 Mannequin skeleton (pelvis, spine_01..03, neck_01, head,
clavicle_l/r, upperarm_l/r, lowerarm_l/r, hand_l/r, thigh_l/r, calf_l/r, foot_l/r,
ball_l/r, thumb/index/middle/ring/pinky_01..03_l/r, eyeBall_l/r, chest_1_l/r)
into the canonical Rigify pipeline via nte_rig_script.
"""

import bpy
from setup_wizard.character_rig_setup.nte_rig_script import (
    _is_already_rigged,
    rig_character as nte_rig_character,
)


SP_TO_BIP001_MAP = {
    "pelvis": "Bip001-Pelvis",
    "spine_01": "Bip001-Spine",
    "spine_02": "Bip001-Spine1",
    "spine_03": "Bip001-Spine2",
    "neck_01": "Bip001-Neck",
    "head": "Bip001-Head",
    # Legs
    "thigh_l": "Bip001-L-Thigh",
    "calf_l": "Bip001-L-Calf",
    "foot_l": "Bip001-L-Foot",
    "ball_l": "Bip001-L-Toe0",
    "thigh_r": "Bip001-R-Thigh",
    "calf_r": "Bip001-R-Calf",
    "foot_r": "Bip001-R-Foot",
    "ball_r": "Bip001-R-Toe0",
    # Arms
    "clavicle_l": "Bip001-L-Clavicle",
    "upperarm_l": "Bip001-L-UpperArm",
    "lowerarm_l": "Bip001-L-Forearm",
    "hand_l": "Bip001-L-Hand",
    "clavicle_r": "Bip001-R-Clavicle",
    "upperarm_r": "Bip001-R-UpperArm",
    "lowerarm_r": "Bip001-R-Forearm",
    "hand_r": "Bip001-R-Hand",
    # Fingers Left
    "thumb_01_l": "Bip001 L Finger0",
    "thumb_02_l": "Bip001 L Finger01",
    "thumb_03_l": "Bip001 L Finger02",
    "index_01_l": "Bip001 L Finger1",
    "index_02_l": "Bip001 L Finger11",
    "index_03_l": "Bip001 L Finger12",
    "middle_01_l": "Bip001 L Finger2",
    "middle_02_l": "Bip001 L Finger21",
    "middle_03_l": "Bip001 L Finger22",
    "ring_01_l": "Bip001 L Finger3",
    "ring_02_l": "Bip001 L Finger31",
    "ring_03_l": "Bip001 L Finger32",
    "pinky_01_l": "Bip001 L Finger4",
    "pinky_02_l": "Bip001 L Finger41",
    "pinky_03_l": "Bip001 L Finger42",
    # Fingers Right
    "thumb_01_r": "Bip001 R Finger0",
    "thumb_02_r": "Bip001 R Finger01",
    "thumb_03_r": "Bip001 R Finger02",
    "index_01_r": "Bip001 R Finger1",
    "index_02_r": "Bip001 R Finger11",
    "index_03_r": "Bip001 R Finger12",
    "middle_01_r": "Bip001 R Finger2",
    "middle_02_r": "Bip001 R Finger21",
    "middle_03_r": "Bip001 R Finger22",
    "ring_01_r": "Bip001 R Finger3",
    "ring_02_r": "Bip001 R Finger31",
    "ring_03_r": "Bip001 R Finger32",
    "pinky_01_r": "Bip001 R Finger4",
    "pinky_02_r": "Bip001 R Finger41",
    "pinky_03_r": "Bip001 R Finger42",
    # Eyes & Chest
    "eyeBall_l": "eye_L",
    "eyeBall_r": "eye_R",
    "chest_1_l": "Bn_l_breast_001",
    "chest_1_r": "Bn_r_breast_001",
}


def _rename_sp_bones_to_bip001(arm_obj):
    """Rename UE5 Mannequin bones to Bip001 names so Rigify/ExpyKit extraction matches 1:1."""
    if arm_obj is None or arm_obj.type != "ARMATURE":
        return 0

    renamed = 0
    existing = {b.name for b in arm_obj.data.bones}
    lower_lookup = {b.name.lower(): b.name for b in arm_obj.data.bones}

    for src, dst in SP_TO_BIP001_MAP.items():
        actual_src = src if src in existing else lower_lookup.get(src.lower())
        if actual_src and dst not in existing:
            bone = arm_obj.data.bones.get(actual_src)
            if bone:
                bone.name = dst
                existing.discard(actual_src)
                existing.add(dst)
                renamed += 1

    print(f"[SP RIG] Renamed {renamed} UE5 Mannequin bone(s) on '{arm_obj.name}' for Rigify.")
    return renamed


def rig_character(
    file_path,
    disallow_arm_ik_stretch,
    disallow_leg_ik_stretch,
    use_arm_ik_poles,
    use_leg_ik_poles,
    add_child_of_constraints,
    use_head_tracker,
    meshes_joined=False,
):
    context = bpy.context
    obj = context.object
    if not obj or obj.type != "ARMATURE":
        for o in context.scene.objects:
            if o.type == "ARMATURE" and "metarig" not in o.name.lower():
                obj = o
                context.view_layer.objects.active = obj
                break
    if not obj or obj.type != "ARMATURE":
        raise RuntimeError("No Silver Palace armature found to rig.")

    if _is_already_rigged(obj):
        print(f"[SP RIG] Armature '{obj.name}' is already rigged, skipping.")
        return

    _rename_sp_bones_to_bip001(obj)

    nte_rig_character(
        file_path,
        disallow_arm_ik_stretch,
        disallow_leg_ik_stretch,
        use_arm_ik_poles,
        use_leg_ik_poles,
        add_child_of_constraints,
        use_head_tracker,
        meshes_joined=meshes_joined,
    )

    _move_sp_wp_bones_to_others(context)


def _move_sp_wp_bones_to_others(context):
    """Move UE5 weapon/attachment helper bones (*_wp_*, wp_*, weapon*) into the hidden 'Others' bone collection."""
    rig = context.active_object
    if not rig or rig.type != "ARMATURE" or not rig.data.get("rig_id"):
        rig = next(
            (o for o in context.scene.objects if o.type == "ARMATURE" and o.data.get("rig_id")),
            None,
        )
    if not rig or not hasattr(rig.data, "collections"):
        return

    others_col = rig.data.collections.get("Others")
    if others_col is None:
        others_col = rig.data.collections.new("Others")
        others_col.is_visible = False

    moved = 0
    for bone in rig.data.bones:
        low = bone.name.lower()
        if "_wp_" in low or low.startswith("wp_") or low.endswith("_wp") or "weapon" in low:
            for col in list(rig.data.collections):
                if col != others_col:
                    try:
                        col.unassign(bone)
                    except Exception:
                        pass
            try:
                others_col.assign(bone)
                moved += 1
            except Exception:
                pass
    if moved:
        print(f"[SP RIG] Moved {moved} '_wp_' weapon/socket bone(s) to 'Others' collection on '{rig.name}'.")
