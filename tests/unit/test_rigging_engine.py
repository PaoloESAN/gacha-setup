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


@pytest.mark.unit
def test_resolve_bip001_map_handles_delimiters_and_dynamic_thumbs():
    from setup_wizard.rigging.bone_maps import SP_UE5_TO_BIP001_MAP, resolve_bip001_map

    # Standard Bip001 (underscored and spaced)
    std = resolve_bip001_map(["Bip001_L_Finger0", "Bip001 L Finger0", "Bip001_Pelvis"])
    assert std["Bip001_L_Finger0"] == "thumb.01.L"
    assert std["Bip001 L Finger0"] == "thumb.01.L"
    assert std["Bip001_Pelvis"] == "spine"

    # With DEF- prefix
    std_def = resolve_bip001_map(["Bip001 L Finger0", "Bip001 R UpperArm"], prefix="DEF-")
    assert std_def["Bip001 L Finger0"] == "DEF-thumb.01.L"
    assert std_def["Bip001 R UpperArm"] == "DEF-upper_arm.R"

    # Sparkle 1-based Finger5 -> thumb when Finger0 is absent
    sparkle = resolve_bip001_map(["Bip001 L Finger5", "Bip001 L Finger51", "Bip001 L Finger1"], prefix="DEF-")
    assert sparkle["Bip001 L Finger5"] == "DEF-thumb.01.L"
    assert sparkle["Bip001 L Finger51"] == "DEF-thumb.02.L"
    assert sparkle["Bip001 L Finger1"] == "DEF-f_index.01.L"

    # Bronya HoTr Finger6 -> thumb when Finger0 is absent (tip is Finger0Nub)
    bronya = resolve_bip001_map(["Bip001 L Finger6", "Bip001 L Finger62", "Bip001 L Finger0Nub"], prefix="DEF-")
    assert bronya["Bip001 L Finger6"] == "DEF-thumb.01.L"
    assert bronya["Bip001 L Finger62"] == "DEF-thumb.03.L"

    # SP UE5 Mannequin table covers all core bones
    assert len(SP_UE5_TO_BIP001_MAP) >= 54
    for key in ("pelvis", "thumb_01_l", "eyeBall_l", "chest_1_l"):
        assert key in SP_UE5_TO_BIP001_MAP


@pytest.mark.unit
def test_bip001_rig_profiles_and_thin_wrappers():
    import math
    from dataclasses import FrozenInstanceError
    from pathlib import Path
    from setup_wizard.rigging import (
        Bip001RigProfile,
        HI3_RIG_PROFILE,
        HNA_RIG_PROFILE,
        HSR_RIG_PROFILE,
        PGR_RIG_PROFILE,
    )

    assert isinstance(HI3_RIG_PROFILE, Bip001RigProfile)
    assert isinstance(HNA_RIG_PROFILE, Bip001RigProfile)
    assert isinstance(HSR_RIG_PROFILE, Bip001RigProfile)
    assert isinstance(PGR_RIG_PROFILE, Bip001RigProfile)

    with pytest.raises(FrozenInstanceError):
        HSR_RIG_PROFILE.enable_sam_mirror = False  # type: ignore[misc]

    # HNA profile invariants
    assert HNA_RIG_PROFILE.game_tag == "HONKAI_NEXUS_ANIMA"
    assert HNA_RIG_PROFILE.bip_norm_mode == "space"
    assert HNA_RIG_PROFILE.map_limb_helpers_to_def001 is True
    assert HNA_RIG_PROFILE.reset_hand_ik_euler_after_rename is True
    assert HNA_RIG_PROFILE.rotate_final_hand_ik_widget_x is True
    assert HNA_RIG_PROFILE.breast_widget_mode == "none"

    # HSR profile invariants
    assert HSR_RIG_PROFILE.game_tag == "HONKAI_STAR_RAIL"
    assert HSR_RIG_PROFILE.bip_norm_mode == "prefix_space"
    assert HSR_RIG_PROFILE.enable_sam_mirror is True
    assert HSR_RIG_PROFILE.map_limb_helpers_to_def001 is False
    assert HSR_RIG_PROFILE.align_metarig_hands_and_fingers is True
    assert HSR_RIG_PROFILE.add_rim_lighting_bones is True
    assert HSR_RIG_PROFILE.breast_widget_mode == "surface_clearance"
    assert HSR_RIG_PROFILE.run_hsr_post_passes is True

    # PGR profile invariants
    assert PGR_RIG_PROFILE.game_tag == "PUNISHING_GRAY_RAVEN"
    assert PGR_RIG_PROFILE.bip_norm_mode == "prefix"
    assert PGR_RIG_PROFILE.unparent_miniature_empty is True
    assert PGR_RIG_PROFILE.symmetrize_l_r_physics_bones is False
    assert PGR_RIG_PROFILE.reparent_orphan_physics_bones is True
    assert PGR_RIG_PROFILE.retarget_meshes_after_join is True
    assert PGR_RIG_PROFILE.post_rigify_finger_roll_offset == 0.0
    assert PGR_RIG_PROFILE.breast_widget_mode == "tail_offset"
    assert PGR_RIG_PROFILE.run_pgr_visual_widgets is True
    assert ("OppeinBoneL01", "DEF-breast.L") in PGR_RIG_PROFILE.extra_bone_map

    # HI3 profile invariants
    assert HI3_RIG_PROFILE.game_tag == "HONKAI_IMPACT_3RD"
    assert HI3_RIG_PROFILE.bip_norm_mode == "prefix"
    assert HI3_RIG_PROFILE.dynamic_thumb_mapping is True
    assert HI3_RIG_PROFILE.validate_eye_bone_deformation is True
    assert HI3_RIG_PROFILE.use_hi3_foot_toe_geometry is True
    assert HI3_RIG_PROFILE.preserve_auxiliary_bones_mode is True
    assert HI3_RIG_PROFILE.symmetrize_l_r_physics_bones is False
    assert HI3_RIG_PROFILE.use_hi3_eye_rig is True
    assert HI3_RIG_PROFILE.run_hi3_hooks is True

    # Regression guard: the 4 wrappers must stay thin
    rig_dir = Path(__file__).resolve().parents[2] / "setup_wizard" / "character_rig_setup"
    for fname in ("hi3_rig_script.py", "hna_rig_script.py", "hsr_rig_script.py", "pgr_rig_script.py"):
        line_count = len((rig_dir / fname).read_text(encoding="utf-8").splitlines())
        assert line_count < 120, f"{fname} grew to {line_count} lines; keep game logic in bip001_rigify_core.py"


@pytest.mark.unit
def test_post_rigify_passes_contracts_and_no_local_duplicates():
    import ast
    from pathlib import Path
    from setup_wizard.rigging.post_rigify_passes import (
        COLORWHEEL_OBJECT_NAMES,
        DEFAULT_CHILD_OF_BONES,
        GI_FACE_PLATE_BONE_NAMES,
        STANDARD_RENAME_BONES_LIST,
        build_standard_rig_ui_splices,
    )

    assert len(STANDARD_RENAME_BONES_LIST) == 24
    assert ("root-outer", "root") in STANDARD_RENAME_BONES_LIST
    assert ("hand-ik-L", "hand_ik.L") in STANDARD_RENAME_BONES_LIST
    assert len(COLORWHEEL_OBJECT_NAMES) == 8
    assert len(DEFAULT_CHILD_OF_BONES) == 6
    assert "Plate" in GI_FACE_PLATE_BONE_NAMES
    assert "Mouth-Control" in GI_FACE_PLATE_BONE_NAMES

    std_splices = build_standard_rig_ui_splices("abc123", split_factor=0.55, settings_mode="standard")
    assert len(std_splices) == 15
    assert any("Adjust Pupil Distance" in s["text"] for s in std_splices)

    gi_splices = build_standard_rig_ui_splices("xyz789", split_factor=0.75, settings_mode="genshin")
    assert len(gi_splices) == 15
    assert any("Toggle Eyelid Constraints" in s["text"] for s in gi_splices)
    assert any("split(factor=0.75" in s["text"] for s in gi_splices)

    forbidden_defs = {
        "bone_to_layer",
        "drive_visibility_with_prop",
        "searchForLayerCollection",
        "disable_collection",
        "move_collection_into_collection",
    }
    repo_root = Path(__file__).resolve().parents[2]
    checked_files = [
        repo_root / "setup_wizard" / "rigging" / "bip001_rigify_core.py",
        repo_root / "setup_wizard" / "character_rig_setup" / "zzz_rig_script.py",
        repo_root / "setup_wizard" / "character_rig_setup" / "npc_rig_script.py",
        repo_root / "setup_wizard" / "character_rig_setup" / "rig_script.py",
    ]
    for path in checked_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found = sorted(
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name in forbidden_defs
        )
        assert not found, f"{path.name} locally re-defines shared post-rigify helpers: {found}"


@pytest.mark.unit
def test_direct_metarig_maps_and_no_expykit_required():
    import ast
    from pathlib import Path
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.core.builtins import register_builtin_definitions
    from setup_wizard.rigging import (
        RIGIFY_FACE_BONES,
        RIGIFY_METARIG_TO_DEFORM_MAP,
        convert_bone_names_to_rigify_deform,
        extract_direct_rigify_metarig,
    )

    assert callable(convert_bone_names_to_rigify_deform)
    assert callable(extract_direct_rigify_metarig)
    assert len(RIGIFY_METARIG_TO_DEFORM_MAP) >= 50
    for expected in ("spine", "spine.006", "upper_arm.L", "hand.R", "thigh.L", "foot.R", "thumb.01.L", "f_pinky.03.R", "jaw"):
        assert expected in RIGIFY_METARIG_TO_DEFORM_MAP
        assert RIGIFY_METARIG_TO_DEFORM_MAP[expected] == f"DEF-{expected}"

    assert isinstance(RIGIFY_FACE_BONES, tuple)
    assert len(RIGIFY_FACE_BONES) >= 85
    assert "eye.L" in RIGIFY_FACE_BONES and "jaw" in RIGIFY_FACE_BONES

    # Ensure zero top-level bpy / mathutils imports in direct_metarig.py
    dm_path = Path(__file__).resolve().parents[2] / "setup_wizard" / "rigging" / "direct_metarig.py"
    tree = ast.parse(dm_path.read_text(encoding="utf-8"), filename=str(dm_path))
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert not any(a.name in ("bpy", "mathutils") or a.name.startswith(("bpy.", "mathutils.")) for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert not (mod in ("bpy", "mathutils") or mod.startswith(("bpy.", "mathutils.")))

    # All built-in humanoid RigProfileSpecs now declare direct_rigify
    hub = RegistryHub()
    register_builtin_definitions(hub)
    humanoid_profiles = [p for p in hub.rig_profiles.values() if p.engine == "humanoid"]
    assert len(humanoid_profiles) >= 9
    for prof in humanoid_profiles:
        assert prof.metarig_builder == "direct_rigify", f"{prof.id} still uses {prof.metarig_builder}"


@pytest.mark.unit
def test_unified_finger_rig_module_and_palm_frame_invariance():
    import math
    from setup_wizard.rigging.finger_rig import (
        FINGER_DIGITS,
        FOUR_FINGERS,
        align_metarig_fingers_uniform,
        compute_hand_palm_frame,
        setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
    )

    assert len(FINGER_DIGITS) == 5 and len(FOUR_FINGERS) == 4
    assert align_metarig_fingers_uniform(None) == 0
    assert setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips(None) == 0

    palm_l, thumb_l = compute_hand_palm_frame(
        ".L",
        [(0.6, 0.0, -0.8), (0.6, 0.0, -0.8), (0.6, 0.0, -0.8), (0.6, 0.0, -0.8)],
        (0.0, 1.0, 0.0),
    )
    assert palm_l is not None and thumb_l is not None
    assert abs(math.sqrt(sum(c * c for c in palm_l)) - 1.0) < 1e-6
    assert abs(math.sqrt(sum(c * c for c in thumb_l)) - 1.0) < 1e-6
    assert palm_l[0] < -0.7 and palm_l[2] < -0.5

    palm_r, thumb_r = compute_hand_palm_frame(
        ".R",
        [(-0.6, 0.0, -0.8), (-0.6, 0.0, -0.8)],
        (0.0, 1.0, 0.0),
    )
    assert palm_r is not None and thumb_r is not None
    assert palm_r[0] > 0.7 and palm_r[2] < -0.5
    assert abs(palm_r[0] + palm_l[0]) < 1e-6
    assert abs(palm_r[2] - palm_l[2]) < 1e-6


@pytest.mark.unit
def test_widget_pack_sw_wgt_auto_detection_and_api_roles():
    from setup_wizard import api as sw_api
    from setup_wizard.rigging.widget_packs import (
        STANDARD_WIDGET_PREFIX,
        resolve_widget_pack_object_map,
    )

    info = sw_api.rig.list_widget_roles()
    assert info["prefix"] == STANDARD_WIDGET_PREFIX == "SW_WGT_"
    assert "root" in info["roles"] and "hand_ik" in info["roles"] and "foot_ik" in info["roles"]

    available = [
        "SW_WGT_root",
        "SW_WGT_Hand_IK",
        "SW_WGT_upper_arm_fk.L",
        "CustomFootShape",
        "UnrelatedMesh",
    ]
    # Explicit role_map wins over SW_WGT_<role> auto-detection
    resolved = resolve_widget_pack_object_map(
        available,
        role_map={"root": "OverrideRoot", "foot_ik": "CustomFootShape"},
    )
    assert resolved["root"] == "OverrideRoot"
    assert resolved["foot_ik"] == "CustomFootShape"
    assert resolved["hand_ik"] == "SW_WGT_Hand_IK"
    assert resolved["upper_arm_fk.L"] == "SW_WGT_upper_arm_fk.L"
    assert "UnrelatedMesh" not in resolved


@pytest.mark.unit
def test_rig_modifier_pre_metarig_post_and_pipeline():
    from types import SimpleNamespace
    from setup_wizard import api as sw_api
    from setup_wizard.rigging.humanoid_pipeline import HumanoidRigPipeline
    from setup_wizard.rigging.modifiers import fire_metarig_modifiers, run_rig_modifiers

    hub = sw_api.RegistryHub()
    calls = []

    sc1 = sw_api.scoped("ext_rm_1", hub=hub)
    sc2 = sw_api.scoped("ext_rm_2", hub=hub)
    sc_other = sw_api.scoped("ext_rm_other", hub=hub)

    sc1.register_rig_modifier(
        sw_api.RigModifierSpec(
            id="rm_second",
            display_name="Second",
            game_ids=("GENSHIN_IMPACT",),
            order=20,
            on_before_rig=lambda arm, ctx: calls.append(("before", "second")),
            on_metarig=lambda arm, ctx: calls.append(("metarig", "second")),
            on_after_rig=lambda arm, ctx: calls.append(("after", "second")),
        )
    )
    sc2.register_rig_modifier(
        sw_api.RigModifierSpec(
            id="rm_first_and_boom",
            display_name="First",
            order=10,
            on_before_rig=lambda arm, ctx: calls.append(("before", "first")),
            on_metarig=lambda arm, ctx: (_ for _ in ()).throw(RuntimeError("boom")),
            on_after_rig=lambda arm, ctx: calls.append(("after", "first")),
        )
    )
    sc_other.register_rig_modifier(
        sw_api.RigModifierSpec(
            id="rm_hsr_only",
            display_name="HSR Only",
            game_ids=("HONKAI_STAR_RAIL",),
            order=1,
            on_before_rig=lambda arm, ctx: calls.append(("before", "hsr")),
        )
    )

    arm = SimpleNamespace(name="Hero")
    ctx = SimpleNamespace(scene={"_gacha_rigging_game_id": "GENSHIN_IMPACT"})

    assert run_rig_modifiers("before_rig", "GENSHIN_IMPACT", arm, ctx, hub=hub) == 2
    assert fire_metarig_modifiers(arm, ctx, hub=hub) == 1  # boom isolated, second still runs
    assert run_rig_modifiers("after_rig", "GENSHIN_IMPACT", arm, ctx, hub=hub) == 2

    assert calls == [
        ("before", "first"),
        ("before", "second"),
        ("metarig", "second"),
        ("after", "first"),
        ("after", "second"),
    ]

    # Pipeline fires all 3 stages cleanly
    calls.clear()
    sc1.unregister_all()
    sc_pipe = sw_api.scoped("ext_pipe", hub=hub)
    sc_pipe.register_rig_modifier(
        sw_api.RigModifierSpec(
            id="rm_pipe",
            display_name="Pipe",
            game_ids=("GENSHIN_IMPACT",),
            on_before_rig=lambda a, c: calls.append("pre"),
            on_metarig=lambda a, c: calls.append("mid"),
            on_after_rig=lambda a, c: calls.append("post"),
        )
    )
    # Test directly with global hub-agnostic run_rig_modifiers already verified; unregister cleans up
    assert sc_pipe.unregister_all().get("rig_modifiers") == 1
    assert sc2.unregister_all().get("rig_modifiers") == 1
    assert hub.rig_modifiers_for_game("GENSHIN_IMPACT") == [hub.rig_modifiers.get("rm_hsr_only")] or len(
        hub.rig_modifiers_for_game("GENSHIN_IMPACT")
    ) == 0

    # Verify HumanoidRigPipeline fires all 3 stages (before_rig -> metarig -> after_rig)
    pipe_calls = []
    pipe_sc = sw_api.scoped("ext_pipe_global")
    pipe_sc.register_rig_modifier(
        sw_api.RigModifierSpec(
            id="rm_pipe_global",
            display_name="Pipe Global",
            game_ids=("GENSHIN_IMPACT",),
            on_before_rig=lambda a, c: pipe_calls.append(("pre", a.name)),
            on_metarig=lambda a, c: pipe_calls.append(("metarig", a.name)),
            on_after_rig=lambda a, c: pipe_calls.append(("post", a.name)),
        )
    )
    try:
        fake_builder = SimpleNamespace(
            strategy_id="fake",
            build_metarig=lambda c, p: SimpleNamespace(name="Meta"),
        )
        pipe = HumanoidRigPipeline(
            profile=sw_api.RigProfileSpec(id="p", game_id="GENSHIN_IMPACT", display_name="P"),
            rig_config=sw_api.RigConfig(),
            metarig_builder=fake_builder,
            rigify_generate=lambda c, m: SimpleNamespace(name="GenRig"),
        )
        res = pipe.run(SimpleNamespace(game_id="GENSHIN_IMPACT", armature=arm, blender_context=ctx))
        assert res.ok is True
        assert pipe_calls == [("pre", "Hero"), ("metarig", "Meta"), ("post", "GenRig")]
    finally:
        pipe_sc.unregister_all()


@pytest.mark.unit
def test_generic_armature_name_resolves_from_folder_across_rig_scripts():
    import ast
    from pathlib import Path
    from types import SimpleNamespace
    import sys

    repo_root = Path(__file__).resolve().parents[2]
    for rel_path in (
        "setup_wizard/character_rig_setup/rig_script.py",
        "setup_wizard/character_rig_setup/zzz_rig_script.py",
    ):
        text = (repo_root / rel_path).read_text(encoding="utf-8")
        assert "resolve_rig_character_name(" in text, f"{rel_path} must use resolve_rig_character_name"
        tree = ast.parse(text, filename=rel_path)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "extract_clean_character_name"
            ):
                pytest.fail(f"{rel_path} still calls extract_clean_character_name directly at line {node.lineno}")

    # Verify pure-Python resolution logic with a fake bpy module
    fake_scene = {"setup_wizard_imported_model_dir": r"d:\arreglos\chars\genshin\Mitya"}
    fake_bpy = SimpleNamespace(
        context=SimpleNamespace(scene=fake_scene),
        data=SimpleNamespace(objects={}),
    )
    prev_bpy = sys.modules.get("bpy")
    prev_mu = sys.modules.get("mathutils")
    prev_au = sys.modules.get("addon_utils")
    prev_mod = sys.modules.pop("setup_wizard.character_rig_setup.rig_ui_utils", None)
    sys.modules["bpy"] = fake_bpy
    sys.modules["mathutils"] = SimpleNamespace()
    sys.modules["addon_utils"] = SimpleNamespace()
    try:
        from setup_wizard.character_rig_setup.rig_ui_utils import resolve_rig_character_name

        assert resolve_rig_character_name("Armature") == "Mitya"
        assert resolve_rig_character_name("Avatar_Boy_Catalyst_Mitya") == "Mitya"
    finally:
        if prev_bpy is None:
            sys.modules.pop("bpy", None)
        else:
            sys.modules["bpy"] = prev_bpy
        if prev_mu is None:
            sys.modules.pop("mathutils", None)
        else:
            sys.modules["mathutils"] = prev_mu
        if prev_au is None:
            sys.modules.pop("addon_utils", None)
        else:
            sys.modules["addon_utils"] = prev_au
        if prev_mod is not None:
            sys.modules["setup_wizard.character_rig_setup.rig_ui_utils"] = prev_mod
        else:
            sys.modules.pop("setup_wizard.character_rig_setup.rig_ui_utils", None)


@pytest.mark.unit
def test_ik_limb_arrows_and_heels_assigned_to_ik_collections_not_other():
    import sys
    from types import SimpleNamespace
    from setup_wizard.rigging.post_rigify_passes import assign_standard_bone_collections

    class _FakeColl:
        def __init__(self, name):
            self.name = name
            self.bones = set()

        def assign(self, bone):
            self.bones.add(bone.name)
            if self not in bone.collections:
                bone.collections.append(self)

        def unassign(self, bone):
            self.bones.discard(bone.name)
            if self in bone.collections:
                bone.collections.remove(self)

    class _FakeColls(dict):
        def __iter__(self):
            return iter(self.values())

        def new(self, name):
            c = _FakeColl(name)
            self[name] = c
            return c

        def remove(self, c):
            self.pop(c.name, None)

    class _FakeBone:
        def __init__(self, name):
            self.name = name
            self.parent = None
            self.use_deform = False
            self.collections = []

    class _FakeBones(dict):
        def __iter__(self):
            return iter(self.values())

    expected_by_coll = {
        "Torso (IK)": ["torso", "hips", "chest", "neck", "head", "breast.L", "breast.R"],
        "Arm.L (IK)": ["shoulder.L", "upper_arm_parent.L", "upper_arm_ik.L", "hand_ik.L", "upper_arm_ik_target.L"],
        "Arm.R (IK)": ["shoulder.R", "upper_arm_parent.R", "upper_arm_ik.R", "hand_ik.R", "upper_arm_ik_target.R"],
        "Arm.L (FK)": ["shoulder.L", "upper_arm_parent.L", "upper_arm_fk.L", "forearm_fk.L", "hand_fk.L"],
        "Arm.R (FK)": ["shoulder.R", "upper_arm_parent.R", "upper_arm_fk.R", "forearm_fk.R", "hand_fk.R"],
        "Leg.L (IK)": ["thigh_parent.L", "thigh_ik.L", "foot_ik.L", "foot_heel_ik.L", "foot_spin_ik.L", "toe_ik.L", "thigh_ik_target.L"],
        "Leg.R (IK)": ["thigh_parent.R", "thigh_ik.R", "foot_ik.R", "foot_heel_ik.R", "foot_spin_ik.R", "toe_ik.R", "thigh_ik_target.R"],
        "Leg.L (FK)": ["thigh_parent.L", "thigh_fk.L", "shin_fk.L", "foot_fk.L", "toe_fk.L"],
        "Leg.R (FK)": ["thigh_parent.R", "thigh_fk.R", "shin_fk.R", "foot_fk.R", "toe_fk.R"],
        "Root": ["root", "root.001", "root.002", "plate-settings"],
        "Props": ["prop.L", "prop.R"],
        "Face": ["eyetrack", "eyetrack_L", "eyetrack_R"],
        "Lighting": ["Lighting-Panel"],
    }
    expected_other = [
        "hand_tweak.L", "hand_tweak.R", "foot_tweak.L", "foot_tweak.R",
        "MCH-torso.parent", "ORG-spine", "DEF-spine",
    ]
    all_bone_names = sorted({b for group in expected_by_coll.values() for b in group} | set(expected_other))
    bones = _FakeBones({n: _FakeBone(n) for n in all_bone_names})
    colls = _FakeColls({
        name: _FakeColl(name)
        for name in (
            "Other", "Arm.L (IK)", "Arm.R (IK)", "Leg.L (IK)", "Leg.R (IK)",
            "Root", "Props", "Face", "Torso (IK)", "Torso (Tweak)", "Tweaks", "Fingers",
            "Arm.L (FK)", "Arm.R (FK)", "Leg.L (FK)", "Leg.R (FK)", "Lighting", "Hair", "Clothes",
        )
    })
    arm_obj = SimpleNamespace(data=SimpleNamespace(bones=bones, collections=colls), pose=SimpleNamespace(bones={}))

    prev_bpy = sys.modules.get("bpy")
    sys.modules["bpy"] = SimpleNamespace(
        data=SimpleNamespace(objects={}),
        context=SimpleNamespace(
            scene=SimpleNamespace(objects=[]),
            view_layer=SimpleNamespace(objects=SimpleNamespace(active=None)),
        ),
        ops=SimpleNamespace(object=SimpleNamespace(mode_set=lambda mode="OBJECT": None)),
    )
    try:
        assign_standard_bone_collections(
            arm_obj,
            is_version_4=True,
            lighting_panel_rig_obj=True,
            include_eyetrack_in_face=True,
        )
    finally:
        if prev_bpy is None:
            sys.modules.pop("bpy", None)
        else:
            sys.modules["bpy"] = prev_bpy

    for coll_name, b_list in expected_by_coll.items():
        for bname in b_list:
            assert bname in colls[coll_name].bones, f"Expected '{bname}' in '{coll_name}'"
            assert bname not in colls["Other"].bones, f"Control bone '{bname}' leaked into 'Other'"
            assert bname not in colls["Clothes"].bones, f"Control bone '{bname}' leaked into 'Clothes'"
            assert bname not in colls["Tweaks"].bones, f"Control bone '{bname}' leaked into 'Tweaks'"

    for bname in expected_other:
        assert bname in colls["Other"].bones, f"Internal bone '{bname}' missing from 'Other'"


@pytest.mark.unit
def test_reparent_shoulder_cloak_bones_to_chest():
    import sys
    from types import SimpleNamespace

    prev_bpy = sys.modules.get("bpy")
    prev_mu = sys.modules.get("mathutils")
    sys.modules["bpy"] = SimpleNamespace()
    sys.modules["mathutils"] = SimpleNamespace(Matrix=object, Vector=object)
    prev_mod = sys.modules.pop("setup_wizard.utils.auto_shoulders", None)
    try:
        from setup_wizard.utils.auto_shoulders import reparent_shoulder_cloak_bones_to_chest

        class _EditBone:
            def __init__(self, name, parent=None):
                self.name = name
                self.parent = parent
                self.use_connect = True
                self.children = []
                if parent is not None:
                    parent.children.append(self)

        class _EditBones(dict):
            def __iter__(self):
                return iter(self.values())

        chest = _EditBone("DEF-spine.003")
        sh_l = _EditBone("DEF-shoulder.L", chest)
        sh_r = _EditBone("DEF-shoulder.R", chest)
        # Pantalone draped coat root under clavicle
        clav_l = _EditBone("Bone_ClavicleA01_L", sh_l)
        _EditBone("Bone_ClothC01_L", clav_l)
        clav_r = _EditBone("Bone_ClavicleA01_R", sh_r)
        _EditBone("Bone_SleeveA01_R", clav_r)
        # Valeriy shoulder cloak roots
        cloak_r = _EditBone("Bone_CloakA01_R", sh_r)
        cloak_l = _EditBone("Bone_CloakB01_L", sh_l)
        # Pauldrons / armour pads that must stay on DEF-shoulder
        armour_l = _EditBone("Bone_ArmourA01_L", sh_l)
        pad_r = _EditBone("Bone_ShoulderA01_R", sh_r)
        # Core rigify bone that must stay on DEF-shoulder
        def_uarm = _EditBone("DEF-upper_arm.L", sh_l)

        eb = _EditBones({
            b.name: b for b in (
                chest, sh_l, sh_r, clav_l, clav_r, cloak_r, cloak_l, armour_l, pad_r, def_uarm
            )
        })
        moved = set(reparent_shoulder_cloak_bones_to_chest(eb))

        assert moved == {"Bone_ClavicleA01_L", "Bone_ClavicleA01_R", "Bone_CloakA01_R", "Bone_CloakB01_L"}
        for b in (clav_l, clav_r, cloak_r, cloak_l):
            assert b.parent is chest
            assert b.use_connect is False
        assert armour_l.parent is sh_l
        assert pad_r.parent is sh_r
        assert def_uarm.parent is sh_l
    finally:
        if prev_bpy is None:
            sys.modules.pop("bpy", None)
        else:
            sys.modules["bpy"] = prev_bpy
        if prev_mu is None:
            sys.modules.pop("mathutils", None)
        else:
            sys.modules["mathutils"] = prev_mu
        if prev_mod is not None:
            sys.modules["setup_wizard.utils.auto_shoulders"] = prev_mod
        else:
            sys.modules.pop("setup_wizard.utils.auto_shoulders", None)


@pytest.mark.unit
def test_npc_rig_mesh_collision_and_codex_pose_contracts():
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    npc_src = (repo / "setup_wizard/character_rig_setup/npc_rig_script.py").read_text(encoding="utf-8")
    coord_src = (repo / "setup_wizard/utils/genshin_scene_coordinates.py").read_text(encoding="utf-8")
    imp_src = (repo / "setup_wizard/operators/genshin_import_character_model.py").read_text(encoding="utf-8")

    assert '_existing_non_arm.name = f"{char_name}_Mesh"' in npc_src
    assert "def normalize_crooked_codex_rest_pose(" in coord_src
    assert "normalize_crooked_codex_rest_pose(" in imp_src
    assert 'object.name.lower() == "body_transparent"' in imp_src


