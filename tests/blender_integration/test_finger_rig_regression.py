"""Dedicated finger-rig regression tests for Firefly, Trailblazer, and Genshin Aether.

Verifies 1:1 parity with ``dedosBienHecho.blend``:
- Single valid ``rotation_euler[0]`` driver ``((1-sy)*pi)`` on ``MCH-*.02_drv`` (``scale.y``)
  and ``MCH-*.03_drv`` (``scale.x``), ``lock_scale = (False, False, True)``.
- Strict axis separation: Y rotates middle digit (.02), X rotates last digit (.03),
  uniform S curls both together, local +X master rotation bends .01 cleanly inward.
- Zero sideways curl (``|sideways| <= 0.25``) on all 4 fingers.
- Actual mesh vertex deformation on ``Body``.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from setup_wizard.services.isolation.job_payload import resolve_wizard_operator
from tests.helpers.character_registry import GAME_ENUM_NAMES

CASES = [
    ("hsr", "firefly-spring-missive"),
    ("hsr", "Trailblazer(M)Destruction"),
    ("genshin", "Aether"),
]


@pytest.mark.blender_integration
@pytest.mark.parametrize("game,folder", CASES)
def test_finger_rig_regression_bone_and_mesh(
    game: str,
    folder: str,
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    char_dir = repo_root / "chars" / game / folder
    if not char_dir.is_dir():
        pytest.skip(f"Fixture not found: {char_dir}")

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
        f"Setup failed for {game}/{folder}: {status.get('message')}\n{status.get('traceback', '')}"
    )
    assert result_blend.is_file()

    audit_code = r"""
import math, sys, bpy
from mathutils import Vector

blend_path = sys.argv[-1]
ref_path = sys.argv[-2]
bpy.ops.wm.open_mainfile(filepath=blend_path)
rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.data and o.data.get("rig_id")), None)
assert rig is not None, "No Rigify rig found"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="POSE")

db = rig.data.bones
mw3 = rig.matrix_world.to_3x3()

# 1. Bone-level audit across all 10 finger masters
verified = 0
for side in (".L", ".R"):
    idx_kn = db[f"DEF-f_index.01{side}"]
    pnk_kn = db[f"DEF-f_pinky.01{side}"]
    f_vecs = [
        (db[f"DEF-{fn}.01{side}"].tail_local - db[f"DEF-{fn}.01{side}"].head_local).normalized()
        for fn in ("f_index", "f_middle", "f_ring", "f_pinky")
    ]
    v_finger = sum(f_vecs, Vector()).normalized()
    v_across = (pnk_kn.head_local - idx_kn.head_local).normalized()
    palm_in = (v_across.cross(v_finger) if side == ".L" else v_finger.cross(v_across)).normalized()
    thumb_in = (0.15 * palm_in + 0.99 * v_across).normalized()
    palm_w = (mw3 @ palm_in).normalized()
    thumb_w = (mw3 @ thumb_in).normalized()
    va_w = (mw3 @ v_across).normalized()

    for digit in ("f_index", "f_middle", "f_ring", "f_pinky", "thumb"):
        master = rig.pose.bones[f"{digit}.01_master{side}"]
        base_pb = rig.pose.bones[f"DEF-{digit}.01{side}"]
        mid_pb = rig.pose.bones[f"DEF-{digit}.02{side}"]
        tip_pb = rig.pose.bones[f"DEF-{digit}.03{side}"]
        assert tuple(master.lock_scale) == (False, False, True), f"{master.name} lock_scale={tuple(master.lock_scale)}"
        for phalanx, exp_axis in (("02", "scale.y"), ("03", "scale.x")):
            dp = f'pose.bones["MCH-{digit}.{phalanx}_drv{side}"].rotation_euler'
            matches = [fc for fc in rig.animation_data.drivers if fc.data_path == dp]
            assert len(matches) == 1, f"{dp}: count={len(matches)}"
            fc = matches[0]
            assert fc.is_valid and fc.array_index == 0, f"{dp}: valid={fc.is_valid} idx={fc.array_index}"
            assert fc.driver.expression.strip() == "((1-sy)*pi)", f"{dp}: expr={fc.driver.expression!r}"
            assert any(t.data_path.endswith(exp_axis) for v in fc.driver.variables for t in v.targets)

        is_thumb = digit == "thumb"
        exp_w = thumb_w if is_thumb else palm_w
        min_dot = 0.70 if is_thumb else 0.78

        master.scale = (1.0, 1.0, 1.0)
        old_rm = master.rotation_mode
        master.rotation_mode = "XYZ"
        master.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        p0_base = (rig.matrix_world @ base_pb.tail).copy()
        p0_mid = (rig.matrix_world @ mid_pb.tail).copy()
        p0_tip = (rig.matrix_world @ tip_pb.tail).copy()
        q0_tip = tip_pb.matrix.to_quaternion().copy()

        master.scale = (1.0, 0.75, 1.0)
        bpy.context.view_layer.update()
        d_base_y = (rig.matrix_world @ base_pb.tail) - p0_base
        d_mid_y = (rig.matrix_world @ mid_pb.tail) - p0_mid
        ang_tip_y = tip_pb.matrix.to_quaternion().rotation_difference(q0_tip).angle
        assert d_mid_y.length > 1e-4 and d_mid_y.normalized().dot(exp_w) >= min_dot
        assert d_base_y.length < 1e-5
        if not is_thumb:
            assert abs(d_mid_y.normalized().dot(va_w)) <= 0.25, f"{master.name} Y sideways={d_mid_y.normalized().dot(va_w):+.2f}"

        master.scale = (0.75, 1.0, 1.0)
        bpy.context.view_layer.update()
        d_mid_x = (rig.matrix_world @ mid_pb.tail) - p0_mid
        d_tip_x = (rig.matrix_world @ tip_pb.tail) - p0_tip
        assert d_tip_x.length > 1e-4 and d_tip_x.normalized().dot(exp_w) >= min_dot
        assert d_mid_x.length < 1e-5
        if not is_thumb:
            assert abs(d_tip_x.normalized().dot(va_w)) <= 0.25, f"{master.name} X sideways={d_tip_x.normalized().dot(va_w):+.2f}"

        master.scale = (0.75, 0.75, 1.0)
        bpy.context.view_layer.update()
        ang_tip_s = tip_pb.matrix.to_quaternion().rotation_difference(q0_tip).angle
        assert ang_tip_s > ang_tip_y + 0.1

        master.scale = (1.0, 1.0, 1.0)
        master.rotation_euler = (math.radians(45.0), 0.0, 0.0)
        bpy.context.view_layer.update()
        d_rot = (rig.matrix_world @ base_pb.tail) - p0_base
        assert d_rot.length > 1e-4 and d_rot.normalized().dot(exp_w) >= (0.70 if is_thumb else 0.75)
        if not is_thumb:
            assert abs(d_rot.normalized().dot(va_w)) <= 0.25, f"{master.name} rotX sideways={d_rot.normalized().dot(va_w):+.2f}"

        master.rotation_euler = (0.0, 0.0, 0.0)
        master.rotation_mode = old_rm
        master.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        verified += 1

assert verified == 10, f"Expected all 10 finger masters verified, got {verified}"

# 2. Actual mesh vertex deformation check on Body
body = bpy.data.objects.get("Body")
if body is not None:
    for mod in body.modifiers:
        if mod.type != "ARMATURE":
            mod.show_viewport = False

    def _vg_center(vg_name):
        deps = bpy.context.evaluated_depsgraph_get()
        vg = body.vertex_groups.get(vg_name)
        if vg is None:
            return None
        idx = vg.index
        ev = body.evaluated_get(deps)
        me = ev.to_mesh()
        pts = []
        if len(me.vertices) == len(body.data.vertices):
            for v in body.data.vertices:
                for g in v.groups:
                    if g.group == idx and g.weight >= 0.85:
                        pts.append(body.matrix_world @ me.vertices[v.index].co)
                        break
        ev.to_mesh_clear()
        return sum(pts, Vector()) / len(pts) if pts else None

    for side in (".L", ".R"):
        idx_kn = db[f"DEF-f_index.01{side}"]
        pnk_kn = db[f"DEF-f_pinky.01{side}"]
        f_vecs = [
            (db[f"DEF-{fn}.01{side}"].tail_local - db[f"DEF-{fn}.01{side}"].head_local).normalized()
            for fn in ("f_index", "f_middle", "f_ring", "f_pinky")
        ]
        v_finger = sum(f_vecs, Vector()).normalized()
        v_across = (pnk_kn.head_local - idx_kn.head_local).normalized()
        palm_in = (v_across.cross(v_finger) if side == ".L" else v_finger.cross(v_across)).normalized()
        palm_w = (mw3 @ palm_in).normalized()
        va_w = (mw3 @ v_across).normalized()

        master = rig.pose.bones[f"f_index.01_master{side}"]
        master.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        c0_1 = _vg_center(f"DEF-f_index.01{side}")
        c0_2 = _vg_center(f"DEF-f_index.02{side}")
        c0_3 = _vg_center(f"DEF-f_index.03{side}")
        if c0_1 is None or c0_2 is None or c0_3 is None:
            continue

        master.scale = (1.0, 0.5, 1.0)
        bpy.context.view_layer.update()
        cy_1 = _vg_center(f"DEF-f_index.01{side}")
        cy_2 = _vg_center(f"DEF-f_index.02{side}")
        dy_2 = cy_2 - c0_2
        assert dy_2.length > 0.003, f"Mesh f_index.02{side} did not deform on Y=0.5 (len={dy_2.length:.5f})"
        assert dy_2.normalized().dot(palm_w) >= 0.55, f"Mesh Y dot={dy_2.normalized().dot(palm_w):+.2f}"
        assert abs(dy_2.normalized().dot(va_w)) <= 0.25, f"Mesh Y sideways={dy_2.normalized().dot(va_w):+.2f}"
        assert (cy_1 - c0_1).length < 0.001, f"Mesh .01 moved on Y=0.5: {(cy_1 - c0_1).length:.5f}"

        master.scale = (0.5, 1.0, 1.0)
        bpy.context.view_layer.update()
        cx_2 = _vg_center(f"DEF-f_index.02{side}")
        cx_3 = _vg_center(f"DEF-f_index.03{side}")
        dx_3 = cx_3 - c0_3
        assert dx_3.length > 0.003, f"Mesh f_index.03{side} did not deform on X=0.5 (len={dx_3.length:.5f})"
        assert dx_3.normalized().dot(palm_w) >= 0.55, f"Mesh X dot={dx_3.normalized().dot(palm_w):+.2f}"
        assert abs(dx_3.normalized().dot(va_w)) <= 0.25, f"Mesh X sideways={dx_3.normalized().dot(va_w):+.2f}"
        assert (cx_2 - c0_2).length < 0.001, f"Mesh .02 moved on X=0.5: {(cx_2 - c0_2).length:.5f}"

        master.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()

# 3. Direct parity check against dedosBienHecho.blend (saved in Blender 5.x; skip open on 4.1)
if ref_path and ref_path != "NONE" and bpy.app.version >= (4, 5):
    def _max_z_angle(bpath):
        bpy.ops.wm.open_mainfile(filepath=bpath)
        r = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.data and o.data.get("rig_id"))
        b = r.data.bones
        mx = 0.0
        for side in (".L", ".R"):
            fv = sum([(b[f"DEF-{fn}.01{side}"].tail_local - b[f"DEF-{fn}.01{side}"].head_local).normalized() for fn in ("f_index", "f_middle", "f_ring", "f_pinky")], Vector()).normalized()
            va = (b[f"DEF-f_pinky.01{side}"].head_local - b[f"DEF-f_index.01{side}"].head_local).normalized()
            pi = (va.cross(fv) if side == ".L" else fv.cross(va)).normalized()
            for fn in ("f_index", "f_middle", "f_ring", "f_pinky"):
                for i in (1, 2, 3):
                    z = b[f"DEF-{fn}.0{i}{side}"].matrix_local.to_3x3().col[2].normalized()
                    mx = max(mx, math.degrees(z.angle(pi)))
        return mx
    got_max = _max_z_angle(blend_path)
    ref_max = _max_z_angle(ref_path)
    assert got_max <= max(ref_max + 2.0, 15.0), f"Roll tilt {got_max:.1f}deg exceeds reference {ref_max:.1f}deg"

print(f"FINGER_REGRESSION_PASS verified={verified}")
"""
    ref_blend = repo_root / "dedosBienHecho.blend"
    ref_arg = str(ref_blend) if (folder == "Trailblazer(M)Destruction" and ref_blend.is_file()) else "NONE"
    audit_script = tmp_path / "audit_fingers_regression.py"
    audit_script.write_text(audit_code, encoding="utf-8")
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
            ref_arg,
            str(result_blend),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd=str(repo_root),
    )
    assert audit.returncode == 0 and "FINGER_REGRESSION_PASS" in audit.stdout, (
        f"Finger regression audit failed for {game}/{folder}:\n"
        f"STDOUT:\n{audit.stdout[-1500:]}\nSTDERR:\n{audit.stderr[-1500:]}"
    )
