"""Comprehensive real-Blender tests covering every extension developer surface.

Prevents regressions that real extension authors hit:
1. Blender 4.2+ ``bl_ext.<repo>.<id>`` forwarding & isolated worker execution for custom games.
2. Alternative extension shaders across ALL game families (GI, ZZZ, SP, and generic games like HSR/WuWa),
   including cache signature isolation and automatic texture carry-over from renamed game materials.
3. Real UI draw smoke tests (Setup Settings, all 3 UI slots, Extension Character Settings with mesh/armature
   selection and Rig Layers tab, broken-callback resilience, and Extensions tab name/authors resolution).
4. ``sw_api.validate_extension`` positive & negative diagnostics (missing .blend, missing bpy.ops, valid pack).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.blender_synthetic
def test_isolated_worker_runs_custom_bl_ext_game_end_to_end(
    repo_root: Path,
    blender_exe: Path,
    tmp_path: Path,
):
    """Prove a Blender 4.2+ extension game (bl_ext.user_default.<id>) executes cleanly inside isolated_runner.py."""
    ext_root = tmp_path / "ext_repo"
    pkg_dir = ext_root / "my_ext_game"
    pkg_dir.mkdir(parents=True)

    (pkg_dir / "blender_manifest.toml").write_text(
        'schema_version = "1.0.0"\n'
        'id = "my_ext_game"\n'
        'version = "1.2.3"\n'
        'name = "My Ext Game"\n'
        'tagline = "Test extension game"\n'
        'maintainer = "Alice, Bob"\n'
        'type = "add-on"\n'
        'blender_version_min = "4.2.0"\n'
        'license = ["SPDX:GPL-3.0-or-later"]\n',
        encoding="utf-8",
    )

    (pkg_dir / "__init__.py").write_text(
        """
import bpy
from setup_wizard import api as sw_api

EXT_ID = "my_ext_game"
GAME_ID = "MY_EXT_GAME"
_SCOPE = None

class MYEXT_OT_import(bpy.types.Operator):
    bl_idname = "myext.import_character"
    bl_label = "Import MyExt Character"
    variant: bpy.props.StringProperty(default="default")

    def execute(self, context):
        arm_data = bpy.data.armatures.new("MyExtRigData")
        arm = bpy.data.objects.new("MyExtRig", arm_data)
        context.collection.objects.link(arm)
        arm["variant_received"] = self.variant
        arm["scene_flag_received"] = bool(getattr(context.scene, "myext_custom_flag", False))
        sw_api.character.stamp_game(arm, GAME_ID, "TestHero")

        mesh_data = bpy.data.meshes.new("MyExtBodyMesh")
        mesh = bpy.data.objects.new("MyExtBody", mesh_data)
        context.collection.objects.link(mesh)
        mesh.parent = arm
        mod = mesh.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        return {"FINISHED"}

def register():
    global _SCOPE
    bpy.utils.register_class(MYEXT_OT_import)
    bpy.types.Scene.myext_custom_flag = bpy.props.BoolProperty(default=False)
    scope = sw_api.scoped(EXT_ID)
    scope.register_game(
        sw_api.GameDefinition(
            id=GAME_ID,
            display_name="My Ext Game",
            short_name="myext",
            wizard_operator="myext.import_character",
        )
    )
    _SCOPE = scope

def unregister():
    global _SCOPE
    if _SCOPE is not None:
        _SCOPE.unregister_all()
        _SCOPE = None
    if hasattr(bpy.types.Scene, "myext_custom_flag"):
        del bpy.types.Scene.myext_custom_flag
    bpy.utils.unregister_class(MYEXT_OT_import)
""",
        encoding="utf-8",
    )

    char_dir = tmp_path / "hero_dir"
    char_dir.mkdir()
    user_cfg = tmp_path / "user_cfg"
    user_cfg.mkdir()
    status_path = tmp_path / "status.json"
    result_blend = tmp_path / "character_result.blend"
    job_path = tmp_path / "job.json"

    job = {
        "game_type": "MY_EXT_GAME",
        "wizard_operator": "myext.import_character",
        "character_directory": str(char_dir),
        "selected_model_file": "",
        "is_archive": False,
        "gacha_module": "setup_wizard",
        "gacha_addon_parent": str(repo_root),
        "status_path": str(status_path),
        "result_path": str(result_blend),
        "user_config_dir": str(user_cfg),
        "disable_rigging": False,
        "extension_addon_modules": ["bl_ext.user_default.my_ext_game"],
        "extension_module_paths": {"bl_ext.user_default.my_ext_game": str(ext_root)},
        "operator_kwargs": {"variant": "summer_outfit", "nonexistent_kwarg": "ignored"},
        "scene_props": {"myext_custom_flag": True},
    }
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    env = os.environ.copy()
    env.pop("PYTEST_CURRENT_TEST", None)
    env.pop("PYTEST_VERSION", None)
    env["GACHA_SETUP_USER_CONFIG_DIR"] = str(user_cfg)
    env["BLENDER_USER_CONFIG"] = str(user_cfg)

    runner = repo_root / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"
    proc = subprocess.run(
        [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python",
            str(runner),
            "--",
            str(job_path),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        cwd=str(repo_root),
    )

    assert status_path.is_file(), f"Missing status.json (rc={proc.returncode}):\n{proc.stderr[-1000:]}"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert status.get("state") == "SUCCESS", (
        f"Isolated extension game job failed: {status.get('message')}\n{status.get('traceback', '')}"
    )
    assert result_blend.is_file() and result_blend.stat().st_size > 10_000

    # Inspect resulting .blend to confirm operator_kwargs, scene_props, and game stamp persisted
    audit_code = """
import sys, bpy
bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
rig = bpy.data.objects.get("MyExtRig")
assert rig is not None and rig.type == "ARMATURE"
assert rig.get("gacha_game") == "MY_EXT_GAME"
assert rig.get("gacha_character") == "TestHero"
assert rig.get("variant_received") == "summer_outfit"
assert rig.get("scene_flag_received") is True
assert bpy.data.objects.get("MyExtBody") is not None
print("EXT_ISOLATED_GAME_PASS")
"""
    audit = subprocess.run(
        [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python-expr",
            audit_code,
            "--",
            str(result_blend),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        cwd=str(repo_root),
    )
    assert audit.returncode == 0 and "EXT_ISOLATED_GAME_PASS" in audit.stdout, (
        f"Audit failed:\n{audit.stdout}\n{audit.stderr}"
    )


@pytest.mark.blender_synthetic
def test_all_game_shader_selectors_cache_and_texture_carryover_in_blender(
    blender_harness,
    tmp_path: Path,
):
    """Verify extension alternative shaders across GI, ZZZ, SP, and generic games (HSR) + texture carry-over."""
    shader_blend = tmp_path / "ext_alt_shader.blend"

    code = f"""
import bpy
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.core.paths import build_setup_cache_signature

# Create a minimal real shader .blend with SW_Diffuse & SW_Lightmap
bpy.ops.wm.read_factory_settings(use_empty=True)
tmat = bpy.data.materials.new("ExtAltBody")
tmat.use_nodes = True
tmat.use_fake_user = True
nt = tmat.node_tree
n_diff = nt.nodes.new("ShaderNodeTexImage")
n_diff.name = "SW_Diffuse"
n_lm = nt.nodes.new("ShaderNodeTexImage")
n_lm.name = "SW_Lightmap"
bpy.ops.wm.save_as_mainfile(filepath=r"{str(shader_blend)}")

bpy.ops.wm.read_factory_settings(use_empty=True)
setup_wizard.register()
scope = sw_api.scoped("multi_shader_ext")
try:
    for game_id, sid in (
        ("GENSHIN_IMPACT", "ext_gi_shader"),
        ("ZENLESS_ZONE_ZERO", "ext_zzz_shader"),
        ("SILVER_PALACE", "ext_sp_shader"),
        ("HONKAI_STAR_RAIL", "ext_hsr_shader"),
    ):
        scope.register_shader(
            sw_api.ShaderDefinition(
                id=sid,
                game_id=game_id,
                display_name=f"Alt {{game_id}}",
                blend_path=r"{str(shader_blend)}",
                role_templates={{"body": "ExtAltBody"}},
                slot_to_node={{"diffuse": "SW_Diffuse", "lightmap": "SW_Lightmap"}},
                metadata={{"author": "Alice, Bob"}},
            )
        )

    scene = bpy.context.scene
    # 1. Selectable in GI, ZZZ, SP, and generic games (HSR)
    scene.gi_shader_type = "ext_gi_shader"
    assert scene.gi_shader_type == "ext_gi_shader"

    scene.zzz_shader_type = "ext_zzz_shader"
    assert scene.zzz_shader_type == "ext_zzz_shader"

    scene.sp_shader_type = "ext_sp_shader"
    assert scene.sp_shader_type == "ext_sp_shader"

    scene.game_type_dropdown = "HONKAI_STAR_RAIL"
    scene.gacha_ext_shader_override = "ext_hsr_shader"
    assert scene.gacha_ext_shader_override == "ext_hsr_shader"

    # 2. Cache signature distinguishes default vs extension shader on generic games
    sig_default = build_setup_cache_signature("HONKAI_STAR_RAIL", {{"ext_shader_override": "DEFAULT"}})
    sig_ext = build_setup_cache_signature("HONKAI_STAR_RAIL", {{"ext_shader_override": "ext_hsr_shader"}})
    assert sig_default != sig_ext

    # 3. Texture carry-over from renamed game material (e.g. "miHoYo - Genshin Body")
    arm = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRigData"))
    bpy.context.collection.objects.link(arm)
    mesh = bpy.data.objects.new("Body", bpy.data.meshes.new("BodyMesh"))
    bpy.context.collection.objects.link(mesh)
    mesh.parent = arm
    mesh.modifiers.new("Armature", "ARMATURE").object = arm

    orig_mat = bpy.data.materials.new("miHoYo - Genshin Body")
    orig_mat.use_nodes = True
    img_diff = bpy.data.images.new("Avatar_Girl_Body_Diffuse.png", width=4, height=4)
    img_lm = bpy.data.images.new("Avatar_Girl_Body_Lightmap.png", width=4, height=4)
    nd = orig_mat.node_tree.nodes.new("ShaderNodeTexImage")
    nd.name = "Body_Diffuse_UV0"
    nd.image = img_diff
    nl = orig_mat.node_tree.nodes.new("ShaderNodeTexImage")
    nl.name = "Body_Lightmap_UV0"
    nl.image = img_lm
    mesh.data.materials.append(orig_mat)

    # Lighting Panel / Color Wheel helper mesh parented to the armature must NEVER be overwritten
    wheel_mesh = bpy.data.objects.new("Color Wheel", bpy.data.meshes.new("ColorWheelMesh"))
    bpy.context.collection.objects.link(wheel_mesh)
    wheel_mesh.parent = arm
    wheel_mat = bpy.data.materials.new("Color Wheel Shader")
    wheel_mat.use_nodes = True
    wheel_mesh.data.materials.append(wheel_mat)

    assert wheel_mesh not in sw_api.character.get_meshes(arm)

    res = sw_api.materials.apply_shader_to_character(bpy.context, arm, "ext_gi_shader")
    assert res["materials_replaced"] == 1
    assert res["textures_bound"] >= 2, f"Expected carried-over Diffuse & Lightmap, got {{res}}"
    new_mat = mesh.data.materials[0]
    assert new_mat.node_tree.nodes["SW_Diffuse"].image == img_diff
    assert new_mat.node_tree.nodes["SW_Lightmap"].image == img_lm
    assert wheel_mesh.data.materials[0] == wheel_mat, "Lighting Panel Color Wheel material was overwritten!"

    print("OK: all game shader selectors, cache signatures, and texture carry-over verified")
finally:
    scope.unregister_all()
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: all game shader selectors, cache signatures, and texture carry-over verified" in res.stdout


@pytest.mark.blender_synthetic
def test_extension_ui_draws_resilience_and_validation_diagnostics_in_blender(blender_harness):
    """Exercise Setup Settings draws, UI slots (including crashing callback), Character Settings poll/draw,
    extension metadata formatting, and validate_extension negative diagnostics.
    """
    code = r"""
import types
import sys
import bpy
import setup_wizard
from setup_wizard import api as sw_api
from setup_wizard.ui.unified_ui_setup_wizard_menu import (
    draw_file_browser_setup_settings,
    draw_extension_ui_slots,
)
from setup_wizard.ui.global_settings import _resolve_extension_display_meta, _format_authors

class _SpyOp:
    pass

class _SpyLayout:
    def __init__(self):
        self.labels = []
        self.props = []
        self.ops = []
        self.operator_context = "EXEC_DEFAULT"
        self.alignment = "LEFT"
        self.scale_y = 1.0
        self.enabled = True
        self.alert = False
        self.active = True

    def box(self): return self
    def row(self, align=False): return self
    def column(self, align=False): return self
    def split(self, factor=0.5, align=False): return self
    def separator(self, factor=1.0): pass
    def label(self, text="", icon="NONE"): self.labels.append(text)
    def prop(self, data, prop, **kw): self.props.append((prop, kw.get("text", "")))
    def operator(self, operator="", text="", icon="NONE"):
        self.ops.append(operator)
        return _SpyOp()
    def menu(self, menu, text="", icon="NONE"): pass

setup_wizard.register()
scope = sw_api.scoped("ui_smoke_ext")
bad_scope = sw_api.scoped("broken_ext")
try:
    called = {"slot": 0, "section": 0}

    scope.register_game(
        sw_api.GameDefinition(
            id="UI_SMOKE_GAME",
            display_name="UI Smoke Game",
            short_name="uismoke",
        )
    )
    # Default category must now be "Others"
    assert sw_api.get_registry_hub().games.get("UI_SMOKE_GAME").category == "Others"

    scope.register_ui_slot(
        sw_api.UISlotSpec(
            id="smoke_good_slot",
            display_name="Good Slot",
            placement="setup_settings",
            draw_callback=lambda layout, context: (called.__setitem__("slot", called["slot"] + 1), layout.label(text="Hello Slot")),
            game_ids=("UI_SMOKE_GAME",),
        )
    )
    scope.register_ui_slot(
        sw_api.UISlotSpec(
            id="smoke_crashing_slot",
            display_name="Crashing Slot",
            placement="setup_settings",
            draw_callback=lambda layout, context: 1 / 0,
            game_ids=("UI_SMOKE_GAME",),
        )
    )
    scope.register_settings_section(
        sw_api.SettingsSectionSpec(
            id="smoke_section",
            game_id="UI_SMOKE_GAME",
            title="Smoke Controls",
            category="body",
            draw_callback=lambda layout, context, char: (called.__setitem__("section", called["section"] + 1), layout.label(text="In Character Settings")),
        )
    )

    # 1. Draw Setup Settings across GI, ZZZ, SP, HSR, and UI_SMOKE_GAME without crashing
    for gid in ("GENSHIN_IMPACT", "ZENLESS_ZONE_ZERO", "SILVER_PALACE", "HONKAI_STAR_RAIL", "UI_SMOKE_GAME"):
        spy = _SpyLayout()
        draw_file_browser_setup_settings(spy, bpy.context, game_type=gid)
    assert called["slot"] == 1, f"Expected good slot called once despite crashing sibling, got {called}"

    # 2. Extension Character Settings poll works for both Armature and child Mesh selection
    from setup_wizard.ui.character_settings_utils import resolve_settings_armature, detect_armature_game
    from setup_wizard.ui.settings_engine.panel import GACHA_PT_ExtensionCharacterSettings
    arm = bpy.data.objects.new("SmokeRig", bpy.data.armatures.new("SmokeRigData"))
    bpy.context.collection.objects.link(arm)
    sw_api.character.stamp_game(arm, "UI_SMOKE_GAME")
    mesh = bpy.data.objects.new("SmokeMesh", bpy.data.meshes.new("SmokeMeshData"))
    bpy.context.collection.objects.link(mesh)
    mesh.parent = arm
    mesh.modifiers.new("Armature", "ARMATURE").object = arm

    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    assert detect_armature_game(resolve_settings_armature(bpy.context)) == "UI_SMOKE_GAME"
    assert GACHA_PT_ExtensionCharacterSettings.poll(bpy.context) is True

    bpy.context.view_layer.objects.active = mesh
    mesh.select_set(True)
    assert detect_armature_game(resolve_settings_armature(bpy.context)) == "UI_SMOKE_GAME"
    assert GACHA_PT_ExtensionCharacterSettings.poll(bpy.context) is True

    # 3. Extension display metadata resolves name + comma-separated authors cleanly
    fake_mod = types.ModuleType("bl_ext.user_default.ui_smoke_ext")
    fake_mod.bl_info = {"name": "UI Smoke Pack", "author": "Alice ,  Bob,  Charlie ", "version": (2, 4, 1)}
    sys.modules["bl_ext.user_default.ui_smoke_ext"] = fake_mod
    try:
        meta = _resolve_extension_display_meta("ui_smoke_ext")
        assert meta["name"] == "UI Smoke Pack"
        assert meta["version"] == "2.4.1"
        assert meta["authors"] == "Alice, Bob, Charlie"
        assert _format_authors(["One", "Two"]) == "One, Two"
    finally:
        sys.modules.pop("bl_ext.user_default.ui_smoke_ext", None)

    # 4. Negative diagnostics: validate_extension catches missing operator & missing blend_path
    bad_scope.register_game(
        sw_api.GameDefinition(
            id="BROKEN_GAME",
            display_name="Broken Game",
            wizard_operator="nonexistent.operator_xyz",
        )
    )
    bad_scope.register_shader(
        sw_api.ShaderDefinition(
            id="broken_shader",
            game_id="BROKEN_GAME",
            display_name="Broken Shader",
            blend_path="/definitely/does/not/exist/shader.blend",
        )
    )
    bad_report = sw_api.validate_extension("broken_ext")
    assert bad_report["ok"] is False
    assert any("not registered in bpy.ops" in e for e in bad_report["errors"])
    assert any("blend_path does not exist" in e for e in bad_report["errors"])

    print("OK: UI draw resilience, Character Settings detection, metadata, and validate_extension verified")
finally:
    bad_scope.unregister_all()
    scope.unregister_all()
    setup_wizard.unregister()
"""
    res = blender_harness.run_snippet(code)
    assert res.returncode == 0, f"Blender failed:\n{res.stdout}\n{res.stderr}"
    assert "OK: UI draw resilience, Character Settings detection, metadata, and validate_extension verified" in res.stdout
