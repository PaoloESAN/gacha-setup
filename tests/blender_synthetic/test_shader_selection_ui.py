"""Synthetic headless Blender test for normalized Global Settings shader dropdowns & multishaders."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_global_settings_shader_dropdowns_and_multishader_per_game(blender_harness, tmp_path):
    code = f"""
import json
import bpy
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.ui import global_settings as gs

setup_wizard.register()

# 1. Dialog exposes native CollectionProperty dropdown storage, NOT retired universal_shader_override
op_props = bpy.ops.gacha.open_global_settings.get_rna_type().properties
assert "extra_game_shaders" in op_props
assert "universal_shader_override" not in op_props
pg_rna = op_props["extra_game_shaders"].fixed_type
assert pg_rna.identifier == "GACHA_PG_GameShaderChoice"
assert pg_rna.properties["shader_id"].type == "ENUM"

# 2. Developer-only base shader (gacha_base_toon, user_selectable=False) must NOT appear in user dropdowns
assert "gacha_base_toon" not in [i[0] for i in gs._gi_shader_items(None, None)]
assert "gacha_base_toon" not in [i[0] for i in gs._zzz_shader_items(None, None)]
assert "gacha_base_toon" not in [i[0] for i in gs._sp_shader_items(None, None)]
assert gs.list_games_with_selectable_extension_shaders() == []

store = UserConfigStore(config_dir={str(tmp_path)!r})

# 3. Single-game extension shader (e.g. NTE MMD) appears as a native EnumProperty dropdown for NTE only
sw_api.register_shader(
    sw_api.ShaderDefinition(
        id="nte_mmd_test",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="NTE MMD Shader",
    ),
    extension_id="test_nte_ext",
)
rep_nte = sw_api.validate_extension("test_nte_ext")
assert rep_nte["ok"], rep_nte["errors"]
assert rep_nte["shader_selector_games"]["nte_mmd_test"] == ["NEVERNESS_TO_EVERNESS"]

extra_single = gs.list_games_with_selectable_extension_shaders()
assert [g.id for g, _ in extra_single] == ["NEVERNESS_TO_EVERNESS"]

dummy_nte = type("Dummy", (), {{"game_id": "NEVERNESS_TO_EVERNESS"}})()
nte_items = gs._extra_game_shader_items(dummy_nte, None)
assert [i[0] for i in nte_items] == ["BUILTIN", "nte_mmd_test"]
assert "(Default)" in nte_items[0][1]

# Also verify File Browser Setup Settings shader dropdown has NO duplicates and NO generic 'Built-in Shader'
from setup_wizard.ui.unified_ui_setup_wizard_menu import _dynamic_ext_shader_items
bpy.context.scene.game_type_dropdown = "NEVERNESS_TO_EVERNESS"
fb_items = _dynamic_ext_shader_items(bpy.context.scene, None)
assert [i[0] for i in fb_items] == ["BUILTIN", "nte_mmd_test"], f"Unexpected File Browser shader items: {{fb_items}}"
assert all("Built-in Shader" not in i[1] and not i[1].startswith("Default (") for i in fb_items), fb_items
assert fb_items[0][1] == "YH Shader"

# Persist NTE choice and verify effective shader resolution
gs.set_game_default_shader_preference("NEVERNESS_TO_EVERNESS", "nte_mmd_test", store=store)
assert sw_api.materials.resolve_effective_extension_shader_id(
    "NEVERNESS_TO_EVERNESS", "DEFAULT", store=store
) == "nte_mmd_test"
assert sw_api.materials.resolve_effective_extension_shader_id(
    "HONKAI_STAR_RAIL", "DEFAULT", store=store
) is None

# 4. User-selectable universal multishader (game_id="*") appears in EVERY game's dropdown independently!
sw_api.register_shader(
    sw_api.ShaderDefinition(
        id="user_multishader_test",
        game_id="*",
        display_name="User MultiToon",
        user_selectable=True,
    ),
    extension_id="test_multi_ext",
)
rep_multi = sw_api.validate_extension("test_multi_ext")
assert rep_multi["ok"], rep_multi["errors"]
assert len(rep_multi["shader_selector_games"]["user_multishader_test"]) >= 11

# Appears in GI, ZZZ, SP dropdowns AND all remaining games' dropdowns
assert "user_multishader_test" in [i[0] for i in gs._gi_shader_items(None, None)]
assert "user_multishader_test" in [i[0] for i in gs._zzz_shader_items(None, None)]
assert "user_multishader_test" in [i[0] for i in gs._sp_shader_items(None, None)]
extra_all = gs.list_games_with_selectable_extension_shaders()
extra_ids = {{g.id for g, _ in extra_all}}
for expected_gid in ("HONKAI_STAR_RAIL", "HONKAI_IMPACT_3RD", "WUTHERING_WAVES", "NEVERNESS_TO_EVERNESS", "ARKNIGHTS_ENDFIELD", "PUNISHING_GRAY_RAVEN", "HONKAI_NEXUS_ANIMA"):
    assert expected_gid in extra_ids, f"Missing {{expected_gid}} from per-game dropdowns"

# NTE dropdown shows Built-in + NTE MMD + User MultiToon; HSR shows Built-in + User MultiToon
nte_items_multi = gs._extra_game_shader_items(dummy_nte, None)
assert [i[0] for i in nte_items_multi] == ["BUILTIN", "nte_mmd_test", "user_multishader_test"]
dummy_hsr = type("Dummy", (), {{"game_id": "HONKAI_STAR_RAIL"}})()
hsr_items_multi = gs._extra_game_shader_items(dummy_hsr, None)
assert [i[0] for i in hsr_items_multi] == ["BUILTIN", "user_multishader_test"]

# Each game can be configured independently one-by-one!
gs.set_game_default_shader_preference("HONKAI_STAR_RAIL", "user_multishader_test", store=store)
gs.set_game_default_shader_preference("WUTHERING_WAVES", "", store=store)
assert sw_api.materials.resolve_effective_extension_shader_id("HONKAI_STAR_RAIL", "DEFAULT", store=store) == "user_multishader_test"
assert sw_api.materials.resolve_effective_extension_shader_id("NEVERNESS_TO_EVERNESS", "DEFAULT", store=store) == "nte_mmd_test"
assert sw_api.materials.resolve_effective_extension_shader_id("WUTHERING_WAVES", "DEFAULT", store=store) is None

# Cleanup
hub = sw_api.get_registry_hub()
hub.unregister_extension("test_nte_ext")
hub.unregister_extension("test_multi_ext")
assert gs.list_games_with_selectable_extension_shaders() == []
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
