"""Unified WidgetPack loader, RootShapes (By Llama) applier, and canonical colors.

All humanoid rigs share Genshin Impact's ``RootShape.blend`` (``default_genshin``,
displayed as ``RootShapes (By Llama)``) as the default WidgetPack. External
extensions may register alternative ``.blend`` or procedural WidgetPacks.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple

from setup_wizard.api.registries import RegistryHub, get_registry_hub

SETUP_WIZARD_ROOT = Path(__file__).resolve().parents[1]
ROOT_SHAPE_BLEND = SETUP_WIZARD_ROOT / "character_rig_setup" / "RootShape.blend"
STANDARD_WIDGET_PREFIX = "SW_WGT_"

ROLE_BONE_PATTERNS: Mapping[str, Tuple[str, ...]] = {
    "root": ("root",),
    "root_mid": ("root.001",),
    "root_inner": ("root.002",),
    "torso": ("torso",),
    "hips": ("hips",),
    "chest": ("chest",),
    "neck": ("neck",),
    "head": ("head",),
    "hand_ik": ("hand_ik.L", "hand_ik.R"),
    "foot_ik": ("foot_ik.L", "foot_ik.R"),
    "pole_arm": ("upper_arm_ik_target.L", "upper_arm_ik_target.R"),
    "pole_leg": ("thigh_ik_target.L", "thigh_ik_target.R"),
    "head_controller": ("head-controller", "head"),
    "eyes": ("eyes", "eye.L", "eye.R"),
    "shoulder": ("shoulder.L", "shoulder.R"),
    "breast": ("breast.L", "breast.R"),
    "props": ("prop.L", "prop.R"),
    "settings": ("plate-settings", "thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R"),
}
STANDARD_WIDGET_ROLES: Tuple[str, ...] = tuple(ROLE_BONE_PATTERNS.keys())


def resolve_widget_pack_object_map(
    available_object_names: Iterable[str],
    role_map: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    """Resolve ``{role_or_bone: object_name}`` from explicit ``role_map`` plus ``SW_WGT_<role>`` auto-detection.

    Explicit entries in ``role_map`` always take precedence. Any standard role
    (or literal bone name) whose object in the ``.blend`` is named
    ``SW_WGT_<role>`` (case-insensitive) is automatically detected.
    """
    resolved: Dict[str, str] = {}
    for k, v in (role_map or {}).items():
        if k and v:
            resolved[str(k)] = str(v)

    lower_to_actual: Dict[str, str] = {}
    for raw_name in available_object_names or ():
        if raw_name:
            name_str = str(raw_name)
            lower_to_actual.setdefault(name_str.lower(), name_str)

    prefix_low = STANDARD_WIDGET_PREFIX.lower()
    for role in STANDARD_WIDGET_ROLES:
        if role in resolved:
            continue
        candidate = lower_to_actual.get(f"{prefix_low}{role.lower()}")
        if candidate is not None:
            resolved[role] = candidate

    # Allow direct bone targeting via SW_WGT_<exact_bone_name> (e.g. SW_WGT_upper_arm_fk.L)
    for raw_name in available_object_names or ():
        if not raw_name:
            continue
        name_str = str(raw_name)
        if name_str.lower().startswith(prefix_low):
            suffix = name_str[len(STANDARD_WIDGET_PREFIX):]
            if not suffix:
                continue
            if any(suffix.lower() == r.lower() for r in STANDARD_WIDGET_ROLES):
                continue
            resolved.setdefault(suffix, name_str)

    return resolved

ROOTSHAPE_EXPECTED_VERTS: Mapping[str, int] = {
    "root plate": 64,
    "root plate.001": 96,
    "root plate.002": 96,
    "foot1": 5,
    "hand": 5,
    "pelvis": 10,
    "pelvis2": 10,
    "hips": 32,
    "chest": 32,
    "neck": 32,
    "setting-circle": 64,
    "head-control-shape": 84,
    "eye controller": 32,
    "eye circle": 48,
}

_EYE_TRACKER_TRIPLETS: Tuple[Tuple[str, str, str], ...] = (
    ("eyetrack", "eyetrack_L", "eyetrack_R"),
    ("CTRL-Eye_Master", "CTRL-Eye.L", "CTRL-Eye.R"),
    ("Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R"),
    ("Eye-Track-Master", "Eye.L", "Eye.R"),
    ("Eyes", "Eye.L", "Eye.R"),
)

# Canonical RootShapes (By Llama) bone colors (verified against collei-genshin.blend & rig_script.py).
ROOTSHAPES_SELECT_COLOR: Tuple[float, float, float] = (0.596, 0.898, 1.00)
ROOTSHAPES_ACTIVE_COLOR: Tuple[float, float, float] = (0.769, 1.00, 1.00)
COLOR_ROOT: Tuple[float, float, float] = (0.0, 1.0, 0.169)
COLOR_TORSO: Tuple[float, float, float] = (1.0, 0.867, 0.0)
COLOR_LIMBS_L: Tuple[float, float, float] = (1.0, 0.0, 1.0)
COLOR_LIMBS_R: Tuple[float, float, float] = (0.0, 0.839, 1.0)
COLOR_FK: Tuple[float, float, float] = (0.376, 0.78, 0.208)
COLOR_TWEAKS: Tuple[float, float, float] = (0.22, 0.498, 0.784)
COLOR_FINGERS_MASTER: Tuple[float, float, float] = (0.984, 0.537, 0.337)
COLOR_EYE_TRACK: Tuple[float, float, float] = (1.0, 0.0, 0.0)

_ROOT_COLOR_BONES = frozenset({
    "root", "root.001", "root.002", "root-outer", "root-inner", "plate-settings",
})
_TORSO_COLOR_BONES = frozenset({
    "torso", "torso.001", "torso.002", "torso-inner", "torso-outer", "torso_pivot.002",
    "hips", "chest", "neck", "head", "head-controller", "breast.L", "breast.R",
    "Bip001Neck", "Bip001Head",
})
_LIMBS_L_COLOR_BONES = frozenset({
    "hand_ik.L", "hand_ik_pivot.L", "hand_ik_wrist.L", "hand-ik-pivot-L", "hand-ik-L",
    "upper_arm_ik_target.L", "VIS-upper_arm_ik_target.L", "VIS_upper_arm_ik_pole.L",
    "shoulder.L", "upper_arm_parent.L", "upper_arm_ik.L", "forearm_tweak-pin.L", "prop.L",
    "foot_ik.L", "foot_ik_pivot.L", "foot_ik_sub.L", "ik-pivot-L", "ik-sub-pivot-L",
    "toe_ik.L", "foot_spin_ik.L", "foot_heel_ik.L",
    "thigh_ik_target.L", "VIS-thigh_ik_target.L", "VIS_thigh_ik_pole.L",
    "thigh_parent.L", "thigh_ik.L", "shin_tweak-pin.L",
})
_LIMBS_R_COLOR_BONES = frozenset({
    "hand_ik.R", "hand_ik_pivot.R", "hand_ik_wrist.R", "hand-ik-pivot-R", "hand-ik-R",
    "upper_arm_ik_target.R", "VIS-upper_arm_ik_target.R", "VIS_upper_arm_ik_pole.R",
    "shoulder.R", "upper_arm_parent.R", "upper_arm_ik.R", "forearm_tweak-pin.R", "prop.R",
    "foot_ik.R", "foot_ik_pivot.R", "foot_ik_sub.R", "ik-pivot-R", "ik-sub-pivot-R",
    "toe_ik.R", "foot_spin_ik.R", "foot_heel_ik.R",
    "thigh_ik_target.R", "VIS-thigh_ik_target.R", "VIS_thigh_ik_pole.R",
    "thigh_parent.R", "thigh_ik.R", "shin_tweak-pin.R",
})
_GENSHIN_EYE_TRACK_BONES = frozenset({
    "eyetrack", "eyetrack_L", "eyetrack_R",
    "CTRL-Eye_Master", "CTRL-Eye.L", "CTRL-Eye.R",
    "Eye-Track-Master", "Eye-Scale-Control.L", "Eye-Scale-Control.R",
    "Eyes",
})

_FINGERS_MASTER_RE = re.compile(r"^(thumb|f_index|f_middle|f_ring|f_pinky)\.01_(master|ik)\.[LR]$")
_FK_LIMB_RE = re.compile(r"^(upper_arm|forearm|hand|thigh|shin|foot|toe)_fk\.[LR]$")
_FINGER_DETAIL_RE = re.compile(r"^(thumb|f_index|f_middle|f_ring|f_pinky)\.0[123]\.[LR](\.001)?$")
_TORSO_FK_TWEAK_RE = re.compile(
    r"^(spine_fk|Spine\d*_fk|Bip001Neck\._fk|Bip001Head\._fk|tweak_spine|tweak_Spine|tweak_Pelvis|tweak_neck).*"
)
_LIMB_TWEAK_RE = re.compile(r"^(upper_arm|forearm|hand|thigh|shin|foot)_tweak\.[LR](\.001)?$")


def resolve_rootshapes_bone_color(bone_name: str) -> Optional[Tuple[float, float, float]]:
    """Return the canonical RootShapes (By Llama) normal RGB color for ``bone_name``, or ``None``."""
    if bone_name in _ROOT_COLOR_BONES:
        return COLOR_ROOT
    if bone_name in _TORSO_COLOR_BONES:
        return COLOR_TORSO
    if bone_name in _LIMBS_L_COLOR_BONES:
        return COLOR_LIMBS_L
    if bone_name in _LIMBS_R_COLOR_BONES:
        return COLOR_LIMBS_R
    if bone_name in ("palm.L", "palm.R") or _FINGERS_MASTER_RE.match(bone_name):
        return COLOR_FINGERS_MASTER
    if _FK_LIMB_RE.match(bone_name) or _FINGER_DETAIL_RE.match(bone_name):
        return COLOR_FK
    if _TORSO_FK_TWEAK_RE.match(bone_name) or _LIMB_TWEAK_RE.match(bone_name):
        return COLOR_TWEAKS
    if bone_name in _GENSHIN_EYE_TRACK_BONES:
        return COLOR_EYE_TRACK
    return None


def batch_load_blend_objects(
    blend_path: str,
    object_names: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Load objects from ``blend_path`` in a SINGLE ``bpy.data.libraries.load`` call."""
    import bpy

    loaded: Dict[str, Any] = {}
    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        if object_names is None:
            wanted = list(data_from.objects)
        else:
            wanted_set = set(object_names)
            wanted = [name for name in data_from.objects if name in wanted_set]
        data_to.objects = wanted

    for obj in data_to.objects:
        if obj is not None:
            loaded[obj.name] = obj
    return loaded


def _get_target_wgts_collection(rig: Any) -> Any:
    import bpy

    try:
        from setup_wizard.character_rig_setup.pole_targets import _widget_collection

        coll = _widget_collection(rig)
        if coll is not None:
            return coll
    except Exception:
        pass
    users = getattr(rig, "users_collection", None) or ()
    if users:
        return users[0]
    return bpy.context.scene.collection


def _link_widget_to_collection(obj: Any, target_coll: Any) -> None:
    import bpy

    if obj is None or target_coll is None:
        return
    if obj.name not in target_coll.objects:
        try:
            target_coll.objects.link(obj)
        except Exception:
            pass
    scene_coll = getattr(getattr(bpy, "context", None), "scene", None)
    root_coll = getattr(scene_coll, "collection", None)
    if root_coll is not None and root_coll != target_coll and obj.name in root_coll.objects:
        try:
            root_coll.objects.unlink(obj)
        except Exception:
            pass
    try:
        obj.hide_render = True
    except Exception:
        pass


def _is_object_referenced_by_armature(obj: Any) -> bool:
    import bpy

    for o in bpy.data.objects:
        if o.type == "ARMATURE" and getattr(o, "pose", None):
            for pb in o.pose.bones:
                if getattr(pb, "custom_shape", None) == obj:
                    return True
    return False


def _ensure_rootshape_widgets(
    rig: Any,
    blend_path: str,
    names: Iterable[str],
) -> Dict[str, Any]:
    """Ensure canonical RootShape objects exist with matching vertex counts, loading missing in one pass."""
    import bpy

    unique_names = list(dict.fromkeys(names))
    resolved: Dict[str, Any] = {}
    missing: list[str] = []

    for shape_name in unique_names:
        existing = bpy.data.objects.get(shape_name)
        expected = ROOTSHAPE_EXPECTED_VERTS.get(shape_name)
        bad = False
        if existing is not None:
            if existing.type != "MESH" or getattr(existing, "data", None) is None:
                bad = True
            elif expected is not None:
                try:
                    bad = len(existing.data.vertices) != expected
                except Exception:
                    bad = False
        if existing is not None and not bad:
            resolved[shape_name] = existing
            continue
        if existing is not None and bad:
            try:
                if _is_object_referenced_by_armature(existing):
                    existing.name = f"{shape_name}.FP-BAD"
                else:
                    bpy.data.objects.remove(existing, do_unlink=True)
            except Exception:
                pass
        missing.append(shape_name)

    if missing and blend_path and Path(blend_path).is_file():
        target_coll = _get_target_wgts_collection(rig)
        try:
            loaded = batch_load_blend_objects(blend_path, missing)
        except Exception as exc:
            print(f"[WIDGET PACK] Error loading RootShape widgets from '{blend_path}': {exc}")
            loaded = {}
        for shape_name in missing:
            obj = loaded.get(shape_name) or bpy.data.objects.get(shape_name)
            if obj is not None:
                _link_widget_to_collection(obj, target_coll)
                resolved[shape_name] = obj

    return resolved


def _has_shape(pb: Any, expected_verts: int, name_tokens: Sequence[str]) -> bool:
    cs = getattr(pb, "custom_shape", None)
    if cs is None or getattr(cs, "type", None) != "MESH" or getattr(cs, "data", None) is None:
        return False
    low = cs.name.lower()
    base = re.sub(r"\.\d+$", "", low)
    if base.startswith("wgt-"):
        return False
    try:
        if len(cs.data.vertices) != expected_verts:
            return False
    except Exception:
        return False
    return any(tok in low for tok in name_tokens)


def _is_wuwa_on_face_rig(rig: Any) -> bool:
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    return bool(rig.get("ww_face_rig_version")) or (pose_bones is not None and "EyeTracker" in pose_bones)


def _anchor_rot_inv(pb: Any) -> Any:
    anchor = pb.custom_shape_transform or pb
    return anchor.bone.matrix_local.to_3x3().normalized().inverted()


def _set_world_basis(pb: Any, target_world_basis: Any) -> None:
    local_rot = _anchor_rot_inv(pb) @ target_world_basis
    pb.custom_shape_rotation_euler = local_rot.to_euler("XYZ")


def _widget_armature_bounds(pb: Any) -> Optional[Tuple[Any, Any, Any, Any]]:
    from mathutils import Vector

    cs = getattr(pb, "custom_shape", None)
    if cs is None or getattr(cs, "type", None) != "MESH" or not cs.data.vertices:
        return None
    anchor = pb.custom_shape_transform or pb
    bmat = anchor.bone.matrix_local
    sz = anchor.bone.length if pb.use_custom_shape_bone_size else 1.0
    rot = pb.custom_shape_rotation_euler.to_matrix()
    sc = pb.custom_shape_scale_xyz
    tr = pb.custom_shape_translation
    pts = [
        bmat @ (tr + rot @ Vector((v.co.x * sc.x * sz, v.co.y * sc.y * sz, v.co.z * sc.z * sz)))
        for v in cs.data.vertices
    ]
    low = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    return low, high, (low + high) * 0.5, high - low


def _clean_bone_collections(
    rig: Any,
    bone_name: str,
    remove_names: Sequence[str] = (),
) -> None:
    bone = rig.data.bones.get(bone_name)
    if bone is None or not remove_names:
        return
    remove_set = set(remove_names)
    current = list(getattr(bone, "collections", ()))
    remaining = [c for c in current if c.name not in remove_set]
    if not remaining:
        return
    for coll in current:
        if coll.name in remove_set:
            try:
                coll.unassign(bone)
            except Exception:
                pass


def _assign_bone_to_single_collection(
    rig: Any,
    bone_name: str,
    target_name: str,
    *,
    default_visible: Optional[bool] = None,
) -> bool:
    arm_data = getattr(rig, "data", None)
    bones = getattr(arm_data, "bones", None)
    collections = getattr(arm_data, "collections", None)
    if bones is None or collections is None:
        return False
    bone = bones.get(bone_name)
    if bone is None:
        return False
    target = collections.get(target_name)
    if target is None:
        target = collections.new(target_name)
        if default_visible is not None:
            target.is_visible = default_visible
    changed = False
    for coll in list(getattr(bone, "collections", ())):
        if coll != target:
            try:
                coll.unassign(bone)
                changed = True
            except Exception:
                pass
    if all(coll != target for coll in getattr(bone, "collections", ())):
        try:
            target.assign(bone)
            changed = True
        except Exception:
            pass
    return changed


def _organize_mch_bones_to_other(rig: Any) -> int:
    arm_data = getattr(rig, "data", None)
    bones = getattr(arm_data, "bones", None)
    collections = getattr(arm_data, "collections", None)
    if bones is None or collections is None:
        return 0
    other_coll = collections.get("Other") or collections.get("Others")
    if other_coll is None:
        other_coll = collections.new("Other")
        other_coll.is_visible = False
    updated = 0
    for bone in bones:
        if not (
            bone.name.startswith(("MCH-", "mch-"))
            or bone.name in ("Eye-Track-Follow.L", "Eye-Track-Follow.R")
        ):
            continue
        current = list(getattr(bone, "collections", ()))
        if not current or any(c.name not in ("Other", "Others") for c in current):
            for coll in current:
                try:
                    coll.unassign(bone)
                except Exception:
                    pass
            try:
                other_coll.assign(bone)
                updated += 1
            except Exception:
                pass
    return updated


def _find_eye_tracker_triplet(pose_bones: Any) -> Optional[Tuple[str, str, str]]:
    for master, left, right in _EYE_TRACKER_TRIPLETS:
        if master in pose_bones:
            return (master, left, right)
    return None


def _set_custom_rgb(pb: Any, rgb: Tuple[float, float, float]) -> bool:
    if pb is None or not hasattr(pb, "color"):
        return False
    try:
        pb.color.palette = "CUSTOM"
        pb.color.custom.normal = rgb
        pb.color.custom.select = ROOTSHAPES_SELECT_COLOR
        pb.color.custom.active = ROOTSHAPES_ACTIVE_COLOR
        return True
    except Exception:
        return False


def _align_foot_widget(rig: Any, pb: Any, side: str, meshes: Sequence[Any]) -> None:
    from mathutils import Vector

    anchor = pb.custom_shape_transform or pb
    anchor_mat = anchor.bone.matrix_local
    anchor_rot = anchor_mat.to_3x3().normalized()
    anchor_rot_inv = anchor_rot.inverted()

    # Keep the foot outline flat/world-aligned regardless of anchor bone roll.
    pb.custom_shape_rotation_euler = anchor_rot_inv.to_euler("XYZ")

    shape = pb.custom_shape
    if not shape or shape.type != "MESH" or not shape.data.vertices:
        return

    rig_inverse = rig.matrix_world.inverted()
    anchor_inverse = anchor_mat.inverted()

    foot_names = set()
    for base in (
        f"DEF-foot.{side}", f"ORG-foot.{side}", f"foot.{side}",
        f"DEF-toe.{side}", f"ORG-toe.{side}", f"ORG-toe_ik.{side}", f"DEF-toe_ik.{side}",
    ):
        db = rig.data.bones.get(base)
        if db is not None:
            foot_names.add(db.name)
            for child in db.children_recursive:
                foot_names.add(child.name)

    points = []
    if foot_names and meshes:
        for mesh in meshes:
            indices = {g.index for g in mesh.vertex_groups if g.name in foot_names}
            if not indices:
                continue
            transform = anchor_inverse @ rig_inverse @ mesh.matrix_world
            for v in mesh.data.vertices:
                w = sum(g.weight for g in v.groups if g.group in indices)
                if w > 0.2:
                    points.append(transform @ v.co)

    if points:
        low = Vector(tuple(min(p[a] for p in points) for a in range(3)))
        high = Vector(tuple(max(p[a] for p in points) for a in range(3)))
        target = (low + high) * 0.5
        target.z = low.z - max((high.y - low.y) * 0.01, 1e-5)

        rotation = pb.custom_shape_rotation_euler.to_matrix()
        scale = pb.custom_shape_scale_xyz
        size = anchor.length if pb.use_custom_shape_bone_size else 1.0
        displayed = [
            rotation @ Vector(tuple(v.co[a] * scale[a] * size for a in range(3)))
            for v in shape.data.vertices
        ]
        center = Vector(tuple(
            (min(p[a] for p in displayed) + max(p[a] for p in displayed)) * 0.5
            for a in range(3)
        ))
        pb.custom_shape_translation = target - center
    else:
        down = Vector((0.0, 0.0, -anchor_mat.translation.z))
        pb.custom_shape_translation = anchor_rot_inv @ down


def _align_hand_widget(rig: Any, pb: Any, side: str) -> None:
    from mathutils import Matrix

    pb.use_custom_shape_bone_size = False
    pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)

    def _find_bone(*names: str) -> Any:
        for n in names:
            b = rig.data.bones.get(n)
            if b is not None:
                return b
        return None

    index_b = _find_bone(f"DEF-f_index.01.{side}", f"ORG-f_index.01.{side}")
    pinky_b = _find_bone(f"DEF-f_pinky.01.{side}", f"ORG-f_pinky.01.{side}")
    middle_b = _find_bone(f"DEF-f_middle.03.{side}", f"ORG-f_middle.03.{side}")
    if not (index_b and pinky_b and middle_b):
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        return

    anchor = pb.custom_shape_transform or pb
    wrist = anchor.bone.head_local
    forward = middle_b.tail_local - wrist
    width = pinky_b.head_local - index_b.head_local
    if forward.length < 1e-6 or width.length < 1e-6:
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        return

    forward.normalize()
    width -= forward * width.dot(forward)
    if width.length < 1e-6:
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        return

    width.normalize()
    if side == "R":
        width.negate()
    normal = forward.cross(width).normalized()
    palm_frame = Matrix((normal, forward, width)).transposed()
    inverse = anchor.bone.matrix_local.to_3x3().normalized().inverted()
    local_frame = inverse @ palm_frame
    pb.custom_shape_rotation_euler = local_frame.to_euler("XYZ")
    pb.custom_shape_translation = inverse @ (normal * 0.025)


def _align_torso_widget(rig: Any, pb: Any) -> None:
    from mathutils import Vector

    lower = rig.data.bones.get("ORG-spine.001") or rig.data.bones.get("ORG-Spine")
    upper = rig.data.bones.get("ORG-spine.003") or rig.data.bones.get("ORG-Spine2")
    shape = pb.custom_shape
    if lower is None or upper is None or shape is None or shape.type != "MESH" or not shape.data.vertices:
        pb.custom_shape_translation = (0.0, 0.0, 0.0)
        return

    target = (lower.head_local + upper.head_local) * 0.5
    anchor = pb.custom_shape_transform or pb
    center = Vector(tuple(
        (min(v.co[i] for v in shape.data.vertices) + max(v.co[i] for v in shape.data.vertices)) * 0.5
        for i in range(3)
    ))
    center = Vector(tuple(center[i] * pb.custom_shape_scale_xyz[i] for i in range(3)))
    center = pb.custom_shape_rotation_euler.to_matrix() @ center
    pb.custom_shape_translation = (anchor.bone.matrix_local.inverted() @ target) - center


def retire_duplicate_eyetrack_for_on_face_rig(rig: Any) -> int:
    """Hide duplicate Genshin/legacy eye trackers when a WuWa on-face rig provides EyeTracker/Eye.L/Eye.R.

    If bone-driven eye constraints target ``eyetrack`` / ``eyetrack_L`` / ``eyetrack_R``,
    bridges gaze location and uniform X-scale from the on-face controls onto the hidden
    followers so eye bones continue tracking without rest-pose drift or blink squishing.
    """
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None or not _is_wuwa_on_face_rig(rig):
        return 0

    duplicate_names = ("eyetrack", "eyetrack_L", "eyetrack_R", "Eye-Track-Master")
    present_dupes = [name for name in duplicate_names if name in pose_bones]
    if not present_dupes:
        return 0

    legacy_targets = {"eyetrack", "eyetrack_L", "eyetrack_R"}
    has_eye_bone_driver = any(
        getattr(con, "subtarget", "") in legacy_targets
        for pb in pose_bones
        for con in getattr(pb, "constraints", ())
    )

    updated = 0
    if has_eye_bone_driver:
        for follower_name, gaze_driver in (
            ("eyetrack", "EyeTracker"),
            ("eyetrack_L", "Eye.L"),
            ("eyetrack_R", "Eye.R"),
        ):
            follower_pb = pose_bones.get(follower_name)
            if follower_pb is None or gaze_driver not in pose_bones:
                continue
            for con in list(follower_pb.constraints):
                if getattr(con, "name", "").startswith("SW_OnFace_"):
                    follower_pb.constraints.remove(con)

            gaze_con = follower_pb.constraints.new("TRANSFORM")
            gaze_con.name = "SW_OnFace_Gaze"
            gaze_con.target = rig
            gaze_con.subtarget = gaze_driver
            gaze_con.owner_space = "LOCAL"
            gaze_con.target_space = "LOCAL"
            gaze_con.map_from = "LOCATION"
            gaze_con.map_to = "LOCATION"
            gaze_con.use_motion_extrapolate = True
            gaze_con.mix_mode = "ADD"
            gaze_con.from_min_x = -0.1
            gaze_con.from_max_x = 0.1
            gaze_con.to_min_x = -0.35
            gaze_con.to_max_x = 0.35
            gaze_con.from_min_y = -0.1
            gaze_con.from_max_y = 0.1
            gaze_con.to_min_y = -0.35
            gaze_con.to_max_y = 0.35
            gaze_con.map_to_x_from = "X"
            gaze_con.map_to_y_from = "Y"
            gaze_con.map_to_z_from = "Z"

            scale_driver = "EyeScale" if follower_name == "eyetrack" else gaze_driver
            if scale_driver in pose_bones:
                scale_con = follower_pb.constraints.new("TRANSFORM")
                scale_con.name = "SW_OnFace_Scale"
                scale_con.target = rig
                scale_con.subtarget = scale_driver
                scale_con.owner_space = "LOCAL"
                scale_con.target_space = "LOCAL"
                scale_con.map_from = "SCALE"
                scale_con.map_to = "SCALE"
                scale_con.mix_mode_scale = "MULTIPLY"
                scale_con.use_motion_extrapolate = True
                scale_con.from_min_x = 0.5
                scale_con.from_max_x = 1.5
                scale_con.to_min_x = 0.5
                scale_con.to_max_x = 1.5
                scale_con.to_min_y = 0.5
                scale_con.to_max_y = 1.5
                scale_con.to_min_z = 0.5
                scale_con.to_max_z = 1.5
                scale_con.map_to_x_from = "X"
                scale_con.map_to_y_from = "X"
                scale_con.map_to_z_from = "X"
            updated += 1

    for bname in present_dupes:
        pb = pose_bones[bname]
        _assign_bone_to_single_collection(rig, bname, "Other", default_visible=False)
        pb.custom_shape = None
        pb.bone.hide = True
        pb.bone.hide_select = True
        updated += 1

    return updated


def apply_rootshapes_colors(rig: Any) -> int:
    """Apply canonical RootShapes (By Llama) bone colors without touching face rigs or secondary bones."""
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

    is_wuwa_face = _is_wuwa_on_face_rig(rig)
    updated = 0
    for pb in pose_bones:
        if is_wuwa_face and pb.name in ("eyetrack", "eyetrack_L", "eyetrack_R"):
            continue
        color = resolve_rootshapes_bone_color(pb.name)
        if color is None and not is_wuwa_face and pb.name in ("Eye.L", "Eye.R"):
            color = COLOR_EYE_TRACK
        if color is None:
            continue
        if _set_custom_rgb(pb, color):
            updated += 1
    return updated


def apply_rootshapes_pack(rig: Any, blend_path: Optional[str] = None) -> int:
    """Ensure canonical RootShapes (By Llama) shapes, orientations, positions, collections, and colors."""
    import bpy
    from mathutils import Matrix, Vector

    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

    is_wuwa_face = _is_wuwa_on_face_rig(rig)
    eye_triplet = None if is_wuwa_face else _find_eye_tracker_triplet(pose_bones)

    path = str(blend_path or ROOT_SHAPE_BLEND)
    needed: list[str] = []

    def _need(bname: str, shape_name: str, expected_verts: int, tokens: Sequence[str]) -> bool:
        pb = pose_bones.get(bname)
        if pb is None:
            return False
        if _has_shape(pb, expected_verts, tokens):
            return False
        needed.append(shape_name)
        return True

    need_root = _need("root", "root plate", 64, ("root plate",))
    need_root1 = _need("root.001", "root plate.001", 96, ("root plate.001",))
    need_root2 = _need("root.002", "root plate.002", 96, ("root plate.002",))
    need_foot_l = _need("foot_ik.L", "foot1", 5, ("foot1",))
    need_foot_r = _need("foot_ik.R", "foot1", 5, ("foot1",))
    need_hand_l = _need("hand_ik.L", "hand", 5, ("hand",))
    need_hand_r = _need("hand_ik.R", "hand", 5, ("hand",))
    need_torso = _need("torso", "pelvis2", 10, ("pelvis",))
    need_hips = _need("hips", "hips", 32, ("hips",))
    need_chest = _need("chest", "chest", 32, ("chest",))
    need_neck = _need("neck", "neck", 32, ("neck",))
    need_head = _need("head", "neck", 32, ("neck",))
    need_hc = _need("head-controller", "head-control-shape", 84, ("head-control-shape",))
    need_plate_settings = _need("plate-settings", "setting-circle", 64, ("setting-circle",))
    need_settings: dict[str, bool] = {
        bn: _need(bn, "setting-circle", 64, ("setting-circle",))
        for bn in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R")
    }
    need_eye_master = False
    need_eye_l = False
    need_eye_r = False
    if eye_triplet is not None:
        m_name, l_name, r_name = eye_triplet
        need_eye_master = _need(m_name, "eye controller", 32, ("eye controller",))
        need_eye_l = _need(l_name, "eye circle", 48, ("eye circle",))
        need_eye_r = _need(r_name, "eye circle", 48, ("eye circle",))

    shapes = _ensure_rootshape_widgets(rig, path, needed) if needed else {}
    updated = 0

    # Shared world-space target bases matching Genshin Impact
    target_front = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0))).transposed()
    thigh_l_basis = Matrix(((0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0))).transposed()
    thigh_r_basis = Matrix(((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))).transposed()
    arm_y = Vector((0.0, -1.0, 0.0))
    arm_l_n = Vector((0.78, 0.0, 0.625)).normalized()
    arm_r_n = Vector((-0.78, 0.0, 0.625)).normalized()
    arm_l_basis = Matrix((arm_y.cross(arm_l_n).normalized(), arm_y, arm_l_n)).transposed()
    arm_r_basis = Matrix((arm_y.cross(arm_r_n).normalized(), arm_y, arm_r_n)).transposed()
    limb_bases = {
        "thigh_parent.L": thigh_l_basis,
        "thigh_parent.R": thigh_r_basis,
        "upper_arm_parent.L": arm_l_basis,
        "upper_arm_parent.R": arm_r_basis,
    }

    # 1. Root trio (always enforce canonical scale=1, bone_size=False)
    for do_set, bname, sname in (
        (need_root, "root", "root plate"),
        (need_root1, "root.001", "root plate.001"),
        (need_root2, "root.002", "root plate.002"),
    ):
        pb = pose_bones.get(bname)
        if pb is None:
            continue
        if do_set and sname in shapes:
            pb.custom_shape = shapes[sname]
        if pb.custom_shape is not None and _has_shape(pb, ROOTSHAPE_EXPECTED_VERTS[sname], (sname,)):
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            pb.custom_shape_translation = (0.0, 0.0, 0.0)
            pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
            updated += 1

    # 2. Feet
    meshes = []
    if need_foot_l or need_foot_r:
        meshes = [
            obj for obj in bpy.data.objects
            if obj.type == "MESH" and any(m.type == "ARMATURE" and m.object == rig for m in obj.modifiers)
        ]
    for do_set, side in ((need_foot_l, "L"), (need_foot_r, "R")):
        bname = f"foot_ik.{side}"
        pb = pose_bones.get(bname)
        if pb is None:
            continue
        if do_set and "foot1" in shapes:
            pb.custom_shape = shapes["foot1"]
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (-1.0, 1.0, 1.0) if side == "R" else (1.0, 1.0, 1.0)
            _align_foot_widget(rig, pb, side, meshes)
            updated += 1
        elif side == "R" and _has_shape(pb, 5, ("foot1",)):
            sx, sy, sz = pb.custom_shape_scale_xyz
            if sx > 0:
                pb.custom_shape_scale_xyz = (-abs(sx), sy, sz)
                updated += 1

    # 3. Hands
    for do_set, side in ((need_hand_l, "L"), (need_hand_r, "R")):
        pb = pose_bones.get(f"hand_ik.{side}")
        if pb is None:
            continue
        if do_set and "hand" in shapes:
            pb.custom_shape = shapes["hand"]
            _align_hand_widget(rig, pb, side)
            updated += 1
        elif _has_shape(pb, 5, ("hand",)):
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            updated += 1

    # 4. Torso
    if need_torso and "pelvis2" in shapes:
        pb = pose_bones["torso"]
        pb.custom_shape = shapes["pelvis2"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
        _align_torso_widget(rig, pb)
        updated += 1

    # 5. Hips
    hips_pb = pose_bones.get("hips")
    if hips_pb is not None:
        was_bs = bool(hips_pb.use_custom_shape_bone_size)
        if need_hips and "hips" in shapes:
            hips_pb.custom_shape = shapes["hips"]
        if _has_shape(hips_pb, 32, ("hips",)):
            hips_pb.use_custom_shape_bone_size = False
            hips_pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            if need_hips or was_bs or abs(hips_pb.custom_shape_rotation_euler.x - 1.309) > 0.25:
                hips_pb.custom_shape_translation = (0.0, -0.04, 0.044)
                hips_pb.custom_shape_rotation_euler = (1.309, 0.0, 0.0)
            updated += 1

    # 6. Chest
    chest_pb = pose_bones.get("chest")
    if chest_pb is not None:
        was_bs = bool(chest_pb.use_custom_shape_bone_size)
        if need_chest and "chest" in shapes:
            chest_pb.custom_shape = shapes["chest"]
        if _has_shape(chest_pb, 32, ("chest",)):
            chest_pb.use_custom_shape_bone_size = False
            chest_pb.custom_shape_scale_xyz = (0.6, 0.6, 0.6)
            if need_chest or was_bs or abs(chest_pb.custom_shape_rotation_euler.x - 1.5708) > 0.25:
                chest_pb.custom_shape_translation = (0.0, 0.18, 0.0)
                chest_pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
            _clean_bone_collections(rig, "chest", remove_names=("Other",))
            updated += 1

    # 7. Neck (handles arbitrary bone roll such as WuWa's 90°-rolled neck)
    neck_pb = pose_bones.get("neck")
    if neck_pb is not None:
        was_bs = bool(neck_pb.use_custom_shape_bone_size)
        if need_neck and "neck" in shapes:
            neck_pb.custom_shape = shapes["neck"]
        if _has_shape(neck_pb, 32, ("neck",)):
            neck_pb.use_custom_shape_bone_size = False
            neck_pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            if need_neck or was_bs or abs(neck_pb.custom_shape_rotation_euler.x - 1.5708) > 0.25:
                neck_pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
                local_fwd = _anchor_rot_inv(neck_pb) @ Vector((0.0, -0.007, 0.0))
                neck_pb.custom_shape_translation = Vector((0.0, 0.035, 0.0)) + local_fwd
            updated += 1

    # 8. Head (canonical Genshin neck ring at scale 1.65, flat horizontal world orientation)
    head_pb = pose_bones.get("head")
    if head_pb is not None:
        if need_head and "neck" in shapes:
            head_pb.custom_shape = shapes["neck"]
        if _has_shape(head_pb, 32, ("neck",)):
            head_pb.use_custom_shape_bone_size = False
            head_pb.custom_shape_scale_xyz = (1.65, 1.65, 1.65)
            head_horiz_basis = Matrix(((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))).transposed()
            _set_world_basis(head_pb, head_horiz_basis)
            head_pb.custom_shape_translation = _anchor_rot_inv(head_pb) @ Vector((0.0, 0.0, 0.255))
            updated += 1

    # 9. Settings gears (plate-settings upright facing -Y at 0.8; limb gears lateral at 0.5)
    sc_obj = shapes.get("setting-circle") or bpy.data.objects.get("setting-circle")
    plate_pb = pose_bones.get("plate-settings")
    if plate_pb is not None:
        if need_plate_settings and sc_obj is not None:
            plate_pb.custom_shape = sc_obj
        if _has_shape(plate_pb, 64, ("setting-circle",)):
            plate_pb.use_custom_shape_bone_size = False
            plate_pb.custom_shape_scale_xyz = (0.8, 0.8, 0.8)
            _set_world_basis(plate_pb, target_front)
            if abs(plate_pb.custom_shape_translation.y + 0.1) < 0.02:
                plate_pb.custom_shape_translation = (0.0, -0.1, 0.0)
            else:
                plate_pb.custom_shape_translation = (0.0, 0.0, 0.0)
            _clean_bone_collections(rig, "plate-settings", remove_names=("Face",))
            updated += 1

    for bn, do_set in need_settings.items():
        pb = pose_bones.get(bn)
        if pb is None:
            continue
        if do_set and sc_obj is not None:
            pb.custom_shape = sc_obj
        if _has_shape(pb, 64, ("setting-circle",)):
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (0.5, 0.5, 0.5)
            pb.custom_shape_translation = (0.0, 0.0, 0.0)
            _set_world_basis(pb, limb_bases[bn])
            updated += 1

    # 10. Eye tracker unification (all non-WuWa games with eye-tracker controls)
    eye_master_pb = None
    if eye_triplet is not None:
        m_name, l_name, r_name = eye_triplet
        eye_master_pb = pose_bones.get(m_name)
        eye_l_pb = pose_bones.get(l_name)
        eye_r_pb = pose_bones.get(r_name)
        ec_obj = shapes.get("eye controller") or bpy.data.objects.get("eye controller")
        eo_obj = shapes.get("eye circle") or bpy.data.objects.get("eye circle")

        if m_name == "eyetrack" and not (need_eye_master or need_eye_l or need_eye_r):
            # Preserve exact Genshin/Milastra goggle scales; just enforce upright front & Red color
            for epb in (eye_master_pb, eye_l_pb, eye_r_pb):
                if epb is not None and epb.custom_shape is not None:
                    _set_world_basis(epb, target_front)
                    _set_custom_rgb(epb, COLOR_EYE_TRACK)
                    updated += 1
        elif eye_master_pb is not None:
            if eye_l_pb is not None and eye_r_pb is not None:
                sep = abs(eye_l_pb.bone.head_local.x - eye_r_pb.bone.head_local.x) * 0.5
            else:
                sep = 0.028
            circle_r = min(0.020, max(0.014, sep * 0.72))
            half_w = max(0.065, sep + circle_r + 0.014)
            scale_y = half_w * (0.050 / 0.065)

            if need_eye_master and ec_obj is not None:
                eye_master_pb.custom_shape = ec_obj
            if _has_shape(eye_master_pb, 32, ("eye controller",)):
                eye_master_pb.use_custom_shape_bone_size = False
                eye_master_pb.custom_shape_scale_xyz = (half_w, scale_y, 1.0)
                eye_master_pb.custom_shape_translation = (0.0, 0.0, 0.0)
                _set_world_basis(eye_master_pb, target_front)
                _set_custom_rgb(eye_master_pb, COLOR_EYE_TRACK)
                updated += 1

            for do_set, epb in ((need_eye_l, eye_l_pb), (need_eye_r, eye_r_pb)):
                if epb is None:
                    continue
                if do_set and eo_obj is not None:
                    epb.custom_shape = eo_obj
                if _has_shape(epb, 48, ("eye circle",)):
                    epb.use_custom_shape_bone_size = False
                    epb.custom_shape_scale_xyz = (circle_r, circle_r, circle_r)
                    epb.custom_shape_translation = (0.0, 0.0, 0.0)
                    _set_world_basis(epb, target_front)
                    _set_custom_rgb(epb, COLOR_EYE_TRACK)
                    updated += 1

        # All eye tracker controls belong exclusively to the canonical 'Face' collection
        for ename in (m_name, l_name, r_name):
            if _assign_bone_to_single_collection(rig, ename, "Face"):
                updated += 1

    # 11. Head controller (run AFTER eye tracker so bounds match final unified goggle)
    hc_pb = pose_bones.get("head-controller")
    if hc_pb is not None:
        if need_hc and "head-control-shape" in shapes:
            hc_pb.custom_shape = shapes["head-control-shape"]
        if _has_shape(hc_pb, 84, ("head-control-shape",)):
            preserve_gi_hc = False
            if eye_triplet is not None and eye_triplet[0] == "eyetrack" and eye_master_pb is not None:
                hc_bounds = _widget_armature_bounds(hc_pb)
                eye_bounds = _widget_armature_bounds(eye_master_pb)
                if hc_bounds and eye_bounds:
                    _, _, hc_ctr, hc_span_v = hc_bounds
                    _, _, eye_ctr, _ = eye_bounds
                    if (
                        0.025 <= hc_span_v.x <= 0.038
                        and hc_ctr.z < eye_ctr.z
                        and abs(hc_ctr.y - eye_ctr.y) < 0.01
                    ):
                        preserve_gi_hc = True

            _set_world_basis(hc_pb, target_front)
            if not preserve_gi_hc:
                head_b = rig.data.bones.get("head")
                head_z = head_b.head_local.z if head_b is not None else 1.40
                height_factor = min(1.30, max(0.85, head_z / 1.40))
                hc_scale = 0.017 * height_factor
                hc_span = 2.0 * hc_scale
                hc_pb.use_custom_shape_bone_size = False
                hc_pb.custom_shape_scale_xyz = (hc_scale, hc_scale, hc_scale)

                verts = hc_pb.custom_shape.data.vertices
                mesh_c = Vector(tuple(
                    (min(v.co[i] for v in verts) + max(v.co[i] for v in verts)) * 0.5
                    for i in range(3)
                )) if verts else Vector((0.0, 1.8089, 0.0))
                rot_mat = hc_pb.custom_shape_rotation_euler.to_matrix()
                anchor = hc_pb.custom_shape_transform or hc_pb

                if eye_master_pb is not None and not is_wuwa_face:
                    eye_bounds = _widget_armature_bounds(eye_master_pb)
                    if eye_bounds is not None:
                        _, _, eye_ctr, eye_span = eye_bounds
                        eye_h = eye_span.z
                        target_z = eye_ctr.z - (eye_h * 0.5 + hc_span * 0.5 - 0.008)
                        target_arm = Vector((eye_ctr.x, eye_ctr.y, target_z))
                    else:
                        target_arm = Vector((0.0, anchor.bone.head_local.y, head_z + 0.03 * height_factor))
                elif is_wuwa_face and "EyeTracker" in pose_bones:
                    eye_ctr_z = pose_bones["EyeTracker"].bone.head_local.z
                    target_arm = Vector((0.0, anchor.bone.head_local.y, eye_ctr_z - 0.038))
                else:
                    target_arm = Vector((0.0, anchor.bone.head_local.y, head_z + 0.03 * height_factor))

                hc_pb.custom_shape_translation = (anchor.bone.matrix_local.inverted() @ target_arm) - (
                    rot_mat @ (mesh_c * hc_scale)
                )
            _clean_bone_collections(rig, "head-controller", remove_names=("Torso (IK)",))
            updated += 1

    # 11b. Retire duplicate Genshin/legacy eye trackers when WuWa on-face rig is present
    if is_wuwa_face:
        updated += retire_duplicate_eyetrack_for_on_face_rig(rig)

    # 11c. Ensure every MCH-* / Eye-Track-Follow bone lives strictly in hidden 'Other'/'Others'
    updated += _organize_mch_bones_to_other(rig)

    # 12. Canonical colors (never touches WuWa/ZZZ face rigs or secondary bones)
    updated += apply_rootshapes_colors(rig)
    return updated


def apply_widget_pack_to_rig(
    rig: Any,
    pack_id: str = "default_genshin",
    *,
    widget_overrides: Optional[Mapping[str, Mapping[str, Any]]] = None,
    hub: Optional[RegistryHub] = None,
) -> int:
    """Apply a registered WidgetPack and/or per-role overrides onto ``rig``."""
    target_hub = hub or get_registry_hub()
    pack = target_hub.widget_packs.get(pack_id)
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

    updated = 0

    if pack_id == "default_genshin" or (pack is not None and pack.id == "default_genshin"):
        blend_path = pack.blend_path if pack is not None and pack.blend_path else str(ROOT_SHAPE_BLEND)
        try:
            updated += apply_rootshapes_pack(rig, blend_path)
        except Exception as exc:
            print(f"[WIDGET PACK] Error applying RootShapes (By Llama): {exc}")
    elif pack is not None and pack.source_type == "procedural" and callable(pack.generator):
        try:
            pack.generator(rig)
            updated += 1
        except Exception as exc:
            print(f"[WIDGET PACK] Error running procedural pack '{pack_id}': {exc}")
    elif pack is not None and pack.source_type == "blend" and pack.blend_path:
        import bpy

        try:
            with bpy.data.libraries.load(pack.blend_path, link=False) as (data_from, _data_to):
                available_names = list(data_from.objects)
        except Exception as exc:
            print(f"[WIDGET PACK] Error inspecting blend pack '{pack_id}': {exc}")
            available_names = []
        effective_map = resolve_widget_pack_object_map(available_names, pack.role_map)
        needed_names = list(dict.fromkeys(effective_map.values()))
        target_coll = _get_target_wgts_collection(rig)
        try:
            loaded_objs = batch_load_blend_objects(pack.blend_path, needed_names) if needed_names else {}
        except Exception as exc:
            print(f"[WIDGET PACK] Error loading blend pack '{pack_id}': {exc}")
            loaded_objs = {}
        for obj in loaded_objs.values():
            _link_widget_to_collection(obj, target_coll)
        for role, shape_name in effective_map.items():
            shape_obj = loaded_objs.get(shape_name)
            if shape_obj is None:
                continue
            for bone_name in ROLE_BONE_PATTERNS.get(role, (role,)):
                pb = pose_bones.get(bone_name)
                if pb is not None:
                    pb.custom_shape = shape_obj
                    updated += 1

    # Apply per-role overrides (scale / translation / rotation_euler)
    for role, cfg in (widget_overrides or {}).items():
        bone_names = ROLE_BONE_PATTERNS.get(role, (role,))
        for bone_name in bone_names:
            pb = pose_bones.get(bone_name)
            if pb is None:
                continue
            if "scale" in cfg and hasattr(pb, "custom_shape_scale_xyz"):
                s = cfg["scale"]
                if isinstance(s, (int, float)):
                    pb.custom_shape_scale_xyz = (float(s), float(s), float(s))
                elif isinstance(s, (list, tuple)) and len(s) >= 3:
                    pb.custom_shape_scale_xyz = (float(s[0]), float(s[1]), float(s[2]))
                updated += 1
            if "translation" in cfg and hasattr(pb, "custom_shape_translation"):
                t = cfg["translation"]
                if isinstance(t, (list, tuple)) and len(t) >= 3:
                    pb.custom_shape_translation = (float(t[0]), float(t[1]), float(t[2]))
                    updated += 1
            if "rotation_euler" in cfg and hasattr(pb, "custom_shape_rotation_euler"):
                r = cfg["rotation_euler"]
                if isinstance(r, (list, tuple)) and len(r) >= 3:
                    pb.custom_shape_rotation_euler = (float(r[0]), float(r[1]), float(r[2]))
                    updated += 1

    return updated
