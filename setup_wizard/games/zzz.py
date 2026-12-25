"""Built-in game plugin: Zenless Zone Zero (incl. Kythera & Bangboo)."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="ZENLESS_ZONE_ZERO",
            display_name="Zenless Zone Zero",
            short_name="zzz",
            category="Hoyoverse",
            wizard_operator="zenless_zone_zero.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="zzz_legacy_v7",
            rig_profile_id="zzz_humanoid",
            face_rig_profile_id="zzz_facerig",
            compositor_mode="zzz",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="zzz_legacy_v7",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="ZZZ Setup v7 (Default)",
            blend_path=str(_SHADERS / "zzz/ZZZ Setup v7.blend"),
            is_default=True,
            material_prefix="ZZZ Shader ",
            required_slots=("diffuse", "materialmap"),
            optional_slots=("normal", "lightmap", "emissive", "alpha", "facemap"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="zzz_kythera_v2",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="Kythera ZZZ Shader V2",
            blend_path=str(_SHADERS / "zzz/Kythera's ZZZ Shader V2.blend"),
            min_blender_version=(5, 2, 0),
            max_blender_version=(5, 2, 99),
            supports_lights_plus=False,
            light_dir_attribute="SUN",
            required_slots=("diffuse", "materialmap"),
            optional_slots=("normal", "lightmap", "emissive", "alpha", "facemap"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="zzz_kythera_v21",
            game_id="ZENLESS_ZONE_ZERO",
            display_name="Kythera ZZZ Shader V2.1",
            blend_path=str(_SHADERS / "zzz/Kythera's ZZZ Shader V2.1.blend"),
            min_blender_version=(5, 3, 0),
            supports_lights_plus=False,
            light_dir_attribute="SUN",
            required_slots=("diffuse", "materialmap"),
            optional_slots=("normal", "lightmap", "emissive", "alpha", "facemap"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("zzz_humanoid", "ZENLESS_ZONE_ZERO", "ZZZ Humanoid", "humanoid", "direct_rigify", "zzz_facerig", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("zzz_bangboo", "ZENLESS_ZONE_ZERO", "ZZZ Bangboo", "bangboo", "direct_rigify", "bangboo_procedural", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
