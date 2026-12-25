"""Silver Palace (SP) HSR-style 3D Facial Shape Keys Control Panel builder.

Matches the exact compact 2-column HSR framed layout:
  Left Frame ("Brows & Eyes"):
    - Eyebrows (2x2 grid pad) + Eyes (4x2 grid pad) side by side
    - Eyelids Genshin row: Eye R & Eye L vertical blink sliders + Close01/02/03 style bars
  Right Frame ("Mouth & Lip-Sync"):
    - Mouth 2D pad + vertical Open / Cnr R / Cnr L sliders
    - Vertical Lip-Sync Phoneme bars (A, E, I, O, U, N, BMP, FV)
    - Mouth Expr (2x2 grid pad) + Expr Level slider (01/02/03/04)
"""

import bpy
from mathutils import Vector

from setup_wizard.character_rig_setup.shape_keys_panel import (
    build_shape_keys_panel,
    COL_BROW,
    COL_EYE,
    COL_EYELID,
    COL_MOUTH,
    COL_VISEME,
    COL_EXPRESSION,
    COL_PHONEME,
    COL_EXTRA,
)


HEAD_CANDIDATES = (
    "DEF-spine.006",
    "ORG-spine.006",
    "spine.006",
    "head",
    "Head",
    "Bip001-Head",
)

FACERIG_COLLECTION = "Face"


def find_sp_face_mesh(armature=None):
    sp_sigs = ("Brow_Relax", "Eye_Close", "Eye_Smily", "Mouth_Smily", "output_mouth_")

    def _search(objs):
        for obj in objs:
            if obj.type == "MESH" and obj.data and obj.data.shape_keys:
                keys = obj.data.shape_keys.key_blocks.keys()
                if any(any(sig in k for sig in sp_sigs) for k in keys):
                    return obj
        for obj in objs:
            if obj.type == "MESH" and obj.data and obj.data.shape_keys:
                if "face" in obj.name.lower() and len(obj.data.shape_keys.key_blocks) > 1:
                    return obj
        return None

    if armature is not None:
        arm_meshes = [
            o for o in bpy.context.scene.objects
            if o.type == "MESH" and o.data and o.data.shape_keys
            and (o.parent == armature or any(m.type == "ARMATURE" and m.object == armature for m in o.modifiers))
        ]
        found = _search(arm_meshes)
        if found:
            return found

    return _search(bpy.context.scene.objects)


def _find_armature_and_head(mesh_obj, armature=None):
    if armature is None and mesh_obj is not None:
        for m in mesh_obj.modifiers:
            if m.type == "ARMATURE" and m.object:
                armature = m.object
                break
        if armature is None and mesh_obj.parent and mesh_obj.parent.type == "ARMATURE":
            armature = mesh_obj.parent
    if armature is None:
        for o in bpy.context.scene.objects:
            if o.type == "ARMATURE" and "metarig" not in o.name.lower():
                armature = o
                break
    if armature is None:
        return None, None

    head_bone = None
    for cand in HEAD_CANDIDATES:
        if cand in armature.data.bones:
            head_bone = cand
            break
    if head_bone is None:
        for b in armature.data.bones:
            if "head" in b.name.lower() or "spine.006" in b.name.lower():
                head_bone = b.name
                break
    return armature, head_bone


def _ensure_widget_collection(armature):
    wgt_name = f"WGTS_{armature.name}"
    coll = bpy.data.collections.get(wgt_name)
    if coll is None:
        coll = bpy.data.collections.new(wgt_name)
        bpy.context.scene.collection.children.link(coll)
    try:
        coll.hide_viewport = True
        coll.hide_render = True
    except Exception:
        pass
    return coll


def _assign_bone_collection(armature, bone_name, col_name):
    if hasattr(armature.data, "collections"):
        col = armature.data.collections.get(col_name)
        if col is None:
            col = armature.data.collections.new(col_name)
        b = armature.data.bones.get(bone_name)
        if b:
            col.assign(b)


def _set_bone_color(pb, rgb):
    try:
        pb.color.palette = "CUSTOM"
        pb.color.custom.normal = rgb
        pb.color.custom.select = tuple(min(1.0, c * 1.25) for c in rgb)
        pb.color.custom.active = (1.0, 1.0, 1.0)
    except Exception:
        pass


def _build_hsr_panel_spec(all_keys, face_size):
    """Build exact HSR-style 2-column panel specification + bilateral L/R mirror map."""
    keyset = set(all_keys)
    # Maps primary key -> extra mirror keys driven identically (e.g. Brow_Up_L -> [Brow_Up_R])
    mirror_keys = {}

    def _pair(base):
        kl, kr = f"{base}_L", f"{base}_R"
        if kl in keyset and kr in keyset:
            mirror_keys[kl] = [kr]
            return kl
        if kl in keyset:
            return kl
        if kr in keyset:
            return kr
        return base if base in keyset else None

    # =========================================================================
    # COLUMN 1: BROWS & EYES (Exact HSR layout!)
    # =========================================================================
    col1_rows = []

    # 1. Top row: Eyebrows 2x2 grid pad + Eyes 4x2 grid pad
    brow_specs = [
        ("Trbl", _pair("Brow_Trouble"), -1, +1),
        ("Up",   _pair("Brow_Up"),       0, +1),
        ("Rlx",  _pair("Brow_Relax"),   +1, +1),
        ("Angr", _pair("Brow_Angry"),   -1,  0),
        ("Sad",  _pair("Brow_Sad"),     +1,  0),
        ("Ser",  _pair("Brow_Serious"), -1, -1),
        ("Dn",   _pair("Brow_Down"),     0, -1),
        ("Rage", _pair("Brow_Rage"),    +1, -1),
    ]
    brow_targets = [{"label": lbl, "key": k, "gx": gx, "gz": gz} for lbl, k, gx, gz in brow_specs if k]
    eyebrows_pad = {
        "name": "CTRL-SP_Eyebrows_Pad",
        "title": "Eyebrows",
        "grid_cols": 2,
        "grid_rows": 2,
        "width": face_size * 0.44,
        "height": face_size * 0.44,
        "color": COL_BROW,
        "group": "Face Eyebrow",
        "targets": brow_targets,
    } if brow_targets else None

    eye_specs = [
        ("Ang1",  _pair("Eye_Angry01"),    -2, +1),
        ("Swt1",  _pair("Eye_Sweat01"),    -1, +1),
        ("Surp",  _pair("Eye_Surprise"),    0, +1),
        ("Smil1", _pair("Eye_Smily01"),    +1, +1),
        ("Smil2", _pair("Eye_Smily02"),    +2, +1),
        ("Ang2",  _pair("Eye_Angry02"),    -2, -1),
        ("Swt2",  _pair("Eye_Sweat02"),    -1, -1),
        # Pupil_None and Eye_None remove the pupils or eyes, so they can't stand in for the size keys.
        ("PplS",  "Pupil_Scale_Small" if "Pupil_Scale_Small" in keyset else None, 0, -1),
        ("PplB",  "Pupil_Scale_Big" if "Pupil_Scale_Big" in keyset else None, +1, -1),
        ("Sqz",   _pair("Brow_Squeeze"),   +2, -1),
    ]
    eye_targets = [{"label": lbl, "key": k, "gx": gx, "gz": gz} for lbl, k, gx, gz in eye_specs if k]
    eyes_pad = {
        "name": "CTRL-SP_Eyes_Pad",
        "title": "Eyes",
        "grid_cols": 4,
        "grid_rows": 2,
        "width": face_size * 0.72,
        "height": face_size * 0.44,
        "color": COL_EYE,
        "group": "Face Eye",
        "targets": eye_targets,
    } if eye_targets else None

    top_pads = [p for p in (eyebrows_pad, eyes_pad) if p is not None]
    if top_pads:
        col1_rows.append({"type": "grid_pads_row", "pads": top_pads})

    # 2. Bottom row: Eyelids Genshin (Eye R & Eye L vertical blink sliders + Close01/02/03 style toggles)
    left_v = None
    right_v = None
    style_sliders = []
    right_hsliders = []
    if "Eye_Close01_R" in keyset or "Eye_Close01_L" in keyset:
        if "Eye_Close01_R" in keyset:
            left_v = {
                "name": "CTRL-SP_Eye_R",
                "label": "Eye R",
                "color": COL_EYELID,
                "group": "Face Eyelid",
                "range": "neg",
                "drivers": [{"key": "Eye_Close01_R", "axis": "Z", "dir": -1, "mirror": False}],
            }
        if "Eye_Close01_L" in keyset:
            right_v = {
                "name": "CTRL-SP_Eye_L",
                "label": "Eye L",
                "color": COL_EYELID,
                "group": "Face Eyelid",
                "range": "neg",
                "drivers": [{"key": "Eye_Close01_L", "axis": "Z", "dir": -1, "mirror": False}],
            }
        for idx, cname in enumerate(("Close01", "Close02", "Close03")):
            k_cl = _pair(f"Eye_{cname}")
            if k_cl:
                style_sliders.append({
                    "name": f"CTRL-SP_{cname}",
                    "label": cname,
                    "color": COL_EYELID,
                    "group": "Face Eyelid",
                    "default_on": (idx == 0),
                    "drivers": [{"key": k_cl, "axis": "X", "dir": +1}],
                })
        k_pb = _pair("Pupil_Big")
        k_ps = _pair("Pupil_Small")
        if k_pb or k_ps:
            p_drvs = []
            if k_pb:
                p_drvs.append({"key": k_pb, "axis": "X", "dir": +1})
            if k_ps:
                p_drvs.append({"key": k_ps, "axis": "X", "dir": -1})
            right_hsliders.append({
                "name": "CTRL-SP_Pupil_Size",
                "label": "Pupil Size",
                "color": COL_EYE,
                "group": "Face Eye",
                "range": "both",
                "drivers": p_drvs,
            })
        k_hl = _pair("Eye_Highlight_Off") or _pair("Eye_HighLight_Off")
        if k_hl:
            right_hsliders.append({
                "name": "CTRL-SP_Eye_Highlight",
                "label": "Highlight Off",
                "color": COL_EYE,
                "group": "Face Eye",
                "drivers": [{"key": k_hl, "axis": "X", "dir": +1}],
            })
        col1_rows.append({
            "type": "eyelids_genshin",
            "left_vslider": left_v,
            "right_vslider": right_v,
            "hsliders": style_sliders,
            "right_hsliders": right_hsliders,
        })

    # =========================================================================
    # COLUMN 2: MOUTH & LIP-SYNC (Exact HSR layout!)
    # =========================================================================
    col2_rows = []

    # 1. Mouth 2D pad + vertical Open / Cnr R / Cnr L sliders
    m_pad_drvs = []
    if "Mouth_Up" in keyset:
        m_pad_drvs.append({"key": "Mouth_Up", "axis": "Z", "dir": +1})
    if "Mouth_Down" in keyset:
        m_pad_drvs.append({"key": "Mouth_Down", "axis": "Z", "dir": -1})
    if "Mouth_Long" in keyset:
        m_pad_drvs.append({"key": "Mouth_Long", "axis": "X", "dir": +1})
    if "Mouth_Short" in keyset:
        m_pad_drvs.append({"key": "Mouth_Short", "axis": "X", "dir": -1})

    mouth_vsliders = []
    k_open = "output_mouth_A" if "output_mouth_A" in keyset else ("Mouth_Surprise01" if "Mouth_Surprise01" in keyset else None)
    if k_open:
        mouth_vsliders.append({
            "name": "CTRL-SP_Jaw",
            "label": "Jaw",
            "color": COL_MOUTH,
            "group": "Face Mouth",
            "range": "neg",
            "drivers": [{"key": k_open, "axis": "Z", "dir": -1}],
        })
    if "Mouth_Smily01_R" in keyset:
        mouth_vsliders.append({
            "name": "CTRL-SP_Cnr_R",
            "label": "Cnr R",
            "color": COL_MOUTH,
            "group": "Face Mouth",
            "range": "both",
            "drivers": [{"key": "Mouth_Smily01_R", "axis": "Z", "dir": +1}],
        })
    if "Mouth_Smily01_L" in keyset:
        mouth_vsliders.append({
            "name": "CTRL-SP_Cnr_L",
            "label": "Cnr L",
            "color": COL_MOUTH,
            "group": "Face Mouth",
            "range": "both",
            "drivers": [{"key": "Mouth_Smily01_L", "axis": "Z", "dir": +1}],
        })

    if m_pad_drvs or mouth_vsliders:
        col2_rows.append({
            "type": "vsliders_and_pad",
            "pad": {
                "name": "CTRL-SP_Mouth_Pad",
                "label": "Mouth",
                "color": COL_MOUTH,
                "group": "Face Mouth",
                "edge_labels": ("Wide", "Short", "Up", "Dn"),
                "drivers": m_pad_drvs,
            } if m_pad_drvs else None,
            "vsliders": mouth_vsliders,
        })

    # 2. Vertical Lip-Sync Phoneme bars (A, E, I, O, U, N, BMP, FV) — exact HSR screenshot!
    phoneme_defs = [
        ("A",   "output_mouth_A"),
        ("E",   "output_mouth_E"),
        ("I",   "output_mouth_I"),
        ("O",   "output_mouth_O"),
        ("U",   "output_mouth_U"),
        ("N",   "output_mouth_N"),
        ("BMP", "output_mouth_BMP"),
        ("FV",  "output_mouth_FV"),
    ]
    ph_vsliders = []
    for lbl, pk in phoneme_defs:
        if pk in keyset:
            ph_vsliders.append({
                "name": f"CTRL-SP_Ph_{lbl}",
                "label": lbl,
                "color": COL_VISEME,
                "group": "Face Phonemes",
                "range": "pos",
                "drivers": [{"key": pk, "axis": "Z", "dir": +1}],
            })
    if ph_vsliders:
        col2_rows.append({
            "type": "vsliders_and_pad",
            "pad": None,
            "vsliders": ph_vsliders,
        })

    # 3. Mouth Expr 2x2 grid pad + Expr Level slider (01/02/03/04)
    expr_families = [
        ("Smil",  ["Mouth_Smily02", "Mouth_Smily03", "Mouth_Smily04"],  0, +1),
        ("Surp",  ["Mouth_Surprise01", "Mouth_Surprise02", "Mouth_Surprise03"], +1, +1),
        ("Sad",   ["Mouth_Sad01", "Mouth_Sad02", "Mouth_Sad03", "Mouth_Sad04"], -1, +1),
        ("Angr",  ["Mouth_Angry01", "Mouth_Angry02", "Mouth_Angry03"], -1,  0),
        ("Twst",  ["Mouth_Twisted01", "Mouth_Twisted02"], +1,  0),
        ("Swt",   ["Mouth_Sweat01"], -1, -1),
        ("Spc1",  ["Mouth_Special01", "Mouth_Special02", "Mouth_Special03"],  0, -1),
        ("Spc2",  ["Mouth_Special04", "Mouth_Special05"], +1, -1),
    ]
    lvl_bone_name = "CTRL-SP_Expr_Level"
    m_expr_targets = []
    max_variants = 1
    for lbl, variants, gx, gz in expr_families:
        present = [v for v in variants if v in keyset]
        if present:
            max_variants = max(max_variants, len(present))
            m_expr_targets.append({
                "label": lbl,
                "key": present[0],
                "style_variants": present if len(present) > 1 else None,
                "gx": gx,
                "gz": gz,
            })

    if m_expr_targets:
        col2_rows.append({
            "type": "grid_pads_row",
            "pads": [{
                "name": "CTRL-SP_MouthExpr_Pad",
                "title": "Mouth Expr",
                "grid_cols": 2,
                "grid_rows": 2,
                "width": face_size * 0.48,
                "height": face_size * 0.44,
                "color": COL_EXPRESSION,
                "group": "Face Expressions",
                "style_bone": lvl_bone_name if max_variants > 1 else None,
                "targets": m_expr_targets,
            }],
        })
        if max_variants > 1:
            lvl_str = "/".join(f"{i:02d}" for i in range(1, max_variants + 1))
            col2_rows.append({
                "type": "grid",
                "cols": 1,
                "items": [{
                    "name": lvl_bone_name,
                    "label": f"Expr Level ({lvl_str})",
                    "color": COL_EXPRESSION,
                    "group": "Face Expressions",
                    "drivers": [],
                }],
            })

    panel_columns = []
    if col1_rows:
        panel_columns.append({
            "title": "Brows & Eyes",
            "sections": [{"title": "Brows & Eyes", "rows": col1_rows}],
        })
    if col2_rows:
        panel_columns.append({
            "title": "Mouth & Lip-Sync",
            "sections": [{"title": "Mouth & Lip-Sync", "rows": col2_rows}],
        })
    return panel_columns, mirror_keys


def create_sp_face_rig(armature=None):
    """Build the HSR-style 3D Shape Keys Control Panel on the Silver Palace armature."""
    face_mesh = find_sp_face_mesh(armature)
    if face_mesh is None or not face_mesh.data.shape_keys:
        print("[SP FACE RIG] No face mesh with shape keys found.")
        return False

    armature, head_bone_name = _find_armature_and_head(face_mesh, armature)
    if armature is None or head_bone_name is None:
        print("[SP FACE RIG] Could not find armature or head bone.")
        return False

    all_keys = [k.name for k in face_mesh.data.shape_keys.key_blocks if k.name != "Basis"]
    if not all_keys:
        return False

    world_verts = [face_mesh.matrix_world @ v.co for v in face_mesh.data.vertices]
    min_x = min(v.x for v in world_verts)
    max_x = max(v.x for v in world_verts)
    min_z = min(v.z for v in world_verts)
    max_z = max(v.z for v in world_verts)
    fcx = Vector((
        (min_x + max_x) * 0.5,
        sum(v.y for v in world_verts) / max(len(world_verts), 1),
        (min_z + max_z) * 0.5,
    ))
    face_size = max(0.20, min(0.32, max_z - min_z))

    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, 0.0, 1.0))
    fwd = Vector((0.0, -1.0, 0.0))

    panel_columns, mirror_keys = _build_hsr_panel_spec(all_keys, face_size)
    wgt_coll = _ensure_widget_collection(armature)
    unique_tag = armature.name.replace(" ", "_")
    panel_origin = fcx + right * (face_size * 2.25) + up * (face_size * 0.72) + fwd * (face_size * 0.05)

    _, panel_ctrls = build_shape_keys_panel(
        panel_columns=panel_columns,
        origin_world=panel_origin,
        right=right,
        up=up,
        fwd=fwd,
        face_size=face_size,
        wgt_coll=wgt_coll,
        game_tag="SP",
        unique_tag=unique_tag,
        collection_name=FACERIG_COLLECTION,
        armature=armature,
        face_center=fcx,
    )
    if not panel_ctrls:
        return False

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else "OBJECT"
    try:
        if prev_active and prev_mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass

    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = armature.data.edit_bones
    inv_arm = armature.matrix_world.inverted()

    for bname in [b.name for b in ebones if b.name.startswith(("CTRL-SP_", "FacePanel-"))]:
        ebones.remove(ebones[bname])

    parent_eb = ebones.get("Face-Root") or ebones.get(head_bone_name)
    panel_root_eb = None
    bone_len = face_size * 0.12

    for ctrl in panel_ctrls:
        bname = ctrl["name"]
        pos_w = ctrl["head"]
        pos_l = inv_arm @ pos_w
        eb = ebones.new(bname)
        eb.head = pos_l
        tail_w = pos_w - fwd * bone_len
        eb.tail = inv_arm @ tail_w
        eb.use_deform = False
        eb.use_connect = False
        if bname == "FacePanel-Root":
            eb.parent = parent_eb
            panel_root_eb = eb
        else:
            eb.parent = panel_root_eb or parent_eb

    bpy.ops.object.mode_set(mode="POSE")

    ctrl_lims = {c["name"]: float(c.get("lim", 0.0) or 0.0) for c in panel_ctrls}

    for ctrl in panel_ctrls:
        bname = ctrl["name"]
        pb = armature.pose.bones.get(bname)
        if pb is None:
            continue
        _assign_bone_collection(armature, bname, FACERIG_COLLECTION)
        if ctrl.get("color"):
            _set_bone_color(pb, ctrl["color"])

        wgt = ctrl.get("widget_obj") or ctrl.get("custom_shape")
        if wgt is not None:
            pb.custom_shape = wgt
            pb.use_custom_shape_bone_size = False
            sc = ctrl.get("shape_scale") if ctrl.get("shape_scale") is not None else ctrl.get("custom_shape_scale")
            if sc is not None:
                pb.custom_shape_scale_xyz = sc if isinstance(sc, Vector) else Vector((sc, sc, sc))
            cst = ctrl.get("custom_shape_translation")
            if cst is not None and hasattr(pb, "custom_shape_translation"):
                pb.custom_shape_translation = cst

        if bname == "FacePanel-Board":
            pb.lock_location = (True, True, True)
            pb.lock_rotation = (True, True, True)
            pb.lock_scale = (True, True, True)
            data_bone = armature.data.bones.get(bname)
            if data_bone is not None and hasattr(data_bone, "hide_select"):
                data_bone.hide_select = True
            continue

        if bname == "FacePanel-Root":
            continue

        lim_x = float(ctrl.get("lim_x", ctrl.get("lim", 0.0)) or 0.0)
        lim_z = float(ctrl.get("lim_z", ctrl.get("lim", 0.0)) or 0.0)
        free_axes = set(ctrl.get("free", ("X",)))
        rng = ctrl.get("range", "pos")
        if lim_x > 0.0 or lim_z > 0.0:
            c = pb.constraints.new("LIMIT_LOCATION")
            c.owner_space = "LOCAL"
            c.use_transform_limit = True
            c.use_min_x = c.use_max_x = True
            c.use_min_y = c.use_max_y = True
            c.use_min_z = c.use_max_z = True

            def _bounds(ax, lv):
                if ax not in free_axes:
                    return (0.0, 0.0)
                if rng == "both":
                    return (-lv, lv)
                if rng == "neg":
                    return (-lv, 0.0)
                return (0.0, lv)

            c.min_x, c.max_x = _bounds("X", lim_x)
            c.min_y, c.max_y = (0.0, 0.0)
            c.min_z, c.max_z = _bounds("Z", lim_z)

    # Aggregate & wire all shape key drivers (axis + grid2d + style_variants + L/R mirrors)
    agg = {}
    for c in panel_ctrls:
        for d in c.get("drivers", []):
            dtype = d.get("type", "axis")
            if dtype == "grid2d":
                svars = d.get("style_variants")
                sbone = d.get("style_bone")
                if svars and len(svars) > 1 and sbone and sbone in ctrl_lims:
                    s_lim = ctrl_lims[sbone]
                    for v_idx, v_key in enumerate(svars):
                        for target_k in [v_key] + mirror_keys.get(v_key, []):
                            agg.setdefault(target_k, []).append({
                                "type": "grid2d",
                                "bone": c["name"],
                                "lim_x": d["lim_x"],
                                "lim_z": d["lim_z"],
                                "half_c": d["half_c"],
                                "half_r": d["half_r"],
                                "gx": d["gx"],
                                "gz": d["gz"],
                                "style_bone": sbone,
                                "style_lim": s_lim,
                                "style_idx": v_idx,
                                "style_count": len(svars),
                            })
                else:
                    pk = d["key"]
                    for target_k in [pk] + mirror_keys.get(pk, []):
                        agg.setdefault(target_k, []).append({
                            "type": "grid2d",
                            "bone": c["name"],
                            "lim_x": d["lim_x"],
                            "lim_z": d["lim_z"],
                            "half_c": d["half_c"],
                            "half_r": d["half_r"],
                            "gx": d["gx"],
                            "gz": d["gz"],
                        })
            else:
                pk = d["key"]
                # The Eye L / Eye R sliders close one eye each.
                mirrored = mirror_keys.get(pk, []) if d.get("mirror", True) else []
                for target_k in [pk] + mirrored:
                    agg.setdefault(target_k, []).append({
                        "type": "axis",
                        "bone": c["name"],
                        "axis": d.get("axis", "X"),
                        "dir": d.get("dir", +1),
                        "lim": float(c.get("lim", face_size * 0.308) or (face_size * 0.308)),
                    })

    keyblock = face_mesh.data.shape_keys.key_blocks

    def _add_loc_var(drv, name, bone_name, axis):
        var = drv.variables.new()
        var.name = name
        var.type = "TRANSFORMS"
        tgt = var.targets[0]
        tgt.id = armature
        tgt.bone_target = bone_name
        tgt.transform_type = "LOC_" + axis
        tgt.transform_space = "LOCAL_SPACE"
        return name

    wired = 0
    for key, entries in agg.items():
        sk = keyblock.get(key)
        if sk is None:
            continue
        try:
            sk.driver_remove("value")
        except Exception:
            pass
        drv = sk.driver_add("value").driver
        drv.type = "SCRIPTED"
        terms = []
        for i, e in enumerate(entries):
            if e["type"] == "grid2d":
                vx = _add_loc_var(drv, f"x{i}", e["bone"], "X")
                vz = _add_loc_var(drv, f"z{i}", e["bone"], "Z")
                lx = round(float(e["lim_x"]), 6)
                lz = round(float(e["lim_z"]), 6)
                hc = round(float(e["half_c"]), 4)
                hr = round(float(e["half_r"]), 4)
                gx = round(float(e["gx"]), 4)
                gz = round(float(e["gz"]), 4)
                base_g = f"(max(0,1-abs({vx}/{lx!r}*{hc!r}-{gx!r}))*max(0,1-abs({vz}/{lz!r}*{hr!r}-{gz!r})))"
                if e.get("style_bone") and e.get("style_count", 1) > 1:
                    vs = _add_loc_var(drv, f"s{i}", e["style_bone"], "X")
                    sl = round(float(e["style_lim"]), 6)
                    sc = int(e["style_count"]) - 1
                    si = int(e["style_idx"])
                    terms.append(f"(max(0,1-abs({vs}/{sl!r}*{sc}-{si}))*{base_g})")
                else:
                    terms.append(base_g)
            else:
                v = _add_loc_var(drv, f"v{i}", e["bone"], e["axis"])
                sign = "+" if e["dir"] >= 0 else "-"
                inv_l = 1.0 / max(e["lim"], 1e-5)
                terms.append(f"max(0,({sign}{v})*{inv_l:.6f})")
        drv.expression = "min(1.0, " + " + ".join(terms) + ")" if terms else "0.0"
        wired += 1

    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"[SP FACE RIG] Built HSR-style 3D Shapekey Panel ({len(panel_ctrls)} controls, {wired} shape key drivers) on '{armature.name}'.")
    return True
