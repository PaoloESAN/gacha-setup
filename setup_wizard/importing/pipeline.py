"""Unified model import orchestrator shared across all games and extensions."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.core.context import SetupContext
from setup_wizard.importing.format_registry import (
    FormatHandler,
    FormatHandlerRegistry,
    ImportRequest,
    ImportResult,
    get_format_registry,
)


class UnifiedModelImporter:
    """Single entrypoint for archive extraction, format detection, import, and hooks."""

    def __init__(
        self,
        hub: Optional[RegistryHub] = None,
        format_registry: Optional[FormatHandlerRegistry] = None,
    ) -> None:
        self.hub = hub or get_registry_hub()
        self.format_registry = format_registry or get_format_registry()

    def prepare_source(self, request: ImportRequest) -> Tuple[Path, Optional[Path], bool, str]:
        """Extract .zip/.7z/.rar archives once and return (char_dir, selected_file, is_archive, temp_dir)."""
        raw_selected = Path(request.selected_file) if request.selected_file else None
        raw_dir = Path(request.char_dir) if request.char_dir else None

        archive_candidate: Optional[Path] = None
        if raw_selected and raw_selected.is_file() and raw_selected.name.lower().endswith((".zip", ".7z", ".rar")):
            archive_candidate = raw_selected
        elif raw_dir and raw_dir.is_file() and raw_dir.name.lower().endswith((".zip", ".7z", ".rar")):
            archive_candidate = raw_dir

        if archive_candidate is not None:
            from setup_wizard.utils.archive_extractor import extract_character_archive

            extracted_dir, primary_model = extract_character_archive(str(archive_candidate))
            model_path = Path(primary_model) if primary_model else None
            return Path(extracted_dir), model_path, True, extracted_dir

        if raw_selected and raw_selected.is_file():
            resolved_dir = raw_dir if (raw_dir and raw_dir.is_dir()) else raw_selected.parent
            return resolved_dir, raw_selected, False, ""

        if raw_dir:
            return raw_dir, None, False, ""

        raise ValueError("ImportRequest must provide either char_dir or selected_file.")

    def detect_format(
        self,
        char_dir: Path,
        selected_file: Optional[Path],
        game_id: str,
    ) -> Optional[Tuple[FormatHandler, Path]]:
        game_def = self.hub.games.get(game_id)
        preferred = game_def.model_formats if game_def is not None else ()
        return self.format_registry.resolve(char_dir, selected_file=selected_file, preferred_formats=preferred)

    def _fire_after_import_hooks(self, ctx: SetupContext) -> None:
        game_def = self.hub.games.get(ctx.game_id)
        if game_def is not None and callable(game_def.hooks.on_after_import):
            game_def.hooks.on_after_import(ctx)
        profile = ctx.character_profile
        if profile is not None:
            cb = getattr(profile, "on_after_import", None)
            if callable(cb):
                cb(ctx)

    def run(self, ctx: SetupContext, request: ImportRequest) -> ImportResult:
        char_dir, selected_file, is_archive, temp_dir = self.prepare_source(request)
        resolved = self.detect_format(char_dir, selected_file, ctx.game_id)
        if resolved is None:
            raise FileNotFoundError(
                f"No compatible model file found in '{char_dir}' for game '{ctx.game_id}'."
            )

        handler, model_path = resolved
        if handler.importer is None:
            raise RuntimeError(f"Format handler '{handler.format_id}' has no importer callable.")

        result = handler.importer(ctx, model_path, request)
        result.is_archive = result.is_archive or is_archive
        if temp_dir and not result.temp_extract_dir:
            result.temp_extract_dir = temp_dir
        if not result.char_dir:
            result.char_dir = str(char_dir)
        if not result.model_path:
            result.model_path = str(model_path)

        # Populate SetupContext strictly from import output
        ctx.char_dir = result.char_dir
        if result.armature is not None:
            ctx.armature = result.armature
            try:
                result.armature["gacha_game"] = ctx.game_id
            except Exception:
                pass
        if result.meshes:
            ctx.meshes = list(result.meshes)

        if ctx.blender_context is not None and hasattr(ctx.blender_context, "scene"):
            try:
                ctx.blender_context.scene["setup_wizard_imported_model_dir"] = result.char_dir
            except Exception:
                pass

        self._fire_after_import_hooks(ctx)
        return result
