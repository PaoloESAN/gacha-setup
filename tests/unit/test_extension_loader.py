"""Unit tests for local extension pack discovery, declarative JSON loading, and error isolation."""

from __future__ import annotations

import json

import pytest

from setup_wizard.api.registries import RegistryHub
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.extensions.loader import ExtensionLoader


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.unit
def test_extension_loader_loads_and_unloads_declarative_pack_and_python_entry(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)

    pack = tmp_path / "demo_pack"
    pack.mkdir()
    _write_json(pack / "manifest.json", {"id": "demo_pack", "name": "Demo Pack", "version": "1.0.0"})
    _write_json(pack / "games.json", [{"id": "DEMO_GAME", "display_name": "Demo Game"}])
    _write_json(
        pack / "shaders.json",
        [{"id": "demo_shader", "game_id": "GENSHIN_IMPACT", "display_name": "Demo Alt Shader", "blend_path": "s.blend"}],
    )
    _write_json(pack / "material_rules.json", [{"id": "demo_rule", "game_id": "DEMO_GAME", "role": "body"}])
    _write_json(
        pack / "shader_defaults.json",
        [{"id": "demo_def", "game_id": "DEMO_GAME", "shader_id": "demo_shader", "target_socket": "Rim", "value": 0.2}],
    )
    _write_json(
        pack / "widget_packs.json",
        [{"id": "demo_widgets", "display_name": "Demo Widgets", "source_type": "procedural"}],
    )
    (pack / "extension.py").write_text(
        "CALLED = []\n"
        "def register(api):\n"
        "    CALLED.append('reg')\n"
        "def unregister(api):\n"
        "    CALLED.append('unreg')\n",
        encoding="utf-8",
    )

    loader = ExtensionLoader(hub=hub, search_dirs=[tmp_path])
    statuses = loader.load_all()
    assert len(statuses) == 1
    assert statuses[0].loaded is True
    assert statuses[0].error == ""
    assert "DEMO_GAME" in hub.games
    assert "demo_shader" in hub.shaders
    assert "demo_rule" in hub.material_rules
    assert "demo_widgets" in hub.widget_packs
    assert hub.games.is_builtin("DEMO_GAME") is False

    loader.unload_all()
    assert "DEMO_GAME" not in hub.games
    assert "demo_shader" not in hub.shaders
    assert "GENSHIN_IMPACT" in hub.games


@pytest.mark.unit
def test_extension_loader_isolates_overwrite_attempts_and_broken_packs(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)

    # Bad pack attempting to overwrite built-in GENSHIN_IMPACT
    bad_pack = tmp_path / "a_bad_pack"
    bad_pack.mkdir()
    _write_json(bad_pack / "manifest.json", {"id": "bad_pack", "name": "Bad Pack"})
    _write_json(bad_pack / "games.json", [{"id": "GENSHIN_IMPACT", "display_name": "Overwrite!"}])

    # Broken JSON pack
    broken_pack = tmp_path / "b_broken_pack"
    broken_pack.mkdir()
    (broken_pack / "manifest.json").write_text("{not valid json", encoding="utf-8")

    # Good sibling pack must still load cleanly
    good_pack = tmp_path / "c_good_pack"
    good_pack.mkdir()
    _write_json(good_pack / "manifest.json", {"id": "good_pack", "name": "Good Pack"})
    _write_json(good_pack / "games.json", [{"id": "GOOD_GAME", "display_name": "Good Game"}])

    loader = ExtensionLoader(hub=hub, search_dirs=[tmp_path])
    statuses = {s.extension_id: s for s in loader.load_all()}

    assert statuses["bad_pack"].loaded is False
    assert "Cannot overwrite built-in" in statuses["bad_pack"].error
    assert hub.games.get("GENSHIN_IMPACT").display_name == "Genshin Impact"

    assert statuses["b_broken_pack"].loaded is False
    assert statuses["b_broken_pack"].error

    assert statuses["good_pack"].loaded is True
    assert "GOOD_GAME" in hub.games
