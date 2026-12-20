"""Content-addressed .blend snapshot cache for integration tests.

Runs character setup once per (blender_version, game, char, shader_variant, rig_config_hash)
so rig, facerig, texture, and character-settings assertions reuse the same .blend.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class SnapshotKey:
    blender_version: str
    game: str
    character: str
    shader_variant: str = "default"
    rig_config_hash: str = "default"

    def digest(self) -> str:
        raw = json.dumps(self.__dict__, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class SnapshotCache:
    """Manages cached post-setup .blend snapshots inside a pytest-controlled directory."""

    def __init__(self, cache_root: Path, blender_version: str, repo_root: Path) -> None:
        self.cache_root = cache_root
        self.blender_version = blender_version
        self.repo_root = repo_root

    def path_for(
        self,
        game: str,
        character: str,
        shader_variant: str = "default",
        rig_config_hash: str = "default",
    ) -> Path:
        key = SnapshotKey(
            blender_version=self.blender_version,
            game=game,
            character=character,
            shader_variant=shader_variant,
            rig_config_hash=rig_config_hash,
        )
        return self.cache_root / f"{game}_{character}_{key.digest()}.blend"

    def get(
        self,
        game: str,
        character: str,
        shader_variant: str = "default",
        rig_config_hash: str = "default",
    ) -> Optional[Path]:
        p = self.path_for(game, character, shader_variant, rig_config_hash)
        return p if p.is_file() else None
