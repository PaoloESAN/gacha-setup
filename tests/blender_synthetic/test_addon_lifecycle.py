"""Synthetic headless Blender test verifying clean addon register -> unregister -> re-register."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_addon_register_unregister_cycle(blender_harness):
    code = r"""
import json
import bpy
import setup_wizard

# 1. Register
setup_wizard.register()
assert hasattr(bpy.types.Scene, "ww_light_mode"), "ww_light_mode missing after register"
assert hasattr(bpy.types.Scene, "zzz_shader_type"), "zzz_shader_type missing after register"
assert hasattr(bpy.ops.genshin, "setup_wizard_ui"), "genshin.setup_wizard_ui missing"
assert hasattr(bpy.ops.neverness_to_everness, "set_up_outlines"), "nte set_up_outlines missing"
assert hasattr(bpy.ops.arknights_endfield, "set_up_outlines"), "ake set_up_outlines missing"

# 1b. Verify Phase 1 built-in registries & extension API inside Blender
from setup_wizard import api as sw_api
hub = sw_api.get_registry_hub()
assert len(hub.games) == 11, f"Expected 11 built-in games, got {len(hub.games)}: {hub.games.ids()}"
assert "default_genshin" in hub.widget_packs, "default_genshin WidgetPack missing"
sw_api.register_game(sw_api.GameDefinition(id="SYNTH_EXT_GAME", display_name="Synth Ext"), extension_id="synth_ext")
assert "SYNTH_EXT_GAME" in hub.games
sw_api.unregister_extension("synth_ext")
assert "SYNTH_EXT_GAME" not in hub.games

# 2. Unregister — verify no leaked Scene.ww_* or Scene.zzz_shader_type properties
setup_wizard.unregister()
leaked_ww = [name for name in dir(bpy.types.Scene) if name.startswith("ww_")]
assert not leaked_ww, f"Leaked WuWa Scene properties after unregister: {leaked_ww}"
assert not hasattr(bpy.types.Scene, "zzz_shader_type"), "zzz_shader_type leaked after unregister"

# 3. Re-register cleanly
setup_wizard.register()
assert hasattr(bpy.types.Scene, "ww_light_mode"), "ww_light_mode missing after re-register"
assert hasattr(bpy.types.Scene, "zzz_shader_type"), "zzz_shader_type missing after re-register"
setup_wizard.unregister()

with open(RESULT_JSON_PATH, "w", encoding="utf-8") as fh:
    json.dump({"status": "PASS", "blender_version": list(bpy.app.version)}, fh)
"""
    res = blender_harness.run_snippet(code, expect_json=True)
    assert res.returncode == 0, (
        f"Blender lifecycle test failed (rc={res.returncode}):\n"
        f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    )
    assert res.payload and res.payload.get("status") == "PASS"
