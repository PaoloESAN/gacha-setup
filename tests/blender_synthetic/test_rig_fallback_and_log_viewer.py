"""Synthetic Blender tests for silent Disable Rigging fallback and Text Editor log viewer."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_rig_fallback_for_armatureless_and_failed_rig(blender_harness):
    code = r"""
import addon_utils
import bpy
import setup_wizard
from setup_wizard.character_rig_setup.character_rigger_operator import RigifyCharacterService

setup_wizard.register()
try:
    bpy.ops.preferences.addon_enable(module="rigify")
    # 1. Armature-less prop (like SnowmanHat in isolated_blender.log)
    mesh = bpy.data.meshes.new("PropMesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    prop_obj = bpy.data.objects.new("SnowmanHat_Prop", mesh)
    bpy.context.collection.objects.link(prop_obj)
    bpy.context.view_layer.objects.active = prop_obj
    prop_obj.select_set(True)

    props = bpy.context.scene.character_rigger_props
    props.disable_rigging = False
    res = bpy.ops.hoyoverse.rig_character(
        "EXEC_DEFAULT",
        game_type="GENSHIN_IMPACT",
        high_level_step_name="genshin.setup_wizard_ui",
        next_step_idx=0,
    )
    assert "FINISHED" in res, f"Expected FINISHED for armature-less prop, got {res}"
    assert bpy.context.scene.get("setup_wizard_rigging_fallback") is True
    assert props.disable_rigging is True

    # 2. Failed rig exception falls back cleanly and preserves original armature/mesh
    bpy.context.scene["setup_wizard_rigging_fallback"] = False
    props.disable_rigging = False
    arm_data = bpy.data.armatures.new("BrokenArm")
    arm_obj = bpy.data.objects.new("BrokenArm", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    b = arm_data.edit_bones.new("Bip001 Pelvis")
    b.head = (0, 0, 0.9)
    b.tail = (0, 0, 1.1)
    bpy.ops.object.mode_set(mode="OBJECT")

    orig_rig = RigifyCharacterService.rig_character

    def _boom(self):
        raise RuntimeError("synthetic rig failure")

    RigifyCharacterService.rig_character = _boom
    try:
        res2 = bpy.ops.hoyoverse.rig_character(
            "EXEC_DEFAULT",
            game_type="GENSHIN_IMPACT",
            high_level_step_name="genshin.setup_wizard_ui",
            next_step_idx=0,
        )
    finally:
        RigifyCharacterService.rig_character = orig_rig

    assert "FINISHED" in res2, f"Expected FINISHED after rig exception fallback, got {res2}"
    assert bpy.context.scene.get("setup_wizard_rigging_fallback") is True
    assert props.disable_rigging is True
    assert "BrokenArm" in bpy.data.objects
    assert "SnowmanHat_Prop" in bpy.data.objects
    print("OK: silent Disable Rigging fallback verified for both cases")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "OK: silent Disable Rigging fallback verified for both cases" in res.stdout


@pytest.mark.blender_synthetic
def test_log_datablock_survives_cleanup_and_shows_button_on_success(blender_harness):
    code = r"""
import os
import tempfile
import bpy
import setup_wizard
from setup_wizard.services.isolation.isolation_service import (
    SETUP_LOG_TEXT_NAME,
    draw_setup_status_box,
    store_setup_log_text,
)

class _FakeLayout:
    def __init__(self):
        self.labels = []
        self.ops = []
        self.enabled = True

    def row(self, align=True):
        return self

    def label(self, text="", icon="NONE"):
        self.labels.append((text, icon))

    def operator(self, bl_idname, text="", icon="NONE"):
        self.ops.append((bl_idname, text, icon))
        return self

setup_wizard.register()
try:
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".log", encoding="utf-8") as fh:
        fh.write("Setup line 1\nSetup completed cleanly.\n")
        tmp_log = fh.name

    text = store_setup_log_text(tmp_log)
    os.remove(tmp_log)

    assert text is not None
    assert SETUP_LOG_TEXT_NAME in bpy.data.texts
    assert "Setup completed cleanly." in bpy.data.texts[SETUP_LOG_TEXT_NAME].as_string()

    # On clean success, the notepad (TEXT) button must still be drawn
    scene = bpy.context.scene
    scene.gacha_setup_is_running = False
    scene.gacha_setup_status = "Setup completed successfully."
    scene.gacha_setup_last_log = tmp_log  # already deleted!

    sub = _FakeLayout()
    col = _FakeLayout()
    draw_setup_status_box(sub, bpy.context, col)
    assert any(text == "Setup completed successfully." and icon == "CHECKMARK" for text, icon in sub.labels), sub.labels
    assert any(op_id == "hoyoverse.open_isolated_setup_log" and icon == "TEXT" for op_id, _t, icon in sub.ops), sub.ops

    # Invoking the operator in background mode succeeds cleanly using the datablock
    op_res = bpy.ops.hoyoverse.open_isolated_setup_log("EXEC_DEFAULT")
    assert "FINISHED" in op_res, f"Unexpected operator result: {op_res}"
    print("OK: log datablock and always-visible TEXT button verified")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "OK: log datablock and always-visible TEXT button verified" in res.stdout


@pytest.mark.blender_synthetic
def test_mesh_only_genshin_fallback_disconnects_lighting_panel_links(blender_harness):
    code = r"""
import bpy
import setup_wizard
from setup_wizard.character_rig_setup.lighting_panel_setup import is_lighting_panel_connected

setup_wizard.register()
try:
    bpy.ops.preferences.addon_enable(module="rigify")

    # Build a synthetic mesh-only Genshin prop with a Global Material Properties node group
    # whose "Ambient Colour" output socket is linked (simulating Lighting Panel wiring).
    ng = bpy.data.node_groups.new("Global Material Properties", "ShaderNodeTree")
    ng.interface.new_socket(name="Ambient Colour", in_out="OUTPUT", socket_type="NodeSocketColor")
    src = ng.nodes.new("ShaderNodeRGB")
    src.name = "Ambient"
    out = ng.nodes.new("NodeGroupOutput")
    out.name = "Global Properties"
    ng.links.new(src.outputs[0], out.inputs["Ambient Colour"])

    mat = bpy.data.materials.new("HoYoverse - TestProp Body")
    mat.use_nodes = True
    grp = mat.node_tree.nodes.new("ShaderNodeGroup")
    grp.name = "Global Properties"
    grp.node_tree = ng

    mesh = bpy.data.meshes.new("GenshinPropMesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("GenshinProp", mesh)
    obj["_setup_wizard_model_id"] = "test_genshin_prop"
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    assert is_lighting_panel_connected([mat]) is True

    props = bpy.context.scene.character_rigger_props
    props.disable_rigging = False

    res_rig = bpy.ops.hoyoverse.rig_character(
        "EXEC_DEFAULT",
        game_type="GENSHIN_IMPACT",
        high_level_step_name="genshin.setup_wizard_ui",
        next_step_idx=0,
    )
    assert "FINISHED" in res_rig, f"rig_character failed: {res_rig}"
    assert props.disable_rigging is True
    assert bpy.context.scene.get("setup_wizard_rigging_fallback") is True
    assert is_lighting_panel_connected([mat]) is False, (
        "Expected Lighting Panel links to be disconnected on mesh-only Genshin fallback"
    )

    # Also verify setup_head_driver handles cleared selection cleanly when rigging is disabled
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    # Re-link on the isolated node tree currently assigned to grp to verify GI_OT_SetUpHeadDriver disconnects it too
    active_ng = grp.node_tree
    active_src = active_ng.nodes.get("Ambient")
    active_out = active_ng.nodes.get("Global Properties")
    active_ng.links.new(active_src.outputs[0], active_out.inputs["Ambient Colour"])
    assert is_lighting_panel_connected([mat]) is True

    res_hd = bpy.ops.genshin.setup_head_driver(
        "EXEC_DEFAULT",
        game_type="GENSHIN_IMPACT",
        high_level_step_name="genshin.setup_wizard_ui",
        next_step_idx=0,
    )
    assert "FINISHED" in res_hd, f"setup_head_driver failed: {res_hd}"
    assert is_lighting_panel_connected([mat]) is False, (
        "Expected GI_OT_SetUpHeadDriver to disconnect Lighting Panel links with cleared selection"
    )
    print("OK: mesh-only Genshin fallback disconnects lighting panel links")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "OK: mesh-only Genshin fallback disconnects lighting panel links" in res.stdout
