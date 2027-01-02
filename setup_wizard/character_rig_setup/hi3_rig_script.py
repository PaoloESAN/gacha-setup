"""Thin wrapper for Honkai Impact 3rd delegating to ``bip001_rigify_core``."""

from setup_wizard.character_rig_setup.hi3_rig_hooks import (
    setup_hi3_arm_parenting,
    setup_thumb_control_widgets,
)
from setup_wizard.rigging.bip001_rigify_core import (
    HI3_RIG_PROFILE,
    disable_collection,
    move_collection_into_collection,
    run_bip001_rigify_core,
    searchForLayerCollection,
    searchForParentLayerCollection,
    setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips,
    setup_neck_and_head_follow,
)


def rig_character(
    file_path,
    disallow_arm_ik_stretch,
    disallow_leg_ik_stretch,
    use_arm_ik_poles,
    use_leg_ik_poles,
    add_child_of_constraints,
    use_head_tracker,
    meshes_joined=False,
    lighting_panel_version=0,
):
    return run_bip001_rigify_core(
        file_path,
        disallow_arm_ik_stretch,
        disallow_leg_ik_stretch,
        use_arm_ik_poles,
        use_leg_ik_poles,
        add_child_of_constraints,
        use_head_tracker,
        profile=HI3_RIG_PROFILE,
        meshes_joined=meshes_joined,
        lighting_panel_version=lighting_panel_version,
    )


__all__ = [
    "disable_collection",
    "move_collection_into_collection",
    "rig_character",
    "searchForLayerCollection",
    "searchForParentLayerCollection",
    "setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips",
    "setup_hi3_arm_parenting",
    "setup_neck_and_head_follow",
    "setup_thumb_control_widgets",
]
