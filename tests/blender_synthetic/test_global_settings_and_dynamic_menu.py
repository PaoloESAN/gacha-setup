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

# 0. Startup default game must be GENSHIN_IMPACT (not alphabetical AKE) and honor GeneralPreferences
assert bpy.context.scene.game_type_dropdown == "GENSHIN_IMPACT"
_prefs = UserConfigStore().load_general_prefs()
_prefs.default_game_id = "HONKAI_STAR_RAIL"
UserConfigStore().save_general_prefs(_prefs)
setup_wizard._apply_default_game_pref()
assert bpy.context.scene.game_type_dropdown == "HONKAI_STAR_RAIL"
_prefs.default_game_id = "GENSHIN_IMPACT"
UserConfigStore().save_general_prefs(_prefs)
setup_wizard._apply_default_game_pref()
assert bpy.context.scene.game_type_dropdown == "GENSHIN_IMPACT"

# 1. All Global Settings operators are registered
assert hasattr(bpy.ops.gacha, "open_global_settings")
assert hasattr(bpy.ops.gacha, "select_default_game")
assert hasattr(bpy.ops.gacha, "set_all_games_visibility")
assert hasattr(bpy.ops.gacha, "toggle_hidden_game")
assert hasattr(bpy.types, "CSW_MT_default_game_selector_menu")
assert hasattr(bpy.ops.gacha, "toggle_hidden_utility")
assert hasattr(bpy.ops.gacha, "set_all_utilities_visibility")
assert hasattr(bpy.ops.gacha, "reset_rig_defaults")
assert hasattr(bpy.ops.gacha, "reset_rig_layers_defaults")
assert hasattr(bpy.ops.gacha, "open_extensions_folder")
assert hasattr(bpy.ops.gacha, "reload_extensions")
assert hasattr(bpy.ops.gacha, "save_shader_default_lock")

# 1b. General tab operators work end-to-end & Utilities panel obeys visibility + extensions
_tab_prop = bpy.ops.gacha.open_global_settings.get_rna_type().properties["active_tab"]
assert _tab_prop.default == "GENERAL" and _tab_prop.is_skip_save is True
_gs_props = bpy.ops.gacha.open_global_settings.get_rna_type().properties
assert "setup_start_directory" in _gs_props and _gs_props["setup_start_directory"].subtype == "DIR_PATH"
assert "saved_blends_directory" in _gs_props and _gs_props["saved_blends_directory"].subtype == "DIR_PATH"

assert bpy.ops.gacha.select_default_game(game_id="HONKAI_STAR_RAIL") == {{"FINISHED"}}
assert UserConfigStore().load_general_prefs().default_game_id == "HONKAI_STAR_RAIL"
assert bpy.ops.gacha.select_default_game(game_id="GENSHIN_IMPACT") == {{"FINISHED"}}

assert bpy.ops.gacha.set_all_games_visibility(hidden=True) == {{"FINISHED"}}
assert len(UserConfigStore().load_general_prefs().hidden_games) == 11
assert bpy.ops.gacha.set_all_games_visibility(hidden=False) == {{"FINISHED"}}
assert len(UserConfigStore().load_general_prefs().hidden_games) == 0

assert bpy.ops.gacha.toggle_hidden_game(game_id="SILVER_PALACE") == {{"FINISHED"}}
assert "SILVER_PALACE" in UserConfigStore().load_general_prefs().hidden_games
assert bpy.ops.gacha.toggle_hidden_game(game_id="SILVER_PALACE") == {{"FINISHED"}}
assert "SILVER_PALACE" not in UserConfigStore().load_general_prefs().hidden_games

assert bpy.ops.gacha.set_all_utilities_visibility(hidden=True) == {{"FINISHED"}}
assert bpy.types.CSW_PT_Utilities_UI_Layout.poll(bpy.context) is False
assert bpy.ops.gacha.set_all_utilities_visibility(hidden=False) == {{"FINISHED"}}
assert bpy.types.CSW_PT_Utilities_UI_Layout.poll(bpy.context) is True

assert bpy.ops.gacha.toggle_hidden_utility(utility_id="jideeh_camera") == {{"FINISHED"}}
assert "jideeh_camera" in UserConfigStore().load_general_prefs().hidden_utilities
assert bpy.ops.gacha.toggle_hidden_utility(utility_id="jideeh_camera") == {{"FINISHED"}}
assert "jideeh_camera" not in UserConfigStore().load_general_prefs().hidden_utilities

# 1c. Global Settings 4 tabs draw cleanly and Rig collections use toggle=True buttons
from setup_wizard.ui.global_settings import GACHA_OT_OpenGlobalSettings
toggle_calls = []
class FakeOp:
    def __setattr__(self, k, v): pass
class FakeLayout:
    def box(self): return self
    def row(self, **kw): return self
    def column(self, **kw): return self
    def grid_flow(self, **kw): return self
    def split(self, *a, **kw): return self
    def popover(self, *a, **kw): pass
    def separator(self, **kw): pass
    def label(self, **kw): pass
    def operator(self, *a, **kw): return FakeOp()
    def menu(self, *a, **kw): pass
    def prop(self, data, prop, text="", toggle=False, **kw):
        if toggle:
            toggle_calls.append(prop)
class FakeSelf:
    _draw_general_tab = GACHA_OT_OpenGlobalSettings._draw_general_tab
    _draw_shaders_tab = GACHA_OT_OpenGlobalSettings._draw_shaders_tab
    _draw_rig_tab = GACHA_OT_OpenGlobalSettings._draw_rig_tab
    _draw_rig_layers_tab = GACHA_OT_OpenGlobalSettings._draw_rig_layers_tab
    _draw_extensions_tab = GACHA_OT_OpenGlobalSettings._draw_extensions_tab
    def __init__(self, tab):
        self.layout = FakeLayout()
        self.active_tab = tab
        self.enable_auto_shoulders = True
        self.enable_hair_clothes_physics = False
        self.extra_game_shaders = ()
for tab in ("GENERAL", "SHADERS", "RIG", "RIG_LAYERS", "EXTENSIONS"):
    GACHA_OT_OpenGlobalSettings.draw(FakeSelf(tab), bpy.context)
assert "coll_torso_ik" in toggle_calls and "coll_props" in toggle_calls and "coll_lighting" in toggle_calls
assert "coll_light_panel" not in toggle_calls

# 2. Settings button lives directly below the addon logo header in CSW_PT_Updater_UI_Layout
src = inspect.getsource(CSW_PT_Updater_UI_Layout.draw)
idx_logo = src.index("addon_icon.png")
idx_settings = src.index("gacha.open_global_settings")
idx_updates_btn = src.index("CSW_PT_Updates_Popover")
assert idx_logo < idx_settings < idx_updates_btn, "Settings button must appear directly below the addon logo and above Updates"
assert hasattr(bpy.types, "CSW_PT_Updates_Popover")

# 3. Dynamic game selector accepts extension-registered games (with optional custom icon)
from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs
sw_api.register_game(
    sw_api.GameDefinition(id="EXT_UI_GAME", display_name="Ext UI Game", category="Extensions", wizard_operator="ext.setup", icon="STAR"),
    extension_id="ext_ui",
)
bpy.context.scene.game_type_dropdown = "EXT_UI_GAME"
assert bpy.context.scene.game_type_dropdown == "EXT_UI_GAME"
assert resolve_game_icon_kwargs(sw_api.get_registry_hub().games.get("EXT_UI_GAME"), default_icon="BLANK1") == {{"icon": "STAR"}}
class _FakeMenuSelf:
    layout = FakeLayout()
bpy.types.CSW_MT_game_selector_menu.draw(_FakeMenuSelf(), bpy.context)

# 3a. Optional change_logo overrides top-left header logo when valid, falls back otherwise
from setup_wizard.ui import addon_icon_manager as _aim
import os
default_logo_id = _aim.get_addon_icon_id("addon_icon.png")
assert _aim.resolve_addon_logo_icon_id(sw_api.get_registry_hub().games.get("EXT_UI_GAME")) == default_logo_id
real_icon_file = os.path.join(os.path.dirname(setup_wizard.__file__), "assets", "addon_icon.png")
if os.path.isfile(real_icon_file):
    sw_api.register_game(
        sw_api.GameDefinition(id="EXT_LOGO_GAME", display_name="Ext Logo", change_logo=real_icon_file),
        extension_id="ext_logo",
    )
    custom_logo_id = _aim.resolve_addon_logo_icon_id(sw_api.get_registry_hub().games.get("EXT_LOGO_GAME"))
    if bpy.app.background and default_logo_id == 0:
        # In --background mode Blender returns icon_id == 0 without a GPU context; verify preview cache loaded it.
        _aim.get_custom_icon_id(real_icon_file)
        assert os.path.abspath(real_icon_file) in _aim._preview_collections.get("custom_games", {{}})
    else:
        assert custom_logo_id > 0

# 3b. Unified Manual / Advanced Steps panels and all 10 live Character Settings panels remain registered
from setup_wizard.ui.unified_ui_setup_wizard_menu import get_manual_steps_for_game
for panel_id in (
    "CSW_PT_Old_Setup_UI_Layout",
    "CSW_PT_Manual_Basic_Steps",
    "CSW_PT_Manual_Advanced_Steps",
    "GI_PT_Rig_Character_Settings_Main",
    "HSR_PT_Rig_Character_Settings_Main",
    "ZZZ_PT_Rig_Character_Settings_Main",
    "WW_PT_Rig_Character_Settings_Main",
    "NTE_PT_Rig_Character_Settings_Main",
    "AKE_PT_Rig_Character_Settings_Main",
    "PGR_PT_CharacterSettings",
    "HI3_PT_CharacterSettings",
    "HNA_PT_CharacterSettings",
    "SP_PT_Rig_Character_Settings_Main",
):
    assert hasattr(bpy.types, panel_id), f"Missing expected panel: {{panel_id}}"

for g_id in (
    "GENSHIN_IMPACT",
    "HONKAI_STAR_RAIL",
    "ZENLESS_ZONE_ZERO",
    "WUTHERING_WAVES",
    "NEVERNESS_TO_EVERNESS",
    "ARKNIGHTS_ENDFIELD",
    "PUNISHING_GRAY_RAVEN",
    "HONKAI_IMPACT_3RD",
    "HONKAI_NEXUS_ANIMA",
    "MILASTRA_WONDERLAND",
    "SILVER_PALACE",
    "EXT_UI_GAME",
):
    spec = get_manual_steps_for_game(g_id)
    assert spec["basic"], f"No basic steps returned for {{g_id}}"
    assert spec["advanced"], f"No advanced step groups returned for {{g_id}}"

sw_api.unregister_extension("ext_ui")
bpy.context.scene.game_type_dropdown = "GENSHIN_IMPACT"

# 3c. Every registered addon Panel.poll() executes without exception with an active armature
arm_data = bpy.data.armatures.new("SynthPollArmData")
arm_obj = bpy.data.objects.new("SynthPollArm", arm_data)
bpy.context.scene.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
arm_obj.select_set(True)
for t_name in dir(bpy.types):
    if t_name.startswith("VIEW3D_PT_"):
        continue
    cls = getattr(bpy.types, t_name, None)
    if isinstance(cls, type) and issubclass(cls, bpy.types.Panel) and getattr(cls, "bl_category", "") in ("Gacha Setup", "Item"):
        if hasattr(cls, "poll"):
            cls.poll(bpy.context)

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

# 5. Multi-extension utilities coexist safely and missing operators are filtered cleanly
from setup_wizard.utilities.ui import CSW_PT_Utilities_UI_Layout, _visible_utilities

class _ExtOneOp(bpy.types.Operator):
    bl_idname = "ext_one.apply_pose"
    bl_label = "Ext One Pose"
    def execute(self, context):
        return {{"FINISHED"}}

class _ExtTwoOp(bpy.types.Operator):
    bl_idname = "ext_two.apply_pose"
    bl_label = "Ext Two Pose"
    def execute(self, context):
        return {{"FINISHED"}}

bpy.utils.register_class(_ExtOneOp)
bpy.utils.register_class(_ExtTwoOp)
s1 = sw_api.scoped("ext_one")
s2 = sw_api.scoped("ext_two")
s3 = sw_api.scoped("ext_missing")
try:
    s1.register_utility(sw_api.UtilityActionSpec(id="custom_pose", display_name="Pose One", operator="ext_one.apply_pose", order=50))
    s2.register_utility(sw_api.UtilityActionSpec(id="custom_pose", display_name="Pose Two", operator="ext_two.apply_pose", order=51))
    s3.register_utility(sw_api.UtilityActionSpec(id="broken_btn", display_name="Missing Op", operator="missing_cat.missing_op", order=52))

    vis_ops = {{u.operator for u in _visible_utilities()}}
    assert "ext_one.apply_pose" in vis_ops
    assert "ext_two.apply_pose" in vis_ops
    assert "missing_cat.missing_op" not in vis_ops

    class _FakeUtilPanel:
        layout = FakeLayout()
    CSW_PT_Utilities_UI_Layout.draw(_FakeUtilPanel(), bpy.context)
finally:
    s1.unregister_all()
    s2.unregister_all()
    s3.unregister_all()
    bpy.utils.unregister_class(_ExtOneOp)
    bpy.utils.unregister_class(_ExtTwoOp)

# 5b. Scoped reset operators update only their domain and sync active dialog immediately
from types import SimpleNamespace as _NS
from setup_wizard.api.types import DEFAULT_VISIBLE_BONE_COLLECTIONS, RigConfig as _RigCfg
from setup_wizard.ui import global_settings as _gs_mod

_custom_cfg = _RigCfg(
    use_arm_ik_poles=True,
    arm_ik_fk_default=0.8,
    default_visible_collections=("Hair", "Clothes"),
)
UserConfigStore().save_rig_config(_custom_cfg)
_fake_dlg = _NS(**_gs_mod.rig_config_to_dialog_fields(_custom_cfg))
_gs_mod._ACTIVE_GLOBAL_SETTINGS_DIALOG = _fake_dlg
try:
    assert bpy.ops.gacha.reset_rig_layers_defaults() == {{"FINISHED"}}
    _after_layers = UserConfigStore().load_rig_config()
    assert set(_after_layers.default_visible_collections) == set(DEFAULT_VISIBLE_BONE_COLLECTIONS)
    assert _after_layers.use_arm_ik_poles is True
    assert abs(_after_layers.arm_ik_fk_default - 0.8) < 1e-5
    assert _fake_dlg.coll_lighting is True
    assert _fake_dlg.coll_face is True
    assert _fake_dlg.coll_hair is False
    assert _fake_dlg.use_arm_ik_poles is True

    _after_layers.default_visible_collections = ("Hair", "Root")
    UserConfigStore().save_rig_config(_after_layers)
    _fake_dlg.coll_hair = True
    _fake_dlg.coll_lighting = False
    assert bpy.ops.gacha.reset_rig_defaults() == {{"FINISHED"}}
    _after_rig = UserConfigStore().load_rig_config()
    assert _after_rig.use_arm_ik_poles is False
    assert abs(_after_rig.arm_ik_fk_default) < 1e-5
    assert _after_rig.default_visible_collections == ("Hair", "Root")
    assert _fake_dlg.use_arm_ik_poles is False
    assert abs(_fake_dlg.arm_ik_fk_default) < 1e-5
    assert _fake_dlg.coll_hair is True
    assert _fake_dlg.coll_lighting is False
finally:
    _gs_mod._ACTIVE_GLOBAL_SETTINGS_DIALOG = None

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
