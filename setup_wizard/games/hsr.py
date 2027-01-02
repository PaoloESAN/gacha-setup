"""Built-in game plugin: Honkai: Star Rail."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="HONKAI_STAR_RAIL",
            display_name="Honkai: Star Rail",
            short_name="hsr",
            category="Hoyoverse",
            wizard_operator="honkai_star_rail.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hsr_stellartoon_v1",
            rig_profile_id="hsr_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="hsr",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="hsr_stellartoon_v1",
            game_id="HONKAI_STAR_RAIL",
            display_name="StellarToon v1.1",
            blend_path=str(_SHADERS / "hsr/StellarToonV1.1.blend"),
            is_default=True,
            material_prefix="StellarToon - ",
            required_slots=("diffuse", "lightmap"),
            optional_slots=("normal", "shadow_ramp_warm", "shadow_ramp_cool", "stockings", "facemap", "face_expression", "weapon_ramp"),
            slot_to_node={
                "diffuse": "Image Texture.001",
                "lightmap": "Image Texture.002",
                "stockings": "画像テクスチャ.002",
                "facemap": "Face_Lightmap",
                "face_expression": "画像テクスチャ.001",
            },
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("hsr_humanoid", "HONKAI_STAR_RAIL", "HSR Humanoid", "humanoid", "direct_rigify", "isaac_3d+shape_keys_panel", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
