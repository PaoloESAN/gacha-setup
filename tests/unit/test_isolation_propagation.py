"""Pure-Python unit tests for isolation worker extension & RigConfig payload propagation."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import GameDefinition, RigConfig, ShaderDefaultOverride
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.domain.game_types import GameType
from setup_wizard.services.isolation.job_payload import (
    collect_extension_context,
    merge_scene_rigger_props_into_rig_config,
    resolve_wizard_operator,
)


@pytest.mark.unit
def test_resolve_wizard_operator_covers_builtins_and_extensions():
    hub = RegistryHub()
    register_builtin_definitions(hub)
    for game in GameType:
        op = resolve_wizard_operator(game.name, hub=hub)
        assert "." in op

    sw_api.register_game(
        GameDefinition(id="EXT_TEST_GAME", display_name="Ext Test", wizard_operator="ext_test.setup_wizard_ui"),
        extension_id="ext_test_addon",
        hub=hub,
    )
    assert resolve_wizard_operator("EXT_TEST_GAME", hub=hub) == "ext_test.setup_wizard_ui"


@pytest.mark.unit
def test_collect_extension_context_and_rig_config_merge(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)
    sw_api.register_game(
        GameDefinition(id="EXT_GAME", display_name="Ext Game", wizard_operator="ext_game.setup"),
        extension_id="my_ext_addon",
        hub=hub,
    )
    sw_api.register_game(
        GameDefinition(id="DISABLED_GAME", display_name="Disabled", wizard_operator="disabled.setup"),
        extension_id="disabled_addon",
        hub=hub,
    )

    store = UserConfigStore(config_dir=tmp_path)
    base_cfg = RigConfig(
        use_arm_ik_poles=True,
        arm_ik_fk_default=1.0,
        default_visible_collections=("Face", "Hair"),
    )
    store.save_rig_config(base_cfg)

    ext_dir = tmp_path / "extensions"
    ext_dir.mkdir()

    payload = collect_extension_context(
        hub=hub,
        extension_dirs=[str(ext_dir)],
        enabled_addon_modules=["setup_wizard", "my_ext_addon"],
        user_store=store,
        rigger_settings={"use_leg_ik_poles": True, "hair_physics_influence": 0.9},
    )

    assert payload["extension_addon_modules"] == ["my_ext_addon"]
    assert payload["local_extension_dirs"] == [str(ext_dir)]
    assert payload["user_config_dir"] == str(tmp_path)
    assert payload["rig_config"]["use_arm_ik_poles"] is True
    assert payload["rig_config"]["use_leg_ik_poles"] is True
    assert payload["rig_config"]["hair_physics_influence"] == pytest.approx(0.9)
    assert payload["rig_config"]["default_visible_collections"] == ["Face", "Hair"]

    # Stored config must remain unmodified by per-scene overlay
    assert store.load_rig_config().use_leg_ik_poles is False


@pytest.mark.unit
def test_merge_scene_rigger_props_does_not_mutate_base():
    base = RigConfig(use_arm_ik_poles=False, allow_arm_ik_stretch=False)
    merged = merge_scene_rigger_props_into_rig_config(
        base, {"use_arm_ik_poles": True, "allow_arm_ik_stretch": True}
    )
    assert base.use_arm_ik_poles is False
    assert base.allow_arm_ik_stretch is False
    assert merged.use_arm_ik_poles is True
    assert merged.allow_arm_ik_stretch is True


@pytest.mark.unit
def test_user_config_store_honors_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("GACHA_SETUP_USER_CONFIG_DIR", str(tmp_path))
    store = UserConfigStore()
    assert store.config_dir == tmp_path
    ov = ShaderDefaultOverride(
        id="locked_test",
        game_id="GENSHIN_IMPACT",
        shader_id="gi_primotoon_v4",
        target_socket="Outline Thickness",
        value=0.15,
        locked=True,
    )
    store.save_shader_defaults([ov])
    assert UserConfigStore().load_shader_defaults() == [ov]
