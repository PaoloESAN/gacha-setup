import bpy
from .dsl import G

def build_outline():
    """SP Outline — inverted-hull outline shading.  Colour = base colour darkened + tinted (the in-game outline is thin, dark grey-brown, base-colour-dependent).
    MI flags: bCastOutline=True on all body/face/hair materials; PowerOutlineColor (1,0.044,0.1) is a 'power state' colour (default OFF here)."""
    g = G("SP Outline", [("Base Color", "color", (0.5, 0.5, 0.5, 1)), ("Alpha", "float", 1.0), ("Clip", "float", 0.3333),
                         ("Transparency","float",1.0), ("Fringe","float",0.0), ("Darken", "float", 0.28), ("Outline Color", "color", (0.04, 0.035, 0.045, 1)), ("Tint Strength", "float", 0.45),
                         ("Power State", "float", 0.0), ("Power Color", "color", (1.0, 0.044, 0.1, 1)), ("Visible", "float", 1.0)],
          [("Shader", "shader")])
    I = g.inp
    g.section("Outline Color", "SHADING")
    col = g.tag("Darkened Base Color", g.mixc(I["Tint Strength"], g.cscale(I["Base Color"], I["Darken"]), I["Outline Color"]))
    col = g.tag("Power State", g.mixc(I["Power State"], col, I["Power Color"]))
    g.section("Visibility", "ALPHA")
    from .lighting import panel_ambient_tint
    col = panel_ambient_tint(g, col)
    em = g.node("ShaderNodeEmission"); g.set(em.inputs["Color"], col)
    tr = g.node("ShaderNodeBsdfTransparent")
    # The inverted hull must NOT cast shadows (it sits a hair's breadth above the surface it outlines -> shadow acne / rectangular dotted patches on hair cards, found by diagnostics)
    lp = g.node("ShaderNodeLightPath")
    mask = g.node("ShaderNodeAttribute",attribute_type="GEOMETRY",attribute_name="SP_Fringe").outputs["Fac"]
    visible=g.tag("Fringe Fade", g.mul(I["Visible"],g.inv(g.smooth(g.mul(g.mul(mask,I["Fringe"]),I["Transparency"]),0.008,0.12))))
    mix = g.node("ShaderNodeMixShader"); g.set(mix.inputs[0], g.mul(g.mul(g.lerp(I["Transparency"],1.0,g.gt(I["Alpha"], I["Clip"])), visible), g.sub(1.0, lp.outputs["Is Shadow Ray"])))
    g.ng.links.new(tr.outputs[0], mix.inputs[1]); g.ng.links.new(em.outputs[0], mix.inputs[2])
    g.out(Shader=mix.outputs[0]); return g.ng
