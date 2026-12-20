"""Shared Post-Rigify passes consolidated from bip001_rigify_core, ZZZ, NPC, and GI rig scripts.

Pure-Python importable (zero top-level ``bpy`` or ``mathutils`` imports) and free of
global ``bpy.data.materials`` / ``bpy.data.node_groups`` sweeps.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

STANDARD_RENAME_BONES_LIST: Tuple[Tuple[str, str], ...] = (
    ("root", "root.002"),
    ("root-inner", "root.001"),
    ("root-outer", "root"),
    ("torso", "torso.002"),
    ("torso-inner", "torso.001"),
    ("torso-outer", "torso"),
    ("ik-pivot-L", "foot_ik_pivot.L"),
    ("mch-ik-pivot-L", "MCH-foot_ik_pivot.L"),
    ("ik-sub-pivot-L", "foot_ik_sub.L"),
    ("ik-target-L", "MCH-thigh_ik_target_sub.L"),
    ("ik-pivot-R", "foot_ik_pivot.R"),
    ("mch-ik-pivot-R", "MCH-foot_ik_pivot.R"),
    ("ik-sub-pivot-R", "foot_ik_sub.R"),
    ("ik-target-R", "MCH-thigh_ik_target_sub.R"),
    ("hand_ik.L", "hand_ik_wrist.L"),
    ("hand-ik-L", "hand_ik.L"),
    ("hand-ik-pivot-L", "hand_ik_pivot.L"),
    ("mch-hand-ik-pivot-L", "MCH-hand_ik_pivot.L"),
    ("mch-hand-ik-wrist-L", "MCH-hand_ik_wrist.L"),
    ("hand_ik.R", "hand_ik_wrist.R"),
    ("hand-ik-R", "hand_ik.R"),
    ("hand-ik-pivot-R", "hand_ik_pivot.R"),
    ("mch-hand-ik-pivot-R", "MCH-hand_ik_pivot.R"),
    ("mch-hand-ik-wrist-R", "MCH-hand_ik_wrist.R"),
)

DEFAULT_CHILD_OF_BONES: Tuple[str, ...] = (
    "hand-ik-L",
    "hand-ik-R",
    "foot_ik.R",
    "foot_ik.L",
    "torso-outer",
    "root",
)

COLORWHEEL_OBJECT_NAMES: Tuple[str, ...] = (
    "ColorWheel-Ambient",
    "ColorWheel-Fresnel",
    "ColorWheel-Lit",
    "ColorWheel-RimLit",
    "ColorWheel-RimShadow",
    "ColorWheel-Shadow",
    "ColorWheel-SoftLit",
    "ColorWheel-SoftShadow",
)

GI_FACE_PLATE_BONE_NAMES: Tuple[str, ...] = (
    "plate-border",
    "Plate",
    "Brow-Trouble-R-Control",
    "Brow-Trouble-L-Control",
    "Brow-Shy-R-Control",
    "Brow-Shy-L-Control",
    "Brow-Angry-R-Control",
    "Brow-Angry-L-Control",
    "Brow-Smily-R-Control",
    "Brow-Smily-L-Control",
    "Brow-R-Control",
    "Brow-L-Control",
    "extras-panel",
    "Eye-Up-Control",
    "Eye-Tired-Control",
    "Eye-Wail-Control",
    "Eye-Ha-Control",
    "Wink-Control-R",
    "Eye-WinkA-Control",
    "Eye-WinkB-Control",
    "Eye-WinkC-Control",
    "Wink-Control-L",
    "Eye-Down-Control",
    "Eye-Jito-Control",
    "Eye-Hostility-Control",
    "Eye-LowerEyelid-Control",
    "Eye-Star-Control",
    "Eye-Pupil-Control",
    "Mouth-Control",
    "Mouth-Smile1-Control",
    "Mouth-Smile2-Control",
    "Mouth-Angry1-Control",
    "Mouth-Angry2-Control",
    "Mouth-Angry3-Control",
    "Mouth-Fury1-Control",
    "Mouth-Doya1-Control",
    "Mouth-Doya2-Control",
    "Mouth-Pero1-Control",
    "Mouth-Pero2-Control",
    "Mouth-Neko1-Control",
    "Mouth-Default-Control",
)

_PHYSICS_IGNORE_LIST = frozenset(
    {
        "+UpperArmTwistA02.L",
        "+UpperArmTwistA01.L",
        "+UpperArmTwistA01.R",
        "+UpperArmTwistA02.R",
        "eye.R",
        "eye.L",
        "+ToothBone D A01",
        "+ToothBone U A01",
        "+ToothBone A A01",
        "+EyeBone L A01",
        "+EyeBoneA02.L",
        "+EyeBone R A01",
        "+EyeBoneA02.R",
        "+EyeBone R A01.001",
        "+EyeBone L A01.001",
        "+PelvisTwist CF A01",
        "+ForeArmTwistSA01.R",
        "+ForeArmTwistSA01.L",
        "+ShoulderSA01.L",
        "+ShoulderSA01.R",
        "+ElbowSA01.R",
        "+ElbowSA01.L",
        "+KneeFA01.R",
        "+KneeFA01.L",
        "+SkirtAllF CF A01",
        "+ForearmTwistSA01.R",
        "+ForearmTwistSA01.L",
        "+ThighTwistSA01.R",
        "+ThighTwistSA01.L",
    }
)

_DEF_LAYER_BONES: Tuple[str, ...] = (
    "DEF-thigh.L",
    "DEF-thigh.R",
    "DEF-shin.L",
    "DEF-shin.R",
    "DEF-foot.L",
    "DEF-foot.R",
    "DEF-spine.001",
    "DEF-spine.002",
    "DEF-spine.003",
    "DEF-spine.004",
    "DEF-spine.006",
    "+UpperArmTwistA02.L",
    "+UpperArmTwistA02.R",
    "DEF-forearm.L",
    "DEF-forearm.R",
    "DEF-hand.R",
    "DEF-hand.L",
    "DEF-shoulder.R",
    "DEF-shoulder.L",
)


def deselect_all_pose_bones() -> None:
    """Deselect all pose bones safely across Blender 4.x and 5.1+."""
    import bpy

    try:
        for bone in bpy.context.active_object.pose.bones:
            bone.bone.select = False
    except AttributeError:
        try:
            bpy.ops.pose.select_all(action="DESELECT")
        except Exception:
            pass


def add_default_child_of_constraints(
    rig_obj: Any,
    enabled: bool = True,
    *,
    bones: Sequence[str] = DEFAULT_CHILD_OF_BONES,
) -> None:
    """Add empty CHILD_OF constraints to standard IK limbs, torso-outer, and root."""
    if not enabled or rig_obj is None or not getattr(rig_obj, "pose", None):
        return
    for bone_name in bones:
        pb = rig_obj.pose.bones.get(bone_name)
        if pb is not None:
            pb.constraints.new("CHILD_OF")


def build_standard_rig_ui_splices(
    rig_char_id: str,
    *,
    split_factor: float = 0.55,
    settings_mode: str = "standard",
) -> List[Dict[str, str]]:
    """Build the 15 canonical Rigify rig_ui.py splices for humanoid setup rigs."""

    def _limb_pin(pin_bone: str, gear_bone: str, tweak_bone: str, text: str) -> str:
        return (
            f"\n        if is_selected({{'{pin_bone}'}}):"
            f"\n            layout.prop(pose_bones['{tweak_bone}'], '[\"tweak_pin\"]', text='{text}', slider=True)"
            f"\n        if is_selected({{'{gear_bone}'}}):"
            f"\n            layout.prop(pose_bones['{tweak_bone}'], '[\"tweak_pin\"]', text='{text}', slider=True)"
        )

    def _parent_switch(bone: str) -> str:
        return (
            f"\n        if is_selected({{'{bone}'}}):"
            f"\n            group1 = layout.row(align=True)"
            f"\n            group2 = group1.split(factor={split_factor}, align=True)"
            f"\n            props = group2.operator('pose.rigify_switch_parent_{rig_char_id}', text='Parent Switch', icon='DOWNARROW_HLT')"
            f"\n            props.bone = '{bone}'"
            f"\n            props.prop_bone = '{bone}'"
            f"\n            props.prop_id='parent_switch'"
            f"\n            props.parent_names = '[\"None\", \"root\", \"root.001\", \"root.002\", \"torso\", \"chest\"]'"
            f"\n            props.locks = (False, False, False)"
            f"\n            group2.prop(pose_bones['{bone}'], '[\"parent_switch\"]', text='')"
            f"\n            props = group1.operator('pose.rigify_switch_parent_bake_{rig_char_id}', text='', icon='ACTION_TWEAK')"
            f"\n            props.bone = '{bone}'"
            f"\n            props.prop_bone='{bone}'"
            f"\n            props.prop_id='parent_switch'"
            f"\n            props.parent_names='[\"None\", \"root\", \"root.001\", \"root.002\", \"torso\", \"chest\"]'"
            f"\n            props.locks = (False, False, False)"
        )

    def _ik_switch(bone: str, prop1: str, prop2: str) -> str:
        return (
            f"\n        if is_selected({{'{bone}'}}):"
            f"\n            group1 = layout.row(align=True)"
            f"\n            group2 = group1.split(factor={split_factor}, align=True)"
            f"\n            props = group2.operator('pose.rigify_switch_parent_{rig_char_id}', text='Parent Switch', icon='DOWNARROW_HLT')"
            f"\n            props.bone = '{prop1}'"
            f"\n            props.prop_bone = '{prop2}'"
            f"\n            props.prop_id='IK_parent'"
            f"\n            props.parent_names = '[\"None\", \"root\", \"root.001\", \"root.002\", \"torso\", \"chest\"]'"
            f"\n            props.locks = (False, False, False)"
            f"\n            group2.prop(pose_bones['{prop2}'], '[\"IK_parent\"]', text='')"
            f"\n            props = group1.operator('pose.rigify_switch_parent_bake_{rig_char_id}', text='', icon='ACTION_TWEAK')"
            f"\n            props.bone = '{prop1}'"
            f"\n            props.prop_bone='{prop2}'"
            f"\n            props.prop_id='IK_parent'"
            f"\n            props.parent_names='[\"None\", \"root\", \"root.001\", \"root.002\", \"torso\", \"chest\"]'"
            f"\n            props.locks = (False, False, False)"
        )

    if settings_mode == "genshin":
        settings_slider = (
            '\n        if is_selected({"plate-settings"}):'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Use Head Controller"]\', text="Use Head Tracker Controller", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Head Follow"]\', text="Head Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Neck Follow"]\', text="Neck Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Toggle Eyelid Constraints"]\', text="Auto Eyelid Constraints", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Toggle Shoulder Constraints"]\', text="Auto Shoulder Constraints", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Toggle Skirt Constraints"]\', text="Auto Skirt Constraints", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["EyeCorrection"]\', text="Adjust Pupil Wink Distance", slider=True)'
        )
    elif settings_mode == "zzz":
        settings_slider = (
            '\n        if is_selected({"plate-settings"}):'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Use Head Controller"]\', text="Use Head Tracker Controller", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Head Follow"]\', text="Head Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Neck Follow"]\', text="Neck Follow", slider=True)'
            '\n            if "Skirt_Auto" in pose_bones["plate-settings"]:'
            '\n                layout.prop(pose_bones["plate-settings"], \'["Skirt_Auto"]\', text="Skirt Auto", slider=True)'
            '\n            if "Skirt_Follow" in pose_bones["plate-settings"]:'
            '\n                layout.prop(pose_bones["plate-settings"], \'["Skirt_Follow"]\', text="Skirt Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["EyeCorrection"]\', text="Adjust Pupil Wink Distance", slider=True)'
        )
    else:
        settings_slider = (
            '\n        if is_selected({"plate-settings"}):'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Use Head Controller"]\', text="Use Head Tracker Controller", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Head Follow"]\', text="Head Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Neck Follow"]\', text="Neck Follow", slider=True)'
            '\n            layout.prop(pose_bones["plate-settings"], \'["Adjust Pupil Distance"]\', text="Adjust Pupil Distance", slider=True)'
        )

    head_controller_slider = (
        '\n        if is_selected({"head-controller"}):'
        '\n            layout.prop(pose_bones["plate-settings"], \'["Use Head Controller"]\', text="Use Head Tracker Controller", slider=True)'
        '\n        if is_selected({"head"}):'
        '\n            layout.prop(pose_bones["plate-settings"], \'["Use Head Controller"]\', text="Use Head Tracker Controller", slider=True)'
    )

    divider = "num_rig_separators[0] += 1"
    return [
        {"divider": divider, "text": _parent_switch("forearm_tweak-pin.L")},
        {"divider": divider, "text": _limb_pin("forearm_tweak-pin.L", "upper_arm_parent.L", "forearm_tweak.L", "Elbow Pin")},
        {"divider": divider, "text": _parent_switch("forearm_tweak-pin.R")},
        {"divider": divider, "text": _limb_pin("forearm_tweak-pin.R", "upper_arm_parent.R", "forearm_tweak.R", "Elbow Pin")},
        {"divider": divider, "text": _ik_switch("hand_ik_pivot.L", "hand_ik.L", "upper_arm_parent.L")},
        {"divider": divider, "text": _ik_switch("hand_ik_pivot.R", "hand_ik.R", "upper_arm_parent.R")},
        {"divider": divider, "text": _ik_switch("foot_ik_pivot.L", "foot_ik.L", "thigh_parent.L")},
        {"divider": divider, "text": _ik_switch("foot_ik_pivot.R", "foot_ik.R", "thigh_parent.R")},
        {"divider": divider, "text": _parent_switch("shin_tweak-pin.L")},
        {"divider": divider, "text": _limb_pin("shin_tweak-pin.L", "thigh_parent.L", "shin_tweak.L", "Knee Pin")},
        {"divider": divider, "text": _parent_switch("shin_tweak-pin.R")},
        {"divider": divider, "text": _limb_pin("shin_tweak-pin.R", "thigh_parent.R", "shin_tweak.R", "Knee Pin")},
        {"divider": divider, "text": settings_slider},
        {"divider": divider, "text": head_controller_slider},
        {"divider": divider, "text": _parent_switch("head-controller")},
    ]


def reparent_breast_sub_bones(
    armature_obj: Any,
    *,
    extra_keywords: Sequence[str] = (),
) -> None:
    """Parent secondary breast bones (breast.L.001, skn_l_chest, etc.) to DEF-breast.L/R."""
    import bpy

    try:
        if not (armature_obj and armature_obj.type == "ARMATURE"):
            return
        bpy.context.view_layer.objects.active = armature_obj
        bpy.ops.object.mode_set(mode="EDIT")
        eb = armature_obj.data.edit_bones
        def_l = eb.get("DEF-breast.L") or eb.get("breast.L")
        def_r = eb.get("DEF-breast.R") or eb.get("breast.R")
        skip = {
            "breast.L",
            "breast.R",
            "DEF-breast.L",
            "DEF-breast.R",
            "ORG-breast.L",
            "ORG-breast.R",
            "MCH-breast.L",
            "MCH-breast.R",
        }
        for b in eb:
            b_low = b.name.lower()
            if b.name in skip:
                continue
            if (
                "breast.l" in b_low
                or "breast_l" in b_low
                or "skn_l_chest" in b_low
                or "chest_l" in b_low
                or "+breast l" in b_low
                or any(f"{kw}l" in b_low for kw in extra_keywords)
            ) and def_l:
                b.parent = def_l
                b.use_connect = False
            elif (
                "breast.r" in b_low
                or "breast_r" in b_low
                or "skn_r_chest" in b_low
                or "chest_r" in b_low
                or "+breast r" in b_low
                or any(f"{kw}r" in b_low for kw in extra_keywords)
            ) and def_r:
                b.parent = def_r
                b.use_connect = False
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception as ex:
        print(f"[DEBUG] breast sub-bones parenting warning: {ex}")


def drive_lighting_colorwheels(
    armature_data: Any,
    lighting_panel_rig_obj: Any,
    is_version_4: bool,
    *,
    log_prefix: str = "RIG",
    require_lighting_panel: bool = False,
    hide_all_colorwheels_render: bool = True,
) -> None:
    """Bind ColorWheel viewport visibility to the Lighting bone collection/layer."""
    import bpy

    if require_lighting_panel and not lighting_panel_rig_obj:
        return

    path = 'collections["Lighting"].is_visible' if is_version_4 else "layers[1]"
    for obj_name in COLORWHEEL_OBJECT_NAMES:
        driver_obj = bpy.data.objects.get(obj_name)
        if not driver_obj:
            continue
        try:
            driver_obj.hide_render = True
        except Exception:
            pass
        try:
            driver = driver_obj.driver_add("hide_viewport").driver
            driver.type = "SCRIPTED"
            driver.expression = "not is_visible"
            var = driver.variables.new() if not driver.variables else driver.variables[0]
            var.name = "is_visible"
            var.type = "SINGLE_PROP"
            var.targets[0].id_type = "ARMATURE"
            var.targets[0].id = armature_data
            var.targets[0].data_path = path
        except Exception as ex:
            print(f"[{log_prefix}] drive_visibility_with_prop notice for {obj_name}: {ex}")

    if hide_all_colorwheels_render:
        for obj in bpy.data.objects:
            if "colorwheel" in obj.name.lower():
                try:
                    obj.hide_render = True
                except Exception:
                    pass


def configure_initial_layer_visibility(
    rig_obj: Any,
    lighting_panel_rig_obj: Any,
    is_version_4: bool,
    *,
    include_props: bool = True,
    include_weapon: bool = False,
    include_hair_clothes_cage: bool = True,
    include_light_panel_collections: bool = True,
    blender3_layer21: bool = False,
) -> None:
    """Apply initial Rigify bone layer/collection visibility flags."""
    if not rig_obj or not getattr(rig_obj, "data", None):
        return
    data = rig_obj.data
    if not is_version_4:
        for x in range(1, 29):
            data.layers[x] = False
        data.layers[0] = True
        data.layers[1] = bool(lighting_panel_rig_obj)
        for idx in (3, 5, 7, 10, 13, 16, 28):
            data.layers[idx] = True
        if blender3_layer21:
            data.layers[21] = True
        for idx in (4, 6, 8, 11, 14, 17, 20, 22, 26):
            data.layers[idx] = False
        return

    colls = data.collections
    hidden = [
        "Tweaks",
        "Pivots & Pins",
        "Offsets",
        "Torso (FK)",
        "Fingers (Detail)",
        "Arm.L (FK)",
        "Arm.R (FK)",
        "Leg.L (FK)",
        "Leg.R (FK)",
        "Other",
    ]
    if include_props:
        hidden.append("Props")
    if include_weapon:
        hidden.append("Weapon")
    if include_hair_clothes_cage:
        hidden.extend(["Hair", "Clothes", "Cage"])
    if include_light_panel_collections:
        hidden.append("Light Panel Extras")

    for name in hidden:
        if name in colls:
            colls[name].is_visible = False
    if include_light_panel_collections and "Light Panel" in colls:
        colls["Light Panel"].is_visible = True
    if "Face" in colls:
        colls["Face"].is_visible = True


def assign_bone_to_collection(
    rig_obj: Any,
    bone_name: str,
    layer: int,
    collection: str,
    *,
    is_version_4: bool = True,
    second_coll: str = "None",
) -> None:
    """Assign a single bone on ``rig_obj`` to a Blender 4+ bone collection or 3.x layer."""
    if not rig_obj or not getattr(rig_obj, "data", None):
        return
    arm_data = rig_obj.data
    if bone_name not in arm_data.bones:
        return
    b = arm_data.bones[bone_name]
    if is_version_4:
        if collection == "Other":
            for coll in list(b.collections):
                if coll.name != "Other":
                    try:
                        coll.unassign(b)
                    except Exception:
                        pass
        target_coll = arm_data.collections.get(collection)
        if not target_coll:
            target_coll = arm_data.collections.new(collection)
        target_coll.assign(b)
        if second_coll != "None":
            sec_coll = arm_data.collections.get(second_coll)
            if not sec_coll:
                sec_coll = arm_data.collections.new(second_coll)
            sec_coll.assign(b)
        if collection != "Other" and second_coll != "Other" and "Other" in arm_data.collections:
            try:
                arm_data.collections["Other"].unassign(b)
            except Exception:
                pass
    else:
        b.layers[layer] = True
        for i in range(32):
            if i != layer:
                b.layers[i] = False


def assign_standard_bone_collections(
    this_obj: Any,
    *,
    is_version_4: bool,
    lighting_panel_rig_obj: Any = None,
    detected_weapon_bone_names: Iterable[str] = (),
    all_skirt_deform_bones: Iterable[str] = (),
    all_skirt_tip_bones: Iterable[str] = (),
    include_eyetrack_in_face: bool = False,
    include_gi_face_plate_bones: bool = False,
    add_rim_lighting_bones: bool = False,
    move_eyebone_proxies_to_other: bool = False,
    include_vis_ik_targets: bool = False,
    detect_weapons_in_collections: bool = True,
    exclude_clothing_weapon_false_positives: bool = True,
    skip_main_breast_in_physics: bool = False,
    include_digit_clothes_fallback: bool = True,
    remove_empty_weapon_collection: bool = False,
    run_def_layer: bool = True,
    finalize_root_and_face_collections: bool = True,
    post_physics_hook: Optional[Callable[[Any], None]] = None,
    post_def_hook: Optional[Callable[[Any], None]] = None,
) -> None:
    """Assign all standard Rigify, Lighting, Face, Physics, Cage, and Root bone collections."""
    import bpy

    if not this_obj or not getattr(this_obj, "data", None):
        return
    bpy.context.view_layer.objects.active = this_obj
    arm_data = this_obj.data
    weapon_set = set(detected_weapon_bone_names or ())
    skirt_deform_set = set(all_skirt_deform_bones or ())
    skirt_tip_set = set(all_skirt_tip_bones or ())

    def bone_to_layer(bone: str, layer: int, collection: str, second_coll: str = "None") -> None:
        assign_bone_to_collection(
            this_obj,
            bone,
            layer,
            collection,
            is_version_4=is_version_4,
            second_coll=second_coll,
        )

    # Move bones from Tweaks
    for bname in (
        "thigh_tweak.L", "thigh_tweak.L.001", "shin_tweak.L", "shin_tweak.L.001",
        "thigh_tweak.R", "thigh_tweak.R.001", "shin_tweak.R", "shin_tweak.R.001",
        "foot_tweak.L", "foot_tweak.R",
        "upper_arm_tweak.L", "upper_arm_tweak.L.001", "forearm_tweak.L", "forearm_tweak.L.001",
        "upper_arm_tweak.R", "upper_arm_tweak.R.001", "forearm_tweak.R", "forearm_tweak.R.001",
        "hand_tweak.L", "hand_tweak.R",
        "tweak_spine", "tweak_spine.001", "tweak_spine.002", "tweak_spine.003", "tweak_spine.004",
        "breast.L", "breast.R",
    ):
        bone_to_layer(bname, 18, "Tweaks")

    # Offsets
    for bname in ("foot_ik_sub.L", "foot_ik_sub.R", "hand_ik_wrist.L", "hand_ik_wrist.R"):
        bone_to_layer(bname, 26, "Offsets")

    # Pivots & Pins
    for bname in (
        "forearm_tweak-pin.L", "forearm_tweak-pin.R", "hand_ik_pivot.L", "hand_ik_pivot.R",
        "shin_tweak-pin.L", "shin_tweak-pin.R", "foot_ik_pivot.L", "foot_ik_pivot.R",
    ):
        bone_to_layer(bname, 19, "Pivots & Pins")

    # Face
    if include_eyetrack_in_face:
        bone_to_layer("eyetrack", 0, "Face")
        bone_to_layer("eyetrack_L", 0, "Face")
        bone_to_layer("eyetrack_R", 0, "Face")
    bone_to_layer("head-controller", 0, "Face")
    if include_gi_face_plate_bones:
        bone_to_layer("plate-settings", 0, "Face")
        bone_to_layer("Plate", 0, "Face")
        for bname in GI_FACE_PLATE_BONE_NAMES:
            bone_to_layer(bname, 0, "Face")
        plate_pb = this_obj.pose.bones.get("Plate") if getattr(this_obj, "pose", None) else None
        if plate_pb is not None:
            plate_pb.bone.hide_select = True

    # Torso
    for bname in ("head", "neck", "chest", "torso", "hips"):
        bone_to_layer(bname, 3, "Torso (IK)")
    for bname in ("torso.001", "torso.002"):
        bone_to_layer(bname, 26, "Offsets")
    for bname in ("spine_fk.003", "spine_fk.002", "spine_fk.001", "spine_fk"):
        bone_to_layer(bname, 4, "Torso (FK)")

    # Fingers
    finger_bases = ("thumb", "f_index", "f_middle", "f_ring", "f_pinky")
    for fname in finger_bases:
        for side in (".L", ".R"):
            bone_to_layer(f"{fname}.01_master{side}", 5, "Fingers")
            for sub in ("01", "02", "03"):
                bone_to_layer(f"{fname}.{sub}{side}", 6, "Fingers (Detail)")
            bone_to_layer(f"{fname}.01{side}.001", 6, "Fingers (Detail)")
            bone_to_layer(f"{fname}.01_ik{side}", 6, "Fingers (Detail)")

    # Lighting
    if lighting_panel_rig_obj:
        for bname in (
            "Ambient", "SoftLit", "Lit", "SoftShadow", "Shadow",
            "RimShadow", "Rim Lit", "RimX", "RimY", "RimLitPin",
            "ShadowOffset", "ShadowPin", "LitPin", "AmbientPin",
            "RimShadowPin", "SoftShadowPin",
        ):
            bone_to_layer(bname, 1, "Lighting")
        if add_rim_lighting_bones:
            bone_to_layer("Rim.L", 1, "Lighting")
            bone_to_layer("Rim.R", 1, "Lighting")
        for bname in (
            "Lighting Panel", "AmbientColor", "SoftLitColor", "LitColor",
            "SoftShadowColor", "ShadowColor", "RimLitColor", "RimShadowColor",
            "FresnelColor", "Fresnel", "FresnelPin", "LightingPanel", "Panel",
        ):
            bone_to_layer(bname, 1, "Lighting")
        for b in arm_data.bones:
            if "lighting" in b.name.lower() or "fresnel" in b.name.lower() or "rim" in b.name.lower():
                bone_to_layer(b.name, 1, "Lighting")

    # Other / MCH
    if move_eyebone_proxies_to_other:
        for bname in ("+EyeBone L A01.001", "+EyeBone R A01.001"):
            try:
                bone_to_layer(bname, 25, "Other")
            except Exception:
                pass
    for bname in (
        "thigh_ik.L", "thigh_ik.R", "toe_ik.L", "toe_ik.R", "foot_heel_ik.L", "foot_heel_ik.R",
        "upper_arm_ik.L", "upper_arm_ik.R", "hand_tweak.L", "hand_tweak.R", "foot_tweak.L", "foot_tweak.R",
        "MCH-hand_ik_wrist.L", "MCH-hand_ik_wrist.R", "MCH-hand_ik_pivot.L", "MCH-hand_ik_pivot.R",
        "MCH-foot_ik_pivot.L", "MCH-foot_ik_pivot.R", "MCH-thigh_ik_target_sub.L", "MCH-thigh_ik_target_sub.R",
        "MCH-head-controller-parent", "MCH-forearm_tweak-pin.parent.L", "MCH-forearm_tweak-pin.parent.R",
        "MCH-shin_tweak-pin.parent.L", "MCH-shin_tweak-pin.parent.R", "MCH-torso.parent",
    ):
        bone_to_layer(bname, 25, "Other")
    for b in arm_data.bones:
        if b.name.startswith(("MCH-", "ORG-", "DEF-", "mch-", "org-", "def-")):
            bone_to_layer(b.name, 25, "Other")

    # Arms & Legs
    bone_to_layer("shoulder.L", 7, "Arm.L (IK)", "Arm.L (FK)")
    bone_to_layer("upper_arm_parent.L", 7, "Arm.L (IK)", "Arm.L (FK)")
    bone_to_layer("hand_ik.L", 7, "Arm.L (IK)")
    bone_to_layer("upper_arm_ik_target.L", 7, "Arm.L (IK)")
    if include_vis_ik_targets:
        bone_to_layer("VIS-upper_arm_ik_target.L", 7, "Arm.L (IK)")
    for bname in ("upper_arm_fk.L", "forearm_fk.L", "hand_fk.L"):
        bone_to_layer(bname, 8, "Arm.L (FK)")

    bone_to_layer("shoulder.R", 10, "Arm.R (IK)", "Arm.R (FK)")
    bone_to_layer("upper_arm_parent.R", 10, "Arm.R (IK)", "Arm.R (FK)")
    bone_to_layer("hand_ik.R", 10, "Arm.R (IK)")
    bone_to_layer("upper_arm_ik_target.R", 10, "Arm.R (IK)")
    if include_vis_ik_targets:
        bone_to_layer("VIS-upper_arm_ik_target.R", 10, "Arm.R (IK)")
    for bname in ("upper_arm_fk.R", "forearm_fk.R", "hand_fk.R"):
        bone_to_layer(bname, 11, "Arm.R (FK)")

    for bname in ("thigh_parent.L", "foot_ik.L", "foot_spin_ik.L", "toe_ik.L", "thigh_ik_target.L"):
        bone_to_layer(bname, 13, "Leg.L (IK)")
    bone_to_layer("thigh_parent.L", 14, "Leg.L (FK)")
    if include_vis_ik_targets:
        bone_to_layer("VIS-thigh_ik_target.L", 13, "Leg.L (IK)")
    for bname in ("thigh_fk.L", "shin_fk.L", "foot_fk.L", "toe_fk.L"):
        bone_to_layer(bname, 14, "Leg.L (FK)")

    for bname in ("thigh_parent.R", "foot_ik.R", "foot_spin_ik.R", "toe_ik.R", "thigh_ik_target.R"):
        bone_to_layer(bname, 16, "Leg.R (IK)")
    bone_to_layer("thigh_parent.R", 17, "Leg.R (FK)")
    if include_vis_ik_targets:
        bone_to_layer("VIS-thigh_ik_target.R", 16, "Leg.R (IK)")
    for bname in ("thigh_fk.R", "shin_fk.R", "foot_fk.R", "toe_fk.R"):
        bone_to_layer(bname, 17, "Leg.R (FK)")

    # Root & Props
    for bname in ("root", "root.001", "root.002", "plate-settings"):
        bone_to_layer(bname, 28, "Root")
    bone_to_layer("prop.L", 21, "Props")
    bone_to_layer("prop.R", 21, "Props")

    # Weapons
    if detect_weapons_in_collections:
        for wb_name in weapon_set:
            bone_to_layer(wb_name, 21, "Weapon")
        weapon_false_positives = (
            "skirt", "hair", "dress", "cloth", "ribbon", "bowknot", "knot",
            "tie", "sleeve", "cuff", "hem", "cape", "coat", "scarf", "tassel",
            "frill", "lace", "placket", "collar", "belt", "apron", "veil",
            "pouch", "bag", "shoe", "boot", "sock", "glove", "hat", "headgear",
            "ear", "tail", "wing", "horn", "bead", "chain", "string", "strap",
        )
        for bone in arm_data.bones:
            b_name = bone.name
            b_low = b_name.lower()
            if b_name.startswith(("DEF-", "ORG-", "MCH-")):
                continue
            if "weaponbox" in b_low or b_name in ("prop.L", "prop.R"):
                continue
            if exclude_clothing_weapon_false_positives and any(nw in b_low for nw in weapon_false_positives):
                continue
            if any(k in b_low for k in ("prop1", "prop2", "weapon", "garape", "grape", "equip")) or (
                exclude_clothing_weapon_false_positives and "umbrella" in b_low
            ) or "_wpn_" in b_low:
                bone_to_layer(b_name, 21, "Weapon")

    # Physics placement
    skip_prefixes = ("slider-", "frame-", "brow-", "eye-", "mouth-", "plate-", "face-", "wgt-", "vis-")
    hair_keywords = ("hair", "eardrop", "headline", "ahoge", "bangs", "ponytail", "twintail", "bone00")
    clothes_keywords = (
        "ribbon", "sleeve", "strap", "skirt", "button", "belt", "cloth", "dress",
        "cape", "coat", "hem", "scarf", "tassel", "string", "chain", "acc",
        "qun", "xiu", "sce", "tail", "amice", "pants", "sock", "shoe",
        "necklace", "earring", "pendant", "badge", "prop", "breast",
    )
    rigify_keywords = (
        "tweak", "_fk", "_ik", "master", "thumb", "f_index", "f_middle", "f_ring", "f_pinky",
        "forearm", "upper_arm", "thigh", "shin", "foot", "toe", "hand", "shoulder",
        "spine", "torso", "head", "neck", "root", "twist", "eyetrack",
    )
    main_breast_controls = {"breast.L", "breast.R"}

    for bone in arm_data.bones:
        b_name = bone.name
        b_low = b_name.lower()
        if b_name.startswith(("DEF-", "ORG-", "MCH-")):
            continue
        if b_name.endswith("_tip") or b_name in skirt_tip_set:
            bone_to_layer(b_name, 25, "Other")
            continue
        if b_name in skirt_deform_set:
            bone_to_layer(b_name, 24, "Cage")
            continue
        if b_name in _PHYSICS_IGNORE_LIST:
            bone_to_layer(b_name, 25, "Other")
            continue
        if b_name in weapon_set:
            continue
        if any(k in b_low for k in skip_prefixes) or (include_eyetrack_in_face and "eyetrack" in b_low):
            continue
        if skip_main_breast_in_physics and b_name in main_breast_controls:
            continue
        if any(rk in b_low for rk in rigify_keywords) and not (
            b_name.startswith("+") or any(k in b_low for k in hair_keywords + ("skirt", "dress", "cloth", "ribbon", "tail", "amice"))
        ):
            continue
        if any(hk in b_low for hk in hair_keywords) or "+Hair" in b_name or "+hair" in b_name:
            bone_to_layer(b_name, 20, "Hair")
        elif any(ck in b_low for ck in clothes_keywords) or (b_name.startswith("+") and b_name not in _PHYSICS_IGNORE_LIST):
            bone_to_layer(b_name, 22, "Clothes")
        elif include_digit_clothes_fallback and (
            "amice" in b_low
            or (
                ("fk" not in b_low and "tweak" not in b_low and "twist" not in b_low and "hair" not in b_low)
                and (b_name[-1].isdigit() or (len(b_name) >= 3 and b_name[-3].isdigit()))
                and not any(rk in b_low for rk in rigify_keywords)
            )
        ):
            bone_to_layer(b_name, 22, "Clothes")

    if post_physics_hook is not None:
        post_physics_hook(this_obj)

    if run_def_layer:
        for bone in _DEF_LAYER_BONES:
            bone_to_layer(bone, 24, "Cage")

    if post_def_hook is not None:
        post_def_hook(this_obj)

    # Final Root / Face / Weapon visibility cleanup
    if finalize_root_and_face_collections:
        if is_version_4:
            colls = arm_data.collections
            face_coll = colls.get("Face") or colls.new("Face")
            root_coll = colls.get("Root") or colls.new("Root")
            other_coll = colls.get("Other")
            for r_name in ("root", "root.001", "root.002", "plate-settings"):
                rb = arm_data.bones.get(r_name)
                if rb:
                    root_coll.assign(rb)
                    if "Offsets" in colls:
                        colls["Offsets"].unassign(rb)
                    if other_coll:
                        other_coll.unassign(rb)
                    if r_name == "plate-settings" and face_coll:
                        face_coll.unassign(rb)
            face_coll.is_visible = True
            root_coll.is_visible = True
            if "Weapon" in colls:
                if remove_empty_weapon_collection and not weapon_set:
                    for wb in list(colls["Weapon"].bones):
                        colls["Weapon"].unassign(wb)
                        if other_coll:
                            other_coll.assign(wb)
                    colls["Weapon"].is_visible = False
                    colls.remove(colls["Weapon"])
                else:
                    actual_w_bones = [b for b in colls["Weapon"].bones if b.name not in ("prop.L", "prop.R")]
                    colls["Weapon"].is_visible = len(actual_w_bones) > 0
        else:
            actual_w_bones = [b for b in arm_data.bones if b.layers[21] and b.name not in ("prop.L", "prop.R")]
            arm_data.layers[21] = len(actual_w_bones) > 0


def cleanup_rig_log_and_isolate_wgts(
    rig_obj: Any,
    char_name: str,
    *,
    rig_log: Optional[Sequence[str]] = None,
    log_prefix: str = "RIG",
    char_coll: Any = None,
    package_character_collection: bool = False,
    rotate_final_hand_ik_widget_x: bool = False,
    set_gi_wink_a_x: Optional[float] = None,
) -> None:
    """Clean RIG_LOG text block, consolidate WGTS_<Char>, and optionally package character collection."""
    import bpy
    from math import pi

    log_text = bpy.data.texts.get("RIG_LOG")
    if log_text:
        bpy.data.texts.remove(log_text)
    if rig_log:
        for msg in rig_log:
            print(f"[{log_prefix} RIG LOG] {msg}")

    if set_gi_wink_a_x is not None and rig_obj and getattr(rig_obj, "pose", None):
        pb_wink_a = rig_obj.pose.bones.get("Eye-WinkA-Control")
        if pb_wink_a:
            pb_wink_a.location.x = set_gi_wink_a_x

    try:
        from setup_wizard.character_rig_setup.wgts_isolation import isolate_wgts_for_character

        if char_coll is not None:
            isolate_wgts_for_character(rig_obj, char_name, char_coll=char_coll)
        else:
            isolate_wgts_for_character(rig_obj, char_name)
    except Exception as e_wgts:
        print(f"[{log_prefix} RIG] Final WGTS sweep notice: {e_wgts}")

    if package_character_collection and rig_obj is not None:
        try:
            from setup_wizard.character_rig_setup.rig_ui_utils import ensure_character_collection

            if rotate_final_hand_ik_widget_x and getattr(rig_obj, "pose", None):
                for side in ("L", "R"):
                    hand_ik = rig_obj.pose.bones.get(f"hand_ik.{side}")
                    if hand_ik:
                        hand_ik.custom_shape_rotation_euler[0] = pi / 2 if side == "L" else -pi / 2
            ensure_character_collection(bpy.context, rig_obj, char_name)
        except Exception as e_pkg:
            print(f"[{log_prefix} RIG] Final collection packaging notice: {e_pkg}")


def setup_neck_and_head_follow(neck_follow_value: float = 1.0, head_follow_value: float = 1.0) -> None:
    import bpy

    if bpy.context.object and hasattr(bpy.context.object, "pose") and bpy.context.object.pose:
        for t_name in ("torso", "torso.002"):
            torso_pb = bpy.context.object.pose.bones.get(t_name)
            if torso_pb:
                if "neck_follow" in torso_pb:
                    torso_pb["neck_follow"] = neck_follow_value
                if "head_follow" in torso_pb:
                    torso_pb["head_follow"] = head_follow_value


def setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips(
    rigified_rig: Any,
    verify_curl_polarity: bool = True,
) -> None:
    import bpy

    if not rigified_rig or not rigified_rig.pose:
        return
    bpy.context.view_layer.objects.active = rigified_rig
    bpy.ops.object.mode_set(mode="POSE")

    if rigified_rig.animation_data:
        if verify_curl_polarity:
            for oDrv in list(rigified_rig.animation_data.drivers):
                if "_drv" in oDrv.data_path and "rotation_euler" in oDrv.data_path and oDrv.array_index != 0:
                    try:
                        rigified_rig.animation_data.drivers.remove(oDrv)
                    except Exception:
                        pass

        for oDrv in rigified_rig.animation_data.drivers:
            if verify_curl_polarity and "_drv" in oDrv.data_path and "rotation_euler" in oDrv.data_path:
                oDrv.array_index = 0
                oDrv.driver.expression = "((1-sy)*pi)"
            for variable in oDrv.driver.variables:
                for target in variable.targets:
                    if ".03" in oDrv.data_path and target.data_path[-7:] == "scale.y":
                        target.data_path = target.data_path[:-1] + "x"

        if verify_curl_polarity:
            all_digits = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb")
            for side in (".L", ".R"):
                db = rigified_rig.data.bones
                idx_kn = db.get(f"DEF-f_index.01{side}")
                pnk_kn = db.get(f"DEF-f_pinky.01{side}") or db.get(f"DEF-f_ring.01{side}")
                palm_in = None
                v_across = None
                if idx_kn and pnk_kn:
                    v_finger = (idx_kn.tail_local - idx_kn.head_local).normalized()
                    v_across = (pnk_kn.head_local - idx_kn.head_local).normalized()
                    _p = v_across.cross(v_finger) if side == ".L" else v_finger.cross(v_across)
                    if _p.length > 1e-6:
                        palm_in = _p.normalized()
                if palm_in is None or v_across is None:
                    continue
                palm_world = (rigified_rig.matrix_world.to_3x3() @ palm_in).normalized()
                thumb_in_world = (
                    rigified_rig.matrix_world.to_3x3() @ (0.15 * palm_in + 0.99 * v_across).normalized()
                ).normalized()
                for digit in all_digits:
                    tp = db.get(f"DEF-{digit}.03{side}") or db.get(f"DEF-{digit}.02{side}")
                    master = rigified_rig.pose.bones.get(f"{digit}.01_master{side}")
                    tip_pb = rigified_rig.pose.bones.get(tp.name) if tp else None
                    if not (master and tip_pb):
                        continue
                    expected_world = thumb_in_world if digit == "thumb" else palm_world
                    bpy.context.view_layer.update()
                    p0 = (rigified_rig.matrix_world @ tip_pb.tail).copy()
                    master.scale = (1.0, 0.9, 1.0)
                    bpy.context.view_layer.update()
                    d = (rigified_rig.matrix_world @ tip_pb.tail) - p0
                    master.scale = (1.0, 1.0, 1.0)
                    bpy.context.view_layer.update()
                    if d.length > 1e-6 and d.normalized().dot(expected_world) < 0.0:
                        for oDrv in rigified_rig.animation_data.drivers:
                            dp = oDrv.data_path
                            if "_drv" in dp and "rotation_euler" in dp and side in dp and digit in dp:
                                oDrv.driver.expression = "-((1-sy)*pi)"

    fingerlist = ("thumb.01_master", "f_index.01_master", "f_middle.01_master", "f_ring.01_master", "f_pinky.01_master")
    for side in (".L", ".R"):
        for bone in fingerlist:
            pb = rigified_rig.pose.bones.get(bone + side)
            if pb:
                pb.lock_scale[0] = False
                pb.lock_scale[1] = False


def searchForLayerCollection(layerColl: Any, coll_name: str) -> Any:
    if layerColl.name == coll_name:
        return layerColl
    for layer in layerColl.children:
        found = searchForLayerCollection(layer, coll_name)
        if found:
            return found
    return None


def searchForParentLayerCollection(layerColl: Any, coll_name: str) -> Any:
    for layer in layerColl.children:
        if layer.name == coll_name:
            return layerColl
        found = searchForParentLayerCollection(layer, coll_name)
        if found:
            return found
    return None


def disable_collection(collection_name: str) -> bool:
    import bpy

    view_layer_collection = bpy.context.view_layer.layer_collection
    layer_collection_to_disable = searchForLayerCollection(view_layer_collection, collection_name)
    if layer_collection_to_disable:
        layer_collection_to_disable.exclude = True
        return True
    return False


def move_collection_into_collection(source: Any, destination: Any, collection: Any) -> None:
    destination.children.link(collection)
    source.children.unlink(collection)
