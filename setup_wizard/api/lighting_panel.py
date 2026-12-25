"""Normalized Lighting Panel 3D contract (``SW_LP_*``) and scoped API.

Pure-Python at import time (no top-level ``bpy`` import) so shader authors,
extension loaders, and unit tests can inspect and validate Lighting Panel
contracts without launching Blender.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

STANDARD_LIGHTING_PANEL_PREFIX = "SW_LP_"
_LP_ATTR_NODE_NAMES = ("ZZZLightPanelAttr", "SW_LP_Attr", "LightPanelAttr")


@dataclass(frozen=True)
class LightingPanelSocketSpec:
    """Canonical specification for a 3D Lighting Panel channel."""

    id: str
    standard_socket: str
    attr_output: str
    socket_type: str = "NodeSocketColor"
    required: bool = False
    aliases: Tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class LightingPanelValidationReport:
    """Result of validating a shader / node group against ``SW_LP_*`` channels."""

    valid: bool
    matched_sockets: Dict[str, str]
    missing_required: Tuple[str, ...] = ()
    missing_optional: Tuple[str, ...] = ()
    notes: Tuple[str, ...] = ()


STANDARD_LIGHTING_PANEL_SOCKETS: Tuple[LightingPanelSocketSpec, ...] = (
    LightingPanelSocketSpec(
        id="ambient",
        standard_socket="SW_LP_Ambient",
        attr_output="Ambient",
        socket_type="NodeSocketColor",
        required=True,
        aliases=("Ambient Colour", "Ambient Color", "Ambient"),
        description="Ambient light tint controlled by the Ambient color wheel.",
    ),
    LightingPanelSocketSpec(
        id="lit",
        standard_socket="SW_LP_Lit",
        attr_output="Lit",
        socket_type="NodeSocketColor",
        required=True,
        aliases=("Sharp Lit Colour", "Sharp Lit Color", "Light Colour", "Light Color", "Lit"),
        description="Primary lit color tint controlled by the Lit color wheel.",
    ),
    LightingPanelSocketSpec(
        id="shadow",
        standard_socket="SW_LP_Shadow",
        attr_output="Shadow",
        socket_type="NodeSocketColor",
        required=True,
        aliases=("Sharp Shadow Colour", "Sharp Shadow Color", "Shadow Colour", "Shadow Color", "Shadow"),
        description="Primary shadow color tint controlled by the Shadow color wheel.",
    ),
    LightingPanelSocketSpec(
        id="soft_lit",
        standard_socket="SW_LP_SoftLit",
        attr_output="SoftLit",
        socket_type="NodeSocketColor",
        required=False,
        aliases=("Soft Lit Colour", "Soft Lit Color", "SoftLit"),
        description="Secondary / soft lit ramp tint.",
    ),
    LightingPanelSocketSpec(
        id="soft_shadow",
        standard_socket="SW_LP_SoftShadow",
        attr_output="SoftShadow",
        socket_type="NodeSocketColor",
        required=False,
        aliases=("Soft Shadow Colour", "Soft Shadow Color", "SoftShadow"),
        description="Secondary / soft shadow ramp tint.",
    ),
    LightingPanelSocketSpec(
        id="rim_lit",
        standard_socket="SW_LP_RimLit",
        attr_output="RimLit",
        socket_type="NodeSocketColor",
        required=False,
        aliases=("Rim Lit", "RimLit", "Rim Lit Colour", "Rim Lit Color"),
        description="Lit-side rim light tint.",
    ),
    LightingPanelSocketSpec(
        id="rim_shadow",
        standard_socket="SW_LP_RimShadow",
        attr_output="RimShadow",
        socket_type="NodeSocketColor",
        required=False,
        aliases=("Rim Shadow", "RimShadow", "Rim Shadow Colour", "Rim Shadow Color"),
        description="Shadow-side rim light tint.",
    ),
    LightingPanelSocketSpec(
        id="rim_scale",
        standard_socket="SW_LP_RimScale",
        attr_output="RimScale",
        socket_type="NodeSocketVector",
        required=False,
        aliases=("Rim Scale", "RimScale", "Rim Size"),
        description="Rim light thickness/offset vector from the Rim slider.",
    ),
    LightingPanelSocketSpec(
        id="shadow_offset",
        standard_socket="SW_LP_ShadowOffset",
        attr_output="ShadowOffset",
        socket_type="NodeSocketFloat",
        required=False,
        aliases=("Shadow Position Offset", "Shadow Position", "ShadowOffset"),
        description="Relative shadow terminator offset from the Shadow slider.",
    ),
    LightingPanelSocketSpec(
        id="fresnel_toggle",
        standard_socket="SW_LP_FresnelToggle",
        attr_output="FresnelToggle",
        socket_type="NodeSocketBool",
        required=False,
        aliases=("Toggle Fresnel", "Use Fresnel", "FresnelToggle"),
        description="On/off toggle for Fresnel rim effect.",
    ),
    LightingPanelSocketSpec(
        id="fresnel_color",
        standard_socket="SW_LP_FresnelColor",
        attr_output="FresnelColor",
        socket_type="NodeSocketColor",
        required=False,
        aliases=("Fresnel Color", "Fresnel Colour", "FresnelColor"),
        description="Fresnel highlight color tint.",
    ),
    LightingPanelSocketSpec(
        id="fresnel_power",
        standard_socket="SW_LP_FresnelPower",
        attr_output="FresnelPower",
        socket_type="NodeSocketFloat",
        required=False,
        aliases=("Fresnel Power", "Fresnel Size", "FresnelPower"),
        description="Fresnel exponent / falloff control.",
    ),
    LightingPanelSocketSpec(
        id="fresnel_scaler",
        standard_socket="SW_LP_FresnelScaler",
        attr_output="FresnelScaler",
        socket_type="NodeSocketFloat",
        required=False,
        aliases=("Fresnel Scaler", "Fresnel Multiplier", "FresnelScaler"),
        description="Fresnel intensity multiplier.",
    ),
)

_SPEC_BY_ID: Dict[str, LightingPanelSocketSpec] = {s.id: s for s in STANDARD_LIGHTING_PANEL_SOCKETS}


def resolve_lighting_panel_sockets(
    available_socket_names: Iterable[str],
    socket_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    """Resolve ``{channel_id: actual_socket_name}`` for a shader's output/target sockets.

    Priority per channel:
    1. Explicit ``socket_map[channel_id]`` (if present in ``available_socket_names``).
    2. Canonical ``SW_LP_*`` name (case-insensitive).
    3. Built-in channel aliases (case-insensitive).
    """
    available = [str(n) for n in (available_socket_names or ()) if n]
    lower_to_actual: Dict[str, str] = {}
    for name in available:
        lower_to_actual.setdefault(name.lower(), name)

    resolved: Dict[str, str] = {}
    explicit = socket_map or {}
    for spec in STANDARD_LIGHTING_PANEL_SOCKETS:
        if spec.id in explicit and explicit[spec.id]:
            cand = lower_to_actual.get(str(explicit[spec.id]).lower())
            if cand is not None:
                resolved[spec.id] = cand
                continue
        std = lower_to_actual.get(spec.standard_socket.lower())
        if std is not None:
            resolved[spec.id] = std
            continue
        for alias in spec.aliases:
            hit = lower_to_actual.get(alias.lower())
            if hit is not None:
                resolved[spec.id] = hit
                break
    return resolved


def validate_lighting_panel_sockets(
    available_socket_names: Iterable[str],
    socket_map: Optional[Mapping[str, str]] = None,
) -> LightingPanelValidationReport:
    """Validate whether a shader exposes the required ``SW_LP_*`` Lighting Panel channels."""
    matched = resolve_lighting_panel_sockets(available_socket_names, socket_map=socket_map)
    missing_req = tuple(s.id for s in STANDARD_LIGHTING_PANEL_SOCKETS if s.required and s.id not in matched)
    missing_opt = tuple(s.id for s in STANDARD_LIGHTING_PANEL_SOCKETS if not s.required and s.id not in matched)
    notes: List[str] = []
    if missing_req:
        expected = ", ".join(_SPEC_BY_ID[cid].standard_socket for cid in missing_req)
        notes.append(f"Missing required Lighting Panel socket(s): {expected}")
    return LightingPanelValidationReport(
        valid=(len(missing_req) == 0),
        matched_sockets=matched,
        missing_required=missing_req,
        missing_optional=missing_opt,
        notes=tuple(notes),
    )


def _find_lp_attr_node(tree: Any) -> Any:
    nodes = getattr(tree, "nodes", None)
    if nodes is None:
        return None
    for name in _LP_ATTR_NODE_NAMES:
        node = nodes.get(name)
        if node is not None:
            return node
    for node in nodes:
        nt = getattr(node, "node_tree", None)
        nt_name = getattr(nt, "name", "") if nt is not None else ""
        if node.type == "GROUP" and any(k.lower() in nt_name.lower() for k in ("lightpanelattr", "sw_lp_attr")):
            return node
    return None


def _collect_scoped_global_property_trees(materials: Sequence[Any]) -> Dict[Any, List[Any]]:
    grouped: Dict[Any, List[Any]] = {}
    for mat in materials or ():
        nt = getattr(mat, "node_tree", None)
        if not nt:
            continue
        for node in nt.nodes:
            if node.type == "GROUP" and node.node_tree:
                low = node.node_tree.name.lower()
                if "global material properties" in low or "global properties" in low:
                    grouped.setdefault(node.node_tree, []).append(node)
    return grouped


def _get_group_output_node(tree: Any) -> Any:
    nodes = getattr(tree, "nodes", None)
    if nodes is None:
        return None
    return nodes.get("Global Properties") or nodes.get("Group Output") or next(
        (n for n in nodes if getattr(n, "type", None) == "GROUP_OUTPUT"), None
    )


class LightingPanelAPI:
    """Normalized facade for attaching, connecting, validating, and toggling 3D Lighting Panels."""

    PREFIX = STANDARD_LIGHTING_PANEL_PREFIX
    SOCKETS = STANDARD_LIGHTING_PANEL_SOCKETS

    @staticmethod
    def list_standard_sockets() -> List[Dict[str, Any]]:
        """Return metadata for all 13 canonical ``SW_LP_*`` Lighting Panel channels."""
        return [
            {
                "id": s.id,
                "standard_socket": s.standard_socket,
                "attr_output": s.attr_output,
                "socket_type": s.socket_type,
                "required": s.required,
                "aliases": list(s.aliases),
                "description": s.description,
            }
            for s in STANDARD_LIGHTING_PANEL_SOCKETS
        ]

    @staticmethod
    def validate_shader(
        target: Any,
        *,
        socket_map: Optional[Mapping[str, str]] = None,
    ) -> LightingPanelValidationReport:
        """Validate a ``Material``, ``ShaderNodeTree``, or iterable of socket names."""
        if isinstance(target, (list, tuple, set)):
            return validate_lighting_panel_sockets(target, socket_map=socket_map)

        names: List[str] = []
        tree = None
        if hasattr(target, "nodes") and hasattr(target, "links"):
            tree = target
        elif getattr(target, "node_tree", None) is not None:
            grouped = _collect_scoped_global_property_trees([target])
            if grouped:
                tree = next(iter(grouped.keys()))
            else:
                tree = target.node_tree

        if tree is not None:
            out_node = _get_group_output_node(tree)
            if out_node is not None:
                names = [inp.name for inp in out_node.inputs if getattr(inp, "name", "")]
        return validate_lighting_panel_sockets(names, socket_map=socket_map)

    @staticmethod
    def has_panel(armature: Any) -> bool:
        from setup_wizard.character_rig_setup.lighting_panel_setup import armature_has_lighting_panel

        return bool(armature_has_lighting_panel(armature))

    @staticmethod
    def is_visible(armature: Any) -> bool:
        from setup_wizard.character_rig_setup.lighting_panel_setup import is_lighting_panel_visible

        return bool(is_lighting_panel_visible(armature))

    @staticmethod
    def set_visible(armature: Any, visible: bool = True) -> None:
        from setup_wizard.character_rig_setup.lighting_panel_setup import set_lighting_panel_visibility

        set_lighting_panel_visibility(armature, bool(visible))

    @staticmethod
    def connect(
        materials: Sequence[Any],
        *,
        socket_map: Optional[Mapping[str, str]] = None,
    ) -> int:
        """Connect the Lighting Panel attribute node to ``SW_LP_*``/aliased sockets (scoped to ``materials``)."""
        if not materials:
            return 0
        from setup_wizard.character_rig_setup.lighting_panel_setup import _ensure_zzz_light_panel_attr_group

        grouped = _collect_scoped_global_property_trees(materials)
        if not grouped:
            return 0

        lp_attr_group = None
        links_made = 0
        for tree, group_nodes in grouped.items():
            if group_nodes and tree.users - int(tree.use_fake_user) > len(group_nodes):
                tree = tree.copy()
                for node in group_nodes:
                    node.node_tree = tree

            out_node = _get_group_output_node(tree)
            if out_node is None:
                continue
            sock_names = [inp.name for inp in out_node.inputs if getattr(inp, "name", "")]
            resolved = resolve_lighting_panel_sockets(sock_names, socket_map=socket_map)
            if not resolved:
                continue

            lp_node = _find_lp_attr_node(tree)
            if lp_node is None:
                if lp_attr_group is None:
                    lp_attr_group = _ensure_zzz_light_panel_attr_group()
                if lp_attr_group is None:
                    continue
                lp_node = tree.nodes.new("ShaderNodeGroup")
                lp_node.name = "ZZZLightPanelAttr"
                lp_node.label = "ZZZLightPanelAttr"
                lp_node.node_tree = lp_attr_group
                lp_node.location = (out_node.location.x - 420, out_node.location.y - 180)

            for chan_id, target_sock_name in resolved.items():
                spec = _SPEC_BY_ID[chan_id]
                out_sock = lp_node.outputs.get(spec.attr_output) or lp_node.outputs.get(spec.standard_socket)
                inp_sock = out_node.inputs.get(target_sock_name)
                if out_sock is None or inp_sock is None:
                    continue
                for existing_link in list(inp_sock.links):
                    tree.links.remove(existing_link)
                tree.links.new(out_sock, inp_sock)
                links_made += 1
            tree.update_tag()
        return links_made

    @staticmethod
    def disconnect(materials: Sequence[Any]) -> int:
        """Disconnect Lighting Panel links from ``materials`` (strictly scoped)."""
        if not materials:
            return 0
        grouped = _collect_scoped_global_property_trees(materials)
        removed = 0
        for tree, group_nodes in grouped.items():
            if group_nodes and tree.users - int(tree.use_fake_user) > len(group_nodes):
                tree = tree.copy()
                for node in group_nodes:
                    node.node_tree = tree
            lp_node = _find_lp_attr_node(tree)
            if lp_node is not None:
                for out_sock in lp_node.outputs:
                    for link in list(out_sock.links):
                        tree.links.remove(link)
                        removed += 1
                tree.update_tag()
        if removed == 0:
            from setup_wizard.character_rig_setup.lighting_panel_setup import (
                disconnect_lighting_panel_nodes_from_global_material_properties,
            )

            disconnect_lighting_panel_nodes_from_global_material_properties(target_materials=list(materials))
        return removed

    @staticmethod
    def is_connected(materials: Sequence[Any]) -> bool:
        """Return True if any material in ``materials`` has active links from the Lighting Panel."""
        if not materials:
            return False
        grouped = _collect_scoped_global_property_trees(materials)
        for tree in grouped:
            out_node = _get_group_output_node(tree)
            if out_node is None:
                continue
            lp_node = _find_lp_attr_node(tree)
            if lp_node is not None:
                for out_sock in lp_node.outputs:
                    if any(link.to_node == out_node for link in out_sock.links):
                        return True
        from setup_wizard.character_rig_setup.lighting_panel_setup import is_lighting_panel_connected

        return bool(is_lighting_panel_connected(target_materials=list(materials)))

    @staticmethod
    def attach(
        context: Any,
        rig: Any,
        materials: Optional[Sequence[Any]] = None,
        *,
        socket_map: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        """Attach the reusable 3D Lighting Panel rig + GN modifier and link ``materials``."""
        from setup_wizard.character_rig_setup.lighting_panel_setup import attach_nte_lighting_panel_to_rig
        from setup_wizard.ui.character_settings_utils import get_character_materials

        attached = bool(attach_nte_lighting_panel_to_rig(context, rig))
        mats = list(materials) if materials is not None else get_character_materials(context, arm=rig)[1]
        links_made = LightingPanelAPI.connect(mats, socket_map=socket_map)
        return {"attached": attached, "links_made": links_made, "material_count": len(mats)}


lighting_panel = LightingPanelAPI()
