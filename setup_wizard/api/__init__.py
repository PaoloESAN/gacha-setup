"""Public extension API for Gacha Character Setup Wizard.

External Blender addons and local extension packs register games, alternative
shaders, material/texture rules, rig profiles, widget packs, character profiles,
and Character Settings sections through this module. Built-in game and shader
IDs are immutable and cannot be overwritten.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Dict

from setup_wizard.api.engine import EngineAPI, engine
from setup_wizard.api.events import (
    API_CAPABILITIES,
    KNOWN_EVENTS,
    clear_events,
    emit_event as emit,
    is_ready,
    mark_not_ready,
    mark_ready,
    off_event as off,
    on_event as on,
    supports,
    unregister_extension_events,
    when_ready,
)

try:
    from setup_wizard import ADDON_INFO as _BL_INFO
    version: tuple = tuple(_BL_INFO.get("version", (4, 0, 0)))
except Exception:
    version = (4, 0, 0)
from setup_wizard.api.lighting_panel import (
    LightingPanelAPI,
    LightingPanelSocketSpec,
    LightingPanelValidationReport,
    STANDARD_LIGHTING_PANEL_PREFIX,
    STANDARD_LIGHTING_PANEL_SOCKETS,
    lighting_panel,
    resolve_lighting_panel_sockets,
    validate_lighting_panel_sockets,
)
from setup_wizard.api.helpers import (
    AddonsAPI,
    CharacterAPI,
    ExtensionScope,
    FaceRigAPI,
    IsolationAPI,
    MaterialsAPI,
    MotionAPI,
    RigAPI,
    UIAPI,
    VPDBonePose,
    VPDPoseData,
    addons,
    character,
    face_rig,
    isolation,
    materials,
    motion,
    parse_vpd_file,
    parse_vpd_text,
    rig,
    scoped,
    ui,
)

from setup_wizard.api.registries import (
    BuiltInOverwriteError,
    ExtensionRegistry,
    RegistryHub,
    get_registry_hub,
    reset_registry_hub,
)
from setup_wizard.api.types import (
    DEFAULT_VISIBLE_BONE_COLLECTIONS,
    ExtensionUpdateSource,
    GameDefinition,
    GamePipelineHooks,
    GameSettingsSchema,
    GeneralPreferences,
    LightsPlusExtensionSpec,
    ManualStepSpec,
    MaterialRule,
    PIPELINE_STEP_SKIP_ALIASES,
    RigConfig,
    RigModifierSpec,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    UISlotSpec,
    UtilityActionSpec,
    VALID_UI_SLOT_PLACEMENTS,
    WidgetPackSpec,
)
from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
)
from setup_wizard.rigging.face.specs import (
    FaceRigEngineSpec,
    FaceRigShapeKeySpec,
)
from setup_wizard.api.validation import validate_extension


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


def register_rig_modifier(
    modifier: RigModifierSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> RigModifierSpec:
    target = hub or get_registry_hub()
    return target.rig_modifiers.register(modifier.id, modifier, extension_id=extension_id, builtin=modifier.builtin)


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


def register_utility(
    utility: UtilityActionSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> UtilityActionSpec:
    target = hub or get_registry_hub()
    if utility.id in target.utilities and not target.utilities.is_builtin(utility.id):
        existing_owner = target.utilities.get_extension_id(utility.id)
        if existing_owner is not None and existing_owner != extension_id:
            base_id = f"{extension_id}:{utility.id}"
            candidate = base_id
            suffix = 2
            while candidate in target.utilities:
                owner = target.utilities.get_extension_id(candidate)
                if owner == extension_id and not target.utilities.is_builtin(candidate):
                    break
                candidate = f"{base_id}_{suffix}"
                suffix += 1
            utility = replace(utility, id=candidate)
    return target.utilities.register(utility.id, utility, extension_id=extension_id, builtin=utility.builtin)


def register_face_rig_engine(
    spec: FaceRigEngineSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> FaceRigEngineSpec:
    target = hub or get_registry_hub()
    return target.face_rig_engines.register(
        spec.id, spec, extension_id=extension_id, builtin=spec.builtin
    )


def register_extension_updater(
    source: ExtensionUpdateSource,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> ExtensionUpdateSource:
    target = hub or get_registry_hub()
    return target.extension_updaters.register(
        source.extension_id, source, extension_id=extension_id, builtin=False
    )


def register_lights_plus_extension(
    spec: LightsPlusExtensionSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> LightsPlusExtensionSpec:
    target = hub or get_registry_hub()
    return target.lights_plus.register(spec.id, spec, extension_id=extension_id, builtin=spec.builtin)


def register_ui_slot(
    spec: UISlotSpec,
    *,
    extension_id: str = "external",
    hub: RegistryHub | None = None,
) -> UISlotSpec:
    target = hub or get_registry_hub()
    return target.ui_slots.register(spec.id, spec, extension_id=extension_id, builtin=spec.builtin)


def unregister_extension(extension_id: str, *, hub: RegistryHub | None = None) -> Dict[str, int]:
    target = hub or get_registry_hub()
    counts = target.unregister_extension(extension_id)
    ev_removed = unregister_extension_events(extension_id)
    if ev_removed:
        counts["events"] = ev_removed
    return counts


__all__ = [
    "API_CAPABILITIES",
    "AddonsAPI",
    "BuiltInOverwriteError",
    "CharacterAPI",
    "CharacterSetupContext",
    "CharacterSetupProfile",
    "DEFAULT_VISIBLE_BONE_COLLECTIONS",
    "EngineAPI",
    "ExtensionRegistry",
    "ExtensionScope",
    "ExtensionUpdateSource",
    "FaceRigAPI",
    "FaceRigEngineSpec",
    "FaceRigShapeKeySpec",
    "GameDefinition",
    "GamePipelineHooks",
    "GameSettingsSchema",
    "GeneralPreferences",
    "KNOWN_EVENTS",
    "LightingPanelAPI",
    "LightingPanelSocketSpec",
    "LightingPanelValidationReport",
    "LightsPlusExtensionSpec",
    "ManualStepSpec",
    "MaterialRule",
    "MaterialsAPI",
    "MotionAPI",
    "RegistryHub",
    "RigAPI",
    "RigConfig",
    "RigModifierSpec",
    "RigProfileSpec",
    "STANDARD_LIGHTING_PANEL_PREFIX",
    "STANDARD_LIGHTING_PANEL_SOCKETS",
    "SettingsSectionSpec",
    "ShaderDefaultOverride",
    "ShaderDefinition",
    "TextureResolverSpec",
    "UIAPI",
    "UISlotSpec",
    "UtilityActionSpec",
    "VALID_UI_SLOT_PLACEMENTS",
    "VPDBonePose",
    "VPDPoseData",
    "WidgetPackSpec",
    "addons",
    "character",
    "clear_events",
    "emit",
    "engine",
    "face_rig",
    "get_registry_hub",
    "is_ready",
    "isolation",
    "lighting_panel",
    "mark_not_ready",
    "mark_ready",
    "materials",
    "motion",
    "off",
    "on",
    "parse_vpd_file",
    "parse_vpd_text",
    "register_character_profile",
    "register_extension_updater",
    "register_face_rig_engine",
    "register_game",
    "register_lights_plus_extension",
    "register_material_rule",
    "register_rig_modifier",
    "register_rig_profile",
    "register_settings_schema",
    "register_settings_section",
    "register_shader",
    "register_shader_default_override",
    "register_texture_resolver",
    "register_ui_slot",
    "register_utility",
    "register_widget_pack",
    "reset_registry_hub",
    "resolve_lighting_panel_sockets",
    "rig",
    "scoped",
    "supports",
    "ui",
    "unregister_extension",
    "validate_extension",
    "validate_lighting_panel_sockets",
    "version",
    "when_ready",
]
