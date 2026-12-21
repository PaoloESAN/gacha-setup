"""Pure-Python contract and regression tests for domain, config_ui.json, and operator bl_idnames."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from setup_wizard.domain.game_types import GameType
from setup_wizard.domain.shader_identifier_service import (
    HonkaiNexusAnimaShaders,
    ShaderIdentifierServiceFactory,
    SilverPalaceShaders,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SETUP_WIZARD_DIR = REPO_ROOT / "setup_wizard"


@pytest.mark.unit
def test_every_non_milastra_gametype_has_shader_identifier_service():
    for game in GameType:
        if game is GameType.MILASTRA_WONDERLAND:
            # Milastra reuses Genshin Impact's shader identifier service.
            continue
        service = ShaderIdentifierServiceFactory.create(game.name)
        assert service is not None, f"Missing ShaderIdentifierService for {game.name}"


@pytest.mark.unit
def test_hna_and_silver_palace_shader_identification_regression():
    """Regression test for the spliced SilverPalaceShaderIdentifierService bug inside HNA."""
    hna_svc = ShaderIdentifierServiceFactory.create(GameType.HONKAI_NEXUS_ANIMA.name)
    assert hna_svc.identify_shader({}, {"ng": SimpleNamespace(name="HSR Star Rail Rim")}) is (
        HonkaiNexusAnimaShaders.V1_HSR_COMPAT_SHADER
    )
    assert hna_svc.identify_shader({}, {}) is HonkaiNexusAnimaShaders.V1_HSR_COMPAT_SHADER

    sp_svc = ShaderIdentifierServiceFactory.create(GameType.SILVER_PALACE.name)
    assert sp_svc.identify_shader({"m": SimpleNamespace(name="SP - Body")}, {}) is (
        SilverPalaceShaders.V1_SILVER_PALACE_SHADER
    )
    assert sp_svc.get_shader_texture_node_names(SilverPalaceShaders.V1_SILVER_PALACE_SHADER) is None
    assert sp_svc.get_shader_node_names(SilverPalaceShaders.V1_SILVER_PALACE_SHADER) is not None


@pytest.mark.unit
def test_config_ui_json_is_valid_and_well_formed():
    config_path = SETUP_WIZARD_DIR / "config_ui.json"
    assert config_path.is_file()
    data = json.loads(config_path.read_text(encoding="utf-8"))
    ui_order = data.get("ui_order")
    assert isinstance(ui_order, dict) and ui_order
    for workflow_name, steps in ui_order.items():
        assert isinstance(steps, list) and len(steps) >= 2, f"Empty/short workflow: {workflow_name}"
        assert steps[0].startswith("IMPORTANT_PLACEHOLDER_VALUE_KEEP_INDEX_ABOVE_0_"), (
            f"Workflow {workflow_name} missing index-0 sentinel"
        )


@pytest.mark.unit
def test_no_duplicate_setup_outline_operator_bl_idnames():
    """Guard against colliding NTE_OT_SetUpOutlines / AKE_OT_SetUpOutlines bl_idnames."""
    targets = {
        "neverness_to_everness.set_up_outlines": [],
        "arknights_endfield.set_up_outlines": [],
    }
    for py_file in (
        SETUP_WIZARD_DIR / "operators" / "genshin_import_materials.py",
        SETUP_WIZARD_DIR / "operators" / "genshin_import_outlines.py",
    ):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "bl_idname" and isinstance(node.value, ast.Constant):
                        if node.value.value in targets:
                            targets[node.value.value].append(py_file.name)

    for bl_idname, files in targets.items():
        assert len(files) == 1, f"Expected single definition of {bl_idname}, found in: {files}"
        assert files == ["genshin_import_materials.py"]


@pytest.mark.unit
def test_bundled_shader_directories_have_blend_files():
    shader_root = SETUP_WIZARD_DIR / "shaders"
    for subdir in ("gi", "hsr", "zzz", "wuwa", "nte", "ake", "pgr", "hi3", "hna", "sp"):
        folder = shader_root / subdir
        assert folder.is_dir(), f"Missing shader folder: {folder}"
        blends = list(folder.glob("*.blend"))
        assert blends, f"No .blend files found in {folder}"
