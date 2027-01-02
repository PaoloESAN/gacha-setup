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

# Complete canonical bone-collection audit for ALL standard rig controls (prevents any bone leaking to Clothes/Tweaks/Other!)
expected_control_collections = {
    "Torso (IK)": ("head", "neck", "chest", "torso", "hips", "breast.L", "breast.R"),
    "Torso (FK)": ("spine_fk", "spine_fk.001", "spine_fk.002", "spine_fk.003"),
    "Arm.L (IK)": ("shoulder.L", "upper_arm_parent.L", "upper_arm_ik.L", "hand_ik.L", "upper_arm_ik_target.L"),
    "Arm.R (IK)": ("shoulder.R", "upper_arm_parent.R", "upper_arm_ik.R", "hand_ik.R", "upper_arm_ik_target.R"),
    "Arm.L (FK)": ("shoulder.L", "upper_arm_parent.L", "upper_arm_fk.L", "forearm_fk.L", "hand_fk.L"),
    "Arm.R (FK)": ("shoulder.R", "upper_arm_parent.R", "upper_arm_fk.R", "forearm_fk.R", "hand_fk.R"),
    "Leg.L (IK)": ("thigh_parent.L", "thigh_ik.L", "foot_ik.L", "foot_heel_ik.L", "foot_spin_ik.L", "toe_ik.L", "thigh_ik_target.L"),
    "Leg.R (IK)": ("thigh_parent.R", "thigh_ik.R", "foot_ik.R", "foot_heel_ik.R", "foot_spin_ik.R", "toe_ik.R", "thigh_ik_target.R"),
    "Leg.L (FK)": ("thigh_parent.L", "thigh_fk.L", "shin_fk.L", "foot_fk.L", "toe_fk.L"),
    "Leg.R (FK)": ("thigh_parent.R", "thigh_fk.R", "shin_fk.R", "foot_fk.R", "toe_fk.R"),
    "Fingers": (
        "thumb.01_master.L", "f_index.01_master.L", "f_middle.01_master.L", "f_ring.01_master.L", "f_pinky.01_master.L",
        "thumb.01_master.R", "f_index.01_master.R", "f_middle.01_master.R", "f_ring.01_master.R", "f_pinky.01_master.R",
    ),
    "Root": ("root", "root.001", "root.002", "plate-settings"),
    ("Props", "Weapon"): ("prop.L", "prop.R"),
}
forbidden_leak_colls = {"Clothes", "Hair", "Tweaks", "Cage", "Other"}
coll_checked = 0
for exp_coll, bnames in expected_control_collections.items():
    allowed_colls = exp_coll if isinstance(exp_coll, tuple) else (exp_coll,)
    for bn in bnames:
        pb = rig.pose.bones.get(bn)
        if pb is None:
            continue
        colls = {c.name for c in pb.bone.collections}
        assert colls & set(allowed_colls), f"Control bone '{bn}' missing from {allowed_colls} (got {sorted(colls)})"
        leaked = colls & forbidden_leak_colls
        assert not leaked, f"Control bone '{bn}' leaked into forbidden collection(s) {sorted(leaked)} (all={sorted(colls)})"
        coll_checked += 1
assert coll_checked >= 25, f"Expected >=25 standard control bones verified across collections, got {coll_checked}"

# Verify default collection visibility (main IK/Torso/Fingers/Root/Face/Face (Detail) visible; Clothes/Hair/FK/Other hidden)
for vis_name in ("Torso (IK)", "Arm.L (IK)", "Arm.R (IK)", "Leg.L (IK)", "Leg.R (IK)", "Fingers", "Root", "Face", "Face (Detail)"):
    c = rig.data.collections.get(vis_name)
    if c is not None:
        assert c.is_visible, f"Default-visible collection '{vis_name}' is unexpectedly hidden!"
for hid_name in ("Other", "Clothes", "Hair", "Tweaks", "Torso (FK)", "Arm.L (FK)", "Arm.R (FK)", "Leg.L (FK)", "Leg.R (FK)"):
    c = rig.data.collections.get(hid_name)
    if c is not None:
        assert not c.is_visible, f"Default-hidden collection '{hid_name}' is unexpectedly visible!"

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
        assert cs is not None and len(cs.data.vertices) == 48 and len(cs.data.edges) == 48, f"{pole_name}: bad Rigify sphere pole widget {cs}"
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

# Strict finger master audit (1:1 parity with dedosBienHecho.blend):
# - rotation_euler[0] ONLY (zero [1]/[2] drivers), expr=((1-sy)*pi)
# - lock_scale=(False, False, True)
# - local Y scale rotates .02 inward (NO sideways curl)
# - local X scale rotates .03 inward (NO sideways curl, strict independence)
# - uniform S scale curls .02 and .03 together
# - local +X master rotation bends .01 inward (NO sideways curl)
import math as _math
db = rig.data.bones
mw3 = rig.matrix_world.to_3x3()
finger_verified = 0
for side in (".L", ".R"):
    idx_kn = db.get(f"DEF-f_index.01{side}")
    pnk_kn = db.get(f"DEF-f_pinky.01{side}") or db.get(f"DEF-f_ring.01{side}")
    if not (idx_kn and pnk_kn):
        continue
    f_vecs = [
        (db[f"DEF-{fn}.01{side}"].tail_local - db[f"DEF-{fn}.01{side}"].head_local).normalized()
        for fn in ("f_index", "f_middle", "f_ring", "f_pinky")
        if f"DEF-{fn}.01{side}" in db
    ]
    v_finger = sum(f_vecs, Vector()).normalized()
    v_across = (pnk_kn.head_local - idx_kn.head_local).normalized()
    palm_in = (v_across.cross(v_finger) if side == ".L" else v_finger.cross(v_across)).normalized()
    thumb_in = (0.15 * palm_in + 0.99 * v_across).normalized()
    palm_w = (mw3 @ palm_in).normalized()
    thumb_w = (mw3 @ thumb_in).normalized()
    va_w = (mw3 @ v_across).normalized()

    for digit in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb"):
        master = rig.pose.bones.get(f"{digit}.01_master{side}")
        base_pb = rig.pose.bones.get(f"DEF-{digit}.01{side}")
        mid_pb = rig.pose.bones.get(f"DEF-{digit}.02{side}")
        tip_pb = rig.pose.bones.get(f"DEF-{digit}.03{side}")
        if not (master and base_pb and mid_pb and tip_pb):
            continue
        assert tuple(master.lock_scale) == (False, False, True), (
            f"{master.name}: expected lock_scale=(False, False, True), got {tuple(master.lock_scale)}"
        )
        for phalanx, exp_axis in (("02", "scale.y"), ("03", "scale.x")):
            drv_dp = f'pose.bones["MCH-{digit}.{phalanx}_drv{side}"].rotation_euler'
            matches = [
                fc for fc in (rig.animation_data.drivers if rig.animation_data else ())
                if fc.data_path == drv_dp
            ]
            assert len(matches) == 1, f"{drv_dp}: expected exactly 1 driver, got {len(matches)}"
            fc = matches[0]
            assert fc.is_valid, f"{drv_dp}: driver is invalid"
            assert fc.array_index == 0, f"{drv_dp}: expected rotation_euler[0], got [{fc.array_index}]"
            assert fc.driver.expression.strip() == "((1-sy)*pi)", (
                f"{drv_dp}: expected expr='((1-sy)*pi)', got {fc.driver.expression!r}"
            )
            tpaths = [t.data_path for v in fc.driver.variables for t in v.targets]
            assert any(tp.endswith(exp_axis) for tp in tpaths), f"{drv_dp}: expected target ending in {exp_axis}, got {tpaths}"

        is_thumb = digit == "thumb"
        exp_w = thumb_w if is_thumb else palm_w
        min_dot = 0.70

        master.scale = (1.0, 1.0, 1.0)
        old_rm = master.rotation_mode
        master.rotation_mode = "XYZ"
        master.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        p0_base = (rig.matrix_world @ base_pb.tail).copy()
        p0_mid = (rig.matrix_world @ mid_pb.tail).copy()
        p0_tip = (rig.matrix_world @ tip_pb.tail).copy()
        q0_tip = tip_pb.matrix.to_quaternion().copy()

        # 1) Local Y scale rotates middle digit (.02) inward, .01 stays still
        # Use a small 0.90 step (~18deg) for tangent curl direction so pre-curved
        # fingers (e.g. WuWa Aemeath) are measured accurately without chord distortion.
        master.scale = (1.0, 0.90, 1.0)
        bpy.context.view_layer.update()
        d_base_y = (rig.matrix_world @ base_pb.tail) - p0_base
        d_mid_y = (rig.matrix_world @ mid_pb.tail) - p0_mid
        ang_tip_y = tip_pb.matrix.to_quaternion().rotation_difference(q0_tip).angle
        assert d_mid_y.length > 1e-4, f"{master.name} scale.y did not move {mid_pb.name}"
        dot_y = d_mid_y.normalized().dot(exp_w)
        assert dot_y >= min_dot, f"{master.name} scale.y curl dot={dot_y:+.2f} < {min_dot}"
        if not is_thumb:
            side_y = abs(d_mid_y.normalized().dot(va_w))
            assert side_y <= 0.25, f"{master.name} scale.y curled sideways: |side|={side_y:.2f}"
        assert d_base_y.length < 1e-5, f"{master.name} scale.y moved {base_pb.name}"

        # 2) Local X scale rotates last digit (.03) inward, .02 stays still
        master.scale = (0.90, 1.0, 1.0)
        bpy.context.view_layer.update()
        d_mid_x = (rig.matrix_world @ mid_pb.tail) - p0_mid
        d_tip_x = (rig.matrix_world @ tip_pb.tail) - p0_tip
        assert d_tip_x.length > 1e-4, f"{master.name} scale.x did not move {tip_pb.name}"
        dot_x = d_tip_x.normalized().dot(exp_w)
        assert dot_x >= min_dot, f"{master.name} scale.x curl dot={dot_x:+.2f} < {min_dot}"
        if not is_thumb:
            side_x = abs(d_tip_x.normalized().dot(va_w))
            assert side_x <= 0.25, f"{master.name} scale.x curled sideways: |side|={side_x:.2f}"
        assert d_mid_x.length < 1e-5, f"{master.name} scale.x moved {mid_pb.name}"

        # 3) Uniform S scale curls .02 and .03 together
        master.scale = (0.90, 0.90, 1.0)
        bpy.context.view_layer.update()
        ang_tip_s = tip_pb.matrix.to_quaternion().rotation_difference(q0_tip).angle
        assert ang_tip_s > ang_tip_y + 0.1, (
            f"{master.name} uniform scale did not curl both joints: ang_s={ang_tip_s:.2f}, ang_y={ang_tip_y:.2f}"
        )

        # 4) Master local +X rotation bends .01 inward (never sideways)
        master.scale = (1.0, 1.0, 1.0)
        master.rotation_euler = (_math.radians(45.0), 0.0, 0.0)
        bpy.context.view_layer.update()
        d_rot = (rig.matrix_world @ base_pb.tail) - p0_base
        assert d_rot.length > 1e-4, f"{master.name} local +X rotation did not move {base_pb.name}"
        dot_rot = d_rot.normalized().dot(exp_w)
        min_rot = 0.70 if is_thumb else 0.75
        assert dot_rot >= min_rot, f"{master.name} local +X rot dot={dot_rot:+.2f} < {min_rot}"
        if not is_thumb:
            side_rot = abs(d_rot.normalized().dot(va_w))
            assert side_rot <= 0.25, f"{master.name} local +X rot bent sideways: |side|={side_rot:.2f}"

        master.rotation_euler = (0.0, 0.0, 0.0)
        master.rotation_mode = old_rm
        master.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        finger_verified += 1
assert finger_verified >= 8, f"Expected >= 8 finger masters verified, got {finger_verified}"

# ---------------------------------------------------------------------------
# Universal Full-Rig Health Audit (applies to ALL 11 games in one place):
# 1. IK limb arrows & heels collection membership (never hidden in Other)
# 2. Center-bone X-flip alignment (Ctrl+C / Ctrl+Shift+V pose mirror readiness)
# 3. Left/Right limb control symmetry
# 4. Arm/forearm twist bone parenting (no elbow/shoulder tearing)
# 5. Hand/wrist rotation propagation to DEF-hand + elbow chain continuity
# ---------------------------------------------------------------------------
rig_scale = max(0.5, head_z / 1.4)

# 1. IK limb arrows & heels must live in their respective IK collections, never Other
for side in ("L", "R"):
    for bname, exp_coll in (
        (f"upper_arm_ik.{side}", f"Arm.{side} (IK)"),
        (f"thigh_ik.{side}", f"Leg.{side} (IK)"),
        (f"foot_heel_ik.{side}", f"Leg.{side} (IK)"),
        (f"toe_ik.{side}", f"Leg.{side} (IK)"),
    ):
        dbone = rig.data.bones.get(bname)
        if dbone is not None:
            bcolls = [c.name for c in dbone.collections]
            assert exp_coll in bcolls, f"{bname}: expected collection {exp_coll!r}, got {bcolls}"
            assert not any(c in ("Other", "Others") for c in bcolls), (
                f"{bname}: IK control must NOT be in Other/Others, got {bcolls}"
            )

# 2. Center-bone pose X-flip alignment (catches roll bugs like WuWa head/neck)
center_checked = 0
for cname in ("hips", "chest", "neck", "head", "torso"):
    cb = rig.data.bones.get(cname)
    if cb is None:
        continue
    local_x_w = (mw3 @ cb.matrix_local.to_3x3().col[0]).normalized()
    assert abs(local_x_w.x) > 0.85 and abs(local_x_w.y) < 0.45 and abs(local_x_w.z) < 0.45, (
        f"{cname}: center bone local X not aligned with world +/-X for pose X-flip: "
        f"{tuple(round(c, 3) for c in local_x_w)}"
    )
    center_checked += 1
assert center_checked >= 3, f"Expected >= 3 center bones verified for X-flip symmetry, got {center_checked}"

# 3. Left/Right limb control mirror symmetry
sym_tol = 0.08 * rig_scale
sym_checked = 0
for base in ("shoulder", "upper_arm_ik", "hand_ik", "thigh_ik", "foot_ik"):
    bl = rig.data.bones.get(f"{base}.L")
    br = rig.data.bones.get(f"{base}.R")
    if bl is None or br is None:
        continue
    hl = rig.matrix_world @ bl.head_local
    hr = rig.matrix_world @ br.head_local
    assert hl.x * hr.x < 0, f"{base}.L/R not on opposite sides of X axis: L.x={hl.x:.3f}, R.x={hr.x:.3f}"
    assert abs(hl.x + hr.x) < sym_tol, f"{base}.L/R X asymmetry: L.x={hl.x:.3f}, R.x={hr.x:.3f} (tol {sym_tol:.3f})"
    assert abs(hl.y - hr.y) < sym_tol, f"{base}.L/R Y asymmetry: L.y={hl.y:.3f}, R.y={hr.y:.3f} (tol {sym_tol:.3f})"
    assert abs(hl.z - hr.z) < sym_tol, f"{base}.L/R Z asymmetry: L.z={hl.z:.3f}, R.z={hr.z:.3f} (tol {sym_tol:.3f})"
    sym_checked += 1
assert sym_checked >= 4, f"Expected >= 4 symmetric L/R limb control pairs, got {sym_checked}"

# 4. Arm & forearm twist bone parenting audit (catches HI3-style arm tearing)
for b in rig.data.bones:
    if b.name.startswith(("DEF-", "ORG-", "MCH-")):
        continue
    low = b.name.lower()
    is_fore_twist = any(k in low for k in ("foretwist", "forearmtwist", "forearm_twist"))
    is_up_twist = any(k in low for k in ("uparmtwist", "upperarmtwist", "upperarm_twist"))
    if not (is_fore_twist or is_up_twist):
        continue
    assert b.parent is not None, f"Arm twist bone {b.name!r} has no parent!"
    p_low = b.parent.name.lower()
    if is_fore_twist:
        assert any(k in p_low for k in ("forearm", "hand", "foretwist", "forearmtwist", "forearm_twist")), (
            f"Forearm twist bone {b.name!r} has invalid parent {b.parent.name!r} (will tear elbow when bent)"
        )
    else:
        assert any(k in p_low for k in ("upper_arm", "upperarm", "uparm", "arm")), (
            f"Upper-arm twist bone {b.name!r} has invalid parent {b.parent.name!r} (will tear shoulder when raised)"
        )

# 5. Hand/wrist rotation propagation to DEF-hand + elbow chain continuity
hands_verified = 0
for side in ("L", "R"):
    def_hand = rig.pose.bones.get(f"DEF-hand.{side}")
    if def_hand is None:
        continue
    # Elbow chain continuity in rest pose
    def_up = rig.data.bones.get(f"DEF-upper_arm.{side}.001") or rig.data.bones.get(f"DEF-upper_arm.{side}")
    def_fa = rig.data.bones.get(f"DEF-forearm.{side}")
    if def_up is not None and def_fa is not None:
        gap = (def_fa.head_local - def_up.tail_local).length
        assert gap < 0.05 * rig_scale, (
            f"Elbow gap between {def_up.name} tail and {def_fa.name} head is {gap:.4f}m"
        )

    # Pick whichever hand controller is currently active (IK vs FK)
    arm_parent = rig.pose.bones.get(f"upper_arm_parent.{side}")
    ik_fk_val = arm_parent.get("IK_FK", 0.0) if arm_parent is not None else 0.0
    ctrl_name = f"hand_fk.{side}" if float(ik_fk_val) >= 0.5 else f"hand_ik.{side}"
    ctrl = rig.pose.bones.get(ctrl_name) or rig.pose.bones.get(f"hand_ik.{side}") or rig.pose.bones.get(f"hand_fk.{side}")
    if ctrl is None:
        continue

    old_rm = ctrl.rotation_mode
    old_rot_e = ctrl.rotation_euler.copy()
    old_rot_q = ctrl.rotation_quaternion.copy()
    ctrl.rotation_mode = "XYZ"
    ctrl.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    q0 = def_hand.matrix.to_quaternion().copy()

    # Rotate 45 deg on local X and local Z; DEF-hand must follow cleanly
    for axis_idx, label in ((0, "X"), (2, "Z")):
        e = [0.0, 0.0, 0.0]
        e[axis_idx] = _math.radians(45.0)
        ctrl.rotation_euler = tuple(e)
        bpy.context.view_layer.update()
        ang_deg = _math.degrees(def_hand.matrix.to_quaternion().rotation_difference(q0).angle)
        assert ang_deg >= 25.0, (
            f"{ctrl.name} local {label} +45deg rotation barely rotated {def_hand.name} ({ang_deg:.1f}deg)"
        )

    ctrl.rotation_euler = old_rot_e
    ctrl.rotation_quaternion = old_rot_q
    ctrl.rotation_mode = old_rm
    bpy.context.view_layer.update()
    hands_verified += 1
assert hands_verified == 2, f"Expected both L and R hands verified for rotation, got {hands_verified}"

# Universal Geometry Nodes Outlines & Outline Lightmap integrity check (catches Blender 4.x & 5.x socket regressions!)
def _read_gn_mat(mod, ident):
    props = getattr(mod, "properties", None)
    if props is not None:
        inps = getattr(props, "inputs", None)
        if inps is not None:
            sock = getattr(inps, ident, None)
            if sock is not None and hasattr(sock, "value"):
                return sock.value
    try:
        return mod.get(ident)
    except Exception:
        return None

outlines_checked = 0
for obj in bpy.data.objects:
    if obj.type != "MESH" or obj.hide_viewport or obj.display_type == "WIRE":
        continue
    for mod in obj.modifiers:
        if mod.type != "NODES" or not mod.node_group or "outline" not in mod.name.lower():
            continue
        iface = getattr(mod.node_group, "interface", None)
        if not iface:
            continue
        for item in iface.items_tree:
            if getattr(item, "in_out", None) != "INPUT" or getattr(item, "socket_type", None) != "NodeSocketMaterial":
                continue
            if "outline" not in item.name.lower():
                continue
            ol_mat = _read_gn_mat(mod, item.identifier)
            if ol_mat is None or not getattr(ol_mat, "use_nodes", False) or not ol_mat.node_tree:
                continue
            ol_low = ol_mat.name.lower()
            if "face" in ol_low or "night soul" in ol_low:
                continue
            lm_node = ol_mat.node_tree.nodes.get("Main_Lightmap")
            if lm_node is not None and lm_node.type == "TEX_IMAGE":
                base_name = ol_mat.name.replace(" Outlines", "").replace(" outlines", "")
                base_mat = bpy.data.materials.get(base_name)
                base_lm = base_mat.node_tree.nodes.get("Main_Lightmap") if (base_mat and base_mat.use_nodes and base_mat.node_tree) else None
                if base_lm and getattr(base_lm, "image", None) is not None:
                    assert lm_node.image is not None, (
                        f"Outline material '{ol_mat.name}' on '{obj.name}' has Main_Lightmap=None "
                        f"even though base material '{base_mat.name}' has '{base_lm.image.name}'!"
                    )
                    assert lm_node.image.colorspace_settings.name == "Non-Color", (
                        f"Outline lightmap '{lm_node.image.name}' on '{ol_mat.name}' has colorspace "
                        f"'{lm_node.image.colorspace_settings.name}' instead of 'Non-Color'"
                    )
                    outlines_checked += 1

print(
    f"ROOTSHAPES_AUDIT_PASS rig={rig.name} checked={checked} fingers={finger_verified} "
    f"center={center_checked} sym={sym_checked} hands={hands_verified} outlines={outlines_checked}"
)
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
