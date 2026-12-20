"""Public extension API for Gacha Character Setup Wizard.

External Blender addons and local extension packs register games, alternative
shaders, material/texture rules, rig profiles, widget packs, character profiles,
and Character Settings sections through this module. Built-in game and shader
IDs are immutable and cannot be overwritten.
"""

from __future__ import annotations

from typing import Dict

from setup_wizard.api.registries import (
    BuiltInOverwriteError,
    ExtensionRegistry,
    RegistryHub,
    get_registry_hub,
    reset_registry_hub,
)
from setup_wizard.api.types import (
    DEFAULT_VISIBLE_BONE_COLLECTIONS,
    GameDefinition,
    GamePipelineHooks,
    GameSettingsSchema,
    MaterialRule,
    RigConfig,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    WidgetPackSpec,
)


def register_game(
    game: GameDefinition,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> GameDefinition:
    target = hub or get_registry_hub()
    return target.games.register(game.id, game, extension_id=extension_id, builtin=game.builtin)


def register_shader(
    shader: ShaderDefinition,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> ShaderDefinition:
    target = hub or get_registry_hub()
    return target.shaders.register(shader.id, shader, extension_id=extension_id, builtin=shader.builtin)


def register_material_rule(
    rule: MaterialRule,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> MaterialRule:
    target = hub or get_registry_hub()
    return target.material_rules.register(rule.id, rule, extension_id=extension_id, builtin=rule.builtin)


def register_texture_resolver(
    spec: TextureResolverSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> TextureResolverSpec:
    target = hub or get_registry_hub()
    return target.texture_resolvers.register(spec.id, spec, extension_id=extension_id, builtin=spec.builtin)


def register_rig_profile(
    profile: RigProfileSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> RigProfileSpec:
    target = hub or get_registry_hub()
    return target.rig_profiles.register(profile.id, profile, extension_id=extension_id, builtin=profile.builtin)


def register_widget_pack(
    pack: WidgetPackSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> WidgetPackSpec:
    target = hub or get_registry_hub()
    return target.widget_packs.register(pack.id, pack, extension_id=extension_id, builtin=pack.builtin)


def register_character_profile(
    profile: object,
    *,
    extension_id: str = "external",
    builtin: bool = False,
    hub: RegistryHub | None = None,
) -> object:
    target = hub or get_registry_hub()
    profile_id = getattr(profile, "id", "")
    return target.character_profiles.register(profile_id, profile, extension_id=extension_id, builtin=builtin)


def register_settings_schema(
    schema: GameSettingsSchema,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> GameSettingsSchema:
    target = hub or get_registry_hub()
    return target.settings_schemas.register(schema.id, schema, extension_id=extension_id, builtin=schema.builtin)


def register_settings_section(
    section: SettingsSectionSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> SettingsSectionSpec:
    target = hub or get_registry_hub()
    return target.settings_sections.register(section.id, section, extension_id=extension_id, builtin=section.builtin)


def register_shader_default_override(
    override: ShaderDefaultOverride,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> ShaderDefaultOverride:
    target = hub or get_registry_hub()
    return target.shader_default_overrides.register(override.id, override, extension_id=extension_id, builtin=False)


def unregister_extension(extension_id: str, *, hub: RegistryHub | None = None) -> Dict[str, int]:
    target = hub or get_registry_hub()
    return target.unregister_extension(extension_id)


__all__ = [
    "BuiltInOverwriteError",
    "DEFAULT_VISIBLE_BONE_COLLECTIONS",
    "ExtensionRegistry",
    "GameDefinition",
    "GamePipelineHooks",
    "GameSettingsSchema",
    "MaterialRule",
    "RegistryHub",
    "RigConfig",
    "RigProfileSpec",
    "SettingsSectionSpec",
    "ShaderDefaultOverride",
    "ShaderDefinition",
    "TextureResolverSpec",
    "WidgetPackSpec",
    "get_registry_hub",
    "register_character_profile",
    "register_game",
    "register_material_rule",
    "register_rig_profile",
    "register_settings_schema",
    "register_settings_section",
    "register_shader",
    "register_shader_default_override",
    "register_texture_resolver",
    "register_widget_pack",
    "reset_registry_hub",
    "unregister_extension",
]
