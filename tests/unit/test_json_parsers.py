"""Pure-Python unit tests for JSON parsers and body-part deducers (no bpy required)."""

from __future__ import annotations

import json

from types import SimpleNamespace

import pytest

from setup_wizard.utils.genshin_body_part_deducer import get_body_part
from setup_wizard.utils.nte_json_parser import get_nte_material_data, normalize_nte_name
from setup_wizard.utils.sp_json_parser import classify_sp_material, parse_sp_material_json


@pytest.mark.unit
def test_genshin_body_part_deducer_handles_common_parts():
    assert get_body_part(SimpleNamespace(name="Avatar_Girl_Sword_Furina_Mat_Body")) == "Body"
    assert get_body_part(SimpleNamespace(name="Avatar_Girl_Sword_Furina_Mat_Hair")) == "Hair"
    assert get_body_part(SimpleNamespace(name="Avatar_Girl_Sword_Furina_Mat_Face")) == "Face"
    assert get_body_part(SimpleNamespace(name="Avatar_Girl_Sword_Furina_Mat_Dress")) == "Dress"


@pytest.mark.unit
def test_sp_json_parser_supports_fmodel_dict_schema(tmp_path):
    tex_file = tmp_path / "T_Body_D.png"
    tex_file.write_bytes(b"")
    json_file = tmp_path / "MI_Char_Body_01.json"
    json_file.write_text(
        json.dumps(
            {
                "Textures": {"BaseMap": "/Game/Chars/T_Body_D.T_Body_D"},
                "Scalars": {"Roughness": 0.4},
                "Colors": {"BaseColor": {"R": 1.0, "G": 0.5, "B": 0.25, "A": 1.0}},
            }
        ),
        encoding="utf-8",
    )
    parsed = parse_sp_material_json(str(json_file), {"t_body_d": str(tex_file)})
    assert parsed is not None
    assert parsed.get("textures") or parsed.get("scalars")
    cat = classify_sp_material("MI_Char_Body_01", parsed)
    assert isinstance(cat, str) and cat


@pytest.mark.unit
def test_nte_json_parser_normalization_and_empty_lookup():
    assert normalize_nte_name("MI_Hair_01.001")
    assert get_nte_material_data("MI_Missing_01", {}) is None
