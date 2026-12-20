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
        enable_auto_shoulders=False,
        default_visible_collections=("Face", "Arm.L (FK)", "Hair", "Root"),
        widget_overrides={"root": {"scale": 1.3}},
    )
    fields = rig_config_to_dialog_fields(cfg)
    assert fields["coll_face"] is True
    assert fields["coll_arm_l_fk"] is True
    assert fields["coll_hair"] is True
    assert fields["coll_arm_l_ik"] is False

    rebuilt = dialog_fields_to_rig_config(fields, existing_widget_overrides=cfg.widget_overrides)
    assert rebuilt == cfg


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
