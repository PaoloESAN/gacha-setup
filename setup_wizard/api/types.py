"""Pure-Python data structures for the Gacha Character Setup Wizard extension API.

All definition objects are frozen dataclasses (with read-only MappingProxyType
dictionaries) so built-in definitions cannot be mutated at runtime by extensions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Dict, Mapping, Optional, Tuple


def _freeze_mapping(mapping: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    if mapping is None:
        return MappingProxyType({})
    if isinstance(mapping, MappingProxyType):
        return mapping
    return MappingProxyType(dict(mapping))


@dataclass(frozen=True)
class GamePipelineHooks:
    """Optional lifecycle callbacks for a registered game."""

    on_after_import: Optional[Callable[[Any], None]] = None
    on_after_materials: Optional[Callable[[Any], None]] = None
    on_after_textures: Optional[Callable[[Any], None]] = None
    on_after_outlines: Optional[Callable[[Any], None]] = None
    on_after_rig: Optional[Callable[[Any], None]] = None
    on_finish_setup: Optional[Callable[[Any], None]] = None


@dataclass(frozen=True)
class ManualStepSpec:
    """Declarative manual setup step button for a game's Manual panel."""

    operator: str
    text: str
    icon: str = "NONE"
    operator_context: str = "EXEC_DEFAULT"
    kwargs: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "kwargs", _freeze_mapping(self.kwargs))


def _normalize_manual_step(raw: Any) -> ManualStepSpec:
    if isinstance(raw, ManualStepSpec):
        return raw
    if isinstance(raw, Mapping):
        return ManualStepSpec(
            operator=str(raw["operator"]),
            text=str(raw.get("text") or raw["operator"]),
            icon=str(raw.get("icon", "NONE")),
            operator_context=str(raw.get("operator_context", "EXEC_DEFAULT")),
            kwargs=raw.get("kwargs") or {},
        )
    raise TypeError(f"Unsupported manual step entry: {raw!r}")


@dataclass(frozen=True)
class GameDefinition:
    """Immutable definition of a built-in or extension game."""

    id: str
    display_name: str
    short_name: str = ""
    category: str = "Others"
    wizard_operator: str = ""
    model_formats: Tuple[str, ...] = ("fbx",)
    default_shader_id: str = ""
    rig_profile_id: str = ""
    face_rig_profile_id: str = ""
    settings_schema_id: str = ""
    pipeline_steps: Tuple[str, ...] = ()
    manual_steps: Optional[Tuple[ManualStepSpec, ...]] = None
    show_manual_setup: bool = True
    compositor_mode: str = "none"
    icon: str = ""
    icon_path: str = ""
    change_logo: str = ""
    hooks: GamePipelineHooks = field(default_factory=GamePipelineHooks)
    builtin: bool = False
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "model_formats", tuple(self.model_formats))
        object.__setattr__(self, "pipeline_steps", tuple(self.pipeline_steps))
        if self.manual_steps is not None:
            object.__setattr__(
                self,
                "manual_steps",
                tuple(_normalize_manual_step(s) for s in self.manual_steps),
            )
        object.__setattr__(self, "metadata", _freeze_mapping(self.metadata))


# Semantic step-group aliases accepted by ShaderDefinition.skip_pipeline_steps.
# Extension shader authors can pass these portable group names (or exact
# config_ui.json step names) to skip built-in game shader steps cleanly instead
# of writing manual post-cleanup code in on_apply_shader.
PIPELINE_STEP_SKIP_ALIASES: Mapping[str, Tuple[str, ...]] = MappingProxyType({
    "builtin_materials": (
        "import_materials",
        "replace_default_materials",
        "import_material_data",
        "rename_shader_materials",
        "hna_apply_material_settings",
    ),
    "builtin_textures": (
        "import_character_textures",
    ),
    "outlines": (
        "import_outlines",
        "import_outline_lightmaps",
        "setup_geometry_nodes",
        "nte_setup_outlines",
        "ake_setup_outlines",
        "sp_setup_outlines",
    ),
    "head_driver": (
        "setup_head_driver",
        "zzz_setup_head_driver",
        "wuwa_setup_head_driver",
        "sp_setup_head_driver",
    ),
    "compositor": (
        "compositing_node_setup",
        "post_processing_default_settings",
        "nte_setup_compositor_nodes",
        "ake_setup_compositor_nodes",
    ),
    "lighting_panel": (
        "move_lighting_panel_to_char_collection",
    ),
    "face_rig": (),
    "color_management": (
        "set_color_management_to_standard",
    ),
    "ssr": (
        "set_up_screen_space_reflections",
    ),
})


@dataclass(frozen=True)
class ShaderDefinition:
    """Immutable definition of a shader variant for one, several, or all games.

    Set ``game_id="*"`` (or ``game_id=""`` with empty ``game_ids``) to register a
    universal multishader that automatically appears for every built-in and
    extension game. Set ``game_ids=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL")`` to
    target a specific subset of games.
    """

    id: str
    game_id: str = "*"
    display_name: str = ""
    game_ids: Tuple[str, ...] = ()
    blend_path: str = ""
    is_default: bool = False
    min_blender_version: Tuple[int, int, int] = (4, 1, 0)
    max_blender_version: Optional[Tuple[int, int, int]] = None
    material_prefix: str = ""
    defaults: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    supports_lights_plus: bool = True
    light_dir_attribute: str = "lightDir"
    required_slots: Tuple[str, ...] = ()
    optional_slots: Tuple[str, ...] = ()
    slot_to_node: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    slot_to_socket: Mapping[str, Tuple[str, ...]] = field(default_factory=lambda: MappingProxyType({}))
    role_templates: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    on_apply_shader: Optional[Callable[..., Any]] = None
    skip_pipeline_steps: Tuple[str, ...] = ()
    replaces_builtin_shader: bool = False
    prefer_as_default: bool = False
    builtin: bool = False
    user_selectable: bool = True
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        norm_ids = tuple(str(g).strip().upper() for g in (self.game_ids or ()) if str(g).strip())
        object.__setattr__(self, "game_ids", norm_ids)
        object.__setattr__(self, "min_blender_version", tuple(self.min_blender_version))
        if self.max_blender_version is not None:
            object.__setattr__(self, "max_blender_version", tuple(self.max_blender_version))
        object.__setattr__(self, "defaults", _freeze_mapping(self.defaults))
        object.__setattr__(self, "required_slots", tuple(self.required_slots))
        object.__setattr__(self, "optional_slots", tuple(self.optional_slots))
        object.__setattr__(self, "slot_to_node", _freeze_mapping(self.slot_to_node))
        frozen_sock_map = {k: tuple(v) for k, v in (self.slot_to_socket or {}).items()}
        object.__setattr__(self, "slot_to_socket", MappingProxyType(frozen_sock_map))
        object.__setattr__(self, "role_templates", _freeze_mapping(self.role_templates))
        norm_skips = tuple(
            str(s).strip().lower() for s in (self.skip_pipeline_steps or ()) if str(s).strip()
        )
        object.__setattr__(self, "skip_pipeline_steps", norm_skips)
        object.__setattr__(self, "metadata", _freeze_mapping(self.metadata))

    @property
    def skips_compositor(self) -> bool:
        """True when the game's built-in shader compositor should be skipped."""
        if (self.metadata or {}).get("use_game_compositor") is True:
            return False
        if "compositor" in self.skip_pipeline_steps:
            return True
        comp_steps = PIPELINE_STEP_SKIP_ALIASES["compositor"]
        if any(s in self.skip_pipeline_steps for s in comp_steps):
            return True
        return not self.builtin

    @property
    def skips_lighting_panel(self) -> bool:
        """True when the 3D Lighting Panel should not be attached during rigging."""
        return (
            "lighting_panel" in self.skip_pipeline_steps
            or "move_lighting_panel_to_char_collection" in self.skip_pipeline_steps
        )

    @property
    def skips_face_rig(self) -> bool:
        """True when the game's built-in face rig should be skipped during rigging."""
        return "face_rig" in self.skip_pipeline_steps

    def should_skip_step(self, step_name: str) -> bool:
        """Return True if ``step_name`` (from config_ui.json) should be skipped for this shader."""
        norm = str(step_name or "").strip().lower()
        if not norm:
            return False
        if self.replaces_builtin_shader:
            for group in ("builtin_materials", "builtin_textures", "outlines"):
                if norm in PIPELINE_STEP_SKIP_ALIASES.get(group, ()):
                    return True
        if norm in self.skip_pipeline_steps:
            return True
        for token in self.skip_pipeline_steps:
            if norm in PIPELINE_STEP_SKIP_ALIASES.get(token, ()):
                return True
        if self.skips_compositor and norm in PIPELINE_STEP_SKIP_ALIASES["compositor"]:
            return True
        return False

    def is_compatible_with_blender(self, blender_version: Optional[Tuple[int, ...]] = None) -> bool:
        """Return True if this shader is compatible with ``blender_version`` (or current Blender)."""
        ver: Optional[Tuple[int, ...]] = None
        if blender_version is not None:
            ver = tuple(blender_version)
        else:
            try:
                import bpy
                ver = tuple(bpy.app.version)
            except Exception:
                ver = None
        if ver is None:
            return True
        if self.min_blender_version and ver < tuple(self.min_blender_version):
            return False
        if self.max_blender_version and ver > tuple(self.max_blender_version):
            return False
        return True

    @property
    def is_universal(self) -> bool:
        """True when this shader applies to every game (built-in and future extensions)."""
        if self.game_ids:
            return "*" in self.game_ids
        norm = str(self.game_id or "").strip().upper()
        return norm in ("", "*", "ALL")

    def applies_to_game(self, game_id: str) -> bool:
        """Return True if this shader can be used for ``game_id``."""
        if self.is_universal:
            return True
        norm = str(game_id or "").strip().upper()
        if not norm:
            return False
        if self.game_ids:
            return norm in self.game_ids
        return str(self.game_id or "").strip().upper() == norm


@dataclass(frozen=True)
class MaterialRule:
    """Declarative or callable rule classifying a raw material slot into a shader role."""

    id: str
    game_id: str
    shader_id: str = ""
    role: str = ""
    priority: int = 100
    match_material_patterns: Tuple[str, ...] = ()
    match_mesh_patterns: Tuple[str, ...] = ()
    match_shader_names: Tuple[str, ...] = ()
    target_template: str = ""
    matcher: Optional[Callable[..., bool]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "match_material_patterns", tuple(self.match_material_patterns))
        object.__setattr__(self, "match_mesh_patterns", tuple(self.match_mesh_patterns))
        object.__setattr__(self, "match_shader_names", tuple(self.match_shader_names))


@dataclass(frozen=True)
class TextureResolverSpec:
    """Declarative slot-name mappings or callable resolver for texture binding."""

    id: str
    game_id: str
    shader_id: str = ""
    priority: int = 100
    slot_mappings: Mapping[str, Tuple[str, ...]] = field(default_factory=lambda: MappingProxyType({}))
    resolver: Optional[Callable[..., Any]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        frozen_slots = {k: tuple(v) for k, v in (self.slot_mappings or {}).items()}
        object.__setattr__(self, "slot_mappings", MappingProxyType(frozen_slots))


DEFAULT_VISIBLE_BONE_COLLECTIONS: Tuple[str, ...] = (
    "Face",
    "Face (Detail)",
    "Torso (IK)",
    "Fingers",
    "Arm.L (IK)",
    "Arm.R (IK)",
    "Leg.L (IK)",
    "Leg.R (IK)",
    "Root",
    "Lighting",
)


@dataclass
class RigConfig:
    """Unified rig configuration applied uniformly across all humanoid rigs."""

    widget_pack_id: str = "default_genshin"
    use_arm_ik_poles: bool = False
    use_leg_ik_poles: bool = False
    arm_ik_fk_default: float = 0.0
    leg_ik_fk_default: float = 0.0
    allow_arm_ik_stretch: bool = False
    allow_leg_ik_stretch: bool = False
    arm_ik_parent: int = 1
    leg_ik_parent: int = 1
    pole_parent: int = 0
    arm_pole_parent: int = -1
    leg_pole_parent: int = -1
    head_follow_default: float = 1.0
    neck_follow_default: float = 1.0
    use_head_tracker: bool = False
    enable_finger_ik: bool = True
    enable_auto_shoulders: bool = True
    auto_shoulder_strength: float = 0.4
    enable_wrist_twist: bool = True
    add_children_of_constraints: bool = False
    set_up_lighting_panel: bool = True
    enable_hair_clothes_physics: bool = False
    hair_physics_influence: float = 0.7
    clothes_physics_influence: float = 0.4
    default_visible_collections: Tuple[str, ...] = DEFAULT_VISIBLE_BONE_COLLECTIONS
    widget_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "widget_pack_id": self.widget_pack_id,
            "use_arm_ik_poles": bool(self.use_arm_ik_poles),
            "use_leg_ik_poles": bool(self.use_leg_ik_poles),
            "arm_ik_fk_default": float(self.arm_ik_fk_default),
            "leg_ik_fk_default": float(self.leg_ik_fk_default),
            "allow_arm_ik_stretch": bool(self.allow_arm_ik_stretch),
            "allow_leg_ik_stretch": bool(self.allow_leg_ik_stretch),
            "arm_ik_parent": int(self.arm_ik_parent),
            "leg_ik_parent": int(self.leg_ik_parent),
            "pole_parent": int(self.pole_parent),
            "arm_pole_parent": int(self.arm_pole_parent),
            "leg_pole_parent": int(self.leg_pole_parent),
            "head_follow_default": float(self.head_follow_default),
            "neck_follow_default": float(self.neck_follow_default),
            "use_head_tracker": bool(self.use_head_tracker),
            "enable_finger_ik": bool(self.enable_finger_ik),
            "enable_auto_shoulders": bool(self.enable_auto_shoulders),
            "auto_shoulder_strength": float(self.auto_shoulder_strength),
            "enable_wrist_twist": bool(self.enable_wrist_twist),
            "add_children_of_constraints": bool(self.add_children_of_constraints),
            "set_up_lighting_panel": bool(self.set_up_lighting_panel),
            "enable_hair_clothes_physics": bool(self.enable_hair_clothes_physics),
            "hair_physics_influence": float(self.hair_physics_influence),
            "clothes_physics_influence": float(self.clothes_physics_influence),
            "default_visible_collections": list(self.default_visible_collections),
            "widget_overrides": {k: dict(v) for k, v in self.widget_overrides.items()},
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "RigConfig":
        if not data:
            return cls()
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        kwargs: Dict[str, Any] = {}
        for key, value in data.items():
            if key not in known:
                continue
            if key == "default_visible_collections":
                kwargs[key] = tuple(str(x) for x in value) if isinstance(value, (list, tuple)) else DEFAULT_VISIBLE_BONE_COLLECTIONS
            elif key == "widget_overrides":
                kwargs[key] = {str(k): dict(v) for k, v in value.items()} if isinstance(value, Mapping) else {}
            else:
                kwargs[key] = value
        return cls(**kwargs)


@dataclass(frozen=True)
class RigProfileSpec:
    """Metadata describing how a game's body and face rigs are constructed."""

    id: str
    game_id: str
    display_name: str
    engine: str = "humanoid"
    metarig_builder: str = "direct_rigify"
    face_rig_engine: str = ""
    bone_map: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    builtin: bool = False
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "bone_map", _freeze_mapping(self.bone_map))
        object.__setattr__(self, "metadata", _freeze_mapping(self.metadata))


@dataclass(frozen=True)
class WidgetPackSpec:
    """Bone-shape pack shared across humanoid rigs (defaults to Genshin RootShape.blend)."""

    id: str
    display_name: str
    source_type: str = "blend"  # "blend" | "procedural"
    blend_path: str = ""
    role_map: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    generator: Optional[Callable[..., Any]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "role_map", _freeze_mapping(self.role_map))


@dataclass(frozen=True)
class ShaderDefaultOverride:
    """Override for a single shader socket/property with optional lock protection."""

    id: str
    game_id: str
    shader_id: str
    target_socket: str
    value: Any
    locked: bool = False
    priority: int = 100
    source: str = "user"  # "user" | "extension" | "profile"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "game_id": self.game_id,
            "shader_id": self.shader_id,
            "target_socket": self.target_socket,
            "value": list(self.value) if isinstance(self.value, tuple) else self.value,
            "locked": bool(self.locked),
            "priority": int(self.priority),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ShaderDefaultOverride":
        return cls(
            id=str(data["id"]),
            game_id=str(data.get("game_id", "")),
            shader_id=str(data.get("shader_id", "")),
            target_socket=str(data["target_socket"]),
            value=data.get("value"),
            locked=bool(data.get("locked", False)),
            priority=int(data.get("priority", 100)),
            source=str(data.get("source", "user")),
        )


@dataclass(frozen=True)
class SettingsSectionSpec:
    """Declarative section injected into one, several, or all games' Character Settings panels.

    Set ``game_id="*"`` (or empty ``game_id`` + ``game_ids=()``) to appear on every
    game. Optionally restrict visibility to characters using specific shaders via
    ``shader_ids=("my_universal_toon",)`` or a custom ``poll(context, arm) -> bool``.
    """

    id: str
    game_id: str = "*"
    title: str = ""
    game_ids: Tuple[str, ...] = ()
    shader_ids: Tuple[str, ...] = ()
    category: str = ""
    icon: str = "PREFERENCES"
    order: int = 100
    placement: str = "BOTTOM"  # "TOP" | "BOTTOM"
    controls: Tuple[Mapping[str, Any], ...] = ()
    draw_callback: Optional[Callable[[Any, Any, Any], None]] = None
    poll: Optional[Callable[[Any, Any], bool]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        norm_ids = tuple(str(g).strip().upper() for g in (self.game_ids or ()) if str(g).strip())
        object.__setattr__(self, "game_ids", norm_ids)
        norm_shaders = tuple(str(s).strip() for s in (self.shader_ids or ()) if str(s).strip())
        object.__setattr__(self, "shader_ids", norm_shaders)
        norm_place = str(self.placement or "BOTTOM").strip().upper()
        if norm_place not in ("TOP", "BOTTOM"):
            norm_place = "BOTTOM"
        object.__setattr__(self, "placement", norm_place)
        frozen_controls = tuple(_freeze_mapping(c) for c in (self.controls or ()))
        object.__setattr__(self, "controls", frozen_controls)

    def applies_to_game(self, game_id: str) -> bool:
        if self.game_ids:
            if "*" in self.game_ids:
                return True
            return str(game_id or "").strip().upper() in self.game_ids
        norm_own = str(self.game_id or "").strip().upper()
        if norm_own in ("", "*", "ALL"):
            return True
        return norm_own == str(game_id or "").strip().upper()


@dataclass(frozen=True)
class GameSettingsSchema:
    """Declarative Character Settings layout schema for a game."""

    id: str
    game_id: str
    tabs: Tuple[str, ...] = ("CHARACTER", "BONE_LAYERS")
    sections: Tuple[SettingsSectionSpec, ...] = ()
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "tabs", tuple(self.tabs))
        object.__setattr__(self, "sections", tuple(self.sections))


@dataclass(frozen=True)
class UtilityActionSpec:
    """Declarative action button shown in the Utilities panel (built-in or extension)."""

    id: str
    display_name: str
    operator: str
    icon: str = "TOOL_SETTINGS"
    doc_url: str = ""
    order: int = 100
    min_blender_version: Tuple[int, int, int] = (4, 1, 0)
    availability_checker: Optional[Callable[[], bool]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "min_blender_version", tuple(self.min_blender_version))


@dataclass(frozen=True)
class ExtensionUpdateSource:
    """Optional update source descriptor for a local extension pack or external addon."""

    extension_id: str
    name: str
    current_version: str
    update_url: str
    update_channel: str = "auto"  # "auto" | "github_release" | "manifest_json"
    homepage_url: str = ""
    pack_dir: str = ""
    is_local_pack: bool = True


@dataclass
class GeneralPreferences:
    """User-customizable General UI preferences stored outside the addon directory."""

    default_game_id: str = "GENSHIN_IMPACT"
    hidden_games: Tuple[str, ...] = ()
    hidden_utilities: Tuple[str, ...] = ()
    utilities_order: Tuple[str, ...] = ()
    hidden_settings_categories: Tuple[str, ...] = ()
    check_extension_updates: bool = False
    setup_start_directory: str = ""
    saved_blends_directory: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "default_game_id": str(self.default_game_id or "GENSHIN_IMPACT"),
            "hidden_games": list(self.hidden_games),
            "hidden_utilities": list(self.hidden_utilities),
            "utilities_order": list(self.utilities_order),
            "hidden_settings_categories": list(self.hidden_settings_categories),
            "check_extension_updates": bool(self.check_extension_updates),
            "setup_start_directory": str(self.setup_start_directory or ""),
            "saved_blends_directory": str(self.saved_blends_directory or ""),
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "GeneralPreferences":
        if not data:
            return cls()
        default_game = str(data.get("default_game_id", "GENSHIN_IMPACT") or "GENSHIN_IMPACT")
        hidden_games = tuple(str(x) for x in data.get("hidden_games", ())) if isinstance(data.get("hidden_games"), (list, tuple)) else ()
        hidden_utils = tuple(str(x) for x in data.get("hidden_utilities", ())) if isinstance(data.get("hidden_utilities"), (list, tuple)) else ()
        util_order = tuple(str(x) for x in data.get("utilities_order", ())) if isinstance(data.get("utilities_order"), (list, tuple)) else ()
        hidden_cats = tuple(str(x) for x in data.get("hidden_settings_categories", ())) if isinstance(data.get("hidden_settings_categories"), (list, tuple)) else ()
        check_ext_upd = bool(data.get("check_extension_updates", False))
        setup_dir = str(data.get("setup_start_directory", "") or "")
        saved_dir = str(data.get("saved_blends_directory", "") or "")
        return cls(
            default_game_id=default_game,
            hidden_games=hidden_games,
            hidden_utilities=hidden_utils,
            utilities_order=util_order,
            hidden_settings_categories=hidden_cats,
            check_extension_updates=check_ext_upd,
            setup_start_directory=setup_dir,
            saved_blends_directory=saved_dir,
        )


@dataclass(frozen=True)
class LightsPlusExtensionSpec:
    """Extension hook for Lights+ (custom modes, post-setup hooks, and panel UI)."""

    id: str
    display_name: str
    game_ids: Tuple[str, ...] = ()
    mode_id: str = ""
    mode_label: str = ""
    mode_description: str = ""
    on_mode_activate: Optional[Callable[..., Any]] = None
    on_after_setup: Optional[Callable[..., Any]] = None
    draw_callback: Optional[Callable[..., Any]] = None
    version: str = ""
    order: int = 100
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "game_ids", tuple(str(g).strip().upper() for g in (self.game_ids or ()) if g))
        object.__setattr__(self, "version", str(self.version).strip() if self.version is not None else "")


@dataclass(frozen=True)
class RigModifierSpec:
    """Additive Pre / Metarig / Post rig modifier for built-in or extension games."""

    id: str
    display_name: str
    game_ids: Tuple[str, ...] = ()
    order: int = 100
    on_before_rig: Optional[Callable[[Any, Any], Any]] = None
    on_metarig: Optional[Callable[[Any, Any], Any]] = None
    on_after_rig: Optional[Callable[[Any, Any], Any]] = None
    builtin: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "game_ids", tuple(str(g).strip().upper() for g in (self.game_ids or ()) if g))


VALID_UI_SLOT_PLACEMENTS: Tuple[str, ...] = (
    "setup_settings",
    "below_game_selector",
    "between_utilities_and_manual",
)


@dataclass(frozen=True)
class UISlotSpec:
    """Declarative custom UI slot rendered by extensions in Gacha Setup panels."""

    id: str
    display_name: str = ""
    placement: str = "below_game_selector"
    draw_callback: Optional[Callable[..., Any]] = None
    game_ids: Tuple[str, ...] = ()
    icon: str = "NONE"
    order: int = 100
    use_box: bool = True
    builtin: bool = False

    def __post_init__(self) -> None:
        norm_placement = str(self.placement or "").strip().lower()
        if norm_placement not in VALID_UI_SLOT_PLACEMENTS:
            raise ValueError(
                f"Invalid UISlotSpec placement {self.placement!r}. "
                f"Expected one of {VALID_UI_SLOT_PLACEMENTS}."
            )
        object.__setattr__(self, "placement", norm_placement)
        object.__setattr__(
            self,
            "game_ids",
            tuple(str(g).strip().upper() for g in (self.game_ids or ()) if g),
        )
