"""Unit tests for api.face_rig catalog, compatibility check, and custom engines."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.rigging.face.specs import (
    FaceRigEngineSpec,
    FaceRigShapeKeySpec,
    check_shapekey_compatibility,
)


def test_builtin_face_rig_engines_are_registered_and_immutable():
    hub = sw_api.reset_registry_hub()
    register_builtin_definitions(hub=hub)

    engines = {e.id for e in sw_api.face_rig.list_engines(hub=hub)}
    assert {
        "wuwa_on_model",
        "isaac_3d",
        "shape_keys_panel",
        "zzz_facerig",
        "genshin_face_plate",
    }.issubset(engines)

    wuwa = sw_api.face_rig.get_spec("wuwa_on_model", hub=hub)
    assert wuwa is not None
    assert any(sk.canonical_name == "E_Close" and sk.required for sk in wuwa.shapekeys)
    assert any(sk.canonical_name == "Pupil_Scale" for sk in wuwa.shapekeys)

    panel = sw_api.face_rig.get_spec("shape_keys_panel", hub=hub)
    assert panel.supports_arbitrary_shapekeys is True

    with pytest.raises(sw_api.BuiltInOverwriteError):
        sw_api.register_face_rig_engine(
            FaceRigEngineSpec(id="wuwa_on_model", display_name="Hijack"),
            extension_id="evil_ext",
            hub=hub,
        )


def test_check_shapekey_compatibility_with_aliases_and_remapping():
    hub = sw_api.reset_registry_hub()
    register_builtin_definitions(hub=hub)

    spec = sw_api.face_rig.get_spec("wuwa_on_model", hub=hub)
    report = check_shapekey_compatibility(
        ["Basis", "Custom_Blink", "Mouth_A01", "B_Anger"],
        spec,
        shapekey_map={"E_Close": "Custom_Blink"},
    )
    assert report["missing_required"] == []
    assert "E_Close" in report["matched"]
    assert report["resolved_map"]["E_Close"] == "Custom_Blink"
    assert report["resolved_map"]["Aa"] == "Mouth_A01"
    assert report["coverage_pct"] > 0.0

    # shape_keys_panel supports arbitrary keys
    panel_report = sw_api.face_rig.check_mesh_compatibility(
        ["Basis", "MyCustomSmile", "MyWeirdBlink"],
        "shape_keys_panel",
        hub=hub,
    )
    assert panel_report["supports_arbitrary_shapekeys"] is True
    assert panel_report["missing_required"] == []
    assert panel_report["coverage_pct"] == 100.0


def test_extension_can_register_and_unregister_custom_face_rig_engine():
    hub = sw_api.reset_registry_hub()
    register_builtin_definitions(hub=hub)
    scope = sw_api.scoped("custom_face_ext", hub=hub)

    custom_spec = FaceRigEngineSpec(
        id="my_custom_face",
        display_name="My Custom Face Rig",
        games=("MY_GAME",),
        shapekeys=(FaceRigShapeKeySpec("Smile", "expression", required=True),),
        builder=lambda **_kwargs: True,
    )
    scope.register_face_rig_engine(custom_spec)
    assert sw_api.face_rig.get_spec("my_custom_face", hub=hub) is custom_spec
    assert sw_api.face_rig.build(None, None, "my_custom_face", hub=hub) is True

    removed = scope.unregister_all()
    assert removed.get("face_rig_engines") == 1
    assert sw_api.face_rig.get_spec("my_custom_face", hub=hub) is None


def test_isaac_3d_bone_roles_and_bone_map_resolution():
    roles = sw_api.face_rig.list_isaac_bone_roles()
    assert roles["eye_l"] == "eye_L"
    assert roles["eye_r"] == "eye_R"
    assert roles["jaw"] == "JawdnEnd_M"
    assert roles["lip_upper_m"] == "lipUpper_M"
    assert len(roles) >= 30

    resolved = sw_api.face_rig.resolve_isaac_bone_map(
        {
            "eye_l": "MyEye_L",
            "JAW": "MyJaw",
            "eyebrow_in_r": "BrowIn_R",
            "UpTeeth": "CustomTeethUp",  # exact Isaac bone name passthrough
        }
    )
    assert resolved == {
        "eye_L": "MyEye_L",
        "JawdnEnd_M": "MyJaw",
        "eyebrow_Inn_R": "BrowIn_R",
        "UpTeeth": "CustomTeethUp",
    }
