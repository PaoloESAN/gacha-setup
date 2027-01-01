"""One bounded corneal reflection and a separate painted catchlight per character."""
from .atmosphere import control
from .dsl import G
from .session import building, current
from . import layout

GROUP = "SP Cornea"
SETTINGS = {
    "SP_Eye_Reflection": (.65, "Moving reflection on the cornea. At zero, only the painted catchlights remain"),
    "SP_Eye_Catchlights": (1., "Intensity of the small catchlights painted on the eyes"),
}
SOCKETS = [("Matcap", "color", None), ("Matcap Alpha", "float", .1),
           ("Matcap Light", "float", 3.), ("Matcap Shade", "float", 3.),
           ("Opacity", "float", .6), ("Emission Tex", "color", None),
           ("Emissive Add", "float", .3), ("Lit", "float", 1.)]


def initialize(ctrl, reset=False):
    for name, (value, description) in SETTINGS.items():
        if reset or name not in ctrl:
            ctrl[name] = value
        ctrl.id_properties_ui(name).update(min=0., max=1., default=value, description=description)


def build():
    initialize(current().control)
    g = G(GROUP, SOCKETS, [("Shader", "shader")], compact=True)
    i = g.inp
    g.section("Reflection Strength", "LIGHT")
    # The old shader amplified both RGB and alpha by gain. On Ashley World
    # the exported gain reaches 15. Apply it once, then compress all channels
    # together so hue is preserved and even a white matcap adds < 0.14 linear.
    gain = g.tag("Lit / Shaded Gain", g.mixf(i["Lit"], i["Matcap Shade"], i["Matcap Light"]))
    strength = g.tag("Reflection Strength", g.mul(g.mx(0., gain), g.mul(g.sat(i["Opacity"]), g.sat(i["Matcap Alpha"]))))
    g.section("Moving Reflection", "SPECULAR")
    r, green, b = g.sepc(i["Matcap"])
    peak = g.tag("Brightest Channel", g.mul(strength, g.mx(g.mx(r, green), b)))
    limited = g.div(strength, g.mad(peak, 1./.14, 1.), label="Reflection roll-off")
    surface = g.tag("Moving Reflection", g.cscale(i["Matcap"], g.mul(limited, control(g, "SP_Eye_Reflection"))))

    g.section("Painted Catchlights", "SPECULAR")
    # Painted highlights are local to the iris and independent of camera angle.
    sparkle = g.tag("Catchlight Mask", g.smooth(g.lum(i["Emission Tex"]), .035, .6))
    weight = g.tag("Catchlight Strength", g.mul(sparkle, g.add(1., g.sat(i["Emissive Add"]))))
    glint = g.tag("Painted Catchlights", g.cscale(i["Emission Tex"], g.mul(weight, control(g, "SP_Eye_Catchlights"))))
    g.section("Shader", "ALPHA")
    from .lighting import panel_ambient_tint
    emission = g.node("ShaderNodeEmission")
    g.set(emission.inputs["Color"], panel_ambient_tint(g, g.cadd(surface, glint)))
    add = g.node("ShaderNodeAddShader")
    g.set(add.inputs[0], g.node("ShaderNodeBsdfTransparent").outputs[0])
    g.set(add.inputs[1], emission.outputs[0])
    g.out(Shader=add.outputs[0])
    return g.ng


def attach(tree, inputs, lit, section="Cornea"):
    group = current().groups.get(GROUP) or build()
    node = tree.nodes.new("ShaderNodeGroup")
    node.name = node.label = GROUP
    node.node_tree = group
    layout.assign(node, section, "SPECULAR")
    for key, *_ in SOCKETS:
        tree.links.new(lit if key == "Lit" else inputs[key], node.inputs[key])
    return node


def install(ctrl):
    """Replace only the cornea branch of an older SP Eyes graph, leaving its inputs intact."""
    with building(ctrl) as session:
        tree = session.groups.get("SP Eyes")
        if not tree:
            return False
        if any(n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == GROUP
               for n in tree.nodes):
            initialize(ctrl)
            return True
        with layout.editing(tree):
            return _splice(tree)


def _splice(tree):
    gin = next((n for n in tree.nodes if n.type == "GROUP_INPUT" and
                all(key in n.outputs for key, *_ in SOCKETS if key != "Lit")), None)
    lighting = next((n for n in tree.nodes if n.type == "GROUP" and n.node_tree
                     and n.node_tree.get("_sp_group") == "SP Lighting"), None)
    # In older graphs only mode 1 mixes transparent with an additive shader.
    candidates = [n for n in tree.nodes if n.type == "MIX_SHADER" and
                  n.inputs[1].is_linked and n.inputs[1].links[0].from_node.type == "BSDF_TRANSPARENT"
                  and n.inputs[2].is_linked and n.inputs[2].links[0].from_node.type == "ADD_SHADER"
                  and n.outputs[0].is_linked]
    if not gin or not lighting or len(candidates) != 1:
        return False
    old = candidates[0]
    targets = [link.to_socket for link in old.outputs[0].links]
    node = attach(tree, gin.outputs, lighting.outputs["Lit"])
    node.location = (old.location.x, min(n.location.y for n in tree.nodes) - 450)
    node.width = 225
    for target in targets:
        tree.links.new(node.outputs["Shader"], target)
    old.label = "Previous cornea (disconnected)"
    old.hide = True
    return True
