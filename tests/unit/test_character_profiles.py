"""Unit contract tests for all built-in character-specific setup profiles.

Auto-discovers every module under ``setup_wizard/character_custom_setups/profiles/``
so any new character profile added in the future is automatically validated.
"""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


PROFILES_DIR = (
    Path(__file__).resolve().parents[2]
    / "setup_wizard"
    / "character_custom_setups"
    / "profiles"
)


def _iter_profile_files():
    return sorted(
        p for p in PROFILES_DIR.glob("*.py")
        if p.name != "__init__.py" and not p.name.startswith("_")
    )


def _load_all_profiles_with_fake_bpy():
    from setup_wizard.character_custom_setups import registry

    prev = {k: sys.modules.get(k) for k in ("bpy", "bmesh", "mathutils", "mathutils.kdtree")}
    fake_bpy = SimpleNamespace(
        props=SimpleNamespace(
            BoolProperty=lambda **kw: None,
            FloatProperty=lambda **kw: None,
            IntProperty=lambda **kw: None,
            StringProperty=lambda **kw: None,
            EnumProperty=lambda **kw: None,
            FloatVectorProperty=lambda **kw: None,
        ),
        types=SimpleNamespace(
            Operator=object,
            Panel=object,
            PropertyGroup=object,
            Scene=SimpleNamespace(),
            Object=SimpleNamespace(),
        ),
        data=SimpleNamespace(objects=[], materials=[], node_groups=[], images=[]),
        context=SimpleNamespace(scene=None),
        utils=SimpleNamespace(register_class=lambda cls: None, unregister_class=lambda cls: None),
    )
    sys.modules["bpy"] = fake_bpy
    sys.modules["bmesh"] = SimpleNamespace(new=lambda: None)
    sys.modules["mathutils"] = SimpleNamespace(Vector=tuple, Matrix=tuple, __path__=[])
    sys.modules["mathutils.kdtree"] = SimpleNamespace(KDTree=object)
    try:
        pkg_name = "setup_wizard.character_custom_setups.profiles"
        importlib.import_module(pkg_name)
        loaded_ids = [pf.stem for pf in _iter_profile_files()]
        return dict(registry._PROFILES), loaded_ids
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


@pytest.mark.unit
def test_every_builtin_character_profile_registers_valid_contract():
    profiles, module_stems = _load_all_profiles_with_fake_bpy()
    assert len(module_stems) >= 12, f"Expected >= 12 built-in profile modules, found {len(module_stems)}"

    for stem in module_stems:
        assert stem in profiles, (
            f"Profile module '{stem}.py' did not register a CharacterSetupProfile with id='{stem}'"
        )
        prof = profiles[stem]
        assert prof.display_name and isinstance(prof.display_name, str)
        assert prof.aliases and all(isinstance(a, str) and a.strip() for a in prof.aliases), (
            f"Profile '{stem}' must declare non-empty aliases"
        )
        assert prof.game_types, f"Profile '{stem}' must declare at least one game_type"

        has_behavior = any(
            (
                callable(prof.on_after_import),
                callable(prof.on_after_materials),
                callable(prof.on_after_outlines),
                callable(prof.on_finish_setup),
                callable(prof.draw_ui),
                bool(prof.shader_overrides),
                bool(prof.import_all_uemodels),
            )
        )
        assert has_behavior, f"Profile '{stem}' declares no hooks, UI, overrides, or import flags"


@pytest.mark.unit
def test_builtin_character_profiles_match_aliases_without_false_positives():
    from setup_wizard.character_custom_setups import registry

    profiles, module_stems = _load_all_profiles_with_fake_bpy()

    unrelated_names = ("Collei", "Firefly", "Ellen", "Rover", "GenericCharacter")
    for stem in module_stems:
        prof = profiles[stem]
        gt = prof.game_types[0]
        # Primary alias must resolve back to this exact profile via detect_character_profiles
        matched = registry.detect_character_profiles(char_dir=f"C:/chars/{prof.aliases[0]}", game_type=gt)
        matched_ids = [p.id for p in matched]
        assert prof.id in matched_ids, (
            f"Alias {prof.aliases[0]!r} ({gt}) did not match profile '{prof.id}' (got {matched_ids!r})"
        )
        # Unrelated characters must NOT accidentally match this profile
        for other in unrelated_names:
            if any(a.lower() in other.lower() for a in prof.aliases):
                continue
            hits = [p.id for p in registry.detect_character_profiles(char_dir=f"C:/chars/{other}", game_type=gt)]
            assert prof.id not in hits, (
                f"Profile '{prof.id}' false-matched unrelated character '{other}'"
            )


@pytest.mark.unit
def test_builtin_character_profiles_have_no_new_global_bpy_data_material_sweeps():
    """Guardrail: newly added character profiles must never loop over bpy.data.materials/node_groups globally."""
    legacy_allowlist = {
        "genshin_linnea.py",
        "genshin_mitya.py",
        "genshin_nicole.py",
        "hsr_sparkle.py",
        "wuwa_denia.py",
        "wuwa_galbrena.py",
    }
    violations = []
    for pf in _iter_profile_files():
        if pf.name in legacy_allowlist:
            continue
        tree = ast.parse(pf.read_text(encoding="utf-8"), filename=str(pf))
        for node in ast.walk(tree):
            if isinstance(node, (ast.For, ast.comprehension)):
                src = ast.unparse(node.iter)
                if "bpy.data.materials" in src or "bpy.data.node_groups" in src:
                    violations.append(f"{pf.name}: {src}")
    assert not violations, f"Global sweeps found in new character profiles: {violations}"


@pytest.mark.unit
def test_builtin_character_profiles_guard_removed_blender42_material_attrs():
    """Guardrail: material.blend_method / shadow_method were removed in Blender 4.2+.

    Any character profile that touches them must guard the access with hasattr()
    or a bpy.app.version check (catching cross-version regressions like Mitya < 5.0).
    """
    removed_attrs = {"blend_method", "shadow_method"}
    violations = []

    for pf in _iter_profile_files():
        src = pf.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(pf))
        has_version_or_hasattr = (
            "bpy.app.version" in src or "hasattr" in src
        )
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Attribute) and target.attr in removed_attrs:
                        if not has_version_or_hasattr:
                            violations.append(f"{pf.name}:{node.lineno} assigns .{target.attr} without version/hasattr guard")

    assert not violations, (
        "Unguarded Blender 4.2+ removed material attributes in character profiles:\n"
        + "\n".join(violations)
    )


@pytest.mark.unit
def test_builtin_character_profiles_grouped_by_game_cover_all_registered_games():
    """Verify every built-in profile belongs to a known game_type and exposes valid hook callables."""
    profiles, module_stems = _load_all_profiles_with_fake_bpy()
    by_game: dict[str, list[str]] = {}
    for stem in module_stems:
        prof = profiles[stem]
        for gt in prof.game_types:
            by_game.setdefault(gt, []).append(prof.id)

    assert by_game, "Expected at least one game group of built-in character profiles"
    for gt, ids in by_game.items():
        assert ids, f"Game {gt!r} has empty profile list"
        for pid in ids:
            prof = profiles[pid]
            for hook_name in ("on_after_import", "on_after_materials", "on_after_outlines", "on_finish_setup", "draw_ui"):
                fn = getattr(prof, hook_name, None)
                assert fn is None or callable(fn), f"{pid}.{hook_name} must be callable or None"
