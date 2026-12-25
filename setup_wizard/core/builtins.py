"""Registration of the default WidgetPack and all 11 built-in game plugins."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import UtilityActionSpec, WidgetPackSpec
from setup_wizard.games import register_all_builtin_games

SETUP_WIZARD_ROOT = Path(__file__).resolve().parents[1]
ROOT_SHAPE_BLEND = SETUP_WIZARD_ROOT / "character_rig_setup" / "RootShape.blend"


def _supports_eye_through_hair() -> bool:
    try:
        from setup_wizard.utilities.eye_through_hair import supports_eye_through_hair
        return bool(supports_eye_through_hair())
    except Exception:
        return True


def register_builtin_definitions(hub: Optional[RegistryHub] = None) -> RegistryHub:
    """Idempotently register the default Genshin WidgetPack, built-in utilities, and all 11 built-in games."""
    target = hub or get_registry_hub()

    # Unified default bone shapes: RootShapes (By Llama) for all humanoid rigs.
    sw_api.register_widget_pack(
        WidgetPackSpec(
            id="default_genshin",
            display_name="Default (by Llama)",
            source_type="blend",
            blend_path=str(ROOT_SHAPE_BLEND),
            role_map={
                "root": "root plate",
                "root_mid": "root plate.001",
                "root_inner": "root plate.002",
                "torso": "pelvis2",
                "hips": "hips",
                "chest": "chest",
                "neck": "neck",
                "head": "neck",
                "foot_ik": "foot1",
                "hand_ik": "hand",
                "head_controller": "head-control-shape",
                "settings": "setting-circle",
            },
            builtin=True,
        ),
        extension_id="builtin",
        hub=target,
    )

    builtin_utilities = (
        UtilityActionSpec(
            id="jideeh_camera",
            display_name="Jideeh's Camera",
            operator="setup_wizard.create_camera_pro",
            icon="CAMERA_DATA",
            doc_url="https://gacha-setup.pages.dev/utilities/#jideehs-camera",
            order=10,
            builtin=True,
        ),
        UtilityActionSpec(
            id="eye_through_hair",
            display_name="Eye Through Hair",
            operator="setup_wizard.eye_through_hair",
            icon="HIDE_OFF",
            doc_url="https://gacha-setup.pages.dev/utilities/#eye-through-hair",
            order=20,
            availability_checker=_supports_eye_through_hair,
            builtin=True,
        ),
        UtilityActionSpec(
            id="hair_shadows",
            display_name="Hair Shadows",
            operator="setup_wizard.hair_shadows",
            icon="SHADING_RENDERED",
            doc_url="https://gacha-setup.pages.dev/utilities/#hair-shadows",
            order=30,
            availability_checker=_supports_eye_through_hair,
            builtin=True,
        ),
        UtilityActionSpec(
            id="apply_vmd",
            display_name="Apply VMD Motion",
            operator="setup_wizard.apply_vmd",
            icon="ACTION",
            doc_url="https://gacha-setup.pages.dev/utilities/#apply-vmd-motion",
            order=40,
            min_blender_version=(4, 2, 0),
            builtin=True,
        ),
    )
    for util_spec in builtin_utilities:
        sw_api.register_utility(util_spec, extension_id="builtin", hub=target)

    from setup_wizard.rigging.face.specs import BUILTIN_FACE_RIG_SPECS

    for face_spec in BUILTIN_FACE_RIG_SPECS:
        sw_api.register_face_rig_engine(face_spec, extension_id="builtin", hub=target)

    register_all_builtin_games(hub=target)
    return target
