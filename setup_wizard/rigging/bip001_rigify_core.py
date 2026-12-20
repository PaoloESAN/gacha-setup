# Authors: enthralpy, Llama.jpg
# Setup Wizard Integration by michael-gh1
# Unified Bip001/Expy-Kit Rigify core for HNA, HSR, and PGR.

from __future__ import annotations

from dataclasses import dataclass
import math
import os
import re
from math import pi
from typing import Optional, Tuple

from setup_wizard.rigging.bone_maps import resolve_bip001_map
from setup_wizard.rigging.post_rigify_passes import (
    STANDARD_RENAME_BONES_LIST,
    add_default_child_of_constraints,
    assign_standard_bone_collections,
    build_standard_rig_ui_splices,
    cleanup_rig_log_and_isolate_wgts,
    configure_initial_layer_visibility,
    deselect_all_pose_bones,
    drive_lighting_colorwheels,
    reparent_breast_sub_bones,
    disable_collection,
    move_collection_into_collection,
    searchForLayerCollection,
    searchForParentLayerCollection,
    setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
    setup_neck_and_head_follow,
)


@dataclass(frozen=True)
class Bip001RigProfile:
    game_tag: str
    log_prefix: str
    bip_norm_mode: str = "space"  # "space" (HNA), "prefix_space" (HSR), "prefix" (PGR)
    enable_sam_mirror: bool = False
    unparent_miniature_empty: bool = False
    map_limb_helpers_to_def001: bool = True
    extra_bone_map: Tuple[Tuple[str, str], ...] = ()
    align_metarig_hands_and_fingers: bool = False
    physics_armature_temp_name: Optional[str] = None
    symmetrize_l_r_physics_bones: bool = True
    reparent_orphan_physics_bones: bool = False
    retarget_meshes_after_join: bool = False
    post_rigify_finger_roll_offset: float = 0.0
    head_ctrl_scale: float = 0.022
    hand_ik_zero_euler_bones: Tuple[str, ...] = (
        "hand-ik-L", "hand-ik-R", "hand_ik.L", "hand_ik.R",
        "hand_ik_wrist.L", "hand_ik_wrist.R",
    )
    reset_hand_ik_euler_after_rename: bool = False
    rotate_final_hand_ik_widget_x: bool = False
    add_rim_lighting_bones: bool = False
    extra_breast_subbone_keywords: Tuple[str, ...] = ()
    breast_widget_mode: str = "none"  # "none" (HNA), "surface_clearance" (HSR), "tail_offset" (PGR)
    run_pgr_visual_widgets: bool = False
    run_hsr_post_passes: bool = False
    dynamic_thumb_mapping: bool = False
    validate_eye_bone_deformation: bool = False
    use_hi3_foot_toe_geometry: bool = False
    preserve_auxiliary_bones_mode: bool = False
    use_hi3_eye_rig: bool = False
    run_hi3_hooks: bool = False


HNA_RIG_PROFILE = Bip001RigProfile(
    game_tag="HONKAI_NEXUS_ANIMA",
    log_prefix="HNA",
    bip_norm_mode="space",
    map_limb_helpers_to_def001=True,
    symmetrize_l_r_physics_bones=True,
    head_ctrl_scale=0.022,
    hand_ik_zero_euler_bones=("hand_ik_wrist.L", "hand_ik_wrist.R"),
    reset_hand_ik_euler_after_rename=True,
    rotate_final_hand_ik_widget_x=True,
    breast_widget_mode="none",
)

HSR_RIG_PROFILE = Bip001RigProfile(
    game_tag="HONKAI_STAR_RAIL",
    log_prefix="HSR",
    bip_norm_mode="prefix_space",
    enable_sam_mirror=True,
    map_limb_helpers_to_def001=False,
    align_metarig_hands_and_fingers=True,
    symmetrize_l_r_physics_bones=True,
    head_ctrl_scale=0.022,
    add_rim_lighting_bones=True,
    breast_widget_mode="surface_clearance",
    run_hsr_post_passes=True,
)

PGR_RIG_PROFILE = Bip001RigProfile(
    game_tag="PUNISHING_GRAY_RAVEN",
    log_prefix="PGR",
    bip_norm_mode="prefix",
    unparent_miniature_empty=True,
    map_limb_helpers_to_def001=True,
    extra_bone_map=(
        ("OppeinBoneL01", "DEF-breast.L"),
        ("OppeinBoneR01", "DEF-breast.R"),
        ("ChestBoneL003", "DEF-breast.L"),
        ("ChestBoneR003", "DEF-breast.R"),
    ),
    physics_armature_temp_name="__pgr_physics_bones_armature__",
    symmetrize_l_r_physics_bones=False,
    reparent_orphan_physics_bones=True,
    retarget_meshes_after_join=True,
    post_rigify_finger_roll_offset=math.pi / 2,
    head_ctrl_scale=0.013,
    extra_breast_subbone_keywords=("oppeinbone",),
    breast_widget_mode="tail_offset",
    run_pgr_visual_widgets=True,
)


HI3_RIG_PROFILE = Bip001RigProfile(
    game_tag="HONKAI_IMPACT_3RD",
    log_prefix="HI3",
    bip_norm_mode="prefix",
    map_limb_helpers_to_def001=True,
    extra_bone_map=(
        ("Bone_L_Breast", "DEF-breast.L"),
        ("Bone_R_Breast", "DEF-breast.R"),
    ),
    symmetrize_l_r_physics_bones=False,
    dynamic_thumb_mapping=True,
    validate_eye_bone_deformation=True,
    use_hi3_foot_toe_geometry=True,
    preserve_auxiliary_bones_mode=True,
    use_hi3_eye_rig=True,
    run_hi3_hooks=True,
)


def run_bip001_rigify_core(
    file_path,
    disallow_arm_ik_stretch,
    disallow_leg_ik_stretch,
    use_arm_ik_poles,
    use_leg_ik_poles,
    add_child_of_constraints,
    use_head_tracker,
    *,
    profile: Bip001RigProfile,
    meshes_joined=False,
    lighting_panel_version=0,
):
    import addon_utils
    import bpy
    from mathutils import Color, Matrix, Vector

    from setup_wizard.geometry_nodes_setup.lighting_panel_names import LightingPanelNames
    from setup_wizard.character_rig_setup.rig_ui_utils import (
        extract_clean_character_name,
        resolve_rig_character_name,
        ensure_character_collection,
        setup_standard_bone_collections,
        distribute_standard_rig_bones,
        modify_and_run_rig_ui_script,
        safe_expykit_extract_metarig,
    )

    _log_tag = profile.log_prefix
    eye_control_shapes = {}
    eye_pairs = ()
    eye_positions = []
    generic_breast_pair = (None, None)
    character_mesh_transforms = {}
    generated_bone_names = set()
    rig_name = None
    if profile.run_hi3_hooks:
        from setup_wizard.character_rig_setup.hi3_rig_hooks import (
            align_hi3_head_driver,
            apply_hi3_metarig_elbow_and_hand_alignment,
            bind_hi3_eye_constraints,
            collapse_hi3_eye_aliases,
            detect_generic_breast_pair,
            ensure_hi3_root_circle_shapes,
            filter_hi3_dummy_weapon_bones,
            finalize_hi3_widgets_and_cleanup,
            position_hi3_eye_rig_edit,
            reparent_hi3_orphan_bones,
            retarget_hi3_meshes_and_bind_props,
            setup_hi3_arm_parenting,
            size_hi3_head_controller_widget,
        )
    # Rig log: collects warnings to display in Blender's Text Editor as 'RIG_LOG'
    _rig_log = []

    # Blender version check
    is_version_4 = bpy.app.version[0] >= 4

    head_bone_arm_target = bpy.context.active_object

    # Blender 5.0 compatibility: active_object can be None after certain operations
    if head_bone_arm_target is None:
        armatures = [obj for obj in bpy.context.selected_objects if obj.type == 'ARMATURE']
        if not armatures:
            armatures = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE' and 'Rig' not in obj.name and obj.name != 'metarig']
        if not armatures:
            armatures = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE']
        if armatures:
            head_bone_arm_target = armatures[0]
            bpy.context.view_layer.objects.active = head_bone_arm_target
            head_bone_arm_target.select_set(True)
        else:
            raise RuntimeError("No armature found. Please select the character's armature and try again.")

    # Normalize Bip prefix according to game profile
    if profile.bip_norm_mode == "prefix_space":
        bip_pattern = re.compile(r'^Bip\d{3} ')
        def _needs_norm(bone_name):
            return bool(bip_pattern.match(bone_name) and not bone_name.startswith("Bip001"))
        def _norm_bip_name(bone_name):
            return re.sub(r'^Bip\d{3}', 'Bip001', bone_name)
    elif profile.bip_norm_mode == "prefix":
        bip_pattern = re.compile(r'^Bip\d{3}')
        def _needs_norm(bone_name):
            return bool(bip_pattern.match(bone_name) and not bone_name.startswith("Bip001"))
        def _norm_bip_name(bone_name):
            return re.sub(r'^Bip\d{3}', 'Bip001', bone_name)
    else:
        bip_pattern = re.compile(r'^Bip\d{3}')
        def _needs_norm(bone_name):
            return bool(bip_pattern.match(bone_name))
        def _norm_bip_name(bone_name):
            m = bip_pattern.match(bone_name)
            if not m:
                return bone_name
            rest = bone_name[m.end():]
            if rest.startswith(" "):
                rest = rest[1:]
            return f"Bip001 {rest}"

    if any(
        bip_pattern.match(b.name) and (
            (not b.name.startswith("Bip001 ") or not b.name.startswith("Bip001"))
            if profile.bip_norm_mode == "space"
            else not b.name.startswith("Bip001")
        )
        for b in head_bone_arm_target.data.bones
    ):
        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        bpy.context.view_layer.objects.active = head_bone_arm_target
        head_bone_arm_target.select_set(True)
        bpy.ops.object.mode_set(mode='POSE')
        for pb in head_bone_arm_target.pose.bones:
            if _needs_norm(pb.name):
                pb.name = _norm_bip_name(pb.name)
        bpy.ops.object.mode_set(mode='OBJECT')
        for _mesh_obj in bpy.data.objects:
            if _mesh_obj.type == 'MESH':
                for vg in _mesh_obj.vertex_groups:
                    if _needs_norm(vg.name):
                        vg.name = _norm_bip_name(vg.name)

    if profile.unparent_miniature_empty:
        # Unparent if parent empty is scaled 0.01 or character is miniature
        if head_bone_arm_target.parent and head_bone_arm_target.parent.type == 'EMPTY':
            empty = head_bone_arm_target.parent
            head_bone_arm_target.parent = None
            for child in list(empty.children):
                child.parent = None
            bpy.data.objects.remove(empty, do_unlink=True)
            bpy.context.view_layer.update()

        if head_bone_arm_target.dimensions.z < 0.25 and head_bone_arm_target.dimensions.z > 0.001:
            head_bone_arm_target.scale *= 100.0
            bpy.context.view_layer.objects.active = head_bone_arm_target
            head_bone_arm_target.select_set(True)
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Unify multi-branch duplicated armatures (and *_Mirror bones when enabled for HSR Sam)
    try:
        if profile.enable_sam_mirror:
            from setup_wizard.character_rig_setup.armature_unification import (
                bake_mirror_pose_bones,
                is_sam_character,
                unify_mirror_bones,
                unify_multi_branch_armature,
            )
            is_sam = is_sam_character(head_bone_arm_target)
            if is_sam:
                bake_mirror_pose_bones(head_bone_arm_target)
            unify_multi_branch_armature(head_bone_arm_target)
            if is_sam:
                unify_mirror_bones(head_bone_arm_target)
        else:
            from setup_wizard.character_rig_setup.armature_unification import unify_multi_branch_armature
            unify_multi_branch_armature(head_bone_arm_target)
    except Exception as e:
        print(f"[{_log_tag} RIG] Armature unification notice: {e}")

    temp_armature = head_bone_arm_target.data

    bpy.ops.object.mode_set(mode='EDIT')

    # Check if toe bones exist
    toe_bones_exist = True
    if (
        "Toes_L" not in temp_armature.edit_bones
        and "Bip001 L Toe0" not in temp_armature.edit_bones
        and "DEF-toe.L" not in temp_armature.edit_bones
        and "toe.L" not in temp_armature.edit_bones
    ):
        toe_bones_exist = False

    # Check if eyes exist
    possible_eye_L = [
        "eye_L", "eye_All_L", "eye.L", "EYE_L", "Eye_L",
        "+EyeBone L A02", "+EyeBone L A01", "Skn_L_Eye", "Bdy_L_Eye",
        "Bdy_L_Eye_Skin", "Skn_L_Pupil", "Skn_Bn_Eye_L", "Skn_L_Eye_New", "Bn_Eye_L", "PT_L_Eye"
    ]
    possible_eye_R = [
        "eye_R", "eye_All_R", "eye.R", "EYE_R", "Eye_R",
        "+EyeBone R A02", "+EyeBone R A01", "Skn_R_Eye", "Bdy_R_Eye",
        "Bdy_R_Eye_Skin", "Skn_R_Pupil", "Skn_Bn_Eye_R", "Skn_R_Eye_New", "Bn_Eye_R", "PT_R_Eye"
    ]

    left_eye_exists = False
    left_eye_bone_name = None
    for name in possible_eye_L:
        if name in temp_armature.edit_bones:
            left_eye_exists = True
            left_eye_bone_name = name
            break

    right_eye_exists = False
    right_eye_bone_name = None
    for name in possible_eye_R:
        if name in temp_armature.edit_bones:
            right_eye_exists = True
            right_eye_bone_name = name
            break

    # Dynamic fallback for character-specific eye bone names
    if not left_eye_exists:
        for b in temp_armature.edit_bones:
            b_low = b.name.lower()
            if "eye" in b_low and ("_l" in b_low or ".l" in b_low or "l_" in b_low or "left" in b_low):
                if not any(ex in b_low for ex in ["track", "ctrl", "mch", "target", "brow", "lid", "lash", "star", "end", "conner", "dn", "up"]):
                    left_eye_exists = True
                    left_eye_bone_name = b.name
                    break
    if not right_eye_exists:
        for b in temp_armature.edit_bones:
            b_low = b.name.lower()
            if "eye" in b_low and ("_r" in b_low or ".r" in b_low or "r_" in b_low or "right" in b_low):
                if not any(ex in b_low for ex in ["track", "ctrl", "mch", "target", "brow", "lid", "lash", "star", "end", "conner", "dn", "up"]):
                    right_eye_exists = True
                    right_eye_bone_name = b.name
                    break

    if profile.validate_eye_bone_deformation:
        from setup_wizard.utils.hi3_model_utils import eye_bone_deforms_mesh
        left_eye_exists = left_eye_exists and eye_bone_deforms_mesh(head_bone_arm_target, left_eye_bone_name)
        right_eye_exists = right_eye_exists and eye_bone_deforms_mesh(head_bone_arm_target, right_eye_bone_name)
        if not left_eye_exists:
            left_eye_bone_name = None
        if not right_eye_exists:
            right_eye_bone_name = None

    no_eyes = not (left_eye_exists or right_eye_exists)

    # Correct head bone shape: line up head bone's tail X & Y to head bone's head, eye bone Z as height
    possible_head = ["Head_M", "head_m", "Bip001 Head", "Bip001Head", "Bip001-Head", "Bip001_Head", "Head", "head", "DEF-head", "DEF-spine.006"]
    head_bone_temp = None
    for hname in possible_head:
        if hname in temp_armature.edit_bones:
            head_bone_temp = temp_armature.edit_bones[hname]
            break
    if not head_bone_temp:
        for b in temp_armature.edit_bones:
            if "head" in b.name.lower():
                head_bone_temp = b
                break

    if head_bone_temp:
        if not no_eyes:
            eye_bone_head = temp_armature.edit_bones[left_eye_bone_name] if left_eye_exists else temp_armature.edit_bones[right_eye_bone_name]
            eye_bone_head_z = eye_bone_head.head[2]
            head_bone_head_x = head_bone_temp.head[0]
            head_bone_head_y = head_bone_temp.head[1]
            head_bone_temp.tail[0] = head_bone_head_x
            head_bone_temp.tail[1] = head_bone_head_y
            head_bone_temp.tail[2] = eye_bone_head_z
        else:
            head_bone_head_x = head_bone_temp.head[0]
            head_bone_head_y = head_bone_temp.head[1]
            head_bone_temp.tail[0] = head_bone_head_x
            head_bone_temp.tail[1] = head_bone_head_y
            head_bone_temp.tail[2] = head_bone_temp.head[2] + 0.0538

    if not toe_bones_exist:
        r_foot_bone = (
            temp_armature.edit_bones.get("Ankle_R")
            or temp_armature.edit_bones.get("Bip001 R Foot")
            or temp_armature.edit_bones.get("Foot.R")
            or temp_armature.edit_bones.get("foot.R")
        )
        if r_foot_bone:
            if profile.use_hi3_foot_toe_geometry:
                r_foot_bone.tail = (r_foot_bone.head.x, -0.078244, 0.005803)
                r_foot_bone.roll = 0.0
            else:
                r_foot_bone.tail = (-0.040187, -0.078244, 0.005803)
                r_foot_bone.roll = 1.5708

        l_foot_bone = (
            temp_armature.edit_bones.get("Ankle_L")
            or temp_armature.edit_bones.get("Bip001 L Foot")
            or temp_armature.edit_bones.get("Foot.L")
            or temp_armature.edit_bones.get("foot.L")
        )
        if l_foot_bone:
            if profile.use_hi3_foot_toe_geometry:
                l_foot_bone.tail = (l_foot_bone.head.x, -0.078244, 0.005803)
                l_foot_bone.roll = 0.0
            else:
                l_foot_bone.tail = (0.040187, -0.078244, 0.005803)
                l_foot_bone.roll = 1.5708

    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = head_bone_arm_target

    context = bpy.context
    obj = context.object
    if obj.name[-4:] == ".001":
        obj.name = obj.name[:-4]
    print("New Run\n\n")

    original_name = obj.name

    abadidea = {
        'Hip_L': 'DEF-thigh.L',
        'Knee_L': 'DEF-shin.L',
        'Ankle_L': 'DEF-foot.L',
        'Toes_L': 'DEF-toe.L',
        'Hip_R': 'DEF-thigh.R',
        'Knee_R': 'DEF-shin.R',
        'Ankle_R': 'DEF-foot.R',
        'Toes_R': 'DEF-toe.R',
        'Scapula_L': 'DEF-shoulder.L',
        'Shoulder_L': 'DEF-upper_arm.L',
        'Elbow_L': 'DEF-forearm.L',
        'Wrist_L': 'DEF-hand.L',
        'ThumbFinger1_L': 'DEF-thumb.01.L',
        'ThumbFinger2_L': 'DEF-thumb.02.L',
        'ThumbFinger3_L': 'DEF-thumb.03.L',
        'IndexFinger1_L': 'DEF-f_index.01.L',
        'IndexFinger2_L': 'DEF-f_index.02.L',
        'IndexFinger3_L': 'DEF-f_index.03.L',
        'MiddleFinger1_L': 'DEF-f_middle.01.L',
        'MiddleFinger2_L': 'DEF-f_middle.02.L',
        'MiddleFinger3_L': 'DEF-f_middle.03.L',
        'RingFinger1_L': 'DEF-f_ring.01.L',
        'RingFinger2_L': 'DEF-f_ring.02.L',
        'RingFinger3_L': 'DEF-f_ring.03.L',
        'PinkyFinger1_L': 'DEF-f_pinky.01.L',
        'PinkyFinger2_L': 'DEF-f_pinky.02.L',
        'PinkyFinger3_L': 'DEF-f_pinky.03.L',
        'Neck_M': 'DEF-spine.004',
        'Head_M': 'DEF-spine.006',
        'Scapula_R': 'DEF-shoulder.R',
        'Shoulder_R': 'DEF-upper_arm.R',
        'Elbow_R': 'DEF-forearm.R',
        'Wrist_R': 'DEF-hand.R',
        'ThumbFinger1_R': 'DEF-thumb.01.R',
        'ThumbFinger2_R': 'DEF-thumb.02.R',
        'ThumbFinger3_R': 'DEF-thumb.03.R',
        'IndexFinger1_R': 'DEF-f_index.01.R',
        'IndexFinger2_R': 'DEF-f_index.02.R',
        'IndexFinger3_R': 'DEF-f_index.03.R',
        'MiddleFinger1_R': 'DEF-f_middle.01.R',
        'MiddleFinger2_R': 'DEF-f_middle.02.R',
        'MiddleFinger3_R': 'DEF-f_middle.03.R',
        'RingFinger1_R': 'DEF-f_ring.01.R',
        'RingFinger2_R': 'DEF-f_ring.02.R',
        'RingFinger3_R': 'DEF-f_ring.03.R',
        'PinkyFinger1_R': 'DEF-f_pinky.01.R',
        'PinkyFinger2_R': 'DEF-f_pinky.02.R',
        'PinkyFinger3_R': 'DEF-f_pinky.03.R',
        'eye_R': 'DEF-eye.R',
        'eye_L': 'DEF-eye.L',
        'breast_L': 'DEF-breast.L',
        'breast_R': 'DEF-breast.R',
        'breastM_L': 'DEF-breast.L',
        'breastM_R': 'DEF-breast.R',

        'head_m': 'DEF-spine.006',
    }
    if profile.map_limb_helpers_to_def001:
        # Optional limb helper remapping (omitted for HSR so Rigify's generated
        # DEF-*.001 segments do not collide with source helpers).
        abadidea.update({
            'HipPart1_R': 'DEF-thigh.R.001',
            'HipPart1_L': 'DEF-thigh.L.001',
            'ElbowPart1_L': 'DEF-forearm.L.001',
            'ElbowPart1_R': 'DEF-forearm.R.001',
            'ShoulderPart1_R': 'DEF-upperarm.R.001',
            'ShoulderPart1_L': 'DEF-upperarm.L.001',
        })
    abadidea.update(resolve_bip001_map(prefix="DEF-", include_toes=True, dynamic_thumb=False))
    if profile.dynamic_thumb_mapping:
        abadidea.update(
            resolve_bip001_map(
                bone_names=[b.name for b in obj.data.bones],
                prefix="DEF-",
                include_toes=True,
                dynamic_thumb=True,
            )
        )
    for _src_b, _dst_b in profile.extra_bone_map:
        abadidea[_src_b] = _dst_b

    # Dynamically map spine bones
    pose_bone_names = [b.name for b in obj.pose.bones]
    pelvis_candidates = ['Pelvis_M', 'pelvis_m', 'Pelvis', 'pelvis', 'Bip001 Pelvis', 'Bip001Pelvis', 'Root_M', 'root_m']
    pelvis_bone = None
    for cand in pelvis_candidates:
        if cand in obj.data.bones:
            db = obj.data.bones[cand]
            is_high = max(abs(db.head_local.y), abs(db.head_local.z)) > 0.3
            has_hip_child = any(any(k in c.name.lower() for k in ['hip', 'thigh', 'spine']) for c in db.children)
            if is_high or has_hip_child:
                pelvis_bone = cand
                break

    if pelvis_bone:
        abadidea[pelvis_bone] = 'DEF-spine'
        abadidea['Spine1_M'] = 'DEF-spine.001'
        abadidea['Spine2_M'] = 'DEF-spine.002'
        abadidea['Chest_M'] = 'DEF-spine.003'
    elif 'Spine1_M' in pose_bone_names:
        abadidea['Spine1_M'] = 'DEF-spine'
        abadidea['Spine2_M'] = 'DEF-spine.001'
        if 'Chest_M' in pose_bone_names:
            abadidea['Chest_M'] = 'DEF-spine.002'
        abadidea['Spine1_scale'] = 'DEF-spine'
        abadidea['Spine2_scale'] = 'DEF-spine.001'
        abadidea['Chest_scale'] = 'DEF-spine.002'

    bpy.ops.object.mode_set(mode='EDIT')
    armature = obj.data

    bpy.ops.armature.select_all(action='DESELECT')
    def select_bone(bone):
        bone.select = True
        bone.select_head = True
        bone.select_tail = True

    bones_list = obj.pose.bones
    for bone in bones_list:
        if bone.name in abadidea:
            bone.name = abadidea[bone.name]

    if profile.run_hi3_hooks:
        generic_breast_pair = detect_generic_breast_pair(obj, armature)
        body_bone_names = set(abadidea.values())
        for bone in armature.edit_bones:
            if bone.name not in body_bone_names:
                bone.use_connect = False

    # For making it possible to symmetrically pose bones properly.
    for bone in bones_list:
        if ".L" in bone.name and bone.name not in ['DEF-spine.002','DEF-spine.001','DEF-spine.003','DEF-thigh.R.001','DEF-thigh.L.001','DEF-forearm.L.001','DEF-forearm.R.001','DEF-upperarm.R.001','DEF-upperarm.L.001','DEF-spine.006']:
            whee = bone.name[:-2] + ".R"
            if whee in armature.edit_bones and bone.name in armature.edit_bones:
                armature.edit_bones[whee].roll = -armature.edit_bones[bone.name].roll

    def realign(bone):
        bone.head.x = 0
        bone.tail.x = 0
        bone.tail.y = bone.head.y
        if bone.tail.z < bone.head.z:
            bone.tail.z = bone.head.z + .1
        else:
            bone.tail.z += .1
        bone.roll = 0

    if 'DEF-spine.006' in armature.edit_bones:
        realign(armature.edit_bones['DEF-spine.006'])

    def attachfeets(foot, toe):
        if foot in armature.edit_bones and toe in armature.edit_bones:
            armature.edit_bones[foot].tail.x = armature.edit_bones[toe].head.x
            armature.edit_bones[foot].tail.y = armature.edit_bones[toe].head.y
            armature.edit_bones[foot].tail.z = armature.edit_bones[toe].head.z
            armature.edit_bones[foot].roll = 0

    if profile.use_hi3_foot_toe_geometry:
        attachfeets('DEF-shin.L', 'DEF-foot.L')
        attachfeets('DEF-shin.R', 'DEF-foot.R')
    attachfeets('DEF-foot.L', 'DEF-toe.L')
    attachfeets('DEF-foot.R', 'DEF-toe.R')
    attachfeets('DEF-upper_arm.L', 'DEF-forearm.L')
    attachfeets('DEF-upper_arm.R', 'DEF-forearm.R')
    attachfeets('DEF-thigh.L', 'DEF-shin.L')
    attachfeets('DEF-thigh.R', 'DEF-shin.R')
    attachfeets('DEF-forearm.L', 'DEF-hand.L')
    attachfeets('DEF-forearm.R', 'DEF-hand.R')

    attachfeets('DEF-shoulder.R', 'DEF-upper_arm.R')
    attachfeets('DEF-shoulder.L', 'DEF-upper_arm.L')

    attachfeets('DEF-spine', 'DEF-spine.001')
    attachfeets('DEF-spine.001', 'DEF-spine.002')
    if 'DEF-spine.003' in armature.edit_bones:
        attachfeets('DEF-spine.002', 'DEF-spine.003')
        attachfeets('DEF-spine.003', 'DEF-spine.004')
    else:
        attachfeets('DEF-spine.002', 'DEF-spine.004')
    attachfeets('DEF-spine.004', 'DEF-spine.006')

    for x in ['.L', '.R']:
        toe = 'DEF-toe'
        if toe + x in armature.edit_bones:
            if profile.use_hi3_foot_toe_geometry:
                armature.edit_bones[toe + x].tail.x = armature.edit_bones[toe + x].head.x
            armature.edit_bones[toe + x].tail.z = armature.edit_bones[toe + x].head.z
            if profile.use_hi3_foot_toe_geometry:
                armature.edit_bones[toe + x].tail.y = armature.edit_bones[toe + x].head.y - 0.05
            else:
                armature.edit_bones[toe + x].tail.y -= 0.05
            armature.edit_bones[toe + x].roll = 0

    bpy.ops.armature.select_all(action='DESELECT')
    try:
        if "breast.R" in armature.edit_bones:
            select_bone(armature.edit_bones["breast.R"])
            bpy.ops.armature.symmetrize()
            bpy.ops.armature.select_all(action='DESELECT')
    except Exception:
        pass

    joint_skin_grp_bone = armature.edit_bones.get("joint_skin_GRP")
    if joint_skin_grp_bone is not None:
        armature.edit_bones.remove(joint_skin_grp_bone)

    joint_face_bone = armature.edit_bones.get("joint_face")
    if joint_face_bone is not None and "DEF-spine.006" in armature.edit_bones:
        armature.edit_bones["joint_face"].parent = armature.edit_bones["DEF-spine.006"]

    if "Main" in armature.edit_bones:
        main_b = armature.edit_bones["Main"]
        # Some models (e.g. Cerydra) import Root_M *connected* to Main, so
        # shortening Main.tail would drag the connected pelvis (DEF-spine)
        # head down with it, collapsing the whole spine/torso/hips chain.
        # Disconnect such children first so their heads stay in place; this
        # matches the layout of models that already import disconnected
        # (e.g. Evernight), where Main simply ends in a short nub.
        for child in list(main_b.children):
            if child.use_connect:
                child.use_connect = False
        main_b.tail.z = 0.1
        main_b.tail.y = 0

    bpy.ops.object.mode_set(mode='POSE')

    if hasattr(bpy.types, 'Action') and not hasattr(bpy.types.Action, 'fcurves'):
        try:
            bpy.types.Action.fcurves = property(lambda self: getattr(self, 'curves', []))
        except Exception:
            pass

    try:
        safe_expykit_extract_metarig(rig_preset='Rigify_Metarig.py', assign_metarig=True)
    except Exception as ex:
        print(f"Notice: Expykit extract_metarig handled: {ex}")

    ## Part 2
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')

    armature = obj.data

    metarig_obj = bpy.data.objects.get("metarig")
    for o in bpy.data.objects:
        if o in (metarig_obj, obj) or o.name in ("metarig", armature.name):
            o.select_set(True)
    if metarig_obj:
        bpy.context.view_layer.objects.active = metarig_obj
        metarm = metarig_obj.data
    else:
        metarm = bpy.data.objects["metarig"].data

    bpy.ops.object.mode_set(mode='EDIT')
    if profile.align_metarig_hands_and_fingers:
        # Align hand.L and hand.R straight along forearm vector and face local +Z forward (-Y)
        forward_target = Vector((0.0, -1.0, 0.0))
        for side in (".R", ".L"):
            forearm_b = metarm.edit_bones.get(f"forearm{side}")
            hand_b = metarm.edit_bones.get(f"hand{side}")
            if forearm_b and hand_b:
                arm_vec = (forearm_b.tail - forearm_b.head).normalized()
                if arm_vec.length > 1e-6:
                    hand_b.tail = hand_b.head + arm_vec * 0.05
                    hand_b.align_roll(forward_target)

        # Align each finger's roll to its own anatomical inward curl plane:
        # HSR FBX skeletons author exact per-finger converging curl axes in local Z
        # (so ring/pinky converge into the palm and thumb curls along its pad instead
        # of sharing a single flat index plane), though mirrored .R sides may have Z
        # flipped 180 deg. Preserve each finger's own curl axis while guaranteeing +Z
        # points inward so Rigify's native +X driver ((1-sy)*pi) curls all 5 fingers
        # (including thumb) inward cleanly on both .L and .R.
        for side in (".L", ".R"):
            idx_b = metarm.edit_bones.get(f"f_index.01{side}")
            pnk_b = metarm.edit_bones.get(f"f_pinky.01{side}") or metarm.edit_bones.get(f"f_ring.01{side}")
            palm_in = None
            v_across = None
            if idx_b and pnk_b:
                v_finger = (idx_b.tail - idx_b.head).normalized()
                v_across = (pnk_b.head - idx_b.head).normalized()
                _p = v_across.cross(v_finger) if side == ".L" else v_finger.cross(v_across)
                if _p.length > 1e-4:
                    palm_in = _p.normalized()

            thumb_expected = None
            if palm_in is not None and v_across is not None:
                thumb_expected = (0.15 * palm_in + 0.99 * v_across).normalized()

            for fname in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb"):
                expected_in = thumb_expected if fname == "thumb" else palm_in
                chain = [metarm.edit_bones.get(f"{fname}.{idx}{side}") for idx in ("01", "02", "03")]
                chain = [b for b in chain if b]
                if not chain:
                    continue

                # Compute this finger's own rest-pose bend direction as secondary reference
                z_chain_bend = None
                if len(chain) >= 2:
                    d1 = (chain[0].tail - chain[0].head).normalized()
                    d2 = (chain[1].tail - chain[1].head).normalized()
                    if d1.length > 1e-4 and d2.length > 1e-4 and d1.angle(d2) > math.radians(1.5):
                        bend = d2 - d1 * d1.dot(d2)
                        if bend.length > 1e-4:
                            bend.normalize()
                            if expected_in is None or bend.dot(expected_in) > 0.35:
                                z_chain_bend = bend

                prev_z = None
                for idx in ("01", "02", "03"):
                    b_meta = metarm.edit_bones.get(f"{fname}.{idx}{side}")
                    if not b_meta:
                        continue
                    dir_b = (b_meta.tail - b_meta.head).normalized()
                    if dir_b.length < 1e-6:
                        continue
                    orig_b = armature.edit_bones.get("DEF-" + b_meta.name) or armature.edit_bones.get(b_meta.name)

                    z_target = None
                    if orig_b is not None and expected_in is not None:
                        z_raw = orig_b.matrix.col[2].to_3d().normalized()
                        dot_z = z_raw.dot(expected_in)
                        if abs(dot_z) > 0.55 and abs(z_raw.dot(dir_b)) < 0.85:
                            z_target = z_raw if dot_z > 0.0 else -z_raw
                        else:
                            x_raw = orig_b.matrix.col[0].to_3d().normalized()
                            dot_x = x_raw.dot(expected_in)
                            if abs(dot_x) > 0.55 and abs(x_raw.dot(dir_b)) < 0.85:
                                z_target = x_raw if dot_x > 0.0 else -x_raw

                    if z_target is None:
                        z_target = prev_z or z_chain_bend or expected_in

                    if z_target is not None and z_target.length > 1e-4:
                        b_meta.align_roll(z_target)
                        prev_z = b_meta.matrix.col[2].to_3d().normalized()
                        if orig_b is not None:
                            orig_b.roll = b_meta.roll
    else:
        for bone in metarm.edit_bones:
            if "f_" in bone.name or "thumb" in bone.name:
                if "DEF-" + bone.name in armature.edit_bones:
                    bone.roll = armature.edit_bones["DEF-" + bone.name].roll

    # Heel bones in metarig: Expy-kit derives heel.02 from raw mesh vertex
    # coordinates, ignoring object/parent scale (cm verts with scale 0.01).
    # For HSR models heel.02 then lands ~10m away and breaks the Rigify
    # heel-roll chain (feet end up pitched toward the floor).
    # Rigify expects heel.02 to be LATERAL (head.y == tail.y, X span), so the
    # correction must preserve that orientation, not rebuild a Y-aligned bone.
    for side in ('L', 'R'):
        heel_name = f'heel.02.{side}'
        foot_name = f'foot.{side}'
        toe_name = f'toe.{side}'
        if profile.use_hi3_foot_toe_geometry and toe_name in metarm.edit_bones:
            tb = metarm.edit_bones[toe_name]
            tb.tail.x = tb.head.x
            tb.tail.z = tb.head.z
            tb.tail.y = tb.head.y - 0.05
            tb.roll = 0.0
        if heel_name in metarm.edit_bones and foot_name in metarm.edit_bones:
            heel_b = metarm.edit_bones[heel_name]
            foot_b = metarm.edit_bones[foot_name]
            dist_to_foot = (heel_b.head - foot_b.head).length
            heel_bad = (
                (dist_to_foot > 0.12 or abs(heel_b.head.y) > 2.0 or abs(heel_b.head.x) > 2.0 or heel_b.head.z < -0.02)
                if profile.use_hi3_foot_toe_geometry
                else (dist_to_foot > 1.0 or abs(heel_b.head.y) > 2.0 or abs(heel_b.head.x) > 2.0)
            )
            if heel_bad:
                print(f"[HNA RIG] Correcting unscaled heel bone in metarig: {heel_name} from {heel_b.head}")
                if (heel_b.head / 100.0 - foot_b.head).length < 0.5:
                    # Pure cm->m scale issue: uniform scale preserves orientation.
                    heel_b.head = heel_b.head / 100.0
                    heel_b.tail = heel_b.tail / 100.0
                else:
                    # Anatomical rebuild in armature space (meters, Z-up).
                    # Rear = opposite of ankle->toe direction; sole = ground level.
                    ankle = foot_b.head.copy()
                    toe_pos = None
                    if toe_name in metarm.edit_bones:
                        toe_pos = metarm.edit_bones[toe_name].head.copy()
                    else:
                        try:
                            toe_pos = foot_b.tail.copy()
                        except Exception:
                            toe_pos = None
                    toe_dir_y = (toe_pos.y - ankle.y) if toe_pos is not None else -1.0
                    if abs(toe_dir_y) < 1e-5:
                        toe_dir_y = -1.0  # HSR convention: toes point -Y, heel is +Y
                    rear_sign = -1.0 if toe_dir_y > 0 else 1.0
                    rear_y = ankle.y + rear_sign * 0.06
                    # Sole height: toe head if sane, else foot tail, else ground 0.
                    ground_z = 0.0
                    if toe_pos is not None and abs(toe_pos.z) < 0.15:
                        ground_z = toe_pos.z
                    elif abs(foot_b.tail.z) < 0.15:
                        ground_z = min(foot_b.tail.z, 0.02)
                    # Lateral X span (mirrored per side), matching Expy-kit layout.
                    half_width = 0.04
                    side_sign = 1.0 if side == 'L' else -1.0
                    heel_b.head.x = ankle.x + half_width * side_sign
                    heel_b.head.y = rear_y
                    heel_b.head.z = ground_z
                    heel_b.tail.x = ankle.x - half_width * side_sign
                    heel_b.tail.y = rear_y
                    heel_b.tail.z = ground_z
                    heel_b.roll = 0.0
                print(f"[HNA RIG] Repositioned {heel_name} to {heel_b.head}")

    if profile.run_hi3_hooks:
        apply_hi3_metarig_elbow_and_hand_alignment(metarm)

    # Breast bones in metarig
    bpy.ops.object.mode_set(mode='EDIT')
    armature = bpy.data.objects[obj.name].data

    mat_to_meta = (
        (metarig_obj.matrix_world.inverted() @ obj.matrix_world)
        if (profile.run_hi3_hooks and metarig_obj)
        else None
    )

    def getboob(bone, tip):
        pt = armature.edit_bones[bone].head if tip == "head" else armature.edit_bones[bone].tail
        if mat_to_meta is not None:
            p = mat_to_meta @ pt
            return p.x, p.y, p.z
        return pt.x, pt.y, pt.z

    try:
        if profile.run_hi3_hooks:
            src_breast_l = "DEF-breast.L" if "DEF-breast.L" in armature.edit_bones else generic_breast_pair[0]
            src_breast_r = "DEF-breast.R" if "DEF-breast.R" in armature.edit_bones else generic_breast_pair[1]
            if not src_breast_l or src_breast_l not in armature.edit_bones:
                raise KeyError("DEF-breast.L")
        else:
            src_breast_l, src_breast_r = "DEF-breast.L", "DEF-breast.R"

        xh, yh, zh = getboob(src_breast_l, "head")
        xt, yt, zt = getboob(src_breast_l, "tail")

        def fixboob(bone, xh, yh, zh, xt, yt, zt):
            bone.head.x = xh
            bone.head.y = yh
            bone.head.z = zh
            bone.tail.x = xt
            bone.tail.y = yt
            bone.tail.z = zt

        boobL = metarm.edit_bones["breast.L"]
        fixboob(boobL, xh, yh, zh, xt, yt, zt)
        boobR = metarm.edit_bones["breast.R"]
        if profile.run_hi3_hooks and src_breast_r and src_breast_r in armature.edit_bones:
            rxh, ryh, rzh = getboob(src_breast_r, "head")
            rxt, ryt, rzt = getboob(src_breast_r, "tail")
            fixboob(boobR, rxh, ryh, rzh, rxt, ryt, rzt)
        else:
            fixboob(boobR, -xh, yh, zh, -xt, yt, zt)

        if profile.run_hi3_hooks:
            boobL.roll = 0.0
            boobR.roll = 0.0
        else:
            boobL.roll = armature.edit_bones["DEF-breast.L"].roll
            boobR.roll = -boobL.roll
    except Exception:
        if "breast.L" in metarm.edit_bones:
            if "spine.003" in metarm.edit_bones:
                chest_b = metarm.edit_bones["spine.003"]
                ch_head = chest_b.head.copy()
                boobL = metarm.edit_bones["breast.L"]
                boobR = metarm.edit_bones["breast.R"]

                boobL.head.x = 0.055
                boobL.head.y = ch_head.y - 0.1
                boobL.head.z = ch_head.z + 0.05
                boobL.tail.x = 0.055
                boobL.tail.y = ch_head.y - 0.2
                boobL.tail.z = ch_head.z + 0.05

                boobR.head.x = -0.055
                boobR.head.y = ch_head.y - 0.1
                boobR.head.z = ch_head.z + 0.05
                boobR.tail.x = -0.055
                boobR.tail.y = ch_head.y - 0.2
                boobR.tail.z = ch_head.z + 0.05
    except Exception as ex:
        print(f"[DEBUG] breast metarig setup warning: {ex}")

    if profile.preserve_auxiliary_bones_mode:
        character_mesh_transforms = {
            item.name: item.matrix_world.copy()
            for item in bpy.data.objects
            if item.type == 'MESH'
            and (
                item.parent == obj
                or any(mod.type == 'ARMATURE' and mod.object == obj for mod in item.modifiers)
            )
        }

    ##########  DETACH PHYSICS BONES
    metanames = ['eye.L', 'eye.R', 'spine', 'thigh.L', 'shin.L', 'foot.L', 'toe.L', 'thigh.R', 'shin.R', 'foot.R', 'toe.R', 'spine.001', 'spine.002', 'spine.003', 'breast.L', 'breast.R', 'shoulder.L', 'upper_arm.L', 'forearm.L', 'hand.L', 'thumb.01.L', 'thumb.02.L', 'thumb.03.L', 'f_index.01.L', 'f_index.02.L', 'f_index.03.L', 'f_middle.01.L', 'f_middle.02.L', 'f_middle.03.L', 'f_ring.01.L', 'f_ring.02.L', 'f_ring.03.L', 'f_pinky.01.L', 'f_pinky.02.L', 'f_pinky.03.L', 'spine.004', 'spine.006', 'shoulder.R', 'upper_arm.R', 'forearm.R', 'hand.R', 'thumb.01.R', 'thumb.02.R', 'thumb.03.R', 'f_index.01.R', 'f_index.02.R', 'f_index.03.R', 'f_middle.01.R', 'f_middle.02.R', 'f_middle.03.R', 'f_ring.01.R', 'f_ring.02.R', 'f_ring.03.R', 'f_pinky.01.R', 'f_pinky.02.R', 'f_pinky.03.R']
    pre_res = ["DEF-" + bonename for bonename in metanames]
    armature = obj.data

    savethechildren = {}
    bpy.ops.object.mode_set(mode='EDIT')
    for bone in armature.edit_bones:
        if bone.name in pre_res:
            childlist = []
            for childbone in armature.edit_bones[bone.name].children:
                if childbone.name not in pre_res:
                    childlist.append(childbone.name)
            if childlist:
                savethechildren[bone.name] = childlist

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.armature.select_all(action='DESELECT')
    bones = armature.edit_bones[:]
    for bone in bones:
        if bone.name not in pre_res:
            bone.use_connect = False
            bone.select = True
            bone.select_tail = True
            bone.select_head = True

    auxiliary_bones = {}
    separated_armature = None
    if profile.preserve_auxiliary_bones_mode:
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        obj.name = "__hi3_source_body_armature__"
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')
        armature = obj.data
        auxiliary_bones = {
            bone.name: {
                "head": bone.head.copy(),
                "tail": bone.tail.copy(),
                "roll": bone.roll,
                "parent": bone.parent.name if bone.parent else None,
                "use_deform": bone.use_deform,
                "inherit_scale": bone.inherit_scale,
            }
            for bone in armature.edit_bones
            if bone.name not in pre_res
            and not re.fullmatch(r"eyetrack(?:_[LR])?(?:\.\d+)?", bone.name)
        }
    else:
        before_armatures = {o.name for o in bpy.data.objects if o.type == 'ARMATURE'}
        bpy.ops.armature.separate()
        new_armatures = [o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name not in before_armatures]
        separated_armature = new_armatures[0] if new_armatures else bpy.data.objects.get(armature.name + ".001")
        if profile.physics_armature_temp_name and separated_armature:
            separated_armature.name = profile.physics_armature_temp_name

    metarig_obj = bpy.context.view_layer.objects.active if (bpy.context.view_layer.objects.active and "metarig" in bpy.context.view_layer.objects.active.name.lower()) else bpy.data.objects.get("metarig")
    if metarig_obj:
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        metarig_obj.select_set(True)
        bpy.context.view_layer.objects.active = metarig_obj
        bpy.ops.object.mode_set(mode='POSE')

    if profile.align_metarig_hands_and_fingers and metarig_obj and metarig_obj.pose:
        for fname in ("thumb", "f_index", "f_middle", "f_ring", "f_pinky"):
            for side in (".L", ".R"):
                pb = metarig_obj.pose.bones.get(f"{fname}.01{side}")
                if pb and hasattr(pb, "rigify_parameters"):
                    pb.rigify_parameters.primary_rotation_axis = "X"

    before_rig_objs = {o.name for o in bpy.data.objects if o.type == 'ARMATURE'}
    if profile.preserve_auxiliary_bones_mode and metarig_obj:
        metarig_obj.data.rigify_target_rig = None
    from setup_wizard.character_rig_setup.finger_ik import enable_finger_ik_controls
    enable_finger_ik_controls(metarig_obj)
    bpy.ops.pose.rigify_generate()

    imported_physics_bones = set()
    if profile.preserve_auxiliary_bones_mode:
        after_rig_objs = [o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name not in before_rig_objs]
        char_name = resolve_rig_character_name(original_name)
        target_rig_name = char_name + "Rig"
        if after_rig_objs:
            rigifyr = after_rig_objs[0]
        elif metarig_obj and getattr(metarig_obj.data, "rigify_target_rig", None):
            rigifyr = metarig_obj.data.rigify_target_rig
        elif target_rig_name in bpy.data.objects:
            rigifyr = bpy.data.objects[target_rig_name]
        elif "rig" in bpy.data.objects:
            rigifyr = bpy.data.objects["rig"]
        else:
            rigifyr = bpy.context.active_object

        rigifyr.name = target_rig_name
        our_char = rigifyr
        rig_name = our_char.name
        generated_bone_names = {b.name for b in rigifyr.data.bones}

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        rigifyr.select_set(True)
        bpy.context.view_layer.objects.active = rigifyr
        bpy.ops.object.mode_set(mode='EDIT')
        for name, saved in auxiliary_bones.items():
            bone = rigifyr.data.edit_bones.get(name) or rigifyr.data.edit_bones.new(name)
            bone.use_connect = False
            bone.head = saved["head"]
            bone.tail = saved["tail"]
            bone.roll = saved["roll"]
            bone.use_deform = saved["use_deform"]
            bone.inherit_scale = saved["inherit_scale"]
        for name, saved in auxiliary_bones.items():
            rigifyr.data.edit_bones[name].parent = rigifyr.data.edit_bones.get(saved["parent"]) if saved["parent"] else None
        bpy.ops.object.mode_set(mode='OBJECT')

        if obj:
            bpy.data.objects.remove(obj, do_unlink=True)
        head_bone_arm_target = our_char

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        rigifyr.select_set(True)
        bpy.context.view_layer.objects.active = rigifyr
        bpy.ops.object.mode_set(mode='EDIT')
    elif profile.physics_armature_temp_name:
        after_rig_objs = [o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name not in before_rig_objs]
        char_name = resolve_rig_character_name(original_name)
        target_rig_name = char_name + "Rig"
        rigifyr = None
        if after_rig_objs:
            rigifyr = after_rig_objs[0]
        elif metarig_obj and getattr(metarig_obj.data, "rigify_target_rig", None):
            rigifyr = metarig_obj.data.rigify_target_rig
        elif target_rig_name in bpy.data.objects:
            rigifyr = bpy.data.objects[target_rig_name]
        elif "rig" in bpy.data.objects:
            rigifyr = bpy.data.objects["rig"]
        else:
            rigifyr = bpy.context.active_object

        rigifyr.name = target_rig_name
        our_char = rigifyr

        phys_obj = bpy.data.objects.get(profile.physics_armature_temp_name) or separated_armature
        imported_physics_bones = {bone.name for bone in phys_obj.data.bones} if phys_obj else set()
        if phys_obj and phys_obj.name in bpy.data.objects and rigifyr.name in bpy.data.objects:
            obs = [rigifyr, bpy.data.objects[phys_obj.name]]
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            rigifyr.select_set(True)
            bpy.data.objects[phys_obj.name].select_set(True)
            bpy.context.view_layer.objects.active = rigifyr
            with bpy.context.temp_override(active_object=rigifyr, selected_editable_objects=obs):
                bpy.ops.object.join()

        old_src = bpy.data.objects.get(obj.name)
        if old_src and old_src != rigifyr:
            bpy.data.objects.remove(old_src, do_unlink=True)

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        rigifyr.select_set(True)
        bpy.context.view_layer.objects.active = rigifyr
        bpy.ops.object.mode_set(mode='EDIT')
    else:
        if obj.name in bpy.data.objects:
            bpy.data.objects[obj.name].name = "rigify"
        if separated_armature:
            bpy.context.view_layer.objects.active = separated_armature
        elif (armature.name + ".001") in bpy.data.objects:
            bpy.context.view_layer.objects.active = bpy.data.objects[armature.name + ".001"]

        for o in bpy.data.objects:
            if o.name in ("rigify", armature.name):
                o.select_set(True)

        bpy.ops.object.mode_set(mode='OBJECT')
        newrig_obj = separated_armature if (separated_armature and separated_armature.name in bpy.data.objects) else bpy.data.objects.get(armature.name + ".001")
        objList = bpy.context.selected_objects
        unselected = [o for o in objList if o != context.active_object]
        rigifyr = unselected[0] if unselected else bpy.data.objects.get("rigify")

        if newrig_obj and rigifyr and newrig_obj.name in bpy.data.objects and rigifyr.name in bpy.data.objects:
            obs = [bpy.data.objects[rigifyr.name], bpy.data.objects[newrig_obj.name]]
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')

            with bpy.context.temp_override(active_object=bpy.data.objects.get("rigify"), selected_editable_objects=obs):
                bpy.ops.object.join()
        else:
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')

        bpy.context.view_layer.objects.active = bpy.data.objects.get("rigify")
        bpy.ops.object.mode_set(mode='EDIT')
        rigifyr = bpy.data.objects.get("rigify") or bpy.context.active_object

    for mainbone in savethechildren:
        for childbone in savethechildren[mainbone]:
            if childbone in rigifyr.data.edit_bones and mainbone in rigifyr.data.edit_bones:
                rigifyr.data.edit_bones[childbone].parent = rigifyr.data.edit_bones[mainbone]

    for x in [".L", ".R"]:
        if "DEF-forearm" + x + ".002" in rigifyr.data.edit_bones and "DEF-forearm" + x in rigifyr.data.edit_bones:
            rigifyr.data.edit_bones["DEF-forearm" + x + ".002"].parent = rigifyr.data.edit_bones["DEF-forearm" + x]
    if profile.run_hi3_hooks:
        setup_hi3_arm_parenting(rigifyr)

    # Ensure Root_M and pelvic/hip root bones follow DEF-spine
    target_hip_parent = (
        rigifyr.data.edit_bones.get("DEF-spine")
        or rigifyr.data.edit_bones.get("hips")
        or rigifyr.data.edit_bones.get("torso")
    )
    if target_hip_parent:
        root_m_candidates = [
            b.name for b in rigifyr.data.edit_bones
            if b.name.lower() in ["root_m", "hip_m", "root_scale", "root_m_scale", "pelvis_m"]
            or b.name.lower().startswith("root_m.")
            or b.name.lower().startswith("hip_m.")
        ]
        for r_name in root_m_candidates:
            r_bone = rigifyr.data.edit_bones.get(r_name)
            if r_bone and r_bone.name != target_hip_parent.name:
                if not r_bone.parent or r_bone.parent.name in ["Main", "root", "root_2", ""]:
                    r_bone.parent = target_hip_parent
                    r_bone.use_connect = False

    # Also HipPart1, ElbowPart1, ShoulderPart1
    for side in [".L", ".R"]:
        for part, parent_name in [
            (f"DEF-thigh{side}.001", f"DEF-thigh{side}"),
            (f"DEF-forearm{side}.001", f"DEF-forearm{side}"),
            (f"DEF-upperarm{side}.001", f"DEF-upper_arm{side}"),
            (f"DEF-upper_arm{side}.001", f"DEF-upper_arm{side}"),
        ]:
            if part in rigifyr.data.edit_bones and parent_name in rigifyr.data.edit_bones:
                rigifyr.data.edit_bones[part].parent = rigifyr.data.edit_bones[parent_name]
                rigifyr.data.edit_bones[part].use_connect = False

    if profile.symmetrize_l_r_physics_bones:
        #### Symmetrize clothes/hair bones
        eb = rigifyr.data.edit_bones
        for bone in eb:
            if "L_" in bone.name:
                try:
                    y = bone.name.find('L_')
                    orgname = bone.name
                    newname = orgname[:y] + "_" + orgname[y+2:]
                    oppbone = orgname[:y] + "R_" + orgname[y+2:]
                    bone.name = newname + ".L"
                    eb[oppbone].name = newname + ".R"
                    if round(bone.head[0], 3) == round(-eb[newname+".R"].head[0], 3):
                        eb[newname+".R"].roll = -bone.roll
                except Exception:
                    pass

    if not profile.physics_armature_temp_name and not profile.preserve_auxiliary_bones_mode:
        char_name = resolve_rig_character_name(original_name)
        if "rigify" in bpy.data.objects:
            bpy.data.objects["rigify"].name = char_name + "Rig"
        our_char = bpy.data.objects.get(char_name + "Rig") or rigifyr
    rig_name = our_char.name

    try:
        from setup_wizard.ui.character_settings_utils import stamp_rig_game
        stamp_rig_game(our_char, profile.game_tag, char_name)
    except Exception:
        pass

    if profile.run_hi3_hooks:
        reparent_hi3_orphan_bones(rigifyr, generated_bone_names, target_hip_parent)
    elif profile.reparent_orphan_physics_bones:
        eb = rigifyr.data.edit_bones
        head_parent = eb.get("DEF-spine.006") or eb.get("DEF-head") or eb.get("head")
        spine_parent = eb.get("DEF-spine.002") or eb.get("DEF-spine.001") or target_hip_parent

        # Reparent orphan twist / ribbon / accessory / hair / weapon bones to their DEF deform bones
        for eb_item in eb:
            # Only imported physics bones are orphans to repair. Rigify's unparented
            # MCH-torso.parent is intentional: parenting it to DEF-spine makes the
            # torso depend on the deform spine that the torso itself drives.
            if eb_item.name not in imported_physics_bones:
                continue
            if eb_item.parent is None and eb_item.name not in ['root', 'root.001', 'root.002', 'MCH-root']:
                eb_low = eb_item.name.lower()
                # 1. Head / Face / Hair bones
                if any(k in eb_low for k in ['head', 'face', 'hair', 'ahoge', 'braid', 'bang', 'ponytail', 'pigtail', 'eye', 'springhead']):
                    if head_parent:
                        eb_item.parent = head_parent
                        eb_item.use_connect = False
                        continue
                # 2. Limbs
                if any(k in eb_low for k in ['twist', 'ribbon', 'sleeve', 'cuff', 'part', 'thighrepair', 'bonecalf', 'luarm', 'ruarm', 'calf', 'arm', 'leg', 'knee', 'elbow', 'hips', 'springlcalf', 'springrcalf', 'springlhand', 'springrhand', 'springlthigh', 'springrthigh']):
                    side = '.L' if ('.l' in eb_low or '_l' in eb_low or 'l_' in eb_low or eb_low.endswith('l') or 'left' in eb_low) else '.R'
                    for limb_kw, def_target in [
                        ('elbow', f'DEF-forearm{side}'),
                        ('forearm', f'DEF-forearm{side}'),
                        ('upperarm', f'DEF-upper_arm{side}'),
                        ('luarm', 'DEF-upper_arm.L'),
                        ('ruarm', 'DEF-upper_arm.R'),
                        ('knee', f'DEF-shin{side}'),
                        ('calf', f'DEF-shin{side}'),
                        ('shin', f'DEF-shin{side}'),
                        ('thigh', f'DEF-thigh{side}'),
                    ]:
                        if limb_kw in eb_low and def_target in eb:
                            eb_item.parent = eb[def_target]
                            eb_item.use_connect = False
                            break
                    if eb_item.parent:
                        continue
                # 3. Spine / Chest ribbons / accessories / breasts
                if any(k in eb_low for k in ['spine', 'chest', 'ribbon', 'oppein', 'springspine']):
                    if spine_parent:
                        eb_item.parent = spine_parent
                        eb_item.use_connect = False
                        continue
                # 4. Dress / Skirt / Pelvis
                if any(k in eb_low for k in ['dress', 'skirt', 'waist', 'belt', 'pelvis', 'hip', 'cloth', 'springpelvis']):
                    if target_hip_parent:
                        eb_item.parent = target_hip_parent
                        eb_item.use_connect = False
                        continue
                # Fallback for other orphans: attach to target_hip_parent so they don't float detached
                if target_hip_parent and not eb_item.name.startswith("WGT-"):
                    eb_item.parent = target_hip_parent
                    eb_item.use_connect = False


    bpy.ops.object.mode_set(mode='OBJECT')

    if profile.run_hi3_hooks:
        retarget_hi3_meshes_and_bind_props(our_char, character_mesh_transforms, abadidea)
        align_hi3_head_driver(our_char)
    elif profile.retarget_meshes_after_join:
        # Re-target all mesh Armature modifiers and parents to our_char, and remap vertex groups to DEF-*
        for obj_item in bpy.data.objects:
            if obj_item.type == 'MESH':
                for mod in obj_item.modifiers:
                    if mod.type == 'ARMATURE':
                        mod.object = our_char
                if obj_item.parent and obj_item.parent.type == 'ARMATURE' and obj_item.parent != our_char:
                    obj_item.parent = our_char
                for vg in obj_item.vertex_groups:
                    if vg.name in abadidea:
                        target_def = abadidea[vg.name]
                        if target_def not in obj_item.vertex_groups:
                            vg.name = target_def

    try:
        head_driver_obj = bpy.data.objects.get("Head Driver") or bpy.data.objects.get("Head Origin") or bpy.data.objects.get("Head Direction")
        if head_driver_obj and "Child Of" in head_driver_obj.constraints:
            bpy.context.view_layer.objects.active = head_driver_obj
            bpy.ops.constraint.childof_set_inverse(constraint="Child Of", owner='OBJECT')
    except Exception:
        pass

# POST RIGIFY SCRIPT EXECUTION ----------------->

    # Delete metarig
    bpy.data.objects.remove(bpy.data.objects['metarig'])

    # Moves specified param and it's children into the collection
    def move_into_collection(object,collection,include_children=True):
        
        # Get object
        this_obj = bpy.context.scene.objects.get(object)
        # Never move objects that belong to the 'lights' collection
        if this_obj and any(c.name == "lights" for c in this_obj.users_collection):
            return
        # Get existing collection or make new one
        this_coll = bpy.data.collections.get(collection)
        if not this_coll:
            this_coll = bpy.data.collections.new(collection)
            bpy.context.scene.collection.children.link(this_coll)
            
        # Move object into collection
        if this_obj:
            # Unlink it from all previous collections before moving it to new one
            for coll in this_obj.users_collection:
                coll.objects.unlink(this_obj)
                
            # Move it to our specified collection (This only does the parent obj)
            this_coll.objects.link(this_obj)
            
            if include_children:
                # Now we move the children of this object
                for child_obj in this_obj.children:
                    # Same thing, unlink previous collections
                    for coll in child_obj.users_collection:
                        coll.objects.unlink(child_obj)
                    this_coll.objects.link(child_obj)

    # Automatic code to just loop through and delete excess collections on append - thanks cgpt for regeex
    def merge_duplicate_collections(base_name):
        pattern = re.compile(rf"{re.escape(base_name)}\.\d{{3}}$")  # Matches "base_name.001", "base_name.002", etc.

        # Iterate through collections and find matching ones
        for coll in list(bpy.data.collections):
            if pattern.match(coll.name):
                for obj in list(coll.objects):
                    move_into_collection(obj.name, base_name)

                # Remove the now-empty collection
                bpy.data.collections.remove(coll)
                
    # Move the rig into the char name's collection                        
    move_into_collection(char_name+"Rig",char_name)

    # Let's make a new wgt collection inside the char coll.
    char_coll = bpy.data.collections.get(char_name)
    wgt_coll = bpy.data.collections.new("wgt")
    char_coll.children.link(wgt_coll)

    # Rename our WGT collection and put the metarig into it.
    for coll in bpy.data.collections:
        if coll.name.startswith("WGTS"):
            coll.name = "WG"

    move_into_collection("metarig","wgt")


    # Unlink all inner objects from the old WGT collection. We want them inside the new one.
    for obj in bpy.data.objects:
        if obj.name.startswith("WGT"):
            for coll in obj.users_collection:
                coll.objects.unlink(obj)
            
            wgt_coll.objects.link(obj)
            
    # Remove old unused wgt collection                
    wg_coll = bpy.data.collections.get("WG")
    if wg_coll:
        bpy.data.collections.remove(wg_coll)

    def get_and_rename_empty(empty_name):
        obj = bpy.data.objects.get(empty_name)
        if obj:
            obj.name = f"{empty_name}_{char_name}"
            return obj.name
        return None

    # Obfuscate light driving stuff not needed, keep the main light.        
    new_name = get_and_rename_empty("Face Light Direction")
    if new_name: move_into_collection(new_name,"wgt")
    
    new_name = get_and_rename_empty("Head Driver")
    if new_name: move_into_collection(new_name,"wgt")
    
    new_name = get_and_rename_empty("Main Light Direction")
    if new_name: move_into_collection(new_name,char_name)

    # V3 Shader Support - New empty names
    new_name = get_and_rename_empty("Head Origin")
    if new_name: move_into_collection(new_name,"wgt")
    
    new_name = get_and_rename_empty("Light Direction")
    if new_name: move_into_collection(new_name,char_name)

    bpy.data.collections["wgt"].hide_select = True
    bpy.data.collections["wgt"].hide_viewport = True
    bpy.data.collections["wgt"].hide_render = True

    new_name = get_and_rename_empty("Head Forward")
    if new_name: move_into_collection(new_name, "wgt")
    
    new_name = get_and_rename_empty("Head Up")
    if new_name: move_into_collection(new_name, "wgt")


    # remove lighting colls - also move the RGB wheels into the rig obj
    lighting_panel_rig_obj = bpy.data.objects.get(
        LightingPanelNames.Objects.LIGHTING_PANEL
    )
    if lighting_panel_rig_obj:
        to_del_coll = bpy.data.collections.get(
            LightingPanelNames.Collections.WIDGET_COLLECTION
        )
        if to_del_coll:
            for obj in to_del_coll.objects:
                move_into_collection(obj.name, "wgt")
        to_del_coll = bpy.data.collections.get(LightingPanelNames.Collections.PICKER)
        if to_del_coll:
            for obj in to_del_coll.objects:
                move_into_collection(obj.name, "wgt")
        to_del_coll = bpy.data.collections.get(LightingPanelNames.Collections.WHEEL)
        if to_del_coll:
            for obj in to_del_coll.objects:
                move_into_collection(obj.name, char_name)
        # DO NOT INCLUDE CHILDREN. This will cause ColorPickers to be moved into the rig object.
        move_into_collection(
            LightingPanelNames.Objects.LIGHTING_PANEL, char_name, include_children=False
        )
        l_coll = bpy.data.collections.get(LightingPanelNames.Collections.LIGHTING_PANEL)
        if l_coll:
            bpy.data.collections.remove(l_coll, do_unlink=True)

    # If default collection exists and is empty, get rid of it.
    camera_coll = bpy.data.collections.get("Collection")
    if camera_coll and len(camera_coll.objects) == 0 and len(camera_coll.children) == 0:
        bpy.data.collections.remove(camera_coll, do_unlink=True)

    layer_collection = bpy.context.view_layer.layer_collection
    layerColl = searchForLayerCollection(layer_collection, "wgt")
    bpy.context.view_layer.active_layer_collection = layerColl

    layerColl.exclude = True

    # NOTE: no aislar WGTS aquí (como en HSR): el inverse del Head Driver y el
    # código posterior (appends wgt.00X, sliders) necesitan los objetos visibles.
    # El barrido final al cierre de rig_character consolida todo en WGTS_<Char>.

    # Make our lives easier, display the bones as sticks and make sure we can view from front.    
    if original_name in bpy.data.armatures:
        bpy.data.armatures[original_name].display_type = 'STICK'
    elif our_char and hasattr(our_char, 'data'):
        our_char.data.display_type = 'STICK'
    if (char_name + "Rig") in bpy.data.objects:
        bpy.data.objects[char_name + "Rig"].show_in_front = True

    # Going into pose mode with our character selected.
    bpy.ops.object.select_all(action='DESELECT')
    our_char =  bpy.data.objects.get(char_name+"Rig")
    if our_char:
        our_char.select_set(True)
        bpy.context.view_layer.objects.active = our_char
        
        bpy.ops.object.mode_set(mode='POSE')

    # Function to automatically move a bone (if it exists) to the specified bone layer. pass in num+1 than layer desired.        
    def move_bone(bone_name,to_layers):
        armature =  bpy.context.active_object
        armature_data = armature.data
        
        if bone_name in armature_data.bones:
            bone = armature_data.bones[bone_name]
            
            for i in range(32):
                bone.layers[i] = False
            
            to_layers = [to_layers] if isinstance(to_layers, int) else to_layers
            
            for layer in to_layers:
                bone.layers[layer] = True
                print("enabling layer: " + str(layer) + " for " + bone_name)
            


    if not is_version_4:
        # Put away every other bone to the physics layer (22)
        for bone in bpy.context.active_object.data.bones:
            if bone.layers[0]:  # Check if the bone is on layer face
                move_bone(bone.name, 25)  # Move the bone to layer 23
            
    # Let's append our root_shape custom bones
    path_to_file = file_path + "/Collection"

    # Bring in our collections: root shapes and the eye rig

    bpy.ops.wm.append(filename='append_Root', directory=path_to_file)

    before_eye_append = {o.as_pointer() for o in bpy.data.objects} if profile.use_hi3_eye_rig else set()
    bpy.ops.wm.append(filename='append_Eyes', directory=path_to_file)
    _hi3_eye_rig_obj = (
        next(
            (
                o
                for o in bpy.data.objects
                if o.as_pointer() not in before_eye_append
                and o.type == 'ARMATURE'
                and all(n in o.data.bones for n in ('eyetrack', 'eyetrack_L', 'eyetrack_R'))
            ),
            None,
        )
        if profile.use_hi3_eye_rig
        else None
    )
    
    bpy.ops.wm.append(filename='append_Pelvis', directory=path_to_file)
    
    bpy.ops.wm.append(filename='append_Foot', directory=path_to_file)
    
    bpy.ops.wm.append(filename='append_Hand', directory=path_to_file)
    
    bpy.ops.wm.append(filename='append_Props', directory=path_to_file)

    this_obj = our_char if (our_char and our_char.type == 'ARMATURE') else None
    if not this_obj:
        for obj in bpy.data.objects:
            if obj.type == 'ARMATURE' and ("Rig" in obj.name or obj.name.startswith("RIG-")):
                this_obj = obj
                break
    if not this_obj and rigifyr and getattr(rigifyr, 'type', '') == 'ARMATURE':
        this_obj = rigifyr

    if this_obj and this_obj.pose and "root" in this_obj.pose.bones and "root plate.002" in bpy.data.objects:
        this_obj.pose.bones["root"].custom_shape = bpy.data.objects["root plate.002"]
        this_obj.pose.bones["root"].use_custom_shape_bone_size = False
    
    this_obj.pose.bones["head"].custom_shape_scale_xyz = (1.25, 1.25, 1.25)
    this_obj.pose.bones["head"].custom_shape = bpy.data.objects["neck"]
    this_obj.pose.bones["head"].custom_shape_translation = (0.0,0.255,0.0)
    this_obj.pose.bones["head"].custom_shape_rotation_euler[0] = 1.5708
    this_obj.pose.bones["head"].use_custom_shape_bone_size = False
    
    this_obj.pose.bones["neck"].use_custom_shape_bone_size = False
    this_obj.pose.bones["neck"].custom_shape = bpy.data.objects["neck"]
    this_obj.pose.bones["neck"].custom_shape_scale_xyz = (1,1,1)
    this_obj.pose.bones["neck"].custom_shape_translation = (0.0,0.035,0.007)
    this_obj.pose.bones["neck"].custom_shape_rotation_euler[0] = 1.5708
    
    this_obj.pose.bones["foot_ik.L"].use_custom_shape_bone_size = False
    this_obj.pose.bones["foot_ik.R"].use_custom_shape_bone_size = False
    this_obj.pose.bones["foot_ik.L"].custom_shape = bpy.data.objects["foot1"]
    this_obj.pose.bones["foot_ik.R"].custom_shape = bpy.data.objects["foot1"]

    try:
        primo_joint = bpy.data.objects["primo-joint"]
        this_obj.pose.bones["thigh_ik_target.L"].custom_shape = primo_joint
        this_obj.pose.bones["thigh_ik_target.R"].custom_shape = primo_joint
        this_obj.pose.bones["upper_arm_ik_target.R"].custom_shape = primo_joint
        this_obj.pose.bones["upper_arm_ik_target.L"].custom_shape = primo_joint
    except KeyError:
        pass

    this_obj.pose.bones["thigh_ik_target.L"].custom_shape_scale_xyz[0] = 0.75
    this_obj.pose.bones["thigh_ik_target.L"].custom_shape_scale_xyz[1] = 0.75
    this_obj.pose.bones["thigh_ik_target.L"].custom_shape_scale_xyz[2] = 0.75
    this_obj.pose.bones["thigh_ik_target.R"].custom_shape_scale_xyz[0] = 0.75
    this_obj.pose.bones["thigh_ik_target.R"].custom_shape_scale_xyz[1] = 0.75
    this_obj.pose.bones["thigh_ik_target.R"].custom_shape_scale_xyz[2] = 0.75

    this_obj.pose.bones["torso"].custom_shape = bpy.data.objects["pelvis2"]
    this_obj.pose.bones["torso"].use_custom_shape_bone_size = False
  
    this_obj.pose.bones["hips"].custom_shape = bpy.data.objects["hips"]
    this_obj.pose.bones["hips"].custom_shape_scale_xyz = (1,1,1)
    this_obj.pose.bones["hips"].custom_shape_translation = (0.0,-0.04,0.044)
    this_obj.pose.bones["hips"].custom_shape_rotation_euler[0] = 1.309
    this_obj.pose.bones["hips"].use_custom_shape_bone_size = False
    
    this_obj.pose.bones["chest"].custom_shape = bpy.data.objects["chest"]
    this_obj.pose.bones["chest"].custom_shape_scale_xyz = (0.6,0.6,0.6)
    this_obj.pose.bones["chest"].custom_shape_translation = (0.0,0.18,0.0)
    this_obj.pose.bones["chest"].custom_shape_rotation_euler[0] = 1.5708
    this_obj.pose.bones["chest"].use_custom_shape_bone_size = False
    
    this_obj.pose.bones["shoulder.L"].custom_shape_scale_xyz = (1.6,1.6,1.6)
    this_obj.pose.bones["shoulder.R"].custom_shape_scale_xyz = (1.6,1.6,1.6)

    this_obj.pose.bones["foot_heel_ik.L"].custom_shape_translation = (0.0,0.0,0.0)
    this_obj.pose.bones["foot_heel_ik.R"].custom_shape_translation = (0.0,0.0,0.0)

    this_obj.pose.bones["foot_spin_ik.R"].custom_shape_translation = (0.0,-0.05,0.02)
    this_obj.pose.bones["foot_spin_ik.L"].custom_shape_translation = (0.0,-0.05,0.02)

    this_obj.pose.bones["toe_ik.L"].custom_shape_translation = (0.0,0.06,0.00)
    this_obj.pose.bones["toe_ik.R"].custom_shape_translation = (0.0,0.06,0.00)
    this_obj.pose.bones["toe_ik.L"].custom_shape_scale_xyz = (0.781,0.781,0.350)
    this_obj.pose.bones["toe_ik.R"].custom_shape_scale_xyz = (0.781,0.781,0.350)

    this_obj.pose.bones["hand_ik.R"].use_custom_shape_bone_size = False
    this_obj.pose.bones["hand_ik.R"].custom_shape = bpy.data.objects["wrist"]
    
    this_obj.pose.bones["hand_ik.L"].use_custom_shape_bone_size = False
    this_obj.pose.bones["hand_ik.L"].custom_shape = bpy.data.objects["wrist"]

    this_obj.pose.bones["palm.L"].custom_shape_scale_xyz = (1.2,1.2,1.2)
    this_obj.pose.bones["palm.R"].custom_shape_scale_xyz = (1.2,1.2,1.2)
    

    # Merge the armatures; go into object mode and make sure nothing is selected
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')

    # Select lighting panel armature
    lighting_panel_rig_obj = bpy.data.objects.get(
        LightingPanelNames.Objects.LIGHTING_PANEL
    )
    if lighting_panel_rig_obj:
        lighting_panel_rig_obj.select_set(True)

    if profile.use_hi3_eye_rig:
        eye_rig_obj = _hi3_eye_rig_obj or bpy.data.objects.get("eyerig")
        eye_control_shapes = {
            name: eye_rig_obj.pose.bones[name].custom_shape
            for name in ("eyetrack", "eyetrack_L", "eyetrack_R")
            if eye_rig_obj and name in eye_rig_obj.pose.bones
        }
        if eye_rig_obj:
            eye_rig_obj.select_set(True)
    else:
        # Remove eyerig from RootShape.blend (eye tracking is provided by Isaac FaceRig)
        eye_rig_obj = bpy.data.objects.get("eyerig")
        if eye_rig_obj:
            bpy.data.objects.remove(eye_rig_obj, do_unlink=True)
    
    # Select root rig    
    root_rig_obj = bpy.data.objects.get("rootrig")
    if root_rig_obj:
        root_rig_obj.select_set(True)
        
    # Select pelvis rig    
    pelvis_rig_obj = bpy.data.objects.get("pelvisrig")
    if pelvis_rig_obj:
        pelvis_rig_obj.select_set(True)
        
    # Select foot L rig    
    foot_l_rig_obj = bpy.data.objects.get("footrig-L")
    if foot_l_rig_obj:
        foot_l_rig_obj.select_set(True)
        
    # Select foot R rig    
    foot_r_rig_obj = bpy.data.objects.get("footrig-R")
    if foot_r_rig_obj:
        foot_r_rig_obj.select_set(True)
        
    # Select hand R rig    
    hand_r_rig_obj = bpy.data.objects.get("handrig-R")
    if hand_r_rig_obj:
        hand_r_rig_obj.select_set(True)
        
    # Select hand L rig    
    hand_l_rig_obj = bpy.data.objects.get("handrig-L")
    if hand_l_rig_obj:
        hand_l_rig_obj.select_set(True)
        
    # Select prop rig   
    prop_rig_obj = bpy.data.objects.get("prop-rig")
    if prop_rig_obj:
        prop_rig_obj.select_set(True)
            
    # Select char armature
    if our_char:
        our_char.select_set(True)

    if profile.use_hi3_eye_rig and our_char:
        bpy.context.view_layer.objects.active = our_char
    # Join them
    bpy.ops.object.join()
    if profile.use_hi3_eye_rig:
        collapse_hi3_eye_aliases(our_char, character_mesh_transforms)
     
    # We want to save all the VG names here, perhaps we can use them to identify weighted def bones.  
    bpy.context.view_layer.objects.active = bpy.data.objects.get("Body")    
    try:
        vertex_groups_list = [vg.name for vg in bpy.context.object.vertex_groups]
    except:
        vertex_groups_list = []
    bpy.context.view_layer.objects.active = head_bone_arm_target
    
    # Get the intersection point of a line with a perpendicular plane
    def project_line_in_space(points1, points2, axis):
        x1, y1, z1 = points1
        x2, y2, z2 = points2

        m = (y2 - y1) / (x2 - x1) if (x2 - x1) != 0 else None
        b = y1 - m * x1 if m is not None else None

        if m is None:
            return None

        # Intersection point
        intersection_x = axis
        intersection_y = m * intersection_x + b
        intersection_z = z1 + (intersection_y - y1) * (z2 - z1) / (y2 - y1)

        intersection_point = (intersection_x, intersection_y, intersection_z)
        return intersection_point

    # Select the object then access it's rig (its obj data)
    ob = bpy.data.objects[char_name+"Rig"]
    armature = ob.data

    # In edit mode, set parent bones.
    bpy.ops.object.mode_set(mode='EDIT')
    if profile.post_rigify_finger_roll_offset:
        for finger in armature.edit_bones:
            if re.match(r'^(?:ORG-|DEF-|MCH-)?(?:f_(?:index|middle|ring|pinky)|thumb)\.', finger.name):
                finger.roll += profile.post_rigify_finger_roll_offset
    head_b = armature.edit_bones.get('head')
    head_z = head_b.head.z if head_b else 1.45

    # Ensure plate-settings control bone above head (settings gear bone)
    if 'PROPERTIES' in armature.edit_bones:
        armature.edit_bones.remove(armature.edit_bones['PROPERTIES'])

    if 'plate-settings' not in armature.edit_bones:
        plate_settings_bone = armature.edit_bones.new('plate-settings')
    else:
        plate_settings_bone = armature.edit_bones['plate-settings']
    head_b = armature.edit_bones.get('head')
    if head_b:
        plate_settings_bone.parent = head_b
    if armature.edit_bones.get(LightingPanelNames.Bones.LIGHTING_PANEL):
        armature.edit_bones[LightingPanelNames.Bones.LIGHTING_PANEL].parent = armature.edit_bones['head']
    
    plate_settings_bone.head = Vector((0.0, 0.0, head_z + 0.35))
    plate_settings_bone.tail = Vector((0.0, 0.0, head_z + 0.45))
    plate_settings_bone.roll = 0
    
    # While here, set inherit scales as needed.
    armature.edit_bones['upper_arm_parent.L'].inherit_scale="NONE"
    armature.edit_bones['upper_arm_parent.R'].inherit_scale="NONE"
    armature.edit_bones['thigh_parent.L'].inherit_scale="NONE"
    armature.edit_bones['thigh_parent.R'].inherit_scale="NONE"
    armature.edit_bones['torso-outer'].inherit_scale="AVERAGE"
    armature.edit_bones['torso-inner'].inherit_scale="FULL"
    armature.edit_bones['torso'].inherit_scale="FULL"
    # fix the bad rolls of the torso bone
    armature.edit_bones['torso'].roll = 0
    armature.edit_bones['torso-inner'].roll = 0
    armature.edit_bones['torso-outer'].roll = 0
    
    armature.edit_bones['forearm_tweak-pin.R'].inherit_scale="AVERAGE"
    armature.edit_bones['forearm_tweak-pin.L'].inherit_scale="AVERAGE"
    armature.edit_bones['shin_tweak-pin.L'].inherit_scale="AVERAGE"
    armature.edit_bones['shin_tweak-pin.R'].inherit_scale="AVERAGE"
    armature.edit_bones['hand-ik-L'].inherit_scale="AVERAGE"
    armature.edit_bones['hand-ik-R'].inherit_scale="AVERAGE"
    armature.edit_bones['hand_ik.L'].inherit_scale="FULL"
    armature.edit_bones['hand_ik.R'].inherit_scale="FULL"
           
    # Fixing Foot spin bone pos for chars with generated feet bones.
    if not toe_bones_exist:
        armature.edit_bones['foot_spin_ik.L'].head.z = 0
        armature.edit_bones['foot_spin_ik.L'].tail.z = 0
        
        armature.edit_bones['foot_spin_ik.R'].head.z = 0
        armature.edit_bones['foot_spin_ik.R'].tail.z = 0
    
    # SET RELATIONSHIPS as needed after bringing in new bones  
    if 'root' in armature.edit_bones and 'root-inner' in armature.edit_bones:
        armature.edit_bones['root'].parent = armature.edit_bones['root-inner']
    
    armature.edit_bones['torso-outer'].parent = armature.edit_bones['MCH-torso.parent']
    armature.edit_bones['torso'].parent = armature.edit_bones['torso-inner']
    armature.edit_bones['torso_pivot.002'].parent = armature.edit_bones['torso']
    armature.edit_bones['hips'].parent = armature.edit_bones['MCH-torso_pivot.002']
    armature.edit_bones['chest'].parent = armature.edit_bones['MCH-torso_pivot.002']
    armature.edit_bones['MCH-spine.001'].parent = armature.edit_bones['MCH-torso_pivot.002']
    armature.edit_bones['MCH-spine.002'].parent = armature.edit_bones['MCH-torso_pivot.002']
    
    armature.edit_bones['ik-pivot-L'].parent = armature.edit_bones['foot_ik.L']    
    armature.edit_bones['ik-pivot-R'].parent = armature.edit_bones['foot_ik.R']    
    armature.edit_bones['foot_spin_ik.L'].parent = armature.edit_bones['ik-target-L']    
    armature.edit_bones['foot_spin_ik.R'].parent = armature.edit_bones['ik-target-R']   

    armature.edit_bones['hand-ik-L'].parent = armature.edit_bones['MCH-hand_ik.parent.L']    
    armature.edit_bones['hand-ik-R'].parent = armature.edit_bones['MCH-hand_ik.parent.R']    
    armature.edit_bones['hand_ik.L'].parent = armature.edit_bones['mch-hand-ik-pivot-L']
    armature.edit_bones['hand_ik.R'].parent = armature.edit_bones['mch-hand-ik-pivot-R']    
    armature.edit_bones['mch-hand-ik-wrist-L'].parent = armature.edit_bones['hand_ik.L']    
    armature.edit_bones['mch-hand-ik-wrist-R'].parent = armature.edit_bones['hand_ik.R']    
    armature.edit_bones['MCH-upper_arm_ik_target.L'].parent = armature.edit_bones['mch-hand-ik-wrist-L']    
    armature.edit_bones['MCH-upper_arm_ik_target.R'].parent = armature.edit_bones['mch-hand-ik-wrist-R']
    
    # Shoulders setup (matching Miyabi reference rig):
    # shoulder.L and shoulder.R are parented directly to chest/spine with NO damped track / follow constraints
    spine03 = armature.edit_bones.get('ORG-spine.003') or armature.edit_bones.get('chest') or armature.edit_bones.get('spine_fk.003')
    if spine03:
        if 'shoulder.L' in armature.edit_bones:
            armature.edit_bones['shoulder.L'].parent = spine03
        if 'shoulder.R' in armature.edit_bones:
            armature.edit_bones['shoulder.R'].parent = spine03

    # Remove any unwanted shoulder driver / follow helper bones so shoulders are clean and free (like Miyabi)
    for sb in ['shoulder_driver.L', 'shoulder_driver.R', 'MCH-shoulder_follow.L', 'MCH-shoulder_follow.R']:
        if sb in armature.edit_bones:
            armature.edit_bones.remove(armature.edit_bones[sb])

    # Chain sequential tail bones (e.g. Skn_Tail_01 -> 02 -> 03 ...)
    # In raw game FBX, all tail bones are often flatly parented to spine/root,
    # so rotating a parent tail bone did not rotate its children.
    # We chain them hierarchically so rotating any parent bone rotates all child
    # bones down the tail smoothly without kinks.
    # import re
    tail_groups = {}
    for eb in armature.edit_bones:
        b_low = eb.name.lower()
        if "tail" in b_low and not any(k in b_low for k in ["pendant", "hook", "mch-", "org-", "def-", "ctrl-", "ik"]):
            m = re.match(r'^(.*?[_\-\.\s]?)(?:0*(\d+))$', eb.name)
            if m:
                pfx, num_str = m.group(1), m.group(2)
                tail_groups.setdefault(pfx.lower(), []).append((int(num_str), eb.name))

    for pfx, num_names in tail_groups.items():
        if len(num_names) >= 2:
            num_names.sort(key=lambda x: x[0])
            for i in range(1, len(num_names)):
                prev_name = num_names[i - 1][1]
                curr_name = num_names[i][1]
                prev_eb = armature.edit_bones.get(prev_name)
                curr_eb = armature.edit_bones.get(curr_name)
                if prev_eb and curr_eb:
                    if curr_eb.parent != prev_eb:
                        curr_eb.parent = prev_eb
                        curr_eb.use_connect = False
                        print(f"[TAIL CHAIN] Chained {curr_name} -> parent: {prev_name}")

    # Weapon / Prop bones setup in Edit Mode:
    # 1. Detect weapon bones (prop1, prop2, bip001 prop, weapon, equip, etc.)
    #    CRITICAL: EXCLUDE weaponbox or box (these are back/spine bones, NOT hand weapons)
    #    CRITICAL: EXCLUDE clothing / body / accessory false positives (e.g. skirtBow, bowknot, elbow, etc.)
    #    NOTE: bare "bow" names are NEVER weapons in HSR exports — they are hair bows,
    #    bowties and bow tiles parented under hair/tie joints (e.g. Cerydra's Bow_L_00_JNT
    #    under hairBackBM_00_JNT). Real bow weapons always carry an explicit weapon/prop/
    #    equip marker, so there is intentionally NO bare-bow fallback here: matching "bow"
    #    attached accessory subtrees to prop.L/prop.R and stretched the rig (see Cerydra).
    #    CRITICAL: Recursively collect ALL children / descendants of weapon bones (e.g. umbrellaBase, umbrellaTop under Weapon_All_JNT)
    # 2. Unparent weapon roots from DEF-hand / hand bones
    # 3. Snap prop.L / prop.R to weapon root or hand
    # 4. Parent weapon roots to prop.L / prop.R
    # 5. Parent prop.L / prop.R to root
    non_weapon_keywords = [
        "skirt", "hair", "dress", "cloth", "ribbon", "bowknot", "knot", "tie",
        "flower", "body", "elbow", "chest", "spine", "sleeve", "pant", "belt",
        "cape", "coat", "tail", "face", "head", "neck", "leg", "arm", "hand",
        "finger", "toe", "foot", "shoulder", "collar"
    ]

    weapon_keywords = [
        "weapon_all_jnt", "weapon", "prop1", "prop2", "bip001 prop", "equip",
        "sword", "lance", "gun", "staff", "dagger", "scroll", "shield", "scythe",
        "umbrella", "garape", "grape"
    ]

    initial_weapon_bones = []
    for b in armature.edit_bones:
        b_low = b.name.lower()
        if "box" in b_low or "weaponbox" in b_low:
            continue
        if b.name in ["prop.L", "prop.R"]:
            continue
        if b.name.startswith("MCH-") or b.name.startswith("ORG-") or b.name.startswith("DEF-"):
            continue

        # Explicit weapon indicators that override non-weapon filters (unless it's an elbow/body bone)
        is_explicit_weapon = (
            b_low.startswith(("weapon", "prop1", "prop2", "equip"))
            or "_weapon_" in b_low
            or "weapon_" in b_low
            or "_weapon" in b_low
            or "_wpn_" in b_low
            or "bip001 prop" in b_low
            or ("prop_" in b_low and "parent" not in b_low)
            or ("_prop" in b_low and "parent" not in b_low)
        )

        if not is_explicit_weapon:
            if any(nw in b_low for nw in non_weapon_keywords):
                continue

        is_weapon = (
            is_explicit_weapon
            or any(k in b_low for k in weapon_keywords)
            or ("prop" in b_low and "parent" not in b_low)
        )

        if is_weapon:
            initial_weapon_bones.append(b)

    # Check if scene has a Weapon or Equip mesh object and include its vertex group bones
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and any(k in obj.name.lower() for k in ["weapon", "equip"]):
            for vg in obj.vertex_groups:
                eb = armature.edit_bones.get(vg.name)
                if eb and eb not in initial_weapon_bones:
                    eb_low = eb.name.lower()
                    if not any(ex in eb_low for ex in ["hand", "root", "spine", "head", "neck", "arm", "leg"]):
                        if eb.name not in ["prop.L", "prop.R"] and not eb.name.startswith(("MCH-", "ORG-", "DEF-")):
                            initial_weapon_bones.append(eb)

    # Recursively collect ALL children and descendants of every detected weapon bone
    weapon_bones_set = set(initial_weapon_bones)
    def collect_descendants(eb):
        for child in eb.children:
            if child.name in ["prop.L", "prop.R"] or child.name.startswith(("MCH-", "ORG-", "DEF-")):
                continue
            c_low = child.name.lower()
            if "box" in c_low or "weaponbox" in c_low:
                continue
            if child not in weapon_bones_set:
                weapon_bones_set.add(child)
                collect_descendants(child)

    for wb in initial_weapon_bones:
        collect_descendants(wb)

    raw_weapon_bones = list(weapon_bones_set)
    if profile.run_hi3_hooks:
        raw_weapon_bones = filter_hi3_dummy_weapon_bones(ob, raw_weapon_bones)
    print(f"[HNA RIG] Detected {len(raw_weapon_bones)} weapon bones: {[b.name for b in raw_weapon_bones]}")

    def get_weapon_roots(b_list):
        roots = []
        for b in b_list:
            if not b.parent or b.parent not in b_list:
                roots.append(b)
        return roots

    all_roots = get_weapon_roots(raw_weapon_bones)

    roots_L = []
    roots_R = []
    for r in all_roots:
        r_low = r.name.lower()
        p_name = r.parent.name.lower() if r.parent else ""

        is_left = (
            "prop2" in r_low or ".l" in r_low or "_l" in r_low or "left" in r_low
            or "hand.l" in p_name or "l hand" in p_name or ".l" in p_name or "_l" in p_name or "left" in p_name
            or r.head.x > 0.02
        )
        is_right = (
            "prop1" in r_low or ".r" in r_low or "_r" in r_low or "right" in r_low
            or "hand.r" in p_name or "r hand" in p_name or ".r" in p_name or "_r" in p_name or "right" in p_name
            or r.head.x < -0.02
        )

        if ("prop2" in r_low or ".l" in r_low or "hand.l" in p_name or "l hand" in p_name) and not ("prop1" in r_low or ".r" in r_low):
            roots_L.append(r)
        elif ("prop1" in r_low or ".r" in r_low or "hand.r" in p_name or "r hand" in p_name) and not ("prop2" in r_low or ".l" in r_low):
            roots_R.append(r)
        elif is_left and not is_right:
            roots_L.append(r)
        elif is_right and not is_left:
            roots_R.append(r)
        elif r.head.x > 0.02:
            roots_L.append(r)
        elif r.head.x < -0.02:
            roots_R.append(r)
        else:
            # Centered weapon (abs(head.x) <= 0.02) -> Default to dominant Right hand (prop.R)
            if not roots_R:
                roots_R.append(r)
            else:
                roots_L.append(r)

    # Master root bone to parent props to - prioritize root (renamed to root.002) so weapons follow root.002
    root_master = (
        armature.edit_bones.get("root")
        or armature.edit_bones.get("root.002")
        or armature.edit_bones.get("root-inner")
        or armature.edit_bones.get("root.001")
        or armature.edit_bones.get("root-outer")
    )

    # Disconnect weapon root bones from hard-parented hand bones so moving hand doesn't move weapon unless constrained
    for rwb in roots_L + roots_R:
        if rwb.parent and ("hand" in rwb.parent.name.lower() or "wrist" in rwb.parent.name.lower()):
            rwb.parent = None

    # Handle prop.L
    eb_prop_l = armature.edit_bones.get("prop.L")
    if eb_prop_l:
        if roots_L:
            primary_w_l = roots_L[0]
            eb_prop_l.head = primary_w_l.head.copy()
            eb_prop_l.tail = primary_w_l.tail.copy()
            eb_prop_l.roll = primary_w_l.roll
            for rwb in roots_L:
                rwb.parent = eb_prop_l
            if root_master:
                eb_prop_l.parent = root_master
            eb_prop_l.inherit_scale = "FULL"
        else:
            # No weapon for left hand: remove unused prop.L to avoid confusion
            armature.edit_bones.remove(eb_prop_l)
            print("[HNA RIG] No left-hand weapon detected: removed unused 'prop.L'")

    # Handle prop.R
    eb_prop_r = armature.edit_bones.get("prop.R")
    if eb_prop_r:
        if roots_R:
            primary_w_r = roots_R[0]
            eb_prop_r.head = primary_w_r.head.copy()
            eb_prop_r.tail = primary_w_r.tail.copy()
            eb_prop_r.roll = primary_w_r.roll
            for rwb in roots_R:
                rwb.parent = eb_prop_r
            if root_master:
                eb_prop_r.parent = root_master
            eb_prop_r.inherit_scale = "FULL"
        else:
            # No weapon for right hand: remove unused prop.R to avoid confusion
            armature.edit_bones.remove(eb_prop_r)
            print("[HNA RIG] No right-hand weapon detected: removed unused 'prop.R'")

    detected_weapon_bone_names = [b.name for b in raw_weapon_bones]

    # Tail chains are pure hierarchical FK chains (see tail_groups above).
    # Tail IK and flexibility controls are omitted so tails operate smoothly as FK without dependency cycles.
    tail_ik_info = []

    # RENAME imported bones (Genshin 3-tier root: root=Master, root.001=Offset, root.002=Rigify internal)
    rename_bones_list = list(STANDARD_RENAME_BONES_LIST)

        # TORSO POS fixing
    # armature.edit_bones['torso'].roll = -1.5708
    torso_head_pos = armature.edit_bones['torso'].head.copy()
    torso_tail_pos = armature.edit_bones['torso'].tail.copy()
    
    armature.edit_bones['torso-inner'].head = torso_head_pos
    armature.edit_bones['torso-inner'].tail = torso_tail_pos
    armature.edit_bones['torso-inner'].tail.y += 0.05
    
    armature.edit_bones['torso-outer'].head = torso_head_pos
    armature.edit_bones['torso-outer'].tail = torso_tail_pos
    armature.edit_bones['torso-outer'].tail.y += 0.1
    
    armature.edit_bones['torso_pivot.002'].head = torso_head_pos
    armature.edit_bones['torso_pivot.002'].tail = torso_tail_pos
    
    armature.edit_bones['MCH-torso_pivot.002'].head = torso_head_pos
    armature.edit_bones['MCH-torso_pivot.002'].tail = torso_tail_pos
    armature.edit_bones['MCH-torso_pivot.002'].length -= 0.09
    
    # FOOT POS fixing: Remember to use old bone names pre renaming
    foot_L_z_diff = armature.edit_bones['foot_ik.L'].tail.z - armature.edit_bones['foot_spin_ik.L'].tail.z
    foot_R_z_diff = armature.edit_bones['foot_ik.R'].tail.z - armature.edit_bones['foot_spin_ik.R'].tail.z
       
    armature.edit_bones['ik-sub-pivot-L'].head = armature.edit_bones['foot_ik.L'].head.copy()
    armature.edit_bones['ik-sub-pivot-L'].tail = armature.edit_bones['foot_ik.L'].tail.copy()
    
    armature.edit_bones['ik-sub-pivot-R'].head = armature.edit_bones['foot_ik.R'].head.copy()
    armature.edit_bones['ik-sub-pivot-R'].tail = armature.edit_bones['foot_ik.R'].tail.copy()
    
    # Foot-roll pivots follow the generated MCH heel. If the metarig heel was
    # unscaled (cm vs m), the MCH heel can sit ~10m away; re-anchor it near
    # foot_ik while PRESERVING its head->tail vector and roll. Rebuilding the
    # pivots as Y-only/zero-length bones destroys their orientation and pitches
    # the feet toward the floor (seen on Cyrene), so plain head+tail+roll
    # copies are used, as in the pre-fix code.
    for side in ('L', 'R'):
        mch_heel = f'MCH-heel.02_roll2.{side}'
        foot_ik = f'foot_ik.{side}'
        ik_pivot = f'ik-pivot-{side}'
        mch_pivot = f'mch-ik-pivot-{side}'
        if mch_heel in armature.edit_bones and foot_ik in armature.edit_bones:
            mch_b = armature.edit_bones[mch_heel]
            orig_head = mch_b.head.copy()
            orig_tail = mch_b.tail.copy()
            orig_vec = orig_tail - orig_head
            f_pos = armature.edit_bones[foot_ik].head.copy()
            if (orig_head - f_pos).length > 0.5:
                if (orig_head / 100.0 - f_pos).length < 0.5:
                    # Pure cm->m scale: scale both ends, keep vector/roll.
                    mch_b.head = orig_head / 100.0
                    mch_b.tail = orig_tail / 100.0
                else:
                    # Translate to anatomical heel, keeping orientation/roll.
                    # Rear = opposite of ankle->ball/toe direction (HSR toes
                    # point -Y, so heel sits at +Y from the ankle).
                    toe_ik = f'toe_ik.{side}'
                    spin_ik = f'foot_spin_ik.{side}'
                    anchor_y = f_pos.y + 0.06
                    ref_y = None
                    if spin_ik in armature.edit_bones:
                        ref_y = armature.edit_bones[spin_ik].head.y
                    elif toe_ik in armature.edit_bones:
                        ref_y = armature.edit_bones[toe_ik].head.y
                    if ref_y is not None and abs(ref_y - f_pos.y) > 1e-5:
                        anchor_y = f_pos.y + (0.06 if (ref_y - f_pos.y) < 0 else -0.06)
                    if profile.use_hi3_foot_toe_geometry:
                        sole_z = f_pos.z
                        if spin_ik in armature.edit_bones:
                            sole_z = armature.edit_bones[spin_ik].head.z
                        elif toe_ik in armature.edit_bones:
                            sole_z = armature.edit_bones[toe_ik].head.z
                        else:
                            sole_z = armature.edit_bones[foot_ik].tail.z
                        h_pos = Vector((f_pos.x, anchor_y, sole_z))
                    else:
                        h_pos = Vector((f_pos.x, anchor_y, 0.0))
                    offset = h_pos - orig_head
                    if orig_vec.length < 1e-5:
                        # Degenerate source: fall back to lateral heel vector.
                        half_w = 0.04 * (1.0 if side == 'L' else -1.0)
                        mch_b.head = h_pos.copy()
                        mch_b.tail = h_pos + Vector((-2.0 * half_w, 0.0, 0.0))
                    else:
                        mch_b.head = h_pos.copy()
                        mch_b.tail = orig_tail + offset
            if ik_pivot in armature.edit_bones:
                armature.edit_bones[ik_pivot].head = armature.edit_bones[mch_heel].head.copy()
                armature.edit_bones[ik_pivot].tail = armature.edit_bones[mch_heel].tail.copy()
                armature.edit_bones[ik_pivot].roll = armature.edit_bones[mch_heel].roll
                armature.edit_bones[ik_pivot].tail.y += 0.05
            if mch_pivot in armature.edit_bones:
                armature.edit_bones[mch_pivot].head = armature.edit_bones[mch_heel].head.copy()
                armature.edit_bones[mch_pivot].tail = armature.edit_bones[mch_heel].tail.copy()
                armature.edit_bones[mch_pivot].roll = armature.edit_bones[mch_heel].roll
    
    armature.edit_bones['ik-target-L'].head = armature.edit_bones['foot_tweak.L'].head.copy()
    armature.edit_bones['ik-target-L'].tail = armature.edit_bones['foot_tweak.L'].tail.copy()
    
    armature.edit_bones['ik-target-R'].head = armature.edit_bones['foot_tweak.R'].head.copy()
    armature.edit_bones['ik-target-R'].tail = armature.edit_bones['foot_tweak.R'].tail.copy()

    # HEEL: move foot_heel_ik back to the anatomical heel like Miyabi Foot_Roll.
    # Minimal/safe: only translate the control (orientation, parent and MCH
    # constraints untouched, widget shape untouched), so rest pose cannot deform:
    # the MCH chain copies heel LOCAL rotation only, and it stays zero at rest.
    for _side in ('.L', '.R'):
        _heel = f'foot_heel_ik{_side}'
        _foot_ik = f'foot_ik{_side}'
        _spin = f'foot_spin_ik{_side}'
        if _heel in armature.edit_bones and _foot_ik in armature.edit_bones:
            try:
                _hb = armature.edit_bones[_heel]
                _ankle = armature.edit_bones[_foot_ik].head.copy()
                if _spin in armature.edit_bones:
                    _ball = armature.edit_bones[_spin].head.copy()
                else:
                    _ball = armature.edit_bones[_foot_ik].tail.copy()
                _y_span = _ankle.y - _ball.y
                _z_span = _ankle.z - _ball.z
                if abs(_y_span) < 1e-5:
                    _toe = f'toe_ik{_side}'
                    if _toe in armature.edit_bones:
                        _ball = armature.edit_bones[_toe].head.copy()
                        _y_span = _ankle.y - _ball.y
                        _z_span = _ankle.z - _ball.z
                if abs(_y_span) < 1e-5:
                    continue
                _vec = _hb.tail - _hb.head
                _heel_y = _ankle.y + _y_span * 0.88
                if abs(_z_span) > 1e-5:
                    _heel_z = _ankle.z - _z_span * 0.37
                else:
                    _heel_z = _hb.head.z
                _hb.head = Vector((_ankle.x, _heel_y, _heel_z))
                _hb.tail = _hb.head + _vec
            except Exception as _e:
                print(f"[HNA RIG] heel translate skipped {_heel}: {_e}")
    
    foot_L_x_diff = armature.edit_bones['ik-sub-pivot-L'].tail.x - armature.edit_bones['foot_spin_ik.L'].tail.x
    foot_R_x_diff = armature.edit_bones['ik-sub-pivot-R'].tail.x - armature.edit_bones['foot_spin_ik.R'].tail.x
    
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].head = armature.edit_bones['MCH-shin_ik.L'].head.copy()
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].tail.z = armature.edit_bones['MCH-shin_ik.L'].tail.z
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].tail.x = armature.edit_bones['MCH-shin_ik.L'].tail.x
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].roll = 0
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].length = .02
    
    armature.edit_bones['shin_tweak-pin.L'].head = armature.edit_bones['MCH-shin_ik.L'].head.copy()
    armature.edit_bones['shin_tweak-pin.L'].tail = armature.edit_bones['MCH-shin_ik.L'].tail.copy()
    armature.edit_bones['shin_tweak-pin.L'].roll = armature.edit_bones['MCH-shin_ik.L'].roll
    armature.edit_bones['shin_tweak-pin.L'].length -= 0.15
    
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].head = armature.edit_bones['MCH-shin_ik.R'].head.copy()
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].tail.z = armature.edit_bones['MCH-shin_ik.R'].tail.z
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].tail.x = armature.edit_bones['MCH-shin_ik.R'].tail.x
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].roll = 0
    armature.edit_bones['MCH-shin_tweak-pin.parent.R'].length = .02
    
    armature.edit_bones['shin_tweak-pin.R'].head = armature.edit_bones['MCH-shin_ik.R'].head.copy()
    armature.edit_bones['shin_tweak-pin.R'].tail = armature.edit_bones['MCH-shin_ik.R'].tail.copy()
    armature.edit_bones['shin_tweak-pin.R'].roll = armature.edit_bones['MCH-shin_ik.R'].roll
    armature.edit_bones['shin_tweak-pin.R'].length -= 0.15
    
    # HAND POS Fixing
    armature.edit_bones['hand-ik-L'].head = armature.edit_bones['hand_ik.L'].head.copy()
    armature.edit_bones['hand-ik-L'].tail = armature.edit_bones['hand_ik.L'].tail.copy()
    armature.edit_bones['hand-ik-L'].roll = armature.edit_bones['hand_ik.L'].roll
    
    armature.edit_bones['hand-ik-pivot-L'].head = armature.edit_bones['hand_ik.L'].head.copy()
    armature.edit_bones['hand-ik-pivot-L'].tail = armature.edit_bones['hand_ik.L'].tail.copy()
    armature.edit_bones['hand-ik-pivot-L'].roll = armature.edit_bones['hand_ik.L'].roll
    
    armature.edit_bones['mch-hand-ik-pivot-L'].head = armature.edit_bones['hand_ik.L'].head.copy()
    armature.edit_bones['mch-hand-ik-pivot-L'].tail = armature.edit_bones['hand_ik.L'].tail.copy()
    armature.edit_bones['mch-hand-ik-pivot-L'].roll = armature.edit_bones['hand_ik.L'].roll
    armature.edit_bones['mch-hand-ik-pivot-L'].length -= 0.03
    
    armature.edit_bones['mch-hand-ik-wrist-L'].head = armature.edit_bones['hand_ik.L'].head.copy()
    armature.edit_bones['mch-hand-ik-wrist-L'].tail = armature.edit_bones['hand_ik.L'].tail.copy()
    armature.edit_bones['mch-hand-ik-wrist-L'].roll = armature.edit_bones['hand_ik.L'].roll
    armature.edit_bones['mch-hand-ik-wrist-L'].length -= 0.04
    
    armature.edit_bones['hand-ik-R'].head = armature.edit_bones['hand_ik.R'].head.copy()
    armature.edit_bones['hand-ik-R'].tail = armature.edit_bones['hand_ik.R'].tail.copy()
    armature.edit_bones['hand-ik-R'].roll = armature.edit_bones['hand_ik.R'].roll
    
    armature.edit_bones['hand-ik-pivot-R'].head = armature.edit_bones['hand_ik.R'].head.copy()
    armature.edit_bones['hand-ik-pivot-R'].tail = armature.edit_bones['hand_ik.R'].tail.copy()
    armature.edit_bones['hand-ik-pivot-R'].roll = armature.edit_bones['hand_ik.R'].roll
    
    armature.edit_bones['mch-hand-ik-pivot-R'].head = armature.edit_bones['hand_ik.R'].head.copy()
    armature.edit_bones['mch-hand-ik-pivot-R'].tail = armature.edit_bones['hand_ik.R'].tail.copy()
    armature.edit_bones['mch-hand-ik-pivot-R'].roll = armature.edit_bones['hand_ik.R'].roll
    armature.edit_bones['mch-hand-ik-pivot-R'].length -= 0.03
    
    armature.edit_bones['mch-hand-ik-wrist-R'].head = armature.edit_bones['hand_ik.R'].head.copy()
    armature.edit_bones['mch-hand-ik-wrist-R'].tail = armature.edit_bones['hand_ik.R'].tail.copy()
    armature.edit_bones['mch-hand-ik-wrist-R'].roll = armature.edit_bones['hand_ik.R'].roll
    armature.edit_bones['mch-hand-ik-wrist-R'].length -= 0.04
    
    armature.edit_bones['MCH-forearm_tweak-pin.parent.L'].head = armature.edit_bones['MCH-forearm_ik.L'].head.copy()
    armature.edit_bones['MCH-forearm_tweak-pin.parent.L'].tail.z = armature.edit_bones['MCH-forearm_ik.L'].tail.z
    armature.edit_bones['MCH-forearm_tweak-pin.parent.L'].tail.x = armature.edit_bones['MCH-forearm_ik.L'].tail.x
    armature.edit_bones['MCH-forearm_tweak-pin.parent.L'].roll = 0
    armature.edit_bones['MCH-forearm_tweak-pin.parent.L'].length = .02
    
    armature.edit_bones['forearm_tweak-pin.L'].head = armature.edit_bones['MCH-forearm_ik.L'].head.copy()
    armature.edit_bones['forearm_tweak-pin.L'].tail = armature.edit_bones['MCH-forearm_ik.L'].tail.copy()
    armature.edit_bones['forearm_tweak-pin.L'].roll = armature.edit_bones['MCH-forearm_ik.L'].roll
    armature.edit_bones['forearm_tweak-pin.L'].length -= 0.15
    
    armature.edit_bones['MCH-forearm_tweak-pin.parent.R'].head = armature.edit_bones['MCH-forearm_ik.R'].head.copy()
    armature.edit_bones['MCH-forearm_tweak-pin.parent.R'].tail.z = armature.edit_bones['MCH-forearm_ik.R'].tail.z
    armature.edit_bones['MCH-forearm_tweak-pin.parent.R'].tail.x = armature.edit_bones['MCH-forearm_ik.R'].tail.x
    armature.edit_bones['MCH-forearm_tweak-pin.parent.R'].roll = 0
    armature.edit_bones['MCH-forearm_tweak-pin.parent.R'].length = .02
    
    armature.edit_bones['forearm_tweak-pin.R'].head = armature.edit_bones['MCH-forearm_ik.R'].head.copy()
    armature.edit_bones['forearm_tweak-pin.R'].tail = armature.edit_bones['MCH-forearm_ik.R'].tail.copy()
    armature.edit_bones['forearm_tweak-pin.R'].roll = armature.edit_bones['MCH-forearm_ik.R'].roll
    armature.edit_bones['forearm_tweak-pin.R'].length -= 0.15
    


   
    if profile.use_hi3_eye_rig:
        setup_hi3_arm_parenting(our_char)
        eye_pairs, eye_positions = position_hi3_eye_rig_edit(
            armature, left_eye_bone_name, right_eye_bone_name
        )

    # Still in edit mode, select Neck/Head bone and extract the Z loc 
    neck_bone = armature.edit_bones.get('neck')
    neck_pos = neck_bone.head[2] if neck_bone else 1.0

    # Let's position our head controller bone here. We need it to match our head bone's position
    head_bone = armature.edit_bones.get('head')
    head_pos_head2 = head_bone.head[2] if head_bone else 1.2
    head_pos_tail2 = head_bone.tail[2] if head_bone else 1.3
    head_pos_head1 = head_bone.head[1] if head_bone else 0.0
    head_pos_tail1 = head_bone.tail[1] if head_bone else 0.0

    # Select the head controller bone and position w/ head bone's location.
    if 'head-controller' not in armature.edit_bones:
        head_cont_bone = armature.edit_bones.new('head-controller')
        head_cont_bone.head = (0, 0, 0)
        head_cont_bone.tail = (0, 0, 1)
    head_cont_bone = armature.edit_bones['head-controller']
    head_cont_bone.head[0] = 0
    head_cont_bone.head[1] = -0.3
    head_cont_bone.head[2] = head_pos_head2
    head_cont_bone.tail[0] = 0
    head_cont_bone.tail[1] = -0.3
    head_cont_bone.tail[2] = head_pos_tail2
    # Create MCH-head-controller-parent so head-controller NEVER parents to head
    # (prevents cyclic dependency and infinite rotation loop with head Damped Track)
    if 'MCH-head-controller-parent' not in armature.edit_bones:
        mch_hp = armature.edit_bones.new('MCH-head-controller-parent')
    else:
        mch_hp = armature.edit_bones['MCH-head-controller-parent']
    mch_hp.head = head_cont_bone.head.copy()
    mch_hp.tail = head_cont_bone.tail.copy()
    mch_hp.length = 0.05
    mch_hp.roll = 0
    mch_hp.parent = None
    head_cont_bone.parent = mch_hp

    # Delete ugly lines that connect to the pole bones.
    def del_bone(bone_name):
        to_del = armature.edit_bones.get(bone_name)
        armature.edit_bones.remove(to_del)
        
    del_bone("VIS_upper_arm_ik_pole.L")
    del_bone("VIS_upper_arm_ik_pole.R")
    del_bone("VIS_thigh_ik_pole.L")
    del_bone("VIS_thigh_ik_pole.R")
    
    del_bone("palm.L")
    del_bone("palm.R")

    # Skirt collisions disabled for now per user request
    all_skirt_ctrl_bones = []
    all_skirt_deform_bones = []
    all_skirt_tip_bones = []
    skirt_ctrl_chains_data = []                                                            

    # Switch to pose mode for subsequent operations
    bpy.ops.object.mode_set(mode='POSE')
    faceplate_arm = bpy.context.scene.objects[char_name+"Rig"]

    # Begin moving extra wgt bones to the wgt collection while discarding old collections
    # 1 Root and Eye Bones
    move_into_collection("eye circle","wgt")
    move_into_collection("eye controller","wgt")
    move_into_collection("root plate","wgt")
    move_into_collection("head-control-shape","wgt")

    # 2 Pelvis Bones
    to_del_coll = bpy.data.collections.get("wgt.002")
    if to_del_coll:
        for obj in to_del_coll.objects:
            move_into_collection(obj.name,"wgt")
    
    # 3 feet Bones
    to_del_coll = bpy.data.collections.get("wgt.003")
    if to_del_coll:
        for obj in to_del_coll.objects:
            move_into_collection(obj.name,"wgt")
        
    # 4 hand Bones
    to_del_coll = bpy.data.collections.get("wgt.004")
    if to_del_coll:
        for obj in to_del_coll.objects:
            move_into_collection(obj.name,"wgt")
        
    # idk bro math is wrong delete whatever this is too
    to_del_coll = bpy.data.collections.get("wgt.005")
    if to_del_coll:
        for obj in to_del_coll.objects:
            move_into_collection(obj.name,"wgt")
        
    to_del_coll = bpy.data.collections.get("wgt.006")
    if to_del_coll:
        for obj in to_del_coll.objects:
            move_into_collection(obj.name,"wgt")

    # After moving into collection, delete the old empty ones.
    for append_name in ["append_Root", "append_Eyes", "append_Pelvis", "append_Foot", "append_Hand", "append_Props"]:
        app_coll = bpy.data.collections.get(append_name)
        if app_coll:
            bpy.data.collections.remove(app_coll, do_unlink=True)

    # Adding Shape Key Drivers
    ourRig = char_name+"Rig"
    
    # Initialize UI properties and gear shape on plate-settings (Genshin convention)
    rig_obj_ref = bpy.data.objects.get(ourRig)
    if rig_obj_ref and hasattr(rig_obj_ref, "pose") and rig_obj_ref.pose:
        plate = rig_obj_ref.pose.bones.get("plate-settings")
        if plate:
            # Match the exact gear mesh of arm controls (upper_arm_parent.L/R)
            gear_obj = None
            for arm_bname in ["upper_arm_parent.L", "upper_arm_parent.R", "thigh_parent.L", "thigh_parent.R"]:
                pb_gear = rig_obj_ref.pose.bones.get(arm_bname)
                if pb_gear and pb_gear.custom_shape:
                    gear_obj = pb_gear.custom_shape
                    break
            if not gear_obj:
                gear_obj = bpy.data.objects.get("setting-circle")

            if gear_obj:
                plate.custom_shape = gear_obj
                plate.use_custom_shape_bone_size = False
                plate.custom_shape_scale_xyz = (0.05, 0.05, 0.05)
                plate.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
                plate.custom_shape_translation = (0.0, 0.0, 0.0)

            def set_prop(pb_bone, prop_name, default_val, min_val=0.0, max_val=1.0, description=""):
                if not pb_bone:
                    return
                if prop_name not in pb_bone:
                    pb_bone[prop_name] = default_val
                try:
                    pb_bone.id_properties_ui(prop_name).update(
                        default=default_val,
                        min=min_val,
                        max=max_val,
                        soft_min=min_val,
                        soft_max=max_val,
                        description=description
                    )
                except Exception:
                    pass

            if "Toggle Shoulder Constraints" in plate:
                del plate["Toggle Shoulder Constraints"]
            if "Viewport Outlines" in plate:
                del plate["Viewport Outlines"]
            set_prop(plate, "Head Follow", 1.00, 0.0, 1.0, "Head Follow")
            set_prop(plate, "Neck Follow", 1.00, 0.0, 1.0, "Neck Follow")
            set_prop(plate, "Use Head Controller", 0.00, 0.0, 1.0, "Use Head Tracker Controller")
            set_prop(plate, "Adjust Pupil Distance", 1.00, 0.0, 1.0, "Adjust Pupil Distance")
            plate["EyeCorrection"] = 1.00
            set_prop(plate, "Shirt_Follow", 1.00, 0.0, 1.0, "Shirt Follow")

    # Let's go into object mode and select the three face parts to begin adding shape key drivers
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')

    bpy.ops.object.select_all(action='DESELECT')


    def makeCon(shape_key,bone_name,expression,transform):
        # Get the bone object by name
        armature = bpy.context.scene.objects[ourRig]  
        bone = armature.pose.bones[bone_name]

        # Create a driver for the shape key
        shape_key = obj.data.shape_keys.key_blocks[shape_key]  
        driver = shape_key.driver_add("value").driver

        # Create variables for the driver
        var = driver.variables.new()
        var.name = "bone"
        var.type = 'TRANSFORMS'
        var.targets[0].id = armature
        var.targets[0].bone_target = bone_name
        var.targets[0].transform_space = 'LOCAL_SPACE'
        var.targets[0].transform_type = transform

        # Create the scripted expression driver
        driver.type = 'SCRIPTED'
        driver.expression = expression  

        # Update the dependencies
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        

    # Since we're still in object mode, here we can add the head pole object in the neck to track head movement
    if profile.use_hi3_eye_rig:
        head_pole_obj = bpy.data.objects.new("Head_Pole_" + rig_name, None)
        bpy.context.scene.collection.objects.link(head_pole_obj)
        head_pole_obj.empty_display_type = 'PLAIN_AXES'
        head_pole_obj.empty_display_size = 0.01
        head_pole_obj.parent = our_char
        head_pole_obj.parent_type = "BONE"
        head_pole_obj.parent_bone = "neck"
        head_pole_obj.matrix_parent_inverse = Matrix.Identity(4)
        bpy.context.view_layer.update()
        head_pole_obj.matrix_world = Matrix.Translation(
            our_char.matrix_world @ our_char.data.bones['head'].head_local
        )
        bpy.context.view_layer.update()
    else:
        head_pole_obj = bpy.data.objects.get("Head_Pole")
        if not head_pole_obj:
            bpy.ops.object.empty_add(type='PLAIN_AXES', align='WORLD', location=(0, 0, 0), scale=(1, 1, 1))
            head_pole_obj = bpy.context.active_object
            head_pole_obj.name = "Head_Pole"
        head_pole_obj.empty_display_size = 0.01
        head_pole_obj.parent = bpy.data.objects.get(char_name+"Rig") or bpy.context.object
        head_pole_obj.parent_type = "BONE"
        head_pole_obj.parent_bone = "neck"


    # Remove any drivers on viewport outlines so user has direct control
    def setup_viewport_outlines(prop):
        try:
            prop.driver_remove("show_viewport")
        except:
            pass
        try:
            prop.driver_remove("show_render")
        except:
            pass

    for mesh in [obj for obj in bpy.data.objects if obj.type == 'MESH']:
        for modifier in mesh.modifiers:
            if "Outline" in modifier.name or "outlines" in modifier.name.lower() or "Outlines" in modifier.name:
                setup_viewport_outlines(modifier)

    # handled list of face SK
    handled_sks = ['Basis', 'Mouth_Default', 'Mouth_A01', 'Mouth_Open01', 'Mouth_Smile01', 'Mouth_Smile02', 'Mouth_Angry01', 'Mouth_Angry02',
    'Mouth_Angry03', 'Mouth_Fury01', 'Mouth_Doya01', 'Mouth_Doya02', 'Mouth_Neko01', 'Mouth_Pero01', 'Mouth_Pero02', 'Mouth_Line01', 'Mouth_Line02',
    'Mouth_BigTongue01', 'Brow_Default', 'Brow_Trouble_L', 'Brow_Trouble_R', 'Brow_Smily_L', 'Brow_Smily_R',
    'Brow_Angry_L', 'Brow_Angry_R', 'Brow_Shy_L', 'Brow_Shy_R', 'Brow_Up_L', 'Brow_Up_R', 'Brow_Down_L', 'Brow_Down_R', 'Brow_Squeeze_L', 'Brow_Squeeze_R', 
    'Eye_Default', 'Eye_WinkA_L', 'Eye_WinkA_R', 'Eye_WinkB_L', 'Eye_WinkB_R', 'Eye_WinkC_L', 'Eye_WinkC_R', 'Eye_Ha', 'Eye_Jito', 'Eye_Wail', 
    'Eye_Hostility', 'Eye_Tired', 'Eye_WUp', 'Eye_WDown', 'Eye_Lowereyelid']


    def get_shape_keys(obj_name, handled_sks):
        obj = bpy.data.objects.get(obj_name)
        if obj and obj.data.shape_keys:
            return [shape_key.name for shape_key in obj.data.shape_keys.key_blocks if shape_key.name not in handled_sks]
        return []

    # Get shape keys for the face. We can dynamically make SK sliders for shapekeys we do not handle in the face panel
    face_shape_keys = get_shape_keys("Face", handled_sks)

    try:
        lp_ver_num = float(lighting_panel_version)
    except (ValueError, TypeError):
        lp_ver_num = 4.0 if lighting_panel_version else 0.0
    if lp_ver_num >= 4 and len(face_shape_keys) > 0:
        bpy.ops.wm.append(filename='append_extras', directory=path_to_file)

        # Select the rigs in question
        bpy.ops.object.select_all(action='DESELECT')
        bpy.data.objects["extras"].select_set(True) # select the extras
        bpy.data.objects[char_name+"Rig"].select_set(True) # select the char rig
        bpy.context.view_layer.objects.active = bpy.data.objects[char_name+"Rig"] # ensure the rig is the active object
        bpy.ops.object.join() # join them
        bpy.ops.object.mode_set(mode='EDIT')
        armature.edit_bones['extras-panel'].parent = armature.edit_bones['plate-settings']
        armature.edit_bones['extras-panel'].head = armature.edit_bones['plate-settings'].head
        armature.edit_bones['extras-panel'].head.x += 0.723336
        armature.edit_bones['extras-panel'].tail.x = armature.edit_bones['extras-panel'].head.x
        armature.edit_bones['extras-panel'].head.z -= 0.01397
        armature.edit_bones['extras-panel'].tail.z = armature.edit_bones['extras-panel'].head.z + 1

        extras_position = armature.edit_bones['extras-panel'].head

        bpy.ops.object.mode_set(mode='OBJECT')

        to_del_coll = bpy.data.collections.get("wgt.008") # note to future self, at some point, we can switch to a single mechanism that identifies wgt.00X and moves into wgt
        if to_del_coll:
            for obj in to_del_coll.objects:
                move_into_collection(obj.name,"wgt")

        ext_coll = bpy.data.collections.get("append_extras")
        if ext_coll:
            bpy.data.collections.remove(ext_coll,do_unlink=True)

        # From extra header's position, we can setup the first position to use
        slider_starting_position = extras_position.copy()
        slider_starting_position[0] -= 0.058497
        slider_starting_position[1] = slider_starting_position[2] - 0.04631
        slider_starting_position[2] = 0

        count = 0

        # For each shapekey, we can append a copy of the slider needed to support it.
        for sk in face_shape_keys:
            bpy.ops.wm.append(filename='append_slider', directory=path_to_file)

            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')

            # Select custom face armature
            bpy.data.objects["slider_rig"].select_set(True)

            bpy.data.objects[char_name+"Rig"].select_set(True)
            
            bpy.context.view_layer.objects.active = bpy.data.objects[char_name+"Rig"]

            bpy.ops.object.join()

            bpy.ops.object.mode_set(mode='EDIT')
            # Position the Slider Frame
            armature.edit_bones['slider-frame'].parent = armature.edit_bones['extras-panel']
            armature.edit_bones['slider-frame'].head = armature.edit_bones['extras-panel'].head
            armature.edit_bones['slider-frame'].head.x -= 0.058479
            armature.edit_bones['slider-frame'].tail.x = armature.edit_bones['slider-frame'].head.x
            armature.edit_bones['slider-frame'].head.z -= (0.0466 + (count*0.03042)) 
            armature.edit_bones['slider-frame'].tail.z = armature.edit_bones['slider-frame'].head.z + 1

            # Position the slider itself
            armature.edit_bones['slider'].head = armature.edit_bones['slider-frame'].head
            armature.edit_bones['slider'].tail = armature.edit_bones['slider-frame'].tail
            armature.edit_bones['slider'].head.x -= 0.030134
            armature.edit_bones['slider'].tail.x = armature.edit_bones['slider'].head.x

            count += 1
            
            bpy.ops.object.mode_set(mode='POSE')

            bpy.context.object.pose.bones.get('slider-frame').name = f'slider-frame-{sk}'
            bpy.context.object.pose.bones.get('slider').name = f'slider-{sk}'

            this_obj.pose.bones[f"slider-frame-{sk}"].bone.hide_select = True

            bpy.ops.object.mode_set(mode='OBJECT')

            bpy.data.objects.get("Face")

            obj = bpy.data.objects.get("Face")
            makeCon(sk,f"slider-{sk}","bone * 16.7","LOC_X")
            merge_duplicate_collections("wgt")
            merge_duplicate_collections("append_slider")
            slider_coll = bpy.data.collections.get("append_slider")
            if slider_coll:
                bpy.data.collections.remove(slider_coll,do_unlink=True)


    # Let's go into object mode and select the body for the pupil shape keys, and to control our glow sliders.
    bpy.ops.object.select_all(action='DESELECT')
    obj = bpy.data.objects.get("Body")  
    bpy.ops.object.select_all(action='DESELECT')


    # Going into pose mode with our character selected.
    bpy.ops.object.select_all(action='DESELECT')
    our_char =  bpy.data.objects.get(char_name+"Rig")
    if our_char:
        our_char.select_set(True)
        bpy.context.view_layer.objects.active = our_char
        
        bpy.ops.object.mode_set(mode='POSE')
        
        
    def add_driver_to_bone_transform(bone, transform, channel, variables, expr):
        this_bone = bpy.context.scene.objects[char_name+"Rig"].pose.bones[bone]
        driver = this_bone.driver_add(transform, channel).driver
        
        # Iterate through the list of variables and create each one
        for var_info in variables:
            var = driver.variables.new()
            var.name = var_info['var_name']
            if var_info['var_type'] == 'TRANSFORMS':
                var.type = 'TRANSFORMS'
                var.targets[0].id = bpy.data.objects.get(ourRig)
                var.targets[0].bone_target = var_info['target']
                var.targets[0].transform_space = var_info['trans_space']
                var.targets[0].transform_type = var_info['trans_type']
            elif var_info['var_type'] == 'SINGLE_PROP':
                var.type = 'SINGLE_PROP'
                var.targets[0].id = bpy.data.objects.get(ourRig)
                var.targets[0].data_path = var_info["data_path"]
            
        
        # Create the scripted expression driver
        driver.type = 'SCRIPTED'
        driver.expression = expr

        # Update the dependencies
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()

    try:
        add_driver_to_bone_transform("eyelid-invis-control", 
        "location", 1, [
            {"var_name":"var", "var_type":"TRANSFORMS", "target":"eyetrack", "trans_space":"LOCAL_SPACE", "trans_type":"LOC_Y"}
        ], "var * 5")
    except: 
        pass
        
    # Note: EyeCorrection (pupil wink pushback) is configured dynamically on fused Isaac FaceRig (eye_L/R)
    

    # Default limbs to IK mode (0.0) with zero stretch; controls stay native on limb gears (Genshin convention)
    rig_obj = bpy.data.objects.get(char_name + "Rig") or bpy.data.objects.get("rigify") or bpy.context.object
    if rig_obj and hasattr(rig_obj, "pose") and rig_obj.pose:
        for b_name in ["thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R"]:
            pb = rig_obj.pose.bones.get(b_name)
            if pb:
                pb["IK_FK"] = 0.0
                pb["IK_Stretch"] = 0.0
                if "FK_limb_follow" in pb:
                    pb["FK_limb_follow"] = 1.0
        
    if use_arm_ik_poles:
        if "upper_arm_parent.L" in bpy.data.objects[char_name+"Rig"].pose.bones:
            bpy.data.objects[char_name+"Rig"].pose.bones["upper_arm_parent.L"]["pole_vector"] = True
        if "upper_arm_parent.R" in bpy.data.objects[char_name+"Rig"].pose.bones:
            bpy.data.objects[char_name+"Rig"].pose.bones["upper_arm_parent.R"]["pole_vector"] = True
        
    if use_leg_ik_poles:
        if "thigh_parent.L" in bpy.data.objects[char_name+"Rig"].pose.bones:
            bpy.data.objects[char_name+"Rig"].pose.bones["thigh_parent.L"]["pole_vector"] = True
        if "thigh_parent.R" in bpy.data.objects[char_name+"Rig"].pose.bones:
            bpy.data.objects[char_name+"Rig"].pose.bones["thigh_parent.R"]["pole_vector"] = True

    for t_name in ["torso", "torso.002"]:
        if t_name in bpy.data.objects[char_name+"Rig"].pose.bones:
            pb_t = bpy.data.objects[char_name+"Rig"].pose.bones[t_name]
            if "head_follow" in pb_t:
                pb_t["head_follow"] = 1.0
            if "neck_follow" in pb_t:
                pb_t["neck_follow"] = 1.0
    # Configure IK_parent with dropdown items matching Rigify's Pole Parent dropdown
    def setup_ik_parent_dropdown(bone_name, default_val=1):
        rig_obj = bpy.data.objects.get(char_name + "Rig")
        if not rig_obj or not hasattr(rig_obj, "pose") or not rig_obj.pose:
            return
        pb = rig_obj.pose.bones.get(bone_name)
        if not pb or "IK_parent" not in pb:
            return
        try:
            ui = pb.id_properties_ui("IK_parent")
            curr = ui.as_dict()
            curr_items = curr.get("items")
            if curr_items:
                items_tuples = [(it[0], it[1], it[2]) for it in curr_items]
            else:
                items_tuples = [
                    ("P0", "None", ""),
                    ("P1", "Root", ""),
                    ("P2", "Torso", ""),
                    ("P3", "Hips", ""),
                    ("P4", "Chest", ""),
                    ("P5", "Head", ""),
                ]
            ui.update(items=items_tuples, default=default_val)
            pb["IK_parent"] = default_val
        except Exception as ex:
            print(f"[Rig Warning] Failed to setup dropdown for {bone_name}.IK_parent: {ex}")

    setup_ik_parent_dropdown("upper_arm_parent.L", default_val=1)
    setup_ik_parent_dropdown("upper_arm_parent.R", default_val=1)
    setup_ik_parent_dropdown("thigh_parent.L", default_val=1)
    setup_ik_parent_dropdown("thigh_parent.R", default_val=1)

    # Ensure shoulders are completely clean and free with NO constraints (matching Miyabi reference rig)
    for sh_name in ['shoulder.L', 'shoulder.R']:
        pb_sh = bpy.context.scene.objects[ourRig].pose.bones.get(sh_name)
        if pb_sh:
            for c in list(pb_sh.constraints):
                if c.type in ['DAMPED_TRACK', 'COPY_LOCATION', 'TRACK_TO', 'LOCKED_TRACK']:
                    pb_sh.constraints.remove(c)

    # Configure prop bones: make widgets large and visible, completely free from hand constraints
    arm_obj_ref = bpy.context.scene.objects.get(ourRig) or our_char
    if arm_obj_ref and hasattr(arm_obj_ref, "pose") and arm_obj_ref.pose:
        for prop_name in ["prop.L", "prop.R"]:
            pb_prop = arm_obj_ref.pose.bones.get(prop_name)
            if pb_prop:
                for c in list(pb_prop.constraints):
                    if c.type == 'CHILD_OF' and (c.name == "Poner en mano" or "hand" in (c.subtarget or "").lower()):
                        pb_prop.constraints.remove(c)
                if "Poner en mano" in pb_prop:
                    del pb_prop["Poner en mano"]
                if "_RNA_UI" in pb_prop and "Poner en mano" in pb_prop["_RNA_UI"]:
                    del pb_prop["_RNA_UI"]["Poner en mano"]
                pb_prop.use_custom_shape_bone_size = False
                pb_prop.custom_shape_scale_xyz = (0.35, 0.35, 0.35)
        for h_bone in ["hand_ik.L", "hand_fk.L", "hand_ik.R", "hand_fk.R"]:
            h_pb = arm_obj_ref.pose.bones.get(h_bone)
            if h_pb:
                if "Poner en mano" in h_pb:
                    del h_pb["Poner en mano"]
                if "_RNA_UI" in h_pb and "Poner en mano" in h_pb["_RNA_UI"]:
                    del h_pb["_RNA_UI"]["Poner en mano"]
    
    # Eye bone constraints handled by Isaac FaceRig
    pass

    if profile.use_hi3_eye_rig:
        bind_hi3_eye_constraints(our_char, eye_pairs)

    add_default_child_of_constraints(bpy.context.scene.objects.get(char_name + "Rig"), add_child_of_constraints)

        # Here we can set up the two damped track constraints to make the head follow the controller bone.
    # This makes the head bone follow the controller
    head_controller = bpy.context.scene.objects[char_name+"Rig"].pose.bones["head"]
    co = head_controller.constraints.new('DAMPED_TRACK')
    head_track_const = bpy.data.objects[char_name+"Rig"].pose.bones["head"].constraints["Damped Track"]
    head_track_const.target = our_char 
    head_track_const.subtarget = "head-controller"
    head_track_const.track_axis = "TRACK_Z"
    # driver
    head_track_driver = head_track_const.driver_add("influence").driver
    head_track_driver.type = 'SCRIPTED'
    head_track_driver.expression = 'bone'
    head_var = head_track_driver.variables.new()
    head_var.name = "bone"
    head_var.type = 'SINGLE_PROP'
    head_var.targets[0].id = bpy.context.scene.objects[ourRig]
    head_var.targets[0].data_path = 'pose.bones["plate-settings"]["Use Head Controller"]'
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    if not use_head_tracker:
        if "plate-settings" in this_obj.pose.bones:
            this_obj.pose.bones["plate-settings"]["Use Head Controller"] = 0.00
 
    # This makes the controller follow the obj in the neck to keep it 'on' the head.
    head_pole_cont = bpy.context.scene.objects[char_name+"Rig"].pose.bones["head-controller"]
    co2 = head_pole_cont.constraints.new('DAMPED_TRACK')
    head_pole_const = bpy.data.objects[char_name+"Rig"].pose.bones["head-controller"].constraints["Damped Track"]
    head_pole_const.target = head_pole_obj if profile.use_hi3_eye_rig else bpy.data.objects.get("Head_Pole") 
    head_pole_const.track_axis = "TRACK_NEGATIVE_Z"
    # driver
    head_pole_driver = head_pole_const.driver_add("influence").driver
    head_pole_driver.type = 'SCRIPTED'
    head_pole_driver.expression = 'bone'
    head_pole_var = head_pole_driver.variables.new()
    head_pole_var.name = "bone"
    head_pole_var.type = 'SINGLE_PROP'
    head_pole_var.targets[0].id = bpy.context.scene.objects[ourRig]
    head_pole_var.targets[0].data_path = 'pose.bones["plate-settings"]["Use Head Controller"]'
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()

    if profile.use_hi3_eye_rig:
        size_hi3_head_controller_widget(bpy.context.scene.objects.get(rig_name), eye_positions)
    else:
        # Set star custom shape on head-controller / head direction (Genshin primo-joint star style)
        star_obj = bpy.data.objects.get("primo-joint") or bpy.data.objects.get("head-control-shape")
        for h_name in ["head-controller", "Head Direction", "head direction", "Head_Direction"]:
            pb_h = bpy.context.scene.objects[char_name+"Rig"].pose.bones.get(h_name)
            if pb_h and star_obj:
                pb_h.custom_shape = star_obj
                pb_h.use_custom_shape_bone_size = False
                pb_h.custom_shape_scale_xyz = (profile.head_ctrl_scale, profile.head_ctrl_scale, profile.head_ctrl_scale)

    # We can now make our final bone groups look good! (Both 3.6 and 4.0 functionality.)
    def assign_bone_to_group(bone_name, group_name):
        # Perform old functionality to make BGs to then color.
        if not is_version_4:
            # Switch to object mode
            bpy.ops.object.mode_set(mode='OBJECT')

            # Get the armature object
            armature_obj = our_char
            if not armature_obj or armature_obj.type != 'ARMATURE':
                return

            # Switch to pose mode
            bpy.context.view_layer.objects.active = armature_obj
            bpy.ops.object.mode_set(mode='POSE')

            # Get the pose bone
            pose_bone = armature_obj.pose.bones.get(bone_name)
            if not pose_bone:
                return

            # Get the bone group
            bone_group = armature_obj.pose.bone_groups.get(group_name)
            if not bone_group:
                # Create a new bone group if it doesn't exist
                bone_group = armature_obj.pose.bone_groups.new(name=group_name)

            # Assign the bone to the bone group
            pose_bone.bone_group = bone_group
        
        # New 4.0 functionality: change the bone itself to the color of the group it was originally assigned to.
        else:
            # 4.0: Armature bones or Pose bones?
            if not bpy.context.object or not hasattr(bpy.context.object, "pose") or bone_name not in bpy.context.object.pose.bones:
                return
            bone = bpy.context.object.pose.bones[bone_name]
            
            if group_name == "Root":
                bone.color.palette = 'CUSTOM'
                bone.color.custom.normal = (0,1,0.169)
                bone.color.custom.select = (0.596,0.898,1.00)
                bone.color.custom.active = (0.769,1.00,1.00)
            elif group_name == "Torso":
                bone.color.palette = 'CUSTOM'
                bone.color.custom.normal = (1,0.867,0)
                bone.color.custom.select = (0.596,0.898,1.00)
                bone.color.custom.active = (0.769,1.00,1.00)
            elif group_name == "Limbs L":
                bone.color.palette = 'CUSTOM'
                bone.color.custom.normal = (1,0,1)
                bone.color.custom.select = (0.596,0.898,1.00)
                bone.color.custom.active = (0.769,1.00,1.00)
            elif group_name == "Limbs R":
                bone.color.palette = 'CUSTOM'
                bone.color.custom.normal = (0,0.839,1)
                bone.color.custom.select = (0.596,0.898,1.00)
                bone.color.custom.active = (0.769,1.00,1.00)
            elif group_name == "Face":
                bone.color.palette = 'CUSTOM'
                bone.color.custom.normal = (1,0,0)
                bone.color.custom.select = (0.596,0.898,1.00)
                bone.color.custom.active = (0.769,1.00,1.00)         

    # Root BG
    assign_bone_to_group("root", "Root")
    assign_bone_to_group("root-outer", "Root")
    assign_bone_to_group("root-inner", "Root")
    
    # Torso BG
    assign_bone_to_group("torso", "Torso")
    assign_bone_to_group("torso-inner", "Torso")
    assign_bone_to_group("torso-outer", "Torso")
    assign_bone_to_group("torso_pivot.002", "Torso")
    assign_bone_to_group("hips", "Torso")
    assign_bone_to_group("chest", "Torso")
    assign_bone_to_group("neck", "Torso")
    assign_bone_to_group("head-controller", "Torso")
    assign_bone_to_group("head", "Torso")

    # Left Arm BG
    assign_bone_to_group("hand_ik.L", "Limbs L")
    assign_bone_to_group("upper_arm_ik_target.L", "Limbs L")
    assign_bone_to_group("shoulder.L", "Limbs L")
    assign_bone_to_group("hand-ik-pivot-L", "Limbs L")
    assign_bone_to_group("hand-ik-L", "Limbs L")
    assign_bone_to_group("upper_arm_parent.L", "Limbs L")
    assign_bone_to_group("forearm_tweak-pin.L", "Limbs L")
    assign_bone_to_group("prop.L", "Limbs L")
    if not use_arm_ik_poles:
        assign_bone_to_group("upper_arm_ik.L", "Limbs L")

    # Right Arm BG
    assign_bone_to_group("hand_ik.R", "Limbs R")
    assign_bone_to_group("upper_arm_ik_target.R", "Limbs R")
    assign_bone_to_group("shoulder.R", "Limbs R")
    assign_bone_to_group("hand-ik-pivot-R", "Limbs R")
    assign_bone_to_group("hand-ik-R", "Limbs R")
    assign_bone_to_group("upper_arm_parent.R", "Limbs R")
    assign_bone_to_group("forearm_tweak-pin.R", "Limbs R")
    assign_bone_to_group("prop.R", "Limbs R")
    if not use_arm_ik_poles:
        assign_bone_to_group("upper_arm_ik.R", "Limbs R")

    # Left Foot BG
    assign_bone_to_group("foot_ik.L", "Limbs L")
    assign_bone_to_group("toe_ik.L", "Limbs L")
    assign_bone_to_group("foot_spin_ik.L", "Limbs L")
    assign_bone_to_group("foot_heel_ik.L", "Limbs L")
    assign_bone_to_group("thigh_ik_target.L", "Limbs L")
    assign_bone_to_group("ik-pivot-L", "Limbs L")
    assign_bone_to_group("ik-sub-pivot-L", "Limbs L")
    assign_bone_to_group("thigh_parent.L", "Limbs L")
    assign_bone_to_group("shin_tweak-pin.L", "Limbs L")
    if not use_leg_ik_poles:
        assign_bone_to_group("thigh_ik.L", "Limbs L")

    # Right Foot BG
    assign_bone_to_group("foot_ik.R", "Limbs R")
    assign_bone_to_group("toe_ik.R", "Limbs R")
    assign_bone_to_group("foot_spin_ik.R", "Limbs R")
    assign_bone_to_group("foot_heel_ik.R", "Limbs R")
    assign_bone_to_group("thigh_ik_target.R", "Limbs R")
    assign_bone_to_group("ik-pivot-R", "Limbs R")
    assign_bone_to_group("ik-sub-pivot-R", "Limbs R")
    assign_bone_to_group("thigh_parent.R", "Limbs R")
    assign_bone_to_group("shin_tweak-pin.R", "Limbs R")
    if not use_leg_ik_poles:
        assign_bone_to_group("thigh_ik.R", "Limbs R")

    # Root settings plate
    assign_bone_to_group("plate-settings", "Root")

    # Default bone group colors are ugly. We can change them.
    def change_bone_group_colors(bone_group_name, color1, color2, color3):
        active_bg = bpy.context.active_object.pose.bone_groups[bone_group_name]
        active_bg.color_set = "CUSTOM"
        active_bg.colors.normal = Color((color1))
        active_bg.colors.select = Color((color2))
        active_bg.colors.active = Color((color3))
    
    if not is_version_4:    
        change_bone_group_colors('Root',(0,1,0.169),(0.596,0.898,1.00),(0.769,1.00,1.00))
        change_bone_group_colors('Torso',(1,0.867,0),(0.596,0.898,1.00),(0.769,1.00,1.00))
        change_bone_group_colors('Limbs L',(1,0,1),(0.596,0.898,1.00),(0.769,1.00,1.00))
        change_bone_group_colors('Limbs R',(0,0.839,1),(0.596,0.898,1.00),(0.769,1.00,1.00))
        change_bone_group_colors('Face',(1,0,0),(0.596,0.898,1.00),(0.769,1.00,1.00))



    def generate_switch_parent_constraints(toggle_parent, location_of_switcher):
        pb_tp = this_obj.pose.bones.get(toggle_parent)
        if not pb_tp:
            return
        const = pb_tp.constraints.get("SWITCH PARENT")
        if not const:
            const = pb_tp.constraints.new('ARMATURE')
            const.name = "SWITCH PARENT"
        while len(const.targets) < 5:
            const.targets.new()
        const.targets[0].target = bpy.data.objects[char_name+"Rig"]
        const.targets[0].subtarget = "root"

        const.targets[1].target = bpy.data.objects[char_name+"Rig"]
        const.targets[1].subtarget = "root.001"

        const.targets[2].target = bpy.data.objects[char_name+"Rig"]
        const.targets[2].subtarget = "root.002"

        const.targets[3].target = bpy.data.objects[char_name+"Rig"]
        const.targets[3].subtarget = "torso.002"

        const.targets[4].target = bpy.data.objects[char_name+"Rig"]
        const.targets[4].subtarget = "chest"
        
        location_str = "pose.bones[\"" + location_of_switcher + "\"][\"parent_switch\"]"
        
        for x in range(5):
            driver = const.targets[x].driver_add("weight").driver
            var = driver.variables.new()
            var.name = "toggle"
            var.type = 'SINGLE_PROP'
            var.targets[0].id = bpy.context.scene.objects[ourRig]
            var.targets[0].data_path = location_str

            driver.type = 'SCRIPTED'
            driver.expression = "toggle == " + str(x+1) 
        
        # Toggle the constraint off, we HAVE to reenable it later to work!!
        const.enabled = False
    
    
    # REENABLE CONSTRAINTS BELOW

    switch_parent_dropdown_items = [
        ("P0", "None", ""),
        ("P1", "root", ""),
        ("P2", "root.001", ""),
        ("P3", "root.002", ""),
        ("P4", "torso", ""),
        ("P5", "chest", ""),
    ]

    # 1. Adjustments to positioning (using pre-renamed bone names)
    if "foot_ik.L" in this_obj.pose.bones and "mch-ik-pivot-L" in bpy.data.objects[char_name+"Rig"].pose.bones:
        this_obj.pose.bones["foot_ik.L"].custom_shape_transform = bpy.data.objects[char_name+"Rig"].pose.bones["mch-ik-pivot-L"]
    if "foot_ik.R" in this_obj.pose.bones and "mch-ik-pivot-R" in bpy.data.objects[char_name+"Rig"].pose.bones:
        this_obj.pose.bones["foot_ik.R"].custom_shape_transform = bpy.data.objects[char_name+"Rig"].pose.bones["mch-ik-pivot-R"]
    if "hand-ik-L" in this_obj.pose.bones and "mch-hand-ik-pivot-L" in bpy.data.objects[char_name+"Rig"].pose.bones:
        this_obj.pose.bones["hand-ik-L"].custom_shape_transform = bpy.data.objects[char_name+"Rig"].pose.bones["mch-hand-ik-pivot-L"]
    if "hand-ik-R" in this_obj.pose.bones and "mch-hand-ik-pivot-R" in bpy.data.objects[char_name+"Rig"].pose.bones:
        this_obj.pose.bones["hand-ik-R"].custom_shape_transform = bpy.data.objects[char_name+"Rig"].pose.bones["mch-hand-ik-pivot-R"]
    
    # Align custom shape of hand IK controller bones (wrist) straight to center
    for b_name in profile.hand_ik_zero_euler_bones:
        pb = this_obj.pose.bones.get(b_name)
        if pb and hasattr(pb, "custom_shape_rotation_euler"):
            pb.custom_shape_rotation_euler[0] = 0.0
            pb.custom_shape_rotation_euler[1] = 0.0
            pb.custom_shape_rotation_euler[2] = 0.0
    
    if "ik-sub-pivot-L" in this_obj.pose.bones:
        this_obj.pose.bones["ik-sub-pivot-L"].custom_shape_translation = (foot_L_x_diff*-1.0, 0.0, foot_L_z_diff*-1.0)
    if "ik-sub-pivot-R" in this_obj.pose.bones:
        this_obj.pose.bones["ik-sub-pivot-R"].custom_shape_translation = (foot_R_x_diff*-1.0, 0.0, foot_R_z_diff*-1.0)
   
    # Delete palm constraints on ORG-palm bones and any constraint referencing deleted palm.L/palm.R
    for pb in this_obj.pose.bones:
        if "palm" in pb.name.lower():
            for c in list(pb.constraints):
                if c.type in ['COPY_TRANSFORMS', 'COPY_ROTATION'] or getattr(c, "subtarget", None) in ["palm.L", "palm.R"]:
                    pb.constraints.remove(c)
        
    # 2. Rename bones to final standard names FIRST so all downstream constraints target valid bones
    for oldname, newname in rename_bones_list:
        bone = this_obj.pose.bones.get(oldname)
        if bone is None:
            print(f"[RIG WARNING] Rename skipped: bone '{oldname}' not found")
            continue
        bone.name = newname
        print(f"[RIG OK] Renamed bone '{oldname}' -> '{newname}'")

    if profile.run_hi3_hooks:
        ensure_hi3_root_circle_shapes(this_obj)

    if profile.reset_hand_ik_euler_after_rename:
        # Reset hand IK custom shape rotation
        if "hand_ik.L" in this_obj.pose.bones and hasattr(this_obj.pose.bones["hand_ik.L"], "custom_shape_rotation_euler"):
            this_obj.pose.bones["hand_ik.L"].custom_shape_rotation_euler = (0.0, 0.0, 0.0)
        if "hand_ik.R" in this_obj.pose.bones and hasattr(this_obj.pose.bones["hand_ik.R"], "custom_shape_rotation_euler"):
            this_obj.pose.bones["hand_ik.R"].custom_shape_rotation_euler = (0.0, 0.0, 0.0)

    # 3. Ensure prop.L, prop.R, and weapon bones are parented to root.002
    try:
        bpy.ops.object.mode_set(mode='EDIT')
        eb_r002 = this_obj.data.edit_bones.get("root.002")
        if eb_r002:
            for pb_name in ["prop.L", "prop.R"]:
                eb_p = this_obj.data.edit_bones.get(pb_name)
                if eb_p:
                    eb_p.parent = eb_r002
            for wb_name in detected_weapon_bone_names:
                w_eb = this_obj.data.edit_bones.get(wb_name)
                if w_eb and (w_eb.parent is None or w_eb.parent.name in ["root", "root.001"]):
                    is_l = ".l" in wb_name.lower() or "garape" in wb_name.lower() or "grape" in wb_name.lower()
                    eb_p = this_obj.data.edit_bones.get("prop.L" if is_l else "prop.R")
                    w_eb.parent = eb_p if eb_p else eb_r002
        bpy.ops.object.mode_set(mode='POSE')
    except Exception as e_parent_props:
        print(f"[{_log_tag} Rig Warning] Failed to ensure prop parenting to root.002: {e_parent_props}")
        try:
            bpy.ops.object.mode_set(mode='POSE')
        except Exception:
            pass 

    # 4. Torso custom properties
    def make_torso_custom():
        cust_bone = this_obj.pose.bones.get("torso")
        if not cust_bone:
            return
        cust_bone["torso_parent"] = 1
        try:
            id_prop = cust_bone.id_properties_ui("torso_parent")
            id_prop.update(items=[("P0", "None", ""), ("P1", "Root", "")], default=1)
        except Exception:
            pass
        try:
            cust_bone.property_overridable_library_set('["torso_parent"]', True)
        except Exception:
            pass
    
    make_torso_custom()
    target_arm_data = bpy.data.armatures.get(original_name) or (our_char.data if our_char else None)
    if target_arm_data:
        try:
            target_arm_data.property_overridable_library_set('["rig_id"]', True)
        except Exception:
            pass

    # 5. Tweak bone custom properties and copy location
    def prepare_tweak_bone(tweak_bone, pin_bone):
        cust_bone = this_obj.pose.bones.get(tweak_bone)
        if not cust_bone or pin_bone not in this_obj.pose.bones:
            return
        cust_bone["tweak_pin"] = 0.00
        try:
            id_prop = cust_bone.id_properties_ui("tweak_pin")
            id_prop.update(min=0.0, max=1.0)    
            cust_bone.property_overridable_library_set('["tweak_pin"]', True)    
        except Exception:
            pass

        con = cust_bone.constraints.new('COPY_LOCATION')
        con.target = our_char
        con.subtarget = pin_bone
        
        path_str = f'pose.bones["{tweak_bone}"]["tweak_pin"]'
        driver = con.driver_add("influence").driver
        driver.type = 'SUM'
        var = driver.variables.new()
        var.name = "bone"
        var.type = 'SINGLE_PROP'
        var.targets[0].id = bpy.context.scene.objects[ourRig]
        var.targets[0].data_path = path_str
    
    prepare_tweak_bone("forearm_tweak.L", "forearm_tweak-pin.L")
    prepare_tweak_bone("forearm_tweak.R", "forearm_tweak-pin.R")
    prepare_tweak_bone("shin_tweak.L", "shin_tweak-pin.L")
    prepare_tweak_bone("shin_tweak.R", "shin_tweak-pin.R")

    # 6. Build SWITCH PARENT constraints (Now that bones are properly named!)
    def generate_switch_parent_constraints(toggle_parent, location_of_switcher):
        pb_tp = this_obj.pose.bones.get(toggle_parent)
        if not pb_tp:
            return
        const = pb_tp.constraints.get("SWITCH PARENT")
        if not const:
            const = pb_tp.constraints.new('ARMATURE')
            const.name = "SWITCH PARENT"
        while len(const.targets) < 5:
            const.targets.new()
        const.targets[0].target = bpy.data.objects[char_name+"Rig"]
        const.targets[0].subtarget = "root"

        const.targets[1].target = bpy.data.objects[char_name+"Rig"]
        const.targets[1].subtarget = "root.001"

        const.targets[2].target = bpy.data.objects[char_name+"Rig"]
        const.targets[2].subtarget = "root.002"

        const.targets[3].target = bpy.data.objects[char_name+"Rig"]
        const.targets[3].subtarget = "torso.002"

        const.targets[4].target = bpy.data.objects[char_name+"Rig"]
        const.targets[4].subtarget = "chest"
        
        location_str = f'pose.bones["{location_of_switcher}"]["parent_switch"]'
        
        for x in range(5):
            driver = const.targets[x].driver_add("weight").driver
            var = driver.variables.new()
            var.name = "toggle"
            var.type = 'SINGLE_PROP'
            var.targets[0].id = bpy.context.scene.objects[ourRig]
            var.targets[0].data_path = location_str

            driver.type = 'SCRIPTED'
            driver.expression = f"toggle == {x+1}"
        
        const.enabled = False

    switch_parent_dropdown_items = [
        ("P0", "None", ""),
        ("P1", "root", ""),
        ("P2", "root.001", ""),
        ("P3", "root.002", ""),
        ("P4", "torso", ""),
        ("P5", "chest", ""),
    ]

    if "head-controller" in this_obj.pose.bones:
        this_obj.pose.bones["head-controller"]["parent_switch"] = 3
        try:
            this_obj.pose.bones["head-controller"].id_properties_ui("parent_switch").update(
                items=switch_parent_dropdown_items, default=3, description="Head Controller Parent"
            )
        except Exception:
            pass

    if "MCH-head-controller-parent" in this_obj.pose.bones:
        generate_switch_parent_constraints("MCH-head-controller-parent", "head-controller")
    
    for p_bone in ["forearm_tweak-pin.L", "forearm_tweak-pin.R", "shin_tweak-pin.L", "shin_tweak-pin.R"]:
        if p_bone in this_obj.pose.bones:
            this_obj.pose.bones[p_bone]["parent_switch"] = 3
            try:
                this_obj.pose.bones[p_bone].id_properties_ui("parent_switch").update(
                    items=switch_parent_dropdown_items, default=3, description=f"{p_bone} Parent"
                )
            except Exception:
                pass

    generate_switch_parent_constraints("MCH-forearm_tweak-pin.parent.L", "forearm_tweak-pin.L")
    generate_switch_parent_constraints("MCH-forearm_tweak-pin.parent.R", "forearm_tweak-pin.R")
    generate_switch_parent_constraints("MCH-shin_tweak-pin.parent.L", "shin_tweak-pin.L")
    generate_switch_parent_constraints("MCH-shin_tweak-pin.parent.R", "shin_tweak-pin.R") 
    def nuke_old_torso_const():       
        const = this_obj.pose.bones["MCH-torso.parent"].constraints
        to_del = [c for c in const]
        for c in to_del:
            const.remove(c)
            
        new = const.new('ARMATURE')
        new.name = 'SWITCH_PARENT'
        # add target
        new.targets.new()
        new.targets[0].target = bpy.data.objects[char_name+"Rig"]
        new.targets[0].subtarget = "root.002"
        
        location_str = "pose.bones[\"torso\"][\"torso_parent\"]"

        driver = new.targets[0].driver_add("weight").driver
        driver.type = 'SCRIPTED'
        
        # Create the 'var' variable (was missing, causing NameError)
        var = driver.variables.new()
        var.name = "var"
        var.type = 'SINGLE_PROP'
        var.targets[0].id = bpy.data.objects[char_name+"Rig"]
        var.targets[0].data_path = location_str

        driver.expression = "var == 1"

        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
        
        # Toggle the constraint off, we HAVE to reenable it later to work!!
        new.enabled = False
   
    nuke_old_torso_const()
    
    # Use this to swap a variable in a constraint
    def swap_const_follow_in_const(bone, constraint_type, new_var, target_bone="torso.002"):
        if bone not in this_obj.pose.bones:
            return
        const = this_obj.pose.bones[bone].constraints     
        for c in const:
            if c.type == constraint_type:
                const.remove(c)   
        
        new = const.new(constraint_type)
        new.target = bpy.data.objects[char_name+"Rig"]
        new.subtarget = target_bone       
        new.owner_space = 'LOCAL'
        new.target_space = 'LOCAL'
        
        driver = new.driver_add("influence").driver
        driver.type = 'SUM'
        
        # Create the variable (was missing - iterating empty driver.variables)
        var = driver.variables.new()
        var.name = "var"
        var.type = 'SINGLE_PROP'
        var.targets[0].id = bpy.data.objects[char_name+"Rig"]
        var.targets[0].data_path = new_var

        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()
    # Connect Head Follow and Neck Follow from plate-settings directly to Rigify's head and neck constraints
    if this_obj.animation_data:
        for fcurve in this_obj.animation_data.drivers:
            drv = fcurve.driver
            for var in drv.variables:
                for target in var.targets:
                    if target.id == this_obj and target.data_path:
                        if '["head_follow"]' in target.data_path:
                            target.data_path = 'pose.bones["plate-settings"]["Head Follow"]'
                        elif '["neck_follow"]' in target.data_path:
                            target.data_path = 'pose.bones["plate-settings"]["Neck Follow"]'

    # Retarget head and neck follow Copy Rotation constraints to root instead of torso/COG,
    # ensuring that when Head/Neck Follow = 0, the head stays upright in world/root space
    # instead of rotating with COG while ignoring chest.
    root_bname = "root" if "root" in this_obj.pose.bones else ("root.002" if "root.002" in this_obj.pose.bones else "root.001")
    for b_name in ["MCH-ROT-head", "MCH-ROT-neck"]:
        pb_rot = this_obj.pose.bones.get(b_name)
        if pb_rot:
            for c in pb_rot.constraints:
                if c.type == 'COPY_ROTATION' and root_bname:
                    c.subtarget = root_bname

    for t_name in ["torso", "torso.002"]:
        pb_t = this_obj.pose.bones.get(t_name)
        if pb_t:
            try:
                d_hf = pb_t.driver_add('["head_follow"]').driver
                d_hf.type = 'SCRIPTED'
                d_hf.expression = "var"
                var_hf = d_hf.variables.new()
                var_hf.name = "var"
                var_hf.type = 'SINGLE_PROP'
                var_hf.targets[0].id = this_obj
                var_hf.targets[0].data_path = 'pose.bones["plate-settings"]["Head Follow"]'
            except Exception:
                pass
            try:
                d_nf = pb_t.driver_add('["neck_follow"]').driver
                d_nf.type = 'SCRIPTED'
                d_nf.expression = "var"
                var_nf = d_nf.variables.new()
                var_nf.name = "var"
                var_nf.type = 'SINGLE_PROP'
                var_nf.targets[0].id = this_obj
                var_nf.targets[0].data_path = 'pose.bones["plate-settings"]["Neck Follow"]'
            except Exception:
                pass
        
    # Delete all existing bone collections, and make new ones.   
    if is_version_4:
        setup_standard_bone_collections(this_obj, is_version_4)
        armature = this_obj.data
        collections = armature.collections
        
        # Ensure standard collections Face and Weapon exist
        if "Face" not in collections:
            collections.new("Face")
        if "Weapon" not in collections:
            collections.new("Weapon")
        if "Other" not in collections:
            collections.new("Other")

        # Clean up any residual collections: dissolve facerig controls into Face, hook bones into Other
        for extra_cname in ["facerig", "Facerig Hooks", "Face Hooks", "facerig_hooks"]:
            ec = collections.get(extra_cname)
            if ec:
                for b in list(ec.bones):
                    if "hook" in b.name.lower():
                        collections["Other"].assign(b)
                    else:
                        collections["Face"].assign(b)
                collections.remove(ec)

        # Dissolve Props into Weapon
        props_c = collections.get("Props")
        if props_c:
            for b in list(props_c.bones):
                collections["Weapon"].assign(b)
            collections.remove(props_c)

        # Dissolve WeaponBox into Clothes or Other (these are spine/back accessories, NOT hand weapons)
        for wbox_cname in ["WeaponBox", "weaponbox", "Weaponbox"]:
            wbc = collections.get(wbox_cname)
            if wbc:
                target_box_coll = collections.get("Clothes") or collections["Other"]
                for b in list(wbc.bones):
                    target_box_coll.assign(b)
                collections.remove(wbc)
        
        for bone in armature.bones:
            if "hook" in bone.name.lower():
                collections["Other"].assign(bone)
                if "Face" in collections:
                    collections["Face"].unassign(bone)
            elif 'slider-' in bone.name:
                collections["Face"].assign(bone)
                if 'frame-' not in bone.name:
                    assign_bone_to_group(bone.name, "Face")
            else:    
                collections["Other"].assign(bone)
          
    #Thanks Enthralpy for the code to ensure that the arm/leg "gears" are moveable.
    for bone in ['thigh_parent.L', 'thigh_parent.R', 'upper_arm_parent.L', 'upper_arm_parent.R']:
        this_obj.pose.bones[bone].custom_shape_transform = None
        this_obj.pose.bones[bone].lock_location[0] = False
        this_obj.pose.bones[bone].lock_location[1] = False
        this_obj.pose.bones[bone].lock_location[2] = False
        this_obj.pose.bones[bone].lock_rotation_w = False
        this_obj.pose.bones[bone].lock_rotation[0] = False
        this_obj.pose.bones[bone].lock_rotation[1] = False
        this_obj.pose.bones[bone].lock_rotation[2] = False
        this_obj.pose.bones[bone].lock_scale[0] = False
        this_obj.pose.bones[bone].lock_scale[1] = False
        this_obj.pose.bones[bone].lock_scale[2] = False
               
        # Customize bones
        setting_circle = bpy.data.objects.get("setting-circle")
        if setting_circle:
            this_obj.pose.bones[bone].custom_shape = setting_circle
            this_obj.pose.bones[bone].custom_shape_scale_xyz=(0.38,0.38,0.38)
            this_obj.pose.bones[bone].use_custom_shape_bone_size = False
        
        if "upper_arm" in bone:
            if ".L" in bone:
                this_obj.pose.bones[bone].custom_shape_translation=(-0.02,0.0,0.0)
                this_obj.pose.bones[bone].custom_shape_rotation_euler=(0,-1.5708,0)
                this_obj.pose.bones[bone].custom_shape_transform = this_obj.pose.bones["MCH-upper_arm_parent_widget.L"]
            else:
                this_obj.pose.bones[bone].custom_shape_translation=(0.02,0.0,0.0)
                this_obj.pose.bones[bone].custom_shape_rotation_euler=(0,-1.5708,0)
                this_obj.pose.bones[bone].custom_shape_transform = this_obj.pose.bones["MCH-upper_arm_parent_widget.R"]
        else:
            if ".L" in bone:
                this_obj.pose.bones[bone].custom_shape_translation=(0.02,0,0)
                this_obj.pose.bones[bone].custom_shape_rotation_euler=(-0.0820305, -1.5708, 0)
                this_obj.pose.bones[bone].custom_shape_transform = this_obj.pose.bones["MCH-thigh_parent_widget.L"]
            else:
                this_obj.pose.bones[bone].custom_shape_translation=(-0.02,0,0)
                this_obj.pose.bones[bone].custom_shape_rotation_euler=(-0.0820305, 1.5708, 0)
                this_obj.pose.bones[bone].custom_shape_transform = this_obj.pose.bones["MCH-thigh_parent_widget.R"]
        
    # ENABLE CONSTRAINTS AGAIN HERE
    if "MCH-head-controller-parent" in this_obj.pose.bones:
        this_obj.pose.bones["MCH-head-controller-parent"].constraints[0].enabled = True
    this_obj.pose.bones["MCH-forearm_tweak-pin.parent.L"].constraints[0].enabled = True
    this_obj.pose.bones["MCH-forearm_tweak-pin.parent.R"].constraints[0].enabled = True
    this_obj.pose.bones["MCH-shin_tweak-pin.parent.L"].constraints[0].enabled = True
    this_obj.pose.bones["MCH-shin_tweak-pin.parent.R"].constraints[0].enabled = True
    this_obj.pose.bones["MCH-torso.parent"].constraints[0].enabled = True
    
    deselect_all_pose_bones()

    # EDITING ui.py TEXT FILE --------------------------------------------
    rig_file = bpy.data.texts.get(original_name + '_ui.py') or bpy.data.texts.get('rig_ui.py')
    rig_char_id = char_name
    if rig_file:
        try:
            rig_char_id = rig_file.as_string().split('rig_id = "')[1].split('"')[0]
        except Exception:
            pass

    splices = build_standard_rig_ui_splices(rig_char_id, split_factor=0.55, settings_mode="standard")

    from setup_wizard.utils.auto_shoulders import setup_auto_shoulders, auto_shoulders_ui_splice
    if setup_auto_shoulders(this_obj):
        splices.append(auto_shoulders_ui_splice())
    modify_and_run_rig_ui_script(this_obj, original_name, char_name=char_name, extra_splices=splices)
    
    reparent_breast_sub_bones(bpy.context.object, extra_keywords=profile.extra_breast_subbone_keywords)

    # DONE MODIFYING ui.py FILE --------------------------------------------
    
    
    drive_lighting_colorwheels(armature, lighting_panel_rig_obj, is_version_4, log_prefix=_log_tag, require_lighting_panel=False)
    configure_initial_layer_visibility(bpy.context.object, lighting_panel_rig_obj, is_version_4, include_props=True, include_weapon=True, include_hair_clothes_cage=True, include_light_panel_collections=True)

    # Send the given bone to its new location for either version. Adjusted for actual layer num.
    def _hi3_post_physics(rig_obj):
        if profile.run_hi3_hooks:
            from setup_wizard.character_rig_setup.rig_ui_utils import configure_hi3_hair_physics_collections
            configure_hi3_hair_physics_collections(rig_obj)

    assign_standard_bone_collections(
        this_obj,
        is_version_4=is_version_4,
        lighting_panel_rig_obj=lighting_panel_rig_obj,
        detected_weapon_bone_names=detected_weapon_bone_names,
        all_skirt_deform_bones=all_skirt_deform_bones,
        all_skirt_tip_bones=all_skirt_tip_bones,
        include_eyetrack_in_face=profile.use_hi3_eye_rig,
        add_rim_lighting_bones=profile.add_rim_lighting_bones,
        remove_empty_weapon_collection=profile.run_hi3_hooks,
        post_physics_hook=_hi3_post_physics if profile.run_hi3_hooks else None,
    )

        # MOVING OF BONES END -------------------------------    

    # Assign tweak custom shape to all tail bones (_Tail_) except IK bones
    tweak_shape = (
        next((o for o in bpy.data.objects if o.type == 'MESH' and "tweak_spine" in o.name), None)
        or next((o for o in bpy.data.objects if o.type == 'MESH' and "_tweak" in o.name), None)
    )
    if tweak_shape and this_obj and hasattr(this_obj, "pose") and this_obj.pose:
        for pb in this_obj.pose.bones:
            if ("_tail_" in pb.name.lower() or "_tail" in pb.name.lower() or pb.name.lower().startswith("tail")) and "ik" not in pb.name.lower():
                pb.custom_shape = tweak_shape
                pb.use_custom_shape_bone_size = False
                pb.custom_shape_scale_xyz = (0.08, 0.08, 0.08)
                pb.rotation_mode = 'XYZ'



    if profile.run_pgr_visual_widgets:
        from setup_wizard.character_rig_setup.pgr_visual_widgets import align_hand_ik_widgets, hide_unused_prop_controls
        align_hand_ik_widgets(this_obj)

    if profile.breast_widget_mode == "surface_clearance":
        # Keep breast widgets in front of the weighted surface. Some exports
        # (Firefly) have short breast bones whose tips are still inside the torso.
        breast_meshes = [mesh for mesh in bpy.context.scene.objects
                         if mesh.type == 'MESH' and any(
                             mod.type == 'ARMATURE' and mod.object == this_obj
                             for mod in mesh.modifiers)]
        rig_inverse = this_obj.matrix_world.inverted()
        for side in ('L', 'R'):
            control = this_obj.pose.bones.get('breast.' + side)
            if not control or not control.custom_shape:
                continue
            transform = control.custom_shape_transform or control
            if control.use_custom_shape_bone_size:
                control.custom_shape_scale_xyz *= control.length
                control.use_custom_shape_bone_size = False
            previous_factor = control.get('_setup_breast_widget_size', 1.0)
            control.custom_shape_scale_xyz *= 1.875 / previous_factor
            control['_setup_breast_widget_size'] = 1.875
            target = control.bone.tail_local.copy()
            clearance = max(.005, control.length * .15)
            for mesh in breast_meshes:
                group = mesh.vertex_groups.get('DEF-breast.' + side)
                if group is None:
                    continue
                to_rig = rig_inverse @ mesh.matrix_world
                for vertex in mesh.data.vertices:
                    if any(g.group == group.index and g.weight > .1 for g in vertex.groups):
                        target.y = min(target.y, (to_rig @ vertex.co).y - clearance)
            inverse = transform.bone.matrix_local.to_3x3().normalized().inverted()
            control.custom_shape_translation = inverse @ (target - transform.bone.head_local)
    elif profile.breast_widget_mode == "tail_offset":
        # Offset only the display circles, keeping the deform pivots unchanged.
        for side in ('L', 'R'):
            control = this_obj.pose.bones.get('breast.' + side)
            if not control or not control.custom_shape:
                continue
            transform = control.custom_shape_transform or control
            if control.use_custom_shape_bone_size:
                control.custom_shape_scale_xyz *= control.length
                control.use_custom_shape_bone_size = False
            previous_factor = control.get('_setup_breast_widget_size', 1.0)
            control.custom_shape_scale_xyz *= .9 / previous_factor
            control['_setup_breast_widget_size'] = .9
            inverse = transform.bone.matrix_local.to_3x3().normalized().inverted()
            control.custom_shape_translation = inverse @ (
                control.bone.tail_local - transform.bone.head_local)

    if profile.run_pgr_visual_widgets:
        hide_unused_prop_controls(this_obj)

    _rig_final = bpy.data.objects.get(char_name + "Rig") or this_obj
    cleanup_rig_log_and_isolate_wgts(
        _rig_final,
        char_name,
        rig_log=_rig_log,
        log_prefix=_log_tag,
        package_character_collection=True,
        rotate_final_hand_ik_widget_x=profile.rotate_final_hand_ik_widget_x,
    )

    if profile.run_hi3_hooks:
        finalize_hi3_widgets_and_cleanup(
            our_char,
            eye_control_shapes,
            left_eye_exists,
            right_eye_exists,
            no_eyes,
            setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
        )

    from setup_wizard.character_rig_setup.pole_targets import setup_pole_targets
    setup_pole_targets(our_char if profile.run_hi3_hooks else this_obj, use_arm_ik_poles, use_leg_ik_poles)

    if profile.run_pgr_visual_widgets:
        from setup_wizard.character_rig_setup.genshin_wrist_twist import setup_pgr_wrist_twist
        setup_pgr_wrist_twist(this_obj)

    if profile.run_hsr_post_passes:
        try:
            from setup_wizard.character_custom_setups.profiles.hsr_himeko import fix_hsr_jnt_arm_parenting
            fix_hsr_jnt_arm_parenting(this_obj)
        except Exception as e_jnt:
            print(f"[{_log_tag} RIG] _JNT arm coat parenting notice: {e_jnt}")

        try:
            setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips(
                this_obj, verify_curl_polarity=True
            )
        except Exception as e_fng:
            print(f"[{_log_tag} RIG] Finger scale controls notice: {e_fng}")
