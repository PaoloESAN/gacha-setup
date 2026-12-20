"""Synthetic headless Blender test for per-character node-group isolation and locked defaults."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_per_character_isolation_and_locked_defaults(blender_harness):
    code = r"""
import json
import bpy
from setup_wizard.core.context import SetupContext
from setup_wizard.materials.defaults_store import (
    ResolvedSocketDefault,
    apply_resolved_defaults_to_character,
    is_socket_locked,
    set_socket_value_safe,
)
from setup_wizard.materials.isolation import (
    OWNER_ARMATURE_PROP,
    isolate_character_shader_resources,
)

# Shared template Global Material Properties node group
shared_gmp = bpy.data.node_groups.new("Global Material Properties", "ShaderNodeTree")
val_rim = shared_gmp.nodes.new("ShaderNodeValue")
val_rim.name = "RimNode"
comb = shared_gmp.nodes.new("ShaderNodeCombineXYZ")
comb.name = "Rim Scale"
comb.inputs["X"].default_value = 0.1
comb.inputs["Y"].default_value = 0.1

def _make_char(name):
    arm_data = bpy.data.armatures.new(f"{name}_ArmData")
    arm = bpy.data.objects.new(name, arm_data)
    bpy.context.scene.collection.objects.link(arm)

    mesh_data = bpy.data.meshes.new(f"{name}_MeshData")
    mesh = bpy.data.objects.new(f"{name}_Mesh", mesh_data)
    bpy.context.scene.collection.objects.link(mesh)

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    grp = mat.node_tree.nodes.new("ShaderNodeGroup")
    grp.node_tree = shared_gmp
    mesh.data.materials.append(mat)
    return arm, mesh, mat, grp

arm_a, mesh_a, mat_a, grp_a = _make_char("CharA")
arm_b, mesh_b, mat_b, grp_b = _make_char("CharB")

# Isolate both characters
iso_a = isolate_character_shader_resources(arm_a, [mesh_a])
iso_b = isolate_character_shader_resources(arm_b, [mesh_b])
assert iso_a and iso_b, "Expected isolated node groups for both characters"
assert grp_a.node_tree is not grp_b.node_tree, "Characters still share the same mutable node group!"
assert grp_a.node_tree.get(OWNER_ARMATURE_PROP) == "CharA"
assert grp_b.node_tree.get(OWNER_ARMATURE_PROP) == "CharB"

# Mutate CharB -> CharA must remain completely untouched
grp_b.node_tree.nodes["Rim Scale"].inputs["X"].default_value = 0.99
assert abs(grp_a.node_tree.nodes["Rim Scale"].inputs["X"].default_value - 0.1) < 1e-5

# Apply locked user default to CharA, then attempt unlocked overwrite
ctx_a = SetupContext(game_id="GENSHIN_IMPACT", armature=arm_a, meshes=[mesh_a], isolated_node_groups=iso_a)
updated = apply_resolved_defaults_to_character(
    ctx_a,
    {
        "Global Material Properties::X": ResolvedSocketDefault(
            target_socket="Global Material Properties::X",
            value=0.33,
            source="user",
            locked=True,
        )
    },
)
assert updated >= 1, "Locked default was not applied"
sock_x = grp_a.node_tree.nodes["Rim Scale"].inputs["X"]
assert abs(sock_x.default_value - 0.33) < 1e-5
assert is_socket_locked(grp_a.node_tree, "X") is True

# Unlocked overwrite must be blocked
wrote = set_socket_value_safe(grp_a.node_tree, sock_x, 0.77, respect_locks=True)
assert wrote is False, "Unlocked write should have been rejected on locked socket"
assert abs(sock_x.default_value - 0.33) < 1e-5

# CharB stays at 0.99
assert abs(grp_b.node_tree.nodes["Rim Scale"].inputs["X"].default_value - 0.99) < 1e-5

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({"status": "PASS"}, fh)
"""
    res = blender_harness.run_snippet(code, expect_json=True)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
