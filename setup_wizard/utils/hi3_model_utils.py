"""Visibility rules for auxiliary HI3 meshes."""


def eye_bone_deforms_mesh(armature, bone_name):
    """An eye joint is useful for tracking only if it skins this character."""
    bone = armature.data.bones.get(bone_name) if bone_name else None
    if bone is None:
        return False
    names = {b.name for b in [bone, *bone.children_recursive] if b.use_deform}
    for obj in armature.users_scene[0].objects if armature.users_scene else []:
        if obj.type != 'MESH' or not any(
            mod.type == 'ARMATURE' and mod.object == armature for mod in obj.modifiers
        ):
            continue
        indices = {vg.index for vg in obj.vertex_groups if vg.name in names}
        if indices and any(g.group in indices and g.weight > 0
                           for vertex in obj.data.vertices for g in vertex.groups):
            return True
    return False

def nudge_hi3_eye_mouth_layers(objects, forward_offset=0.0015):
    """Nudge separate HI3 2D eye/mouth overlay meshes slightly forward (-Y) to avoid face occlusion."""
    import re
    from mathutils import Vector

    moved = []
    target_names = {'eyel', 'eyer', 'mouth'}
    for obj in objects:
        if obj.type != 'MESH' or not obj.data or not obj.data.vertices:
            continue
        base_name = re.sub(r'\.\d+$', '', obj.name)
        clean_name = re.sub(r'[^a-z0-9]', '', base_name.lower())
        if clean_name not in target_names:
            continue
        # Convert world-space -Y offset into mesh local space
        local_delta = obj.matrix_world.to_3x3().inverted_safe() @ Vector((0.0, -forward_offset, 0.0))
        for vertex in obj.data.vertices:
            vertex.co += local_delta
        obj.data.update()
        moved.append(obj.name)
    return moved


def hide_hi3_body_shadow_meshes(objects):
    hidden = []
    for obj in objects:
        if obj.type != 'MESH':
            continue
        name = ''.join(c for c in obj.name.lower() if c.isalnum())
        if not (name.startswith('bodyshadow') or name.startswith('lod')):
            continue
        obj.hide_render = True
        obj.hide_viewport = True
        obj.hide_set(True)
        hidden.append(obj.name)
    return hidden


def align_hi3_skeleton_to_body(armature, objects):
    """Realign Bip001 humanoid bones to Body when an FBX exports Bip001 in an LOD pose (e.g. Seele)."""
    import bpy
    from mathutils import Vector

    if not armature or armature.type != 'ARMATURE':
        return False

    has_lod = any(
        o.type == 'MESH' and ''.join(c for c in o.name.lower() if c.isalnum()).startswith('lod')
        for o in objects
    )
    body = next((o for o in objects if o.type == 'MESH' and o.name.lower().startswith('body') and 'shadow' not in o.name.lower()), None)
    if not (has_lod and body and body.data and body.data.vertices):
        return False

    bpy.context.view_layer.update()
    mw = armature.matrix_world
    mw_inv = mw.inverted_safe()

    def _body_pos_for_bone(bone_name, bone_head_w):
        vg = body.vertex_groups.get(bone_name)
        if not vg:
            return None
        pts = [
            body.matrix_world @ v.co
            for v in body.data.vertices
            if any(g.group == vg.index and g.weight > 0.25 for g in v.groups)
        ]
        if not pts:
            return None
        pts_sorted = sorted(pts, key=lambda p: abs(p.z - bone_head_w.z) + 0.5 * abs(p.x - bone_head_w.x))
        top_k = pts_sorted[:max(8, len(pts_sorted) // 4)]
        return Vector((
            sum(p.x for p in top_k) / len(top_k),
            sum(p.y for p in top_k) / len(top_k),
            sum(p.z for p in top_k) / len(top_k),
        ))

    def _body_avg_for_bone(bone_name):
        vg = body.vertex_groups.get(bone_name)
        if not vg:
            return None
        pts = [
            body.matrix_world @ v.co
            for v in body.data.vertices
            if any(g.group == vg.index and g.weight > 0.3 for g in v.groups)
        ]
        if not pts:
            return None
        return sum(pts, Vector()) / len(pts)

    check_bone = armature.data.bones.get('Bip001 L Foot') or armature.data.bones.get('Bip001 R Foot')
    if not check_bone:
        return False
    check_head = mw @ check_bone.head_local
    check_body_pos = _body_pos_for_bone(check_bone.name, check_head)
    if check_body_pos is None or abs(check_body_pos.y - check_head.y) <= 0.15:
        return False

    humanoid_names = [
        'Bip001 Pelvis', 'Bip001 Spine', 'Bip001 Spine1', 'Bip001 Spine2',
        'Bip001 Neck', 'Bip001 Head',
        'Bip001 L Clavicle', 'Bip001 L UpperArm', 'Bip001 L Forearm', 'Bip001 L Hand',
        'Bip001 R Clavicle', 'Bip001 R UpperArm', 'Bip001 R Forearm', 'Bip001 R Hand',
        'Bip001 L Thigh', 'Bip001 L Calf', 'Bip001 L Foot', 'Bip001 L Toe0',
        'Bip001 R Thigh', 'Bip001 R Calf', 'Bip001 R Foot', 'Bip001 R Toe0',
    ]

    def _body_ankle_pos(side):
        for vg_name in (f'Bone {side} Calf Twist1', f'Bone {side} Calf Twist', f'Bip001 {side} Calf'):
            vg = body.vertex_groups.get(vg_name)
            if not vg:
                continue
            pts = [
                body.matrix_world @ v.co
                for v in body.data.vertices
                if any(g.group == vg.index and g.weight > 0.25 for g in v.groups)
            ]
            if pts:
                low = sorted(pts, key=lambda p: p.z)[:max(8, min(16, len(pts) // 4))]
                return sum(low, Vector()) / len(low)
        return None

    def _body_shared_pos(vg_a_name, vg_b_name):
        va = body.vertex_groups.get(vg_a_name)
        vb = body.vertex_groups.get(vg_b_name)
        if not (va and vb):
            return None
        pts = []
        for v in body.data.vertices:
            wa = wb = 0.0
            for g in v.groups:
                if g.group == va.index:
                    wa = g.weight
                elif g.group == vb.index:
                    wb = g.weight
            if wa > 0.15 and wb > 0.15:
                pts.append(body.matrix_world @ v.co)
        return sum(pts, Vector()) / len(pts) if pts else None

    delta_map = {}
    for bn in humanoid_names:
        b = armature.data.bones.get(bn)
        if not b:
            continue
        bh = mw @ b.head_local
        bp = None
        if bn in ('Bip001 L Foot', 'Bip001 R Foot'):
            bp = _body_ankle_pos('L' if ' L ' in bn else 'R')
        elif bn in ('Bip001 L Toe0', 'Bip001 R Toe0'):
            side = 'L' if ' L ' in bn else 'R'
            bp = _body_shared_pos(f'Bip001 {side} Foot', bn)
        if bp is None:
            bp = _body_pos_for_bone(bn, bh)
        if bp is not None:
            dz = (bp.z - bh.z) if bn in ('Bip001 L Hand', 'Bip001 R Hand', 'Bip001 L Foot', 'Bip001 R Foot', 'Bip001 L Toe0', 'Bip001 R Toe0') else 0.0
            delta_map[bn] = Vector((0.0, bp.y - bh.y, dz))

    if 'Bip001 Pelvis' not in delta_map:
        pelvis_refs = [delta_map[n] for n in ('Bip001 L Thigh', 'Bip001 R Thigh', 'Bip001 Spine') if n in delta_map]
        if pelvis_refs:
            delta_map['Bip001 Pelvis'] = sum(pelvis_refs, Vector()) / len(pelvis_refs)

    if not delta_map:
        return False

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.objects.active = armature
        armature.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        eb = armature.data.edit_bones

        for b in eb:
            if b.name in delta_map:
                continue
            bl = b.name.lower()
            if any(k in bl for k in ('twist', 'knee', 'elbow', 'hips')) and b.parent and b.parent.name in delta_map:
                delta_map[b.name] = delta_map[b.parent.name].copy()

        for bn, d in delta_map.items():
            b = eb.get(bn)
            if not b:
                continue
            hw = mw @ b.head + d
            tw = mw @ b.tail + d
            b.head = mw_inv @ hw
            b.tail = mw_inv @ tw

        # Align each finger chain cleanly to Body's finger centers (base -> tip)
        # while keeping each chain collinear and preserving authored roll.
        for side in ('L', 'R'):
            hand_d = delta_map.get(f'Bip001 {side} Hand', Vector())
            for f_idx in ('1', '2', '3', '4', '5'):
                b0 = eb.get(f'Bip001 {side} Finger{f_idx}')
                b1 = eb.get(f'Bip001 {side} Finger{f_idx}1')
                b2 = eb.get(f'Bip001 {side} Finger{f_idx}2')
                if not b0:
                    continue
                chain = [b for b in (b0, b1, b2) if b is not None]
                c_base = _body_avg_for_bone(b0.name)
                c_tip = _body_avg_for_bone(chain[-1].name)
                if c_base is not None and c_tip is not None and len(chain) >= 2 and (c_tip - c_base).length > 1e-4:
                    direction = (c_tip - c_base).normalized()
                    l0 = (mw @ b0.tail - mw @ b0.head).length
                    cur_w = c_base - direction * (l0 * 0.5)
                    for fb in chain:
                        seg_len = (mw @ fb.tail - mw @ fb.head).length
                        orig_roll = fb.roll
                        fb.head = mw_inv @ cur_w
                        cur_w = cur_w + direction * seg_len
                        fb.tail = mw_inv @ cur_w
                        if f_idx == '5':
                            fb.roll = orig_roll
                        else:
                            # Align +Z toward the palm so Rigify scale < 1 curls fingers inward
                            palm_w = Vector((-0.7 if side == 'L' else 0.7, 0.0, -0.7))
                            fb.align_roll(mw_inv.to_3x3() @ palm_w)
                else:
                    for fb in chain:
                        hw = mw @ fb.head + hand_d
                        tw = mw @ fb.tail + hand_d
                        fb.head = mw_inv @ hw
                        fb.tail = mw_inv @ tw

        # Reconnect chain tails to child heads
        chain_links = [
            ('Bip001 L UpperArm', 'Bip001 L Forearm'),
            ('Bip001 L Forearm', 'Bip001 L Hand'),
            ('Bip001 R UpperArm', 'Bip001 R Forearm'),
            ('Bip001 R Forearm', 'Bip001 R Hand'),
            ('Bip001 L Thigh', 'Bip001 L Calf'),
            ('Bip001 L Calf', 'Bip001 L Foot'),
            ('Bip001 L Foot', 'Bip001 L Toe0'),
            ('Bip001 R Thigh', 'Bip001 R Calf'),
            ('Bip001 R Calf', 'Bip001 R Foot'),
            ('Bip001 R Foot', 'Bip001 R Toe0'),
        ]
        for p_name, c_name in chain_links:
            pb, cb = eb.get(p_name), eb.get(c_name)
            if pb and cb:
                pb.tail = cb.head.copy()

        bpy.ops.object.mode_set(mode='OBJECT')
        print(f"[HI3 IMPORT] Aligned {len(delta_map)} Bip001 bones + fingers to Body mesh on {armature.name}")
        return True
    finally:
        try:
            if bpy.context.object and bpy.context.object.mode != orig_mode:
                bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


def ground_hi3_character_to_floor(armature, objects):
    """Lift HI3 characters exported centered around the pelvis up so their feet rest on Z=0."""
    import bpy
    from mathutils import Matrix, Vector

    if not armature or armature.type != 'ARMATURE':
        return 0.0

    bpy.context.view_layer.update()
    mw = armature.matrix_world
    foot_names = (
        'Bip001 L Toe0', 'Bip001 R Toe0', 'Toes_L', 'Toes_R',
        'Bip001 L Foot', 'Bip001 R Foot', 'Ankle_L', 'Ankle_R',
    )
    foot_zs = [
        (mw @ armature.data.bones[name].head_local).z
        for name in foot_names
        if name in armature.data.bones
    ]
    if not foot_zs or min(foot_zs) >= -0.2:
        return 0.0

    arm_meshes = [
        o for o in objects
        if o.type == 'MESH' and o.data and o.data.vertices
        and (o.parent == armature or o.find_armature() == armature)
    ]
    body_meshes = [o for o in arm_meshes if o.name.lower().startswith('body') and 'shadow' not in o.name.lower()]
    ref_meshes = body_meshes or arm_meshes
    if ref_meshes:
        min_z = min(
            (o.matrix_world @ v.co).z
            for o in ref_meshes
            for v in o.data.vertices
        )
    else:
        min_z = min(foot_zs)

    if min_z >= -0.05:
        return 0.0

    z_offset = -min_z
    world_delta = Vector((0.0, 0.0, z_offset))
    local_delta = mw.to_3x3().inverted_safe() @ world_delta
    armature.data.transform(Matrix.Translation(local_delta))

    # Transform mesh vertices directly (preserving shape keys and keeping
    # object locations intact so rig_character's transform_apply / reparenting
    # never turns a local +Y location offset into a backward +Y shift).
    mesh_targets = set(arm_meshes)
    stack = list(armature.children)
    while stack:
        cur = stack.pop()
        if cur.type == 'MESH' and cur.data and cur.data.vertices:
            mesh_targets.add(cur)
        stack.extend(cur.children)

    for mesh_obj in mesh_targets:
        if mesh_obj.data.users > 1:
            mesh_obj.data = mesh_obj.data.copy()
        mesh_delta = mesh_obj.matrix_world.to_3x3().inverted_safe() @ world_delta
        mesh_obj.data.transform(Matrix.Translation(mesh_delta), shape_keys=True)
        mesh_obj.data.update()

    bpy.context.view_layer.update()
    print(f"[HI3 IMPORT] Grounded {armature.name} to floor by +{z_offset:.4f}m")
    return z_offset
