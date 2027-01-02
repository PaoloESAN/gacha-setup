"""Built-in game plugin: Punishing: Gray Raven."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="PUNISHING_GRAY_RAVEN",
            display_name="Punishing: Gray Raven",
            short_name="pgr",
            category="Others",
            wizard_operator="punishing_gray_raven.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="pgr_jared_compat",
            rig_profile_id="pgr_humanoid",
            face_rig_profile_id="wuwa_on_model",
            compositor_mode="none",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="pgr_jared_compat",
            game_id="PUNISHING_GRAY_RAVEN",
            display_name="Jared PGR Shader 4.4 Compat",
            blend_path=str(_SHADERS / "pgr/Jared_PGR_Shader_4.4_compat.blend"),
            is_default=True,
            material_prefix="PGR - ",
            required_slots=("diffuse",),
            optional_slots=("normal", "metalmap", "face_shadow", "lut", "heao", "mra"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("pgr_humanoid", "PUNISHING_GRAY_RAVEN", "PGR Humanoid", "humanoid", "direct_rigify", "wuwa_on_model", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
