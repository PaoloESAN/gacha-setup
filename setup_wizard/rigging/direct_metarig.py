"""Native Expy-Kit-free Rigify bone conversion and metarig extraction.

Pure-Python importable (zero top-level ``bpy`` or ``mathutils`` imports).
Modeled for 1:1 geometric, roll, heel, pelvis, breast, and naming parity with
the legacy ``Expy-Kit-v052`` ``ConvertBoneNaming`` and ``ExtractMetarig`` steps.
"""

from __future__ import annotations

from itertools import chain
from math import pi
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

RIGIFY_SPINE_BONES: Tuple[str, ...] = (
    "spine",
    "spine.001",
    "spine.002",
    "spine.003",
    "spine.004",
    "spine.006",
)
RIGIFY_ARM_BONES: Tuple[str, ...] = ("shoulder", "upper_arm", "forearm", "hand")
RIGIFY_LEG_BONES: Tuple[str, ...] = ("thigh", "shin", "foot", "toe")
RIGIFY_FINGER_PREFIXES: Tuple[str, ...] = (
    "thumb",
    "f_index",
    "f_middle",
    "f_ring",
    "f_pinky",
)

def _build_metarig_to_deform_map() -> Mapping[str, str]:
    mapping: Dict[str, str] = {"jaw": "DEF-jaw"}
    for b in RIGIFY_SPINE_BONES:
        mapping[b] = f"DEF-{b}"
    for side in ("L", "R"):
        for b in RIGIFY_ARM_BONES:
            mapping[f"{b}.{side}"] = f"DEF-{b}.{side}"
        for b in RIGIFY_LEG_BONES:
            mapping[f"{b}.{side}"] = f"DEF-{b}.{side}"
        for fprefix in RIGIFY_FINGER_PREFIXES:
            for idx in (1, 2, 3):
                src = f"{fprefix}.{idx:02d}.{side}"
                mapping[src] = f"DEF-{src}"
    return MappingProxyType(mapping)


RIGIFY_METARIG_TO_DEFORM_MAP: Mapping[str, str] = _build_metarig_to_deform_map()

RIGIFY_FACE_BONES: Tuple[str, ...] = (
    "face", "nose", "nose.001", "nose.002", "nose.003", "nose.004",
    "lip.T.L", "lip.T.L.001", "lip.B.L", "lip.B.L.001",
    "jaw", "chin", "chin.001",
    "ear.L", "ear.L.001", "ear.L.002", "ear.L.003", "ear.L.004",
    "ear.R", "ear.R.001", "ear.R.002", "ear.R.003", "ear.R.004",
    "lip.T.R", "lip.T.R.001", "lip.B.R", "lip.B.R.001",
    "brow.B.L", "brow.B.L.001", "brow.B.L.002", "brow.B.L.003",
    "lid.T.L", "lid.T.L.001", "lid.T.L.002", "lid.T.L.003",
    "lid.B.L", "lid.B.L.001", "lid.B.L.002", "lid.B.L.003",
    "brow.B.R", "brow.B.R.001", "brow.B.R.002", "brow.B.R.003",
    "lid.T.R", "lid.T.R.001", "lid.T.R.002", "lid.T.R.003",
    "lid.B.R", "lid.B.R.001", "lid.B.R.002", "lid.B.R.003",
    "forehead.L", "forehead.L.001", "forehead.L.002", "temple.L",
    "jaw.L", "jaw.L.001", "chin.L", "cheek.B.L", "cheek.B.L.001",
    "brow.T.L", "brow.T.L.001", "brow.T.L.002", "brow.T.L.003",
    "forehead.R", "forehead.R.001", "forehead.R.002", "temple.R",
    "jaw.R", "jaw.R.001", "chin.R", "cheek.B.R", "cheek.B.R.001",
    "brow.T.R", "brow.T.R.001", "brow.T.R.002", "brow.T.R.003",
    "eye.L", "eye.R",
    "cheek.T.L", "cheek.T.L.001", "cheek.T.R", "cheek.T.R.001",
    "nose.L", "nose.L.001", "nose.R", "nose.R.001",
    "teeth.T", "teeth.B", "tongue", "tongue.001", "tongue.002",
)


def vec_roll_to_mat3_normalized(nor: Any, roll: float) -> Any:
    """Compute a 3x3 bone orientation matrix from unit direction ``nor`` and ``roll``."""
    from mathutils import Matrix, Quaternion

    theta_safe = 1.0e-5
    theta_critical = 1.0e-9

    x, y, z = nor.x, nor.y, nor.z
    theta = 1.0 + y
    theta_alt = x * x + z * z

    b_matrix = Matrix().to_3x3()
    if theta > theta_safe or ((bool(x) or bool(z)) and theta > theta_critical):
        b_matrix[0][1] = -x
        b_matrix[1][0] = x
        b_matrix[1][1] = y
        b_matrix[1][2] = z
        b_matrix[2][1] = -z

        if theta > theta_safe:
            b_matrix[0][0] = 1.0 - x * x / theta
            b_matrix[2][2] = 1.0 - z * z / theta
            b_matrix[2][0] = b_matrix[0][2] = -x * z / theta
        else:
            b_matrix[0][0] = (x + z) * (x - z) / -theta_alt
            b_matrix[2][2] = -b_matrix[0][0]
            b_matrix[2][0] = b_matrix[0][2] = 2.0 * x * z / theta_alt
    else:
        b_matrix.identity()
        b_matrix[0][0] = b_matrix[1][1] = -1.0

    r_matrix = Quaternion(nor, roll).to_matrix()
    return r_matrix @ b_matrix


def ebone_roll_to_vector(bone: Any, align_axis: Any, axis_only: bool = False) -> float:
    """Compute the edit-bone roll that aligns its local Z axis toward ``align_axis``."""
    roll = 0.0
    nor = bone.tail - bone.head
    if nor.length < 1.0e-8:
        return bone.roll
    nor.normalize()

    if abs(nor.dot(align_axis) - 1.0) < 1.0e-8:
        return roll

    mat = vec_roll_to_mat3_normalized(nor, 0.0)
    align_axis_proj = align_axis - align_axis.project(nor)
    if align_axis_proj.length < 1.0e-8:
        return bone.roll

    if axis_only:
        try:
            if align_axis_proj.angle(mat[2]) > pi / 2.0:
                align_axis_proj.negate()
        except ValueError:
            return bone.roll

    try:
        roll = align_axis_proj.angle(mat[2])
    except ValueError:
        return bone.roll

    if mat[2].cross(align_axis_proj).dot(nor) < 0.0:
        return -roll
    return roll


def align_to_closer_axis(src_bone: Any, trg_bone: Any) -> None:
    """Point a leaf metarig bone tail along the closest axis of ``src_bone``."""
    src_rot = src_bone.matrix_local.to_3x3().inverted()
    axes = (src_rot[0], src_rot[1], src_rot[2])

    parent_vec = trg_bone.parent.vector if trg_bone.parent is not None else trg_bone.vector
    if parent_vec.length < 1.0e-8:
        return
    bone_direction = parent_vec.normalized()
    closer_axis = max(axes, key=lambda ax: abs(bone_direction.dot(ax)))

    offset = closer_axis * src_bone.length
    if closer_axis.dot(bone_direction) < 0.0:
        offset *= -1.0
    trg_bone.tail = trg_bone.head + offset


def _iter_rigged_meshes(armature_obj: Any) -> List[Any]:
    import bpy

    meshes: List[Any] = []
    for ob in bpy.data.objects:
        if ob.type != "MESH" or not ob.modifiers:
            continue
        if any(mod.type == "ARMATURE" and mod.object == armature_obj for mod in ob.modifiers):
            meshes.append(ob)
    return meshes


def _get_group_verts(obj: Any, vertex_group: str, threshold: float = 0.8) -> List[int]:
    vg = obj.vertex_groups.get(vertex_group)
    if vg is None:
        return []
    group_idx = vg.index
    weighted: List[int] = []
    for i, v in enumerate(obj.data.vertices):
        for g in v.groups:
            if g.group == group_idx:
                if g.weight >= threshold:
                    weighted.append(i)
                break
    return weighted


def _iter_action_fcurves(action: Any) -> List[Any]:
    """Return fcurves from both classic (Blender 4.x) and Slotted (Blender 5.x) Actions."""
    layers = getattr(action, "layers", None)
    if layers is not None:
        fcs: List[Any] = []
        for layer in layers:
            for strip in getattr(layer, "strips", ()):
                for cb in getattr(strip, "channelbags", ()):
                    fcs.extend(getattr(cb, "fcurves", ()))
        return fcs
    return list(getattr(action, "fcurves", ()))


def _action_applies_to_object(action: Any, src_obj: Any) -> bool:
    for fc in _iter_action_fcurves(action):
        dp = getattr(fc, "data_path", "")
        if not dp:
            continue
        try:
            src_obj.path_resolve(dp)
            return True
        except ValueError:
            continue
    return False


def _matrix_is_identity(mat: Any, eps: float = 1.0e-6) -> bool:
    for r in range(4):
        for c in range(4):
            expected = 1.0 if r == c else 0.0
            if abs(mat[r][c] - expected) > eps:
                return False
    return True


def _build_runtime_rename_map(armature_bones: Any) -> Dict[str, str]:
    rename_map = dict(RIGIFY_METARIG_TO_DEFORM_MAP)
    rename_map["eye.L"] = "DEF-eye.L" if "DEF-eye.L" in armature_bones else "eye.L"
    rename_map["eye.R"] = "DEF-eye.R" if "DEF-eye.R" in armature_bones else "eye.R"
    return rename_map


def convert_bone_names_to_rigify_deform(
    armature_obj: Any = None,
    *,
    context: Any = None,
    strip_prefix: bool = True,
    anim_tracks: bool = True,
) -> Set[str]:
    """Rename Rigify metarig-named bones on ``armature_obj`` to ``DEF-*`` equivalents."""
    import bpy

    ctx = context if context is not None else bpy.context
    src_obj = armature_obj if armature_obj is not None else getattr(ctx, "object", None)
    if src_obj is None or getattr(src_obj, "type", None) != "ARMATURE":
        return {"CANCELLED"}

    bones = src_obj.data.bones
    rename_map = _build_runtime_rename_map(bones)
    actions = (
        [act for act in bpy.data.actions if _action_applies_to_object(act, src_obj)]
        if anim_tracks
        else []
    )

    separator = ":" if strip_prefix else ""
    if separator:
        for bone in bones:
            if separator in bone.name:
                bone.name = bone.name.rsplit(separator, 1)[1]

    for src_name, trg_name in rename_map.items():
        if not src_name or not trg_name or src_name == trg_name:
            continue
        try:
            src_bone = bones.get(src_name)
        except SystemError:
            continue
        if src_bone is not None:
            src_bone.name = trg_name

    # Update drivers on object and armature data
    driver_sources = []
    if getattr(src_obj, "animation_data", None):
        driver_sources.append(src_obj.animation_data.drivers)
    if getattr(src_obj.data, "animation_data", None):
        driver_sources.append(src_obj.data.animation_data.drivers)
    for driver in chain(*driver_sources):
        try:
            driver_bone = driver.data_path.split('"')[1]
        except IndexError:
            continue
        trg_name = rename_map.get(driver_bone)
        if trg_name:
            driver.data_path = driver.data_path.replace(
                f'bones["{driver_bone}"',
                f'bones["{trg_name}"',
            )

    for action in actions:
        for fc in _iter_action_fcurves(action):
            try:
                track_bone = fc.data_path.split('"')[1]
            except IndexError:
                continue
            stripped = track_bone.rsplit(separator, 1)[1] if (separator and separator in track_bone) else track_bone
            trg_name = rename_map.get(stripped)
            if trg_name:
                fc.data_path = fc.data_path.replace(
                    f'bones["{track_bone}"',
                    f'bones["{trg_name}"',
                )

    for ob in _iter_rigged_meshes(src_obj):
        ob.data.update()

    return {"FINISHED"}


def _ensure_rigify_enabled() -> None:
    import bpy

    if "rigify" not in bpy.context.preferences.addons:
        import addon_utils

        addon_utils.enable("rigify", default_set=True, persistent=False)


def extract_direct_rigify_metarig(
    armature_obj: Any = None,
    *,
    context: Any = None,
    assign_metarig: bool = True,
    offset_elbow: float = 0.0,
    offset_knee: float = 0.0,
    offset_fingers: Sequence[float] = (0.0, 0.0, 0.0),
    no_face: bool = True,
    rigify_names: bool = True,
    forward_spine_roll: bool = True,
    apply_transforms: bool = True,
) -> Set[str]:
    """Build a Rigify human metarig aligned to ``armature_obj`` without Expy-Kit."""
    import bpy
    from mathutils import Matrix, Vector

    _ensure_rigify_enabled()

    ctx = context if context is not None else bpy.context
    src_object = armature_obj if armature_obj is not None else getattr(ctx, "object", None)
    if src_object is None or getattr(src_object, "type", None) != "ARMATURE":
        return {"CANCELLED"}
    src_armature = src_object.data

    if apply_transforms and not _matrix_is_identity(src_object.matrix_local):
        local_mat = src_object.matrix_local.copy()
        for ob in _iter_rigged_meshes(src_object):
            ob.data.transform(local_mat)
        src_armature.transform(local_mat)
        src_object.matrix_local = Matrix()

    # Mirror Expy-Kit naming check: convert un-prefixed Rigify names to DEF- if needed.
    use_def_prefix = False
    if rigify_names:
        has_plain_spine = "spine" in src_armature.bones or "spine.001" in src_armature.bones
        has_def_spine = "DEF-spine" in src_armature.bones or "DEF-spine.001" in src_armature.bones
        if has_plain_spine and not has_def_spine:
            convert_bone_names_to_rigify_deform(src_object, context=ctx, strip_prefix=True, anim_tracks=True)
            use_def_prefix = True
        elif has_def_spine:
            use_def_prefix = True
        else:
            use_def_prefix = any(b.name.startswith("DEF-") for b in src_armature.bones)

    def _src_name(met_name: str, *, is_eye: bool = False) -> str:
        if not use_def_prefix:
            return met_name
        candidate = f"DEF-{met_name}"
        if is_eye and candidate not in src_armature.bones and met_name in src_armature.bones:
            return met_name
        return candidate

    metarig = next(
        (
            ob
            for ob in bpy.data.objects
            if ob.type == "ARMATURE" and getattr(ob.data, "rigify_target_rig", None) == src_object
        ),
        None,
    )
    if metarig is None:
        create_metarig = True
        met_armature = bpy.data.armatures.new("metarig")
        metarig = bpy.data.objects.new("metarig", met_armature)
        if hasattr(metarig.data, "rigify_rig_basename"):
            try:
                metarig.data.rigify_rig_basename = src_object.name
            except AttributeError:
                pass
        target_coll = getattr(ctx, "collection", None) or ctx.scene.collection
        target_coll.objects.link(metarig)
    else:
        met_armature = metarig.data
        create_metarig = False

    if getattr(ctx, "object", None) is not None and ctx.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")

    metarig.select_set(True)
    ctx.view_layer.objects.active = metarig
    bpy.ops.object.mode_set(mode="EDIT")

    if create_metarig:
        from rigify.metarigs import human

        human.create(metarig)

    def _match_meta_bone(met_name: str, src_name: str, axis: Any = None) -> Any:
        met_bone = met_armature.edit_bones.get(met_name)
        src_bone = src_armature.bones.get(src_name)
        if met_bone is None or src_bone is None:
            return None

        met_bone.head = src_bone.head_local
        met_bone.tail = src_bone.tail_local

        if axis is not None:
            met_bone.roll = ebone_roll_to_vector(met_bone, axis)
        else:
            src_x_axis = Vector((0.0, 0.0, 1.0)) @ src_bone.matrix_local.inverted().to_3x3()
            if src_x_axis.length > 1.0e-8:
                src_x_axis.normalize()
                met_bone.roll = ebone_roll_to_vector(met_bone, src_x_axis)
        return met_bone

    spine_axis = Vector((0.0, -1.0, 0.0)) if forward_spine_roll else None
    for bname in RIGIFY_SPINE_BONES:
        _match_meta_bone(bname, _src_name(bname), axis=spine_axis)

    for side in ("R", "L"):
        for bname in RIGIFY_ARM_BONES:
            m = f"{bname}.{side}"
            _match_meta_bone(m, _src_name(m))
        for bname in RIGIFY_LEG_BONES:
            m = f"{bname}.{side}"
            _match_meta_bone(m, _src_name(m))

    face_bones_to_remove = list(RIGIFY_FACE_BONES)
    super_copy_face_bones: List[str] = []
    for face_met, is_eye in (("eye.L", True), ("eye.R", True), ("jaw", False)):
        matched = _match_meta_bone(face_met, _src_name(face_met, is_eye=is_eye))
        if matched is not None:
            if face_met in face_bones_to_remove:
                face_bones_to_remove.remove(face_met)
            super_copy_face_bones.append(face_met)

    # Knee / elbow pole-bias offsets
    if offset_knee:
        knee_off = Vector((0.0, float(offset_knee), 0.0))
        for leg_name in ("shin.R", "shin.L"):
            eb = met_armature.edit_bones.get(leg_name)
            if eb is not None:
                eb.head += knee_off
    if offset_elbow:
        elbow_off = Vector((0.0, float(offset_elbow), 0.0))
        for arm_name in ("forearm.R", "forearm.L"):
            eb = met_armature.edit_bones.get(arm_name)
            if eb is not None:
                eb.head += elbow_off

    off_vec = Vector((float(offset_fingers[0]), float(offset_fingers[1]), float(offset_fingers[2])))

    def _match_finger(side: str, fprefix: str) -> None:
        met_names = [f"{fprefix}.{idx:02d}.{side}" for idx in (1, 2, 3)]
        src_names = [_src_name(n) for n in met_names]

        first_met = met_armature.edit_bones.get(met_names[0])
        first_src = src_armature.bones.get(src_names[0])

        # If this finger does not exist on the source skeleton (e.g. 3-fingered NPCs/monsters
        # missing f_ring / f_pinky), remove the unmatched default metarig finger + its palm bone
        # so Rigify does not leave floating finger controls in mid-air.
        if first_src is None:
            palm_bone = (
                first_met.parent
                if (fprefix != "thumb" and first_met is not None and first_met.parent is not None
                    and first_met.parent.name.startswith("palm."))
                else None
            )
            for mn in reversed(met_names):
                eb = met_armature.edit_bones.get(mn)
                if eb is not None:
                    met_armature.edit_bones.remove(eb)
            if palm_bone is not None and not palm_bone.children:
                met_armature.edit_bones.remove(palm_bone)
            return

        if fprefix != "thumb":
            if first_met is not None and first_met.parent is not None:
                palm_bone = first_met.parent
                palm_bone.tail = first_src.head_local
                hand_bone = palm_bone.parent
                if hand_bone is not None:
                    palm_bone.head = hand_bone.head * 0.75 + first_src.head_local * 0.25
                palm_bone.roll = 0.0

        for met_name, src_name in zip(met_names, src_names):
            met_bone = met_armature.edit_bones.get(met_name)
            src_bone = src_armature.bones.get(src_name)
            if met_bone is None:
                continue
            if src_bone is None:
                # 2-phalanx finger (e.g. Fatui mobs missing .03): remove unmatched trailing
                # phalanx bone so its default human metarig tail does not stretch 40+ cm into air.
                met_armature.edit_bones.remove(met_bone)
                continue

            met_bone.head = src_bone.head_local
            if src_bone.children:
                met_bone.tail = src_bone.children[0].head_local
            else:
                align_to_closer_axis(src_bone, met_bone)

            met_bone.roll = 0.0
            src_z_axis = Vector((0.0, 0.0, 1.0)) @ src_bone.matrix_local.to_3x3()
            inv_rot = met_bone.matrix.to_3x3().inverted()
            trg_z_axis = src_z_axis @ inv_rot
            dot_z = (met_bone.z_axis @ met_bone.matrix.inverted()).dot(trg_z_axis)
            met_bone.roll = dot_z * pi

            if off_vec.length > 0.0:
                delta = off_vec @ src_bone.matrix_local.to_3x3()
                delta /= -100.0 if met_bone.head.x < 0.0 else 100.0
                if met_bone.parent is not None and met_bone.parent.name in met_names and met_bone.children:
                    met_bone.head += delta
                    met_bone.tail += delta

    for fprefix in RIGIFY_FINGER_PREFIXES:
        _match_finger("R", fprefix)
        _match_finger("L", fprefix)

    sp3 = met_armature.edit_bones.get("spine.003")
    sp4 = met_armature.edit_bones.get("spine.004")
    sp5 = met_armature.edit_bones.get("spine.005")
    sp6 = met_armature.edit_bones.get("spine.006")
    if sp3 is not None and sp4 is not None:
        sp3.tail = sp4.head
    if sp4 is not None and sp5 is not None and sp6 is not None:
        sp5.head = (sp4.head + sp6.head) / 2.0

    # Place heel.02, pelvis, and breast from foot vertex group (matching Expy-Kit L788-840)
    left_foot_src = _src_name("foot.L")
    foot_verts: List[int] = []
    foot_ob: Any = None
    for ob in _iter_rigged_meshes(src_object):
        if left_foot_src not in ob.vertex_groups:
            continue
        grouped = _get_group_verts(ob, left_foot_src, threshold=0.8)
        if len(grouped) > len(foot_verts):
            foot_verts = grouped
            foot_ob = ob

    if foot_verts and foot_ob is not None:
        rearest_y = max(foot_ob.data.vertices[v].co[1] for v in foot_verts)
        leftmost_x = max(foot_ob.data.vertices[v].co[0] for v in foot_verts)
        rightmost_x = min(foot_ob.data.vertices[v].co[0] for v in foot_verts)

        for side in ("L", "R"):
            leftmost_x, rightmost_x = rightmost_x, leftmost_x
            heel_bone = met_armature.edit_bones.get(f"heel.02.{side}")
            if heel_bone is not None:
                heel_bone.head.y = rearest_y
                heel_bone.tail.y = rearest_y
                if heel_bone.head.x > 0.0:
                    heel_bone.head.x = leftmost_x
                    heel_bone.tail.x = rightmost_x
                else:
                    heel_bone.head.x = rightmost_x * -1.0
                    heel_bone.tail.x = leftmost_x * -1.0

            spine_bone = met_armature.edit_bones.get("spine")
            pelvis_bone = met_armature.edit_bones.get(f"pelvis.{side}")
            if spine_bone is not None and pelvis_bone is not None:
                pelvis_bone.head = spine_bone.head
                pelvis_bone.tail.z = spine_bone.tail.z

            spine3_bone = met_armature.edit_bones.get("spine.003")
            breast_bone = met_armature.edit_bones.get(f"breast.{side}")
            if spine3_bone is not None and breast_bone is not None:
                breast_bone.head.z = spine3_bone.head.z
                breast_bone.tail.z = spine3_bone.head.z

    if no_face:
        for bone_name in face_bones_to_remove:
            face_bone = met_armature.edit_bones.get(bone_name)
            if face_bone is not None:
                met_armature.edit_bones.remove(face_bone)

    bpy.ops.object.mode_set(mode="POSE")
    for face_met in super_copy_face_bones:
        pb = metarig.pose.bones.get(face_met)
        if pb is not None:
            pb.rigify_type = "basic.super_copy"

    if assign_metarig:
        met_armature.rigify_target_rig = src_object

    metarig.parent = src_object.parent
    return {"FINISHED"}
