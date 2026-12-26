"""HI3-specific rigging hook functions extracted from hi3_rig_script.py."""

from __future__ import annotations

import re
from math import cos, pi, sin


def detect_generic_breast_pair(obj, armature):
    """Detect symmetric numbered front-chest breast bones (e.g. Bone023/Bone021 on Kiana)."""
    generic_breast_pair = (None, None)
    if "DEF-breast.L" not in armature.edit_bones and "DEF-breast.R" not in armature.edit_bones:
        sp3 = armature.edit_bones.get("DEF-spine.003")
        if sp3:
            sp3_w = obj.matrix_world @ sp3.head
            front_cands = []
            for eb in armature.edit_bones:
                if eb.parent == sp3 and re.match(r"^bone\d+$", eb.name, re.IGNORECASE):
                    wp = obj.matrix_world @ eb.head
                    if wp.y < sp3_w.y - 0.015 and abs(wp.x) > 0.02:
                        front_cands.append((eb, wp))
            left_c = [(eb, wp) for eb, wp in front_cands if wp.x > 0]
            right_c = [(eb, wp) for eb, wp in front_cands if wp.x < 0]
            for bl, wpl in left_c:
                for br, wpr in right_c:
                    if (
                        abs(wpl.x + wpr.x) < 0.01
                        and abs(wpl.y - wpr.y) < 0.01
                        and abs(wpl.z - wpr.z) < 0.01
                    ):
                        generic_breast_pair = (bl.name, br.name)
                        break
                if generic_breast_pair[0]:
                    break
    return generic_breast_pair


def apply_hi3_metarig_elbow_and_hand_alignment(metarm):
    """Ensure slight backward (+Y) elbow pre-bend and align metarig hands along forearm."""
    for side in ("L", "R"):
        ua = metarm.edit_bones.get(f"upper_arm.{side}")
        fa = metarm.edit_bones.get(f"forearm.{side}")
        if ua and fa:
            mid_y = 0.5 * (ua.head.y + fa.tail.y)
            if ua.tail.y < mid_y + 0.005:
                ua.tail.y = mid_y + 0.01
                fa.head.y = mid_y + 0.01

    forearm_R = metarm.edit_bones.get("forearm.R")
    hand_R = metarm.edit_bones.get("hand.R")
    if forearm_R and hand_R:
        arm_vec_R = (forearm_R.tail - forearm_R.head).normalized()
        hand_R.tail = hand_R.head + arm_vec_R * 0.05
        hand_R.roll = forearm_R.roll

    forearm_L = metarm.edit_bones.get("forearm.L")
    hand_L = metarm.edit_bones.get("hand.L")
    if forearm_L and hand_L:
        arm_vec_L = (forearm_L.tail - forearm_L.head).normalized()
        hand_L.tail = hand_L.head + arm_vec_L * 0.05
        if hand_R:
            hand_L.roll = -hand_R.roll
        elif forearm_L:
            hand_L.roll = -forearm_L.roll


def setup_hi3_arm_parenting(rig):
    """Repair HI3 arm/leg/pelvis/skirt skin bindings and elbow pin parents in Edit Mode."""
    bones = rig.data.edit_bones
    for side in ("L", "R"):
        for source_name, parent_name in (
            (f"Bone_{side}_UpperArm_Twist_01", f"DEF-upper_arm.{side}"),
            (f"Bone_{side}_UpperArm_Twist_02", f"DEF-upper_arm.{side}.001"),
            (f"Bone_{side}_ForeArm_Twist_01", f"DEF-forearm.{side}"),
            (f"Bone_{side}_ForeArm_Twist_02", f"DEF-forearm.{side}.001"),
            (f"Bone_Elbow_{side}", f"DEF-upper_arm.{side}.001"),
            (f"Mobius_Bone_UpperArmTwist_{side}_01", f"DEF-upper_arm.{side}"),
            (f"Mobius_Bone_UpperArmTwist_{side}_02", f"DEF-upper_arm.{side}.001"),
            # This bone skins the forearm, despite its imported upper-arm parent.
            (f"Mobius_Bone_Twist_{side}", f"DEF-forearm.{side}"),
            (f"Elysia_Bone_UpperArmTwist_{side}_01", f"DEF-upper_arm.{side}"),
            (f"Elysia_Bone_UpperArmTwist_{side}_02", f"DEF-upper_arm.{side}.001"),
            (f"Elysia_Bone_Twist_{side}", f"DEF-forearm.{side}"),
            (f"Elysia_C1_Bone_Sleeve_{side}", f"DEF-forearm.{side}.001"),
            (f"Bone_{side}_Calf_Twist_01", f"DEF-shin.{side}"),
            (f"Bone_{side}_Calf_Twist_02", f"DEF-shin.{side}.001"),
            (f"Bone_ {side}_Calf_Twist_01", f"DEF-shin.{side}"),
            (f"Bone_ {side}_Calf_Twist_02", f"DEF-shin.{side}.001"),
            (f"Bone_Knee_{side}", f"DEF-thigh.{side}.001"),
            (f"Bone_C8_Ruarm_Sleeve_{side}_Root", f"DEF-upper_arm.{side}.001"),
            (f"Bone_C8_Rcalf_Ribbon_{side}_Root", f"DEF-shin.{side}.001"),
        ):
            child = bones.get(source_name)
            parent = bones.get(parent_name)
            if child is not None and parent is not None:
                child.use_connect = False
                child.parent = parent

        pin = bones.get(f"MCH-forearm_tweak-pin.parent.{side}")
        if pin is not None:
            # DEF-forearm -> pin -> forearm_tweak -> DEF-forearm is a cycle,
            # even when tweak_pin is zero. The parent switch supplies the frame.
            pin.use_connect = False
            pin.parent = None

    # Generic HI3 arm twist reparenting (e.g. Bip001 L/R ForeTwist, Bip001 L/RUpArmTwist,
    # Kiana_C6_Bone_L/R_ForeTwist, Kiana_C6_Bone_L/R_UpArmTwist, etc.).
    # In HI3 FBX files, ForeTwist is imported as a child of UpperArm (sibling of Forearm)
    # and UpArmTwist as a child of Clavicle (sibling of UpperArm), which tears the arm
    # apart as soon as the elbow or shoulder bends.
    import re
    for b in bones:
        if b.name.startswith(("DEF-", "ORG-", "MCH-")):
            continue
        low = b.name.lower()
        is_fore_twist = any(k in low for k in ("foretwist", "forearmtwist", "forearm_twist"))
        is_up_twist = any(k in low for k in ("uparmtwist", "upperarmtwist", "upperarm_twist"))
        if not (is_fore_twist or is_up_twist):
            continue

        side = None
        if re.search(r"(^|[\s_.\-])l([\s_.\-]|uparm|fore|$)", low) or low.endswith(".l"):
            side = "L"
        elif re.search(r"(^|[\s_.\-])r([\s_.\-]|uparm|fore|$)", low) or low.endswith(".r"):
            side = "R"
        if side is None:
            continue

        is_second = low.endswith(("02", "_2", ".2", "twist2"))
        if is_fore_twist:
            target_name = f"DEF-forearm.{side}.001" if is_second else f"DEF-forearm.{side}"
        else:
            target_name = f"DEF-upper_arm.{side}.001" if is_second else f"DEF-upper_arm.{side}"

        target = bones.get(target_name) or bones.get(target_name.replace(".001", ""))
        if target is not None and b.parent != target:
            b.use_connect = False
            b.parent = target

    def_spine = bones.get("DEF-spine")
    if def_spine is not None:
        for b in bones:
            b_low = b.name.lower()
            if "pelvistwist" in b_low:
                b.use_connect = False
                b.parent = def_spine
            elif b.name in (
                "Avater_Bone_MS_C1_04_01_Skirt_B_01",
                "Avater_Bone_MS_C1_04_01_Skirt_F_01",
            ):
                b.use_connect = False
                b.parent = def_spine


def setup_thumb_control_widgets(rig):
    """Keep thumb master widgets on the posed thumb when detail controls move."""
    for side in ("L", "R"):
        master = rig.pose.bones.get("thumb.01_master." + side)
        thumb = rig.pose.bones.get("ORG-thumb.01." + side)
        if master is not None and thumb is not None:
            master.custom_shape_transform = thumb


def reparent_hi3_orphan_bones(rigifyr, generated_bone_names, target_hip_parent):
    """Reparent orphan twist/ribbon/accessory/hair/weapon bones to DEF deform bones."""
    eb = rigifyr.data.edit_bones
    head_parent = eb.get("DEF-spine.006") or eb.get("DEF-head") or eb.get("head")
    spine_parent = eb.get("DEF-spine.002") or eb.get("DEF-spine.001") or target_hip_parent
    hand_r = eb.get("DEF-hand.R") or eb.get("hand.R")
    hand_l = eb.get("DEF-hand.L") or eb.get("hand.L")

    for eb_item in eb:
        if eb_item.parent is None and eb_item.name not in generated_bone_names:
            eb_low = eb_item.name.lower()
            if any(k in eb_low for k in ["head", "face", "hair", "ahoge", "braid", "bang", "ponytail", "pigtail", "eye"]):
                if head_parent:
                    eb_item.parent = head_parent
                    eb_item.use_connect = False
                    continue
            if any(k in eb_low for k in ["toygun", "kendama", "weapon", "gun", "prop", "mask"]):
                target_hand = hand_l if (".l" in eb_low or "_l" in eb_low or "left" in eb_low) else hand_r
                if target_hand:
                    eb_item.parent = target_hand
                    eb_item.use_connect = False
                    continue
            if any(k in eb_low for k in ["twist", "ribbon", "sleeve", "cuff", "part", "thighrepair", "bonecalf", "luarm", "ruarm", "calf", "arm", "leg", "knee", "elbow", "hips"]):
                side = ".L" if (".l" in eb_low or "_l" in eb_low or "l_" in eb_low or eb_low.endswith("l") or "left" in eb_low) else ".R"
                for limb_kw, def_target in [
                    ("elbow", f"DEF-forearm{side}"),
                    ("forearm", f"DEF-forearm{side}"),
                    ("upperarm", f"DEF-upper_arm{side}"),
                    ("luarm", "DEF-upper_arm.L"),
                    ("ruarm", "DEF-upper_arm.R"),
                    ("knee", f"DEF-shin{side}"),
                    ("calf", f"DEF-shin{side}"),
                    ("shin", f"DEF-shin{side}"),
                    ("hips", f"DEF-thigh{side}"),
                    ("thigh", f"DEF-thigh{side}"),
                ]:
                    if limb_kw in eb_low and def_target in eb:
                        eb_item.parent = eb[def_target]
                        eb_item.use_connect = False
                        break
                if eb_item.parent:
                    continue
            if any(k in eb_low for k in ["spine", "chest", "ribbon"]):
                if spine_parent:
                    eb_item.parent = spine_parent
                    eb_item.use_connect = False
                    continue
            if any(k in eb_low for k in ["dress", "skirt", "waist", "belt", "pelvis", "hip", "cloth"]):
                if target_hip_parent:
                    eb_item.parent = target_hip_parent
                    eb_item.use_connect = False
                    continue
            if target_hip_parent and not eb_item.name.startswith("WGT-"):
                eb_item.parent = target_hip_parent
                eb_item.use_connect = False


def retarget_hi3_meshes_and_bind_props(our_char, character_mesh_transforms, abadidea):
    """Retarget character meshes preserving world transforms and bind unparented props."""
    import bpy

    for obj_item in bpy.data.objects:
        if obj_item.type == "MESH" and obj_item.name in character_mesh_transforms:
            for mod in obj_item.modifiers:
                if mod.type == "ARMATURE":
                    mod.object = our_char
            if obj_item.parent and obj_item.parent.type == "ARMATURE" and obj_item.parent != our_char:
                obj_item.parent = our_char
            if obj_item.name in character_mesh_transforms:
                obj_item.parent = our_char
                obj_item.matrix_parent_inverse = our_char.matrix_world.inverted()
                obj_item.matrix_world = character_mesh_transforms[obj_item.name]
            for vg in obj_item.vertex_groups:
                if vg.name in abadidea:
                    target_def = abadidea[vg.name]
                    if target_def not in obj_item.vertex_groups:
                        vg.name = target_def

    for obj_item in bpy.data.objects:
        if obj_item.type != "MESH" or obj_item.name in character_mesh_transforms:
            continue
        if obj_item.name.startswith("WGT") or any(
            c.name.lower().startswith(("wgt", "wgts", "lights"))
            for c in obj_item.users_collection
        ):
            continue
        if obj_item.parent is None and len(obj_item.vertex_groups) == 0 and obj_item.data and len(obj_item.data.vertices) > 0:
            mw_saved = obj_item.matrix_world.copy()
            obj_item.parent = our_char
            obj_item.matrix_parent_inverse = our_char.matrix_world.inverted()
            obj_item.matrix_world = mw_saved
            vg = obj_item.vertex_groups.get("DEF-spine") or obj_item.vertex_groups.new(name="DEF-spine")
            vg.add(list(range(len(obj_item.data.vertices))), 1.0, "REPLACE")
            has_arm_mod = any(m.type == "ARMATURE" and m.object == our_char for m in obj_item.modifiers)
            if not has_arm_mod:
                arm_mod = obj_item.modifiers.new(name="Armature", type="ARMATURE")
                arm_mod.object = our_char


def align_hi3_head_driver(our_char):
    """Move Head Driver near head if far away and update its Child Of inverse."""
    import bpy

    try:
        head_driver_obj = (
            bpy.data.objects.get("Head Driver")
            or bpy.data.objects.get("Head Origin")
            or bpy.data.objects.get("Head Direction")
        )
        if head_driver_obj:
            head_b_ref = our_char.data.bones.get("head") or our_char.data.bones.get("DEF-spine.006")
            if head_b_ref:
                target_head_world = our_char.matrix_world @ head_b_ref.head_local
                if (head_driver_obj.location - target_head_world).length > 0.25:
                    head_driver_obj.location = target_head_world.copy()
                    bpy.context.view_layer.update()
            if "Child Of" in head_driver_obj.constraints:
                con = head_driver_obj.constraints["Child Of"]
                con.target = our_char
                con.subtarget = "head" if "head" in our_char.data.bones else "DEF-spine.006"
                head_pb = our_char.pose.bones.get(con.subtarget)
                if head_pb:
                    con.inverse_matrix = (our_char.matrix_world @ head_pb.matrix).inverted()
                bpy.context.view_layer.objects.active = head_driver_obj
                bpy.ops.constraint.childof_set_inverse(constraint="Child Of", owner="OBJECT")
    except Exception:
        pass


def collapse_hi3_eye_aliases(our_char, character_mesh_transforms):
    """Collapse duplicate eyetrack.001 / eyetrack_L.001 / eyetrack_R.001 aliases after joining."""
    import bpy

    eye_aliases = {
        b.name: b.name.rsplit(".", 1)[0]
        for b in our_char.data.bones
        if re.fullmatch(r"eyetrack(?:_[LR])?\.\d+", b.name)
        and b.name.rsplit(".", 1)[0] in our_char.data.bones
    }
    if not eye_aliases:
        return
    for pb in our_char.pose.bones:
        for constraint in pb.constraints:
            if getattr(constraint, "target", None) == our_char:
                subtarget = getattr(constraint, "subtarget", "")
                if subtarget in eye_aliases:
                    constraint.subtarget = eye_aliases[subtarget]
    driven_ids = [our_char] + [
        o.data.shape_keys
        for o in bpy.data.objects
        if o.name in character_mesh_transforms and o.data.shape_keys
    ]
    for driven in driven_ids:
        if driven.animation_data:
            for curve in driven.animation_data.drivers:
                for variable in curve.driver.variables:
                    for target in variable.targets:
                        if target.id == our_char and target.bone_target in eye_aliases:
                            target.bone_target = eye_aliases[target.bone_target]
    bpy.ops.object.mode_set(mode="EDIT")
    for name, canonical in eye_aliases.items():
        duplicate = our_char.data.edit_bones[name]
        for child in list(duplicate.children):
            child.use_connect = False
            child.parent = our_char.data.edit_bones[canonical]
        our_char.data.edit_bones.remove(duplicate)
    bpy.ops.object.mode_set(mode="OBJECT")


def filter_hi3_dummy_weapon_bones(ob, raw_weapon_bones):
    """Filter out dummy weapon/prop bones that have no weighted vertices or bone-parented meshes."""
    import bpy

    if not raw_weapon_bones:
        return raw_weapon_bones
    wb_names = {b.name for b in raw_weapon_bones}
    has_real_weapon_mesh = False
    for m_obj in bpy.context.scene.objects:
        if m_obj.type != "MESH":
            continue
        if m_obj.parent_type == "BONE" and m_obj.parent_bone in wb_names:
            has_real_weapon_mesh = True
            break
        if any(mod.type == "ARMATURE" and mod.object == ob for mod in m_obj.modifiers):
            vg_indices = {g.index for g in m_obj.vertex_groups if g.name in wb_names}
            if vg_indices and any(
                g.group in vg_indices and g.weight > 0.01
                for v in m_obj.data.vertices
                for g in v.groups
            ):
                has_real_weapon_mesh = True
                break
    if not has_real_weapon_mesh:
        print(f"[HI3 RIG] Weapon bones {[b.name for b in raw_weapon_bones]} have no mesh/weights; treating as unused.")
        return []
    return raw_weapon_bones


def position_hi3_eye_rig_edit(armature, left_eye_bone_name, right_eye_bone_name):
    """Position +EyeBone L/R A01.001 proxies and eyetrack/eyetrack_L/eyetrack_R in Edit Mode."""
    from mathutils import Vector

    eye_pairs = (
        (left_eye_bone_name, "+EyeBone L A01.001", "eyetrack_L"),
        (right_eye_bone_name, "+EyeBone R A01.001", "eyetrack_R"),
    )
    eye_positions = []
    head_ref = armature.edit_bones.get("head")
    master = armature.edit_bones.get("eyetrack")
    if master and head_ref:
        master.parent = head_ref
        master.use_connect = False
    for real_name, proxy_name, target_name in eye_pairs:
        real = armature.edit_bones.get(real_name) if real_name else None
        proxy = armature.edit_bones.get(proxy_name)
        target = armature.edit_bones.get(target_name)
        if not (real and proxy and target and head_ref):
            continue
        proxy.use_connect = False
        proxy.parent = head_ref
        proxy.head = real.head.copy()
        proxy.tail = proxy.head + Vector((0.0, -0.02, 0.0))
        proxy.roll = 0.0
        proxy.use_deform = False
        target.use_connect = False
        target.parent = master
        target.roll = 0.0
        target.head = Vector((real.head.x, -0.3, real.head.z))
        target.tail = target.head + Vector((0.0, 0.0, 0.01))
        eye_positions.append(target.head.copy())
    if master and eye_positions:
        master.roll = 0.0
        master.head = sum(eye_positions, Vector()) / len(eye_positions)
        master.tail = master.head + Vector((0.0, 0.0, 0.01))
    return eye_pairs, eye_positions


def bind_hi3_eye_constraints(our_char, eye_pairs):
    """Attach DAMPED_TRACK on eye proxies, COPY_ROTATION on eyes, and COPY_SCALE on weighted branches."""
    import bpy

    for real_name, proxy_name, target_name in eye_pairs:
        eye_bone = our_char.pose.bones.get(real_name) if real_name else None
        proxy = our_char.pose.bones.get(proxy_name)
        if not (eye_bone and proxy and target_name in our_char.pose.bones):
            continue
        track = next((c for c in proxy.constraints if c.type == "DAMPED_TRACK"), None)
        if track is None:
            track = proxy.constraints.new("DAMPED_TRACK")
        track.target = our_char
        track.subtarget = target_name
        track.track_axis = "TRACK_Y"
        co = eye_bone.constraints.new("COPY_ROTATION")
        co.name = "HI3 Eye Tracking"
        co.target = our_char
        co.subtarget = proxy_name
        co.target_space = "LOCAL_OWNER_ORIENT"
        co.owner_space = "LOCAL"

        eye_chain = [eye_bone, *eye_bone.children_recursive]
        weighted_names = set()
        for mesh in bpy.context.scene.objects:
            if mesh.type != "MESH" or mesh.find_armature() != our_char:
                continue
            groups = {
                group.index: group.name
                for group in mesh.vertex_groups
                if group.name in {bone.name for bone in eye_chain}
            }
            for vertex in mesh.data.vertices:
                weighted_names.update(
                    groups[weight.group]
                    for weight in vertex.groups
                    if weight.group in groups and weight.weight > 1e-6
                )
        scale_bones = [
            bone
            for bone in eye_chain
            if bone.name in weighted_names
            and not any(
                parent.name in weighted_names
                for parent in bone.parent_recursive
                if parent in eye_chain
            )
        ]
        for control_name in ("eyetrack", target_name):
            control = our_char.pose.bones.get(control_name)
            if control is None:
                continue
            control.lock_scale = (False, False, False)
            for scale_bone in scale_bones:
                scale = scale_bone.constraints.new("COPY_SCALE")
                scale.name = "HI3 Eye Scale " + control_name
                scale.target = our_char
                scale.subtarget = control_name
                scale.target_space = "LOCAL"
                scale.owner_space = "LOCAL"
                scale.use_offset = True


def size_hi3_head_controller_widget(rig_obj, eye_positions):
    """Size the head-controller custom shape from eye span instead of head bone tail."""
    import bpy
    from mathutils import Vector

    head_ctrl_shape = bpy.data.objects.get("head-control-shape")
    if not head_ctrl_shape or not rig_obj:
        return
    pb_hc = rig_obj.pose.bones.get("head-controller")
    if not pb_hc:
        return
    pb_hc.custom_shape = head_ctrl_shape
    eye_span = max((eye_positions[0] - eye_positions[-1]).length, 0.04) if len(eye_positions) > 1 else 0.06
    vertices = head_ctrl_shape.data.vertices
    bounds = [(min(v.co[i] for v in vertices), max(v.co[i] for v in vertices)) for i in range(3)]
    shape_span = max(hi - lo for lo, hi in bounds)
    center = Vector([(lo + hi) * 0.5 for lo, hi in bounds])
    widget_scale = eye_span * 1.25 / max(shape_span, 1e-5)
    pb_hc.use_custom_shape_bone_size = False
    pb_hc.custom_shape_scale_xyz = (widget_scale,) * 3
    pb_hc.custom_shape_translation = center * (eye_span * 3.0 / max(shape_span, 1e-5) - widget_scale)


def ensure_hi3_root_circle_shapes(this_obj):
    """Ensure all 3 concentric root circles (root, root.001, root.002) have distinct shapes & scales."""
    import bpy

    _rp_main = bpy.data.objects.get("root plate")
    _rp_mid = bpy.data.objects.get("root plate.001") or _rp_main
    _rp_inner = bpy.data.objects.get("root plate.002") or _rp_mid
    if _rp_main:
        _pb_r = this_obj.pose.bones.get("root")
        if _pb_r and not _pb_r.custom_shape:
            _pb_r.custom_shape = _rp_main
    if _rp_mid:
        _pb_r001 = this_obj.pose.bones.get("root.001")
        if _pb_r001:
            _pb_r001.custom_shape = _rp_mid
            _pb_r001.use_custom_shape_bone_size = False
            _pb_r001.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
    if _rp_inner:
        _pb_r002 = this_obj.pose.bones.get("root.002")
        if _pb_r002:
            _pb_r002.custom_shape = _rp_inner
            _pb_r002.use_custom_shape_bone_size = False
            _pb_r002.custom_shape_scale_xyz = (0.85, 0.85, 0.85)


def finalize_hi3_widgets_and_cleanup(
    our_char,
    eye_control_shapes,
    left_eye_exists,
    right_eye_exists,
    no_eyes,
    finger_curl_fn,
):
    """Finalize HI3 eye/thumb/hand/breast widgets, remove unused eye bones, and enable preserve volume."""
    import bpy
    from mathutils import Matrix, Vector

    for name, shape in (eye_control_shapes or {}).items():
        if shape is None:
            continue
        pb = our_char.pose.bones.get(name)
        if pb is None:
            continue
        pb.custom_shape = shape
        pb.custom_shape_transform = None
        pb.custom_shape_translation = (0, 0, 0)
        pb.custom_shape_rotation_euler = (0, 0, 0)
        pb.use_custom_shape_bone_size = True
        pb.custom_shape_scale_xyz = (6.5, 5.0, 1.0) if name == "eyetrack" else (2.0, 2.0, 2.0)
        pb.bone.hide = False
        shape.hide_viewport = True
        shape.hide_render = True
    our_char.data.show_bone_custom_shapes = True

    unused_eye_bones = set()
    for exists, side, proxy in (
        (left_eye_exists, "L", "+EyeBone L A01.001"),
        (right_eye_exists, "R", "+EyeBone R A01.001"),
    ):
        if not exists:
            unused_eye_bones.update(("eyetrack_" + side, proxy))
    if no_eyes:
        unused_eye_bones.add("eyetrack")
    if unused_eye_bones:
        bpy.context.view_layer.objects.active = our_char
        bpy.ops.object.mode_set(mode="EDIT")
        for name in unused_eye_bones:
            bone = our_char.data.edit_bones.get(name)
            if bone is not None:
                our_char.data.edit_bones.remove(bone)
        bpy.ops.object.mode_set(mode="OBJECT")

    setup_thumb_control_widgets(our_char)
    try:
        finger_curl_fn(our_char, verify_curl_polarity=True)
    except Exception as e_fng:
        print(f"[HI3 RIG] Finger scale controls notice: {e_fng}")

    for side in ("L", "R"):
        pb = our_char.pose.bones.get("hand_ik." + side)
        if pb and pb.custom_shape:
            hand = our_char.data.bones["DEF-hand." + side]
            middle = our_char.data.bones["DEF-f_middle.01." + side]
            index = our_char.data.bones["DEF-f_index.01." + side]
            pinky = our_char.data.bones["DEF-f_pinky.01." + side]
            forward = (middle.head_local - hand.head_local).normalized()
            palm_width = index.head_local - pinky.head_local
            dorsal = forward.cross(palm_width).normalized()
            if dorsal.dot(middle.matrix_local.to_3x3().col[2]) < 0:
                dorsal.negate()
            width_axis = dorsal.cross(forward).normalized()
            widget_axes = Matrix((dorsal, forward, width_axis)).transposed()
            bone_axes_inverse = pb.bone.matrix_local.to_3x3().inverted()
            rotation = bone_axes_inverse @ widget_axes
            base = Vector((0, min(v.co.y for v in pb.custom_shape.data.vertices), 0))
            pb.custom_shape_transform = None
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (0.85,) * 3
            pb.custom_shape_rotation_euler = rotation.to_euler()
            pb.custom_shape_translation = -(rotation @ (base * 0.85)) + bone_axes_inverse @ (dorsal * 0.025)

    breast_controls = [our_char.pose.bones.get("breast." + side) for side in ("L", "R")]
    breast_controls = [c for c in breast_controls if c]
    if breast_controls:
        shape_name = "WGT-" + our_char.name + "_breast"
        breast_shape = bpy.data.objects.get(shape_name)
        if breast_shape is None:
            shape_mesh = bpy.data.meshes.new(shape_name)
            vertices = [(0.5 * cos(2 * pi * i / 32), 0.0, 0.5 * sin(2 * pi * i / 32)) for i in range(32)]
            shape_mesh.from_pydata(vertices, [(i, (i + 1) % 32) for i in range(32)], [])
            breast_shape = bpy.data.objects.new(shape_name, shape_mesh)
            wgt_coll = (
                next((c for c in our_char.users_collection[0].children if c.name.startswith("WGTS")), None)
                or next((c for c in bpy.data.collections if c.name.startswith("WGTS_")), None)
                or our_char.users_collection[0]
            )
            wgt_coll.objects.link(breast_shape)
            breast_shape.hide_render = True
            breast_shape.hide_viewport = True
            try:
                breast_shape.hide_set(True)
            except RuntimeError:
                pass
        breast_meshes = [
            m
            for m in bpy.context.scene.objects
            if m.type == "MESH"
            and not m.hide_viewport
            and not m.hide_get()
            and "shadow" not in m.name.lower()
            and any(mod.type == "ARMATURE" and mod.object == our_char for mod in m.modifiers)
        ]
        rig_inverse = our_char.matrix_world.inverted()
        for control in breast_controls:
            chain = {control.name, *(b.name for b in control.bone.children_recursive)}
            def_bone = our_char.data.bones.get("DEF-" + control.name)
            if def_bone:
                chain.add(def_bone.name)
                chain.update(b.name for b in def_bone.children_recursive)
            target = control.bone.tail_local.copy()
            clearance = max(0.01, control.length * 0.2)
            region = []
            region_weight = 0.0
            for mesh in breast_meshes:
                groups = {g.index for g in mesh.vertex_groups if g.name in chain}
                if not groups:
                    continue
                to_rig = rig_inverse @ mesh.matrix_world
                samples = []
                for vertex in mesh.data.vertices:
                    weight = sum(g.weight for g in vertex.groups if g.group in groups)
                    if weight > 0.1:
                        samples.append((to_rig @ vertex.co, weight))
                total_weight = sum(w for _, w in samples)
                if total_weight > region_weight:
                    region, region_weight = samples, total_weight
            display_size = max(0.08, control.length * 0.85)
            if region:
                center = sum((p * w for p, w in region), Vector()) / region_weight
                target.x, target.z = center.x, center.z
                target.y = min(p.y for p, _ in region) - clearance
                width = max(p.x for p, _ in region) - min(p.x for p, _ in region)
                height = max(p.z for p, _ in region) - min(p.z for p, _ in region)
                display_size = max(0.06, min(width, height) * 0.85)
            target.x += display_size * 0.05 * (1 if control.name.endswith(".L") else -1)
            transform = control.custom_shape_transform or control
            inverse = transform.bone.matrix_local.to_3x3().normalized().inverted()
            control.custom_shape = breast_shape
            control.use_custom_shape_bone_size = False
            control.custom_shape_scale_xyz = (display_size,) * 3
            control.custom_shape_rotation_euler = inverse.to_euler("XYZ")
            control.custom_shape_translation = inverse @ (target - transform.bone.head_local)

    for side in ("L", "R"):
        h_ik = our_char.pose.bones.get("hand_ik." + side)
        fa_b = our_char.data.bones.get("DEF-forearm." + side)
        fa_len = (fa_b.length * 2.0) if fa_b else 0.25
        if h_ik and not h_ik.use_custom_shape_bone_size:
            s = max(1.1, fa_len * 4.0)
            h_ik.custom_shape_scale_xyz = (s, s, s)
        h_piv = our_char.pose.bones.get("hand_ik_pivot." + side)
        if h_piv and not h_piv.use_custom_shape_bone_size:
            s = max(1.0, fa_len * 3.5)
            h_piv.custom_shape_scale_xyz = (s, s, s)

    for m_obj in bpy.context.scene.objects:
        if m_obj.type == "MESH":
            for mod in m_obj.modifiers:
                if mod.type == "ARMATURE" and mod.object == our_char:
                    mod.use_deform_preserve_volume = True
