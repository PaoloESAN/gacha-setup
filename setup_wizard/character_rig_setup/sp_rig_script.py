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
    _fix_sp_finger_curl_drivers(context)
    _setup_sp_eye_tracker(context)
    _setup_sp_wrist_twist(context)


def _fix_sp_finger_curl_drivers(context):
    """Remove stale rotation_euler[2] (Z-axis) drivers inherited from RootShape/LightingPanel
    on MCH-*_drv.* finger bones so scaling *_master.L/R curls fingers purely along +X into the palm (HSR parity)."""
    rig = context.active_object
    if not rig or rig.type != "ARMATURE" or not rig.data.get("rig_id"):
        rig = next(
            (o for o in context.scene.objects if o.type == "ARMATURE" and o.data.get("rig_id")),
            None,
        )
    if not rig or not rig.animation_data or not rig.animation_data.drivers:
        return

    finger_keys = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb")
    to_remove = []
    for fc in rig.animation_data.drivers:
        dp = fc.data_path
        if "_drv." in dp and "rotation_euler" in dp and fc.array_index in (1, 2):
            if any(fk in dp for fk in finger_keys):
                to_remove.append(fc)

    for fc in to_remove:
        try:
            rig.animation_data.drivers.remove(fc)
        except Exception:
            pass

    # Reset any residual Y/Z euler values on those MCH finger driver bones
    for pb in rig.pose.bones:
        if "_drv." in pb.name and any(fk in pb.name for fk in finger_keys):
            pb.rotation_euler[1] = 0.0
            pb.rotation_euler[2] = 0.0

    if to_remove:
        print(f"[SP RIG] Cleaned {len(to_remove)} stale Z/Y finger curl driver(s) on '{rig.name}' (pure +X HSR curl).")


def _get_or_create_sp_eye_widget(name, verts, edges, wgt_coll):
    obj = bpy.data.objects.get(name)
    if obj is None:
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, edges, [])
        me.update()
        obj = bpy.data.objects.new(name, me)
        if wgt_coll is not None:
            wgt_coll.objects.link(obj)
        else:
            bpy.context.scene.collection.objects.link(obj)
    obj.hide_viewport = True
    obj.hide_render = True
    return obj


def _setup_sp_eye_tracker(context):
    """Build Genshin-style 2-eye tracker ('Eyes', 'Eye.L', 'Eye.R') directly above 'head-controller'."""
    from mathutils import Vector
    rig = context.active_object
    if not rig or rig.type != "ARMATURE" or not rig.data.get("rig_id"):
        rig = next(
            (o for o in context.scene.objects if o.type == "ARMATURE" and o.data.get("rig_id")),
            None,
        )
    if not rig:
        return

    eye_l_b = rig.data.bones.get("DEF-eye.L") or rig.data.bones.get("eye_L")
    eye_r_b = rig.data.bones.get("DEF-eye.R") or rig.data.bones.get("eye_R")
    if eye_l_b is None or eye_r_b is None:
        return

    eye_l_head = eye_l_b.head_local.copy()
    eye_r_head = eye_r_b.head_local.copy()
    eye_mid_z = (eye_l_head.z + eye_r_head.z) * 0.5
    eye_span = max(abs(eye_l_head.x - eye_r_head.x), 0.04)
    track_y = -0.30

    # Ensure Genshin 'eye controller' & 'eye circle' widget shapes exist
    try:
        from setup_wizard.character_rig_setup.bangboo_rig import WIDGET_SHAPES
        ec_verts, ec_edges = WIDGET_SHAPES["eye controller"]
        ci_verts, ci_edges = WIDGET_SHAPES["eye circle"]
    except Exception:
        return

    wgt_coll = next((c for c in bpy.data.collections if c.name.startswith("WGTS_")), None)
    wgt_eyes = _get_or_create_sp_eye_widget("WGT-SP_eye_controller", ec_verts, ec_edges, wgt_coll)
    wgt_circle = _get_or_create_sp_eye_widget("WGT-SP_eye_circle", ci_verts, ci_edges, wgt_coll)

    prev_active = context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else "OBJECT"
    try:
        if prev_active and prev_mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass

    context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones

    head_eb = eb.get("head")
    # 1. Master 2-eye goggle controller ('Eyes') at eye height, Y = -0.30
    eb_eyes = eb.get("Eyes") or eb.new("Eyes")
    eb_eyes.head = Vector((0.0, track_y, eye_mid_z))
    eb_eyes.tail = Vector((0.0, track_y, eye_mid_z + 0.04))
    eb_eyes.roll = 0.0
    eb_eyes.use_deform = False
    eb_eyes.use_connect = False
    eb_eyes.parent = head_eb

    # 2. Individual left & right eye circles ('Eye.L', 'Eye.R') inside 'Eyes'
    #    PLUS intermediate 'MCH-eye_track.L/R' pointing straight -Y so DEF-eye.L/R keep 0.0 deg rest pose (no cross-eyes!)
    for side, eh in (("L", eye_l_head), ("R", eye_r_head)):
        b_eye = eb.get(f"Eye.{side}") or eb.new(f"Eye.{side}")
        b_eye.head = Vector((eh.x, track_y, eh.z))
        b_eye.tail = Vector((eh.x, track_y, eh.z + 0.03))
        b_eye.roll = 0.0
        b_eye.use_deform = False
        b_eye.use_connect = False
        b_eye.parent = eb_eyes

        mch_eye = eb.get(f"MCH-eye_track.{side}") or eb.new(f"MCH-eye_track.{side}")
        mch_eye.head = eh.copy()
        mch_eye.tail = eh + Vector((0.0, -0.04, 0.0))
        mch_eye.roll = 0.0
        mch_eye.use_deform = False
        mch_eye.use_connect = False
        mch_eye.parent = head_eb

        def_name = f"DEF-eye.{side}" if f"DEF-eye.{side}" in eb else f"eye_{side}"
        def_eb = eb.get(def_name)
        if def_eb is not None:
            def_eb.use_connect = False
            def_eb.parent = mch_eye

        # Parent Silver Palace's actual eye-deforming bones (iris, pupil, highlight_01..03) to MCH-eye_track!
        s_low = side.lower()
        for child_name in (
            f"iris_{s_low}", f"pupil_{s_low}",
            f"highlight_01_{s_low}", f"highlight_02_{s_low}", f"highlight_03_{s_low}",
            f"eyeball_{s_low}", f"eyeBall_{s_low}",
        ):
            ceb = eb.get(child_name)
            if ceb is not None:
                ceb.use_connect = False
                ceb.parent = mch_eye

    # 3. Position 'head-controller' cleanly directly BELOW 'Eyes' (exact Genshin layout!)
    goggle_w = eye_span * 2.18
    goggle_z = eye_span * 1.82
    circle_d = eye_span * 0.74
    goggle_half_h = 0.321 * goggle_z
    hc_size = eye_span * 0.58

    eb_hc = eb.get("head-controller")
    if eb_hc is not None:
        # Tuck head-controller right under the bottom notch of Eyes (matching Genshin's compact layout)
        hc_z = eye_mid_z - goggle_half_h - hc_size * 1.15
        eb_hc.head = Vector((0.0, track_y, hc_z))
        eb_hc.tail = Vector((0.0, track_y, hc_z + hc_size))
        eb_hc.roll = 0.0

    bpy.ops.object.mode_set(mode="POSE")

    # Assign custom shapes & put into visible 'Face' collection
    face_col = None
    if hasattr(rig.data, "collections"):
        face_col = rig.data.collections.get("Face") or rig.data.collections.new("Face")
        face_col.is_visible = True

    def _style_eye_bone(bname, wgt, scale_xyz, theme="THEME04"):
        import math
        pb = rig.pose.bones.get(bname)
        db = rig.data.bones.get(bname)
        if pb is None or db is None:
            return
        pb.custom_shape = wgt
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = Vector(scale_xyz)
        # Rotate 90 deg around X so the 2-eye goggle & circles stand upright facing the camera (parallel to head-controller!)
        if hasattr(pb, "custom_shape_rotation_euler"):
            pb.custom_shape_rotation_euler = (math.pi * 0.5, 0.0, 0.0)
        if hasattr(pb, "color"):
            pb.color.palette = theme
        if face_col is not None:
            try:
                face_col.assign(db)
            except Exception:
                pass

    _style_eye_bone("Eyes", wgt_eyes, (goggle_w, goggle_w, goggle_z), "THEME01")
    _style_eye_bone("Eye.L", wgt_circle, (circle_d, circle_d, circle_d), "THEME09")
    _style_eye_bone("Eye.R", wgt_circle, (circle_d, circle_d, circle_d), "THEME09")

    # Normalize head-controller custom shape size so it matches Genshin's compact square/star under Eyes
    hc_pb = rig.pose.bones.get("head-controller")
    if hc_pb is not None and hc_pb.custom_shape is not None:
        wgt_dims = hc_pb.custom_shape.dimensions
        max_dim = max(wgt_dims.x, wgt_dims.y, wgt_dims.z, 1e-4)
        norm_s = hc_size / max_dim
        hc_pb.use_custom_shape_bone_size = False
        hc_pb.custom_shape_scale_xyz = Vector((norm_s, norm_s, norm_s))

    # Wire DAMPED_TRACK on MCH-eye_track.L/R -> Eye.L/R and move all auxiliary eye bones strictly to hidden 'Others'!
    others_col = None
    if hasattr(rig.data, "collections"):
        others_col = rig.data.collections.get("Others")
        if others_col is None:
            others_col = rig.data.collections.new("Others")
            others_col.is_visible = False

    def _hide_in_others(bone_name):
        db = rig.data.bones.get(bone_name)
        if db is None or others_col is None:
            return
        for c in list(rig.data.collections):
            if c != others_col:
                try:
                    c.unassign(db)
                except Exception:
                    pass
        try:
            others_col.assign(db)
        except Exception:
            pass

    for side in ("L", "R"):
        mch_name = f"MCH-eye_track.{side}"
        _hide_in_others(mch_name)
        s_low = side.lower()
        for aux_name in (
            f"DEF-eye.{side}", f"eye_{side}",
            f"iris_{s_low}", f"pupil_{s_low}",
            f"highlight_01_{s_low}", f"highlight_02_{s_low}", f"highlight_03_{s_low}",
            f"eyeball_{s_low}", f"eyeBall_{s_low}",
        ):
            _hide_in_others(aux_name)

        mch_pb = rig.pose.bones.get(mch_name)
        if mch_pb is None:
            continue
        for c in list(mch_pb.constraints):
            if c.name == "SP Eye Track":
                mch_pb.constraints.remove(c)
        dt = mch_pb.constraints.new("DAMPED_TRACK")
        dt.name = "SP Eye Track"
        dt.target = rig
        dt.subtarget = f"Eye.{side}"
        dt.track_axis = "TRACK_Y"
        dt.influence = 0.85

    try:
        bpy.ops.object.mode_set(mode="OBJECT")
        if prev_active:
            context.view_layer.objects.active = prev_active
    except Exception:
        pass
    print(f"[SP RIG] Built Genshin-style 2-eye tracker ('Eyes', 'Eye.L', 'Eye.R') above 'head-controller' on '{rig.name}'.")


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


def _find_sp_bone(collection, base_name, side):
    s_low = side.lower()
    for cand in (f"{base_name}_{s_low}", f"{base_name}.{side}", f"{base_name}_{side}"):
        b = collection.get(cand)
        if b is not None:
            return b
    return None


def _add_local_y_twist_constraint(pose_bone, rig, target_name, constraint_name, influence):
    constraint = pose_bone.constraints.get(constraint_name)
    if constraint is None:
        constraint = pose_bone.constraints.new("COPY_ROTATION")
        constraint.name = constraint_name
    constraint.target = rig
    constraint.subtarget = target_name
    constraint.owner_space = "LOCAL"
    constraint.target_space = "LOCAL"
    constraint.euler_order = "AUTO"
    constraint.use_x = False
    constraint.use_y = True
    constraint.use_z = False
    constraint.invert_x = False
    constraint.invert_y = False
    constraint.invert_z = False
    constraint.mix_mode = "REPLACE"
    constraint.influence = influence


def _setup_sp_wrist_twist(context):
    """Connect Silver Palace wrist_correctiveRoot and lowerarm_twist_01 bones to ORG-hand local Y twist."""
    rig = context.active_object
    if not rig or rig.type != "ARMATURE" or not rig.data.get("rig_id"):
        rig = next(
            (o for o in context.scene.objects if o.type == "ARMATURE" and o.data.get("rig_id")),
            None,
        )
    if not rig:
        return

    prev_active = context.view_layer.objects.active
    try:
        if prev_active and prev_active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass

    context.view_layer.objects.active = rig
    rig.select_set(True)

    # Align wrist_correctiveRoot / lowerarm_twist_01 +Y axes along ORG-forearm (handles child-aimed tails like Gratia)
    # and parent wrist_correctiveRoot directly to ORG-forearm so forearm twist doesn't double-apply.
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    for side in ("L", "R"):
        forearm_eb = eb.get(f"ORG-forearm.{side}")
        if forearm_eb is None or forearm_eb.length <= 1e-6:
            continue
        forearm_dir = (forearm_eb.tail - forearm_eb.head).normalized()
        for base in ("wrist_correctiveRoot", "lowerarm_twist_01"):
            twist_eb = _find_sp_bone(eb, base, side)
            if twist_eb is None:
                continue
            twist_eb.tail = twist_eb.head + forearm_dir * max(twist_eb.length, 0.02)
            if base == "wrist_correctiveRoot":
                twist_eb.use_connect = False
                twist_eb.parent = forearm_eb

    bpy.ops.object.mode_set(mode="POSE")
    configured = 0
    for side in ("L", "R"):
        hand = rig.pose.bones.get(f"ORG-hand.{side}")
        if hand is None:
            continue
        wrist_corr = _find_sp_bone(rig.pose.bones, "wrist_correctiveRoot", side)
        if wrist_corr is not None:
            _add_local_y_twist_constraint(wrist_corr, rig, hand.name, "Silver Palace Wrist Twist", 1.0)
            configured += 1
        forearm_twist = _find_sp_bone(rig.pose.bones, "lowerarm_twist_01", side)
        if forearm_twist is not None:
            _add_local_y_twist_constraint(forearm_twist, rig, hand.name, "Silver Palace Forearm Twist", 0.5)
            configured += 1

    try:
        bpy.ops.object.mode_set(mode="OBJECT")
        if prev_active and prev_active.name in bpy.data.objects:
            context.view_layer.objects.active = prev_active
    except Exception:
        pass

    if configured:
        print(f"[SP RIG] Configured {configured} wrist/forearm twist constraint(s) on '{rig.name}'.")
