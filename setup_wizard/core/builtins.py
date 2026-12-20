"""Registration of the default WidgetPack and all 11 built-in game plugins."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import WidgetPackSpec
from setup_wizard.games import register_all_builtin_games

SETUP_WIZARD_ROOT = Path(__file__).resolve().parents[1]
ROOT_SHAPE_BLEND = SETUP_WIZARD_ROOT / "character_rig_setup" / "RootShape.blend"


def register_builtin_definitions(hub: Optional[RegistryHub] = None) -> RegistryHub:
    """Idempotently register the default Genshin WidgetPack and all 11 built-in game plugins."""
    target = hub or get_registry_hub()

    # Unified default bone shapes: Genshin Impact RootShape.blend for all humanoid rigs.
    sw_api.register_widget_pack(
        WidgetPackSpec(
            id="default_genshin",
            display_name="Genshin Default (RootShape)",
            source_type="blend",
            blend_path=str(ROOT_SHAPE_BLEND),
            builtin=True,
        ),
        extension_id="builtin",
        hub=target,
    )

    register_all_builtin_games(hub=target)
    return target
