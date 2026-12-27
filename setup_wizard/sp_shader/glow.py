"""Animated effects: glowing orbs, energy lines, magic water and flames.

Every effect is found from what the material declares, never from the character's name.
A missing texture does not matter for the orbs and the flames: their pattern is procedural.
"""
import os
import re
import bpy
from .special_parts import OPTIONAL_GEAR
from .dsl import G
from .control import get_control
from .session import current

PROPS = {
    "SP_Fire_On": (True, "Show the fire: flames, embers and glowing hair"),
    "SP_Fire": (1.0, "Strength of the fire"),
    "SP_Glow_On": (True, "Show the glowing orbs, energy lines and magic water"),
    "SP_Glow": (1.0, "Strength of the orbs and energy lines"),
    "SP_Effect_Speed": (1.0, "Speed of the animated effects. 0 = frozen"),
}


def initialize(ctrl, keys=PROPS, reset=False):
    for key in keys:
        value, doc = PROPS[key]
        if key not in ctrl or reset:
            ctrl[key] = value
        limits = {} if isinstance(value, bool) else dict(min=0.0, max=3.0)
        ctrl.id_properties_ui(key).update(description=doc, default=value, **limits)


def _driver(sock, expression, index=-1, **props):
    ctrl = get_control()
    initialize(ctrl, [k for k in props.values() if k in PROPS])
    _set_driver((sock.driver_add("default_value", index) if index >= 0 else sock.driver_add("default_value")).driver, ctrl, expression, **props)


def _set_driver(d, ctrl, expression, **props):
    d.type = "SCRIPTED"
    for name, prop in props.items():
        v = d.variables.new()
        v.name, v.type = name, "SINGLE_PROP"
        v.targets[0].id, v.targets[0].data_path = ctrl, f'["{prop}"]'
    if "fps" in expression:         # real seconds, whatever the frame rate of the scene
        v = d.variables.new()
        v.name, v.type = "fps", "CONTEXT_PROP"
        v.targets[0].context_property, v.targets[0].data_path = "ACTIVE_SCENE", "render.fps"
    d.expression = expression


def drive_fire(sock): _driver(sock, "p*q", p="SP_Fire_On", q="SP_Fire")
def drive_glow(sock): _driver(sock, "p*q", p="SP_Glow_On", q="SP_Glow")


# The time is a property of each mesh, read by the shader through an attribute.
# A driver placed in the materials makes Blender rebuild all of them on every frame: 170 ms instead of 6.
TIME = "SP_Time"


def _clock(g):
    return g.node("ShaderNodeAttribute", "Seconds", attribute_type="OBJECT", attribute_name=TIME).outputs["Fac"]


def scroll(c, mapping, speeds):
    """Make a texture slide. speeds: texture widths per second along U and V."""
    time = c.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=TIME)
    time.label = "Seconds"
    slide = c.node("ShaderNodeVectorMath", operation="SCALE")
    slide.label = "Sliding Speed"
    slide.inputs[0].default_value = (speeds[0], speeds[1], 0.0)
    c.l.new(time.outputs["Fac"], slide.inputs["Scale"])
    c.l.new(slide.outputs[0], mapping.inputs["Location"])


def install_clock(ctrl, meshes):
    initialize(ctrl, ["SP_Effect_Speed"])
    path = f'["{TIME}"]'
    for obj in meshes:
        obj.driver_remove(path) if TIME in obj else None
        obj[TIME] = 0.0
        _set_driver(obj.driver_add(path).driver, ctrl, "frame/fps*s", s="SP_Effect_Speed")


def _noise(g, label, vector, w, scale, detail=2.0):
    n = g.node("ShaderNodeTexNoise", label, noise_dimensions="4D")
    for key, value in (("Vector", vector), ("W", w), ("Scale", scale), ("Detail", detail)):
        g.set(n.inputs[key], value)
    return n.outputs[0], n.outputs[1]


def _rest(g):
    """Position at rest in metres, so the pattern follows the pose."""
    return g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_RestMeters").outputs["Vector"]


def add_radiance(c, shader, radiance):
    """Light added after the sun and sky tint. Keeps the cut-outs of the material."""
    emit = c.node("ShaderNodeEmission")
    c.l.new(radiance, emit.inputs["Color"])
    c.l.new(_visible(c, shader), emit.inputs["Strength"])
    add = c.node("ShaderNodeAddShader")
    c.l.new(c.out.inputs[0].links[0].from_socket, add.inputs[0])
    c.l.new(emit.outputs[0], add.inputs[1])
    c.l.new(add.outputs[0], c.out.inputs[0])


def _visible(c, shader):
    visible = c.node("ShaderNodeMath", operation="GREATER_THAN")
    visible["sp_follow_clip"] = True
    for idx, key in enumerate(("Alpha", "Clip")):
        socket = shader.inputs[key]
        if socket.is_linked: c.l.new(socket.links[0].from_socket, visible.inputs[idx])
        else: visible.inputs[idx].default_value = socket.default_value
    return visible.outputs[0]


# ---------------------------------------------------------------- orbs
def build_orb():
    g = G("SP Orb", [("Deep", "color", (.28, .1, 1, 1)), ("Light", "color", (.7, .6, 1, 1)), ("Edge", "color", (0, 0, 0, 1)),
                     ("Strength", "float", 1.0), ("Glow", "float", 1.0), ("Detail", "float", 70.0)], [("Radiance", "color")], compact=True)
    I = g.inp
    g.section("Inside the Sphere", "INPUT", "The pattern slides with the view, as if it were behind glass")
    geo = g.node("ShaderNodeNewGeometry")
    time = _clock(g)
    facing = g.tag("Facing Camera", g.sat(g.vdot(geo.outputs["Normal"], geo.outputs["Incoming"])))
    inside = g.tag("Depth Shift", g.vadd(g.vscale(_rest(g), I["Detail"]), g.vscale(geo.outputs["Incoming"], -0.9)))
    g.section("Plasma", "SHADING", "Moving veins and clouds")
    _, swirl = _noise(g, "Swirl", inside, g.mul(time, 0.16), 0.8, 1.0)
    bent = g.tag("Bent Pattern", g.vadd(inside, g.vscale(g.vsub(swirl, (.5, .5, .5)), 2.4)))
    fine, _ = _noise(g, "Plasma", bent, g.mul(time, 0.28), 1.0, 1.5)
    veins = g.tag("Veins", g.smooth(g.absv(g.sub(fine, 0.5)), 0.13, 0.0))
    clouds = g.tag("Clouds", g.smooth(fine, 0.30, 0.68))
    g.section("Glow", "LIGHT", "Bright heart, deep color on the border")
    heart = g.tag("Heart", g.pw(facing, 2.2))
    body = g.tag("Colored Mist", g.cscale(I["Deep"], g.mad(heart, g.mad(clouds, 0.75, 0.40), 0.16)))
    lines = g.tag("Bright Veins", g.cscale(I["Light"], g.mul(veins, g.mad(heart, 0.46, 0.05))))
    centre = g.tag("Bright Heart", g.cscale(I["Light"], g.mul(g.pw(facing, 9.0), g.mad(clouds, 0.60, 0.40))))
    rim = g.tag("Border", g.cscale(I["Edge"], g.inv(heart)))
    total = g.cadd(g.cadd(body, lines), g.cadd(centre, rim))
    g.out(Radiance=g.cscale(total, g.mul(I["Strength"], I["Glow"])))


# Average color of the pictures the game puts in the middle of its orbs.
CENTRE = {"t_firemap": (1.0, .45, .25), "t_fire": (1.0, 1.0, 1.0), "t_gravity_black": (.8, .8, 1.0), "t_gravity": (.75, .3, 1.0)}


def _centre(c, name):
    """Color of the middle of an orb. A picture that is not in the table is measured, so new characters work too."""
    if name in CENTRE:
        return CENTRE[name]
    picture = c.image("Central Tex", "sRGB")
    if not picture or not picture.image:
        return CENTRE["t_gravity"]
    import numpy as np
    pixels = np.empty(len(picture.image.pixels), np.float32)
    picture.image.pixels.foreach_get(pixels)
    c.nt.nodes.remove(picture)
    rgb = pixels.reshape(-1, 4)[::7, :3]
    weight = (rgb.max(1) - rgb.min(1)) * rgb.max(1) + 1e-6      # colored and bright pixels count more
    colour = (rgb * weight[:, None]).sum(0) / weight.sum()
    return tuple(float(v) for v in colour / max(float(colour.max()), 1e-4))


def bind_orb(c, shader):
    if not (c.tex_file("Central Tex") or "Center Color Tint" in c.C):
        return
    name = os.path.splitext(os.path.basename(c.tex_file("Central Tex") or "t_gravity"))[0].lower()
    tint = c.color("Center Color Tint", (.371, .327, 1, 1))
    deep = [a * b for a, b in zip(tint, _centre(c, name))]
    top = max(deep)
    orb = c.group("SP Orb")
    orb.inputs["Deep"].default_value = (*deep, 1)
    orb.inputs["Light"].default_value = (*(d * .35 + top * k for d, k in zip(deep, (.62, .55, .65))), 1)
    edge = c.color("Edge Color Tint")
    if edge: orb.inputs["Edge"].default_value = (*(e * .5 for e in edge[:3]), 1)
    orb.inputs["Strength"].default_value = min(c.scalar("Central Tex Total Intensity", 1.0), 5.0) / 3.0 * 1.25
    drive_glow(orb.inputs["Glow"])
    if c.char in OPTIONAL_GEAR and "_Body01_C" in c.mi_name:
        # The energy tubes of the optional arm armour come and go with it.
        gear = c.node("ShaderNodeAttribute", attribute_name="SP_ArmGear")
        clip = c.node("ShaderNodeMath", operation="MULTIPLY_ADD")
        c.l.new(gear.outputs["Fac"], clip.inputs[0])
        _driver(clip.inputs[1], "(1-p)*1.6667", p="SP_Show_Equip")
        clip.inputs[2].default_value = 0.3333
        c.l.new(clip.outputs[0], shader.inputs["Clip"])
    add_radiance(c, shader, orb.outputs[0])
    c.mat["_sp_effect"] = "orb"


# ---------------------------------------------------------------- energy lines
def build_flow():
    g = G("SP Energy Flow", [("Pattern", "color", (.5, .5, .5, 1)), ("Mask", "float", 0.0), ("Base Color", "color", (1, 1, 1, 1)),
                             ("Flow Color", "color", (1, 1, 1, 1)), ("Base Blend", "float", 0.0), ("Lit", "float", 1.0),
                             ("Strength Light", "float", 2.0), ("Strength Shade", "float", 1.5), ("Glow", "float", 1.0)],
          [("Radiance", "color")], compact=True)
    I = g.inp
    g.section("Moving Energy", "SHADING", "The mask is still, the energy slides through it")
    colour = g.tag("Energy Color", g.mixc(I["Base Blend"], I["Flow Color"], g.cmul(I["Flow Color"], I["Base Color"])))
    pulse = g.tag("Pulse", g.mad(g.smooth(g.lum(I["Pattern"]), 0.05, 0.75), 1.1, 0.3))
    strength = g.tag("Strength", g.mul(g.lerp(I["Lit"], I["Strength Shade"], I["Strength Light"]), I["Glow"]))
    g.out(Radiance=g.cscale(colour, g.mul(g.mul(I["Mask"], pulse), strength)))


def bind_flow(c, shader):
    """EmissiveFlow Map: moving pattern in RGB, still mask in alpha."""
    if not c.tex_file("EmissiveFlow Map"):
        return
    given = c.color("EmissiveFlow Color")
    if given and max(given[:3]) <= 0:
        return
    if "white" in os.path.basename(c.tex_file("EmissiveFlow Map")).lower():
        return
    mask = c.image("EmissiveFlow Map", label="Energy Mask")
    pattern = c.image("EmissiveFlow Map", label="Energy Pattern")
    if not mask:
        return
    move = c.node("ShaderNodeMapping")
    tiling = c.color("EmissiveFlow Tilling&Offset") or (1, 1, 0, 0)
    move.inputs["Scale"].default_value = (tiling[0], tiling[1], 1)
    scroll(c, move, [c.scalar("EmissiveFlow Anim " + axis, 0.05) for axis in "UV"])
    c.l.new(c.uv.outputs[0], move.inputs[0])
    c.l.new(move.outputs[0], pattern.inputs[0])
    flow = c.group("SP Energy Flow")
    c.l.new(pattern.outputs["Color"], flow.inputs["Pattern"])
    c.l.new(mask.outputs["Alpha"], flow.inputs["Mask"])
    c.l.new(shader.outputs["Lit"], flow.inputs["Lit"])
    base = shader.inputs["Base Color"]
    if base.is_linked: c.l.new(base.links[0].from_socket, flow.inputs["Base Color"])
    top = max(given[:3]) if given else 1.0
    if given: flow.inputs["Flow Color"].default_value = (*(v / top for v in given[:3]), 1)
    flow.inputs["Base Blend"].default_value = c.scalar("EmissiveFlow BaseMap Blend", 0.0 if given else 1.0)
    for side, default in (("Light", 2.0), ("Shade", 1.5)):
        value = c.S.get("EmissiveFlow Intensity " + side, c.S.get("Emissive Intensity " + side, default))
        flow.inputs["Strength " + side].default_value = min(value * top, 6.0)
    drive_glow(flow.inputs["Glow"])
    add_radiance(c, shader, flow.outputs[0])
    c.mat["_sp_effect"] = "energy"


# ---------------------------------------------------------------- painted lights
def build_light():
    g = G("SP Painted Light", [("Mask", "float", 0.0), ("Base Color", "color", (1, 1, 1, 1)), ("Light Color", "color", (1, 1, 1, 1)), ("Base Blend", "float", 1.0),
                               ("Saturation", "float", 1.0), ("Lit", "float", 1.0), ("Strength Light", "float", 2.0), ("Strength Shade", "float", 1.0), ("Glow", "float", 1.0)],
          [("Radiance", "color")], compact=True)
    I = g.inp
    g.section("Painted Light", "LIGHT", "Mask hidden in the alpha of the metal texture")
    pure = g.node("ShaderNodeHueSaturation", "Purer Color")
    g.set(pure.inputs["Color"], I["Base Color"]); g.set(pure.inputs["Saturation"], I["Saturation"])
    # Squared: a glowing part shows a deeper color than the same part under the sun.
    deep = g.tag("Deeper Color", g.cmul(pure.outputs[0], pure.outputs[0]))
    colour = g.tag("Light Color", g.mixc(I["Base Blend"], I["Light Color"], g.cmul(I["Light Color"], deep)))
    beat = g.tag("Slow Breathing", g.mad(g.math("SINE", g.mul(_clock(g), 1.7)), 0.08, 0.92))
    strength = g.tag("Strength", g.mul(g.lerp(I["Lit"], I["Strength Shade"], I["Strength Light"]), I["Glow"]))
    amount = g.tag("Amount", g.mul(g.mul(I["Mask"], beat), strength))
    # Strong lights stop before they lose their hue.
    red, green, blue = g.sepc(colour)
    held = g.tag("Held Back", g.div(amount, g.mad(g.mul(amount, g.mx(red, g.mx(green, blue))), 1.35, 1.0)))
    g.out(Radiance=g.cscale(colour, held))


def _alpha_range(img):
    if "_sp_alpha" not in img:
        import numpy as np
        pixels = np.empty(len(img.pixels), np.float32)
        img.pixels.foreach_get(pixels)
        alpha = pixels[3::4]
        img["_sp_alpha"] = (float(alpha.min()), float(alpha.max())) if len(alpha) else (1.0, 1.0)
    return img["_sp_alpha"]


def bind_light(c, shader, mra):
    if not mra or not mra.image or not ("Emissive Intensity Light" in c.S or c.S.get("Use New Emissive Color")):
        return
    low, high = _alpha_range(mra.image)
    # A texture saved without alpha reads 1 everywhere: that is no mask.
    if low > 0.1 or high < 0.1:
        return
    light = c.group("SP Painted Light")
    c.l.new(mra.outputs["Alpha"], light.inputs["Mask"])
    c.l.new(shader.outputs["Lit"], light.inputs["Lit"])
    base = shader.inputs["Base Color"]
    if base.is_linked: c.l.new(base.links[0].from_socket, light.inputs["Base Color"])
    given = c.color("Emissive Color")
    top = max(given[:3]) if given else 1.0
    if top <= 0:
        return
    if given: light.inputs["Light Color"].default_value = (*(v / top for v in given[:3]), 1)
    light.inputs["Base Blend"].default_value = 1.0 if c.S.get("Use New Emissive Color") else c.scalar("Emissive BaseMap Blend", 1.0 if not given else 0.0)
    light.inputs["Saturation"].default_value = min(max(c.scalar("Emissive Saturation", 1.0), 0.0), 2.0)
    share = 0.5 if c.mat.get("_sp_effect") == "energy" else 1.0     # the moving lines already light the same places
    for side, default in (("Light", 2.0), ("Shade", 1.0)):
        light.inputs["Strength " + side].default_value = min(c.scalar("Emissive Intensity " + side, default) * top, 6.0) * share
    drive_glow(light.inputs["Glow"])
    add_radiance(c, shader, light.outputs[0])
    if "_sp_effect" not in c.mat: c.mat["_sp_effect"] = "light"


# ---------------------------------------------------------------- magic water
def build_water():
    g = G("SP Magic Water", [("Water", "color", (.3, .3, .6, 1)), ("Edge 1", "color", (.36, .36, .56, 1)), ("Edge 2", "color", (.26, .42, .91, 1)),
                             ("Glow", "float", 1.0)], [("Radiance", "color")], compact=True)
    I = g.inp
    g.section("Border Light", "RIM")
    geo = g.node("ShaderNodeNewGeometry")
    edge = g.tag("Grazing Angle", g.inv(g.sat(g.vdot(geo.outputs["Normal"], geo.outputs["Incoming"]))))
    border = g.tag("Border Color", g.mixc(g.smooth(edge, .35, .95), I["Edge 1"], I["Edge 2"]))
    g.section("Sparkles", "SPECULAR", "Small stars that light up one after the other")
    time = _clock(g)
    cells = g.node("ShaderNodeTexVoronoi", "Stars")
    g.set(cells.inputs["Vector"], _rest(g)); g.set(cells.inputs["Scale"], 210.0)
    phase = g.sepc(cells.outputs["Color"])[0]
    blink = g.tag("Blink", g.pw(g.absv(g.math("SINE", g.mad(phase, 40.0, g.mul(time, 1.3)))), 6.0))
    stars = g.tag("Stars Glow", g.mul(g.smooth(cells.outputs["Distance"], 0.22, 0.05), blink))
    g.section("Total", "LIGHT")
    total = g.cadd(g.cscale(I["Water"], 0.35), g.cadd(g.cscale(border, g.mul(g.pw(edge, 2.0), 0.6)), g.cscale((.75, .85, 1, 1), g.mul(stars, 0.7))))
    g.out(Radiance=g.cscale(total, I["Glow"]))


def bind_water(c, shader):
    water = c.image("Water Base", "sRGB")
    if not water:
        return
    speed = c.color("WaterMap_TillingRG_SpeedBA") or (1, 1, .02, -.02)
    move = c.node("ShaderNodeMapping")
    move.inputs["Scale"].default_value = (*speed[:2], 1)
    scroll(c, move, speed[2:4])
    c.l.new(c.uv.outputs[0], move.inputs[0])
    source = move.outputs[0]
    ripple = c.image("Distortion Map", uv=source)
    if ripple:
        bend = c.node("ShaderNodeVectorMath", operation="MULTIPLY_ADD")
        bend.inputs[1].default_value = (c.scalar("Distortion Strength", .05) * 2,) * 3
        c.l.new(ripple.outputs[0], bend.inputs[0]); c.l.new(c.uv.outputs[0], bend.inputs[2])
        source = bend.outputs[0]
    c.l.new(source, water.inputs[0])
    c.l.new(water.outputs[0], shader.inputs["Base Color"])
    glow = c.group("SP Magic Water")
    c.l.new(water.outputs[0], glow.inputs["Water"])
    for k in (1, 2):
        col = c.color(f"Fresnel Color {k}")
        if col: glow.inputs[f"Edge {k}"].default_value = col
    drive_glow(glow.inputs["Glow"])
    add_radiance(c, shader, glow.outputs[0])
    c.mat["_sp_effect"] = "water"


# ---------------------------------------------------------------- burning fluid in tubes
def build_fluid():
    g = G("SP Burning Fluid", [("Deep", "color", (.7, .05, .01, 1)), ("Light", "color", (1, .33, .2, 1)), ("Border", "color", (.98, .5, .48, 1)),
                               ("Speed", "float", 0.6), ("Glow", "float", 1.0)], [("Radiance", "color")], compact=True)
    I = g.inp
    g.section("Flowing Fluid", "SHADING", "Clouds pushed through the tube")
    geo = g.node("ShaderNodeNewGeometry")
    time = _clock(g)
    drift = g.tag("Drift", g.mul(time, I["Speed"]))
    point = g.tag("Inside the Tube", g.vadd(g.vscale(_rest(g), 42.0), g.combxyz(drift, g.mul(drift, 0.3), g.mul(drift, -0.8))))
    _, swirl = _noise(g, "Swirl", point, g.mul(time, 0.15), 0.7, 1.0)
    clouds, _ = _noise(g, "Clouds", g.vadd(point, g.vscale(g.vsub(swirl, (.5, .5, .5)), 2.0)), g.mul(time, 0.2), 0.9, 2.0)
    body = g.tag("Fluid Color", g.mixc(g.smooth(clouds, 0.42, 0.80), g.cscale(I["Deep"], 0.62), I["Light"]))
    g.section("Sparks", "SPECULAR", "Small lights carried by the fluid")
    cells = g.node("ShaderNodeTexVoronoi", "Sparks")
    g.set(cells.inputs["Vector"], point); g.set(cells.inputs["Scale"], 4.5)
    phase = g.sepc(cells.outputs["Color"])[0]
    blink = g.tag("Blink", g.pw(g.absv(g.math("SINE", g.mad(phase, 40.0, g.mul(time, 1.6)))), 4.0))
    sparks = g.tag("Sparks Glow", g.mul(g.smooth(cells.outputs["Distance"], 0.20, 0.05), blink))
    g.section("Glow", "LIGHT")
    edge = g.tag("Grazing Angle", g.inv(g.sat(g.vdot(geo.outputs["Normal"], geo.outputs["Incoming"]))))
    border = g.tag("Border Glow", g.cscale(I["Border"], g.mul(g.pw(edge, 3.0), 0.35)))
    total = g.cadd(g.cadd(body, border), g.cscale((1.0, .82, .62, 1), g.mul(sparks, 1.1)))
    g.out(Radiance=g.cscale(total, I["Glow"]))


def bind_fluid(c, shader):
    """Tubes and tanks: the game describes them with a tube opacity and flares instead of a base picture."""
    if "Tube Opacity" not in c.S and "Flare Strength" not in c.S:
        return
    fluid = c.group("SP Burning Fluid")
    for sock, key, gain, purity in (("Deep", "Edge Color Override 1", .8, 1.6), ("Light", "Edge Color Override 2", 1.0, 2.1)):
        col = c.color(key)
        if col and max(col[:3]) > 0:
            top = max(col[:3])
            # Pigment gets purer with depth.
            fluid.inputs[sock].default_value = (*((v / top) ** purity * gain for v in col[:3]), 1)
    border = c.color("Fresnel Color 1")
    if border: fluid.inputs["Border"].default_value = border
    fluid.inputs["Speed"].default_value = c.scalar("Flare Speed", 0.6)
    drive_glow(fluid.inputs["Glow"])
    base = shader.inputs["Base Color"]
    for link in list(base.links): c.l.remove(link)
    base.default_value = (*(v * .12 for v in fluid.inputs["Deep"].default_value[:3]), 1)
    add_radiance(c, shader, fluid.outputs[0])
    c.mat["_sp_effect"] = "fluid"


# ---------------------------------------------------------------- flames
def build_flames():
    """Flame cards around the hair. UV1: U = 0 on the strand, 1 on the outer edge. V = 1 at the root, 0 at the tip."""
    g = G("SP Flames", [("UV", "vector", (0, 0, 0)), ("Flame", "color", (1, .2, .02, 1)), ("Core", "color", (1, .55, .16, 1)),
                        ("Fire", "float", 1.0)], [("Shader", "shader")])
    I = g.inp
    g.section("Moving Pattern", "INPUT", "Slides from the root to the tip of the strand")
    u, v, _ = g.sepxyz(I["UV"])
    x, y, z = g.sepxyz(_rest(g))
    time = _clock(g)
    along = g.tag("Along the Strand", g.inv(v))
    point = g.tag("Flame Space", g.combxyz(g.mad(u, 1.15, g.mul(x, 5.0)), g.mad(v, 1.9, g.mul(time, 1.05)), g.mad(y, 5.0, g.mul(z, 1.5))))
    _, swirl = _noise(g, "Swirl", point, g.mul(time, 0.45), 1.3, 1.0)
    bent = g.tag("Bent Flames", g.vadd(point, g.vscale(g.vsub(swirl, (.5, .5, .5)), 1.5)))
    licks, _ = _noise(g, "Flame Tongues", bent, g.mul(time, 0.35), 1.9, 2.5)
    g.section("Flame Shape", "ALPHA", "Dense near the hair, torn on the outside")
    body = g.tag("Density", g.sub(g.sub(1.02, g.mul(u, 0.60)), g.mul(g.smooth(along, 0.45, 1.0), 0.34)))
    density = g.tag("Torn Density", g.mad(g.sub(licks, 0.5), 2.35, body))
    soft = g.tag("Card Borders", g.mul(g.mul(g.smooth(u, 1.0, 0.72), g.smooth(v, 0.0, 0.16)), g.smooth(along, 0.02, 0.34)))
    geo = g.node("ShaderNodeNewGeometry")
    side = g.tag("Hide Edge-on Cards", g.smooth(g.absv(g.vdot(geo.outputs["Normal"], geo.outputs["Incoming"])), 0.04, 0.38))
    alpha = g.tag("Flame Alpha", g.mul(g.mul(g.smooth(density, 0.38, 0.98), soft), side))
    g.section("Flame Color", "LIGHT")
    heat = g.tag("Heat", g.mul(g.smooth(density, 0.62, 1.35), g.smooth(u, 0.95, 0.15)))
    torn = g.tag("Red Borders", g.mixc(g.smooth(density, 0.42, 0.95), g.cmul(I["Flame"], (.85, .42, .5, 1)), I["Flame"]))
    colour = g.tag("Flame to Core", g.mixc(heat, torn, I["Core"]))
    g.section("Sparks", "SPECULAR")
    cells = g.node("ShaderNodeTexVoronoi", "Sparks")
    g.set(cells.inputs["Vector"], bent); g.set(cells.inputs["Scale"], 15.0)
    chosen = g.gt(g.sepc(cells.outputs["Color"])[0], 0.86)
    spark = g.tag("Spark", g.mul(g.mul(g.smooth(cells.outputs["Distance"], 0.11, 0.04), chosen), g.mul(side, g.mul(g.smooth(v, 0., .1), g.smooth(u, 1.0, .9)))))
    g.section("Result", "SHADING", "The flames cast no shadow")
    gain = g.tag("Fire On", g.sat(I["Fire"]))
    light = g.tag("Flame Light", g.cadd(g.cscale(colour, g.mul(alpha, g.mad(heat, 0.35, 0.80))), g.cscale((1.0, .55, .12, 1), g.mul(spark, 1.6))))
    em = g.node("ShaderNodeEmission")
    g.set(em.inputs["Color"], light); g.set(em.inputs["Strength"], I["Fire"])
    through = g.tag("Seen Through", g.sub(1.0, g.mul(g.mul(alpha, 0.82), gain)))
    clear = g.node("ShaderNodeBsdfTransparent"); g.set(clear.inputs[0], g.combc(through, through, through))
    both = g.node("ShaderNodeAddShader")
    g.ng.links.new(clear.outputs[0], both.inputs[0]); g.ng.links.new(em.outputs[0], both.inputs[1])
    empty = g.node("ShaderNodeBsdfTransparent")
    mix = g.node("ShaderNodeMixShader")
    g.set(mix.inputs[0], g.node("ShaderNodeLightPath").outputs["Is Shadow Ray"])
    g.ng.links.new(both.outputs[0], mix.inputs[1]); g.ng.links.new(empty.outputs[0], mix.inputs[2])
    g.out(Shader=mix.outputs[0])


def build_hot_hair():
    g = G("SP Burning Hair", [("Base Color", "color", (.8, .7, .6, 1)), ("Flame", "color", (1, .2, .02, 1)), ("Top", "float", 1.6), ("Bottom", "float", .4),
                              ("Fire", "float", 1.0)], [("Color", "color"), ("Weight", "float")], compact=True)
    I = g.inp
    g.section("Heat", "INPUT", "Stronger towards the tips and behind the head")
    _, y, z = g.sepxyz(_rest(g))
    down = g.tag("Towards the Tips", g.smooth(z, I["Top"], I["Bottom"]))
    back = g.tag("Behind the Head", g.smooth(y, -0.02, 0.09))
    heat = g.tag("Hair Heat", g.mx(down, g.mul(back, 0.55)))
    g.section("Glowing Hair", "LIGHT")
    warm = g.tag("Warm Tint", g.mixc(down, (1.0, .50, .34, 1), g.cadd(g.cscale(I["Flame"], .75), (.32, .20, .05, 1))))
    # The painted light stripes of each strand become the brightest lines.
    lum = g.lum(I["Base Color"])
    stripes = g.tag("Hot Stripes", g.mul(g.smooth(lum, 0.42, 0.85), g.mul(down, 0.55)))
    col = g.cadd(g.cscale(g.cmul(I["Base Color"], warm), g.mad(down, .45, 1.25)), g.cscale((1.0, .62, .18, 1), stripes))
    g.out(Color=col, Weight=g.mul(g.mul(heat, 0.88), g.sat(I["Fire"])))


FLAME_SLOT = re.compile(r"_Hair\d+_B[A-Z]?$")


def _flame_colors(fire):
    """Colors of the game's embers, brought to the brightness of a flame."""
    flame = fire["colors"].get("Fire Color 2", (.82, .13, .014, 1))[:3]
    top = max(max(flame), 1e-4)
    flame = [f / top for f in flame]
    core = [min(1.0, f * .55 + k) for f, k in zip(flame, (.50, .42, .12))]
    return (*(f * k for f, k in zip(flame, (1.0, 1.15, 1.0))), 1), (*core, 1)


def flames(ctrl, empty_mats, jobs, meshes):
    """The game fills the empty flame slots with an effect it does not export. Rebuild it when the character burns."""
    from . import layout
    fire = next((d for _, _, d, _ in jobs if d["textures"].get("Emissive Fire Mask")), None)
    slots = [m for m, name in empty_mats if FLAME_SLOT.search(name)]
    if not fire or not slots:
        return
    if not any("UV1" in o.data.uv_layers for o in meshes if any(s.material in slots for s in o.material_slots)):
        return
    flame, core = _flame_colors(fire)
    heights = []
    for mat in slots:
        nt = mat.node_tree
        nt.animation_data_clear()
        nt.nodes.clear()
        group = nt.nodes.new("ShaderNodeGroup")
        group.node_tree = current().groups["SP Flames"]
        uv = nt.nodes.new("ShaderNodeUVMap"); uv.uv_map = "UV1"
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(uv.outputs[0], group.inputs["UV"])
        nt.links.new(group.outputs[0], out.inputs[0])
        group.inputs["Flame"].default_value, group.inputs["Core"].default_value = flame, core
        drive_fire(group.inputs["Fire"])
        mat.surface_render_method = "BLENDED"
        mat.show_transparent_back = True
        mat.use_backface_culling = False
        mat["_sp_control"], mat["_sp_effect"] = ctrl, "flames"
        layout.arrange(nt)
        for obj in meshes:
            ids = {i for i, s in enumerate(obj.material_slots) if s.material == mat}
            if ids: heights += [(obj.matrix_world @ poly.center).z for poly in obj.data.polygons if poly.material_index in ids]
    if not heights:
        return
    for mat, name, _, kind in jobs:
        if kind == "hair" and not name.endswith("_A02"):
            _heat_hair(mat, flame, max(heights), min(heights))


def _heat_hair(mat, flame, top, bottom):
    from . import layout
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == "GROUP" and n.node_tree.get("_sp_group") == "SP Hair")
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    hot = nt.nodes.new("ShaderNodeGroup"); hot.node_tree = current().groups["SP Burning Hair"]
    nt.links.new(shader.inputs["Base Color"].links[0].from_socket, hot.inputs["Base Color"])
    hot.inputs["Flame"].default_value = flame
    hot.inputs["Top"].default_value, hot.inputs["Bottom"].default_value = top, bottom + .3 * (top - bottom)
    drive_fire(hot.inputs["Fire"])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(hot.outputs["Color"], em.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(hot.outputs["Weight"], mix.inputs[0])
    nt.links.new(out.inputs[0].links[0].from_socket, mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    layout.arrange(nt)


def light_veil(mat, ctrl):
    """The see-through veils glowed at the same level at noon and at night. Give them the light of the scene."""
    nt = mat.node_tree
    emit = next((n for n in nt.nodes if n.type == "EMISSION"), None)
    if not emit or not emit.inputs["Color"].is_linked or nt.nodes.get("SP Veil Light"):
        return
    source = emit.inputs["Color"].links[0].from_socket
    air = nt.nodes.new("ShaderNodeGroup"); air.node_tree = current().groups["SP Atmosphere"]; air.name = "SP Veil Light"
    half = nt.nodes.new("ShaderNodeMix"); half.data_type = "RGBA"; half.inputs[0].default_value = .5
    nt.links.new(air.outputs["Sun"], half.inputs[6]); nt.links.new(air.outputs["Sky"], half.inputs[7])
    tint = nt.nodes.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1
    nt.links.new(source, tint.inputs[6]); nt.links.new(half.outputs[2], tint.inputs[7])
    nt.links.new(tint.outputs[2], emit.inputs["Color"])
    mat["_sp_control"], mat["_sp_effect"] = ctrl, "veil"
