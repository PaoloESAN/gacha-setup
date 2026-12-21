"""FBX format handler delegating to BetterFBX (<4.5) or native wm.fbx_import (>=4.5)."""

from __future__ import annotations

from pathlib import Path

from setup_wizard.importing.format_registry import FormatHandler, ImportRequest, ImportResult


def _import_fbx(ctx, model_path: Path, request: ImportRequest) -> ImportResult:
    import bpy
    from setup_wizard.operators.genshin_import_character_model import _execute_fbx_import

    before = set(bpy.data.objects)
    _execute_fbx_import(str(model_path))
    new_objs = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in new_objs if o.type == "ARMATURE"), None)
    meshes = [o for o in new_objs if o.type == "MESH"]
    return ImportResult(
        format_id="fbx",
        char_dir=str(model_path.parent),
        model_path=str(model_path),
        armature=arm,
        meshes=meshes,
        new_objects=new_objs,
    )


def build_fbx_handler() -> FormatHandler:
    return FormatHandler(
        format_id="fbx",
        extensions=(".fbx",),
        priority=50,
        importer=_import_fbx,
        builtin=True,
    )
