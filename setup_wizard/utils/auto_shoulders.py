"""Genshin-style automatic shoulder tracking for humanoid Rigify rigs."""
import bpy
from mathutils import Matrix, Vector

AUTO_SHOULDER_BONES = (
    'shoulder_driver.L', 'shoulder_driver.R',
    'MCH-shoulder_follow.L', 'MCH-shoulder_follow.R',
    'MCH-shoulder_hand.L', 'MCH-shoulder_hand.R',
)

_SHOULDER_PARENT_NAMES = frozenset({
    'DEF-shoulder.L', 'DEF-shoulder.R',
    'ORG-shoulder.L', 'ORG-shoulder.R',
})
_CLOAK_BONE_KEYWORDS = ('cloak', 'cape', 'mantle', 'coat', 'cloth')
_CLOAK_CHILD_KEYWORDS = ('cloak', 'cape', 'mantle', 'coat', 'cloth', 'collar', 'sleeve')


def reparent_shoulder_cloak_bones_to_chest(edit_bones):
    """Reparent draped cape/cloak/coat root bones from shoulder/clavicle to chest.

    With Auto-Shoulder enabled, ``DEF-shoulder.L/R`` rotates automatically when
    ``hand_ik.L/R`` moves. Long capes/cloaks/coats parented under the clavicle
    (e.g. Pantalone's ``Bone_ClavicleA01_L/R`` coat or Valeriy's ``Bone_CloakA01_R``)
    would otherwise swing widely with IK hand movement. Pauldrons/armour pads
    (``Bone_Armour*``, ``Bone_Shoulder*``) are intentionally left on the shoulder.
    """
    chest = (
        edit_bones.get('DEF-spine.003')
        or edit_bones.get('DEF-spine.002')
        or edit_bones.get('ORG-spine.003')
        or edit_bones.get('ORG-Spine2')
    )
    if chest is None:
        return []
    reparented = []
    for eb in edit_bones:
        parent = eb.parent
        if parent is None or parent.name not in _SHOULDER_PARENT_NAMES:
            continue
        name_low = eb.name.lower()
        if name_low.startswith(('def-', 'org-', 'mch-', 'vis_', 'upper_arm', 'shoulder')):
            continue
        is_cloak = any(k in name_low for k in _CLOAK_BONE_KEYWORDS)
        if not is_cloak and 'clavicle' in name_low:
            is_cloak = any(
                any(ck in child.name.lower() for ck in _CLOAK_CHILD_KEYWORDS)
                for child in eb.children
            )
        if is_cloak:
            eb.use_connect = False
            eb.parent = chest
            reparented.append(eb.name)
    return reparented


def assign_auto_shoulders_to_other(rig):
    if rig is None or rig.type != 'ARMATURE' or not getattr(rig, 'data', None):
        return
    arm_data = rig.data
    orig_mode = None
    if bpy.context.object == rig and bpy.context.object.mode == 'EDIT':
        orig_mode = 'EDIT'
        bpy.ops.object.mode_set(mode='OBJECT')
    try:
        # Blender 4.0+ bone collections: move all auto shoulder bones to 'Other'
        if hasattr(arm_data, 'collections'):
            other_coll = arm_data.collections.get('Other') or arm_data.collections.get('Others')
            if not other_coll:
                other_coll = arm_data.collections.new('Other')
                other_coll.is_visible = False
            for bone_name in AUTO_SHOULDER_BONES:
                bone = arm_data.bones.get(bone_name)
                if not bone:
                    continue
                other_coll.assign(bone)
                for c in list(bone.collections):
                    if c != other_coll:
                        try:
                            c.unassign(bone)
                        except Exception:
                            pass
        # Blender 3.6 / legacy layers fallback (layer 25 is 'Other')
        for bone_name in AUTO_SHOULDER_BONES:
            bone = arm_data.bones.get(bone_name)
            if not bone:
                continue
            bone.hide = True
            if hasattr(bone, 'layers'):
                try:
                    for idx in range(32):
                        bone.layers[idx] = (idx == 25)
                except Exception:
                    pass
    finally:
        if orig_mode:
            bpy.ops.object.mode_set(mode=orig_mode)


def has_auto_shoulders(rig):
    if rig is None or rig.type != 'ARMATURE' or rig.pose is None:
        return False
    plate = rig.pose.bones.get('plate-settings')
    if plate is None or 'Toggle Shoulder Constraints' not in plate:
        return False
    for side in ('L', 'R'):
        shoulder = rig.pose.bones.get('shoulder.' + side)
        follow = rig.pose.bones.get('MCH-shoulder_follow.' + side)
        driver = rig.pose.bones.get('shoulder_driver.' + side)
        if not shoulder or not follow or not driver or shoulder.parent != follow:
            return False
        if not any(c.type == 'DAMPED_TRACK' and c.target == rig and c.subtarget == driver.name
                   for c in follow.constraints):
            return False
        if not any(c.type == 'COPY_LOCATION' and c.target == rig and c.subtarget in {
                'hand-ik-' + side, 'hand_ik.' + side, 'MCH-shoulder_hand.' + side}
                   for c in driver.constraints):
            return False
    return True


def auto_shoulders_ui_splice():
    return {
        'divider': 'num_rig_separators[0] += 1',
        'text': '\n        if is_selected({"plate-settings"}):\n            layout.prop(pose_bones["plate-settings"], \'["Toggle Shoulder Constraints"]\', text="Auto Shoulder Constraints", slider=True)',
    }


def setup_auto_shoulders(rig):
    if rig is None or rig.type != 'ARMATURE' or rig.pose is None:
        return False
    # Keep working Genshin/NPC and previously generated rigs intact.
    if has_auto_shoulders(rig):
        assign_auto_shoulders_to_other(rig)
        return True
    plate = rig.pose.bones.get('plate-settings')
    if plate is None:
        return False
    required = ['shoulder.' + side for side in ('L', 'R')]
    hands = {side: next((name for name in ('hand-ik-' + side, 'hand_ik.' + side)
                         if name in rig.data.bones), None) for side in ('L', 'R')}
    chest = next((name for name in ('ORG-spine.003', 'chest', 'spine_fk.003', 'ORG-Spine2', 'DEF-spine.003')
                  if name in rig.data.bones), None)
    if chest is None or not all(hands.values()) or not all(name in rig.data.bones for name in required):
        return False
    previous_active = bpy.context.view_layer.objects.active
    previous_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    previous_selected = list(bpy.context.selected_objects)
    previous_hidden = rig.hide_get()
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    rig.hide_set(False)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    bones = rig.data.edit_bones
    for side in ('L', 'R'):
        shoulder = bones['shoulder.' + side]
        hand = bones[hands[side]]
        # Preserve each game's rest hierarchy (WuWa uses ORG-Spine2).
        parent = shoulder.parent
        if parent and parent.name == 'MCH-shoulder_follow.' + side:
            parent = parent.parent
        parent = parent or bones[chest]
        direction = shoulder.tail - shoulder.head
        if abs(direction.x) > 1e-6:
            position = shoulder.head + direction * ((hand.head.x - shoulder.head.x) / direction.x)
        else:
            position = shoulder.head + direction.normalized() * max((hand.head - shoulder.head).length, shoulder.length)
        driver_name, follow_name = 'shoulder_driver.' + side, 'MCH-shoulder_follow.' + side
        driver = bones.get(driver_name) or bones.new(driver_name)
        driver.head, driver.tail = position, position + Vector((0, .1, 0))
        driver.parent = parent
        driver.use_connect = driver.use_deform = False
        motion_name = 'MCH-shoulder_hand.' + side
        motion = bones.get(motion_name) or bones.new(motion_name)
        motion.head, motion.tail, motion.roll = driver.head.copy(), driver.tail.copy(), driver.roll
        motion.parent = parent
        motion.use_connect = motion.use_deform = False
        follow = bones.get(follow_name) or bones.new(follow_name)
        follow.head, follow.tail, follow.roll = shoulder.head.copy(), shoulder.tail.copy(), shoulder.roll
        follow.parent = parent
        follow.use_connect = follow.use_deform = False
        shoulder.use_connect = False
        shoulder.parent = follow
    reparent_shoulder_cloak_bones_to_chest(bones)
    bpy.ops.object.mode_set(mode='OBJECT')
    if 'Toggle Shoulder Constraints' not in plate:
        plate['Toggle Shoulder Constraints'] = 1.0
    plate.id_properties_ui('Toggle Shoulder Constraints').update(
        min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=1.0,
        description='Automatic shoulder follow, matching the Genshin rig')
    for side in ('L', 'R'):
        follow = rig.pose.bones['MCH-shoulder_follow.' + side]
        driver = rig.pose.bones['shoulder_driver.' + side]
        motion = rig.pose.bones['MCH-shoulder_hand.' + side]
        # Rigify's hand-parent switch references the shoulder even when that
        # parent is not selected. Reading the evaluated hand with a constraint
        # would therefore create a cycle. Read only its authored translation
        # channels, rotating them into the independent mechanism's rest axes.
        # When use_local_location is False (Rigify hand_ik default), Blender
        # interprets pose_bone.location in the parent bone's rest axes (or
        # armature space if unparented), not the hand bone's own matrix_local.
        hand_bone = rig.data.bones[hands[side]]
        if hand_bone.use_local_location:
            hand_axes = hand_bone.matrix_local.to_3x3()
        elif hand_bone.parent is not None:
            hand_axes = hand_bone.parent.matrix_local.to_3x3()
        else:
            hand_axes = Matrix.Identity(3)
        axes = motion.bone.matrix_local.to_3x3().inverted() @ hand_axes
        for axis in range(3):
            translation = motion.driver_add('location', axis).driver
            translation.type = 'SCRIPTED'
            for variable in list(translation.variables):
                translation.variables.remove(variable)
            for component, name in enumerate(('x', 'y', 'z')):
                variable = translation.variables.new()
                variable.name, variable.type = name, 'SINGLE_PROP'
                variable.targets[0].id = rig
                variable.targets[0].data_path = f'pose.bones["{hands[side]}"].location[{component}]'
            translation.expression = ' + '.join(f'{axes[axis][component]:.9g} * {name}'
                                                for component, name in enumerate(('x', 'y', 'z')))
        track = follow.constraints.get('Auto Shoulder') or follow.constraints.new('DAMPED_TRACK')
        track.name = 'Auto Shoulder'
        track.target, track.subtarget = rig, driver.name
        track.track_axis = 'TRACK_Y'
        location = driver.constraints.get('Auto Shoulder Hand') or driver.constraints.new('COPY_LOCATION')
        location.name = 'Auto Shoulder Hand'
        location.target, location.subtarget = rig, motion.name
        location.target_space, location.owner_space = 'LOCAL_OWNER_ORIENT', 'LOCAL'
        influence = track.driver_add('influence').driver
        influence.type = 'SCRIPTED'
        for variable in list(influence.variables):
            influence.variables.remove(variable)
        variable = influence.variables.new()
        variable.name, variable.type = 'bone', 'SINGLE_PROP'
        variable.targets[0].id = rig
        variable.targets[0].data_path = 'pose.bones["plate-settings"]["Toggle Shoulder Constraints"]'
        influence.expression = 'bone * 0.4'
        follow.bone.hide = driver.bone.hide = motion.bone.hide = True
    assign_auto_shoulders_to_other(rig)
    rig.update_tag()
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    for obj in previous_selected:
        obj.select_set(True)
    rig.hide_set(previous_hidden)
    bpy.context.view_layer.objects.active = previous_active
    if previous_active and previous_mode in {'POSE', 'EDIT'}:
        bpy.ops.object.mode_set(mode=previous_mode)
    return True
