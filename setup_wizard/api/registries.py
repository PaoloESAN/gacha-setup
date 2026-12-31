"""Thread-safe registries with immutable built-in ID enforcement and atomic extension cleanup."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Dict, Generic, List, Optional, Sequence, Set, TypeVar

from setup_wizard.api.types import (
    ExtensionUpdateSource,
    GameDefinition,
    GameSettingsSchema,
    MaterialRule,
    RigProfileSpec,
    SettingsSectionSpec,
    ShaderDefaultOverride,
    ShaderDefinition,
    TextureResolverSpec,
    UISlotSpec,
    UtilityActionSpec,
    WidgetPackSpec,
)

T = TypeVar("T")


class BuiltInOverwriteError(ValueError):
    """Raised when an extension attempts to overwrite a protected built-in ID."""


@dataclass
class _RegistryEntry(Generic[T]):
    item: T
    extension_id: str
    builtin: bool


class ExtensionRegistry(Generic[T]):
    """Generic named registry that tracks ownership and protects built-in entries."""

    def __init__(self, name: str, *, protect_builtin: bool = True) -> None:
        self.name = name
        self.protect_builtin = protect_builtin
        self._lock = threading.RLock()
        self._entries: Dict[str, _RegistryEntry[T]] = {}

    def register(
        self,
        item_id: str,
        item: T,
        *,
        extension_id: str = "builtin",
        builtin: bool = False,
    ) -> T:
        if not item_id or not isinstance(item_id, str):
            raise ValueError(f"{self.name}: item_id must be a non-empty string")
        with self._lock:
            existing = self._entries.get(item_id)
            if existing is not None and existing.builtin and self.protect_builtin:
                if not (builtin and extension_id == existing.extension_id):
                    raise BuiltInOverwriteError(
                        f"Cannot overwrite built-in {self.name} entry '{item_id}' "
                        f"(attempted by extension '{extension_id}')."
                    )
            self._entries[item_id] = _RegistryEntry(
                item=item,
                extension_id=extension_id,
                builtin=bool(builtin),
            )
            return item

    def unregister(self, item_id: str, *, force: bool = False) -> bool:
        with self._lock:
            existing = self._entries.get(item_id)
            if existing is None:
                return False
            if existing.builtin and self.protect_builtin and not force:
                raise BuiltInOverwriteError(
                    f"Cannot unregister built-in {self.name} entry '{item_id}'."
                )
            del self._entries[item_id]
            return True

    def unregister_by_extension(self, extension_id: str) -> int:
        removed = 0
        with self._lock:
            to_delete = [
                key
                for key, entry in self._entries.items()
                if entry.extension_id == extension_id and not (entry.builtin and self.protect_builtin)
            ]
            for key in to_delete:
                del self._entries[key]
                removed += 1
        return removed

    def get(self, item_id: str) -> Optional[T]:
        with self._lock:
            entry = self._entries.get(item_id)
            return entry.item if entry is not None else None

    def values(self) -> List[T]:
        with self._lock:
            return [entry.item for entry in self._entries.values()]

    def list_all(self) -> List[T]:
        return self.values()

    def ids(self) -> List[str]:
        with self._lock:
            return list(self._entries.keys())

    def is_builtin(self, item_id: str) -> bool:
        with self._lock:
            entry = self._entries.get(item_id)
            return bool(entry.builtin) if entry is not None else False

    def get_extension_id(self, item_id: str) -> Optional[str]:
        with self._lock:
            entry = self._entries.get(item_id)
            return entry.extension_id if entry is not None else None

    def extension_ids(self) -> Set[str]:
        with self._lock:
            return {entry.extension_id for entry in self._entries.values() if not entry.builtin}

    def __contains__(self, item_id: object) -> bool:
        with self._lock:
            return item_id in self._entries

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


class RegistryHub:
    """Central container for all extensible addon registries."""

    def __init__(self) -> None:
        self.games: ExtensionRegistry[GameDefinition] = ExtensionRegistry("games", protect_builtin=True)
        self.shaders: ExtensionRegistry[ShaderDefinition] = ExtensionRegistry("shaders", protect_builtin=True)
        self.material_rules: ExtensionRegistry[MaterialRule] = ExtensionRegistry("material_rules", protect_builtin=True)
        self.texture_resolvers: ExtensionRegistry[TextureResolverSpec] = ExtensionRegistry("texture_resolvers", protect_builtin=True)
        self.rig_profiles: ExtensionRegistry[RigProfileSpec] = ExtensionRegistry("rig_profiles", protect_builtin=True)
        self.rig_modifiers: ExtensionRegistry[object] = ExtensionRegistry("rig_modifiers", protect_builtin=True)
        self.widget_packs: ExtensionRegistry[WidgetPackSpec] = ExtensionRegistry("widget_packs", protect_builtin=True)
        self.character_profiles: ExtensionRegistry[object] = ExtensionRegistry("character_profiles", protect_builtin=True)
        self.settings_schemas: ExtensionRegistry[GameSettingsSchema] = ExtensionRegistry("settings_schemas", protect_builtin=True)
        self.settings_sections: ExtensionRegistry[SettingsSectionSpec] = ExtensionRegistry("settings_sections", protect_builtin=True)
        self.utilities: ExtensionRegistry[UtilityActionSpec] = ExtensionRegistry("utilities", protect_builtin=True)
        self.ui_slots: ExtensionRegistry[UISlotSpec] = ExtensionRegistry("ui_slots", protect_builtin=True)
        self.face_rig_engines: ExtensionRegistry[object] = ExtensionRegistry("face_rig_engines", protect_builtin=True)
        self.lights_plus: ExtensionRegistry[object] = ExtensionRegistry("lights_plus", protect_builtin=True)
        self.extension_updaters: ExtensionRegistry[ExtensionUpdateSource] = ExtensionRegistry(
            "extension_updaters", protect_builtin=False
        )
        self.shader_default_overrides: ExtensionRegistry[ShaderDefaultOverride] = ExtensionRegistry(
            "shader_default_overrides", protect_builtin=False
        )

    def _all_registries(self) -> Dict[str, ExtensionRegistry]:
        return {
            "games": self.games,
            "shaders": self.shaders,
            "material_rules": self.material_rules,
            "texture_resolvers": self.texture_resolvers,
            "rig_profiles": self.rig_profiles,
            "rig_modifiers": self.rig_modifiers,
            "widget_packs": self.widget_packs,
            "character_profiles": self.character_profiles,
            "settings_schemas": self.settings_schemas,
            "settings_sections": self.settings_sections,
            "utilities": self.utilities,
            "ui_slots": self.ui_slots,
            "face_rig_engines": self.face_rig_engines,
            "lights_plus": self.lights_plus,
            "extension_updaters": self.extension_updaters,
            "shader_default_overrides": self.shader_default_overrides,
        }

    def unregister_extension(self, extension_id: str) -> Dict[str, int]:
        """Atomically remove all non-builtin entries owned by ``extension_id``."""
        counts: Dict[str, int] = {}
        for name, reg in self._all_registries().items():
            removed = reg.unregister_by_extension(extension_id)
            if removed:
                counts[name] = removed
        return counts

    def list_extensions(self) -> List[str]:
        found: Set[str] = set()
        for reg in self._all_registries().values():
            found.update(reg.extension_ids())
        return sorted(found)

    def shaders_for_game(self, game_id: str) -> List[ShaderDefinition]:
        return [s for s in self.shaders.values() if s.applies_to_game(game_id)]

    def universal_shaders(self) -> List[ShaderDefinition]:
        return [s for s in self.shaders.values() if s.is_universal]

    def material_rules_for(self, game_id: str, shader_id: str = "") -> List[MaterialRule]:
        norm_game = str(game_id).strip().upper()
        norm_shader = str(shader_id).strip()
        rules = [
            r for r in self.material_rules.values()
            if (not r.game_id or r.game_id.strip().upper() in ("*", "ALL", norm_game))
            and (not r.shader_id or not norm_shader or r.shader_id == norm_shader)
        ]
        return sorted(rules, key=lambda r: (r.priority, r.id))

    def texture_resolvers_for(self, game_id: str, shader_id: str = "") -> List[TextureResolverSpec]:
        norm_game = str(game_id).strip().upper()
        norm_shader = str(shader_id).strip()
        specs = [
            t for t in self.texture_resolvers.values()
            if (not t.game_id or t.game_id.strip().upper() in ("*", "ALL", norm_game))
            and (not t.shader_id or not norm_shader or t.shader_id == norm_shader)
        ]
        return sorted(specs, key=lambda t: (t.priority, t.id))

    def settings_sections_for_game(self, game_id: str) -> List[SettingsSectionSpec]:
        sections = [s for s in self.settings_sections.values() if s.applies_to_game(game_id)]
        return sorted(sections, key=lambda s: (s.order, s.id))

    def rig_modifiers_for_game(self, game_id: str = "") -> List[object]:
        norm = str(game_id or "").strip().upper()
        items = [
            spec for spec in self.rig_modifiers.values()
            if not getattr(spec, "game_ids", ()) or (norm and norm in spec.game_ids)
        ]
        return sorted(items, key=lambda s: (getattr(s, "order", 100), getattr(s, "id", "")))

    def lights_plus_for_game(self, game_id: str = "") -> List[object]:
        norm = str(game_id or "").strip().upper()
        items = [
            spec for spec in self.lights_plus.values()
            if not getattr(spec, "game_ids", ()) or (norm and norm in spec.game_ids)
        ]
        return sorted(items, key=lambda s: (getattr(s, "order", 100), getattr(s, "id", "")))

    def ui_slots_for(self, placement: str, game_id: str = "") -> List[UISlotSpec]:
        norm_placement = str(placement or "").strip().lower()
        norm_game = str(game_id or "").strip().upper()
        items = [
            spec for spec in self.ui_slots.values()
            if spec.placement == norm_placement
            and (not spec.game_ids or (norm_game and norm_game in spec.game_ids))
        ]
        return sorted(items, key=lambda s: (s.order, s.id))

    def ordered_utilities(
        self,
        custom_order: Sequence[str] = (),
        hidden: Sequence[str] = (),
    ) -> List[UtilityActionSpec]:
        hidden_set = set(hidden or ())
        order_index = {uid: idx for idx, uid in enumerate(custom_order or ())}
        items = [u for u in self.utilities.values() if u.id not in hidden_set]
        return sorted(items, key=lambda u: (order_index.get(u.id, 10000), u.order, u.id))

    def snapshot(self) -> Dict[str, List[str]]:
        return {name: reg.ids() for name, reg in self._all_registries().items()}


_GLOBAL_HUB = RegistryHub()


def get_registry_hub() -> RegistryHub:
    return _GLOBAL_HUB


def reset_registry_hub() -> RegistryHub:
    """Replace the global hub with a fresh empty instance (for unit tests)."""
    global _GLOBAL_HUB
    _GLOBAL_HUB = RegistryHub()
    return _GLOBAL_HUB
