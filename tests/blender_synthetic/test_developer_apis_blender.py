"""Synthetic headless Blender tests for v4.1 developer APIs (no chars/ required)."""

from __future__ import annotations

import pytest


@pytest.mark.blender_synthetic
def test_materials_contract_and_engine_api_in_blender(blender_harness):
    code = r"""
import bpy
import tempfile
from pathlib import Path
from setup_wizard import api as sw_api
from setup_wizard.core.builtins import register_builtin_definitions

hub = sw_api.reset_registry_hub()
register_builtin_definitions(hub=hub)

# 1. api.engine detection
caps = sw_api.engine.get_capabilities()
is_goo = sw_api.engine.is_goo_engine()
assert isinstance(is_goo, bool)
assert is_goo == (getattr(bpy.types, "ShaderNodeSetDepth", None) is not None)
assert caps["blender_version"][0] == bpy.app.version[0]

# 2. api.materials.validate_shader + bind_textures with SW_* and slot_to_socket
mat = bpy.data.materials.new(name="SW_Contract_Test")
mat.use_nodes = True
nodes = mat.node_tree.nodes
nodes.clear()
tex_diff = nodes.new("ShaderNodeTexImage")
tex_diff.name = "SW_Diffuse"
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
bsdf.name = "MainBSDF"
out = nodes.new("ShaderNodeOutputMaterial")
mat.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

sdef = sw_api.ShaderDefinition(
    id="synth_toon",
    game_id="SYNTH_GAME",
    display_name="Synth Toon",
    required_slots=("diffuse",),
    optional_slots=("normal",),
    slot_to_socket={"normal": ("MainBSDF", "Normal")},
)
report = sw_api.materials.validate_shader(mat, sdef)
assert report.valid is True, f"Expected valid contract report, got {report}"
assert "diffuse" in report.matched_slots
assert "normal" in report.matched_slots

with tempfile.TemporaryDirectory() as tmp:
    diff_path = Path(tmp) / "char_diffuse.png"
    norm_path = Path(tmp) / "char_normal.png"
    img_d = bpy.data.images.new("char_diffuse", width=4, height=4)
    img_d.filepath_raw = str(diff_path)
    img_d.file_format = "PNG"
    img_d.save()
    img_n = bpy.data.images.new("char_normal", width=4, height=4)
    img_n.filepath_raw = str(norm_path)
    img_n.file_format = "PNG"
    img_n.save()

    bound = sw_api.materials.bind_textures(
        mat,
        {"diffuse": diff_path, "normal": norm_path},
        socket_map={"normal": ("MainBSDF", "Normal")},
    )
    assert bound == 2, f"Expected 2 bound textures, got {bound}"
    assert tex_diff.image is not None
    assert bsdf.inputs["Normal"].is_linked is True
    assert mat.node_tree.nodes.get("SW_Normal") is not None

print("OK: materials contract, socket auto-link, and engine API verified")
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: materials contract, socket auto-link, and engine API verified" in res.stdout


@pytest.mark.blender_synthetic
def test_face_rig_api_shapekey_panel_and_settings_tab_in_blender(blender_harness):
    code = r"""
import bpy
import setup_wizard
from setup_wizard import api as sw_api

setup_wizard.register()
try:
    # Verify CHARACTER_SETTINGS tab exists on Global Settings
    from setup_wizard.ui.global_settings import GACHA_OT_OpenGlobalSettings
    tab_ids = [
        item.identifier
        for item in bpy.ops.gacha.open_global_settings.get_rna_type().properties["active_tab"].enum_items
    ]
    assert "CHARACTER_SETTINGS" in tab_ids, f"Missing CHARACTER_SETTINGS tab in {tab_ids}"

    # Verify check_extension_updates exists on AddonPreferences
    from setup_wizard.preferences import CharacterSetupWizardAddonPreferences
    assert "check_extension_updates" in CharacterSetupWizardAddonPreferences.__annotations__

    # Verify toggle_settings_category operator is registered
    assert hasattr(bpy.ops.gacha, "toggle_settings_category")
    assert hasattr(bpy.ops.gacha, "set_all_settings_categories_visibility")
    assert hasattr(bpy.ops.gacha, "update_extensions")

    # Verify api.face_rig.build_shapekey_panel works on a synthetic rig + mesh
    arm_data = bpy.data.armatures.new("SynthArm")
    arm_obj = bpy.data.objects.new("SynthArm", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    head = arm_data.edit_bones.new("head")
    head.head = (0.0, 0.0, 1.5)
    head.tail = (0.0, 0.0, 1.7)
    bpy.ops.object.mode_set(mode="OBJECT")

    mesh = bpy.data.meshes.new("SynthFace")
    mesh.from_pydata([(-0.1, -0.1, 1.5), (0.1, -0.1, 1.5), (0.0, -0.1, 1.7)], [], [(0, 1, 2)])
    face_obj = bpy.data.objects.new("SynthFace", mesh)
    bpy.context.collection.objects.link(face_obj)
    mod = face_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    face_obj.shape_key_add(name="Basis")
    sk = face_obj.shape_key_add(name="Eye_Blink_L")
    sk.data[2].co.z -= 0.02

    compat = sw_api.face_rig.check_mesh_compatibility(face_obj, "shape_keys_panel")
    assert compat["supports_arbitrary_shapekeys"] is True
    assert "Eye_Blink_L" in compat["matched"]

    built = sw_api.face_rig.build_shapekey_panel(bpy.context, arm_obj, face_obj, head_bone="head")
    assert built is True, "build_shapekey_panel returned False"

    # Verify normalized Isaac 3D face rig with arbitrary custom bone_map
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_head = arm_data.edit_bones["head"]
    for bname, pos in (("MyEye_L", (0.04, -0.08, 1.58)), ("MyEye_R", (-0.04, -0.08, 1.58)), ("MyJaw", (0.0, -0.06, 1.48))):
        eb = arm_data.edit_bones.new(bname)
        eb.head = pos
        eb.tail = (pos[0], pos[1] - 0.03, pos[2])
        eb.parent = eb_head
    bpy.ops.object.mode_set(mode="OBJECT")

    isaac_res = sw_api.face_rig.attach_isaac_3d(
        bpy.context,
        arm_obj,
        head_bone="head",
        bone_map={"eye_l": "MyEye_L", "eye_r": "MyEye_R", "jaw": "MyJaw"},
    )
    assert isaac_res["ok"] is True, f"attach_isaac_3d failed: {isaac_res}"
    assert len(isaac_res["bound_bones"]) == 3, f"Expected 3 bound bones, got {isaac_res}"
    assert "Eye-Track-Master" in arm_obj.pose.bones
    assert any(c.name.startswith("SW_Isaac_Rot_") for c in arm_obj.pose.bones["MyEye_L"].constraints)
    assert any(c.name.startswith("SW_Isaac_Loc_") for c in arm_obj.pose.bones["MyJaw"].constraints)
    print("OK: face_rig panel, isaac_3d bone_map, CHARACTER_SETTINGS tab, and check_extension_updates verified")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: face_rig panel, isaac_3d bone_map, CHARACTER_SETTINGS tab, and check_extension_updates verified" in res.stdout


@pytest.mark.blender_synthetic
def test_lighting_panel_api_validate_connect_disconnect_in_blender(blender_harness):
    code = r"""
import bpy
import setup_wizard
from setup_wizard import api as sw_api

setup_wizard.register()
try:
    # Build synthetic Lighting Panel attr group matching canonical attr_output names
    attr_ng = bpy.data.node_groups.new("ZZZLightPanelAttr", "ShaderNodeTree")
    for out_name, stype in (
        ("Ambient", "NodeSocketColor"),
        ("Lit", "NodeSocketColor"),
        ("Shadow", "NodeSocketColor"),
        ("RimLit", "NodeSocketColor"),
    ):
        attr_ng.interface.new_socket(name=out_name, in_out="OUTPUT", socket_type=stype)

    # Build synthetic Global Material Properties node group using SW_LP_* sockets
    gmp = bpy.data.node_groups.new("Global Material Properties", "ShaderNodeTree")
    for sock_name, stype in (
        ("SW_LP_Ambient", "NodeSocketColor"),
        ("SW_LP_Lit", "NodeSocketColor"),
        ("SW_LP_Shadow", "NodeSocketColor"),
        ("Rim Lit", "NodeSocketColor"),
    ):
        gmp.interface.new_socket(name=sock_name, in_out="OUTPUT", socket_type=stype)
    out = gmp.nodes.new("NodeGroupOutput")
    out.name = "Global Properties"

    mat = bpy.data.materials.new("ExtLPTestMat")
    mat.use_nodes = True
    grp = mat.node_tree.nodes.new("ShaderNodeGroup")
    grp.node_tree = gmp

    report = sw_api.lighting_panel.validate_shader(mat)
    assert report.valid is True, f"Expected valid report, got {report}"
    assert report.matched_sockets["ambient"] == "SW_LP_Ambient"
    assert report.matched_sockets["lit"] == "SW_LP_Lit"
    assert report.matched_sockets["shadow"] == "SW_LP_Shadow"
    assert report.matched_sockets["rim_lit"] == "Rim Lit"

    assert sw_api.lighting_panel.is_connected([mat]) is False
    links_made = sw_api.lighting_panel.connect([mat])
    assert links_made == 4, f"Expected 4 links made, got {links_made}"
    assert sw_api.lighting_panel.is_connected([mat]) is True

    removed = sw_api.lighting_panel.disconnect([mat])
    assert removed == 4, f"Expected 4 links removed, got {removed}"
    assert sw_api.lighting_panel.is_connected([mat]) is False

    # Armature panel detection & visibility toggle
    arm_data = bpy.data.armatures.new("LPArmData")
    arm = bpy.data.objects.new("LPArm", arm_data)
    bpy.context.collection.objects.link(arm)
    assert sw_api.lighting_panel.has_panel(arm) is False

    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b = arm_data.edit_bones.new("Lighting Panel")
    b.head = (0, 0, 1)
    b.tail = (0, 0, 1.2)
    bpy.ops.object.mode_set(mode="OBJECT")
    coll = arm_data.collections.new("Lighting")
    coll.assign(arm_data.bones["Lighting Panel"])

    assert sw_api.lighting_panel.has_panel(arm) is True
    sw_api.lighting_panel.set_visible(arm, False)
    assert sw_api.lighting_panel.is_visible(arm) is False
    sw_api.lighting_panel.set_visible(arm, True)
    assert sw_api.lighting_panel.is_visible(arm) is True
    print("OK: lighting_panel API validate/connect/disconnect/visibility verified")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: lighting_panel API validate/connect/disconnect/visibility verified" in res.stdout


@pytest.mark.blender_synthetic
def test_real_extensions_jojo_and_strinova_register_cleanly_in_blender(blender_harness, repo_root):
    jojo_parent = repo_root / "extensiones" / "JoJo-Character-Setup-main"
    strinova_parent = repo_root / "extensiones" / "strinova_toon-v2.1.1"
    if not (jojo_parent / "jojo_asbr_oneclick").is_dir() or not (strinova_parent / "strinova_toon").is_dir():
        pytest.skip("Sample extensions JoJo / Strinova not present under extensiones/")

    code = f"""
import sys
import bpy
import setup_wizard
from setup_wizard import api as sw_api

sys.path.insert(0, r"{str(jojo_parent)}")
sys.path.insert(0, r"{str(strinova_parent)}")

setup_wizard.register()
import jojo_asbr_oneclick
import strinova_toon

try:
    jojo_asbr_oneclick.register()
    strinova_toon.register()

    hub = sw_api.get_registry_hub()
    # Both games registered without touching built-ins
    assert hub.games.get("JOJO_ASBR") is not None
    assert hub.games.get("STRINOVA") is not None
    assert hub.games.get("GENSHIN_IMPACT") is not None

    # UI slots registered in the exact philosophy placements
    jojo_setup = hub.ui_slots_for("setup_settings", game_id="JOJO_ASBR")
    jojo_below = hub.ui_slots_for("below_game_selector", game_id="JOJO_ASBR")
    assert any(s.id == "jojo_setup_settings" for s in jojo_setup)
    assert any(s.id == "jojo_library_browser" for s in jojo_below)

    st_setup = hub.ui_slots_for("setup_settings", game_id="STRINOVA")
    st_below = hub.ui_slots_for("below_game_selector", game_id="STRINOVA")
    st_tools = hub.ui_slots_for("between_utilities_and_manual", game_id="STRINOVA")
    assert any(s.id == "strinova_setup_settings" for s in st_setup)
    assert any(s.id == "strinova_root_folder" for s in st_below)
    assert any(s.id == "strinova_weapons_tool" for s in st_tools)

    # Character Settings sections registered for both games
    jojo_sections = {{s.id for s in hub.settings_sections_for_game("JOJO_ASBR")}}
    assert {{"jojo_animation", "jojo_limb", "jojo_face", "jojo_physics", "jojo_tools"}} <= jojo_sections
    st_sections = {{s.id for s in hub.settings_sections_for_game("STRINOVA")}}
    assert {{"strinova_lighting", "strinova_character", "strinova_physics"}} <= st_sections

    # Standalone sidebar panels auto-hide when Gacha Setup is active
    assert jojo_asbr_oneclick.JCS_PT_panel.poll(bpy.context) is False
    assert strinova_toon.STRINOVA_PT_panel.poll(bpy.context) is False

    # Strinova no longer requires Expy-Kit under Gacha Setup 4.0+
    assert strinova_toon.rig.expy_missing() is False

    # Built-in developer self-test helper passes for both real extensions
    jojo_report = sw_api.validate_extension("jojo_asbr_oneclick")
    assert jojo_report["ok"] is True, f"JoJo validation failed: {{jojo_report}}"
    st_report = sw_api.validate_extension("strinova_toon")
    assert st_report["ok"] is True, f"Strinova validation failed: {{st_report}}"

    # Isolation API is exposed and detects host vs worker state cleanly
    assert sw_api.isolation.is_in_worker() is False
    assert sw_api.isolation.should_launch_isolated() is True
    assert callable(sw_api.isolation.launch_job)

    # Regression: OperatorFactory.create must not crash when extension wizard_operator has no game_type prop
    from setup_wizard.ui.gi_ui_setup_wizard_menu import OperatorFactory

    class _FakeOpProps:
        pass

    class _FakeLayout:
        def __init__(self):
            self.operator_context = "EXEC_DEFAULT"
            self.last_op = None
        def operator(self, operator="", text="", icon="NONE"):
            self.last_op = operator
            return _FakeOpProps()

    fake_layout = _FakeLayout()
    OperatorFactory.create(
        fake_layout,
        "strinova.import_character",
        "Setup Character",
        "PLAY",
        operator_context="INVOKE_DEFAULT",
        game_type="STRINOVA",
    )
    assert fake_layout.last_op == "strinova.import_character"

    # Clean unregistration leaves zero dangling extension records
    jojo_asbr_oneclick.unregister()
    strinova_toon.unregister()
    assert hub.games.get("JOJO_ASBR") is None
    assert hub.games.get("STRINOVA") is None
    assert hub.settings_sections_for_game("JOJO_ASBR") == []
    assert hub.settings_sections_for_game("STRINOVA") == []
    print("OK: jojo_asbr_oneclick and strinova_toon verified end-to-end in Blender")
finally:
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: jojo_asbr_oneclick and strinova_toon verified end-to-end in Blender" in res.stdout


@pytest.mark.blender_synthetic
def test_extension_shader_third_option_and_bl_ext_forwarding_in_blender(blender_harness, repo_root):
    demo_dir = repo_root / "extensiones" / "genshin_demo_shader"
    if not (demo_dir / "__init__.py").is_file():
        pytest.skip("genshin_demo_shader not present under extensiones/")

    code = f"""
import sys
import bpy
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.services.isolation.job_payload import collect_extension_context

sys.path.insert(0, r"{str(demo_dir.parent)}")
setup_wizard.register()
import genshin_demo_shader

try:
    genshin_demo_shader.register()
    rep = sw_api.validate_extension("genshin_demo_shader")
    assert rep["ok"], f"Demo shader validation failed: {{rep}}"

    # 1. Selectable as a 3rd shader option on Scene.gi_shader_type
    bpy.context.scene.gi_shader_type = "gi_demo_toon_v1"
    assert bpy.context.scene.gi_shader_type == "gi_demo_toon_v1"

    # 2. Blender 4.2+ extension prefix (bl_ext.user_default.<id>) is forwarded to isolated worker
    ctx = collect_extension_context(
        enabled_addon_modules=["bl_ext.user_default.genshin_demo_shader", "setup_wizard"],
    )
    assert "bl_ext.user_default.genshin_demo_shader" in ctx["extension_addon_modules"]
    assert "bl_ext.user_default.genshin_demo_shader" in ctx["extension_module_paths"]

    # 3. apply_shader_to_character replaces character materials with the extension shader cleanly
    arm_data = bpy.data.armatures.new("TestArm")
    arm = bpy.data.objects.new("TestArm", arm_data)
    bpy.context.collection.objects.link(arm)
    mesh_data = bpy.data.meshes.new("Body")
    mesh = bpy.data.objects.new("Body", mesh_data)
    bpy.context.collection.objects.link(mesh)
    mesh.parent = arm
    mod = mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    old_mat = bpy.data.materials.new("Avatar_Test_Mat_Body")
    old_mat.use_nodes = True
    mesh.data.materials.append(old_mat)

    res = sw_api.materials.apply_shader_to_character(bpy.context, arm, "gi_demo_toon_v1")
    assert res["materials_replaced"] >= 1, f"Expected >= 1 material replaced, got {{res}}"
    new_mat = mesh.data.materials[0]
    assert new_mat.node_tree and "SW_Diffuse" in new_mat.node_tree.nodes

    print("OK: extension shader 3rd option, bl_ext forwarding, and apply_shader_to_character verified")
finally:
    genshin_demo_shader.unregister()
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: extension shader 3rd option, bl_ext forwarding, and apply_shader_to_character verified" in res.stdout
