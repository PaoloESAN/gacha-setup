"""Pure-Python pluggable model format registry for UnifiedModelImporter.

External extensions can register additional format handlers (e.g. ``.glb``,
``.vrm``, custom archives) without modifying core importer code.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from setup_wizard.api.registries import BuiltInOverwriteError

_WEAPON_KEYWORDS = ("weapon", "equip", "sword", "bow", "claymore", "catalyst", "pole")


@dataclass
class ImportRequest:
    game_id: str
    char_dir: str = ""
    selected_file: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ImportResult:
    format_id: str
    char_dir: str
    model_path: str = ""
    armature: Any = None
    meshes: List[Any] = field(default_factory=list)
    new_objects: List[Any] = field(default_factory=list)
    is_archive: bool = False
    temp_extract_dir: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FormatHandler:
    format_id: str
    extensions: Tuple[str, ...]
    priority: int = 100
    detect: Optional[Callable[[Path, Optional[Path], Sequence[str]], Optional[Path]]] = None
    importer: Optional[Callable[[Any, Path, ImportRequest], ImportResult]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        norm = tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in self.extensions)
        object.__setattr__(self, "extensions", norm)


def scan_model_files(char_dir: Path, extensions: Tuple[str, ...]) -> List[Path]:
    """Scan ``char_dir`` for files matching ``extensions``, ignoring AppleDouble/MACOSX.

    Results are sorted largest-first, penalizing weapon/equipment filenames by 50%
    to match ``archive_extractor.find_character_root_and_model``.
    """
    if not char_dir or not char_dir.is_dir():
        return []
    norm_exts = tuple(e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions)
    candidates: List[Tuple[float, Path]] = []

    for root, dirs, files in os.walk(str(char_dir)):
        dirs[:] = [d for d in dirs if d != "__MACOSX" and not d.startswith(".")]
        if "__MACOSX" in root:
            continue
        for fname in files:
            if fname.startswith("._") or fname.startswith("."):
                continue
            low = fname.lower()
            if any(low.endswith(ext) for ext in norm_exts):
                full = Path(root) / fname
                try:
                    size = float(full.stat().st_size)
                except OSError:
                    size = 0.0
                if any(w in low for w in _WEAPON_KEYWORDS):
                    size *= 0.5
                candidates.append((size, full))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in candidates]


@dataclass
class _HandlerEntry:
    handler: FormatHandler
    extension_id: str


class FormatHandlerRegistry:
    """Thread-safe registry of model format handlers with built-in protection."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._entries: Dict[str, _HandlerEntry] = {}

    def register(
        self,
        handler: FormatHandler,
        *,
        extension_id: str = "builtin",
    ) -> FormatHandler:
        with self._lock:
            existing = self._entries.get(handler.format_id)
            if existing is not None and existing.handler.builtin:
                if not (handler.builtin and extension_id == existing.extension_id):
                    raise BuiltInOverwriteError(
                        f"Cannot overwrite built-in format handler '{handler.format_id}' "
                        f"(attempted by extension '{extension_id}')."
                    )
            self._entries[handler.format_id] = _HandlerEntry(handler=handler, extension_id=extension_id)
            return handler

    def unregister_by_extension(self, extension_id: str) -> int:
        removed = 0
        with self._lock:
            to_remove = [
                fid
                for fid, entry in self._entries.items()
                if entry.extension_id == extension_id and not entry.handler.builtin
            ]
            for fid in to_remove:
                del self._entries[fid]
                removed += 1
        return removed

    def get(self, format_id: str) -> Optional[FormatHandler]:
        with self._lock:
            entry = self._entries.get(format_id)
            return entry.handler if entry is not None else None

    def list_all(self) -> List[FormatHandler]:
        with self._lock:
            return sorted(
                (entry.handler for entry in self._entries.values()),
                key=lambda h: (h.priority, h.format_id),
            )

    def _ordered_candidates(self, preferred_formats: Sequence[str]) -> List[FormatHandler]:
        all_handlers = self.list_all()
        if not preferred_formats:
            return all_handlers
        ordered: List[FormatHandler] = []
        seen = set()
        for fid in preferred_formats:
            h = self.get(fid)
            if h is not None and h.format_id not in seen:
                ordered.append(h)
                seen.add(h.format_id)
        for h in all_handlers:
            if h.format_id not in seen:
                ordered.append(h)
                seen.add(h.format_id)
        return ordered

    def resolve(
        self,
        char_dir: Path,
        selected_file: Optional[Path] = None,
        preferred_formats: Sequence[str] = (),
    ) -> Optional[Tuple[FormatHandler, Path]]:
        candidates = self._ordered_candidates(preferred_formats)

        # 1. Explicit file selection wins
        if selected_file is not None and selected_file.is_file():
            sel_low = selected_file.name.lower()
            for handler in candidates:
                if any(sel_low.endswith(ext) for ext in handler.extensions):
                    return (handler, selected_file)

        # 2. Check preferred formats in order first, then remaining by priority
        for handler in candidates:
            if handler.detect is not None:
                detected = handler.detect(char_dir, selected_file, preferred_formats)
                if detected is not None:
                    return (handler, Path(detected))
            else:
                matches = scan_model_files(char_dir, handler.extensions)
                if matches:
                    return (handler, matches[0])
        return None


_GLOBAL_FORMAT_REGISTRY = FormatHandlerRegistry()


def get_format_registry() -> FormatHandlerRegistry:
    return _GLOBAL_FORMAT_REGISTRY


def reset_format_registry() -> FormatHandlerRegistry:
    global _GLOBAL_FORMAT_REGISTRY
    _GLOBAL_FORMAT_REGISTRY = FormatHandlerRegistry()
    return _GLOBAL_FORMAT_REGISTRY
