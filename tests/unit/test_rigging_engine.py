"""Pure-Python unit tests for HumanoidRigPipeline, face-rig sharing matrix, and analytical perf helpers."""

from __future__ import annotations

import pytest

from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import (
    DEFAULT_VISIBLE_BONE_COLLECTIONS,
    RigConfig,
    RigProfileSpec,
)
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.rigging.face.engines import resolve_face_rig_engine
from setup_wizard.rigging.humanoid_pipeline import (
    DirectRigifyMetarigBuilder,
    ExpyKitMetarigBuilder,
    HumanoidRigPipeline,
)
from setup_wizard.rigging.perf_helpers import compute_finger_curl_sign_analytical


@pytest.mark.unit
def test_analytical_finger_curl_sign_requires_zero_depsgraph_updates():
    # Finger pointing along +Y, X axis along +X, palm normal along +Z:
    # cross((1,0,0), (0,1,0)) = (0,0,1) -> dot with (0,0,1) = +1
    s_pos = compute_finger_curl_sign_analytical(
        master_head=(0, 0, 0),
        master_tail=(0, 0.1, 0),
        master_x_axis=(1, 0, 0),
        child_head=(0, 0.1, 0),
        child_tail=(0, 0.2, 0),
        palm_normal=(0, 0, 1),
    )
    assert s_pos == 1.0

    # Flipping palm normal flips sign deterministically
    s_neg = compute_finger_curl_sign_analytical(
        master_head=(0, 0, 0),
        master_tail=(0, 0.1, 0),
        master_x_axis=(1, 0, 0),
        child_head=(0, 0.1, 0),
        child_tail=(0, 0.2, 0),
        palm_normal=(0, 0, -1),
    )
    assert s_neg == -1.0


@pytest.mark.unit
def test_face_rig_sharing_matrix_matches_confirmed_design():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    assert resolve_face_rig_engine("GENSHIN_IMPACT", hub=hub) == "genshin_face_plate"
    assert resolve_face_rig_engine("MILASTRA_WONDERLAND", hub=hub) == "genshin_face_plate"
    assert resolve_face_rig_engine("HONKAI_STAR_RAIL", hub=hub) == "isaac_3d"
    assert resolve_face_rig_engine("ARKNIGHTS_ENDFIELD", hub=hub) == "isaac_3d"
    assert resolve_face_rig_engine("HONKAI_NEXUS_ANIMA", hub=hub) == "isaac_3d"
    assert resolve_face_rig_engine("NEVERNESS_TO_EVERNESS", hub=hub) == "shape_keys_panel"
    assert resolve_face_rig_engine("SILVER_PALACE", hub=hub) == "shape_keys_panel"
    assert resolve_face_rig_engine("WUTHERING_WAVES", hub=hub) == "wuwa_on_model"
    assert resolve_face_rig_engine("HONKAI_IMPACT_3RD", hub=hub) == "wuwa_on_model"
    assert resolve_face_rig_engine("PUNISHING_GRAY_RAVEN", hub=hub) == "wuwa_on_model"
    assert resolve_face_rig_engine("ZENLESS_ZONE_ZERO", hub=hub) == "zzz_facerig"


@pytest.mark.unit
def test_humanoid_pipeline_supports_both_metarig_strategies():
    profile = RigProfileSpec(id="p", game_id="G", display_name="P", metarig_builder="expy_kit")
    cfg = RigConfig(use_arm_ik_poles=True, set_up_lighting_panel=True)

    res_expy = HumanoidRigPipeline(
        profile,
        cfg,
        metarig_builder=ExpyKitMetarigBuilder(converter=lambda ctx, p: "rig_expy"),
        apply_config=lambda rig, c: {"limb_props": 4},
    ).run({})
    assert res_expy.ok is True
    assert "build_metarig:expy_kit" in res_expy.stages_run
    assert res_expy.config_counts == {"limb_props": 4}

    res_direct = HumanoidRigPipeline(
        profile,
        cfg,
        metarig_builder=DirectRigifyMetarigBuilder(builder=lambda ctx, p: "rig_direct"),
    ).run({})
    assert res_direct.ok is True
    assert "build_metarig:direct_rigify" in res_direct.stages_run


@pytest.mark.unit
def test_default_visible_collections_uses_canonical_torso_ik():
    assert "Torso (IK)" in DEFAULT_VISIBLE_BONE_COLLECTIONS
    assert "Face" in DEFAULT_VISIBLE_BONE_COLLECTIONS
    assert "Root" in DEFAULT_VISIBLE_BONE_COLLECTIONS
