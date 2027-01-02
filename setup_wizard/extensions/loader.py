"""Discovery, error-isolated loading, and atomic unloading of local extension packs."""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from setup_wizard import api as sw_api
from setup_wizard.api.registries import RegistryHub, get_registry_hub
from setup_wizard.extensions.schemas import (
    parse_character_profiles_json,
    parse_games_json,
    parse_material_rules_json,
    parse_shader_defaults_json,
    parse_shaders_json,
    parse_texture_rules_json,
    parse_utilities_json,
    parse_widget_packs_json,
    validate_manifest,
)


@dataclass
class ExtensionLoadStatus:
    extension_id: str
    name: str
    version: str
    path: str
    loaded: bool
    error: str = ""
    registered_counts: Dict[str, int] = field(default_factory=dict)


def get_default_extensions_dir() -> Path:
    """Resolve ``<blender_user_config>/setup_wizard/extensions`` with pure-Python fallback."""
    try:
        import bpy  # local import so module remains pure-Python outside Blender

        cfg = bpy.utils.user_resource("CONFIG")
        if cfg:
            return Path(cfg) / "setup_wizard" / "extensions"
    except Exception:
        pass
    return Path.home() / ".setup_wizard" / "extensions"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class ExtensionLoader:
    """Loads declarative JSON + optional Python extension packs with error isolation."""

    def __init__(
        self,
        hub: Optional[RegistryHub] = None,
        search_dirs: Optional[Sequence[Path]] = None,
    ) -> None:
        self.hub = hub or get_registry_hub()
        self.search_dirs: List[Path] = (
            [Path(d) for d in search_dirs] if search_dirs is not None else [get_default_extensions_dir()]
        )
        self._statuses: Dict[str, ExtensionLoadStatus] = {}
        self._loaded_modules: Dict[str, object] = {}

    def discover_packs(self) -> List[Path]:
        packs: List[Path] = []
        for root in self.search_dirs:
            if not root.is_dir():
                continue
            for child in sorted(root.iterdir()):
                if child.is_dir() and (child / "manifest.json").is_file():
                    packs.append(child)
        return packs

    def _bump(self, counts: Dict[str, int], key: str, amount: int = 1) -> None:
        if amount:
            counts[key] = counts.get(key, 0) + amount

    def _module_name_for(self, extension_id: str) -> str:
        safe = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in extension_id)
        return f"_sw_ext_{safe}"

    def _cleanup_sys_modules(self, mod_name: str) -> None:
        prefix = f"{mod_name}."
        for key in [k for k in list(sys.modules.keys()) if k == mod_name or k.startswith(prefix)]:
            sys.modules.pop(key, None)

    def load_pack(self, pack_dir: Path) -> ExtensionLoadStatus:
        pack_dir = Path(pack_dir)
        manifest_path = pack_dir / "manifest.json"
        ext_id = pack_dir.name
        name = ext_id
        version = "0.0.0"
        counts: Dict[str, int] = {}
        mod_name = ""

        try:
            manifest = validate_manifest(_read_json(manifest_path))
            ext_id = manifest["id"]
            name = manifest["name"]
            version = manifest["version"]

            # Clean any prior registration for this pack before re-loading
            self.unload_pack(ext_id)

            games_file = pack_dir / "games.json"
            if games_file.is_file():
                for g in parse_games_json(_read_json(games_file), pack_dir):
                    sw_api.register_game(g, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "games")

            shaders_file = pack_dir / "shaders.json"
            if shaders_file.is_file():
                for s in parse_shaders_json(_read_json(shaders_file), pack_dir):
                    sw_api.register_shader(s, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "shaders")

            mat_rules_file = pack_dir / "material_rules.json"
            if mat_rules_file.is_file():
                for r in parse_material_rules_json(_read_json(mat_rules_file)):
                    sw_api.register_material_rule(r, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "material_rules")

            tex_rules_file = pack_dir / "texture_rules.json"
            if tex_rules_file.is_file():
                for t in parse_texture_rules_json(_read_json(tex_rules_file)):
                    sw_api.register_texture_resolver(t, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "texture_resolvers")

            defaults_file = pack_dir / "shader_defaults.json"
            if defaults_file.is_file():
                for ov in parse_shader_defaults_json(_read_json(defaults_file)):
                    sw_api.register_shader_default_override(ov, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "shader_defaults")

            widgets_file = pack_dir / "widget_packs.json"
            if widgets_file.is_file():
                for wp in parse_widget_packs_json(_read_json(widgets_file), pack_dir):
                    sw_api.register_widget_pack(wp, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "widget_packs")

            utilities_file = pack_dir / "utilities.json"
            if utilities_file.is_file():
                for util_spec in parse_utilities_json(_read_json(utilities_file)):
                    sw_api.register_utility(util_spec, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "utilities")

            profiles_file = pack_dir / "character_profiles.json"
            if profiles_file.is_file():
                for profile in parse_character_profiles_json(_read_json(profiles_file)):
                    sw_api.register_character_profile(profile, extension_id=ext_id, hub=self.hub)
                    self._bump(counts, "character_profiles")

            update_url = manifest.get("update_url", "")
            if update_url:
                sw_api.register_extension_updater(
                    sw_api.ExtensionUpdateSource(
                        extension_id=ext_id,
                        name=name,
                        current_version=version,
                        update_url=update_url,
                        update_channel=manifest.get("update_channel", "auto"),
                        homepage_url=manifest.get("homepage_url", ""),
                        pack_dir=str(pack_dir),
                        is_local_pack=True,
                    ),
                    extension_id=ext_id,
                    hub=self.hub,
                )
                self._bump(counts, "updaters")

            entry_rel = manifest.get("entrypoint", "extension.py")
            entry_path = (pack_dir / entry_rel) if entry_rel else None
            if entry_path and entry_path.is_file():
                mod_name = self._module_name_for(ext_id)
                self._cleanup_sys_modules(mod_name)
                spec = importlib.util.spec_from_file_location(
                    mod_name,
                    str(entry_path),
                    submodule_search_locations=[str(pack_dir)],
                )
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    module.__pack_dir__ = pack_dir  # type: ignore[attr-defined]
                    sys.modules[mod_name] = module
                    spec.loader.exec_module(module)
                    reg_fn = getattr(module, "register", None)
                    if callable(reg_fn):
                        reg_fn(sw_api)
                    self._loaded_modules[ext_id] = module

            status = ExtensionLoadStatus(
                extension_id=ext_id,
                name=name,
                version=version,
                path=str(pack_dir),
                loaded=True,
                registered_counts=counts,
            )
        except Exception as exc:
            # Roll back anything partially registered by this failing pack
            self.hub.unregister_extension(ext_id)
            self._loaded_modules.pop(ext_id, None)
            if mod_name:
                self._cleanup_sys_modules(mod_name)
            status = ExtensionLoadStatus(
                extension_id=ext_id,
                name=name,
                version=version,
                path=str(pack_dir),
                loaded=False,
                error=str(exc),
                registered_counts={},
            )

        self._statuses[ext_id] = status
        return status

    def load_all(self) -> List[ExtensionLoadStatus]:
        return [self.load_pack(pack_dir) for pack_dir in self.discover_packs()]

    def unload_pack(self, extension_id: str) -> Dict[str, int]:
        module = self._loaded_modules.pop(extension_id, None)
        if module is not None:
            unreg_fn = getattr(module, "unregister", None)
            if callable(unreg_fn):
                try:
                    unreg_fn(sw_api)
                except Exception as exc:
                    print(f"[EXTENSIONS] Error unregistering '{extension_id}': {exc}")
        self._cleanup_sys_modules(self._module_name_for(extension_id))
        self._statuses.pop(extension_id, None)
        return self.hub.unregister_extension(extension_id)

    def unload_all(self) -> None:
        for ext_id in list(set(self._statuses.keys()) | set(self._loaded_modules.keys())):
            self.unload_pack(ext_id)

    def reload_all(self) -> List[ExtensionLoadStatus]:
        self.unload_all()
        return self.load_all()

    def get_statuses(self) -> List[ExtensionLoadStatus]:
        return list(self._statuses.values())
