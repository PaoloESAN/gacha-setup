"""PGR widget alignment: display properties only, never rig transforms."""
from mathutils import Matrix

HAND_WIDGET_LIFT = .02


def hide_unused_prop_controls(rig):
    """Hide prop widgets with no mesh influenced by their bone chain."""
    import bpy

    import re

    props = [bone for bone in rig.data.bones
             if bone.name in {'prop.L', 'prop.R'}
             or re.search(r'bip\d*[ _.-]*prop', bone.name, re.IGNORECASE)]
    chains = {bone.name: {bone.name, *(child.name for child in bone.children_recursive)}
              for bone in props if bone}
    candidates = set().union(*chains.values()) if chains else set()
    used = set()
    for mesh in bpy.context.scene.objects:
        if mesh.type != 'MESH':
            continue
        if mesh.parent == rig and mesh.parent_type == 'BONE':
            used.add(mesh.parent_bone)
        if not any(m.type == 'ARMATURE' and m.object == rig for m in mesh.modifiers):
            continue
        groups = {g.index: g.name for g in mesh.vertex_groups if g.name in candidates}
        if groups:
            used.update(groups[g.group] for vertex in mesh.data.vertices for g in vertex.groups
                        if g.group in groups and g.weight > 0)
    for bone in props:
        if bone:
            bone.hide = not bool(chains[bone.name] & used)
    weapon_collection = rig.data.collections.get('Weapon')
    if weapon_collection:
        weapon_collection.is_visible = any(chains[name] & used for name in chains)


def align_hand_ik_widgets(rig):
    for side in ('L', 'R'):
        control = rig.pose.bones.get(f'hand_ik.{side}')
        index = rig.data.bones.get(f'DEF-f_index.01.{side}')
        pinky = rig.data.bones.get(f'DEF-f_pinky.01.{side}')
        middle = rig.data.bones.get(f'DEF-f_middle.03.{side}')
        if not all((control, index, pinky, middle)) or not control.custom_shape:
            continue
        transform = control.custom_shape_transform or control
        wrist = transform.bone.head_local
        forward = middle.tail_local - wrist
        width = pinky.head_local - index.head_local
        if forward.length < 1e-6 or width.length < 1e-6:
            continue
        forward.normalize()
        width -= forward * width.dot(forward)
        if width.length < 1e-6:
            continue
        width.normalize()
        if side == 'R':
            width.negate()
        normal = forward.cross(width).normalized()
        # The bundled "hand" shape lies in Y/Z: Y along fingers, Z across palm.
        palm_frame = Matrix((normal, forward, width)).transposed()
        inverse = transform.bone.matrix_local.to_3x3().normalized().inverted()
        local_frame = inverse @ palm_frame
        control.custom_shape_rotation_euler = local_frame.to_euler('XYZ')
        control.custom_shape_translation = inverse @ (normal * HAND_WIDGET_LIFT)


def align_head_controller_widget(rig):
    control = rig.pose.bones.get('head-controller')
    eyes = rig.pose.bones.get('Eye-Track-Master')
    if not control or not eyes or not control.custom_shape or not eyes.custom_shape:
        return
    transform = control.custom_shape_transform or control
    # Match Genshin proportion (~24% of eye tracker width) and tuck right below center.
    eye_verts = eyes.custom_shape.data.vertices
    eye_scale_x = eyes.custom_shape_scale_xyz.x * (eyes.bone.length if eyes.use_custom_shape_bone_size else 1.0)
    eye_scale_y = eyes.custom_shape_scale_xyz.y * (eyes.bone.length if eyes.use_custom_shape_bone_size else 1.0)
    eye_width = (max(v.co.x for v in eye_verts) - min(v.co.x for v in eye_verts)) * eye_scale_x
    ctrl_verts = control.custom_shape.data.vertices
    ctrl_raw_width = max(v.co.x for v in ctrl_verts) - min(v.co.x for v in ctrl_verts)
    if eye_width > 0 and ctrl_raw_width > 0:
        target_scale = (eye_width * 0.21) / ctrl_raw_width
        if control.use_custom_shape_bone_size and control.bone.length > 0:
            target_scale /= control.bone.length
        control.custom_shape_scale_xyz = (target_scale, target_scale, target_scale)

    # Bone.y_axis is relative to the parent; use the armature-space matrix.
    up = eyes.bone.matrix_local.to_3x3().col[1].normalized()
    eye_bottom = min(v.co.y for v in eye_verts) * eye_scale_y
    ctrl_scale_y = control.custom_shape_scale_xyz.y * (control.bone.length if control.use_custom_shape_bone_size else 1.0)
    ctrl_mid = 0.5 * (max(v.co.y for v in ctrl_verts) + min(v.co.y for v in ctrl_verts)) * ctrl_scale_y
    target = eyes.bone.head_local + up * (eye_bottom - ctrl_mid)
    inverse = transform.bone.matrix_local.to_3x3().normalized().inverted()
    control.custom_shape_translation = inverse @ (target - transform.bone.head_local)
