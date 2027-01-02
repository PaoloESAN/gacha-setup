"""Zenless Zone Zero: Hoshimi Miyabi (Unagi / UnagiBlossom) custom character setup profile.

Fixes three issues on Miyabi rigs (both default ``Unagi`` and ``UnagiBlossom``):
1. Weapon hierarchy & collection cleanup:
   - Parents ``Bn_katana_hilt`` (``Unagi_Weapon01/03/04/05``) to ``prop.R`` alongside
     ``Bn_Weapon`` (``Unagi_Weapon02``) so a single ``prop.R`` controls the entire weapon.
   - Moves ``Bn_katana_hilt2`` (``Unagi_Weapon04``) up in Pose Mode so it connects
     with the katana blade (``Unagi_Weapon01``) instead of sitting at ``-Z`` below
     the floor.
   - Parents ``Bn_PET`` (``Unagi_PET``) to ``prop.L`` so ``prop.L`` acts as the dedicated
     control for the PET.
   - Moves internal ``Bn_*`` weapon/pet bones out of the ``Weapon`` bone collection
     (into ``Other``) so ``Weapon`` displays only ``prop.R`` and ``prop.L``.
2. Parks ``prop.R`` (full weapon) and ``prop.L`` (``Unagi_PET``) in Pose Mode on the
   viewer's left below the Lighting Panel.
3. Lowers Miyabi's right hand/arm (``hand_ik.R``, ``upper_arm_ik_target.R``, and
   ``upper_arm_fk.R``) in Pose Mode to mirror her left hand's A-pose.
"""

from __future__ import annotations

import bpy
from mathutils import Vector

from setup_wizard.character_custom_setups.registry import (
    CharacterSetupContext,
    CharacterSetupProfile,
    register_profile,
)
from setup_wizard.domain.game_types import GameType


MIYABI_PROFILE_ID = "zzz_miyabi"
MIYABI_ALIASES = ("miyabi", "unagi", "unagiblossom", "hoshimi")

_WEAPON_COLLECTION_BONES = (
    "Bn_Weapon",
    "Bn_scabbardA_01",
    "Bn_scabbardA_02",
    "Bn_scabbardA_03",
    "Bn_scabbardB_01",
    "Bn_scabbardB_02",
    "Bn_scabbardB_03",
    "Bn_katana_hilt",
    "Bn_katana_hilt2",
    "Bn_katana_burst",
    "Bn_katana_burst_eye",
    "Bn_katana_burst01",
    "Bn_katana_burst02",
    "Bn_katana_burst03",
    "Bn_katana_burst04",
    "Bn_PET",
    "Bn_PET_EYE",
)


def _is_miyabi_armature(armature) -> bool:
    if not armature or armature.type != 'ARMATURE' or not armature.data:
        return False
    name_low = armature.name.lower()
    if any(alias in name_low for alias in MIYABI_ALIASES):
        return True
    bones = armature.data.bones
    return "Bn_katana_hilt" in bones and "Bn_PET" in bones


def _copy_prop_widget_and_collection(armature, src_name: str, dst_name: str) -> None:
    """Copy custom shape, ``Weapon`` collection, and color from ``src_name`` to ``dst_name``."""
    src_pb = armature.pose.bones.get(src_name)
    dst_pb = armature.pose.bones.get(dst_name)
    if src_pb and dst_pb:
        if src_pb.custom_shape:
            dst_pb.custom_shape = src_pb.custom_shape
            dst_pb.custom_shape_scale_xyz = src_pb.custom_shape_scale_xyz.copy()
            dst_pb.use_custom_shape_bone_size = src_pb.use_custom_shape_bone_size
        if hasattr(src_pb, "color") and hasattr(dst_pb, "color"):
            try:
                dst_pb.color.palette = src_pb.color.palette
            except Exception:
                pass

    if hasattr(armature.data, "collections"):
        weapon_col = armature.data.collections.get("Weapon")
        clothes_col = armature.data.collections.get("Clothes")
        other_col = armature.data.collections.get("Other")

        for pname in (src_name, dst_name):
            b = armature.data.bones.get(pname)
            if not b:
                continue
            if weapon_col and b.name not in weapon_col.bones:
                weapon_col.assign(b)
            if clothes_col and b.name in clothes_col.bones:
                clothes_col.unassign(b)

        # Assign weapon, katana, scabbard, and PET bones to the visible Weapon collection.
        for bname in _WEAPON_COLLECTION_BONES:
            b = armature.data.bones.get(bname)
            if not b:
                continue
            if weapon_col and b.name not in weapon_col.bones:
                weapon_col.assign(b)
            if other_col and b.name in other_col.bones:
                other_col.unassign(b)
            if clothes_col and b.name in clothes_col.bones:
                clothes_col.unassign(b)


def _setup_miyabi_weapon_hierarchy(armature) -> bool:
    """Parent all weapon roots to ``prop.R`` and ``Bn_PET`` to ``prop.L`` in Edit Mode."""
    bones = armature.data.bones
    if "Bn_katana_hilt" not in bones and "Bn_PET" not in bones:
        return False

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else 'OBJECT'
    changed = False
    try:
        if prev_active and prev_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.context.view_layer.objects.active = armature
        armature.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')

        ebs = armature.data.edit_bones
        root_master = (
            ebs.get("root.002")
            or ebs.get("root")
            or ebs.get("root-inner")
            or ebs.get("root.001")
            or ebs.get("root-outer")
        )

        # 1. Single prop.R for the entire weapon (Bn_Weapon + Bn_katana_hilt)
        eb_prop_r = ebs.get("prop.R")
        eb_weapon = ebs.get("Bn_Weapon")
        eb_katana = ebs.get("Bn_katana_hilt")
        if eb_prop_r is None and (eb_weapon is not None or eb_katana is not None):
            ref = eb_weapon or eb_katana
            eb_prop_r = ebs.new("prop.R")
            eb_prop_r.head = ref.head.copy()
            eb_prop_r.tail = ref.tail.copy()
            eb_prop_r.roll = ref.roll
            changed = True
        if eb_prop_r is not None:
            if root_master is not None and eb_prop_r.parent != root_master:
                eb_prop_r.use_connect = False
                eb_prop_r.parent = root_master
                changed = True
            eb_prop_r.inherit_scale = "FULL"
            if eb_weapon is not None and eb_weapon.parent != eb_prop_r:
                eb_weapon.use_connect = False
                eb_weapon.parent = eb_prop_r
                changed = True
            if eb_katana is not None and eb_katana.parent != eb_prop_r:
                eb_katana.use_connect = False
                eb_katana.parent = eb_prop_r
                changed = True

        # 2. Dedicated prop.L for Unagi_PET (Bn_PET)
        eb_pet = ebs.get("Bn_PET")
        if eb_pet is not None:
            eb_prop_l = ebs.get("prop.L")
            if eb_prop_l is None:
                eb_prop_l = ebs.new("prop.L")
                changed = True
            eb_prop_l.head = eb_pet.head.copy()
            eb_prop_l.tail = eb_pet.tail.copy()
            eb_prop_l.roll = eb_pet.roll
            if root_master is not None and eb_prop_l.parent != root_master:
                eb_prop_l.use_connect = False
                eb_prop_l.parent = root_master
                changed = True
            eb_prop_l.inherit_scale = "FULL"
            if eb_pet.parent != eb_prop_l:
                eb_pet.use_connect = False
                eb_pet.parent = eb_prop_l
                changed = True
    except Exception as exc:
        print(f"[ZZZ Miyabi] Warning setting up weapon/pet hierarchy: {exc}")
    finally:
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        if prev_active:
            bpy.context.view_layer.objects.active = prev_active

    _copy_prop_widget_and_collection(armature, "prop.R", "prop.L")
    return changed


def _align_katana_hilt2(armature) -> None:
    """Shift ``Unagi_Weapon04`` vertices and ``Bn_katana_hilt2`` rest pose up from ``-Z`` to join ``Unagi_Weapon01``."""
    pb_hilt2 = armature.pose.bones.get("Bn_katana_hilt2")
    if pb_hilt2 is not None:
        pb_hilt2.location = (0.0, 0.0, 0.0)
        pb_hilt2.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb_hilt2.rotation_euler = (0.0, 0.0, 0.0)

    search_objs = [o for o in bpy.data.objects if o.type == 'MESH' and (o.parent == armature or any(m.type == 'ARMATURE' and m.object == armature for m in getattr(o, 'modifiers', ())))]
    if not search_objs:
        search_objs = [o for o in bpy.data.objects if o.type == 'MESH']
    w1 = next((o for o in search_objs if "weapon01" in o.name.lower()), None)
    w4 = next((o for o in search_objs if "weapon04" in o.name.lower()), None)
    if not (w4 and w4.data and len(w4.data.vertices) > 0):
        return

    w4_zs = [(w4.matrix_world @ v.co).z for v in w4.data.vertices]
    if (min(w4_zs) + max(w4_zs)) * 0.5 >= 0.0:
        return  # Already aligned above floor

    delta_z = 3.781
    if w1 and w1.data:
        w1_pts = [w1.matrix_world @ v.co for v in w1.data.vertices if (w1.matrix_world @ v.co).x < -0.24]
        w4_pts = [w4.matrix_world @ v.co for v in w4.data.vertices if (w4.matrix_world @ v.co).x > -0.26]
        if w1_pts and w4_pts:
            w1_z = sum(p.z for p in w1_pts) / len(w1_pts)
            w4_z = sum(p.z for p in w4_pts) / len(w4_pts)
            delta_z = w1_z - w4_z

    local_delta = w4.matrix_world.inverted().to_3x3() @ Vector((0.0, 0.0, delta_z))
    for v in w4.data.vertices:
        v.co += local_delta
    w4.data.update()

    # Keep Bn_katana_hilt2 aligned in Edit Mode as well if it is still at -Z.
    b_hilt2 = armature.data.bones.get("Bn_katana_hilt2")
    if b_hilt2 is not None and (armature.matrix_world @ b_hilt2.head_local).z < 0.0:
        prev_active = bpy.context.view_layer.objects.active
        prev_mode = prev_active.mode if prev_active else 'OBJECT'
        try:
            if prev_active and prev_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.context.view_layer.objects.active = armature
            armature.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            eb_hilt2 = armature.data.edit_bones.get("Bn_katana_hilt2")
            if eb_hilt2 is not None:
                arm_delta = armature.matrix_world.inverted().to_3x3() @ Vector((0.0, 0.0, delta_z))
                eb_hilt2.head += arm_delta
                eb_hilt2.tail += arm_delta
        finally:
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
            if prev_active:
                bpy.context.view_layer.objects.active = prev_active


def _collect_bone_mesh_points(
    armature,
    bone_names: set[str],
    min_z: float | None = None,
) -> list[Vector]:
    """Collect rest-world vertex positions weighted to any bone in ``bone_names``."""
    pts: list[Vector] = []
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or not obj.data:
            continue
        if obj.parent != armature and not any(
            m.type == 'ARMATURE' and m.object == armature for m in obj.modifiers
        ):
            continue
        vg_indices = {vg.index for vg in obj.vertex_groups if vg.name in bone_names}
        if not vg_indices:
            continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            if any(g.group in vg_indices and g.weight > 0.25 for g in v.groups):
                w = mw @ v.co
                if min_z is None or w.z >= min_z:
                    pts.append(w)
    return pts


def _park_bone_to_target(
    armature,
    bone_name: str,
    mesh_bone_names: set[str],
    target_cx: float,
    target_cy: float,
    target_cz: float,
    min_z: float | None = None,
) -> None:
    """Idempotently move ``bone_name`` in Pose Mode so its mesh bbox center lands at ``(target_cx, target_cy, target_cz)``."""
    pb = armature.pose.bones.get(bone_name)
    if pb is None:
        return

    pb.location = (0.0, 0.0, 0.0)
    pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    pb.rotation_euler = (0.0, 0.0, 0.0)
    armature.update_tag()
    bpy.context.view_layer.update()

    pts = _collect_bone_mesh_points(armature, mesh_bone_names, min_z=min_z)
    if not pts:
        mw = armature.matrix_world
        pts = [mw @ armature.data.bones[n].head_local for n in mesh_bone_names if n in armature.data.bones]
    if not pts:
        return

    cur_cx = (min(p.x for p in pts) + max(p.x for p in pts)) * 0.5
    cur_cy = (min(p.y for p in pts) + max(p.y for p in pts)) * 0.5
    cur_cz = (min(p.z for p in pts) + max(p.z for p in pts)) * 0.5

    delta_world = Vector((target_cx - cur_cx, target_cy - cur_cy, target_cz - cur_cz))
    mat = pb.matrix.copy()
    mat.translation += armature.matrix_world.inverted().to_3x3() @ delta_world
    pb.matrix = mat


def _park_miyabi_props(armature) -> None:
    """Park ``prop.R`` (full weapon) and ``prop.L`` (``Unagi_PET``) below the Lighting Panel."""
    # Clear any prior pose offsets on child root bones so prop.R/prop.L alone drive placement.
    for child_name in ("Bn_Weapon", "Bn_katana_hilt", "Bn_PET"):
        pb_child = armature.pose.bones.get(child_name)
        if pb_child is not None:
            pb_child.location = (0.0, 0.0, 0.0)
            pb_child.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            pb_child.rotation_euler = (0.0, 0.0, 0.0)

    weapon_bones = {
        "Bn_Weapon",
        "Bn_scabbardA_01",
        "Bn_scabbardA_02",
        "Bn_scabbardA_03",
        "Bn_scabbardB_01",
        "Bn_scabbardB_02",
        "Bn_scabbardB_03",
        "Bn_katana_hilt",
        "Bn_katana_burst",
        "Bn_katana_burst_eye",
        "Bn_katana_burst01",
        "Bn_katana_burst02",
        "Bn_katana_burst03",
        "Bn_katana_burst04",
    }
    _park_bone_to_target(armature, "prop.R", weapon_bones, target_cx=-0.95, target_cy=0.0, target_cz=0.65, min_z=0.5)

    # Align Weapon04 (Bn_katana_hilt2) after prop.R is positioned so world Z matches Weapon01.
    _align_katana_hilt2(armature)

    pet_bones = {"Bn_PET", "Bn_PET_EYE"}
    _park_bone_to_target(armature, "prop.L", pet_bones, target_cx=-0.80, target_cy=0.0, target_cz=0.22)

    armature.update_tag()
    bpy.context.view_layer.update()


def _lower_miyabi_right_hand(armature) -> None:
    """Lower Miyabi's right hand/arm in Pose Mode to mirror her left hand's A-pose."""
    pb = armature.pose.bones
    hand_l = pb.get("DEF-hand.L")
    upper_l = pb.get("DEF-upper_arm.L")
    hand_r = pb.get("DEF-hand.R")
    upper_r = pb.get("DEF-upper_arm.R")
    hik_r = pb.get("hand_ik.R")
    if not (hand_l and upper_l and hand_r and upper_r and hik_r):
        return

    for bname in ("hand_ik.R", "upper_arm_ik_target.R", "upper_arm_fk.R", "forearm_fk.R", "hand_fk.R"):
        b = pb.get(bname)
        if b is not None:
            b.location = (0.0, 0.0, 0.0)
            b.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            b.rotation_euler = (0.0, 0.0, 0.0)

    armature.update_tag()
    bpy.context.view_layer.update()

    target_hand_pos = Vector((-hand_l.head.x, hand_l.head.y, hand_l.head.z))
    vec_l = hand_l.head - upper_l.head
    vec_l_mir = Vector((-vec_l.x, vec_l.y, vec_l.z))
    vec_r = hand_r.head - upper_r.head
    rot_diff = vec_r.rotation_difference(vec_l_mir)

    delta = target_hand_pos - hik_r.head
    mat = hik_r.matrix.copy()
    new_3x3 = rot_diff.to_matrix() @ mat.to_3x3()
    new_mat = new_3x3.to_4x4()
    new_mat.translation = mat.translation + delta
    hik_r.matrix = new_mat

    pole_l = pb.get("upper_arm_ik_target.L")
    pole_r = pb.get("upper_arm_ik_target.R")
    if pole_l and pole_r:
        target_pole = Vector((-pole_l.head.x, pole_l.head.y, pole_l.head.z))
        p_mat = pole_r.matrix.copy()
        p_mat.translation += (target_pole - pole_r.head)
        pole_r.matrix = p_mat

    fk_upper_r = pb.get("upper_arm_fk.R")
    if fk_upper_r is not None:
        fk_mat = fk_upper_r.matrix.copy()
        fk_3x3 = rot_diff.to_matrix() @ fk_mat.to_3x3()
        new_fk = fk_3x3.to_4x4()
        new_fk.translation = fk_mat.translation
        fk_upper_r.matrix = new_fk

    armature.update_tag()
    bpy.context.view_layer.update()


def fix_miyabi_rig(armature) -> None:
    """Apply all Miyabi-specific rig fixes (weapon/PET props + Weapon04 + lowered right hand)."""
    if not _is_miyabi_armature(armature):
        return
    _setup_miyabi_weapon_hierarchy(armature)
    _park_miyabi_props(armature)
    _lower_miyabi_right_hand(armature)
    print(f"[ZZZ Miyabi] Applied weapon/PET prop parking, Weapon04 alignment, and right-hand A-pose fix on '{armature.name}'.")


def _apply_miyabi_finish_setup(ctx: CharacterSetupContext) -> None:
    if ctx is not None and ctx.armature is not None:
        if _is_miyabi_armature(ctx.armature):
            fix_miyabi_rig(ctx.armature)
        return
    for obj in bpy.data.objects:
        if _is_miyabi_armature(obj):
            fix_miyabi_rig(obj)


MIYABI_PROFILE = CharacterSetupProfile(
    id=MIYABI_PROFILE_ID,
    display_name="Hoshimi Miyabi",
    game_types=(GameType.ZENLESS_ZONE_ZERO.name,),
    aliases=MIYABI_ALIASES,
    on_finish_setup=_apply_miyabi_finish_setup,
)

register_profile(MIYABI_PROFILE)
