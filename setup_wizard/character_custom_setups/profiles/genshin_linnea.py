"""Genshin Impact: Linnea custom character setup profile.

Applies Linnea's Crystal material transparency setup:
  Normal Map (Color) -> Separate XYZ (Z) -> Color Ramp (Constant, Black@0.0 / White@0.5)
  -> Mix Shader (Fac), mixing Transparent BSDF (Shader 1) with PrimoToon (Shader 2)
  into Material Output (Surface).
"""

from __future__ import annotations

from typing import Optional, Set

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType
from setup_wizard.utils.shader_output_utils import surface_shader_output


LINNEA_PROFILE_ID = "genshin_linnea"

SEP_XYZ_NODE_NAME = "Linnea Crystal Separate XYZ"
COLOR_RAMP_NODE_NAME = "Linnea Crystal Color Ramp"
TRANSPARENT_NODE_NAME = "Linnea Crystal Transparent BSDF"
MIX_SHADER_NODE_NAME = "Linnea Crystal Mix Shader"


def _collect_linnea_mesh_materials(ctx: CharacterSetupContext) -> Set[object]:
    """Returns materials assigned to meshes whose name or armature matches Linnea."""
    mats: Set[object] = set()
    for mesh in getattr(ctx, "meshes", None) or ():
        if not mesh or getattr(mesh, "type", None) != "MESH":
            continue
        arm = getattr(mesh, "parent", None)
        if not arm or getattr(arm, "type", None) != "ARMATURE":
            find_arm = getattr(mesh, "find_armature", None)
            arm = find_arm() if callable(find_arm) else None
        names = [
            getattr(mesh, "name", ""),
            getattr(getattr(mesh, "data", None), "name", ""),
            getattr(arm, "name", "") if arm else "",
            str(arm.get("gacha_character", "")) if arm and hasattr(arm, "get") else "",
        ]
        if not any("linnea" in str(n).lower() for n in names if n):
            continue
        for slot in getattr(mesh, "material_slots", ()) or ():
            if slot and slot.material:
                mats.add(slot.material)
    return mats


def _is_linnea_crystal_material(mat, linnea_mesh_materials: Optional[Set[object]] = None) -> bool:
    """Returns True only for Linnea's non-outline Crystal material."""
    if not mat or not getattr(mat, "use_nodes", False) or not getattr(mat, "node_tree", None):
        return False

    orig_name = str(mat.get("_original_material_name", "")) if hasattr(mat, "get") else ""
    combined = f"{mat.name} {orig_name}".lower()

    if "outline" in combined:
        return False
    if "crystal" not in combined:
        return False

    if "linnea" in combined:
        return True
    if linnea_mesh_materials and mat in linnea_mesh_materials:
        return True
    return False


def _find_normal_map_color_socket(node_tree, shader_node=None):
    """Finds the Normal Map image texture Color output feeding the shader."""
    candidate_nodes = []
    if shader_node is not None:
        candidate_nodes.append(shader_node)
    for node in node_tree.nodes:
        if node.type == "GROUP" and node is not shader_node:
            candidate_nodes.append(node)

    for node in candidate_nodes:
        for sock_name in ("Normal Map", "Normal", "Normalmap"):
            sock = node.inputs.get(sock_name)
            if sock is not None and sock.is_linked:
                return sock.links[0].from_socket

    for node in node_tree.nodes:
        if node.type != "TEX_IMAGE":
            continue
        img_name = node.image.name.lower() if getattr(node, "image", None) else ""
        text = f"{node.name} {getattr(node, 'label', '')} {img_name}".lower()
        if "normal" in text and "outline" not in text:
            color_out = node.outputs.get("Color")
            if color_out is not None:
                return color_out
    return None


def apply_linnea_crystal_setup(mat) -> bool:
    """Wires Normal Map -> Separate XYZ (Z) -> Constant Color Ramp (0.5) -> Mix Shader (Transparent + Shader).

    Idempotent: returns False if already applied or required nodes are missing.
    """
    nt = getattr(mat, "node_tree", None)
    if not nt:
        return False

    out_node = next(
        (n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", False)),
        None,
    ) or next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out_node is None:
        return False

    surface_in = out_node.inputs.get("Surface")
    if surface_in is None:
        return False

    existing_mix = nt.nodes.get(MIX_SHADER_NODE_NAME)
    if existing_mix is not None and surface_in.is_linked and surface_in.links[0].from_node == existing_mix:
        return False

    shader_socket = surface_in.links[0].from_socket if surface_in.is_linked else None
    shader_node = shader_socket.node if shader_socket is not None else None

    if shader_socket is None:
        shader_node = next(
            (
                n for n in nt.nodes
                if n.type == "GROUP" and n.node_tree and (
                    "primotoon" in n.name.lower()
                    or "primotoon" in getattr(n, "label", "").lower()
                    or "gi body" in n.node_tree.name.lower()
                    or "genshin" in n.node_tree.name.lower()
                )
            ),
            None,
        )
        shader_socket = surface_shader_output(shader_node)
    if shader_socket is None:
        return False

    normal_color_socket = _find_normal_map_color_socket(nt, shader_node=shader_node)
    if normal_color_socket is None:
        return False

    base_x = shader_node.location.x if shader_node is not None else out_node.location.x - 900.0
    base_y = shader_node.location.y if shader_node is not None else out_node.location.y

    sep_xyz = nt.nodes.get(SEP_XYZ_NODE_NAME) or nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_xyz.name = SEP_XYZ_NODE_NAME
    sep_xyz.location = (base_x + 340.0, base_y - 260.0)

    color_ramp = nt.nodes.get(COLOR_RAMP_NODE_NAME) or nt.nodes.new("ShaderNodeValToRGB")
    color_ramp.name = COLOR_RAMP_NODE_NAME
    color_ramp.color_ramp.color_mode = "RGB"
    color_ramp.color_ramp.interpolation = "CONSTANT"
    while len(color_ramp.color_ramp.elements) > 2:
        color_ramp.color_ramp.elements.remove(color_ramp.color_ramp.elements[-1])
    color_ramp.color_ramp.elements[0].position = 0.0
    color_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    color_ramp.color_ramp.elements[1].position = 0.5
    color_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    color_ramp.location = (base_x + 540.0, base_y - 140.0)

    transp = nt.nodes.get(TRANSPARENT_NODE_NAME) or nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.name = TRANSPARENT_NODE_NAME
    transp.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    transp.location = (base_x + 580.0, base_y + 120.0)

    mix_shader = existing_mix or nt.nodes.new("ShaderNodeMixShader")
    mix_shader.name = MIX_SHADER_NODE_NAME
    mix_shader.location = (base_x + 860.0, base_y + 120.0)

    out_node.location = (
        max(out_node.location.x, mix_shader.location.x + 220.0),
        mix_shader.location.y,
    )

    nt.links.new(normal_color_socket, sep_xyz.inputs["Vector"])
    nt.links.new(sep_xyz.outputs["Z"], color_ramp.inputs["Fac"])
    nt.links.new(color_ramp.outputs["Color"], mix_shader.inputs[0])
    nt.links.new(transp.outputs["BSDF"], mix_shader.inputs[1])
    nt.links.new(shader_socket, mix_shader.inputs[2])

    for link in list(surface_in.links):
        nt.links.remove(link)
    nt.links.new(mix_shader.outputs["Shader"], surface_in)

    if not hasattr(mat, "surface_render_method") and getattr(mat, "blend_method", None) == "OPAQUE":
        try:
            mat.blend_method = "HASHED"
        except Exception:
            pass

    if hasattr(nt, "update_tag"):
        nt.update_tag()
    print(f"[LINNEA] Applied Crystal Normal-Z transparency setup to {mat.name}")
    return True


def _on_after_materials(ctx: CharacterSetupContext) -> None:
    linnea_mesh_materials = _collect_linnea_mesh_materials(ctx)
    for mat in list(bpy.data.materials):
        if _is_linnea_crystal_material(mat, linnea_mesh_materials=linnea_mesh_materials):
            apply_linnea_crystal_setup(mat)


LINNEA_PROFILE = register_profile(
    CharacterSetupProfile(
        id=LINNEA_PROFILE_ID,
        display_name="Linnea",
        aliases=("linnea",),
        game_types=(GameType.GENSHIN_IMPACT.name,),
        on_after_materials=_on_after_materials,
        on_finish_setup=_on_after_materials,
    )
)
