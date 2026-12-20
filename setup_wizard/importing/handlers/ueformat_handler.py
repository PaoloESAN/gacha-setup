"""UEFormat (.uemodel / .ueformat) handler unifying WuWa, NTE, and Silver Palace imports."""

from __future__ import annotations

from pathlib import Path

from setup_wizard.importing.format_registry import FormatHandler, ImportRequest, ImportResult


def _import_ueformat(ctx, model_path: Path, request: ImportRequest) -> ImportResult:
    import bpy
    from setup_wizard.domain.game_types import GameType
    from setup_wizard.genshin_import_character_model import (
        _attach_nte_static_weapons,
        _import_nte_uemodel,
        _import_wuwa_uemodel,
        _import_wuwa_uemodels_with_profiles,
        _merge_nte_secondary_armatures,
        _package_nte_import_into_collection,
        find_all_uemodel_files,
    )

    bctx = ctx.blender_context if ctx.blender_context is not None else bpy.context
    folder = str(model_path.parent)
    before = set(bpy.data.objects)
    game_id = str(ctx.game_id).upper()

    if game_id == GameType.WUTHERING_WAVES.name:
        _import_wuwa_uemodels_with_profiles(bctx, folder, str(model_path))
    elif game_id == GameType.NEVERNESS_TO_EVERNESS.name:
        files = find_all_uemodel_files(folder, include_siblings=True) or [str(model_path)]
        for fp in files:
            _import_nte_uemodel(bctx, fp)
        new_objs = [o for o in bpy.data.objects if o not in before]
        _merge_nte_secondary_armatures(bctx, new_objs)
        _attach_nte_static_weapons(new_objs)
        _package_nte_import_into_collection(bctx, str(model_path), folder, before)
    elif game_id == GameType.SILVER_PALACE.name:
        files = find_all_uemodel_files(folder, include_siblings=True) or [str(model_path)]
        for fp in files:
            _import_wuwa_uemodel(bctx, fp)
        new_objs = [o for o in bpy.data.objects if o not in before]
        _merge_nte_secondary_armatures(bctx, new_objs)
        _package_nte_import_into_collection(bctx, str(model_path), folder, before)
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
