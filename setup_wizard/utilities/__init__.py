"""Canonical ``setup_wizard.utilities`` package (with compatibility forwarding to legacy ``utilites``)."""

from __future__ import annotations

import importlib
from typing import Any

from setup_wizard.utilities.shader_capabilities import (
    shader_light_dir_attribute,
    shader_supports_lights_plus,
)


def __getattr__(name: str) -> Any:
    return importlib.import_module(f"setup_wizard.utilites.{name}")


__all__ = [
    "shader_light_dir_attribute",
    "shader_supports_lights_plus",
]
