"""Shared post-Rigify rigging passes consolidated from individual game rig scripts."""

from __future__ import annotations

from typing import Any, Optional, Sequence


def is_already_rigged(arm_obj: Any) -> bool:
    """Return True if ``arm_obj`` already has a generated Rigify rig or ``plate-settings``."""
    if arm_obj is None or getattr(arm_obj, "type", None) != "ARMATURE":
        return False
    pose = getattr(arm_obj, "pose", None)
    if pose is not None and "plate-settings" in getattr(pose, "bones", {}):
        return True
    data = getattr(arm_obj, "data", None)
    if data is not None and data.get("rig_id"):
        return True
    return False


def ensure_root_trio_edit(rig: Any) -> None:
    """Idempotently ensure ``root.002 -> root.001 -> root`` and ``prop.L/R -> root.002``.

    Requires EDIT mode active on ``rig``.
    """
    from mathutils import Vector

    if rig is None:
        return
    eb = rig.data.edit_bones
    if "root" in eb and "root.001" not in eb and "root.002" not in eb:
        r0 = eb["root"]
        h = r0.head.copy()
        t = r0.tail.copy()
        rl = r0.roll
        r0.name = "root.002"
        e001 = eb.new("root.001")
        e001.head = h.copy()
        e001.tail = t.copy()
        e001.roll = rl
        e001.parent = None
        e000 = eb.new("root")
        e000.head = h.copy()
        e000.tail = t.copy()
        e000.roll = rl
        e000.parent = None
    for name in ("root.002", "root.001", "root"):
        if name not in eb:
            ref = eb.get("root.002") or eb.get("root.001") or eb.get("root")
            nb = eb.new(name)
            if ref is not None:
                nb.head = ref.head.copy()
                nb.tail = ref.tail.copy()
                nb.roll = ref.roll
            else:
                nb.head = Vector((0.0, 0.0, 0.0))
                nb.tail = Vector((0.0, 0.0, 0.5))
                nb.roll = 0
            nb.parent = None
    r2 = eb.get("root.002")
    r1 = eb.get("root.001")
    r0b = eb.get("root")
    if r2 is not None and r1 is not None and r2.parent != r1:
        r2.parent = r1
    if r1 is not None and r0b is not None and r1.parent != r0b:
        r1.parent = r0b
    if r0b is not None and r0b.parent is not None:
        r0b.parent = None
    if r2 is not None:
        for pn in ("prop.L", "prop.R"):
            ep = eb.get(pn)
            if ep is not None and ep.parent != r2:
                ep.parent = r2


def detect_head_bone_name(rig: Any) -> Optional[str]:
    """Locate the primary head control bone on ``rig``."""
    bones = getattr(getattr(rig, "data", None), "bones", None)
    if bones is None:
        return None
    for cand in ("head", "DEF-spine.006", "spine.006", "Head"):
        if cand in bones:
            return cand
    for b in bones:
        if "head" in b.name.lower():
            return b.name
    return None


def detect_head_track_axis(rig: Any, head_bone_name: Optional[str]) -> str:
    """Return the local axis on ``head_bone_name`` that best aligns with world forward."""
    from mathutils import Vector

    try:
        b = rig.data.bones.get(head_bone_name) if head_bone_name else None
        if b is None:
            return "TRACK_Z"
        rot = rig.matrix_world.to_3x3() @ b.matrix_local.to_3x3()
        head_w = rig.matrix_world @ b.head_local
        fwd = None
        el = rig.data.bones.get("DEF-eye.L") or rig.data.bones.get("eye.L")
        er = rig.data.bones.get("DEF-eye.R") or rig.data.bones.get("eye.R")
        if el is not None and er is not None:
            fwd = ((rig.matrix_world @ el.head_local) + (rig.matrix_world @ er.head_local)) * 0.5 - head_w
            if fwd.length < 1e-6:
                fwd = None
        if fwd is None:
            fwd = rig.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))
        fwd = fwd.normalized()
        best, best_dot = "TRACK_Z", -2.0
        for ax, tn in (
            ((1.0, 0.0, 0.0), "TRACK_X"),
            ((-1.0, 0.0, 0.0), "TRACK_NEGATIVE_X"),
            ((0.0, 0.0, 1.0), "TRACK_Z"),
            ((0.0, 0.0, -1.0), "TRACK_NEGATIVE_Z"),
        ):
            d = (rot @ Vector(ax)).normalized().dot(fwd)
            if d > best_dot:
                best, best_dot = tn, d
        return best
    except Exception:
        return "TRACK_Z"


def setup_head_controller(
    context: Any,
    rig: Any,
    *,
    head_bone_name: Optional[str] = None,
    add_child_of_constraints: bool = False,
    ensure_bones: bool = True,
) -> None:
    """Create/wire ``head-controller``, ``MCH-head-controller-parent``, ``SWITCH PARENT``, and optional ``CHILD_OF``.

    Replaces the duplicated 150–260 line blocks in AKE, NTE, and WuWa rig scripts.
    """
    import bpy

    if rig is None or getattr(rig, "type", None) != "ARMATURE":
        return

    h_name = head_bone_name or detect_head_bone_name(rig)

    # Remove legacy orphaned Head_Pole empty only if parented to this rig
    hp_old = bpy.data.objects.get("Head_Pole")
    if hp_old is not None and getattr(hp_old, "parent", None) == rig:
        try:
            bpy.data.objects.remove(hp_old, do_unlink=True)
        except Exception:
            pass

    if ensure_bones:
        try:
            context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="EDIT")
            eb = rig.data.edit_bones
            he = eb.get(h_name) if h_name else None
            hp_h2 = he.head[2] if he is not None else 1.2
            hp_t2 = he.tail[2] if he is not None else 1.3
            hc = eb.get("head-controller") or eb.new("head-controller")
            if "head-controller" in eb:
                hc.head[0] = 0.0
                hc.head[1] = -0.3
                hc.head[2] = hp_h2
                hc.tail[0] = 0.0
                hc.tail[1] = -0.3
                hc.tail[2] = hp_t2
                hc.use_deform = False
            mch = eb.get("MCH-head-controller-parent") or eb.new("MCH-head-controller-parent")
            mch.head = hc.head.copy()
            mch.tail = hc.head.copy()
            mch.tail.y += 0.05
            if (mch.tail - mch.head).length < 0.01:
                mch.length = 0.05
            mch.roll = 0.0
            mch.parent = None
            mch.use_deform = False
            hc.parent = mch
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception as exc:
            print(f"[RIG CORE] head-controller edit notice: {exc}")
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass

    sw_cands = ("root", "root.001", "root.002", "torso", "chest")
    sw_targets = [b for b in sw_cands if b in rig.pose.bones]
    sw_default = (sw_targets.index("root.002") + 1) if "root.002" in sw_targets else 1
    sw_items = [
        ("P0", "None", ""), ("P1", "root", ""), ("P2", "root.001", ""),
        ("P3", "root.002", ""), ("P4", "torso", ""), ("P5", "chest", ""),
    ]

    try:
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="POSE")
        head_pb = rig.pose.bones.get(h_name) if h_name else None
        hc_pb = rig.pose.bones.get("head-controller")
        if head_pb is not None and hc_pb is not None:
            for c in [c for c in head_pb.constraints if c.type == "DAMPED_TRACK"]:
                head_pb.constraints.remove(c)
            dt = head_pb.constraints.new("DAMPED_TRACK")
            dt.target = rig
            dt.subtarget = "head-controller"
            dt.track_axis = detect_head_track_axis(rig, head_pb.name)
            try:
                drv = dt.driver_add("influence").driver
                drv.type = "SCRIPTED"
                drv.expression = "bone"
                vv = drv.variables.new()
                vv.name = "bone"
                vv.type = "SINGLE_PROP"
                vv.targets[0].id = rig
                vv.targets[0].data_path = 'pose.bones["plate-settings"]["Use Head Controller"]'
            except Exception:
                pass

            pole_bone = "neck" if "neck" in rig.pose.bones else (h_name or "head")
            for c in [c for c in hc_pb.constraints if c.type == "DAMPED_TRACK"]:
                hc_pb.constraints.remove(c)
            dt2 = hc_pb.constraints.new("DAMPED_TRACK")
            dt2.target = rig
            dt2.subtarget = pole_bone
            dt2.head_tail = 0.0
            dt2.track_axis = "TRACK_NEGATIVE_Z"
            try:
                drv2 = dt2.driver_add("influence").driver
                drv2.type = "SCRIPTED"
                drv2.expression = "bone"
                vv2 = drv2.variables.new()
                vv2.name = "bone"
                vv2.type = "SINGLE_PROP"
                vv2.targets[0].id = rig
                vv2.targets[0].data_path = 'pose.bones["plate-settings"]["Use Head Controller"]'
            except Exception:
                pass

        if hc_pb is not None:
            try:
                hc_pb["parent_switch"] = sw_default
                hc_pb.id_properties_ui("parent_switch").update(
                    items=sw_items, default=sw_default, description="Head Controller Parent"
                )
            except Exception:
                pass

        mch_pb = rig.pose.bones.get("MCH-head-controller-parent")
        if mch_pb is not None and hc_pb is not None and sw_targets:
            const = mch_pb.constraints.get("SWITCH PARENT") or mch_pb.constraints.new("ARMATURE")
            const.name = "SWITCH PARENT"
            while len(const.targets) < len(sw_targets):
                const.targets.new()
            for i, sub in enumerate(sw_targets):
                const.targets[i].target = rig
                const.targets[i].subtarget = sub
            for x in range(len(sw_targets)):
                try:
                    dr = const.targets[x].driver_add("weight").driver
                    vr = dr.variables.new()
                    vr.name = "toggle"
                    vr.type = "SINGLE_PROP"
                    vr.targets[0].id = rig
                    vr.targets[0].data_path = 'pose.bones["head-controller"]["parent_switch"]'
                    dr.type = "SCRIPTED"
                    dr.expression = f"toggle == {x + 1}"
                except Exception:
                    pass
            const.enabled = False
            const.enabled = True

        if add_child_of_constraints:
            for cb in ("hand_ik.L", "hand_ik.R", "foot_ik.R", "foot_ik.L", "torso", "root"):
                pb_c = rig.pose.bones.get(cb)
                if pb_c is not None and not any(c.type == "CHILD_OF" for c in pb_c.constraints):
                    try:
                        pb_c.constraints.new("CHILD_OF")
                    except Exception:
                        pass
    except Exception as exc:
        print(f"[RIG CORE] head-controller pose notice: {exc}")
    finally:
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass

    # Re-affirm MCH parenting & canonical collection membership
    try:
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        eb2 = rig.data.edit_bones
        mch2 = eb2.get("MCH-head-controller-parent")
        hc2 = eb2.get("head-controller")
        if hc2 is not None:
            if mch2 is None:
                mch2 = eb2.new("MCH-head-controller-parent")
                mch2.head = hc2.head.copy()
                mch2.tail = hc2.head.copy()
                mch2.tail.y += 0.05
                if (mch2.tail - mch2.head).length < 0.01:
                    mch2.length = 0.05
                mch2.roll = 0.0
                mch2.parent = None
                mch2.use_deform = False
            if hc2.parent != mch2:
                hc2.parent = mch2
        pl2 = eb2.get("plate-settings")
        hd2 = eb2.get(h_name) if h_name else None
        if pl2 is not None and hd2 is not None and pl2.parent != hd2:
            pl2.parent = hd2
        bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass

    if hasattr(rig.data, "collections"):
        face_coll = rig.data.collections.get("Face") or rig.data.collections.new("Face")
        other_coll = rig.data.collections.get("Other") or rig.data.collections.new("Other")
        other_coll.is_visible = False
        hcb = rig.data.bones.get("head-controller")
        if hcb is not None:
            for c in list(hcb.collections):
                if c != face_coll:
                    try:
                        c.unassign(hcb)
                    except Exception:
                        pass
            face_coll.assign(hcb)
        mch_b = rig.data.bones.get("MCH-head-controller-parent")
        if mch_b is not None:
            for c in list(mch_b.collections):
                if c != other_coll:
                    try:
                        c.unassign(mch_b)
                    except Exception:
                        pass
            other_coll.assign(mch_b)
        face_coll.is_visible = True
