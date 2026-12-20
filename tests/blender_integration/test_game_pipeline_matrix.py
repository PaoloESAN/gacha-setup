"""Parametrized E2E integration matrix across all 11 built-in games (read-only on chars/)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from setup_wizard.services.isolation.job_payload import resolve_wizard_operator
from tests.helpers.character_registry import GAME_ENUM_NAMES

ALL_GAMES = list(GAME_ENUM_NAMES.keys())


@pytest.mark.blender_integration
@pytest.mark.parametrize("game", ALL_GAMES)
def test_game_isolated_pipeline_e2e(
    game: str,
    repo_root: Path,
    blender_exe: Path,
    character_registry,
    tmp_path: Path,
):
    char_dir = character_registry.resolve(game)
    if char_dir is None:
        pytest.skip(f"No character fixture found in chars/ for game '{game}'.")

    game_enum = GAME_ENUM_NAMES[game]
    runner = repo_root / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"
    status_path = tmp_path / "status.json"
    result_blend = tmp_path / "character_result.blend"
    job_path = tmp_path / "job.json"
    user_cfg = tmp_path / "user_config"
    user_cfg.mkdir()

    job = {
        "game_type": game_enum,
        "wizard_operator": resolve_wizard_operator(game_enum),
        "character_directory": str(char_dir),
        "selected_model_file": "",
        "is_archive": False,
        "gacha_module": "setup_wizard",
        "gacha_addon_parent": str(repo_root),
        "status_path": str(status_path),
        "result_path": str(result_blend),
        "user_config_dir": str(user_cfg),
        "disable_rigging": False,
    }
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    env = os.environ.copy()
    env.pop("PYTEST_CURRENT_TEST", None)
    env.pop("PYTEST_VERSION", None)
    env["GACHA_SETUP_USER_CONFIG_DIR"] = str(user_cfg)
    env["BLENDER_USER_CONFIG"] = str(user_cfg)

    proc = subprocess.run(
        [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python",
            str(runner),
            "--",
            str(job_path),
        ],
        capture_output=True,
        text=True,
        timeout=300,
        env=env,
        cwd=str(repo_root),
    )

    assert status_path.is_file(), f"Missing status.json (rc={proc.returncode}):\n{proc.stderr[-1000:]}"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert status.get("state") == "SUCCESS", (
        f"E2E setup failed for {game} ({char_dir.name}): {status.get('message')}\n"
        f"{status.get('traceback', '')}"
    )
    assert result_blend.is_file(), "Expected character_result.blend to be saved."

    # Read-only verification of RootShapes (By Llama) shapes and canonical colors
    inspect_code = r"""
import json, sys, bpy

blend_path = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=blend_path)
rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.data and o.data.get("rig_id")), None)
assert rig is not None, f"No Rigify rig with rig_id found in {blend_path}"

def _rgb_close(pb, exp, tol=0.01):
    assert pb.color.palette == "CUSTOM", f"{pb.name}: palette={pb.color.palette}"
    got = tuple(pb.color.custom.normal)
    assert all(abs(g - e) < tol for g, e in zip(got, exp)), f"{pb.name}: got={got}, exp={exp}"

GREEN = (0.0, 1.0, 0.169)
YELLOW = (1.0, 0.867, 0.0)
MAGENTA = (1.0, 0.0, 1.0)
CYAN = (0.0, 0.839, 1.0)

checks = [
    ("root", 64, ("root plate",), GREEN),
    ("root.001", 96, ("root plate.001",), GREEN),
    ("root.002", 96, ("root plate.002",), GREEN),
    ("foot_ik.L", 5, ("foot1",), MAGENTA),
    ("foot_ik.R", 5, ("foot1",), CYAN),
    ("hand_ik.L", 5, ("hand", "wrist"), MAGENTA),
    ("hand_ik.R", 5, ("hand", "wrist"), CYAN),
    ("torso", 10, ("pelvis",), YELLOW),
    ("hips", 32, ("hips",), YELLOW),
    ("chest", 32, ("chest",), YELLOW),
    ("neck", 32, ("neck",), YELLOW),
    ("head", 32, ("neck", "head-pgr"), YELLOW),
    ("head-controller", 84, ("head-control-shape",), YELLOW),
    ("plate-settings", 64, ("setting-circle",), GREEN),
    ("thigh_parent.L", 64, ("setting-circle",), MAGENTA),
    ("thigh_parent.R", 64, ("setting-circle",), CYAN),
    ("upper_arm_parent.L", 64, ("setting-circle",), MAGENTA),
    ("upper_arm_parent.R", 64, ("setting-circle",), CYAN),
]

checked = 0
for bname, exp_verts, tokens, exp_rgb in checks:
    pb = rig.pose.bones.get(bname)
    if pb is None:
        continue
    cs = pb.custom_shape
    assert cs is not None and cs.type == "MESH", f"{bname}: missing custom_shape"
    nv = len(cs.data.vertices)
    assert nv == exp_verts, f"{bname}: shape={cs.name} verts={nv}, expected={exp_verts}"
    low = cs.name.lower()
    assert any(t in low for t in tokens), f"{bname}: shape={cs.name} not in {tokens}"
    _rgb_close(pb, exp_rgb)
    if bname == "foot_ik.R":
        assert pb.custom_shape_scale_xyz[0] < 0, f"foot_ik.R scale.x should be negative, got {pb.custom_shape_scale_xyz[0]}"
    checked += 1

for pole_name, exp_rgb in (
    ("thigh_ik_target.L", MAGENTA),
    ("thigh_ik_target.R", CYAN),
    ("upper_arm_ik_target.L", MAGENTA),
    ("upper_arm_ik_target.R", CYAN),
):
    pb = rig.pose.bones.get(pole_name)
    if pb is not None:
        cs = pb.custom_shape
        assert cs is not None and len(cs.data.vertices) == 6 and len(cs.data.edges) == 8, f"{pole_name}: bad pole arrow {cs}"
        _rgb_close(pb, exp_rgb)
    vis = rig.pose.bones.get("VIS-" + pole_name)
    if vis is not None:
        cs = vis.custom_shape
        assert cs is not None and len(cs.data.vertices) == 2 and len(cs.data.edges) == 1, f"VIS-{pole_name}: bad line {cs}"
        _rgb_close(vis, exp_rgb)

# WuWa head ring preservation check (radius 0.0875 when Eye.L/Eye.R exist)
if "Eye.L" in rig.pose.bones and "Eye.R" in rig.pose.bones and "WGT-WuWa-Head-PGR" in (rig.pose.bones["head"].custom_shape.name if rig.pose.bones.get("head") and rig.pose.bones["head"].custom_shape else ""):
    head = rig.pose.bones["head"]
    assert abs(head.custom_shape_scale_xyz[0] - 1.25) < 1e-4, f"WuWa head scale changed: {head.custom_shape_scale_xyz}"

print(f"ROOTSHAPES_AUDIT_PASS rig={rig.name} checked={checked}")
"""
    audit_script = tmp_path / "audit_rootshapes.py"
    audit_script.write_text(inspect_code, encoding="utf-8")
    audit = subprocess.run(
        [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(audit_script),
            "--",
            str(result_blend),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd=str(repo_root),
    )
    assert audit.returncode == 0 and "ROOTSHAPES_AUDIT_PASS" in audit.stdout, (
        f"RootShapes audit failed for {game} ({char_dir.name}):\n"
        f"STDOUT:\n{audit.stdout[-1500:]}\nSTDERR:\n{audit.stderr[-1500:]}"
    )
