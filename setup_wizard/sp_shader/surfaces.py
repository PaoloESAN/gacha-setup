import os
from . import rain, silk
from .atmosphere import response
import bpy, math
from .dsl import G

def _analytic_glossy(g, color, rough, normal, light_dir=None, key_color=None):
    """Fast analytic Blinn-Phong/GGX specular replacement for BSDF_GLOSSY + ShaderToRGB."""
    V = g.node("ShaderNodeNewGeometry").outputs["Incoming"]
    if light_dir is None:
        at = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_LightDir")
        v = at.outputs["Vector"]
        light_dir = g.vnorm(g.mixv(g.gt(g.vmath("LENGTH", v), 0.001), (0.35, -0.8, 0.48), v))
    H = g.vnorm(g.vadd(V, light_dir))
    ndh = g.sat(g.vdot(normal, H))
    ndl = g.sat(g.vdot(normal, light_dir))
    r = g.sat(rough)
    sm = g.inv(r)
    exp = g.lerp(r, 96.0, 4.0)
    lobe = g.mul(g.pw(ndh, exp), g.mul(g.mad(g.mul(sm, sm), 0.85, 0.15), g.smooth(ndl, -0.05, 0.25)))
    if key_color is not None:
        col = g.cmul(color, g.cscale(key_color, 0.35))
    else:
        col = color
    return g.cscale(col, lobe)

def build_fabric():
    """SP Fabric — dielectric surface (cloth, leather, plastic): lit diffuse + Fresnel-weighted analytic highlight."""
    g = G("SP Fabric",
          [("Base Color", "color", (0.8, 0.8, 0.8, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("Light", "color", (1, 1, 1, 1)), ("Roughness", "float", 0.6), ("Spec Strength", "float", 1.0), ("Satin", "float", 0.0), ("Highlight Tint", "float", 0.0),
           ("Light Dir", "vector", (0, -0.7, 0.7)), ("Key Color", "color", (3, 3, 3, 1))],
          [("Color", "color")], compact=True)
    g.section("Diffuse", "SHADING")
    diff = g.tag("Lit Base Color", g.cmul(g.inp["Base Color"], g.inp["Light"]))
    g.section("Highlight", "SPECULAR")
    # Blender inverts the IOR on back faces, which turns the inside of single-layer cloth into a mirror. Inverting it first cancels that.
    inside = g.node("ShaderNodeNewGeometry").outputs["Backfacing"]
    fr = g.node("ShaderNodeFresnel"); g.set(fr.inputs["IOR"], g.tag("Same IOR on Both Sides", g.lerp(inside, 1.45, 1.0 / 1.45)))
    g.ng.links.new(g.inp["Normal"], fr.inputs["Normal"])
    s = _analytic_glossy(g, (1, 1, 1, 1), g.inp["Roughness"], g.inp["Normal"], g.inp["Light Dir"], g.inp["Key Color"])
    # Satin term for coated/smooth fabrics (in-game coat sheen); weight (1-roughness)^2 so rough wool/knit stays matte  [A]
    sm = g.tag("Smoothness", g.sub(1.0, g.inp["Roughness"]))
    spec = g.tag("Fresnel + Satin", g.cscale(s, g.add(g.mul(fr.outputs[0], g.inp["Spec Strength"]), g.mul(g.mul(sm, sm), g.inp["Satin"]))))
    # Cloth whose highlight takes its own color: black stays black, pale cloth does not change.
    own = g.tag("Cloth Color", g.vmath("MINIMUM", g.cscale(g.inp["Base Color"], 2.5), (1.0, 1.0, 1.0)))
    spec = g.tag("Tinted Highlight", g.cmul(spec, g.mixc(g.inp["Highlight Tint"], (1, 1, 1, 1), own)))
    spec = g.tag("Highlight · Limited", g.vscale(spec, g.div(1.0, g.mad(g.lum(spec), 3.2, 1.0))))
    g.section("Combine", "SHADING")
    g.out(Color=g.cadd(diff, spec))
    return g.ng

def build_metal_studio():
    """Small studio reflected by the metals: sky, ground, dark horizon, key softbox and back light.
    Built from the light of the character, so it follows the scene without needing an HDRI.   [APPROXIMATION of the game's reflection capture]"""
    g = G("SP Metal Studio", [("Reflection", "vector", (0, 0, 1), {"hide_value": True}), ("Light Dir", "vector", (0, 0, 1), {"hide_value": True}),
                              ("Key", "color", (1, 1, 1, 1)), ("Ambient", "color", (.1, .1, .1, 1)), ("Roughness", "float", 0.3),
                              ("Horizon Dark", "float", 0.7), ("Sky Gain", "float", 1.6)], [("Studio", "color")], compact=True)
    I = g.inp
    key, amb, rough, R = I["Key"], I["Ambient"], I["Roughness"], I["Reflection"]
    g.section("1 · Sky & Ground", "LIGHT", "Bright above, dark below")
    up = g.sepxyz(R)[2]
    # wider transition for rough metals
    wsm = g.tag("Horizon Softness", g.add(0.12, g.mul(rough, 0.5)))
    t = g.tag("Ground to Sky", g.smooth(up, g.sub(0.05, wsm), g.add(0.05, wsm)))
    sky = g.tag("Sky Color", g.cscale(g.cadd(amb, g.cscale(key, 0.25)), g.mul(I["Sky Gain"], 1.6)))
    ground = g.tag("Ground Color", g.cscale(amb, 0.1))
    env = g.tag("Sky + Ground", g.mixc(t, ground, sky))
    g.section("2 · Dark Horizon", "SHADOW", "The dark band that makes it look like chrome")
    # the signature chrome contrast, faded by roughness
    band = g.tag("Horizon Band", g.math("EXPONENT", g.mul(g.mul(g.mul(up, up), -1.0), g.div(1.0, g.add(0.01, g.add(0.03, g.mul(rough, 0.2)))))))
    env = g.tag("With Dark Horizon", g.cscale(env, g.sub(1.0, g.mul(g.mul(band, I["Horizon Dark"]), g.inv(rough)))))
    g.section("3 · Key Softbox", "SPECULAR", "Main light. Bigger on rough metal")
    # size grows with roughness
    cl = g.tag("Reflection · Light", g.vdot(R, I["Light Dir"]))
    lo = g.sub(0.93, g.mul(rough, 0.55)); hi = g.sub(0.995, g.mul(rough, 0.25))
    box = g.tag("Softbox Shape", g.mul(g.smooth(cl, lo, hi), g.sub(1.0, g.mul(rough, 0.5))))
    env = g.tag("With Key Softbox", g.cadd(env, g.cscale(key, g.mul(box, 2.0))))
    g.section("4 · Back Light", "RIM", "Thin light on the edges")
    # cool back/top strip for edge definition
    back = g.tag("Back Light Direction", g.vnorm(g.vmath("MULTIPLY_ADD", I["Light Dir"], (-1.0, -1.0, 0.0), (0.0, 0.0, 0.6))))
    cb = g.tag("Reflection · Back Light", g.vdot(R, back))
    g.out(Studio=g.tag("With Back Light", g.cadd(env, g.cscale(amb, g.mul(g.smooth(cb, 0.85, 0.99), 1.2)))))
    return g.ng


def build_metal_matcap():
    """Chrome matcap (game texture T_Matcap_26), sampled with the view-space normal: bright metal whatever the scene world."""
    g = G("SP Metal Matcap", [("Base Color", "color", (0.8, 0.8, 0.8, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
                              ("Light", "color", (1, 1, 1, 1)), ("Matcap Gain", "float", 1.0), ("Highlight Tint", "float", 0.0)], [("Matcap", "color")], compact=True)
    I = g.inp
    from .matbuild import metal_matcap_image
    img = metal_matcap_image()
    g.section("1 · Read the Matcap", "INPUT")
    vt = g.node("ShaderNodeVectorTransform", vector_type="NORMAL", convert_from="WORLD", convert_to="CAMERA")
    g.ng.links.new(I["Normal"], vt.inputs["Vector"])        # by name: Blender 5.3 has a hidden input before it
    uv = g.tag("Matcap UV", g.vmath("MULTIPLY_ADD", vt.outputs[0], (0.5, 0.5, 0.0), (0.5, 0.5, 0.0)))
    tx = g.node("ShaderNodeTexImage", image=img, interpolation="Linear", extension="EXTEND"); tx.label = "Metal Matcap"; g.ng.links.new(uv, tx.inputs["Vector"])
    g.section("2 · Tint & Light", "METAL")
    lf = g.tag("Light on Matcap", g.lerp(g.sat(g.lum(I["Light"])), 0.45, 1.0))
    tint = g.tag("Metal Tint", g.mixc(g.mul(0.045, g.inv(I["Highlight Tint"])), I["Base Color"], (1, 1, 1, 1)))
    g.out(Matcap=g.tag("Tinted Matcap", g.cscale(g.cmul(tx.outputs["Color"], tint), g.mul(I["Matcap Gain"], lf))))
    return g.ng


def build_metal():
    """SP Metal — conductor lit by its own small studio and a matcap instead of the scene world, which reflected as a flat grey veil."""
    g = G("SP Metal",
          [("Base Color", "color", (0.8, 0.8, 0.8, 1)), ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("Light", "color", (1, 1, 1, 1)), ("Roughness", "float", 0.3), ("Reflection Gain", "float", 1.0),
           ("Diffuse Floor", "float", 0.1), ("Light Dir", "vector", (0, 0, 1)), ("Key Color", "color", (3, 3, 3, 1)), ("Ambient Color", "color", (0.3, 0.3, 0.3, 1)),
           ("Reference Intensity", "float", 2.5), ("Scene Reflection", "float", 0.18), ("Horizon Dark", "float", 0.7), ("Sky Gain", "float", 1.6), ("Matcap Mix", "float", 0.72), ("Matcap Gain", "float", 1.0), ("Highlight Tint", "float", 0.0)],
          [("Color", "color")], compact=True)
    I = g.inp
    N = I["Normal"]
    g.section("1 · Reflection Direction", "INPUT", "Where the surface reflects")
    V = g.node("ShaderNodeNewGeometry").outputs["Incoming"]
    ndv = g.tag("Normal · View", g.sat(g.vdot(N, V)))
    R = g.tag("Reflection Direction", g.vnorm(g.vsub(g.vscale(N, g.mul(ndv, 2.0)), V)))
    rough = g.tag("Roughness", g.sat(I["Roughness"]))
    g.section("2 · Light Colors", "LIGHT", "Brought back to about 1")
    unit = g.tag("1 / Reference", g.div(1.0, I["Reference Intensity"]))
    key = g.tag("Key / Reference", g.cscale(I["Key Color"], unit))
    amb = g.tag("Ambient / Reference", g.cscale(I["Ambient Color"], unit))
    g.section("3 · Studio Reflection", "SPECULAR", "Built-in studio, plus a little of the scene")
    env = g.sub_group("SP Metal Studio", Reflection=R, Key=key, Ambient=amb, Roughness=rough, **{"Light Dir": I["Light Dir"],
                      "Horizon Dark": I["Horizon Dark"], "Sky Gain": I["Sky Gain"]}).outputs["Studio"]
    studio = g.tag("Studio Reflection", g.cmul(env, g.tag("Metal Tint", g.mixc(g.mul(0.25, g.inv(I["Highlight Tint"])), I["Base Color"], (1, 1, 1, 1)))))
    refl = g.tag("Studio + Scene", g.mixc(I["Scene Reflection"], studio, _analytic_glossy(g, I["Base Color"], rough, N, I["Light Dir"], I["Key Color"])))
    g.section("4 · Matcap", "METAL", "Chrome picture, softer on rough metal")
    mc = g.sub_group("SP Metal Matcap", **{k: I[k] for k in ("Base Color", "Normal", "Light", "Matcap Gain", "Highlight Tint")}).outputs["Matcap"]
    # Preserve material colour on conductors. Reduce mirror contrast as roughness rises.
    mc = g.tag("Matcap · Roughness Fade", g.mixc(g.mul(rough, 0.66), mc, g.cscale(studio, 0.48)))
    refl = g.tag("Reflection + Matcap", g.mixc(I["Matcap Mix"], refl, mc))
    g.section("5 · Sharp Glints", "SPECULAR", "Thin bright lines on smooth metal")
    # Narrow sky reflections on smooth metal. Keep rough gear close to the diffuse response.
    up = g.sepxyz(R)[2]
    sky_strip = g.tag("Sky Strip Shape", g.pw(g.sat(g.mad(g.absv(g.sub(up, 0.38)), -2.8, 1)), 4))
    sky_strip = g.tag("Sky Strip Strength", g.mul(g.mul(sky_strip, g.pw(g.inv(rough), 2)), 0.85))
    refl = g.tag("With Sky Strip", g.cadd_scaled(refl, g.cmul(I["Base Color"], key), sky_strip))
    cl = g.tag("Reflection · Light", g.vdot(R, I["Light Dir"]))
    glint = g.tag("Light Glint", g.mul(g.pw(g.sat(cl), g.lerp(rough, 110, 12)), g.inv(rough)))
    refl = g.tag("With Light Glint", g.cadd_scaled(refl, g.cmul(key, g.mixc(I["Highlight Tint"], (1, 1, 1, 1), I["Base Color"])), g.mul(glint, 2.1)))
    g.section("6 · Combine", "SHADING", "Reflections + base color")
    diff = g.tag("Diffuse Floor", g.cscale(g.cmul(I["Base Color"], I["Light"]), I["Diffuse Floor"]))
    g.out(Color=g.cadd_scaled(diff, refl, I["Reflection Gain"]))
    return g.ng


def build_light_setup():
    """One light direction and its colours, driven directly by the rig Light Direction bone (SP_LightDir)."""
    g = G("SP Light Setup", [("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7))],
          [("Light Dir", "vector"), ("Key Color", "color"), ("Ambient Color", "color")], compact=True)
    g.section("Rig Light", "LIGHT")
    probe = g.sub_group("SP Light Probe")
    g.out(**{"Light Dir": probe.outputs["Light Dir"], "Key Color": probe.outputs["Key Color"], "Ambient Color": probe.outputs["Ambient Color"]})
    return g.ng


def build_mix():
    """Occlusion and felt on fabric, answer of both materials to an overcast sky, then the choice between them."""
    g = G("SP Fabric Metal Mix", [("Fabric", "color", (.5, .5, .5, 1)), ("Metal", "color", (.5, .5, .5, 1)), ("Metallic", "float", 0.0),
                                  ("Base Color", "color", (.8, .8, .8, 1)), ("AO", "float", 1.0), ("Roughness", "float", 0.6),
                                  ("Felt", "float", 0.0), ("Lit", "float", 1.0)], [("Color", "color")], compact=True)
    I = g.inp
    g.section("1 · Fabric: Felt & AO", "SHADING")
    fabric = g.tag("Fabric × AO", g.cscale(I["Fabric"], g.lerp(I["AO"], 0.50, 1.04)))
    # Felt softens the transition on the hat crown, especially near grazing angles.
    felt = g.tag("Felt Mask", g.mul(I["Felt"], g.smooth(I["Roughness"], 0.47, 0.74)))
    fabric = g.tag("Fabric + Felt", g.cadd_scaled(fabric, (1.0, 1.0, 0.65), g.mul(felt, 0.013)))
    g.section("2 · Fabric Under Clouds", "WEATHER")
    # Diffuse skylight fills folds on pale textiles.
    rain_level = g.sub_group("SP Atmosphere").outputs["Rain"]
    pale = g.tag("Pale Fabric", g.smooth(g.lum(I["Base Color"]), 0.37, 0.72))
    lift = g.tag("Skylight in Folds", g.mul(pale, g.mad(g.tag("In Shade", g.inv(I["Lit"])), 0.31, 0.15)))
    gain = g.tag("Cloud Gain", g.cscale((1.01, 1.025, 1.04), g.add(1.0, lift)))
    gain = g.tag("Cloud Gain · Felt", g.mixc(I["Felt"], gain, (0.73, 0.79, 0.94, 1)))
    fabric = g.tag("Final Fabric", g.cmul(fabric, g.mixc(rain_level, (1, 1, 1, 1), gain)))
    g.section("3 · Metal Under Clouds", "METAL")
    # The hard source in polished metal is weaker under cloud cover, leaving warm narrow glints.
    glint = g.tag("Metal Glints", g.smooth(g.lum(I["Metal"]), 0.38, 1.20))
    gain = g.tag("Cloud Gain · Metal", g.mixc(glint, (0.69, 0.66, 0.53, 1), (1.50, 1.28, 0.95, 1)))
    metal = g.tag("Final Metal", g.cmul(I["Metal"], g.mixc(rain_level, (1, 1, 1, 1), gain)))
    g.section("4 · Choose by Metallic", "SHADING")
    g.out(Color=g.tag("Fabric / Metal", g.mixc(I["Metallic"], fabric, metal)))
    return g.ng


def build_master():
    """SP Master Shader — body/cloth/metal/skin-class surface: probe -> lighting -> fabric|metal by MRA.R -> rim -> alpha clip."""
    ins = [("Base Color", "color", (0.8, 0.8, 0.8, 1)), ("Alpha", "float", 1.0), ("Clip", "float", 0.3333),
           ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("MRA", "color", (0, 0.6, 1, 1)), ("Metallic Scale", "float", 1.0), ("Roughness Bias", "float", 0.0),
           ("Soft Blend", "float", 0.7), ("Ramp Threshold", "float", 0.5), ("Ramp Softness", "float", 0.05),
           ("Shade Tint", "color", (0.62, 0.64, 0.76, 1)), ("Fill", "float", 0.45), ("Reference Intensity", "float", 3.2),
           ("Rim Light Intensity", "float", 0.2), ("Rim Shade Intensity", "float", 0.06), ("Rim Exponent", "float", 3.0),
           ("Rim Color", "color", (1, 1, 1, 1)), ("Spec Strength", "float", 0.25), ("Satin", "float", 0.42), ("Highlight Tint", "float", 0.0), ("Metal Reflection", "float", 1.0), ("Volume", "float", 0.46),
           ("Felt", "float", 0.0), ("Emission", "color", (0, 0, 0, 1)),
           ("Use Rig Light", "float", 1.0), ("Rig Light Dir", "vector", (0, -0.7, 0.7)), ("Shadow Strength", "float", 1.0), ("Debug", "int", 0)]
    g = G("SP Master Shader", ins + rain.SOCKETS + silk.SOCKETS, [("Shader", "shader"), ("Color", "color"), ("Lit", "float")], compact=True)
    I = g.inp
    same = lambda *names: {n: I[n] for n in names}

    g.section("1 · Light", "LIGHT", "Rig bone 'Light Direction', or the scene lights")
    light = g.sub_group("SP Light Setup", **same("Use Rig Light", "Rig Light Dir")).outputs
    colors = {k: light[k] for k in ("Light Dir", "Key Color", "Ambient Color")}
    view = g.node("ShaderNodeNewGeometry").outputs["Incoming"]

    g.section("2 · MRA Texture", "INPUT", "Red = metal, green = roughness, blue = occlusion")
    red, green, ao = g.sepc(I["MRA"])
    metallic = g.tag("Metallic", g.sat(g.mul(red, I["Metallic Scale"])))
    rough = g.tag("Roughness", g.sat(g.add(green, I["Roughness Bias"])))

    g.section("3 · Rain", "WEATHER", "Does nothing when the weather is dry")
    wet = rain.layer(g, I["Normal"], view, light["Light Dir"], rough)

    g.section("4 · Light & Shade", "SHADING", "Lit = light / shade mask")
    lit = g.sub_group("SP Lighting", AO=ao, **colors, **same("Normal", "Soft Blend", "Ramp Threshold", "Ramp Softness", "Shade Tint",
                      "Fill", "Reference Intensity", "Shadow Strength", "Volume")).outputs

    g.section("5 · Fabric & Metal", "METAL", "Both are computed, Metallic chooses")
    surface = dict(Light=lit["Light"], Roughness=wet["Roughness"], **same("Base Color", "Normal"))
    fabric = g.sub_group("SP Fabric", **surface, **same("Spec Strength", "Satin", "Highlight Tint"),
                         **{"Light Dir": light["Light Dir"], "Key Color": light["Key Color"]}).outputs["Color"]
    # Shiny cloth is painted slightly metallic. Real metal keeps its white reflections.
    cloth = g.tag("Tint on Metallic Cloth", g.mul(I["Highlight Tint"], g.inv(g.smooth(metallic, 0.5, 0.85))))
    metal = g.sub_group("SP Metal", **surface, **colors, **same("Reference Intensity"), **{"Highlight Tint": cloth, "Reflection Gain": I["Metal Reflection"]}).outputs["Color"]
    col = g.sub_group("SP Fabric Metal Mix", Fabric=fabric, Metal=metal, Metallic=metallic, AO=ao, Roughness=wet["Roughness"],
                      Lit=lit["Lit"], **same("Base Color", "Felt")).outputs["Color"]

    use_debug = os.environ.get("SP_SHADER_DEBUG") == "1"
    if use_debug:
        g.section("Debug", "DEBUG", "Debug = 0 changes nothing")
        debug = g.sub_group("SP Surface Debug", Fabric=fabric, Metal=metal, Metallic=metallic, Film=wet["Film"], Drops=wet["Drop Mask"],
                            Lit=lit["Lit"], Light=lit["Light"], **colors, **same("Debug", "Reference Intensity", "Base Color", "Normal")).outputs

    g.section("6 · Silk", "SPECULAR", "Tights and silk only")
    layer = g.sub_group("SP Silk", **{k: I[k] for k, *_ in silk.SOCKETS}, Color=col, Albedo=I["Base Color"], Normal=I["Normal"],
                        Light=light["Light Dir"], Lit=lit["Lit"]).outputs

    g.section("7 · Rim Light & Emission", "RIM", "Light around the silhouette")
    rim = g.sub_group("SP Rim Lighting", Lit=lit["Lit"], View=view, Exponent=I["Rim Exponent"], **{k: light[k] for k in ("Light Dir", "Key Color")},
                      **same("Normal", "Rim Light Intensity", "Rim Shade Intensity", "Rim Color", "Reference Intensity")).outputs["Rim"]
    rim = g.tag("Rim Under Silk", g.cscale(rim, g.lerp(layer["Weight"], 1.0, 0.38)))
    col = g.tag("+ Emission", g.cadd(g.tag("+ Rim Light", g.cadd(layer["Color"], rim)), I["Emission"]))
    if use_debug:
        shown = g.tag("View 6 · Rim Light", g.mixc(g.tag("Debug = 6", g.math("COMPARE", I["Debug"], 6.0, 0.5)), debug["View"], rim))

    g.section("8 · Final Color", "GRADE", "Water on top, then sun, sky and exposure")
    col = response(g, g.tag("+ Water", rain.finish(g, col, wet)), lit["Lit"], layer["Weight"])
    if use_debug:
        col = g.tag("Final or Debug View", g.mixc(debug["On"], col, shown))

    g.section("9 · Transparency", "ALPHA", "Hidden where Alpha is below Clip")
    from .lighting import panel_ambient_tint
    col = panel_ambient_tint(g, col)
    em = g.node("ShaderNodeEmission"); g.set(em.inputs["Color"], col)
    clear = g.node("ShaderNodeBsdfTransparent")
    mix = g.node("ShaderNodeMixShader"); g.set(mix.inputs[0], g.tag("Alpha Clip", g.gt(I["Alpha"], I["Clip"])))
    g.ng.links.new(clear.outputs[0], mix.inputs[1]); g.ng.links.new(em.outputs[0], mix.inputs[2])
    g.out(Shader=mix.outputs[0], Color=col, Lit=lit["Lit"])
    return g.ng
