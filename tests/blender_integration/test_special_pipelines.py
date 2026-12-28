"""Unified E2E integration tests for special pipelines (read-only on chars/).

Covers the 5 special/non-standard pipelines in one place:
  1. ZZZ Bangboo        (chars/bangboo/*)
  2. Genshin Impact NPC (chars/npc-genshin/*)
  3. PGR Chibi          (chars/pgr/* containing _FaceMark in manifest.json)
  4. Weapons / Props    (disable_rigging=True mode: chars/weapons/* or props/character fallback)
  5. MMD / PMX          (chars/mmd/* — auto-runs when a .pmx fixture is present)

Run all special pipelines:
    pytest tests/blender_integration/test_special_pipelines.py -v --blender-version 4.5
    pytest tests/blender_integration/test_special_pipelines.py -v --blender-version 5.2
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Optional

import pytest

from setup_wizard.services.isolation.job_payload import resolve_wizard_operator


def _find_first_subdir(parent: Path) -> Optional[Path]:
    if not parent.is_dir():
        return None
    dirs = sorted(d for d in parent.iterdir() if d.is_dir())
    return dirs[0] if dirs else None


def _find_pgr_chibi_dir(chars_root: Path) -> Optional[Path]:
    pgr_dir = chars_root / "pgr"
    if not pgr_dir.is_dir():
        return None
    for cand in sorted(d for d in pgr_dir.iterdir() if d.is_dir()):
        for jf in cand.glob("*.json"):
            try:
                if "_FaceMark" in jf.read_text(encoding="utf-8", errors="ignore"):
                    return cand
            except OSError:
                continue
    return None


def _find_weapons_or_props_dir(chars_root: Path) -> tuple[Optional[Path], str]:
    """Return (asset_dir, game_enum) for Weapons / Props (disable_rigging=True) testing."""
    for folder, game_enum in (
        ("weapons", "GENSHIN_IMPACT"),
        ("equipment", "GENSHIN_IMPACT"),
        ("props", "GENSHIN_IMPACT"),
    ):
        found = _find_first_subdir(chars_root / folder)
        if found is not None:
            return found, game_enum

    # Fallback: use a real Genshin character directory with disable_rigging=True
    # so the props/weapons no-rig pipeline is always exercised even without a dedicated weapons/ folder.
    gi_fallback = _find_first_subdir(chars_root / "genshin")
    return gi_fallback, "GENSHIN_IMPACT"


def _find_mmd_dir(chars_root: Path) -> Optional[Path]:
    mmd_dir = chars_root / "mmd"
    if not mmd_dir.is_dir():
        return None
    for cand in sorted(d for d in mmd_dir.iterdir() if d.is_dir()):
        if any(cand.rglob("*.pmx")) or any(cand.rglob("*.pmd")):
            return cand
    return None


def _run_isolated_setup(
    *,
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
    game_enum: str,
    char_dir: Path,
    disable_rigging: bool = False,
) -> tuple[Path, dict[str, str]]:
    runner = repo_root / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"
    status_path = tmp_path / "status.json"
    result_blend = tmp_path / "character_result.blend"
    job_path = tmp_path / "job.json"
    user_cfg = tmp_path / "user_config"
    user_cfg.mkdir(exist_ok=True)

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
        "disable_rigging": disable_rigging,
    }
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    env = os.environ.copy()
    env.pop("PYTEST_CURRENT_TEST", None)
    env.pop("PYTEST_VERSION", None)
    env["GACHA_SETUP_USER_CONFIG_DIR"] = str(user_cfg)
    env["BLENDER_USER_CONFIG"] = str(user_cfg)
    env["PYTHONIOENCODING"] = "utf-8"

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
        f"Setup failed for {game_enum} ({char_dir.name}, disable_rigging={disable_rigging}): "
        f"{status.get('message')}\n{status.get('traceback', '')}"
    )
    assert result_blend.is_file() and result_blend.stat().st_size > 10_000, (
        f"Expected non-empty result blend at {result_blend}"
    )
    return result_blend, env


def _run_blend_audit(
    *,
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
    env: dict[str, str],
    result_blend: Path,
    script_name: str,
    inspect_code: str,
    pass_marker: str,
    label: str,
) -> None:
    audit_script = tmp_path / script_name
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
    assert audit.returncode == 0 and pass_marker in audit.stdout, (
        f"Audit failed for {label}:\n"
        f"STDOUT:\n{audit.stdout[-1500:]}\nSTDERR:\n{audit.stderr[-1500:]}"
    )


@pytest.mark.blender_integration
def test_special_pipeline_zzz_bangboo_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """ZZZ Bangboo: specialized non-humanoid rig, valid drivers/constraints, meshes & materials."""
    char_dir = _find_first_subdir(repo_root / "chars" / "bangboo")
    if char_dir is None:
        pytest.skip("No Bangboo fixture found under chars/bangboo/")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum="ZENLESS_ZONE_ZERO",
        char_dir=char_dir,
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "Bangboo setup produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "Bangboo setup produced zero node-based materials"

armatures = [
    o for o in bpy.data.objects
    if o.type == "ARMATURE"
    and not any(k in o.name.lower() for k in ("lighting", "facerig", "wgt", "metarig"))
]
assert armatures, "Bangboo setup produced zero character armatures"
rig = max(armatures, key=lambda o: len(o.data.bones))
assert len(rig.data.bones) >= 10, f"Bangboo rig has too few bones ({len(rig.data.bones)})"

# Hygiene: 0 invalid drivers and 0 dangling bone constraints
valid_bones = set(rig.pose.bones.keys())
for owner in (rig, rig.data):
    ad = getattr(owner, "animation_data", None)
    if ad is None:
        continue
    for fc in ad.drivers:
        assert fc.is_valid, f"Invalid driver on {owner.name}: {fc.data_path}"
for pb in rig.pose.bones:
    for con in pb.constraints:
        if getattr(con, "target", None) == rig and getattr(con, "subtarget", ""):
            assert con.subtarget in valid_bones, f"{pb.name}.{con.name}: dangling target {con.subtarget!r}"

print(f"BANGBOO_AUDIT_PASS rig={rig.name} bones={len(rig.data.bones)} meshes={len(meshes)} mats={len(mats)}")
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name="audit_bangboo.py",
        inspect_code=inspect_code,
        pass_marker="BANGBOO_AUDIT_PASS",
        label=f"bangboo ({char_dir.name})",
    )


@pytest.mark.blender_integration
def test_special_pipeline_genshin_npc_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """Genshin Impact NPC: clean import, materials, rig, symmetry, and zero invalid drivers."""
    char_dir = _find_first_subdir(repo_root / "chars" / "npc-genshin")
    if char_dir is None:
        pytest.skip("No GI NPC fixture found under chars/npc-genshin/")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum="GENSHIN_IMPACT",
        char_dir=char_dir,
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "GI NPC setup produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "GI NPC setup produced zero node-based materials"

armatures = [
    o for o in bpy.data.objects
    if o.type == "ARMATURE"
    and not any(k in o.name.lower() for k in ("lighting", "facerig", "wgt", "metarig"))
]
assert armatures, "GI NPC setup produced zero character armatures"
rig = max(armatures, key=lambda o: len(o.data.bones))
assert len(rig.data.bones) >= 20, f"GI NPC rig has too few bones ({len(rig.data.bones)})"

# Center-bone X-flip alignment if humanoid Rigify controls exist
mw3 = rig.matrix_world.to_3x3()
for cname in ("hips", "chest", "neck", "head"):
    cb = rig.data.bones.get(cname)
    if cb is None:
        continue
    lx = (mw3 @ cb.matrix_local.to_3x3().col[0]).normalized()
    assert abs(lx.x) > 0.85, f"GI NPC {cname}: local X not world-aligned ({tuple(round(c, 3) for c in lx)})"

# Zero invalid drivers
for owner in (rig, rig.data):
    ad = getattr(owner, "animation_data", None)
    if ad is None:
        continue
    for fc in ad.drivers:
        assert fc.is_valid, f"Invalid driver on {owner.name}: {fc.data_path}"

print(f"GI_NPC_AUDIT_PASS rig={rig.name} bones={len(rig.data.bones)} meshes={len(meshes)} mats={len(mats)}")
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name="audit_gi_npc.py",
        inspect_code=inspect_code,
        pass_marker="GI_NPC_AUDIT_PASS",
        label=f"npc-genshin ({char_dir.name})",
    )


@pytest.mark.blender_integration
def test_special_pipeline_pgr_chibi_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """PGR Chibi: verifies chibi model setup, face atlas/UV setup when present, and valid drivers."""
    char_dir = _find_pgr_chibi_dir(repo_root / "chars")
    if char_dir is None:
        pytest.skip("No PGR Chibi fixture (_FaceMark in manifest.json) found under chars/pgr/")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum="PUNISHING_GRAY_RAVEN",
        char_dir=char_dir,
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "PGR Chibi setup produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "PGR Chibi setup produced zero node-based materials"

armatures = [
    o for o in bpy.data.objects
    if o.type == "ARMATURE"
    and not any(k in o.name.lower() for k in ("lighting", "facerig", "wgt", "metarig"))
]
assert armatures, "PGR Chibi setup produced zero armatures"

for arm in armatures:
    for owner in (arm, arm.data):
        ad = getattr(owner, "animation_data", None)
        if ad is None:
            continue
        for fc in ad.drivers:
            assert fc.is_valid, f"Invalid driver on {owner.name}: {fc.data_path}"

has_chibi_uv = any("PGR_ChibiFaceUV" in m.data.uv_layers for m in meshes)
has_chibi_atlas = any(
    m.node_tree and ("PGR_ChibiFace_Atlas" in m.node_tree.nodes or "PGR_ChibiFace_Overlay" in m.node_tree.nodes)
    for m in mats
)
print(
    f"PGR_CHIBI_AUDIT_PASS meshes={len(meshes)} mats={len(mats)} "
    f"chibi_uv={has_chibi_uv} chibi_atlas={has_chibi_atlas}"
)
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name="audit_pgr_chibi.py",
        inspect_code=inspect_code,
        pass_marker="PGR_CHIBI_AUDIT_PASS",
        label=f"pgr-chibi ({char_dir.name})",
    )


@pytest.mark.blender_integration
def test_special_pipeline_weapons_and_props_no_rig_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """Weapons / Equipment / Props mode (disable_rigging=True): materials & meshes set up, Rigify skipped."""
    asset_dir, game_enum = _find_weapons_or_props_dir(repo_root / "chars")
    if asset_dir is None:
        pytest.skip("No weapon/prop/fallback fixture found under chars/")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum=game_enum,
        char_dir=asset_dir,
        disable_rigging=True,
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "Weapons/Props (disable_rigging=True) produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "Weapons/Props (disable_rigging=True) produced zero node-based materials"

# Verify Rigify was NOT generated when disable_rigging=True
for arm in (o for o in bpy.data.objects if o.type == "ARMATURE"):
    assert "hand_ik.L" not in arm.data.bones and "foot_ik.L" not in arm.data.bones, (
        f"Rigify controls should NOT exist when disable_rigging=True (found on {arm.name})"
    )

print(f"WEAPONS_PROPS_AUDIT_PASS meshes={len(meshes)} mats={len(mats)}")
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name="audit_weapons_props.py",
        inspect_code=inspect_code,
        pass_marker="WEAPONS_PROPS_AUDIT_PASS",
        label=f"weapons/props ({asset_dir.name})",
    )


@pytest.mark.blender_integration
def test_special_pipeline_mmd_pmx_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """MMD / PMX pipeline: auto-runs whenever a .pmx/.pmd fixture exists under chars/mmd/."""
    char_dir = _find_mmd_dir(repo_root / "chars")
    if char_dir is None:
        pytest.skip("No MMD/PMX fixture found under chars/mmd/")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum="GENSHIN_IMPACT",
        char_dir=char_dir,
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "MMD/PMX setup produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "MMD/PMX setup produced zero node-based materials"
print(f"MMD_AUDIT_PASS meshes={len(meshes)} mats={len(mats)}")
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name="audit_mmd.py",
        inspect_code=inspect_code,
        pass_marker="MMD_AUDIT_PASS",
        label=f"mmd ({char_dir.name})",
    )


@pytest.mark.blender_integration
@pytest.mark.parametrize(
    "case_id,game_enum,rel_dir",
    [
        ("gi_buckler", "GENSHIN_IMPACT", "well-worn-buckler-default"),
        ("zzz_blastcrawler", "ZENLESS_ZONE_ZERO", "Blastcrawler/Monster_Spider (Blastcrawler)"),
    ],
)
def test_unrigged_models_reopen_without_orphaned_lighting_panel_e2e(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
    case_id: str,
    game_enum: str,
    rel_dir: str,
):
    """Unrigged props/monsters must stay clean after append -> save -> reopen (no orphaned ColorWheels or neon rim)."""
    asset_dir = repo_root / "chars" / rel_dir
    if not asset_dir.is_dir():
        pytest.skip(f"Fixture not found under chars/{rel_dir}")

    result_blend, env = _run_isolated_setup(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        game_enum=game_enum,
        char_dir=asset_dir,
    )
    status_path = tmp_path / "status.json"
    saved_blend = tmp_path / f"{case_id}_reopened.blend"

    inspect_code = f"""
import json, os, sys
sys.path.insert(0, {str(repo_root)!r})
import bpy
import setup_wizard
setup_wizard.register()
from setup_wizard.services.isolation.isolation_service import append_result

result_blend = sys.argv[sys.argv.index("--") + 1]
status = json.loads(open({str(status_path)!r}, encoding="utf-8").read())

bpy.ops.wm.read_factory_settings(use_empty=True)
append_result(
    result_blend,
    manifest_collections=status.get("collections"),
    manifest_loose_objects=status.get("loose_objects"),
    game_type=status.get("game_type", ""),
)
bpy.ops.wm.save_as_mainfile(filepath={str(saved_blend)!r})
bpy.ops.wm.open_mainfile(filepath={str(saved_blend)!r})

scene_names = set(bpy.context.scene.objects.keys())
panel_prefixes = ("colorwheel-", "colorpicker-", "origin-rim", "slider-rim")

# 1. Zero unlinked ColorWheel / ColorPicker / Rim objects left behind
unlinked_panel_objs = [
    o.name for o in bpy.data.objects
    if o.name not in scene_names and o.name.lower().startswith(panel_prefixes)
]
assert not unlinked_panel_objs, f"Unlinked panel objects survive reopen: {{unlinked_panel_objs}}"

# 2. Zero Global Material Properties links to ZZZLightPanelAttr or GI panel color sockets
for ng in bpy.data.node_groups:
    if "global material properties" not in ng.name.lower():
        continue
    # ZZZ Legacy: ZZZLightPanelAttr must have 0 outgoing links
    for n in ng.nodes:
        if n.type == "GROUP" and n.node_tree and "zzzlightpanelattr" in n.node_tree.name.lower():
            out_links = [l for s in n.outputs for l in s.links]
            assert not out_links, f"ZZZLightPanelAttr still connected in {{ng.name}}: {{out_links}}"
    # GI: Ambient Colour / Sharp Lit Colour / Sharp Shadow Colour must not be linked to panel
    out_n = ng.nodes.get("Global Properties") or ng.nodes.get("Group Output")
    if out_n:
        for sock_name in ("Ambient Colour", "Ambient Color", "Sharp Lit Colour", "Sharp Shadow Colour"):
            sock = out_n.inputs.get(sock_name)
            if sock:
                assert not sock.links, f"GI {{ng.name}}.{{sock_name}} still linked after reopen"

print("UNRIGGED_REOPEN_AUDIT_PASS case={case_id}")
"""
    _run_blend_audit(
        repo_root=repo_root,
        blender_exe=blender_exe,
        tmp_path=tmp_path,
        env=env,
        result_blend=result_blend,
        script_name=f"audit_{case_id}_reopen.py",
        inspect_code=inspect_code,
        pass_marker=f"UNRIGGED_REOPEN_AUDIT_PASS case={case_id}",
        label=f"unrigged reopen ({case_id})",
    )
