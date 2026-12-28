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


@pytest.mark.unit
def test_scope_resolution_and_copy_unowned_isolation():
    from types import SimpleNamespace
    from setup_wizard.materials.isolation import OWNER_ARMATURE_PROP, isolate_character_shader_resources
    from setup_wizard.materials.scope import (
        apply_extension_material_rules,
        apply_extension_texture_resolvers,
        resolve_active_character_scope,
    )

    class _MockTree(dict):
        def __init__(self, name, nodes=()):
            super().__init__()
            self.name = name
            self.nodes = list(nodes)

        def copy(self):
            return _MockTree(f"{self.name}.001", list(self.nodes))

    shared_ng = _MockTree("Global Material Properties")
    mat_a = SimpleNamespace(name="CharA_Mat", use_nodes=True, node_tree=SimpleNamespace(nodes=[SimpleNamespace(type="GROUP", node_tree=shared_ng)]))
    mat_b = SimpleNamespace(name="CharB_Mat", use_nodes=True, node_tree=SimpleNamespace(nodes=[SimpleNamespace(type="GROUP", node_tree=shared_ng)]))

    arm_a = SimpleNamespace(name="CharARig", type="ARMATURE", parent=None, modifiers=[])
    arm_b = SimpleNamespace(name="CharBRig", type="ARMATURE", parent=None, modifiers=[])
    mesh_a = SimpleNamespace(name="CharA_Body", type="MESH", parent=arm_a, modifiers=[], material_slots=[SimpleNamespace(material=mat_a)])
    mesh_b = SimpleNamespace(name="CharB_Body", type="MESH", parent=arm_b, modifiers=[], material_slots=[SimpleNamespace(material=mat_b)])
    helper = SimpleNamespace(name="WGT-root", type="MESH", parent=None, modifiers=[], material_slots=[])

    ctx = SimpleNamespace(
        active_object=arm_a,
        selected_objects=[arm_a],
        scene=SimpleNamespace(objects=[arm_a, mesh_a, arm_b, mesh_b, helper]),
    )
    scope_a = resolve_active_character_scope(ctx)
    assert scope_a.armature is arm_a
    assert scope_a.meshes == [mesh_a]
    assert scope_a.materials == [mat_a]
    assert scope_a.node_groups == [shared_ng]

    # copy_unowned=False stamps CharA in place and clones for CharB
    iso_a = isolate_character_shader_resources(arm_a, [mesh_a], copy_unowned=False)
    assert iso_a == [shared_ng]
    assert shared_ng[OWNER_ARMATURE_PROP] == "CharARig"
    assert mat_a.node_tree.nodes[0].node_tree is shared_ng

    iso_b = isolate_character_shader_resources(arm_b, [mesh_b], copy_unowned=False)
    assert len(iso_b) == 1
    assert mat_b.node_tree.nodes[0].node_tree is not shared_ng
    assert mat_b.node_tree.nodes[0].node_tree[OWNER_ARMATURE_PROP] == "CharBRig"

    # Empty hub short-circuits cleanly without touching Blender
    empty_hub = RegistryHub()
    assert apply_extension_material_rules("GENSHIN_IMPACT", "", scope_a, hub=empty_hub) == 0
    assert apply_extension_texture_resolvers("GENSHIN_IMPACT", "", scope_a, character_dir="", hub=empty_hub) == 0


@pytest.mark.unit
def test_scoped_material_names_and_template_registry():
    from types import SimpleNamespace
    from setup_wizard.materials.scope import (
        _RECORDED_TEMPLATE_MATERIAL_NAMES,
        iter_scoped_material_names,
        record_template_materials,
    )

    class _StampedMat:
        def __init__(self, name, orig="", origs=()):
            self.name = name
            self._meta = {"_original_material_name": orig, "_original_material_names": list(origs)}

        def get(self, key, default=None):
            return self._meta.get(key, default)

    mat = _StampedMat("HoYoverse - Genshin Body", orig="Beyd_Avatar_Body", origs=["Beyd_Avatar_Body", "NPC_Body"])
    arm = SimpleNamespace(name="CharRig", type="ARMATURE", parent=None, modifiers=[])
    mesh = SimpleNamespace(name="Body", type="MESH", parent=arm, modifiers=[], material_slots=[SimpleNamespace(material=mat)])
    ctx = SimpleNamespace(active_object=arm, selected_objects=[arm], scene=SimpleNamespace(objects=[arm, mesh]))

    names = iter_scoped_material_names(ctx)
    assert "HoYoverse - Genshin Body" in names
    assert "Beyd_Avatar_Body" in names
    assert "NPC_Body" in names

    saved = list(_RECORDED_TEMPLATE_MATERIAL_NAMES)
    try:
        record_template_materials(["Kythera Test Mat", "Kythera Test Mat", "ZZZ Test Mat"])
        assert "Kythera Test Mat" in _RECORDED_TEMPLATE_MATERIAL_NAMES
        assert _RECORDED_TEMPLATE_MATERIAL_NAMES.count("Kythera Test Mat") == 1
        assert "ZZZ Test Mat" in _RECORDED_TEMPLATE_MATERIAL_NAMES
    finally:
        _RECORDED_TEMPLATE_MATERIAL_NAMES[:] = saved


@pytest.mark.unit
def test_configure_outline_modifier_respects_locks_and_counts_updates(monkeypatch):
    import sys
    import types
    from setup_wizard.materials.defaults_store import mark_socket_locked
    from setup_wizard.materials.outlines_gn import (
        configure_outline_modifier,
        set_outline_modifier_property_safe,
    )

    written = {}
    fake_mod_utils = types.ModuleType("setup_wizard.utils.modifier_utils")
    fake_mod_utils.has_modifier_property = lambda mod, key: key in mod.sockets
    fake_mod_utils.set_modifier_property = lambda mod, key, val: written.__setitem__(key, val)
    monkeypatch.setitem(sys.modules, "setup_wizard.utils.modifier_utils", fake_mod_utils)

    class _FakeID(dict):
        def __init__(self, sockets=()):
            super().__init__()
            self.sockets = set(sockets)
            self.type = "NODES"
            self.node_group = None

    mesh = _FakeID()
    ng = _FakeID()
    mod = _FakeID(sockets=("Outline Thickness", "Toggle Screen Space Scaling", "Outline 1 Material", "NS Outline Thickness"))
    mod.node_group = ng
    mark_socket_locked(mesh, "Toggle Screen Space Scaling")

    mat_ol = object()
    count = configure_outline_modifier(
        mesh,
        mod,
        thickness=0.33,
        toggles={"Toggle Screen Space Scaling": True},
        material_bindings={"Outline 1 Material": mat_ol},
        extra_properties={"NS Outline Thickness": 4.0},
    )
    assert count == 3
    assert written["Outline Thickness"] == pytest.approx(0.33)
    assert "Toggle Screen Space Scaling" not in written
    assert written["Outline 1 Material"] is mat_ol
    assert written["NS Outline Thickness"] == pytest.approx(4.0)

    assert set_outline_modifier_property_safe(mesh, mod, "Toggle Screen Space Scaling", False) is False
    assert set_outline_modifier_property_safe(mesh, mod, "Outline Thickness", 0.5) is True
    assert written["Outline Thickness"] == pytest.approx(0.5)


@pytest.mark.unit
def test_scoped_outline_materials_and_template_node_groups():
    from types import SimpleNamespace
    from setup_wizard.materials.scope import (
        _RECORDED_TEMPLATE_NODE_GROUP_NAMES,
        iter_scoped_outline_materials,
        record_template_node_groups,
        resolve_active_character_scope,
    )

    body_mat = SimpleNamespace(name="Hero_Body", use_nodes=False, node_tree=None)
    ol_mat = SimpleNamespace(name="Hero_Body Outlines", use_nodes=False, node_tree=None)
    gn_tree = SimpleNamespace(name="Hero Outlines GN")

    class _FakeMod(dict):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.type = "NODES"
            self.node_group = gn_tree
            self.properties = None

    mod = _FakeMod(Input_5=ol_mat)
    arm = SimpleNamespace(name="HeroRig", type="ARMATURE", parent=None, modifiers=[])
    mesh = SimpleNamespace(
        name="Hero_Body",
        type="MESH",
        parent=arm,
        modifiers=[mod],
        material_slots=[SimpleNamespace(material=body_mat)],
    )
    ctx = SimpleNamespace(active_object=arm, selected_objects=[arm], scene=SimpleNamespace(objects=[arm, mesh]))

    scope = resolve_active_character_scope(ctx)
    assert gn_tree in scope.node_groups

    outlines = iter_scoped_outline_materials(ctx, include_templates=False)
    assert outlines == [ol_mat]

    saved = list(_RECORDED_TEMPLATE_NODE_GROUP_NAMES)
    try:
        record_template_node_groups(["Kythera's ZZZ Face Vectors", "Kythera's ZZZ Face Vectors", "WW - Outlines"])
        assert _RECORDED_TEMPLATE_NODE_GROUP_NAMES.count("Kythera's ZZZ Face Vectors") == 1
        assert "WW - Outlines" in _RECORDED_TEMPLATE_NODE_GROUP_NAMES
    finally:
        _RECORDED_TEMPLATE_NODE_GROUP_NAMES[:] = saved


@pytest.mark.unit
def test_collect_character_materials_reads_blender5_properties_inputs():
    """Regression guard: Blender 5.0+ stores GN modifier material sockets in mod.properties.inputs.<id>.value (not mod.get())."""
    from types import SimpleNamespace
    from setup_wizard.materials.isolation import _collect_character_materials

    body_mat = SimpleNamespace(name="HoYoverse - Furina Hair")
    ol_mat = SimpleNamespace(name="HoYoverse - Furina Hair Outlines")
    iface_item = SimpleNamespace(in_out="INPUT", socket_type="NodeSocketMaterial", identifier="Socket_9")
    gn_tree = SimpleNamespace(name="HoYoverse - Outlines", interface=SimpleNamespace(items_tree=[iface_item]))

    class _Blender5Mod:
        type = "NODES"
        node_group = gn_tree
        # In Blender 5.x, mod.get(identifier) returns None; real value lives on mod.properties.inputs.<id>.value
        properties = SimpleNamespace(
            inputs=SimpleNamespace(Socket_9=SimpleNamespace(value=ol_mat))
        )

        def get(self, key, default=None):
            return default

    mesh = SimpleNamespace(
        name="Hair",
        type="MESH",
        modifiers=[_Blender5Mod()],
        material_slots=[SimpleNamespace(material=body_mat)],
    )
    mats = _collect_character_materials([mesh])
    assert body_mat in mats
    assert ol_mat in mats, "Blender 5.x Geometry Nodes outline material must be discovered by _collect_character_materials()"


@pytest.mark.unit
def test_unrigged_lighting_panel_disconnect_contract():
    """Regression guard: unrigged GI/ZZZ props & monsters must disconnect Lighting Panel & clear unlinked ColorWheel refs."""
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    lp_src = (repo / "setup_wizard/character_rig_setup/lighting_panel_setup.py").read_text(encoding="utf-8")
    op_src = (repo / "setup_wizard/character_rig_setup/character_rigger_operator.py").read_text(encoding="utf-8")
    misc_src = (repo / "setup_wizard/operators/misc_operations.py").read_text(encoding="utf-8")

    # 1. lighting_panel_setup checks scene membership and clears unlinked ColorWheel/ColorPicker refs
    assert "def _clear_unlinked_light_panel_refs(" in lp_src
    assert "def setup_unrigged_zzz_lighting(" in lp_src
    assert "scene_obj_names" in lp_src
    assert "to_sock.default_value = (0.0, 0.0, 0.0)" in lp_src

    # 2. character_rigger_operator calls _finalize_unrigged_lighting on all 4 unrigged paths
    assert op_src.count("self._finalize_unrigged_lighting(") >= 4

    # 3. misc_operations guards ZZZ connect_zzz_lighting_panel with a live-panel check
    assert "has_live_panel" in misc_src
    assert "setup_unrigged_zzz_lighting(" in misc_src


@pytest.mark.unit
def test_reliquary_flat_textures_json_contract():
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    tex_src = (repo / "setup_wizard/materials/texture_import_setup/texture_importer_types.py").read_text(encoding="utf-8")
    assert "raw_textures = d.get('textures')" in tex_src
    assert "def is_related_tex(" in tex_src

