"""UEFormat (.uemodel / .ueformat) handler unifying WuWa, NTE, and Silver Palace imports."""

from __future__ import annotations

from pathlib import Path

from setup_wizard.importing.format_registry import FormatHandler, ImportRequest, ImportResult


def _import_ueformat(ctx, model_path: Path, request: ImportRequest) -> ImportResult:
    import bpy
    from setup_wizard.domain.game_types import GameType
    from setup_wizard.operators.genshin_import_character_model import (
        _import_wuwa_uemodel,
        import_nte_character_model,
        import_sp_character_model,
        import_wuwa_character_model,
    )

    bctx = ctx.blender_context if ctx.blender_context is not None else bpy.context
    folder = str(model_path.parent)
    before = set(bpy.data.objects)
    game_id = str(ctx.game_id).upper()

    if game_id == GameType.WUTHERING_WAVES.name:
        res = import_wuwa_character_model(bctx, str(model_path), is_file=True)
        folder = res.get("folder", folder)
    elif game_id == GameType.NEVERNESS_TO_EVERNESS.name:
        res = import_nte_character_model(bctx, folder)
        folder = res.get("folder", folder)
    elif game_id == GameType.SILVER_PALACE.name:
        res = import_sp_character_model(bctx, str(model_path))
        folder = res.get("folder", folder)
    else:
        _import_wuwa_uemodel(bctx, str(model_path))

    new_objs = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in new_objs if o.type == "ARMATURE"), None)
    meshes = [o for o in new_objs if o.type == "MESH"]
    return ImportResult(
        format_id="uemodel",
        char_dir=folder,
        model_path=str(model_path),
        armature=arm,
        meshes=meshes,
        new_objects=new_objs,
    )


def build_ueformat_handler() -> FormatHandler:
    return FormatHandler(
        format_id="uemodel",
        extensions=(".uemodel", ".ueformat"),
        priority=40,
        importer=_import_ueformat,
        builtin=True,
    )
