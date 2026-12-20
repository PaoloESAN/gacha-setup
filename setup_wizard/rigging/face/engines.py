"""Face-rig sharing matrix mapping each built-in game to its engine(s)."""

from __future__ import annotations

from typing import Dict, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub

# Exact confirmed per-game face-rig sharing matrix:
# - Isaac 3D (isaacfacerig.blend): HSR, AKE, HNA
# - Shape Keys Panel 3D (shape_keys_panel.py): HSR, NTE, AKE, SP
# - On-Model / WuWa (wuwa_face_on_model.py / face_panel_wuwa.blend): WuWa, HI3, PGR
# - Game-exclusive: ZZZ (ZZZ_Facerig.blend), GI / Milastra (Face Plate 2D)
FACE_RIG_ENGINE_MAP: Dict[str, str] = {
    "GENSHIN_IMPACT": "genshin_face_plate",
    "MILASTRA_WONDERLAND": "genshin_face_plate",
    "HONKAI_STAR_RAIL": "isaac_3d+shape_keys_panel",
    "ARKNIGHTS_ENDFIELD": "isaac_3d+shape_keys_panel",
    "HONKAI_NEXUS_ANIMA": "isaac_3d",
    "NEVERNESS_TO_EVERNESS": "shape_keys_panel",
    "SILVER_PALACE": "shape_keys_panel",
    "WUTHERING_WAVES": "wuwa_on_model",
    "HONKAI_IMPACT_3RD": "wuwa_on_model",
    "PUNISHING_GRAY_RAVEN": "wuwa_on_model",
    "ZENLESS_ZONE_ZERO": "zzz_facerig",
}


def resolve_face_rig_engine(game_id: str, hub: Optional[RegistryHub] = None) -> str:
    """Resolve the face-rig engine identifier for ``game_id`` (built-in or extension)."""
    norm = str(game_id or "").strip().upper()
    target = hub or get_registry_hub()
    game_def = target.games.get(norm)
    if game_def is not None and game_def.face_rig_profile_id:
        return game_def.face_rig_profile_id
    return FACE_RIG_ENGINE_MAP.get(norm, "custom")
