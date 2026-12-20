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

    # Read-only world-space geometric verification of RootShapes (By Llama), orientations, colors & collections
    inspect_code = r"""
import re, sys, bpy
from mathutils import Vector

blend_path = sys.argv[-1]
bpy.ops.wm.open_mainfile(filepath=blend_path)
rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.data and o.data.get("rig_id")), None)
assert rig is not None, f"No Rigify rig with rig_id found in {blend_path}"

def _rgb_close(pb, exp, tol=0.01):
    assert pb.color.palette == "CUSTOM", f"{pb.name}: palette={pb.color.palette}"
    got = tuple(pb.color.custom.normal)
    assert all(abs(g - e) < tol for g, e in zip(got, exp)), f"{pb.name}: got={got}, exp={exp}"

def _world_geom(pb):
    cs = pb.custom_shape
    anchor = pb.custom_shape_transform or pb
    bmat = rig.matrix_world @ anchor.bone.matrix_local
    sz = anchor.bone.length if pb.use_custom_shape_bone_size else 1.0
    rot = pb.custom_shape_rotation_euler.to_matrix()
    sc = pb.custom_shape_scale_xyz
    tr = pb.custom_shape_translation
    pts = [bmat @ (tr + rot @ Vector((v.co.x * sc.x * sz, v.co.y * sc.y * sz, v.co.z * sc.z * sz))) for v in cs.data.vertices]
    low = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    nrm = (bmat.to_3x3().normalized() @ rot @ Vector((0, 0, 1))).normalized()
    return low, high, (low + high) * 0.5, high - low, nrm

GREEN = (0.0, 1.0, 0.169)
YELLOW = (1.0, 0.867, 0.0)
MAGENTA = (1.0, 0.0, 1.0)
CYAN = (0.0, 0.839, 1.0)
RED = (1.0, 0.0, 0.0)

checks = [
    ("root", 64, ("root plate",), GREEN),
    ("root.001", 96, ("root plate.001",), GREEN),
    ("root.002", 96, ("root plate.002",), GREEN),
    ("foot_ik.L", 5, ("foot1",), MAGENTA),
    ("foot_ik.R", 5, ("foot1",), CYAN),
    ("hand_ik.L", 5, ("hand",), MAGENTA),
    ("hand_ik.R", 5, ("hand",), CYAN),
    ("torso", 10, ("pelvis",), YELLOW),
    ("hips", 32, ("hips",), YELLOW),
    ("chest", 32, ("chest",), YELLOW),
    ("neck", 32, ("neck",), YELLOW),
    ("head", 32, ("neck",), YELLOW),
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
    low = cs.name.lower()
    base = re.sub(r"\.\d+$", "", low)
    assert not base.startswith("wgt-"), f"{bname}: still using WGT-* shape {cs.name}"
    nv = len(cs.data.vertices)
    assert nv == exp_verts, f"{bname}: shape={cs.name} verts={nv}, expected={exp_verts}"
    assert any(t in low for t in tokens), f"{bname}: shape={cs.name} not in {tokens}"
    _rgb_close(pb, exp_rgb)
    if bname == "foot_ik.R":
        assert pb.custom_shape_scale_xyz[0] < 0, f"foot_ik.R scale.x should be negative, got {pb.custom_shape_scale_xyz[0]}"
    if bname in ("hand_ik.L", "hand_ik.R"):
        assert not pb.use_custom_shape_bone_size, f"{bname}: use_custom_shape_bone_size must be False"
        assert all(abs(c - 1.0) < 1e-3 for c in pb.custom_shape_scale_xyz), f"{bname}: scale={tuple(pb.custom_shape_scale_xyz)}, expected=(1,1,1)"
    checked += 1

# World-space geometry checks
for rname, exp_span in (("root", 2.586), ("root.001", 1.534), ("root.002", 1.142)):
    pb = rig.pose.bones.get(rname)
    if pb is not None:
        _, _, _, sp, _ = _world_geom(pb)
        assert abs(sp.x - exp_span) < 0.02, f"{rname}: span.x={sp.x:.3f}, exp={exp_span}"

if "plate-settings" in rig.pose.bones:
    pb = rig.pose.bones["plate-settings"]
    _, _, _, sp, nrm = _world_geom(pb)
    assert abs(nrm.y) > 0.95, f"plate-settings must be upright facing -Y, got nrm={tuple(round(c,3) for c in nrm)}"
    assert 0.145 <= sp.x <= 0.165 and 0.145 <= sp.z <= 0.165 and sp.y < 0.01, f"plate-settings span={tuple(round(c,3) for c in sp)}"
    colls = [c.name for c in pb.bone.collections]
    assert colls == ["Root"], f"plate-settings collections={colls}, expected=['Root']"

for bn, exp_x in (("hips", (0.38, 0.42)), ("chest", (0.28, 0.32)), ("neck", (0.12, 0.16))):
    pb = rig.pose.bones.get(bn)
    if pb is not None:
        _, _, _, sp, nrm = _world_geom(pb)
        assert abs(nrm.z) > 0.85, f"{bn}: expected horizontal nrm.z > 0.85, got {tuple(round(c,3) for c in nrm)}"
        assert exp_x[0] <= sp.x <= exp_x[1], f"{bn}: span.x={sp.x:.3f} outside {exp_x}"
if "head" in rig.pose.bones:
    pb = rig.pose.bones["head"]
    _, _, _, sp, nrm = _world_geom(pb)
    assert abs(nrm.z) > 0.98, f"head: expected flat horizontal nrm.z > 0.98, got {tuple(round(c,3) for c in nrm)}"
    assert 0.22 <= sp.x <= 0.24, f"head: span.x={sp.x:.3f}, expected ~0.231"

if "chest" in rig.pose.bones:
    colls = [c.name for c in rig.pose.bones["chest"].bone.collections]
    assert colls == ["Torso (IK)"], f"chest collections={colls}, expected=['Torso (IK)']"

for bn in ("thigh_parent.L", "thigh_parent.R"):
    pb = rig.pose.bones.get(bn)
    if pb is not None:
        _, _, _, sp, nrm = _world_geom(pb)
        assert abs(nrm.x) > 0.90, f"{bn}: expected lateral nrm.x > 0.90, got {tuple(round(c,3) for c in nrm)}"
        assert 0.09 <= max(sp) <= 0.11, f"{bn}: span={tuple(round(c,3) for c in sp)}"

for bn in ("upper_arm_parent.L", "upper_arm_parent.R"):
    pb = rig.pose.bones.get(bn)
    if pb is not None:
        _, _, _, sp, nrm = _world_geom(pb)
        assert abs(nrm.x) > 0.65 and abs(nrm.y) < 0.30, f"{bn}: expected tilted lateral nrm, got {tuple(round(c,3) for c in nrm)}"
        assert 0.09 <= max(sp) <= 0.11, f"{bn}: span={tuple(round(c,3) for c in sp)}"

# Eye tracker & head-controller parity
is_wuwa_face = bool(rig.get("ww_face_rig_version")) or ("EyeTracker" in rig.pose.bones)
eye_master = None
if not is_wuwa_face:
    for m_name, l_name, r_name in (
        ("eyetrack", "eyetrack_L", "eyetrack_R"),
        ("CTRL-Eye_Master", "CTRL-Eye.L", "CTRL-Eye.R"),
        ("Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R"),
        ("Eye-Track-Master", "Eye.L", "Eye.R"),
        ("Eyes", "Eye.L", "Eye.R"),
    ):
        if m_name in rig.pose.bones:
            eye_master = rig.pose.bones[m_name]
            assert eye_master.custom_shape and len(eye_master.custom_shape.data.vertices) == 32 and "eye controller" in eye_master.custom_shape.name.lower(), f"{m_name}: bad shape {eye_master.custom_shape}"
            _, _, _, _, em_nrm = _world_geom(eye_master)
            assert abs(em_nrm.y) > 0.95, f"{m_name}: must face -Y, got {tuple(round(c,3) for c in em_nrm)}"
            _rgb_close(eye_master, RED)
            assert [c.name for c in eye_master.bone.collections] == ["Face"], f"{m_name}: collections={[c.name for c in eye_master.bone.collections]}, expected=['Face']"
            assert rig.data.collections["Face"].is_visible, "Face collection must be visible"
            for ename in (l_name, r_name):
                epb = rig.pose.bones.get(ename)
                if epb is not None:
                    assert epb.custom_shape and len(epb.custom_shape.data.vertices) == 48 and "eye circle" in epb.custom_shape.name.lower(), f"{ename}: bad shape {epb.custom_shape}"
                    _, _, _, _, e_nrm = _world_geom(epb)
                    assert abs(e_nrm.y) > 0.95, f"{ename}: must face -Y, got {tuple(round(c,3) for c in e_nrm)}"
                    _rgb_close(epb, RED)
                    assert [c.name for c in epb.bone.collections] == ["Face"], f"{ename}: collections={[c.name for c in epb.bone.collections]}, expected=['Face']"
            break

if "head-controller" in rig.pose.bones:
    hc = rig.pose.bones["head-controller"]
    _, _, hc_ctr, hc_sp, hc_nrm = _world_geom(hc)
    assert abs(hc_nrm.y) > 0.95, f"head-controller must face -Y, got {tuple(round(c,3) for c in hc_nrm)}"
    assert 0.024 <= hc_sp.x <= 0.048 and 0.024 <= hc_sp.z <= 0.048, f"head-controller span={tuple(round(c,3) for c in hc_sp)}"
    colls = [c.name for c in hc.bone.collections]
    assert colls == ["Face"], f"head-controller collections={colls}, expected=['Face']"
    if eye_master is not None:
        _, _, eye_ctr, _, _ = _world_geom(eye_master)
        assert hc_ctr.z < eye_ctr.z, f"head-controller ctr.z={hc_ctr.z:.3f} must be below eye tracker ctr.z={eye_ctr.z:.3f}"
        assert abs(hc_ctr.y - eye_ctr.y) < 0.02, f"head-controller ctr.y={hc_ctr.y:.3f} misaligned with eye tracker ctr.y={eye_ctr.y:.3f}"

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

# WuWa on-face rig preservation check & retired duplicate eyetrack check
if is_wuwa_face:
    if "EyeTracker" in rig.pose.bones:
        et = rig.pose.bones["EyeTracker"]
        assert et.custom_shape and len(et.custom_shape.data.vertices) == 68 and et.color.palette == "THEME01"
        assert [c.name for c in et.bone.collections] == ["Face"], f"EyeTracker colls={[c.name for c in et.bone.collections]}"
    for ename in ("Eye.L", "Eye.R"):
        if ename in rig.pose.bones:
            epb = rig.pose.bones[ename]
            assert epb.custom_shape and len(epb.custom_shape.data.vertices) == 32 and epb.color.palette == "THEME09"
            assert [c.name for c in epb.bone.collections] == ["Face"], f"{ename} colls={[c.name for c in epb.bone.collections]}"
    for dupe_name in ("eyetrack", "eyetrack_L", "eyetrack_R", "Eye-Track-Master"):
        if dupe_name in rig.pose.bones:
            dpb = rig.pose.bones[dupe_name]
            dcolls = [c.name for c in dpb.bone.collections]
            assert dcolls in (["Other"], ["Others"]), f"{dupe_name}: duplicate eyetrack should be in Other/Others, got {dcolls}"
            assert dpb.bone.hide is True, f"{dupe_name}: duplicate eyetrack must be hidden"
            assert dpb.custom_shape is None, f"{dupe_name}: duplicate eyetrack must have custom_shape=None"

# Unmapped floating thumb check across all 11 games
head_z = rig.data.bones["head"].head_local.z if "head" in rig.data.bones else 1.4
thumb_tol = 0.20 * max(1.0, head_z / 1.4)
for side in ("L", "R"):
    tb = rig.data.bones.get(f"thumb.01_master.{side}")
    hb = rig.data.bones.get(f"hand_ik.{side}")
    if tb is not None and hb is not None:
        dist = (tb.head_local - hb.head_local).length
        assert dist < thumb_tol, f"thumb.01_master.{side} is {dist:.3f}m away from hand_ik.{side} (limit {thumb_tol:.3f}m)"

# Strict MCH-* / mch-* bone collection audit (must be strictly in hidden Other / Others)
for b in rig.data.bones:
    if b.name.startswith(("MCH-", "mch-")):
        colls = [c.name for c in b.collections]
        assert colls, f"{b.name}: MCH bone has NO bone collection (unassigned!)"
        assert all(c in ("Other", "Others") for c in colls), f"{b.name}: MCH bone in wrong collections {colls}"
        assert not any(c.is_visible for c in b.collections), f"{b.name}: MCH bone in visible collection {colls}"

# Strict hygiene audit: 0 invalid/dangling drivers & 0 dangling bone constraints
valid_bones = set(rig.pose.bones.keys())
_pb_re = re.compile(r'pose\.bones\[(?:"([^"]+)"|\'([^\']+)\')\]')
for owner in (rig, rig.data):
    ad = getattr(owner, "animation_data", None)
    if ad is None:
        continue
    for fc in ad.drivers:
        assert fc.is_valid, f"Invalid driver on {owner.name}: {fc.data_path}"
        for m in _pb_re.finditer(fc.data_path or ""):
            bn = m.group(1) or m.group(2)
            assert bn in valid_bones, f"Driver targets missing bone '{bn}': {fc.data_path}"
for pb in rig.pose.bones:
    for con in pb.constraints:
        if con.type == "ARMATURE":
            for tgt in con.targets:
                if tgt.target == rig and tgt.subtarget:
                    assert tgt.subtarget in valid_bones, f"{pb.name}.{con.name}: dangling armature target '{tgt.subtarget}'"
        elif getattr(con, "target", None) == rig:
            sub = getattr(con, "subtarget", "")
            if sub:
                assert sub in valid_bones, f"{pb.name}.{con.name}: dangling constraint target '{sub}'"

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
