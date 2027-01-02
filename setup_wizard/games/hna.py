"""Built-in game plugin: Honkai: Nexus Anima."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="HONKAI_NEXUS_ANIMA",
            display_name="Honkai: Nexus Anima",
            short_name="hna",
            category="Hoyoverse",
            wizard_operator="honkai_nexus_anima.setup_wizard_ui",
            model_formats=("fbx", "pmx"),
            default_shader_id="hna_hsr_compat",
            rig_profile_id="hna_humanoid",
            face_rig_profile_id="isaac_3d",
            compositor_mode="genshin",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="hna_hsr_compat",
            game_id="HONKAI_NEXUS_ANIMA",
            display_name="HSR Shader 1.07 (HNA Compat)",
            blend_path=str(_SHADERS / "hna/HSR_Shader_1.07.blend"),
            is_default=True,
            material_prefix="HSR - ",
            required_slots=("diffuse", "lightmap"),
            optional_slots=("normal", "shadow_ramp_warm", "shadow_ramp_cool", "stockings", "facemap", "face_expression"),
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("hna_humanoid", "HONKAI_NEXUS_ANIMA", "HNA Humanoid", "humanoid", "direct_rigify", "isaac_3d", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
