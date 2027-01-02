"""EEVEE shadow detail and a shared skin response at the face/body boundary."""
import bpy
from mathutils.kdtree import KDTree
from .atmosphere import control, response
from .dsl import G
from .session import building
from . import doubles, goo, layout
from .matbuild import classify

BLEND = "SP Neck Blend"
MASK = "SP_Neck"
CHIN = "SP Chin Shadow"


def configure_preview(scene, screen=None):
    eevee = scene.eevee
    eevee.use_shadows = True
    eevee.shadow_resolution_scale = 1.0
    eevee.shadow_ray_count = max(eevee.shadow_ray_count, 3)
    eevee.shadow_step_count = max(eevee.shadow_step_count, 12)
    if eevee.taa_samples:
        eevee.taa_samples = max(eevee.taa_samples, 32)
    eevee.taa_render_samples = max(eevee.taa_render_samples, 64)
    # The studio HDRI otherwise counts as direct light in SP Light Probe. Every workspace is set, not only the open one.
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type == "VIEW_3D":
                shading = area.spaces.active.shading
                shading.use_scene_lights = True
                shading.use_scene_world = True


def configure_sun(data):
    data.use_shadow = True
    data.shadow_maximum_resolution = min(data.shadow_maximum_resolution, 0.0002)
    data.shadow_filter_radius = max(data.shadow_filter_radius, 1.4)


def _face_suns(arm):
    """The light that shines on the face only. Its blockers cast the shadows of the hair, the hat and the clothes."""
    ctrl = arm.get("_sp_control")
    sun = ctrl.get("_sp_sun") if ctrl else None
    if not sun:
        return []
    return [o for o in bpy.data.objects if o.type == "LIGHT" and o != sun and o.parent == sun.parent
            and o.light_linking.receiver_collection and o.light_linking.blocker_collection]


def configure_goo(scene, arm):
    goo.configure(scene, arm.get("_sp_control"), _face_suns(arm))


def _is_hair(obj):
    return obj.type == "MESH" and any("_Hair0" in s.material.get("_original_material_name", s.material.name)
                                      for s in obj.material_slots if s.material)


def face_hair_shadows(arm):
    """None when this rig has no separate face light."""
    suns = _face_suns(arm)
    return all("_sp_all_blockers" not in s for s in suns) if suns else None


def set_face_hair_shadows(arm, value):
    """Hair stops shading the face; the hat and the clothes still do. The original blockers are kept for later."""
    if goo.available():
        goo.face_receives_shadows(arm["_sp_control"], value)
    for sun in _face_suns(arm):
        linking = sun.light_linking
        if value and "_sp_all_blockers" in sun:
            reduced = linking.blocker_collection
            linking.blocker_collection = sun["_sp_all_blockers"]
            del sun["_sp_all_blockers"]
            if reduced and reduced.users == 0:
                bpy.data.collections.remove(reduced)
        elif not value and "_sp_all_blockers" not in sun:
            everything = linking.blocker_collection
            reduced = bpy.data.collections.new("SP_FaceBlockers_NoHair")
            for obj in everything.all_objects:
                if not _is_hair(obj):
                    reduced.objects.link(obj)
            sun["_sp_all_blockers"] = everything
            linking.blocker_collection = reduced


def _tree(points):
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        tree.insert(point, i)
    tree.balance()
    return tree


def _paint_boundary(meshes):
    # SP_RestMeters is recorded before rigging. Keep the mask fixed to the
    # surface through poses, shape keys and transforms of the whole rig.
    regions = {}
    points = {"face": [], "body": []}
    for obj in meshes:
        mesh = obj.data
        rest = mesh.attributes.get("SP_RestMeters")
        if not rest or mesh in regions:
            continue
        slots = {}
        for i, slot in enumerate(obj.material_slots):
            name = slot.material.get("_original_material_name", slot.name) if slot.material else ""
            if "_Face0" in name:
                slots[i] = "face"
            elif "_Skin0" in name:
                slots[i] = "body"
        if not slots:
            continue
        vertices = regions[mesh] = {}
        for poly in mesh.polygons:
            kind = slots.get(poly.material_index)
            if kind:
                for i in poly.vertices:
                    vertices[i] = kind
        for i, kind in vertices.items():
            points[kind].append(rest.data[i].vector.copy())
    if not all(points.values()):
        return 0
    body = _tree(points["body"])
    seam = [v for v in points["face"] if body.find(v)[2] < 1e-5]
    if len(seam) < 3:
        return 0
    boundary = _tree(seam)
    for mesh, vertices in regions.items():
        values = [0.0] * len(mesh.vertices)
        rest = mesh.attributes["SP_RestMeters"]
        for i, kind in vertices.items():
            distance = boundary.find(rest.data[i].vector)[2]
            width = 0.018 if kind == "face" else 0.012
            values[i] = max(0.0, 1.0 - distance / width)
        mask = mesh.attributes.get(MASK) or mesh.attributes.new(MASK, "FLOAT", "POINT")
        mask.data.foreach_set("value", values)
        mesh.update()
    return len(seam)


def _build_blend():
    g = G(BLEND, [("Surface", "color", None), ("Base Color", "color", None),
                  ("Debug", "int", 0)], [("Color", "color")])
    g.section("Seam Mask", "INPUT")
    weight = g.node("ShaderNodeAttribute", attribute_name=MASK).outputs["Fac"]
    weight = g.tag("Seam Mask", g.mul(g.smooth(weight, 0.0, 0.98), g.lt(g.inp["Debug"], 0.5)))
    g.section("Shared Light", "LIGHT")
    # The two light receivers use different shadow blockers. Use a single
    # smooth diffuse term at coincident vertices, ignoring their normal maps.
    # Read SP_LightDir directly instead of instantiating a second SP Light Probe (avoids duplicate ShaderToRGB).
    normal = g.node("ShaderNodeNewGeometry").outputs["Normal"]
    at = g.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name="SP_LightDir")
    v = at.outputs["Vector"]
    direction = g.tag("Light Direction", g.vnorm(g.mixv(g.gt(g.vmath("LENGTH", v), 0.001), (0.35, -0.8, 0.48), v)))
    lit = g.tag("Soft Light", g.smooth(g.vdot(normal, direction), 0.28, 0.82))
    key = g.tag("Key Level", g.sat(g.div(control(g, "SP_Key_Intensity"), 3.0)))
    lit = g.tag("Soft Light × Key", g.mul(lit, key))
    g.section("Shared Skin Color", "SKIN")
    tint = g.tag("Skin Light Tint", g.mixc(lit, (0.725, 0.486, 0.464, 1), (1.55, 1.44, 1.36, 1)))
    col = g.tag("Tinted Base Color", g.cmul(g.inp["Base Color"], tint))
    col = g.tag("With Ambient", g.cscale(col, g.add(0.95, g.div(control(g, "SP_Ambient"), 3.0))))
    col = g.tag("Final Color", response(g, col, lit))
    g.section("Blend", "SHADING")
    g.out(Color=g.mixc(weight, g.inp["Surface"], col))
    return g.ng


def setup_neck(ctrl, meshes):
    # Also run by "Update Shadows & Neck", which repairs characters imported with an older version.
    doubles.separate_linings(meshes, {s.material for o in meshes for s in o.material_slots if s.material
                                      and s.material.get("_sp_control") == ctrl and classify(s.material.name) == "body"})
    with building(ctrl) as session:
        groups = session.groups
        targets = ("SP Face", "SP Body Skin")
        if not all(name in groups for name in (*targets, "SP Light Probe", "SP Color Response")):
            return 0
        count = _paint_boundary(meshes)
        if not count:
            return 0
        insert_blend(groups)
        return count


def insert_blend(groups):
    """Splice the seam correction between the final colour and the shader of both skins."""
    blend = groups.get(BLEND) or _build_blend()
    for name in ("SP Face", "SP Body Skin"):
        tree = groups[name]
        if any(n.type == "GROUP" and n.node_tree == blend for n in tree.nodes):
            continue
        with layout.editing(tree):
            inputs = layout.group_input(tree)
            output = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output)
            color = output.inputs["Color"]
            if not color.is_linked:
                continue
            source = color.links[0].from_socket
            destinations = [link.to_socket for link in source.links
                            if link.to_node.type == "EMISSION" or link.to_socket == color]
            node = tree.nodes.new("ShaderNodeGroup")
            node.node_tree = blend
            node.name = node.label = BLEND
            layout.assign(node, source.node.get("sp_section") or "Neck Seam", "SKIN")
            tree.links.new(source, node.inputs["Surface"])
            for socket in ("Base Color", "Debug"):
                tree.links.new(inputs.outputs[socket], node.inputs[socket])
            for socket in destinations:
                tree.links.new(node.outputs["Color"], socket)


def _build_chin():
    """The painted face shadow has a step in the middle of the chin, never meant to be seen from below."""
    g = G(CHIN, [("Painted Shadow", "float", 1.0), ("Normal", "vector", (0, 0, 1), {"hide_value": True}),
                 ("Light Dir", "vector", (0, 0, 1)), ("Head Forward", "vector", (0, -1, 0)),
                 ("Head Right", "vector", (1, 0, 0))], [("Lit", "float")], compact=True)
    g.section("Under the Chin", "INPUT")
    up = g.tag("Head Up", g.vmath("CROSS_PRODUCT", g.inp["Head Forward"], g.inp["Head Right"]))
    down = g.tag("Facing Down", g.vdot(g.inp["Normal"], up))
    under = g.tag("Under the Chin", g.smooth(down, -0.48, -0.70))     # starts below what the front view shows
    g.section("Real Shape Shadow", "SHADOW")
    shape = g.tag("Shape Shadow", g.smooth(g.vdot(g.inp["Normal"], g.inp["Light Dir"]), -0.1, 0.25))
    g.out(Lit=g.mixf(under, g.inp["Painted Shadow"], shape))
    return g.ng


def insert_chin(groups):
    """Under the chin, follow the real shape instead of the painted map. Safe to repeat."""
    face = groups.get("SP Face")
    if not face or any(n.type == "GROUP" and n.node_tree and n.node_tree.get("_sp_group") == CHIN for n in face.nodes):
        return False
    chin = groups.get(CHIN) or _build_chin()
    with layout.editing(face):
        nodes = {n.node_tree.get("_sp_group"): n for n in face.nodes if n.type == "GROUP" and n.node_tree}
        painted, light = nodes["SP Face SDF"], nodes["SP Lighting"]
        lit = painted.outputs["Lit SDF"]
        targets = [link.to_socket for link in lit.links]
        node = face.nodes.new("ShaderNodeGroup")
        node.node_tree = chin
        node.name = node.label = CHIN
        layout.assign(node, painted.get("sp_section") or "Painted Shadow (SDF)", "SHADOW")
        face.links.new(lit, node.inputs["Painted Shadow"])
        for name, source in (("Normal", light), ("Light Dir", light), ("Head Forward", painted), ("Head Right", painted)):
            face.links.new(source.inputs[name].links[0].from_socket, node.inputs[name])
        for socket in targets:
            face.links.new(node.outputs["Lit"], socket)
    return True
