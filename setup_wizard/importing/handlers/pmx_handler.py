"""PMX/MMD format handler wrapping mmd_rig.import_pmx and mmd_model_adapter."""

from __future__ import annotations

from pathlib import Path

from setup_wizard.importing.format_registry import FormatHandler, ImportRequest, ImportResult


def _import_pmx(ctx, model_path: Path, request: ImportRequest) -> ImportResult:
    import bpy
    from setup_wizard.character_rig_setup.mmd_rig import import_pmx
    from setup_wizard.utils.optional_addons import temporary_addon
    from setup_wizard.utils.mmd_model_adapter import prepare_pmx_for_setup

    bctx = ctx.blender_context if ctx.blender_context is not None else bpy.context
    before = set(bpy.data.objects)
    with temporary_addon("mmd_tools"):
        import_pmx(bctx, str(model_path))
        prepare_pmx_for_setup(bctx, ctx.game_id)
    new_objs = [o for o in bpy.data.objects if o not in before]
    arm = next((o for o in new_objs if o.type == "ARMATURE"), None)
    meshes = [o for o in new_objs if o.type == "MESH"]
    return ImportResult(
        format_id="pmx",
        char_dir=str(model_path.parent),
        model_path=str(model_path),
        armature=arm,
        meshes=meshes,
        new_objects=new_objs,
    )


def build_pmx_handler() -> FormatHandler:
    return FormatHandler(
        format_id="pmx",
        extensions=(".pmx",),
        priority=60,
        importer=_import_pmx,
        builtin=True,
    )
