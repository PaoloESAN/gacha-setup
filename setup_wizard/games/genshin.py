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
            short_name="genshin",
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
            required_slots=("diffuse", "lightmap"),
            optional_slots=("normal", "shadow_ramp", "metalmap", "facemap", "face_shadow", "night_soul_mask", "nyx_ramp", "vfx_diffuse", "glass_diffuse"),
            slot_to_node={
                "diffuse": "Main_Diffuse",
                "lightmap": "Main_Lightmap",
                "normal": "Main_Normalmap",
                "face_shadow": "Face_Shadow",
                "facemap": "Face_Lightmap",
                "night_soul_mask": "Main_NYXmask",
                "nyx_ramp": "NYX_Color_Ramp",
                "vfx_diffuse": "VFX_Diffuse",
                "glass_diffuse": "Glass_Diffuse",
            },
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
            required_slots=("diffuse", "lightmap"),
            optional_slots=("normal", "shadow_ramp", "metalmap", "facemap", "face_shadow"),
            slot_to_node={
                "diffuse": "Outline_Diffuse",
                "lightmap": "Outline_Lightmap",
                "face_shadow": "Face_Shadow",
                "facemap": "Face_Lightmap",
            },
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
