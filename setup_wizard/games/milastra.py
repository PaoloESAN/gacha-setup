"""Built-in game plugin: Milastra Wonderland (reuses Genshin Impact shaders & rig)."""

from setup_wizard import api as sw_api
from setup_wizard.api.types import GameDefinition


def register(hub=None) -> None:
    sw_api.register_game(
        GameDefinition(
            id="MILASTRA_WONDERLAND",
            display_name="Milastra Wonderland",
            short_name="milastra",
            category="Hoyoverse",
            wizard_operator="milastra_wonderland.setup_wizard_ui",
            model_formats=("modular_fbx",),
            default_shader_id="gi_primotoon_v4",
            rig_profile_id="gi_humanoid",
            face_rig_profile_id="genshin_face_plate",
            compositor_mode="genshin",
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
