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
}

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
_GENSHIN_EYE_TRACK_BONES = frozenset({"eyetrack", "eyetrack_L", "eyetrack_R"})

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
    try:
        if len(cs.data.vertices) != expected_verts:
            return False
    except Exception:
        return False
    low = cs.name.lower()
    return any(tok in low for tok in name_tokens)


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
    pb.custom_shape_scale_xyz = (0.85, 0.85, 0.85)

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


def apply_rootshapes_colors(rig: Any) -> int:
    """Apply canonical RootShapes (By Llama) bone colors without touching face rigs or secondary bones."""
    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

    updated = 0
    for pb in pose_bones:
        color = resolve_rootshapes_bone_color(pb.name)
        if color is None or not hasattr(pb, "color"):
            continue
        try:
            pb.color.palette = "CUSTOM"
            pb.color.custom.normal = color
            pb.color.custom.select = ROOTSHAPES_SELECT_COLOR
            pb.color.custom.active = ROOTSHAPES_ACTIVE_COLOR
            updated += 1
        except Exception:
            pass
    return updated


def apply_rootshapes_pack(rig: Any, blend_path: Optional[str] = None) -> int:
    """Ensure canonical RootShapes (By Llama) shapes and colors on any humanoid Rigify rig."""
    import bpy
    from mathutils import Matrix

    pose_bones = getattr(getattr(rig, "pose", None), "bones", None)
    if pose_bones is None:
        return 0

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
    need_head = _need("head", "neck", 32, ("neck", "head-pgr"))
    need_hc = _need("head-controller", "head-control-shape", 84, ("head-control-shape",))
    need_plate_settings = _need("plate-settings", "setting-circle", 64, ("setting-circle",))
    need_settings: dict[str, bool] = {
        bn: _need(bn, "setting-circle", 64, ("setting-circle",))
        for bn in ("thigh_parent.L", "thigh_parent.R", "upper_arm_parent.L", "upper_arm_parent.R")
    }

    shapes = _ensure_rootshape_widgets(rig, path, needed) if needed else {}
    updated = 0

    # Root trio
    for do_set, bname, sname in (
        (need_root, "root", "root plate"),
        (need_root1, "root.001", "root plate.001"),
        (need_root2, "root.002", "root plate.002"),
    ):
        if do_set and sname in shapes:
            pb = pose_bones[bname]
            pb.custom_shape = shapes[sname]
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            pb.custom_shape_translation = (0.0, 0.0, 0.0)
            pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
            updated += 1

    # Feet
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

    # Hands
    for do_set, side in ((need_hand_l, "L"), (need_hand_r, "R")):
        if do_set and "hand" in shapes:
            pb = pose_bones[f"hand_ik.{side}"]
            pb.custom_shape = shapes["hand"]
            _align_hand_widget(rig, pb, side)
            updated += 1

    # Torso
    if need_torso and "pelvis2" in shapes:
        pb = pose_bones["torso"]
        pb.custom_shape = shapes["pelvis2"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
        _align_torso_widget(rig, pb)
        updated += 1

    # Hips
    if need_hips and "hips" in shapes:
        pb = pose_bones["hips"]
        pb.custom_shape = shapes["hips"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        pb.custom_shape_translation = (0.0, -0.04, 0.044)
        pb.custom_shape_rotation_euler = (1.309, 0.0, 0.0)
        updated += 1

    # Chest
    if need_chest and "chest" in shapes:
        pb = pose_bones["chest"]
        pb.custom_shape = shapes["chest"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (0.6, 0.6, 0.6)
        pb.custom_shape_translation = (0.0, 0.18, 0.0)
        pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
        updated += 1

    # Neck
    if need_neck and "neck" in shapes:
        pb = pose_bones["neck"]
        pb.custom_shape = shapes["neck"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
        pb.custom_shape_translation = (0.0, 0.035, 0.007)
        pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
        updated += 1

    # Head (preserves WuWa's 32-vert WGT-WuWa-Head-PGR ring!)
    if need_head and "neck" in shapes:
        pb = pose_bones["head"]
        pb.custom_shape = shapes["neck"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (1.65, 1.65, 1.65)
        pb.custom_shape_translation = (0.0, 0.255, 0.0)
        pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
        updated += 1

    # Head controller
    if need_hc and "head-control-shape" in shapes:
        pb = pose_bones["head-controller"]
        pb.custom_shape = shapes["head-control-shape"]
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (0.02, 0.02, 0.02)
        pb.custom_shape_translation = (0.0, 0.0, 0.0)
        pb.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
        updated += 1

    # Settings circles
    sc_obj = shapes.get("setting-circle")
    if sc_obj is not None:
        if need_plate_settings:
            pb = pose_bones["plate-settings"]
            pb.custom_shape = sc_obj
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (0.5, 0.5, 0.5)
            pb.custom_shape_translation = (0.0, 0.0, 0.0)
            pb.custom_shape_rotation_euler = (1.5708, 0.0, 0.0)
            updated += 1

        target_basis = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0))).transposed()
        for bn, do_set in need_settings.items():
            if not do_set:
                continue
            pb = pose_bones[bn]
            pb.custom_shape = sc_obj
            pb.use_custom_shape_bone_size = False
            pb.custom_shape_scale_xyz = (0.5, 0.5, 0.5)
            pb.custom_shape_translation = (0.0, 0.0, 0.0)
            if pb.custom_shape_transform is None:
                local_rot = pb.bone.matrix_local.to_3x3().normalized().inverted() @ target_basis
                pb.custom_shape_rotation_euler = local_rot.to_euler("XYZ")
            updated += 1

    # Canonical colors (never touches face rigs or secondary bones)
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
    elif pack is not None and pack.source_type == "blend" and pack.blend_path and pack.role_map:
        needed_names = list(dict.fromkeys(pack.role_map.values()))
        target_coll = _get_target_wgts_collection(rig)
        try:
            loaded_objs = batch_load_blend_objects(pack.blend_path, needed_names)
        except Exception as exc:
            print(f"[WIDGET PACK] Error loading blend pack '{pack_id}': {exc}")
            loaded_objs = {}
        for obj in loaded_objs.values():
            _link_widget_to_collection(obj, target_coll)
        for role, shape_name in pack.role_map.items():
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
