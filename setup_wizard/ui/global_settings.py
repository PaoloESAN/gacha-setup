"""Global Settings dialog (accessible directly beneath the addon logo) and helper operators.

Organized into 4 tabs:
- General: Default game on startup, Game Selector visibility toggles, and Utilities order/visibility.
- Shaders: Default shader selection for Genshin Impact & Zenless Zone Zero (plus any other game
  with alternative shaders registered by extensions), and locked user overrides summary.
- Rig: Unified bone shapes (WidgetPack), rig behavior defaults, physics, and default visible bone
  collections rendered with the exact RigLayers paired ``toggle=True`` layout.
- Extensions: Active external/local extensions, open folder, reload packs, and extension points.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from setup_wizard.api.registries import get_registry_hub
from setup_wizard.api.types import GeneralPreferences, RigConfig, ShaderDefaultOverride
from setup_wizard.core.user_store import UserConfigStore
from setup_wizard.extensions.loader import ExtensionLoader, get_default_extensions_dir


def _format_authors(raw: Any) -> str:
    """Normalize single or comma-separated authors (str or list) cleanly."""
    if not raw:
        return ""
    if isinstance(raw, (list, tuple)):
        parts = [str(x).strip() for x in raw if str(x).strip()]
    else:
        parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    return ", ".join(parts)


def _resolve_extension_display_meta(eid: str) -> Dict[str, str]:
    """Resolve friendly display name, version, and author(s) for an extension ID."""
    import json
    import sys
    from pathlib import Path

    name = ""
    version = ""
    authors = ""

    # 1. Check loaded Python addon / Blender 4.2+ extension module (sys.modules)
    mod = sys.modules.get(eid)
    if mod is None:
        suffix = f".{eid}"
        for mod_name, candidate in list(sys.modules.items()):
            if candidate is not None and (mod_name == eid or mod_name.endswith(suffix)):
                if getattr(candidate, "bl_info", None) or getattr(candidate, "__file__", None):
                    mod = candidate
                    break

    if mod is not None:
        bl_info = getattr(mod, "bl_info", None) or {}
        if isinstance(bl_info, dict):
            name = str(bl_info.get("name") or "").strip()
            authors = _format_authors(bl_info.get("author") or bl_info.get("authors"))
            raw_ver = bl_info.get("version")
            if isinstance(raw_ver, (list, tuple)) and raw_ver:
                version = ".".join(str(x) for x in raw_ver)
            elif raw_ver:
                version = str(raw_ver).strip()

        # Prefer / supplement with blender_manifest.toml if present in the module folder
        mod_file = getattr(mod, "__file__", None)
        if mod_file:
            manifest_toml = Path(mod_file).resolve().parent / "blender_manifest.toml"
            if manifest_toml.is_file():
                try:
                    import tomllib
                    data = tomllib.loads(manifest_toml.read_text(encoding="utf-8"))
                    if not name:
                        name = str(data.get("name") or "").strip()
                    if not authors:
                        authors = _format_authors(data.get("maintainer") or data.get("authors"))
                    if not version:
                        version = str(data.get("version") or "").strip()
                except Exception:
                    pass

    # 2. Fallback: local extension pack manifest.json under extensions dir
    if not name or not authors:
        try:
            ext_dir = get_default_extensions_dir()
            for candidate_dir in (ext_dir / eid,):
                mjson = candidate_dir / "manifest.json"
                if mjson.is_file():
                    data = json.loads(mjson.read_text(encoding="utf-8"))
                    if not name:
                        name = str(data.get("name") or "").strip()
                    if not authors:
                        authors = _format_authors(
                            data.get("authors") or data.get("author") or data.get("maintainer")
                        )
                    if not version:
                        version = str(data.get("version") or "").strip()
        except Exception:
            pass

    return {
        "name": name or eid,
        "version": version,
        "authors": authors,
    }


def _shader_is_compatible(shader_def: Any, blender_ver: Optional[Tuple[int, ...]] = None) -> bool:
    """Return True if ``shader_def`` is compatible with the current (or given) Blender version."""
    ver: Optional[Tuple[int, ...]] = None
    if blender_ver is not None:
        ver = tuple(blender_ver)
    else:
        try:
            import bpy
            ver = tuple(bpy.app.version)
        except Exception:
            ver = None
    if ver is None:
        return True
    min_v = getattr(shader_def, "min_blender_version", None)
    max_v = getattr(shader_def, "max_blender_version", None)
    if min_v and ver < tuple(min_v):
        return False
    if max_v and ver > tuple(max_v):
        return False
    return True


def list_games_with_selectable_extension_shaders(
    *,
    hub: Any = None,
    exclude_games: Tuple[str, ...] = ("GENSHIN_IMPACT", "ZENLESS_ZONE_ZERO", "SILVER_PALACE"),
) -> List[Tuple[Any, List[Any]]]:
    """Return ``(GameDefinition, [compatible_ext_shaders])`` for games that have selectable extension/multishader options.

    Any game (built-in or extension) with at least one compatible, user-selectable non-builtin shader
    (including universal ``game_id="*"`` multishaders) is included so users can configure each game
    independently inside ``Global Settings -> Shaders -> Default Shaders``.
    """
    target_hub = hub or get_registry_hub()
    excluded = {str(g).strip().upper() for g in exclude_games}
    results: List[Tuple[Any, List[Any]]] = []
    for g in target_hub.games.values():
        if str(g.id).strip().upper() in excluded:
            continue
        ext_shaders = [
            s for s in target_hub.shaders_for_game(g.id)
            if not s.builtin and getattr(s, "user_selectable", True) and _shader_is_compatible(s)
        ]
        if ext_shaders:
            results.append((g, ext_shaders))
    return results


def set_game_default_shader_preference(
    game_id: str,
    shader_id: str,
    *,
    store: Optional[UserConfigStore] = None,
    context: Any = None,
) -> str:
    """Persist the default shader preference for ``game_id`` (empty string = built-in default)."""
    target_store = store or UserConfigStore()
    gid = str(game_id or "").strip().upper()
    sid = str(shader_id or "").strip()
    target_store.set_preferred_shader(gid, sid)
    scene = getattr(context, "scene", None) if context is not None else None
    if scene is not None and hasattr(scene, "gacha_ext_shader_override"):
        cur_game = str(getattr(scene, "game_type_dropdown", "") or "").strip().upper()
        if cur_game == gid:
            try:
                scene.gacha_ext_shader_override = sid if sid else "BUILTIN"
            except Exception:
                try:
                    scene.gacha_ext_shader_override = "BUILTIN"
                except Exception:
                    pass
    return sid


_PROTECTED_EXTENSION_IDS = frozenset({"", "builtin", "setup_wizard", "gacha_setup"})


def remove_extension_by_id(
    eid: str,
    *,
    context: Any = None,
    extensions_dir: Any = None,
    hub: Any = None,
) -> Tuple[bool, str]:
    """Unregister and remove a local extension pack or uninstall a Blender extension/add-on.

    Returns ``(ok, message)``.
    """
    import re
    import shutil
    import sys
    from pathlib import Path

    clean_id = (eid or "").strip()
    if clean_id.lower() in _PROTECTED_EXTENSION_IDS:
        return False, f"Cannot remove protected extension '{eid}'."

    target_hub = hub or get_registry_hub()

    # 1. Local extension pack under <blender_user_config>/setup_wizard/extensions/<eid>
    ext_root = Path(extensions_dir) if extensions_dir is not None else get_default_extensions_dir()
    candidate_dir = ext_root / clean_id
    try:
        is_safe_child = (
            candidate_dir.exists()
            and candidate_dir.is_dir()
            and candidate_dir.resolve().parent == ext_root.resolve()
        )
    except Exception:
        is_safe_child = False

    if is_safe_child:
        target_hub.unregister_extension(clean_id)
        safe_pkg = "_sw_ext_" + re.sub(r"[^0-9a-zA-Z_]", "_", clean_id)
        for mod_name in [m for m in list(sys.modules) if m == safe_pkg or m.startswith(safe_pkg + ".")]:
            sys.modules.pop(mod_name, None)
        try:
            shutil.rmtree(candidate_dir)
        except Exception as exc:
            return False, f"Unregistered '{clean_id}', but failed to delete folder: {exc}"
        return True, f"Removed local extension pack '{clean_id}'."

    # 2. External Blender 4.2+ Extension or Legacy Add-on
    if bpy is not None and context is not None:
        prefs = getattr(context, "preferences", None)
        addons = getattr(prefs, "addons", None) if prefs is not None else None
        matched_module = None
        if addons is not None:
            suffix = f".{clean_id}"
            for mod_name in list(addons.keys()):
                if mod_name == clean_id or mod_name.endswith(suffix):
                    matched_module = mod_name
                    break

        if matched_module:
            try:
                bpy.ops.preferences.addon_disable(module=matched_module)
            except Exception:
                pass

            uninstalled = False
            if matched_module.startswith("bl_ext."):
                parts = matched_module.split(".", 2)
                if len(parts) == 3:
                    _, repo_mod, pkg_id = parts
                    ext_prefs = getattr(prefs, "extensions", None)
                    repos = getattr(ext_prefs, "repos", ()) if ext_prefs is not None else ()
                    repo_idx = next((i for i, r in enumerate(repos) if getattr(r, "module", "") == repo_mod), -1)
                    if repo_idx >= 0 and hasattr(bpy.ops, "extensions") and hasattr(bpy.ops.extensions, "package_uninstall"):
                        try:
                            res = bpy.ops.extensions.package_uninstall(repo_index=repo_idx, pkg_id=pkg_id)
                            uninstalled = "FINISHED" in res
                        except Exception:
                            uninstalled = False

            if not uninstalled:
                try:
                    res = bpy.ops.preferences.addon_remove(module=matched_module)
                    uninstalled = "FINISHED" in res
                except Exception:
                    uninstalled = False

            target_hub.unregister_extension(clean_id)
            if uninstalled:
                return True, f"Uninstalled extension '{clean_id}'."
            return True, f"Disabled and unloaded extension '{clean_id}'."

    # 3. In-memory only extension (e.g. loaded from script/dev session)
    removed_count = target_hub.unregister_extension(clean_id)
    if removed_count:
        return True, f"Unloaded extension '{clean_id}' from this session."
    return False, f"Extension '{clean_id}' was not found."

STANDARD_COLLECTION_TOGGLES: Tuple[Tuple[str, str], ...] = (
    ("coll_lighting", "Lighting"),
    ("coll_tweaks", "Tweaks"),
    ("coll_pivots_pins", "Pivots & Pins"),
    ("coll_offsets", "Offsets"),
    ("coll_weapon", "Weapon"),
    ("coll_props", "Props"),
    ("coll_face", "Face"),
    ("coll_face_detail", "Face (Detail)"),
    ("coll_torso_ik", "Torso (IK)"),
    ("coll_torso_fk", "Torso (FK)"),
    ("coll_fingers", "Fingers"),
    ("coll_fingers_detail", "Fingers (Detail)"),
    ("coll_arm_l_ik", "Arm.L (IK)"),
    ("coll_arm_r_ik", "Arm.R (IK)"),
    ("coll_arm_l_fk", "Arm.L (FK)"),
    ("coll_arm_r_fk", "Arm.R (FK)"),
    ("coll_leg_l_ik", "Leg.L (IK)"),
    ("coll_leg_r_ik", "Leg.R (IK)"),
    ("coll_leg_l_fk", "Leg.L (FK)"),
    ("coll_leg_r_fk", "Leg.R (FK)"),
    ("coll_root", "Root"),
    ("coll_hair", "Hair"),
    ("coll_clothes", "Clothes"),
    ("coll_cage", "Cage"),
    ("coll_other", "Other"),
)

# Exact paired RigLayers rows for toggle=True pill buttons
RIG_LAYERS_TOGGLE_ROWS: Tuple[Tuple[str, ...], ...] = (
    ("coll_lighting",),
    ("coll_tweaks", "coll_pivots_pins"),
    ("coll_offsets", "coll_weapon", "coll_props"),
    (),  # spacer
    ("coll_face", "coll_face_detail"),
    ("coll_torso_ik", "coll_torso_fk"),
    ("coll_fingers", "coll_fingers_detail"),
    ("coll_arm_l_ik", "coll_arm_r_ik"),
    ("coll_arm_l_fk", "coll_arm_r_fk"),
    ("coll_leg_l_ik", "coll_leg_r_ik"),
    ("coll_leg_l_fk", "coll_leg_r_fk"),
    (),  # spacer
    ("coll_root",),
    ("coll_hair", "coll_clothes", "coll_cage", "coll_other"),
)

_COLL_LABELS: Dict[str, str] = dict(STANDARD_COLLECTION_TOGGLES)
_RIG_LAYER_FIELD_NAMES = frozenset(prop_name for prop_name, _ in STANDARD_COLLECTION_TOGGLES)


def reset_rig_behavior_config(cfg: RigConfig) -> RigConfig:
    """Reset Rig behavior defaults while preserving Rig Layers and widget overrides."""
    return RigConfig(
        default_visible_collections=cfg.default_visible_collections,
        widget_overrides={k: dict(v) for k, v in (cfg.widget_overrides or {}).items()},
    )


def reset_rig_layers_config(cfg: RigConfig) -> RigConfig:
    """Reset default visible bone collections while preserving Rig behavior defaults."""
    data = cfg.to_dict()
    data["default_visible_collections"] = list(RigConfig().default_visible_collections)
    return RigConfig.from_dict(data)


def rig_config_to_dialog_fields(cfg: RigConfig) -> Dict[str, Any]:
    """Convert a ``RigConfig`` into flat dialog field values (pure Python)."""
    visible = set(cfg.default_visible_collections)
    fields: Dict[str, Any] = {
        "widget_pack_id": cfg.widget_pack_id,
        "use_arm_ik_poles": bool(cfg.use_arm_ik_poles),
        "use_leg_ik_poles": bool(cfg.use_leg_ik_poles),
        "arm_ik_fk_default": float(cfg.arm_ik_fk_default),
        "leg_ik_fk_default": float(cfg.leg_ik_fk_default),
        "allow_arm_ik_stretch": bool(cfg.allow_arm_ik_stretch),
        "allow_leg_ik_stretch": bool(cfg.allow_leg_ik_stretch),
        "arm_ik_parent": str(int(cfg.arm_ik_parent)),
        "leg_ik_parent": str(int(cfg.leg_ik_parent)),
        "arm_pole_parent": str(int(cfg.arm_pole_parent)),
        "leg_pole_parent": str(int(cfg.leg_pole_parent)),
        "head_follow_default": float(cfg.head_follow_default),
        "neck_follow_default": float(cfg.neck_follow_default),
        "use_head_tracker": bool(cfg.use_head_tracker),
        "enable_finger_ik": bool(cfg.enable_finger_ik),
        "enable_auto_shoulders": bool(cfg.enable_auto_shoulders),
        "auto_shoulder_strength": float(cfg.auto_shoulder_strength),
        "enable_wrist_twist": bool(cfg.enable_wrist_twist),
        "add_children_of_constraints": bool(cfg.add_children_of_constraints),
        "set_up_lighting_panel": bool(cfg.set_up_lighting_panel),
        "enable_hair_clothes_physics": bool(cfg.enable_hair_clothes_physics),
        "hair_physics_influence": float(cfg.hair_physics_influence),
        "clothes_physics_influence": float(cfg.clothes_physics_influence),
    }
    for prop_name, coll_name in STANDARD_COLLECTION_TOGGLES:
        fields[prop_name] = coll_name in visible
    return fields


def dialog_fields_to_rig_config(
    fields: Mapping[str, Any],
    *,
    existing_widget_overrides: Mapping[str, Dict[str, Any]] | None = None,
) -> RigConfig:
    """Convert flat dialog field values back into a ``RigConfig`` (pure Python)."""
    visible: List[str] = [
        coll_name for prop_name, coll_name in STANDARD_COLLECTION_TOGGLES if bool(fields.get(prop_name, False))
    ]
    return RigConfig(
        widget_pack_id=str(fields.get("widget_pack_id", "default_genshin") or "default_genshin"),
        use_arm_ik_poles=bool(fields.get("use_arm_ik_poles", False)),
        use_leg_ik_poles=bool(fields.get("use_leg_ik_poles", False)),
        arm_ik_fk_default=float(fields.get("arm_ik_fk_default", 0.0)),
        leg_ik_fk_default=float(fields.get("leg_ik_fk_default", 0.0)),
        allow_arm_ik_stretch=bool(fields.get("allow_arm_ik_stretch", False)),
        allow_leg_ik_stretch=bool(fields.get("allow_leg_ik_stretch", False)),
        arm_ik_parent=int(fields.get("arm_ik_parent", 1)),
        leg_ik_parent=int(fields.get("leg_ik_parent", 1)),
        arm_pole_parent=int(fields.get("arm_pole_parent", -1)),
        leg_pole_parent=int(fields.get("leg_pole_parent", -1)),
        head_follow_default=float(fields.get("head_follow_default", 1.0)),
        neck_follow_default=float(fields.get("neck_follow_default", 1.0)),
        use_head_tracker=bool(fields.get("use_head_tracker", False)),
        enable_finger_ik=bool(fields.get("enable_finger_ik", True)),
        enable_auto_shoulders=bool(fields.get("enable_auto_shoulders", True)),
        auto_shoulder_strength=float(fields.get("auto_shoulder_strength", 0.4)),
        enable_wrist_twist=bool(fields.get("enable_wrist_twist", True)),
        add_children_of_constraints=bool(fields.get("add_children_of_constraints", False)),
        set_up_lighting_panel=bool(fields.get("set_up_lighting_panel", True)),
        enable_hair_clothes_physics=bool(fields.get("enable_hair_clothes_physics", False)),
        hair_physics_influence=float(fields.get("hair_physics_influence", 0.7)),
        clothes_physics_influence=float(fields.get("clothes_physics_influence", 0.4)),
        default_visible_collections=tuple(visible),
        widget_overrides={k: dict(v) for k, v in (existing_widget_overrides or {}).items()},
    )


try:
    import bpy
    from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
    from bpy.types import Operator, PropertyGroup
except ImportError:
    bpy = None

if bpy is not None:
    _WIDGET_PACK_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _GAME_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _GI_SHADER_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _ZZZ_SHADER_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _SP_SHADER_ENUM_CACHE: List[Tuple[str, str, str]] = []
    _ACTIVE_GLOBAL_SETTINGS_DIALOG = None

    def _sync_active_dialog_fields(fields: Mapping[str, Any], keys) -> bool:
        """Update properties on the currently open Global Settings dialog and force redraw."""
        global _ACTIVE_GLOBAL_SETTINGS_DIALOG
        dlg = _ACTIVE_GLOBAL_SETTINGS_DIALOG
        if dlg is None:
            return False
        updated = False
        try:
            for k in keys:
                if k in fields and hasattr(dlg, k):
                    setattr(dlg, k, fields[k])
                    updated = True
        except ReferenceError:
            _ACTIVE_GLOBAL_SETTINGS_DIALOG = None
            return False
        try:
            wm = getattr(bpy.context, "window_manager", None)
            for win in getattr(wm, "windows", ()) or ():
                screen = getattr(win, "screen", None)
                for area in getattr(screen, "areas", ()) or ():
                    area.tag_redraw()
                    for region in getattr(area, "regions", ()) or ():
                        region.tag_redraw()
        except Exception:
            pass
        return updated

    def _widget_pack_items(self, context):
        global _WIDGET_PACK_ENUM_CACHE
        hub = get_registry_hub()
        items = [
            (wp.id, wp.display_name, f"Widget Pack: {wp.id}")
            for wp in hub.widget_packs.values()
        ]
        if not items:
            items = [("default_genshin", "Default (by Llama)", "Default humanoid bone shapes (by Llama)")]
        _WIDGET_PACK_ENUM_CACHE = items
        return _WIDGET_PACK_ENUM_CACHE

    def _all_game_items(self, context):
        global _GAME_ENUM_CACHE
        hub = get_registry_hub()
        items = [
            (g.id, g.display_name, f"Default game: {g.display_name}")
            for g in hub.games.values()
        ]
        if not items:
            items = [("GENSHIN_IMPACT", "Genshin Impact", "Genshin Impact")]
        _GAME_ENUM_CACHE = items
        return _GAME_ENUM_CACHE

    def _gi_shader_items(self, context):
        global _GI_SHADER_ENUM_CACHE
        hub = get_registry_hub()
        items = [
            (s.id, s.display_name, f"Genshin shader: {s.display_name}")
            for s in hub.shaders_for_game("GENSHIN_IMPACT")
            if getattr(s, "user_selectable", True) and _shader_is_compatible(s)
        ]
        if not items:
            items = [("gi_primotoon_v4", "PrimoToon v4.0 (Quality)", "Default GI shader")]
        _GI_SHADER_ENUM_CACHE = items
        return _GI_SHADER_ENUM_CACHE

    def _sp_shader_items(self, context):
        global _SP_SHADER_ENUM_CACHE
        from setup_wizard.utils.sp_shader_selection import new_shader_available
        items = []
        if new_shader_available():
            items.append(("sp_quality", "Quality (ShikiKaizer_)", "ShikiKaizer_'s Silver Palace shader"))
        items.append(("sp_performance", "Performance (Zutomi & Gladius Tyrfing)", "Zutomi and Gladius Tyrfing's Silver Palace shader"))
        hub = get_registry_hub()
        for s in hub.shaders_for_game("SILVER_PALACE"):
            if s.builtin or not getattr(s, "user_selectable", True) or s.id in ("sp_shader", "sp_quality", "sp_performance"):
                continue
            if _shader_is_compatible(s):
                items.append((s.id, s.display_name, f"Silver Palace shader: {s.display_name}"))
        _SP_SHADER_ENUM_CACHE = items
        return _SP_SHADER_ENUM_CACHE

    def _zzz_shader_items(self, context):
        global _ZZZ_SHADER_ENUM_CACHE
        hub = get_registry_hub()
        items = [
            (s.id, s.display_name, f"ZZZ shader: {s.display_name}")
            for s in hub.shaders_for_game("ZENLESS_ZONE_ZERO")
            if getattr(s, "user_selectable", True) and _shader_is_compatible(s)
        ]
        if not items:
            items = [("zzz_legacy_v7", "Legacy v7 (Default)", "Default ZZZ shader")]
        _ZZZ_SHADER_ENUM_CACHE = items
        return _ZZZ_SHADER_ENUM_CACHE

    _EXTRA_SHADER_ENUM_CACHE: Dict[str, List[Tuple[str, str, str]]] = {}

    def _extra_game_shader_items(self, context):
        gid = str(getattr(self, "game_id", "") or "").strip().upper()
        hub = get_registry_hub()
        gdef = hub.games.get(gid)
        default_label = "Built-in (Default)"
        if gdef is not None and gdef.default_shader_id:
            def_s = hub.shaders.get(gdef.default_shader_id)
            if def_s is not None and def_s.display_name:
                default_label = f"{def_s.display_name} (Default)"
        items: List[Tuple[str, str, str]] = [
            ("BUILTIN", default_label, f"Use {gdef.display_name if gdef else gid}'s built-in default shader"),
        ]
        if gid:
            for s in hub.shaders_for_game(gid):
                if s.builtin or not getattr(s, "user_selectable", True):
                    continue
                if _shader_is_compatible(s):
                    items.append((s.id, s.display_name or s.id, f"{s.display_name or s.id}"))
        _EXTRA_SHADER_ENUM_CACHE[gid] = items
        return _EXTRA_SHADER_ENUM_CACHE[gid]

    class GACHA_PG_GameShaderChoice(PropertyGroup):
        game_id: StringProperty(default="")
        game_name: StringProperty(default="")
        shader_id: EnumProperty(
            name="Shader",
            description="Default shader used when setting up characters for this game",
            items=_extra_game_shader_items,
        )

    class GACHA_OT_OpenGlobalSettings(Operator):
        """Configure General UI, default shaders, unified rig options, and extensions"""

        bl_idname = "gacha.open_global_settings"
        bl_label = "Gacha Setup Settings"
        bl_options = {"REGISTER"}

        active_tab: EnumProperty(
            name="Section",
            items=[
                ("GENERAL", "General", "Default game, visible games, and visible utilities"),
                ("SHADERS", "Shaders", "Default shader selection for Genshin Impact & ZZZ"),
                ("CHARACTER_SETTINGS", "Char Settings", "Show or hide Character Settings categories"),
                ("RIG", "Rig", "Bone shapes, IK/FK, pole vectors, limb parents, and physics"),
                ("RIG_LAYERS", "Rig Layers", "Default visible bone collections when rigging a character"),
                ("EXTENSIONS", "Extensions", "Manage external addons and local extension packs"),
            ],
            default="GENERAL",
            options={"SKIP_SAVE"},
        )

        # General tab
        default_game_id: EnumProperty(
            name="Default Game",
            description="Game selected automatically when opening Blender",
            items=_all_game_items,
        )
        setup_start_directory: StringProperty(
            name="Open Folder",
            description="Default folder opened when starting Setup Character (uses <short_name>/ subfolder if present)",
            subtype="DIR_PATH",
            default="",
        )
        saved_blends_directory: StringProperty(
            name="Saved .blend Folder",
            description="Parent folder where finished setup .blend files are saved into <short_name>/<Character>.blend and added to Select Character",
            subtype="DIR_PATH",
            default="",
        )

        # Shaders tab
        gi_default_shader: EnumProperty(
            name="Genshin Impact",
            description="Default shader used when setting up Genshin Impact characters",
            items=_gi_shader_items,
        )
        zzz_default_shader: EnumProperty(
            name="Zenless Zone Zero",
            description="Default shader used when setting up Zenless Zone Zero characters",
            items=_zzz_shader_items,
        )
        sp_default_shader: EnumProperty(
            name="Silver Palace",
            description="Default shader used when setting up Silver Palace characters",
            items=_sp_shader_items,
        )
        extra_game_shaders: CollectionProperty(type=GACHA_PG_GameShaderChoice)

        # Rig tab
        widget_pack_id: EnumProperty(
            name="Bone Shapes",
            description="Unified bone-shape WidgetPack applied to all humanoid rigs",
            items=_widget_pack_items,
        )
        use_arm_ik_poles: BoolProperty(name="Arm Pole Vectors", default=False)
        use_leg_ik_poles: BoolProperty(name="Leg Pole Vectors", default=False)
        arm_ik_fk_default: FloatProperty(name="Arm IK/FK (0=IK, 1=FK)", min=0.0, max=1.0, default=0.0, subtype="FACTOR")
        leg_ik_fk_default: FloatProperty(name="Leg IK/FK (0=IK, 1=FK)", min=0.0, max=1.0, default=0.0, subtype="FACTOR")
        allow_arm_ik_stretch: BoolProperty(name="Arm IK Stretch", default=False)
        allow_leg_ik_stretch: BoolProperty(name="Leg IK Stretch", default=False)
        arm_ik_parent: EnumProperty(
            name="Hand IK Parent",
            description="Default parent space for Hand IK controls",
            items=[
                ("0", "None", "No parent"),
                ("1", "Root", "Follow Root"),
                ("2", "Torso", "Follow Torso"),
                ("3", "Hips", "Follow Hips"),
                ("4", "Chest", "Follow Chest"),
                ("5", "Head", "Follow Head"),
                ("6", "Shoulder", "Follow Shoulder"),
            ],
            default="1",
        )
        leg_ik_parent: EnumProperty(
            name="Foot IK Parent",
            description="Default parent space for Foot IK controls",
            items=[
                ("0", "None", "No parent"),
                ("1", "Root", "Follow Root"),
                ("2", "Torso", "Follow Torso"),
                ("3", "Hips", "Follow Hips"),
                ("4", "Chest", "Follow Chest"),
                ("5", "Head", "Follow Head"),
            ],
            default="1",
        )
        arm_pole_parent: EnumProperty(
            name="Arm Pole Parent",
            description="Default parent space for Arm IK Pole Vectors",
            items=[
                ("-1", "Rig Default", "Keep each game's default Arm Pole Parent"),
                ("0", "None", "No parent"),
                ("1", "Root", "Follow Root"),
                ("2", "Torso", "Follow Torso"),
                ("3", "Hips", "Follow Hips"),
                ("4", "Chest", "Follow Chest"),
                ("5", "Head", "Follow Head"),
                ("6", "Shoulder", "Follow Shoulder"),
                ("7", "Hand IK", "Follow Hand IK"),
            ],
            default="-1",
        )
        leg_pole_parent: EnumProperty(
            name="Leg Pole Parent",
            description="Default parent space for Leg IK Pole Vectors",
            items=[
                ("-1", "Rig Default", "Keep each game's default Leg Pole Parent"),
                ("0", "None", "No parent"),
                ("1", "Root", "Follow Root"),
                ("2", "Torso", "Follow Torso"),
                ("3", "Hips", "Follow Hips"),
                ("4", "Chest", "Follow Chest"),
                ("5", "Head", "Follow Head"),
                ("6", "Foot IK", "Follow Foot IK"),
            ],
            default="-1",
        )
        head_follow_default: FloatProperty(name="Head Follow", min=0.0, max=1.0, default=1.0, subtype="FACTOR")
        neck_follow_default: FloatProperty(name="Neck Follow", min=0.0, max=1.0, default=1.0, subtype="FACTOR")
        use_head_tracker: BoolProperty(name="Use Head Tracker", default=False)
        enable_finger_ik: BoolProperty(name="Enable Finger IK", default=True)
        enable_auto_shoulders: BoolProperty(name="Auto Shoulders", default=True)
        auto_shoulder_strength: FloatProperty(name="Shoulder Strength", min=0.0, max=1.0, default=0.4, subtype="FACTOR")
        enable_wrist_twist: BoolProperty(name="Wrist Twist", default=True)
        add_children_of_constraints: BoolProperty(name="Child Of Constraints", default=False)
        set_up_lighting_panel: BoolProperty(name="Set Up Lighting Panel", default=True)
        enable_hair_clothes_physics: BoolProperty(name="Hair & Clothes Physics", default=False)
        hair_physics_influence: FloatProperty(name="Hair Influence", min=0.0, max=1.0, default=0.7, subtype="FACTOR")
        clothes_physics_influence: FloatProperty(name="Clothes Influence", min=0.0, max=1.0, default=0.4, subtype="FACTOR")

        # Default visible bone collection toggles (matching RigLayers)
        coll_lighting: BoolProperty(name="Lighting", default=True)
        coll_tweaks: BoolProperty(name="Tweaks", default=False)
        coll_pivots_pins: BoolProperty(name="Pivots & Pins", default=False)
        coll_offsets: BoolProperty(name="Offsets", default=False)
        coll_weapon: BoolProperty(name="Weapon", default=False)
        coll_props: BoolProperty(name="Props", default=False)
        coll_face: BoolProperty(name="Face", default=True)
        coll_face_detail: BoolProperty(name="Face (Detail)", default=True)
        coll_torso_ik: BoolProperty(name="Torso (IK)", default=True)
        coll_torso_fk: BoolProperty(name="Torso (FK)", default=False)
        coll_fingers: BoolProperty(name="Fingers", default=True)
        coll_fingers_detail: BoolProperty(name="Fingers (Detail)", default=False)
        coll_arm_l_ik: BoolProperty(name="Arm.L (IK)", default=True)
        coll_arm_r_ik: BoolProperty(name="Arm.R (IK)", default=True)
        coll_arm_l_fk: BoolProperty(name="Arm.L (FK)", default=False)
        coll_arm_r_fk: BoolProperty(name="Arm.R (FK)", default=False)
        coll_leg_l_ik: BoolProperty(name="Leg.L (IK)", default=True)
        coll_leg_r_ik: BoolProperty(name="Leg.R (IK)", default=True)
        coll_leg_l_fk: BoolProperty(name="Leg.L (FK)", default=False)
        coll_leg_r_fk: BoolProperty(name="Leg.R (FK)", default=False)
        coll_root: BoolProperty(name="Root", default=True)
        coll_hair: BoolProperty(name="Hair", default=False)
        coll_clothes: BoolProperty(name="Clothes", default=False)
        coll_cage: BoolProperty(name="Cage", default=False)
        coll_other: BoolProperty(name="Other", default=False)

        def invoke(self, context, event):
            self.active_tab = "GENERAL"
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            try:
                self.default_game_id = prefs.default_game_id
            except Exception:
                pass
            try:
                self.setup_start_directory = prefs.setup_start_directory or ""
                self.saved_blends_directory = prefs.saved_blends_directory or ""
            except Exception:
                pass

            cfg = store.load_rig_config()
            for key, val in rig_config_to_dialog_fields(cfg).items():
                if hasattr(self, key):
                    try:
                        setattr(self, key, val)
                    except Exception:
                        pass

            gi_pref = store.get_preferred_shader("GENSHIN_IMPACT", include_universal=False)
            if gi_pref:
                try:
                    self.gi_default_shader = gi_pref
                except Exception:
                    pass
            zzz_pref = store.get_preferred_shader("ZENLESS_ZONE_ZERO")
            if zzz_pref:
                try:
                    self.zzz_default_shader = zzz_pref
                except Exception:
                    pass
            sp_pref = store.get_preferred_shader("SILVER_PALACE")
            if sp_pref:
                if sp_pref == "NEW":
                    sp_pref = "sp_quality"
                elif sp_pref == "OLD":
                    sp_pref = "sp_performance"
                try:
                    self.sp_default_shader = sp_pref
                except Exception:
                    pass

            # Populate dropdown rows for all other games that have selectable extension / multishader options
            self.extra_game_shaders.clear()
            hub = get_registry_hub()
            for g, ext_shaders in list_games_with_selectable_extension_shaders(hub=hub):
                item = self.extra_game_shaders.add()
                item.game_id = g.id
                item.game_name = g.display_name
                cur = store.get_preferred_shader(g.id, include_universal=False) or ""
                valid_ids = {s.id for s in ext_shaders}
                try:
                    item.shader_id = cur if cur in valid_ids else "BUILTIN"
                except Exception:
                    item.shader_id = "BUILTIN"

            global _ACTIVE_GLOBAL_SETTINGS_DIALOG
            _ACTIVE_GLOBAL_SETTINGS_DIALOG = self
            return context.window_manager.invoke_props_dialog(self, width=540)

        def cancel(self, context):
            global _ACTIVE_GLOBAL_SETTINGS_DIALOG
            if _ACTIVE_GLOBAL_SETTINGS_DIALOG is self:
                _ACTIVE_GLOBAL_SETTINGS_DIALOG = None

        def execute(self, context):
            global _ACTIVE_GLOBAL_SETTINGS_DIALOG
            if _ACTIVE_GLOBAL_SETTINGS_DIALOG is self:
                _ACTIVE_GLOBAL_SETTINGS_DIALOG = None
            store = UserConfigStore()

            # 1. Save General preferences (default_game_id/hidden updated live by menu & toggle ops)
            cur_prefs = store.load_general_prefs()
            setup_dir = (self.setup_start_directory or "").strip()
            saved_dir = (self.saved_blends_directory or "").strip()
            if setup_dir:
                setup_dir = bpy.path.abspath(setup_dir)
            if saved_dir:
                saved_dir = bpy.path.abspath(saved_dir)
            cur_prefs.setup_start_directory = setup_dir
            cur_prefs.saved_blends_directory = saved_dir
            store.save_general_prefs(cur_prefs)

            # 2. Save RigConfig defaults
            existing = store.load_rig_config()
            fields = {
                key: getattr(self, key)
                for key in rig_config_to_dialog_fields(existing)
                if hasattr(self, key)
            }
            new_cfg = dialog_fields_to_rig_config(fields, existing_widget_overrides=existing.widget_overrides)
            store.save_rig_config(new_cfg)

            # 3. Save GI / ZZZ / SP default shaders (clear legacy universal override so per-game choices rule)
            if store.get_universal_shader_override():
                store.set_universal_shader_override("")

            if self.gi_default_shader:
                store.set_preferred_shader("GENSHIN_IMPACT", self.gi_default_shader)
                if hasattr(context.scene, "gi_shader_type"):
                    try:
                        if self.gi_default_shader == "gi_primotoon_v4":
                            context.scene.gi_shader_type = "NEW"
                        elif self.gi_default_shader == "gi_starriia_v34":
                            context.scene.gi_shader_type = "OLD"
                        else:
                            context.scene.gi_shader_type = self.gi_default_shader
                    except Exception:
                        pass

            if self.zzz_default_shader:
                store.set_preferred_shader("ZENLESS_ZONE_ZERO", self.zzz_default_shader)
                if hasattr(context.scene, "zzz_shader_type"):
                    try:
                        if self.zzz_default_shader.startswith("zzz_kythera"):
                            context.scene.zzz_shader_type = "KYTHERA"
                        elif self.zzz_default_shader.startswith("zzz_legacy"):
                            context.scene.zzz_shader_type = "LEGACY"
                        else:
                            context.scene.zzz_shader_type = self.zzz_default_shader
                    except Exception:
                        pass

            if self.sp_default_shader:
                store.set_preferred_shader("SILVER_PALACE", self.sp_default_shader)
                if hasattr(context.scene, "sp_shader_type"):
                    try:
                        if self.sp_default_shader == "sp_quality":
                            context.scene.sp_shader_type = "NEW"
                        elif self.sp_default_shader == "sp_performance":
                            context.scene.sp_shader_type = "OLD"
                        else:
                            context.scene.sp_shader_type = self.sp_default_shader
                    except Exception:
                        pass

            for item in self.extra_game_shaders:
                chosen = "" if item.shader_id in ("", "BUILTIN") else item.shader_id
                set_game_default_shader_preference(item.game_id, chosen, store=store, context=context)

            self.report({"INFO"}, "Saved Gacha Setup global defaults.")
            return {"FINISHED"}

        def draw(self, context):
            layout = self.layout
            layout.row(align=True).prop(self, "active_tab", expand=True)
            layout.separator(factor=0.5)

            if self.active_tab == "GENERAL":
                self._draw_general_tab()
            elif self.active_tab == "SHADERS":
                self._draw_shaders_tab()
            elif self.active_tab == "CHARACTER_SETTINGS":
                self._draw_character_settings_tab()
            elif self.active_tab == "RIG":
                self._draw_rig_tab()
            elif self.active_tab == "RIG_LAYERS":
                self._draw_rig_layers_tab()
            else:
                self._draw_extensions_tab()

        def _draw_character_settings_tab(self):
            from setup_wizard.ui.settings_engine.bindings import list_all_settings_categories

            layout = self.layout
            prefs = UserConfigStore().load_general_prefs()
            hidden_cats = {str(c).strip().lower() for c in (prefs.hidden_settings_categories or ())}

            box_cats = layout.box()
            header = box_cats.row(align=True)
            header.label(text="Char Settings Category", icon="PREFERENCES")
            op_all = header.operator("gacha.set_all_settings_categories_visibility", text="Show All")
            op_all.hidden = False
            op_none = header.operator("gacha.set_all_settings_categories_visibility", text="Hide All")
            op_none.hidden = True

            grid = box_cats.grid_flow(columns=2, align=True)
            for cat_id, cat_label, cat_icon in list_all_settings_categories():
                is_visible = cat_id not in hidden_cats
                op = grid.operator(
                    "gacha.toggle_settings_category",
                    text=cat_label,
                    icon="HIDE_OFF" if is_visible else "HIDE_ON",
                    depress=is_visible,
                )
                op.category_id = cat_id

            box_cats.label(text="Applies immediately to all Character Settings panels.", icon="INFO")

        def _draw_general_tab(self):
            layout = self.layout
            hub = get_registry_hub()
            prefs = UserConfigStore().load_general_prefs()

            box_def = layout.box()
            box_def.label(text="Startup Game", icon="HOME")
            gdef_def = hub.games.get(prefs.default_game_id)
            cur_def_label = gdef_def.display_name if gdef_def else prefs.default_game_id
            from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs

            def_row = box_def.row(align=True)
            def_row.label(text="Default Game:")
            icon_kw = resolve_game_icon_kwargs(gdef_def, default_icon="NONE")
            def_row.menu("CSW_MT_default_game_selector_menu", text=f"Game:  {cur_def_label}", **icon_kw)

            box_dirs = layout.box()
            box_dirs.label(text="Directories", icon="FILE_FOLDER")
            col_dirs = box_dirs.column(align=True)
            col_dirs.use_property_split = True
            col_dirs.use_property_decorate = False
            col_dirs.prop(self, "setup_start_directory", text="Open Folder")
            col_dirs.prop(self, "saved_blends_directory", text="Saved .blend Folder")

            box_games = layout.box()
            games_header = box_games.row(align=True)
            games_header.label(text="Visible Games in Selector", icon="CHECKBOX_HLT")
            g_all = games_header.operator("gacha.set_all_games_visibility", text="Show All")
            g_all.hidden = False
            g_none = games_header.operator("gacha.set_all_games_visibility", text="Hide All")
            g_none.hidden = True
            hidden_games = set(prefs.hidden_games or ())
            grid = box_games.grid_flow(columns=2, align=True)
            for g in hub.games.values():
                is_visible = g.id not in hidden_games
                op = grid.operator(
                    "gacha.toggle_hidden_game",
                    text=g.display_name,
                    icon="HIDE_OFF" if is_visible else "HIDE_ON",
                    depress=is_visible,
                )
                op.game_id = g.id

            box_utils = layout.box()
            header = box_utils.row(align=True)
            header.label(text="Visible Utilities", icon="TOOL_SETTINGS")
            op_all = header.operator("gacha.set_all_utilities_visibility", text="Show All")
            op_all.hidden = False
            op_none = header.operator("gacha.set_all_utilities_visibility", text="Hide All")
            op_none.hidden = True

            hidden_utils = set(prefs.hidden_utilities or ())
            utils_grid = box_utils.grid_flow(columns=2, align=True)
            for u in hub.ordered_utilities():
                is_visible = u.id not in hidden_utils
                vis = utils_grid.operator(
                    "gacha.toggle_hidden_utility",
                    text=u.display_name,
                    icon="HIDE_OFF" if is_visible else "HIDE_ON",
                    depress=is_visible,
                )
                vis.utility_id = u.id

        def _draw_shaders_tab(self):
            layout = self.layout
            hub = get_registry_hub()

            box_shd = layout.box()
            box_shd.label(text="Default Shaders", icon="SHADING_RENDERED")
            col_shd = box_shd.column(align=False)
            col_shd.use_property_split = True
            col_shd.use_property_decorate = False
            col_shd.prop(self, "gi_default_shader", text="Genshin Impact")
            zzz_compat = [
                s for s in hub.shaders_for_game("ZENLESS_ZONE_ZERO")
                if getattr(s, "user_selectable", True) and _shader_is_compatible(s)
            ]
            if len(zzz_compat) > 1:
                col_shd.prop(self, "zzz_default_shader", text="Zenless Zone Zero")
            if len(_sp_shader_items(self, None)) > 1:
                col_shd.prop(self, "sp_default_shader", text="Silver Palace")

            # Identical native dropdown for every other game that has selectable extension/multishader options
            for item in self.extra_game_shaders:
                col_shd.prop(item, "shader_id", text=item.game_name)

            store = UserConfigStore()
            locked = [ov for ov in store.load_shader_defaults() if ov.locked]
            if locked:
                box_locks = layout.box()
                box_locks.label(text=f"Locked User Overrides ({len(locked)})", icon="LOCKED")
                for ov in locked[:8]:
                    box_locks.label(text=f"{ov.game_id} / {ov.target_socket} = {ov.value}")
                box_locks.label(text="Overrides persist outside the addon directory.", icon="INFO")

        def _draw_rig_tab(self):
            layout = self.layout
            box_shapes = layout.box()
            box_shapes.label(text="Bone Shapes & Limb Behavior", icon="BONE_DATA")
            box_shapes.prop(self, "widget_pack_id")

            row_poles = box_shapes.row(align=True)
            row_poles.prop(self, "use_arm_ik_poles")
            row_poles.prop(self, "use_leg_ik_poles")

            row_ikfk = box_shapes.row(align=True)
            row_ikfk.prop(self, "arm_ik_fk_default", slider=True)
            row_ikfk.prop(self, "leg_ik_fk_default", slider=True)

            row_stretch = box_shapes.row(align=True)
            row_stretch.prop(self, "allow_arm_ik_stretch")
            row_stretch.prop(self, "allow_leg_ik_stretch")

            box_parents = layout.box()
            box_parents.label(text="IK & Pole Parents", icon="CON_CHILDOF")
            grid_p = box_parents.split(factor=0.5, align=False)
            col_l = grid_p.column(align=True)
            col_l.use_property_split = True
            col_l.use_property_decorate = False
            col_l.prop(self, "arm_ik_parent", text="Hand IK")
            col_l.separator(factor=0.4)
            col_l.prop(self, "arm_pole_parent", text="Arm Pole")
            col_r = grid_p.column(align=True)
            col_r.use_property_split = True
            col_r.use_property_decorate = False
            col_r.prop(self, "leg_ik_parent", text="Foot IK")
            col_r.separator(factor=0.4)
            col_r.prop(self, "leg_pole_parent", text="Leg Pole")

            box_feat = layout.box()
            box_feat.label(text="Head, Shoulders & Features", icon="MODIFIER")
            row_head = box_feat.row(align=True)
            row_head.prop(self, "head_follow_default", slider=True)
            row_head.prop(self, "neck_follow_default", slider=True)
            box_feat.prop(self, "use_head_tracker")

            row_feat = box_feat.row(align=True)
            row_feat.prop(self, "enable_finger_ik")
            row_feat.prop(self, "enable_auto_shoulders")
            row_feat.prop(self, "enable_wrist_twist")

            box_feat.prop(self, "add_children_of_constraints")

            layout.operator("gacha.reset_rig_defaults", text="Reset Rig Defaults", icon="LOOP_BACK")

        def _draw_rig_layers_tab(self):
            layout = self.layout
            box_colls = layout.box()
            box_colls.label(text="Default Visible Bone Collections (Rig Layers)", icon="OUTLINER_COLLECTION")
            col = box_colls.column(align=True)
            for row_props in RIG_LAYERS_TOGGLE_ROWS:
                if not row_props:
                    col.separator(factor=0.6)
                    continue
                row = col.row(align=True)
                for prop_name in row_props:
                    row.prop(self, prop_name, text=_COLL_LABELS[prop_name], toggle=True)

            layout.operator("gacha.reset_rig_layers_defaults", text="Reset Rig Layers", icon="LOOP_BACK")

        def _draw_extensions_tab(self):
            layout = self.layout
            hub = get_registry_hub()
            box_ext = layout.box()
            box_ext.label(text="Extensions & Local Packs", icon="PLUGIN")
            row_btn = box_ext.row(align=True)
            row_btn.operator("gacha.open_extensions_folder", text="Open Folder", icon="FILE_FOLDER")
            row_btn.operator("gacha.reload_extensions", text="Reload Extensions", icon="FILE_REFRESH")

            from setup_wizard.extensions.updater import get_extension_update_manager

            upd_mgr = get_extension_update_manager()
            upd_results = upd_mgr.get_results()
            available = upd_mgr.get_available_updates()
            if available:
                alert_row = box_ext.row(align=True)
                alert_row.alert = True
                op_all = alert_row.operator(
                    "gacha.update_extensions",
                    text=f"Update Extensions ({len(available)})",
                    icon="IMPORT",
                )
                op_all.extension_id = ""

            exts = hub.list_extensions()
            if exts:
                for eid in exts:
                    meta = _resolve_extension_display_meta(eid)
                    display_name = meta["name"] or eid
                    ver = meta["version"]
                    authors = meta["authors"]
                    util_count = sum(
                        1
                        for uid in hub.utilities.ids()
                        if hub.utilities.get_extension_id(uid) == eid
                    )

                    card = box_ext.box()
                    upd_source = hub.extension_updaters.get(eid)
                    res = upd_results.get(eid)
                    has_update = res is not None and res.update_available

                    row_ext = card.row(align=True)
                    row_ext.label(
                        text=display_name,
                        icon="IMPORT" if has_update else "CHECKMARK",
                    )
                    if has_update:
                        if res.is_local_pack or res.download_url:
                            upd_btn = row_ext.operator("gacha.update_extensions", text="Update", icon="IMPORT")
                            upd_btn.extension_id = eid
                        elif res.homepage_url:
                            link_btn = row_ext.operator("wm.url_open", text="Open", icon="URL")
                            link_btn.url = res.homepage_url
                    if upd_source is not None:
                        chk_btn = row_ext.operator(
                            "gacha.check_extension_update",
                            text="Check for Updates",
                            icon="FILE_REFRESH",
                        )
                        chk_btn.extension_id = eid
                    rem_btn = row_ext.operator("gacha.remove_extension", text="", icon="TRASH")
                    rem_btn.extension_id = eid
                    rem_btn.display_name = display_name

                    ver_parts = []
                    if ver:
                        ver_parts.append(f"v{ver}")
                    if has_update and res.latest_version:
                        ver_parts.append(f"{res.latest_version} available")
                    if util_count:
                        ver_parts.append(f"{util_count} utilities")
                    if ver_parts:
                        sub_ver = card.row()
                        sub_ver.scale_y = 0.8
                        sub_ver.label(text=f"    {'  •  '.join(ver_parts)}")

                    if authors:
                        sub = card.row()
                        sub.scale_y = 0.8
                        sub.label(text=f"    by {authors}")
            else:
                box_ext.label(text="No external extensions loaded.")

            doc_op = layout.operator("wm.url_open", text="Developer Documentation", icon="URL")
            doc_op.url = "https://gacha-setup.pages.dev/developers/"

    class GACHA_OT_SelectDefaultGame(Operator):
        """Select the startup default game for Gacha Setup"""

        bl_idname = "gacha.select_default_game"
        bl_label = "Select Default Game"
        bl_options = {"INTERNAL"}

        game_id: StringProperty()

        def execute(self, context):
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            prefs.default_game_id = self.game_id
            store.save_general_prefs(prefs)
            if not bpy.data.filepath and not context.scene.get("_gacha_user_selected_game"):
                try:
                    context.scene.game_type_dropdown = self.game_id
                except Exception:
                    pass
            return {"FINISHED"}

    class CSW_MT_DefaultGameSelectorMenu(bpy.types.Menu):
        bl_label = "Select Default Game"
        bl_idname = "CSW_MT_default_game_selector_menu"

        def draw(self, context):
            layout = self.layout
            prefs = UserConfigStore().load_general_prefs()
            current_default = prefs.default_game_id
            hub = get_registry_hub()
            from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs

            grouped: Dict[str, List[Tuple[str, str, Any]]] = {}
            for gdef in hub.games.values():
                grouped.setdefault((gdef.category or "").strip() or "Others", []).append((gdef.id, gdef.display_name, gdef))

            row = layout.row()
            ordered_cats = [c for c in ("Hoyoverse", "Others") if c in grouped] + sorted(
                c for c in grouped if c not in ("Hoyoverse", "Others")
            )
            for cat in ordered_cats:
                col = row.column()
                col.label(text=cat)
                col.separator()
                for g_id, g_label, gdef_item in grouped[cat]:
                    default_icon = "CHECKMARK" if current_default == g_id else "BLANK1"
                    icon_kw = resolve_game_icon_kwargs(gdef_item, default_icon=default_icon)
                    op = col.operator("gacha.select_default_game", text=g_label, **icon_kw)
                    op.game_id = g_id

    class GACHA_OT_SetAllGamesVisibility(Operator):
        """Show or hide all games in the Game Selector menu"""

        bl_idname = "gacha.set_all_games_visibility"
        bl_label = "Set All Games Visibility"
        bl_options = {"INTERNAL"}

        hidden: BoolProperty(default=False)

        def execute(self, context):
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            if self.hidden:
                prefs.hidden_games = tuple(sorted(g.id for g in get_registry_hub().games.values()))
            else:
                prefs.hidden_games = ()
            store.save_general_prefs(prefs)
            return {"FINISHED"}

    class GACHA_OT_ToggleHiddenGame(Operator):
        """Show or hide a game from the Game Selector menu"""

        bl_idname = "gacha.toggle_hidden_game"
        bl_label = "Toggle Game Visibility"
        bl_options = {"INTERNAL"}

        game_id: StringProperty()

        def execute(self, context):
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            hidden = set(prefs.hidden_games or ())
            if self.game_id in hidden:
                hidden.remove(self.game_id)
            else:
                hidden.add(self.game_id)
            prefs.hidden_games = tuple(sorted(hidden))
            store.save_general_prefs(prefs)
            return {"FINISHED"}

    class GACHA_OT_ToggleHiddenUtility(Operator):
        """Show or hide a button in the Utilities panel"""

        bl_idname = "gacha.toggle_hidden_utility"
        bl_label = "Toggle Utility Visibility"
        bl_options = {"INTERNAL"}

        utility_id: StringProperty()

        def execute(self, context):
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            hidden = set(prefs.hidden_utilities or ())
            if self.utility_id in hidden:
                hidden.remove(self.utility_id)
            else:
                hidden.add(self.utility_id)
            prefs.hidden_utilities = tuple(sorted(hidden))
            store.save_general_prefs(prefs)
            return {"FINISHED"}

    class GACHA_OT_SetAllUtilitiesVisibility(Operator):
        """Show or hide all buttons in the Utilities panel"""

        bl_idname = "gacha.set_all_utilities_visibility"
        bl_label = "Set All Utilities Visibility"
        bl_options = {"INTERNAL"}

        hidden: BoolProperty(default=False)

        def execute(self, context):
            store = UserConfigStore()
            prefs = store.load_general_prefs()
            if self.hidden:
                prefs.hidden_utilities = tuple(sorted(u.id for u in get_registry_hub().utilities.values()))
            else:
                prefs.hidden_utilities = ()
            store.save_general_prefs(prefs)
            return {"FINISHED"}

    class GACHA_OT_ResetRigDefaults(Operator):
        """Reset saved Rig behavior defaults back to built-in defaults (preserving Rig Layers)"""

        bl_idname = "gacha.reset_rig_defaults"
        bl_label = "Reset Rig Defaults"

        def execute(self, context):
            store = UserConfigStore()
            updated = reset_rig_behavior_config(store.load_rig_config())
            store.save_rig_config(updated)
            fields = rig_config_to_dialog_fields(updated)
            rig_only_keys = [k for k in fields.keys() if k not in _RIG_LAYER_FIELD_NAMES]
            _sync_active_dialog_fields(fields, rig_only_keys)
            self.report({"INFO"}, "Rig defaults reset to built-in defaults.")
            return {"FINISHED"}

    class GACHA_OT_ResetRigLayersDefaults(Operator):
        """Reset default visible bone collections (Rig Layers) back to built-in defaults"""

        bl_idname = "gacha.reset_rig_layers_defaults"
        bl_label = "Reset Rig Layers"

        def execute(self, context):
            store = UserConfigStore()
            updated = reset_rig_layers_config(store.load_rig_config())
            store.save_rig_config(updated)
            fields = rig_config_to_dialog_fields(updated)
            _sync_active_dialog_fields(fields, _RIG_LAYER_FIELD_NAMES)
            self.report({"INFO"}, "Rig Layers reset to built-in defaults.")
            return {"FINISHED"}

    class GACHA_OT_OpenExtensionsFolder(Operator):
        """Create (if needed) and open the local extensions folder"""

        bl_idname = "gacha.open_extensions_folder"
        bl_label = "Open Extensions Folder"

        def execute(self, context):
            ext_dir = get_default_extensions_dir()
            ext_dir.mkdir(parents=True, exist_ok=True)
            bpy.ops.wm.path_open(filepath=str(ext_dir))
            return {"FINISHED"}

    class GACHA_OT_ReloadExtensions(Operator):
        """Reload all local extension packs from the user extensions directory"""

        bl_idname = "gacha.reload_extensions"
        bl_label = "Reload Extensions"

        def execute(self, context):
            loader = ExtensionLoader()
            statuses = loader.reload_all()
            ok = sum(1 for s in statuses if s.loaded)
            failed = len(statuses) - ok
            self.report({"INFO"}, f"Reloaded extensions: {ok} loaded, {failed} failed.")
            return {"FINISHED"}

    class GACHA_OT_RemoveExtension(Operator):
        """Uninstall or delete an extension or local extension pack"""

        bl_idname = "gacha.remove_extension"
        bl_label = "Remove Extension"

        extension_id: StringProperty(name="Extension ID", default="")
        display_name: StringProperty(name="Display Name", default="")

        def invoke(self, context, event):
            label = self.display_name or self.extension_id
            try:
                return context.window_manager.invoke_confirm(
                    self,
                    event,
                    title="Remove Extension",
                    message=f"Remove '{label}'? This will uninstall or delete its files.",
                    confirm_text="Remove",
                    icon="WARNING",
                )
            except TypeError:
                return context.window_manager.invoke_confirm(self, event)

        def execute(self, context):
            ok, msg = remove_extension_by_id(self.extension_id, context=context)
            if not ok:
                self.report({"ERROR"}, msg)
                return {"CANCELLED"}
            try:
                for win in context.window_manager.windows:
                    for area in win.screen.areas:
                        area.tag_redraw()
            except Exception:
                pass
            self.report({"INFO"}, msg)
            return {"FINISHED"}

    class GACHA_OT_SaveShaderDefaultLock(Operator):
        """Save a protected (locked=True) shader default override to user_config/shader_defaults.json"""

        bl_idname = "gacha.save_shader_default_lock"
        bl_label = "Lock Shader Default"

        game_id: StringProperty(name="Game ID", default="GENSHIN_IMPACT")
        shader_id: StringProperty(name="Shader ID", default="")
        target_socket: StringProperty(name="Target Socket", default="")
        value_json: StringProperty(name="Value (JSON)", default="0.0")
        locked: BoolProperty(name="Locked", default=True)

        def execute(self, context):
            import json

            if not self.target_socket:
                self.report({"ERROR"}, "target_socket is required.")
                return {"CANCELLED"}
            try:
                val = json.loads(self.value_json)
            except Exception:
                val = self.value_json

            store = UserConfigStore()
            ov_id = f"user_{self.game_id}_{self.shader_id}_{self.target_socket}".lower().replace(" ", "_")
            existing = [ov for ov in store.load_shader_defaults() if ov.id != ov_id]
            existing.append(
                ShaderDefaultOverride(
                    id=ov_id,
                    game_id=self.game_id.upper(),
                    shader_id=self.shader_id,
                    target_socket=self.target_socket,
                    value=val,
                    locked=bool(self.locked),
                    priority=100,
                    source="user",
                )
            )
            store.save_shader_defaults(existing)
            self.report({"INFO"}, f"Saved locked default for '{self.target_socket}'.")
            return {"FINISHED"}

    class GACHA_OT_ToggleSettingsCategory(Operator):
        """Show or hide a category in Character Settings"""

        bl_idname = "gacha.toggle_settings_category"
        bl_label = "Toggle Character Settings Category"
        bl_options = {"INTERNAL"}

        category_id: StringProperty()

        def execute(self, context):
            from setup_wizard.ui.settings_engine.bindings import refresh_settings_categories_cache

            store = UserConfigStore()
            prefs = store.load_general_prefs()
            hidden = {str(c).strip().lower() for c in (prefs.hidden_settings_categories or ())}
            cid = str(self.category_id or "").strip().lower()
            if cid in hidden:
                hidden.remove(cid)
            elif cid:
                hidden.add(cid)
            prefs.hidden_settings_categories = tuple(sorted(hidden))
            store.save_general_prefs(prefs)
            refresh_settings_categories_cache(prefs.hidden_settings_categories)
            return {"FINISHED"}

    class GACHA_OT_SetAllSettingsCategoriesVisibility(Operator):
        """Show or hide all categories in Character Settings"""

        bl_idname = "gacha.set_all_settings_categories_visibility"
        bl_label = "Set All Settings Categories Visibility"
        bl_options = {"INTERNAL"}

        hidden: BoolProperty(default=False)

        def execute(self, context):
            from setup_wizard.ui.settings_engine.bindings import (
                list_all_settings_categories,
                refresh_settings_categories_cache,
            )

            store = UserConfigStore()
            prefs = store.load_general_prefs()
            if self.hidden:
                prefs.hidden_settings_categories = tuple(
                    sorted(cid for cid, _label, _icon in list_all_settings_categories())
                )
            else:
                prefs.hidden_settings_categories = ()
            store.save_general_prefs(prefs)
            refresh_settings_categories_cache(prefs.hidden_settings_categories)
            return {"FINISHED"}

    class GACHA_OT_CheckExtensionUpdate(Operator):
        """Check for updates for a single extension that has a registered update source"""

        bl_idname = "gacha.check_extension_update"
        bl_label = "Check Extension for Updates"

        extension_id: StringProperty(default="")

        def execute(self, context):
            from setup_wizard.extensions.updater import get_extension_update_manager

            eid = (self.extension_id or "").strip()
            if not eid:
                self.report({"WARNING"}, "No extension specified.")
                return {"CANCELLED"}
            mgr = get_extension_update_manager()
            res = mgr.check_one(eid)
            if res is None:
                self.report({"WARNING"}, f"No update source registered for '{eid}'.")
                return {"CANCELLED"}
            if res.error:
                self.report({"WARNING"}, f"{res.name}: update check failed ({res.error})")
            elif res.update_available:
                self.report({"INFO"}, f"{res.name}: {res.latest_version} available (current: {res.current_version})")
            else:
                self.report({"INFO"}, f"{res.name} is up to date ({res.current_version}).")
            return {"FINISHED"}

    class GACHA_OT_UpdateExtensions(Operator):
        """Update local extension packs with available updates (or open external addon links)"""

        bl_idname = "gacha.update_extensions"
        bl_label = "Update Extensions"

        extension_id: StringProperty(default="")

        def execute(self, context):
            from setup_wizard.extensions.updater import get_extension_update_manager

            mgr = get_extension_update_manager()
            loader = ExtensionLoader()
            if self.extension_id:
                targets = [r for r in mgr.get_available_updates() if r.extension_id == self.extension_id]
            else:
                targets = mgr.get_available_updates()
            if not targets:
                self.report({"INFO"}, "No extension updates available.")
                return {"FINISHED"}

            updated = 0
            external = 0
            errors = []
            for res in targets:
                if res.is_local_pack:
                    ok, msg = mgr.update_local_pack(res.extension_id, loader)
                    if ok:
                        updated += 1
                    else:
                        errors.append(msg)
                elif res.download_url:
                    ok, msg = mgr.update_external_addon(res.extension_id)
                    if ok:
                        updated += 1
                    else:
                        errors.append(msg)
                else:
                    external += 1
                    url = res.homepage_url
                    if url:
                        try:
                            bpy.ops.wm.url_open(url=url)
                        except Exception:
                            pass

            summary = f"Extensions: {updated} updated"
            if external:
                summary += f", {external} external link(s) opened"
            if errors:
                self.report({"WARNING"}, f"{summary}, {len(errors)} failed: {errors[0]}")
            else:
                self.report({"INFO"}, summary)
            return {"FINISHED"}

    class GACHA_OT_SetGameDefaultShader(Operator):
        """Set the default shader for a game with extension-registered shaders"""

        bl_idname = "gacha.set_game_default_shader"
        bl_label = "Set Game Default Shader"
        bl_options = {"INTERNAL"}

        game_id: StringProperty(default="")
        shader_id: StringProperty(default="")

        def execute(self, context):
            gid = str(self.game_id or "").strip().upper()
            sid = str(self.shader_id or "").strip()
            if not gid:
                return {"CANCELLED"}
            set_game_default_shader_preference(gid, sid, context=context)
            hub = get_registry_hub()
            gdef = hub.games.get(gid)
            gname = gdef.display_name if gdef else gid
            sdef = hub.shaders.get(sid) if sid else None
            sname = (sdef.display_name if sdef else sid) if sid else "Built-in"
            self.report({"INFO"}, f"{gname} default shader: {sname}")
            return {"FINISHED"}

    CLASSES = (
        GACHA_PG_GameShaderChoice,
        GACHA_OT_OpenGlobalSettings,
        GACHA_OT_SelectDefaultGame,
        CSW_MT_DefaultGameSelectorMenu,
        GACHA_OT_SetGameDefaultShader,
        GACHA_OT_SetAllGamesVisibility,
        GACHA_OT_ToggleHiddenGame,
        GACHA_OT_ToggleHiddenUtility,
        GACHA_OT_SetAllUtilitiesVisibility,
        GACHA_OT_ToggleSettingsCategory,
        GACHA_OT_SetAllSettingsCategoriesVisibility,
        GACHA_OT_CheckExtensionUpdate,
        GACHA_OT_UpdateExtensions,
        GACHA_OT_ResetRigDefaults,
        GACHA_OT_ResetRigLayersDefaults,
        GACHA_OT_OpenExtensionsFolder,
        GACHA_OT_ReloadExtensions,
        GACHA_OT_RemoveExtension,
        GACHA_OT_SaveShaderDefaultLock,
    )

    def register():
        for cls in CLASSES:
            bpy.utils.register_class(cls)
        from setup_wizard.ui.settings_engine.bindings import refresh_settings_categories_cache
        refresh_settings_categories_cache()

    def unregister():
        for cls in reversed(CLASSES):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
