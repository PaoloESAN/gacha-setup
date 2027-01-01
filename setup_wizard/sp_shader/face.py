import os
from .atmosphere import response
import bpy, math
from .dsl import G


def build_face_sdf():
    """SP Face SDF — phase of the horizontal light around the head -> SDF lit factor (shared by face and eyes)."""
    g = G("SP Face SDF", [("Light Dir", "vector", (0, -1, 0)), ("SDF", "color", (0.5, 0.5, 0, 1)), ("SDF Flipped", "color", (0.5, 0.5, 0, 1)),
                          ("Head Forward", "vector", (0, -1, 0)), ("Head Right", "vector", (1, 0, 0)), ("SDF Smooth", "float", 0.15)],
          [("Lit SDF", "float"), ("Phase", "float"), ("Right Side", "float"), ("SDF Sample", "color")], compact=True)
    g.section("1 · Light in Head Space", "LIGHT", "Only the horizontal direction counts")
    ldir = g.inp["Light Dir"]
    fx, fy, _ = g.sepxyz(g.inp["Head Forward"]); rx, ry, _ = g.sepxyz(g.inp["Head Right"])
    lx, ly, _ = g.sepxyz(ldir)
    # horizontal projection of the light in the head frame
    lf = g.tag("Light · Head Forward", g.vdot(ldir, g.vnorm(g.combxyz(fx, fy, 0.0))))
    lr = g.tag("Light · Head Right", g.vdot(ldir, g.vnorm(g.combxyz(rx, ry, 0.0))))
    g.section("2 · Light Angle", "LIGHT", "0 behind the head, 2 in front")
    hl = g.tag("Horizontal Length", g.sqrt(g.add(g.mul(lf, lf), g.mul(lr, lr))))
    cosa = g.tag("Cosine of Angle", g.div(lf, g.mx(hl, 1e-4)))
    alpha = g.tag("Angle From Front", g.acos(g.math("MINIMUM", g.math("MAXIMUM", cosa, -1.0), 1.0)))
    p = g.tag("Light Phase 0–2", g.mul(g.sub(1.0, g.div(alpha, math.pi)), 2.0))
    g.section("3 · Left or Right Map", "INPUT", "The map is mirrored for the other side")
    right = g.tag("Light From the Right", g.gt(lr, 0.0))    # light on Head-Right side?
    sdf = g.tag("SDF Map for This Side", g.mixc(right, g.inp["SDF Flipped"], g.inp["SDF"]))
    sr, sg, sb = g.sepc(sdf)
    g.section("4 · Shadow Threshold", "SHADOW", "Compares the painted map with the light angle")
    w = g.tag("Edge Softness", g.mul(g.inp["SDF Smooth"], 0.12))   # half-width of the SDF transition (calibrate vs reference)
    th_r = g.sub(1.0, p); th_g = g.sub(2.0, p)
    lit_r = g.smooth(sr, g.sub(th_r, w), g.add(th_r, w)); lit_g = g.smooth(sg, g.sub(th_g, w), g.add(th_g, w))
    lit_sdf = g.tag("Lit SDF", g.mixf(g.gt(p, 1.0), lit_r, lit_g))
    g.out(**{"Lit SDF": lit_sdf, "Phase": p, "Right Side": right, "SDF Sample": sdf})
    return g.ng


def build_face_light():
    """In the game the face stays lit while the body shows side shading: its light is pulled toward the front of the head."""
    g = G("SP Face Light", [("Light Dir", "vector", (0, -.7, .7), {"hide_value": True}), ("Head Forward", "vector", (0, -1, 0), {"hide_value": True}),
                            ("Front Bias", "float", 0.6)], [("Face Light Dir", "vector")], compact=True)
    I = g.inp
    g.section("1 · How Much", "LIGHT", "Only for a light in front of the face, outdoors")
    outdoor = g.tag("Outdoor", g.inv(g.sub_group("SP Atmosphere").outputs["Menu"]))
    front = g.tag("Light From the Front", g.smooth(g.vdot(I["Light Dir"], I["Head Forward"]), -0.1, 0.4))
    bias = g.tag("Front Bias", g.mul(g.mul(I["Front Bias"], outdoor), front))
    g.section("2 · Turn the Light", "LIGHT")
    ahead = g.tag("In Front of the Face", g.vnorm(g.vadd(I["Head Forward"], (0.0, 0.0, 0.3))))
    g.out(**{"Face Light Dir": g.tag("Face Light Direction", g.vnorm(g.mixv(bias, I["Light Dir"], ahead)))})
    return g.ng


def build_face_shadow_color():
    g = G("SP Face Shadow Color", [("Color", "color", (.8, .7, .6, 1)), ("Base Color", "color", (.9, .75, .7, 1)), ("Lit", "float", 1.0),
           ("Painted Shadow", "float", 1.0), ("Right Side", "float", 0.0), ("Center Mask", "float", 0.0), ("Shadow Fade", "float", 0.7),
           ("Terminator Color", "color", (1, 0.567, 0.448, 1)), ("Terminator Blend", "float", 1.5),
           ("DynAO", "color", (0, 0, 0, 1)), ("Substance Color", "color", (0.911, 0.466, 0.422, 1)), ("SSS Strength", "float", 0.5)],
          [("Color", "color"), ("Softening", "float")], compact=True)
    I = g.inp
    base, m = I["Base Color"], I["Lit"]
    g.section("1 · Soften Cast Shadows", "SHADOW", "The eyes stay readable under a hat or a fringe")
    menu = g.sub_group("SP Atmosphere").outputs["Menu"]
    fade = g.tag("Around the Eyes", g.mul(I["Shadow Fade"], g.smooth(I["Center Mask"], 0.02, 0.7)))
    cast = g.tag("Cast Shadow Only", g.sat(g.sub(I["Painted Shadow"], m)))
    bounce = g.tag("Shadow Softening", g.mul(cast, g.lerp(menu, g.lerp(fade, 0.58, 0.96), 0.38)))
    col = g.tag("Softened Shadows", g.mixc(bounce, I["Color"], g.cmul(base, (0.99, 0.91, 0.89, 1))))
    g.section("2 · Shadow Border", "SKIN", "Pink line between light and shade")
    band = g.tag("Shadow Border", g.pw(g.sat(g.mul(g.mul(m, g.inv(m)), 4.0)), I["Terminator Blend"]))
    col = g.tag("+ Shadow Border", g.mixc(g.mul(band, 0.23), col, g.cmul(base, I["Terminator Color"])))
    g.section("3 · Skin Glow", "SKIN", "Painted red glow on the shaded cheek")
    left, _, right = g.sepc(I["DynAO"])
    glow = g.tag("Glow Strength", g.mul(g.mixf(I["Right Side"], left, right), I["SSS Strength"]))
    glow = g.tag("Glow in Shade", g.sat(g.mul(glow, g.inv(m))))
    g.out(Softening=bounce, Color=g.tag("+ Skin Glow", g.mixc(glow, col, g.cmul(base, I["Substance Color"]))))
    return g.ng


def build_nose_shadow():
    """The nose is a painted recess in the green SDF channel, separate from the hair shadows. Its tint comes partly from the skin around the eyes."""
    g = G("SP Nose Shadow", [("Color", "color", (.8, .7, .6, 1)), ("Base Color", "color", (.9, .75, .7, 1)), ("Painted Shadow", "float", 1.0),
           ("Center Mask", "float", 0.0), ("Light Dir", "vector", (0, -.7, .7), {"hide_value": True}), ("Head Forward", "vector", (0, -1, 0), {"hide_value": True})],
          [("Color", "color"), ("Nose Shadow", "float")], compact=True)
    I = g.inp
    g.section("1 · Nose Shadow Mask", "SHADOW", "Middle of the face, light from the front")
    front = g.tag("Light From the Front", g.smooth(g.vdot(I["Light Dir"], I["Head Forward"]), 0.2, 0.72))
    middle = g.tag("Middle of the Face", g.smooth(I["Center Mask"], 0.2, 0.7))
    nose = g.tag("Nose Shadow Mask", g.mul(g.inv(I["Painted Shadow"]), g.mul(front, middle)))
    g.section("2 · Warm Tint", "SKIN")
    g.out(Color=g.tag("With Nose Shadow", g.mixc(nose, I["Color"], g.cmul(I["Base Color"], (1.24, 1.03, 1.01, 1)))), **{"Nose Shadow": nose})
    return g.ng


def build_face():
    """SP Face — SDF face shadow.  Channel semantics (DEDUCED from threshold probing, see analysis/sdf_probe.png):
       SDF.R : lit region for light on the Head-Right side, valid for light azimuth 90..180 deg from forward  (theta = 1-p)
       SDF.G : lit region for light azimuth 0..90 deg                                                       (theta = 2-p)
       with p = 2*(1 - alpha/pi), alpha = angle between horizontal light dir and head forward.
       Left side = same maps sampled with mirrored U (SDF Flipped).
       DynAO.R/B = lateral cheek gradients (SSS/AO on the shade side), DynAO.A = centre blob;  Specular.R = nose-tip dot, Specular.G = lateral sheen.
       Lighting Blend Mask.R = weight toward smooth lambert (mouth region)."""
    ins = [("Base Color", "color", (0.9, 0.75, 0.7, 1)),
           ("SDF", "color", (0.5, 0.5, 0, 1)), ("SDF Flipped", "color", (0.5, 0.5, 0, 1)),
           ("Center Mask", "float", 0.0), ("Shadow Fade", "float", 0.7),
           ("DynAO", "color", (0, 0, 0, 1)), ("Specular", "color", (0, 0, 0, 1)), ("LB Mask", "color", (0, 1, 1, 1)),
           ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("Head Forward", "vector", (0, -1, 0)), ("Head Right", "vector", (1, 0, 0)),
           ("SDF Smooth", "float", 0.15), ("Terminator Color", "color", (1, 0.567, 0.448, 1)), ("Terminator Blend", "float", 1.5),
           ("Substance Color", "color", (0.911, 0.466, 0.422, 1)), ("SSS Strength", "float", 0.5),
           ("Highlight Light", "float", 0.6), ("Highlight Shade", "float", 0.3),
           ("Shade Tint", "color", (0.88, 0.77, 0.72, 1)), ("Fill", "float", 0.55), ("Reference Intensity", "float", 3.0),
           ("Rim Light Intensity", "float", 0.1), ("Rim Shade Intensity", "float", 0.04), ("Rim Exponent", "float", 3.0),
           ("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7)), ("Flip Side", "float", 0.0), ("Front Bias", "float", 0.6), ("Skin Gain", "float", 1.45), ("Skin Desat", "float", 0.42), ("Shade Desat", "float", 0.0), ("Debug", "int", 0)]
    g = G("SP Face", ins, [("Shader", "shader"), ("Color", "color"), ("Lit", "float")], compact=True)
    I = g.inp
    base = I["Base Color"]
    g.section("1 · Light", "LIGHT", "Rig bone 'Light Direction', or the scene lights")
    light = g.use("SP Light Setup", "Use Rig Light", "Rig Light Dir")
    ldir, key = light["Light Dir"], light["Key Color"]

    g.section("2 · Painted Shadow", "SHADOW", "The shape comes from the SDF map")
    fdir = g.use("SP Face Light", "Head Forward", "Front Bias", **{"Light Dir": ldir})["Face Light Dir"]
    sdf = g.use("SP Face SDF", "SDF", "SDF Flipped", "Head Forward", "Head Right", "SDF Smooth", **{"Light Dir": fdir})
    painted = sdf["Lit SDF"]

    g.section("3 · Light & Shade", "SHADING", "Lit = light / shade mask")
    soft = g.sepc(I["LB Mask"])[0]
    lit = g.use("SP Lighting", "Normal", "Shade Tint", "Fill", "Reference Intensity", AO=1.0, **{"Light Dir": ldir, "Key Color": key, "Ambient Color": light["Ambient Color"],
                "Soft Blend": soft, "Ramp Threshold": 0.5, "Ramp Softness": 0.04, "Lit Override": painted, "Override Weight": g.tag("Painted Shadow Weight", g.inv(soft))})
    m = lit["Lit"]
    col = g.tag("Lit Base Color", g.cmul(base, lit["Light"]))

    use_debug = os.environ.get("SP_SHADER_DEBUG") == "1"
    if use_debug:
        g.section("Debug", "DEBUG", "Debug = 0 changes nothing", early=True)
        debug = g.use("SP Face Debug", "Debug", Lit=m, **{"Half Phase": g.tag("Half Phase", g.mul(sdf["Phase"], 0.5)), "Painted Shadow": painted,
                      "SDF Sample": sdf["SDF Sample"], "Light Dir": ldir})

    g.section("4 · Shadow Color", "SKIN", "Softer cast shadows, pink border, skin glow")
    shade = g.use("SP Face Shadow Color", "Base Color", "Center Mask", "Shadow Fade", "Terminator Color", "Terminator Blend", "DynAO", "Substance Color",
                  "SSS Strength", Color=col, Lit=m, **{"Painted Shadow": painted, "Right Side": sdf["Right Side"]})
    col = shade["Color"]

    g.section("5 · Nose Highlight & Rim Light", "SPECULAR", "Dot on the nose, light around the face")
    dot = g.tag("Nose Dot", g.sepc(I["Specular"])[0])
    amount = g.tag("Highlight Strength", g.mul(g.mul(dot, g.mixf(m, I["Highlight Shade"], I["Highlight Light"])), 0.75))
    col = g.tag("+ Nose Highlight", g.cadd_scaled(col, g.cmul(base, (1.0, 0.96, 0.92, 1)), amount))
    view = g.node("ShaderNodeNewGeometry").outputs["Incoming"]
    rim = g.use("SP Rim Lighting", "Normal", "Rim Light Intensity", "Rim Shade Intensity", "Reference Intensity", View=view, Lit=m, Exponent=I["Rim Exponent"],
                **{"Light Dir": ldir, "Key Color": key})["Rim"]
    col = g.tag("+ Rim Light", g.cadd(col, rim))

    g.section("6 · Skin Tone", "SKIN", "Same tone as the body, then weather and nose shadow")
    col = g.use("SP Skin Tone", "Skin Gain", "Skin Desat", "Shade Desat", Color=col, Lit=m)["Color"]
    col = g.use("SP Skin Weather", Color=col)["Color"]
    nose = g.use("SP Nose Shadow", "Base Color", "Center Mask", "Head Forward", Color=col, **{"Painted Shadow": painted, "Light Dir": ldir})
    col = nose["Color"]

    g.section("7 · Final Color", "GRADE", "Blush, then sun, sky and exposure")
    tone = g.tag("Lit Amount", g.sat(g.add(m, g.mad(shade["Softening"], 0.96, nose["Nose Shadow"]))))
    col = response(g, col, tone)
    if use_debug:
        col = g.tag("Final or Debug View", g.mixc(debug["On"], col, debug["View"]))
    from .lighting import panel_ambient_tint
    col = panel_ambient_tint(g, col)
    em = g.node("ShaderNodeEmission"); g.set(em.inputs["Color"], col)
    g.out(Shader=em.outputs[0], Color=col, Lit=m)
    return g.ng
