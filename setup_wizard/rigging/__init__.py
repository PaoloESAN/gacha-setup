"""Unified rigging engine, global RigConfig application, WidgetPacks, and perf helpers."""

from setup_wizard.rigging.bip001_rigify_core import (
    Bip001RigProfile,
    HI3_RIG_PROFILE,
    HNA_RIG_PROFILE,
    HSR_RIG_PROFILE,
    PGR_RIG_PROFILE,
    run_bip001_rigify_core,
)
from setup_wizard.rigging.bone_maps import (
    BIP001_CORE_SUFFIX_MAP,
    SP_UE5_TO_BIP001_MAP,
    resolve_bip001_map,
)
from setup_wizard.rigging.common_rig_passes import (
    detect_head_bone_name,
    detect_head_track_axis,
    ensure_root_trio_edit,
    is_already_rigged,
    setup_head_controller,
)
from setup_wizard.rigging.config import (
    apply_collection_visibility,
    apply_rig_config_to_armature,
    resolve_active_rig_config,
)
from setup_wizard.rigging.direct_metarig import (
    RIGIFY_FACE_BONES,
    RIGIFY_METARIG_TO_DEFORM_MAP,
    convert_bone_names_to_rigify_deform,
    extract_direct_rigify_metarig,
)
from setup_wizard.rigging.finger_rig import (
    FINGER_DIGITS,
    FOUR_FINGERS,
    align_metarig_fingers_uniform,
    compute_hand_palm_frame,
    setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
)
from setup_wizard.rigging.humanoid_pipeline import (
    DirectRigifyMetarigBuilder,
    ExpyKitMetarigBuilder,
    HumanoidRigPipeline,
    RigPipelineResult,
)
from setup_wizard.rigging.hygiene import (
    prune_dangling_bone_constraints,
    prune_invalid_rig_drivers,
    run_rig_hygiene,
)
from setup_wizard.rigging.modifiers import (
    fire_metarig_modifiers,
    run_rig_modifiers,
)
from setup_wizard.rigging.perf_helpers import (
    batch_load_rootshape_collections,
    build_shapekey_slider_bones_batch,
    compute_finger_curl_sign_analytical,
    merge_vertex_groups_fast,
)
from setup_wizard.rigging.post_rigify_passes import (
    COLORWHEEL_OBJECT_NAMES,
    DEFAULT_CHILD_OF_BONES,
    GI_FACE_PLATE_BONE_NAMES,
    STANDARD_RENAME_BONES_LIST,
    add_default_child_of_constraints,
    assign_bone_to_collection,
    assign_standard_bone_collections,
    build_standard_rig_ui_splices,
    cleanup_rig_log_and_isolate_wgts,
    configure_initial_layer_visibility,
    deselect_all_pose_bones,
    drive_lighting_colorwheels,
    reparent_breast_sub_bones,
)
from setup_wizard.rigging.widget_packs import (
    ROLE_BONE_PATTERNS,
    apply_widget_pack_to_rig,
    batch_load_blend_objects,
)

__all__ = [
    "BIP001_CORE_SUFFIX_MAP",
    "Bip001RigProfile",
    "COLORWHEEL_OBJECT_NAMES",
    "DEFAULT_CHILD_OF_BONES",
    "DirectRigifyMetarigBuilder",
    "ExpyKitMetarigBuilder",
    "FINGER_DIGITS",
    "FOUR_FINGERS",
    "GI_FACE_PLATE_BONE_NAMES",
    "HI3_RIG_PROFILE",
    "HNA_RIG_PROFILE",
    "HSR_RIG_PROFILE",
    "HumanoidRigPipeline",
    "PGR_RIG_PROFILE",
    "RIGIFY_FACE_BONES",
    "RIGIFY_METARIG_TO_DEFORM_MAP",
    "ROLE_BONE_PATTERNS",
    "RigPipelineResult",
    "SP_UE5_TO_BIP001_MAP",
    "STANDARD_RENAME_BONES_LIST",
    "add_default_child_of_constraints",
    "align_metarig_fingers_uniform",
    "apply_collection_visibility",
    "apply_rig_config_to_armature",
    "apply_widget_pack_to_rig",
    "assign_bone_to_collection",
    "assign_standard_bone_collections",
    "batch_load_blend_objects",
    "batch_load_rootshape_collections",
    "build_shapekey_slider_bones_batch",
    "build_standard_rig_ui_splices",
    "cleanup_rig_log_and_isolate_wgts",
    "compute_finger_curl_sign_analytical",
    "compute_hand_palm_frame",
    "configure_initial_layer_visibility",
    "convert_bone_names_to_rigify_deform",
    "deselect_all_pose_bones",
    "detect_head_bone_name",
    "detect_head_track_axis",
    "drive_lighting_colorwheels",
    "ensure_root_trio_edit",
    "extract_direct_rigify_metarig",
    "fire_metarig_modifiers",
    "is_already_rigged",
    "merge_vertex_groups_fast",
    "prune_dangling_bone_constraints",
    "prune_invalid_rig_drivers",
    "reparent_breast_sub_bones",
    "resolve_active_rig_config",
    "resolve_bip001_map",
    "run_bip001_rigify_core",
    "run_rig_hygiene",
    "run_rig_modifiers",
    "setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips",
    "setup_head_controller",
]
