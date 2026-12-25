"""Unit regression checks for isolated_runner.py bootstrap and path resolution."""

from __future__ import annotations

import ast
from pathlib import Path

RUNNER_PATH = (
    Path(__file__).resolve().parents[2]
    / "setup_wizard"
    / "services"
    / "isolation"
    / "isolated_runner.py"
)


def test_isolated_runner_imports_operators_genshin_setup_wizard():
    src = RUNNER_PATH.read_text(encoding="utf-8")
    assert '.operators.genshin_setup_wizard' in src, (
        "isolated_runner.py should import module_name + '.operators.genshin_setup_wizard' first"
    )
    # Must still parse cleanly
    ast.parse(src, filename=str(RUNNER_PATH))


def test_isolated_runner_prefers_job_character_directory_in_save_and_quit():
    src = RUNNER_PATH.read_text(encoding="utf-8")
    assert "prepare_image_paths(JOB.get('character_directory') or get_active_character_directory())" in src, (
        "save_and_quit() must prefer JOB.get('character_directory') over the mutated active character directory"
    )
