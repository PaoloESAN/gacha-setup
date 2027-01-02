"""Built-in game plugin: Silver Palace."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="SILVER_PALACE",
            display_name="Silver Palace",
            short_name="sp",
            category="Others",
            wizard_operator="silver_palace.setup_wizard_ui",
            model_formats=("uemodel",),
            default_shader_id="sp_shader",
            rig_profile_id="sp_humanoid",
            face_rig_profile_id="shape_keys_panel",
            compositor_mode="none",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="sp_shader",
            game_id="SILVER_PALACE",
            display_name="Silver Palace Shader",
            blend_path=str(_SHADERS / "sp/Silver Palace Shader.blend"),
            is_default=True,
            material_prefix="SP - ",
            light_dir_attribute="SP_LightDir",
            required_slots=("diffuse",),
            optional_slots=("normal", "mra", "sdf", "emissive", "alpha"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("sp_humanoid", "SILVER_PALACE", "Silver Palace Humanoid", "humanoid", "direct_rigify", "shape_keys_panel", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
