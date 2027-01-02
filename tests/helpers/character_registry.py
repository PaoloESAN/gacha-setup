"""Unified character fixture registry covering all 11 GameTypes + special pipelines."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional


GAME_FOLDERS: Dict[str, str] = {
    "genshin": "genshin",
    "hsr": "hsr",
    "zzz": "zzz",
    "wuwa": "wuwa",
    "nte": "nte",
    "ake": "ake",
    "pgr": "pgr",
    "hi3": "hi3",
    "hna": "hna",
    "milastra": "milastra",
    "sp": "sp",
    "bangboo": "bangboo",
    "npc-genshin": "npc-genshin",
    "mmd": "mmd",
}

GAME_ENUM_NAMES: Dict[str, str] = {
    "genshin": "GENSHIN_IMPACT",
    "hsr": "HONKAI_STAR_RAIL",
    "zzz": "ZENLESS_ZONE_ZERO",
    "wuwa": "WUTHERING_WAVES",
    "nte": "NEVERNESS_TO_EVERNESS",
    "ake": "ARKNIGHTS_ENDFIELD",
    "pgr": "PUNISHING_GRAY_RAVEN",
    "hi3": "HONKAI_IMPACT_3RD",
    "hna": "HONKAI_NEXUS_ANIMA",
    "milastra": "MILASTRA_WONDERLAND",
    "sp": "SILVER_PALACE",
}


class CharacterRegistry:
    """Read-only resolver for local character fixtures under chars/."""

    def __init__(self, chars_root: Path) -> None:
        self.chars_root = chars_root

    def available_games(self) -> List[str]:
        if not self.chars_root.is_dir():
            return []
        return [
            game
            for game, folder in GAME_FOLDERS.items()
            if (self.chars_root / folder).is_dir()
        ]

    def list_characters(self, game: str) -> List[Path]:
        folder = GAME_FOLDERS.get(game.lower(), game.lower())
        game_dir = self.chars_root / folder
        if not game_dir.is_dir():
            return []
        return sorted(p for p in game_dir.iterdir() if p.is_dir())

    def resolve(self, game: str, name: Optional[str] = None) -> Optional[Path]:
        chars = self.list_characters(game)
        if not chars:
            return None
        if not name:
            return chars[0]
        low = name.lower()
        for c in chars:
            if c.name.lower() == low:
                return c
        for c in chars:
            if low in c.name.lower():
                return c
        return None
