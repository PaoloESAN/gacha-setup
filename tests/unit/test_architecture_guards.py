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
    SETUP_WIZARD / "ui",
]

NO_GLOBAL_SWEEP_FILES = [
    SETUP_WIZARD / "materials" / "texture_import_setup" / "material_default_value_setters.py",
    SETUP_WIZARD / "materials" / "material_data_import_setup" / "game_material_data_importers.py",
    SETUP_WIZARD / "materials" / "material_data_import_setup" / "material_data_applier.py",
    SETUP_WIZARD / "materials" / "replace_default_materials_setup" / "game_default_material_replacers.py",
    SETUP_WIZARD / "materials" / "texture_import_setup" / "outline_texture_importers.py",
    SETUP_WIZARD / "materials" / "texture_import_setup" / "game_texture_importers.py",
    SETUP_WIZARD / "materials" / "texture_import_setup" / "texture_importer_types.py",
    SETUP_WIZARD / "materials" / "geometry_nodes_setup" / "geometry_nodes_setups.py",
    SETUP_WIZARD / "operators" / "genshin_import_character_model.py",
    SETUP_WIZARD / "materials" / "outline_import_setup" / "outline_importers.py",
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
    targets = []
    for folder in NO_GLOBAL_SWEEP_DIRS:
        targets.extend(sorted(folder.rglob("*.py")))
    targets.extend(NO_GLOBAL_SWEEP_FILES)
    for py_file in targets:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, (ast.For, ast.comprehension)):
                # Literal lists/tuples of single-key .get(...) lookups are not global sweeps.
                if isinstance(node.iter, (ast.List, ast.Tuple)) and all(
                    isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == "get"
                    for e in node.iter.elts
                ):
                    continue
                iter_src = ast.unparse(node.iter) if hasattr(ast, "unparse") else ""
                if "bpy.data.materials" in iter_src or "bpy.data.node_groups" in iter_src:
                    ln = getattr(node, "lineno", getattr(node.iter, "lineno", 0))
                    offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{ln}: {iter_src}")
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


@pytest.mark.unit
def test_character_settings_panels_have_no_synchronous_pull_in_draw():
    forbidden_calls = {"_sync_nte_scene_props", "patch_all_rimlight_groups_for_blender"}
    offenders = []

    def _scan_body(stmts, label):
        for stmt in stmts:
            # Skip nested lambdas/defs passed into deferred timers
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(stmt):
                if isinstance(node, ast.Lambda):
                    continue
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        name = node.func.id
                    elif isinstance(node.func, ast.Attribute):
                        name = node.func.attr
                    else:
                        continue
                    if (name.startswith("pull_") and name.endswith("_panel_values")) or name in forbidden_calls:
                        # Ignore if nested inside a Lambda argument
                        if any(
                            isinstance(p, ast.Lambda)
                            for p in ast.walk(stmt)
                            if p is not node and node in list(ast.walk(p))
                        ):
                            continue
                        offenders.append(f"{label}:{node.lineno}: {name}")

    for py_file in sorted((SETUP_WIZARD / "ui").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and any("Panel" in ast.unparse(b) for b in node.bases):
                for m in node.body:
                    if isinstance(m, ast.FunctionDef) and m.name == "draw":
                        _scan_body(m.body, f"{py_file.name}:{node.name}.draw")
            elif isinstance(node, ast.FunctionDef) and node.name.startswith("draw_") and node.name.endswith("_character_settings"):
                _scan_body(node.body, f"{py_file.name}:{node.name}")

    assert not offenders, "Synchronous pull/patch calls inside Panel.draw:\n" + "\n".join(offenders)


@pytest.mark.unit
def test_all_internal_setup_wizard_imports_resolve_to_existing_modules():
    """Every absolute or relative internal import inside setup_wizard/ must resolve to an existing file/package."""
    broken = []
    for py_file in sorted(SETUP_WIZARD.rglob("*.py")):
        rel_parts = list(py_file.relative_to(REPO_ROOT).with_suffix("").parts)
        pkg_parts = rel_parts[:-1]
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            mod = node.module or ""
            if node.level > 0:
                if node.level - 1 > len(pkg_parts):
                    broken.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}: relative level {node.level} escapes package")
                    continue
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                target_parts = base + ([p for p in mod.split(".") if p] if mod else [])
            elif mod.startswith("setup_wizard."):
                target_parts = mod.split(".")
            else:
                continue

            if not target_parts or target_parts[0] != "setup_wizard":
                continue

            target_path = REPO_ROOT.joinpath(*target_parts)
            # Valid if target is a .py module, a package (__init__.py), or a namespace dir (like setup_wizard/ui)
            if target_path.with_suffix(".py").is_file() or target_path.is_dir():
                continue
            broken.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}: unresolved import '{'.'.join(target_parts)}'")

    assert not broken, "Broken internal imports inside setup_wizard/:\n" + "\n".join(broken)


@pytest.mark.unit
def test_character_settings_ui_hot_paths_stay_cached():
    """Prevent UI poll/draw regressions that scan every Geometry Nodes tree per redraw."""
    new_lights_src = (REPO_ROOT / "setup_wizard" / "utilities" / "new_lights.py").read_text(encoding="utf-8")
    # GACHA_PT_NPRLightSettings.poll must short-circuit on obj.type != 'LIGHT' BEFORE is_kythera_character
    poll_idx = new_lights_src.index("class GACHA_PT_NPRLightSettings")
    poll_body = new_lights_src[poll_idx : poll_idx + 800]
    light_check = poll_body.index("obj.type != 'LIGHT'")
    kythera_check = poll_body.index("is_kythera_character")
    assert light_check < kythera_check, (
        "GACHA_PT_NPRLightSettings.poll() must reject non-LIGHT objects before calling is_kythera_character()"
    )
    assert "_KYTHERA_CACHE" in new_lights_src, "is_kythera_character() must remain cached"

    csu_src = (REPO_ROOT / "setup_wizard" / "ui" / "character_settings_utils.py").read_text(encoding="utf-8")
    assert "_MATS_CACHE" in csu_src, "get_character_materials() must remain cached"
    assert "_clear_lights_cache" in csu_src, "invalidate_caches() must clear new_lights caches"


@pytest.mark.unit
def test_isolated_runner_no_undefined_names():
    """Catch NameError regressions (e.g. undefined `game_type`) in isolated_runner.py."""
    import builtins

    runner_path = REPO_ROOT / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"
    tree = ast.parse(runner_path.read_text(encoding="utf-8"), filename=str(runner_path))
    builtin_names = set(dir(builtins))

    # Collect module-level bindings
    module_defined: set[str] = set(builtin_names)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module_defined.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module_defined.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                module_defined.add(alias.asname or alias.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                for sub in ast.walk(t):
                    if isinstance(sub, ast.Name):
                        module_defined.add(sub.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            module_defined.add(node.target.id)

    def _collect_local_defs(fn_node: ast.AST) -> set[str]:
        defined: set[str] = set()
        if isinstance(fn_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for arg in (
                list(fn_node.args.posonlyargs)
                + list(fn_node.args.args)
                + list(fn_node.args.kwonlyargs)
            ):
                defined.add(arg.arg)
            if fn_node.args.vararg:
                defined.add(fn_node.args.vararg.arg)
            if fn_node.args.kwarg:
                defined.add(fn_node.args.kwarg.arg)
        for n in ast.walk(fn_node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                defined.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not fn_node:
                defined.add(n.name)
                for arg in (
                    list(n.args.posonlyargs)
                    + list(n.args.args)
                    + list(n.args.kwonlyargs)
                ):
                    defined.add(arg.arg)
                if n.args.vararg:
                    defined.add(n.args.vararg.arg)
                if n.args.kwarg:
                    defined.add(n.args.kwarg.arg)
            elif isinstance(n, ast.ClassDef) and n is not fn_node:
                defined.add(n.name)
            elif isinstance(n, ast.ExceptHandler) and n.name:
                defined.add(n.name)
            elif isinstance(n, ast.Import):
                for alias in n.names:
                    defined.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom):
                for alias in n.names:
                    defined.add(alias.asname or alias.name)
            elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                for gen in n.generators:
                    for sub in ast.walk(gen.target):
                        if isinstance(sub, ast.Name):
                            defined.add(sub.id)
            elif isinstance(n, ast.Lambda):
                for arg in n.args.args:
                    defined.add(arg.arg)
        return defined

    undefined = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        allowed = module_defined | _collect_local_defs(node)
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                if sub.id not in allowed:
                    undefined.append(f"isolated_runner.py:{sub.lineno} in {node.name}(): undefined name '{sub.id}'")

    assert not undefined, "Undefined variable references in isolated_runner.py:\n" + "\n".join(undefined)


@pytest.mark.unit
def test_extension_bl_info_deletion_safety():
    """Blender 4.2+/5.x deletes `mod.bl_info` on extension packages right before `register()`.

    Ensure `bl_info` remains an AST dict literal (for Blender 4.1), `ADDON_INFO` is
    defined, `register()` never reads `bl_info`, and no submodule imports `bl_info`
    from `setup_wizard`.
    """
    init_path = REPO_ROOT / "setup_wizard" / "__init__.py"
    init_tree = ast.parse(init_path.read_text(encoding="utf-8"), filename=str(init_path))

    bl_info_assign = next(
        (
            n for n in init_tree.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "bl_info" for t in n.targets)
        ),
        None,
    )
    assert bl_info_assign is not None, "setup_wizard/__init__.py must define bl_info"
    # Must be parseable by ast.literal_eval for Blender 4.1 addon_utils
    parsed = ast.literal_eval(bl_info_assign.value)
    assert isinstance(parsed, dict) and "version" in parsed

    # register() must never reference `bl_info` directly
    for node in ast.walk(init_tree):
        if isinstance(node, ast.FunctionDef) and node.name == "register":
            bad_refs = [
                sub.lineno
                for sub in ast.walk(node)
                if isinstance(sub, ast.Name) and sub.id == "bl_info"
            ]
            assert not bad_refs, f"register() references bl_info directly at lines {bad_refs} (use ADDON_INFO)"

    # No submodule may do `from setup_wizard import bl_info` or `from .. import bl_info`
    bad_imports = []
    for py_file in sorted(SETUP_WIZARD.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if any(a.name == "bl_info" for a in node.names):
                    bad_imports.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
    assert not bad_imports, (
        "Submodules must import ADDON_INFO instead of bl_info (deleted by Blender 4.2+/5.x extensions): "
        + ", ".join(bad_imports)
    )



def test_global_settings_shaders_tab_uses_uniform_dropdowns_only():
    """Enforce normalized UI in Global Settings -> Shaders:
    - Every game's default shader selector MUST be a native EnumProperty dropdown (`prop(..., 'shader_id')`)
      inside the single `Default Shaders` box — never inline toggle buttons (`operator(...)`) or static text.
    - Legacy `Universal Multishader` and `Games with Extension Shaders` boxes must stay retired.
    - Developer-only base shaders (`user_selectable=False`) must never appear in user shader selectors.
    """
    path = SETUP_WIZARD / "ui" / "global_settings.py"
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))

    draw_fn = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_draw_shaders_tab":
            draw_fn = node
            break
    assert draw_fn is not None, "_draw_shaders_tab not found in setup_wizard/ui/global_settings.py"

    fn_src = ast.get_source_segment(src, draw_fn) or ""
    assert "Universal Multishader" not in fn_src, (
        "_draw_shaders_tab must not reintroduce the retired 'Universal Multishader' box; "
        "universal user shaders appear per-game inside 'Default Shaders'."
    )
    assert "Games with Extension Shaders" not in fn_src, (
        "_draw_shaders_tab must not reintroduce a separate 'Games with Extension Shaders' box; "
        "all games belong inside 'Default Shaders' with uniform dropdowns."
    )

    op_calls = []
    has_extra_dropdown = False
    for sub in ast.walk(draw_fn):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
            if sub.func.attr == "operator":
                op_calls.append(sub.lineno)
            elif sub.func.attr == "prop" and len(sub.args) >= 2:
                if isinstance(sub.args[1], ast.Constant) and sub.args[1].value == "shader_id":
                    has_extra_dropdown = True

    assert not op_calls, (
        f"_draw_shaders_tab must use uniform EnumProperty dropdowns (.prop), not inline buttons (.operator) "
        f"at line(s): {op_calls}"
    )
    assert has_extra_dropdown, (
        "_draw_shaders_tab must draw extra games' shader selectors via `prop(item, 'shader_id', ...)` dropdowns."
    )



