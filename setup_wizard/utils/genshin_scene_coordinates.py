"""Bring characters exported in cutscene world coordinates into rig space."""
import math
import bpy
from mathutils import Matrix, Vector


def normalize_cutscene_coordinates(armature, objects):
    """Only rebase far-away imports; preserve mesh/bone alignment and morphs."""
    meshes = [o for o in objects if o.type == 'MESH' and o.find_armature() == armature]
    if not meshes:
        return False
    bpy.context.view_layer.update()
    points = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    size = (high - low).length
    center = (high + low) * .5
    if center.length < max(10., size * 10.):
        return False
    # Cutscene exports usually share the actor origin across every mesh.
    # Keep its intended ground height, rather than grounding a floating pose.
    origins = [o.matrix_world.translation for o in meshes]
    anchor = origins[0].copy()
    if anchor.length < 10. or any((p - anchor).length > max(size, .01) for p in origins):
        anchor = Vector((center.x, center.y, low.z))
    yaw = 0.
    left = armature.data.bones.get('Bip001 L Hand')
    right = armature.data.bones.get('Bip001 R Hand')
    if left and right:
        across = armature.matrix_world.to_3x3() @ (left.head_local - right.head_local)
        if Vector((across.x, across.y)).length > .01:
            yaw = math.atan2(across.y, across.x)
    correction = Matrix.Rotation(-yaw, 4, 'Z') @ Matrix.Translation(-anchor)
    targets = [armature, *meshes]
    original = {o: o.matrix_world.copy() for o in targets}
    for obj in targets:
        old = original[obj]
        new = old.copy()
        new.translation = (0, 0, 0)
        transform = new.inverted() @ correction @ old
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        if obj.type == 'MESH':
            obj.data.transform(transform, shape_keys=True)
            obj.data.update()
        else:
            obj.data.transform(transform)
        obj.matrix_world = new
    bpy.context.view_layer.update()
    armature['gacha_cutscene_origin'] = tuple(anchor)
    print(f'[GENSHIN IMPORT] Normalized cutscene coordinates: {tuple(anchor)}, yaw={math.degrees(yaw):.2f}')
    return True


def normalize_crooked_codex_rest_pose(armature, objects):
    """Bake upright Codex/pre-posed Monster FBX pose (e.g. Mirror Maiden) into Rest Pose.

    Some Genshin Codex/Archive Monster FBX exports have a tilted/crooked bind pose
    and rely on non-identity Pose transforms on Spine/Thighs to stand upright, often
    paired with a non-zero mesh location offset (e.g. Body.location = (0, 0.45, 0)).
    Baking the upright body pose (while keeping arms in clean A-pose) into Rest Pose
    before rigging ensures Rigify builds an aligned, upright rig.
    """
    if armature is None or armature.type != 'ARMATURE' or not armature.pose:
        return False
    core_bones = ('Bip001 Spine', 'Bip001 L Thigh', 'Bip001 R Thigh')
    has_crooked_rest = all(
        (pb := armature.pose.bones.get(bn)) is not None
        and pb.rotation_quaternion.angle > 0.25
        for bn in core_bones
    )
    if not has_crooked_rest:
        return False
    bound_meshes = [
        o for o in objects
        if o.type == 'MESH' and (
            o.parent == armature
            or any(mod.type == 'ARMATURE' and mod.object == armature for mod in o.modifiers)
        )
    ]
    if not bound_meshes or any(m.data.shape_keys for m in bound_meshes):
        return False

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        # Keep arms/hands/fingers in their clean A-pose rest orientation while baking
        # the upright spine/pelvis/legs/head/dress pose into the mesh and rest skeleton.
        arm_tokens = ('clavicle', 'upperarm', 'forearm', 'hand', 'finger', 'twist l', 'twist r')
        for pb in armature.pose.bones:
            low = pb.name.lower()
            if any(tok in low for tok in arm_tokens):
                pb.location = (0.0, 0.0, 0.0)
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                pb.scale = (1.0, 1.0, 1.0)
        armature.data.pose_position = 'POSE'
        bpy.context.view_layer.update()

        for m in bound_meshes:
            arm_mods = [mod for mod in m.modifiers if mod.type == 'ARMATURE' and mod.object == armature]
            mod_specs = [(mod.name, mod.use_vertex_groups, mod.use_bone_envelopes) for mod in arm_mods]
            bpy.ops.object.select_all(action='DESELECT')
            m.select_set(True)
            bpy.context.view_layer.objects.active = m
            for mod in arm_mods:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if m.parent == armature and m.location.length > 1e-4:
                m.data.transform(Matrix.Translation(m.location))
                m.data.update()
                m.location = (0.0, 0.0, 0.0)
            for mod_name, use_vg, use_env in mod_specs:
                new_mod = m.modifiers.new(name=mod_name, type='ARMATURE')
                new_mod.object = armature
                new_mod.use_vertex_groups = use_vg
                new_mod.use_bone_envelopes = use_env

        bpy.ops.object.select_all(action='DESELECT')
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature
        bpy.ops.object.mode_set(mode='POSE')
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.update()
        print(f"[GENSHIN IMPORT] Baked upright Codex pose into Rest Pose for '{armature.name}'")
        return True
    except Exception as exc:
        print(f"[GENSHIN IMPORT] Notice baking Codex pose: {exc}")
        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        return False
