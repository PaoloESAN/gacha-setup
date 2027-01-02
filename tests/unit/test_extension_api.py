"""Unit tests for setup_wizard.api, built-in immutability, RigConfig, and UserConfigStore."""

from __future__ import annotations

from pathlib import Path

import pytest

from setup_wizard import api as sw_api
from setup_wizard.api.registries import BuiltInOverwriteError, RegistryHub
from setup_wizard.api.types import (
    GameDefinition,
    MaterialRule,
    RigConfig,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    WidgetPackSpec,
)
from setup_wizard.core.builtins import register_builtin_definitions
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.domain.game_types import GameType


@pytest.mark.unit
def test_builtin_definitions_cover_all_games_and_real_assets():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    expected_games = {g.name for g in GameType}
    assert set(hub.games.ids()) == expected_games

    # Unified default bone shapes: RootShapes (By Llama)
    default_pack = hub.widget_packs.get("default_genshin")
    assert default_pack is not None
    assert default_pack.display_name == "Default (by Llama)"
    assert default_pack.builtin is True
    assert Path(default_pack.blend_path).is_file()

    # Every built-in shader blend file exists on disk
    for shader in hub.shaders.values():
        assert shader.builtin is True
        assert Path(shader.blend_path).is_file(), f"Missing shader blend: {shader.blend_path}"


@pytest.mark.unit
def test_builtin_games_and_shaders_are_immutable():
    hub = RegistryHub()
    register_builtin_definitions(hub)

    with pytest.raises(BuiltInOverwriteError):
        sw_api.register_game(
            GameDefinition(id="GENSHIN_IMPACT", display_name="Hijacked GI"),
            extension_id="evil_addon",
            hub=hub,
        )

    with pytest.raises(BuiltInOverwriteError):
        sw_api.register_shader(
            ShaderDefinition(id="gi_primotoon_v4", game_id="GENSHIN_IMPACT", display_name="Hijacked Shader"),
            extension_id="evil_addon",
            hub=hub,
        )

    with pytest.raises(BuiltInOverwriteError):
        hub.games.unregister("GENSHIN_IMPACT")

    # Frozen dataclasses cannot be mutated in place
    gi = hub.games.get("GENSHIN_IMPACT")
    with pytest.raises(Exception):
        gi.display_name = "Mutated"  # type: ignore[misc]


@pytest.mark.unit
def test_external_extension_registers_and_unregisters_atomically():
    hub = RegistryHub()
    register_builtin_definitions(hub)
    ext_id = "my_custom_ext"

    sw_api.register_game(
        GameDefinition(id="CUSTOM_GAME", display_name="Custom Game"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_shader(
        ShaderDefinition(id="gi_alt_toon", game_id="GENSHIN_IMPACT", display_name="Alt Toon Shader"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_material_rule(
        MaterialRule(id="gi_alt_rule", game_id="GENSHIN_IMPACT", role="body", priority=10),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_texture_resolver(
        TextureResolverSpec(id="gi_alt_tex", game_id="GENSHIN_IMPACT", slot_mappings={"diffuse": ("_D",)}),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_rig_profile(
        RigProfileSpec(id="custom_rig", game_id="CUSTOM_GAME", display_name="Custom Rig"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_widget_pack(
        WidgetPackSpec(id="custom_widgets", display_name="Custom Widgets", source_type="procedural"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_settings_section(
        SettingsSectionSpec(id="custom_sec", game_id="GENSHIN_IMPACT", title="Custom Controls"),
        extension_id=ext_id,
        hub=hub,
    )
    sw_api.register_shader_default_override(
        ShaderDefaultOverride(
            id="user_rim",
            game_id="GENSHIN_IMPACT",
            shader_id="gi_primotoon_v4",
            target_socket="Rim Scale",
            value=(0.5, 0.5, 0.0),
            locked=True,
        ),
        extension_id=ext_id,
        hub=hub,
    )

    assert "CUSTOM_GAME" in hub.games
    assert "gi_alt_toon" in {s.id for s in hub.shaders_for_game("GENSHIN_IMPACT")}
    assert ext_id in hub.list_extensions()

    removed = sw_api.unregister_extension(ext_id, hub=hub)
    assert removed["games"] == 1
    assert removed["shaders"] == 1
    assert "CUSTOM_GAME" not in hub.games
    assert "GENSHIN_IMPACT" in hub.games
    assert "default_genshin" in hub.widget_packs
    assert ext_id not in hub.list_extensions()


@pytest.mark.unit
def test_rig_config_roundtrip_and_user_store_persistence(tmp_path):
    store = UserConfigStore(config_dir=tmp_path)
    cfg = RigConfig(
        widget_pack_id="default_genshin",
        use_arm_ik_poles=True,
        use_leg_ik_poles=True,
        arm_ik_fk_default=1.0,
        allow_arm_ik_stretch=True,
        default_visible_collections=("Face", "Arm.L (FK)", "Hair"),
        widget_overrides={"root": {"scale": 1.25}},
    )
    store.save_rig_config(cfg)
    store.save_rig_preset("FK + Poles", cfg)

    loaded = store.load_rig_config()
    assert loaded == cfg
    presets = store.list_rig_presets()
    assert presets["FK + Poles"] == cfg

    ov = ShaderDefaultOverride(
        id="gi_outline_lock",
        game_id="GENSHIN_IMPACT",
        shader_id="gi_primotoon_v4",
        target_socket="Outline Thickness",
        value=0.18,
        locked=True,
    )
    store.save_shader_defaults([ov])
    store.set_preferred_shader("genshin_impact", "gi_starriia_v34")

    assert store.load_shader_defaults() == [ov]
    assert store.get_preferred_shader("GENSHIN_IMPACT") == "gi_starriia_v34"


@pytest.mark.unit
def test_public_helpers_vpd_parser_scoped_and_limb_mode(tmp_path):
    from types import SimpleNamespace

    # 1. Pure-Python VPD parser (Shift-JIS bytes with bone + morph)
    vpd_text = (
        "Vocaloid Pose Data file\r\n\r\n"
        "TestModel.osm;\r\n"
        "2;\r\n\r\n"
        "Bone0{左腕\r\n"
        "  1.0,2.0,3.0;\r\n"
        "  0.1,0.2,0.3,0.9;\r\n"
        "}\r\n\r\n"
        "Bone1{右足ＩＫ\r\n"
        "  0.0,0.5,-1.0;\r\n"
        "  0.0,0.0,0.0,1.0;\r\n"
        "}\r\n\r\n"
        "Morph0{あ\r\n"
        "  0.75;\r\n"
        "}\r\n"
    )
    vpd_path = tmp_path / "sample.vpd"
    vpd_path.write_bytes(vpd_text.encode("cp932"))

    parsed = sw_api.motion.parse_vpd_file(vpd_path)
    assert parsed.source_model == "TestModel.osm"
    assert parsed.has_ik_bones is True
    assert parsed.bones["左腕"].translation == (1.0, 2.0, 3.0)
    assert parsed.bones["左腕"].quaternion_xyzw == (0.1, 0.2, 0.3, 0.9)
    assert parsed.morphs["あ"] == 0.75

    # Read-only check against one real .vpd in extensiones/ if present
    real_vpd = Path(__file__).resolve().parents[2] / "extensiones" / "[76 Poses] MMD MEGA POSE PACK" / "pose pack 1 [IK SUPPORT]" / "1.vpd"
    if real_vpd.is_file():
        real_parsed = sw_api.motion.parse_vpd_file(real_vpd)
        assert len(real_parsed.bones) > 50
        assert real_parsed.has_ik_bones is True

    # 2. ExtensionScope tagged registration & cleanup
    hub = RegistryHub()
    register_builtin_definitions(hub)
    scope = sw_api.scoped("my_pose_ext", hub=hub)
    scope.register_utility(
        sw_api.UtilityActionSpec(
            id="my_pose_btn",
            display_name="My Pose",
            operator="my_pose_ext.apply_pose",
            icon="POSE_HLT",
            order=50,
        )
    )
    assert "my_pose_btn" in hub.utilities
    assert hub.utilities.get_extension_id("my_pose_btn") == "my_pose_ext"
    removed = scope.unregister_all()
    assert removed.get("utilities") == 1
    assert "my_pose_btn" not in hub.utilities

    # 3. RigAPI.set_limb_mode works uniformly without bpy
    bones = {
        "upper_arm_parent.L": {"IK_FK": 0.0, "pole_vector": False, "IK_Stretch": 0.0},
        "upper_arm_parent.R": {"IK_FK": 0.0, "pole_vector": False, "IK_Stretch": 0.0},
        "thigh_parent.L": {"IK_FK": 1.0, "pole_vector": False, "IK_Stretch": 0.0},
        "thigh_parent.R": {"IK_FK": 1.0, "pole_vector": False, "IK_Stretch": 0.0},
    }
    fake_rig = SimpleNamespace(pose=SimpleNamespace(bones=bones))
    updated = sw_api.rig.set_limb_mode(
        fake_rig,
        arms="FK",
        legs="IK",
        arm_poles=True,
        leg_poles=True,
        arm_stretch=True,
        leg_stretch=False,
    )
    assert updated == 12
    assert bones["upper_arm_parent.L"]["IK_FK"] == 1.0
    assert bones["thigh_parent.R"]["IK_FK"] == 0.0
    assert bones["upper_arm_parent.R"]["pole_vector"] is True
    assert bones["upper_arm_parent.L"]["IK_Stretch"] == 1.0
    assert bones["thigh_parent.L"]["IK_Stretch"] == 0.0


@pytest.mark.unit
def test_rig_api_run_base_rig_forwards_extension_flags_and_hook(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    captured = {}
    hook_calls = []

    class _FakeRig(dict):
        name = "StrinovaRig"
        type = "ARMATURE"

    final_rig = _FakeRig()
    arm_in = SimpleNamespace(name="Bip001_Body", select_set=lambda _v: None)

    fake_bpy = types.ModuleType("bpy")
    fake_bpy.ops = SimpleNamespace(
        hoyoverse=SimpleNamespace(
            rig_character=lambda **kw: captured.update(kw)
        )
    )
    monkeypatch.setitem(sys.modules, "bpy", fake_bpy)

    fake_rig_ui = types.ModuleType("setup_wizard.character_rig_setup.rig_ui_utils")
    fake_rig_ui.find_target_armature = lambda _ctx: final_rig
    monkeypatch.setitem(sys.modules, "setup_wizard.character_rig_setup.rig_ui_utils", fake_rig_ui)

    stamped = []
    fake_cs_utils = types.ModuleType("setup_wizard.ui.character_settings_utils")
    fake_cs_utils.stamp_rig_game = lambda rig, game_id: (stamped.append((rig, game_id)), rig.__setitem__("gacha_game", game_id))
    monkeypatch.setitem(sys.modules, "setup_wizard.ui.character_settings_utils", fake_cs_utils)

    ctx = SimpleNamespace(view_layer=SimpleNamespace(objects=SimpleNamespace(active=None)))
    out = sw_api.rig.run_base_rig(
        ctx,
        base_game_type="NEVERNESS_TO_EVERNESS",
        armature=arm_in,
        stamp_game_id="STRINOVA",
        skip_face_rig=True,
        skip_lighting_panel=True,
        skip_physics=True,
        on_after_rig=lambda rig, c: hook_calls.append((rig.name, c is ctx)),
    )
    assert out is final_rig
    assert captured == {
        "game_type": "NEVERNESS_TO_EVERNESS",
        "target_armature": "Bip001_Body",
        "skip_face_rig": True,
        "skip_lighting_panel": True,
        "skip_physics": True,
        "stamp_game_type": "STRINOVA",
    }
    assert stamped == [(final_rig, "STRINOVA")]
    assert final_rig["gacha_game"] == "STRINOVA"
    assert hook_calls == [("StrinovaRig", True)]


@pytest.mark.unit
def test_game_definition_manual_steps_and_hide_flag():
    from setup_wizard import api as sw_api

    step = sw_api.ManualStepSpec(
        operator="jcs.scan_library",
        text="Scan ASBR Library",
        icon="FILE_REFRESH",
        kwargs={"foo": "bar"},
    )
    with pytest.raises(TypeError):
        step.kwargs["foo"] = "mutated"  # type: ignore[index]

    gdef_custom = sw_api.GameDefinition(
        id="JOJO_CUSTOM",
        display_name="JoJo Custom",
        manual_steps=(
            step,
            {"operator": "jcs.import_character", "text": "Import Character", "icon": "IMPORT"},
        ),
    )
    assert len(gdef_custom.manual_steps) == 2
    assert isinstance(gdef_custom.manual_steps[1], sw_api.ManualStepSpec)
    assert gdef_custom.manual_steps[1].operator == "jcs.import_character"
    assert gdef_custom.show_manual_setup is True

    gdef_hidden = sw_api.GameDefinition(
        id="HIDDEN_MANUAL",
        display_name="Hidden Manual",
        show_manual_setup=False,
    )
    assert gdef_hidden.show_manual_setup is False
    assert gdef_hidden.manual_steps is None


@pytest.mark.unit
def test_custom_rig_bone_collections_fallback():
    from types import SimpleNamespace
    import sys

    prev_bpy = sys.modules.get("bpy")
    sys.modules["bpy"] = SimpleNamespace(types=SimpleNamespace(Panel=object))
    try:
        import importlib
        import setup_wizard.ui.character_settings_tabs as tabs
        importlib.reload(tabs)

        events = []

        class _DummyLayout:
            def column(self, **kw):
                return self
            def row(self, **kw):
                return self
            def separator(self):
                events.append(("sep",))
            def label(self, text="", **kw):
                events.append(("label", text))
            def prop(self, obj, prop, **kw):
                events.append(("prop", prop, kw.get("text", "")))

        arm = SimpleNamespace(
            type="ARMATURE",
            data=SimpleNamespace(
                collections=[
                    SimpleNamespace(name="01 Main", bones=[object()]),
                    SimpleNamespace(name="02 Arms & Legs", bones=[object()]),
                    SimpleNamespace(name="Empty Layer", bones=[]),
                    SimpleNamespace(name="99 Internal", bones=[object()]),
                ]
            ),
        )
        tabs.draw_bone_layers(_DummyLayout(), arm)
        visible_names = [e[2] for e in events if e[0] == "prop" and e[1] == "is_visible"]
        assert visible_names == ["01 Main", "02 Arms & Legs", "99 Internal"]
        assert ("sep",) in events
    finally:
        if prev_bpy is None:
            sys.modules.pop("bpy", None)
        else:
            sys.modules["bpy"] = prev_bpy


@pytest.mark.unit
def test_remove_extension_by_id_local_pack_and_protected(tmp_path):
    from setup_wizard import api as sw_api
    from setup_wizard.ui.global_settings import remove_extension_by_id

    hub = sw_api.RegistryHub()
    # Protected IDs cannot be removed
    ok, _ = remove_extension_by_id("builtin", extensions_dir=tmp_path, hub=hub)
    assert not ok
    ok, _ = remove_extension_by_id("setup_wizard", extensions_dir=tmp_path, hub=hub)
    assert not ok

    # Local extension pack is unregistered and deleted from disk
    pack_dir = tmp_path / "my_pack"
    pack_dir.mkdir()
    (pack_dir / "manifest.json").write_text('{"id": "my_pack", "name": "My Pack"}', encoding="utf-8")
    hub.games.register(
        "MY_PACK_GAME",
        sw_api.GameDefinition(id="MY_PACK_GAME", display_name="My Pack Game"),
        extension_id="my_pack",
    )
    assert "my_pack" in hub.list_extensions()

    ok, msg = remove_extension_by_id("my_pack", extensions_dir=tmp_path, hub=hub)
    assert ok, msg
    assert not pack_dir.exists()
    assert "my_pack" not in hub.list_extensions()
    assert "MY_PACK_GAME" not in hub.games


@pytest.mark.unit
def test_multishader_and_universal_settings_sections(tmp_path):
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.api.types import GameDefinition, SettingsSectionSpec, ShaderDefinition
    from setup_wizard.core.user_store import UserConfigStore

    hub = RegistryHub()
    hub.games.register("GENSHIN_IMPACT", GameDefinition(id="GENSHIN_IMPACT", display_name="GI", builtin=True), builtin=True)
    hub.games.register("FUTURE_GAME", GameDefinition(id="FUTURE_GAME", display_name="Future Game"), extension_id="ext_g")

    univ = ShaderDefinition(id="universal_toon", game_id="*", display_name="Universal Toon")
    subset = ShaderDefinition(
        id="hoyo_toon",
        game_id="",
        game_ids=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL"),
        display_name="HoYo Toon",
    )
    hub.shaders.register(univ.id, univ, extension_id="ext_sh")
    hub.shaders.register(subset.id, subset, extension_id="ext_sh")

    assert univ.is_universal is True
    assert subset.is_universal is False
    assert [s.id for s in hub.universal_shaders()] == ["universal_toon"]
    assert {s.id for s in hub.shaders_for_game("GENSHIN_IMPACT")} == {"universal_toon", "hoyo_toon"}
    assert {s.id for s in hub.shaders_for_game("FUTURE_GAME")} == {"universal_toon"}

    sec = SettingsSectionSpec(
        id="univ_sec",
        game_id="*",
        title="Universal Toon Settings",
        shader_ids=("universal_toon",),
    )
    hub.settings_sections.register(sec.id, sec, extension_id="ext_sh")
    assert [s.id for s in hub.settings_sections_for_game("FUTURE_GAME")] == ["univ_sec"]

    store = UserConfigStore(config_dir=tmp_path)
    store.set_preferred_shader("GENSHIN_IMPACT", "gi_primotoon_v4")
    assert store.get_preferred_shader("GENSHIN_IMPACT") == "gi_primotoon_v4"
    store.set_universal_shader_override("universal_toon")
    assert store.get_universal_shader_override() == "universal_toon"
    assert store.get_preferred_shader("GENSHIN_IMPACT") == "universal_toon"
    assert store.get_preferred_shader("FUTURE_GAME") == "universal_toon"
    store.set_universal_shader_override("")
    assert store.get_preferred_shader("GENSHIN_IMPACT") == "gi_primotoon_v4"


@pytest.mark.unit
def test_validate_extension_counts_all_16_registries():
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.api.types import MaterialRule
    from setup_wizard.api.validation import validate_extension

    hub = RegistryHub()
    rule = MaterialRule(id="only_rule", game_id="*", role="hair", match_material_patterns=("hair",))
    hub.material_rules.register(rule.id, rule, extension_id="rule_only_ext")

    report = validate_extension("rule_only_ext", hub=hub, check_blender_ops=False)
    assert report["ok"] is True, report["errors"]
    assert report["counts"]["material_rules"] == 1
    assert "texture_resolvers" in report["counts"]
    assert "lights_plus" in report["counts"]


@pytest.mark.unit
def test_api_readiness_capabilities_and_scoped_events():
    from setup_wizard import api as sw_api
    from setup_wizard.api.registries import RegistryHub

    sw_api.clear_events()
    try:
        assert sw_api.is_ready() is False
        assert sw_api.supports("multishader") is True
        assert sw_api.supports("events") is True
        assert sw_api.supports("rig.universal_controls") is True
        assert isinstance(sw_api.version, tuple)

        seen = []
        assert sw_api.when_ready(lambda: seen.append("queued"), extension_id="ext_ev") is False
        assert seen == []

        hub = RegistryHub()
        scope = sw_api.scoped("ext_ev", hub=hub)
        scope.on("character_setup_finished", lambda **kw: seen.append(("setup", kw.get("game_id"))))

        sw_api.mark_ready()
        assert sw_api.is_ready() is True
        assert seen == ["queued"]
        # Subsequent when_ready fires immediately
        assert sw_api.when_ready(lambda: seen.append("immediate"), extension_id="ext_ev") is True
        assert seen == ["queued", "immediate"]

        assert sw_api.emit("character_setup_finished", game_id="GENSHIN_IMPACT") == 1
        assert seen[-1] == ("setup", "GENSHIN_IMPACT")

        # Unregistering extension cleans up its event listeners automatically
        removed = scope.unregister_all()
        assert removed.get("events", 0) >= 1
        assert sw_api.emit("character_setup_finished", game_id="GENSHIN_IMPACT") == 0
    finally:
        sw_api.clear_events()


@pytest.mark.unit
def test_universal_rig_control_map():
    from types import SimpleNamespace
    from setup_wizard.api.helpers import RigAPI

    class _FakePoseBones(dict):
        def __iter__(self):
            return iter(self.values())

    bone_names = [
        "root", "torso", "hips", "chest", "neck", "head",
        "hand_ik.L", "hand_fk.L", "hand_ik.R", "foot_ik.L", "foot_ik.R",
        "thumb.01_master.L", "f_index.01_master.L", "f_index.01_master.R",
        "DEF-hand.L", "ORG-head", "MCH-torso",
    ]
    pbones = _FakePoseBones({n: SimpleNamespace(name=n) for n in bone_names})
    fake_rig = SimpleNamespace(pose=SimpleNamespace(bones=pbones))

    assert RigAPI.get_control(fake_rig, "hand.L").name == "hand_ik.L"
    assert RigAPI.get_control(fake_rig, "hand_fk.L").name == "hand_fk.L"
    assert RigAPI.get_control(fake_rig, "head").name == "head"
    assert RigAPI.get_control(fake_rig, "hips").name == "hips"

    fingers_l = RigAPI.get_controls(fake_rig, group="fingers.L")
    assert set(fingers_l.keys()) == {"thumb.01_master.L", "f_index.01_master.L"}
    fingers_all = RigAPI.get_controls(fake_rig, group="fingers")
    assert "f_index.01_master.R" in fingers_all
    assert "DEF-hand.L" not in fingers_all

    ik_ctrls = RigAPI.get_controls(fake_rig, group="ik")
    assert set(ik_ctrls.keys()) == {"hand_ik.L", "hand_ik.R", "foot_ik.L", "foot_ik.R"}


@pytest.mark.unit
def test_per_extension_check_one(tmp_path):
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.api.types import ExtensionUpdateSource
    from setup_wizard.extensions.updater import ExtensionUpdateManager

    hub = RegistryHub()
    src = ExtensionUpdateSource(
        extension_id="my_github_ext",
        name="My GitHub Ext",
        current_version="1.0.0",
        update_url="https://api.github.com/repos/owner/repo/releases/latest",
        is_local_pack=True,
    )
    hub.extension_updaters.register(src.extension_id, src, extension_id="my_github_ext")

    fake_payload = b'{"tag_name": "v1.2.0", "html_url": "https://github.com/owner/repo/releases/tag/v1.2.0"}'
    mgr = ExtensionUpdateManager(
        status_path=tmp_path / "ext_status.json",
        fetcher=lambda _url, _timeout=6.0: fake_payload,
    )
    res = mgr.check_one("my_github_ext", hub=hub)
    assert res is not None
    assert res.update_available is True
    assert res.latest_version == "v1.2.0"
    assert mgr.check_one("no_updater_ext", hub=hub) is None


@pytest.mark.unit
def test_isolation_api_prioritizes_isolated_and_normalizes_idname(monkeypatch):
    from types import SimpleNamespace
    from setup_wizard.api.helpers import IsolationAPI, _normalize_operator_idname

    assert _normalize_operator_idname("PETIT_PLANET_OT_setup_wizard_ui") == "petit_planet.setup_wizard_ui"
    assert _normalize_operator_idname("petit_planet.setup_wizard_ui") == "petit_planet.setup_wizard_ui"

    captured = {}
    monkeypatch.delenv("GACHA_SETUP_IN_ISOLATED_WORKER", raising=False)
    monkeypatch.setattr(
        IsolationAPI,
        "launch_job",
        staticmethod(lambda ctx, **kw: (captured.update(kw) or {"FINISHED"})),
    )

    ran = []
    op = SimpleNamespace(bl_idname="PETIT_PLANET_OT_setup_wizard_ui")
    res = IsolationAPI.run_isolated_setup(
        None,
        game_id="PETIT_PLANET",
        operator=op,
        character_directory="/tmp/yunguo",
        selected_model_file="/tmp/yunguo/Yunguo.fbx",
        run_fn=lambda: ran.append("ran"),
    )
    assert res == {"FINISHED"}
    assert ran == []  # Delegated to isolated worker instead of running inline
    assert captured["game_id"] == "PETIT_PLANET"
    assert captured["operator_kwargs"]["directory"] == "/tmp/yunguo"
    assert captured["operator_kwargs"]["filepath"] == "/tmp/yunguo/Yunguo.fbx"

    # Inside worker: executes run_fn directly
    monkeypatch.setenv("GACHA_SETUP_IN_ISOLATED_WORKER", "1")
    res_worker = IsolationAPI.run_isolated_setup(
        None,
        game_id="PETIT_PLANET",
        operator=op,
        run_fn=lambda: ran.append("ran_in_worker"),
    )
    assert res_worker == {"FINISHED"}
    assert ran == ["ran_in_worker"]


@pytest.mark.unit
def test_extension_shader_global_settings_and_effective_resolution(tmp_path):
    from setup_wizard.api.helpers import MaterialsAPI
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.api.types import GameDefinition, ShaderDefinition
    from setup_wizard.core.user_store import UserConfigStore
    from setup_wizard.ui.global_settings import (
        list_games_with_selectable_extension_shaders,
        set_game_default_shader_preference,
    )

    hub = RegistryHub()
    hub.games.register(
        "NEVERNESS_TO_EVERNESS",
        GameDefinition(
            id="NEVERNESS_TO_EVERNESS",
            display_name="Neverness to Everness",
            short_name="NTE",
            default_shader_id="nte_default",
            builtin=True,
        ),
        builtin=True,
    )
    hub.shaders.register(
        "nte_default",
        ShaderDefinition(
            id="nte_default",
            game_id="NEVERNESS_TO_EVERNESS",
            display_name="NTE Built-in",
            builtin=True,
        ),
        builtin=True,
    )
    hub.shaders.register(
        "nte_mmd_v1",
        ShaderDefinition(
            id="nte_mmd_v1",
            game_id="NEVERNESS_TO_EVERNESS",
            display_name="NTE MMD Shader",
            builtin=False,
        ),
        extension_id="nte_mmd_shader",
    )
    hub.shaders.register(
        "universal_toon",
        ShaderDefinition(
            id="universal_toon",
            game_id="*",
            display_name="Universal Toon",
            builtin=False,
        ),
        extension_id="univ_ext",
    )

    # 1. Global Settings must list NTE with BOTH its game-specific extension shader AND any
    #    user-selectable universal multishader so every game can be configured one-by-one.
    selectable = list_games_with_selectable_extension_shaders(hub=hub)
    game_ids = [g.id for g, _shds in selectable]
    assert "NEVERNESS_TO_EVERNESS" in game_ids
    nte_shaders = dict((g.id, shds) for g, shds in selectable)["NEVERNESS_TO_EVERNESS"]
    assert [s.id for s in nte_shaders] == ["nte_mmd_v1", "universal_toon"]

    # Developer-only base shaders (user_selectable=False) must NOT pollute user Global Settings selectors
    hub.shaders.register(
        "dev_base_toon",
        ShaderDefinition(
            id="dev_base_toon",
            game_id="*",
            display_name="Dev Base Toon",
            builtin=False,
            user_selectable=False,
        ),
        extension_id="dev_ext",
    )
    selectable_after = list_games_with_selectable_extension_shaders(hub=hub)
    nte_after = dict((g.id, shds) for g, shds in selectable_after)["NEVERNESS_TO_EVERNESS"]
    assert "dev_base_toon" not in [s.id for s in nte_after]

    # 2. Setting default shader persists in UserConfigStore and resolves when override is DEFAULT
    store = UserConfigStore(config_dir=tmp_path)
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "DEFAULT", store=store, hub=hub
    ) is None

    # Explicit override works even without Global Settings default
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "nte_mmd_v1", store=store, hub=hub
    ) == "nte_mmd_v1"

    # Saving default via Global Settings helper makes DEFAULT resolve to nte_mmd_v1
    set_game_default_shader_preference("NEVERNESS_TO_EVERNESS", "nte_mmd_v1", store=store)
    assert store.get_preferred_shader("NEVERNESS_TO_EVERNESS", include_universal=False) == "nte_mmd_v1"
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "DEFAULT", store=store, hub=hub
    ) == "nte_mmd_v1"

    # BUILTIN override forces built-in shader for a single run
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "BUILTIN", store=store, hub=hub
    ) is None

    # Universal multishader takes precedence over per-game default
    store.set_universal_shader_override("universal_toon")
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "DEFAULT", store=store, hub=hub
    ) == "universal_toon"
    assert store.get_preferred_shader("NEVERNESS_TO_EVERNESS", include_universal=False) == "nte_mmd_v1"

    # Clearing per-game default reverts cleanly
    store.set_universal_shader_override("")
    set_game_default_shader_preference("NEVERNESS_TO_EVERNESS", "", store=store)
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "NEVERNESS_TO_EVERNESS", "DEFAULT", store=store, hub=hub
    ) is None


@pytest.mark.unit
def test_shader_definition_skip_pipeline_steps():
    from setup_wizard import api as sw_api

    # Extension shader with portable skip aliases
    mmd = sw_api.ShaderDefinition(
        id="nte_mmd_v1",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="NTE MMD Shader",
        skip_pipeline_steps=("builtin_materials", "outlines", "head_driver", "lighting_panel", "compositor"),
    )
    assert mmd.skips_compositor is True
    assert mmd.skips_lighting_panel is True
    assert mmd.skips_face_rig is False
    assert mmd.should_skip_step("import_materials") is True
    assert mmd.should_skip_step("replace_default_materials") is True
    assert mmd.should_skip_step("nte_setup_outlines") is True
    assert mmd.should_skip_step("setup_head_driver") is True
    assert mmd.should_skip_step("nte_setup_compositor_nodes") is True
    assert mmd.should_skip_step("move_lighting_panel_to_char_collection") is True
    # Model import, textures, and rigging are never skipped
    assert mmd.should_skip_step("import_character_model") is False
    assert mmd.should_skip_step("import_character_textures") is False
    assert mmd.should_skip_step("rig_character") is False

    # Opt-in face_rig skip
    no_face = sw_api.ShaderDefinition(
        id="no_face_shader",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="No Face",
        skip_pipeline_steps=("face_rig",),
    )
    assert no_face.skips_face_rig is True
    assert no_face.skips_lighting_panel is False

    # Non-builtin extension shader skips game compositor by default unless opted in
    ext_default = sw_api.ShaderDefinition(
        id="ext_default",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="Ext Default",
    )
    assert ext_default.skips_compositor is True
    assert ext_default.should_skip_step("nte_setup_compositor_nodes") is True
    assert ext_default.should_skip_step("nte_setup_outlines") is False

    # Explicit opt-in via metadata={"use_game_compositor": True} keeps game compositor
    ext_with_comp = sw_api.ShaderDefinition(
        id="ext_comp",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="Ext With Comp",
        metadata={"use_game_compositor": True},
    )
    assert ext_with_comp.skips_compositor is False
    assert ext_with_comp.should_skip_step("nte_setup_compositor_nodes") is False

    # Built-in shaders do NOT skip compositor by default
    builtin_sh = sw_api.ShaderDefinition(
        id="nte_yh_shader",
        game_id="NEVERNESS_TO_EVERNESS",
        display_name="YH Shader",
        builtin=True,
    )
    assert builtin_sh.skips_compositor is False
    assert builtin_sh.should_skip_step("nte_setup_compositor_nodes") is False

    # Exact config_ui.json step name works directly too
    exact = sw_api.ShaderDefinition(
        id="ext_exact",
        game_id="GENSHIN_IMPACT",
        display_name="Ext Exact",
        skip_pipeline_steps=("vertex_paint_face_see_through_effect",),
    )
    assert exact.should_skip_step("vertex_paint_face_see_through_effect") is True
    assert exact.should_skip_step("import_outlines") is False


@pytest.mark.unit
def test_prefer_as_default_last_wins_replaces_builtin_and_placement(tmp_path):
    from setup_wizard import api as sw_api
    from setup_wizard.api.helpers import MaterialsAPI
    from setup_wizard.api.registries import RegistryHub
    from setup_wizard.api.validation import validate_extension
    from setup_wizard.core.user_store import UserConfigStore
    from setup_wizard.ui.settings_engine.bindings import has_visible_extension_sections

    hub = RegistryHub()
    hub.games.register(
        "SILVER_PALACE",
        sw_api.GameDefinition(
            id="SILVER_PALACE",
            display_name="Silver Palace",
            short_name="SP",
            default_shader_id="sp_quality",
            builtin=True,
        ),
        builtin=True,
    )

    # 1. replaces_builtin_shader=True automatically skips built-in material, texture, and outline steps
    sh_a = sw_api.ShaderDefinition(
        id="sp_ext_a",
        game_id="SILVER_PALACE",
        display_name="SP Ext A",
        prefer_as_default=True,
        replaces_builtin_shader=True,
        min_blender_version=(4, 1, 0),
    )
    assert sh_a.should_skip_step("import_materials") is True
    assert sh_a.should_skip_step("replace_default_materials") is True
    assert sh_a.should_skip_step("import_character_textures") is True
    assert sh_a.should_skip_step("sp_setup_outlines") is True
    assert sh_a.should_skip_step("import_character_model") is False
    assert sh_a.should_skip_step("rig_character") is False

    # 2. prefer_as_default: last-registered compatible shader wins
    hub.shaders.register(sh_a.id, sh_a, extension_id="ext_a")
    assert MaterialsAPI.get_preferred_extension_default_shader("SILVER_PALACE", hub=hub, blender_version=(5, 2, 0)).id == "sp_ext_a"

    sh_b = sw_api.ShaderDefinition(
        id="sp_ext_b",
        game_id="SILVER_PALACE",
        display_name="SP Ext B",
        prefer_as_default=True,
        min_blender_version=(4, 1, 0),
    )
    hub.shaders.register(sh_b.id, sh_b, extension_id="ext_b")
    assert MaterialsAPI.get_preferred_extension_default_shader("SILVER_PALACE", hub=hub, blender_version=(5, 2, 0)).id == "sp_ext_b"

    # Version-gated shader (5.3+) only wins on 5.3+
    sh_c = sw_api.ShaderDefinition(
        id="sp_ext_c_53",
        game_id="SILVER_PALACE",
        display_name="SP V18 (5.3 Native)",
        prefer_as_default=True,
        replaces_builtin_shader=True,
        min_blender_version=(5, 3, 0),
    )
    hub.shaders.register(sh_c.id, sh_c, extension_id="ext_c")
    assert MaterialsAPI.get_preferred_extension_default_shader("SILVER_PALACE", hub=hub, blender_version=(5, 2, 0)).id == "sp_ext_b"
    assert MaterialsAPI.get_preferred_extension_default_shader("SILVER_PALACE", hub=hub, blender_version=(5, 3, 1)).id == "sp_ext_c_53"

    store = UserConfigStore(config_dir=tmp_path)
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "SILVER_PALACE", "DEFAULT", store=store, hub=hub, blender_version=(5, 3, 1)
    ) == "sp_ext_c_53"
    assert MaterialsAPI.resolve_effective_extension_shader_id(
        "SILVER_PALACE", "BUILTIN", store=store, hub=hub, blender_version=(5, 3, 1)
    ) is None

    # 3. SettingsSectionSpec placement ("TOP" vs "BOTTOM") + shader_ids filtering
    sec_top = sw_api.SettingsSectionSpec(
        id="sp_v18_top",
        game_id="SILVER_PALACE",
        title="Silver Palace V18",
        shader_ids=("sp_ext_c_53",),
        placement="TOP",
        draw_callback=lambda box, ctx, arm: None,
    )
    hub.settings_sections.register(sec_top.id, sec_top, extension_id="ext_c")
    arm_v18 = {"gacha_active_shader_id": "sp_ext_c_53"}
    arm_other = {"gacha_active_shader_id": "sp_quality"}
    assert has_visible_extension_sections(None, arm_v18, "SILVER_PALACE", hub=hub, placement="TOP") is True
    assert has_visible_extension_sections(None, arm_v18, "SILVER_PALACE", hub=hub, placement="BOTTOM") is False
    assert has_visible_extension_sections(None, arm_other, "SILVER_PALACE", hub=hub, placement="TOP") is False

    # 4. UtilityActionSpec validation no longer crashes on util.operator_id
    util = sw_api.UtilityActionSpec(
        id="sp_import_weapon_util",
        display_name="Import SP Weapon",
        operator="sp53.import_weapon",
    )
    hub.utilities.register(util.id, util, extension_id="ext_c")
    report = validate_extension("ext_c", hub=hub, check_blender_ops=False)
    assert report["ok"] is True, report["errors"]

    # 5. safe_ueformat_import() works as a context manager
    with MaterialsAPI.safe_ueformat_import():
        pass





