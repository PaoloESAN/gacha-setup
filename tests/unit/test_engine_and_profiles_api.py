"""Unit tests for api.engine (Goo Engine) and CharacterSetupProfile API sync."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from setup_wizard import api as sw_api
from setup_wizard.character_custom_setups import registry as profile_registry
from setup_wizard.extensions.loader import ExtensionLoader


def test_engine_api_capabilities_pure_python():
    caps = sw_api.engine.get_capabilities()
    assert isinstance(caps["is_goo"], bool)
    assert isinstance(caps["eevee_next"], bool)
    assert isinstance(caps["blender_version"], tuple) and len(caps["blender_version"]) == 3
    assert isinstance(caps["available_goo_nodes"], tuple)


def test_apply_goo_link_variants_on_single_material():
    links_made = []

    class _FakeLinks:
        def new(self, src, dst):
            links_made.append((src, dst))

    n_src = SimpleNamespace(outputs={"Shader": "OUT_SHADER"})
    n_dst = SimpleNamespace(inputs={"Surface": "IN_SURFACE"})
    tree = SimpleNamespace(
        nodes={"Src": n_src, "Dst": n_dst},
        links=_FakeLinks(),
        get=lambda key: json.dumps({"native": [["Src", "Shader", "Dst", "Surface"]]})
        if key == "gacha_goo_links"
        else None,
    )
    mat = SimpleNamespace(node_tree=tree)
    count = sw_api.engine.apply_goo_link_variants(mat, prefer_native=True)
    assert count == 1
    assert links_made == [("OUT_SHADER", "IN_SURFACE")]


def test_character_profile_registered_via_api_and_json_syncs_with_registry(tmp_path: Path):
    hub = sw_api.reset_registry_hub()
    scope = sw_api.scoped("ext_mitya_style", hub=hub)

    custom_profile = sw_api.CharacterSetupProfile(
        id="ext_test_hero",
        display_name="Test Hero",
        aliases=("testhero",),
        game_types=("GENSHIN_IMPACT",),
        import_all_uemodels=True,
    )
    scope.register_character_profile(custom_profile)
    assert profile_registry.get_profile_by_id("ext_test_hero") is custom_profile
    assert any(p.id == "ext_test_hero" for p in profile_registry.get_all_profiles())

    scope.unregister_all()
    assert profile_registry.get_profile_by_id("ext_test_hero") is None

    # Declarative character_profiles.json via ExtensionLoader
    pack_dir = tmp_path / "profile_pack"
    pack_dir.mkdir(parents=True)
    (pack_dir / "manifest.json").write_text(
        json.dumps({"id": "profile_pack", "name": "Profile Pack", "version": "1.0.0"}),
        encoding="utf-8",
    )
    (pack_dir / "character_profiles.json").write_text(
        json.dumps(
            [
                {
                    "id": "ext_json_hero",
                    "display_name": "JSON Hero",
                    "aliases": ["jsonhero"],
                    "game_types": ["WUTHERING_WAVES"],
                    "shader_overrides": {"body": {"Roughness": 0.4}},
                }
            ]
        ),
        encoding="utf-8",
    )
    loader = ExtensionLoader(hub=hub, search_dirs=[tmp_path])
    statuses = loader.load_all()
    assert statuses[0].loaded is True
    assert statuses[0].registered_counts["character_profiles"] == 1
    assert hub.character_profiles.get("ext_json_hero") is not None
    loader.unload_pack("profile_pack")
    assert hub.character_profiles.get("ext_json_hero") is None
