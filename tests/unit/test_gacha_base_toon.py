"""Pure-Python unit tests for the universal Light-Direction-only Gacha Base Toon shader suite."""

from __future__ import annotations

from pathlib import Path
import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.materials.gacha_base_toon import (
    BASE_TOON_BLEND_PATH,
    BASE_TOON_ROLE_TEMPLATES,
    BASE_TOON_SHADER_ID,
    classify_base_toon_role,
    extract_outline_color_from_json,
    load_outline_colors_from_dir,
    resolve_base_toon_textures,
)


def test_gacha_base_toon_blend_exists():
    assert BASE_TOON_BLEND_PATH.is_file(), f"Missing {BASE_TOON_BLEND_PATH}"
    assert BASE_TOON_BLEND_PATH.stat().st_size > 10_000


def test_gacha_base_toon_registered_as_universal_builtin():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    sdef = hub.shaders.get(BASE_TOON_SHADER_ID)
    assert sdef is not None
    assert sdef.builtin is True
    assert sdef.user_selectable is False
    assert sdef.is_universal is True
    assert sdef.game_id == "*"
    assert Path(sdef.blend_path) == BASE_TOON_BLEND_PATH
    assert callable(sdef.on_apply_shader)

    # Developer-only base shader must NOT trigger extra game rows in Global Settings -> Shaders
    from setup_wizard.ui.global_settings import list_games_with_selectable_extension_shaders
    assert list_games_with_selectable_extension_shaders(hub=hub) == []

    # Available on built-in games AND arbitrary future extension games
    for gid in ("GENSHIN_IMPACT", "HONKAI_STAR_RAIL", "HONKAI_IMPACT_3RD", "PETIT_PLANET", "CUSTOM_NEW_GAME"):
        game_shaders = {s.id for s in hub.shaders_for_game(gid)}
        assert BASE_TOON_SHADER_ID in game_shaders

    # Universal UI settings section scoped to gacha_base_toon shader_id
    sec = hub.settings_sections.get("gacha_base_toon_settings")
    assert sec is not None
    assert BASE_TOON_SHADER_ID in sec.shader_ids
    assert callable(sec.draw_callback)


def test_api_exposes_apply_base_toon():
    assert sw_api.materials.BASE_TOON_SHADER_ID == BASE_TOON_SHADER_ID
    assert callable(sw_api.materials.apply_base_toon)
    assert callable(sw_api.materials.apply_base_toon_outlines)


@pytest.mark.parametrize(
    "mat_name,mat_json,expected_role",
    [
        ("Avatar_Girl_Mat_Body", None, "body"),
        ("Avatar_Default_Mat", None, "body"),
        ("Char_Skin_Mat", None, "skin"),
        ("NPC_Body_Mat", {"floats": {"_IsSkin": 1.0}}, "skin"),
        ("Avatar_Girl_Mat_Face", None, "face"),
        ("Avatar_Kiana_Mouth", None, "face"),
        ("Avatar_Ren_00_Mat_Hair", None, "hair"),
        ("NPC_11Manman_eye_mat", {"shader": "HYG_New/Character/Eye"}, "eye"),
        ("Avatar_Ren_00_Mat_Weapon", None, "metal"),
        ("Avatar_Kiana_C5_Material_Spear", None, "metal"),
        ("Armor_Plate", {"floats": {"_Metallic": 0.9}}, "metal"),
        ("Mat_Crystal_Gem", None, "glass"),
        ("Mat_FaceMask", None, "glass"),
        ("Stigmata1", None, "glass"),
        ("Ribbon_Overlay", {"renderType": "Transparent"}, "glass"),
        ("Char_Outline_Mat", None, "outline"),
    ],
)
def test_classify_base_toon_role(mat_name, mat_json, expected_role):
    role = classify_base_toon_role(mat_name, mat_json)
    assert role == expected_role
    assert role in BASE_TOON_ROLE_TEMPLATES


def test_resolve_base_toon_textures_respects_parts_and_ignores_ramps(tmp_path: Path):
    # Create synthetic multi-game texture directory
    names = [
        "Char_Body_Diffuse.png",
        "Char_Body_Lightmap.png",
        "Char_Body_Shadow_Ramp.png",
        "Char_Body_Diffuse_rgb.png",
        "Char_Hair_Diffuse.png",
        "Char_Hair_Lightmap.png",
        "Char_Face_Diffuse.png",
        "Char_FaceLightmap.png",
        "Avatar_Tex_Face_Shadow.png",
        "Char_Head_n.png",
        "M_180_Male_FaceMap_00.png",
        "M_180_Male_Face_ExpressionMap_00.png",
        "MaterialIDValuesLUT_Body1.png",
    ]
    for n in names:
        (tmp_path / n).write_bytes(b"png")

    # Face must pick Face_Diffuse + SDF (FaceLightmap/FaceMap), NEVER Body_Lightmap, Head_n, or Face_Shadow/ExpressionMap
    face_res = resolve_base_toon_textures(tmp_path, "Char_Mat_Face", game_id="GENSHIN_IMPACT")
    assert face_res["diffuse"].name == "Char_Face_Diffuse.png"
    assert face_res["sdf"].name in ("Char_FaceLightmap.png", "M_180_Male_FaceMap_00.png")
    assert "normal" not in face_res
    assert "lightmap" not in face_res

    # Generic default material falls back cleanly to Body_Diffuse + Body_Lightmap (never _rgb or Ramp or LUT)
    def_res = resolve_base_toon_textures(tmp_path, "Avatar_Default_Mat", game_id="GENSHIN_IMPACT")
    assert def_res["diffuse"].name == "Char_Body_Diffuse.png"
    assert def_res["lightmap"].name == "Char_Body_Lightmap.png"
    assert "sdf" not in def_res

    # Hair picks Hair_Diffuse + Hair_Lightmap (never Body or Face)
    hair_res = resolve_base_toon_textures(tmp_path, "Char_Mat_Hair", game_id="GENSHIN_IMPACT")
    assert hair_res["diffuse"].name == "Char_Hair_Diffuse.png"
    assert hair_res["lightmap"].name == "Char_Hair_Lightmap.png"

    # Overlay helper materials bind nothing so they remain cleanly transparent
    assert resolve_base_toon_textures(tmp_path, "Mat_FaceMask", game_id="HONKAI_STAR_RAIL") == {}
    assert resolve_base_toon_textures(tmp_path, "Mat_EyeShadow_00", game_id="HONKAI_STAR_RAIL") == {}


def test_extract_and_load_outline_colors_from_json(tmp_path: Path):
    import json

    # Unity / Genshin sRGB JSON (_OutlineColor -> linear RGBA)
    gi_face = {
        "m_Name": "Avatar_Girl_Catalyst_Columbina_Mat_Face",
        "m_SavedProperties": {
            "m_Colors": {
                "_OutlineColor": {"r": 0.53676474, "g": 0.27627596, "b": 0.27627596, "a": 1.0},
            }
        },
    }
    rgba = extract_outline_color_from_json(gi_face)
    assert rgba is not None
    assert 0.24 < rgba[0] < 0.26 and 0.05 < rgba[1] < 0.07 and rgba[3] == 1.0

    # UE FModel linear JSON
    ue_mat = {
        "Properties": {
            "VectorParameterValues": [
                {
                    "ParameterInfo": {"Name": "OutlineColor"},
                    "ParameterValue": {"R": 0.12, "G": 0.08, "B": 0.15, "A": 1.0},
                }
            ]
        }
    }
    assert extract_outline_color_from_json(ue_mat) == pytest.approx((0.12, 0.08, 0.15, 1.0))

    # Zero/empty outline color is ignored so fallback to base texture stays active
    assert extract_outline_color_from_json({"m_SavedProperties": {"m_Colors": {"_OutlineColor": {"r": 0, "g": 0, "b": 0, "a": 1}}}}) is None

    # Directory loader picks up Materials/*.json automatically
    mats_dir = tmp_path / "Materials"
    mats_dir.mkdir()
    (mats_dir / "Avatar_Girl_Catalyst_Columbina_Mat_Face.json").write_text(json.dumps(gi_face), encoding="utf-8")
    tex_dir = tmp_path / "Textures"
    tex_dir.mkdir()
    loaded = load_outline_colors_from_dir(tex_dir)
    assert "avatar_girl_catalyst_columbina_mat_face" in loaded
    assert loaded["avatar_girl_catalyst_columbina_mat_face"] == pytest.approx(rgba)
