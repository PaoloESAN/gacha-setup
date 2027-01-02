"""Fur made of thin shells, for any material that declares a Fur Pattern."""
import bpy
from .dsl import G

NAME = "SP Fur Shells"


def _tree():
    ng = bpy.data.node_groups.get(NAME)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(NAME, "GeometryNodeTree")
    for name, kind, side in (("Geometry", "Geometry", "INPUT"), ("Fur Material", "Material", "INPUT"), ("Length", "Float", "INPUT"),
                             ("Layers", "Int", "INPUT"), ("Geometry", "Geometry", "OUTPUT")):
        ng.interface.new_socket(name, in_out=side, socket_type="NodeSocket" + kind)
    N, L = ng.nodes, ng.links.new
    def node(kind, x, y=0, **props):
        n = N.new(kind); n.location = (x, y)
        for k, v in props.items(): setattr(n, k, v)
        return n
    gin, out = node("NodeGroupInput", -1200), node("NodeGroupOutput", 1100)
    pick = node("GeometryNodeMaterialSelection", -1000, -200)
    split = node("GeometryNodeSeparateGeometry", -800, domain="FACE")
    one = node("GeometryNodeGeometryToInstance", -600)
    copies = node("GeometryNodeDuplicateElements", -400, domain="INSTANCE")
    layer = node("ShaderNodeMath", -200, -250, operation="DIVIDE")
    store = node("GeometryNodeStoreNamedAttribute", 0, data_type="FLOAT", domain="INSTANCE")
    real = node("GeometryNodeRealizeInstances", 200)
    read = node("GeometryNodeInputNamedAttribute", 0, -500, data_type="FLOAT")
    normal = node("GeometryNodeInputNormal", 200, -400)
    far = node("ShaderNodeMath", 200, -550, operation="MULTIPLY")
    push = node("ShaderNodeVectorMath", 400, -400, operation="SCALE")
    move = node("GeometryNodeSetPosition", 600)
    join = node("GeometryNodeJoinGeometry", 850)
    L(gin.outputs["Fur Material"], pick.inputs["Material"])
    L(gin.outputs["Geometry"], split.inputs["Geometry"]); L(pick.outputs[0], split.inputs["Selection"])
    L(split.outputs[0], one.inputs[0]); L(one.outputs[0], copies.inputs["Geometry"]); L(gin.outputs["Layers"], copies.inputs["Amount"])
    L(copies.outputs["Duplicate Index"], layer.inputs[0]); L(gin.outputs["Layers"], layer.inputs[1])
    L(copies.outputs["Geometry"], store.inputs["Geometry"]); store.inputs["Name"].default_value = "SP_FurLayer"
    L(layer.outputs[0], next(s for s in store.inputs if s.name == "Value" and s.enabled))
    L(store.outputs[0], real.inputs[0]); read.inputs[0].default_value = "SP_FurLayer"
    height = next(s for s in read.outputs if s.name == "Attribute" and s.enabled)
    L(height, far.inputs[0]); L(gin.outputs["Length"], far.inputs[1])
    L(normal.outputs[0], push.inputs[0]); L(far.outputs[0], push.inputs["Scale"])
    L(real.outputs[0], move.inputs["Geometry"]); L(push.outputs[0], move.inputs["Offset"])
    L(split.outputs[1], join.inputs[0]); L(move.outputs[0], join.inputs[0]); L(join.outputs[0], out.inputs[0])
    return ng


def build_fur():
    g = G("SP Fur", [("Base Color", "color", (1, 1, 1, 1)), ("Root Color", "color", (1, 1, 1, 1)), ("Tip Color", "color", (1, 1, 1, 1)),
                     ("Pattern", "float", 0.5), ("Shade Between Hairs", "float", 0.35)],
          [("Color", "color"), ("Alpha", "float"), ("Clip", "float")], compact=True)
    I = g.inp
    g.section("Height of the Layer", "INPUT", "0 on the skin, 1 at the end of the hairs")
    layer = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_FurLayer").outputs["Fac"]
    g.section("Hairs", "ALPHA", "Each hair gets thinner towards its end")
    clip = g.tag("Hair Cut", g.mad(g.pw(layer, 0.8), 0.62, -0.01))
    g.section("Color", "SHADING")
    tint = g.tag("Root to Tip", g.mixc(layer, I["Root Color"], I["Tip Color"]))
    depth = g.tag("Shade in the Fur", g.lerp(g.smooth(layer, 0.0, 0.75), g.inv(I["Shade Between Hairs"]), 1.0))
    g.out(Color=g.cscale(g.cmul(I["Base Color"], tint), g.mul(depth, 1.35)), Alpha=I["Pattern"], Clip=clip)


def bind(c, shader):
    pattern = c.image("Fur Pattern")
    if not pattern:
        return
    fur = c.group("SP Fur")
    base = c.image("Base Texture", "sRGB")
    if base: c.l.new(base.outputs["Color"], fur.inputs["Base Color"])
    scale = c.node("ShaderNodeMapping")
    scale.inputs["Scale"].default_value = (c.scalar("Fur Pattern TilingX", 10.), c.scalar("Fur Pattern TilingY", 10.), 1)
    c.l.new(c.uv.outputs[0], scale.inputs[0]); c.l.new(scale.outputs[0], pattern.inputs[0])
    grey = c.node("ShaderNodeSeparateColor")
    c.l.new(pattern.outputs["Color"], grey.inputs[0]); c.l.new(grey.outputs[0], fur.inputs["Pattern"])
    for sock, key in (("Root Color", "Root Colour"), ("Tip Color", "Tip Colour")):
        col = c.color(key)
        if col: fur.inputs[sock].default_value = col
    fur.inputs["Shade Between Hairs"].default_value = c.scalar("AO Strength", .35)
    for a, b in (("Color", "Base Color"), ("Alpha", "Alpha"), ("Clip", "Clip")): c.l.new(fur.outputs[a], shader.inputs[b])
    c.mat["_sp_effect"], c.mat["_sp_cast_outline"] = "fur", False


def shells(meshes):
    for obj in meshes:
        for i, slot in enumerate(obj.material_slots):
            mat = slot.material
            if not mat or mat.get("_sp_effect") != "fur" or any(m.type == "NODES" and m.name.startswith(NAME) for m in obj.modifiers):
                continue
            points = [obj.data.vertices[v].co for p in obj.data.polygons if p.material_index == i for v in p.vertices]
            if not points:
                continue
            thin = min(max(p[k] for p in points) - min(p[k] for p in points) for k in range(3))
            mod = obj.modifiers.new(NAME, "NODES")
            mod.node_group = _tree()
            from ..operators.sp_operations import _set_gn_input
            for name, value in (("Fur Material", mat), ("Length", thin * 0.13), ("Layers", 16)):
                _set_gn_input(mod, mod.node_group, name, value)
