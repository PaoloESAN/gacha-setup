import os
from . import rain
from .atmosphere import response
import bpy, math
from .dsl import G

def build_lobe_shape():
    g = G("SP Lobe Shape", [("Offset", "float", 0.0), ("Width", "float", 0.4), ("Smooth", "float", 3.0)], [("Lobe", "float")], compact=True)
    g.section("Lobe Shape", "SPECULAR")
    u = g.tag("Offset / Width", g.div(g.inp["Offset"], g.mx(g.inp["Width"], 1e-4)))
    g.out(Lobe=g.tag("Lobe", g.pw(g.sat(g.sub(1.0, g.mul(u, u))), g.mx(0.75, g.inp["Smooth"]))))
    return g.ng


def build_lobe():
    """One highlight band across the hair strands (Kajiya-Kay)."""
    g = G("SP Hair Lobe", [(n, "vector", (0, 0, 1), {"hide_value": True}) for n in ("Normal", "Mesh Normal", "Tangent", "Half Vector")] + [
        ("Strand Shift", "float", 0.0), ("Normal Detail", "float", 0.5), ("Shift", "float", 0.0), ("Jitter", "float", 0.0),
        ("Width", "float", 0.4), ("Smooth", "float", 3.0)], [("Lobe", "float"), ("Offset", "float")], compact=True)
    I = g.inp
    g.section("Strand Direction", "INPUT")
    normal = g.tag("Smoothed Normal", g.vnorm(g.mixv(I["Normal Detail"], I["Mesh Normal"], I["Normal"])))
    strand = g.tag("Strand Direction", g.vnorm(g.vcross(normal, I["Tangent"])))
    g.section("Shift Along Strand", "SPECULAR")
    shift = g.tag("Total Shift", g.add(g.add(I["Shift"], I["Strand Shift"]), I["Jitter"]))
    shifted = g.tag("Shifted Strand", g.vnorm(g.vadd(strand, g.vscale(normal, shift))))
    offset = g.tag("Offset From Highlight", g.vdot(shifted, I["Half Vector"]))
    shape = g.sub_group("SP Lobe Shape", Offset=offset, Width=I["Width"], Smooth=I["Smooth"])
    g.out(Lobe=shape.outputs["Lobe"], Offset=offset)
    return g.ng


def build_menu_lights():
    """Studio lights of the outfit menu. Both outputs are 0 outdoors."""
    g = G("SP Hair Menu Lights", [(n, "vector", (0, 0, 1), {"hide_value": True}) for n in ("Normal", "Mesh Normal", "View", "Light Dir")]
          + [("Dark Hair", "float", 0.0), ("Strand Mask", "float", 0.5), ("Menu", "float", 0.0)],
          [("Top Light", "float"), ("Softbox", "float")], compact=True)
    I = g.inp
    dark, menu = I["Dark Hair"], I["Menu"]
    g.section("Top Light", "LIGHT")
    # Warm upper strip on the menu shot, strongest on dark crowns.
    top = g.tag("Facing Up", g.sat(g.sepxyz(I["Mesh Normal"])[2]))
    strip = g.tag("Top Light Mask", g.mul(g.pw(top, 5), g.mul(g.lerp(dark, 0.12, 0.47), menu)))
    strip = g.tag("Top Light", g.mul(strip, I["Strand Mask"]))
    g.section("Softbox", "SPECULAR")
    # Softbox reflection on convex ridges.
    aim = g.tag("Softbox Direction", g.vnorm(g.vadd(g.vscale(I["Light Dir"],0.6),g.vadd(g.vscale(I["View"],0.45),(0,0,0.62)))))
    streak = g.tag("Softbox Shape", g.pw(g.sat(g.vdot(I["Normal"],aim)),14.0))
    streak = g.tag("Softbox Strength", g.mul(g.mul(streak,menu),g.mul(g.mad(I["Strand Mask"],0.90,0.18),g.lerp(dark,0.45,0.86))))
    g.out(Softbox=streak, **{"Top Light": strip})
    return g.ng


def build_opacity():
    """Painted transparency of the strands, fringe fade over the eyes and cut-out shadows."""
    g = G("SP Hair Opacity", [("Alpha", "float", 1.0), ("Clip", "float", 0.3333), ("Lit", "float", 1.0), ("Transparency", "float", 1.0),
        ("Fringe", "float", 0.0), ("Brow Light", "float", 0.5), ("Brow Shade", "float", 0.2)], [("Opacity", "float")], compact=True)
    I = g.inp
    g.section("Painted Tips", "ALPHA")
    # Alpha has painted gradients down to ~0.15 on the fringe. A binary 1/3 cut
    # removed the actual pointed ends. Keep the low coverage tips in camera rays.
    tips = g.tag("Lit / Shaded Opacity", g.lerp(I["Lit"], I["Brow Shade"], I["Brow Light"]))
    tips = g.tag("Tip Opacity", g.mad(tips,0.65,0.31))
    coverage = g.tag("Painted Opacity", g.lerp(g.smooth(I["Alpha"],0.14,0.70), tips,1.0))
    # The alpha is only a fade: the strands are modelled and none of the hair maps holds a hole.
    # Hugin's fringe fades down to exactly 0, so any cut on it chops the ends off.
    g.section("Fringe Over the Eyes", "ALPHA")
    face = g.node("ShaderNodeAttribute",attribute_type="GEOMETRY",attribute_name="SP_Fringe").outputs["Fac"]
    fade = g.tag("Fringe Fade", g.mul(face,I["Fringe"]))
    coverage = g.tag("With Fringe Fade", g.mul(coverage,g.inv(g.sat(g.mul(fade,g.lerp(I["Lit"],1.05,0.84))))))
    g.section("Camera & Shadow", "SHADOW")
    coverage = g.tag("Camera Opacity", g.lerp(I["Transparency"], 1.0, coverage))
    shadow = g.node("ShaderNodeLightPath").outputs["Is Shadow Ray"]
    opacity = g.tag("Final Opacity", g.lerp(shadow,coverage,g.lerp(I["Transparency"],1.0,g.gt(I["Alpha"], I["Clip"]))))
    g.out(Opacity=opacity)
    return g.ng


def build_strands():
    g = G("SP Hair Strands", [("Light Dir", "vector", (0, -.7, .7), {"hide_value": True}), ("Aniso Mask", "color", (0.5, 0, 0, 1)), ("Jitter1", "float", 0.5), ("Jitter2", "float", 0.5),
           ("K1 Jitter", "float", 6.0), ("K2 Jitter", "float", 0.4), ("Jitter Scale", "float", 0.032)],
          [("Mesh Normal", "vector"), ("Tangent", "vector"), ("Strand Direction", "vector"), ("View", "vector"), ("Half Vector", "vector"), ("Strand Shift", "float"),
           ("Primary Jitter", "float"), ("Secondary Jitter", "float"), ("Primary Mask", "float"), ("Secondary Mask", "float")], compact=True)
    I = g.inp
    g.section("1 · Directions", "INPUT", "Strands follow the V axis of the UV map")
    geo = g.node("ShaderNodeNewGeometry")
    tangent = g.node("ShaderNodeTangent", direction_type="UV_MAP", uv_map="UV0").outputs["Tangent"]
    strand = g.tag("Strand Direction", g.vnorm(g.vcross(geo.outputs["Normal"], tangent)))
    middle = g.tag("Half Vector", g.vnorm(g.vadd(I["Light Dir"], geo.outputs["Incoming"])))
    g.section("2 · Painted Masks", "INPUT", "Red shifts the highlight, green and blue are its masks")
    red, green, blue = g.sepc(I["Aniso Mask"])
    shift = g.tag("Strand Shift", g.mul(g.sub(red, 0.5), 0.48))
    g.section("3 · Jitter", "INPUT", "Breaks the highlight into strands")
    jitter1 = g.tag("Primary Jitter", g.mul(g.mul(g.sub(I["Jitter2"], 0.5), I["K1 Jitter"]), I["Jitter Scale"]))
    jitter2 = g.tag("Secondary Jitter", g.mul(g.mul(g.sub(I["Jitter1"], 0.5), I["K2 Jitter"]), I["Jitter Scale"]))
    g.out(Tangent=tangent, View=geo.outputs["Incoming"], **{"Mesh Normal": geo.outputs["Normal"], "Strand Direction": strand, "Half Vector": middle, "Strand Shift": shift,
          "Primary Jitter": jitter1, "Secondary Jitter": jitter2, "Primary Mask": green, "Secondary Mask": blue})
    return g.ng


def build_highlight_color():
    g = G("SP Hair Highlight Color", [("Base Color", "color", (0.16, 0.16, 0.17, 1)), ("Lit", "float", 1.0), ("Key Color", "color", (3, 3, 3, 1)), ("Reference Intensity", "float", 4.0),
           ("Primary", "float", 0.0), ("Core", "float", 0.0), ("Secondary", "float", 0.0), ("Base", "float", 0.0), ("Primary Mask", "float", 0.0), ("Secondary Mask", "float", 0.0),
           ("Strand Mask", "float", 0.5), ("K1 On", "float", 1.0), ("K1 Edge Color", "color", (0.031, 0.017, 0.019, 1)), ("K1 Inner Color", "color", (0.128, 0.123, 0.13, 1)),
           ("K2 On", "float", 1.0), ("K2 Color", "color", (0.1, 0.13, 0.286, 1)), ("Base Color K", "color", (0.005, 0.014, 0.04, 1)), ("Spec Gain", "float", 6.0),
           ("Spec Tint", "float", 1.0), ("Tint Gain", "float", 1.8), ("Light Hair Damp", "float", 1.0)], [("Highlights", "color")], compact=True)
    I = g.inp
    gain = I["Spec Gain"]
    g.section("1 · Color the Three Bands", "SPECULAR", "Primary, secondary and base")
    color = g.tag("Primary Color", g.mixc(I["Core"], I["K1 Edge Color"], I["K1 Inner Color"]))
    spec = g.tag("Primary", g.cscale(color, g.mul(g.mul(g.mul(I["Primary"], I["Primary Mask"]), I["K1 On"]), gain)))
    spec = g.tag("+ Secondary", g.cadd_scaled(spec, I["K2 Color"], g.mul(g.mul(g.mul(I["Secondary"], I["Secondary Mask"]), I["K2 On"]), gain)))
    spec = g.tag("+ Base", g.cadd_scaled(spec, I["Base Color K"], g.mul(g.mul(I["Base"], g.mul(I["Strand Mask"], 1.8)), gain)))
    g.section("2 · Light", "LIGHT", "Weaker in shade, never gone")
    visible = g.tag("Highlight Visibility", g.sat(g.add(I["Lit"], 0.35)))
    spec = g.tag("Highlights × Key Light", g.cscale(g.cmul(spec, I["Key Color"]), g.mul(visible, g.div(1.0, I["Reference Intensity"]))))
    g.section("3 · Tint From the Hair", "GRADE", "Grey satin on dark hair, lavender on Munin")
    root = g.tag("√ Base Color", g.vmath("POWER", I["Base Color"], (0.5, 0.5, 0.5)))
    tint = g.tag("√ Base Color × Gain", g.cscale(root, I["Tint Gain"]))
    r_, g_, b_ = g.sepc(tint)
    # keeps the hue: light hair does not go white
    tint = g.tag("Highlight Tint", g.cscale(tint, g.div(1.0, g.mx(1.0, g.mx(r_, g.mx(g_, b_))))))
    spec = g.tag("Tinted Highlights", g.mixc(I["Spec Tint"], spec, g.cscale(tint, g.lum(spec))))
    g.section("4 · Calmer on Light Hair", "GRADE")
    damp = g.tag("Light Hair Damp", g.sat(g.sub(1.0, g.mul(I["Light Hair Damp"], g.lum(root)))))
    g.out(Highlights=g.tag("Damped on Light Hair", g.cscale(spec, damp)))
    return g.ng


def build_sheen():
    g = G("SP Hair Sheen", [("Highlights", "color", (0, 0, 0, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}), ("Light Dir", "vector", (0, -.7, .7), {"hide_value": True}),
           ("Strand Direction", "vector", (0, 0, 1), {"hide_value": True}), ("Half Vector", "vector", (0, 0, 1), {"hide_value": True}), ("Lit", "float", 1.0),
           ("Dark Hair", "float", 0.0), ("Strand Mask", "float", 0.5), ("Silk", "float", 0.043)], [("Highlights", "color")], compact=True)
    I = g.inp
    dark = I["Dark Hair"]
    g.section("1 · Broad Sheen", "SPECULAR", "Wide soft reflection, dark hair only")
    along = g.tag("Along the Strand", g.pw(g.absv(g.vdot(I["Strand Direction"], I["Half Vector"])), 2.0))
    shape = g.tag("Sheen Shape", g.pw(g.sat(g.inv(along)), 7.0))
    sheen = g.tag("Sheen", g.mul(g.mul(shape, g.mad(I["Strand Mask"], 1.4, 0.3)), g.mul(I["Silk"], dark)))
    sheen = g.tag("Sheen × Light", g.mul(sheen, g.mul(g.smooth(g.vdot(I["Normal"], I["Light Dir"]), -0.15, 0.85), I["Lit"])))
    spec = g.tag("+ Broad Sheen", g.cadd_scaled(I["Highlights"], (1.0, 0.90, 0.82, 1), sheen))
    g.section("2 · Overall Strength", "GRADE", "Pale hair stays below white")
    menu = g.sub_group("SP Atmosphere").outputs["Menu"]
    g.out(Highlights=g.tag("Highlights", g.cscale(spec, g.lerp(dark, 0.42, g.lerp(menu, 0.50, 1.12)))))
    return g.ng


def build_hair_body():
    g = G("SP Hair Body", [("Base Color", "color", (0.16, 0.16, 0.17, 1)), ("Light", "color", (1, 1, 1, 1)), ("Lit", "float", 1.0), ("Highlights", "color", (0, 0, 0, 1)),
           ("Normal", "vector", (0, 0, 1), {"hide_value": True}), ("View", "vector", (0, 0, 1), {"hide_value": True}), ("Dark Hair", "float", 0.0),
           ("Edge Strength", "float", 0.7), ("Edge Width", "float", 0.7), ("Center Strength", "float", 0.5), ("Energy Conservation", "float", 1.0)],
          [("Color", "color")], compact=True)
    I = g.inp
    m, dark = I["Lit"], I["Dark Hair"]
    g.section("1 · Edge & Center Light", "RIM", "Gives volume to the locks")
    ndv = g.tag("Normal · View", g.sat(g.vdot(I["Normal"], I["View"])))
    edge = g.tag("Edge Light", g.mul(g.smooth(g.inv(ndv), g.sub(1.0, I["Edge Width"]), 1.0), I["Edge Strength"]))
    center = g.tag("Center Light", g.mul(g.smooth(ndv, 0.4, 1.0), I["Center Strength"]))
    bright = g.tag("Edge + Center", g.mad(g.add(g.mul(edge, g.mx(m, 0.4)), g.mul(center, m)), 0.5, 1.0))
    bright = g.tag("Brightness", g.mul(bright, g.lerp(dark, 0.80, 0.76)))
    g.section("2 · Diffuse", "SHADING", "Darker where the highlight is")
    keep = g.tag("Energy Conservation", g.sub(1.0, g.mul(I["Energy Conservation"], g.sat(g.lum(I["Highlights"])))))
    col = g.tag("Diffuse", g.cscale(g.cscale(g.cmul(I["Base Color"], I["Light"]), bright), keep))
    g.section("3 · Bounce & Highlights", "SPECULAR")
    bounce = g.tag("Bounce Light Mask", g.mul(g.inv(dark), g.inv(m)))
    col = g.tag("+ Bounce Light", g.cadd_scaled(col, (0.082, 0.073, 0.032, 1), bounce))
    g.out(Color=g.tag("+ Highlights", g.cadd(col, I["Highlights"])))
    return g.ng


def build_hair_contrast():
    g = G("SP Hair Contrast", [("Color", "color", (.2, .2, .2, 1)), ("Lit", "float", 1.0), ("Dark Hair", "float", 0.0), ("Strand Contrast", "float", 0.54)], [("Color", "color")], compact=True)
    I = g.inp
    dark = I["Dark Hair"]
    g.section("Contrast Around the Middle Tone", "GRADE", "Keeps the painted roots and tips")
    ratio = g.tag("Relative Brightness", g.div(g.mx(g.lum(I["Color"]), 0.001), g.lerp(dark, 0.27, 0.084)))
    amount = g.tag("Contrast Amount", g.mul(I["Strand Contrast"], g.lerp(dark, 0.32, g.lerp(I["Lit"], 0.1, 1.0))))
    gain = g.tag("Contrast Gain", g.pw(g.mn(g.mx(ratio, 0.33), 2.25), amount))
    g.out(Color=g.tag("With Strand Contrast", g.cscale(I["Color"], gain)))
    return g.ng


def build_overcast():
    g = G("SP Hair Overcast", [("Color", "color", (.2, .2, .2, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}), ("Dark Hair", "float", 0.0)], [("Color", "color")], compact=True)
    I = g.inp
    g.section("Grey Sky on Dark Hair", "WEATHER", "Strongest on strands facing the sky")
    cloudy = g.sub_group("SP Atmosphere").outputs["Rain"]
    seen = g.tag("Facing the Sky", g.smooth(g.vdot(I["Normal"], (0, 0, 1)), -0.65, 0.72))
    lift = g.tag("Overcast Strength", g.mul(g.mul(cloudy, I["Dark Hair"]), g.lerp(seen, 0.007, 0.048)))
    g.out(Color=g.tag("With Overcast", g.cadd_scaled(I["Color"], (1.0, 0.96, 1.14, 1), lift)))
    return g.ng


def build_hair():
    """SP Hair — three Kajiya-Kay lobes + lines + edge/centre brighten, strand tangent from UV V-direction.
    MI parameters are used verbatim.  Interpretation of their *semantics* is DEDUCED:
      lobe(u) = pow(saturate(1-(u/Width)^2), Smooth),  u = dot(T', H),  T' = normalize(B + (Shift + jitter)*N)
      Kajiya1 : outer lobe (Total Width/Total Smooth) coloured Edge->Inner by an inner lobe (Inner Width/Inner Color Smooth), mask = AnisoMask.G
      Kajiya2 : narrow secondary lobe, mask = AnisoMask.B ;  Base lobe mask = AnisoMask.A ; AnisoMask.R-0.5 shifts T' (per-strand shift map)
      Lines   : dark strand-separation lines  (Lines_Map tiled)
    """
    ins = [("Base Color", "color", (0.16, 0.16, 0.17, 1)), ("Alpha", "float", 1.0), ("Clip", "float", 0.3333),
           ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("Aniso Mask", "color", (0.5, 0, 0, 1)), ("Prom Mask", "color", (0, 0, 0, 1)), ("LB Mask", "color", (0, 1, 1, 1)),
           ("Jitter1", "float", 0.5), ("Jitter2", "float", 0.5), ("Lines Tex", "float", 1.0),
           ("Base Color K", "color", (0.005, 0.014, 0.04, 1)), ("Base Width", "float", 0.2056), ("Base Smooth", "float", 0.38), ("Base Shift", "float", -0.392),
           ("K1 On", "float", 1.0), ("K1 Edge Color", "color", (0.031, 0.017, 0.019, 1)), ("K1 Inner Color", "color", (0.128, 0.123, 0.13, 1)),
           ("K1 Width", "float", 0.4), ("K1 Smooth", "float", 3.0), ("K1 Shift", "float", -0.044), ("K1 Inner Width", "float", 0.5), ("K1 Inner Smooth", "float", 8.0), ("K1 Jitter", "float", 6.0),
           ("K2 On", "float", 1.0), ("K2 Color", "color", (0.1, 0.13, 0.286, 1)), ("K2 Width", "float", 0.1192), ("K2 Smooth", "float", 1.236), ("K2 Shift", "float", -0.736), ("K2 Jitter", "float", 0.4),
           ("Lines On", "float", 1.0), ("Lines Color", "color", (0, 0, 0, 1)), ("Lines Width", "float", 0.0648), ("Lines Smooth", "float", 0.688), ("Lines Shift", "float", -0.456),
           ("Jitter Scale", "float", 0.032), ("Spec Gain", "float", 6.0),
           ("Strand Mask", "float", 0.5), ("Base Detail", "float", 0.5),
           ("K1 Correction", "float", 0.7), ("K2 Correction", "float", 0.8),
           ("Silk", "float", 0.043), ("Strand Contrast", "float", 0.54),
           ("Transparency","float",1.0), ("Fringe","float",0.0), ("Brow Light", "float", 0.5), ("Brow Shade", "float", 0.2),
           ("Edge Strength", "float", 0.7), ("Edge Width", "float", 0.7), ("Center Strength", "float", 0.5),
           ("Soft Blend Scale", "float", 1.0), ("Shade Tint", "color", (0.42, 0.42, 0.56, 1)), ("Fill", "float", 0.5), ("Reference Intensity", "float", 4.0),
           ("Rim Light Intensity", "float", 0.25), ("Rim Shade Intensity", "float", 0.1), ("Rim Exponent", "float", 3.0),
           ("Energy Conservation", "float", 1.0), ("Spec Tint", "float", 1.0), ("Tint Gain", "float", 1.8), ("Light Hair Damp", "float", 1.0), ("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7)), ("Debug", "int", 0)]
    g = G("SP Hair", ins + rain.SOCKETS, [("Shader", "shader"), ("Color", "color"), ("Lit", "float")], compact=True)
    I = g.inp
    N = I["Normal"]
    g.section("1 · Light", "LIGHT", "Rig bone 'Light Direction', or the scene lights")
    light = g.use("SP Light Setup", "Use Rig Light", "Rig Light Dir")
    ldir, key = light["Light Dir"], light["Key Color"]

    g.section("2 · Strands", "INPUT", "Direction of the strands and painted masks")
    hair = g.use("SP Hair Strands", "Aniso Mask", "Jitter1", "Jitter2", "K1 Jitter", "K2 Jitter", "Jitter Scale", **{"Light Dir": ldir})
    view = hair["View"]
    dark = g.tag("Dark Hair", g.inv(g.smooth(g.lum(I["Base Color"]), 0.04, 0.4)))

    g.section("3 · Light & Shade", "SHADING", "Lit = light / shade mask")
    soft = g.tag("Soft Blend", g.mul(g.sepc(I["LB Mask"])[0], I["Soft Blend Scale"]))
    lit = g.use("SP Lighting", "Normal", "Shade Tint", "Fill", "Reference Intensity", AO=1.0, **{"Light Dir": ldir, "Key Color": key, "Ambient Color": light["Ambient Color"],
                "Soft Blend": soft, "Ramp Threshold": 0.5, "Ramp Softness": 0.05})
    m = lit["Lit"]

    g.section("4 · Highlight Bands", "SPECULAR", "One group per band across the hair")

    def lobe(title, shift, width, smooth, detail, jitter=0.0):
        node = g.sub_group("SP Hair Lobe", **{"Normal": N, "Mesh Normal": hair["Mesh Normal"], "Tangent": hair["Tangent"], "Half Vector": hair["Half Vector"],
            "Strand Shift": hair["Strand Shift"], "Normal Detail": detail, "Shift": shift, "Jitter": jitter, "Width": width, "Smooth": smooth})
        node.label = title + " Band"
        return node.outputs
    # Correction blends the normal mapped strand back toward the card tangent.
    base = lobe("Base", I["Base Shift"], I["Base Width"], I["Base Smooth"], I["Base Detail"])["Lobe"]
    primary = lobe("Primary", I["K1 Shift"], I["K1 Width"], I["K1 Smooth"], g.tag("Primary Normal Detail", g.inv(I["K1 Correction"])), hair["Primary Jitter"])
    secondary = lobe("Secondary", I["K2 Shift"], I["K2 Width"], I["K2 Smooth"], g.tag("Secondary Normal Detail", g.inv(I["K2 Correction"])), hair["Secondary Jitter"])["Lobe"]
    lines = lobe("Dark Lines", I["Lines Shift"], I["Lines Width"], I["Lines Smooth"], 0.55)["Lobe"]
    # The bright core is the same strand reflection, only narrower.
    core = g.sub_group("SP Lobe Shape", Offset=primary["Offset"], Width=g.tag("Core Width", g.mul(I["K1 Width"], I["K1 Inner Width"])), Smooth=I["K1 Inner Smooth"])
    core.label = "Primary Core"

    g.section("5 · Highlight Color", "SPECULAR", "Color of the bands, then a broad sheen")
    spec = g.use("SP Hair Highlight Color", "Base Color", "Reference Intensity", "Strand Mask", "K1 On", "K1 Edge Color", "K1 Inner Color", "K2 On", "K2 Color",
                 "Base Color K", "Spec Gain", "Spec Tint", "Tint Gain", "Light Hair Damp", Lit=m, Primary=primary["Lobe"], Core=core.outputs["Lobe"], Secondary=secondary, Base=base,
                 **{"Key Color": key, "Primary Mask": hair["Primary Mask"], "Secondary Mask": hair["Secondary Mask"]})["Highlights"]
    spec = g.use("SP Hair Sheen", "Normal", "Strand Mask", "Silk", Highlights=spec, Lit=m,
                 **{"Light Dir": ldir, "Strand Direction": hair["Strand Direction"], "Half Vector": hair["Half Vector"], "Dark Hair": dark})["Highlights"]

    g.section("Rain", "WEATHER", "Does nothing when the weather is dry", early=True)
    wet = rain.layer(g, N, view, ldir, 0.4, hair=1.0)

    use_debug = os.environ.get("SP_SHADER_DEBUG") == "1"
    if use_debug:
        g.section("Debug", "DEBUG", "Debug = 0 changes nothing", early=True)
        debug = g.use("SP Hair Debug", "Debug", Lit=m, Highlights=spec, Primary=primary["Lobe"], Secondary=secondary, Base=base, Film=wet["Film"], Drops=wet["Drop Mask"],
                      **{k: hair[k] for k in ("Primary Mask", "Secondary Mask", "Strand Direction", "Strand Shift")})

    g.section("6 · Hair Color", "SHADING", "Diffuse, highlights, dark lines, rim light")
    col = g.use("SP Hair Body", "Base Color", "Normal", "Edge Strength", "Edge Width", "Center Strength", "Energy Conservation", Light=lit["Light"], Lit=m,
                Highlights=spec, View=view, **{"Dark Hair": dark})["Color"]
    lines = g.tag("Dark Lines Mask", g.mul(g.mul(lines, I["Lines Tex"]), I["Lines On"]))
    col = g.tag("+ Dark Lines", g.mixc(g.mul(lines, 0.6), col, I["Lines Color"]))
    rim = g.use("SP Rim Lighting", "Normal", "Rim Light Intensity", "Rim Shade Intensity", "Reference Intensity", View=view, Lit=m, Exponent=I["Rim Exponent"],
                **{"Light Dir": ldir, "Key Color": key})["Rim"]
    col = g.tag("+ Rim Light", g.cadd(col, rim))

    g.section("7 · Menu Lights & Contrast", "GRADE", "The menu lights are off outdoors")
    menu = g.sub_group("SP Atmosphere").outputs["Menu"]
    studio = g.use("SP Hair Menu Lights", "Normal", "Strand Mask", View=view, Menu=menu, **{"Mesh Normal": hair["Mesh Normal"], "Light Dir": ldir, "Dark Hair": dark})
    col = g.tag("+ Menu Top Light", g.cadd_scaled(col, (1.0, 0.82, 0.66, 1), studio["Top Light"]))
    col = g.use("SP Hair Contrast", "Strand Contrast", Color=col, Lit=m, **{"Dark Hair": dark})["Color"]
    col = g.tag("+ Menu Softbox", g.cadd_scaled(col, (1.0, 0.81, 0.59, 1), studio["Softbox"]))

    g.section("8 · Final Color", "GRADE", "Grey sky and water, then sun, sky and exposure")
    col = g.use("SP Hair Overcast", "Normal", Color=col, **{"Dark Hair": dark})["Color"]
    col = response(g, g.tag("+ Water", rain.finish(g, col, wet)), m)
    if use_debug:
        col = g.tag("Final or Debug View", g.mixc(debug["On"], col, debug["View"]))

    g.section("9 · Transparency", "ALPHA", "Painted tips, and the fringe over the eyes")
    from .lighting import panel_ambient_tint
    col = panel_ambient_tint(g, col)
    em = g.node("ShaderNodeEmission"); g.set(em.inputs["Color"], col)
    clear = g.node("ShaderNodeBsdfTransparent")
    opacity = g.use("SP Hair Opacity", "Alpha", "Clip", "Transparency", "Fringe", "Brow Light", "Brow Shade", Lit=m)["Opacity"]
    mix = g.node("ShaderNodeMixShader"); g.set(mix.inputs[0], opacity)
    g.ng.links.new(clear.outputs[0], mix.inputs[1]); g.ng.links.new(em.outputs[0], mix.inputs[2])
    g.out(Shader=mix.outputs[0], Color=col, Lit=m)
    return g.ng
