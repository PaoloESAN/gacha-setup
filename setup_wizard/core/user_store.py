"""Persistent user configuration store living outside the addon directory.

Stores:
- ``rig_config.json``: Global default ``RigConfig`` and named presets.
- ``shader_defaults.json``: Protected user shader default overrides (``locked=True``)
  and per-game user-selected default shader IDs.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from setup_wizard.api.types import GeneralPreferences, RigConfig, ShaderDefaultOverride

_GENERAL_PREFS_CACHE: Dict[str, GeneralPreferences] = {}


def invalidate_general_prefs_cache() -> None:
    _GENERAL_PREFS_CACHE.clear()


def get_default_user_config_dir() -> Path:
    env_dir = os.environ.get("GACHA_SETUP_USER_CONFIG_DIR")
    if env_dir:
        return Path(env_dir)
    try:
        import bpy  # lazy import to keep module pure-Python

        cfg = bpy.utils.user_resource("CONFIG")
        if cfg:
            return Path(cfg) / "setup_wizard"
    except Exception:
        pass
    return Path.home() / ".setup_wizard"


class UserConfigStore:
    """Reads and writes user overrides safely outside the addon install folder."""

    def __init__(self, config_dir: Optional[Path] = None) -> None:
        self.config_dir = Path(config_dir) if config_dir is not None else get_default_user_config_dir()

    @property
    def rig_config_path(self) -> Path:
        return self.config_dir / "rig_config.json"

    @property
    def shader_defaults_path(self) -> Path:
        return self.config_dir / "shader_defaults.json"

    @property
    def general_prefs_path(self) -> Path:
        return self.config_dir / "general_prefs.json"

    def _read_json_safe(self, path: Path) -> Dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_json(self, path: Path, payload: Dict[str, Any]) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # -- RigConfig & presets --
    def load_rig_config(self) -> RigConfig:
        data = self._read_json_safe(self.rig_config_path)
        return RigConfig.from_dict(data.get("active"))

    def save_rig_config(self, cfg: RigConfig) -> None:
        data = self._read_json_safe(self.rig_config_path)
        data["active"] = cfg.to_dict()
        self._write_json(self.rig_config_path, data)

    def list_rig_presets(self) -> Dict[str, RigConfig]:
        data = self._read_json_safe(self.rig_config_path)
        raw_presets = data.get("presets", {})
        if not isinstance(raw_presets, dict):
            return {}
        return {name: RigConfig.from_dict(vals) for name, vals in raw_presets.items()}

    def save_rig_preset(self, name: str, cfg: RigConfig) -> None:
        data = self._read_json_safe(self.rig_config_path)
        presets = data.setdefault("presets", {})
        presets[str(name)] = cfg.to_dict()
        self._write_json(self.rig_config_path, data)

    # -- Shader defaults & preferred shader selection --
    def load_shader_defaults(self) -> List[ShaderDefaultOverride]:
        data = self._read_json_safe(self.shader_defaults_path)
        raw_list = data.get("overrides", [])
        if not isinstance(raw_list, list):
            return []
        result: List[ShaderDefaultOverride] = []
        for item in raw_list:
            if isinstance(item, dict) and "id" in item and "target_socket" in item:
                result.append(ShaderDefaultOverride.from_dict(item))
        return result

    def save_shader_defaults(self, overrides: List[ShaderDefaultOverride]) -> None:
        data = self._read_json_safe(self.shader_defaults_path)
        data["overrides"] = [ov.to_dict() for ov in overrides]
        self._write_json(self.shader_defaults_path, data)

    def get_universal_shader_override(self) -> Optional[str]:
        """Return the active universal multishader override ID (applies to all games), or None."""
        data = self._read_json_safe(self.shader_defaults_path)
        preferred = data.get("preferred_shaders", {})
        if not isinstance(preferred, dict):
            return None
        val = preferred.get("*")
        return str(val) if val else None

    def set_universal_shader_override(self, shader_id: str) -> None:
        """Set or clear (empty string) the universal multishader override for all games."""
        data = self._read_json_safe(self.shader_defaults_path)
        preferred = data.setdefault("preferred_shaders", {})
        sid = str(shader_id or "").strip()
        if sid:
            preferred["*"] = sid
        else:
            preferred.pop("*", None)
        self._write_json(self.shader_defaults_path, data)

    def get_preferred_shader(self, game_id: str, *, include_universal: bool = True) -> Optional[str]:
        data = self._read_json_safe(self.shader_defaults_path)
        preferred = data.get("preferred_shaders", {})
        if not isinstance(preferred, dict):
            return None
        if include_universal:
            universal = preferred.get("*")
            if universal:
                return str(universal)
        val = preferred.get(str(game_id).strip().upper())
        return str(val) if val else None

    def set_preferred_shader(self, game_id: str, shader_id: str) -> None:
        data = self._read_json_safe(self.shader_defaults_path)
        preferred = data.setdefault("preferred_shaders", {})
        key = "*" if str(game_id).strip() == "*" else str(game_id).strip().upper()
        sid = str(shader_id or "").strip()
        if sid:
            preferred[key] = sid
        else:
            preferred.pop(key, None)
        self._write_json(self.shader_defaults_path, data)

    # -- General UI preferences (cached in memory for fast Panel/Menu draw) --
    def load_general_prefs(self, *, use_cache: bool = True) -> GeneralPreferences:
        cache_key = str(self.config_dir)
        if use_cache and cache_key in _GENERAL_PREFS_CACHE:
            return _GENERAL_PREFS_CACHE[cache_key]
        data = self._read_json_safe(self.general_prefs_path)
        prefs = GeneralPreferences.from_dict(data)
        _GENERAL_PREFS_CACHE[cache_key] = prefs
        return prefs

    def save_general_prefs(self, prefs: GeneralPreferences) -> None:
        self._write_json(self.general_prefs_path, prefs.to_dict())
        _GENERAL_PREFS_CACHE[str(self.config_dir)] = prefs
