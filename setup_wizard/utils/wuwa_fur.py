"""Wuthering Waves Fur Alpha shader node group and rest-pose attribute baker.

Ports the Unreal Engine WuWa fur alpha technique (tangent-angle grazing clip,
vertex-color base/card gating, UE OpacityMaskClipValue dither curve, and
base-surface proximity depth fade via ``wwfur_h`` / ``wwfur_t``) using standard
shader nodes and pure-Python ``BVHTree`` baking so it works identically across
Blender 4.1–5.3+ and Goo Engine 4.1–4.4 in both Viewport and Render.
"""

from collections import deque
import bpy
from mathutils.bvhtree import BVHTree


FUR_ALPHA_GROUP_NAME = "WW_FurAlpha"
FUR_ALPHA_NODE_NAME = "WuWa Fur Alpha"


def _add_math(nt, op, name, use_clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.name = name
    n.label = name
    n.use_clamp = use_clamp
    return n


def _add_vmath(nt, op, name):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    n.name = name
    n.label = name
    return n


def _add_mix_float(nt, name, clamp_factor=True, clamp_result=False):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = 'FLOAT'
    n.blend_type = 'MIX'
    n.name = name
    n.label = name
    n.clamp_factor = clamp_factor
    n.clamp_result = clamp_result
    return n


def _add_id_in_range(nt, links, id_sock, min_sock, max_sock, prefix):
    low_edge = _add_math(nt, 'SUBTRACT', f"{prefix} LowEdge")
    low_edge.inputs[1].default_value = 0.5
    links.new(min_sock, low_edge.inputs[0])

    high_edge = _add_math(nt, 'ADD', f"{prefix} HighEdge")
    high_edge.inputs[1].default_value = 0.5
    links.new(max_sock, high_edge.inputs[0])

    above = _add_math(nt, 'GREATER_THAN', f"{prefix} Above")
    links.new(id_sock, above.inputs[0])
    links.new(low_edge.outputs[0], above.inputs[1])

    below = _add_math(nt, 'LESS_THAN', f"{prefix} Below")
    links.new(id_sock, below.inputs[0])
    links.new(high_edge.outputs[0], below.inputs[1])

    in_range = _add_math(nt, 'MULTIPLY', f"{prefix} InRange")
    links.new(above.outputs[0], in_range.inputs[0])
    links.new(below.outputs[0], in_range.inputs[1])
    return in_range.outputs[0]


def get_or_create_wuwa_fur_alpha_group():
    """Return the shared ``WW_FurAlpha`` shader node group, creating it if needed."""
    existing = bpy.data.node_groups.get(FUR_ALPHA_GROUP_NAME)
    if existing is not None and existing.get("ww_fur_alpha_version") == 2:
        return existing

    if existing is not None:
        ng = existing
        ng.nodes.clear()
        for item in list(ng.interface.items_tree):
            ng.interface.remove(item)
    else:
        ng = bpy.data.node_groups.new(FUR_ALPHA_GROUP_NAME, "ShaderNodeTree")

    ng["ww_fur_alpha_version"] = 2

    # Interface sockets
    def add_in(name, stype='NodeSocketFloat', default=0.0):
        sock = ng.interface.new_socket(name=name, in_out='INPUT', socket_type=stype)
        if hasattr(sock, "default_value"):
            sock.default_value = default
        return sock

    ng.interface.new_socket(name="Opacity", in_out='OUTPUT', socket_type='NodeSocketFloat')

    add_in("Opacity In", 'NodeSocketFloat', 1.0)
    add_in("FurTex", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0))
    add_in("Vertex Color", 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0))
    add_in("Vertex Alpha", 'NodeSocketFloat', 1.0)
    add_in("RGID", 'NodeSocketColor', (0.0, 0.0, 0.0, 1.0))
    add_in("FTM Alpha", 'NodeSocketFloat', 0.0)
    add_in("UseFurry", 'NodeSocketFloat', 1.0)
    add_in("FurMaskUseID", 'NodeSocketFloat', 0.0)
    add_in("UseTangentClip", 'NodeSocketFloat', 0.0)
    add_in("UseTranslucent", 'NodeSocketFloat', 1.0)
    add_in("UseMainTexAlpha", 'NodeSocketFloat', 1.0)
    add_in("FurAlphaIntensity", 'NodeSocketFloat', 1.2)
    add_in("MIN", 'NodeSocketFloat', 0.0)
    add_in("MAX", 'NodeSocketFloat', 0.6)
    add_in("FurRangeStep", 'NodeSocketFloat', 0.0)
    add_in("FurRangeStepOffset", 'NodeSocketFloat', 0.0)
    add_in("FurBlendUseVertexRFade", 'NodeSocketFloat', 0.0)
    add_in("UseVertexAMask", 'NodeSocketFloat', 0.0)
    add_in("FurClusterMin", 'NodeSocketFloat', 0.0)
    add_in("FurClusterMax", 'NodeSocketFloat', 0.0)
    add_in("SkinMin", 'NodeSocketFloat', 5.0)
    add_in("SkinMax", 'NodeSocketFloat', 5.0)
    add_in("FurParallaxMin", 'NodeSocketFloat', 4.0)
    add_in("FurParallaxMax", 'NodeSocketFloat', 4.0)
    add_in("OpacityMaskClipValue", 'NodeSocketFloat', 0.3333)
    add_in("TranslucentDitherVaule", 'NodeSocketFloat', 0.0)
    add_in("FurBlendIntensity", 'NodeSocketFloat', 1.0)
    add_in("Unit Scale", 'NodeSocketFloat', 0.01)
    add_in("RootFadeEnd", 'NodeSocketFloat', 0.3)
    add_in("RootFadeStrength", 'NodeSocketFloat', 0.0)

    links = ng.links
    gin = ng.nodes.new("NodeGroupInput")
    gin.location = (-1600, 0)
    gout = ng.nodes.new("NodeGroupOutput")
    gout.location = (1600, 0)

    # Geometry & Attributes
    geom = ng.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1400, 400)

    attr_h = ng.nodes.new("ShaderNodeAttribute")
    attr_h.attribute_name = "wwfur_h"
    attr_h.name = "Attr wwfur_h"
    attr_h.location = (-1400, -150)

    attr_t = ng.nodes.new("ShaderNodeAttribute")
    attr_t.attribute_name = "wwfur_t"
    attr_t.name = "Attr wwfur_t"
    attr_t.location = (-1400, -320)

    sep_fur = ng.nodes.new("ShaderNodeSeparateColor")
    sep_fur.mode = 'RGB'
    sep_fur.name = "Sep FurTex"
    sep_fur.location = (-1200, 600)
    links.new(gin.outputs["FurTex"], sep_fur.inputs["Color"])

    # Frame A: |N·V| and |Ng·V|
    n_dot_v = _add_vmath(ng, 'DOT_PRODUCT', "N·V")
    links.new(geom.outputs["Normal"], n_dot_v.inputs[0])
    links.new(geom.outputs["Incoming"], n_dot_v.inputs[1])

    abs_nv = _add_math(ng, 'ABSOLUTE', "|N·V|")
    links.new(n_dot_v.outputs["Value"], abs_nv.inputs[0])

    ng_dot_v = _add_vmath(ng, 'DOT_PRODUCT', "Ng·V")
    links.new(geom.outputs["True Normal"], ng_dot_v.inputs[0])
    links.new(geom.outputs["Incoming"], ng_dot_v.inputs[1])

    abs_ngv = _add_math(ng, 'ABSOLUTE', "|Ng·V|")
    links.new(ng_dot_v.outputs["Value"], abs_ngv.inputs[0])

    # Frame B: Vertex color R Fade & A Scaled
    sep_vc = ng.nodes.new("ShaderNodeSeparateColor")
    sep_vc.mode = 'RGB'
    sep_vc.name = "Split VC"
    links.new(gin.outputs["Vertex Color"], sep_vc.inputs["Color"])

    r_minus_1 = _add_math(ng, 'SUBTRACT', "R - 1")
    r_minus_1.inputs[1].default_value = 1.0
    links.new(sep_vc.outputs["Red"], r_minus_1.inputs[0])

    r_fade = _add_math(ng, 'MULTIPLY_ADD', "R Fade")
    r_fade.inputs[2].default_value = 1.0
    links.new(r_minus_1.outputs[0], r_fade.inputs[0])
    links.new(gin.outputs["FurBlendUseVertexRFade"], r_fade.inputs[1])

    a_minus_1 = _add_math(ng, 'SUBTRACT', "A - 1")
    a_minus_1.inputs[1].default_value = 1.0
    links.new(gin.outputs["Vertex Alpha"], a_minus_1.inputs[0])

    a_scaled = _add_math(ng, 'MULTIPLY_ADD', "A Scaled")
    a_scaled.inputs[2].default_value = 1.0
    links.new(a_minus_1.outputs[0], a_scaled.inputs[0])
    links.new(gin.outputs["UseVertexAMask"], a_scaled.inputs[1])

    # Frame C: Rim
    rim_ramp = _add_math(ng, 'MULTIPLY_ADD', "Rim Ramp", use_clamp=True)
    links.new(abs_nv.outputs[0], rim_ramp.inputs[0])
    links.new(gin.outputs["FurRangeStep"], rim_ramp.inputs[1])
    links.new(gin.outputs["FurRangeStepOffset"], rim_ramp.inputs[2])

    rim_x_r = _add_math(ng, 'MULTIPLY', "Rim x R'")
    links.new(rim_ramp.outputs[0], rim_x_r.inputs[0])
    links.new(r_fade.outputs[0], rim_x_r.inputs[1])

    rim = _add_math(ng, 'SUBTRACT', "Rim")
    rim.inputs[0].default_value = 1.0
    links.new(rim_x_r.outputs[0], rim.inputs[1])

    # Frame D: Tangent Clip (smoothstep on |Ng·V| from MIN to MAX)
    clip_curve = ng.nodes.new("ShaderNodeMapRange")
    clip_curve.name = "Clip Curve"
    clip_curve.interpolation_type = 'SMOOTHSTEP'
    clip_curve.clamp = False
    clip_curve.inputs[3].default_value = 0.0
    clip_curve.inputs[4].default_value = 1.0
    links.new(abs_ngv.outputs[0], clip_curve.inputs[0])
    links.new(gin.outputs["MIN"], clip_curve.inputs[1])
    links.new(gin.outputs["MAX"], clip_curve.inputs[2])

    curve_minus_1 = _add_math(ng, 'SUBTRACT', "Curve - 1")
    curve_minus_1.inputs[1].default_value = 1.0
    links.new(clip_curve.outputs[0], curve_minus_1.inputs[0])

    clip_x_r = _add_math(ng, 'MULTIPLY_ADD', "Clip x R'")
    clip_x_r.inputs[2].default_value = 1.0
    links.new(curve_minus_1.outputs[0], clip_x_r.inputs[0])
    links.new(r_fade.outputs[0], clip_x_r.inputs[1])

    t_minus_1 = _add_math(ng, 'SUBTRACT', "T' - 1")
    t_minus_1.inputs[1].default_value = 1.0
    links.new(clip_x_r.outputs[0], t_minus_1.inputs[0])

    clip_switch = _add_math(ng, 'MULTIPLY_ADD', "Clip Switch")
    clip_switch.inputs[2].default_value = 1.0
    links.new(t_minus_1.outputs[0], clip_switch.inputs[0])
    links.new(gin.outputs["UseTangentClip"], clip_switch.inputs[1])

    # Frame E: Density * Rim * Clip
    density = _add_math(ng, 'MULTIPLY', "Density")
    links.new(sep_fur.outputs["Red"], density.inputs[0])
    links.new(gin.outputs["FurAlphaIntensity"], density.inputs[1])

    x_rim = _add_math(ng, 'MULTIPLY', "x Rim")
    links.new(density.outputs[0], x_rim.inputs[0])
    links.new(rim.outputs[0], x_rim.inputs[1])

    x_clip = _add_math(ng, 'MULTIPLY', "x Clip")
    links.new(x_rim.outputs[0], x_clip.inputs[0])
    links.new(clip_switch.outputs[0], x_clip.inputs[1])

    a_val = _add_math(ng, 'SUBTRACT', "a")
    a_val.inputs[1].default_value = 0.5
    links.new(x_clip.outputs[0], a_val.inputs[0])

    # Frame F: VC Gate vs Region ID Gate
    a_above = _add_math(ng, 'GREATER_THAN', "A Above")
    a_above.inputs[1].default_value = 0.25
    links.new(a_scaled.outputs[0], a_above.inputs[0])

    vc_gate = _add_math(ng, 'SUBTRACT', "VC Gate")
    vc_gate.inputs[0].default_value = 1.0
    links.new(a_above.outputs[0], vc_gate.inputs[1])

    # Compute Region ID from RGID.R + FTM.Alpha (WuWa nibble packing)
    sep_rgid = ng.nodes.new("ShaderNodeSeparateColor")
    sep_rgid.mode = 'RGB'
    sep_rgid.name = "Split RGID"
    links.new(gin.outputs["RGID"], sep_rgid.inputs["Color"])

    rgid_255 = _add_math(ng, 'MULTIPLY', "RGID x 255.5")
    rgid_255.inputs[1].default_value = 255.5
    links.new(sep_rgid.outputs["Red"], rgid_255.inputs[0])

    rgid_byte = _add_math(ng, 'FLOOR', "RGID byte")
    links.new(rgid_255.outputs[0], rgid_byte.inputs[0])

    rgid_lo = _add_math(ng, 'FLOORED_MODULO', "RGID lo")
    rgid_lo.inputs[1].default_value = 16.0
    links.new(rgid_byte.outputs[0], rgid_lo.inputs[0])

    rgid_div = _add_math(ng, 'DIVIDE', "RGID / 16")
    rgid_div.inputs[1].default_value = 16.0
    links.new(rgid_byte.outputs[0], rgid_div.inputs[0])

    rgid_hi = _add_math(ng, 'FLOOR', "RGID hi")
    links.new(rgid_div.outputs[0], rgid_hi.inputs[0])

    hi_active = _add_math(ng, 'GREATER_THAN', "hiActive")
    hi_active.inputs[1].default_value = 0.5
    links.new(rgid_hi.outputs[0], hi_active.inputs[0])

    ftm_pick = _add_math(ng, 'GREATER_THAN', "FTM pick")
    ftm_pick.inputs[1].default_value = 0.5
    links.new(gin.outputs["FTM Alpha"], ftm_pick.inputs[0])

    pick_hi = _add_math(ng, 'MULTIPLY', "pick x hiActive")
    links.new(ftm_pick.outputs[0], pick_hi.inputs[0])
    links.new(hi_active.outputs[0], pick_hi.inputs[1])

    hi_minus_lo = _add_math(ng, 'SUBTRACT', "hi - lo")
    links.new(rgid_hi.outputs[0], hi_minus_lo.inputs[0])
    links.new(rgid_lo.outputs[0], hi_minus_lo.inputs[1])

    region_id = _add_math(ng, 'MULTIPLY_ADD', "Region ID")
    links.new(pick_hi.outputs[0], region_id.inputs[0])
    links.new(hi_minus_lo.outputs[0], region_id.inputs[1])
    links.new(rgid_lo.outputs[0], region_id.inputs[2])

    in_fur = _add_id_in_range(ng, links, region_id.outputs[0], gin.outputs["FurClusterMin"], gin.outputs["FurClusterMax"], "InFur")
    in_skin = _add_id_in_range(ng, links, region_id.outputs[0], gin.outputs["SkinMin"], gin.outputs["SkinMax"], "InSkin")
    in_parallax = _add_id_in_range(ng, links, region_id.outputs[0], gin.outputs["FurParallaxMin"], gin.outputs["FurParallaxMax"], "InParallax")

    fur_minus_skin = _add_math(ng, 'SUBTRACT', "Fur - Skin")
    links.new(in_fur, fur_minus_skin.inputs[0])
    links.new(in_skin, fur_minus_skin.inputs[1])

    id_gate = _add_math(ng, 'SUBTRACT', "ID Gate", use_clamp=True)
    links.new(fur_minus_skin.outputs[0], id_gate.inputs[0])
    links.new(in_parallax, id_gate.inputs[1])

    gate_select = _add_mix_float(ng, "Gate Select", clamp_factor=True)
    links.new(gin.outputs["FurMaskUseID"], gate_select.inputs[0])
    links.new(vc_gate.outputs[0], gate_select.inputs[2])
    links.new(id_gate.outputs[0], gate_select.inputs[3])

    # Frame G: Legacy alpha (UseMainTexAlpha == 0)
    x_minus_c = _add_math(ng, 'SUBTRACT', "x - c")
    links.new(x_clip.outputs[0], x_minus_c.inputs[0])
    links.new(gin.outputs["OpacityMaskClipValue"], x_minus_c.inputs[1])

    plus_third = _add_math(ng, 'ADD', "+ 1/3")
    plus_third.inputs[1].default_value = 1.0 / 3.0
    links.new(x_minus_c.outputs[0], plus_third.inputs[0])

    alpha_legacy = _add_math(ng, 'MULTIPLY', "alpha Legacy", use_clamp=True)
    alpha_legacy.inputs[1].default_value = 1.2
    links.new(plus_third.outputs[0], alpha_legacy.inputs[0])

    # Frame H1: Shared dither alpha (UseTranslucent == 1 & UseMainTexAlpha == 1)
    one_minus_p = _add_math(ng, 'SUBTRACT', "1 - P")
    one_minus_p.inputs[0].default_value = 1.0
    links.new(gin.outputs["TranslucentDitherVaule"], one_minus_p.inputs[1])

    b_prime = _add_math(ng, 'MULTIPLY_ADD', "B'")
    links.new(gin.outputs["Opacity In"], b_prime.inputs[0])
    links.new(one_minus_p.outputs[0], b_prime.inputs[1])
    links.new(gin.outputs["TranslucentDitherVaule"], b_prime.inputs[2])

    b_val = _add_math(ng, 'SUBTRACT', "b")
    b_val.inputs[1].default_value = 0.5
    links.new(b_prime.outputs[0], b_val.inputs[0])

    a_plus_b = _add_math(ng, 'ADD', "a + b")
    links.new(a_val.outputs[0], a_plus_b.inputs[0])
    links.new(b_val.outputs[0], a_plus_b.inputs[1])

    a_minus_b = _add_math(ng, 'SUBTRACT', "a - b")
    links.new(a_val.outputs[0], a_minus_b.inputs[0])
    links.new(b_val.outputs[0], a_minus_b.inputs[1])

    a_minus_b_sq = _add_math(ng, 'MULTIPLY', "(a - b)^2")
    links.new(a_minus_b.outputs[0], a_minus_b_sq.inputs[0])
    links.new(a_minus_b.outputs[0], a_minus_b_sq.inputs[1])

    disc = _add_math(ng, 'MULTIPLY_ADD', "Discriminant")
    disc.inputs[1].default_value = 4.0
    links.new(gin.outputs["OpacityMaskClipValue"], disc.inputs[0])
    links.new(a_minus_b_sq.outputs[0], disc.inputs[2])

    root = _add_math(ng, 'SQRT', "Root")
    links.new(disc.outputs[0], root.inputs[0])

    root_sub = _add_math(ng, 'SUBTRACT', "Root - (a + b)")
    links.new(root.outputs[0], root_sub.inputs[0])
    links.new(a_plus_b.outputs[0], root_sub.inputs[1])

    d1 = _add_math(ng, 'MULTIPLY', "d1")
    d1.inputs[1].default_value = 0.5
    links.new(root_sub.outputs[0], d1.inputs[0])

    d1_plus_b = _add_math(ng, 'ADD', "d1 + b")
    links.new(d1.outputs[0], d1_plus_b.inputs[0])
    links.new(b_val.outputs[0], d1_plus_b.inputs[1])

    overflow = _add_math(ng, 'GREATER_THAN', "Overflow")
    overflow.inputs[1].default_value = 1.0
    links.new(d1_plus_b.outputs[0], overflow.inputs[0])

    c_minus_a = _add_math(ng, 'SUBTRACT', "c - a")
    links.new(gin.outputs["OpacityMaskClipValue"], c_minus_a.inputs[0])
    links.new(a_val.outputs[0], c_minus_a.inputs[1])

    d_star = _add_mix_float(ng, "d*", clamp_factor=True)
    links.new(overflow.outputs[0], d_star.inputs[0])
    links.new(d1.outputs[0], d_star.inputs[2])
    links.new(c_minus_a.outputs[0], d_star.inputs[3])

    five_sixth = _add_math(ng, 'SUBTRACT', "5/6 - d*")
    five_sixth.inputs[0].default_value = 5.0 / 6.0
    links.new(d_star.outputs[0], five_sixth.inputs[1])

    alpha_fur_shared = _add_math(ng, 'MULTIPLY', "alpha Fur Shared", use_clamp=True)
    alpha_fur_shared.inputs[1].default_value = 1.2
    links.new(five_sixth.outputs[0], alpha_fur_shared.inputs[0])

    # Frame H2: Separate alpha (UseTranslucent == 0 & UseMainTexAlpha == 1)
    clamp_o = ng.nodes.new("ShaderNodeClamp")
    clamp_o.name = "O"
    clamp_o.inputs["Min"].default_value = 0.0
    clamp_o.inputs["Max"].default_value = 1.0
    links.new(gin.outputs["Opacity In"], clamp_o.inputs["Value"])

    o_safe = _add_math(ng, 'MAXIMUM', "O Safe")
    o_safe.inputs[1].default_value = 0.0001
    links.new(clamp_o.outputs["Result"], o_safe.inputs[0])

    c_over_o = _add_math(ng, 'DIVIDE', "c / O")
    links.new(gin.outputs["OpacityMaskClipValue"], c_over_o.inputs[0])
    links.new(o_safe.outputs[0], c_over_o.inputs[1])

    x_sub_co = _add_math(ng, 'SUBTRACT', "x - c/O")
    links.new(x_clip.outputs[0], x_sub_co.inputs[0])
    links.new(c_over_o.outputs[0], x_sub_co.inputs[1])

    plus_third_o = _add_math(ng, 'ADD', "+ 1/3 (O)")
    plus_third_o.inputs[1].default_value = 1.0 / 3.0
    links.new(x_sub_co.outputs[0], plus_third_o.inputs[0])

    alpha_fur_sep = _add_math(ng, 'MULTIPLY', "alpha Fur Separate", use_clamp=True)
    alpha_fur_sep.inputs[1].default_value = 1.2
    links.new(plus_third_o.outputs[0], alpha_fur_sep.inputs[0])

    alpha_base_sep = _add_math(ng, 'GREATER_THAN', "alpha Base Separate")
    links.new(clamp_o.outputs["Result"], alpha_base_sep.inputs[0])
    links.new(gin.outputs["OpacityMaskClipValue"], alpha_base_sep.inputs[1])

    # Frame I: Select Fur alpha & Base alpha
    fur_k1 = _add_mix_float(ng, "Fur K1", clamp_factor=True)
    links.new(gin.outputs["UseTranslucent"], fur_k1.inputs[0])
    links.new(alpha_fur_sep.outputs[0], fur_k1.inputs[2])
    links.new(alpha_fur_shared.outputs[0], fur_k1.inputs[3])

    fur_alpha = _add_mix_float(ng, "Fur alpha", clamp_factor=True)
    links.new(gin.outputs["UseMainTexAlpha"], fur_alpha.inputs[0])
    links.new(alpha_legacy.outputs[0], fur_alpha.inputs[2])
    links.new(fur_k1.outputs[0], fur_alpha.inputs[3])

    base_k1 = _add_mix_float(ng, "Base K1", clamp_factor=True)
    links.new(gin.outputs["UseTranslucent"], base_k1.inputs[0])
    links.new(alpha_base_sep.outputs[0], base_k1.inputs[2])
    links.new(gin.outputs["Opacity In"], base_k1.inputs[3])

    base_alpha = _add_mix_float(ng, "Base alpha", clamp_factor=True)
    links.new(gin.outputs["UseMainTexAlpha"], base_alpha.inputs[0])
    base_alpha.inputs[2].default_value = 1.0
    links.new(base_k1.outputs[0], base_alpha.inputs[3])

    # Frame J1: Depth fade from base surface using wwfur_h
    h_valid = _add_math(ng, 'GREATER_THAN', "H Valid")
    h_valid.inputs[1].default_value = 0.5
    links.new(attr_h.outputs["Fac"], h_valid.inputs[0])

    h_val = _add_math(ng, 'SUBTRACT', "h")
    h_val.inputs[1].default_value = 1.0
    links.new(attr_h.outputs["Fac"], h_val.inputs[0])

    nv_safe = _add_math(ng, 'MAXIMUM', "NV Safe")
    nv_safe.inputs[1].default_value = 0.05
    links.new(abs_nv.outputs[0], nv_safe.inputs[0])

    gap = _add_math(ng, 'DIVIDE', "Gap")
    links.new(h_val.outputs[0], gap.inputs[0])
    links.new(nv_safe.outputs[0], gap.inputs[1])

    push_range = _add_math(ng, 'MULTIPLY', "Push Range")
    links.new(gin.outputs["FurBlendIntensity"], push_range.inputs[0])
    links.new(r_fade.outputs[0], push_range.inputs[1])

    push_range_mesh = _add_math(ng, 'MULTIPLY', "Push Range Mesh")
    links.new(push_range.outputs[0], push_range_mesh.inputs[0])
    links.new(gin.outputs["Unit Scale"], push_range_mesh.inputs[1])

    range_on = _add_math(ng, 'GREATER_THAN', "Range On")
    range_on.inputs[1].default_value = 0.0
    links.new(push_range_mesh.outputs[0], range_on.inputs[0])

    range_safe = _add_math(ng, 'MAXIMUM', "Range Safe")
    range_safe.inputs[1].default_value = 1e-6
    links.new(push_range_mesh.outputs[0], range_safe.inputs[0])

    gap_over_range = _add_math(ng, 'DIVIDE', "Gap / Range")
    links.new(gap.outputs[0], gap_over_range.inputs[0])
    links.new(range_safe.outputs[0], gap_over_range.inputs[1])

    loss_raw = _add_math(ng, 'MULTIPLY_ADD', "Loss Raw", use_clamp=True)
    loss_raw.inputs[1].default_value = -1.2
    loss_raw.inputs[2].default_value = 1.0
    links.new(gap_over_range.outputs[0], loss_raw.inputs[0])

    loss_on = _add_math(ng, 'MULTIPLY', "Loss On")
    links.new(range_on.outputs[0], loss_on.inputs[0])
    links.new(h_valid.outputs[0], loss_on.inputs[1])

    loss = _add_math(ng, 'MULTIPLY', "Loss")
    links.new(loss_raw.outputs[0], loss.inputs[0])
    links.new(loss_on.outputs[0], loss.inputs[1])

    depth_faded = _add_math(ng, 'SUBTRACT', "Depth Faded", use_clamp=True)
    links.new(fur_alpha.outputs[0], depth_faded.inputs[0])
    links.new(loss.outputs[0], depth_faded.inputs[1])

    # Frame J2: Root fade using wwfur_t
    t_valid = _add_math(ng, 'GREATER_THAN', "T Valid")
    t_valid.inputs[1].default_value = 0.5
    links.new(attr_t.outputs["Fac"], t_valid.inputs[0])

    t_val = _add_math(ng, 'SUBTRACT', "t")
    t_val.inputs[1].default_value = 1.0
    links.new(attr_t.outputs["Fac"], t_val.inputs[0])

    root_ramp = ng.nodes.new("ShaderNodeMapRange")
    root_ramp.name = "Root Ramp"
    root_ramp.interpolation_type = 'SMOOTHSTEP'
    root_ramp.clamp = False
    root_ramp.inputs[1].default_value = 0.0
    root_ramp.inputs[3].default_value = 0.0
    root_ramp.inputs[4].default_value = 1.0
    links.new(t_val.outputs[0], root_ramp.inputs[0])
    links.new(gin.outputs["RootFadeEnd"], root_ramp.inputs[2])

    ramp_sub_1 = _add_math(ng, 'SUBTRACT', "Ramp - 1")
    ramp_sub_1.inputs[1].default_value = 1.0
    links.new(root_ramp.outputs[0], ramp_sub_1.inputs[0])

    strength_on = _add_math(ng, 'MULTIPLY', "Strength On")
    links.new(gin.outputs["RootFadeStrength"], strength_on.inputs[0])
    links.new(t_valid.outputs[0], strength_on.inputs[1])

    root_mask = _add_math(ng, 'MULTIPLY_ADD', "Root Mask")
    root_mask.inputs[2].default_value = 1.0
    links.new(ramp_sub_1.outputs[0], root_mask.inputs[0])
    links.new(strength_on.outputs[0], root_mask.inputs[1])

    fur_alpha_faded = _add_math(ng, 'MULTIPLY', "Fur alpha Faded")
    links.new(depth_faded.outputs[0], fur_alpha_faded.inputs[0])
    links.new(root_mask.outputs[0], fur_alpha_faded.inputs[1])

    # Frame K: Game alpha & Final Output
    game_alpha = _add_mix_float(ng, "Game alpha", clamp_factor=True)
    links.new(gate_select.outputs[0], game_alpha.inputs[0])
    links.new(base_alpha.outputs[0], game_alpha.inputs[2])
    links.new(fur_alpha_faded.outputs[0], game_alpha.inputs[3])

    out_mix = _add_mix_float(ng, "Output", clamp_factor=True)
    links.new(gin.outputs["UseFurry"], out_mix.inputs[0])
    links.new(gin.outputs["Opacity In"], out_mix.inputs[2])
    links.new(game_alpha.outputs[0], out_mix.inputs[3])

    links.new(out_mix.outputs[0], gout.inputs["Opacity"])
    return ng


def bake_wuwa_fur_attributes(mesh_obj, fur_mat, use_vertex_a_mask=1.0, fur_mask_use_id=False):
    """Bake rest-pose ``wwfur_h`` (distance to base surface + 1) and ``wwfur_t``
    (per-island UV2.y root-to-tip 0..1 + 1) onto ``mesh_obj`` for fur-card vertices.
    """
    me = mesh_obj.data
    if not me or not me.polygons:
        return False

    mat_indices = {
        idx for idx, m in enumerate(me.materials) if m == fur_mat
    }
    if not mat_indices:
        return False

    col_attr = (
        me.color_attributes.get("COL0")
        or (me.color_attributes[0] if len(me.color_attributes) > 0 else None)
    )

    fur_face_indices = []
    base_polys = []

    for poly in me.polygons:
        if poly.material_index not in mat_indices:
            base_polys.append(tuple(poly.vertices))
            continue

        is_fur_card_face = True
        if not fur_mask_use_id and col_attr is not None and use_vertex_a_mask > 0.0:
            if col_attr.domain == 'CORNER':
                for li in poly.loop_indices:
                    a_val = col_attr.data[li].color[3]
                    a_scaled = 1.0 + (a_val - 1.0) * use_vertex_a_mask
                    if a_scaled > 0.25:
                        is_fur_card_face = False
                        break
            else:
                for vi in poly.vertices:
                    a_val = col_attr.data[vi].color[3]
                    a_scaled = 1.0 + (a_val - 1.0) * use_vertex_a_mask
                    if a_scaled > 0.25:
                        is_fur_card_face = False
                        break

        if is_fur_card_face:
            fur_face_indices.append(poly.index)
        else:
            base_polys.append(tuple(poly.vertices))

    if not fur_face_indices or not base_polys:
        return False

    verts_co = [v.co for v in me.vertices]
    bvh = BVHTree.FromPolygons(verts_co, base_polys)

    fur_verts = set()
    adj = {}
    for pi in fur_face_indices:
        pverts = me.polygons[pi].vertices
        n = len(pverts)
        for i in range(n):
            v0 = pverts[i]
            v1 = pverts[(i + 1) % n]
            fur_verts.add(v0)
            adj.setdefault(v0, set()).add(v1)
            adj.setdefault(v1, set()).add(v0)

    n_verts = len(me.vertices)
    h_vals = [0.0] * n_verts
    for vi in fur_verts:
        _, _, _, dist = bvh.find_nearest(verts_co[vi])
        h_vals[vi] = (dist if dist is not None else 0.0) + 1.0

    # Compute wwfur_t per connected fur-card island from UV2.y
    t_vals = [0.0] * n_verts
    uv2 = me.uv_layers.get("UV2") or (me.uv_layers[2] if len(me.uv_layers) > 2 else None)
    if uv2 is not None:
        uv_sum = {}
        uv_cnt = {}
        for pi in fur_face_indices:
            poly = me.polygons[pi]
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                uv_sum[vi] = uv_sum.get(vi, 0.0) + uv2.data[li].uv[1]
                uv_cnt[vi] = uv_cnt.get(vi, 0) + 1
        uv_y = {vi: uv_sum[vi] / uv_cnt[vi] for vi in uv_sum}

        visited = set()
        for start in fur_verts:
            if start in visited:
                continue
            island = []
            q = deque([start])
            visited.add(start)
            while q:
                cur = q.popleft()
                island.append(cur)
                for nb in adj.get(cur, ()):
                    if nb not in visited:
                        visited.add(nb)
                        q.append(nb)
            ys = [uv_y[vi] for vi in island if vi in uv_y]
            if not ys:
                continue
            vmin = min(ys)
            span = max(max(ys) - vmin, 1e-6)
            for vi in island:
                if vi in uv_y:
                    t_vals[vi] = (uv_y[vi] - vmin) / span + 1.0

    for attr_name, values in (("wwfur_h", h_vals), ("wwfur_t", t_vals)):
        attr = me.attributes.get(attr_name)
        if attr is not None and (attr.domain != 'POINT' or attr.data_type != 'FLOAT'):
            me.attributes.remove(attr)
            attr = None
        if attr is None:
            attr = me.attributes.new(name=attr_name, type='FLOAT', domain='POINT')
        attr.data.foreach_set("value", values)

    return True


def setup_wuwa_fur_material(mat, fur_img, mat_json_info=None, target_meshes=None):
    """Configure a WuWa Fur material with ``WW_FurAlpha`` and baked depth attributes."""
    if not mat or not mat.use_nodes or not mat.node_tree:
        return False

    nt = mat.node_tree
    alpha_node = None
    for node in nt.nodes:
        if (
            (node.type == 'GROUP' and node.node_tree and "alpha transparency" in node.node_tree.name.lower())
            or "alpha transparency" in node.name.lower()
        ):
            node.mute = False
            alpha_node = node
            break

    if alpha_node is None:
        return False

    mat["ww_no_outline"] = True
    mat["ww_keep_dithered"] = True
    mat["ww_is_alpha_material"] = True
    mat.use_backface_culling = False

    if hasattr(mat, "surface_render_method"):
        try:
            mat.surface_render_method = 'DITHERED'
        except Exception:
            pass
    if hasattr(mat, "use_transparent_shadow"):
        try:
            mat.use_transparent_shadow = True
        except Exception:
            pass
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'HASHED'
        except Exception:
            pass
    if hasattr(mat, "shadow_method"):
        try:
            mat.shadow_method = 'NONE'
        except Exception:
            pass

    for node in nt.nodes:
        if node.type == 'GROUP' and (
            (node.node_tree and "texture converter" in node.node_tree.name.lower())
            or "texture converter" in node.name.lower()
        ):
            sock = node.inputs.get("RGID Threshold")
            if sock is not None:
                sock.default_value = 0.5

    if fur_img is not None:
        try:
            fur_img.colorspace_settings.name = 'Non-Color'
            fur_img.alpha_mode = 'STRAIGHT'
        except Exception:
            pass

    uv_node = nt.nodes.get("WuWa Fur UV2") or nt.nodes.get("Denia Fur UV2")
    if uv_node is None:
        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.name = "WuWa Fur UV2"
        uv_node.location = (1000.0, 420.0)
    uv_node.uv_map = "UV2"

    tex_node = nt.nodes.get("WuWa Fur Mask") or nt.nodes.get("Denia Fur Mask")
    if tex_node is None:
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.name = "WuWa Fur Mask"
        tex_node.location = (1220.0, 420.0)
    if fur_img is not None:
        tex_node.image = fur_img

    nt.links.new(uv_node.outputs["UV"], tex_node.inputs["Vector"])

    # Remove obsolete legacy fur helper nodes if present
    for old_n_name in ("WuWa Fur VertexAlpha", "WuWa Fur SolidMask", "WuWa Fur AlphaCombine"):
        old_n = nt.nodes.get(old_n_name)
        if old_n is not None:
            nt.nodes.remove(old_n)

    # Create or reuse WW_FurAlpha node
    fur_group = get_or_create_wuwa_fur_alpha_group()
    fur_node = nt.nodes.get(FUR_ALPHA_NODE_NAME)
    if fur_node is None or fur_node.type != 'GROUP':
        if fur_node is not None:
            nt.nodes.remove(fur_node)
        fur_node = nt.nodes.new("ShaderNodeGroup")
        fur_node.name = FUR_ALPHA_NODE_NAME
        fur_node.label = FUR_ALPHA_NODE_NAME
        fur_node.location = (1520.0, 420.0)
    fur_node.node_tree = fur_group

    # Resolve target meshes first so we know the exact vertex color attribute name
    if target_meshes is None:
        scene = getattr(bpy.context, "scene", None)
        objs = scene.objects if scene else ()
        target_meshes = [
            o for o in objs
            if o.type == 'MESH' and o.data and any(m == mat for m in o.data.materials)
        ]

    col_attr_name = "Col"
    for mesh_obj in target_meshes:
        cas = getattr(mesh_obj.data, "color_attributes", None)
        if cas and len(cas) > 0:
            found = cas.get("COL0") or cas.get("Col") or cas[0]
            col_attr_name = found.name
            break

    vc_node = nt.nodes.get("WuWa Fur VertexColor")
    if vc_node is None or vc_node.type != 'ATTRIBUTE':
        if vc_node is not None:
            nt.nodes.remove(vc_node)
        vc_node = nt.nodes.new("ShaderNodeAttribute")
        vc_node.name = "WuWa Fur VertexColor"
        vc_node.label = "WuWa Fur VertexColor"
        vc_node.location = (1220.0, 220.0)
    vc_node.attribute_name = col_attr_name

    # Link FurTex, Vertex Color/Alpha, RGID, FTM Alpha.
    # NOTE: Leave "Opacity In" at 1.0 (do NOT link Base Color.Alpha — in WuWa
    # _D textures, Alpha stores shadow/AO masks ~0.0-0.45, not opacity).
    nt.links.new(tex_node.outputs["Color"], fur_node.inputs["FurTex"])
    nt.links.new(vc_node.outputs["Color"], fur_node.inputs["Vertex Color"])
    nt.links.new(vc_node.outputs["Alpha"], fur_node.inputs["Vertex Alpha"])

    rgid_node = nt.nodes.get("RGID") or nt.nodes.get("Texture_RGID")
    if rgid_node is not None and "Color" in rgid_node.outputs:
        nt.links.new(rgid_node.outputs["Color"], fur_node.inputs["RGID"])

    ftm_node = nt.nodes.get("FTM") or nt.nodes.get("Texture_FTM")
    if ftm_node is not None and "Alpha" in ftm_node.outputs:
        nt.links.new(ftm_node.outputs["Alpha"], fur_node.inputs["FTM Alpha"])

    # Apply JSON parameters (with sensible defaults matching WuWa fur shader)
    info = mat_json_info or {}
    switches = info.get("switches", {})
    scalars = info.get("scalars", {})

    def _sw(key, default):
        return 1.0 if bool(switches.get(key, default)) else 0.0

    def _sc(key, default):
        val = scalars.get(key, default)
        try:
            return float(val)
        except (TypeError, ValueError):
            return float(default)

    use_vertex_a_mask = _sc("UseVertexAMask", 0.0)
    fur_mask_use_id = bool(switches.get("FurMaskUseID", False))
    clip_val = float(info.get("opacity_mask_clip_value", 0.3333))

    params = {
        "UseFurry": 1.0,
        "FurMaskUseID": 1.0 if fur_mask_use_id else 0.0,
        "UseTangentClip": _sw("UseTangentClip", False),
        "UseTranslucent": 1.0,
        "UseMainTexAlpha": _sc("UseMainTexAlpha", 1.0),
        "FurAlphaIntensity": _sc("FurAlphaIntensity", 1.2),
        "MIN": _sc("MIN", 0.0),
        "MAX": _sc("MAX", 0.6),
        "FurRangeStep": _sc("FurRangeStep", 0.0),
        "FurRangeStepOffset": _sc("FurRangeStepOffset", 0.0),
        "FurBlendUseVertexRFade": _sc("FurBlendUseVertexRFade", 0.0),
        "UseVertexAMask": use_vertex_a_mask,
        "FurClusterMin": _sc("FurClusterMin", 0.0),
        "FurClusterMax": _sc("FurClusterMax", 0.0),
        "SkinMin": _sc("SkinMin", 5.0),
        "SkinMax": _sc("SkinMax", 5.0),
        "FurParallaxMin": _sc("FurParallaxMin", 4.0),
        "FurParallaxMax": _sc("FurParallaxMax", 4.0),
        "OpacityMaskClipValue": clip_val,
        "TranslucentDitherVaule": _sc("TranslucentDitherVaule", 0.0),
        "FurBlendIntensity": _sc("FurBlendIntensity", 1.0),
        "Unit Scale": 0.01,
        "RootFadeEnd": 0.3,
        "RootFadeStrength": 0.0,
    }
    for k, v in params.items():
        sock = fur_node.inputs.get(k)
        if sock is not None:
            sock.default_value = v

    # Wire WW_FurAlpha.Opacity into both Alpha and FTM of Alpha Transparency
    # so Mix(Use New Shading, Alpha, FTM.R) always evaluates to WW_FurAlpha.Opacity.
    for target_name in ("Alpha", "FTM"):
        dst = alpha_node.inputs.get(target_name)
        if dst is not None:
            for link in list(dst.links):
                nt.links.remove(link)
            nt.links.new(fur_node.outputs["Opacity"], dst)

    # Bake wwfur_h / wwfur_t attributes onto meshes using this material
    baked = 0
    for mesh_obj in target_meshes:
        if bake_wuwa_fur_attributes(
            mesh_obj,
            mat,
            use_vertex_a_mask=use_vertex_a_mask,
            fur_mask_use_id=fur_mask_use_id,
        ):
            baked += 1

    print(
        f"[WUWA FUR] Configured WW_FurAlpha on '{mat.name}' "
        f"(TangentClip={int(params['UseTangentClip'])}, MIN={params['MIN']}, MAX={params['MAX']}, "
        f"UseVertexAMask={use_vertex_a_mask}, FurMaskUseID={fur_mask_use_id}, baked_meshes={baked})"
    )
    return True


def exclude_materials_from_wuwa_outline_modifier(mesh, ol_mod, excluded_materials):
    """Clone ``ol_mod``'s WW - Outlines node group and delete ``excluded_materials``
    faces from the extruded outline branch (before Flip Faces) so alpha-masked
    materials such as Fur never receive duplicated/flipped outline shells."""
    if not mesh or not ol_mod or not ol_mod.node_group or not excluded_materials:
        return False

    src_ng = ol_mod.node_group
    target_ng_name = f"WW - Outlines ({mesh.name})"
    if src_ng.name != target_ng_name:
        existing = bpy.data.node_groups.get(target_ng_name)
        if existing is not None:
            bpy.data.node_groups.remove(existing)
        ng = src_ng.copy()
        ng.name = target_ng_name
        ol_mod.node_group = ng
    else:
        ng = src_ng

    # Remove any previous exclusion nodes so re-runs stay idempotent
    old_del = ng.nodes.get("WW Exclude Outline Faces")
    if old_del is not None:
        in_sock = old_del.inputs["Geometry"].links[0].from_socket if old_del.inputs["Geometry"].is_linked else None
        out_targets = [l.to_socket for l in old_del.outputs["Geometry"].links]
        ng.nodes.remove(old_del)
        if in_sock is not None:
            for dst in out_targets:
                ng.links.new(in_sock, dst)
        for n in list(ng.nodes):
            if n.name.startswith(("WW Exclude Mat ", "WW Exclude OR ")):
                ng.nodes.remove(n)

    flip_node = next((n for n in ng.nodes if n.type == 'FLIP_FACES'), None)
    if flip_node is None or not flip_node.inputs["Mesh"].is_linked:
        return False

    in_link = flip_node.inputs["Mesh"].links[0]
    from_socket = in_link.from_socket
    ng.links.remove(in_link)

    del_node = ng.nodes.new("GeometryNodeDeleteGeometry")
    del_node.name = "WW Exclude Outline Faces"
    del_node.domain = 'FACE'
    del_node.mode = 'ALL'
    del_node.location = (flip_node.location.x - 220.0, flip_node.location.y)

    sel_sockets = []
    for idx, mat in enumerate(excluded_materials):
        ms = ng.nodes.new("GeometryNodeMaterialSelection")
        ms.name = f"WW Exclude Mat {idx}"
        ms.inputs["Material"].default_value = mat
        ms.location = (flip_node.location.x - 460.0, flip_node.location.y - 140.0 * (idx + 1))
        sel_sockets.append(ms.outputs["Selection"])

    combined_sel = sel_sockets[0]
    for idx, sock in enumerate(sel_sockets[1:], start=1):
        bm = ng.nodes.new("FunctionNodeBooleanMath")
        bm.name = f"WW Exclude OR {idx}"
        bm.operation = 'OR'
        bm.location = (flip_node.location.x - 260.0, flip_node.location.y - 140.0 * (idx + 1))
        ng.links.new(combined_sel, bm.inputs[0])
        ng.links.new(sock, bm.inputs[1])
        combined_sel = bm.outputs["Boolean"]

    ng.links.new(from_socket, del_node.inputs["Geometry"])
    ng.links.new(combined_sel, del_node.inputs["Selection"])
    ng.links.new(del_node.outputs["Geometry"], flip_node.inputs["Mesh"])
    print(f"[WW OUTLINES] Excluded {[m.name for m in excluded_materials]} from outline shell on {mesh.name}")
    return True

