"""Unified 8-stage humanoid rigging pipeline with pluggable MetarigBuilder strategies."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol

from setup_wizard.api.types import RigConfig, RigProfileSpec


class MetarigBuilder(Protocol):
    strategy_id: str

    def build_metarig(self, ctx: Any, profile: RigProfileSpec) -> Any:
        ...


@dataclass
class ExpyKitMetarigBuilder:
    """Phase 4A compatibility strategy wrapping Expy-Kit bone conversion/extraction."""

    strategy_id: str = "expy_kit"
    converter: Optional[Callable[[Any, RigProfileSpec], Any]] = None

    def build_metarig(self, ctx: Any, profile: RigProfileSpec) -> Any:
        if callable(self.converter):
            return self.converter(ctx, profile)
        return None


@dataclass
class DirectRigifyMetarigBuilder:
    """Phase 4B Expy-Kit-free strategy building Rigify metarigs directly."""

    strategy_id: str = "direct_rigify"
    builder: Optional[Callable[[Any, RigProfileSpec], Any]] = None

    def build_metarig(self, ctx: Any, profile: RigProfileSpec) -> Any:
        if callable(self.builder):
            return self.builder(ctx, profile)
        from setup_wizard.rigging.direct_metarig import extract_direct_rigify_metarig

        return extract_direct_rigify_metarig(
            getattr(ctx, "armature", None),
            context=getattr(ctx, "blender_context", None),
        )


@dataclass
class RigPipelineResult:
    ok: bool
    stages_run: List[str] = field(default_factory=list)
    rig: Any = None
    config_counts: Dict[str, int] = field(default_factory=dict)


class HumanoidRigPipeline:
    """Shared 8-stage humanoid rigging orchestrator parameterized by RigProfileSpec + RigConfig."""

    def __init__(
        self,
        profile: RigProfileSpec,
        rig_config: RigConfig,
        *,
        metarig_builder: Optional[MetarigBuilder] = None,
        pre_sanitize: Optional[Callable[[Any], None]] = None,
        rigify_generate: Optional[Callable[[Any, Any], Any]] = None,
        post_rig_hooks: Optional[List[Callable[[Any, Any], None]]] = None,
        apply_widgets: Optional[Callable[[Any, RigConfig], None]] = None,
        face_rig: Optional[Callable[[Any, Any], None]] = None,
        lighting_panel: Optional[Callable[[Any, Any], None]] = None,
        apply_config: Optional[Callable[[Any, RigConfig], Dict[str, int]]] = None,
    ) -> None:
        self.profile = profile
        self.rig_config = rig_config
        self.metarig_builder = metarig_builder or (
            DirectRigifyMetarigBuilder()
            if profile.metarig_builder == "direct_rigify"
            else ExpyKitMetarigBuilder()
        )
        self.pre_sanitize = pre_sanitize
        self.rigify_generate = rigify_generate
        self.post_rig_hooks = list(post_rig_hooks or ())
        self.apply_widgets = apply_widgets
        self.face_rig = face_rig
        self.lighting_panel = lighting_panel
        self.apply_config = apply_config

    def run(self, ctx: Any) -> RigPipelineResult:
        from setup_wizard.rigging.modifiers import run_rig_modifiers

        stages: List[str] = []
        game_id = str(getattr(ctx, "game_id", "") or getattr(self.profile, "game_id", "") or "")
        in_armature = getattr(ctx, "armature", None)
        blender_ctx = getattr(ctx, "blender_context", ctx)

        if self.pre_sanitize:
            self.pre_sanitize(ctx)
        stages.append("pre_sanitize")

        if in_armature is not None:
            run_rig_modifiers("before_rig", game_id, in_armature, blender_ctx)

        metarig = self.metarig_builder.build_metarig(ctx, self.profile)
        stages.append(f"build_metarig:{self.metarig_builder.strategy_id}")

        if metarig is not None:
            run_rig_modifiers("metarig", game_id, metarig, blender_ctx)

        rig = self.rigify_generate(ctx, metarig) if self.rigify_generate else metarig
        stages.append("rigify_generate")

        for hook in self.post_rig_hooks:
            hook(ctx, rig)
        stages.append("post_rig_enhancements")

        if self.apply_widgets:
            self.apply_widgets(rig, self.rig_config)
        stages.append("apply_widget_pack")

        if self.face_rig:
            self.face_rig(ctx, rig)
        stages.append("face_rig")

        if self.lighting_panel and self.rig_config.set_up_lighting_panel:
            self.lighting_panel(ctx, rig)
        stages.append("lighting_panel")

        cfg_counts: Dict[str, int] = {}
        if self.apply_config:
            cfg_counts = self.apply_config(rig, self.rig_config) or {}
        stages.append("collections_and_rig_config")

        if rig is not None:
            run_rig_modifiers("after_rig", game_id, rig, blender_ctx)

        return RigPipelineResult(ok=True, stages_run=stages, rig=rig, config_counts=cfg_counts)
