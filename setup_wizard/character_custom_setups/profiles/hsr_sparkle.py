"""Honkai: Star Rail — Sparkle (Hanabi) custom character profile.

Applies the custom translucent Glass and gradient Fluid shader setups
(from sparkle.blend) to Sparkle's goldfish-bowl materials (`Body_Glass` and `Body_Fluid`),
and removes outlines from pure Glass/Fluid meshes.
"""

import bpy

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


def _set_blended_settings(mat):
    if hasattr(mat, "surface_render_method"):
        try:
            mat.surface_render_method = "BLENDED"
        except Exception:
            pass
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "BLEND"
        except Exception:
            pass
    if hasattr(mat, "use_backface_culling"):
        try:
            mat.use_backface_culling = False
        except Exception:
            pass
    if hasattr(mat, "use_transparency_overlap"):
        try:
            mat.use_transparency_overlap = True
        except Exception:
            pass


def _get_or_create_output(nt):
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", False)), None)
    if out is None:
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (1267, 734)
    return out


def _apply_sparkle_glass_nodes(mat):
    if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return False
    nt = mat.node_tree
    _set_blended_settings(mat)
    out = _get_or_create_output(nt)

    rgb = nt.nodes.get("Sparkle_Glass_RGB") or nt.nodes.new("ShaderNodeRGB")
    rgb.name = "Sparkle_Glass_RGB"
    rgb.label = "Sparkle Glass Color"
    rgb.location = (661, 585)
    rgb.outputs[0].default_value = (0.398, 0.7414, 0.8481, 1.0)

    transp = nt.nodes.get("Sparkle_Glass_Transparent") or nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.name = "Sparkle_Glass_Transparent"
    transp.location = (753, 717)
    transp.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)

    mix = nt.nodes.get("Sparkle_Glass_Mix") or nt.nodes.new("ShaderNodeMixShader")
    mix.name = "Sparkle_Glass_Mix"
    mix.location = (1052, 710)
    mix.inputs[0].default_value = 0.1167

    for l in list(mix.inputs[1].links):
        nt.links.remove(l)
    for l in list(mix.inputs[2].links):
        nt.links.remove(l)
    for l in list(out.inputs["Surface"].links):
        nt.links.remove(l)

    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(rgb.outputs["Color"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return True


def _apply_sparkle_fluid_nodes(mat):
    if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return False
    nt = mat.node_tree
    _set_blended_settings(mat)
    out = _get_or_create_output(nt)

    tex_coord = nt.nodes.get("Sparkle_Fluid_TexCoord") or nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.name = "Sparkle_Fluid_TexCoord"
    tex_coord.location = (512, 316)

    mapping = nt.nodes.get("Sparkle_Fluid_Mapping") or nt.nodes.new("ShaderNodeMapping")
    mapping.name = "Sparkle_Fluid_Mapping"
    mapping.vector_type = "POINT"
    mapping.location = (692, 316)
    mapping.inputs["Location"].default_value = (0.0, 0.0, 0.0)
    mapping.inputs["Rotation"].default_value = (0.0, 1.5272, -1.9827)
    mapping.inputs["Scale"].default_value = (2.5, 1.0, 1.0)

    grad = nt.nodes.get("Sparkle_Fluid_Gradient") or nt.nodes.new("ShaderNodeTexGradient")
    grad.name = "Sparkle_Fluid_Gradient"
    grad.gradient_type = "LINEAR"
    grad.location = (872, 356)

    ramp = nt.nodes.get("Sparkle_Fluid_Ramp") or nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "Sparkle_Fluid_Ramp"
    ramp.location = (1080, 447)
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    while len(cr.elements) > 2:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr.elements[1].position = 0.25
    cr.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    rgb = nt.nodes.get("Sparkle_Fluid_Color") or nt.nodes.new("ShaderNodeRGB")
    rgb.name = "Sparkle_Fluid_Color"
    rgb.label = "Sparkle Fluid Color"
    rgb.location = (1077, 129)
    rgb.outputs[0].default_value = (0.0727, 0.3276, 0.6739, 1.0)

    transp = nt.nodes.get("Sparkle_Fluid_Transparent") or nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.name = "Sparkle_Fluid_Transparent"
    transp.location = (1031, 217)
    transp.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)

    mix = nt.nodes.get("Sparkle_Fluid_Mix") or nt.nodes.new("ShaderNodeMixShader")
    mix.name = "Sparkle_Fluid_Mix"
    mix.location = (1414, 368)

    for inp in (mapping.inputs["Vector"], grad.inputs["Vector"], ramp.inputs["Fac"], mix.inputs[0], mix.inputs[1], mix.inputs[2], out.inputs["Surface"]):
        for l in list(inp.links):
            nt.links.remove(l)

    nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs[0])
    nt.links.new(rgb.outputs["Color"], mix.inputs[1])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return True


def _apply_sparkle_glass_and_fluid(context=None, **_kwargs):
    glass_applied = 0
    fluid_applied = 0
    for mat in bpy.data.materials:
        if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        m_low = mat.name.lower()
        if "outline" in m_low:
            continue
        if "body_glass" in m_low or (m_low.endswith("glass") and "sparkle" in m_low):
            if _apply_sparkle_glass_nodes(mat):
                glass_applied += 1
        elif "body_fluid" in m_low or (m_low.endswith("fluid") and "sparkle" in m_low):
            if _apply_sparkle_fluid_nodes(mat):
                fluid_applied += 1

    # Remove Outlines modifiers from meshes that only hold Glass/Fluid materials
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.material_slots:
            continue
        mat_names = [s.material.name.lower() for s in obj.material_slots if s.material]
        if mat_names and all(("glass" in mn or "fluid" in mn) for mn in mat_names):
            for mod in list(obj.modifiers):
                if mod.type == "NODES" and "outline" in mod.name.lower():
                    try:
                        obj.modifiers.remove(mod)
                    except Exception:
                        pass

    if glass_applied or fluid_applied:
        print(f"[HSR Sparkle] Applied custom Glass ({glass_applied}) and Fluid ({fluid_applied}) shader nodes.")


SPARKLE_PROFILE = register_profile(
    CharacterSetupProfile(
        id="hsr_sparkle",
        display_name="Sparkle",
        aliases=("sparkle", "hanabi"),
        game_types=(GameType.HONKAI_STAR_RAIL.name,),
        on_after_materials=_apply_sparkle_glass_and_fluid,
        on_finish_setup=_apply_sparkle_glass_and_fluid,
    )
)
