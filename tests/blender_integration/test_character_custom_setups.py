"""Unified E2E integration test suite for all character-specific custom setups, grouped by game.

Auto-discovers every built-in profile under ``setup_wizard/character_custom_setups/profiles/``,
matches each profile to a real character folder in ``chars/<game>/``, runs the full isolated
setup pipeline in headless Blender, and audits the resulting ``.blend`` (clean exit, meshes,
materials, rigs, and valid drivers).

Run all custom character profiles present in ``chars/``:
    pytest tests/blender_integration/test_character_custom_setups.py -v --blender-version 4.5
    pytest tests/blender_integration/test_character_custom_setups.py -v --blender-version 5.2

Run a single game or character:
    pytest tests/blender_integration/test_character_custom_setups.py -v -k "genshin and mitya" --blender-version 4.5
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from setup_wizard.services.isolation.job_payload import resolve_wizard_operator


# Map GameType enum values -> (short game key, chars/ subfolder)
_GAME_TYPE_TO_FOLDER = {
    "GENSHIN_IMPACT": ("genshin", "genshin"),
    "HONKAI_STAR_RAIL": ("hsr", "hsr"),
    "ZENLESS_ZONE_ZERO": ("zzz", "zzz"),
    "WUTHERING_WAVES": ("wuwa", "wuwa"),
    "NEVERNESS_TO_EVERNESS": ("nte", "nte"),
    "ARKNIGHTS_ENDFIELD": ("ake", "ake"),
    "PUNISHING_GRAY_RAVEN": ("pgr", "pgr"),
    "HONKAI_IMPACT_3RD": ("hi3", "hi3"),
    "HONKAI_NEXUS_ANIMA": ("hna", "hna"),
    "MILASTRA_WONDERLAND": ("milastra", "milastra"),
    "SILVER_PALACE": ("sp", "sp"),
}


def _discover_profile_cases():
    """Return list of (game_enum, game_key, profile_id, char_dir_name) for all built-in profiles."""
    repo_root = Path(__file__).resolve().parents[2]
    chars_root = repo_root / "chars"
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    prev = {k: sys.modules.get(k) for k in ("bpy", "bmesh", "mathutils", "mathutils.kdtree")}
    sys.modules["bpy"] = SimpleNamespace(
        props=SimpleNamespace(
            BoolProperty=lambda **kw: None,
            FloatProperty=lambda **kw: None,
            IntProperty=lambda **kw: None,
            StringProperty=lambda **kw: None,
            EnumProperty=lambda **kw: None,
            FloatVectorProperty=lambda **kw: None,
        ),
        types=SimpleNamespace(
            Operator=object,
            Panel=object,
            PropertyGroup=object,
            Scene=SimpleNamespace(),
            Object=SimpleNamespace(),
        ),
        data=SimpleNamespace(objects=[], materials=[], node_groups=[], images=[]),
        context=SimpleNamespace(scene=None),
        utils=SimpleNamespace(register_class=lambda cls: None, unregister_class=lambda cls: None),
    )
    sys.modules["bmesh"] = SimpleNamespace(new=lambda: None)
    sys.modules["mathutils"] = SimpleNamespace(Vector=tuple, Matrix=tuple, __path__=[])
    sys.modules["mathutils.kdtree"] = SimpleNamespace(KDTree=object)

    try:
        from setup_wizard.character_custom_setups import registry

        importlib.import_module("setup_wizard.character_custom_setups.profiles")
        profiles = dict(registry._PROFILES)
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    cases = []
    for pid, prof in sorted(profiles.items()):
        gt = prof.game_types[0] if prof.game_types else None
        if gt not in _GAME_TYPE_TO_FOLDER:
            continue
        game_key, chars_sub = _GAME_TYPE_TO_FOLDER[gt]
        game_chars_dir = chars_root / chars_sub
        matched_dir = None
        if game_chars_dir.is_dir():
            candidates = sorted(d for d in game_chars_dir.iterdir() if d.is_dir())
            for alias in prof.aliases:
                al = alias.lower()
                for cand in candidates:
                    if al in cand.name.lower():
                        matched_dir = cand.name
                        break
                if matched_dir:
                    break
        cases.append(
            pytest.param(
                gt,
                game_key,
                pid,
                matched_dir,
                id=f"{game_key}-{pid}",
            )
        )
    return cases


@pytest.mark.blender_integration
@pytest.mark.parametrize(("game_enum", "game_key", "profile_id", "char_dir_name"), _discover_profile_cases())
def test_character_custom_setup_profile_e2e(
    game_enum: str,
    game_key: str,
    profile_id: str,
    char_dir_name: str | None,
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """Run full isolated character setup for every built-in custom profile whose asset exists in chars/."""
    if not char_dir_name:
        pytest.skip(f"No character folder in chars/{game_key}/ matching profile '{profile_id}'")

    char_dir = repo_root / "chars" / game_key / char_dir_name
    if not char_dir.is_dir():
        pytest.skip(f"Character folder missing: {char_dir}")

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
        f"Custom setup failed for {game_key}/{profile_id} ({char_dir.name}): {status.get('message')}\n"
        f"{status.get('traceback', '')}"
    )
    assert result_blend.is_file() and result_blend.stat().st_size > 10_000, (
        f"Expected non-empty result blend at {result_blend}"
    )

    inspect_code = """
import sys, bpy
blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert meshes, "Custom character setup produced zero meshes"
mats = [m for m in bpy.data.materials if m.use_nodes]
assert mats, "Custom character setup produced zero node-based materials"

armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
assert armatures, "Custom character setup produced zero armatures"

for arm in armatures:
    for owner in (arm, arm.data):
        ad = getattr(owner, "animation_data", None)
        if ad is None:
            continue
        for fc in ad.drivers:
            assert fc.is_valid, f"Invalid driver on {owner.name}: {fc.data_path}"

print(f"CUSTOM_PROFILE_AUDIT_PASS meshes={len(meshes)} mats={len(mats)} rigs={len(armatures)}")
"""
    audit_script = tmp_path / f"audit_{profile_id}.py"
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
    assert audit.returncode == 0 and "CUSTOM_PROFILE_AUDIT_PASS" in audit.stdout, (
        f"Custom profile audit failed for {game_key}/{profile_id} ({char_dir.name}):\n"
        f"STDOUT:\n{audit.stdout[-1500:]}\nSTDERR:\n{audit.stderr[-1500:]}"
    )
