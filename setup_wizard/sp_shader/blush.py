"""A UV-space flush applied before the shared daylight/weather response."""
import bpy
from .atmosphere import control
from .dsl import G
from .session import building
from . import layout

GROUP = "SP Blush"
DEFAULT_TINT = (1.0, .085, .155)
SETTINGS = {
    "SP_Blush": (0., 0., 1., "Cheek blush intensity"),
    "SP_Blush_Size": (1., .5, 1.5, "Size of the blush on the cheekbones"),
    "SP_Blush_Nose": (.18, 0., 1., "Extend the colour towards the nose"),
}


def initialize(ctrl, reset=False):
    for key, (value, low, high, doc) in SETTINGS.items():
        if reset or key not in ctrl:
            ctrl[key] = value
        ctrl.id_properties_ui(key).update(default=value, min=low, max=high, description=doc)
    if reset or "SP_Blush_Color" not in ctrl:
        ctrl["SP_Blush_Color"] = list(DEFAULT_TINT)
    ctrl.id_properties_ui("SP_Blush_Color").update(
        default=DEFAULT_TINT, min=0., max=1., subtype="COLOR", description="Blush color")


def find_cheek(ctrl):
    """Middle of the cheek on the face texture (distance from the symmetry axis, height), found under the eyes."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    for obj in bpy.data.objects:
        if obj.type != "MESH" or "UV0" not in obj.data.uv_layers:
            continue
        mesh = obj.data
        names = [s.material.name if s.material and s.material.get("_sp_control") == ctrl else "" for s in obj.material_slots]
        skin = [p for p in mesh.polygons if p.material_index < len(names) and "_Face01_A" in names[p.material_index]]
        eye = [mesh.vertices[k].co for p in mesh.polygons if p.material_index < len(names)
               and "_Pupil01" in names[p.material_index] for k in p.vertices]
        eye = [co for co in eye if co.x > 0]
        if not skin or not eye:
            continue
        x, z = ([co[axis] for co in eye] for axis in (0, 2))
        below = (min(z) + max(z)) / 2 - .95 * (max(z) - min(z))
        tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], [tuple(p.vertices) for p in skin])
        front = min(v.co.y for v in mesh.vertices) - 1
        spot, _, index, _ = tree.ray_cast(Vector(((min(x) + max(x)) / 2, front, below)), Vector((0, 1, 0)))
        if index is None:
            continue
        uv = mesh.uv_layers["UV0"].data
        corners = [mesh.vertices[k].co for k in skin[index].vertices[:3]]
        place = barycentric_transform(spot, *corners, *[uv[k].uv.to_3d() for k in skin[index].loop_indices[:3]])
        if .05 < abs(place.x - .5) < .2 and .35 < place.y < .6:
            return abs(place.x - .5), place.y
    return .112, .467


def _build(ctrl):
    g = G(GROUP, [("Skin", "color", None)], [("Color", "color")], compact=True)
    g.section("Character Settings", "INPUT")
    amount = control(g, "SP_Blush")
    radius = control(g, "SP_Blush_Size")
    nose = control(g, "SP_Blush_Nose")
    tint = g.node("ShaderNodeRGB", "SP_Blush_Color").outputs[0]
    tint.default_value = (*ctrl["SP_Blush_Color"], 1.)
    for i in range(3):
        driver = tint.driver_add("default_value", i).driver
        driver.type = "AVERAGE"
        var = driver.variables.new()
        var.type = "SINGLE_PROP"
        var.targets[0].id = ctrl
        var.targets[0].data_path = f'["SP_Blush_Color"][{i}]'

    g.section("Face Position", "INPUT")
    # UV0 follows the skin through head turns and facial shape keys.
    u, v, _ = g.sepxyz(g.node("ShaderNodeUVMap", uv_map="UV0").outputs[0])
    x = g.tag("Distance From Center", g.absv(g.sub(u, .5)))
    center, height = find_cheek(ctrl)

    def ellipse(cx, cy, width, depth):
        dx = g.div(g.sub(x, cx), width)
        dy = g.div(g.sub(v, cy), depth)
        distance = g.tag("Ellipse Distance", g.sqrt(g.add(g.mul(dx, dx), g.mul(dy, dy))))
        return g.inv(g.smooth(distance, 0., radius))

    g.section("Cheeks & Nose", "SKIN")
    cheek = g.tag("Cheeks", ellipse(center, height, .106, .056))
    bridge = g.tag("Nose", ellipse(0., height + .014, .116, .036))
    mask = g.tag("Blush Mask", g.add(cheek, g.mul(g.inv(cheek), g.mul(nose, bridge))))
    g.section("Tint the Skin", "SKIN")
    # Tint the lit skin so shadows and fine texture stay visible.
    skin = g.inp["Skin"]
    pigment = g.tag("Lit Pigment", g.cscale(tint, g.mul(g.lum(skin), 1.72)))
    g.out(Color=g.mixc(g.mul(g.mul(amount, .87), mask), skin, pigment))
    return g.ng


def install(ctrl):
    """Add the same effect to fresh imports and existing SP faces, once per rig."""
    with building(ctrl) as session:
        face = session.groups.get("SP Face")
        if not face:
            return False
        with layout.editing(face):
            return _splice(ctrl, session, face)


def _splice(ctrl, session, face):
    response = next((n for n in face.nodes if n.type == 'GROUP' and n.node_tree
                     and n.node_tree.get("_sp_group") == "SP Color Response"), None)
    if not response or not response.inputs["Color"].is_linked:
        return False
    initialize(ctrl)
    dst = response.inputs["Color"]
    source = dst.links[0].from_socket
    group = session.groups.get(GROUP)
    if group and source.node.type == 'GROUP' and source.node.node_tree == group:
        return True
    node = face.nodes.new("ShaderNodeGroup")
    node.node_tree = group or _build(ctrl)
    node.name = node.label = GROUP
    layout.assign(node, response.get("sp_section") or "Blush", "SKIN")
    face.links.new(source, node.inputs["Skin"])
    face.links.new(node.outputs["Color"], dst)
    return True
