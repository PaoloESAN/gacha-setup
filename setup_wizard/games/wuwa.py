"""Built-in game plugin: Wuthering Waves."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="WUTHERING_WAVES",
            display_name="Wuthering Waves",
            short_name="wuwa",
            category="Others",
            wizard_operator="wuthering_waves.setup_wizard_ui",
            model_formats=("uemodel", "fbx"),
            default_shader_id="wuwa_gustling_waters",
            rig_profile_id="wuwa_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="wuwa",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="wuwa_gustling_waters",
            game_id="WUTHERING_WAVES",
            display_name="Gustling Waters",
            blend_path=str(_SHADERS / "wuwa/Gustling Waters.blend"),
            is_default=True,
            material_prefix="WW - ",
            required_slots=("diffuse",),
            optional_slots=("lightmap", "normal", "mra", "sdf", "emissive", "alpha", "lut"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("wuwa_humanoid", "WUTHERING_WAVES", "WuWa Humanoid", "humanoid", "direct_rigify", "wuwa_on_model", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
