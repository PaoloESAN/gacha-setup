"""Read-only, per-character bindings and extension section renderer for Character Settings."""

from __future__ import annotations

from typing import Any, Optional, Sequence

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.ui.settings_engine.schema import LEGACY_ARMATURE_KEYS


def read_armature_prop_compat(
    arm: Any,
    canonical_key: str,
    legacy_keys: Optional[Sequence[str]] = None,
    default: Any = None,
) -> Any:
    """Read ``canonical_key`` from ``arm`` (or legacy saved-.blend keys) without mutating ID data."""
    if arm is None:
        return default
    if hasattr(arm, "get") and canonical_key in arm:
        return arm.get(canonical_key)
    candidates = tuple(legacy_keys) if legacy_keys is not None else LEGACY_ARMATURE_KEYS.get(canonical_key, ())
    for key in candidates:
        if hasattr(arm, "get") and key in arm:
            return arm.get(key)
    data = getattr(arm, "data", None)
    if data is not None and hasattr(data, "get"):
        if canonical_key in data:
            return data.get(canonical_key)
        for key in candidates:
            if key in data:
                return data.get(key)
    return default


def draw_registered_extension_sections(
    layout: Any,
    context: Any,
    arm: Any,
    game_id: str,
    *,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Draw any extension-registered SettingsSectionSpecs (and character profile UI) for ``game_id``."""
    target_hub = hub or get_registry_hub()
    sections = target_hub.settings_sections_for_game(game_id)
    drawn = 0
    for sec in sections:
        box = layout.box()
        box.label(text=sec.title, icon=sec.icon or "PREFERENCES")
        if callable(sec.draw_callback):
            try:
                sec.draw_callback(box, context, arm)
            except Exception as exc:
                box.label(text=f"Error: {exc}", icon="ERROR")
        drawn += 1

    try:
        from setup_wizard.character_custom_setups.registry import draw_character_profile_ui
        draw_character_profile_ui(layout, context, game_type=game_id)
    except Exception:
        pass
    return drawn
