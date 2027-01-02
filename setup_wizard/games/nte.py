"""Built-in game plugin: Neverness to Everness."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="NEVERNESS_TO_EVERNESS",
            display_name="Neverness to Everness",
            short_name="nte",
            category="Others",
            wizard_operator="neverness_to_everness.setup_wizard_ui",
            model_formats=("uemodel",),
            default_shader_id="nte_yh_shader",
            rig_profile_id="nte_humanoid",
            face_rig_profile_id="shape_keys_panel",
            compositor_mode="nte",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="nte_yh_shader",
            game_id="NEVERNESS_TO_EVERNESS",
            display_name="YH Shader",
            blend_path=str(_SHADERS / "nte/YH Shader.blend"),
            is_default=True,
            required_slots=("diffuse",),
            optional_slots=("normal", "mra", "materialmap", "sdf", "emissive", "alpha"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("nte_humanoid", "NEVERNESS_TO_EVERNESS", "NTE Humanoid", "humanoid", "direct_rigify", "shape_keys_panel", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
