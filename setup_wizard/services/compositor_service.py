"""Registry-driven compositor mode resolver shared across built-in and extension games."""

from __future__ import annotations

from typing import Dict, Mapping, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub

COMPOSITING_MODE_OPERATORS: Mapping[str, str] = {
    "genshin": "hoyoverse.compositing_node_setup",
    "hsr": "hoyoverse.compositing_node_setup",
    "zzz": "zenless_zone_zero.setup_bloom",
    "wuwa": "wuthering_waves.setup_compositor_nodes",
    "nte": "neverness_to_everness.setup_compositor_nodes",
    "ake": "arknights_endfield.setup_compositor_nodes",
    "none": "",
}

_LEGACY_COMPOSITOR_MODES: Dict[str, str] = {
    "GENSHIN_IMPACT": "genshin",
    "HONKAI_STAR_RAIL": "hsr",
    "ZENLESS_ZONE_ZERO": "zzz",
    "HONKAI_IMPACT_3RD": "none",
    "HONKAI_NEXUS_ANIMA": "genshin",
    "MILASTRA_WONDERLAND": "genshin",
    "WUTHERING_WAVES": "wuwa",
    "PUNISHING_GRAY_RAVEN": "none",
    "NEVERNESS_TO_EVERNESS": "nte",
    "ARKNIGHTS_ENDFIELD": "ake",
    "SILVER_PALACE": "none",
}


def resolve_compositor_mode(game_id: str, hub: Optional[RegistryHub] = None) -> str:
    """Resolve compositor mode from ``GameDefinition.compositor_mode`` (supports extensions)."""
    norm = str(game_id or "").strip().upper()
    target = hub or get_registry_hub()
    gdef = target.games.get(norm)
    if gdef is not None and gdef.compositor_mode:
        return gdef.compositor_mode
    return _LEGACY_COMPOSITOR_MODES.get(norm, "none")


def resolve_compositor_operator(game_id: str, hub: Optional[RegistryHub] = None) -> str:
    mode = resolve_compositor_mode(game_id, hub=hub)
    return COMPOSITING_MODE_OPERATORS.get(mode, "")
