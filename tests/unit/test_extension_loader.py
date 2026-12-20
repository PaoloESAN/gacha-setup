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


@pytest.mark.unit
def test_utilities_json_validation_and_builtin_protection(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)

    # Invalid operator format must fail cleanly
    invalid_pack = tmp_path / "invalid_util"
    invalid_pack.mkdir()
    _write_json(invalid_pack / "manifest.json", {"id": "invalid_util", "name": "Invalid Util"})
    _write_json(invalid_pack / "utilities.json", [{"id": "bad_op", "operator": "no_dot_operator"}])

    # Built-in utility overwrite must fail cleanly
    overwrite_pack = tmp_path / "overwrite_util"
    overwrite_pack.mkdir()
    _write_json(overwrite_pack / "manifest.json", {"id": "overwrite_util", "name": "Overwrite Util"})
    _write_json(overwrite_pack / "utilities.json", [{"id": "apply_vmd", "operator": "evil.op"}])

    loader = ExtensionLoader(hub=hub, search_dirs=[tmp_path])
    statuses = {s.extension_id: s for s in loader.load_all()}

    assert statuses["invalid_util"].loaded is False
    assert "category.name" in statuses["invalid_util"].error
    assert statuses["overwrite_util"].loaded is False
    assert "Cannot overwrite built-in" in statuses["overwrite_util"].error
    assert hub.utilities.get("apply_vmd").operator == "setup_wizard.apply_vmd"


@pytest.mark.unit
def test_multi_extension_utilities_auto_namespace_and_module_isolation(tmp_path):
    hub = RegistryHub()
    register_builtin_definitions(hub)

    for ext_id, marker in (("ext_a", "FROM_A"), ("ext_b", "FROM_B")):
        pack = tmp_path / ext_id
        pack.mkdir()
        _write_json(pack / "manifest.json", {"id": ext_id, "name": ext_id.upper()})
        _write_json(
            pack / "utilities.json",
            [{"id": "apply_pose", "display_name": f"Pose {marker}", "operator": f"{ext_id}.apply_pose", "order": 50}],
        )
        (pack / "helpers.py").write_text(f"MARKER = '{marker}'\n", encoding="utf-8")
        (pack / "extension.py").write_text(
            "from . import helpers\n"
            "SEEN = helpers.MARKER\n"
            "def register(api):\n"
            "    pass\n"
            "def unregister(api):\n"
            "    pass\n",
            encoding="utf-8",
        )

    loader = ExtensionLoader(hub=hub, search_dirs=[tmp_path])
    statuses = {s.extension_id: s for s in loader.load_all()}

    assert statuses["ext_a"].loaded is True
    assert statuses["ext_b"].loaded is True
    assert statuses["ext_a"].registered_counts["utilities"] == 1
    assert statuses["ext_b"].registered_counts["utilities"] == 1

    # Both extensions coexist without overwriting each other
    assert "apply_pose" in hub.utilities
    assert "ext_b:apply_pose" in hub.utilities
    assert hub.utilities.get("apply_pose").operator == "ext_a.apply_pose"
    assert hub.utilities.get("ext_b:apply_pose").operator == "ext_b.apply_pose"

    # Relative sibling imports stay isolated per extension
    assert loader._loaded_modules["ext_a"].SEEN == "FROM_A"
    assert loader._loaded_modules["ext_b"].SEEN == "FROM_B"

    # Unloading ext_b leaves ext_a intact
    loader.unload_pack("ext_b")
    assert "apply_pose" in hub.utilities
    assert "ext_b:apply_pose" not in hub.utilities
    assert "_sw_ext_ext_b" not in __import__("sys").modules
    assert "_sw_ext_ext_a" in __import__("sys").modules

    loader.unload_all()
    assert "apply_pose" not in hub.utilities
