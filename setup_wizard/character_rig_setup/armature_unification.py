# Authors: paoloesan
# Setup Wizard Integration
# Module to unify multi-branch duplicated armatures (e.g. models exported with separate
# sub-model skeleton hierarchies in the same FBX like Stelle in Honkai: Star Rail).

import re
import bpy


def prune_unskinned_duplicate_pelvis_subtree(armature_obj):
    """Remove a completely unskinned duplicate Bip001 Pelvis subtree (e.g. Cecilia)
    and strip leftover '.001' suffixes from the surviving skinned subtree.

    Must run before unify_multi_branch_armature() merges Bip001 Pelvis.001 into
    an unskinned ghost Bip001 Pelvis, which would otherwise leave ghost limb/weapon
    bones claiming the unsuffixed names (Bip001 L Thigh/Calf/Foot/Hand, Ctr_Wp_*).
    """
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False
    if armature_obj.name not in bpy.context.view_layer.objects:
        return False

    arm = armature_obj.data
    if any(b.name.startswith(("DEF-", "MCH-", "ORG-", "WGT-")) for b in arm.bones):
        return False

    pelvis_a = arm.bones.get("Bip001 Pelvis")
    pelvis_b = arm.bones.get("Bip001 Pelvis.001")
    if not (pelvis_a and pelvis_b):
        return False

    skinned_meshes = [
        o for o in bpy.data.objects
        if o.type == 'MESH' and (
            o.parent == armature_obj
            or any(m.type == 'ARMATURE' and m.object == armature_obj for m in o.modifiers)
        )
    ]
    used_vgs = {vg.name for m in skinned_meshes for vg in m.vertex_groups}
    used_parent_bones = {
        o.parent_bone for o in bpy.data.objects
        if o.parent == armature_obj and o.parent_bone
    }
    used_bones = used_vgs | used_parent_bones

    def _collect_subtree(root_bone):
        out = []
        stack = [root_bone]
        while stack:
            cur = stack.pop()
            out.append(cur.name)
            stack.extend(cur.children)
        return out

    sub_a = _collect_subtree(pelvis_a)
    sub_b = _collect_subtree(pelvis_b)
    used_a = sum(1 for n in sub_a if n in used_bones)
    used_b = sum(1 for n in sub_b if n in used_bones)

    dead_subtree = None
    live_subtree = None
    if used_a == 0 and used_b > 0:
        dead_subtree, live_subtree = sub_a, sub_b
    elif used_b == 0 and used_a > 0:
        dead_subtree, live_subtree = sub_b, sub_a
    else:
        return False

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    bpy.context.view_layer.objects.active = armature_obj
    armature_obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    ebones = arm.edit_bones
    for bn in dead_subtree:
        eb = ebones.get(bn)
        if eb:
            ebones.remove(eb)
    bpy.ops.object.mode_set(mode='POSE')
    for bn in live_subtree:
        if bn.endswith(".001"):
            clean = bn[:-4]
            pb = armature_obj.pose.bones.get(bn)
            if pb and clean not in arm.bones:
                pb.name = clean
    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
    except Exception:
        pass
    print(f"[ARMATURE UNIFY] Pruned unskinned duplicate Pelvis subtree ({len(dead_subtree)} bones)")
    return True


def unify_multi_branch_armature(armature_obj):
    """
    Detects and unifies multi-branch armatures resulting from FBX models exported with
    multiple sub-model skeletons (e.g. Stelle in HSR), where duplicate bones are imported
    with .001, .002 suffixes across separate roots (Face, Body, Hair, Weapon, Face_Mask).

    1. Re-parents all non-duplicate children from duplicate bones to canonical base bones.
    2. Removes duplicate bones and intermediate dummy `*_Model` bones.
    3. Re-parents canonical root bone (e.g. Main) directly to the armature root.
    4. Updates/merges vertex groups across all affected meshes to reference canonical bone names.

    Returns:
        bool: True if multi-branch armature was detected and unified, False otherwise.
    """
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False

    if armature_obj.name not in bpy.context.view_layer.objects:
        return False

    arm = armature_obj.data

    # Never touch already-generated Rigify or control rigs
    if any(b.name.startswith(("DEF-", "MCH-", "ORG-", "WGT-")) for b in arm.bones):
        return False

    if prune_unskinned_duplicate_pelvis_subtree(armature_obj):
        return True

    # Identify duplicate skeleton bones:
    # A bone matching name.001, name.002 where base 'name' exists in armature
    dup_bone_map = {}  # dup_name -> base_name
    dup_pattern = re.compile(r"^(.+)\.(\d{3})$")

    # Known canonical skeleton bone prefixes / bases to prevent touching non-skeleton bones
    known_skeleton_bases = {
        "main", "root_m", "spine1_m", "spine2_m", "chest_m", "neck_m", "head_m",
        "pelvis_m", "bip001", "bip001 pelvis", "bip001 spine", "bip001 spine1",
        "bip001 spine2", "bip001 neck", "bip001 head"
    }

    for b in arm.bones:
        if b.name.startswith(("DEF-", "MCH-", "ORG-", "WGT-", "ctrl-", "CTRL-", "tweak_")):
            continue
        m = dup_pattern.match(b.name)
        if m:
            base = m.group(1)
            if base in arm.bones and (
                base.lower() in known_skeleton_bases
                or any(k in base.lower() for k in ["root", "spine", "chest", "neck", "head", "main"])
            ):
                dup_bone_map[b.name] = base

    if not dup_bone_map:
        return False

    print(f"[ARMATURE UNIFY] Detected multi-branch duplicate bones: {list(dup_bone_map.keys())}")

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # 1. Update vertex groups on all meshes in scene
    _merge_or_rename_vertex_groups(dup_bone_map)

    # 2. In Edit mode, re-parent children of duplicate bones to canonical base bones
    bpy.context.view_layer.objects.active = armature_obj
    armature_obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = arm.edit_bones

    # Find root armature bone (e.g. Art_PlayerGirl_40)
    root_arm_bones = [eb for eb in edit_bones if eb.parent is None]
    art_root_eb = root_arm_bones[0] if root_arm_bones else None

    # Re-parent children of duplicate bones
    for dup_name, base_name in dup_bone_map.items():
        dup_eb = edit_bones.get(dup_name)
        base_eb = edit_bones.get(base_name)
        if not dup_eb or not base_eb:
            continue
        for child in list(dup_eb.children):
            if child.name not in dup_bone_map:
                child.parent = base_eb
                print(f"[ARMATURE UNIFY] Re-parented '{child.name}' to '{base_name}'")

    # If canonical Main bone was parented under a dummy _Model bone, reparent it directly to art_root_eb
    main_eb = edit_bones.get("Main")
    if main_eb and art_root_eb and main_eb.parent != art_root_eb:
        main_eb.parent = art_root_eb
        print(f"[ARMATURE UNIFY] Re-parented 'Main' to '{art_root_eb.name}'")

    # Delete duplicate bones
    for dup_name in dup_bone_map.keys():
        dup_eb = edit_bones.get(dup_name)
        if dup_eb:
            edit_bones.remove(dup_eb)

    # Delete dummy _Model bones
    for eb in list(edit_bones):
        if "_Model" in eb.name:
            edit_bones.remove(eb)

    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
    except Exception:
        pass

    print(f"[ARMATURE UNIFY] Successfully unified multi-branch armature. Remaining bones: {len(arm.bones)}")
    return True


def is_sam_character(armature_obj):
    """Return True if ``armature_obj`` resolves to HSR character Sam (including sam-robot / firefly-destruction)."""
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False
    arm = getattr(armature_obj, "data", None)
    if arm and arm.bones.get("Mirror") and any(b.name.endswith("_Mirror") for b in arm.bones):
        return True
    try:
        from setup_wizard.character_rig_setup.rig_ui_utils import resolve_rig_character_name
        resolved = resolve_rig_character_name(armature_obj.name, arm_obj=armature_obj) or ""
        return resolved.strip().lower() in {"sam", "sam-robot", "samrobot"}
    except Exception:
        return False


def _merge_or_rename_vertex_groups(bone_map):
    """Merge or rename vertex groups across all scene meshes according to ``bone_map`` (old -> canonical)."""
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or not obj.vertex_groups:
            continue
        for old_name, base_name in bone_map.items():
            vg_old = obj.vertex_groups.get(old_name)
            if not vg_old:
                continue
            vg_base = obj.vertex_groups.get(base_name)
            if vg_base:
                for v in obj.data.vertices:
                    try:
                        w_old = vg_old.weight(v.index)
                    except RuntimeError:
                        continue
                    try:
                        w_base = vg_base.weight(v.index)
                    except RuntimeError:
                        w_base = 0.0
                    vg_base.add([v.index], min(1.0, w_base + w_old), 'REPLACE')
                obj.vertex_groups.remove(vg_old)
                print(f"[ARMATURE UNIFY] Merged VG '{old_name}' into '{base_name}' on {obj.name}")
            else:
                vg_old.name = base_name
                print(f"[ARMATURE UNIFY] Renamed VG '{old_name}' -> '{base_name}' on {obj.name}")


def bake_mirror_pose_bones(armature_obj):
    """Bake negative-scale ``*Mirror*`` pose transforms (e.g. HSR Sam's ``Root_M_Mirror``)
    into the affected meshes (including flipping face winding) and rest-pose edit bones
    before ``clear_armature_pose`` wipes the imported pose.
    """
    import bmesh

    if not armature_obj or armature_obj.type != 'ARMATURE' or not armature_obj.pose:
        return False
    if armature_obj.name not in bpy.context.view_layer.objects:
        return False
    arm = armature_obj.data
    if any(b.name.startswith(("DEF-", "MCH-", "ORG-", "WGT-")) for b in arm.bones):
        return False

    def _is_mirror_pose_bone(pb):
        is_mirror_name = "mirror" in pb.name.lower() or (
            pb.parent is not None and "mirror" in pb.parent.name.lower()
        )
        if not is_mirror_name:
            return False
        return pb.matrix_basis.determinant() < 0 or any(s < -1e-4 for s in pb.scale)

    candidates = [pb for pb in armature_obj.pose.bones if _is_mirror_pose_bone(pb)]
    if not candidates:
        return False

    candidate_names = {pb.name for pb in candidates}
    mirror_roots = []
    for pb in candidates:
        anc = pb.parent
        has_mirror_ancestor = False
        while anc:
            if anc.name in candidate_names:
                has_mirror_ancestor = True
                break
            anc = anc.parent
        if not has_mirror_ancestor:
            mirror_roots.append(pb)

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    bpy.context.view_layer.update()

    bake_entries = []
    all_mirror_bones = set()
    for pb in mirror_roots:
        b = arm.bones.get(pb.name)
        if not b:
            continue
        subtree = set()
        stack = [b]
        while stack:
            cur = stack.pop()
            subtree.add(cur.name)
            stack.extend(cur.children)
        m_arm = pb.matrix @ b.matrix_local.inverted()
        bake_entries.append((subtree, m_arm, m_arm.determinant() < 0))
        all_mirror_bones.update(subtree)

    if not bake_entries:
        return False

    needs_any_flip = any(flip for _, _, flip in bake_entries)
    depsgraph = bpy.context.evaluated_depsgraph_get()

    for obj in bpy.data.objects:
        if obj.type != 'MESH' or not obj.vertex_groups:
            continue
        is_deformed = (
            obj.parent == armature_obj
            or any(m.type == 'ARMATURE' and m.object == armature_obj for m in obj.modifiers)
        )
        if not is_deformed:
            continue
        if not any(vg.name in all_mirror_bones for vg in obj.vertex_groups):
            continue

        disabled_mods = []
        for m in obj.modifiers:
            if m.type != 'ARMATURE' and m.show_viewport:
                m.show_viewport = False
                disabled_mods.append(m)
        try:
            depsgraph.update()
            eval_obj = obj.evaluated_get(depsgraph)
            eval_mesh = eval_obj.to_mesh()
            try:
                if len(eval_mesh.vertices) == len(obj.data.vertices):
                    coords = [0.0] * (len(eval_mesh.vertices) * 3)
                    eval_mesh.vertices.foreach_get("co", coords)
                    obj.data.vertices.foreach_set("co", coords)
            finally:
                eval_obj.to_mesh_clear()
        finally:
            for m in disabled_mods:
                m.show_viewport = True

        if needs_any_flip:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
            bm.to_mesh(obj.data)
            bm.free()

        obj.data.update()
        print(f"[ARMATURE UNIFY] Baked mirror pose into mesh '{obj.name}'")

    bpy.context.view_layer.objects.active = armature_obj
    armature_obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for subtree, m_arm, flip in bake_entries:
        for bname in subtree:
            eb = arm.edit_bones.get(bname)
            if not eb:
                continue
            eb.head = m_arm @ eb.head
            eb.tail = m_arm @ eb.tail
            if flip:
                eb.roll = -eb.roll

    bpy.ops.object.mode_set(mode='POSE')
    for bname in all_mirror_bones:
        pb = armature_obj.pose.bones.get(bname)
        if pb:
            pb.matrix_basis.identity()
            pb.scale = (1.0, 1.0, 1.0)

    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
    except Exception:
        pass

    print(f"[ARMATURE UNIFY] Baked mirror pose for {len(all_mirror_bones)} bone(s)")
    return True


def unify_mirror_bones(armature_obj):
    """Merge ``*_Mirror`` center-line duplicate bones (e.g. ``Root_M_Mirror`` -> ``Root_M``)
    into their canonical non-mirrored bones so Rigify deforms both halves together.
    """
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False
    if armature_obj.name not in bpy.context.view_layer.objects:
        return False
    arm = armature_obj.data
    if any(b.name.startswith(("DEF-", "MCH-", "ORG-", "WGT-")) for b in arm.bones):
        return False

    mirror_map = {}
    for b in arm.bones:
        if b.name.endswith("_Mirror"):
            canonical = b.name[:-7]
            if canonical in arm.bones:
                mirror_map[b.name] = canonical

    if not mirror_map:
        return False

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    _merge_or_rename_vertex_groups(mirror_map)

    bpy.context.view_layer.objects.active = armature_obj
    armature_obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = arm.edit_bones

    for mirror_name, canonical_name in mirror_map.items():
        m_eb = edit_bones.get(mirror_name)
        c_eb = edit_bones.get(canonical_name)
        if not m_eb or not c_eb:
            continue
        for child in list(m_eb.children):
            if child.name not in mirror_map:
                child.use_connect = False
                child.parent = c_eb

    for mirror_name in mirror_map:
        m_eb = edit_bones.get(mirror_name)
        if m_eb:
            edit_bones.remove(m_eb)

    mirror_root_eb = edit_bones.get("Mirror")
    if mirror_root_eb and not mirror_root_eb.children:
        edit_bones.remove(mirror_root_eb)

    bpy.ops.object.mode_set(mode='OBJECT')
    try:
        bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
    except Exception:
        pass

    print(f"[ARMATURE UNIFY] Unified {len(mirror_map)} *_Mirror bone(s) into canonical bones")
    return True
