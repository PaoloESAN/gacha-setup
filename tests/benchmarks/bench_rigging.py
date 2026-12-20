"""Performance benchmark for unified rigging helpers inside headless Blender."""

from __future__ import annotations

import pytest


@pytest.mark.perf
def test_benchmark_rigging_perf_helpers(blender_harness):
    code = r"""
import json, time
from pathlib import Path
import bpy
from setup_wizard.api.types import RigConfig
from setup_wizard.rigging.config import apply_rig_config_to_armature
from setup_wizard.rigging.perf_helpers import (
    batch_load_rootshape_collections,
    build_shapekey_slider_bones_batch,
    merge_vertex_groups_fast,
)

timings = {}

# 1. Batch create 60 slider bones in ONE EDIT pass
arm_data = bpy.data.armatures.new("BenchArmData")
arm = bpy.data.objects.new("BenchArm", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb_root = arm_data.edit_bones.new("root")
eb_root.head = (0, 0, 0)
eb_root.tail = (0, 0, 0.2)
bpy.ops.object.mode_set(mode="OBJECT")

specs = [(f"Slider_{i:02d}", (i * 0.02, 0.0, 1.0), 0.1) for i in range(60)]
t0 = time.perf_counter()
created = build_shapekey_slider_bones_batch(arm, specs, parent_bone_name="root")
timings["batch_60_slider_bones_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
assert len(created) == 60

# 2. Single-pass O(V) vertex group merge on 10,000 vertices
n_verts = 10000
mesh_data = bpy.data.meshes.new("BenchMeshData")
mesh_data.from_pydata([(i * 0.001, 0.0, 0.0) for i in range(n_verts)], [], [])
mesh = bpy.data.objects.new("BenchMesh", mesh_data)
bpy.context.scene.collection.objects.link(mesh)
vg_src = mesh.vertex_groups.new(name="Src")
vg_dst = mesh.vertex_groups.new(name="Dst")
vg_src.add(list(range(n_verts)), 0.5, "REPLACE")
vg_dst.add(list(range(0, n_verts, 2)), 0.25, "REPLACE")
t0 = time.perf_counter()
merged = merge_vertex_groups_fast(mesh, "Src", "Dst", remove_src=True)
timings["merge_10k_verts_vg_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
assert merged == n_verts

# 3. Single libraries.load batch from real RootShape.blend
rootshape = str(Path("setup_wizard/character_rig_setup/RootShape.blend").resolve())
with bpy.data.libraries.load(rootshape, link=False) as (df, dt):
    all_colls = list(df.collections)
t0 = time.perf_counter()
loaded = batch_load_rootshape_collections(rootshape, all_colls)
timings["batch_load_rootshape_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
assert len(loaded) == len(all_colls)

# 4. Uniform RigConfig application
t0 = time.perf_counter()
apply_rig_config_to_armature(arm, RigConfig(use_arm_ik_poles=True, use_leg_ik_poles=True))
timings["apply_rig_config_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({"status": "PASS", "timings": timings}, fh)
"""
    res = blender_harness.run_snippet(code, expect_json=True)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
    print("\n[BENCHMARK RIGGING HELPERS]", res.payload["timings"])
