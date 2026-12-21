"""Canonical ``setup_wizard.utilities`` package (VMD, camera rig, lights, compositor, shader capabilities)."""

from __future__ import annotations

from setup_wizard.utilities.shader_capabilities import (
    shader_light_dir_attribute,
    shader_supports_lights_plus,
)

__all__ = [
    "shader_light_dir_attribute",
    "shader_supports_lights_plus",
]
