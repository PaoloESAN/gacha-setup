"""Developer self-test / validation helpers for Gacha Setup extensions (pure-Python importable)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub


def _check_blender_operator_exists(bl_idname: str) -> Optional[bool]:
    """Return True/False if Blender is available, or None outside Blender."""
    try:
        import bpy
    except Exception:
        return None
    if "." not in bl_idname:
        return False
    ns_name, op_name = bl_idname.split(".", 1)
    ns = getattr(bpy.ops, ns_name, None)
    if ns is None:
        return False
    op = getattr(ns, op_name, None)
    if op is None:
        return False
    try:
        op.get_rna_type()
        return True
    except Exception:
        return False


def validate_extension(
    extension_id: str,
    *,
    hub: Optional[RegistryHub] = None,
    check_blender_ops: bool = True,
) -> Dict[str, Any]:
    """Validate everything registered by ``extension_id`` and return a structured report.

    Intended for extension authors to call from Blender's Python Console or ``pytest``:
    ::

        from setup_wizard import api as sw_api
        report = sw_api.validate_extension("my_gacha_extension")
        assert report["ok"], report["errors"]
    """
    target = hub or get_registry_hub()
    ext_id = str(extension_id or "").strip()
    errors: List[str] = []
    warnings: List[str] = []

    if not ext_id:
        return {
            "ok": False,
            "extension_id": ext_id,
            "counts": {},
            "errors": ["extension_id must be a non-empty string."],
            "warnings": [],
        }

    def _owned(registry) -> List[Any]:
        return [
            entry.item
            for entry in registry._entries.values()
            if entry.extension_id == ext_id
        ]

    all_regs = target._all_registries()
    owned_by_reg: Dict[str, List[Any]] = {
        reg_name: _owned(reg) for reg_name, reg in all_regs.items()
    }
    counts: Dict[str, int] = {reg_name: len(items) for reg_name, items in owned_by_reg.items()}

    games = owned_by_reg.get("games", [])
    shaders = owned_by_reg.get("shaders", [])
    ui_slots = owned_by_reg.get("ui_slots", [])
    settings_sections = owned_by_reg.get("settings_sections", [])
    utilities = owned_by_reg.get("utilities", [])
    widget_packs = owned_by_reg.get("widget_packs", [])
    rig_modifiers = owned_by_reg.get("rig_modifiers", [])

    if sum(counts.values()) == 0:
        errors.append(
            f"Extension '{ext_id}' has not registered any entries in any Gacha Setup registry."
        )

    # 1. Games
    for gdef in games:
        if not gdef.display_name:
            errors.append(f"Game '{gdef.id}' has an empty display_name.")
        if not gdef.short_name:
            warnings.append(f"Game '{gdef.id}' has no short_name (recommended for saved .blend folder organization).")
        if not gdef.wizard_operator:
            warnings.append(f"Game '{gdef.id}' has no wizard_operator (Setup Character button will not appear).")
        else:
            if "." not in gdef.wizard_operator:
                errors.append(f"Game '{gdef.id}' wizard_operator '{gdef.wizard_operator}' must be 'namespace.operator'.")
            elif check_blender_ops:
                exists = _check_blender_operator_exists(gdef.wizard_operator)
                if exists is False:
                    errors.append(f"Game '{gdef.id}' wizard_operator '{gdef.wizard_operator}' is not registered in bpy.ops.")

    # 2. Shaders
    shader_selector_games: Dict[str, List[str]] = {}
    for sdef in shaders:
        if not sdef.display_name:
            errors.append(
                f"Shader '{sdef.id}' has an empty display_name (dropdown labels in Global Settings would be blank)."
            )
        if sdef.blend_path and not Path(sdef.blend_path).is_file():
            errors.append(f"Shader '{sdef.id}' blend_path does not exist: {sdef.blend_path}")
        if not sdef.is_universal:
            target_gids = list(sdef.game_ids) if sdef.game_ids else ([sdef.game_id] if sdef.game_id else [])
            for gid in target_gids:
                if gid and target.games.get(gid) is None:
                    warnings.append(
                        f"Shader '{sdef.id}' targets unregistered game_id '{gid}'."
                    )
        if getattr(sdef, "user_selectable", True) and not sdef.builtin:
            matched_games = [
                g.id for g in target.games.values()
                if sdef.applies_to_game(g.id)
            ]
            shader_selector_games[sdef.id] = matched_games
            if target.games.values() and not matched_games:
                errors.append(
                    f"User-selectable shader '{sdef.id}' did not match any registered game "
                    f"(game_id='{sdef.game_id}', game_ids={sdef.game_ids})."
                )

    # 3. Widget packs
    for wpack in widget_packs:
        if wpack.blend_path and not Path(wpack.blend_path).is_file():
            errors.append(f"WidgetPack '{wpack.id}' blend_path does not exist: {wpack.blend_path}")

    # 4. UI slots
    for slot in ui_slots:
        if not callable(slot.draw_callback):
            errors.append(f"UISlot '{slot.id}' draw_callback is not callable.")

    # 5. Character Settings sections
    for sec in settings_sections:
        if sec.game_id and target.games.get(sec.game_id) is None:
            warnings.append(f"SettingsSection '{sec.id}' references unregistered game_id '{sec.game_id}'.")
        if not callable(sec.draw_callback) and not sec.controls:
            errors.append(f"SettingsSection '{sec.id}' must define either draw_callback or controls.")

    # 6. Utilities
    for util in utilities:
        op_id = getattr(util, "operator", "") or ""
        if op_id and check_blender_ops:
            exists = _check_blender_operator_exists(op_id)
            if exists is False:
                errors.append(f"Utility '{util.id}' operator '{op_id}' is not registered in bpy.ops.")

    return {
        "ok": len(errors) == 0,
        "extension_id": ext_id,
        "counts": counts,
        "shader_selector_games": shader_selector_games,
        "errors": errors,
        "warnings": warnings,
    }
