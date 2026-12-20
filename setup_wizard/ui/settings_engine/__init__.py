"""Declarative Character Settings engine (schemas, legacy key compat, extension panel)."""

from setup_wizard.ui.settings_engine.bindings import (
    action_has_keyframes,
    draw_animatable_socket,
    draw_animatable_sockets,
    draw_registered_extension_sections,
    find_unlinked_socket,
    prune_empty_shader_actions,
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
    "action_has_keyframes",
    "draw_animatable_socket",
    "draw_animatable_sockets",
    "draw_registered_extension_sections",
    "find_unlinked_socket",
    "prune_empty_shader_actions",
    "read_armature_prop_compat",
]
