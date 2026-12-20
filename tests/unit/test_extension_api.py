"""Unit tests for setup_wizard.api, built-in immutability, RigConfig, and UserConfigStore."""

from __future__ import annotations

from pathlib import Path

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import BuiltInOverwriteError, RegistryHub
from setup_wizard.api.types import (
    GameDefinition,
    MaterialRule,
    RigConfig,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    WidgetPackSpec,
)
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.domain.game_types import GameType


@pytest.mark.unit
def test_builtin_definitions_cover_all_games_and_real_assets():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    expected_games = {g.name for g in GameType}
    assert set(hub.games.ids()) == expected_games

    # Unified default bone shapes: Genshin Impact RootShape.blend
    default_pack = hub.widget_packs.get("default_genshin")
    assert default_pack is not None
    assert default_pack.builtin is True
    assert Path(default_pack.blend_path).is_file()

    # Every built-in shader blend file exists on disk
    for shader in hub.shaders.values():
        assert shader.builtin is True
        assert Path(shader.blend_path).is_file(), f"Missing shader blend: {shader.blend_path}"


@pytest.mark.unit
def test_builtin_games_and_shaders_are_immutable():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    with pytest.raises(BuiltInOverwriteError):
        sw_api.register_game(
            GameDefinition(id="GENSHIN_IMPACT", display_name="Hijacked GI"),
            extension_id="evil_addon",
            hub=hub,
        )

    with pytest.raises(BuiltInOverwriteError):
        sw_api.register_shader(
            ShaderDefinition(id="gi_primotoon_v4", game_id="GENSHIN_IMPACT", display_name="Hijacked Shader"),
            extension_id="evil_addon",
            hub=hub,
        )

    with pytest.raises(BuiltInOverwriteError):
        hub.games.unregister("GENSHIN_IMPACT")

    # Frozen dataclasses cannot be mutated in place
    gi = hub.games.get("GENSHIN_IMPACT")
    with pytest.raises(Exception):
        gi.display_name = "Mutated"  # type: ignore[misc]


@pytest.mark.unit
def test_external_extension_registers_and_unregisters_atomically():
    hub = RegistryHub()
    register_builtin_definitions(hub)
    ext_id = "my_custom_ext"

    sw_api.register_game(
        GameDefinition(id="CUSTOM_GAME", display_name="Custom Game"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(id="gi_alt_toon", game_id="GENSHIN_IMPACT", display_name="Alt Toon Shader"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_material_rule(
        MaterialRule(id="gi_alt_rule", game_id="GENSHIN_IMPACT", role="body", priority=10),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_texture_resolver(
        TextureResolverSpec(id="gi_alt_tex", game_id="GENSHIN_IMPACT", slot_mappings={"diffuse": ("_D",)}),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec(id="custom_rig", game_id="CUSTOM_GAME", display_name="Custom Rig"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_widget_pack(
        WidgetPackSpec(id="custom_widgets", display_name="Custom Widgets", source_type="procedural"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_settings_section(
        SettingsSectionSpec(id="custom_sec", game_id="GENSHIN_IMPACT", title="Custom Controls"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_shader_default_override(
        ShaderDefaultOverride(
            id="user_rim",
            game_id="GENSHIN_IMPACT",
            shader_id="gi_primotoon_v4",
            target_socket="Rim Scale",
            value=(0.5, 0.5, 0.0),
            locked=True,
        ),
        extension_id=ext_id,
        hub=hub,
    )

    assert "CUSTOM_GAME" in hub.games
    assert "gi_alt_toon" in {s.id for s in hub.shaders_for_game("GENSHIN_IMPACT")}
    assert ext_id in hub.list_extensions()

    removed = sw_api.unregister_extension(ext_id, hub=hub)
    assert removed["games"] == 1
    assert removed["shaders"] == 1
    assert "CUSTOM_GAME" not in hub.games
    assert "GENSHIN_IMPACT" in hub.games
    assert "default_genshin" in hub.widget_packs
    assert ext_id not in hub.list_extensions()


@pytest.mark.unit
def test_rig_config_roundtrip_and_user_store_persistence(tmp_path):
    store = UserConfigStore(config_dir=tmp_path)
    cfg = RigConfig(
        widget_pack_id="default_genshin",
        use_arm_ik_poles=True,
        use_leg_ik_poles=True,
        arm_ik_fk_default=1.0,
        allow_arm_ik_stretch=True,
        default_visible_collections=("Face", "Arm.L (FK)", "Hair"),
        widget_overrides={"root": {"scale": 1.25}},
    )
    store.save_rig_config(cfg)
    store.save_rig_preset("FK + Poles", cfg)

    loaded = store.load_rig_config()
    assert loaded == cfg
    presets = store.list_rig_presets()
    assert presets["FK + Poles"] == cfg

    ov = ShaderDefaultOverride(
        id="gi_outline_lock",
        game_id="GENSHIN_IMPACT",
        shader_id="gi_primotoon_v4",
        target_socket="Outline Thickness",
        value=0.18,
        locked=True,
    )
    store.save_shader_defaults([ov])
    store.set_preferred_shader("genshin_impact", "gi_starriia_v34")

    assert store.load_shader_defaults() == [ov]
    assert store.get_preferred_shader("GENSHIN_IMPACT") == "gi_starriia_v34"
