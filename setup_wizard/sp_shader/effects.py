"""Bindings for extra materials on the new UEFormat models."""
from .dsl import G
from . import glow

def build_fire():
    g=G("SP Embers",[("Mask","float",0.),("Noise","float",0.5),("Fire","float",1.),
        ("Strength Light","float",3.),("Strength Shade","float",2.),("Lit","float",1.),
        ("Coal","color",(0.19,.038,.004,1)),("Flame","color",(.82,.13,.014,1)),
        ("Core","color",(8,1.5,0,1))],[("Radiance","color")])
    i=g.inp
    g.section("Heat", "INPUT")
    heat=g.tag("Heat", g.mul(i["Mask"],g.mad(i["Noise"],1.55,0.84)))
    g.section("Ember Color", "LIGHT")
    colour=g.tag("Coal to Flame", g.mixc(g.smooth(heat,0.01,0.32),i["Coal"],i["Flame"]))
    colour=g.tag("Flame to Core", g.mixc(g.smooth(heat,0.33,1.22),colour,i["Core"]))
    g.section("Strength", "SHADING")
    strength=g.tag("Glow Strength", g.mul(i["Fire"],g.lerp(i["Lit"],i["Strength Shade"],i["Strength Light"])))
    g.out(Radiance=g.cscale(colour,g.mul(strength,g.smooth(heat,0.009,0.43))))

def bind_fire(c,shader):
    mask=c.image("Emissive Fire Mask")
    if not mask:return
    ember=c.group("SP Embers")
    glow.drive_fire(ember.inputs["Fire"])
    sep=c.node("ShaderNodeSeparateColor")
    c.l.new(mask.outputs[0],sep.inputs[0])
    c.l.new(sep.outputs[0],ember.inputs["Mask"])
    for j,key in enumerate(("Coal","Flame","Core"),1):
        col=c.color(f"Fire Color {j}")
        if col:ember.inputs[key].default_value=col
    for side in ("Light","Shade"):
        ember.inputs["Strength "+side].default_value=c.scalar("Fire Strength in "+side,2.)
    c.l.new(shader.outputs["Lit"],ember.inputs["Lit"])
    noise=c.image("Distortion Map")
    if noise:
        til=c.color("Fire_TillingRG_SpeedBA") or (6,4,.1,.1)
        mapping=c.node("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value=(*til[:2],1.)
        glow.scroll(c,mapping,til[2:4])
        c.l.new(c.uv.outputs[0],mapping.inputs[0])
        c.l.new(mapping.outputs[0],noise.inputs[0])
        c.l.new(noise.outputs[0],ember.inputs["Noise"])
    # Add radiance after the environmental tint. Keep the garment's cutouts.
    glow.add_radiance(c,shader,ember.outputs[0])

def glass(c,m):
    c.mat.surface_render_method="BLENDED"
    c.mat.show_transparent_back=False
    tint=c.color("BaseMap Color 01",(.65,.75,.9,1))
    inside=c.color("FakeRefractionColor")
    # The game tints this glass with what it contains.
    if inside:tint=(*(a*.3+b*.7 for a,b in zip(tint[:3],inside[:3])),1)
    m.inputs["Base Color"].default_value=tint
    m.inputs["MRA"].default_value=(.48,.13,1,1)
    n=c.normal_map("Normal",0.45)
    if n: c.l.new(n,m.inputs["Normal"])
    edge=c.node("ShaderNodeLayerWeight")
    factor=c.node("ShaderNodeMapRange")
    factor.inputs[3].default_value=c.scalar("OpacityMax",.3)*(.12 if inside else .65)
    factor.inputs[4].default_value=c.scalar("Edge Opacity Max",1.)*(.5 if inside else .86)
    c.l.new(edge.outputs["Facing"],factor.inputs[0])
    blend=c.node("ShaderNodeMixShader")
    c.l.new(factor.outputs[0],blend.inputs[0])
    c.l.new(c.node("ShaderNodeBsdfTransparent").outputs[0],blend.inputs[1])
    c.l.new(m.outputs[0],blend.inputs[2])
    c.l.new(blend.outputs[0],c.out.inputs[0])

def build_gems():
    g=G("SP Gem Facets",[("Mask","color",(0,0,0,1)),("Texture","color",(0,0,0,1)),
        ("Normal","vector",(0,0,1)),("Albedo","color",(1,1,1,1))],[("Reflection","color")])
    g.section("Vectors", "INPUT")
    n=g.inp["Normal"]
    v=g.node("ShaderNodeNewGeometry").outputs["Incoming"]
    l=g.node("ShaderNodeAttribute",attribute_type="GEOMETRY",attribute_name="SP_LightDir").outputs["Vector"]
    h=g.tag("Half Vector", g.vnorm(g.vadd(l,v)))
    facet=g.sepc(g.inp["Texture"])[0]
    g.section("Sparkle", "SPECULAR")
    edge=g.tag("Edge Reflection", g.pw(g.inv(g.sat(g.vdot(n,v))),2.))
    glint=g.tag("Light Glint", g.pw(g.sat(g.vdot(n,h)),26.))
    glint=g.tag("Facet Sparkle", g.mul(g.add(glint,g.mul(edge,.27)),g.mad(facet,1.65,.23)))
    g.section("Stone Color", "SHADING")
    col=g.tag("Stone Tint", g.mixc(.35,g.inp["Albedo"],(1.,.89,.83,1)))
    g.out(Reflection=g.cscale(col,g.mul(g.sepc(g.inp["Mask"])[0],glint)))

def bind_gems(c,master):
    """The red channel selects stones. Move the sampled facets in view space."""
    if not c.T.get("Crystal Sparkle Map"):return
    mask=c.image("Crystal Mask")
    noise=c.image("Crystal Sparkle Map")
    if not (mask and noise):return
    gem=c.group("SP Gem Facets")
    c.l.new(mask.outputs[0],gem.inputs["Mask"])
    c.l.new(noise.outputs[0],gem.inputs["Texture"])
    for k,target in (("Normal","Normal"),("Base Color","Albedo")):
        if master.inputs[k].is_linked:c.l.new(master.inputs[k].links[0].from_socket,gem.inputs[target])
    vector=c.node("ShaderNodeVectorMath",operation="MULTIPLY_ADD")
    uv=c.node("ShaderNodeVectorMath",operation="SCALE")
    uv.inputs["Scale"].default_value=9.
    c.l.new(c.uv.outputs[0],uv.inputs[0])
    c.l.new(c.node("ShaderNodeTexCoord").outputs["Reflection"],vector.inputs[0])
    vector.inputs[1].default_value=(.17,.17,0.)
    c.l.new(uv.outputs[0],vector.inputs[2])
    c.l.new(vector.outputs[0],noise.inputs[0])
    c.l.new(gem.outputs[0],master.inputs["Emission"])
