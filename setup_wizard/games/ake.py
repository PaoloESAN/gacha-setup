"""Built-in game plugin: Arknights: Endfield."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="ARKNIGHTS_ENDFIELD",
            display_name="Arknights: Endfield",
            short_name="ake",
            category="Others",
            wizard_operator="arknights_endfield.setup_wizard_ui",
            model_formats=("fbx",),
            default_shader_id="ake_shader",
            rig_profile_id="ake_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="ake",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="ake_shader",
            game_id="ARKNIGHTS_ENDFIELD",
            display_name="AKE PBRToon",
            blend_path=str(_SHADERS / "ake/AKE.blend"),
            is_default=True,
            required_slots=("diffuse",),
            optional_slots=("normal", "mra", "materialmap", "emissive", "alpha", "sdf"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("ake_humanoid", "ARKNIGHTS_ENDFIELD", "AKE Humanoid", "humanoid", "direct_rigify", "isaac_3d+shape_keys_panel", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
