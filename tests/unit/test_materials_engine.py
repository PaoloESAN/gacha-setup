"""Pure-Python unit tests for unified JSON parsing, material classifier, texture resolver, and 5-layer defaults."""

from __future__ import annotations

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub
from setup_wizard.api.types import (
    MaterialRule,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
)
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.materials.classifier import MaterialClassifier
from setup_wizard.materials.defaults_store import (
    is_socket_locked,
    resolve_shader_defaults,
    set_socket_value_safe,
)
from setup_wizard.materials.json_parser import parse_material_json
from setup_wizard.materials.texture_binder import TextureResolverEngine


@pytest.mark.unit
def test_parse_material_json_handles_all_supported_schemas():
    # Unity HoyoStudio dict schema
    unity = {
        "m_Name": "Avatar_Girl_Body",
        "m_Shader": {"Name": "miHoYo/Character"},
        "m_SavedProperties": {
            "m_TexEnvs": {"_MainTex": {"m_Texture": {"Name": "Tex_Body_Diffuse"}}},
            "m_Floats": {"_BumpScale": 0.8},
            "m_Colors": {"_Color": {"r": 1.0, "g": 0.9, "b": 0.8, "a": 1.0}},
        },
    }
    p_unity = parse_material_json(unity)
    assert p_unity.textures["_MainTex"] == "Tex_Body_Diffuse"
    assert p_unity.floats["_BumpScale"] == pytest.approx(0.8)
    assert p_unity.colors["_Color"] == pytest.approx((1.0, 0.9, 0.8, 1.0))

    # Unity UABE Array schema
    uabe = {
        "m_Name": "Avatar_Hair",
        "m_SavedProperties": {
            "m_TexEnvs": {"Array": [{"first": "_MainTex", "second": {"m_Texture": {"Name": "Tex_Hair_D"}}}]},
            "m_Floats": {"Array": [{"first": "_Cutoff", "second": 0.5}]},
        },
    }
    p_uabe = parse_material_json(uabe)
    assert p_uabe.textures["_MainTex"] == "Tex_Hair_D"
    assert p_uabe.floats["_Cutoff"] == pytest.approx(0.5)

    # UE5 FModel export list schema
    ue5 = [
        {
            "Type": "MaterialInstanceConstant",
            "Name": "MI_SP_Body",
            "Properties": {
                "TextureParameterValues": [
                    {"ParameterInfo": {"Name": "BaseMap"}, "ParameterValue": {"ObjectName": "Texture2D'T_SP_Body_D'"}}
                ],
                "ScalarParameterValues": [{"ParameterInfo": {"Name": "Roughness"}, "ParameterValue": 0.35}],
            },
        }
    ]
    p_ue5 = parse_material_json(ue5)
    assert p_ue5.name == "MI_SP_Body"
    assert p_ue5.textures["BaseMap"] == "T_SP_Body_D"
    assert p_ue5.floats["Roughness"] == pytest.approx(0.35)

    # Flat ZZZ / SP dict schema
    flat = {"IsNull": True, "Textures": {"BaseMap": "/Game/T_Null.T_Null"}, "Scalars": {"Alpha": 0.25}}
    p_flat = parse_material_json(flat, name="MI_Null")
    assert p_flat.flags["is_null"] is True
    assert p_flat.textures["BaseMap"] == "T_Null"
    assert p_flat.floats["Alpha"] == pytest.approx(0.25)


@pytest.mark.unit
def test_material_classifier_supports_extension_rules_and_fallback():
    hub = RegistryHub()
    classifier = MaterialClassifier(hub=hub)

    assert classifier.classify("GENSHIN_IMPACT", "gi_primotoon_v4", "Avatar_Hair_Mat").role == "hair"
    assert classifier.classify("GENSHIN_IMPACT", "gi_primotoon_v4", "Avatar_Face_Mat").role == "face"

    sw_api.register_material_rule(
        MaterialRule(
            id="ext_special_cape",
            game_id="GENSHIN_IMPACT",
            role="star_cloak",
            target_template="Custom StarCloak",
            priority=5,
            match_material_patterns=("galactic_cape",),
        ),
        extension_id="custom_ext",
        hub=hub,
    )
    match = classifier.classify("GENSHIN_IMPACT", "gi_primotoon_v4", "Hero_Galactic_Cape")
    assert match.role == "star_cloak"
    assert match.target_template == "Custom StarCloak"
    assert match.source == "extension_rule"


@pytest.mark.unit
def test_texture_resolver_prefers_extension_then_json_then_tokens(tmp_path):
    hub = RegistryHub()
    img_d = tmp_path / "Hero_Body_Diffuse.png"
    img_lm = tmp_path / "Hero_Body_Lightmap.png"
    img_custom = tmp_path / "Hero_Body_Custom.png"
    for p in (img_d, img_lm, img_custom):
        p.write_bytes(b"")
    idx = {p.stem.lower(): p for p in (img_d, img_lm, img_custom)}

    sw_api.register_texture_resolver(
        TextureResolverSpec(
            id="ext_custom_slot",
            game_id="GENSHIN_IMPACT",
            slot_mappings={"diffuse": ("_CustomMain",)},
            priority=10,
        ),
        extension_id="custom_ext",
        hub=hub,
    )
    parsed = parse_material_json(
        {
            "m_SavedProperties": {
                "m_TexEnvs": {
                    "_CustomMain": {"m_Texture": {"Name": "Hero_Body_Custom"}},
                    "_LightMap": {"m_Texture": {"Name": "Hero_Body_Lightmap"}},
                }
            }
        }
    )
    engine = TextureResolverEngine(hub=hub)
    res = engine.resolve_for_material("GENSHIN_IMPACT", "gi_primotoon_v4", "Hero_Body_Mat", idx, parsed_json=parsed)
    assert res["diffuse"] == img_custom
    assert res["lightmap"] == img_lm


@pytest.mark.unit
def test_five_layer_defaults_precedence_and_lock_protection(tmp_path):
    hub = RegistryHub()
    sw_api.register_shader(
        ShaderDefinition(
            id="test_shader",
            game_id="TEST_GAME",
            display_name="Test",
            defaults={"Outline": 0.25, "Rim": 1.0, "Fresnel": 0.5},
            builtin=True,
        ),
        extension_id="builtin",
        hub=hub,
    )
    sw_api.register_shader_default_override(
        ShaderDefaultOverride(
            id="ext_fresnel",
            game_id="TEST_GAME",
            shader_id="test_shader",
            target_socket="Fresnel",
            value=0.9,
            priority=50,
            source="extension",
        ),
        extension_id="ext_a",
        hub=hub,
    )
    store = UserConfigStore(config_dir=tmp_path)
    store.save_shader_defaults(
        [
            ShaderDefaultOverride(
                id="user_lock_outline",
                game_id="TEST_GAME",
                shader_id="test_shader",
                target_socket="Outline",
                value=0.12,
                locked=True,
            )
        ]
    )

    resolved = resolve_shader_defaults(
        "TEST_GAME",
        "test_shader",
        hub=hub,
        user_store=store,
        json_values={"Outline": 0.80, "Rim": 0.40},
        profile_overrides={"Rim": 0.20},
    )
    assert resolved["Outline"].value == pytest.approx(0.12)
    assert resolved["Outline"].locked is True
    assert resolved["Outline"].source == "user"
    assert resolved["Rim"].value == pytest.approx(0.20)
    assert resolved["Rim"].source == "character_profile"
    assert resolved["Fresnel"].value == pytest.approx(0.9)
    assert resolved["Fresnel"].source == "extension"

    # Low-level writer enforces socket locks
    fake_id = {}

    class _FakeSock:
        name = "Outline"
        default_value = 0.25

    sock = _FakeSock()
    assert set_socket_value_safe(fake_id, sock, 0.12, force_lock=True) is True
    assert is_socket_locked(fake_id, "Outline") is True
    assert sock.default_value == pytest.approx(0.12)
    # Unlocked write must be rejected
    assert set_socket_value_safe(fake_id, sock, 0.99, respect_locks=True) is False
    assert sock.default_value == pytest.approx(0.12)
