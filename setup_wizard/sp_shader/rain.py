"""Rain on character surfaces. Channel assignments are inferred from the exported masks."""
from .dsl import G
from . import glow

SOCKETS = [
    ("Wet Mask","color",(0,0,0,1)), ("Wet Alpha","float",0.0),
    ("Drop Scale","float",0.14), ("Drop Seed","float",0.3),
    ("Drop Random Mask","float",0.35), ("Wet Roughness","float",0.52), ("Run Speed","float",0.3),
]

def build_rain(enabled=False):
    g = G("SP Wet Surface", SOCKETS + [
        ("Normal","vector",(0,0,1)), ("View","vector",(0,-1,0)),
        ("Light","vector",(0,-1,0)), ("Roughness","float",0.55),
        ("Hair","float",0.0), ("Skin","float",0.0)],
        [("Roughness","float"),("Absorption","float"),("Reflection","color"),
         ("Film","float"),("Drop Mask","float")], compact=True)
    i = g.inp
    if not enabled:
        # Fast dry pass-through: skips 371 nodes + 2x Noise + 2x Voronoi until rain/wetness is enabled.
        g.ng["_sp_rain_enabled"] = False
        g.out(Roughness=i["Roughness"], Absorption=1.0, Reflection=(0.0, 0.0, 0.0, 1.0), Film=0.0, **{"Drop Mask": 0.0})
        return g.ng
    g.ng["_sp_rain_enabled"] = True
    g.section("Wet Areas", "INPUT")
    weather = g.sub_group("SP Atmosphere").outputs
    rest = g.node("ShaderNodeAttribute",attribute_type="GEOMETRY",attribute_name="SP_RestMeters").outputs["Vector"]
    time = glow._clock(g)
    # Water spreads from random spots while the slider goes up. At 1 everything is wet.
    spots = g.node("ShaderNodeTexNoise","Wet Spots")
    for key,value in (("Vector",rest),("Scale",13.0),("Detail",2.0)): g.set(spots.inputs[key],value)
    wet = g.tag("Spreading Water", g.sat(g.sub(g.mul(weather["Wetness"],1.75),g.mul(spots.outputs[0],0.75))))
    r,green,b = g.sepc(i["Wet Mask"])
    # The blue channel outlines pooling along hems and seams. Green isolates
    # large fabric panels. The red channel is strongest on exposed pieces.
    geo = g.node("ShaderNodeNewGeometry")
    up = g.sepxyz(geo.outputs["Normal"])[2]
    reach = g.tag("Exposed to Rain", g.smooth(up,-0.75,0.6))
    mask = g.tag("Wet Mask", g.sat(g.add(g.mul(r,0.56),g.mad(green,0.21,g.mul(b,0.48)))))
    g.section("Water Film", "WEATHER")
    film = g.tag("Film", g.mul(wet,g.mul(mask,g.lerp(reach,0.52,1.0))))
    soak = g.tag("Soaked Fabric", g.mul(g.mul(wet,g.mx(b,g.mul(green,0.55))),g.lerp(i["Wet Alpha"],0.42,1.0)))
    absorption = g.tag("Darkening", g.inv(g.mul(g.add(g.mul(film,0.16),g.mul(soak,0.21)),g.lerp(i["Skin"],1.0,0.20))))
    rough = g.tag("Wet Roughness", g.mul(i["Roughness"],g.lerp(film,1.0,i["Wet Roughness"])))

    # Fresnel reflection of a broad skylight and a narrower source on smooth surfaces.
    n,v = i["Normal"],i["View"]
    g.section("Wet Sheen", "SPECULAR")
    h = g.tag("Half Vector", g.vnorm(g.vadd(v,g.vnorm(g.vadd(g.vscale(i["Light"],0.35),(0,0,1))))))
    ndh = g.tag("Normal · Half", g.sat(g.vdot(n,h)))
    f = g.tag("Fresnel", g.pw(g.inv(g.sat(g.vdot(n,v))),3.0))
    sheen = g.tag("Sheen", g.add(g.mul(g.pw(ndh,g.lerp(rough,64,10)),0.115),g.mul(f,0.058)))
    sheen = g.tag("Sheen × Film", g.mul(sheen,g.mul(film,g.lerp(i["Skin"],1.0,0.36))))
    sheen = g.tag("Sheen · Hair", g.mul(sheen,g.lerp(i["Hair"],1.0,0.63)))

    g.section("Bead Pattern", "INPUT")
    # Sample in metric rest coordinates so beads remain attached when the rig moves.
    xyz = g.tag("Stretched Position", g.vmath("MULTIPLY",rest,(1,1,0.70)))
    scale = g.tag("Bead Scale", g.div(8.1,g.mx(i["Drop Scale"],0.06)))
    q = g.tag("Bead Position", g.vadd(g.vscale(xyz,scale),g.vscale((12.3,21.7,30.4),i["Drop Seed"])))
    cell = g.node("ShaderNodeTexVoronoi","Water beads",voronoi_dimensions="3D",feature="F1",distance="EUCLIDEAN")
    g.set(cell.inputs["Vector"],q)
    g.set(cell.inputs["Scale"],1.0)
    g.section("Water Beads", "WEATHER")
    rand,size,_ = g.sepc(cell.outputs["Color"])
    radius = g.tag("Bead Radius", g.lerp(size,0.056,0.166))
    local = g.tag("Distance / Radius", g.div(cell.outputs["Distance"],radius))
    keep = g.tag("Random Selection", g.smooth(rand,g.mul(i["Drop Random Mask"],0.76),g.mad(i["Drop Random Mask"],0.76,0.16)))
    amount = g.tag("Bead Amount", g.mul(g.mul(g.sqrt(film),keep),weather["Drops"]))
    # Under the rain each bead grows, then leaves. After the rain they stay still.
    life = g.tag("Bead Life", g.math("FRACT",g.add(g.mul(time,g.lerp(size,0.04,0.10)),g.mul(rand,17.0))))
    alive = g.tag("Growing Bead", g.mul(g.smooth(life,0.0,0.22),g.smooth(life,1.0,0.86)))
    amount = g.tag("Falling Beads", g.mul(amount,g.lerp(weather["Rain"],1.0,alive)))
    bead = g.tag("Bead Mask", g.mul(amount,g.inv(g.smooth(local,0.68,1.03))))
    g.section("Bead Highlight", "SPECULAR")
    direction = g.tag("Bead Normal", g.vnorm(g.vsub(q,cell.outputs["Position"])))
    offset = g.tag("Facing Light", g.vdot(direction,g.vnorm(g.vadd(i["Light"],(0,0,0.5)))))
    arc = g.tag("Highlight Arc", g.mul(g.smooth(local,0.14,0.75),g.smooth(offset,0.12,0.98)))
    flash = g.tag("Bead Highlight", g.mul(bead,g.mad(arc,1.15,0.047)))
    g.section("Running Water", "WEATHER", "Drops running down, each with its own speed")
    bend = g.node("ShaderNodeTexNoise","Crooked Path")
    for key,value in (("Vector",rest),("Scale",38.0),("Detail",1.0)): g.set(bend.inputs[key],value)
    path = g.tag("Path", g.vadd(rest,g.vscale(g.vsub(bend.outputs[1],(.5,.5,.5)),0.011)))
    lane = g.node("ShaderNodeTexVoronoi","Lanes",voronoi_dimensions="2D",feature="F1",distance="EUCLIDEAN")
    lanes = g.tag("Lane Position", g.vscale(path,95.0))
    g.set(lane.inputs["Vector"],lanes); g.set(lane.inputs["Scale"],1.0)
    l1,l2,l3 = g.sepc(lane.outputs["Color"])
    height = g.sepxyz(rest)[2]
    often = g.tag("Drops per Metre", g.lerp(l2,3.0,7.5))
    fall = g.tag("Fallen Distance", g.mul(time,g.mul(I_speed(g,i),g.lerp(l3,0.25,1.0))))
    trail = g.tag("Along the Trail", g.math("FRACT",g.mad(g.add(height,fall),often,g.mul(l1,23.0))))
    head = g.tag("Drop Head", g.mul(g.smooth(trail,0.0,0.012),g.smooth(trail,0.075,0.03)))
    tail = g.tag("Wet Trail", g.mul(g.smooth(trail,0.0,0.02),g.pw(g.inv(trail),1.6)))
    width = g.tag("Trail Width", g.mul(g.lerp(l1,0.13,0.25),g.lerp(head,0.62,1.25)))
    line = g.tag("Trail Shape", g.inv(g.smooth(g.div(lane.outputs["Distance"],width),0.45,1.0)))
    # One side of the water catches the sky, the other stays dark: that is what gives it volume.
    aside = g.vmath("DIVIDE",g.vmath("MULTIPLY",g.vsub(lanes,lane.outputs["Position"]),(1,1,0)),g.combxyz(width,width,1.0))
    relief = g.tag("Side of the Trail", g.smooth(g.vdot(aside,g.vnorm(g.vmath("MULTIPLY",i["Light"],(1,1,0)))),-0.35,0.75))
    steep = g.tag("Steep Enough", g.smooth(g.absv(up),0.97,0.70))
    raining = g.tag("Still Running", g.mx(weather["Rain"],g.mul(weather["Wetness"],0.30)))
    run = g.tag("Running Water", g.mul(g.mul(g.mul(line,steep),g.mul(g.sat(g.mul(film,4.0)),raining)),g.mul(weather["Drops"],g.lerp(i["Hair"],1.0,0.55))))
    shine = g.tag("Trail Highlight", g.mul(g.mul(run,relief),g.add(g.mul(tail,g.mad(g.pw(ndh,3.0),0.50,0.16)),g.mul(head,g.mad(ndh,0.90,0.45)))))
    dark = g.tag("Trail Darkening", g.inv(g.mul(run,g.mad(tail,0.45,g.mul(head,0.40)))))
    rough = g.tag("Smooth Trail", g.mul(rough,g.inv(g.mul(run,g.mul(tail,0.55)))))
    g.section("Combine", "SHADING")
    absorption = g.mul(absorption,dark)
    absorption = g.tag("Darkening + Beads", g.mul(absorption,g.inv(g.mul(bead,0.58))))
    reflection = g.tag("Reflection", g.cadd(g.cscale((0.79,0.90,1.0,1),sheen),g.cadd(g.cscale((1.0,0.92,0.67,1),flash),g.cscale((0.93,0.97,1.0,1),shine))))
    g.out(Roughness=rough,Absorption=absorption,Reflection=reflection,Film=film,**{"Drop Mask":bead})
    return g.ng

def I_speed(g, i):
    """Metres per second. The game gives about 0.3, with a sign for the direction of the texture."""
    return g.tag("Speed", g.mul(g.absv(i["Run Speed"]),0.28))

def layer(g, n, v, light, rough, hair=0.0, skin=0.0):
    args = {k:g.inp[k] for k,*_ in SOCKETS}
    return g.sub_group("SP Wet Surface",**args,Normal=n,View=v,Light=light,
                       Roughness=rough,Hair=hair,Skin=skin).outputs

def finish(g,col,wet):
    if g.compact: return g.vmath("MULTIPLY_ADD", col, wet["Absorption"], wet["Reflection"])
    return g.cadd(g.cscale(col,wet["Absorption"]),wet["Reflection"])

def bind(c, inputs):
    tex = c.image("Wet Mask")
    if tex is None:
        return
    c.l.new(tex.outputs["Color"],inputs["Wet Mask"])
    c.l.new(tex.outputs["Alpha"],inputs["Wet Alpha"])
    inputs["Run Speed"].default_value = abs(c.S.get("Drips Speed", c.S.get("Trail Speed", 0.3)))
    for key in ("Drop Scale","Drop Seed","Drop Random Mask","Wet Roughness"):
        if key in c.S:
            inputs[key].default_value = c.S[key]
