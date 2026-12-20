"""Built-in game plugin: Genshin Impact."""

from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition, RigProfileSpec, ShaderDefinition

_SHADERS = Path(__file__).resolve().parents[1] / "shaders"


def register(hub=None) -> None:
    sw_api.register_game(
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
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="gi_primotoon_v4",
            game_id="GENSHIN_IMPACT",
            display_name="PrimoToon v4.0 (Quality)",
            blend_path=str(_SHADERS / "gi/HoYoverse - PrimoToon v4.0.blend"),
            is_default=True,
            material_prefix="HoYoverse - ",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(
            id="gi_starriia_v34",
            game_id="GENSHIN_IMPACT",
            display_name="Genshin v3.4 Starriia (Performance)",
            blend_path=str(_SHADERS / "gi/HoYoverse - Genshin Impact v3.4 starriia.blend"),
            material_prefix="HoYoverse - ",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("gi_humanoid", "GENSHIN_IMPACT", "GI Humanoid", "humanoid", "direct_rigify", "genshin_face_plate", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec("gi_custom_npc", "GENSHIN_IMPACT", "GI Custom NPC", "custom_npc", "direct_rigify", "none", builtin=True),
        extension_id="builtin",
        hub=hub,
    )
