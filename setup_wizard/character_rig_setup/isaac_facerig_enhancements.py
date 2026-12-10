"""Enhancements for Isaac FaceRig inspired by JD's Rigify Standalone FaceRig.

Upgrades applied after fusing ``isaacfacerig.blend`` into a character rig:
1. Independent ``Eye-Scale-Control.L`` / ``Eye-Scale-Control.R`` gaze tracking:
   - Re-parents ``Eye-Scale-Control.L/R`` directly under ``Eye-Track-Master``.
   - Removes the ``COPY_LOCATION`` lock to ``Eye-Track-Follow.L/R`` so each eye
     target moves with ``Eye-Track-Master`` AND can be grabbed/moved independently
     (for cross-eyed / asymmetric gaze).
   - Re-targets ``Eye-Track.L/R`` ``DAMPED_TRACK`` directly to ``Eye-Scale-Control.L/R``.
   - Hides the redundant ``Eye-Track-Follow.L/R`` bones.
2. Dual-level iris scaling (Master + Individual) with ``LIMIT_SCALE`` (0.4..1.5).
3. Dedicated custom widgets (placed cleanly in the rig's ``WGTS_*`` collection
   without mutating shared template meshes):
   - Front-facing circles on ``Eye-Scale-Control.L/R`` (in local X-Z frontal plane).
   - Front-facing rounded rectangle on ``Eye-Track-Master``.
   - Simple long front-facing rectangle on ``Upper-Teeth-Master`` / ``Lower-Teeth-Master``.
   - Mouth-corner brackets (``corner``) on ``Lip-Crnr.L/R``.
   - Tongue rings (``tongue``) on ``Tongue-Master`` & ``tongue_02..04.001``.
4. Positions ``head-controller`` (star head tracker) cleanly below ``Eye-Track-Master``,
   matching the Genshin rig layout.
5. Transform-clamped limit constraints (``use_transform_limit=True``) and JD-style
   semantic bone colors (Left=blue, Right=red, Blink/Eyelids=green, Center/Masters=yellow).
"""

from __future__ import annotations

import math
import bpy
from mathutils import Vector


_TAG = "JD_Isaac_"

CRAB = {"teethU": {"v": [[0.0, 0.0, 0.0], [3.0255, -0.0, 0.2373], [3.0255, -0.0, -0.0], [4.2118, -0.0, 0.2373], [4.2118, -0.0, -0.0], [3.1819, -0.0366, -0.2264], [4.0533, -0.0366, -0.2264], [3.0692, -0.0006, -0.0039], [3.2947, -0.0006, -0.0039], [3.9406, -0.0006, -0.0039], [4.166, -0.0006, -0.0039], [3.3091, -0.0299, -0.1938], [3.4222, -0.0299, -0.1938], [3.3091, 0.0006, -0.0049], [3.4222, 0.0006, -0.0049], [3.547, 0.0006, -0.0049], [3.4338, 0.0006, -0.0049], [3.547, -0.0299, -0.1938], [3.4338, -0.0299, -0.1938], [3.5582, -0.0299, -0.1938], [3.6714, -0.0299, -0.1938], [3.5582, 0.0006, -0.0049], [3.6714, 0.0006, -0.0049], [3.6827, -0.0299, -0.1938], [3.7959, -0.0299, -0.1938], [3.6827, 0.0006, -0.0049], [3.7959, 0.0006, -0.0049], [3.8071, -0.0299, -0.1938], [3.9203, -0.0299, -0.1938], [3.8071, 0.0006, -0.0049], [3.9203, 0.0006, -0.0049]], "e": [[1, 3], [0, 2], [3, 4], [1, 2], [2, 4], [5, 7], [9, 10], [6, 9], [7, 8], [5, 8], [6, 10], [11, 13], [11, 12], [12, 14], [13, 14], [15, 16], [15, 17], [17, 18], [16, 18], [19, 21], [19, 20], [20, 22], [21, 22], [23, 25], [23, 24], [24, 26], [25, 26], [27, 29], [27, 28], [28, 30], [29, 30]]}, "teethD": {"v": [[0.0, 0.0, 0.0], [3.0255, -0.0, -0.0], [3.0255, -0.0, -0.2373], [4.2118, -0.0, -0.0], [4.2118, -0.0, -0.2373], [3.0259, 0.0008, 0.0025], [3.2162, 0.0008, 0.0025], [3.1211, 0.0312, 0.1903], [4.0159, 0.0008, 0.0025], [4.2061, 0.0008, 0.0025], [4.111, 0.0312, 0.1903], [3.3497, 0.0287, 0.1535], [3.2282, 0.0287, 0.1535], [3.3497, -0.0, 0.0056], [3.2282, -0.0, 0.0056], [3.4823, 0.0287, 0.1535], [3.3608, 0.0287, 0.1535], [3.4823, -0.0, 0.0056], [3.3608, -0.0, 0.0056], [3.6121, 0.0287, 0.1535], [3.4906, 0.0287, 0.1535], [3.6121, -0.0, 0.0056], [3.4906, -0.0, 0.0056], [3.7446, 0.0287, 0.1535], [3.6231, 0.0287, 0.1535], [3.7446, -0.0, 0.0056], [3.6231, -0.0, 0.0056], [3.8806, 0.0287, 0.1535], [3.7591, 0.0287, 0.1535], [3.8806, -0.0, 0.0056], [3.7591, -0.0, 0.0056], [4.0131, 0.0287, 0.1535], [3.8916, 0.0287, 0.1535], [4.0131, -0.0, 0.0056], [3.8916, -0.0, 0.0056]], "e": [[0, 1], [2, 4], [3, 4], [1, 2], [1, 3], [5, 7], [5, 6], [8, 9], [8, 10], [6, 7], [9, 10], [11, 13], [11, 12], [12, 14], [13, 14], [15, 17], [15, 16], [16, 18], [17, 18], [19, 21], [19, 20], [20, 22], [21, 22], [23, 25], [23, 24], [24, 26], [25, 26], [27, 29], [27, 28], [28, 30], [29, 30], [31, 33], [31, 32], [32, 34], [33, 34]]}, "corner": {"v": [[0.2546, -0.31, -0.55], [0.2546, -0.31, 0.55], [0.2546, 0.31, -0.55], [0.2546, 0.31, 0.55], [-0.4854, -0.31, -0.55], [-0.4854, -0.31, 0.55], [-0.4854, 0.31, -0.55], [-0.4854, 0.31, 0.55], [-0.1154, 0.0, 1.0182], [-0.0889, 0.0, 0.55], [-0.142, 0.0, 0.55], [-0.0357, 0.0, 0.9273], [-0.1951, 0.0, 0.9273], [-0.0889, 0.0, 0.9273], [-0.142, 0.0, 0.9273], [-0.9539, -0.0, 0.0], [-0.4858, -0.0, 0.0266], [-0.4858, -0.0, -0.0266], [-0.863, -0.0, 0.0797], [-0.863, -0.0, -0.0797], [-0.863, -0.0, 0.0266], [-0.863, -0.0, -0.0266], [-0.1154, 0.0, -1.0182], [-0.0889, 0.0, -0.55], [-0.142, 0.0, -0.55], [-0.0357, 0.0, -0.9273], [-0.1951, 0.0, -0.9273], [-0.0889, 0.0, -0.9273], [-0.142, 0.0, -0.9273]], "e": [[0, 2], [0, 1], [1, 3], [2, 3], [2, 6], [3, 7], [6, 7], [4, 6], [5, 7], [4, 5], [0, 4], [1, 5], [8, 12], [9, 10], [9, 13], [10, 14], [11, 13], [12, 14], [8, 11], [15, 19], [16, 17], [16, 20], [17, 21], [18, 20], [19, 21], [15, 18], [22, 26], [23, 24], [23, 27], [24, 28], [25, 27], [26, 28], [22, 25]]}, "tongue": {"v": [[0.217, -0.0, 0.0], [0.2096, -0.0, -0.0562], [0.1879, -0.0, -0.1085], [0.1534, -0.0, -0.1534], [0.1085, -0.0, -0.1879], [0.0562, -0.0, -0.2096], [0.0, -0.0, -0.217], [-0.0562, -0.0, -0.2096], [-0.1085, -0.0, -0.1879], [-0.1534, -0.0, -0.1534], [-0.1879, 0.0, -0.1085], [-0.2096, 0.0, -0.0562], [-0.217, 0.0, -0.0], [-0.2096, 0.0, 0.0562], [-0.1879, 0.0, 0.1085], [-0.1534, 0.0, 0.1534], [-0.1085, 0.0, 0.1879], [-0.0562, 0.0, 0.2096], [-0.0, 0.0, 0.217], [0.0562, 0.0, 0.2096], [0.1085, 0.0, 0.1879], [0.1534, 0.0, 0.1534], [0.1879, -0.0, 0.1085], [0.2096, -0.0, 0.0562], [0.0, 0.217, -0.0], [0.0, 0.2096, -0.0562], [0.0, 0.1879, -0.1085], [0.0, 0.1534, -0.1534], [0.0, 0.1085, -0.1879], [0.0, 0.0562, -0.2096], [0.0, 0.0, -0.217], [-0.0, -0.0562, -0.2096], [-0.0, -0.1085, -0.1879], [-0.0, -0.1534, -0.1534], [-0.0, -0.1879, -0.1085], [-0.0, -0.2096, -0.0562], [-0.0, -0.217, -0.0], [-0.0, -0.2096, 0.0562], [-0.0, -0.1879, 0.1085], [-0.0, -0.1534, 0.1534], [-0.0, -0.1085, 0.1879], [-0.0, -0.0562, 0.2096], [-0.0, -0.0, 0.217], [0.0, 0.0562, 0.2096], [0.0, 0.1085, 0.1879], [0.0, 0.1534, 0.1534], [0.0, 0.1879, 0.1085], [0.0, 0.2096, 0.0562], [0.0, 0.217, -0.0], [-0.0562, 0.2096, -0.0], [-0.1085, 0.1879, -0.0], [-0.1534, 0.1534, -0.0], [-0.1879, 0.1085, -0.0], [-0.2096, 0.0562, -0.0], [-0.217, 0.0, -0.0], [-0.2096, -0.0562, -0.0], [-0.1879, -0.1085, 0.0], [-0.1534, -0.1534, 0.0], [-0.1085, -0.1879, 0.0], [-0.0562, -0.2096, 0.0], [-0.0, -0.217, 0.0], [0.0562, -0.2096, 0.0], [0.1085, -0.1879, 0.0], [0.1534, -0.1534, 0.0], [0.1879, -0.1085, 0.0], [0.2096, -0.0562, 0.0], [0.217, -0.0, 0.0], [0.2096, 0.0562, 0.0], [0.1879, 0.1085, -0.0], [0.1534, 0.1534, -0.0], [0.1085, 0.1879, -0.0], [0.0562, 0.2096, -0.0]], "e": [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [0, 23], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [31, 32], [32, 33], [33, 34], [34, 35], [35, 36], [36, 37], [37, 38], [38, 39], [39, 40], [40, 41], [41, 42], [42, 43], [43, 44], [44, 45], [45, 46], [46, 47], [24, 47], [48, 49], [49, 50], [50, 51], [51, 52], [52, 53], [53, 54], [54, 55], [55, 56], [56, 57], [57, 58], [58, 59], [59, 60], [60, 61], [61, 62], [62, 63], [63, 64], [64, 65], [65, 66], [66, 67], [67, 68], [68, 69], [69, 70], [70, 71], [48, 71]]}, "jaw": {"v": [[0.0, 0.96, -0.0919], [0.109, 0.9538, -0.0902], [0.2138, 0.9207, -0.0849], [0.3104, 0.8617, -0.0764], [0.395, 0.7837, -0.065], [0.4645, 0.697, -0.0511], [0.5161, 0.6152, -0.0352], [0.5479, 0.554, -0.0179], [0.5586, 0.53, -0.0], [0.5479, 0.554, 0.0179], [0.5161, 0.6152, 0.0352], [0.4645, 0.697, 0.0511], [0.395, 0.7837, 0.065], [0.3104, 0.8617, 0.0764], [0.2138, 0.9207, 0.0849], [0.109, 0.9538, 0.0902], [-0.0, 0.96, 0.0919], [-0.109, 0.9538, 0.0902], [-0.2138, 0.9207, 0.0849], [-0.3104, 0.8617, 0.0764], [-0.395, 0.7837, 0.065], [-0.4645, 0.697, 0.0511], [-0.5161, 0.6152, 0.0352], [-0.5479, 0.554, 0.0179], [-0.5586, 0.53, -0.0], [-0.5479, 0.554, -0.0179], [-0.5161, 0.6152, -0.0352], [-0.4645, 0.697, -0.0511], [-0.395, 0.7837, -0.065], [-0.3103, 0.8617, -0.0764], [-0.2138, 0.9207, -0.0849], [-0.109, 0.9538, -0.0902]], "e": [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [23, 24], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [0, 31]]}}


def _get_or_create_widget_collection(armature):
    """Return the character's hidden WGTS_* collection (or create one under the character collection)."""
    arm_base = armature.name
    for coll in bpy.data.collections:
        if coll.name.startswith("WGTS_") and (arm_base in coll.name or arm_base.replace("Rig", "") in coll.name):
            return coll
    parent_coll = None
    for coll in armature.users_collection:
        parent_coll = coll
        break
    wgt_name = f"WGTS_{arm_base}"
    wgt_coll = bpy.data.collections.get(wgt_name)
    if wgt_coll is None:
        wgt_coll = bpy.data.collections.new(wgt_name)
        if parent_coll is not None:
            parent_coll.children.link(wgt_coll)
        else:
            bpy.context.scene.collection.children.link(wgt_coll)
    wgt_coll.hide_viewport = True
    wgt_coll.hide_render = True
    return wgt_coll


def _make_widget_object(name, verts, edges, wgt_coll):
    """Create or update a dedicated wireframe widget mesh object in ``wgt_coll``."""
    obj = bpy.data.objects.get(name)
    if obj is not None and obj.type == 'MESH':
        me = obj.data
        me.clear_geometry()
        me.from_pydata(verts, edges, [])
        me.update()
    else:
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, edges, [])
        me.update()
        obj = bpy.data.objects.new(name, me)
        wgt_coll.objects.link(obj)
    obj.hide_viewport = True
    obj.hide_render = True
    return obj


def _circle_xz(radius=1.0, segments=28):
    verts = [(radius * math.cos(2.0 * math.pi * k / segments), 0.0, radius * math.sin(2.0 * math.pi * k / segments)) for k in range(segments)]
    edges = [(k, (k + 1) % segments) for k in range(segments)]
    return verts, edges


def _rounded_rect_xz(width=1.0, height=0.5, corner_r=0.22, seg=6):
    hw, hh = width * 0.5, height * 0.5
    r = min(corner_r, hw * 0.95, hh * 0.95)
    pts = []
    for cx, cz, a0 in ((hw - r, hh - r, 0.0), (-hw + r, hh - r, math.pi * 0.5),
                       (-hw + r, -hh + r, math.pi), (hw - r, -hh + r, math.pi * 1.5)):
        for k in range(seg + 1):
            ang = a0 + (math.pi * 0.5) * k / seg
            pts.append((cx + r * math.cos(ang), 0.0, cz + r * math.sin(ang)))
    n = len(pts)
    return pts, [(k, (k + 1) % n) for k in range(n)]


def _rect_xz(width=2.6, height=0.55):
    """Build a simple long front-facing rectangle in Isaac's local X-Z frontal plane."""
    hw, hh = width * 0.5, height * 0.5
    verts = [(-hw, 0.0, -hh), (hw, 0.0, -hh), (hw, 0.0, hh), (-hw, 0.0, hh)]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    return verts, edges


def _tongue_mesh(scale=2.2):
    dat = CRAB["tongue"]
    verts = [(p[0] * scale, p[1] * scale, p[2] * scale) for p in dat["v"]]
    return verts, list(dat["e"])


def _assign_bone_to_hidden_other(armature, bone):
    if hasattr(armature.data, "collections"):
        other = armature.data.collections.get("Other") or armature.data.collections.new("Other")
        other.is_visible = False
        for col in list(bone.collections):
            col.unassign(bone)
        other.assign(bone)
    bone.hide = True


def _assign_bone_to_face_collection(armature, bone, ref_bone_name="Mouth-Master"):
    if hasattr(armature.data, "collections"):
        ref_bone = armature.data.bones.get(ref_bone_name)
        target_colls = list(ref_bone.collections) if (ref_bone and ref_bone.collections) else []
        if not target_colls:
            c = armature.data.collections.get("Face") or armature.data.collections.new("Face")
            target_colls = [c]
        for col in list(bone.collections):
            col.unassign(bone)
        for col in target_colls:
            col.assign(bone)


def _apply_face_control_colors(armature):
    """Apply JD-style semantic bone colors to Isaac facial controls."""
    for pb in armature.pose.bones:
        b = pb.bone
        if b.hide or pb.custom_shape is None:
            continue
        name = pb.name
        low = name.lower()
        is_isaac_face = (
            low.startswith((
                "eye-track", "eye-scale", "eye-blink", "eye-master", "blink-master",
                "eyebrow-", "brow-", "mouth-", "lip-", "cheek", "tongue", "chin-control",
                "upper-teeth", "lower-teeth",
                "wink", "eye-ha", "eye-tired", "eye-lowereyelid",
            ))
            or name in ("Eye-Track-Master", "Mouth-Master", "Lip-Master", "Chin-Control", "Blink-Master")
        )
        if not is_isaac_face:
            continue

        if "tongue" in low:
            try:
                for cs in (pb.color, b.color):
                    cs.palette = 'CUSTOM'
                    cs.custom.normal = (1.0, 0.45, 0.72)
                    cs.custom.select = (1.0, 0.65, 0.85)
                    cs.custom.active = (1.0, 0.85, 0.95)
            except Exception:
                pass
            continue
        if "teeth" in low or "blink" in low or "eyelid" in low or "wink" in low:
            palette = 'THEME03'  # Green (teeth / eyelids / blink)
        elif name.endswith(".L") or "-L-" in name or "_L" in name:
            palette = 'THEME04'  # Blue (left)
        elif name.endswith(".R") or "-R-" in name or "_R" in name:
            palette = 'THEME01'  # Red (right)
        elif "master" in low or "track" in low:
            palette = 'THEME09'  # Yellow / Gold (masters)
        else:
            palette = 'THEME09'

        try:
            pb.color.palette = palette
            b.color.palette = palette
        except Exception:
            pass


def enhance_isaac_face_rig(body_rig, context=None) -> bool:
    """Apply JD-inspired independent Eye.L/Eye.R tracking, custom widgets, and Chin/Blink controls."""
    if not body_rig or body_rig.type != 'ARMATURE' or not body_rig.data:
        return False

    context = context or bpy.context
    if "Eye-Track-Master" not in body_rig.data.bones:
        return False

    prev_active = context.view_layer.objects.active
    prev_mode = body_rig.mode if body_rig.mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT'
    rig_tag = body_rig.name.replace(" ", "_")

    try:
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        context.view_layer.objects.active = body_rig
        body_rig.select_set(True)

        # 1. Edit Mode:
        #    - Parent Eye-Scale-Control.L/R directly to Eye-Track-Master
        #    - Position head-controller (star head tracker) cleanly below Eye-Track-Master (Genshin-style)
        bpy.ops.object.mode_set(mode='EDIT')
        ebs = body_rig.data.edit_bones
        eb_master = ebs.get("Eye-Track-Master")

        eye_span_x = 0.066
        if eb_master is not None:
            for side in ("L", "R"):
                eb_ctrl = ebs.get(f"Eye-Scale-Control.{side}")
                eb_follow = ebs.get(f"Eye-Track-Follow.{side}")
                if eb_ctrl is not None:
                    if eb_follow is not None:
                        delta = eb_follow.head - eb_ctrl.head
                        eb_ctrl.head += delta
                        eb_ctrl.tail += delta
                    eb_ctrl.use_connect = False
                    eb_ctrl.parent = eb_master
                    eb_ctrl.inherit_scale = 'FULL'
            eb_cL = ebs.get("Eye-Scale-Control.L")
            eb_cR = ebs.get("Eye-Scale-Control.R")
            if eb_cL and eb_cR:
                eye_span_x = max(abs(eb_cL.head.x - eb_cR.head.x), 0.03)

            # Position head-controller (and its MCH parent) directly below Eye-Track-Master (Genshin-style)
            eb_hc = ebs.get("head-controller")
            if eb_hc is not None:
                rect_h_world = max(eye_span_x * 0.52, 0.032)
                hc_offset_z = rect_h_world * 0.5 + 0.026
                hc_head = Vector((eb_master.head.x, eb_master.head.y, eb_master.head.z - hc_offset_z))
                hc_delta = hc_head - eb_hc.head
                eb_hc.head += hc_delta
                eb_hc.tail += hc_delta
                eb_mch = ebs.get("MCH-head-controller-parent")
                if eb_mch is not None:
                    mch_delta = hc_head - eb_mch.head
                    eb_mch.head += mch_delta
                    eb_mch.tail += mch_delta

        bpy.ops.object.mode_set(mode='OBJECT')
        context.view_layer.update()

        # 2. Create dedicated JD-style custom widgets in WGTS_* collection
        wgt_coll = _get_or_create_widget_collection(body_rig)

        # 2a. Eye-Track-Master: front-facing rounded rectangle in local X-Z
        pb_master = body_rig.pose.bones.get("Eye-Track-Master")
        if pb_master is not None:
            master_len = max(pb_master.bone.length, 0.005)
            rect_w = (eye_span_x + 0.045) / master_len
            rect_h = max(eye_span_x * 0.52, 0.032) / master_len
            rv, re_ = _rounded_rect_xz(width=rect_w, height=rect_h, corner_r=rect_h * 0.45)
            wgt_master = _make_widget_object(f"WGT-{rig_tag}_EyeTrackMaster", rv, re_, wgt_coll)
            pb_master.custom_shape = wgt_master
            pb_master.use_custom_shape_bone_size = True
            pb_master.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
            pb_master.custom_shape_translation = (0.0, 0.0, 0.0)
            pb_master.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
            pb_master.bone.show_wire = True

            pb_master.lock_scale = (False, False, False)
            lim_s = next((c for c in pb_master.constraints if c.type == 'LIMIT_SCALE'), None)
            if lim_s is None:
                lim_s = pb_master.constraints.new('LIMIT_SCALE')
                lim_s.name = f"{_TAG}LimitScale"
            lim_s.owner_space = 'LOCAL'
            lim_s.use_transform_limit = True
            lim_s.use_min_x = lim_s.use_max_x = True
            lim_s.use_min_y = lim_s.use_max_y = True
            lim_s.use_min_z = lim_s.use_max_z = True
            lim_s.min_x = lim_s.min_y = lim_s.min_z = 0.4
            lim_s.max_x = lim_s.max_y = lim_s.max_z = 1.5

        # 2b. Eye-Scale-Control.L/R: independent gaze + scale + dedicated FRONT-FACING circle widget
        cv, ce = _circle_xz(radius=1.0, segments=28)
        wgt_eye_circle = _make_widget_object(f"WGT-{rig_tag}_EyeCircle", cv, ce, wgt_coll)

        for side in ("L", "R"):
            ctrl_name = f"Eye-Scale-Control.{side}"
            follow_name = f"Eye-Track-Follow.{side}"
            track_name = f"Eye-Track.{side}"

            pb_ctrl = body_rig.pose.bones.get(ctrl_name)
            pb_follow = body_rig.pose.bones.get(follow_name)
            pb_track = body_rig.pose.bones.get(track_name)

            if pb_ctrl is not None:
                for c in list(pb_ctrl.constraints):
                    if c.type == 'COPY_LOCATION' and getattr(c, 'subtarget', '') == follow_name:
                        pb_ctrl.constraints.remove(c)

                pb_ctrl.lock_location = (False, False, False)
                pb_ctrl.lock_rotation = (True, True, True)
                pb_ctrl.lock_rotation_w = True
                pb_ctrl.lock_scale = (False, False, False)

                # Assign dedicated front-facing circle widget (never mutates shared Plane.006!)
                ctrl_len = max(pb_ctrl.bone.length, 0.005)
                eye_r = max(eye_span_x * 0.19, 0.011) / ctrl_len
                pb_ctrl.custom_shape = wgt_eye_circle
                pb_ctrl.use_custom_shape_bone_size = True
                pb_ctrl.custom_shape_scale_xyz = (eye_r, eye_r, eye_r)
                pb_ctrl.custom_shape_translation = (0.0, 0.0, 0.0)
                pb_ctrl.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
                pb_ctrl.bone.show_wire = True

                lim_s = pb_ctrl.constraints.get(f"{_TAG}LimitScale")
                if lim_s is None:
                    lim_s = pb_ctrl.constraints.new('LIMIT_SCALE')
                    lim_s.name = f"{_TAG}LimitScale"
                lim_s.owner_space = 'LOCAL'
                lim_s.use_transform_limit = True
                lim_s.use_min_x = lim_s.use_max_x = True
                lim_s.use_min_y = lim_s.use_max_y = True
                lim_s.use_min_z = lim_s.use_max_z = True
                lim_s.min_x = lim_s.min_y = lim_s.min_z = 0.4
                lim_s.max_x = lim_s.max_y = lim_s.max_z = 1.5

            if pb_track is not None and pb_ctrl is not None:
                for c in pb_track.constraints:
                    if c.type == 'DAMPED_TRACK' and getattr(c, 'subtarget', '') in (follow_name, ctrl_name, ''):
                        c.target = body_rig
                        c.subtarget = ctrl_name

            if pb_follow is not None:
                _assign_bone_to_hidden_other(body_rig, pb_follow.bone)

            # Dual-level Iris Scale: BOTH Eye-Scale-Control.{side} AND Eye-Track-Master scale irises
            for mch_candidate in (f"MCH-EyeScale.{side}", f"MCH-Isaac-IrisScale.{side}", f"eyeEnd_{side}"):
                pb_mch = body_rig.pose.bones.get(mch_candidate)
                if pb_mch is None:
                    continue
                has_ctrl_scale = any(
                    c.type == 'COPY_SCALE' and getattr(c, 'subtarget', '') == ctrl_name
                    for c in pb_mch.constraints
                )
                if not has_ctrl_scale:
                    continue
                for c in pb_mch.constraints:
                    if c.type == 'COPY_SCALE' and getattr(c, 'subtarget', '') == ctrl_name:
                        c.use_offset = True
                master_con_name = f"{_TAG}MasterIrisScale_{side}"
                master_con = pb_mch.constraints.get(master_con_name)
                if master_con is None:
                    master_con = pb_mch.constraints.new('COPY_SCALE')
                    master_con.name = master_con_name
                master_con.target = body_rig
                master_con.subtarget = "Eye-Track-Master"
                master_con.owner_space = 'LOCAL'
                master_con.target_space = 'LOCAL'
                master_con.use_offset = True
                break

        # 2c. Simple long rectangle widget on Upper-Teeth-Master & Lower-Teeth-Master
        tv, te = _rect_xz(width=2.6, height=0.55)
        wgt_teeth = _make_widget_object(f"WGT-{rig_tag}_TeethRect", tv, te, wgt_coll)
        for bname in ("Upper-Teeth-Master", "Lower-Teeth-Master"):
            pb_t = body_rig.pose.bones.get(bname)
            if pb_t is not None:
                pb_t.custom_shape = wgt_teeth
                pb_t.use_custom_shape_bone_size = True
                pb_t.custom_shape_scale_xyz = (0.75, 0.75, 0.75)
                pb_t.custom_shape_translation = (0.0, 0.0, 0.0)
                pb_t.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
                pb_t.bone.show_wire = True

        # 2d. JD Tongue ring widgets on Tongue-Master & tongue_02..04.001 (Lip-Crnr.L/R keep original square)
        tgv, tge = _tongue_mesh(scale=1.6)
        wgt_tongue = _make_widget_object(f"WGT-{rig_tag}_Tongue", tgv, tge, wgt_coll)
        for bname in ("Tongue-Master", "tongue_02.001", "tongue_03.001", "tongue_04.001"):
            pb_tg = body_rig.pose.bones.get(bname)
            if pb_tg is not None:
                pb_tg.custom_shape = wgt_tongue
                pb_tg.use_custom_shape_bone_size = True
                pb_tg.custom_shape_scale_xyz = (0.65, 0.65, 0.65)
                pb_tg.custom_shape_translation = (0.0, 0.0, 0.0)
                pb_tg.custom_shape_rotation_euler = (0.0, 0.0, 0.0)
                pb_tg.bone.show_wire = True

        # 2e. Keep head-controller star compact below Eye-Track-Master
        pb_hc = body_rig.pose.bones.get("head-controller")
        if pb_hc is not None:
            pb_hc.use_custom_shape_bone_size = False
            pb_hc.custom_shape_scale_xyz = (0.013, 0.013, 0.013)

        # 3. Enable use_transform_limit on Isaac facial limit constraints (prevents widget drift past limit)
        for pb in body_rig.pose.bones:
            low = pb.name.lower()
            if any(k in low for k in ("eye-blink", "eye-track", "eye-scale", "brow-", "mouth-", "lip-")):
                for c in pb.constraints:
                    if c.type in ('LIMIT_LOCATION', 'LIMIT_ROTATION', 'LIMIT_SCALE'):
                        c.use_transform_limit = True

        # 4. Apply JD-style color-coded palettes to Isaac facial controls
        _apply_face_control_colors(body_rig)

        context.view_layer.update()
        print(f"[ISAAC FACE RIG] Applied JD-inspired enhancements (front eye circles, teeth rect, lip corners, tongue, head-controller alignment, colors) on '{body_rig.name}'.")
        return True
    except Exception as exc:
        print(f"[ISAAC FACE RIG] Warning applying JD enhancements: {exc}")
        return False
    finally:
        try:
            bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
        if prev_active:
            context.view_layer.objects.active = prev_active
