"""Connect optional Genshin and multi-game wrist/forearm twist bones to the final hand pose."""

import bpy


def _find_bone_by_candidates(collection, candidates):
    for name in candidates:
        b = collection.get(name)
        if b is not None:
            return b
    return None


def _apply_local_y_twist_constraint(pose_bone, rig, target_name, constraint_name, influence):
    constraint = pose_bone.constraints.get(constraint_name)
    if constraint is None:
        constraint = pose_bone.constraints.new('COPY_ROTATION')
        constraint.name = constraint_name
    constraint.target = rig
    constraint.subtarget = target_name
    constraint.owner_space = 'LOCAL'
    constraint.target_space = 'LOCAL'
    constraint.euler_order = 'AUTO'
    constraint.use_x = False
    constraint.use_y = True
    constraint.use_z = False
    constraint.invert_x = False
    constraint.invert_y = False
    constraint.invert_z = False
    constraint.mix_mode = 'REPLACE'
    constraint.influence = influence


def _apply_swing_twist_y_driver(pose_bone, rig, target_name, influence=1.0, legacy_constraint_names=()):
    """Drive pose_bone local Y rotation via quaternion SWING_TWIST_Y from target_name.

    Uses a native SUM driver + GENERATOR modifier (no Python expression) so it has
    zero Euler gimbal flip up to +-180 deg even under combined X/Z wrist bends and
    works when Blender opens files with Python scripts disabled.
    """
    for cname in legacy_constraint_names:
        old_c = pose_bone.constraints.get(cname)
        if old_c is not None:
            pose_bone.constraints.remove(old_c)

    pose_bone.rotation_mode = 'XYZ'
    pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    try:
        pose_bone.driver_remove('rotation_euler', 1)
    except Exception:
        pass

    fc = pose_bone.driver_add('rotation_euler', 1)
    drv = fc.driver
    drv.type = 'SUM'
    var = drv.variables.new()
    var.name = 'twist_y'
    var.type = 'TRANSFORMS'
    tgt = var.targets[0]
    tgt.id = rig
    tgt.bone_target = target_name
    tgt.transform_type = 'ROT_Y'
    tgt.rotation_mode = 'SWING_TWIST_Y'
    tgt.transform_space = 'LOCAL_SPACE'

    for m in list(fc.modifiers):
        fc.modifiers.remove(m)
    if abs(influence - 1.0) > 1e-6:
        mod = fc.modifiers.new('GENERATOR')
        mod.mode = 'POLYNOMIAL'
        mod.poly_order = 1
        mod.coefficients = (0.0, float(influence))


def setup_forearm_twist_chain(rig, side_specs, constraint_prefix='Wrist Twist', use_org_parent=False):
    """Align forearm/wrist twist bone +Y axes along the forearm, reparent under DEF/ORG-forearm,
    and drive local Y via SWING_TWIST_Y from ORG-hand.{side} with progressive influence.

    `side_specs`: callable(side: 'L'|'R') -> iterable of (candidate_bone_names, influence).
    """
    if rig is None or rig.type != 'ARMATURE':
        return 0

    context = bpy.context
    prev_active = context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else 'OBJECT'
    try:
        if prev_active and prev_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    context.view_layer.objects.active = rig
    rig.select_set(True)

    matched_by_side = {}
    bpy.ops.object.mode_set(mode='EDIT')
    eb = rig.data.edit_bones
    for side in ('L', 'R'):
        if use_org_parent:
            ref_eb = eb.get(f'ORG-forearm.{side}') or eb.get(f'DEF-forearm.{side}')
        else:
            ref_eb = eb.get(f'DEF-forearm.{side}') or eb.get(f'ORG-forearm.{side}')
        if ref_eb is None or ref_eb.length <= 1e-6:
            continue
        forearm_dir = (ref_eb.tail - ref_eb.head).normalized()
        matched = []
        for candidates, influence in side_specs(side):
            twist_eb = _find_bone_by_candidates(eb, candidates)
            if twist_eb is None:
                continue
            twist_eb.tail = twist_eb.head + forearm_dir * max(twist_eb.length, 0.02)
            twist_eb.use_connect = False
            twist_eb.parent = ref_eb
            matched.append((twist_eb.name, influence))
        if matched:
            matched_by_side[side] = matched

    bpy.ops.object.mode_set(mode='POSE')
    configured = 0
    for side, items in matched_by_side.items():
        hand = rig.pose.bones.get(f'ORG-hand.{side}')
        if hand is None:
            continue
        for idx, (bname, influence) in enumerate(items, 1):
            pb = rig.pose.bones.get(bname)
            if pb is None:
                continue
            cname = f'{constraint_prefix} {idx}' if len(items) > 1 else constraint_prefix
            _apply_swing_twist_y_driver(
                pb,
                rig,
                hand.name,
                influence=influence,
                legacy_constraint_names=(cname, constraint_prefix),
            )
            configured += 1

    try:
        bpy.ops.object.mode_set(mode='OBJECT')
        if prev_active and prev_active.name in bpy.data.objects:
            context.view_layer.objects.active = prev_active
            if prev_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode=prev_mode)
    except Exception:
        pass

    return configured


def setup_sp_wrist_twist(rig):
    """Connect Silver Palace wrist_correctiveRoot and lowerarm_twist_01 to ORG-hand SWING_TWIST_Y."""
    return setup_forearm_twist_chain(
        rig,
        lambda side: (
            ((f'wrist_correctiveRoot_{side.lower()}', f'wrist_correctiveRoot.{side}', f'wrist_correctiveRoot_{side}'), 1.0),
            ((f'lowerarm_twist_01_{side.lower()}', f'lowerarm_twist_01.{side}', f'lowerarm_twist_01_{side}'), 0.5),
        ),
        constraint_prefix='Silver Palace Wrist Twist',
        use_org_parent=True,
    )


def setup_nte_wrist_twist(rig):
    """Connect NTE Bone-{L/R}-ForeArm-Twist and Twist1 to ORG-hand local Y twist."""
    return setup_forearm_twist_chain(
        rig,
        lambda side: (
            ((f'Bone-{side}-ForeArm-Twist', f'Bone_{side}_ForeArm_Twist'), 0.25),
            ((f'Bone-{side}-ForeArm-Twist1', f'Bone_{side}_ForeArm_Twist1'), 0.75),
        ),
        constraint_prefix='NTE Forearm Twist',
    )


def setup_zzz_wrist_twist(rig):
    """Connect ZZZ Bdy_{L/R}_ForeTwist (legacy) or Skn_{L/R}_ForeArm_Twist01..03 (modern) to ORG-hand local Y."""
    return setup_forearm_twist_chain(
        rig,
        lambda side: (
            ((f'Bdy_{side}_ForeTwist', f'Bdy_ForeTwist.{side}'), 0.5),
            ((f'Skn_{side}_ForeArm_Twist01', f'Skn_ForeArm_Twist01.{side}'), 0.20),
            ((f'Skn_{side}_ForeArm_Twist02', f'Skn_ForeArm_Twist02.{side}'), 0.50),
            ((f'Skn_{side}_ForeArm_Twist03', f'Skn_ForeArm_Twist03.{side}'), 0.80),
        ),
        constraint_prefix='ZZZ Forearm Twist',
    )


def setup_pgr_wrist_twist(rig):
    """Connect PGR Bip001{L/R}ForeTwist / Twist1 / Twist2 to ORG-hand local Y twist."""
    return setup_forearm_twist_chain(
        rig,
        lambda side: (
            ((f'Bip001{side}ForeTwist', f'Bip001_{side}_ForeTwist', f'Bip001ForeTwist.{side}'), 0.25),
            ((f'Bip001{side}ForeTwist1', f'Bip001_{side}_ForeTwist1', f'Bip001ForeTwist1.{side}'), 0.55),
            ((f'Bip001{side}ForeTwist2', f'Bip001_{side}_ForeTwist2', f'Bip001ForeTwist2.{side}'), 0.85),
        ),
        constraint_prefix='PGR Forearm Twist',
    )


def setup_ake_wrist_twist(rig):
    """Connect AKE (Endfield) Bip001__ForeTwist.{L/R} and ForeTwist1.{L/R} to ORG-hand local Y twist."""
    return setup_forearm_twist_chain(
        rig,
        lambda side: (
            ((f'Bip001__ForeTwist.{side}', f'Bip001_{side}_ForeTwist', f'Bip001_ForeTwist.{side}'), 0.33),
            ((f'Bip001__ForeTwist1.{side}', f'Bip001_{side}_ForeTwist1', f'Bip001_ForeTwist1.{side}'), 0.70),
        ),
        constraint_prefix='AKE Forearm Twist',
    )


def setup_wrist_twist(rig):
    """Copy local Y from the original hand, following the Genshin wrist setup."""
    if rig is None or rig.type != 'ARMATURE':
        return

    for side in ('L', 'R'):
        hand = rig.pose.bones.get(f'ORG-hand.{side}')
        if hand is None:
            continue
        # Original FBX name and Blender's side-suffix spelling.
        for name in (f'Bone_ForearmTwist01_{side}', f'Bone_ForearmTwist01.{side}'):
            twist = rig.pose.bones.get(name)
            if twist is None:
                continue
            _apply_local_y_twist_constraint(twist, rig, hand.name, 'Genshin Wrist Twist', 1.0)
