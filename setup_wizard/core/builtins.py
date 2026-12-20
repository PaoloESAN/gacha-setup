"""Registration of the 11 built-in games, bundled shaders, rig profiles, and default WidgetPack."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import (
    GameDefinition,
    RigProfileSpec,
    ShaderDefinition,
    WidgetPackSpec,
)

SETUP_WIZARD_ROOT = Path(__file__).resolve().parents[1]
SHADERS_ROOT = SETUP_WIZARD_ROOT / "shaders"
ROOT_SHAPE_BLEND = SETUP_WIZARD_ROOT / "character_rig_setup" / "RootShape.blend"


def _shader_path(rel: str) -> str:
    return str(SHADERS_ROOT / rel)


def register_builtin_definitions(hub: Optional[RegistryHub] = None) -> RegistryHub:
    """Idempotently register all built-in games, shaders, rig profiles, and default WidgetPack."""
    target = hub or get_registry_hub()

    # Unified default bone shapes: Genshin Impact RootShape.blend for all humanoid rigs.
    sw_api.register_widget_pack(
        WidgetPackSpec(
            id="default_genshin",
            display_name="Genshin Default (RootShape)",
            source_type="blend",
            blend_path=str(ROOT_SHAPE_BLEND),
            builtin=True,
        ),
        extension_id="builtin",
        hub=target,
    )

    builtin_games = [
        GameDefinition(
            id="GENSHIN_IMPACT",
            display_name="Genshin Impact",
            category="Hoyoverse",
            wizard_operator="genshin.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="gi_primotoon_v4",
            rig_profile_id="gi_humanoid",
            face_rig_profile_id="genshin_face_plate",
            compositor_mode="genshin",
            builtin=True,
        ),
        GameDefinition(
            id="HONKAI_STAR_RAIL",
            display_name="Honkai: Star Rail",
            category="Hoyoverse",
            wizard_operator="honkai_star_rail.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hsr_stellartoon_v1",
            rig_profile_id="hsr_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="hsr",
            builtin=True,
        ),
        GameDefinition(
            id="ZENLESS_ZONE_ZERO",
            display_name="Zenless Zone Zero",
            category="Hoyoverse",
            wizard_operator="zenless_zone_zero.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="zzz_legacy_v7",
            rig_profile_id="zzz_humanoid",
            face_rig_profile_id="zzz_facerig",
            compositor_mode="zzz",
            builtin=True,
        ),
        GameDefinition(
            id="HONKAI_IMPACT_3RD",
            display_name="Honkai Impact 3rd",
            category="Hoyoverse",
            wizard_operator="honkai_impact_3rd.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hi3_betterhi3rd",
            rig_profile_id="hi3_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="none",
            builtin=True,
        ),
        GameDefinition(
            id="HONKAI_NEXUS_ANIMA",
            display_name="Honkai: Nexus Anima",
            category="Hoyoverse",
            wizard_operator="honkai_nexus_anima.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hna_hsr_compat",
            rig_profile_id="hna_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="genshin",
            builtin=True,
        ),
        GameDefinition(
            id="MILASTRA_WONDERLAND",
            display_name="Milastra Wonderland",
            category="Hoyoverse",
            wizard_operator="milastra_wonderland.setup_wizard_ui",
            model_formats=("modular_fbx",),
            default_shader_id="gi_primotoon_v4",
            rig_profile_id="gi_humanoid",
            face_rig_profile_id="genshin_face_plate",
            compositor_mode="genshin",
            builtin=True,
        ),
        GameDefinition(
            id="WUTHERING_WAVES",
            display_name="Wuthering Waves",
            category="Others",
            wizard_operator="wuthering_waves.setup_wizard_ui",
            model_formats=("uemodel", "fbx"),
            default_shader_id="wuwa_gustling_waters",
            rig_profile_id="wuwa_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="wuwa",
            builtin=True,
        ),
        GameDefinition(
            id="PUNISHING_GRAY_RAVEN",
            display_name="Punishing: Gray Raven",
            category="Others",
            wizard_operator="punishing_gray_raven.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="pgr_jared_compat",
            rig_profile_id="pgr_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="none",
            builtin=True,
        ),
        GameDefinition(
            id="NEVERNESS_TO_EVERNESS",
            display_name="Neverness to Everness",
            category="Others",
            wizard_operator="neverness_to_everness.setup_wizard_ui",
            model_formats=("uemodel",),
            default_shader_id="nte_yh_shader",
            rig_profile_id="nte_humanoid",
            face_rig_profile_id="shape_keys_panel",
            compositor_mode="nte",
            builtin=True,
        ),
        GameDefinition(
            id="ARKNIGHTS_ENDFIELD",
            display_name="Arknights: Endfield",
            category="Others",
            wizard_operator="arknights_endfield.setup_wizard_ui",
            model_formats=("fbx",),
            default_shader_id="ake_shader",
            rig_profile_id="ake_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="ake",
            builtin=True,
        ),
        GameDefinition(
            id="SILVER_PALACE",
            display_name="Silver Palace",
            category="Others",
            wizard_operator="silver_palace.setup_wizard_ui",
            model_formats=("uemodel",),
            default_shader_id="sp_shader",
            rig_profile_id="sp_humanoid",
            face_rig_profile_id="shape_keys_panel",
            compositor_mode="none",
            builtin=True,
        ),
    ]
    for game in builtin_games:
        sw_api.register_game(game, extension_id="builtin", hub=target)

    builtin_shaders = [
        ShaderDefinition(
            id="gi_primotoon_v4",
            game_id="GENSHIN_IMPACT",
            display_name="PrimoToon v4.0 (Quality)",
            blend_path=_shader_path("gi/HoYoverse - PrimoToon v4.0.blend"),
            is_default=True,
            material_prefix="HoYoverse - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="gi_starriia_v34",
            game_id="GENSHIN_IMPACT",
            display_name="Genshin v3.4 Starriia (Performance)",
            blend_path=_shader_path("gi/HoYoverse - Genshin Impact v3.4 starriia.blend"),
            material_prefix="HoYoverse - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="hsr_stellartoon_v1",
            game_id="HONKAI_STAR_RAIL",
            display_name="StellarToon v1.1",
            blend_path=_shader_path("hsr/StellarToonV1.1.blend"),
            is_default=True,
            material_prefix="StellarToon - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="zzz_legacy_v7",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="ZZZ Setup v7 (Default)",
            blend_path=_shader_path("zzz/ZZZ Setup v7.blend"),
            is_default=True,
            material_prefix="ZZZ Shader ",
            builtin=True,
        ),
        ShaderDefinition(
            id="zzz_kythera_v2",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="Kythera ZZZ Shader V2",
            blend_path=_shader_path("zzz/Kythera's ZZZ Shader V2.blend"),
            min_blender_version=(5, 2, 0),
            max_blender_version=(5, 2, 99),
            supports_lights_plus=False,
            light_dir_attribute="SUN",
            builtin=True,
        ),
        ShaderDefinition(
            id="zzz_kythera_v21",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="Kythera ZZZ Shader V2.1",
            blend_path=_shader_path("zzz/Kythera's ZZZ Shader V2.1.blend"),
            min_blender_version=(5, 3, 0),
            supports_lights_plus=False,
            light_dir_attribute="SUN",
            builtin=True,
        ),
        ShaderDefinition(
            id="wuwa_gustling_waters",
            game_id="WUTHERING_WAVES",
            display_name="Gustling Waters",
            blend_path=_shader_path("wuwa/Gustling Waters.blend"),
            is_default=True,
            material_prefix="WW - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="nte_yh_shader",
            game_id="NEVERNESS_TO_EVERNESS",
            display_name="YH Shader",
            blend_path=_shader_path("nte/YH Shader.blend"),
            is_default=True,
            builtin=True,
        ),
        ShaderDefinition(
            id="ake_shader",
            game_id="ARKNIGHTS_ENDFIELD",
            display_name="AKE PBRToon",
            blend_path=_shader_path("ake/AKE.blend"),
            is_default=True,
            builtin=True,
        ),
        ShaderDefinition(
            id="pgr_jared_compat",
            game_id="PUNISHING_GRAY_RAVEN",
            display_name="Jared PGR Shader 4.4 Compat",
            blend_path=_shader_path("pgr/Jared_PGR_Shader_4.4_compat.blend"),
            is_default=True,
            material_prefix="PGR - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="hi3_betterhi3rd",
            game_id="HONKAI_IMPACT_3RD",
            display_name="BetterHI3rd Shader",
            blend_path=_shader_path("hi3/betterhi3rdshader.blend"),
            is_default=True,
            material_prefix="ImpactToon - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="hna_hsr_compat",
            game_id="HONKAI_NEXUS_ANIMA",
            display_name="HSR Shader 1.07 (HNA Compat)",
            blend_path=_shader_path("hna/HSR_Shader_1.07.blend"),
            is_default=True,
            material_prefix="HSR - ",
            builtin=True,
        ),
        ShaderDefinition(
            id="sp_shader",
            game_id="SILVER_PALACE",
            display_name="Silver Palace Shader",
            blend_path=_shader_path("sp/Silver Palace Shader.blend"),
            is_default=True,
            material_prefix="SP - ",
            light_dir_attribute="SP_LightDir",
            builtin=True,
        ),
    ]
    for shader in builtin_shaders:
        sw_api.register_shader(shader, extension_id="builtin", hub=target)

    builtin_rig_profiles = [
        RigProfileSpec("gi_humanoid", "GENSHIN_IMPACT", "GI Humanoid", "humanoid", "expy_kit", "genshin_face_plate", builtin=True),
        RigProfileSpec("hsr_humanoid", "HONKAI_STAR_RAIL", "HSR Humanoid", "humanoid", "expy_kit", "isaac_3d+shape_keys_panel", builtin=True),
        RigProfileSpec("zzz_humanoid", "ZENLESS_ZONE_ZERO", "ZZZ Humanoid", "humanoid", "expy_kit", "zzz_facerig", builtin=True),
        RigProfileSpec("wuwa_humanoid", "WUTHERING_WAVES", "WuWa Humanoid", "humanoid", "direct_rigify", "wuwa_on_model", builtin=True),
        RigProfileSpec("nte_humanoid", "NEVERNESS_TO_EVERNESS", "NTE Humanoid", "humanoid", "expy_kit", "shape_keys_panel", builtin=True),
        RigProfileSpec("ake_humanoid", "ARKNIGHTS_ENDFIELD", "AKE Humanoid", "humanoid", "expy_kit", "isaac_3d+shape_keys_panel", builtin=True),
        RigProfileSpec("pgr_humanoid", "PUNISHING_GRAY_RAVEN", "PGR Humanoid", "humanoid", "expy_kit", "wuwa_on_model", builtin=True),
        RigProfileSpec("hi3_humanoid", "HONKAI_IMPACT_3RD", "HI3 Humanoid", "humanoid", "expy_kit", "wuwa_on_model", builtin=True),
        RigProfileSpec("hna_humanoid", "HONKAI_NEXUS_ANIMA", "HNA Humanoid", "humanoid", "expy_kit", "isaac_3d", builtin=True),
        RigProfileSpec("sp_humanoid", "SILVER_PALACE", "Silver Palace Humanoid", "humanoid", "expy_kit", "shape_keys_panel", builtin=True),
        RigProfileSpec("zzz_bangboo", "ZENLESS_ZONE_ZERO", "ZZZ Bangboo", "bangboo", "direct_rigify", "bangboo_procedural", builtin=True),
        RigProfileSpec("gi_custom_npc", "GENSHIN_IMPACT", "GI Custom NPC", "custom_npc", "direct_rigify", "none", builtin=True),
    ]
    for rp in builtin_rig_profiles:
        sw_api.register_rig_profile(rp, extension_id="builtin", hub=target)

    return target
