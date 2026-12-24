import bpy, math
from .dsl import G

def build_light_probe():
    from .control import get_control
    g = G("SP Light Probe", [],
          [("Light Dir", "vector"), ("Key Color", "color"), ("Key Lum", "float"), ("Ambient Color", "color"), ("Ambient Lum", "float")], compact=True)
    g.section("Light Direction", "LIGHT")
    at = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_LightDir"); v = at.outputs["Vector"]
    ldir = g.tag("Light Direction", g.vnorm(g.mixv(g.gt(g.vmath("LENGTH", v), 0.001), (0.35, -0.8, 0.48), v)))
    def ctl(prop, default):
        nd = g.node("ShaderNodeValue"); nd.label = prop; nd.outputs[0].default_value = default
        fc = nd.outputs[0].driver_add("default_value"); d = fc.driver; d.type = "AVERAGE"
        var = d.variables.new(); var.type = "SINGLE_PROP"; var.targets[0].id = get_control(); var.targets[0].data_path = f'["{prop}"]'
        return nd.outputs[0]
    g.section("Character Settings", "INPUT")
    kI, amb, cast, sref = ctl("SP_Key_Intensity", 3.0), ctl("SP_Ambient", 0.15), ctl("SP_Cast_Shadows", 1.0), ctl("SP_Shadow_Ref", 2.6)
    g.section("Received Shadow", "SHADOW")
    d = g.node("ShaderNodeBsdfDiffuse"); g.set(d.inputs["Color"], (1, 1, 1, 1)); g.ng.links.new(ldir, d.inputs["Normal"])
    s2 = g.node("ShaderNodeShaderToRGB"); g.ng.links.new(d.outputs[0], s2.inputs[0])
    e = g.tag("Received Light", g.mul(g.lum(s2.outputs["Color"]), math.pi))
    vis = g.tag("Shadow Visibility", g.smooth(e, g.mul(sref, 0.25), g.mul(sref, 0.7)))
    vis = g.tag("Shadow Visibility · Cast Shadows", g.mixf(cast, 1.0, vis))
    g.section("Light Colors", "SHADING")
    key = g.tag("Key Light", g.cscale(g.cscale((1.0, 0.983, 0.99, 1), kI), vis))
    ambc = g.tag("Ambient Light", g.cscale((0.93, 0.93, 1.13, 1), amb))
    g.out(**{"Light Dir": ldir, "Key Color": key, "Key Lum": g.lum(key), "Ambient Color": ambc, "Ambient Lum": g.lum(ambc)})
    return g.ng


def build_lighting():
    """SP Lighting — toon/soft diffuse lighting driven by the SP Light Probe measurements.
    HYPOTHESIS (deduced): Lighting Blend Mask.R = weight between hard toon ramp (0) and smooth lambert (1)
    (body 0.69, skin 0.41, face 0.08, hair 0.07 mean values)."""
    g = G("SP Lighting",
          [("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("Light Dir", "vector", (0, 0, 1)),
           ("Key Color", "color", (3, 3, 3, 1)),
           ("Ambient Color", "color", (0.3, 0.3, 0.3, 1)),
           ("AO", "float", 1.0),
           ("Soft Blend", "float", 0.0),
           ("Ramp Threshold", "float", 0.5),
           ("Ramp Softness", "float", 0.04),
           ("Shade Tint", "color", (0.62, 0.58, 0.72, 1)),
           ("Fill", "float", 0.6),
           ("Reference Intensity", "float", 4.0),
           ("Lit Override", "float", 0.0), ("Override Weight", "float", 0.0), ("Shadow Strength", "float", 1.0), ("Rolloff", "float", 1.5), ("Volume", "float", 0.0), ("Adapt Ceiling", "float", 1.35)],
          [("Lit", "float"), ("Light", "color"), ("Lit Soft", "float")], compact=True)
    g.section("Light Ramp", "SHADOW")
    c = g.tag("Normal · Light", g.vdot(g.inp["Normal"], g.inp["Light Dir"]))
    h = g.tag("Half Lambert", g.mad(c, 0.5, 0.5))
    hao = g.tag("Half Lambert × AO", g.mul(h, g.lerp(0.35, 1.0, g.inp["AO"])))
    thr, w = g.inp["Ramp Threshold"], g.inp["Ramp Softness"]
    m_toon = g.tag("Toon Ramp", g.smooth(hao, g.sub(thr, w), g.add(thr, w)))
    m_soft = g.tag("Soft Ramp", g.smooth(hao, 0.15, 0.85))
    m_geo = g.tag("Toon / Soft Mix", g.lerp(g.inp["Soft Blend"], m_toon, m_soft))
    m_geo = g.tag("Override Mix (Face SDF)", g.lerp(g.inp["Override Weight"], m_geo, g.inp["Lit Override"]))
    g.section("Light Colors", "LIGHT")
    ref = g.inp["Reference Intensity"]
    key = g.tag("Key / Reference", g.cscale(g.inp["Key Color"], g.div(1.0, ref)))
    amb = g.tag("Ambient / Reference", g.cscale(g.inp["Ambient Color"], g.div(1.0, ref)))
    g.section("Cast Shadows", "SHADOW")
    vis = g.tag("Shadow Visibility", g.smooth(g.div(g.lum(g.inp["Key Color"]), ref), 0.0, 0.5))
    # Eevee shadow-map acne appears at grazing incidence: cast shadows only count where the surface really faces the light
    # (face SDF override keeps full shadows).
    graze_w = g.tag("Facing Light", g.mx(g.smooth(c, 0.0, 0.3), g.inp["Override Weight"]))
    vis = g.tag("Ignore Grazing Angles", g.mixf(graze_w, 1.0, vis))
    vis = g.tag("Shadow Strength", g.mixf(g.inp["Shadow Strength"], 1.0, vis))   # per-material: 0 = ignore cast shadows (meshes with internal shells self-shadow)
    m = g.tag("Lit Mask", g.mul(m_geo, vis))
    g.section("Lit & Shaded Colors", "SHADING")
    d_lit = g.tag("Lit Color", g.cadd(key, amb))
    fill = g.gray2col(g.inp["Fill"])
    d_shade = g.tag("Shade Color", g.cmul(g.inp["Shade Tint"], g.cadd(fill, amb)))
    d_shade = g.tag("Shade × AO", g.cscale(d_shade, g.inp["AO"]))
    # 'Eye adaptation' analogue (the game exposes EyeAdaptionScale): total lit irradiance above a ceiling is normalised so bright scenes do not blow out albedo
    adapt = g.tag("Eye Adaptation", g.div(1.0, g.mx(1.0, g.div(g.lum(d_lit), g.inp["Adapt Ceiling"]))))
    d_lit = g.tag("Lit Color · Adapted", g.cscale(d_lit, adapt)); d_shade = g.tag("Shade Color · Adapted", g.cscale(d_shade, adapt))
    g.section("Combine", "SHADING")
    light = g.tag("Lit / Shade Mix", g.mixc(m, d_shade, d_lit))
    light = g.tag("Volume Gradient", g.cscale(light, g.lerp(g.inp["Volume"], 1.0, g.mul(m_soft, vis))))   # smooth gradient kept under the toon ramp (volume); 0 = pure toon
    g.section("Highlight Roll-off", "GRADE")
    # highlight roll-off (soft shoulder) so very bright scenes do not clip: f(x) = (1-exp(-a x)) / (1-exp(-a)),  f(1)=1
    a = g.inp["Rolloff"]; norm = g.tag("Roll-off Normalisation", g.div(1.0, g.sub(1.0, g.math("EXPONENT", g.mul(a, -1.0)))))
    ch = []
    for c_ in g.sepc(light):
        ch.append(g.mul(g.sub(1.0, g.math("EXPONENT", g.mul(g.mul(c_, a), -1.0))), norm))
    light = g.tag("Diffuse Light", g.combc(*ch))
    g.out(Lit=m, Light=light, **{"Lit Soft": g.mul(m_soft, vis)})
    return g.ng


def build_rim():
    """SP Rim Lighting — fresnel rim, split lit/shade intensities (RimLight Light/Shade Intensity in the MI),
    boosted when the light is behind the subject (contre-jour)."""
    g = G("SP Rim Lighting",
          [("Normal", "vector", (0, 0, 1), {"hide_value": True}),
           ("View", "vector", (0, 0, 1), {"hide_value": True}),
           ("Light Dir", "vector", (0, 0, 1)),
           ("Key Color", "color", (3, 3, 3, 1)),
           ("Lit", "float", 1.0),
           ("Rim Light Intensity", "float", 0.35),
           ("Rim Shade Intensity", "float", 0.12),
           ("Exponent", "float", 3.0),
           ("Width", "float", 0.7),
           ("Rim Color", "color", (1, 1, 1, 1)),
           ("Reference Intensity", "float", 4.0)],
          [("Rim", "color")], compact=True)
    g.section("Edge Mask", "RIM")
    ndv = g.tag("Normal · View", g.sat(g.vdot(g.inp["Normal"], g.inp["View"])))
    f = g.tag("Fresnel", g.pw(g.inv(ndv), g.inp["Exponent"]))
    f = g.tag("Rim Width", g.smooth(f, g.sub(1.0, g.inp["Width"]), 1.0))
    g.section("Light Position", "LIGHT")
    back = g.tag("Light Behind", g.smooth(g.mul(g.vdot(g.inp["Light Dir"], g.inp["View"]), -1.0), -0.3, 0.9))  # light behind subject
    side = g.tag("Facing Light", g.sat(g.mad(g.vdot(g.inp["Normal"], g.inp["Light Dir"]), 0.5, 0.5)))
    inten = g.tag("Lit / Shaded Intensity", g.mixf(g.inp["Lit"], g.inp["Rim Shade Intensity"], g.inp["Rim Light Intensity"]))
    inten = g.tag("Rim Intensity", g.mul(inten, g.lerp(g.mx(back, side), 0.35, 1.0)))
    g.section("Rim Color", "LIGHT")
    col = g.tag("Rim Color", g.cmul(g.cscale(g.inp["Key Color"], g.div(1.0, g.inp["Reference Intensity"])), g.inp["Rim Color"]))
    g.section("Menu Softboxes", "SPECULAR")
    # Two broad menu softboxes at head height, plus a narrow edge in backlight.
    # Use the geometric normal so cloth weave does not create speckled rims.
    a = g.sub_group("SP Atmosphere").outputs
    n = g.node("ShaderNodeNewGeometry").outputs["Normal"]
    v = g.inp["View"]
    edge = g.tag("Mesh Edge", g.inv(g.sat(g.vdot(n, v))))
    top = g.tag("Facing Up", g.sat(g.sepxyz(n)[2]))
    strip = g.tag("Side Softbox", g.mul(g.pw(edge, 3.2), g.mad(top,0.65,0.35)))
    strip = g.tag("Side + Top Softbox", g.add(strip, g.mul(g.pw(top,8.0),0.38)))
    box = g.tag("Menu Softboxes", g.cscale((1.0,0.86,0.81,1), g.mul(strip, g.mul(0.74,a["Menu"]))))
    g.section("Combine", "RIM")
    direct = g.tag("Backlit Edge", g.mul(back, g.mul(g.pw(edge,3.8), g.smooth(side,0.4,0.95))))
    edge_col = g.tag("Edge Light", g.cscale(col, g.add(g.mul(f, inten),g.mul(direct,0.52))))
    g.out(Rim=g.cscale(g.cadd(edge_col,box),a["Rim Gain"]))
    return g.ng
