"""Modular multi-FBX format handler (used by Milastra Wonderland)."""

from __future__ import annotations

from pathlib import Path

from setup_wizard.importing.format_registry import FormatHandler, ImportRequest, ImportResult


def _import_modular_fbx(ctx, model_path: Path, request: ImportRequest) -> ImportResult:
    import bpy

    gender = str(request.extra.get("gender", "GIRL"))
    kwargs = {"gender": gender}
    if model_path.is_file() and model_path.name.lower().endswith(".zip"):
        kwargs["filepath"] = str(model_path)
    else:
        kwargs["directory"] = str(model_path if model_path.is_dir() else model_path.parent)
    before = set(bpy.data.objects)
    bpy.ops.milastra_wonderland.setup_wizard_ui("EXEC_DEFAULT", **kwargs)
    new_objs = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in new_objs if o.type == "ARMATURE"), None)
    meshes = [o for o in new_objs if o.type == "MESH"]
    return ImportResult(
        format_id="modular_fbx",
        char_dir=str(model_path.parent if model_path.is_file() else model_path),
        model_path=str(model_path),
        armature=arm,
        meshes=meshes,
        new_objects=new_objs,
    )


def build_modular_fbx_handler() -> FormatHandler:
    return FormatHandler(
        format_id="modular_fbx",
        extensions=(".zip", ".fbx"),
        priority=70,
        importer=_import_modular_fbx,
        builtin=True,
    )
