"""AST architecture guards ensuring refactored core/api/extensions/games stay clean."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from setup_wizard.api.registries import RegistryHub
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.domain.game_types import GameType
from setup_wizard.games import list_builtin_game_modules
from setup_wizard.utilities.shader_capabilities import (
    shader_light_dir_attribute,
    shader_supports_lights_plus,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SETUP_WIZARD = REPO_ROOT / "setup_wizard"

PURE_PYTHON_DIRS = [
    SETUP_WIZARD / "api",
    SETUP_WIZARD / "extensions",
    SETUP_WIZARD / "core",
    SETUP_WIZARD / "games",
]

NO_GLOBAL_SWEEP_DIRS = [
    SETUP_WIZARD / "api",
    SETUP_WIZARD / "extensions",
    SETUP_WIZARD / "core",
    SETUP_WIZARD / "games",
    SETUP_WIZARD / "materials",
    SETUP_WIZARD / "importing",
    SETUP_WIZARD / "rigging",
    SETUP_WIZARD / "ui" / "settings_engine",
]


@pytest.mark.unit
def test_pure_python_packages_have_no_top_level_bpy_imports():
    offenders = []
    for folder in PURE_PYTHON_DIRS:
        for py_file in sorted(folder.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in tree.body:
                if isinstance(node, ast.Import):
                    if any(alias.name == "bpy" or alias.name.startswith("bpy.") for alias in node.names):
                        offenders.append(str(py_file.relative_to(REPO_ROOT)))
                elif isinstance(node, ast.ImportFrom):
                    if node.module == "bpy" or (node.module or "").startswith("bpy."):
                        offenders.append(str(py_file.relative_to(REPO_ROOT)))
    assert not offenders, f"Unexpected top-level bpy imports in pure-Python packages: {offenders}"


@pytest.mark.unit
def test_refactored_packages_have_no_global_bpy_data_material_or_node_group_sweeps():
    offenders = []
    for folder in NO_GLOBAL_SWEEP_DIRS:
        for py_file in sorted(folder.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.For):
                    iter_src = ast.unparse(node.iter) if hasattr(ast, "unparse") else ""
                    if "bpy.data.materials" in iter_src or "bpy.data.node_groups" in iter_src:
                        offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}: {iter_src}")
    assert not offenders, f"Forbidden global bpy.data sweeps found:\n" + "\n".join(offenders)


@pytest.mark.unit
def test_all_11_builtin_games_have_plugin_modules():
    modules = list_builtin_game_modules()
    assert len(modules) == len(GameType) == 11
    assert modules[0] == "genshin"


@pytest.mark.unit
def test_shader_capabilities_driven_by_registry():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    assert shader_supports_lights_plus("GENSHIN_IMPACT", "gi_primotoon_v4", hub=hub) is True
    assert shader_supports_lights_plus("ZENLESS_ZONE_ZERO", "zzz_kythera_v2", hub=hub) is False
    assert shader_light_dir_attribute("ZENLESS_ZONE_ZERO", "zzz_kythera_v2", hub=hub) == "SUN"
    assert shader_light_dir_attribute("SILVER_PALACE", "sp_shader", hub=hub) == "SP_LightDir"


@pytest.mark.unit
def test_legacy_old_setup_panels_and_render_checker_retired():
    assert not (SETUP_WIZARD / "ui" / "ui_render_checker.py").exists()
    offenders = []
    for py_file in sorted((SETUP_WIZARD / "ui").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("_PT_Basic_Setup_Wizard_UI_Layout"):
                offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.name}")
    assert not offenders, f"Legacy Basic Setup panels still present: {offenders}"
