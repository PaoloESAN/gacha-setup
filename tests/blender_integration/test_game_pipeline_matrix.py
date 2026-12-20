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
