"""Pure-Python path helpers for per-game Setup and Saved .blend directories."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub

_INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WHITESPACE_RUN = re.compile(r"\s+")


def _slugify(value: str) -> str:
    cleaned = _INVALID_NAME_CHARS.sub("_", str(value or "").strip()).lower()
    cleaned = cleaned.replace(" ", "_").strip("._-")
    return cleaned or "game"


def sanitize_filename(name: str, fallback: str = "Character") -> str:
    """Return a filesystem-safe filename stem for a character ``.blend`` file."""
    cleaned = _INVALID_NAME_CHARS.sub("_", str(name or "").strip())
    cleaned = _WHITESPACE_RUN.sub(" ", cleaned).strip(" ._")
    return cleaned or fallback


def get_game_short_name(game_id: str, *, hub: Optional[RegistryHub] = None) -> str:
    """Return the game's configured ``short_name`` folder slug (e.g. ``genshin``, ``hsr``).

    Falls back to a sanitized lowercase slug of ``game_id`` if no ``short_name``
    was declared on the registered ``GameDefinition``.
    """
    norm = str(game_id or "").strip().upper()
    if not norm:
        return "other"
    target = hub or get_registry_hub()
    gdef = target.games.get(norm)
    if gdef is not None:
        raw_short = str(getattr(gdef, "short_name", "") or "").strip()
        if raw_short:
            return _slugify(raw_short)
    return _slugify(norm)


def resolve_setup_start_directory(
    game_id: str,
    configured_dir: str = "",
    *,
    hub: Optional[RegistryHub] = None,
) -> str:
    """Resolve the starting directory for Setup Character's File Browser.

    If ``configured_dir/<short_name>`` exists, return that game-specific subfolder;
    otherwise return ``configured_dir`` if it exists; otherwise ``""``.
    """
    raw = str(configured_dir or "").strip()
    if not raw:
        return ""
    base = Path(raw)
    if not base.is_dir():
        return ""
    short = get_game_short_name(game_id, hub=hub)
    sub = base / short
    if sub.is_dir():
        return str(sub)
    return str(base)


def build_saved_blend_destination(
    parent_dir: str,
    game_id: str,
    character_name: str,
    *,
    hub: Optional[RegistryHub] = None,
) -> Optional[Path]:
    """Build ``<parent_dir>/<short_name>/<Character>.blend``, or ``None`` if unset."""
    raw = str(parent_dir or "").strip()
    if not raw:
        return None
    short = get_game_short_name(game_id, hub=hub)
    stem = sanitize_filename(character_name)
    return Path(raw) / short / f"{stem}.blend"


def normalize_source_path(path: str) -> str:
    """Return a normalized absolute path suitable for cache comparison."""
    raw = str(path or "").strip()
    if not raw:
        return ""
    abs_path = os.path.abspath(raw)
    root, _ = os.path.splitdrive(abs_path)
    if abs_path not in (root + os.sep, os.sep):
        abs_path = abs_path.rstrip("\\/")
    return os.path.normcase(abs_path)


def build_setup_cache_signature(game_type: str, settings: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Build a deterministic signature of setup options relevant for caching."""
    norm_game = str(game_type or "").strip().upper()
    cfg = settings or {}
    if norm_game in ("GENSHIN_IMPACT", "MILASTRA_WONDERLAND"):
        shader_type = str(cfg.get("gi_shader_type", "") or "")
    elif norm_game == "ZENLESS_ZONE_ZERO":
        shader_type = str(cfg.get("zzz_shader_type", "") or "")
    elif norm_game == "SILVER_PALACE":
        shader_type = str(cfg.get("sp_shader_type", "") or "")
    else:
        ext_override = str(cfg.get("ext_shader_override", "") or "")
        shader_type = "" if ext_override in ("", "DEFAULT") else ext_override
    return {
        "game_type": norm_game,
        "disable_rigging": bool(cfg.get("disable_rigging", False)),
        "shader_type": shader_type,
    }


def find_cached_library_entry(
    entries: Sequence[Mapping[str, Any]],
    *,
    source_path: str,
    game_type: str,
    addon_version: str,
    setup_signature: Optional[Mapping[str, Any]] = None,
    blender_version: Optional[Tuple[int, ...]] = None,
    file_exists: Optional[Callable[[str], bool]] = None,
) -> Optional[Dict[str, Any]]:
    """Return the most recent library entry matching source path, game, version, and signature."""
    norm_source = normalize_source_path(source_path)
    target_version = str(addon_version or "").strip()
    target_game = str(game_type or "").strip().upper()
    if not norm_source or not target_version or not target_game:
        return None

    exists_fn = file_exists or os.path.isfile
    for entry in reversed(list(entries or ())):
        if str(entry.get("addon_version") or "").strip() != target_version:
            continue
        if normalize_source_path(str(entry.get("source_path") or "")) != norm_source:
            continue
        entry_game = str(entry.get("library_game") or entry.get("game") or "").strip().upper()
        if entry_game != target_game:
            continue
        if setup_signature is not None and entry.get("setup_signature") != dict(setup_signature):
            continue
        if blender_version is not None:
            entry_blender = tuple(entry.get("blender", (0, 0))[:2])
            if entry_blender > tuple(blender_version[:2]):
                continue
        fp = str(entry.get("filepath") or "")
        if not fp or not exists_fn(fp):
            continue
        return dict(entry)
    return None
