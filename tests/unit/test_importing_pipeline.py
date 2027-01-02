"""Pure-Python unit tests for UnifiedModelImporter and FormatHandlerRegistry."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from setup_wizard.api import register_game
from setup_wizard.api.registries import BuiltInOverwriteError, RegistryHub
from setup_wizard.api.types import GameDefinition, GamePipelineHooks
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.context import SetupContext
from setup_wizard.importing.format_registry import (
    FormatHandler,
    FormatHandlerRegistry,
    ImportRequest,
    ImportResult,
    scan_model_files,
)
from setup_wizard.importing.pipeline import UnifiedModelImporter


def _make_base_registry() -> FormatHandlerRegistry:
    reg = FormatHandlerRegistry()
    reg.register(FormatHandler("uemodel", (".uemodel", ".ueformat"), priority=40, builtin=True))
    reg.register(FormatHandler("fbx", (".fbx",), priority=50, builtin=True))
    reg.register(FormatHandler("pmx", (".pmx",), priority=60, builtin=True))
    return reg


@pytest.mark.unit
def test_format_registry_prefers_game_declared_order_and_falls_back(tmp_path):
    reg = _make_base_registry()
    (tmp_path / "body.fbx").write_bytes(b"x" * 200)
    (tmp_path / "body.uemodel").write_bytes(b"x" * 100)

    # WuWa prefers ("uemodel", "fbx")
    handler, path = reg.resolve(tmp_path, preferred_formats=("uemodel", "fbx"))
    assert handler.format_id == "uemodel"
    assert path.name == "body.uemodel"

    # Explicit .fbx overrides folder .uemodel
    handler, path = reg.resolve(tmp_path, selected_file=tmp_path / "body.fbx", preferred_formats=("uemodel", "fbx"))
    assert handler.format_id == "fbx"
    assert path.name == "body.fbx"

    # When only .fbx exists, falls back cleanly
    (tmp_path / "body.uemodel").unlink()
    handler, path = reg.resolve(tmp_path, preferred_formats=("uemodel", "fbx"))
    assert handler.format_id == "fbx"


@pytest.mark.unit
def test_scan_model_files_ignores_macosx_appledouble_and_penalizes_weapons(tmp_path):
    mac = tmp_path / "__MACOSX"
    mac.mkdir()
    (mac / "fake.fbx").write_bytes(b"x" * 9999)
    (tmp_path / "._body.fbx").write_bytes(b"x" * 9999)
    (tmp_path / "weapon_sword.fbx").write_bytes(b"x" * 1500)
    (tmp_path / "char_body.fbx").write_bytes(b"x" * 1000)

    found = scan_model_files(tmp_path, (".fbx",))
    assert [p.name for p in found] == ["char_body.fbx", "weapon_sword.fbx"]


@pytest.mark.unit
def test_extension_can_register_custom_format_but_cannot_overwrite_builtin():
    reg = _make_base_registry()
    with pytest.raises(BuiltInOverwriteError):
        reg.register(FormatHandler("fbx", (".fbx",)), extension_id="evil_ext")

    reg.register(FormatHandler("glb", (".glb",), priority=30), extension_id="gltf_ext")
    assert reg.get("glb") is not None
    assert reg.unregister_by_extension("gltf_ext") == 1
    assert reg.get("glb") is None


@pytest.mark.unit
def test_unified_importer_populates_context_and_fires_hooks(tmp_path):
    events = []
    hub = RegistryHub()
    register_builtin_definitions(hub)
    register_game(
        GameDefinition(
            id="MOCK_GAME",
            display_name="Mock",
            model_formats=("glb",),
            hooks=GamePipelineHooks(on_after_import=lambda c: events.append(("game", c.char_name))),
        ),
        extension_id="mock_ext",
        hub=hub,
    )
    model = tmp_path / "hero.glb"
    model.write_bytes(b"glb")

    arm = {}
    mesh = object()

    def mock_import(ctx, path, req):
        events.append(("import", path.name))
        return ImportResult(format_id="glb", char_dir=str(path.parent), model_path=str(path), armature=arm, meshes=[mesh])

    reg = FormatHandlerRegistry()
    reg.register(FormatHandler("glb", (".glb",), importer=mock_import), extension_id="mock_ext")

    profile = SimpleNamespace(on_after_import=lambda c: events.append(("profile", c.char_name)))
    ctx = SetupContext(game_id="MOCK_GAME", char_name="Hero", character_profile=profile)
    res = UnifiedModelImporter(hub=hub, format_registry=reg).run(
        ctx, ImportRequest(game_id="MOCK_GAME", char_dir=str(tmp_path))
    )

    assert res.format_id == "glb"
    assert ctx.armature is arm
    assert ctx.armature["gacha_game"] == "MOCK_GAME"
    assert ctx.meshes == [mesh]
    assert events == [("import", "hero.glb"), ("game", "Hero"), ("profile", "Hero")]


@pytest.mark.unit
def test_builtin_format_handlers_registered_and_extensible(tmp_path):
    from setup_wizard.importing.handlers import register_builtin_format_handlers

    reg = FormatHandlerRegistry()
    register_builtin_format_handlers(reg)
    for fid in ("uemodel", "fbx", "pmx", "modular_fbx"):
        h = reg.get(fid)
        assert h is not None
        assert h.builtin is True

    reg.register(FormatHandler("glb", (".glb",), priority=30), extension_id="gltf_ext")
    (tmp_path / "hero.fbx").write_bytes(b"fbx")
    (tmp_path / "hero.glb").write_bytes(b"glb")
    handler, path = reg.resolve(tmp_path, selected_file=tmp_path / "hero.glb")
    assert handler.format_id == "glb"
    assert handler.builtin is False
    assert path.name == "hero.glb"
