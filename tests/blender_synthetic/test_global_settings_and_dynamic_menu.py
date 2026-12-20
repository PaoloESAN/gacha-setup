"""Synthetic headless Blender test for Global Settings button under logo, dynamic menu & locked defaults op."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_global_settings_button_dynamic_menu_and_lock_op(blender_harness, tmp_path):
    code = f"""
import inspect
import json
import bpy
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.ui.unified_ui_setup_wizard_menu import CSW_PT_Updater_UI_Layout

setup_wizard.register()

# 1. All Global Settings operators are registered
assert hasattr(bpy.ops.gacha, "open_global_settings")
assert hasattr(bpy.ops.gacha, "reset_rig_defaults")
assert hasattr(bpy.ops.gacha, "open_extensions_folder")
assert hasattr(bpy.ops.gacha, "reload_extensions")
assert hasattr(bpy.ops.gacha, "save_shader_default_lock")

# 2. Settings button lives directly below the addon logo header in CSW_PT_Updater_UI_Layout
src = inspect.getsource(CSW_PT_Updater_UI_Layout.draw)
idx_logo = src.index("addon_icon.png")
idx_settings = src.index("gacha.open_global_settings")
idx_check_updates = src.index("AddonUpdaterCheckNow")
assert idx_logo < idx_settings < idx_check_updates, "Settings button must appear directly below the addon logo"

# 3. Dynamic game selector accepts extension-registered games
sw_api.register_game(
    sw_api.GameDefinition(id="EXT_UI_GAME", display_name="Ext UI Game", category="Extensions", wizard_operator="ext.setup"),
    extension_id="ext_ui",
)
bpy.context.scene.game_type_dropdown = "EXT_UI_GAME"
assert bpy.context.scene.game_type_dropdown == "EXT_UI_GAME"
sw_api.unregister_extension("ext_ui")
bpy.context.scene.game_type_dropdown = "GENSHIN_IMPACT"

# 4. Save locked shader default override via operator into user config dir
res = bpy.ops.gacha.save_shader_default_lock(
    game_id="GENSHIN_IMPACT",
    shader_id="gi_primotoon_v4",
    target_socket="Outline Thickness",
    value_json="0.16",
    locked=True,
)
assert res == {{"FINISHED"}}
ovs = UserConfigStore().load_shader_defaults()
assert len(ovs) == 1
assert ovs[0].target_socket == "Outline Thickness"
assert abs(ovs[0].value - 0.16) < 1e-5
assert ovs[0].locked is True

setup_wizard.unregister()

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({{"status": "PASS"}}, fh)
"""
    res = blender_harness.run_snippet(
        code,
        env_overrides={"GACHA_SETUP_USER_CONFIG_DIR": str(tmp_path)},
        expect_json=True,
    )
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert res.payload and res.payload.get("status") == "PASS"
