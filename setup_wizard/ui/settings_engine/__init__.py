"""Declarative Character Settings engine (schemas, legacy key compat, extension panel)."""

from setup_wizard.ui.settings_engine.bindings import (
    draw_registered_extension_sections,
    read_armature_prop_compat,
)
from setup_wizard.ui.settings_engine.schema import (
    ControlSpec,
    GmpSocketRef,
    LEGACY_ARMATURE_KEYS,
    MaterialGroupSocketRef,
    ModifierSocketRef,
    ObjectPropRef,
    OperatorActionRef,
    PaletteSocketRef,
)

__all__ = [
    "ControlSpec",
    "GmpSocketRef",
    "LEGACY_ARMATURE_KEYS",
    "MaterialGroupSocketRef",
    "ModifierSocketRef",
    "ObjectPropRef",
    "OperatorActionRef",
    "PaletteSocketRef",
    "draw_registered_extension_sections",
    "read_armature_prop_compat",
]
