"""Unified, fail-fast setup pipeline with standardized stage hooks."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from setup_wizard.api.types import GamePipelineHooks
from setup_wizard.core.context import SetupContext

STAGE_IMPORT_MODEL = "import_model"
STAGE_CLEAN_EMPTIES = "clean_empties"
STAGE_IMPORT_MATERIALS = "import_materials"
STAGE_REPLACE_MATERIALS = "replace_materials"
STAGE_IMPORT_TEXTURES = "import_textures"
STAGE_IMPORT_MATERIAL_DATA = "import_material_data"
STAGE_APPLY_DEFAULTS = "apply_defaults"
STAGE_SETUP_OUTLINES = "setup_outlines"
STAGE_SETUP_GEOMETRY_NODES = "setup_geometry_nodes"
STAGE_FIX_TRANSFORMATIONS = "fix_transformations"
STAGE_RIG_CHARACTER = "rig_character"
STAGE_SETUP_HEAD_DRIVER = "setup_head_driver"
STAGE_SETUP_COMPOSITOR = "setup_compositor"
STAGE_FINISH_SETUP = "finish_setup"

_GAME_HOOK_ATTRS = {
    "after_import": "on_after_import",
    "after_materials": "on_after_materials",
    "after_textures": "on_after_textures",
    "after_outlines": "on_after_outlines",
    "after_rig": "on_after_rig",
    "finish_setup": "on_finish_setup",
}

_PROFILE_HOOK_ATTRS = {
    "after_import": "on_after_import",
    "after_materials": "on_after_materials",
    "after_outlines": "on_after_outlines",
    "finish_setup": "on_finish_setup",
}


@dataclass(frozen=True)
class PipelineStep:
    name: str
    handler: Callable[[SetupContext], Optional[str]]
    hook_stage: Optional[str] = None


@dataclass
class StepResult:
    name: str
    status: str  # "OK" | "ERROR"
    duration_s: float
    error: Optional[str] = None


@dataclass
class PipelineResult:
    ok: bool
    steps: List[StepResult] = field(default_factory=list)
    context: Optional[SetupContext] = None
    failed_step: Optional[str] = None
    error: Optional[str] = None


class SetupPipeline:
    """Executes setup steps sequentially, firing game and profile hooks cleanly.

    Unlike the legacy ``config_ui.json`` recursive operator chain, this pipeline:
    - Never silently swallows step exceptions.
    - Guarantees ``after_*`` and ``finish_setup`` hooks fire consistently for every game.
    """

    def __init__(
        self,
        steps: Sequence[PipelineStep],
        *,
        game_hooks: Optional[GamePipelineHooks] = None,
    ) -> None:
        self.steps = list(steps)
        self.game_hooks = game_hooks or GamePipelineHooks()

    def _fire_hook(self, stage: str, ctx: SetupContext) -> None:
        game_attr = _GAME_HOOK_ATTRS.get(stage)
        if game_attr:
            cb = getattr(self.game_hooks, game_attr, None)
            if callable(cb):
                cb(ctx)

        profile = ctx.character_profile
        profile_attr = _PROFILE_HOOK_ATTRS.get(stage)
        if profile is not None and profile_attr:
            pcb = getattr(profile, profile_attr, None)
            if callable(pcb):
                pcb(ctx)

    def run(self, ctx: SetupContext) -> PipelineResult:
        results: List[StepResult] = []
        finish_hook_fired = False

        for step in self.steps:
            t0 = time.perf_counter()
            try:
                status = step.handler(ctx)
                if status is not None and status not in ("OK", "FINISHED"):
                    elapsed = time.perf_counter() - t0
                    err_msg = f"Step '{step.name}' returned non-ok status: {status!r}"
                    results.append(StepResult(step.name, "ERROR", elapsed, err_msg))
                    return PipelineResult(False, results, ctx, failed_step=step.name, error=err_msg)

                if step.hook_stage:
                    self._fire_hook(step.hook_stage, ctx)
                    if step.hook_stage == "finish_setup":
                        finish_hook_fired = True

                results.append(StepResult(step.name, "OK", time.perf_counter() - t0))
            except Exception as exc:
                elapsed = time.perf_counter() - t0
                err_msg = f"{type(exc).__name__}: {exc}"
                results.append(StepResult(step.name, "ERROR", elapsed, err_msg))
                return PipelineResult(False, results, ctx, failed_step=step.name, error=err_msg)

        # Guarantee finish_setup hook runs for every game once all steps succeed.
        if not finish_hook_fired:
            t0 = time.perf_counter()
            try:
                self._fire_hook("finish_setup", ctx)
                results.append(StepResult("finish_setup_hook", "OK", time.perf_counter() - t0))
            except Exception as exc:
                elapsed = time.perf_counter() - t0
                err_msg = f"{type(exc).__name__}: {exc}"
                results.append(StepResult("finish_setup_hook", "ERROR", elapsed, err_msg))
                return PipelineResult(False, results, ctx, failed_step="finish_setup_hook", error=err_msg)

        return PipelineResult(True, results, ctx)
