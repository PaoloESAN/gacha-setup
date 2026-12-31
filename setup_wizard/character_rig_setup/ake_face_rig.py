# Author: michael-gh1, PaoloESAN
# Arknights: Endfield - Isaac Face Rig Integration

import os
import math
import bpy
from bpy.types import Operator
from mathutils import Vector, Matrix

from setup_wizard.domain.game_types import GameType
from setup_wizard.setup_wizard_operator_base_classes import BasicSetupUIOperator


ENDFIELD_FACE_MAPPING = {
    # Eyebrows Left
    "browLf01Joint": {"master": "Eyebrow-Master.L", "deform": "brow_Inn_L"},
    "browLf02Joint": {"master": "Eyebrow-Master.L", "deform": "brow_Inn_L"},
    "browLf03Joint": {"master": "Eyebrow-Master.L", "deform": "brow_Mid_L"},
    "browLf04Joint": {"master": "Eyebrow-Master.L", "deform": "brow_Mid_L"},
    "browLf05Joint": {"master": "Eyebrow-Master.L", "deform": "brow_Out_L"},
    # This lower line sits on the upper lid, below the actual eyebrow.
    "browLineLf01Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Inn_L"},
    "browLineLf02Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Mid_L"},
    "browLineLf03Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Out_L"},
    "browLineLfUp01Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Inn_L"},
    "browLineLfUp02Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Mid_L"},
    "browLineLfUp03Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Out_L"},

    # Eyebrows Right
    "browRt01Joint": {"master": "Eyebrow-Master.R", "deform": "brow_Inn_R"},
    "browRt02Joint": {"master": "Eyebrow-Master.R", "deform": "brow_Inn_R"},
    "browRt03Joint": {"master": "Eyebrow-Master.R", "deform": "brow_Mid_R"},
    "browRt04Joint": {"master": "Eyebrow-Master.R", "deform": "brow_Mid_R"},
    "browRt05Joint": {"master": "Eyebrow-Master.R", "deform": "brow_Out_R"},
    "browLineRt01Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Inn_R"},
    "browLineRt02Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Mid_R"},
    "browLineRt03Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Out_R"},
    "browLineRtUp01Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Inn_R"},
    "browLineRtUp02Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Mid_R"},
    "browLineRtUp03Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Out_R"},

    # Eyes & Eyelids Left
    "eyeLf01Joint": {"master": "Eye-Master.L", "deform": "eyeconner_inn_L"},
    "eyeLf02Joint": {"master": "Eye-Master.L", "deform": "eyeup_inn_L"},
    "eyeLf03Joint": {"master": "Eye-Master.L", "deform": "eyeup_M_L"},
    "eyeLf04Joint": {"master": "Eye-Master.L", "deform": "eyeup_out_L"},
    "eyeLf05Joint": {"master": "Eye-Master.L", "deform": "eyeconner_out_L"},
    "eyeLf06Joint": {"master": "Eye-Master.L", "deform": "eyedn_out_L"},
    "eyeLf07Joint": {"master": "Eye-Master.L", "deform": "eyedn_M_L"},
    "eyeLf08Joint": {"master": "Eye-Master.L", "deform": "eyedn_inn_L"},
    "eyeLfEyelash_a_01_jnt": {"master": "Eye-Master.L", "deform": "eyeup_out_L"},
    "eyeLfEyelash_b_01_jnt": {"master": "Eye-Master.L", "deform": "eyeup_M_L"},
    "eyeLidLf01Joint": {"master": "Eye-Master.L", "deform": "eyebrow_Mid_L"},
    "eyeLineLf01Joint": {"master": "Eye-Master.L", "deform": "eyedn_inn_L"},
    "eyeLineLf02Joint": {"master": "Eye-Master.L", "deform": "eyedn_M_L"},
    "eyeLineLf03Joint": {"master": "Eye-Master.L", "deform": "eyedn_out_L"},

    # Eyes & Eyelids Right
    "eyeRt01Joint": {"master": "Eye-Master.R", "deform": "eyeconner_inn_R"},
    "eyeRt02Joint": {"master": "Eye-Master.R", "deform": "eyeup_inn_R"},
    "eyeRt03Joint": {"master": "Eye-Master.R", "deform": "eyeup_M_R"},
    "eyeRt04Joint": {"master": "Eye-Master.R", "deform": "eyeup_out_R"},
    "eyeRt05Joint": {"master": "Eye-Master.R", "deform": "eyeconner_out_R"},
    "eyeRt06Joint": {"master": "Eye-Master.R", "deform": "eyedn_out_R"},
    "eyeRt07Joint": {"master": "Eye-Master.R", "deform": "eyedn_M_R"},
    "eyeRt08Joint": {"master": "Eye-Master.R", "deform": "eyedn_inn_R"},
    "eyeRtEyelash_a_01_jnt": {"master": "Eye-Master.R", "deform": "eyeup_out_R"},
    "eyeRtEyelash_b_01_jnt": {"master": "Eye-Master.R", "deform": "eyeup_M_R"},
    "eyeLidRt01Joint": {"master": "Eye-Master.R", "deform": "eyebrow_Mid_R"},
    "eyeLineRt01Joint": {"master": "Eye-Master.R", "deform": "eyedn_inn_R"},
    "eyeLineRt02Joint": {"master": "Eye-Master.R", "deform": "eyedn_M_R"},
    "eyeLineRt03Joint": {"master": "Eye-Master.R", "deform": "eyedn_out_R"},

    # Mouth & Lips
    "lipMupJoint": {"mouth_chain": True, "deform": "lipUpper_M"},
    "lipMdnJoint": {"mouth_chain": True, "deform": "lipLower_M"},
    "lipL1Joint": {"mouth_chain": True, "deform": "lipConner_L"},
    "lipLup1Joint": {"mouth_chain": True, "deform": "lipConner_L"},
    "lipLup2Joint": {"mouth_chain": True, "deform": "lipUpper_01_L"},
    "lipLup3Joint": {"mouth_chain": True, "deform": "lipUpper_00_L"},
    "lipLup4Joint": {"mouth_chain": True, "deform": "lipUpper_00_L"},
    "lipLup5Joint": {"mouth_chain": True, "deform": "lipUpper_00_L"},
    "lipLup6Joint": {"mouth_chain": True, "deform": "lipUpper_00_L"},
    "lipLup7Joint": {"mouth_chain": True, "deform": "lipUpper_M"},
    "lipLup8Joint": {"mouth_chain": True, "deform": "lipUpper_M"},
    "lipLdn1Joint": {"mouth_chain": True, "deform": "lipConner_L"},
    "lipLdn2Joint": {"mouth_chain": True, "deform": "lipLower_01_L"},
    "lipLdn3Joint": {"mouth_chain": True, "deform": "lipLower_00_L"},
    "lipLdn4Joint": {"mouth_chain": True, "deform": "lipLower_00_L"},
    "lipLdn5Joint": {"mouth_chain": True, "deform": "lipLower_00_L"},
    "lipLdn6Joint": {"mouth_chain": True, "deform": "lipLower_00_L"},
    "lipLdn7Joint": {"mouth_chain": True, "deform": "lipLower_M"},
    "lipLdn8Joint": {"mouth_chain": True, "deform": "lipLower_M"},
    "lipR1Joint": {"mouth_chain": True, "deform": "lipConner_R"},
    "lipRup1Joint": {"mouth_chain": True, "deform": "lipConner_R"},
    "lipRup2Joint": {"mouth_chain": True, "deform": "lipUpper_01_R"},
    "lipRup3Joint": {"mouth_chain": True, "deform": "lipUpper_00_R"},
    "lipRup4Joint": {"mouth_chain": True, "deform": "lipUpper_00_R"},
    "lipRup5Joint": {"mouth_chain": True, "deform": "lipUpper_00_R"},
    "lipRup6Joint": {"mouth_chain": True, "deform": "lipUpper_00_R"},
    "lipRup7Joint": {"mouth_chain": True, "deform": "lipUpper_M"},
    "lipRup8Joint": {"mouth_chain": True, "deform": "lipUpper_M"},
    "lipRdn1Joint": {"mouth_chain": True, "deform": "lipConner_R"},
    "lipRdn2Joint": {"mouth_chain": True, "deform": "lipLower_01_R"},
    "lipRdn3Joint": {"mouth_chain": True, "deform": "lipLower_00_R"},
    "lipRdn4Joint": {"mouth_chain": True, "deform": "lipLower_00_R"},
    "lipRdn5Joint": {"mouth_chain": True, "deform": "lipLower_00_R"},
    "lipRdn6Joint": {"mouth_chain": True, "deform": "lipLower_00_R"},
    "lipRdn7Joint": {"mouth_chain": True, "deform": "lipLower_M"},
    "lipRdn8Joint": {"mouth_chain": True, "deform": "lipLower_M"},

    # Cheeks & Nasolabial Left & Right
    "faceLfCheekOtJoint": {"mouth_master": True, "deform": "chhek_L"},
    "faceLfCheekOtUpJoint": {"mouth_master": True, "deform": "chhek_L"},
    "faceLfCheekOtDnJoint": {"mouth_master": True, "deform": "mouthUpper_03_L.001"},
    "faceLfCheekOtInJoint": {"mouth_master": True, "deform": "mouthUpper_01_L.001"},
    "nasolabialLf01Joint": {"mouth_master": True, "deform": "mouthUpper_01_L.001"},
    "nasolabialLf02Joint": {"mouth_master": True, "deform": "mouthUpper_02_L.001"},
    "nasolabialLf03Joint": {"mouth_master": True, "deform": "mouthUpper_03_L.001"},
    "faceRtCheekOtJoint": {"mouth_master": True, "deform": "chhek_R"},
    "faceRtCheekOtUpJoint": {"mouth_master": True, "deform": "chhek_R"},
    "faceRtCheekOtDnJoint": {"mouth_master": True, "deform": "mouthUpper_03_R.001"},
    "faceRtCheekOtInJoint": {"mouth_master": True, "deform": "mouthUpper_01_R.001"},
    "nasolabialRt01Joint": {"mouth_master": True, "deform": "mouthUpper_01_R.001"},
    "nasolabialRt02Joint": {"mouth_master": True, "deform": "mouthUpper_02_R.001"},
    "nasolabialRt03Joint": {"mouth_master": True, "deform": "mouthUpper_03_R.001"},

    # Jaw & Teeth
    "jawJoint": {"deform": "mouthLower_M.001"},
    "faceMdJawDnJoint": {"deform": "mouthLower_M.001"},
    "faceMdToothUpJoint": {"mouth_chain": True, "deform": "UpTeeth"},
    "faceMdToothDnJoint": {"mouth_chain": True, "deform": "DownTeeth"},

    # Tongue
    "TongueMd01Joint": {"mouth_chain": True, "deform": "tongue_01"},
    "TongueMd02Joint": {"mouth_chain": True, "deform": "tongue_02"},
    "TongueMd03Joint": {"mouth_chain": True, "deform": "tongue_03"},
    "TongueMd04Joint": {"mouth_chain": True, "deform": "tongue_04"},

    # Nose
    "NoseMd01Joint": {"deform": "nosetip_M"},
}


def _resolve_isaac_eyes(rig, eye_names=None):
    eyes = {}
    for side in ("L", "R"):
        names = [eye_names[side]] if eye_names and side in eye_names else [
            f"eye.{side}", f"DEF-eye.{side}", f"face{'Lf' if side == 'L' else 'Rt'}IrisJoint"]
        eyes[side] = next((name for name in names if name in rig.pose.bones), None)
    return eyes


def _isaac_iris_center(rig, side, name, context):
    """Find the iris surface in rig rest space, including rigid NPC irises."""
    candidates = list(dict.fromkeys([f'face{"Lf" if side == "L" else "Rt"}IrisJoint',
                                    f'DEF-eye.{side}', name]))
    inverse = rig.matrix_world.inverted()
    for candidate in candidates:
        points = []
        for mesh in context.scene.objects:
            if mesh.type != 'MESH' or not any(m.type == 'ARMATURE' and m.object == rig for m in mesh.modifiers):
                continue
            group = mesh.vertex_groups.get(candidate)
            if group is None:
                continue
            transform = inverse @ mesh.matrix_world
            points.extend(transform @ v.co for v in mesh.data.vertices
                          if any(g.group == group.index and g.weight > .9 for g in v.groups))
        if points:
            return sum(points, Vector()) / len(points)
    return rig.data.bones[name].head_local.copy()


def _isaac_eye_socket(rig, side, name, position, context):
    """Recover invalid exported sockets from the curved iris surface."""
    inverse = rig.matrix_world.inverted()
    points = []
    candidates = [f'face{"Lf" if side == "L" else "Rt"}IrisJoint', f'DEF-eye.{side}', name]
    for candidate in dict.fromkeys(candidates):
        for mesh in context.scene.objects:
            if (mesh.type != 'MESH' or not any(mod.type == 'ARMATURE' and mod.object == rig
                                             for mod in mesh.modifiers)):
                continue
            group = mesh.vertex_groups.get(candidate)
            if group is None:
                continue
            transform = inverse @ mesh.matrix_world
            points.extend(transform @ vertex.co for vertex in mesh.data.vertices
                          if any(g.group == group.index and g.weight > .9 for g in vertex.groups))
        if points:
            break
    if len(points) < 6:
        return position
    center = sum(points, Vector()) / len(points)
    extent = max(max(p[i] for p in points) - min(p[i] for p in points) for i in range(3))
    if extent < 1e-8 or extent * .05 < (position - center).length < extent * 4:
        return position
    # Some FBX sockets (Typhoeus) retain export-space coordinates while the
    # iris is in armature space. A sphere fit supplies a nearby rotation pivot
    # without changing the imported bones or the mesh's neutral transform.
    offsets = [(p - center) / extent for p in points]
    covariance = Matrix([[sum(p[i] * p[j] for p in offsets) for j in range(3)] for i in range(3)])
    rhs = Vector([sum(p[i] * p.length_squared * .5 for p in offsets) for i in range(3)])
    try:
        fitted = center + (covariance.inverted() @ rhs) * extent
        radius = sum((p - fitted).length for p in points) / len(points)
        residual = math.sqrt(sum(((p - fitted).length - radius) ** 2 for p in points) / len(points))
        if extent * .25 < radius < extent * 4 and residual < extent * .05:
            return fitted
    except ValueError:
        pass
    # Flat surfaces cannot determine a sphere. Put the pivot behind the iris
    # using the imported character's forward frame instead of a distant joint.
    backward = (inverse.to_3x3() @ Vector((0, 1, 0))).normalized()
    return center + backward * extent


def bind_isaac_eye_tracking(rig, eyes, pivots=None, context=None):
    """Rotate the iris around its socket without translating it with the gaze target."""
    context = context or bpy.context
    pivots = pivots or {"L": "eyeLfJoint", "R": "eyeRtJoint"}
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='OBJECT')
    positions = {}
    follow_positions = {}
    context.view_layer.update()
    for side, name in eyes.items():
        if not name:
            continue
        pivot = rig.data.bones.get(pivots.get(side, ""))
        saved_socket = rig.get(f'ake_eye_socket_{side}')
        positions[side] = (pivot.head_local.copy() if pivot else
                           Vector(saved_socket) if saved_socket is not None else
                           rig.data.bones[name].head_local.copy())
        positions[side] = _isaac_eye_socket(rig, side, name, positions[side], context)
        follow = rig.pose.bones.get(f"Eye-Track-Follow.{side}")
        if follow:
            target = follow.bone.head_local.copy()
            ray = _isaac_iris_center(rig, side, name, context) - positions[side]
            if ray.length > 1e-6 and (target - positions[side]).dot(ray) <= 0:
                # The template panel can end up behind a scaled FBX socket.
                # Keep the gaze target in front of the iris in the neutral pose.
                world_scale = max(rig.matrix_world.to_scale().length / math.sqrt(3), 1e-6)
                target = positions[side] + ray.normalized() * max(ray.length * 2, .1 / world_scale)
            follow_positions[side] = target
        for c in list(rig.pose.bones[name].constraints):
            if c.name.startswith("Isaac_Eye"):
                rig.pose.bones[name].constraints.remove(c)
    bpy.ops.object.mode_set(mode='EDIT')
    for side, position in positions.items():
        eye = rig.data.edit_bones[eyes[side]]
        track = rig.data.edit_bones.get(f"Eye-Track.{side}")
        if not track:
            continue
        follow = rig.data.edit_bones.get(f"Eye-Track-Follow.{side}")
        if follow and side in follow_positions:
            offset = follow_positions[side] - follow.head
            follow.head += offset
            follow.tail += offset
        length = track.length or 0.05
        track.head = position
        direction = follow_positions.get(side, position + Vector((0, -1, 0))) - position
        track.tail = position + direction.normalized() * length
        track.roll = 0
        mechanism = rig.data.edit_bones.get(f"MCH-Isaac-EyeOrbit.{side}")
        if mechanism is None:
            mechanism = rig.data.edit_bones.new(f"MCH-Isaac-EyeOrbit.{side}")
            mechanism.parent = eye.parent
            mechanism.use_deform = False
            eye.use_connect = False
            eye.parent = mechanism
        # Use the tracker frame, not the imported iris joint's arbitrary axes.
        # Reparenting in edit mode keeps the iris's global rest transform intact.
        track.parent = mechanism.parent
        track.use_connect = False
        mechanism.head = track.head.copy()
        mechanism.tail = track.tail.copy()
        mechanism.roll = track.roll
    bpy.ops.object.mode_set(mode='OBJECT')
    context.view_layer.update()
    for side, name in eyes.items():
        mechanism = rig.pose.bones.get(f"MCH-Isaac-EyeOrbit.{side}")
        track = rig.pose.bones.get(f"Eye-Track.{side}")
        if not name or not mechanism or not track:
            continue
        for c in list(mechanism.constraints):
            if c.name.startswith('Isaac_'):
                mechanism.constraints.remove(c)
        orbit = mechanism.constraints.new('COPY_ROTATION')
        orbit.name = f"Isaac_EyeOrbit_{side}"
        orbit.target = rig
        orbit.subtarget = track.name
        orbit.owner_space = orbit.target_space = 'POSE'
        bone = rig.data.bones[mechanism.name]
        if hasattr(rig.data, 'collections'):
            other = rig.data.collections.get('Other') or rig.data.collections.new('Other')
            for collection in list(bone.collections):
                collection.unassign(bone)
            other.assign(bone)
        else:
            bone.layers = tuple(index == 25 for index in range(32))
        bone.hide = True
        scale = rig.pose.bones[name].constraints.new('COPY_SCALE')
        scale.name = f"Isaac_EyeScale_{side}"
        scale.target = rig
        scale.subtarget = f"Eye-Scale-Control.{side}"
        scale.owner_space = scale.target_space = 'LOCAL'
    context.view_layer.update()


def bind_endfield_iris_scale(rig, eyes, context):
    """Bind scale to the weighted iris, about its mesh center rather than the socket."""
    meshes = [obj for obj in context.scene.objects if obj.type == 'MESH' and
              any(mod.type == 'ARMATURE' and mod.object == rig for mod in obj.modifiers)]
    inverse = rig.matrix_world.inverted()
    plans = []
    for side in ('L', 'R'):
        candidates = [f'face{ "Lf" if side == "L" else "Rt" }IrisJoint',
                      f'DEF-eye.{side}', eyes.get(side), f'eye{ "Lf" if side == "L" else "Rt" }Joint']
        for name in dict.fromkeys(n for n in candidates if n):
            if name not in rig.data.bones:
                continue
            points = []
            for mesh in meshes:
                group = mesh.vertex_groups.get(name)
                if group is None:
                    continue
                transform = inverse @ mesh.matrix_world
                for vertex in mesh.data.vertices:
                    if any(g.group == group.index and g.weight > .9 for g in vertex.groups):
                        points.append(transform @ vertex.co)
            if not points:
                continue
            center = sum(points, Vector()) / len(points)
            plans.append((side, name, center))
            break
    # The iris follows the head through its parent hierarchy. Duplicate
    # deform weights would leave an unscaled contribution when shrinking it.
    for side, name, center in plans:
        for mesh in meshes:
            group = mesh.vertex_groups.get(name)
            if group is None:
                continue
            indices = [v.index for v in mesh.data.vertices
                       if any(g.group == group.index and g.weight > .9 for g in v.groups)]
            if not indices:
                continue
            for other in mesh.vertex_groups:
                bone = rig.data.bones.get(other.name)
                if other != group and bone and bone.use_deform:
                    other.remove(indices)
            group.add(indices, 1.0, 'REPLACE')

    # Remove the old binding on the tracking control and refresh existing rigs.
    for side, name, center in plans:
        for bone_name in dict.fromkeys([eyes.get(side), name]):
            bone = rig.pose.bones.get(bone_name or '')
            if bone:
                for constraint in list(bone.constraints):
                    if constraint.name == f'Isaac_EyeScale_{side}':
                        bone.constraints.remove(constraint)
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    bones = rig.data.edit_bones
    for side, name, center in plans:
        # Rigid NPC irises can be offset from their socket joint. Place the
        # scale widget over the actual iris while retaining the panel depth.
        control = bones.get(f'Eye-Scale-Control.{side}')
        if control:
            offset = Vector((center.x - control.head.x, 0.0, center.z - control.head.z))
            control.head += offset
            control.tail += offset
        iris = bones[name]
        mechanism = bones.get(f'MCH-Isaac-IrisScale.{side}')
        if mechanism is None:
            mechanism = bones.new(f'MCH-Isaac-IrisScale.{side}')
            mechanism.matrix = iris.matrix.copy()
            mechanism.head = center
            mechanism.tail = center + iris.y_axis * max(iris.length, .01)
            mechanism.parent = iris.parent
            mechanism.use_deform = False
            iris.use_connect = False
            iris.parent = mechanism
    bpy.ops.object.mode_set(mode='OBJECT')
    for side, name, center in plans:
        mechanism = rig.pose.bones[f'MCH-Isaac-IrisScale.{side}']
        for constraint in list(mechanism.constraints):
            if constraint.name == f'Isaac_IrisScale_{side}':
                mechanism.constraints.remove(constraint)
        scale = mechanism.constraints.new('COPY_SCALE')
        scale.name = f'Isaac_IrisScale_{side}'
        scale.target = rig
        scale.subtarget = f'Eye-Scale-Control.{side}'
        scale.owner_space = scale.target_space = 'LOCAL'
        mechanism.bone.hide = True
        if hasattr(rig.data, 'collections'):
            other = rig.data.collections.get('Other') or rig.data.collections.new('Other')
            for collection in list(mechanism.bone.collections):
                collection.unassign(mechanism.bone)
            other.assign(mechanism.bone)
    context.view_layer.update()


def align_endfield_mouth_panel(rig, context):
    """Center the mouth widgets vertically on the imported lips in rest space."""
    upper = rig.data.bones.get('lipMupJoint')
    lower = rig.data.bones.get('lipMdnJoint')
    master = rig.data.bones.get('Mouth-Master')
    if not upper or not lower or not master:
        return
    height = (upper.head_local.z + lower.head_local.z) * .5
    offset = Vector((0.0, 0.0, height - master.head_local.z))
    if abs(offset.z) < 1e-6:
        return
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    master = rig.data.edit_bones['Mouth-Master']
    # Move the complete panel together so local control/deform transforms stay
    # unchanged. Imported facial joints and the eye panel retain their rest pose.
    for bone in [master, *master.children_recursive]:
        bone.head += offset
        bone.tail += offset
    bpy.ops.object.mode_set(mode='OBJECT')
    context.view_layer.update()


def lower_endfield_upper_face_widgets(rig):
    """Lower eye/brow panel widgets 10 mm, preserving eye tracking and scale."""
    fixed_controls = {'Eye-Scale-Control.L', 'Eye-Scale-Control.R'}
    tracking = rig.pose.bones.get('Eye-Track-Master')
    if tracking:
        fixed_controls.update(bone.name for bone in [tracking, *tracking.children_recursive])
    names = {name for name in fixed_controls if name in rig.pose.bones}
    for root_name in ('Eye-Master.L', 'Eye-Master.R', 'eye_All_L', 'eye_All_R',
                      'Eyebrow-Master.L', 'Eyebrow-Master.R', 'Eye-Track-Master'):
        root = rig.pose.bones.get(root_name)
        if root:
            names.update(bone.name for bone in [root, *root.children_recursive])
    for name in names:
        bone = rig.pose.bones[name]
        if bone.custom_shape is None:
            continue
        reference = bone.custom_shape_transform or bone
        previous = bone.get('_ake_upper_face_display_offset')
        if previous is not None:
            bone.custom_shape_translation -= Vector(previous)
        elif '_ake_upper_face_display_drop' in bone:
            # Undo the old offset, which incorrectly divided translation by
            # bone length and sent short facial widgets far below the face.
            old = rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, -bone['_ake_upper_face_display_drop']))
            old = reference.bone.matrix_local.to_3x3().inverted() @ old
            if bone.use_custom_shape_bone_size:
                old /= max(bone.bone.length, 1e-8)
            bone.custom_shape_translation -= old
        if bone.name in fixed_controls:
            # Undo earlier panel offsets on tracking/scale widgets, which
            # should stay at their original eye-aligned positions.
            for key in ('_ake_upper_face_display_offset', '_ake_upper_face_display_drop'):
                if key in bone:
                    del bone[key]
            continue
        # Blender translates custom shapes BEFORE applying their size/length.
        display_axes = (rig.matrix_world @ reference.matrix).to_3x3()
        offset = display_axes.inverted_safe() @ Vector((0, 0, -0.010))
        bone.custom_shape_translation += offset
        bone['_ake_upper_face_display_offset'] = tuple(offset)
        if '_ake_upper_face_display_drop' in bone:
            del bone['_ake_upper_face_display_drop']


def separate_endfield_browline_controls(rig, context):
    """Keep the lower eye line independent of the upper eyebrow controls."""
    context.view_layer.objects.active = rig
    if rig.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.mode_set(mode='EDIT')
    for side in ('L', 'R'):
        parent = rig.data.edit_bones.get(f'eye_All_{side}')
        if parent is None:
            continue
        for segment in ('Inn', 'Mid', 'Out'):
            for suffix in ('', '.001'):
                bone = rig.data.edit_bones.get(f'eyebrow_{segment}_{side}{suffix}')
                if bone:
                    bone.use_connect = False
                    bone.parent = parent
    bpy.ops.object.mode_set(mode='OBJECT')
    for side in ('L', 'R'):
        for segment, lid in (('Inn', 'inn'), ('Mid', 'M'), ('Out', 'out')):
            control = rig.pose.bones.get(f'eyebrow_{segment}_{side}.001')
            target = rig.pose.bones.get(f'eyeup_{lid}_{side}.001')
            if not control or not target:
                continue
            for constraint in list(control.constraints):
                if ((constraint.type == 'ACTION' and constraint.subtarget == f'Eyebrow-Shape-Control.{side}')
                        or constraint.name == 'AKE Upper Lid Follow'):
                    control.constraints.remove(constraint)
            follow = control.constraints.new('COPY_TRANSFORMS')
            follow.name = 'AKE Upper Lid Follow'
            follow.target, follow.subtarget = rig, target.name
            follow.owner_space, follow.target_space = 'LOCAL', 'LOCAL_OWNER_ORIENT'
            follow.mix_mode = 'AFTER'
    context.view_layer.update()


def _extended_lip_blend(bone_name):
    """Return smooth (deform_a, weight_a, deform_b, weight_b) for 8-joint AKE lip chains."""
    for side in ("L", "R"):
        for kind, prefix in (("up", "lipUpper"), ("dn", "lipLower")):
            if bone_name == f"lip{side}{kind}2Joint":
                return (f"{prefix}_01_{side}", 0.50, f"lipConner_{side}", 0.50)
            if bone_name == f"lip{side}{kind}3Joint":
                return (f"{prefix}_01_{side}", 1.00, None, 0.0)
            if bone_name == f"lip{side}{kind}4Joint":
                return (f"{prefix}_01_{side}", 0.75, f"{prefix}_00_{side}", 0.25)
            if bone_name == f"lip{side}{kind}5Joint":
                return (f"{prefix}_00_{side}", 0.60, f"{prefix}_01_{side}", 0.40)
            if bone_name == f"lip{side}{kind}6Joint":
                return (f"{prefix}_00_{side}", 1.00, None, 0.0)
            if bone_name == f"lip{side}{kind}7Joint":
                return (f"{prefix}_00_{side}", 0.60, f"{prefix}_M", 0.40)
            if bone_name == f"lip{side}{kind}8Joint":
                return (f"{prefix}_M", 0.75, f"{prefix}_00_{side}", 0.25)
    return None


def bind_isaac_face_deformations(body_rig, face_mapping):
    """Refresh imported facial bindings without appending another control rig."""
    assigned_count = 0
    has_extended_lips = any(
        n in body_rig.pose.bones
        for n in ("lipLup5Joint", "lipLdn5Joint", "lipRup5Joint", "lipRdn5Joint")
    )
    # Clear stale Isaac_* constraints on child tooth-line bones whose parent is already constrained
    # (prevents double-transformation when refreshing an older fused rig).
    line_tooth = body_rig.pose.bones.get("line_toothJoint")
    if line_tooth and line_tooth.parent and line_tooth.parent.name in face_mapping:
        for c in list(line_tooth.constraints):
            if c.name.startswith("Isaac_"):
                line_tooth.constraints.remove(c)

    for bone_name, mapping in face_mapping.items():
        pb = body_rig.pose.bones.get(bone_name)
        if not pb:
            continue

        # Remove existing Isaac constraints to allow clean idempotent re-runs
        for c in list(pb.constraints):
            if c.name.startswith("Isaac_"):
                pb.constraints.remove(c)

        btype = mapping.get("type", "TRANSFORMS")

        if btype == "ROTATION":
            c = pb.constraints.new('COPY_ROTATION')
            c.name = "Isaac_CopyRotation"
            c.target = body_rig
            c.subtarget = mapping["deform"]
            c.owner_space = 'LOCAL'
            c.target_space = 'LOCAL_OWNER_ORIENT'
            assigned_count += 1

        elif btype == "SCALE":
            c = pb.constraints.new('COPY_SCALE')
            c.name = "Isaac_CopyScale"
            c.target = body_rig
            c.subtarget = mapping["deform"]
            c.owner_space = 'LOCAL'
            c.target_space = 'LOCAL'
            assigned_count += 1

        elif mapping.get("mouth_chain"):
            # Mouth chain: Mouth-Master -> Lip-Master -> Specific Deform Bone(s)
            c1 = pb.constraints.new('COPY_TRANSFORMS')
            c1.name = "Isaac_MouthMaster"
            c1.target = body_rig
            c1.subtarget = "Mouth-Master"
            c1.owner_space = 'LOCAL'
            c1.target_space = 'LOCAL_OWNER_ORIENT'

            c2 = pb.constraints.new('COPY_TRANSFORMS')
            c2.name = "Isaac_LipMaster"
            c2.target = body_rig
            c2.subtarget = "Lip-Master"
            c2.owner_space = 'LOCAL'
            c2.target_space = 'LOCAL_OWNER_ORIENT'
            c2.mix_mode = 'AFTER'

            blend = _extended_lip_blend(bone_name) if has_extended_lips else None
            if blend:
                deform_a, weight_a, deform_b, weight_b = blend
                c3 = pb.constraints.new('COPY_TRANSFORMS')
                c3.name = f"Isaac_Deform_{deform_a}"
                c3.target = body_rig
                c3.subtarget = deform_a
                c3.owner_space = 'LOCAL'
                c3.target_space = 'LOCAL_OWNER_ORIENT'
                c3.mix_mode = 'AFTER'
                c3.influence = weight_a
                if deform_b and weight_b > 0.0:
                    c4 = pb.constraints.new('COPY_TRANSFORMS')
                    c4.name = f"Isaac_Deform_{deform_b}"
                    c4.target = body_rig
                    c4.subtarget = deform_b
                    c4.owner_space = 'LOCAL'
                    c4.target_space = 'LOCAL_OWNER_ORIENT'
                    c4.mix_mode = 'AFTER'
                    c4.influence = weight_b
            else:
                # Isaac's tongue_01..04 form a parented chain while Endfield's
                # TongueMd01..04Joint are siblings under face_Head. Inherit the
                # ancestor tongue_* transforms so moving Tongue-Master moves the
                # whole tongue instead of leaving the body/tip floating high.
                deform_name = mapping["deform"]
                if deform_name in ("tongue_02", "tongue_03", "tongue_04") and (
                    not pb.parent or not pb.parent.name.startswith("TongueMd")
                ):
                    idx = int(deform_name.split("_")[-1])
                    for anc_idx in range(1, idx):
                        anc_name = f"tongue_0{anc_idx}"
                        if anc_name in body_rig.pose.bones:
                            ca = pb.constraints.new('COPY_TRANSFORMS')
                            ca.name = f"Isaac_TongueChain_{anc_name}"
                            ca.target = body_rig
                            ca.subtarget = anc_name
                            ca.owner_space = 'LOCAL'
                            ca.target_space = 'LOCAL_OWNER_ORIENT'
                            ca.mix_mode = 'AFTER'

                c3 = pb.constraints.new('COPY_TRANSFORMS')
                c3.name = f"Isaac_Deform_{deform_name}"
                c3.target = body_rig
                c3.subtarget = deform_name
                c3.owner_space = 'LOCAL'
                c3.target_space = 'LOCAL_OWNER_ORIENT'
                c3.mix_mode = 'AFTER'
            assigned_count += 1

        elif mapping.get("mouth_master"):
            # Cheeks: Mouth-Master -> Specific Deform Bone
            c1 = pb.constraints.new('COPY_TRANSFORMS')
            c1.name = "Isaac_MouthMaster"
            c1.target = body_rig
            c1.subtarget = "Mouth-Master"
            c1.owner_space = 'LOCAL'
            c1.target_space = 'LOCAL_OWNER_ORIENT'

            c2 = pb.constraints.new('COPY_TRANSFORMS')
            c2.name = f"Isaac_Deform_{mapping['deform']}"
            c2.target = body_rig
            c2.subtarget = mapping["deform"]
            c2.owner_space = 'LOCAL'
            c2.target_space = 'LOCAL_OWNER_ORIENT'
            c2.mix_mode = 'AFTER'
            assigned_count += 1

        elif "master" in mapping:
            # Eyebrows / Eyelids: Master Bone -> Specific Deform Bone
            c1 = pb.constraints.new('COPY_TRANSFORMS')
            c1.name = f"Isaac_Master_{mapping['master']}"
            c1.target = body_rig
            c1.subtarget = mapping["master"]
            c1.owner_space = 'LOCAL'
            c1.target_space = 'LOCAL_OWNER_ORIENT'

            c2 = pb.constraints.new('COPY_TRANSFORMS')
            c2.name = f"Isaac_Deform_{mapping['deform']}"
            c2.target = body_rig
            c2.subtarget = mapping["deform"]
            c2.owner_space = 'LOCAL'
            c2.target_space = 'LOCAL_OWNER_ORIENT'
            c2.mix_mode = 'AFTER'
            assigned_count += 1

        else:
            # Jaw, Nose, etc.
            c = pb.constraints.new('COPY_TRANSFORMS')
            c.name = f"Isaac_Deform_{mapping['deform']}"
            c.target = body_rig
            c.subtarget = mapping["deform"]
            c.owner_space = 'LOCAL'
            c.target_space = 'LOCAL_OWNER_ORIENT'
            assigned_count += 1

    return assigned_count


def setup_endfield_isaac_face_rig(body_rig, context=None, face_mapping=None, eye_names=None, eye_pivots=None):
    """Sets up the Isaac Face Rig controls for Arknights: Endfield characters.
    
    Preserves original Endfield bone positions and geometry while binding
    face deformations to Isaac FaceRig control widgets.
    """
    if not body_rig or body_rig.type != 'ARMATURE':
        print("[AKE FACE RIG] Error: Invalid body armature provided.")
        return None

    if not context:
        context = bpy.context

    is_endfield = face_mapping is None
    face_mapping = ENDFIELD_FACE_MAPPING if face_mapping is None else face_mapping
    if is_endfield:
        from setup_wizard.utils.ake_skin_weights import repair_duplicated_face_head_weights
        repaired = repair_duplicated_face_head_weights(body_rig, context.scene.objects)
        if repaired:
            print(f"[AKE FACE RIG] Removed duplicate head weights from {repaired} facial vertices.")
    eyes = _resolve_isaac_eyes(body_rig, eye_names)

    # Idempotency (HSR parity): an already-fused body rig carries the FaceRig
    # bones itself; fusing again would only spawn .001 dupes.
    try:
        if "Eye-Track-Master" in body_rig.data.bones:
            if is_endfield:
                align_endfield_mouth_panel(body_rig, context)
                separate_endfield_browline_controls(body_rig, context)
            bind_isaac_face_deformations(body_rig, face_mapping)
            bind_isaac_eye_tracking(body_rig, eyes, eye_pivots, context)
            if is_endfield:
                bind_endfield_iris_scale(body_rig, eyes, context)
            try:
                from setup_wizard.character_rig_setup.isaac_facerig_enhancements import enhance_isaac_face_rig
                enhance_isaac_face_rig(body_rig, context)
            except Exception as enh_err:
                print(f"[AKE FACE RIG] JD enhancements notice: {enh_err}")
                lower_endfield_upper_face_widgets(body_rig)
                try:
                    setup_ake_shapekey_panel(body_rig, context)
                except Exception as sk_err:
                    print(f"[AKE FACE RIG] Shapekey panel refresh notice: {sk_err}")
            print("[AKE FACE RIG] FaceRig already fused; facial bindings and eye tracking refreshed.")
            return body_rig
    except Exception:
        pass

    blend_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'isaacfacerig.blend')
    if not os.path.exists(blend_path):
        print(f"[AKE FACE RIG] Error: File not found: {blend_path}")
        return None

    objects_before = set(bpy.data.objects)
    facerig_obj = None
    appended_coll = None

    # Check if isaac FaceRig already exists in the scene
    facerig_obj = bpy.data.objects.get("isaac FaceRig")
    if not facerig_obj:
        for obj in bpy.data.objects:
            if obj.type == 'ARMATURE' and any(k in obj.name.lower() for k in ['facerig', 'isaac']):
                facerig_obj = obj
                break

    # If not already in scene, append from isaacfacerig.blend
    if not facerig_obj:
        try:
            with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
                if data_from.collections:
                    first_coll_name = data_from.collections[0]
                    data_to.collections = [first_coll_name]
                    print(f"[AKE FACE RIG] Loading collection from blend: '{first_coll_name}'")

            for collection in data_to.collections:
                if collection:
                    appended_coll = collection
                    if collection.name not in context.scene.collection.children:
                        context.scene.collection.children.link(collection)
        except Exception as err:
            print(f"[AKE FACE RIG] Library load error: {err}")

        new_objects = set(bpy.data.objects) - objects_before
        for obj in new_objects:
            if obj.type == 'ARMATURE':
                facerig_obj = obj
                break

        if not facerig_obj:
            facerig_obj = bpy.data.objects.get("isaac FaceRig")

    if not facerig_obj:
        print("[AKE FACE RIG] Error: Could not find or append 'isaac FaceRig' armature.")
        return None

    print(f"[AKE FACE RIG] Using FaceRig armature: '{facerig_obj.name}'")

    # Organize collections: FaceRig armature to character collection,
    # widget planes to per-character WGTS_<Char> nested inside it (Append-safe)
    target_armature_coll = body_rig.users_collection[0] if body_rig.users_collection else context.scene.collection
    char_name = target_armature_coll.name if target_armature_coll != context.scene.collection else (body_rig.name.replace("Rig", "") or "Character")
    wgts_name = f"WGTS_{char_name}"
    wgt_coll = bpy.data.collections.get(wgts_name)
    if not wgt_coll:
        wgt_coll = bpy.data.collections.new(wgts_name)
    if wgt_coll.name not in target_armature_coll.children:
        try:
            target_armature_coll.children.link(wgt_coll)
        except Exception:
            pass
    if wgt_coll.name in context.scene.collection.children:
        try:
            context.scene.collection.children.unlink(wgt_coll)
        except Exception:
            pass
    try:
        wgt_coll.hide_viewport = True
        wgt_coll.hide_select = True
        wgt_coll.hide_render = True
    except Exception:
        pass

    if facerig_obj and target_armature_coll:
        if facerig_obj.name not in target_armature_coll.objects:
            target_armature_coll.objects.link(facerig_obj)
        for coll in list(facerig_obj.users_collection):
            if coll != target_armature_coll:
                coll.objects.unlink(facerig_obj)

    plane_objs = [
        obj for obj in (set(bpy.data.objects) - objects_before)
        if obj.type == 'MESH' and ('Plane.' in obj.name or 'wgt' in obj.name.lower()) and obj != facerig_obj
    ]
    if appended_coll:
        plane_objs.extend([obj for obj in appended_coll.objects if obj != facerig_obj and obj not in plane_objs])

    for p_obj in plane_objs:
        if p_obj.name not in wgt_coll.objects:
            wgt_coll.objects.link(p_obj)
        for coll in list(p_obj.users_collection):
            if coll != wgt_coll:
                coll.objects.unlink(p_obj)

    # Clean up appended collection if necessary
    if appended_coll:
        try:
            for parent_coll in bpy.data.collections:
                if appended_coll.name in parent_coll.children:
                    parent_coll.children.unlink(appended_coll)
            if appended_coll.name in context.scene.collection.children:
                context.scene.collection.children.unlink(appended_coll)
            bpy.data.collections.remove(appended_coll, do_unlink=True)
            print(f"[AKE FACE RIG] Cleaned up temporary collection '{appended_coll.name}'")
        except Exception as c_err:
            print(f"[AKE FACE RIG] Collection cleanup notice: {c_err}")

    # Set display properties
    facerig_obj.show_in_front = True

    # Identify head bone on body rig
    body_head_bone_name = None
    for candidate in ["DEF-spine.006", "head", "Head", "Head_M", "Bip001_Head"]:
        if candidate in body_rig.data.bones:
            body_head_bone_name = candidate
            break
    if not body_head_bone_name:
        for b in body_rig.data.bones.keys():
            if "head" in b.lower() or "spine.006" in b.lower():
                body_head_bone_name = b
                break

    if not body_head_bone_name:
        print("[AKE FACE RIG] Error: Could not find head bone on body rig.")
        return None

    facerig_head_bone_name = "DEF-spine.006" if "DEF-spine.006" in facerig_obj.data.bones else facerig_obj.data.bones[0].name

    # Align FaceRig world matrix to body head bone
    try:
        body_head_matrix_world = body_rig.matrix_world @ body_rig.pose.bones[body_head_bone_name].matrix
        facerig_head_matrix_local = facerig_obj.pose.bones[facerig_head_bone_name].matrix
        facerig_obj.matrix_world = body_head_matrix_world @ facerig_head_matrix_local.inverted()
    except Exception as e:
        print(f"[AKE FACE RIG] Matrix alignment warning: {e}")

    context.view_layer.update()

    # HSR parity: no head-follow constraint on the FaceRig (it would
    # self-target after the fuse below). DEF-spine.006 is removed from the
    # FaceRig instead, right before joining.
    context.view_layer.update()

    # Precisely align Eye-Track-Master, Eye-Track, Eye-Track-Follow, and Eye-Scale-Control to character's eye coordinates
    try:
        pb_eye_l = body_rig.pose.bones.get(eyes.get("L") or "")
        pb_eye_r = body_rig.pose.bones.get(eyes.get("R") or "")
        if pb_eye_l and pb_eye_r:
            eye_l_world = body_rig.matrix_world @ pb_eye_l.head
            eye_r_world = body_rig.matrix_world @ pb_eye_r.head
            eye_center_world = (eye_l_world + eye_r_world) / 2.0

            facerig_inv = facerig_obj.matrix_world.inverted()
            eye_l_local = facerig_inv @ eye_l_world
            eye_r_local = facerig_inv @ eye_r_world
            eye_center_local = (eye_l_local + eye_r_local) / 2.0

            orig_active = context.view_layer.objects.active
            orig_mode = facerig_obj.mode if facerig_obj.mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT'
            context.view_layer.objects.active = facerig_obj
            bpy.ops.object.mode_set(mode='EDIT')
            ebs = facerig_obj.data.edit_bones

            # 1. Align Eye-Track-Master (the big eye rectangle) directly centered to eye height and midpoint
            eb_master = ebs.get("Eye-Track-Master")
            if eb_master:
                dx = eye_center_local.x - eb_master.head.x
                dz = eye_center_local.z - eb_master.head.z
                eb_master.head.x += dx
                eb_master.head.z += dz
                eb_master.tail.x += dx
                eb_master.tail.z += dz

            # 2. Align Eye-Scale-Control, Eye-Track, and Eye-Track-Follow for each eye
            for side, pos_local in [("L", eye_l_local), ("R", eye_r_local)]:
                # Eye scale control box: MUST stay at Eye-Track-Master depth Y (inside the blue rectangle)
                eb_scale = ebs.get(f"Eye-Scale-Control.{side}")
                if eb_scale and eb_master:
                    dx = pos_local.x - eb_scale.head.x
                    dz = pos_local.z - eb_scale.head.z
                    dy = eb_master.head.y - eb_scale.head.y
                    eb_scale.head.x += dx
                    eb_scale.head.z += dz
                    eb_scale.head.y += dy
                    eb_scale.tail.x += dx
                    eb_scale.tail.z += dz
                    eb_scale.tail.y += dy

                # Eye-Track gaze pivot centered on the eye, pointing straight forward with zero tilt
                eb_track = ebs.get(f"Eye-Track.{side}")
                if eb_track:
                    track_len = eb_track.length or 0.05
                    eb_track.head = pos_local.copy()
                    eb_track.tail = Vector((pos_local.x, pos_local.y - track_len, pos_local.z))
                    eb_track.roll = 0.0

                # Eye-Track-Follow target aligned in X and Z with the eye, at Eye-Track-Master depth Y
                eb_follow = ebs.get(f"Eye-Track-Follow.{side}")
                if eb_follow and eb_master:
                    dx = pos_local.x - eb_follow.head.x
                    dz = pos_local.z - eb_follow.head.z
                    dy = eb_master.head.y - eb_follow.head.y
                    eb_follow.head.x += dx
                    eb_follow.head.z += dz
                    eb_follow.head.y += dy
                    eb_follow.tail.x += dx
                    eb_follow.tail.z += dz
                    eb_follow.tail.y += dy

            bpy.ops.object.mode_set(mode=orig_mode)
            if orig_active:
                context.view_layer.objects.active = orig_active

            # NOTE: Child Of inverse on Eye-Track-Follow is fixed AFTER the fuse
            # (in body-rig space), and the lowered flag moves to the body rig.
            print("[AKE FACE RIG] Perfectly aligned Eye-Track-Master, Eye-Track, Eye-Track-Follow, and Eye-Scale-Control to character eye coordinates.")
    except Exception as align_err:
        print(f"[AKE FACE RIG] Warning while aligning eye widgets: {align_err}")

    context.view_layer.update()

    # Fuse the FaceRig into the body rig (HSR parity): a single armature
    # travels as one collection unit on Append instead of two rigs.
    # The FaceRig carries junk drivers from the template character in the
    # .blend (same file HSR fuses), which would clobber rig properties.
    try:
        facerig_obj.animation_data_clear()
    except Exception:
        pass
    try:
        prev_active = context.view_layer.objects.active
        try:
            facerig_obj.hide_viewport = False
            facerig_obj.hide_set(False)
        except Exception:
            pass
        context.view_layer.objects.active = facerig_obj
        bpy.ops.object.mode_set(mode='EDIT')
        eb_dupe = facerig_obj.data.edit_bones.get(facerig_head_bone_name)
        if eb_dupe:
            facerig_obj.data.edit_bones.remove(eb_dupe)
            print(f"[AKE FACE RIG] Removed '{facerig_head_bone_name}' from FaceRig to avoid collision on join.")
        bpy.ops.object.mode_set(mode='OBJECT')
        if prev_active:
            try:
                context.view_layer.objects.active = prev_active
            except Exception:
                pass
    except Exception as ex_undupe:
        print(f"[AKE FACE RIG] FaceRig dedupe notice: {ex_undupe}")
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
    try:
        bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass
    try:
        for o in (facerig_obj, body_rig):
            try:
                o.hide_viewport = False
                o.hide_set(False)
            except Exception:
                pass
        bpy.ops.object.select_all(action='DESELECT')
        facerig_obj.select_set(True)
        body_rig.select_set(True)
        context.view_layer.objects.active = body_rig
        bpy.ops.object.join()
        print(f"[AKE FACE RIG] Successfully fused FaceRig into '{body_rig.name}'")
    except Exception as ex_join:
        print(f"[AKE FACE RIG] Error joining FaceRig into body rig: {ex_join}")
        return None
    facerig_obj = body_rig
    context.view_layer.update()

    # Parent the facial root to the body head bone (HSR parity).
    try:
        context.view_layer.objects.active = body_rig
        bpy.ops.object.mode_set(mode='EDIT')
        head_eb = body_rig.data.edit_bones.get(body_head_bone_name)
        if head_eb:
            for bname in ["joint_face"]:
                eb = body_rig.data.edit_bones.get(bname)
                if eb:
                    eb.parent = head_eb
                    print(f"[AKE FACE RIG] Parented '{bname}' to '{head_eb.name}'")
        bpy.ops.object.mode_set(mode='OBJECT')
    except Exception as ex_parent:
        print(f"[AKE FACE RIG] Face root parenting notice: {ex_parent}")
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass

    # Sanity: warn about mapping bones missing after the fuse.
    try:
        wanted = {"Mouth-Master", "Lip-Master", "Eye-Track-Master"}
        for mapping in face_mapping.values():
            if mapping.get("deform"):
                wanted.add(mapping["deform"])
            if mapping.get("master"):
                wanted.add(mapping["master"])
        missing = sorted(b for b in wanted if b and b not in body_rig.data.bones)
        if missing:
            print(f"[AKE FACE RIG] Warning: fused rig is missing face bones: {missing}")
    except Exception:
        pass

    if is_endfield:
        align_endfield_mouth_panel(body_rig, context)
        separate_endfield_browline_controls(body_rig, context)
    assigned_count = bind_isaac_face_deformations(body_rig, face_mapping)

    # Post-fuse Child Of inverse fix (HSR parity): recompute in body-rig space
    # so Eye-Track-Follow rests perfectly horizontal.
    try:
        context.view_layer.update()
        for bname in ["Eye-Track-Follow.L", "Eye-Track-Follow.R"]:
            pb = body_rig.pose.bones.get(bname)
            if pb:
                c = pb.constraints.get("Child Of")
                if c and c.subtarget in body_rig.pose.bones:
                    tgt_pbone = body_rig.pose.bones[c.subtarget]
                    c.inverse_matrix = tgt_pbone.matrix.inverted()
        body_rig["ake_facerig_lowered"] = True
    except Exception as ex_inv:
        print(f"[AKE FACE RIG] Post-fuse inverse fix notice: {ex_inv}")

    bind_isaac_eye_tracking(body_rig, eyes, eye_pivots, context)
    if is_endfield:
        bind_endfield_iris_scale(body_rig, eyes, context)
        lower_endfield_upper_face_widgets(body_rig)
    try:
        from setup_wizard.character_rig_setup.isaac_facerig_enhancements import enhance_isaac_face_rig
        enhance_isaac_face_rig(body_rig, context)
    except Exception as enh_err:
        print(f"[AKE FACE RIG] JD enhancements notice: {enh_err}")

    # Hide the "Face" bone collection on the body rig as requested
    if hasattr(body_rig.data, "collections"):
        face_coll = body_rig.data.collections.get("Face")
        if face_coll:
            face_coll.is_visible = False
            print("[AKE FACE RIG] Hidden 'Face' bone collection on body rig.")

    if is_endfield:
        try:
            setup_ake_shapekey_panel(body_rig, context)
        except Exception as sk_err:
            print(f"[AKE FACE RIG] Shapekey panel notice: {sk_err}")

    print(f"[AKE FACE RIG] Successfully constrained {assigned_count} Endfield face bones to the fused rig!")
    context.view_layer.update()
    return body_rig


# =============================================================================
# GENSHIN-STYLE SHAPEKEY CONTROL PANEL FOR AKE (Estella, Fluorite, Zhuang Fangyi, etc.)
# =============================================================================

def _ake_collect_shapekey_meshes(armature):
    """Return (meshes, sk_to_meshes) for all meshes deformed by or parented to ``armature``."""
    meshes = []
    sk_to_meshes = {}
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or not obj.data or not obj.data.shape_keys:
            continue
        bound = (obj.parent == armature) or any(
            m.type == 'ARMATURE' and m.object == armature for m in obj.modifiers
        )
        if not bound:
            continue
        kb = obj.data.shape_keys.key_blocks
        if not kb or len(kb) <= 1:
            continue
        meshes.append(obj)
        for sk in kb:
            if sk.name == "Basis":
                continue
            sk_to_meshes.setdefault(sk.name, []).append(obj)
    return meshes, sk_to_meshes


def _ake_clean_label(name, strip_prefix=""):
    s = name
    if strip_prefix and s.lower().startswith(strip_prefix.lower()):
        s = s[len(strip_prefix):]
    s = s.replace("_a_", " ").replace("_a", "")
    s = s.replace("_M", "").replace("_", " ").strip()
    return s or name


def _ake_pair_lr_keys(keys):
    """Order _R and _L keys side by side (Viewer Left = _R, Viewer Right = _L)."""
    r_map = {}
    l_map = {}
    singles = []
    for k in sorted(keys):
        if k.endswith("_R"):
            r_map[k[:-2]] = k
        elif k.endswith("_L"):
            l_map[k[:-2]] = k
        else:
            singles.append(k)
    paired = []
    for base in sorted(set(r_map.keys()) | set(l_map.keys())):
        if base in r_map and base in l_map:
            paired.append(r_map[base])
            paired.append(l_map[base])
        elif base in r_map:
            singles.append(r_map[base])
        elif base in l_map:
            singles.append(l_map[base])
    return paired + singles


def _ake_get_widget_collection(armature):
    try:
        from setup_wizard.ui.character_settings_utils import resolve_character_name
        char_name = resolve_character_name(armature)
        if char_name:
            per_char = bpy.data.collections.get(f"WGTS_{char_name}")
            if per_char is not None:
                return per_char
            try:
                from setup_wizard.character_rig_setup.wgts_isolation import get_or_create_char_wgts, get_char_collection
                char_coll = get_char_collection(armature, char_name)
                if char_coll is not None:
                    return get_or_create_char_wgts(char_coll, char_name)
            except Exception:
                pass
    except Exception:
        pass
    for name_cand in ("WGTS", "wgt", "WGTS_FaceRig"):
        coll = bpy.data.collections.get(name_cand)
        if coll:
            return coll
    coll = bpy.data.collections.new("WGTS_AKE_FacePanel")
    return coll


def _ake_key_pair_cosine(mesh_obj, key_a, key_b):
    """Return cosine similarity between two shape-key deltas relative to Basis, or None if zero."""
    sk = getattr(mesh_obj.data, "shape_keys", None)
    if sk is None or len(sk.key_blocks) < 2:
        return None
    basis = sk.key_blocks[0]
    ka = sk.key_blocks.get(key_a)
    kb = sk.key_blocks.get(key_b)
    if ka is None or kb is None:
        return None
    dot = na = nb = 0.0
    b_data = basis.data
    a_data = ka.data
    c_data = kb.data
    for i in range(len(b_data)):
        da = a_data[i].co - b_data[i].co
        db = c_data[i].co - b_data[i].co
        dot += da.dot(db)
        na += da.length_squared
        nb += db.length_squared
    if na < 1e-12 or nb < 1e-12:
        return None
    return dot / ((na * nb) ** 0.5)


def _ake_sanitize_highlight_shapekeys(sk_to_meshes):
    """Drop corrupted eye_highlightoffset / eye_highlighscale shape keys.

    Some AKE FBX exports (e.g. Fluorite) bake Blink_R onto face/brow/eyeshadow
    and eye_scale_d_L onto iris for all highlight offset/scale keys, so opposing
    pairs (_u/_d, _l/_r) deform in the exact same direction (cos ~ +1.0) instead
    of opposite directions (cos ~ -1.0) as on valid highlight cards (Kay, Zhuang Fangyi).
    """
    hl_prefixes = ("eye_highlightoffset", "eye_highlighscale", "eye_highlighscale_b")
    for pref in hl_prefixes:
        for side in ("R", "L"):
            u_k = f"{pref}_u_{side}"
            d_k = f"{pref}_d_{side}"
            l_k = f"{pref}_l_{side}"
            r_k = f"{pref}_r_{side}"
            group_keys = [k for k in (u_k, d_k, l_k, r_k) if k in sk_to_meshes]
            if not group_keys:
                continue

            all_meshes = []
            for k in group_keys:
                for m in sk_to_meshes.get(k, ()):
                    if m not in all_meshes:
                        all_meshes.append(m)

            valid_meshes = []
            for m in all_meshes:
                m_low = m.name.lower()
                if any(tok in m_low for tok in ("face", "brow", "eyeshadow", "lash")) and "iris" not in m_low:
                    continue
                cos_ud = _ake_key_pair_cosine(m, u_k, d_k)
                cos_lr = _ake_key_pair_cosine(m, l_k, r_k)
                pair_cosines = [c for c in (cos_ud, cos_lr) if c is not None]
                if not pair_cosines:
                    continue
                if any(c > 0.5 for c in pair_cosines):
                    continue
                valid_meshes.append(m)

            for k in group_keys:
                filtered = [m for m in sk_to_meshes.get(k, ()) if m in valid_meshes]
                if filtered:
                    sk_to_meshes[k] = filtered
                else:
                    sk_to_meshes.pop(k, None)


def setup_ake_shapekey_panel(armature, context=None):
    """Build a Genshin-style framed shapekey control panel for AKE models that have facial shape keys.

    Synchronizes drivers across all character meshes sharing each shapekey name
    (face, eyebrow/brow, eyeshadow, iris, cloth/body). Skips silently on AKE models
    that have no facial expression shape keys.
    """
    from setup_wizard.character_rig_setup.shape_keys_panel import (
        build_shape_keys_panel,
        COL_BROW,
        COL_EYE,
        COL_EYELID,
        COL_MOUTH,
        COL_VISEME,
        COL_EXPRESSION,
        COL_EXTRA,
    )

    if context is None:
        context = bpy.context

    meshes, sk_to_meshes = _ake_collect_shapekey_meshes(armature)
    if not sk_to_meshes:
        return 0

    _ake_sanitize_highlight_shapekeys(sk_to_meshes)

    # Filter out rest/default and corrective _ctrl_ keys
    valid_keys = [
        k for k in sk_to_meshes.keys()
        if k.lower() not in ("basis", "default")
        and "_ctrl_" not in k.lower()
    ]
    # Guard: only build panel if character actually has facial expression shapekeys
    facial_hits = [
        k for k in valid_keys
        if k in ("Blink", "Blink_L", "Blink_R", "A", "I", "U", "E", "O")
        or k.lower().startswith(("eye_", "brow_", "mouth_"))
    ]
    if len(facial_hits) < 5:
        print(f"[AKE FACE PANEL] Skipping shapekey panel on '{armature.name}' ({len(facial_hits)} facial keys).")
        return 0

    # Resolve head bone & face frame
    head_candidates = ["head", "Head", "DEF-spine.006", "ORG-spine.006", "spine.006", "headJoint", "Bip001 Head", "Bip001_Head"]
    head_name = next((c for c in head_candidates if c in armature.data.bones), None)
    if head_name is None:
        head_name = next((b.name for b in armature.data.bones if "head" in b.name.lower()), armature.data.bones[0].name)

    fwd = Vector((0.0, -1.0, 0.0))
    world_up = Vector((0.0, 0.0, 1.0))
    right = world_up.cross(fwd).normalized()
    up = fwd.cross(right).normalized()

    face_mesh = next((m for m in meshes if "face" in m.name.lower()), meshes[0])
    corners = [face_mesh.matrix_world @ Vector(c) for c in face_mesh.bound_box]
    mn = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    mx = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    face_size = max(0.18, min(0.32, (mx - mn).length))
    fcx = 0.5 * (mn + mx)

    key_set = set(valid_keys)
    handled = set()

    def _make_2d_offset_pad(name, label, prefix, suffix, color, group):
        u_k = f"{prefix}_u{suffix}"
        d_k = f"{prefix}_d{suffix}"
        l_k = f"{prefix}_l{suffix}"
        r_k = f"{prefix}_r{suffix}"
        drvs = []
        # AKE _l = character's left (viewer's right, +X); _r = character's right (viewer's left, -X)
        if l_k in key_set and l_k not in handled:
            drvs.append({'key': l_k, 'axis': 'X', 'dir': +1})
            handled.add(l_k)
        if r_k in key_set and r_k not in handled:
            drvs.append({'key': r_k, 'axis': 'X', 'dir': -1})
            handled.add(r_k)
        if u_k in key_set and u_k not in handled:
            drvs.append({'key': u_k, 'axis': 'Z', 'dir': +1})
            handled.add(u_k)
        if d_k in key_set and d_k not in handled:
            drvs.append({'key': d_k, 'axis': 'Z', 'dir': -1})
            handled.add(d_k)
        if not drvs:
            return None
        return {
            'name': name,
            'label': label,
            'edge_labels': ('R', 'L', 'U', 'D'),
            'color': color,
            'group': group,
            'drivers': drvs,
        }

    main_sections = []
    side_sections = []
    third_sections = []

    # -------------------------------------------------------------------------
    # 1 + 2. BROWS & EYES SECTION (2D Expression Grid Pads + Genshin Eyelids + Offset/Iris Pads)
    # -------------------------------------------------------------------------
    be_rows = []

    def _ake_find_family_levels(prefix, family, side_mode='both'):
        """Find (s, m, l) or (_a) keys for an AKE emotion family across L/R (or single)."""
        # Order: small -> medium -> large (or _a -> _b)
        level_suffixes = ("_s", "_m", "_l", "_a", "_b", "_a_M")
        levels = []
        for lsuf in level_suffixes:
            if side_mode == 'both':
                kl = f"{prefix}_{family}{lsuf}_L"
                kr = f"{prefix}_{family}{lsuf}_R"
                pair = [k for k in (kl, kr) if k in key_set and k not in handled]
                if pair:
                    levels.append(pair)
            else:
                k1 = f"{prefix}_{family}{lsuf}"
                if k1 in key_set and k1 not in handled:
                    levels.append([k1])
        return levels

    ake_core_families = [
        ("Afr",  "afraid",    -1, +1),
        ("Hap",  "happy",      0, +1),
        ("Surp", "surprised", +1, +1),
        ("Angr", "angry",     -1,  0),
        ("Ser",  "serious",   +1,  0),
        ("Sad",  "sad",       -1, -1),
        ("Wry",  "worried",    0, -1),
        ("Shy",  "shy",       +1, -1),
    ]

    grid_pads_be = []
    style_sliders_be = []

    # 1.A Eyebrows 2x2 Grid Pad (8 core families x S/M/L levels, synced L+R)
    brow_targets = []
    brow_max_lvls = 1
    for short_lbl, fam, gx, gz in ake_core_families:
        lvls = _ake_find_family_levels("brow", fam, side_mode='both')
        if lvls:
            for pair in lvls:
                for k in pair:
                    handled.add(k)
            brow_max_lvls = max(brow_max_lvls, len(lvls))
            brow_targets.append({
                'label': short_lbl,
                'key': lvls[0][0],
                'gx': gx,
                'gz': gz,
                'style_variants': lvls,  # list of lists (each level drives L & R together)
            })
    if len(brow_targets) >= 3:
        b_lvl_bone = 'CTRL-AKE_Brow_Level' if brow_max_lvls > 1 else None
        grid_pads_be.append({
            'name': 'CTRL-AKE_Brow_Pad',
            'title': 'Eyebrows',
            'grid_cols': 2,
            'grid_rows': 2,
            'width': face_size * 0.44,
            'height': face_size * 0.44,
            'color': COL_BROW,
            'group': 'Face Eyebrow',
            'style_bone': b_lvl_bone,
            'targets': brow_targets,
        })
        if b_lvl_bone:
            style_sliders_be.append({
                'name': b_lvl_bone,
                'label': 'Brow Level (S/M/L)',
                'color': COL_BROW,
                'group': 'Face Eyebrow',
                'drivers': [],
            })

    # 2.A Eyes 2x2 Grid Pad (8 core families x S/M/L levels, synced L+R)
    eye_targets = []
    eye_max_lvls = 1
    for short_lbl, fam, gx, gz in ake_core_families:
        lvls = _ake_find_family_levels("eye", fam, side_mode='both')
        if lvls:
            for pair in lvls:
                for k in pair:
                    handled.add(k)
            eye_max_lvls = max(eye_max_lvls, len(lvls))
            eye_targets.append({
                'label': short_lbl,
                'key': lvls[0][0],
                'gx': gx,
                'gz': gz,
                'style_variants': lvls,
            })
    if len(eye_targets) >= 3:
        e_lvl_bone = 'CTRL-AKE_Eye_Level' if eye_max_lvls > 1 else None
        grid_pads_be.append({
            'name': 'CTRL-AKE_Eye_Pad',
            'title': 'Eyes',
            'grid_cols': 2,
            'grid_rows': 2,
            'width': face_size * 0.44,
            'height': face_size * 0.44,
            'color': COL_EYE,
            'group': 'Face Eye Expressions',
            'style_bone': e_lvl_bone,
            'targets': eye_targets,
        })
        if e_lvl_bone:
            style_sliders_be.append({
                'name': e_lvl_bone,
                'label': 'Eye Level (S/M/L)',
                'color': COL_EYE,
                'group': 'Face Eye Expressions',
                'drivers': [],
            })

    if grid_pads_be:
        be_rows.append({'type': 'grid_pads_row', 'pads': grid_pads_be})

    # 2.B Genshin-style Eyelids ([Eye R] [Eye L] on left + stacked Close styles + Brow/Eye Level on right)
    ake_close_styles = []
    if "Blink_R" in key_set or "Blink_L" in key_set or "Blink" in key_set:
        for bk in ("Blink_R", "Blink_L", "Blink"):
            if bk in key_set:
                handled.add(bk)
        ake_close_styles.append(("Blink", "Blink_R" if "Blink_R" in key_set else "Blink", "Blink_L" if "Blink_L" in key_set else "Blink"))
    for c_lbl, c_base in (("Happy Close", "eye_happysquint_a"), ("Think Close", "eye_thinkcloseeyes_a")):
        kr, kl = f"{c_base}_R", f"{c_base}_L"
        if kr in key_set or kl in key_set:
            if kr in key_set: handled.add(kr)
            if kl in key_set: handled.add(kl)
            ake_close_styles.append((c_lbl, kr if kr in key_set else kl, kl if kl in key_set else kr))

    placed_be_styles = False
    if len(ake_close_styles) >= 2:
        eye_r_name = 'CTRL-AKE_Eye_Close_R'
        eye_l_name = 'CTRL-AKE_Eye_Close_L'
        left_v = {'name': eye_r_name, 'label': 'Eye R', 'color': COL_EYELID, 'group': 'Face Eyelid', 'range': 'neg', 'drivers': []}
        right_v = {'name': eye_l_name, 'label': 'Eye L', 'color': COL_EYELID, 'group': 'Face Eyelid', 'range': 'neg', 'drivers': []}
        center_hs = []
        for idx_c, (clbl, kr, kl) in enumerate(ake_close_styles):
            is_def = (idx_c == 0)
            drvs_c = [{'key': kr, 'type': 'eyelid_mul', 'eye_bone': eye_r_name, 'default_on': is_def}]
            if kl and kl != kr:
                drvs_c.append({'key': kl, 'type': 'eyelid_mul', 'eye_bone': eye_l_name, 'default_on': is_def})
            center_hs.append({
                'name': f"CTRL-AKE_CloseStyle_{idx_c + 1}",
                'label': clbl,
                'color': COL_EYELID,
                'group': 'Face Eyelid',
                'range': 'neg' if is_def else 'pos',
                'drivers': drvs_c,
            })
        be_rows.append({
            'type': 'eyelids_genshin',
            'left_vslider': left_v,
            'right_vslider': right_v,
            'hsliders': center_hs,
            'right_hsliders': style_sliders_be,
            'v_height': face_size * 0.28,
        })
        placed_be_styles = True
    else:
        if style_sliders_be:
            be_rows.append({'type': 'grid', 'cols': len(style_sliders_be), 'items': style_sliders_be})
            placed_be_styles = True
        eye_vsliders = []
        for bk, blbl in (("Blink_R", "Blink R"), ("Blink_L", "Blink L"), ("Blink", "Blink")):
            if bk in key_set:
                eye_vsliders.append({
                    'name': f"CTRL-AKE_{bk}",
                    'label': blbl,
                    'color': COL_EYELID,
                    'group': 'Face Eyelid',
                    'range': 'neg',
                    'drivers': [{'key': bk, 'axis': 'Z', 'dir': -1}],
                })
        if eye_vsliders:
            be_rows.append({'type': 'vsliders_and_pad', 'pad': None, 'vsliders': eye_vsliders, 'v_height': face_size * 0.26})

    if style_sliders_be and not placed_be_styles:
        be_rows.append({'type': 'grid', 'cols': len(style_sliders_be), 'items': style_sliders_be})

    # 2.C Brow Offset + Iris Aim + Highlight Offset 2D Pads + Scale V-Sliders
    offset_pads = []
    for pname, plbl, ppre, psuf, pcol, pgrp in (
        ("CTRL-AKE_BrowOffset_R", "Brow R", "brow_offset", "_R", COL_BROW, "Face Eyebrow"),
        ("CTRL-AKE_BrowOffset_L", "Brow L", "brow_offset", "_L", COL_BROW, "Face Eyebrow"),
        ("CTRL-AKE_EyeOffset_R",  "Iris R", "eye_offset",  "_R", COL_EYE,  "Face Eye Aim"),
        ("CTRL-AKE_EyeOffset_L",  "Iris L", "eye_offset",  "_L", COL_EYE,  "Face Eye Aim"),
    ):
        p = _make_2d_offset_pad(pname, plbl, ppre, psuf, pcol, pgrp)
        if p:
            offset_pads.append(p)
    if offset_pads:
        be_rows.append({'type': 'pads_row', 'pads': offset_pads, 'pad_size': face_size * 0.24})

    scale_vsliders = []
    for sc_prefix, sc_lbl in (("eye_scale", "Sc"), ("eye_highlighscale", "HLSc"), ("eye_highlighscale_b", "HL2")):
        for side in ("R", "L"):
            u_k, d_k = f"{sc_prefix}_u_{side}", f"{sc_prefix}_d_{side}"
            drvs = []
            if u_k in key_set and u_k not in handled:
                drvs.append({'key': u_k, 'axis': 'Z', 'dir': +1}); handled.add(u_k)
            if d_k in key_set and d_k not in handled:
                drvs.append({'key': d_k, 'axis': 'Z', 'dir': -1}); handled.add(d_k)
            if drvs:
                scale_vsliders.append({
                    'name': f"CTRL-AKE_{sc_prefix}_{side}",
                    'label': f"{sc_lbl} {side}",
                    'color': COL_EYE,
                    'group': 'Face Eye Scale',
                    'range': 'both' if len(drvs) > 1 else ('pos' if drvs[0]['dir'] > 0 else 'neg'),
                    'drivers': drvs,
                })
    hl_pads = []
    for pname, plbl, psuf in (("CTRL-AKE_HLOffset_R", "HL R", "_R"), ("CTRL-AKE_HLOffset_L", "HL L", "_L")):
        p = _make_2d_offset_pad(pname, plbl, "eye_highlightoffset", psuf, COL_EYE, "Face Eye Highlight")
        if p:
            hl_pads.append(p)
    if hl_pads:
        be_rows.append({'type': 'pads_row', 'pads': hl_pads, 'pad_size': face_size * 0.24})
    if scale_vsliders:
        be_rows.append({'type': 'vsliders_and_pad', 'pad': None, 'vsliders': scale_vsliders, 'v_height': face_size * 0.22})

    # Remaining acting brow/eye expressions (packed into compact 4x2 pads if >= 6, else grid)
    rem_brow = sorted(k for k in valid_keys if k.lower().startswith("brow_") and k not in handled)
    rem_eye = sorted(k for k in valid_keys if k.lower().startswith("eye_") and k not in handled)

    def _pack_ake_acting_pad(keys_list, prefix, pad_name, title, color, group):
        # Group L/R pairs by base name
        by_base = {}
        for k in keys_list:
            base = k[:-2] if k.endswith(("_L", "_R")) else k
            by_base.setdefault(base, []).append(k)
        bases = sorted(by_base.keys())
        if len(bases) < 3:
            return None, keys_list
        use_bases = bases[:10]
        leftover_bases = bases[10:]
        if len(use_bases) <= 8:
            cols, rows, pw = 2, 2, face_size * 0.44
            coords = [(-1, +1), (0, +1), (+1, +1), (-1, 0), (+1, 0), (-1, -1), (0, -1), (+1, -1)]
        else:
            cols, rows, pw = 4, 2, face_size * 0.68
            coords = [(-2, +1), (-1, +1), (0, +1), (+1, +1), (+2, +1), (-2, -1), (-1, -1), (0, -1), (+1, -1), (+2, -1)]
        targets = []
        for b, (gx, gz) in zip(use_bases, coords):
            ks = by_base[b]
            for k in ks:
                handled.add(k)
            lbl = _ake_clean_label(b, prefix).replace(" A", "").replace(" a", "").strip()
            short = lbl[:5] if len(lbl) > 6 else lbl
            targets.append({'label': short, 'key': ks[0], 'gx': gx, 'gz': gz, 'style_variants': [ks]})
        pad_dict = {
            'name': pad_name,
            'title': title,
            'grid_cols': cols,
            'grid_rows': rows,
            'width': pw,
            'height': face_size * 0.40,
            'color': color,
            'group': group,
            'targets': targets,
        }
        leftovers = [k for b in leftover_bases for k in by_base[b]]
        return pad_dict, leftovers

    act_be_pads = []
    b_idx = 1
    while len(rem_brow) >= 3:
        title_b = "Brow Act" if b_idx == 1 else f"Brow Act {b_idx}"
        pad_b, rem_brow = _pack_ake_acting_pad(rem_brow, "brow_", f"CTRL-AKE_BrowAct{b_idx}_Pad", title_b, COL_BROW, "Face Eyebrow")
        if not pad_b:
            break
        act_be_pads.append(pad_b)
        b_idx += 1
    e_idx = 1
    while len(rem_eye) >= 3:
        title_e = "Eye Act" if e_idx == 1 else f"Eye Act {e_idx}"
        pad_e, rem_eye = _pack_ake_acting_pad(rem_eye, "eye_", f"CTRL-AKE_EyeAct{e_idx}_Pad", title_e, COL_EYE, "Face Eye Expressions")
        if not pad_e:
            break
        act_be_pads.append(pad_e)
        e_idx += 1
    for i in range(0, len(act_be_pads), 2):
        be_rows.append({'type': 'grid_pads_row', 'pads': act_be_pads[i:i + 2]})

    if be_rows:
        main_sections.append({'title': 'Brows & Eyes', 'rows': be_rows})

    # -------------------------------------------------------------------------
    # 3. MOUTH SECTION (Osipa Pad + Viseme Console + Mouth Expr 2D Grid + Act Pad)
    # -------------------------------------------------------------------------
    mouth_rows = []
    mpad = _make_2d_offset_pad("CTRL-AKE_MouthOffset", "Shape", "mouth_offset", "", COL_MOUTH, "Face Mouth")
    if mpad is None:
        # Build Osipa 2D Main Mouth Pad from A / U / I / Close if no mouth_offset exists
        osipa_drvs = []
        for mk, ax, dr in (("I", 'X', +1), ("U", 'X', -1), ("mouth_thinkclosemouths_a", 'Z', +1), ("A", 'Z', -1)):
            if mk in key_set and mk not in handled:
                osipa_drvs.append({'key': mk, 'axis': ax, 'dir': dr})
        if osipa_drvs:
            mpad = {
                'name': 'CTRL-AKE_Mouth_Main',
                'label': 'Mouth',
                'edge_labels': ('Wide', 'O/U', 'Close', 'Open'),
                'color': COL_MOUTH,
                'group': 'Face Mouth',
                'drivers': osipa_drvs,
            }

    viseme_vsliders = []
    for letter in ("A", "E", "I", "O", "U"):
        v_drvs = []
        norm_k = f"mouth_{letter.lower()}_normal"
        if letter in key_set:
            handled.add(letter)
            v_drvs.append({'key': letter, 'axis': 'Z', 'dir': +1})
        elif norm_k in key_set:
            handled.add(norm_k)
            v_drvs.append({'key': norm_k, 'axis': 'Z', 'dir': +1})
        if norm_k in key_set:
            handled.add(norm_k)
        if v_drvs:
            viseme_vsliders.append({
                'name': f"CTRL-AKE_Viseme_{letter}",
                'label': letter,
                'color': COL_VISEME,
                'group': 'Face Visemes',
                'range': 'pos',
                'drivers': v_drvs,
            })

    if mpad or viseme_vsliders:
        mouth_rows.append({
            'type': 'vsliders_and_pad',
            'pad': mpad,
            'pad_size': face_size * 0.42,
            'vsliders': viseme_vsliders,
            'v_height': face_size * 0.42,
        })

    # Mouth Core Expressions 2x2 Grid Pad (8 families x S/M/L levels)
    m_targets = []
    m_max_lvls = 1
    for short_lbl, fam, gx, gz in ake_core_families:
        lvls = _ake_find_family_levels("mouth", fam, side_mode='single')
        if not lvls and fam == "surprised":
            lvls = [[k] for k in ("mouth_surprised_s_a", "mouth_surprised_l_a") if k in key_set and k not in handled]
        if lvls:
            for pair in lvls:
                for k in pair:
                    handled.add(k)
            m_max_lvls = max(m_max_lvls, len(lvls))
            m_targets.append({
                'label': short_lbl,
                'key': lvls[0][0],
                'gx': gx,
                'gz': gz,
                'style_variants': lvls,
            })

    m_grid_pads = []
    m_lvl_slider = None
    if len(m_targets) >= 3:
        m_lvl_bone = 'CTRL-AKE_Mouth_Level' if m_max_lvls > 1 else None
        m_grid_pads.append({
            'name': 'CTRL-AKE_Mouth_Expr_Pad',
            'title': 'Mouth Expr',
            'grid_cols': 2,
            'grid_rows': 2,
            'width': face_size * 0.44,
            'height': face_size * 0.44,
            'color': COL_EXPRESSION,
            'group': 'Face Mouth Expressions',
            'style_bone': m_lvl_bone,
            'targets': m_targets,
        })
        if m_lvl_bone:
            m_lvl_slider = {
                'name': m_lvl_bone,
                'label': 'Mouth Level (S/M/L)',
                'color': COL_EXPRESSION,
                'group': 'Face Mouth Expressions',
                'drivers': [],
            }

    rem_mouth = sorted(k for k in valid_keys if k.lower().startswith("mouth_") and k not in handled)
    m_act_idx = 1
    while len(rem_mouth) >= 3:
        title_m = "Mouth Act" if m_act_idx == 1 else f"Mouth Act {m_act_idx}"
        pad_m, rem_mouth = _pack_ake_acting_pad(rem_mouth, "mouth_", f"CTRL-AKE_MouthAct{m_act_idx}_Pad", title_m, COL_EXPRESSION, "Face Mouth Expressions")
        if not pad_m:
            break
        m_grid_pads.append(pad_m)
        m_act_idx += 1

    for i in range(0, len(m_grid_pads), 2):
        mouth_rows.append({'type': 'grid_pads_row', 'pads': m_grid_pads[i:i + 2]})
    if m_lvl_slider:
        mouth_rows.append({'type': 'grid', 'cols': 1, 'items': [m_lvl_slider]})

    if rem_mouth:
        m_items = []
        for k in rem_mouth:
            handled.add(k)
            m_items.append({
                'name': f"CTRL-AKE_{k}",
                'label': _ake_clean_label(k, "mouth_"),
                'color': COL_EXPRESSION,
                'group': 'Face Mouth Expressions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        mouth_rows.append({'type': 'grid', 'cols': 2, 'items': m_items})

    if mouth_rows:
        side_sections.append({'title': 'Mouth & Lip-Sync', 'rows': mouth_rows})

    # Compact fallback for any remaining brow/eye/extra keys
    remaining = [k for k in valid_keys if k not in handled]
    if remaining:
        rem_items = []
        for k in sorted(remaining):
            handled.add(k)
            rem_items.append({
                'name': f"CTRL-AKE_{k}",
                'label': _ake_clean_label(k),
                'color': COL_EXTRA,
                'group': 'Face Extra Keys',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        third_sections.append({
            'title': 'Extra',
            'rows': [{'type': 'grid', 'cols': 2, 'items': rem_items}],
        })

    panel_columns = []
    if main_sections:
        panel_columns.append({'title': 'Main', 'sections': main_sections})
    if side_sections:
        panel_columns.append({'title': 'Extra', 'sections': side_sections})
    if third_sections:
        panel_columns.append({'title': 'Mouth Expr', 'sections': third_sections})
    if not panel_columns:
        return 0

    wgt_coll = _ake_get_widget_collection(armature)
    panel_coll_name = "Face"
    panel_origin = fcx + right * (face_size * 2.35) + up * (face_size * 0.78) + fwd * (face_size * 0.05)

    _, panel_ctrls = build_shape_keys_panel(
        panel_columns=panel_columns,
        origin_world=panel_origin,
        right=right,
        up=up,
        fwd=fwd,
        face_size=face_size,
        wgt_coll=wgt_coll,
        game_tag="AKE",
        unique_tag=armature.name,
        collection_name=panel_coll_name,
        root_name="FacePanel-Root",
        board_name="FacePanel-Board",
        armature=armature,
        face_center=fcx,
    )

    # Create panel bones on armature
    amw_inv = armature.matrix_world.inverted()
    fwd_arm = (amw_inv.to_3x3() @ fwd).normalized()
    up_arm = (amw_inv.to_3x3() @ up).normalized()
    bone_len = face_size * 0.025

    prev_active = context.view_layer.objects.active
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode='EDIT')
    eb = armature.data.edit_bones

    # Purge any previous AKE shapekey panel bones for clean rebuilds
    for b in list(eb):
        if b.name.startswith("CTRL-AKE_") or b.name in ("FacePanel-Root", "FacePanel-Board"):
            eb.remove(b)

    head_eb = eb.get(head_name)
    for c in panel_ctrls:
        b = eb.get(c['name']) or eb.new(c['name'])
        h = amw_inv @ c['head']
        b.head = h
        b.tail = h - fwd_arm * bone_len
        b.use_deform = False
        try:
            b.align_roll(up_arm)
        except Exception:
            pass
        par_name = c.get('parent_bone')
        if par_name == 'Face-Root':
            b.parent = eb.get("joint_face") or head_eb
        else:
            b.parent = (eb.get(par_name) if par_name else None) or head_eb
        b.use_connect = False

    bpy.ops.object.mode_set(mode='OBJECT')

    # Assign panel bones to a visible Rigify bone collection
    if hasattr(armature.data, "collections"):
        coll = armature.data.collections.get(panel_coll_name) or armature.data.collections.new(panel_coll_name)
        try:
            coll.is_visible = True
            coll.rigify_ui_row = 1
        except Exception:
            pass
        for c in panel_ctrls:
            b = armature.data.bones.get(c['name'])
            if b:
                coll.assign(b)
                b.hide = False

    # Pose Mode: constraints, custom shapes, colors
    bpy.ops.object.mode_set(mode='POSE')
    for c in panel_ctrls:
        pb = armature.pose.bones.get(c['name'])
        if not pb:
            continue
        if c.get('is_panel_root'):
            pb.lock_location = (False, False, False)
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (False, False, False)
        elif c.get('is_panel_board'):
            pb.lock_location = (True, True, True)
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (True, True, True)
            b_data = armature.data.bones.get(c['name'])
            if b_data:
                b_data.hide_select = True
        else:
            lim = c['lim']
            lim_x = c.get('lim_x', lim)
            lim_z = c.get('lim_z', lim)
            free = c['free']
            rng = c['range']
            if rng == 'both':
                lo_x, hi_x = -lim_x, lim_x
                lo_z, hi_z = -lim_z, lim_z
            elif rng == 'neg':
                lo_x, hi_x = -lim_x, 0.0
                lo_z, hi_z = -lim_z, 0.0
            else:
                lo_x, hi_x = 0.0, lim_x
                lo_z, hi_z = 0.0, lim_z
            pb.lock_location = ('X' not in free, True, 'Z' not in free)
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (True, True, True)
            con = pb.constraints.new(type='LIMIT_LOCATION')
            con.owner_space = 'LOCAL'
            con.use_transform_limit = True
            con.use_min_x = con.use_max_x = True
            con.use_min_y = con.use_max_y = True
            con.use_min_z = con.use_max_z = True
            con.min_y = con.max_y = 0.0
            con.min_x = lo_x if 'X' in free else 0.0
            con.max_x = hi_x if 'X' in free else 0.0
            con.min_z = lo_z if 'Z' in free else 0.0
            con.max_z = hi_z if 'Z' in free else 0.0

        if c.get('widget_obj') is not None:
            pb.custom_shape = c['widget_obj']
        try:
            pb.use_custom_shape_bone_size = False
        except Exception:
            pass
        if c.get('custom_shape_translation') is not None:
            try:
                pb.custom_shape_translation = c['custom_shape_translation']
            except Exception:
                pass
        if c.get('shape_scale') is not None:
            pb.custom_shape_scale_xyz = c['shape_scale']
        try:
            rgb = c['color']
            pb.color.palette = 'CUSTOM'
            pb.color.custom.normal = rgb
            pb.color.custom.select = tuple(min(1.0, v + 0.25) for v in rgb)
            pb.color.custom.active = tuple(min(1.0, v + 0.50) for v in rgb)
        except Exception:
            pass

    bpy.ops.object.mode_set(mode='OBJECT')

    # Attach synchronized drivers across ALL meshes sharing each shapekey name
    ctrl_lims = {c['name']: round(float(c['lim']), 6) for c in panel_ctrls}
    agg = {}
    for c in panel_ctrls:
        for d in c.get('drivers', []):
            dtype = d.get('type', 'axis')
            if dtype == 'grid2d':
                svars = d.get('style_variants')
                sbone = d.get('style_bone')
                if svars:
                    # Each level in svars can be either a single key string or a list of synced keys (e.g. [L, R])
                    n_sv = len(svars)
                    s_lim = ctrl_lims.get(sbone, 1.0) if sbone else 1.0
                    for v_idx, v_entry in enumerate(svars):
                        keys_in_lvl = v_entry if isinstance(v_entry, (list, tuple)) else [v_entry]
                        for v_key in keys_in_lvl:
                            entry_dict = {
                                'type': 'grid2d',
                                'bone': c['name'],
                                'lim_x': d['lim_x'],
                                'lim_z': d['lim_z'],
                                'half_c': d['half_c'],
                                'half_r': d['half_r'],
                                'gx': d['gx'],
                                'gz': d['gz'],
                            }
                            if n_sv > 1 and sbone and sbone in ctrl_lims:
                                entry_dict['style_bone'] = sbone
                                entry_dict['style_lim'] = s_lim
                                entry_dict['style_idx'] = v_idx
                                entry_dict['style_count'] = n_sv
                            agg.setdefault(v_key, []).append(entry_dict)
                else:
                    agg.setdefault(d['key'], []).append({
                        'type': 'grid2d',
                        'bone': c['name'],
                        'lim_x': d['lim_x'],
                        'lim_z': d['lim_z'],
                        'half_c': d['half_c'],
                        'half_r': d['half_r'],
                        'gx': d['gx'],
                        'gz': d['gz'],
                    })
            elif dtype == 'eyelid_mul':
                agg.setdefault(d['key'], []).append({
                    'type': 'eyelid_mul',
                    'style_bone': c['name'],
                    'style_lim': c['lim'],
                    'eye_bone': d['eye_bone'],
                    'eye_lim': ctrl_lims.get(d['eye_bone'], c['lim']),
                    'default_on': bool(d.get('default_on', False)),
                })
            else:
                agg.setdefault(d['key'], []).append({
                    'type': 'axis',
                    'bone': c['name'],
                    'axis': d['axis'],
                    'dir': d['dir'],
                    'lim': c['lim'],
                })

    # Bind 3D Isaac Eye-Blink-Top.L/R controls to native Blink_L/Blink_R shape keys
    # when available, and mute the baked March-7th m7eyetop bone action on those eyes
    # so closing the eye produces a clean native blink (no twisted outer eyelid or
    # iris poke-through) while keeping individual eyelid tweak widgets active.
    for side in ("L", "R"):
        blink_key = f"Blink_{side}"
        blink_ctrl_name = f"Eye-Blink-Top.{side}"
        blink_pb = armature.pose.bones.get(blink_ctrl_name)
        if blink_key not in sk_to_meshes or not blink_pb:
            continue
        lim_z = 0.03
        for con in blink_pb.constraints:
            if con.type == 'LIMIT_LOCATION' and (con.use_min_z or con.use_max_z):
                cand = max(abs(con.min_z), abs(con.max_z))
                if cand > 1e-5:
                    lim_z = cand
                    break
        # Determine whether dragging the bone downward in world Z moves local +Z or -Z
        z_world = (armature.matrix_world.to_3x3() @ blink_pb.bone.matrix_local.to_3x3() @ Vector((0.0, 0.0, 1.0)))
        down_dir = +1 if z_world.z < 0.0 else -1
        agg.setdefault(blink_key, []).append({
            'bone': blink_ctrl_name,
            'axis': 'Z',
            'dir': down_dir,
            'lim': lim_z,
        })
        for pb in armature.pose.bones:
            for con in pb.constraints:
                if con.type == 'ACTION' and con.subtarget == blink_ctrl_name:
                    con.mute = True

    def _ake_add_loc_var(drv, name, bone_name, axis):
        var = drv.variables.new()
        var.name = name
        var.type = 'TRANSFORMS'
        tgt = var.targets[0]
        tgt.id = armature
        tgt.bone_target = bone_name
        tgt.transform_type = 'LOC_' + axis
        tgt.transform_space = 'LOCAL_SPACE'
        return name

    driven_count = 0
    for key_name, entries in agg.items():
        for m_obj in sk_to_meshes.get(key_name, []):
            sk = m_obj.data.shape_keys.key_blocks.get(key_name)
            if sk is None:
                continue
            sk.slider_min = 0.0
            try:
                sk.driver_remove("value")
            except Exception:
                pass
            drv = sk.driver_add("value").driver
            drv.type = 'SCRIPTED'
            terms = []
            for i, e in enumerate(entries):
                etype = e.get('type', 'axis')
                if etype == 'grid2d':
                    vx = _ake_add_loc_var(drv, f"x{i}", e['bone'], 'X')
                    vz = _ake_add_loc_var(drv, f"z{i}", e['bone'], 'Z')
                    lx = round(float(e['lim_x']), 6)
                    lz = round(float(e['lim_z']), 6)
                    hc = round(float(e['half_c']), 4)
                    hr = round(float(e['half_r']), 4)
                    gx = round(float(e['gx']), 4)
                    gz = round(float(e['gz']), 4)
                    base_g = f"(max(0,1-abs({vx}/{lx!r}*{hc!r}-{gx!r}))*max(0,1-abs({vz}/{lz!r}*{hr!r}-{gz!r})))"
                    if e.get('style_bone') and e.get('style_count', 1) > 1:
                        vs = _ake_add_loc_var(drv, f"s{i}", e['style_bone'], 'X')
                        sl = round(float(e['style_lim']), 6)
                        sc = int(e['style_count']) - 1
                        si = int(e['style_idx'])
                        terms.append(f"(max(0,1-abs({vs}/{sl!r}*{sc}-{si}))*{base_g})")
                    else:
                        terms.append(base_g)
                elif etype == 'eyelid_mul':
                    ve = _ake_add_loc_var(drv, f"e{i}", e['eye_bone'], 'Z')
                    vs = _ake_add_loc_var(drv, f"s{i}", e['style_bone'], 'X')
                    el = round(float(e['eye_lim']), 6)
                    sl = round(float(e['style_lim']), 6)
                    s_term = f"max(0,1+{vs}/{sl!r})" if e.get('default_on') else f"max(0,{vs}/{sl!r})"
                    terms.append(f"(max(0,-{ve}/{el!r})*{s_term})")
                else:
                    vn = _ake_add_loc_var(drv, f"v{i}", e['bone'], e['axis'])
                    sign = '' if e['dir'] > 0 else '-'
                    lim = round(float(e['lim']), 6)
                    terms.append(f"min(1.0,max(0.0,{sign}{vn}/{lim!r}))")
            drv.expression = terms[0] if len(terms) == 1 else "max(" + ",".join(terms) + ")"
            driven_count += 1

    try:
        wgt_coll.hide_viewport = True
        if wgt_coll.name in context.scene.collection.children:
            context.scene.collection.children.unlink(wgt_coll)
    except Exception:
        pass
    if prev_active:
        try:
            context.view_layer.objects.active = prev_active
        except Exception:
            pass

    print(f"[AKE FACE PANEL] Built Genshin-style shapekey panel: {len(panel_ctrls)} controls, {driven_count} synced mesh drivers across {len(meshes)} meshes.")
    return len(panel_ctrls)


class AKE_OT_SetUpIsaacFaceRig(Operator, BasicSetupUIOperator):
    """Sets Up Isaac Face Rig for Arknights: Endfield Character"""
    bl_idname = "arknights_endfield.setup_face_rig"
    bl_label = "Arknights: Endfield: Set Up Isaac Face Rig"

    def execute(self, context):
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
        armature = find_target_armature(context)
        if not armature:
            self.report({'ERROR'}, 'No character armature found. Please select or rig a character first.')
            return {'CANCELLED'}

        facerig = setup_endfield_isaac_face_rig(armature, context)
        if not facerig:
            self.report({'ERROR'}, 'Failed to set up Isaac Face Rig.')
            return {'CANCELLED'}

        self.report({'INFO'}, 'Successfully set up Isaac Face Rig for Arknights: Endfield character!')
        return {'FINISHED'}


class AKE_OT_CreateShapekeyPanel(Operator):
    """Creates or rebuilds the 3D facial shapekey control panel for an Arknights: Endfield character"""
    bl_idname = "arknights_endfield.create_shapekey_panel"
    bl_label = "Create Shapekey Panel"
    bl_description = "Creates or rebuilds the 3D facial shapekey control panel for the selected Arknights: Endfield character"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
        armature = find_target_armature(context)
        if not armature:
            self.report({'ERROR'}, 'No character armature found. Please select or rig a character first.')
            return {'CANCELLED'}

        try:
            count = setup_ake_shapekey_panel(armature, context)
        except Exception as ex:
            self.report({'ERROR'}, f"Failed to create AKE Shapekey Panel: {ex}")
            return {'CANCELLED'}

        if not count:
            self.report({'WARNING'}, 'No facial expression shape keys found on this character.')
            return {'CANCELLED'}

        self.report({'INFO'}, f"Created AKE Shapekey Panel ({count} controls).")
        return {'FINISHED'}
