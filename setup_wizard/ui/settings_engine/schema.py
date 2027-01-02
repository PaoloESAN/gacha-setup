"""Pure-Python declarative schema definitions for Character Settings."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Tuple


@dataclass(frozen=True)
class GmpSocketRef:
    socket_names: Tuple[str, ...]
    group_filter: str = "global material properties"


@dataclass(frozen=True)
class PaletteSocketRef:
    socket_names: Tuple[str, ...]
    palette_node_name: str = "Color Palette"


@dataclass(frozen=True)
class MaterialGroupSocketRef:
    group_filter: str
    socket_names: Tuple[str, ...]
    material_filter: str = ""
    mode: str = "direct"  # "direct" | "multiply_base"


@dataclass(frozen=True)
class ModifierSocketRef:
    modifier_filter: str
    socket_names: Tuple[str, ...]
    scale: float = 1.0
    mesh_exclude: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ObjectPropRef:
    prop_name: str
    legacy_keys: Tuple[str, ...] = ()


@dataclass(frozen=True)
class OperatorActionRef:
    bl_idname: str
    kwargs: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.kwargs, MappingProxyType):
            object.__setattr__(self, "kwargs", MappingProxyType(dict(self.kwargs)))


@dataclass(frozen=True)
class ControlSpec:
    id: str
    label: str
    target: Any
    control_type: str = "prop"  # "prop" | "operator" | "label"
    icon: str = "NONE"
    slider: bool = False
    invert: bool = False
    scale: float = 1.0
    extra: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.extra, MappingProxyType):
            object.__setattr__(self, "extra", MappingProxyType(dict(self.extra)))


# Canonical -> legacy saved-.blend key mapping for full backward compatibility
LEGACY_ARMATURE_KEYS: Mapping[str, Tuple[str, ...]] = MappingProxyType(
    {
        "light_mode": (
            "gi_light_mode",
            "hsr_light_mode",
            "zzz_light_mode",
            "ww_light_mode",
            "ake_light_mode",
            "nte_light_mode",
            "sp_light_mode",
            "hi3_light_mode",
            "pgr_light_mode",
        ),
        "lighting_control_type": (
            "gi_lighting_control_type",
            "hsr_lighting_control_type",
            "zzz_lighting_control_type",
            "nte_lighting_control_type",
            "sp_lighting_control_type",
        ),
        "outline_thickness": (
            "gi_ns_outline_thickness",
            "ww_outline_thickness",
            "nte_outline_thickness",
            "sp_outline_thickness",
            "pgr_outline_thickness",
        ),
    }
)
