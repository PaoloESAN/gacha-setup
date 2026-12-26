"""Linear light palettes estimated from the supplied screenshots. Time in local hours."""
from .dsl import G
from .control import get_control

def control(g, prop):
    ob = get_control()
    n = g.node("ShaderNodeValue", prop)
    n.outputs[0].default_value = ob[prop]
    d = n.outputs[0].driver_add("default_value").driver
    d.type = "AVERAGE"
    v = d.variables.new()
    v.type = "SINGLE_PROP"
    v.targets[0].id = ob
    v.targets[0].data_path = f'["{prop}"]'
    return n.outputs[0]

def build_atmosphere():
    g = G("SP Atmosphere", [], [("Sun", "color"), ("Sky", "color"), ("Menu", "float"),
                                ("Exposure", "float"), ("Rim Gain", "float"), ("Rain","float"), ("Wetness","float"), ("Drops","float")])
    g.section("Sun & Sky Colors", "LIGHT")
    day = control(g, "SP_Daylight")
    time = g.tag("Hour / 24", g.div(control(g, "SP_Hour"), 24.0))

    def palette(label, stops):
        n = g.node("ShaderNodeValToRGB", label)
        ramp = n.color_ramp
        ramp.interpolation = 'EASE'
        for i, (h, rgb) in enumerate(stops):
            stop = ramp.elements[0 if i == 0 else -1] if h in (0,24) else ramp.elements.new(h / 24)
            stop.color = (*rgb, 1)
        g.set(n.inputs[0], time)
        return n.outputs[0]

    moon = (0.32, 0.41, 0.68)
    dark = (0.27, 0.32, 0.56)
    sun = palette("Sun · local hour", [
        (0,moon), (4.5,moon), (6.2,(0.95,0.54,0.39)), (8,(1.08,0.92,0.77)),
        (12,(1.04,1.02,0.97)), (16,(1.11,0.96,0.74)), (18.3,(1.1,0.53,0.29)),
        (19.5,(0.48,0.42,0.63)), (21,moon), (24,moon)])
    sky = palette("Sky · indirect light", [
        (0,dark), (4.5,dark), (6.2,(0.65,0.58,0.75)), (8,(0.96,0.96,1)),
        (12,(0.93,0.99,1.1)), (16,(0.99,0.96,0.95)), (18.3,(0.76,0.61,0.77)),
        (19.5,(0.44,0.39,0.68)), (21,dark), (24,dark)])
    sun = g.tag("Sun · Outdoor or Menu", g.mixc(day, (1.01,0.955,0.99,1), sun))
    sky = g.tag("Sky · Outdoor or Menu", g.mixc(day, (0.93,0.92,1.08,1), sky))
    g.section("Rain & Clouds", "WEATHER")
    # Cloud cover reduces direct contrast while preserving the time-of-day cycle.
    rain = g.tag("Rain (outdoor only)", g.mul(day,control(g,"SP_Rain")))
    wet = g.tag("Wetness", g.mx(rain,g.mul(day,control(g,"SP_Residual_Wetness"))))
    covered = g.tag("Overcast Color", g.cmul(g.mixc(0.82,sun,sky),(0.449,0.522,0.565,1)))
    sun = g.tag("Sun After Clouds", g.mixc(rain,sun,covered))
    sky = g.tag("Sky After Clouds", g.mixc(rain,sky,g.cmul(sky,(0.595,0.72,0.79,1))))
    g.section("Strength Controls", "INPUT")
    g.out(Sun=sun, Sky=sky, Menu=g.inv(day), Rain=rain, Wetness=wet,
          Drops=control(g,"SP_Drops"), Exposure=g.pw(2,control(g,"SP_Exposure")),
          **{"Rim Gain":control(g,"SP_Rim_Gain")})

    g = G("SP Color Response", [("Color","color",(1,1,1,1)),("Lit","float",1.0),("Silk","float",0.0)],
          [("Color","color")])
    g.section("Light Tint", "LIGHT")
    a = g.sub_group("SP Atmosphere").outputs
    tint = g.tag("Sun / Sky Tint", g.mixc(g.inp["Lit"], a["Sky"], a["Sun"]))
    rgb = g.tag("Exposed Color", g.vscale(g.vmath("MULTIPLY", g.inp["Color"], tint), a["Exposure"]))
    g.section("Highlight Compression", "GRADE")
    # Preserve the midtones and compress the brightest reflections continuously.
    excess = g.tag("Above 0.68", g.vmath("MAXIMUM", g.vsub(rgb, (0.68,)*3), (0,)*3))
    scaled = g.tag("Compressed Part", g.vmath("DIVIDE", excess, g.vadd(g.vscale(excess, 2.45), (1,)*3)))
    film = g.tag("Compressed Color", g.vadd(g.vsub(rgb, excess), scaled))
    g.section("Shadow Floor", "SHADOW")
    floor = g.mixc(a["Menu"], (0.009,0.007,0.002,1), (0.012,0.011,0.019,1))
    floor = g.tag("Darkest Tone", g.cscale(floor,g.lerp(g.inp["Silk"],1.,0.58)))
    g.out(Color=g.vadd(film, g.vmath("MULTIPLY",floor,tint)))

def response(g, col, lit, silk=0.0):
    return g.sub_group("SP Color Response", Color=col, Lit=lit, Silk=silk).outputs["Color"]
