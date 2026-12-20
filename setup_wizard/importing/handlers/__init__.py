"""Built-in model format handlers for UnifiedModelImporter."""

from __future__ import annotations

from setup_wizard.importing.format_registry import FormatHandlerRegistry, get_format_registry
from setup_wizard.importing.handlers.fbx_handler import build_fbx_handler
from setup_wizard.importing.handlers.modular_fbx_handler import build_modular_fbx_handler
from setup_wizard.importing.handlers.pmx_handler import build_pmx_handler
from setup_wizard.importing.handlers.ueformat_handler import build_ueformat_handler


def register_builtin_format_handlers(registry: FormatHandlerRegistry | None = None) -> FormatHandlerRegistry:
    target = registry or get_format_registry()
    for handler in (
        build_ueformat_handler(),
        build_fbx_handler(),
        build_pmx_handler(),
        build_modular_fbx_handler(),
    ):
        target.register(handler, extension_id="builtin")
    return target
