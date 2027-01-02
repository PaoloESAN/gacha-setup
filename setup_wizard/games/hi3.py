"""Built-in game plugin: Honkai Impact 3rd."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="HONKAI_IMPACT_3RD",
            display_name="Honkai Impact 3rd",
            short_name="hi3",
            category="Hoyoverse",
            wizard_operator="honkai_impact_3rd.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hi3_betterhi3rd",
            rig_profile_id="hi3_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="none",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="hi3_betterhi3rd",
            game_id="HONKAI_IMPACT_3RD",
            display_name="BetterHI3rd Shader",
            blend_path=str(_SHADERS / "hi3/betterhi3rdshader.blend"),
            is_default=True,
            material_prefix="ImpactToon - ",
            required_slots=("diffuse", "lightmap"),
            optional_slots=("normal", "facemap", "emissive", "alpha"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("hi3_humanoid", "HONKAI_IMPACT_3RD", "HI3 Humanoid", "humanoid", "direct_rigify", "wuwa_on_model", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
