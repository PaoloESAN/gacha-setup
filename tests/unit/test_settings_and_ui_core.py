"""Pure-Python unit tests for Global Settings dialog mapping, legacy key compat, and compositor resolver."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import GameDefinition, RigConfig, SettingsSectionSpec
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.domain.game_types import GameType
from setup_wizard.services.compositor_service import resolve_compositor_mode, resolve_compositor_operator
from setup_wizard.ui.global_settings import dialog_fields_to_rig_config, rig_config_to_dialog_fields
from setup_wizard.ui.settings_engine.bindings import read_armature_prop_compat


@pytest.mark.unit
def test_global_settings_dialog_fields_roundtrip():
    cfg = RigConfig(
        widget_pack_id="default_genshin",
        use_arm_ik_poles=True,
        use_leg_ik_poles=False,
        arm_ik_fk_default=1.0,
        leg_ik_fk_default=0.0,
        allow_arm_ik_stretch=True,
        allow_leg_ik_stretch=True,
        arm_ik_parent=2,
        leg_ik_parent=3,
        arm_pole_parent=6,
        leg_pole_parent=3,
        enable_auto_shoulders=False,
        default_visible_collections=("Face", "Arm.L (FK)", "Hair", "Root"),
        widget_overrides={"root": {"scale": 1.3}},
    )
    fields = rig_config_to_dialog_fields(cfg)
    assert fields["coll_face"] is True
    assert fields["coll_arm_l_fk"] is True
    assert fields["coll_hair"] is True
    assert fields["coll_arm_l_ik"] is False
    assert fields["arm_ik_parent"] == "2"
    assert fields["leg_ik_parent"] == "3"
    assert fields["arm_pole_parent"] == "6"
    assert fields["leg_pole_parent"] == "3"
    # Verify full RigLayers toggles are present in dialog fields (single Lighting toggle)
    for k in ("coll_props", "coll_lighting", "coll_tweaks", "coll_torso_fk", "coll_face_detail"):
        assert k in fields
    assert "coll_light_panel" not in fields

    rebuilt = dialog_fields_to_rig_config(fields, existing_widget_overrides=cfg.widget_overrides)
    assert set(rebuilt.default_visible_collections) == set(cfg.default_visible_collections)
    assert rebuilt.widget_pack_id == cfg.widget_pack_id
    assert rebuilt.use_arm_ik_poles == cfg.use_arm_ik_poles
    assert rebuilt.arm_ik_parent == 2
    assert rebuilt.leg_ik_parent == 3
    assert rebuilt.arm_pole_parent == 6
    assert rebuilt.leg_pole_parent == 3
    assert rebuilt.widget_overrides == cfg.widget_overrides


@pytest.mark.unit
def test_read_armature_prop_compat_reads_legacy_keys_without_mutating():
    legacy_gi = {"gi_light_mode": "3", "gi_lighting_control_type": "THIS_PANEL"}
    assert read_armature_prop_compat(legacy_gi, "light_mode", default="0") == "3"
    assert read_armature_prop_compat(legacy_gi, "lighting_control_type", default="PANEL") == "THIS_PANEL"
    assert "light_mode" not in legacy_gi  # must NOT mutate during read/draw

    legacy_ww = {"ww_light_mode": "5"}
    assert read_armature_prop_compat(legacy_ww, "light_mode", default="0") == "5"

    canonical = {"light_mode": "2", "gi_light_mode": "6"}
    assert read_armature_prop_compat(canonical, "light_mode", default="0") == "2"
    assert read_armature_prop_compat({}, "light_mode", default="0") == "0"


@pytest.mark.unit
def test_compositor_mode_resolver_handles_builtins_and_extensions():
    hub = RegistryHub()
    register_builtin_definitions(hub)
    for game in GameType:
        mode = resolve_compositor_mode(game.name, hub=hub)
        assert isinstance(mode, str) and mode

    sw_api.register_game(
        GameDefinition(id="EXT_COMP_GAME", display_name="Ext Comp", compositor_mode="genshin"),
        extension_id="ext_comp",
        hub=hub,
    )
    assert resolve_compositor_mode("EXT_COMP_GAME", hub=hub) == "genshin"
    assert resolve_compositor_operator("EXT_COMP_GAME", hub=hub) == "hoyoverse.compositing_node_setup"


@pytest.mark.unit
def test_extension_settings_sections_are_ordered_by_priority():
    hub = RegistryHub()
    sw_api.register_settings_section(
        SettingsSectionSpec(id="s_late", game_id="GENSHIN_IMPACT", title="Late", order=50),
        extension_id="ext",
        hub=hub,
    )
    sw_api.register_settings_section(
        SettingsSectionSpec(id="s_early", game_id="GENSHIN_IMPACT", title="Early", order=10),
        extension_id="ext",
        hub=hub,
    )
    ordered = hub.settings_sections_for_game("GENSHIN_IMPACT")
    assert [s.id for s in ordered] == ["s_early", "s_late"]


@pytest.mark.unit
def test_direct_socket_keyframe_ui_helpers():
    from types import SimpleNamespace
    from setup_wizard.ui.settings_engine.bindings import (
        draw_animatable_socket,
        draw_animatable_sockets,
        find_unlinked_socket,
    )

    linked_sock = SimpleNamespace(is_linked=True, default_value=1.0, type="VALUE")
    free_sock = SimpleNamespace(is_linked=False, default_value=0.5, type="VALUE")
    color_sock = SimpleNamespace(is_linked=False, default_value=(1.0, 1.0, 1.0, 1.0), type="RGBA")
    node = SimpleNamespace(inputs={"Linked": linked_sock, "Free": free_sock})

    assert find_unlinked_socket(node, ("Linked", "Free")) is free_sock
    assert find_unlinked_socket(node, ("Linked",)) is None

    calls = []
    decorators = []
    labels = []

    class FakeRow:
        def __init__(self):
            self.use_property_split = False
            self.use_property_decorate = False

        def prop(self, data, prop, text="", slider=False):
            calls.append((data, prop, text, slider, self.use_property_split, self.use_property_decorate))

        def prop_decorator(self, data, prop):
            decorators.append((data, prop))

    class FakeLayout:
        def row(self, align=False):
            return FakeRow()

        def column(self, align=False):
            return self

        def label(self, text=""):
            labels.append(text)

    layout = FakeLayout()
    assert draw_animatable_socket(layout, linked_sock, "Should Skip") is False
    assert draw_animatable_socket(layout, free_sock, "Blush Strength", slider=True) is True
    assert calls[-1] == (free_sock, "default_value", "Blush Strength", True, False, False)
    assert decorators[-1] == (free_sock, "default_value")
    assert draw_animatable_socket(layout, color_sock, "Ambient") is True
    assert labels[-1] == "Ambient"
    assert calls[-1] == (color_sock, "default_value", "", False, False, False)
    assert decorators[-1] == (color_sock, "default_value")
    assert draw_animatable_sockets(layout, node, [("Linked", "Skip"), (("Linked", "Free"), "Alias")]) == 1


@pytest.mark.unit
def test_action_has_keyframes_supports_slotted_and_classic_actions():
    from types import SimpleNamespace
    from setup_wizard.ui.settings_engine.bindings import action_has_keyframes

    assert action_has_keyframes(None) is False

    # Classic (Blender 4.1-4.3)
    empty_classic = SimpleNamespace(fcurves=[SimpleNamespace(keyframe_points=[])])
    full_classic = SimpleNamespace(fcurves=[SimpleNamespace(keyframe_points=[object()])])
    assert action_has_keyframes(empty_classic) is False
    assert action_has_keyframes(full_classic) is True

    # Slotted (Blender 4.4-5.3+)
    empty_slotted = SimpleNamespace(
        layers=[SimpleNamespace(strips=[SimpleNamespace(channelbags=[SimpleNamespace(fcurves=[SimpleNamespace(keyframe_points=[])])])])]
    )
    full_slotted = SimpleNamespace(
        layers=[SimpleNamespace(strips=[SimpleNamespace(channelbags=[SimpleNamespace(fcurves=[SimpleNamespace(keyframe_points=[object()])])])])]
    )
    assert action_has_keyframes(empty_slotted) is False
    assert action_has_keyframes(full_slotted) is True


@pytest.mark.unit
def test_general_prefs_roundtrip_and_utilities_registry(tmp_path):
    from setup_wizard.api.registries import BuiltInOverwriteError
    from setup_wizard.api.types import GeneralPreferences, UtilityActionSpec
    from setup_wizard.core.user_store import UserConfigStore, invalidate_general_prefs_cache

    # 1. GeneralPreferences persistence + cache invalidation
    store = UserConfigStore(config_dir=tmp_path)
    invalidate_general_prefs_cache()
    prefs = GeneralPreferences(
        default_game_id="HONKAI_STAR_RAIL",
        hidden_games=("SILVER_PALACE",),
        hidden_utilities=("apply_vmd",),
        utilities_order=("hair_shadows", "jideeh_camera"),
    )
    store.save_general_prefs(prefs)
    invalidate_general_prefs_cache()
    loaded = store.load_general_prefs()
    assert loaded == prefs

    # 2. Built-in utilities are immutable; extension utilities can be added, reordered, hidden & removed
    hub = RegistryHub()
    register_builtin_definitions(hub)
    assert len(hub.utilities) == 4
    with pytest.raises(BuiltInOverwriteError):
        sw_api.register_utility(
            UtilityActionSpec(id="jideeh_camera", display_name="Hijack", operator="ext.hijack"),
            extension_id="evil_ext",
            hub=hub,
        )

    sw_api.register_utility(
        UtilityActionSpec(id="my_ext_util", display_name="My Util", operator="ext.util", order=50),
        extension_id="my_ext",
        hub=hub,
    )
    ordered = hub.ordered_utilities(custom_order=("hair_shadows", "my_ext_util"), hidden=("apply_vmd",))
    ids = [u.id for u in ordered]
    assert ids[:2] == ["hair_shadows", "my_ext_util"]
    assert "apply_vmd" not in ids

    sw_api.unregister_extension("my_ext", hub=hub)
    assert "my_ext_util" not in hub.utilities


@pytest.mark.unit
def test_settings_engine_shared_blocks_and_deferred_pull(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace
    from setup_wizard.ui.settings_engine import bindings
    from setup_wizard.ui.settings_engine.schema import (
        ControlSpec,
        ObjectPropRef,
        OperatorActionRef,
    )

    class _RecLayout:
        def __init__(self):
            self.ops = []
            self.props = []
            self.labels = []

        def box(self):
            return self

        def column(self, align=False):
            return self

        def row(self, align=False):
            return self

        def label(self, text="", icon="NONE"):
            self.labels.append((text, icon))

        def operator(self, bl_idname, text="", icon="NONE"):
            op = SimpleNamespace(bl_idname=bl_idname, text=text, icon=icon, amount=None)
            self.ops.append(op)
            return op

        def prop(self, obj, prop_name, text="", slider=False, expand=False):
            self.props.append((prop_name, text, slider))

    layout = _RecLayout()
    ctx = SimpleNamespace(scene=SimpleNamespace(gi_hair_physics_influence=0.5, gi_clothes_physics_influence=0.5, light_mode="PANEL"))
    arm = SimpleNamespace(name="HeroRig")

    assert bindings.draw_animate_mode_button(layout, ctx, arm, is_active=False) is False
    assert bindings.draw_animate_mode_button(layout, ctx, arm, operator_id="wuthering_waves.toggle_animate_mode", is_active=True) is True
    assert layout.ops[0].bl_idname == "genshin.toggle_animate_mode"
    assert layout.ops[0].text == "Enable Animate Mode"
    assert layout.ops[1].bl_idname == "wuthering_waves.toggle_animate_mode"
    assert layout.ops[1].text == "Disable Animate Mode"

    assert bindings.draw_lighting_control_selector(layout, ctx.scene, "light_mode") is True

    fake_rig_ui = types.ModuleType("setup_wizard.character_rig_setup.rig_ui_utils")
    fake_rig_ui.has_hair_clothes_physics = lambda _c: True
    monkeypatch.setitem(sys.modules, "setup_wizard.character_rig_setup.rig_ui_utils", fake_rig_ui)
    assert bindings.draw_hair_clothes_physics_section(layout, ctx) is True
    assert any(p[0] == "gi_hair_physics_influence" for p in layout.props)
    assert any(o.bl_idname == "hoyoverse.remove_hair_clothes_physics" for o in layout.ops)

    drawn = bindings.draw_controls(
        layout,
        [
            ControlSpec("lbl", "Header", None, control_type="label", icon="INFO"),
            ControlSpec("op", "Run", OperatorActionRef("ext.run", {"amount": 3}), control_type="operator"),
            ControlSpec("pr", "Val", ObjectPropRef("custom_val"), control_type="prop", slider=True),
        ],
        context=ctx,
        arm=arm,
    )
    assert drawn == 3
    assert layout.ops[-1].amount == 3

    # Deferred pull deduplication
    registered = []
    fake_bpy = types.ModuleType("bpy")
    fake_bpy.app = SimpleNamespace(timers=SimpleNamespace(register=lambda fn, first_interval=0.0: registered.append(fn)))
    fake_bpy.context = SimpleNamespace(window_manager=SimpleNamespace(windows=[]))
    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)
    bindings._PENDING_DEFERRED_PULLS.clear()
    bindings._DEFERRED_PULL_TIMER_ACTIVE = False
    calls = []
    assert bindings.schedule_deferred_panel_pull("k1", lambda: calls.append("a")) is True
    assert bindings.schedule_deferred_panel_pull("k1", lambda: calls.append("b")) is False
    assert len(registered) == 1
    registered[0]()
    assert calls == ["a"]


@pytest.mark.unit
def test_reset_rig_and_rig_layers_are_isolated():
    from setup_wizard.api.types import DEFAULT_VISIBLE_BONE_COLLECTIONS
    from setup_wizard.ui.global_settings import (
        reset_rig_behavior_config,
        reset_rig_layers_config,
    )

    custom = RigConfig(
        widget_pack_id="custom_pack",
        use_arm_ik_poles=True,
        arm_ik_fk_default=0.75,
        arm_ik_parent=3,
        default_visible_collections=("Hair", "Clothes"),
        widget_overrides={"root": {"scale": 1.2}},
    )

    rig_reset = reset_rig_behavior_config(custom)
    assert rig_reset.use_arm_ik_poles is False
    assert rig_reset.arm_ik_fk_default == 0.0
    assert rig_reset.arm_ik_parent == 1
    assert rig_reset.widget_pack_id == "default_genshin"
    # Rig Layers and widget overrides MUST be preserved
    assert rig_reset.default_visible_collections == ("Hair", "Clothes")
    assert rig_reset.widget_overrides == {"root": {"scale": 1.2}}

    layers_reset = reset_rig_layers_config(custom)
    assert layers_reset.default_visible_collections == DEFAULT_VISIBLE_BONE_COLLECTIONS
    # Rig behavior defaults MUST be preserved
    assert layers_reset.use_arm_ik_poles is True
    assert layers_reset.arm_ik_fk_default == 0.75
    assert layers_reset.arm_ik_parent == 3
    assert layers_reset.widget_pack_id == "custom_pack"


@pytest.mark.unit
def test_game_definition_optional_icon_resolution():
    from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs

    g_default = GameDefinition(id="NO_ICON", display_name="No Icon")
    assert g_default.icon == ""
    assert g_default.icon_path == ""
    assert resolve_game_icon_kwargs(g_default, default_icon="NONE") == {"icon": "NONE"}
    assert resolve_game_icon_kwargs(g_default, default_icon="CHECKMARK") == {"icon": "CHECKMARK"}

    g_builtin = GameDefinition(id="WITH_ICON", display_name="With Icon", icon="STAR")
    assert resolve_game_icon_kwargs(g_builtin, default_icon="BLANK1") == {"icon": "STAR"}
    assert resolve_game_icon_kwargs(None, default_icon="BLANK1") == {"icon": "BLANK1"}


@pytest.mark.unit
def test_game_definition_optional_change_logo_fallback():
    from setup_wizard.ui.addon_icon_manager import resolve_addon_logo_icon_id

    g_default = GameDefinition(id="NO_LOGO", display_name="No Logo")
    assert g_default.change_logo == ""
    assert resolve_addon_logo_icon_id(g_default) == 0

    g_missing = GameDefinition(id="MISSING_LOGO", display_name="Missing", change_logo="Z:/does/not/exist.png")
    assert resolve_addon_logo_icon_id(g_missing) == 0
    assert resolve_addon_logo_icon_id(None) == 0


@pytest.mark.unit
def test_ui_slots_registry_filtering_and_panel_order():
    import ast
    from pathlib import Path
    from setup_wizard import api as sw_api
    from setup_wizard.api.registries import RegistryHub

    # Invalid placement must fail fast
    with pytest.raises(ValueError):
        sw_api.UISlotSpec(id="bad_slot", placement="nowhere")

    hub = RegistryHub()
    sc1 = sw_api.scoped("ext_a", hub=hub)
    sc2 = sw_api.scoped("ext_b", hub=hub)

    sc1.register_ui_slot(
        sw_api.UISlotSpec(
            id="slot_global_late",
            display_name="Global Late",
            placement="setup_settings",
            order=50,
            draw_callback=lambda l, c: None,
        )
    )
    sc1.register_ui_slot(
        sw_api.UISlotSpec(
            id="slot_gi_early",
            display_name="GI Early",
            placement="setup_settings",
            game_ids=("genshin_impact",),
            order=10,
            draw_callback=lambda l, c, g, op: None,
        )
    )
    sc2.register_ui_slot(
        sw_api.UISlotSpec(
            id="slot_between",
            display_name="Between",
            placement="between_utilities_and_manual",
            game_ids=("JOJO_ASBR",),
            draw_callback=lambda l, c, g: None,
        )
    )
    sc2.register_ui_slot(
        sw_api.UISlotSpec(
            id="slot_below",
            display_name="Below",
            placement="below_game_selector",
            draw_callback=lambda l, c: None,
        )
    )

    # Filtering & sorting
    gi_setup = hub.ui_slots_for("setup_settings", "GENSHIN_IMPACT")
    assert [s.id for s in gi_setup] == ["slot_gi_early", "slot_global_late"]

    hsr_setup = hub.ui_slots_for("setup_settings", "HONKAI_STAR_RAIL")
    assert [s.id for s in hsr_setup] == ["slot_global_late"]

    assert [s.id for s in hub.ui_slots_for("between_utilities_and_manual", "JOJO_ASBR")] == ["slot_between"]
    assert hub.ui_slots_for("between_utilities_and_manual", "GENSHIN_IMPACT") == []
    assert [s.id for s in hub.ui_slots_for("below_game_selector", "ANY")] == ["slot_below"]

    # Unregister cleans up atomically
    removed = sc1.unregister_all()
    assert removed.get("ui_slots") == 2
    assert [s.id for s in hub.ui_slots_for("setup_settings", "GENSHIN_IMPACT")] == []

    # Verify sidebar bl_order: Utilities (2) < Extensions (3) < Manual (4)
    repo_root = Path(__file__).resolve().parents[2]
    ui_path = repo_root / "setup_wizard" / "ui" / "unified_ui_setup_wizard_menu.py"
    tree = ast.parse(ui_path.read_text(encoding="utf-8"), filename=str(ui_path))
    orders = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name in (
            "CSW_PT_Extension_Tools_UI_Layout",
            "CSW_PT_Old_Setup_UI_Layout",
        ):
            for stmt in node.body:
                if (
                    isinstance(stmt, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "bl_order" for t in stmt.targets)
                    and isinstance(stmt.value, ast.Constant)
                ):
                    orders[node.name] = stmt.value.value
    assert orders == {
        "CSW_PT_Extension_Tools_UI_Layout": 3,
        "CSW_PT_Old_Setup_UI_Layout": 4,
    }


@pytest.mark.unit
def test_lights_plus_extension_api_registry_and_cleanup():
    hub = RegistryHub()
    scope = sw_api.scoped("ext_lp", hub=hub)
    scope.register_lights_plus_extension(
        sw_api.LightsPlusExtensionSpec(
            id="lp_late",
            display_name="Late Mode",
            game_ids=("GENSHIN_IMPACT",),
            mode_id="CINEMATIC",
            mode_label="Cinematic",
            version=2,
            order=50,
        )
    )
    scope.register_lights_plus_extension(
        sw_api.LightsPlusExtensionSpec(
            id="lp_all",
            display_name="All Games UI",
            order=10,
        )
    )

    gi_items = hub.lights_plus_for_game("GENSHIN_IMPACT")
    assert [s.id for s in gi_items] == ["lp_all", "lp_late"]
    assert gi_items[0].version == ""
    assert gi_items[1].version == "2"

    hsr_items = hub.lights_plus_for_game("HONKAI_STAR_RAIL")
    assert [s.id for s in hsr_items] == ["lp_all"]

    removed = scope.unregister_all()
    assert removed.get("lights_plus") == 2
    assert hub.lights_plus_for_game("GENSHIN_IMPACT") == []
