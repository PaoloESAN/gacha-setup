"""Synthetic headless Blender test for unified RigConfig, batch RootShape loading, and perf helpers."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_rig_config_application_and_perf_helpers(blender_harness):
    code = r"""
import json
from pathlib import Path
import bpy
from setup_wizard.api.types import RigConfig
from setup_wizard.rigging.config import apply_rig_config_to_armature
from setup_wizard.rigging.perf_helpers import (
    batch_load_rootshape_collections,
    build_shapekey_slider_bones_batch,
    merge_vertex_groups_fast,
)

# 1. Build synthetic Rigify-like armature
arm_data = bpy.data.armatures.new("SynthRigData")
arm = bpy.data.objects.new("SynthRig", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm

bpy.ops.object.mode_set(mode="EDIT")
for bname in (
    "root", "root.001", "root.002", "torso", "hips", "chest", "neck", "head",
    "head-controller", "plate-settings",
    "upper_arm_parent.L", "upper_arm_parent.R", "thigh_parent.L", "thigh_parent.R",
    "foot_ik.L", "foot_ik.R", "hand_ik.L", "hand_ik.R",
    "shoulder.L", "shoulder.R",
    "thigh_ik_target.L", "thigh_ik_target.R",
    "VIS-thigh_ik_target.L", "VIS-thigh_ik_target.R",
    "upper_arm_fk.L", "forearm_tweak.L", "f_index.01_master.L",
    "Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R",
    "MCH-Isaac-IrisScale.L",
):
    eb = arm_data.edit_bones.new(bname)
    eb.head = (0.0, 0.0, 0.5 if bname == "foot_ik.L" or bname == "foot_ik.R" else 0.0)
    eb.tail = (0.0, 0.0, 0.7 if bname == "foot_ik.L" or bname == "foot_ik.R" else 0.2)
bpy.ops.object.mode_set(mode="OBJECT")

for side in ("L", "R"):
    apb = arm.pose.bones[f"upper_arm_parent.{side}"]
    apb["pole_vector"] = False
    apb["IK_FK"] = 0.0
    apb["IK_Stretch"] = 0.0
    apb["IK_parent"] = 1
    apb["pole_parent"] = 6
    lpb = arm.pose.bones[f"thigh_parent.{side}"]
    lpb["pole_vector"] = False
    lpb["IK_FK"] = 0.0
    lpb["IK_Stretch"] = 0.0
    lpb["IK_parent"] = 1
    lpb["pole_parent"] = 3

arm.pose.bones["torso"]["head_follow"] = 1.0
arm.pose.bones["torso"]["neck_follow"] = 1.0
arm.pose.bones["plate-settings"]["Toggle Shoulder Constraints"] = 1.0

# Inject a dangling bone constraint (deleted 'palm.L') and a broken driver (missing 'WinkA-R-Invis')
bad_con = arm.pose.bones["hips"].constraints.new("COPY_TRANSFORMS")
bad_con.target = arm
bad_con.subtarget = "palm.L"
bad_fc = arm.driver_add('pose.bones["hips"].location', 0)
bad_var = bad_fc.driver.variables.new()
bad_var.name = "missing"
bad_var.type = "SINGLE_PROP"
bad_var.targets[0].id = arm
bad_var.targets[0].data_path = 'pose.bones["WinkA-R-Invis"].constraints["Copy Location"].influence'

# Attach fake 32-vert Rigify default WGT-* shapes to hips/chest/neck to ensure they are replaced!
for bname in ("hips", "chest", "neck"):
    wgt_mesh = bpy.data.meshes.new(f"WGT-SynthRig_{bname}_data")
    wgt_mesh.from_pydata([(i * 0.01, 0.0, 0.0) for i in range(32)], [], [])
    wgt_obj = bpy.data.objects.new(f"WGT-SynthRig_{bname}", wgt_mesh)
    bpy.context.scene.collection.objects.link(wgt_obj)
    arm.pose.bones[bname].custom_shape = wgt_obj
    arm.pose.bones[bname].use_custom_shape_bone_size = True

for cname in ("Face", "Face (Primary)", "Torso (IK)", "Arm.L (IK)", "Arm.L (FK)", "Hair", "Clothes", "Root", "Lighting"):
    coll = arm_data.collections.new(cname)
    coll.is_visible = True

for ename in ("Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R"):
    arm_data.collections["Face (Primary)"].assign(arm_data.bones[ename])

cfg = RigConfig(
    use_arm_ik_poles=True,
    use_leg_ik_poles=True,
    arm_ik_fk_default=1.0,
    allow_arm_ik_stretch=True,
    allow_leg_ik_stretch=True,
    enable_auto_shoulders=False,
    default_visible_collections=("Face", "Arm.L (FK)", "Hair", "Root"),
    widget_overrides={"root": {"scale": 1.5}},
)
counts = apply_rig_config_to_armature(arm, cfg, game_id="GENSHIN_IMPACT")
assert counts["limb_props"] > 0
assert arm.pose.bones["upper_arm_parent.L"]["pole_vector"] is True
assert arm.pose.bones["thigh_parent.R"]["pole_vector"] is True
assert abs(arm.pose.bones["upper_arm_parent.L"]["IK_FK"] - 1.0) < 1e-5
assert abs(arm.pose.bones["upper_arm_parent.R"]["IK_Stretch"] - 1.0) < 1e-5
assert abs(arm.pose.bones["thigh_parent.L"]["IK_Stretch"] - 1.0) < 1e-5
assert abs(arm.pose.bones["plate-settings"]["Toggle Shoulder Constraints"] - 0.0) < 1e-5
assert arm_data.collections["Hair"].is_visible is True
assert arm_data.collections["Arm.L (FK)"].is_visible is True
assert arm_data.collections["Arm.L (IK)"].is_visible is False
assert arm_data.collections["Clothes"].is_visible is False
assert abs(arm.pose.bones["root"].custom_shape_scale_xyz[0] - 1.5) < 1e-5
# RootShapes (By Llama) shapes & canonical colors applied uniformly
assert arm.pose.bones["root"].custom_shape and len(arm.pose.bones["root"].custom_shape.data.vertices) == 64
assert arm.pose.bones["root.001"].custom_shape and len(arm.pose.bones["root.001"].custom_shape.data.vertices) == 96
assert arm.pose.bones["root.002"].custom_shape and len(arm.pose.bones["root.002"].custom_shape.data.vertices) == 96
assert arm.pose.bones["foot_ik.L"].custom_shape and len(arm.pose.bones["foot_ik.L"].custom_shape.data.vertices) == 5
assert arm.pose.bones["foot_ik.R"].custom_shape and len(arm.pose.bones["foot_ik.R"].custom_shape.data.vertices) == 5
assert arm.pose.bones["foot_ik.R"].custom_shape_scale_xyz[0] < 0
assert arm.pose.bones["hand_ik.L"].custom_shape and len(arm.pose.bones["hand_ik.L"].custom_shape.data.vertices) == 5
assert arm.pose.bones["hand_ik.R"].custom_shape and len(arm.pose.bones["hand_ik.R"].custom_shape.data.vertices) == 5
assert arm.pose.bones["torso"].custom_shape and len(arm.pose.bones["torso"].custom_shape.data.vertices) == 10
assert arm.pose.bones["hips"].custom_shape and len(arm.pose.bones["hips"].custom_shape.data.vertices) == 32
assert not arm.pose.bones["hips"].custom_shape.name.lower().startswith("wgt-")
assert arm.pose.bones["chest"].custom_shape and len(arm.pose.bones["chest"].custom_shape.data.vertices) == 32
assert not arm.pose.bones["chest"].custom_shape.name.lower().startswith("wgt-")
assert arm.pose.bones["neck"].custom_shape and len(arm.pose.bones["neck"].custom_shape.data.vertices) == 32
assert not arm.pose.bones["neck"].custom_shape.name.lower().startswith("wgt-")
assert arm.pose.bones["head"].custom_shape and len(arm.pose.bones["head"].custom_shape.data.vertices) == 32
assert arm.pose.bones["head-controller"].custom_shape and len(arm.pose.bones["head-controller"].custom_shape.data.vertices) == 84
assert arm.pose.bones["plate-settings"].custom_shape and len(arm.pose.bones["plate-settings"].custom_shape.data.vertices) == 64
from mathutils import Vector
ps = arm.pose.bones["plate-settings"]
ps_nrm = (ps.bone.matrix_local.to_3x3().normalized() @ ps.custom_shape_rotation_euler.to_matrix() @ Vector((0, 0, 1))).normalized()
assert abs(ps_nrm.y) > 0.95, f"plate-settings should face camera -Y, got nrm={tuple(ps_nrm)}"
assert all(abs(c - 0.8) < 1e-4 for c in ps.custom_shape_scale_xyz), f"plate-settings scale={tuple(ps.custom_shape_scale_xyz)}"
assert arm.pose.bones["thigh_parent.L"].custom_shape and len(arm.pose.bones["thigh_parent.L"].custom_shape.data.vertices) == 64
assert arm.pose.bones["upper_arm_parent.R"].custom_shape and len(arm.pose.bones["upper_arm_parent.R"].custom_shape.data.vertices) == 64
for ename in ("Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R"):
    assert [c.name for c in arm_data.bones[ename].collections] == ["Face"], f"{ename} colls={[c.name for c in arm_data.bones[ename].collections]}"
assert [c.name for c in arm_data.bones["MCH-Isaac-IrisScale.L"].collections] == ["Other"], (
    f"MCH-Isaac-IrisScale.L colls={[c.name for c in arm_data.bones['MCH-Isaac-IrisScale.L'].collections]}"
)

def _rgb_eq(pb, expected):
    assert pb.color.palette == "CUSTOM", f"{pb.name}: palette={pb.color.palette}"
    got = tuple(pb.color.custom.normal)
    assert all(abs(g - e) < 1e-3 for g, e in zip(got, expected)), f"{pb.name}: got {got}, expected {expected}"

_rgb_eq(arm.pose.bones["root"], (0.0, 1.0, 0.169))
_rgb_eq(arm.pose.bones["torso"], (1.0, 0.867, 0.0))
_rgb_eq(arm.pose.bones["foot_ik.L"], (1.0, 0.0, 1.0))
_rgb_eq(arm.pose.bones["foot_ik.R"], (0.0, 0.839, 1.0))
_rgb_eq(arm.pose.bones["hand_ik.L"], (1.0, 0.0, 1.0))
_rgb_eq(arm.pose.bones["hand_ik.R"], (0.0, 0.839, 1.0))
_rgb_eq(arm.pose.bones["thigh_ik_target.L"], (1.0, 0.0, 1.0))
_rgb_eq(arm.pose.bones["thigh_ik_target.R"], (0.0, 0.839, 1.0))
_rgb_eq(arm.pose.bones["upper_arm_fk.L"], (0.376, 0.78, 0.208))
_rgb_eq(arm.pose.bones["forearm_tweak.L"], (0.22, 0.498, 0.784))
_rgb_eq(arm.pose.bones["f_index.01_master.L"], (0.984, 0.537, 0.337))
# pole_parent=0 preserves each limb's natural rig default
assert arm.pose.bones["upper_arm_parent.L"]["pole_parent"] == 6
assert arm.pose.bones["thigh_parent.L"]["pole_parent"] == 3
# Explicit pole_parent > 0 overrides uniformly
apply_rig_config_to_armature(arm, RigConfig(pole_parent=2), game_id="GENSHIN_IMPACT")
assert arm.pose.bones["upper_arm_parent.L"]["pole_parent"] == 2
assert arm.pose.bones["thigh_parent.L"]["pole_parent"] == 2
# Independent Hand IK / Foot IK / Arm Pole / Leg Pole parents
apply_rig_config_to_armature(
    arm,
    RigConfig(arm_ik_parent=2, leg_ik_parent=3, arm_pole_parent=6, leg_pole_parent=5),
    game_id="GENSHIN_IMPACT",
)
assert arm.pose.bones["upper_arm_parent.L"]["IK_parent"] == 2
assert arm.pose.bones["thigh_parent.L"]["IK_parent"] == 3
assert arm.pose.bones["upper_arm_parent.L"]["pole_parent"] == 6
assert arm.pose.bones["thigh_parent.L"]["pole_parent"] == 5

# 2. Single-pass shape-key slider bone batch
specs = [(f"Slider_{i:02d}", (i * 0.05, 0.0, 1.0), 0.1) for i in range(20)]
created = build_shapekey_slider_bones_batch(arm, specs, parent_bone_name="root")
assert len(created) == 20
assert all(b in arm_data.bones for b in created)
assert arm_data.bones["Slider_00"].parent.name == "root"

# 3. Single-pass O(V) vertex group merge
mesh_data = bpy.data.meshes.new("SynthMeshData")
mesh_data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [], [])
mesh = bpy.data.objects.new("SynthMesh", mesh_data)
bpy.context.scene.collection.objects.link(mesh)
vg_src = mesh.vertex_groups.new(name="SrcBone")
vg_dst = mesh.vertex_groups.new(name="DstBone")
vg_src.add([0, 1], 0.4, "REPLACE")
vg_dst.add([1, 2], 0.3, "REPLACE")
merged = merge_vertex_groups_fast(mesh, "SrcBone", "DstBone", remove_src=True)
assert merged == 2
assert "SrcBone" not in mesh.vertex_groups
assert abs(mesh.vertex_groups["DstBone"].weight(0) - 0.4) < 1e-5
assert abs(mesh.vertex_groups["DstBone"].weight(1) - 0.7) < 1e-5
assert abs(mesh.vertex_groups["DstBone"].weight(2) - 0.3) < 1e-5

# 4. Single libraries.load batch from real RootShape.blend
rootshape = str(Path("setup_wizard/character_rig_setup/RootShape.blend").resolve())
with bpy.data.libraries.load(rootshape, link=False) as (df, dt):
    sample_colls = list(df.collections)[:2]
loaded_colls = batch_load_rootshape_collections(rootshape, sample_colls)
assert len(loaded_colls) == len(sample_colls) and len(loaded_colls) >= 1

# 5. On-face rig retires duplicate eyetrack* bones to hidden 'Other'
of_data = bpy.data.armatures.new("OnFaceRigData")
of_arm = bpy.data.objects.new("OnFaceRig", of_data)
bpy.context.scene.collection.objects.link(of_arm)
bpy.context.view_layer.objects.active = of_arm
bpy.ops.object.mode_set(mode="EDIT")
for bn in ("EyeTracker", "Eye.L", "Eye.R", "EyeScale", "eyetrack", "eyetrack_L", "eyetrack_R"):
    eb = of_data.edit_bones.new(bn)
    eb.head = (0.0, 0.0, 1.4)
    eb.tail = (0.0, 0.0, 1.5)
bpy.ops.object.mode_set(mode="OBJECT")
of_arm["ww_face_rig_version"] = "WuWaRigify V3 on-face"
face_c = of_data.collections.new("Face")
face_c.is_visible = True
other_c = of_data.collections.new("Other")
other_c.is_visible = False
for bn in ("EyeTracker", "Eye.L", "Eye.R", "EyeScale", "eyetrack", "eyetrack_L", "eyetrack_R"):
    face_c.assign(of_data.bones[bn])
apply_rig_config_to_armature(of_arm, RigConfig(default_visible_collections=("Face",)), game_id="HONKAI_IMPACT_3RD")
for bn in ("eyetrack", "eyetrack_L", "eyetrack_R"):
    assert [c.name for c in of_data.bones[bn].collections] == ["Other"], f"{bn} should move to Other"
    assert of_data.bones[bn].hide is True
    assert of_arm.pose.bones[bn].custom_shape is None
for bn in ("EyeTracker", "Eye.L", "Eye.R"):
    assert [c.name for c in of_data.bones[bn].collections] == ["Face"], f"{bn} must stay in Face"

# 6. Verify hygiene pruned dangling constraint and invalid driver on SynthRig
assert not any(getattr(c, "subtarget", "") == "palm.L" for c in arm.pose.bones["hips"].constraints)
assert not (arm.animation_data and any("WinkA-R-Invis" in str(t.data_path) for fc in arm.animation_data.drivers for v in fc.driver.variables for t in v.targets))

# 7. Verify SW_WGT_<role> auto-detection in a .blend WidgetPack with EMPTY role_map
import tempfile
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.rigging.widget_packs import apply_widget_pack_to_rig
from setup_wizard.utilities import new_lights

with tempfile.NamedTemporaryFile(suffix=".blend", delete=False) as _tf:
    _wgt_blend = _tf.name
try:
    _tmp_mesh = bpy.data.meshes.new("SW_WGT_root_mesh")
    _tmp_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    _tmp_root = bpy.data.objects.new("SW_WGT_root", _tmp_mesh)
    _tmp_hand = bpy.data.objects.new("SW_WGT_hand_ik", _tmp_mesh)
    bpy.data.libraries.write(_wgt_blend, {_tmp_root, _tmp_hand}, fake_user=True)
    bpy.data.objects.remove(_tmp_root, do_unlink=True)
    bpy.data.objects.remove(_tmp_hand, do_unlink=True)

    _hub = sw_api.get_registry_hub()
    _sc = sw_api.scoped("ext_wgt_auto", hub=_hub)
    _sc.register_widget_pack(
        sw_api.WidgetPackSpec(
            id="auto_sw_wgt_pack",
            display_name="Auto SW_WGT Pack",
            source_type="blend",
            blend_path=_wgt_blend,
        )
    )
    try:
        _cnt = apply_widget_pack_to_rig(arm, "auto_sw_wgt_pack", hub=_hub)
        assert _cnt >= 3, f"Expected root + hand_ik.L/R assigned, got {_cnt}"
        assert arm.pose.bones["root"].custom_shape.name.startswith("SW_WGT_root")
        assert arm.pose.bones["hand_ik.L"].custom_shape.name.startswith("SW_WGT_hand_ik")
        assert arm.pose.bones["hand_ik.R"].custom_shape.name.startswith("SW_WGT_hand_ik")
    finally:
        _sc.unregister_all()
finally:
    try:
        Path(_wgt_blend).unlink(missing_ok=True)
    except Exception:
        pass

# 8. Verify LightsPlusExtensionSpec injects custom mode dynamically and tracks version updates
_lp_sc = sw_api.scoped("ext_lp_synth")
_lp_sc.register_lights_plus_extension(
    sw_api.LightsPlusExtensionSpec(
        id="synth_lp_mode",
        display_name="Synth Custom",
        mode_id="SYNTH_MODE",
        mode_label="Synth Mode",
        version="1.0",
    )
)
try:
    _mode_items = new_lights._lights_plus_mode_items(arm, bpy.context)
    _ids = [it[0] for it in _mode_items]
    assert _ids[:4] == ["DEFAULT", "LIGHT_COLOR", "DIFFUSE", "NPR"]
    assert "SYNTH_MODE" in _ids

    assert new_lights._ext_versions_need_update(arm) is True
    new_lights._write_ext_versions(arm, {"synth_lp_mode": "1.0"})
    assert new_lights._ext_versions_need_update(arm) is False

    _lp_sc.unregister_all()
    _lp_sc.register_lights_plus_extension(
        sw_api.LightsPlusExtensionSpec(
            id="synth_lp_mode",
            display_name="Synth Custom",
            mode_id="SYNTH_MODE",
            mode_label="Synth Mode",
            version="2.0",
        )
    )
    assert new_lights._ext_versions_need_update(arm) is True
    assert new_lights.needs_setup(arm) is True
finally:
    _lp_sc.unregister_all()

# 9. Verify RigModifierSpec Pre / Metarig / Post hooks execute cleanly on a Blender armature
from setup_wizard.rigging.modifiers import fire_metarig_modifiers, run_rig_modifiers
_rm_sc = sw_api.scoped("ext_rm_synth")
_rm_sc.register_rig_modifier(
    sw_api.RigModifierSpec(
        id="synth_rm",
        display_name="Synth Rig Modifier",
        game_ids=("GENSHIN_IMPACT",),
        on_before_rig=lambda a, c: a.__setitem__("_rm_pre", True),
        on_metarig=lambda a, c: a.__setitem__("_rm_metarig", True),
        on_after_rig=lambda a, c: a.__setitem__("_rm_post", True),
    )
)
try:
    bpy.context.scene["_gacha_rigging_game_id"] = "GENSHIN_IMPACT"
    assert run_rig_modifiers("before_rig", "GENSHIN_IMPACT", arm, bpy.context) == 1
    assert fire_metarig_modifiers(arm, bpy.context) == 1
    assert run_rig_modifiers("after_rig", "GENSHIN_IMPACT", arm, bpy.context) == 1
    assert arm.get("_rm_pre") is True
    assert arm.get("_rm_metarig") is True
    assert arm.get("_rm_post") is True
finally:
    if "_gacha_rigging_game_id" in bpy.context.scene:
        del bpy.context.scene["_gacha_rigging_game_id"]
    _rm_sc.unregister_all()

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({"status": "PASS", "loaded_collections": [c.name for c in loaded_colls]}, fh)
"""
    res = blender_harness.run_snippet(code, expect_json=True)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
