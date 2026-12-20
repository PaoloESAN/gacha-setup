"""Core pure-Python orchestration primitives (context, pipeline, user config, built-ins)."""

from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.context import SetupContext
from setup_wizard.core.pipeline import (
    PipelineResult,
    PipelineStep,
    SetupPipeline,
    StepResult,
)
from setup_wizard.core.user_store import UserConfigStore, get_default_user_config_dir

__all__ = [
    "PipelineResult",
    "PipelineStep",
    "SetupContext",
    "SetupPipeline",
    "StepResult",
    "UserConfigStore",
    "get_default_user_config_dir",
    "register_builtin_definitions",
]
