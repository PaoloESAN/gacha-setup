"""Unified material classification, JSON parsing, texture resolution, isolation, and protected defaults."""

from setup_wizard.materials.classifier import MaterialClassifier, MaterialMatch
from setup_wizard.materials.defaults_store import (
    LOCKED_SOCKETS_PROP,
    ResolvedSocketDefault,
    apply_resolved_defaults_to_character,
    apply_user_locked_defaults_for_objects,
    is_socket_locked,
    mark_socket_locked,
    resolve_shader_defaults,
    set_socket_value_safe,
)
from setup_wizard.materials.isolation import (
    DEFAULT_MUTABLE_GROUP_KEYWORDS,
    OWNER_ARMATURE_PROP,
    isolate_character_shader_resources,
)
from setup_wizard.materials.json_parser import (
    ParsedMaterialData,
    index_image_files,
    index_material_jsons,
    parse_material_json,
    parse_material_json_file,
)
from setup_wizard.materials.outlines_gn import configure_outline_modifier
from setup_wizard.materials.texture_binder import (
    DEFAULT_SLOT_TOKENS,
    TextureResolverEngine,
    bind_textures_to_material,
)

__all__ = [
    "DEFAULT_MUTABLE_GROUP_KEYWORDS",
    "DEFAULT_SLOT_TOKENS",
    "LOCKED_SOCKETS_PROP",
    "MaterialClassifier",
    "MaterialMatch",
    "OWNER_ARMATURE_PROP",
    "ParsedMaterialData",
    "ResolvedSocketDefault",
    "TextureResolverEngine",
    "apply_resolved_defaults_to_character",
    "apply_user_locked_defaults_for_objects",
    "bind_textures_to_material",
    "configure_outline_modifier",
    "index_image_files",
    "index_material_jsons",
    "is_socket_locked",
    "isolate_character_shader_resources",
    "mark_socket_locked",
    "parse_material_json",
    "parse_material_json_file",
    "resolve_shader_defaults",
    "set_socket_value_safe",
]
