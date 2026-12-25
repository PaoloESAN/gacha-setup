"""Unit tests for Character Settings categories and visibility gating."""

from __future__ import annotations

from setup_wizard import api as sw_api
from setup_wizard.ui.settings_engine.bindings import (
    STANDARD_SETTINGS_CATEGORIES,
    draw_animate_mode_button,
    draw_hair_clothes_physics_section,
    draw_registered_extension_sections,
    is_settings_category_visible,
    list_all_settings_categories,
    refresh_settings_categories_cache,
)


class _FakeLayout:
    def __init__(self):
        self.calls = []

    def operator(self, *args, **kwargs):
        self.calls.append(("operator", args, kwargs))
        return self

    def box(self):
        sub = _FakeLayout()
        self.calls.append(("box", sub))
        return sub

    def column(self, align=True):
        return self

    def label(self, text="", icon="NONE"):
        self.calls.append(("label", text, icon))


def test_general_prefs_roundtrip_includes_categories_and_ext_updates():
    prefs = sw_api.GeneralPreferences(
        default_game_id="GENSHIN_IMPACT",
        hidden_settings_categories=("animate_mode", "outlines"),
        check_extension_updates=True,
    )
    restored = sw_api.GeneralPreferences.from_dict(prefs.to_dict())
    assert restored.hidden_settings_categories == ("animate_mode", "outlines")
    assert restored.check_extension_updates is True

    # Backward compatibility with older general.json missing new keys
    legacy = sw_api.GeneralPreferences.from_dict({"default_game_id": "HONKAI_STAR_RAIL"})
    assert legacy.hidden_settings_categories == ()
    assert legacy.check_extension_updates is False


def test_standard_and_custom_settings_categories_gating():
    ids = [cid for cid, _label, _icon in STANDARD_SETTINGS_CATEGORIES]
    assert "animate_mode" in ids
    assert "lighting" in ids
    assert "face" in ids
    assert "shader" in ids
    assert "outlines" in ids
    assert "physics" in ids
    assert "extras" not in ids
    assert len(ids) == 6

    hub = sw_api.reset_registry_hub()
    sw_api.register_settings_section(
        sw_api.SettingsSectionSpec(
            id="ext_weather",
            game_id="MY_GAME",
            title="Weather",
            category="weather_fx",
            draw_callback=lambda box, ctx, arm: box.label(text="Rain"),
        ),
        extension_id="ext_test",
        hub=hub,
    )
    sw_api.register_settings_section(
        sw_api.SettingsSectionSpec(
            id="ext_pose_tools",
            game_id="MY_GAME",
            title="Pose Tools",
            draw_callback=lambda box, ctx, arm: box.label(text="Pose"),
        ),
        extension_id="ext_pose",
        hub=hub,
    )
    all_cats = {cid: label for cid, label, _i in list_all_settings_categories(hub=hub)}
    assert "weather_fx" in all_cats
    assert "ext_pose_tools" in all_cats
    assert all_cats["ext_pose_tools"] == "Pose Tools"

    try:
        refresh_settings_categories_cache(["animate_mode", "physics", "weather_fx", "ext_pose_tools"])
        assert is_settings_category_visible("animate_mode") is False
        assert is_settings_category_visible("physics") is False
        assert is_settings_category_visible("weather_fx") is False
        assert is_settings_category_visible("ext_pose_tools") is False
        assert is_settings_category_visible("lighting") is True

        layout = _FakeLayout()
        assert draw_animate_mode_button(layout, None, None, is_active=False) is False
        assert draw_hair_clothes_physics_section(layout, None) is False
        assert draw_registered_extension_sections(layout, None, None, "MY_GAME", hub=hub, include_profile_ui=False) == 0
        assert layout.calls == []

        refresh_settings_categories_cache(["weather_fx"])
        assert draw_registered_extension_sections(layout, None, None, "MY_GAME", hub=hub, include_profile_ui=False) == 1
        assert len(layout.calls) == 1

        refresh_settings_categories_cache([])
        assert draw_registered_extension_sections(layout, None, None, "MY_GAME", hub=hub, include_profile_ui=False) == 2
    finally:
        refresh_settings_categories_cache([])
