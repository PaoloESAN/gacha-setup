"""Additive Pre / Metarig / Post rig modifier runner for extensions.

Pure-Python at import time (no top-level ``bpy`` import) so unit tests and
external extension tooling can inspect and execute modifiers without Blender.
"""

from __future__ import annotations

from typing import Any, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub

_STAGE_TO_ATTR = {
    "before_rig": "on_before_rig",
    "metarig": "on_metarig",
    "after_rig": "on_after_rig",
}


def run_rig_modifiers(
    stage: str,
    game_id: str,
    armature: Any,
    context: Any = None,
    *,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Invoke all registered ``RigModifierSpec`` callbacks for ``stage`` and ``game_id``.

    ``stage`` must be one of ``"before_rig"``, ``"metarig"``, or ``"after_rig"``.
    Exceptions inside individual extension callbacks are logged and isolated so
    one failing modifier never blocks subsequent modifiers or core rigging.
    """
    attr = _STAGE_TO_ATTR.get(str(stage or "").strip().lower())
    if not attr:
        raise ValueError(f"Unknown rig modifier stage: {stage!r} (expected one of {tuple(_STAGE_TO_ATTR)})")
    if armature is None:
        return 0

    target_hub = hub or get_registry_hub()
    ran = 0
    for spec in target_hub.rig_modifiers_for_game(game_id or ""):
        cb = getattr(spec, attr, None)
        if not callable(cb):
            continue
        try:
            cb(armature, context)
            ran += 1
        except Exception as exc:
            spec_id = getattr(spec, "id", repr(spec))
            print(f"[RIG MODIFIER] '{spec_id}' ({attr}) failed: {exc}")
    return ran


def fire_metarig_modifiers(
    metarig: Any,
    context: Any = None,
    game_id: str = "",
    *,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Fire ``on_metarig`` modifiers right before ``rigify_generate()``.

    Resolves ``game_id`` from the explicit argument, ``scene["_gacha_rigging_game_id"]``,
    or ``scene.game_type_dropdown``.
    """
    if metarig is None:
        return 0
    resolved_game = str(game_id or "").strip()
    if not resolved_game and context is not None:
        scene = getattr(context, "scene", None)
        if scene is not None:
            if hasattr(scene, "get"):
                resolved_game = str(scene.get("_gacha_rigging_game_id", "") or "").strip()
            if not resolved_game:
                resolved_game = str(getattr(scene, "game_type_dropdown", "") or "").strip()
    return run_rig_modifiers("metarig", resolved_game, metarig, context, hub=hub)
