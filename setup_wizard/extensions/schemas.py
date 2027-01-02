"""JSON schema validation and parsing for local extension packs.

Every object parsed from an extension pack has ``builtin=False`` enforced so
external packs can never spoof or overwrite immutable built-in IDs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from setup_wizard.api.types import (
    GameDefinition,
    MaterialRule,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    UtilityActionSpec,
    WidgetPackSpec,
)


class ManifestValidationError(ValueError):
    """Raised when an extension pack manifest or declarative JSON file is invalid."""


def _resolve_pack_path(pack_dir: Path, raw_path: str) -> str:
    if not raw_path:
        return ""
    p = Path(raw_path)
    if p.is_absolute():
        return str(p)
    return str((pack_dir / p).resolve())


def _as_str_tuple(value: Any, default: Tuple[str, ...] = ()) -> Tuple[str, ...]:
    if value is None:
        return default
    if isinstance(value, (list, tuple)):
        return tuple(str(x) for x in value)
    raise ManifestValidationError(f"Expected list of strings, got {type(value).__name__}")


def _as_version_tuple(value: Any, default: Tuple[int, int, int] = (4, 1, 0)) -> Tuple[int, int, int]:
    if value is None:
        return default
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        nums = [int(x) for x in value[:3]]
        while len(nums) < 3:
            nums.append(0)
        return (nums[0], nums[1], nums[2])
    raise ManifestValidationError(f"Invalid version tuple: {value!r}")


def validate_manifest(data: Any) -> Dict[str, Any]:
    if not isinstance(data, Mapping):
        raise ManifestValidationError("manifest.json must be a JSON object.")
    ext_id = str(data.get("id", "")).strip()
    if not ext_id:
        raise ManifestValidationError("manifest.json missing required non-empty 'id'.")
    name = str(data.get("name", ext_id)).strip() or ext_id
    version = str(data.get("version", "0.1.0")).strip() or "0.1.0"
    return {
        "id": ext_id,
        "name": name,
        "version": version,
        "description": str(data.get("description", "")),
        "author": str(data.get("author", "")),
        "min_addon_version": str(data.get("min_addon_version", "")),
        "entrypoint": str(data.get("entrypoint", "extension.py")),
        "update_url": str(data.get("update_url", "")).strip(),
        "update_channel": str(data.get("update_channel", "auto")).strip() or "auto",
        "homepage_url": str(data.get("homepage_url", "")).strip(),
    }


def _extract_items(data: Any, key: str) -> List[Mapping[str, Any]]:
    if isinstance(data, list):
        items = data
    elif isinstance(data, Mapping) and isinstance(data.get(key), list):
        items = data[key]
    else:
        raise ManifestValidationError(f"Expected JSON list or object with '{key}' list.")
    for idx, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ManifestValidationError(f"Entry #{idx} in '{key}' must be a JSON object.")
    return list(items)


def parse_games_json(data: Any, pack_dir: Path) -> List[GameDefinition]:
    result: List[GameDefinition] = []
    for entry in _extract_items(data, "games"):
        game_id = str(entry.get("id", "")).strip().upper()
        if not game_id:
            raise ManifestValidationError("Game entry missing required 'id'.")
        display_name = str(entry.get("display_name", game_id)).strip() or game_id
        result.append(
            GameDefinition(
                id=game_id,
                display_name=display_name,
                category=str(entry.get("category") or "Others").strip() or "Others",
                wizard_operator=str(entry.get("wizard_operator", "")),
                model_formats=_as_str_tuple(entry.get("model_formats"), ("fbx",)),
                default_shader_id=str(entry.get("default_shader_id", "")),
                rig_profile_id=str(entry.get("rig_profile_id", "")),
                face_rig_profile_id=str(entry.get("face_rig_profile_id", "")),
                settings_schema_id=str(entry.get("settings_schema_id", "")),
                pipeline_steps=_as_str_tuple(entry.get("pipeline_steps"), ()),
                compositor_mode=str(entry.get("compositor_mode", "none")),
                builtin=False,
                metadata=dict(entry.get("metadata", {}) or {}),
            )
        )
    return result


def parse_shaders_json(data: Any, pack_dir: Path) -> List[ShaderDefinition]:
    result: List[ShaderDefinition] = []
    for entry in _extract_items(data, "shaders"):
        shader_id = str(entry.get("id", "")).strip()
        game_id = str(entry.get("game_id", "")).strip().upper()
        if not shader_id or not game_id:
            raise ManifestValidationError("Shader entry requires 'id' and 'game_id'.")
        max_ver_raw: Optional[Any] = entry.get("max_blender_version")
        max_ver = _as_version_tuple(max_ver_raw) if max_ver_raw is not None else None
        result.append(
            ShaderDefinition(
                id=shader_id,
                game_id=game_id,
                display_name=str(entry.get("display_name", shader_id)),
                blend_path=_resolve_pack_path(pack_dir, str(entry.get("blend_path", ""))),
                is_default=False,
                min_blender_version=_as_version_tuple(entry.get("min_blender_version"), (4, 1, 0)),
                max_blender_version=max_ver,
                material_prefix=str(entry.get("material_prefix", "")),
                defaults=dict(entry.get("defaults", {}) or {}),
                supports_lights_plus=bool(entry.get("supports_lights_plus", True)),
                light_dir_attribute=str(entry.get("light_dir_attribute", "lightDir")),
                required_slots=_as_str_tuple(entry.get("required_slots")),
                optional_slots=_as_str_tuple(entry.get("optional_slots")),
                slot_to_node={str(k): str(v) for k, v in (entry.get("slot_to_node", {}) or {}).items()},
                slot_to_socket={
                    str(k): _as_str_tuple(v)
                    for k, v in (entry.get("slot_to_socket", {}) or {}).items()
                },
                role_templates={str(k): str(v) for k, v in (entry.get("role_templates", {}) or {}).items()},
                builtin=False,
                metadata=dict(entry.get("metadata", {}) or {}),
            )
        )
    return result


def parse_material_rules_json(data: Any) -> List[MaterialRule]:
    result: List[MaterialRule] = []
    for entry in _extract_items(data, "material_rules"):
        rule_id = str(entry.get("id", "")).strip()
        if not rule_id:
            raise ManifestValidationError("Material rule entry missing required 'id'.")
        result.append(
            MaterialRule(
                id=rule_id,
                game_id=str(entry.get("game_id", "")).strip().upper(),
                shader_id=str(entry.get("shader_id", "")).strip(),
                role=str(entry.get("role", "")).strip(),
                priority=int(entry.get("priority", 100)),
                match_material_patterns=_as_str_tuple(entry.get("match_material_patterns")),
                match_mesh_patterns=_as_str_tuple(entry.get("match_mesh_patterns")),
                match_shader_names=_as_str_tuple(entry.get("match_shader_names")),
                target_template=str(entry.get("target_template", "")),
                builtin=False,
            )
        )
    return result


def parse_texture_rules_json(data: Any) -> List[TextureResolverSpec]:
    result: List[TextureResolverSpec] = []
    for entry in _extract_items(data, "texture_rules"):
        spec_id = str(entry.get("id", "")).strip()
        if not spec_id:
            raise ManifestValidationError("Texture rule entry missing required 'id'.")
        raw_slots = entry.get("slot_mappings", {}) or {}
        if not isinstance(raw_slots, Mapping):
            raise ManifestValidationError(f"Texture rule '{spec_id}' slot_mappings must be an object.")
        slots = {str(k): _as_str_tuple(v) for k, v in raw_slots.items()}
        result.append(
            TextureResolverSpec(
                id=spec_id,
                game_id=str(entry.get("game_id", "")).strip().upper(),
                shader_id=str(entry.get("shader_id", "")).strip(),
                priority=int(entry.get("priority", 100)),
                slot_mappings=slots,
                builtin=False,
            )
        )
    return result


def parse_shader_defaults_json(data: Any) -> List[ShaderDefaultOverride]:
    result: List[ShaderDefaultOverride] = []
    for entry in _extract_items(data, "shader_defaults"):
        override_id = str(entry.get("id", "")).strip()
        socket = str(entry.get("target_socket", "")).strip()
        if not override_id or not socket:
            raise ManifestValidationError("Shader default entry requires 'id' and 'target_socket'.")
        result.append(
            ShaderDefaultOverride(
                id=override_id,
                game_id=str(entry.get("game_id", "")).strip().upper(),
                shader_id=str(entry.get("shader_id", "")).strip(),
                target_socket=socket,
                value=entry.get("value"),
                locked=bool(entry.get("locked", False)),
                priority=int(entry.get("priority", 100)),
                source="extension",
            )
        )
    return result


def parse_widget_packs_json(data: Any, pack_dir: Path) -> List[WidgetPackSpec]:
    result: List[WidgetPackSpec] = []
    for entry in _extract_items(data, "widget_packs"):
        pack_id = str(entry.get("id", "")).strip()
        if not pack_id:
            raise ManifestValidationError("Widget pack entry missing required 'id'.")
        result.append(
            WidgetPackSpec(
                id=pack_id,
                display_name=str(entry.get("display_name", pack_id)),
                source_type=str(entry.get("source_type", "blend")),
                blend_path=_resolve_pack_path(pack_dir, str(entry.get("blend_path", ""))),
                role_map={str(k): str(v) for k, v in (entry.get("role_map", {}) or {}).items()},
                builtin=False,
            )
        )
    return result


def parse_utilities_json(data: Any) -> List[UtilityActionSpec]:
    """Validate and parse a declarative ``utilities.json`` extension pack file."""
    result: List[UtilityActionSpec] = []
    for entry in _extract_items(data, "utilities"):
        util_id = str(entry.get("id", "")).strip()
        operator = str(entry.get("operator", "")).strip()
        if not util_id:
            raise ManifestValidationError("Utility entry missing required 'id'.")
        if not operator or "." not in operator:
            raise ManifestValidationError(
                f"Utility entry '{util_id}' requires 'operator' in 'category.name' format."
            )
        cat, op_name = operator.split(".", 1)
        if not cat.strip() or not op_name.strip():
            raise ManifestValidationError(
                f"Utility entry '{util_id}' has invalid operator '{operator}'."
            )
        result.append(
            UtilityActionSpec(
                id=util_id,
                display_name=str(entry.get("display_name", util_id)).strip() or util_id,
                operator=operator,
                icon=str(entry.get("icon", "TOOL_SETTINGS")).strip() or "TOOL_SETTINGS",
                doc_url=str(entry.get("doc_url", "")).strip(),
                order=int(entry.get("order", 100)),
                min_blender_version=_as_version_tuple(entry.get("min_blender_version"), (4, 1, 0)),
                builtin=False,
            )
        )
    return result


def parse_character_profiles_json(data: Any) -> List[object]:
    """Validate and parse a declarative ``character_profiles.json`` file."""
    from setup_wizard.character_custom_setups.registry import CharacterSetupProfile

    result: List[object] = []
    for entry in _extract_items(data, "character_profiles"):
        profile_id = str(entry.get("id", "")).strip()
        if not profile_id:
            raise ManifestValidationError("Character profile entry missing required 'id'.")
        aliases = _as_str_tuple(entry.get("aliases"), (profile_id,))
        raw_overrides = entry.get("shader_overrides", {}) or {}
        if not isinstance(raw_overrides, Mapping):
            raise ManifestValidationError(
                f"Character profile '{profile_id}' shader_overrides must be an object."
            )
        shader_overrides = {
            str(part): dict(vals) for part, vals in raw_overrides.items() if isinstance(vals, Mapping)
        }
        result.append(
            CharacterSetupProfile(
                id=profile_id,
                display_name=str(entry.get("display_name", profile_id)).strip() or profile_id,
                aliases=aliases,
                game_types=_as_str_tuple(entry.get("game_types"), ()),
                import_all_uemodels=bool(entry.get("import_all_uemodels", False)),
                uemodel_exclude_substrings=_as_str_tuple(entry.get("uemodel_exclude_substrings"), ()),
                shader_overrides=shader_overrides,
            )
        )
    return result
