"""Silver Palace material, outline and lighting hooks for the Gacha Setup workflow."""
import math
import bpy
from mathutils import Matrix, Vector, Quaternion

from . import build_groups, control, fringe, layout, matbuild, shadows, boots, blush
from .session import building
from ..utils.sp_json_parser import find_sp_material_data, _clean_material_key


def controller(materials):
    return next((m["_sp_control"] for m in materials if m and m.get("_sp_control")), None)


def source_meshes(context, arm):
    for obj in context.scene.objects:
        if obj.type != "MESH":
            continue
        if arm and obj.parent != arm and not any(
                mod.type == "ARMATURE" and mod.object == arm for mod in obj.modifiers):
            continue
        if any(_clean_material_key(slot.name).startswith("MI_") for slot in obj.material_slots):
            yield obj


def _rest_attributes(meshes, character):
    fringe.paint(meshes)
    for obj in meshes:
        mesh = obj.data
        matrix = obj.matrix_world.to_3x3()
        if "SP_RestMeters" not in mesh.attributes:
            rest = mesh.attributes.new("SP_RestMeters", "FLOAT_VECTOR", "POINT")
            rest.data.foreach_set("vector", [v for vert in mesh.vertices for v in matrix @ vert.co])
        if character == "Munin" and "SP_KeepGlove" not in mesh.attributes:
            slots = {i for i, s in enumerate(obj.material_slots) if "_Equip01_" in s.name}
            if slots:
                keep = mesh.attributes.new("SP_KeepGlove", "FLOAT", "FACE")
                for poly in mesh.polygons:
                    if poly.material_index in slots and (matrix @ poly.center).x > 0.25:
                        keep.data[poly.index].value = 1.0


def _character(names):
    for name in names:
        for key in ("AshleyWorld", "Ashley", "Rosy", "Munin", "Firtho", "Alf"):
            if name.startswith("MI_" + key):
                return key
    return next(iter(names)).split("_")[1]


def bind(context, arm, meshes, json_index, tex_index, legacy):
    materials = {s.material for o in meshes for s in o.material_slots
                 if s.material and s.material.get("_original_material_name")}
    jobs = []
    for mat in materials:
        name = _clean_material_key(mat["_original_material_name"])
        data = find_sp_material_data(name, json_index, tex_index)
        if mat.get("_sp_is_null"):
            continue
        kind = matbuild.classify(name)
        tex = data["textures"] if data else {}
        # Preserve the built-in behavior for incomplete exports and FX-only veils.
        if (not data or (kind in ("face", "hair", "skin") and "BaseMap" not in tex)
                or ("BaseMap" not in tex and ("ColorTex2" in tex or "MergeTex2" in tex))):
            if not mat.get("_sp_control"):
                legacy(mat, name, data, tex_index)
            print("[SP] Legacy fallback", name)
            continue
        jobs.append((mat, name, data, kind))
    if not jobs:
        return len(materials)
    ctrl = controller(materials)
    if not ctrl:
        ctrl = bpy.data.objects.new("SP_Control", None)
        collection = arm.users_collection[0] if arm and arm.users_collection else context.scene.collection
        collection.objects.link(ctrl)
    character = _character([name for _, name, _, _ in jobs])
    control.initialize(ctrl, character)
    if arm:
        arm["_sp_control"] = ctrl
    context.view_layer.update()
    _rest_attributes(meshes, character)
    with building(ctrl) as session:
        # Blender drops unused groups on save (e.g. gems on a plain dress).
        # Rebuild missing groups for staged imports without duplicating live ones.
        build_groups()
        for mat, name, data, kind in jobs:
            mat["_sp_control"] = ctrl
            mat["_sp_cast_outline"] = data["cast_outline"] and not any(
                token in name for token in ("Pupil", "IrisRing", "LashShadow", "Cornea", "Glass", "Duct", "Special"))
            if kind in matbuild.EYE_MODE:
                matbuild.build_eye(mat, name, data, kind)
            else:
                getattr(matbuild, "build_" + kind)(mat, name, data)
            if character == "Munin":
                boots.apply(mat)
            control.wire_materials([(mat, kind)])
            layout.arrange(mat.node_tree)
            # Update existing outline copies too when the user reimports textures.
            for outline in bpy.data.materials:
                if outline.get("_sp_source_mat") == mat:
                    set_outline(outline, mat)
    shadows.setup_neck(ctrl, meshes)
    blush.install(ctrl)
    with building(ctrl) as session:
        shadows.insert_chin(session.groups)
    from . import cornea
    cornea.install(ctrl)
    with building(ctrl) as session:
        for tree in session.groups.values():
            layout.arrange(tree)
    print(f"[SP] {len(jobs)} materials on {character}")
    return len(materials)


def set_outline(mat, source):
    ctrl = source["_sp_control"]
    mat["_sp_source_mat"] = source
    mat["_sp_control"] = ctrl
    tree = mat.node_tree
    tree.animation_data_clear()
    tree.nodes.clear()
    with building(ctrl) as session:
        if "SP Outline" not in session.groups:
            from .outline import build_outline
            layout.arrange(build_outline())
        shader = tree.nodes.new("ShaderNodeGroup")
        shader.node_tree = session.groups["SP Outline"]
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(shader.outputs[0], out.inputs[0])
        base = source.node_tree.nodes.get("SP_BaseMap")
        if base and base.image:
            uv = tree.nodes.new("ShaderNodeUVMap")
            uv.uv_map = "UV0"
            texture = tree.nodes.new("ShaderNodeTexImage")
            texture.image = base.image
            tree.links.new(uv.outputs[0], texture.inputs[0])
            tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
            tree.links.new(texture.outputs["Alpha"], shader.inputs["Alpha"])
        if "_Hair" in source.name:
            shader.inputs["Clip"].default_value = 0.96
        control.wire_materials([(mat, "outline")])
        layout.arrange(tree)


def setup_light(context, arm, meshes, empty, ctrl):
    """Light only this character, leaving the user's existing scene lights intact."""
    arm["_sp_control"] = ctrl
    if not any(o == ctrl for o in context.scene.objects):
        arm.users_collection[0].objects.link(ctrl)
    if ctrl.get("_sp_sun"):
        return
    pose = arm.pose.bones.get("Light Direction")
    if pose:
        direction = Vector((0.494, -0.732, 0.469)).normalized()
        rotation = direction.to_track_quat("Z", "Y") @ Quaternion((1, 0, 0), math.pi)
        world = arm.matrix_world @ pose.matrix
        pose.matrix = arm.matrix_world.inverted() @ Matrix.LocRotScale(
            world.to_translation(), rotation, world.to_scale())
    collection = next((c for c in arm.users_collection if not c.name.startswith("WGTS")), None) or ctrl.users_collection[0]
    face = [o for o in meshes if "_Face" in o.name]
    body = [o for o in meshes if o not in face]
    receivers = bpy.data.collections.new("SP_NotFace")
    for obj in body:
        receivers.objects.link(obj)
    data = bpy.data.lights.new("SP_Sun", "SUN")
    data.energy, data.angle, data.color = 2.6, math.radians(3), (1.0, 0.97, 0.95)
    shadows.configure_sun(data)
    sun = bpy.data.objects.new("SP_Sun", data)
    collection.objects.link(sun)
    ctrl["_sp_sun"] = sun
    sun.parent = empty
    sun.rotation_euler.x = math.pi
    sun.light_linking.receiver_collection = receivers
    if face:
        faces = bpy.data.collections.new("SP_FaceReceivers")
        for obj in face:
            faces.objects.link(obj)
        twin = sun.copy()
        twin.name = "SP_Sun_spface"
        collection.objects.link(twin)
        twin.light_linking.receiver_collection = faces
        twin.light_linking.blocker_collection = receivers
    context.view_layer.update()
