import os
from .atmosphere import response
import bpy, math
from .dsl import G

def build_parallax():
    g = G("SP Eye Parallax", [("UV", "vector", (0, 0, 0)), ("Strength", "float", 0.1), ("Center", "vector", (0.5, 0.5, 0))], [("UV", "vector"), ("Tangent Light", "vector")], compact=True)
    g.section("1 · View Along the Eye", "INPUT")
    geo = g.node("ShaderNodeNewGeometry")
    tan = g.node("ShaderNodeTangent", direction_type="UV_MAP", uv_map="UV0")
    T = tan.outputs["Tangent"]; B = g.tag("Bitangent", g.vnorm(g.vcross(geo.outputs["Normal"], T))); V = geo.outputs["Incoming"]
    vx = g.tag("View · Tangent", g.vdot(V, T)); vy = g.tag("View · Bitangent", g.vdot(V, B))
    g.section("2 · UV Offset", "SHADING", "The iris moves with the camera")
    off = g.tag("UV Offset", g.combxyz(g.mul(vx, g.mul(g.inp["Strength"], -0.25)), g.mul(vy, g.mul(g.inp["Strength"], -0.25)), 0.0))
    g.out(**{"UV": g.vadd(g.inp["UV"], off), "Tangent Light": g.combxyz(vx, vy, 0.0)})
    return g.ng

def build_iris():
    g = G("SP Iris", [("Base Color", "color", (0.5, 0.35, 0.1, 1)), ("Light", "color", (1, 1, 1, 1)), ("Lit", "float", 1.0),
           ("Light Dir", "vector", (0, -.7, .7), {"hide_value": True}), ("Head Forward", "vector", (0, -1, 0), {"hide_value": True}),
           ("Caustic", "color", (0, 0, 0, 1)), ("Caustic Tint", "color", (0.391, 0.229, 0.039, 1)), ("Caustic Light Strength", "float", 2.0),
           ("Caustic Shade Strength", "float", 1.0), ("Caustic Add", "float", 1.2)], [("Color", "color"), ("Caustic", "color")], compact=True)
    I = g.inp
    m = I["Lit"]
    g.section("1 · Color & Caustic", "SHADING", "Caustic = light gathered at the bottom of the iris")
    mask = g.sepc(I["Caustic"])[0]
    strength = g.tag("Caustic Strength", g.mixf(m, I["Caustic Shade Strength"], I["Caustic Light Strength"]))
    caustic = g.tag("Caustic Light", g.cscale(I["Caustic Tint"], g.mul(g.mul(mask, strength), I["Caustic Add"])))
    col = g.tag("Lit Iris + Caustic", g.cadd_scaled(g.cmul(I["Base Color"], I["Light"]), caustic, g.lerp(m, 0.55, 1.0)))
    g.section("2 · When to Lift the Shade", "LIGHT", "Outdoors, light from the front, less under rain")
    weather = g.sub_group("SP Atmosphere").outputs
    front = g.tag("Light From the Front", g.smooth(g.vdot(I["Light Dir"], I["Head Forward"]), -0.18, 0.55))
    scatter = g.tag("Lift Amount", g.mul(g.mul(g.tag("Outdoor", g.inv(weather["Menu"])), front), g.lerp(weather["Rain"], 1.0, 0.28)))
    g.section("3 · Readable in Shade", "SHADING", "Keeps the painted pupil and gradients")
    red, _, blue = g.sepc(I["Base Color"])
    blue = g.tag("Blue Iris Mask", g.smooth(g.sub(blue, red), 0.01, 0.17))
    lift = g.tag("Shade Lift", g.mul(scatter, g.lerp(blue, 0.028, 0.118)))
    col = g.tag("With Shade Lift", g.cadd_scaled(col, g.mixc(blue, (1.0, 0.73, 0.38, 1), (0.54, 1.0, 0.84, 1)), lift))
    col = g.tag("With Caustic Lift", g.cadd_scaled(col, (0.8, 0.95, 0.72, 1), g.mul(mask, g.mul(scatter, 0.28))))
    g.section("4 · Final Color", "GRADE", "Sun, sky and exposure")
    g.out(Color=response(g, col, g.mx(m, scatter)), Caustic=caustic)
    return g.ng


def build_eyes():
    """SP Eyes — one group for the 4 eye layers of Silver Palace (Mode 0 Pupil/iris [Masked], 1 Cornea [Translucent matcap],
    2 IrisRing [Additive], 3 LashShadow [Modulate]).  Eye lighting uses the SAME face SDF phase as the skin (confirmed: the MI
    binds 'SDF Shadow Map' = Face01_A_SDF to Pupil/Cornea/IrisRing)."""
    ins = [("Mode", "int", 0), ("Base Color", "color", (0.5, 0.35, 0.1, 1)), ("Alpha", "float", 1.0), ("Clip", "float", 0.3333),
           ("Emission Tex", "color", (0, 0, 0, 1)), ("Matcap", "color", (0.4, 0.4, 0.4, 0.1)), ("Matcap Alpha", "float", 0.1),
           ("Caustic", "color", (0, 0, 0, 1)), ("Caustic Tint", "color", (0.391, 0.229, 0.039, 1)),
           ("SDF", "color", (0.5, 0.5, 0, 1)), ("SDF Flipped", "color", (0.5, 0.5, 0, 1)),
           ("Head Forward", "vector", (0, -1, 0)), ("Head Right", "vector", (1, 0, 0)), ("Tangent Light", "vector", (0, 0, 0)),
           ("SDF Smooth", "float", 0.15), ("Light Roughness", "float", 0.35), ("Shade Roughness", "float", 0.45),
           ("Caustic Light Strength", "float", 2.0), ("Caustic Shade Strength", "float", 1.0), ("Caustic Add", "float", 1.2),
           ("Matcap Light", "float", 4.5), ("Matcap Shade", "float", 3.0), ("Opacity", "float", 0.6), ("Emissive Add", "float", 1.0),
           ("Shade Tint", "color", (0.9, 0.8, 0.7, 1)), ("Fill", "float", 0.9), ("Reference Intensity", "float", 1.2),
           ("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7)), ("Debug", "int", 0)]
    g = G("SP Eyes", ins, [("Shader", "shader"), ("Color", "color"), ("Lit", "float")], compact=True)
    I = g.inp
    g.section("1 · Light", "LIGHT", "Rig bone 'Light Direction', or the scene lights")
    light = g.use("SP Light Setup", "Use Rig Light", "Rig Light Dir")

    g.section("2 · Light & Shade", "SHADOW", "Same painted shadow as the face")
    painted = g.use("SP Face SDF", "SDF", "SDF Flipped", "Head Forward", "Head Right", "SDF Smooth", **{"Light Dir": light["Light Dir"]})["Lit SDF"]
    lit = g.use("SP Lighting", "Shade Tint", "Fill", "Reference Intensity", Normal=g.node("ShaderNodeNewGeometry").outputs["Normal"], AO=1.0,
                **{k: light[k] for k in ("Light Dir", "Key Color", "Ambient Color")}, **{"Soft Blend": 0.0, "Lit Override": painted, "Override Weight": 1.0})
    m = lit["Lit"]

    from .lighting import panel_ambient_tint

    def emission(color):
        node = g.node("ShaderNodeEmission"); g.set(node.inputs["Color"], panel_ambient_tint(g, color))
        return node.outputs[0]

    def mix_shader(fac, a, b):
        node = g.node("ShaderNodeMixShader"); g.set(node.inputs[0], fac); g.set(node.inputs[1], a); g.set(node.inputs[2], b)
        return node.outputs[0]

    g.section("Mode 0 · Iris", "SHADING", "Painted iris, hidden where Alpha is below Clip")
    iris = g.use("SP Iris", "Base Color", "Head Forward", "Caustic", "Caustic Tint", "Caustic Light Strength", "Caustic Shade Strength", "Caustic Add",
                 Light=lit["Light"], Lit=m, **{"Light Dir": light["Light Dir"]})
    clear = g.node("ShaderNodeBsdfTransparent").outputs[0]
    layers = [mix_shader(g.tag("Alpha Clip", g.gt(I["Alpha"], I["Clip"])), clear, emission(iris["Color"]))]

    g.section("Mode 1 · Cornea", "SPECULAR", "Moving reflection and painted catchlights")
    from . import cornea
    layers.append(cornea.attach(g.ng, I, m, "Mode 1 · Cornea").outputs["Shader"])

    g.section("Mode 2 · Iris Ring", "SHADING", "Added on top of the iris")
    ring = g.tag("Ring Color", g.cscale(g.cmul(I["Base Color"], lit["Light"]), g.mul(I["Alpha"], I["Opacity"])))
    add = g.node("ShaderNodeAddShader"); g.set(add.inputs[0], g.node("ShaderNodeBsdfTransparent").outputs[0]); g.set(add.inputs[1], emission(ring))
    layers.append(add.outputs[0])

    g.section("Mode 3 · Lash Shadow", "SHADOW", "Darkens what is behind")
    lash = g.node("ShaderNodeBsdfTransparent")
    g.set(lash.inputs["Color"], g.tag("Lash Shadow Color", g.mixc(g.sat(I["Alpha"]), (1, 1, 1, 1), I["Base Color"])))
    layers.append(lash.outputs[0])

    g.section("3 · Choose the Layer", "ALPHA", "Mode is set by each eye material")
    shader = layers[0]
    for number, title in ((1, "Cornea"), (2, "Iris Ring"), (3, "Lash Shadow")):
        chosen = g.tag(f"Mode = {number}", g.math("COMPARE", I["Mode"], float(number), 0.5))
        shader = g.tag(f"Mode {number} · {title}", mix_shader(chosen, shader, layers[number]))

    if os.environ.get("SP_SHADER_DEBUG") == "1":
        g.section("Debug", "DEBUG", "Only on the Color output")
        debug = g.use("SP Eye Debug", "Debug", Lit=m, Caustic=iris["Caustic"], **{"Painted Shadow": painted})
        out_col = g.tag("Iris or Debug View", g.mixc(debug["On"], iris["Color"], debug["View"]))
    else:
        out_col = iris["Color"]
    g.out(Shader=shader, Color=out_col, Lit=m)
    return g.ng
