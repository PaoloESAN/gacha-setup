"""Silk response for material instances declaring the two Silk Strength scalars."""
from .dsl import G
SOCKETS=[("Silk Mix","float",1.),("Silk Light","float",0.0),("Silk Shade","float",0.0),("Silk Detail","float",0.5),
         ("Silk Tint","color",(0.35,0.31,0.28,1)),("Silk Width","float",1.0)]
def bind(c,I):
    if "Silk Strength 1" not in c.S:return
    from .control import drive,get_control
    ctrl=get_control()
    if "SP_Silk" not in ctrl:
        ctrl["SP_Silk"]=1.
        ctrl.id_properties_ui("SP_Silk").update(min=0.,max=1.,description="Silk sheen and weave density at grazing angles")
    drive(c.nt,I["Silk Mix"].node,"Silk Mix","SP_Silk")
    I["Silk Light"].default_value=c.S["Silk Strength 1"]
    I["Silk Shade"].default_value=c.scalar("Silk Strength in Shade",0.8)
    I["Silk Width"].default_value=c.scalar("Silk  Width 1",1.0)
    tint=c.color("AnisotropyHighLight01 Color")
    if tint:I["Silk Tint"].default_value=tint
    detail=c.image("Detail NormalMap")
    if detail:
        uv=c.node("ShaderNodeVectorMath",operation="MULTIPLY")
        uv.inputs[1].default_value=(c.color("Detail Normal Tilling") or (1,1,1,1))[:3]
        c.l.new(c.uv.outputs[0],uv.inputs[0])
        c.l.new(uv.outputs[0],detail.inputs["Vector"])
        sep=c.node("ShaderNodeSeparateColor")
        c.l.new(detail.outputs[0],sep.inputs[0])
        c.l.new(sep.outputs[1],I["Silk Detail"])

def build():
    g=G("SP Silk",SOCKETS+[("Color","color",(0,0,0,1)),("Albedo","color",(0,0,0,1)),("Normal","vector",(0,0,1)),
        ("Light","vector",(0,-1,0)),("Lit","float",1.0)],[("Color","color"),("Weight","float")], compact=True)
    i=g.inp
    g.section("Silk Amount", "INPUT")
    n=i["Normal"]
    v=g.node("ShaderNodeNewGeometry").outputs["Incoming"]
    l=i["Light"]
    facing=g.tag("Facing Camera", g.sat(g.vdot(n,v)))
    weight=g.tag("Silk Weight", g.mul(i["Silk Mix"],g.sat(g.lerp(i["Lit"],i["Silk Shade"],i["Silk Light"]))))
    g.section("Weave Density", "SHADING")
    # The artist painted a lighter weave on the stretched fabric.
    stretch=g.tag("Stretched Fabric", g.smooth(g.lum(i["Albedo"]),0.006,0.035))
    # The optical path through the mesh lengthens at grazing angles.
    trans=g.tag("See-through Amount", g.pw(facing,2.4))
    base=g.tag("Woven Color", g.cscale(i["Color"],g.mul(g.mad(trans,0.68,0.14),g.lerp(stretch,0.48,1.05))))
    g.section("Sheen", "SPECULAR")
    # Fine ribbing perturbs a broad, off-axis textile highlight.
    h=g.tag("Half Vector", g.vnorm(g.vadd(v,g.vscale(l,0.29))))
    gleam=g.tag("Sheen Shape", g.pw(g.sat(g.vdot(n,h)),g.div(10.0,g.mx(i["Silk Width"],0.4))))
    yarn=g.tag("Yarn Pattern", g.sat(g.mad(g.sub(i["Silk Detail"],0.5),4.0,0.5)))
    gleam=g.tag("Sheen Strength", g.mul(gleam,g.mul(g.lerp(yarn,0.104,0.215),g.lerp(stretch,0.24,1.0))))
    g.section("Combine", "SHADING")
    shade=g.tag("Sheen in Shade", g.lerp(i["Lit"],0.48,1.0))
    c=g.tag("Silk Color", g.cadd(base,g.cscale(g.cmul(i["Silk Tint"],(1.16,1.0,0.96,1)),g.mul(shade,gleam))))
    g.out(Color=g.mixc(weight,i["Color"],c),Weight=weight)

def density(c,I,base):
    # Munin's dark hosiery atlas fades towards the ankle. Modulate only the
    # specular tint using that painted gradient, preserving the normal detail.
    if not base or "Silk Strength 1" not in c.S or c.char!="Munin":return
    lum=c.node("ShaderNodeRGBToBW")
    c.l.new(base.outputs[0],lum.inputs[0])
    strength=c.node("ShaderNodeMapRange",interpolation_type="SMOOTHSTEP",label="Weave Density")
    for idx,value in enumerate((.020,.064,.125,1.3),1):strength.inputs[idx].default_value=value
    c.l.new(lum.outputs[0],strength.inputs[0])
    tint=c.node("ShaderNodeVectorMath",operation="SCALE")
    tint.inputs[0].default_value=I["Silk Tint"].default_value[:3]
    c.l.new(strength.outputs[0],tint.inputs["Scale"])
    c.l.new(tint.outputs[0],I["Silk Tint"])
