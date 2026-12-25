"""Pure-Python unit tests for GameDefinition.short_name and Setup / Saved .blend directory helpers."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.paths import (
    build_saved_blend_destination,
    build_setup_cache_signature,
    find_cached_library_entry,
    get_game_short_name,
    normalize_source_path,
    resolve_setup_start_directory,
    sanitize_filename,
)


@pytest.mark.unit
def test_all_builtin_games_have_unique_short_names():
    hub = RegistryHub()
    register_builtin_definitions(hub)
    expected = {
        "GENSHIN_IMPACT": "genshin",
        "HONKAI_STAR_RAIL": "hsr",
        "ZENLESS_ZONE_ZERO": "zzz",
        "WUTHERING_WAVES": "wuwa",
        "NEVERNESS_TO_EVERNESS": "nte",
        "ARKNIGHTS_ENDFIELD": "ake",
        "PUNISHING_GRAY_RAVEN": "pgr",
        "HONKAI_IMPACT_3RD": "hi3",
        "HONKAI_NEXUS_ANIMA": "hna",
        "MILASTRA_WONDERLAND": "milastra",
        "SILVER_PALACE": "sp",
    }
    seen = set()
    for game_id, short in expected.items():
        gdef = hub.games.get(game_id)
        assert gdef is not None, f"Missing built-in game {game_id}"
        assert gdef.short_name == short, f"{game_id}: expected {short!r}, got {gdef.short_name!r}"
        assert get_game_short_name(game_id, hub=hub) == short
        assert short not in seen
        seen.add(short)


@pytest.mark.unit
def test_extension_short_name_and_slug_fallback():
    hub = RegistryHub()
    sw_api.register_game(
        sw_api.GameDefinition(id="STRINOVA_GAME", display_name="Strinova", short_name="strv"),
        extension_id="ext_s",
        hub=hub,
    )
    sw_api.register_game(
        sw_api.GameDefinition(id="MY_CUSTOM_GAME", display_name="Custom"),
        extension_id="ext_c",
        hub=hub,
    )
    assert get_game_short_name("STRINOVA_GAME", hub=hub) == "strv"
    assert get_game_short_name("MY_CUSTOM_GAME", hub=hub) == "my_custom_game"
    assert get_game_short_name("", hub=hub) == "other"


@pytest.mark.unit
def test_resolve_setup_start_directory_and_saved_blend_destination(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)

    # Without parent dir set
    assert resolve_setup_start_directory("GENSHIN_IMPACT", "", hub=hub) == ""
    assert build_saved_blend_destination("", "GENSHIN_IMPACT", "Candace", hub=hub) is None

    # With parent dir but no genshin/ subfolder -> falls back to parent dir
    assert resolve_setup_start_directory("GENSHIN_IMPACT", str(tmp_path), hub=hub) == str(tmp_path)

    # With genshin/ subfolder -> jumps straight into genshin/
    gi_sub = tmp_path / "genshin"
    gi_sub.mkdir()
    assert resolve_setup_start_directory("GENSHIN_IMPACT", str(tmp_path), hub=hub) == str(gi_sub)

    # Non-existent configured dir -> ""
    assert resolve_setup_start_directory("GENSHIN_IMPACT", str(tmp_path / "missing"), hub=hub) == ""

    # Saved .blend destination organizes under <parent>/<short_name>/<sanitized>.blend
    dest = build_saved_blend_destination(str(tmp_path), "HONKAI_STAR_RAIL", 'Firefly: "Spring"', hub=hub)
    assert dest == tmp_path / "hsr" / "Firefly_ _Spring.blend"
    assert sanitize_filename("  ...  ") == "Character"


@pytest.mark.unit
def test_general_prefs_directory_fields_roundtrip():
    prefs = sw_api.GeneralPreferences(
        default_game_id="GENSHIN_IMPACT",
        setup_start_directory="D:/chars",
        saved_blends_directory="D:/saved_blends",
    )
    restored = sw_api.GeneralPreferences.from_dict(prefs.to_dict())
    assert restored.setup_start_directory == "D:/chars"
    assert restored.saved_blends_directory == "D:/saved_blends"

    legacy = sw_api.GeneralPreferences.from_dict({"default_game_id": "GENSHIN_IMPACT"})
    assert legacy.setup_start_directory == ""
    assert legacy.saved_blends_directory == ""


@pytest.mark.unit
def test_setup_cache_lookup_and_signature(tmp_path):
    blend = tmp_path / "genshin" / "Mitya.blend"
    blend.parent.mkdir(parents=True)
    blend.write_bytes(b"BLENDER")

    source = str(tmp_path / "chars" / "Mitya" / "Mitya.fbx")
    sig_default = build_setup_cache_signature(
        "GENSHIN_IMPACT",
        {"gi_shader_type": "FESTIVITY", "disable_rigging": False},
    )
    sig_alt_shader = build_setup_cache_signature(
        "GENSHIN_IMPACT",
        {"gi_shader_type": "HOYOTOON", "disable_rigging": False},
    )
    sig_no_rig = build_setup_cache_signature(
        "GENSHIN_IMPACT",
        {"gi_shader_type": "FESTIVITY", "disable_rigging": True},
    )
    assert sig_default != sig_alt_shader
    assert sig_default != sig_no_rig

    entry = {
        "name": "Mitya",
        "game": "GENSHIN_IMPACT",
        "filepath": str(blend),
        "source_path": normalize_source_path(source),
        "addon_version": "4.0.0",
        "setup_signature": sig_default,
        "blender": [4, 5, 14],
    }

    # Exact match -> cache hit
    hit = find_cached_library_entry(
        [entry],
        source_path=source,
        game_type="GENSHIN_IMPACT",
        addon_version="4.0.0",
        setup_signature=sig_default,
        blender_version=(4, 5, 14),
    )
    assert hit is not None
    assert hit["filepath"] == str(blend)

    # Different addon version -> cache miss
    assert (
        find_cached_library_entry(
            [entry],
            source_path=source,
            game_type="GENSHIN_IMPACT",
            addon_version="3.9.6",
            setup_signature=sig_default,
            blender_version=(4, 5, 14),
        )
        is None
    )

    # Different source path -> cache miss
    assert (
        find_cached_library_entry(
            [entry],
            source_path=str(tmp_path / "chars" / "Other" / "Other.fbx"),
            game_type="GENSHIN_IMPACT",
            addon_version="4.0.0",
            setup_signature=sig_default,
            blender_version=(4, 5, 14),
        )
        is None
    )

    # Different setup signature -> cache miss
    assert (
        find_cached_library_entry(
            [entry],
            source_path=source,
            game_type="GENSHIN_IMPACT",
            addon_version="4.0.0",
            setup_signature=sig_alt_shader,
            blender_version=(4, 5, 14),
        )
        is None
    )
    assert (
        find_cached_library_entry(
            [entry],
            source_path=source,
            game_type="GENSHIN_IMPACT",
            addon_version="4.0.0",
            setup_signature=sig_no_rig,
            blender_version=(4, 5, 14),
        )
        is None
    )

    # Deleted .blend file -> cache miss
    blend.unlink()
    assert (
        find_cached_library_entry(
            [entry],
            source_path=source,
            game_type="GENSHIN_IMPACT",
            addon_version="4.0.0",
            setup_signature=sig_default,
            blender_version=(4, 5, 14),
        )
        is None
    )
