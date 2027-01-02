"""Canonical texture slot catalog and Shader Socket Contract validation.

This module is strictly pure-Python at import time (no top-level ``bpy`` import)
so external shader authors, extension loaders, and unit tests can inspect and
validate shader contracts without launching Blender.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


@dataclass(frozen=True)
class TextureSlotSpec:
    """Metadata describing a canonical semantic texture slot."""

    id: str
    standard_node_name: str
    default_colorspace: str = "Non-Color"
    default_alpha_mode: str = "CHANNEL_PACKED"
    description: str = ""
    tokens: Tuple[str, ...] = ()
    games: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ShaderContractReport:
    """Result of validating a material against a shader socket contract."""

    shader_id: str
    valid: bool
    matched_slots: Tuple[str, ...] = ()
    missing_required: Tuple[str, ...] = ()
    missing_optional: Tuple[str, ...] = ()
    unlinked_sockets: Tuple[str, ...] = ()
    notes: Tuple[str, ...] = ()


_RAW_SLOT_SPECS: Tuple[TextureSlotSpec, ...] = (
    TextureSlotSpec(
        id="diffuse",
        standard_node_name="SW_Diffuse",
        default_colorspace="sRGB",
        default_alpha_mode="CHANNEL_PACKED",
        description="Primary albedo / diffuse color texture.",
        tokens=("_maintex", "_basemap", "_diffuse", "_albedo", "_d", "basecolor", "diffuse"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="lightmap",
        standard_node_name="SW_Lightmap",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Packed lighting / shadow / specular mask map.",
        tokens=("_lightmap", "_light_map", "_lm", "lightmap"),
        games=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL", "MILASTRA_WONDERLAND", "HONKAI_IMPACT_3RD", "HONKAI_NEXUS_ANIMA", "WUTHERING_WAVES"),
    ),
    TextureSlotSpec(
        id="normal",
        standard_node_name="SW_Normal",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Tangent-space normal / bump map.",
        tokens=("_bumpmap", "_normalmap", "_normal", "_n", "_hn"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="materialmap",
        standard_node_name="SW_MaterialMap",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Packed material/specular/roughness map (e.g. ZZZ _M).",
        tokens=("_materialmap", "_matmap", "_m", "materialmap"),
        games=("ZENLESS_ZONE_ZERO", "ARKNIGHTS_ENDFIELD", "NEVERNESS_TO_EVERNESS"),
    ),
    TextureSlotSpec(
        id="shadow_ramp",
        standard_node_name="SW_ShadowRamp",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Primary toon shadow ramp lookup texture.",
        tokens=("_ramp", "shadowramp", "shadow_ramp"),
        games=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL", "MILASTRA_WONDERLAND", "HONKAI_NEXUS_ANIMA"),
    ),
    TextureSlotSpec(
        id="shadow_ramp_warm",
        standard_node_name="SW_ShadowRamp_Warm",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Warm toon shadow ramp lookup texture (HSR/HNA).",
        tokens=("_warm_ramp", "warmramp", "ramp_warm"),
        games=("HONKAI_STAR_RAIL", "HONKAI_NEXUS_ANIMA"),
    ),
    TextureSlotSpec(
        id="shadow_ramp_cool",
        standard_node_name="SW_ShadowRamp_Cool",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Cool toon shadow ramp lookup texture (HSR/HNA).",
        tokens=("_cool_ramp", "coolramp", "ramp_cool"),
        games=("HONKAI_STAR_RAIL", "HONKAI_NEXUS_ANIMA"),
    ),
    TextureSlotSpec(
        id="weapon_ramp",
        standard_node_name="SW_WeaponRamp",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Weapon toon shadow ramp texture.",
        tokens=("weapon_ramp", "_weaponramp"),
        games=("HONKAI_STAR_RAIL", "GENSHIN_IMPACT"),
    ),
    TextureSlotSpec(
        id="metalmap",
        standard_node_name="SW_MetalMap",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Metallic matcap / reflection lookup texture.",
        tokens=("_metalmap", "_matcap", "metalmap"),
        games=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL", "PUNISHING_GRAY_RAVEN", "WUTHERING_WAVES"),
    ),
    TextureSlotSpec(
        id="mra",
        standard_node_name="SW_MRA",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Packed Metallic/Roughness/AO map (ORM/ARM/MRA).",
        tokens=("_mra", "_orm", "_arm"),
        games=("ARKNIGHTS_ENDFIELD", "NEVERNESS_TO_EVERNESS", "SILVER_PALACE"),
    ),
    TextureSlotSpec(
        id="facemap",
        standard_node_name="SW_FaceMap",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Facial shadow / lighting mask map.",
        tokens=("_facemap", "facemap"),
        games=("GENSHIN_IMPACT", "HONKAI_STAR_RAIL", "ZENLESS_ZONE_ZERO", "MILASTRA_WONDERLAND"),
    ),
    TextureSlotSpec(
        id="sdf",
        standard_node_name="SW_SDF",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Signed distance field face shadow map.",
        tokens=("_sdf", "sdf"),
        games=("GENSHIN_IMPACT", "MILASTRA_WONDERLAND", "WUTHERING_WAVES", "NEVERNESS_TO_EVERNESS"),
    ),
    TextureSlotSpec(
        id="face_shadow",
        standard_node_name="SW_FaceShadow",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Dedicated facial shadow map.",
        tokens=("face_shadow", "_faceshadow"),
        games=("GENSHIN_IMPACT", "PUNISHING_GRAY_RAVEN", "MILASTRA_WONDERLAND"),
    ),
    TextureSlotSpec(
        id="face_expression",
        standard_node_name="SW_FaceExpression",
        default_colorspace="sRGB",
        default_alpha_mode="CHANNEL_PACKED",
        description="Facial expression overlay / blush atlas map.",
        tokens=("_expression", "expressionmap", "face_exp"),
        games=("HONKAI_STAR_RAIL", "HONKAI_NEXUS_ANIMA", "GENSHIN_IMPACT"),
    ),
    TextureSlotSpec(
        id="eye_diffuse",
        standard_node_name="SW_EyeDiffuse",
        default_colorspace="sRGB",
        default_alpha_mode="CHANNEL_PACKED",
        description="Dedicated eye / iris diffuse texture.",
        tokens=("eye_diffuse", "_eye_d", "pupil_d"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="eye_lightmap",
        standard_node_name="SW_EyeLightmap",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Dedicated eye / iris mask or lightmap.",
        tokens=("eye_lightmap", "_eye_lm"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="stockings",
        standard_node_name="SW_Stockings",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Stockings thickness/specular overlay mask.",
        tokens=("_stockings", "stocking"),
        games=("HONKAI_STAR_RAIL", "HONKAI_NEXUS_ANIMA", "GENSHIN_IMPACT"),
    ),
    TextureSlotSpec(
        id="emissive",
        standard_node_name="SW_Emissive",
        default_colorspace="sRGB",
        default_alpha_mode="NONE",
        description="Emissive glow color texture.",
        tokens=("_emissive", "_emission", "_e"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="alpha",
        standard_node_name="SW_Alpha",
        default_colorspace="Non-Color",
        default_alpha_mode="NONE",
        description="Opacity / alpha cutout mask.",
        tokens=("_alpha", "_mask", "_opacity"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="night_soul_mask",
        standard_node_name="SW_NightSoulMask",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Genshin Natlan Nightsoul mask (Main_NYXmask).",
        tokens=("nyxmask", "nightsoul", "night_soul"),
        games=("GENSHIN_IMPACT",),
    ),
    TextureSlotSpec(
        id="nyx_ramp",
        standard_node_name="SW_NYXRamp",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Genshin Natlan Nightsoul color ramp.",
        tokens=("nyx_color_ramp", "nyxramp"),
        games=("GENSHIN_IMPACT",),
    ),
    TextureSlotSpec(
        id="vfx_diffuse",
        standard_node_name="SW_VFXDiffuse",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Effect / VFX card diffuse texture.",
        tokens=("vfx_diffuse", "_vfx", "_eff"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="glass_diffuse",
        standard_node_name="SW_GlassDiffuse",
        default_colorspace="sRGB",
        default_alpha_mode="STRAIGHT",
        description="Translucent glass diffuse texture.",
        tokens=("glass_diffuse", "_glass"),
        games=("ALL",),
    ),
    TextureSlotSpec(
        id="lut",
        standard_node_name="SW_LUT",
        default_colorspace="sRGB",
        default_alpha_mode="NONE",
        description="Toon shading lookup table (PGR/WuWa).",
        tokens=("_lut", "facelut"),
        games=("PUNISHING_GRAY_RAVEN", "WUTHERING_WAVES"),
    ),
    TextureSlotSpec(
        id="heao",
        standard_node_name="SW_HEAO",
        default_colorspace="Non-Color",
        default_alpha_mode="CHANNEL_PACKED",
        description="Face HEAO map (PGR).",
        tokens=("_heao", "heao"),
        games=("PUNISHING_GRAY_RAVEN",),
    ),
)

STANDARD_TEXTURE_SLOTS: Mapping[str, TextureSlotSpec] = MappingProxyType(
    {spec.id: spec for spec in _RAW_SLOT_SPECS}
)

STANDARD_SHADER_NODE_NAMES: Mapping[str, str] = MappingProxyType(
    {spec.id: spec.standard_node_name for spec in _RAW_SLOT_SPECS}
)


def list_standard_slots() -> List[TextureSlotSpec]:
    """Return all canonical texture slot definitions."""
    return list(STANDARD_TEXTURE_SLOTS.values())


def get_slot_spec(slot_id: str) -> Optional[TextureSlotSpec]:
    """Look up a canonical texture slot spec by ID (case-insensitive)."""
    return STANDARD_TEXTURE_SLOTS.get(str(slot_id or "").strip().lower())


def get_node_name_for_slot(
    slot_id: str,
    node_map: Optional[Mapping[str, str]] = None,
) -> str:
    """Resolve the target ``TEX_IMAGE`` node name for ``slot_id``."""
    low = str(slot_id or "").strip().lower()
    if node_map:
        if slot_id in node_map:
            return str(node_map[slot_id])
        if low in node_map:
            return str(node_map[low])
    spec = STANDARD_TEXTURE_SLOTS.get(low)
    return spec.standard_node_name if spec is not None else slot_id


def _find_tex_image_node(nodes: Any, candidates: Iterable[str]) -> Any:
    for name in candidates:
        if not name:
            continue
        node = nodes.get(name) if hasattr(nodes, "get") else None
        if node is not None and getattr(node, "type", None) == "TEX_IMAGE":
            return node
    return None


def validate_shader_material(
    material: Any,
    shader_def: Any = None,
    *,
    required_slots: Optional[Sequence[str]] = None,
    optional_slots: Optional[Sequence[str]] = None,
    node_map: Optional[Mapping[str, str]] = None,
    socket_map: Optional[Mapping[str, Tuple[str, ...]]] = None,
) -> ShaderContractReport:
    """Validate whether ``material`` satisfies a shader's texture socket contract.

    Works on both real Blender ``bpy.types.Material`` objects and lightweight
    pure-Python mock objects exposing ``node_tree.nodes``.
    """
    shader_id = getattr(shader_def, "id", "") if shader_def is not None else ""
    req = tuple(required_slots) if required_slots is not None else tuple(getattr(shader_def, "required_slots", ()) or ())
    opt = tuple(optional_slots) if optional_slots is not None else tuple(getattr(shader_def, "optional_slots", ()) or ())
    eff_node_map = dict(getattr(shader_def, "slot_to_node", {}) or {})
    if node_map:
        eff_node_map.update(node_map)
    eff_socket_map = dict(getattr(shader_def, "slot_to_socket", {}) or {})
    if socket_map:
        eff_socket_map.update(socket_map)

    if material is None or not getattr(material, "use_nodes", True):
        return ShaderContractReport(
            shader_id=shader_id,
            valid=False,
            missing_required=req,
            missing_optional=opt,
            notes=("Material is None or does not use shader nodes.",),
        )

    node_tree = getattr(material, "node_tree", None)
    nodes = getattr(node_tree, "nodes", None)
    if nodes is None:
        return ShaderContractReport(
            shader_id=shader_id,
            valid=False,
            missing_required=req,
            missing_optional=opt,
            notes=("Material has no node_tree.",),
        )

    all_slots: List[str] = []
    for s in (*req, *opt):
        if s not in all_slots:
            all_slots.append(s)
    if not all_slots:
        all_slots = ["diffuse", "lightmap", "normal"]

    matched: List[str] = []
    missing_req: List[str] = []
    missing_opt: List[str] = []
    unlinked_sockets: List[str] = []
    notes: List[str] = []

    req_set = set(req)
    for slot in all_slots:
        candidates = []
        if slot in eff_node_map:
            candidates.append(eff_node_map[slot])
        std_name = STANDARD_SHADER_NODE_NAMES.get(slot.lower())
        if std_name and std_name not in candidates:
            candidates.append(std_name)
        if slot not in candidates:
            candidates.append(slot)

        node = _find_tex_image_node(nodes, candidates)
        if node is not None:
            matched.append(slot)
            continue

        sock_spec = eff_socket_map.get(slot)
        if sock_spec and len(sock_spec) >= 2:
            target_node_name, target_sock_name = sock_spec[0], sock_spec[1]
            target_node = nodes.get(target_node_name) if hasattr(nodes, "get") else None
            inputs = getattr(target_node, "inputs", None) if target_node is not None else None
            sock = inputs.get(target_sock_name) if (inputs is not None and hasattr(inputs, "get")) else None
            if sock is not None:
                matched.append(slot)
                if not getattr(sock, "is_linked", False):
                    unlinked_sockets.append(f"{target_node_name}.{target_sock_name}")
                continue

        if slot in req_set:
            missing_req.append(slot)
        else:
            missing_opt.append(slot)

    if missing_req:
        notes.append(
            "Missing required slot nodes: "
            + ", ".join(f"{s} (expected '{get_node_name_for_slot(s, eff_node_map)}')" for s in missing_req)
        )

    return ShaderContractReport(
        shader_id=shader_id,
        valid=len(missing_req) == 0,
        matched_slots=tuple(matched),
        missing_required=tuple(missing_req),
        missing_optional=tuple(missing_opt),
        unlinked_sockets=tuple(unlinked_sockets),
        notes=tuple(notes),
    )


def inspect_shader_blend(
    blend_path: str | Path,
    shader_def: Any = None,
    *,
    material_names: Optional[Sequence[str]] = None,
) -> Dict[str, ShaderContractReport]:
    """Inspect materials inside a ``.blend`` shader library against a contract (lazy ``bpy``)."""
    import bpy

    path_str = str(blend_path)
    reports: Dict[str, ShaderContractReport] = {}
    with bpy.data.libraries.load(path_str, link=False) as (data_from, data_to):
        targets = list(material_names) if material_names else list(data_from.materials)
        data_to.materials = [name for name in targets if name in data_from.materials]

    loaded = [m for m in data_to.materials if m is not None]
    try:
        for mat in loaded:
            reports[mat.name] = validate_shader_material(mat, shader_def=shader_def)
    finally:
        for mat in loaded:
            try:
                bpy.data.materials.remove(mat, do_unlink=True)
            except Exception:
                pass
    return reports
