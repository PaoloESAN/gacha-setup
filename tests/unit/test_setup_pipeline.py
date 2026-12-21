"""Unit tests for SetupPipeline, hook ordering, fail-fast errors, and Phase 1 regressions."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import GamePipelineHooks
from setup_wizard.core.context import SetupContext
from setup_wizard.core.pipeline import PipelineStep, SetupPipeline

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_setup_pipeline_runs_steps_and_fires_game_and_profile_hooks():
    log = []
    profile = SimpleNamespace(
        on_after_import=lambda ctx: log.append("profile:after_import"),
        on_after_materials=lambda ctx: log.append("profile:after_materials"),
        on_after_outlines=lambda ctx: log.append("profile:after_outlines"),
        on_finish_setup=lambda ctx: log.append("profile:finish_setup"),
    )
    game_hooks = GamePipelineHooks(
        on_after_import=lambda ctx: log.append("game:after_import"),
        on_finish_setup=lambda ctx: log.append("game:finish_setup"),
    )
    steps = [
        PipelineStep("import", lambda ctx: log.append("step:import"), hook_stage="after_import"),
        PipelineStep("materials", lambda ctx: log.append("step:materials"), hook_stage="after_materials"),
        PipelineStep("outlines", lambda ctx: log.append("step:outlines"), hook_stage="after_outlines"),
    ]
    ctx = SetupContext(game_id="GENSHIN_IMPACT", character_profile=profile)
    result = SetupPipeline(steps, game_hooks=game_hooks).run(ctx)

    assert result.ok is True
    assert log == [
        "step:import",
        "game:after_import",
        "profile:after_import",
        "step:materials",
        "profile:after_materials",
        "step:outlines",
        "profile:after_outlines",
        "game:finish_setup",
        "profile:finish_setup",
    ]


@pytest.mark.unit
def test_setup_pipeline_stops_immediately_on_error():
    log = []

    def boom(ctx):
        log.append("boom")
        raise RuntimeError("broken step")

    steps = [
        PipelineStep("first", lambda ctx: log.append("first")),
        PipelineStep("boom", boom),
        PipelineStep("never", lambda ctx: log.append("never")),
    ]
    result = SetupPipeline(steps).run(SetupContext(game_id="GENSHIN_IMPACT"))
    assert result.ok is False
    assert result.failed_step == "boom"
    assert "broken step" in (result.error or "")
    assert log == ["first", "boom"]


@pytest.mark.unit
def test_nte_and_wuwa_replacers_no_longer_double_invoke_next_step():
    src_path = (
        REPO_ROOT
        / "setup_wizard"
        / "materials"
        / "replace_default_materials_setup"
        / "game_default_material_replacers.py"
    )
    tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
    for cls_name in ("NevernessToEvernessDefaultMaterialReplacer", "WutheringWavesDefaultMaterialReplacer"):
        cls_node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
        hits = [
            n
            for n in ast.walk(cls_node)
            if isinstance(n, ast.Name) and n.id == "NextStepInvoker"
        ]
        assert not hits, f"{cls_name} must not call NextStepInvoker directly (caller already invokes it)"


@pytest.mark.unit
def test_character_profile_autodiscovery_lists_all_builtin_modules():
    profiles_dir = REPO_ROOT / "setup_wizard" / "character_custom_setups" / "profiles"
    init_src = (profiles_dir / "__init__.py").read_text(encoding="utf-8")
    assert "pkgutil.iter_modules" in init_src
    py_files = [p for p in profiles_dir.glob("*.py") if not p.name.startswith("_")]
    assert len(py_files) >= 12
