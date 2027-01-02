"""Unified finger rigging module (pure-Python importable).

Consolidates pre-Rigify metarig finger roll/axis alignment and post-Rigify
``*.01_master.{L,R}`` X/Y scale drivers across all 11 built-in games, NPCs,
and external extensions.

Standard behavior (1:1 parity with ``dedosBienHecho.blend`` / ``TrailblazerRig``):
- All 5 finger chains per hand use ``primary_rotation_axis = "X"`` with local ``+Z``
  aligned straight into the palm (or thumb inward curl direction) across ``.01``,
  ``.02``, and ``.03`` so rotating any master bone on local ``+X`` curls cleanly
  up/down into the palm without sideways drift.
- Scaling ``*.01_master.{L,R}`` on local ``Y`` (``scale.y``) rotates ONLY ``.02``
  via ``MCH-*.02_drv.rotation_euler[0] = ((1-sy)*pi)``.
- Scaling ``*.01_master.{L,R}`` on local ``X`` (``scale.x``) rotates ONLY ``.03``
  via ``MCH-*.03_drv.rotation_euler[0] = ((1-sy)*pi)``.
- ``lock_scale = (False, False, True)`` so uniform ``S`` scaling curls ``.02`` and
  ``.03`` together while keeping main finger animation on the 5 master bones.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Optional, Sequence, Tuple

FINGER_DIGITS: Tuple[str, ...] = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb")
FOUR_FINGERS: Tuple[str, ...] = ("f_index", "f_middle", "f_ring", "f_pinky")
Vec3 = Tuple[float, float, float]


def _v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _v_norm(a: Vec3, eps: float = 1e-6) -> Optional[Vec3]:
    length = _v_len(a)
    if length <= eps:
        return None
    inv = 1.0 / length
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def compute_hand_palm_frame(
    side: str,
    finger_vectors: Sequence[Sequence[float]],
    v_across: Sequence[float],
) -> Tuple[Optional[Vec3], Optional[Vec3]]:
    """Compute anatomical inward ``(palm_in, thumb_in)`` unit vectors in pure Python.

    Parameters
    ----------
    side:
        ``".L"`` / ``"L"`` for left hand, ``".R"`` / ``"R"`` for right hand.
    finger_vectors:
        Direction vectors pointing along the proximal phalanges (index..pinky).
    v_across:
        Vector across the knuckles pointing from ``f_index.01`` head toward ``f_pinky.01`` head.
    """
    sum_f: Vec3 = (0.0, 0.0, 0.0)
    count = 0
    for fv in finger_vectors:
        nf = _v_norm((float(fv[0]), float(fv[1]), float(fv[2])))
        if nf is not None:
            sum_f = _v_add(sum_f, nf)
            count += 1
    if count == 0:
        return None, None

    v_fingers = _v_norm(sum_f)
    v_across_n = _v_norm((float(v_across[0]), float(v_across[1]), float(v_across[2])))
    if v_fingers is None or v_across_n is None:
        return None, None

    is_left = str(side).endswith("L")
    raw_palm = _v_cross(v_across_n, v_fingers) if is_left else _v_cross(v_fingers, v_across_n)
    palm_in = _v_norm(raw_palm)
    if palm_in is None:
        return None, None

    raw_thumb = (
        0.15 * palm_in[0] + 0.99 * v_across_n[0],
        0.15 * palm_in[1] + 0.99 * v_across_n[1],
        0.15 * palm_in[2] + 0.99 * v_across_n[2],
    )
    thumb_in = _v_norm(raw_thumb)
    return palm_in, thumb_in


def _compute_palm_frame_from_bones(
    bones: Any,
    side: str,
    *,
    prefixes: Sequence[str] = ("DEF-", "ORG-", ""),
) -> Tuple[Optional[Vec3], Optional[Vec3]]:
    """Resolve ``(palm_in, thumb_in)`` in armature local space from rest/edit bones."""

    def _get_bone(base_name: str) -> Any:
        for pref in prefixes:
            b = bones.get(f"{pref}{base_name}{side}")
            if b is not None:
                return b
        return None

    def _head(b: Any) -> Any:
        return getattr(b, "head_local", None) if hasattr(b, "head_local") else b.head

    def _tail(b: Any) -> Any:
        return getattr(b, "tail_local", None) if hasattr(b, "tail_local") else b.tail

    idx_b = _get_bone("f_index.01")
    pnk_b = _get_bone("f_pinky.01") or _get_bone("f_ring.01")
    if idx_b is not None and pnk_b is not None:
        f_vecs = []
        for fname in FOUR_FINGERS:
            fb = _get_bone(f"{fname}.01")
            if fb is not None:
                d = _tail(fb) - _head(fb)
                f_vecs.append((float(d.x), float(d.y), float(d.z)))
        va = _head(pnk_b) - _head(idx_b)
        palm_in, thumb_in = compute_hand_palm_frame(side, f_vecs, (float(va.x), float(va.y), float(va.z)))
        if palm_in is not None:
            return palm_in, thumb_in

    # Fallback for 2-finger / mitten rigs (e.g. Kachina)
    mid_b = _get_bone("f_middle.01")
    th_b = _get_bone("thumb.02") or _get_bone("thumb.01")
    if mid_b is not None and th_b is not None:
        fv = _v_norm(tuple(float(c) for c in (_tail(mid_b) - _head(mid_b))))
        tv = _v_norm(tuple(float(c) for c in (_head(th_b) - _head(mid_b))))
        if fv is not None and tv is not None:
            is_left = str(side).endswith("L")
            palm_in = _v_norm(_v_cross(fv, tv) if is_left else _v_cross(tv, fv))
            if palm_in is not None:
                thumb_in = _v_norm(
                    (
                        0.15 * palm_in[0] - 0.99 * tv[0],
                        0.15 * palm_in[1] - 0.99 * tv[1],
                        0.15 * palm_in[2] - 0.99 * tv[2],
                    )
                )
                return palm_in, thumb_in

    return None, None


def align_metarig_fingers_uniform(
    metarig_obj: Any,
    orig_armature_obj: Any = None,
    enable_finger_ik: Optional[bool] = True,
) -> int:
    """Align metarig finger rolls uniformly to the hand palm frame and set axis ``"X"``.

    Guarantees 1:1 parity with ``dedosBienHecho.blend`` across every humanoid game:
    - Computes ``palm_in`` / ``thumb_in`` purely from rest bone positions (never trusting
      inconsistent raw FBX rolls that differ across Blender 4.1–5.2+).
    - Aligns local ``+Z`` of every ``.01/.02/.03`` finger bone straight into the palm
      (or thumb curl plane) so local ``+X`` is strictly the knuckle hinge axis.
    - Sets ``primary_rotation_axis = "X"`` (and ``make_extra_ik_control`` when given)
      on every finger chain in ``metarig_obj``.
    - Restores previous active object, selection, and mode cleanly on exit.
    """
    if metarig_obj is None or getattr(metarig_obj, "type", None) != "ARMATURE":
        return 0

    import bpy
    from mathutils import Vector

    ctx = bpy.context
    view_layer_objs = set(ctx.view_layer.objects) if getattr(ctx, "view_layer", None) else set()
    prev_active = getattr(ctx.view_layer.objects, "active", None) if getattr(ctx, "view_layer", None) else None
    prev_selected = [o for o in getattr(ctx, "selected_objects", ()) if o in view_layer_objs]
    prev_mode = getattr(prev_active, "mode", "OBJECT") if prev_active is not None else "OBJECT"

    aligned_chains = 0
    try:
        if prev_active is not None and prev_mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass

        bpy.ops.object.select_all(action="DESELECT")
        metarig_obj.select_set(True)
        has_orig_edit = False
        if orig_armature_obj is not None and orig_armature_obj != metarig_obj and orig_armature_obj in view_layer_objs:
            orig_armature_obj.select_set(True)
            has_orig_edit = True
        ctx.view_layer.objects.active = metarig_obj
        bpy.ops.object.mode_set(mode="EDIT")

        eb = metarig_obj.data.edit_bones
        orig_eb = (
            orig_armature_obj.data.edit_bones
            if (has_orig_edit and getattr(orig_armature_obj, "data", None) is not None)
            else None
        )

        for side in (".L", ".R"):
            palm_t, thumb_t = _compute_palm_frame_from_bones(eb, side, prefixes=("",))
            palm_v = Vector(palm_t) if palm_t is not None else None
            thumb_v = Vector(thumb_t) if thumb_t is not None else None

            for digit in FINGER_DIGITS:
                target_z = thumb_v if digit == "thumb" else palm_v
                if target_z is None or target_z.length < 1e-6:
                    continue
                for idx in ("01", "02", "03"):
                    b_meta = eb.get(f"{digit}.{idx}{side}")
                    if b_meta is None:
                        continue
                    b_meta.align_roll(target_z)
                    if orig_eb is not None:
                        for cand in (f"DEF-{b_meta.name}", b_meta.name, b_meta.name.replace(".0", "0")):
                            ob = orig_eb.get(cand)
                            if ob is not None:
                                ob.roll = b_meta.roll
                                break

        if getattr(metarig_obj, "pose", None) is not None:
            bpy.ops.object.mode_set(mode="POSE")
            for side in (".L", ".R"):
                for digit in FINGER_DIGITS:
                    pb = metarig_obj.pose.bones.get(f"{digit}.01{side}")
                    if pb is not None and hasattr(pb, "rigify_parameters"):
                        pb.rigify_parameters.primary_rotation_axis = "X"
                        if enable_finger_ik is not None:
                            pb.rigify_parameters.make_extra_ik_control = bool(enable_finger_ik)
                        aligned_chains += 1
    finally:
        try:
            cur_active = getattr(ctx.view_layer.objects, "active", None)
            if cur_active is not None and getattr(cur_active, "mode", "OBJECT") != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass
        try:
            bpy.ops.object.select_all(action="DESELECT")
            for o in prev_selected:
                if o in set(ctx.view_layer.objects):
                    o.select_set(True)
            if prev_active is not None and prev_active in set(ctx.view_layer.objects):
                ctx.view_layer.objects.active = prev_active
                if prev_mode != "OBJECT":
                    bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            pass

    return aligned_chains


def setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips(
    rigified_rig: Any,
    verify_curl_polarity: bool = True,
) -> int:
    """Configure finger master scale drivers uniformly across all humanoid rigs.

    Maps each ``*.01_master.{L,R}`` bone so that:
    - ``scale.y`` independently curls ``MCH-*.02_drv`` -> ``DEF-*.02`` inward toward the palm.
    - ``scale.x`` independently curls ``MCH-*.03_drv`` -> ``DEF-*.03`` inward toward the palm.
    - ``lock_scale`` is set to ``(False, False, True)`` (X & Y unlocked, Z locked).

    Removes any duplicate or stale ``rotation_euler`` drivers on ``MCH-*_drv`` bones
    (such as drivers inherited when joining ``RootShape.blend``) and chooses the local
    Euler axis (X or Z) and sign analytically from rest geometry using the shared
    :func:`compute_hand_palm_frame`.
    """
    if rigified_rig is None:
        return 0
    pose = getattr(rigified_rig, "pose", None)
    data = getattr(rigified_rig, "data", None)
    pose_bones = getattr(pose, "bones", None)
    db = getattr(data, "bones", None)
    if pose_bones is None or db is None or not hasattr(rigified_rig, "driver_add"):
        return 0

    if not any(
        pose_bones.get(f"{digit}.01_master{side}") is not None
        for side in (".L", ".R")
        for digit in FINGER_DIGITS
    ):
        return 0

    import bpy
    from mathutils import Vector

    if getattr(rigified_rig, "mode", None) == "EDIT":
        try:
            bpy.context.view_layer.objects.active = rigified_rig
            bpy.ops.object.mode_set(mode="POSE")
        except Exception:
            pass

    configured = 0
    euler_modes = ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")
    anim_data = getattr(rigified_rig, "animation_data", None)

    for side in (".L", ".R"):
        palm_t, thumb_t = _compute_palm_frame_from_bones(db, side, prefixes=("DEF-", "ORG-"))
        palm_in = Vector(palm_t) if palm_t is not None else None
        thumb_in = Vector(thumb_t) if thumb_t is not None else None

        for digit in FINGER_DIGITS:
            master_name = f"{digit}.01_master{side}"
            master_pb = pose_bones.get(master_name)
            if master_pb is None:
                continue

            master_pb.lock_scale[0] = False
            master_pb.lock_scale[1] = False
            master_pb.lock_scale[2] = True

            exp_in = thumb_in if digit == "thumb" else palm_in
            for phalanx, scale_axis in (("02", "y"), ("03", "x")):
                drv_name = f"MCH-{digit}.{phalanx}_drv{side}"
                drv_pb = pose_bones.get(drv_name)
                drv_b = db.get(drv_name)
                def_b = (
                    db.get(f"DEF-{digit}.{phalanx}{side}")
                    or db.get(f"ORG-{digit}.{phalanx}{side}")
                    or drv_b
                )
                if drv_pb is None or drv_b is None:
                    continue

                dp = f'pose.bones["{drv_name}"].rotation_euler'
                existing_idx = 0
                existing_sign = 1
                if anim_data is not None and getattr(anim_data, "drivers", None) is not None:
                    stale = [fc for fc in anim_data.drivers if fc.data_path == dp]
                    if stale:
                        existing_idx = int(getattr(stale[0], "array_index", 0) or 0)
                        expr = str(getattr(stale[0].driver, "expression", "") or "").strip()
                        existing_sign = -1 if expr.startswith("-") else 1
                    for fc in stale:
                        try:
                            anim_data.drivers.remove(fc)
                        except Exception:
                            pass

                if drv_pb.rotation_mode not in euler_modes:
                    drv_pb.rotation_mode = "XYZ"
                drv_pb.rotation_euler = (0.0, 0.0, 0.0)

                best_idx, sign = existing_idx, existing_sign
                if verify_curl_polarity and exp_in is not None and def_b is not None:
                    v_ph = def_b.tail_local - def_b.head_local
                    if v_ph.length > 1e-6:
                        v_ph = v_ph.normalized()
                        mat3 = drv_b.matrix_local.to_3x3()
                        ax_x = mat3.col[0].normalized()
                        ax_z = mat3.col[2].normalized()
                        dot_x = ax_x.cross(v_ph).dot(exp_in)
                        dot_z = ax_z.cross(v_ph).dot(exp_in)
                        if abs(dot_x) >= abs(dot_z):
                            best_idx, sign = 0, (1 if dot_x >= 0.0 else -1)
                        else:
                            best_idx, sign = 2, (1 if dot_z >= 0.0 else -1)

                fc = rigified_rig.driver_add(dp, best_idx)
                anim_data = getattr(rigified_rig, "animation_data", None)
                drv = fc.driver
                drv.type = "SCRIPTED"
                drv.expression = "((1-sy)*pi)" if sign > 0 else "-((1-sy)*pi)"
                var = drv.variables.new()
                var.name = "sy"
                var.type = "SINGLE_PROP"
                var.targets[0].id = rigified_rig
                var.targets[0].data_path = f'pose.bones["{master_name}"].scale.{scale_axis}'
                configured += 1

    return configured


__all__ = [
    "FINGER_DIGITS",
    "FOUR_FINGERS",
    "align_metarig_fingers_uniform",
    "compute_hand_palm_frame",
    "setup_finger_scale_controls_on_x_axis_to_curl_just_the_fingertips",
]
