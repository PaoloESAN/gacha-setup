"""Unified rigging engine, global RigConfig application, WidgetPacks, and perf helpers."""

from setup_wizard.rigging.config import (
    apply_collection_visibility,
    apply_rig_config_to_armature,
    resolve_active_rig_config,
)
from setup_wizard.rigging.humanoid_pipeline import (
    DirectRigifyMetarigBuilder,
    ExpyKitMetarigBuilder,
    HumanoidRigPipeline,
    RigPipelineResult,
)
from setup_wizard.rigging.perf_helpers import (
    batch_load_rootshape_collections,
    build_shapekey_slider_bones_batch,
    compute_finger_curl_sign_analytical,
    merge_vertex_groups_fast,
)
from setup_wizard.rigging.widget_packs import (
    ROLE_BONE_PATTERNS,
    apply_widget_pack_to_rig,
    batch_load_blend_objects,
)

__all__ = [
    "DirectRigifyMetarigBuilder",
    "ExpyKitMetarigBuilder",
    "HumanoidRigPipeline",
    "ROLE_BONE_PATTERNS",
    "RigPipelineResult",
    "apply_collection_visibility",
    "apply_rig_config_to_armature",
    "apply_widget_pack_to_rig",
    "batch_load_blend_objects",
    "batch_load_rootshape_collections",
    "build_shapekey_slider_bones_batch",
    "compute_finger_curl_sign_analytical",
    "merge_vertex_groups_fast",
    "resolve_active_rig_config",
]
