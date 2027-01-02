"""Unit tests for api.materials, ShaderSocketContract, and SW_* validation."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from setup_wizard import api as sw_api
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.extensions.schemas import parse_shaders_json
from setup_wizard.materials.contracts import (
    STANDARD_SHADER_NODE_NAMES,
    STANDARD_TEXTURE_SLOTS,
    get_node_name_for_slot,
    get_slot_spec,
    validate_shader_material,
)
from setup_wizard.materials.texture_binder import index_texture_directory


class _FakeNodes(dict):
    pass


def _make_fake_material(node_types: dict[str, str], socket_inputs: dict[str, dict[str, bool]] | None = None):
    nodes = _FakeNodes()
    for name, ntype in node_types.items():
        inputs = {}
        if socket_inputs and name in socket_inputs:
            inputs = {sn: SimpleNamespace(is_linked=linked) for sn, linked in socket_inputs[name].items()}
        nodes[name] = SimpleNamespace(name=name, type=ntype, inputs=inputs)
    return SimpleNamespace(use_nodes=True, node_tree=SimpleNamespace(nodes=nodes))


def test_standard_texture_slots_cover_all_gacha_maps():
    required_ids = {
        "diffuse",
        "lightmap",
        "normal",
        "materialmap",
        "shadow_ramp",
        "shadow_ramp_warm",
        "shadow_ramp_cool",
        "weapon_ramp",
        "metalmap",
        "mra",
        "facemap",
        "sdf",
        "face_shadow",
        "face_expression",
        "stockings",
        "emissive",
        "alpha",
        "night_soul_mask",
        "nyx_ramp",
        "lut",
        "heao",
    }
    assert required_ids.issubset(STANDARD_TEXTURE_SLOTS.keys())
    assert STANDARD_SHADER_NODE_NAMES["diffuse"] == "SW_Diffuse"
    assert STANDARD_SHADER_NODE_NAMES["materialmap"] == "SW_MaterialMap"
    assert get_slot_spec("normal").default_colorspace == "Non-Color"
    assert get_slot_spec("diffuse").default_colorspace == "sRGB"
    assert get_node_name_for_slot("diffuse", {"diffuse": "Main_Diffuse"}) == "Main_Diffuse"
    assert get_node_name_for_slot("diffuse") == "SW_Diffuse"


def test_builtin_shaders_expose_contracts_via_api_materials():
    hub = sw_api.reset_registry_hub()
    register_builtin_definitions(hub=hub)

    gi_contract = sw_api.materials.get_shader_contract("gi_primotoon_v4", hub=hub)
    assert gi_contract is not None
    assert "diffuse" in gi_contract["required_slots"]
    assert "lightmap" in gi_contract["required_slots"]
    assert gi_contract["slot_to_node"]["diffuse"] == "Main_Diffuse"
    assert gi_contract["slot_to_node"]["lightmap"] == "Main_Lightmap"

    zzz_contract = sw_api.materials.get_shader_contract("zzz_legacy_v7", hub=hub)
    assert zzz_contract is not None
    assert "materialmap" in zzz_contract["required_slots"]

    hsr_contract = sw_api.materials.get_shader_contract("hsr_stellartoon_v1", hub=hub)
    assert hsr_contract is not None
    assert "shadow_ramp_warm" in hsr_contract["optional_slots"]


def test_validate_shader_material_checks_sw_nodes_and_sockets():
    sdef = sw_api.ShaderDefinition(
        id="ext_custom_toon",
        game_id="MY_GAME",
        display_name="Custom Toon",
        required_slots=("diffuse", "normal"),
        optional_slots=("materialmap",),
        slot_to_socket={"materialmap": ("MainGroup", "Material Map")},
    )
    valid_mat = _make_fake_material(
        {"SW_Diffuse": "TEX_IMAGE", "SW_Normal": "TEX_IMAGE", "MainGroup": "GROUP"},
        socket_inputs={"MainGroup": {"Material Map": False}},
    )
    report = validate_shader_material(valid_mat, sdef)
    assert report.valid is True
    assert set(report.matched_slots) == {"diffuse", "normal", "materialmap"}
    assert report.missing_required == ()
    assert report.unlinked_sockets == ("MainGroup.Material Map",)

    invalid_mat = _make_fake_material({"SW_Diffuse": "TEX_IMAGE"})
    bad_report = validate_shader_material(invalid_mat, sdef)
    assert bad_report.valid is False
    assert bad_report.missing_required == ("normal",)


def test_parse_shaders_json_supports_contract_fields(tmp_path: Path):
    parsed = parse_shaders_json(
        [
            {
                "id": "my_toon",
                "game_id": "my_game",
                "display_name": "My Toon",
                "required_slots": ["diffuse", "normal"],
                "optional_slots": ["materialmap"],
                "slot_to_node": {"diffuse": "AlbedoTex"},
                "slot_to_socket": {"normal": ["Shader", "Normal"]},
                "role_templates": {"body": "MyToon - Body"},
            }
        ],
        tmp_path,
    )
    assert len(parsed) == 1
    s = parsed[0]
    assert s.required_slots == ("diffuse", "normal")
    assert s.optional_slots == ("materialmap",)
    assert s.slot_to_node["diffuse"] == "AlbedoTex"
    assert s.slot_to_socket["normal"] == ("Shader", "Normal")
    assert s.role_templates["body"] == "MyToon - Body"


def test_detect_textures_resolves_zzz_materialmap_and_normal(tmp_path: Path):
    (tmp_path / "Miyabi_Body_D.png").write_bytes(b"")
    (tmp_path / "Miyabi_Body_M.png").write_bytes(b"")
    (tmp_path / "Miyabi_Body_N.png").write_bytes(b"")

    idx = index_texture_directory(tmp_path)
    assert "miyabi_body_d" in idx
    resolved = sw_api.materials.detect_textures(
        tmp_path,
        game_id="ZENLESS_ZONE_ZERO",
        shader_id="zzz_legacy_v7",
        material_name="Miyabi_Body",
    )
    assert resolved["diffuse"].name == "Miyabi_Body_D.png"
    assert resolved["materialmap"].name == "Miyabi_Body_M.png"
    assert resolved["normal"].name == "Miyabi_Body_N.png"
