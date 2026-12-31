"""Event bus, readiness lifecycle, and capability discovery for Gacha Setup extensions.

Pure-Python importable (no ``bpy`` required at import time).
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

KNOWN_EVENTS: Tuple[str, ...] = (
    "api_ready",
    "character_setup_finished",
    "rig_generated",
    "materials_applied",
    "character_selected",
    "animation_imported",
)

API_CAPABILITIES: Set[str] = {
    "extensions.scoped",
    "extensions.remove",
    "extensions.per_extension_updates",
    "multishader",
    "shaders.universal",
    "shaders.on_apply_hook",
    "settings.universal_sections",
    "settings.shader_filter",
    "events",
    "events.api_ready",
    "events.character_setup_finished",
    "events.rig_generated",
    "events.materials_applied",
    "events.character_selected",
    "events.animation_imported",
    "rig.universal_controls",
    "rig.run_base_rig",
    "ui.manual_steps",
    "ui.custom_bone_collections",
    "lights_plus",
    "motion.vmd",
    "motion.vpd",
    "validation.all_registries",
}


class _EventEntry:
    __slots__ = ("callback", "extension_id")

    def __init__(self, callback: Callable[..., Any], extension_id: str) -> None:
        self.callback = callback
        self.extension_id = extension_id


_LOCK = threading.RLock()
_LISTENERS: Dict[str, List[_EventEntry]] = {}
_READY: bool = False
_WHEN_READY_QUEUE: List[Tuple[Callable[[], Any], str]] = []


def is_ready() -> bool:
    """Return True once ``setup_wizard.register()`` has finished initializing."""
    with _LOCK:
        return _READY


def supports(feature: str) -> bool:
    """Return True if this version of Gacha Setup supports ``feature``."""
    norm = str(feature or "").strip().lower()
    return norm in API_CAPABILITIES


def when_ready(callback: Callable[[], Any], *, extension_id: str = "external") -> bool:
    """Run ``callback()`` immediately if Gacha Setup is ready, else queue it for ``api_ready``.

    Returns True if executed immediately, False if queued.
    """
    if not callable(callback):
        raise TypeError("when_ready callback must be callable")
    run_now = False
    with _LOCK:
        if _READY:
            run_now = True
        else:
            _WHEN_READY_QUEUE.append((callback, str(extension_id or "external")))
    if run_now:
        callback()
        return True
    return False


def mark_ready() -> None:
    """Mark the Gacha Setup API ready, flush ``when_ready`` callbacks, and emit ``api_ready``."""
    with _LOCK:
        global _READY
        _READY = True
        queued = list(_WHEN_READY_QUEUE)
        _WHEN_READY_QUEUE.clear()
    for cb, ext_id in queued:
        try:
            cb()
        except Exception as exc:
            print(f"[GACHA API] when_ready callback for '{ext_id}' failed: {exc}")
    emit_event("api_ready")


def mark_not_ready() -> None:
    """Reset readiness flag (called during ``setup_wizard.unregister()`` or tests)."""
    with _LOCK:
        global _READY
        _READY = False


def on_event(
    event_name: str,
    callback: Callable[..., Any],
    *,
    extension_id: str = "external",
) -> Callable[..., Any]:
    """Subscribe ``callback`` to ``event_name`` (tagged with ``extension_id`` for auto-cleanup)."""
    name = str(event_name or "").strip().lower()
    if not name:
        raise ValueError("event_name must be a non-empty string")
    if not callable(callback):
        raise TypeError("Event callback must be callable")
    ext = str(extension_id or "external")
    with _LOCK:
        bucket = _LISTENERS.setdefault(name, [])
        if not any(e.callback is callback and e.extension_id == ext for e in bucket):
            bucket.append(_EventEntry(callback, ext))
    return callback


def off_event(
    event_name: str,
    callback: Callable[..., Any],
    *,
    extension_id: Optional[str] = None,
) -> int:
    """Unsubscribe ``callback`` from ``event_name``. Returns number of listeners removed."""
    name = str(event_name or "").strip().lower()
    with _LOCK:
        bucket = _LISTENERS.get(name)
        if not bucket:
            return 0
        before = len(bucket)
        bucket[:] = [
            e
            for e in bucket
            if not (e.callback is callback and (extension_id is None or e.extension_id == extension_id))
        ]
        if not bucket:
            _LISTENERS.pop(name, None)
        return before - len(bucket)


def unregister_extension_events(extension_id: str) -> int:
    """Remove all event listeners and queued ``when_ready`` callbacks owned by ``extension_id``."""
    ext = str(extension_id or "").strip()
    if not ext:
        return 0
    removed = 0
    with _LOCK:
        for name in list(_LISTENERS.keys()):
            bucket = _LISTENERS[name]
            before = len(bucket)
            bucket[:] = [e for e in bucket if e.extension_id != ext]
            removed += before - len(bucket)
            if not bucket:
                _LISTENERS.pop(name, None)
        before_q = len(_WHEN_READY_QUEUE)
        _WHEN_READY_QUEUE[:] = [(cb, eid) for cb, eid in _WHEN_READY_QUEUE if eid != ext]
        removed += before_q - len(_WHEN_READY_QUEUE)
    return removed


def emit_event(event_name: str, **payload: Any) -> int:
    """Dispatch ``event_name`` to all registered listeners. Returns number of invoked callbacks."""
    name = str(event_name or "").strip().lower()
    with _LOCK:
        entries = list(_LISTENERS.get(name, ()))
    invoked = 0
    for entry in entries:
        try:
            entry.callback(**payload)
        except TypeError:
            # Allow zero-arg or single-dict callbacks gracefully
            try:
                entry.callback(payload)
            except TypeError:
                try:
                    entry.callback()
                except Exception as exc:
                    print(f"[GACHA API] Event '{name}' listener ({entry.extension_id}) error: {exc}")
                    continue
            except Exception as exc:
                print(f"[GACHA API] Event '{name}' listener ({entry.extension_id}) error: {exc}")
                continue
        except Exception as exc:
            print(f"[GACHA API] Event '{name}' listener ({entry.extension_id}) error: {exc}")
            continue
        invoked += 1
    return invoked


def clear_events() -> None:
    """Reset all event listeners and readiness queue (intended for unit tests)."""
    with _LOCK:
        _LISTENERS.clear()
        _WHEN_READY_QUEUE.clear()
        global _READY
        _READY = False
