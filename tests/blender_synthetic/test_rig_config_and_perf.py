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

for cname in ("Face", "Torso (IK)", "Arm.L (IK)", "Arm.L (FK)", "Hair", "Clothes", "Root", "Lighting"):
    coll = arm_data.collections.new(cname)
    coll.is_visible = True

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
assert arm.pose.bones["chest"].custom_shape and len(arm.pose.bones["chest"].custom_shape.data.vertices) == 32
assert arm.pose.bones["neck"].custom_shape and len(arm.pose.bones["neck"].custom_shape.data.vertices) == 32
assert arm.pose.bones["head"].custom_shape and len(arm.pose.bones["head"].custom_shape.data.vertices) == 32
assert arm.pose.bones["head-controller"].custom_shape and len(arm.pose.bones["head-controller"].custom_shape.data.vertices) == 84
assert arm.pose.bones["plate-settings"].custom_shape and len(arm.pose.bones["plate-settings"].custom_shape.data.vertices) == 64
assert arm.pose.bones["thigh_parent.L"].custom_shape and len(arm.pose.bones["thigh_parent.L"].custom_shape.data.vertices) == 64
assert arm.pose.bones["upper_arm_parent.R"].custom_shape and len(arm.pose.bones["upper_arm_parent.R"].custom_shape.data.vertices) == 64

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

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({"status": "PASS", "loaded_collections": [c.name for c in loaded_colls]}, fh)
"""
    res = blender_harness.run_snippet(code, expect_json=True)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
