"""Skin of the body, and the small groups shared with the face."""
import os
from . import rain
from .atmosphere import response
from .dsl import G
from .surfaces import _analytic_glossy


def build_skin_tone():
    """Same grading on the face, neck, arms and legs, so they match."""
    g = G("SP Skin Tone", [("Color", "color", (.8, .6, .5, 1)), ("Lit", "float", 1.0), ("Skin Gain", "float", 1.45), ("Skin Desat", "float", 0.42),
                           ("Shade Desat", "float", 0.0)], [("Color", "color")], compact=True)
    I = g.inp
    g.section("Paler Skin in the Light", "SKIN", "The shaded side keeps its warm pink")
    # Deduced from the menu frame of the game; its tonemapper and skin LUT are not recoverable.
    amount = g.tag("Desaturation", g.mul(I["Skin Desat"], g.lerp(I["Lit"], I["Shade Desat"], 1.0)))
    g.out(Color=g.tag("Skin Tone", g.cscale(g.tag("Desaturated", g.mixc(amount, I["Color"], g.lum(I["Color"]))), I["Skin Gain"])))
    return g.ng


def build_skin_weather():
    g = G("SP Skin Weather", [("Color", "color", (.8, .6, .5, 1))], [("Color", "color")], compact=True)
    g.section("Weather Tint", "WEATHER", "The skin stays a little warm under a blue-grey sky")
    weather = g.sub_group("SP Atmosphere").outputs
    day = g.tag("Outdoor", g.inv(weather["Menu"]))
    col = g.tag("Warm Under Rain", g.cmul(g.inp["Color"], g.mixc(weather["Rain"], (1, 1, 1, 1), (1.0, 0.975, 0.86, 1))))
    g.out(Color=g.tag("Outdoor / Menu Tint", g.cmul(col, g.mixc(day, (0.95, 0.94, 0.94, 1), (1.0, 0.94, 0.93, 1)))))
    return g.ng


def build_skin_fresnel():
    """Coloured glow on the edges of the limbs, one colour per side."""
    g = G("SP Skin Fresnel", [("Normal", "vector", (0, 0, 1), {"hide_value": True}), ("View", "vector", (0, 0, 1), {"hide_value": True}),
                              ("Light", "color", (1, 1, 1, 1)), ("Lit", "float", 1.0)]
          + [(f"Fresnel {s} {n}", t, d) for s in ("Light", "Shade") for n, t, d in
             (("Color", "color", (.5, .3, .3, 1)), ("Strength", "float", .5), ("Width", "float", .5), ("Smooth", "float", .4))],
          [("Fresnel", "color")], compact=True)
    I = g.inp
    g.section("1 · Edge", "INPUT", "0 facing the camera, 1 on the silhouette")
    edge = g.tag("Edge", g.inv(g.tag("Normal · View", g.sat(g.vdot(I["Normal"], I["View"])))))
    level = g.tag("Light Level", g.sat(g.lum(I["Light"])))

    def side(title, name, lit):
        g.section(title, "RIM")
        width = I[f"Fresnel {name} Width"]
        shape = g.tag("Fresnel Shape", g.mul(g.smooth(edge, width, g.add(width, I[f"Fresnel {name} Smooth"])), I[f"Fresnel {name} Strength"]))
        return g.tag(f"Fresnel · {title[4:]}", g.cscale(I[f"Fresnel {name} Color"], g.mul(g.mul(shape, lit), level)))
    light = side("2 · Lit Side", "Light", I["Lit"])
    g.section("3 · Shaded Side", "RIM")
    shade = side("3 · Shaded Side", "Shade", g.inv(I["Lit"]))
    g.section("4 · Add Both", "RIM")
    g.out(Fresnel=g.tag("Fresnel Tint", g.cadd(light, shade)))
    return g.ng


def build_skin_highlight():
    g = G("SP Skin Highlight", [("Base Color", "color", (.8, .7, .66, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}), ("Roughness", "float", 0.75),
                                ("Lit", "float", 1.0), ("Specular", "float", 0.12), ("Shadow Specular Intensity", "float", 0.5),
                                ("Light Dir", "vector", (0, -0.7, 0.7)), ("Key Color", "color", (3, 3, 3, 1))],
          [("Highlight", "color"), ("Tinted", "color")], compact=True)
    I = g.inp
    g.section("1 · Soft Highlight", "SPECULAR", "Fast analytic highlight, weaker in shade")
    s = _analytic_glossy(g, (1, 1, 1, 1), I["Roughness"], I["Normal"], I["Light Dir"], I["Key Color"])
    spec = g.tag("Highlight", g.cscale(s, g.mul(I["Specular"], g.mixf(I["Lit"], I["Shadow Specular Intensity"], 1.0))))
    g.section("2 · Skin Tint", "SKIN")
    g.out(Highlight=spec, Tinted=g.tag("Tinted Highlight", g.cmul(spec, g.mixc(0.5, (1, 1, 1, 1), I["Base Color"]))))
    return g.ng


def build_body_skin():
    """SP Body Skin — Silver Palace 'SP_ToonType_NPR1' skin on the body (arms, hands, thighs, neck).  Parameter names are the MI's.
    CONFIRMED (MI Skin01_A): MSM_LimitedLit, NPR1, DividingLine Color/Width Hard/Light Offset/Shade Offset, Fresnel In Light/Shade {Color,Strength,Width,Smooth}, Specular 0.2, Roughness 0.75,
    Shadow Specular Intensity 0.5, textures: BaseMap, 'Skin Mask' (= MRA: R metallic=0, G roughness, B AO), Lighting Blend Mask (R = 0 almost everywhere -> hard toon).
    DEDUCED: dividing-line zone = half-Lambert in [Shade Offset, Light Offset] = [0.40, 0.65] (width 0.25 ~ 'Width Hard' 0.265); inside it the DividingLine Color is blended;
    Fresnel In Light/Shade = rim tints added on the lit / shaded side.  APPROXIMATION: 'Volume' = smooth half-Lambert gradient kept under the toon ramp so limbs keep volume."""
    ins = [("Base Color", "color", (0.8, 0.7, 0.66, 1)), ("Alpha", "float", 1.0), ("Clip", "float", 0.3333),
           ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("MRA", "color", (0, 0.75, 0.9, 1)), ("LB Mask", "color", (0, 1, 1, 1)),
           ("DividingLine Color", "color", (0.716, 0.507, 0.605, 1)), ("Light Offset", "float", 0.65), ("Shade Offset", "float", 0.4), ("Width Hard", "float", 0.265),
           ("Fresnel Light Color", "color", (0.599, 0.42, 0.335, 1)), ("Fresnel Light Strength", "float", 0.55), ("Fresnel Light Width", "float", 0.5), ("Fresnel Light Smooth", "float", 0.4),
           ("Fresnel Shade Color", "color", (0.474, 0.23, 0.303, 1)), ("Fresnel Shade Strength", "float", 0.6), ("Fresnel Shade Width", "float", 0.6), ("Fresnel Shade Smooth", "float", 0.3),
           ("Specular", "float", 0.12), ("Roughness", "float", 0.75), ("Shadow Specular Intensity", "float", 0.5),
           ("Shade Tint", "color", (0.86, 0.66, 0.68, 1)), ("Fill", "float", 0.75), ("Volume", "float", 0.3), ("Reference Intensity", "float", 3.0),
           ("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7)), ("Shadow Strength", "float", 0.6), ("Skin Gain", "float", 1.45), ("Skin Desat", "float", 0.42), ("Shade Desat", "float", 0.0), ("Debug", "int", 0)]
    g = G("SP Body Skin", ins + rain.SOCKETS, [("Shader", "shader"), ("Color", "color"), ("Lit", "float")], compact=True)
    I = g.inp
    g.section("1 · Light", "LIGHT", "Rig bone 'Light Direction', or the scene lights")
    light = g.use("SP Light Setup", "Use Rig Light", "Rig Light Dir")
    colors = {k: light[k] for k in ("Key Color", "Ambient Color")}
    view = g.node("ShaderNodeNewGeometry").outputs["Incoming"]

    g.section("2 · Textures", "INPUT", "MRA: green = roughness, blue = occlusion")
    _, green, ao = g.sepc(I["MRA"])
    soft_blend = g.sepc(I["LB Mask"])[0]
    middle = g.tag("Border Position", g.mul(g.add(I["Light Offset"], I["Shade Offset"]), 0.5))
    half = g.tag("Border Half Width", g.mul(g.sub(I["Light Offset"], I["Shade Offset"]), 0.5))
    rough = g.tag("Roughness", g.sat(g.mul(green, g.div(I["Roughness"], 0.75))))

    g.section("3 · Rain", "WEATHER", "Does nothing when the weather is dry")
    wet = rain.layer(g, I["Normal"], view, light["Light Dir"], rough, skin=1.0)

    g.section("4 · Light & Shade", "SHADING", "Lit = light / shade mask")
    lit = g.use("SP Lighting", "Normal", "Shade Tint", "Fill", "Reference Intensity", "Shadow Strength", AO=ao, **colors,
                **{"Light Dir": light["Light Dir"], "Soft Blend": soft_blend, "Ramp Threshold": middle, "Ramp Softness": half})
    m = lit["Lit"]
    grad = g.tag("Volume Gradient", g.lerp(I["Volume"], 1.0, lit["Lit Soft"]))
    col = g.tag("Lit Base Color", g.cscale(g.cmul(I["Base Color"], lit["Light"]), grad))
    band = g.tag("Shadow Border", g.sat(g.mul(g.mul(m, g.inv(m)), 4.0)))

    g.section("5 · Shine", "SPECULAR", "Glow on the edges, and a soft highlight")
    fresnel = g.use("SP Skin Fresnel", "Normal", *(f"Fresnel {s} {n}" for s in ("Light", "Shade") for n in ("Color", "Strength", "Width", "Smooth")),
                    View=view, Light=lit["Light"], Lit=m)["Fresnel"]
    shine = g.use("SP Skin Highlight", "Base Color", "Normal", "Specular", "Shadow Specular Intensity", Roughness=wet["Roughness"], Lit=m,
                  **{"Light Dir": light["Light Dir"], "Key Color": light["Key Color"]})

    use_debug = os.environ.get("SP_SHADER_DEBUG") == "1"
    if use_debug:
        g.section("Debug", "DEBUG", "Debug = 0 changes nothing", early=True)
        debug = g.use("SP Skin Debug", "Debug", "Reference Intensity", "Base Color", "Normal", Lit=m, Border=band, Fresnel=fresnel, Highlight=shine["Highlight"],
                      Roughness=green, AO=ao, Film=wet["Film"], Drops=wet["Drop Mask"], Light=lit["Light"], **colors, **{"Lit Soft": lit["Lit Soft"], "Soft Blend": soft_blend})

    g.section("6 · Skin Color", "SKIN", "Pink shadow border, edge glow, skin tone, highlight")
    pink = g.tag("Border Color", g.cmul(I["Base Color"], g.cmul(I["DividingLine Color"], lit["Light"])))
    col = g.tag("+ Shadow Border", g.mixc(g.mul(band, 0.55), col, pink))
    col = g.tag("+ Edge Glow", g.cadd_scaled(col, fresnel, 0.5))
    col = g.use("SP Skin Tone", "Skin Gain", "Skin Desat", "Shade Desat", Color=col, Lit=m)["Color"]
    # added after the skin tone, which would amplify it into a plastic sheen
    col = g.tag("+ Highlight", g.cadd(col, shine["Tinted"]))

    g.section("7 · Final Color", "GRADE", "Weather and water, then sun, sky and exposure")
    col = g.use("SP Skin Weather", Color=col)["Color"]
    col = response(g, g.tag("+ Water", rain.finish(g, col, wet)), m)
    if use_debug:
        col = g.tag("Final or Debug View", g.mixc(debug["On"], col, debug["View"]))

    g.section("8 · Transparency", "ALPHA", "Hidden where Alpha is below Clip")
    from .lighting import panel_ambient_tint
    col = panel_ambient_tint(g, col)
    em = g.node("ShaderNodeEmission"); g.set(em.inputs["Color"], col)
    clear = g.node("ShaderNodeBsdfTransparent")
    mix = g.node("ShaderNodeMixShader"); g.set(mix.inputs[0], g.tag("Alpha Clip", g.gt(I["Alpha"], I["Clip"])))
    g.ng.links.new(clear.outputs[0], mix.inputs[1]); g.ng.links.new(em.outputs[0], mix.inputs[2])
    g.out(Shader=mix.outputs[0], Color=col, Lit=m)
    return g.ng
