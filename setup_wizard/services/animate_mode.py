"""Unified Animate Mode dispatcher covering both standard games and Wuthering Waves."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def is_wuwa_armature(arm: Any) -> bool:
    if arm is None:
        return False
    try:
        from setup_wizard.ui.character_settings_utils import detect_armature_game
        return detect_armature_game(arm) == "WUTHERING_WAVES"
    except Exception:
        name_low = getattr(arm, "name", "").lower()
        return "wuwa" in name_low or "wuthering" in name_low


def toggle_animate_mode(context: Any, arm: Any = None, enable: Optional[bool] = None) -> bool:
    """Toggle Animate Mode for any game (including WuWa) through one unified API."""
    if arm is None and context is not None:
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            arm = resolve_settings_armature(context)
        except Exception:
            arm = None

    if is_wuwa_armature(arm):
        from setup_wizard.operators.wuwa_operations import set_animate_mode as set_wuwa_animate_mode
        current = bool(arm.get("_ww_animate_mode", False)) if arm else False
        target = (not current) if enable is None else bool(enable)
        set_wuwa_animate_mode(context, target)
        return target

    from setup_wizard.operators.genshin_animate_mode import (
        ANIMATE_MODE_SCENE_KEY,
        set_genshin_animate_mode,
    )
    current = bool(arm.get(ANIMATE_MODE_SCENE_KEY, False)) if arm and hasattr(arm, "get") else False
    target = (not current) if enable is None else bool(enable)
    set_genshin_animate_mode(context, target, arm=arm)
    return target


def pause_animate_mode(context: Any = None) -> Dict[str, Any]:
    """Pause BOTH standard and WuWa Animate Mode states before running material utilities."""
    token: Dict[str, Any] = {"standard": None, "wuwa_arms": []}
    try:
        from setup_wizard.operators.genshin_animate_mode import pause_genshin_animate_mode
        token["standard"] = pause_genshin_animate_mode(context)
    except Exception:
        pass

    try:
        import bpy
        paused_wuwa: List[Any] = []
        for obj in bpy.data.objects:
            if getattr(obj, "type", None) == "ARMATURE" and obj.get("_ww_animate_mode", False):
                paused_wuwa.append(obj)
        token["wuwa_arms"] = paused_wuwa
    except Exception:
        pass
    return token


def resume_animate_mode(token: Optional[Dict[str, Any]], context: Any = None) -> None:
    """Restore Animate Mode state saved by ``pause_animate_mode``."""
    if not token:
        return
    std = token.get("standard")
    if std is not None:
        try:
            from setup_wizard.operators.genshin_animate_mode import resume_genshin_animate_mode
            resume_genshin_animate_mode(std)
        except Exception:
            pass
