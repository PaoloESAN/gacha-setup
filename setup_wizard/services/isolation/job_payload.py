"""Pure-Python helpers for building and resolving isolated worker job payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.api.types import RigConfig
from setup_wizard.core.user_store import UserConfigStore

LEGACY_GAME_TO_WIZARD: Dict[str, str] = {
    "GENSHIN_IMPACT": "genshin.setup_wizard_ui",
    "HONKAI_STAR_RAIL": "honkai_star_rail.setup_wizard_ui",
    "ZENLESS_ZONE_ZERO": "zenless_zone_zero.setup_wizard_ui",
    "NEVERNESS_TO_EVERNESS": "neverness_to_everness.setup_wizard_ui",
    "WUTHERING_WAVES": "wuthering_waves.setup_wizard_ui",
    "ARKNIGHTS_ENDFIELD": "arknights_endfield.setup_wizard_ui",
    "PUNISHING_GRAY_RAVEN": "punishing_gray_raven.setup_wizard_ui",
    "HONKAI_IMPACT_3RD": "honkai_impact_3rd.setup_wizard_ui",
    "HONKAI_NEXUS_ANIMA": "honkai_nexus_anima.setup_wizard_ui",
    "MILASTRA_WONDERLAND": "milastra_wonderland.setup_wizard_ui",
    "SILVER_PALACE": "silver_palace.setup_wizard_ui",
}

_RESERVED_EXTENSION_IDS = frozenset({"builtin", "external", "setup_wizard"})

_RIGGER_PROP_TO_RIG_CONFIG = {
    "use_arm_ik_poles": ("use_arm_ik_poles", bool),
    "use_leg_ik_poles": ("use_leg_ik_poles", bool),
    "allow_arm_ik_stretch": ("allow_arm_ik_stretch", bool),
    "allow_leg_ik_stretch": ("allow_leg_ik_stretch", bool),
    "add_children_of_constraints": ("add_children_of_constraints", bool),
    "use_head_tracker": ("use_head_tracker", bool),
    "set_up_lighting_panel": ("set_up_lighting_panel", bool),
    "enable_hair_clothes_physics": ("enable_hair_clothes_physics", bool),
    "hair_physics_influence": ("hair_physics_influence", float),
    "clothes_physics_influence": ("clothes_physics_influence", float),
}


def resolve_wizard_operator(game_id: str, hub: Optional[RegistryHub] = None) -> str:
    """Resolve the wizard operator bl_idname from GameRegistry, falling back to built-in map."""
    norm = str(game_id or "").strip().upper()
    target = hub or get_registry_hub()
    game_def = target.games.get(norm)
    if game_def is not None and game_def.wizard_operator:
        return game_def.wizard_operator
    if norm in LEGACY_GAME_TO_WIZARD:
        return LEGACY_GAME_TO_WIZARD[norm]
    raise KeyError(f"Unknown game_id '{game_id}' — no wizard operator registered.")


def merge_scene_rigger_props_into_rig_config(
    base_cfg: RigConfig,
    rigger_settings: Optional[Mapping[str, Any]],
) -> RigConfig:
    """Return a copy of ``base_cfg`` overlaid with per-scene rigger property values."""
    data = base_cfg.to_dict()
    if rigger_settings:
        for src_key, (dst_key, caster) in _RIGGER_PROP_TO_RIG_CONFIG.items():
            if src_key in rigger_settings and rigger_settings[src_key] is not None:
                try:
                    data[dst_key] = caster(rigger_settings[src_key])
                except Exception:
                    pass
    return RigConfig.from_dict(data)


def collect_extension_context(
    *,
    hub: Optional[RegistryHub] = None,
    extension_dirs: Optional[Iterable[str]] = None,
    enabled_addon_modules: Iterable[str] = (),
    user_store: Optional[UserConfigStore] = None,
    rigger_settings: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Snapshot extension modules, local pack dirs, user config dir, and active RigConfig."""
    target_hub = hub or get_registry_hub()
    store = user_store or UserConfigStore()

    enabled_set = {str(m) for m in enabled_addon_modules if m}
    ext_ids = {
        eid for eid in target_hub.list_extensions()
        if eid not in _RESERVED_EXTENSION_IDS
    }

    addon_modules_set = set()
    if enabled_set:
        for mod_name in enabled_set:
            if mod_name in ext_ids:
                addon_modules_set.add(mod_name)
                continue
            for eid in ext_ids:
                if mod_name.endswith(f".{eid}"):
                    addon_modules_set.add(mod_name)
                    break
    addon_modules = sorted(addon_modules_set)

    # Also capture filesystem parent paths for loaded extension modules so
    # --factory-startup isolated workers can import & register Blender 4.2+
    # extensions (bl_ext.<repo>.<id>) even when user repos aren't initialized.
    import sys as _sys
    ext_module_paths: Dict[str, str] = {}
    for mod_name in addon_modules:
        mod = _sys.modules.get(mod_name)
        if mod is None:
            leaf = mod_name.rsplit(".", 1)[-1]
            mod = _sys.modules.get(leaf)
        mod_file = getattr(mod, "__file__", None) if mod is not None else None
        if mod_file:
            p = Path(mod_file).resolve()
            pkg_parent = str(p.parent.parent if p.name == "__init__.py" else p.parent)
            ext_module_paths[mod_name] = pkg_parent

    local_dirs: List[str] = []
    seen_dirs = set()
    for raw_dir in extension_dirs or ():
        if not raw_dir:
            continue
        p = str(Path(raw_dir))
        if p not in seen_dirs and Path(p).is_dir():
            seen_dirs.add(p)
            local_dirs.append(p)

    base_rig_cfg = store.load_rig_config()
    effective_rig_cfg = merge_scene_rigger_props_into_rig_config(base_rig_cfg, rigger_settings)

    return {
        "extension_addon_modules": addon_modules,
        "extension_module_paths": ext_module_paths,
        "local_extension_dirs": local_dirs,
        "user_config_dir": str(store.config_dir),
        "rig_config": effective_rig_cfg.to_dict(),
    }
