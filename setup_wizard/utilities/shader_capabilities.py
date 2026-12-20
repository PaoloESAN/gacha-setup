"""Registry-driven shader capability queries for utilities (Lights+, light direction, etc.)."""

from __future__ import annotations

from typing import Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub


def _resolve_shader_def(game_id: str, shader_id: str = "", hub: Optional[RegistryHub] = None):
    target = hub or get_registry_hub()
    if shader_id:
        sdef = target.shaders.get(shader_id)
        if sdef is not None:
            return sdef
    gdef = target.games.get(str(game_id or "").strip().upper())
    if gdef is not None and gdef.default_shader_id:
        return target.shaders.get(gdef.default_shader_id)
    return None


def shader_supports_lights_plus(game_id: str, shader_id: str = "", *, hub: Optional[RegistryHub] = None) -> bool:
    sdef = _resolve_shader_def(game_id, shader_id, hub=hub)
    return bool(sdef.supports_lights_plus) if sdef is not None else True


def shader_light_dir_attribute(game_id: str, shader_id: str = "", *, hub: Optional[RegistryHub] = None) -> str:
    sdef = _resolve_shader_def(game_id, shader_id, hub=hub)
    return sdef.light_dir_attribute if sdef is not None else "lightDir"
