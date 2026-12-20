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
    assert "Props" in DEFAULT_VISIBLE_BONE_COLLECTIONS
    assert "Lighting" in DEFAULT_VISIBLE_BONE_COLLECTIONS
    assert "Light Panel" not in DEFAULT_VISIBLE_BONE_COLLECTIONS
    assert RigConfig().pole_parent == 0


@pytest.mark.unit
def test_resolve_rootshapes_bone_color_groups_and_exclusions():
    from setup_wizard.rigging.widget_packs import (
        COLOR_EYE_TRACK,
        COLOR_FINGERS_MASTER,
        COLOR_FK,
        COLOR_LIMBS_L,
        COLOR_LIMBS_R,
        COLOR_ROOT,
        COLOR_TORSO,
        COLOR_TWEAKS,
        resolve_rootshapes_bone_color,
    )

    assert resolve_rootshapes_bone_color("root") == COLOR_ROOT
    assert resolve_rootshapes_bone_color("root.001") == COLOR_ROOT
    assert resolve_rootshapes_bone_color("root.002") == COLOR_ROOT
    assert resolve_rootshapes_bone_color("plate-settings") == COLOR_ROOT

    assert resolve_rootshapes_bone_color("torso") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("hips") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("chest") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("neck") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("head") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("head-controller") == COLOR_TORSO
    assert resolve_rootshapes_bone_color("breast.L") == COLOR_TORSO

    assert resolve_rootshapes_bone_color("foot_ik.L") == COLOR_LIMBS_L
    assert resolve_rootshapes_bone_color("hand_ik.L") == COLOR_LIMBS_L
    assert resolve_rootshapes_bone_color("thigh_parent.L") == COLOR_LIMBS_L
    assert resolve_rootshapes_bone_color("upper_arm_ik_target.L") == COLOR_LIMBS_L
    assert resolve_rootshapes_bone_color("VIS-thigh_ik_target.L") == COLOR_LIMBS_L
    assert resolve_rootshapes_bone_color("shin_tweak-pin.L") == COLOR_LIMBS_L

    assert resolve_rootshapes_bone_color("foot_ik.R") == COLOR_LIMBS_R
    assert resolve_rootshapes_bone_color("hand_ik.R") == COLOR_LIMBS_R
    assert resolve_rootshapes_bone_color("thigh_parent.R") == COLOR_LIMBS_R
    assert resolve_rootshapes_bone_color("upper_arm_ik_target.R") == COLOR_LIMBS_R
    assert resolve_rootshapes_bone_color("VIS-upper_arm_ik_target.R") == COLOR_LIMBS_R
    assert resolve_rootshapes_bone_color("forearm_tweak-pin.R") == COLOR_LIMBS_R

    assert resolve_rootshapes_bone_color("f_index.01_master.L") == COLOR_FINGERS_MASTER
    assert resolve_rootshapes_bone_color("thumb.01_ik.R") == COLOR_FINGERS_MASTER
    assert resolve_rootshapes_bone_color("palm.L") == COLOR_FINGERS_MASTER

    assert resolve_rootshapes_bone_color("upper_arm_fk.L") == COLOR_FK
    assert resolve_rootshapes_bone_color("toe_fk.R") == COLOR_FK
    assert resolve_rootshapes_bone_color("f_middle.02.L") == COLOR_FK

    assert resolve_rootshapes_bone_color("spine_fk.001") == COLOR_TWEAKS
    assert resolve_rootshapes_bone_color("forearm_tweak.L") == COLOR_TWEAKS
    assert resolve_rootshapes_bone_color("tweak_spine.002") == COLOR_TWEAKS

    assert resolve_rootshapes_bone_color("eyetrack") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("eyetrack_L") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("eyetrack_R") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("CTRL-Eye_Master") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("CTRL-Eye.L") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("CTRL-Eye.R") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("Eye-Track-Master") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("Eye-Scale-Control.L") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("Eye-Scale-Control.R") == COLOR_EYE_TRACK
    assert resolve_rootshapes_bone_color("Eyes") == COLOR_EYE_TRACK

    # Must NEVER touch WuWa/SP/Isaac/ZZZ face controls or secondary physics bones
    for excluded in ("EyeTracker", "Eye.L", "Eye.R", "CTRL-SP_Mouth_Pad", "LABEL-Eye", "FacePanel-Root", "Hair_01", "Skirt_01"):
        assert resolve_rootshapes_bone_color(excluded) is None, f"Should not color {excluded}"


@pytest.mark.unit
def test_apply_collection_visibility_face_aliases():
    from types import SimpleNamespace
    from setup_wizard.rigging.config import apply_collection_visibility

    colls = [
        SimpleNamespace(name="Face", is_visible=False),
        SimpleNamespace(name="Face (Primary)", is_visible=False),
        SimpleNamespace(name="Face (Secondary)", is_visible=False),
        SimpleNamespace(name="Hair", is_visible=True),
    ]
    rig = SimpleNamespace(data=SimpleNamespace(collections=colls))
    apply_collection_visibility(rig, ("Face",))
    state = {c.name: c.is_visible for c in colls}
    assert state["Face"] is True
    assert state["Face (Primary)"] is True
    assert state["Face (Secondary)"] is False
    assert state["Hair"] is False

    apply_collection_visibility(rig, ("Face", "Face (Detail)"))
    state = {c.name: c.is_visible for c in colls}
    assert state["Face (Primary)"] is True
    assert state["Face (Secondary)"] is True


@pytest.mark.unit
def test_apply_rig_config_sets_plate_settings_follow_and_head_tracker():
    from types import SimpleNamespace
    from setup_wizard.rigging.config import apply_rig_config_to_armature

    plate = {
        "Toggle Shoulder Constraints": 1.0,
        "Head Follow": 1.0,
        "Neck Follow": 1.0,
        "Use Head Controller": 0.0,
    }
    rig = SimpleNamespace(
        type="ARMATURE",
        data=SimpleNamespace(collections=[], get=lambda k, d=None: d),
        pose=SimpleNamespace(bones={"plate-settings": plate}),
    )
    cfg = RigConfig(
        enable_auto_shoulders=False,
        head_follow_default=0.25,
        neck_follow_default=0.5,
        use_head_tracker=True,
        default_visible_collections=(),
    )
    apply_rig_config_to_armature(rig, cfg, game_id="GENSHIN_IMPACT")
    assert plate["Toggle Shoulder Constraints"] == 0.0
    assert abs(plate["Head Follow"] - 0.25) < 1e-6
    assert abs(plate["Neck Follow"] - 0.5) < 1e-6
    assert plate["Use Head Controller"] == 1.0
