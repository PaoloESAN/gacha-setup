# Author: PaoloESAN
# Face Rig Logic for Neverness to Everness (NTE)
# Integrates Isaac/ZZZ direct face widgets and controls with HSR-style side panel expression sliders

import re
import bpy
import math
from mathutils import Vector, Matrix

from setup_wizard.character_rig_setup.shape_keys_panel import (
    build_shape_keys_panel,
    COL_BROW as PANEL_COL_BROW,
    COL_EYE as PANEL_COL_EYE,
    COL_EYELID as PANEL_COL_EYELID,
    COL_MOUTH as PANEL_COL_MOUTH,
    COL_VISEME as PANEL_COL_VISEME,
    COL_EXPRESSION as PANEL_COL_EXPRESSION,
    COL_VFX as PANEL_COL_VFX,
    COL_EXTRA as PANEL_COL_EXTRA,
)

HEAD_BONE_NAME   = None
CLEAN_REBUILD    = True
FLIP_HORIZONTAL  = True
FLIP_VERTICAL    = False
FLIP_EYE_LR      = False

BONE_LEN_F   = 0.020
OFFSET_F     = 0.080
TRAVEL_F     = 0.040
SPACING_F    = 0.050
WIDGET_F     = 1.0
FACERIG_COLLECTION = "Face"
FACERIG_SECONDARY_COLLECTION = "Face (Secondary)"
RIGIFY_UI_ROW = 1

COL_MOUTH      = (0.90, 0.20, 0.20)
COL_CORNER     = (0.15, 0.85, 0.30)
COL_VISEME     = (0.95, 0.85, 0.20)
COL_EYELID     = (0.90, 0.15, 0.15)
COL_EYEAIM     = (0.20, 0.85, 0.90)
COL_EYEGREEN   = (0.20, 0.85, 0.30)
COL_EYEMOTE    = (0.90, 0.20, 0.20)
COL_BROW       = (0.30, 0.80, 0.35)
COL_BROWSAD    = (0.95, 0.45, 0.75)
COL_EBRBONE    = (0.20, 0.55, 0.95)
COL_EBRMASTER  = (0.65, 0.35, 0.90)
COL_EXPRESSION = (0.65, 0.35, 0.90)
COL_TD_SPECIAL = (0.90, 0.40, 0.60)
COL_LABEL      = (0.95, 0.95, 0.95)

HEAD_CANDIDATES = [
    "DEF-spine.006", "ORG-spine.006", "spine.006", "head", "Head", "Head_M", "head_M",
    "Bip001-Head", "Bip001 Head", "Bip001_Head", "Bip001Head", "Bip001 头", "頭", "头",
]


def is_blender_3():
    return bpy.app.version[0] == 3


def find_face_mesh(armature=None):
    nte_signatures = ["look_U", "EL_", "EB_", "jawOpen", "biyan", "TD_", "TDS_", "mouthPucker"]

    def _search(candidates):
        for obj in candidates:
            if obj.type == 'MESH' and obj.data and obj.data.shape_keys:
                kb = obj.data.shape_keys.key_blocks
                if any(any(sig in k for sig in nte_signatures) for k in kb.keys()):
                    return obj

        for obj in candidates:
            if obj.type == 'MESH' and obj.data and obj.data.shape_keys:
                n = obj.name.lower()
                if any(k in n for k in ["face", "head", "skin", "player_", "npc_"]):
                    if not any(ign in n for ign in ["weapon", "gun", "sword"]):
                        return obj
        return None

    if armature is not None:
        arm_meshes = [
            obj for obj in bpy.data.objects
            if obj.type == 'MESH' and obj.data and obj.data.shape_keys
            and (obj.parent == armature or any(m.type == 'ARMATURE' and m.object == armature for m in obj.modifiers))
        ]
        found = _search(arm_meshes)
        if found is not None:
            return found
        if arm_meshes:
            return arm_meshes[0]

    found = _search(bpy.data.objects)
    if found is not None:
        return found

    for obj in bpy.context.view_layer.objects:
        if obj.type == 'MESH' and obj.data and obj.data.shape_keys:
            return obj

    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj.data and obj.data.shape_keys:
            return obj

    return None


def find_armature_and_head(mesh_obj):
    armature = None
    for m in mesh_obj.modifiers:
        if m.type == 'ARMATURE' and m.object:
            armature = m.object
            break
    if armature is None:
        for o in bpy.data.objects:
            if o.type == 'ARMATURE' and o.name in bpy.context.view_layer.objects:
                if not any(ign in o.name.lower() for ign in ['metarig', 'backup']):
                    armature = o
                    break
    if armature is None:
        for o in bpy.data.objects:
            if o.type == 'ARMATURE':
                armature = o
                break
    if armature is None:
        raise Exception("No armature found to attach the NTE face rig to.")

    names = [HEAD_BONE_NAME] if HEAD_BONE_NAME else []
    names += HEAD_CANDIDATES
    head_name = None
    for cand in names:
        if cand and cand in armature.data.bones:
            head_name = cand
            break
    if head_name is None:
        for b in armature.data.bones:
            if 'head' in b.name.lower() or 'spine.006' in b.name.lower():
                head_name = b.name
                break
    if head_name is None:
        head_name = armature.data.bones[0].name
    return armature, head_name


def get_face_metrics(mesh_obj, armature, head_name):
    head_pos = None
    head_tail = None
    head_bone = None

    if armature and head_name and hasattr(armature, 'data') and hasattr(armature.data, 'bones'):
        head_bone = armature.data.bones.get(head_name)
        if head_bone:
            head_pos = armature.matrix_world @ head_bone.head_local
            head_tail = armature.matrix_world @ head_bone.tail_local

    if head_pos and head_tail:
        head_len = (head_tail - head_pos).length
        face_size = max(0.18, min(0.28, head_len * 1.15 if head_len > 0.05 else 0.22))
        fwd_guess = Vector((0.0, -1.0, 0.0))
        up_guess = (head_tail - head_pos).normalized() if head_len > 1e-4 else Vector((0.0, 0.0, 1.0))
        fcx = head_pos + up_guess * (head_len * 0.55) + fwd_guess * (face_size * 0.25)
    else:
        face_size = 0.22
        fcx = Vector((0.0, -0.05, 1.45))

    fwd = Vector((0.0, -1.0, 0.0))
    world_up = Vector((0.0, 0.0, 1.0))

    # The expression grid must stay upright in the normalized character frame.
    # A slanted imported head bone may locate the panel, but must not roll it.
    right = world_up.cross(fwd).normalized()
    up = fwd.cross(right).normalized()

    return fwd, right, up, face_size, fcx


def feature_centroid(mesh_obj, key_names, side=None):
    if not mesh_obj or not mesh_obj.data or not mesh_obj.data.shape_keys:
        return None
    kb = mesh_obj.data.shape_keys.key_blocks
    basis = kb.get("Basis")
    if basis is None or not hasattr(basis, 'data'):
        return None
    key = None
    for kn in key_names:
        if kn in kb:
            key = kb[kn]
            break
    if key is None or not hasattr(key, 'data'):
        return None

    n = len(basis.data)
    deltas = [0.0] * n
    maxd = 0.0
    for i in range(n):
        d = (key.data[i].co - basis.data[i].co).length
        deltas[i] = d
        if d > maxd:
            maxd = d
    if maxd <= 1e-9:
        return None

    thr = maxd * 0.30
    idx = [i for i in range(n) if deltas[i] >= thr]
    if not idx:
        return None

    is_already_single_sided = False
    if key.name:
        kn_low = key.name.lower()
        if "_l" in kn_low or ".l" in kn_low or "left" in kn_low or "_r" in kn_low or ".r" in kn_low or "right" in kn_low:
            is_already_single_sided = True

    if side in ('L', 'R') and not is_already_single_sided:
        xs = sorted(basis.data[i].co.x for i in idx)
        median_x = xs[len(xs) // 2]
        hi = [i for i in idx if basis.data[i].co.x >= median_x]
        lo = [i for i in idx if basis.data[i].co.x < median_x]
        pick = hi if (side == 'L') != FLIP_EYE_LR else lo
        idx = pick or idx

    c = Vector((0.0, 0.0, 0.0))
    for i in idx:
        c += basis.data[i].co
    c /= len(idx)
    return mesh_obj.matrix_world @ c


def get_shapekey_side(mesh_obj, sk_name, fcx, right):
    """
    Returns +1 if the shapekey's vertices are on the +right side of the face (Viewer's Right / +X / Blender .L),
    -1 if on the -right side (Viewer's Left / -X / Blender .R), or 0 if centered.
    """
    if not mesh_obj or not sk_name:
        return 0
    c = feature_centroid(mesh_obj, [sk_name])
    if c is not None:
        dot = (c - fcx).dot(right)
        if dot > 0.005:
            return +1
        elif dot < -0.005:
            return -1
    name_low = sk_name.lower()
    if "_r" in name_low or ".r" in name_low or "right" in name_low:
        return +1
    elif "_l" in name_low or ".l" in name_low or "left" in name_low:
        return -1
    return 0


def pick_primary_key(keyblock, candidates):
    for c in candidates:
        if c in keyblock:
            return c
    return None


_NTE_VFX_LABEL_MAP = {
    "lianhong": "Blush",
    "haixiu": "Shy",
    "heixian": "Gloomy",
    "liuhan2": "Sweat 2",
    "liuhan": "Sweat",
    "gandonglei": "TouchCry",
    "yankuanglei": "TearEye",
    "leizhu": "Tear",
    "liulei": "Cry",
    "shengluehao": "Dots",
    "tanqi": "Sigh",
    "xianquan": "Spiral",
    "yunxuan": "Dizzy",
}


def _nte_clean_label(raw_name, strip_prefix_re=None):
    s = raw_name
    if strip_prefix_re:
        s = re.sub(strip_prefix_re, '', s, flags=re.IGNORECASE)
    # Translate common Chinese pinyin VFX tags into readable English labels
    s_low = s.lower()
    for py_key, en_val in _NTE_VFX_LABEL_MAP.items():
        if s_low.startswith(py_key):
            rest = s[len(py_key):]
            s = en_val + rest
            break
    s = s.replace("_01_", " ").replace("_01", "").replace("_", " ").strip()
    return s or raw_name


def _nte_pair_op_clo_keys(keys):
    """Order _OP and _CLO expression keys so matching pairs sit side by side in 2 columns."""
    op_map = {}
    clo_map = {}
    singles = []
    for k in sorted(keys):
        if k.endswith("_OP"):
            op_map[k[:-3]] = k
        elif k.endswith("_CLO"):
            clo_map[k[:-4]] = k
        else:
            singles.append(k)

    paired = []
    seen_bases = set()
    for base in sorted(set(op_map.keys()) | set(clo_map.keys())):
        if base in seen_bases:
            continue
        seen_bases.add(base)
        if base in op_map and base in clo_map:
            paired.append(op_map[base])
            paired.append(clo_map[base])
        elif base in op_map:
            singles.append(op_map[base])
        elif base in clo_map:
            singles.append(clo_map[base])
    return paired + singles


def _nte_active_shape_keys(mesh_obj, min_delta=0.0002):
    """Return set of shape key names that actually deform vertices (>= min_delta meters)."""
    if not mesh_obj or not mesh_obj.data or not mesh_obj.data.shape_keys:
        return set()
    kb = mesh_obj.data.shape_keys.key_blocks
    basis = kb.get("Basis")
    if basis is None:
        return set(kb.keys())
    active = set()
    b_data = basis.data
    n = len(b_data)
    thr_sq = min_delta * min_delta
    for name, sk in kb.items():
        if name == "Basis":
            continue
        s_data = sk.data
        for i in range(n):
            d = s_data[i].co - b_data[i].co
            if d.x * d.x + d.y * d.y + d.z * d.z >= thr_sq:
                active.add(name)
                break
    return active


def plan_nte_controls(mesh_obj, armature, head_name, keyblock, wgt_coll=None, unique_tag=""):
    fwd, right, up, face_size, fcx = get_face_metrics(mesh_obj, armature, head_name)

    OFFSET  = face_size * OFFSET_F
    LIM     = face_size * TRAVEL_F

    def place(feature, h=0.0, v=0.0):
        return feature + fwd * OFFSET + right * h + up * v

    controls = []
    handled_keys = set()
    active_sk = _nte_active_shape_keys(mesh_obj, min_delta=0.0002)

    # 0. Ignore default/basis rest keys, split NTE-Eye-* keys, eye scale keys (handled by 3D EyeTrack), and dead keys
    for k in keyblock.keys():
        kl = k.lower()
        if (
            kl in ["basis", "default", "rest", "00_default_brow", "00_default_eye", "00_default_mouth"]
            or k.startswith("NTE-Eye-")
            or k in ("eye_SF", "eye_Stretch")
            or k not in active_sk
        ):
            handled_keys.add(k)

    # -------------------------------------------------------------------------
    # Physical Side Classification:
    # +right (+X): Viewer's RIGHT / Character's LEFT (White hair side / Blender .L)
    # -right (-X): Viewer's LEFT / Character's RIGHT (Black hair side / Blender .R)
    # -------------------------------------------------------------------------

    # 1. Classify Wink shapekeys
    wink_keys_posX = []
    wink_keys_negX = []
    for k in ["biyan_R", "biyan_r", "biyan_L", "biyan_l", "biyan", "biyan1"]:
        if k in keyblock:
            s = get_shapekey_side(mesh_obj, k, fcx, right)
            if s == +1 and k not in wink_keys_posX:
                wink_keys_posX.append(k)
            elif s == -1 and k not in wink_keys_negX:
                wink_keys_negX.append(k)

    # 2. Classify Happy / Smile close shapekeys
    happy_keys_posX = []
    happy_keys_negX = []
    for k in ["EL_Happy_r_CLO", "EL_Happy_R_CLO", "EL_Happy_l_CLO", "EL_Happy_L_CLO", "EL_Smile_01_CLO", "biyan1"]:
        if k in keyblock:
            s = get_shapekey_side(mesh_obj, k, fcx, right)
            if s == +1 and k not in happy_keys_posX:
                happy_keys_posX.append(k)
            elif s == -1 and k not in happy_keys_negX:
                happy_keys_negX.append(k)

    # 3. Classify Eyebrow Up/Down shapekeys
    brow_keys_posX = []
    brow_keys_negX = []
    for k in ["EB_UD_R", "EB_UD_r", "EB_R_UD", "EB_r_UD", "EB_UD_L", "EB_UD_l", "EB_L_UD", "EB_l_UD"]:
        if k in keyblock:
            s = get_shapekey_side(mesh_obj, k, fcx, right)
            if s == +1 and k not in brow_keys_posX:
                brow_keys_posX.append(k)
            elif s == -1 and k not in brow_keys_negX:
                brow_keys_negX.append(k)

    # 4. Compute physical positions
    pos_eye_posX = feature_centroid(mesh_obj, wink_keys_posX + happy_keys_posX) or (fcx + up * (face_size * 0.06) + right * (face_size * 0.16) + fwd * (face_size * 0.04))
    pos_eye_negX = feature_centroid(mesh_obj, wink_keys_negX + happy_keys_negX) or (fcx + up * (face_size * 0.06) - right * (face_size * 0.16) + fwd * (face_size * 0.04))

    pos_brow_posX = feature_centroid(mesh_obj, brow_keys_posX) or (pos_eye_posX + up * (face_size * 0.14))
    pos_brow_negX = feature_centroid(mesh_obj, brow_keys_negX) or (pos_eye_negX + up * (face_size * 0.14))

    eyeC = (pos_eye_posX + pos_eye_negX) * 0.5
    browCenter = (pos_brow_posX + pos_brow_negX) * 0.5

    # 5. Mouth Centroid
    mouth_keys = [k for k in keyblock.keys() if "jawopen" in k.lower() or "mouth" in k.lower()]
    mouth = feature_centroid(mesh_obj, ["jawOpen", "jawOpen_a", "jawOpen_Happy_01_OP", "mouthPucker", "mouthRollLower"] + mouth_keys)
    if mouth is None:
        mouth = fcx - up * (face_size * 0.24) + fwd * (face_size * 0.04)

    tri_scale = Vector((face_size * 0.038,) * 3)

    # =========================================================================
    # 1. DIRECT FACIAL CONTROLS
    # =========================================================================

    # 1.A Eye Aim / Look Directions (8 directions)
    look_u = pick_primary_key(keyblock, ["look_U", "Look_U", "Eye_Up"])
    look_d = pick_primary_key(keyblock, ["look_D", "Look_D", "Eye_Down"])
    look_l = pick_primary_key(keyblock, ["look_L", "Look_L", "Eye_Left"])
    look_r = pick_primary_key(keyblock, ["look_R", "Look_R", "Eye_Right"])
    look_lu = pick_primary_key(keyblock, ["look_LU", "Look_LU"])
    look_ld = pick_primary_key(keyblock, ["look_LD", "Look_LD"])
    look_ru = pick_primary_key(keyblock, ["look_RU", "Look_RU"])
    look_rd = pick_primary_key(keyblock, ["look_RD", "Look_RD"])

    aim_drv = []
    right_x_dir = +1 if FLIP_HORIZONTAL else -1
    left_x_dir = -1 if FLIP_HORIZONTAL else +1

    if look_u:
        aim_drv.append({'key': look_u, 'axis': 'Z', 'dir': +1})
        handled_keys.add(look_u)
    if look_d:
        aim_drv.append({'key': look_d, 'axis': 'Z', 'dir': -1})
        handled_keys.add(look_d)
    if look_r:
        aim_drv.append({'key': look_r, 'axis': 'X', 'dir': right_x_dir})
        handled_keys.add(look_r)
    if look_l:
        aim_drv.append({'key': look_l, 'axis': 'X', 'dir': left_x_dir})
        handled_keys.add(look_l)

    if look_ru:
        aim_drv.append({'key': look_ru, 'axis': 'Z', 'dir': +1, 'extra_axis': 'X', 'extra_dir': right_x_dir, 'is_diagonal': True})
        handled_keys.add(look_ru)
    if look_rd:
        aim_drv.append({'key': look_rd, 'axis': 'Z', 'dir': -1, 'extra_axis': 'X', 'extra_dir': right_x_dir, 'is_diagonal': True})
        handled_keys.add(look_rd)
    if look_lu:
        aim_drv.append({'key': look_lu, 'axis': 'Z', 'dir': +1, 'extra_axis': 'X', 'extra_dir': left_x_dir, 'is_diagonal': True})
        handled_keys.add(look_lu)
    if look_ld:
        aim_drv.append({'key': look_ld, 'axis': 'Z', 'dir': -1, 'extra_axis': 'X', 'extra_dir': left_x_dir, 'is_diagonal': True})
        handled_keys.add(look_ld)

    # Eye gaze (look_*) and pupil scale (eye_SF/eye_Stretch) are handled by the
    # Genshin-style 3D Eye-Track-Master + Eye.L / Eye.R controls (setup_nte_eye_tracking).

    # 1.B Eye Open (.L at +X / Viewer Right, .R at -X / Viewer Left)
    open_cand = pick_primary_key(keyblock, ["EL_Surprised_01_OP", "EL_Surprised_01", "EL_Up"])
    if open_cand:
        controls.append({
            'name': 'CTRL-Eye_Open.L',
            'collection': FACERIG_COLLECTION,
            'color': COL_EYELID,
            'group': 'Face Eyelid',
            'head': place(pos_eye_posX, v=face_size * 0.045),
            'widget': 'isaac_blink_top',
            'lim': LIM,
            'free': ('Z',),
            'range': 'pos',
            'shape_scale': tri_scale,
            'drivers': [{'key': open_cand, 'axis': 'Z', 'dir': +1}]
        })
        controls.append({
            'name': 'CTRL-Eye_Open.R',
            'collection': FACERIG_COLLECTION,
            'color': COL_EYELID,
            'group': 'Face Eyelid',
            'head': place(pos_eye_negX, v=face_size * 0.045),
            'widget': 'isaac_blink_top',
            'lim': LIM,
            'free': ('Z',),
            'range': 'pos',
            'shape_scale': tri_scale,
            'drivers': [{'key': open_cand, 'axis': 'Z', 'dir': +1}]
        })

    # 1.C Eye Wink & Smile Close (.L at +X / Viewer Right, .R at -X / Viewer Left)
    wink_k_posX = wink_keys_posX[0] if wink_keys_posX else None
    happy_k_posX = happy_keys_posX[0] if happy_keys_posX else None
    wdrv_posX = []
    if wink_k_posX:
        wdrv_posX.append({'key': wink_k_posX, 'axis': 'Z', 'dir': -1})
        handled_keys.add(wink_k_posX)
    if happy_k_posX and happy_k_posX != wink_k_posX:
        wdrv_posX.append({'key': happy_k_posX, 'axis': 'Z', 'dir': +1})
        handled_keys.add(happy_k_posX)

    if wdrv_posX:
        controls.append({
            'name': 'CTRL-Eye_Wink.L',
            'collection': FACERIG_COLLECTION,
            'color': COL_EYELID,
            'group': 'Face Eyelid',
            'head': place(pos_eye_posX, v=-face_size * 0.045),
            'widget': 'isaac_blink_bot',
            'lim': LIM,
            'free': ('Z',),
            'range': 'both',
            'shape_scale': tri_scale,
            'drivers': wdrv_posX
        })

    wink_k_negX = wink_keys_negX[0] if wink_keys_negX else None
    happy_k_negX = happy_keys_negX[0] if happy_keys_negX else None
    wdrv_negX = []
    if wink_k_negX:
        wdrv_negX.append({'key': wink_k_negX, 'axis': 'Z', 'dir': -1})
        handled_keys.add(wink_k_negX)
    if happy_k_negX and happy_k_negX != wink_k_negX:
        wdrv_negX.append({'key': happy_k_negX, 'axis': 'Z', 'dir': +1})
        handled_keys.add(happy_k_negX)

    if wdrv_negX:
        controls.append({
            'name': 'CTRL-Eye_Wink.R',
            'collection': FACERIG_COLLECTION,
            'color': COL_EYELID,
            'group': 'Face Eyelid',
            'head': place(pos_eye_negX, v=-face_size * 0.045),
            'widget': 'isaac_blink_bot',
            'lim': LIM,
            'free': ('Z',),
            'range': 'both',
            'shape_scale': tri_scale,
            'drivers': wdrv_negX
        })

    # 1.D Center Eye Viseme / Emote Pad
    eye_pad_drv = []
    biyan_all = pick_primary_key(keyblock, ["biyan", "TD_EyesClo", "biyan1"])
    eye_down = pick_primary_key(keyblock, ["EL_Down", "eye_SF"])
    corner_up = pick_primary_key(keyblock, ["EL_CornerUp", "EL_Light_Up"])
    corner_down = pick_primary_key(keyblock, ["EL_CornerDown", "EL_Light_L"])

    if biyan_all and biyan_all not in handled_keys:
        eye_pad_drv.append({'key': biyan_all, 'axis': 'Z', 'dir': +1})
        handled_keys.add(biyan_all)
    if eye_down and eye_down not in handled_keys:
        eye_pad_drv.append({'key': eye_down, 'axis': 'Z', 'dir': -1})
        handled_keys.add(eye_down)
    if corner_up and corner_up not in handled_keys:
        eye_pad_drv.append({'key': corner_up, 'axis': 'X', 'dir': +1})
        handled_keys.add(corner_up)
    if corner_down and corner_down not in handled_keys:
        eye_pad_drv.append({'key': corner_down, 'axis': 'X', 'dir': -1})
        handled_keys.add(corner_down)

    if eye_pad_drv:
        controls.append({
            'name': 'CTRL-Eye-Viseme-Pad',
            'collection': FACERIG_COLLECTION,
            'color': COL_EYEMOTE,
            'group': 'Face Eye-Emote',
            'head': place(eyeC),
            'widget': 'eyeblink',
            'lim': LIM,
            'free': ('X', 'Z'),
            'range': 'both',
            'shape_scale': Vector((face_size * 0.042, face_size * 0.048, face_size * 0.032)),
            'drivers': eye_pad_drv
        })

    # 1.E Eyebrows Direct Controls (.L at +X / Viewer Right, .R at -X / Viewer Left)
    eb_k_posX = brow_keys_posX[0] if brow_keys_posX else None
    if eb_k_posX:
        handled_keys.add(eb_k_posX)
        controls.append({
            'name': 'CTRL-Brow-L_Up',
            'collection': FACERIG_COLLECTION,
            'color': COL_BROW,
            'group': 'Face Eyebrow',
            'head': place(pos_brow_posX),
            'widget': 'eyeblink',
            'lim': LIM,
            'free': ('Z',),
            'range': 'both',
            'shape_scale': Vector((face_size * 0.040, face_size * 0.045, face_size * 0.025)),
            'drivers': [{'key': eb_k_posX, 'axis': 'Z', 'dir': +1}]
        })

    eb_k_negX = brow_keys_negX[0] if brow_keys_negX else None
    if eb_k_negX:
        handled_keys.add(eb_k_negX)
        controls.append({
            'name': 'CTRL-Brow-R_Up',
            'collection': FACERIG_COLLECTION,
            'color': COL_BROW,
            'group': 'Face Eyebrow',
            'head': place(pos_brow_negX),
            'widget': 'eyeblink',
            'lim': LIM,
            'free': ('Z',),
            'range': 'both',
            'shape_scale': Vector((face_size * 0.040, face_size * 0.045, face_size * 0.025)),
            'drivers': [{'key': eb_k_negX, 'axis': 'Z', 'dir': +1}]
        })

    # Eyebrow Center Pad
    eb_pad_drv = []
    eb_happy = pick_primary_key(keyblock, ["EB_happy_01", "EB_Happy_01", "EB_Smile_01"])
    eb_sad = pick_primary_key(keyblock, ["EB_Sad_01", "EB_Tired_01"])
    eb_angry = pick_primary_key(keyblock, ["EB_Angry_01", "EB_Evil_01"])
    eb_surprised = pick_primary_key(keyblock, ["EB_Surprised_01", "EB_Doubt_01"])

    if eb_happy: eb_pad_drv.append({'key': eb_happy, 'axis': 'Z', 'dir': +1})
    if eb_sad: eb_pad_drv.append({'key': eb_sad, 'axis': 'Z', 'dir': -1})
    if eb_angry: eb_pad_drv.append({'key': eb_angry, 'axis': 'X', 'dir': +1})
    if eb_surprised: eb_pad_drv.append({'key': eb_surprised, 'axis': 'X', 'dir': -1})

    if eb_pad_drv:
        controls.append({
            'name': 'CTRL-Eyebrow-Viseme-Pad',
            'collection': FACERIG_COLLECTION,
            'color': COL_EBRMASTER,
            'group': 'Face Eyebrow',
            'head': place(browCenter),
            'widget': 'pad',
            'lim': LIM,
            'free': ('X', 'Z'),
            'range': 'both',
            'shape_scale': Vector((face_size * 0.055, face_size * 0.060, face_size * 0.038)),
            'drivers': eb_pad_drv
        })

    # 1.F Mouth Main Shift (Lipsmaster)
    mouth_drv = []
    jaw_open = pick_primary_key(keyblock, ["jawOpen", "jawOpen_a"])
    jaw_yi = pick_primary_key(keyblock, ["jawOpen_yi", "jawOpen_Smile_01_OP", "jawOpen_Happy_01_OP"])
    mouth_pucker = pick_primary_key(keyblock, ["mouthPucker", "jawOpen_wu"])
    mouth_funnel = pick_primary_key(keyblock, ["mouthFunnel", "jawOpen_o"])

    if jaw_yi: mouth_drv.append({'key': jaw_yi, 'axis': 'Z', 'dir': +1})
    if jaw_open:
        mouth_drv.append({'key': jaw_open, 'axis': 'Z', 'dir': -1})
        handled_keys.add(jaw_open)
    if mouth_pucker: mouth_drv.append({'key': mouth_pucker, 'axis': 'X', 'dir': +1})
    if mouth_funnel: mouth_drv.append({'key': mouth_funnel, 'axis': 'X', 'dir': -1})

    if mouth_drv:
        mouth_scale = Vector((face_size * 0.080, face_size * 0.080, face_size * 0.045))
        controls.append({
            'name': 'CTRL-Mouth-Shift',
            'collection': FACERIG_COLLECTION,
            'color': COL_MOUTH,
            'group': 'Face Mouth',
            'head': place(mouth),
            'widget': 'lipsmaster',
            'lim': LIM,
            'free': ('X', 'Z'),
            'range': 'both',
            'shape_scale': mouth_scale,
            'drivers': mouth_drv
        })

    # =========================================================================
    # 2. GENSHIN-STYLE FRAMED CONTROL PANEL (to the viewer's right of the head)
    # =========================================================================
    main_sections = []   # Column 1: Brows + Eyes
    mouth_sections = []  # Column 2: Mouth
    vfx_sections = []    # Column 3: 2D VFX + Extra

    all_keys = list(keyblock.keys())

    # --- 2.A BROWS SECTION ---
    brow_rows = []
    brow_vsliders = []
    if eb_k_posX:
        brow_vsliders.append({
            'name': 'CTRL-Panel_Brow_L',
            'label': 'L',
            'color': PANEL_COL_BROW,
            'group': 'Face Eyebrow',
            'range': 'both',
            'drivers': [{'key': eb_k_posX, 'axis': 'Z', 'dir': +1, 'bidir': True}],
        })
    if eb_k_negX:
        brow_vsliders.append({
            'name': 'CTRL-Panel_Brow_R',
            'label': 'R',
            'color': PANEL_COL_BROW,
            'group': 'Face Eyebrow',
            'range': 'both',
            'drivers': [{'key': eb_k_negX, 'axis': 'Z', 'dir': +1, 'bidir': True}],
        })
    for rot_k, rot_lbl in (("EB_Rotate_01", "Rot1"), ("EB_Rotate_02", "Rot2")):
        if rot_k in keyblock and rot_k not in handled_keys:
            handled_keys.add(rot_k)
            brow_vsliders.append({
                'name': f'CTRL-Panel_{rot_k}',
                'label': rot_lbl,
                'color': PANEL_COL_BROW,
                'group': 'Face Eyebrow',
                'range': 'pos',
                'drivers': [{'key': rot_k, 'axis': 'Z', 'dir': +1}],
            })
    # --- 2.A + 2.B BROWS & EYES SECTION (2D Expression Grid Pads + Genshin Eyelids + Aim/Lid V-Sliders) ---
    be_rows = []
    grid_pads_be = []
    style_sliders_be = []

    def _nte_pack_grid_pad(items_spec, pad_name, title, color, group, style_bone=None):
        """items_spec: list of (short_lbl, keys_or_levels). Returns (pad_dict, overflow_count)."""
        if len(items_spec) < 3:
            return None, 0
        use = items_spec[:10]
        if len(use) <= 8:
            cols, rows, pw = 2, 2, face_size * 0.44
            coords = [(-1, +1), (0, +1), (+1, +1), (-1, 0), (+1, 0), (-1, -1), (0, -1), (+1, -1)]
        else:
            cols, rows, pw = 4, 2, face_size * 0.72
            coords = [(-2, +1), (-1, +1), (0, +1), (+1, +1), (+2, +1), (-2, -1), (-1, -1), (0, -1), (+1, -1), (+2, -1)]
        targets = []
        for (slbl, lvls), (gx, gz) in zip(use, coords):
            first_k = lvls[0][0] if isinstance(lvls[0], (list, tuple)) else lvls[0]
            targets.append({
                'label': slbl,
                'key': first_k,
                'gx': gx,
                'gz': gz,
                'style_variants': lvls if (len(lvls) > 1 or isinstance(lvls[0], (list, tuple))) else None,
            })
        return {
            'name': pad_name,
            'title': title,
            'grid_cols': cols,
            'grid_rows': rows,
            'width': pw,
            'height': face_size * 0.44,
            'color': color,
            'group': group,
            'style_bone': style_bone,
            'targets': targets,
        }, len(use)

    # 1. Eyebrows 2D Grid Pad (EB_* expressions)
    unhandled_eb = sorted(
        k for k in all_keys
        if (k.startswith("EB_") or "eyebrow" in k.lower() or "brow" in k.lower())
        and k not in handled_keys
    )
    if len(unhandled_eb) >= 3:
        eb_specs = []
        for k in unhandled_eb[:10]:
            handled_keys.add(k)
            lbl = _nte_clean_label(k, r'^(?:EB_|Eyebrow_|brow_)').replace(' 01', '').strip()
            eb_specs.append((lbl[:5] if len(lbl) > 6 else lbl, [k]))
        b_pad, _ = _nte_pack_grid_pad(eb_specs, 'CTRL-NTE_Brow_Pad', 'Eyebrows', PANEL_COL_BROW, 'Face Eyebrow')
        if b_pad:
            grid_pads_be.append(b_pad)
        unhandled_eb = unhandled_eb[10:]

    # 2. Eyes 2D Grid Pad (EL_* grouped by OP / CLO pairs + Eye State slider)
    raw_el = sorted(
        k for k in all_keys
        if (k.startswith("EL_") or k.startswith("El_") or "eye" in k.lower())
        and not k.startswith(("TD_", "TDS_"))
        and k not in handled_keys
        and k not in ("EL_Up", "EL_Down", "EL_Light_L", "EL_Light_Up")
    )
    el_groups = {}
    for k in raw_el:
        base = re.sub(r'_(?:OP|CLO)$', '', k, flags=re.IGNORECASE)
        slot = 'clo' if k.upper().endswith('_CLO') else 'op'
        el_groups.setdefault(base, {})[slot] = k
    el_bases = sorted(el_groups.keys())
    has_el_state = any('op' in g and 'clo' in g for g in el_groups.values())
    if len(el_bases) >= 3:
        e_state_bone = 'CTRL-NTE_Eye_State' if has_el_state else None
        el_specs = []
        for b in el_bases[:10]:
            g = el_groups[b]
            for vk in g.values():
                handled_keys.add(vk)
            lbl = _nte_clean_label(b, r'^(?:EL_|El_|Eye_)').replace(' 01', '').strip()
            short = lbl[:5] if len(lbl) > 6 else lbl
            if 'op' in g and 'clo' in g:
                el_specs.append((short, [g['op'], g['clo']]))
            else:
                only_k = next(iter(g.values()))
                el_specs.append((short, [only_k]))
        e_pad, _ = _nte_pack_grid_pad(el_specs, 'CTRL-NTE_Eye_Pad', 'Eyes', PANEL_COL_EYE, 'Face Eye Expressions', style_bone=e_state_bone)
        if e_pad:
            grid_pads_be.append(e_pad)
            if e_state_bone:
                style_sliders_be.append({
                    'name': e_state_bone,
                    'label': 'Eye State (OP -> CLO)',
                    'color': PANEL_COL_EYE,
                    'group': 'Face Eye Expressions',
                    'drivers': [],
                })

    if grid_pads_be:
        be_rows.append({'type': 'grid_pads_row', 'pads': grid_pads_be})

    # 3. Wink/Blink/Brow/Lid/Corner V-Sliders (Eye Aim & Scale live on 3D Eye-Track-Master + Eye.L/R)
    panel_eye_pad = None

    eye_vsliders = []
    if wdrv_negX:
        eye_vsliders.append({
            'name': 'CTRL-Panel_Wink_R',
            'label': 'Wink R',
            'color': PANEL_COL_EYELID,
            'group': 'Face Eyelid',
            'range': 'both',
            'drivers': list(wdrv_negX),
        })
    if wdrv_posX:
        eye_vsliders.append({
            'name': 'CTRL-Panel_Wink_L',
            'label': 'Wink L',
            'color': PANEL_COL_EYELID,
            'group': 'Face Eyelid',
            'range': 'both',
            'drivers': list(wdrv_posX),
        })
    if biyan_all:
        b_drv = [{'key': biyan_all, 'axis': 'Z', 'dir': -1}]
        if "biyan1" in keyblock and "biyan1" != biyan_all:
            b_drv.append({'key': "biyan1", 'axis': 'Z', 'dir': +1})
            handled_keys.add("biyan1")
        eye_vsliders.append({
            'name': 'CTRL-Panel_Blink',
            'label': 'Blink',
            'color': PANEL_COL_EYELID,
            'group': 'Face Eyelid',
            'range': 'both' if len(b_drv) > 1 else 'neg',
            'drivers': b_drv,
        })
    eye_vsliders.extend(brow_vsliders)

    el_up_k = pick_primary_key(keyblock, ["EL_Up"])
    el_dn_k = pick_primary_key(keyblock, ["EL_Down"])
    lid_drv = []
    if el_up_k:
        lid_drv.append({'key': el_up_k, 'axis': 'Z', 'dir': +1})
        handled_keys.add(el_up_k)
    if el_dn_k:
        lid_drv.append({'key': el_dn_k, 'axis': 'Z', 'dir': -1})
        handled_keys.add(el_dn_k)
    if lid_drv:
        eye_vsliders.append({
            'name': 'CTRL-Panel_EyeLid',
            'label': 'Lid',
            'color': PANEL_COL_EYE,
            'group': 'Face Eye Expressions',
            'range': 'both' if len(lid_drv) > 1 else ('pos' if lid_drv[0]['dir'] > 0 else 'neg'),
            'drivers': lid_drv,
        })

    cor_drv = []
    if corner_up and "Corner" in corner_up:
        cor_drv.append({'key': corner_up, 'axis': 'Z', 'dir': +1})
        handled_keys.add(corner_up)
    if corner_down and "Corner" in corner_down:
        cor_drv.append({'key': corner_down, 'axis': 'Z', 'dir': -1})
        handled_keys.add(corner_down)
    if cor_drv:
        eye_vsliders.append({
            'name': 'CTRL-Panel_EyeCorner',
            'label': 'Corn',
            'color': PANEL_COL_EYE,
            'group': 'Face Eye Expressions',
            'range': 'both' if len(cor_drv) > 1 else 'pos',
            'drivers': cor_drv,
        })

    if style_sliders_be:
        be_rows.append({'type': 'grid', 'cols': len(style_sliders_be), 'items': style_sliders_be})

    if panel_eye_pad or eye_vsliders:
        be_rows.append({
            'type': 'vsliders_and_pad',
            'pad': panel_eye_pad,
            'vsliders': eye_vsliders,
            'v_height': face_size * 0.28,
            'pad_size': face_size * 0.28,
        })

    # Leftover brow/eye keys fallback
    leftover_be = [k for k in unhandled_eb if k not in handled_keys] + [
        k for k in all_keys
        if (k.startswith("EL_") or k.startswith("El_") or "eye" in k.lower() or "biyan" in k.lower())
        and not k.startswith(("TD_", "TDS_"))
        and k not in handled_keys
    ]
    if leftover_be:
        el_items = []
        for k in _nte_pair_op_clo_keys(leftover_be):
            handled_keys.add(k)
            lbl = _nte_clean_label(k, r'^(?:EB_|EL_|El_|Eye_)')
            el_items.append({
                'name': f"CTRL-BE_{k}",
                'label': lbl,
                'color': PANEL_COL_EYE,
                'group': 'Face Eye Expressions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        be_rows.append({'type': 'grid', 'cols': 2, 'items': el_items})

    if be_rows:
        main_sections.append({'title': 'Brows & Eyes', 'rows': be_rows})

    # --- 2.C MOUTH SECTION (Osipa Pad + Viseme Console + Mouth Expr 2D Grid + OP/CLO State) ---
    mouth_rows = []
    panel_mouth_pad = None
    if mouth_drv:
        panel_mouth_pad = {
            'name': 'CTRL-Panel_MouthPad',
            'label': 'Mouth',
            'edge_labels': ('Puck', 'Funn', 'Yi', 'Open'),
            'color': PANEL_COL_MOUTH,
            'group': 'Face Mouth',
            'drivers': list(mouth_drv),
        }

    viseme_map = [
        ("A", ["jawOpen_a", "jawOpen_A"]),
        ("E", ["jawOpen_ei", "jawOpen_e", "jawOpen_E"]),
        ("I", ["jawOpen_yi", "jawOpen_i", "jawOpen_I"]),
        ("O", ["jawOpen_o", "jawOpen_O"]),
        ("U", ["jawOpen_wu", "jawOpen_u", "jawOpen_U"]),
    ]
    viseme_vsliders = []
    for label, cands in viseme_map:
        pk = pick_primary_key(keyblock, cands)
        if pk and pk not in handled_keys:
            handled_keys.add(pk)
            viseme_vsliders.append({
                'name': f"CTRL-Viseme_{label}",
                'label': label,
                'color': PANEL_COL_VISEME,
                'group': 'Face Visemes',
                'range': 'pos',
                'drivers': [{'key': pk, 'axis': 'Z', 'dir': +1}],
            })

    if panel_mouth_pad or viseme_vsliders:
        mouth_rows.append({
            'type': 'vsliders_and_pad',
            'pad': panel_mouth_pad,
            'pad_size': face_size * 0.42,
            'vsliders': viseme_vsliders,
            'v_height': face_size * 0.42,
        })

    roll_sliders = []
    for roll_k, roll_lbl in (("mouthRollUpper", "Upper Lip Roll"), ("mouthRollLower", "Lower Lip Roll")):
        if roll_k in keyblock and roll_k not in handled_keys:
            handled_keys.add(roll_k)
            roll_sliders.append({
                'name': f"CTRL-Mth_{roll_k}",
                'label': roll_lbl,
                'color': PANEL_COL_VISEME,
                'group': 'Face Visemes',
                'drivers': [{'key': roll_k, 'axis': 'X', 'dir': +1}],
            })
    if roll_sliders:
        mouth_rows.append({'type': 'grid', 'cols': len(roll_sliders), 'items': roll_sliders})

    # Mouth Expressions 2D Grid Pad (jawOpen_* grouped by OP/CLO pairs + Mouth State slider)
    unhandled_mouth = sorted(
        k for k in all_keys
        if (k.startswith("jawOpen_") or "mouth" in k.lower() or "jaw" in k.lower())
        and not k.startswith(("TD_", "TDS_"))
        and k not in handled_keys
    )
    m_groups = {}
    for k in unhandled_mouth:
        base = re.sub(r'_(?:OP|CLO)$', '', k, flags=re.IGNORECASE)
        slot = 'clo' if k.upper().endswith('_CLO') else 'op'
        m_groups.setdefault(base, {})[slot] = k
    m_bases = sorted(m_groups.keys())
    has_m_state = any('op' in g and 'clo' in g for g in m_groups.values())
    m_grid_pads = []
    m_state_slider = None
    if len(m_bases) >= 3:
        m_state_bone = 'CTRL-NTE_Mouth_State' if has_m_state else None
        m_specs = []
        for b in m_bases[:10]:
            g = m_groups[b]
            for vk in g.values():
                handled_keys.add(vk)
            lbl = _nte_clean_label(b, r'^(?:jawOpen_|mouth)').replace(' 01', '').strip()
            short = lbl[:5] if len(lbl) > 6 else lbl
            if 'op' in g and 'clo' in g:
                m_specs.append((short, [g['op'], g['clo']]))
            else:
                m_specs.append((short, [next(iter(g.values()))]))
        mp1, _ = _nte_pack_grid_pad(m_specs, 'CTRL-NTE_Mouth_Expr_Pad', 'Mouth Expr', PANEL_COL_EXPRESSION, 'Face Mouth Expressions', style_bone=m_state_bone)
        if mp1:
            m_grid_pads.append(mp1)
        if m_state_bone:
            m_state_slider = {
                'name': m_state_bone,
                'label': 'Mouth State (OP -> CLO)',
                'color': PANEL_COL_EXPRESSION,
                'group': 'Face Mouth Expressions',
                'drivers': [],
            }
        # Pack overflow bases (10..18) into a second compact Mouth Act 2x2 pad
        extra_bases = m_bases[10:]
        if len(extra_bases) >= 3:
            m2_specs = []
            for b in extra_bases[:8]:
                g = m_groups[b]
                for vk in g.values():
                    handled_keys.add(vk)
                lbl = _nte_clean_label(b, r'^(?:jawOpen_|mouth)').replace(' 01', '').strip()
                short = lbl[:5] if len(lbl) > 6 else lbl
                if 'op' in g and 'clo' in g:
                    m2_specs.append((short, [g['op'], g['clo']]))
                else:
                    m2_specs.append((short, [next(iter(g.values()))]))
            mp2, _ = _nte_pack_grid_pad(m2_specs, 'CTRL-NTE_Mouth_Act_Pad', 'Mouth Act', PANEL_COL_EXPRESSION, 'Face Mouth Expressions', style_bone=m_state_bone)
            if mp2:
                m_grid_pads.append(mp2)

    if m_grid_pads:
        mouth_rows.append({'type': 'grid_pads_row', 'pads': m_grid_pads})
    if m_state_slider:
        mouth_rows.append({'type': 'grid', 'cols': 1, 'items': [m_state_slider]})

    rem_mouth = [k for k in unhandled_mouth if k not in handled_keys]
    if rem_mouth:
        m_items = []
        for k in _nte_pair_op_clo_keys(rem_mouth):
            handled_keys.add(k)
            lbl = _nte_clean_label(k, r'^(?:jawOpen_|mouth)')
            clean_k = k.replace("jawOpen_", "").replace("mouth", "")
            m_items.append({
                'name': f"CTRL-Mth_{clean_k}" if clean_k else f"CTRL-{k}",
                'label': lbl,
                'color': PANEL_COL_EXPRESSION,
                'group': 'Face Mouth Expressions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        mouth_rows.append({'type': 'grid', 'cols': 2, 'items': m_items})

    if mouth_rows:
        mouth_sections.append({'title': 'Mouth & Lip-Sync', 'rows': mouth_rows})

    # --- 2.D ADJACENT PANEL: 2D VFX & MANGA SYMBOLS (Animated Scrubbers + 2D Symbol Pads) ---
    td_keys = sorted(k for k in all_keys if (k.startswith("TDS_") or k.startswith("TD_")) and k not in handled_keys)
    if td_keys:
        # Group numbered animation frames by base name (e.g. TDS_Angry_01..05, TDS_Scale + _02..07, TDS_liuhan + 2)
        seq_groups = {}
        for k in td_keys:
            handled_keys.add(k)
            m_num = re.match(r'^(.+?)(?:_?(\d+))$', k)
            if m_num:
                base, num_i = m_num.group(1), int(m_num.group(2))
            else:
                base, num_i = k, 0
            seq_groups.setdefault(base, []).append((num_i, k))

        vfx_rows = []
        standalone_vfx = []
        anim_scrubbers = []
        single_symbols = []
        for base in sorted(seq_groups.keys(), key=str.casefold):
            frames = [k for _, k in sorted(seq_groups[base])]
            lbl = _nte_clean_label(base, r'^(?:TDS_|TD_)')
            if len(frames) >= 2:
                # Single animation scrubber: 0 = OFF, 0 -> 1 smoothly plays Frame 1 -> N
                drvs = [
                    {'key': fk, 'type': 'seq_scrub', 'index': fi, 'count': len(frames)}
                    for fi, fk in enumerate(frames, start=1)
                ]
                anim_scrubbers.append({
                    'name': f"CTRL-VFX_{base}",
                    'label': f"{lbl} ({len(frames)}f)",
                    'color': PANEL_COL_VFX,
                    'group': 'Face 2D TDS Effects',
                    'drivers': drvs,
                })
            else:
                fk = frames[0]
                if "eyesclo" in fk.lower() or "eyeclo" in fk.lower():
                    # EyesClo hides the 3D eyes so 2D eye symbols can be layered on top — keep as its own slider
                    standalone_vfx.append({
                        'name': f"CTRL-{fk}",
                        'label': lbl,
                        'color': PANEL_COL_EYELID,
                        'group': 'Face 2D TDS Effects',
                        'drivers': [{'key': fk, 'axis': 'X', 'dir': +1}],
                    })
                else:
                    short = lbl[:6] if len(lbl) > 7 else lbl
                    single_symbols.append((short, [fk]))

        if standalone_vfx:
            vfx_rows.append({'type': 'grid', 'cols': len(standalone_vfx), 'items': standalone_vfx})
        if anim_scrubbers:
            vfx_rows.append({'type': 'grid', 'cols': 2, 'items': anim_scrubbers})

        sym_pads = []
        s_idx = 1
        while len(single_symbols) >= 3:
            title_s = "2D Symbols" if s_idx == 1 else f"2D Symbols {s_idx}"
            pad_s, used_n = _nte_pack_grid_pad(
                single_symbols, f"CTRL-NTE_VFXPad_{s_idx}", title_s,
                PANEL_COL_VFX, 'Face 2D TDS Effects',
            )
            if not pad_s or used_n <= 0:
                break
            sym_pads.append(pad_s)
            single_symbols = single_symbols[used_n:]
            s_idx += 1

        for i in range(0, len(sym_pads), 2):
            vfx_rows.append({'type': 'grid_pads_row', 'pads': sym_pads[i:i + 2]})

        if single_symbols:
            rem_td = []
            for slbl, ks in single_symbols:
                fk = ks[0]
                rem_td.append({
                    'name': f"CTRL-{fk}",
                    'label': slbl,
                    'color': PANEL_COL_VFX,
                    'group': 'Face 2D TDS Effects',
                    'drivers': [{'key': fk, 'axis': 'X', 'dir': +1}],
                })
            vfx_rows.append({'type': 'grid', 'cols': 2, 'items': rem_td})

        if vfx_rows:
            vfx_sections.append({'title': '2D VFX', 'rows': vfx_rows})

    panel_columns = []
    if main_sections:
        panel_columns.append({'title': 'Brows & Eyes', 'sections': main_sections})
    if mouth_sections:
        panel_columns.append({'title': 'Mouth', 'sections': mouth_sections})
    if vfx_sections:
        panel_columns.append({'title': '2D VFX', 'sections': vfx_sections})

    if panel_columns and wgt_coll is not None:
        panel_origin = fcx + right * (face_size * 2.35) + up * (face_size * 0.85) + fwd * (face_size * 0.05)
        _, panel_ctrls = build_shape_keys_panel(
            panel_columns=panel_columns,
            origin_world=panel_origin,
            right=right,
            up=up,
            fwd=fwd,
            face_size=face_size,
            wgt_coll=wgt_coll,
            game_tag="NTE",
            unique_tag=unique_tag,
            collection_name=FACERIG_SECONDARY_COLLECTION,
            armature=armature,
            face_center=fcx,
        )
        controls.extend(panel_ctrls)

    return controls


# =============================================================================
# WIDGET BUILDER AND MESH SHAPES
# =============================================================================

EYE_MASTER_VERTS = [[-0.40348, 0.0, 0.32632], [-0.28803, 0.0, 0.29715], [-0.21194, 0.0, 0.24992], [0.0, 0.0, -0.19968], [0.0, 0.0, 0.19968], [-0.21194, 0.0, -0.24992], [-0.28803, 0.0, -0.29715], [-0.40348, 0.0, -0.32632], [-0.53133, 0.0, -0.31136], [-0.64684, 0.0, -0.24534], [-0.72806, 0.0, -0.13551], [-0.7574, 0.0, 0.0], [-0.72806, 0.0, 0.13551], [-0.64684, 0.0, 0.24534], [-0.53133, 0.0, 0.31136], [-0.11372, 0.0, 0.1995], [-0.11372, 0.0, -0.1995], [-0.03778, 0.0, -0.19971], [-0.03778, 0.0, 0.19971], [-0.16207, 0.0, 0.20723], [-0.16207, 0.0, -0.20723], [-0.34203, 0.0, 0.3157], [-0.24529, 0.0, 0.2746], [-0.0037, 0.0, -0.19969], [-0.07706, 0.0, 0.1997], [-0.24529, 0.0, -0.2746], [-0.34203, 0.0, -0.3157], [-0.4676, 0.0, -0.32523], [-0.59202, 0.0, -0.28451], [-0.693, 0.0, -0.19498], [-0.74991, 0.0, -0.06945], [-0.74991, 0.0, 0.06945], [-0.693, 0.0, 0.19498], [-0.59202, 0.0, 0.28451], [-0.4676, 0.0, 0.32523], [-0.18492, 0.0, 0.22542], [-0.07706, 0.0, -0.1997], [-0.0037, 0.0, 0.19969], [-0.14053, 0.0, -0.20011], [-0.14053, 0.0, 0.20011], [-0.18492, 0.0, -0.22542], [0.40348, 0.0, 0.32632], [0.28803, 0.0, 0.29715], [0.21194, 0.0, 0.24992], [-0.0, 0.0, -0.19968], [-0.0, 0.0, 0.19968], [0.21194, 0.0, -0.24992], [0.28803, 0.0, -0.29715], [0.40348, 0.0, -0.32632], [0.53133, 0.0, -0.31136], [0.64684, 0.0, -0.24534], [0.72806, 0.0, -0.13551], [0.7574, 0.0, 0.0], [0.72806, 0.0, 0.13551], [0.64684, 0.0, 0.24534], [0.53133, 0.0, 0.31136], [0.11372, 0.0, 0.1995], [0.11372, 0.0, -0.1995], [0.03778, 0.0, -0.19971], [0.03778, 0.0, 0.19971], [0.16207, 0.0, 0.20723], [0.16207, 0.0, -0.20723], [0.34203, 0.0, 0.3157], [0.24529, 0.0, 0.2746], [0.0037, 0.0, -0.19969], [0.07706, 0.0, 0.1997], [0.24529, 0.0, -0.2746], [0.34203, 0.0, -0.3157], [0.4676, 0.0, -0.32523], [0.59202, 0.0, -0.28451], [0.693, 0.0, -0.19498], [0.74991, 0.0, -0.06945], [0.74991, 0.0, 0.06945], [0.693, 0.0, 0.19498], [0.59202, 0.0, 0.28451], [0.4676, 0.0, 0.32523], [0.18492, 0.0, 0.22542], [0.07706, 0.0, -0.1997], [0.0037, 0.0, 0.19969], [0.14053, 0.0, -0.20011], [0.14053, 0.0, 0.20011], [0.18492, 0.0, -0.22542]]
EYE_MASTER_EDGES = [[1, 21], [0, 21], [2, 22], [1, 22], [17, 23], [3, 23], [18, 24], [15, 24], [6, 25], [5, 25], [7, 26], [6, 26], [8, 27], [7, 27], [9, 28], [8, 28], [10, 29], [9, 29], [11, 30], [10, 30], [12, 31], [11, 31], [13, 32], [12, 32], [14, 33], [13, 33], [0, 34], [14, 34], [19, 35], [2, 35], [16, 36], [17, 36], [4, 37], [18, 37], [20, 38], [16, 38], [15, 39], [19, 39], [5, 40], [20, 40], [42, 62], [41, 62], [43, 63], [42, 63], [58, 64], [44, 64], [59, 65], [56, 65], [47, 66], [46, 66], [48, 67], [47, 67], [49, 68], [48, 68], [50, 69], [49, 69], [51, 70], [50, 70], [52, 71], [51, 71], [53, 72], [52, 72], [54, 73], [53, 73], [55, 74], [54, 74], [41, 75], [55, 75], [60, 76], [43, 76], [57, 77], [58, 77], [45, 78], [59, 78], [61, 79], [57, 79], [56, 80], [60, 80], [46, 81], [61, 81]]
EYE_CIRCLE_VERTS = [[0.0, 0.0, 0.5], [-0.09755, 0.0, 0.49039], [-0.19134, 0.0, 0.46194], [-0.27779, 0.0, 0.41574], [-0.35355, 0.0, 0.35355], [-0.41574, 0.0, 0.27779], [-0.46194, 0.0, 0.19134], [-0.49039, 0.0, 0.09755], [-0.5, 0.0, -0.0], [-0.49039, 0.0, -0.09755], [-0.46194, 0.0, -0.19134], [-0.41574, 0.0, -0.27779], [-0.35355, 0.0, -0.35355], [-0.27779, 0.0, -0.41574], [-0.19134, 0.0, -0.46194], [-0.09755, 0.0, -0.49039], [0.0, 0.0, -0.5], [0.09755, 0.0, -0.49039], [0.19134, 0.0, -0.46194], [0.27779, 0.0, -0.41574], [0.35355, 0.0, -0.35355], [0.41574, 0.0, -0.27779], [0.46194, 0.0, -0.19134], [0.49039, 0.0, -0.09755], [0.5, 0.0, 0.0], [0.49039, 0.0, 0.09755], [0.46194, 0.0, 0.19134], [0.41573, 0.0, 0.27779], [0.35355, 0.0, 0.35355], [0.27779, 0.0, 0.41574], [0.19134, 0.0, 0.46194], [0.09754, 0.0, 0.49039]]
EYE_CIRCLE_EDGES = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [23, 24], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [0, 31]]
LIPS_MASTER_VERTS = [[0.0, 0.19233, 0.11033], [0.13499, 0.18609, 0.10769], [0.2648, 0.15671, 0.10386], [0.38443, 0.10515, 0.09906], [0.48929, 0.03669, 0.09225], [0.57534, -0.04048, 0.08167], [0.63928, -0.11576, 0.0649], [0.67866, -0.17692, 0.03916], [0.69195, -0.21104, 0.00157], [0.67866, -0.20938, -0.04918], [0.63928, -0.17943, -0.10838], [0.57534, -0.13291, -0.1699], [0.48929, -0.08096, -0.22793], [0.38443, -0.03318, -0.27744], [0.2648, 0.00301, -0.31449], [0.13499, 0.02292, -0.33643], [-0.0, 0.02596, -0.34248], [-0.135, 0.02292, -0.33643], [-0.2648, 0.00301, -0.31449], [-0.38443, -0.03318, -0.27744], [-0.48929, -0.08096, -0.22793], [-0.57534, -0.13291, -0.1699], [-0.63928, -0.17943, -0.10838], [-0.67866, -0.20938, -0.04917], [-0.69195, -0.21104, 0.00157], [-0.67866, -0.17692, 0.03916], [-0.63928, -0.11576, 0.0649], [-0.57534, -0.04048, 0.08167], [-0.48928, 0.03669, 0.09225], [-0.38442, 0.10515, 0.09906], [-0.26479, 0.15671, 0.10386], [-0.13499, 0.1861, 0.10769]]
LIPS_MASTER_EDGES = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 12], [12, 13], [13, 14], [14, 15], [15, 16], [16, 17], [17, 18], [18, 19], [19, 20], [20, 21], [21, 22], [22, 23], [23, 24], [24, 25], [25, 26], [26, 27], [27, 28], [28, 29], [29, 30], [30, 31], [0, 31]]
EYEBLINK_VERTS = [[-0.42167, 0.0, -0.22917], [0.42167, 0.0, -0.22917], [-0.42167, -0.0, 0.22917], [0.42167, -0.0, 0.22917], [0.46, 0.0, -0.125], [0.46, 0.0, -0.0], [0.46, -0.0, 0.125], [-0.23, 0.0, -0.25], [-0.0, 0.0, -0.25], [0.23, 0.0, -0.25], [-0.46, 0.0, -0.125], [-0.46, -0.0, 0.0], [-0.46, -0.0, 0.125], [-0.23, -0.0, 0.25], [0.0, -0.0, 0.25], [0.23, -0.0, 0.25], [0.4594, -0.0, 0.15592], [0.45521, -0.0, 0.1849], [0.44383, -0.0, 0.20996], [0.2869, 0.0, -0.24968], [0.34021, 0.0, -0.2474], [0.38633, 0.0, -0.24121], [-0.4594, -0.0, 0.15592], [-0.45521, -0.0, 0.1849], [-0.44383, -0.0, 0.20996], [0.2869, -0.0, 0.24968], [0.34021, -0.0, 0.2474], [0.38633, -0.0, 0.24121], [0.44383, 0.0, -0.20996], [0.45521, 0.0, -0.1849], [0.4594, 0.0, -0.15592], [0.46, 0.0, -0.0625], [0.46, -0.0, 0.0625], [-0.38633, 0.0, -0.24121], [-0.34021, 0.0, -0.2474], [-0.2869, 0.0, -0.24967], [-0.115, 0.0, -0.25], [0.115, 0.0, -0.25], [-0.44383, 0.0, -0.20996], [-0.45521, 0.0, -0.1849], [-0.4594, 0.0, -0.15592], [-0.46, 0.0, -0.0625], [-0.46, -0.0, 0.0625], [-0.38633, -0.0, 0.24121], [-0.34021, -0.0, 0.2474], [-0.2869, -0.0, 0.24967], [-0.115, -0.0, 0.25], [0.115, -0.0, 0.25], [-0.39485, -0.00338, -0.20822], [0.39485, 0.00338, -0.20822], [-0.39485, -0.00338, 0.20822], [0.39485, 0.00338, 0.20822], [0.43075, 0.00369, -0.11357], [0.43075, 0.00369, 0.11358], [-0.43075, -0.00369, -0.11357], [-0.43075, -0.00369, 0.11358], [0.43018, 0.00368, 0.14167], [0.42626, 0.00365, 0.168], [0.4156, 0.00356, 0.19077], [0.31857, 0.00273, -0.22478], [0.36176, 0.0031, -0.21916], [-0.43018, -0.00368, 0.14167], [-0.42626, -0.00365, 0.168], [-0.4156, -0.00356, 0.19077], [0.31857, 0.00273, 0.22479], [0.36176, 0.0031, 0.21917], [0.4156, 0.00356, -0.19077], [0.42626, 0.00365, -0.16799], [0.43018, 0.00368, -0.14167], [-0.36176, -0.0031, -0.21916], [-0.31857, -0.00273, -0.22478], [-0.4156, -0.00356, -0.19077], [-0.42626, -0.00365, -0.16799], [-0.43018, -0.00368, -0.14167], [-0.36176, -0.0031, 0.21917], [-0.31857, -0.00273, 0.22479]]
EYEBLINK_EDGES = [[6, 16], [16, 17], [17, 18], [3, 18], [9, 19], [19, 20], [20, 21], [1, 21], [12, 22], [22, 23], [23, 24], [2, 24], [15, 25], [25, 26], [26, 27], [3, 27], [1, 28], [28, 29], [29, 30], [4, 30], [4, 31], [5, 31], [5, 32], [6, 32], [0, 33], [33, 34], [34, 35], [7, 35], [7, 36], [8, 36], [8, 37], [9, 37], [0, 38], [38, 39], [39, 40], [10, 40], [10, 41], [11, 41], [11, 42], [12, 42], [2, 43], [43, 44], [44, 45], [13, 45], [13, 46], [14, 46], [14, 47], [15, 47], [53, 56], [56, 57], [57, 58], [51, 58], [59, 60], [49, 60], [55, 61], [61, 62], [62, 63], [50, 63], [64, 65], [51, 65], [49, 66], [66, 67], [67, 68], [52, 68], [48, 69], [69, 70], [48, 71], [71, 72], [72, 73], [54, 73], [50, 74], [74, 75]]
ISAAC_BLINK_TOP_VERTS = [[1.0, 0.0, 0.5638], [-1.0, 0.0, 0.5638], [-0.0, 0.0, 0.8878], [-0.0, 0.0, -0.484], [-0.5916, 0.0, -0.0569], [0.5916, 0.0, -0.0569], [0.6306, 0.0, 0.8199], [-0.6306, 0.0, 0.8199], [-1.0, 0.0, 0.5638], [-0.0, 0.0, -0.484], [1.0, 0.0, 0.5638]]
ISAAC_BLINK_TOP_EDGES = [[7, 1], [4, 1], [3, 4], [6, 2], [5, 3], [0, 5], [0, 6], [2, 7], [1, 8], [3, 9], [0, 10]]
ISAAC_BLINK_BOT_VERTS = [[-1.0, 0.0, -0.5638], [1.0, 0.0, -0.5638], [0.0, 0.0, -0.8878], [0.0, 0.0, 0.484], [0.5916, 0.0, 0.0569], [-0.5916, 0.0, 0.0569], [-0.6306, 0.0, -0.8199], [0.6306, 0.0, -0.8199], [1.0, 0.0, -0.5638], [0.0, 0.0, 0.484], [-1.0, 0.0, -0.5638]]
ISAAC_BLINK_BOT_EDGES = [[7, 1], [4, 1], [3, 4], [6, 2], [5, 3], [0, 5], [0, 6], [2, 7], [1, 8], [3, 9], [0, 10]]


def make_widget(kind, coll):
    name = "WGT-Face_" + kind
    obj = bpy.data.objects.get(name)
    if obj:
        return obj
    if kind == 'genshin_eye_master':
        import os
        source = bpy.data.objects.get('eye controller')
        loaded = False
        if source is None:
            path = os.path.join(os.path.dirname(__file__), 'RootShape.blend')
            if os.path.isfile(path):
                with bpy.data.libraries.load(path, link=False) as (available, requested):
                    if 'eye controller' in available.objects:
                        requested.objects = ['eye controller']
                if requested.objects:
                    source = requested.objects[0]
                    loaded = True
        if source is not None and source.data:
            verts = [tuple(v.co) for v in source.data.vertices]
            edges = [tuple(e.vertices) for e in source.data.edges]
            if loaded:
                bpy.data.objects.remove(source, do_unlink=True)
        else:
            verts = [(-1.0, -0.5, 0.0), (1.0, -0.5, 0.0), (1.0, 0.5, 0.0), (-1.0, 0.5, 0.0)]
            edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    elif kind == 'isaac_blink_top':
        verts = ISAAC_BLINK_TOP_VERTS
        edges = ISAAC_BLINK_TOP_EDGES
    elif kind == 'isaac_blink_bot':
        verts = ISAAC_BLINK_BOT_VERTS
        edges = ISAAC_BLINK_BOT_EDGES
    elif kind == 'lipsmaster':
        verts = LIPS_MASTER_VERTS
        edges = LIPS_MASTER_EDGES
    elif kind == 'eyeblink':
        verts = EYEBLINK_VERTS
        edges = EYEBLINK_EDGES
    elif kind == 'eyemaster':
        verts = EYE_MASTER_VERTS
        edges = EYE_MASTER_EDGES
    elif kind == 'eyecircle':
        verts = EYE_CIRCLE_VERTS
        edges = EYE_CIRCLE_EDGES
    elif kind == 'pad':
        s = 1.0
        verts = [(-s, 0, -s), (s, 0, -s), (s, 0, s), (-s, 0, s)]
        edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    elif kind == 'slider':
        verts = [(0, 0, -1), (0, 0, 1), (-0.45, 0, 1), (0.45, 0, 1)]
        edges = [(0, 1), (2, 3)]
    elif kind == 'ring':
        verts, edges, N = [], [], 20
        for i in range(N):
            a = 2 * math.pi * i / N
            verts.append((math.cos(a), 0.0, math.sin(a)))
            edges.append((i, (i + 1) % N))
    elif kind == 'triangle':
        verts = [(0, 0, 1), (-0.9, 0, -0.7), (0.9, 0, -0.7)]
        edges = [(0, 1), (1, 2), (2, 0)]
    elif kind == 'triangle_down':
        verts = [(0, 0, -1), (-0.9, 0, 0.7), (0.9, 0, 0.7)]
        edges = [(0, 1), (1, 2), (2, 0)]
    else:
        verts, edges = [(0, 0, 0)], []

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, edges, [])
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


def make_text_widget(text_string, wgt_coll):
    safe_name = text_string.replace(' ', '_').replace('&', 'AND').replace('/', '_')
    name = "WGT-Face_Label_" + safe_name
    obj = bpy.data.objects.get(name)
    if obj:
        return obj

    try:
        curve_data = bpy.data.curves.new(name=name + "_Curve", type='FONT')
        curve_data.body = text_string
        curve_data.size = 1.0
        curve_data.align_x = 'CENTER'
        curve_data.align_y = 'CENTER'
        curve_data.fill_mode = 'NONE'

        temp_obj = bpy.data.objects.new(name + "_Temp", curve_data)
        bpy.context.scene.collection.objects.link(temp_obj)

        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = temp_obj.evaluated_get(depsgraph)
        mesh_from_eval = bpy.data.meshes.new_from_object(eval_obj)
        mesh_from_eval.name = name

        # Rotate mesh vertices so text stands upright facing the front camera
        # Text X (width) -> Bone -X (which is +X in world)
        # Text Y (height) -> Bone +Z (which is +Z in world)
        # Text Z (normal) -> Bone Y (0 depth)
        for v in mesh_from_eval.vertices:
            v.co = Vector((-v.co.x, 0.0, v.co.y))

        bpy.context.scene.collection.objects.unlink(temp_obj)
        bpy.data.objects.remove(temp_obj, do_unlink=True)
        bpy.data.curves.remove(curve_data, do_unlink=True)

        wgt_obj = bpy.data.objects.new(name, mesh_from_eval)
        wgt_coll.objects.link(wgt_obj)
        return wgt_obj
    except Exception as ex:
        # Fallback wireframe bounding box with center line
        s_w = max(1.0, len(text_string) * 0.4)
        s_h = 0.5
        verts = [(-s_w, 0, -s_h), (s_w, 0, -s_h), (s_w, 0, s_h), (-s_w, 0, s_h)]
        edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, edges, [])
        wgt_obj = bpy.data.objects.new(name, mesh)
        wgt_coll.objects.link(wgt_obj)
        return wgt_obj


def get_widget_collection():
    # Prefer per-character WGTS_<Char> (Append-safe), canonical name shared with rig
    try:
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature, resolve_character_name
        arm = resolve_settings_armature(bpy.context)
        if arm is not None:
            char_name = resolve_character_name(arm)
            if char_name:
                per_char = bpy.data.collections.get(f"WGTS_{char_name}")
                if per_char is not None:
                    return per_char
                try:
                    from setup_wizard.character_rig_setup.wgts_isolation import get_or_create_char_wgts, get_char_collection
                    char_coll = get_char_collection(arm, char_name)
                    if char_coll is not None:
                        return get_or_create_char_wgts(char_coll, char_name)
                except Exception:
                    pass
    except Exception:
        pass
    for name_candidate in ("WGTS", "wgt", "WGTS_FaceRig"):
        coll = bpy.data.collections.get(name_candidate)
        if coll:
            return coll

    for c in bpy.data.collections:
        c_low = c.name.lower()
        if "wgts" in c_low or "wgt" in c_low:
            return c

    coll = bpy.data.collections.new("WGTS")
    return coll


def finalize_widget_collection(wgt_coll):
    if not wgt_coll:
        return
    try:
        wgt_coll.hide_viewport = True
    except Exception:
        pass
    if wgt_coll.name in bpy.context.scene.collection.children:
        try:
            bpy.context.scene.collection.children.unlink(wgt_coll)
        except Exception:
            pass


def lighten(rgb, amt):
    return tuple(min(1.0, c + amt) for c in rgb)


def apply_color(armature, pb, group_name, rgb, cache):
    if is_blender_3():
        grp = cache.get(group_name)
        if grp is None:
            grp = armature.pose.bone_groups.get(group_name)
            if grp is None:
                grp = armature.pose.bone_groups.new(name=group_name)
            grp.color_set = 'CUSTOM'
            grp.colors.normal = rgb
            grp.colors.select = lighten(rgb, 0.25)
            grp.colors.active = lighten(rgb, 0.5)
            cache[group_name] = grp
        pb.bone_group = grp
    else:
        try:
            pb.color.palette = 'CUSTOM'
            cc = pb.color.custom
            cc.normal = rgb
            cc.select = lighten(rgb, 0.25)
            cc.active = lighten(rgb, 0.5)
        except Exception:
            pass


def purge_previous(armature):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode='EDIT')
    eb = armature.data.edit_bones
    for b in list(eb):
        if b.name.startswith("CTRL-") or b.name.startswith("LABEL-") or b.name in ("Face-Root", "FacePanel-Root", "FacePanel-Board", "Eye-Track-Master", "Eye.L", "Eye.R"):
            eb.remove(b)
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in list(bpy.data.objects):
        if o.name.startswith("WGT-Face_"):
            bpy.data.objects.remove(o, do_unlink=True)


# =============================================================================
# FACE RIG SETUP AND DRIVER GENERATION
# =============================================================================

def setup_nte_face_rig(mesh_obj, controls, armature, head_name, fwd, up, face_size, keyblock):
    print(f"Building {len(controls)} NTE face controls on '{armature.name}' under '{head_name}'")

    amw_inv = armature.matrix_world.inverted()
    bone_len = face_size * BONE_LEN_F

    def to_arm_point(p):
        return amw_inv @ p

    def to_arm_vec(v):
        return amw_inv.to_3x3() @ v

    fwd_arm = to_arm_vec(fwd).normalized()
    up_arm = to_arm_vec(up).normalized()

    bpy.context.view_layer.objects.active = armature
    try:
        armature.data.use_mirror_x = False
    except Exception:
        pass

    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.mode_set(mode='EDIT')
    eb = armature.data.edit_bones

    root = eb.get("Face-Root") or eb.new("Face-Root")
    head_edit = eb.get(head_name)
    root.head = head_edit.head.copy() if head_edit else Vector((0, 0, 0))
    root.tail = root.head + up_arm * bone_len * 2.0
    root.use_deform = False
    if head_edit:
        root.parent = head_edit

    for c in controls:
        b = eb.get(c['name']) or eb.new(c['name'])
        h = to_arm_point(c['head'])
        b.head = h
        axis_dir = (-fwd_arm) if c.get('panel_space') else fwd_arm
        b.tail = h + axis_dir * bone_len
        b.use_deform = False
        try:
            b.align_roll(up_arm)
        except Exception:
            pass
        par_name = c.get('parent_bone')
        b.parent = (eb.get(par_name) if par_name else None) or root
        b.use_connect = False

    bpy.ops.object.mode_set(mode='OBJECT')

    # Bone Collections Setup
    coll_names = [c['collection'] for c in controls if c.get('collection')]
    if not is_blender_3() and hasattr(armature.data, "collections"):
        for cn in set(coll_names):
            coll = armature.data.collections.get(cn) or armature.data.collections.new(cn)
            try:
                coll.is_visible = True
            except Exception:
                pass
            try:
                coll.rigify_ui_row = RIGIFY_UI_ROW
            except Exception:
                pass
        for c in controls:
            bone = armature.data.bones.get(c['name'])
            coll = armature.data.collections.get(c.get('collection', FACERIG_COLLECTION))
            if bone and coll:
                coll.assign(bone)

        # Place Face-Root into Other (hidden) so Face (Secondary) only holds shapekey controls
        other_coll = armature.data.collections.get("Other")
        if not other_coll:
            other_coll = armature.data.collections.new("Other")
            try:
                other_coll.is_visible = False
            except Exception:
                pass

        root_bone = armature.data.bones.get("Face-Root")
        if root_bone and other_coll:
            for c in list(root_bone.collections):
                c.unassign(root_bone)
            other_coll.assign(root_bone)
    elif is_blender_3():
        root_bone = armature.data.bones.get("Face-Root")
        if root_bone:
            root_bone.layers = [i == 1 for i in range(32)]

    wgt_coll = get_widget_collection()
    bpy.ops.object.mode_set(mode='POSE')
    color_cache = {}

    for c in controls:
        pb = armature.pose.bones.get(c['name'])
        if not pb:
            continue

        is_lbl = c.get('is_label', False)
        is_panel_root = c.get('is_panel_root', False)
        is_panel_board = c.get('is_panel_board', False)

        if is_panel_root:
            pb.lock_location = (False, False, False)
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (False, False, False)
        elif is_lbl or is_panel_board:
            for i in range(3):
                pb.lock_location[i] = True
                pb.lock_rotation[i] = True
                pb.lock_scale[i] = True
            pb.lock_rotation_w = True
            if is_panel_board:
                b_data = armature.data.bones.get(c['name'])
                if b_data:
                    b_data.hide_select = True
        else:
            lim = c['lim']
            lim_x = c.get('lim_x', lim)
            lim_z = c.get('lim_z', lim)
            free = c['free']
            rng = c['range']
            if rng == 'both':
                lo_x, hi_x = -lim_x, lim_x
                lo_z, hi_z = -lim_z, lim_z
            elif rng == 'neg':
                lo_x, hi_x = -lim_x, 0.0
                lo_z, hi_z = -lim_z, 0.0
            else:
                lo_x, hi_x = 0.0, lim_x
                lo_z, hi_z = 0.0, lim_z

            pb.lock_location[0] = 'X' not in free
            pb.lock_location[1] = True
            pb.lock_location[2] = 'Z' not in free
            for i in range(3):
                pb.lock_rotation[i] = True
                pb.lock_scale[i] = True
            pb.lock_rotation_w = True

            con = pb.constraints.new(type='LIMIT_LOCATION')
            con.owner_space = 'LOCAL'
            con.use_transform_limit = True
            con.use_min_x = con.use_max_x = True
            con.use_min_y = con.use_max_y = True
            con.use_min_z = con.use_max_z = True
            con.min_y = con.max_y = 0.0
            con.min_x = lo_x if 'X' in free else 0.0
            con.max_x = hi_x if 'X' in free else 0.0
            con.min_z = lo_z if 'Z' in free else 0.0
            con.max_z = hi_z if 'Z' in free else 0.0

        if c.get('widget_obj') is not None:
            pb.custom_shape = c['widget_obj']
        elif c.get('widget', '').startswith('text:'):
            text_str = c['widget'].split(':', 1)[1]
            pb.custom_shape = make_text_widget(text_str, wgt_coll)
        else:
            pb.custom_shape = make_widget(c['widget'], wgt_coll)

        try:
            pb.use_custom_shape_bone_size = False
        except Exception:
            pass
        if c.get('custom_shape_translation') is not None:
            try:
                pb.custom_shape_translation = c['custom_shape_translation']
            except Exception:
                pass
        ss = c.get('shape_scale')
        pb.custom_shape_scale_xyz = ss if ss is not None else Vector((c.get('lim', 0.02) * WIDGET_F,) * 3)

        apply_color(armature, pb, c['group'], c['color'], color_cache)

    bpy.ops.object.mode_set(mode='OBJECT')

    # Build Shape Key Drivers
    ctrl_lims = {c['name']: round(float(c['lim']), 6) for c in controls}
    agg = {}
    for c in controls:
        for d in c['drivers']:
            dtype = d.get('type', 'axis')
            if dtype == 'grid2d':
                svars = d.get('style_variants')
                sbone = d.get('style_bone')
                if svars:
                    n_sv = len(svars)
                    s_lim = ctrl_lims.get(sbone, 1.0) if sbone else 1.0
                    for v_idx, v_entry in enumerate(svars):
                        keys_in_lvl = v_entry if isinstance(v_entry, (list, tuple)) else [v_entry]
                        for v_key in keys_in_lvl:
                            entry_dict = {
                                'type': 'grid2d',
                                'bone': c['name'],
                                'lim_x': d['lim_x'],
                                'lim_z': d['lim_z'],
                                'half_c': d['half_c'],
                                'half_r': d['half_r'],
                                'gx': d['gx'],
                                'gz': d['gz'],
                                'bidir': False,
                            }
                            if n_sv > 1 and sbone and sbone in ctrl_lims:
                                entry_dict['style_bone'] = sbone
                                entry_dict['style_lim'] = s_lim
                                entry_dict['style_idx'] = v_idx
                                entry_dict['style_count'] = n_sv
                            agg.setdefault(v_key, []).append(entry_dict)
                else:
                    agg.setdefault(d['key'], []).append({
                        'type': 'grid2d',
                        'bone': c['name'],
                        'lim_x': d['lim_x'],
                        'lim_z': d['lim_z'],
                        'half_c': d['half_c'],
                        'half_r': d['half_r'],
                        'gx': d['gx'],
                        'gz': d['gz'],
                        'bidir': False,
                    })
            elif dtype == 'seq_scrub':
                agg.setdefault(d['key'], []).append({
                    'type': 'seq_scrub',
                    'bone': c['name'],
                    'lim': c['lim'],
                    'index': int(d['index']),
                    'count': int(d['count']),
                    'bidir': False,
                })
            else:
                agg.setdefault(d['key'], []).append({
                    'type': 'axis',
                    'bone': c['name'],
                    'axis': d['axis'],
                    'dir': d['dir'],
                    'lim': c['lim'],
                    'bidir': d.get('bidir', False),
                    'gain': d.get('gain', 1.0),
                    'is_diagonal': d.get('is_diagonal', False),
                    'extra_axis': d.get('extra_axis'),
                    'extra_dir': d.get('extra_dir', 1)
                })

    def _nte_add_loc_var(drv, name, bone_name, axis):
        var = drv.variables.new()
        var.name = name
        var.type = 'TRANSFORMS'
        tgt = var.targets[0]
        tgt.id = armature
        tgt.bone_target = bone_name
        tgt.transform_type = 'LOC_' + axis
        tgt.transform_space = 'LOCAL_SPACE'
        return name

    for key, entries in agg.items():
        sk = keyblock.get(key)
        if sk is None:
            continue
        sk.slider_min = -1.0 if any(e.get('bidir') for e in entries) else 0.0
        try:
            sk.driver_remove("value")
        except Exception:
            pass
        drv = sk.driver_add("value").driver
        drv.type = 'SCRIPTED'
        terms = []
        var_count = 0

        for e in entries:
            if e.get('type') == 'seq_scrub':
                vx = _nte_add_loc_var(drv, f"v{var_count}", e['bone'], 'X'); var_count += 1
                lim = round(float(e['lim']), 6)
                cnt = int(e['count'])
                idx = int(e['index'])
                terms.append(f"max(0,1-abs({vx}/{lim!r}*{cnt}-{idx}))")
                continue

            if e.get('type') == 'grid2d':
                vx = _nte_add_loc_var(drv, f"v{var_count}", e['bone'], 'X'); var_count += 1
                vz = _nte_add_loc_var(drv, f"v{var_count}", e['bone'], 'Z'); var_count += 1
                lx = round(float(e['lim_x']), 6)
                lz = round(float(e['lim_z']), 6)
                hc = round(float(e['half_c']), 4)
                hr = round(float(e['half_r']), 4)
                gx = round(float(e['gx']), 4)
                gz = round(float(e['gz']), 4)
                base_g = f"(max(0,1-abs({vx}/{lx!r}*{hc!r}-{gx!r}))*max(0,1-abs({vz}/{lz!r}*{hr!r}-{gz!r})))"
                if e.get('style_bone') and e.get('style_count', 1) > 1:
                    vs = _nte_add_loc_var(drv, f"v{var_count}", e['style_bone'], 'X'); var_count += 1
                    sl = round(float(e['style_lim']), 6)
                    sc = int(e['style_count']) - 1
                    si = int(e['style_idx'])
                    terms.append(f"(max(0,1-abs({vs}/{sl!r}*{sc}-{si}))*{base_g})")
                else:
                    terms.append(base_g)
                continue

            vn1 = _nte_add_loc_var(drv, f"v{var_count}", e['bone'], e['axis'])
            var_count += 1

            sign1 = '' if e['dir'] > 0 else '-'
            lim = e['lim']
            gain = e.get('gain', 1.0)

            if e.get('is_diagonal') and e.get('extra_axis'):
                vn2 = _nte_add_loc_var(drv, f"v{var_count}", e['bone'], e['extra_axis'])
                var_count += 1
                sign2 = '' if e['extra_dir'] > 0 else '-'

                term = f"max(0.0, min({sign1}{vn1} / {lim!r}, {sign2}{vn2} / {lim!r}))"
            elif e.get('bidir'):
                term = f"{sign1}{vn1} / {lim!r}"
            else:
                term = f"max(0.0, {sign1}{vn1} / {lim!r})"

            if gain != 1.0:
                term = f"({gain!r} * {term})"
            terms.append(term)

        drv.expression = terms[0] if len(terms) == 1 else "max(" + ", ".join(terms) + ")"


def setup_common_face_materials_if_present():
    """
    Ensures that any common_face (or MI_common_face_mask) material in the scene
    has the correct Mix Shader + Transparent BSDF + Image Texture nodes connected.
    """
    for mat in bpy.data.materials:
        if not mat:
            continue
        mname = mat.name.lower()
        if any(k in mname for k in ["common_face", "common_face_mask", "face_mask", "facemask"]):
            try:
                from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import setup_common_face_material
                setup_common_face_material(mat)
            except Exception as ex:
                print(f"Notice: Setting up common_face material {mat.name}: {ex}")


def cleanup_head_driver_to_wgts_if_present(armature=None, head_name=None):
    """
    Finds Head Origin / Head Driver object hierarchy and places them into the WGTS collection,
    ensuring Child Of constraint points to the armature's head bone.
    """
    head_origin = (
        bpy.data.objects.get("Head Origin")
        or bpy.data.objects.get("Head Driver")
        or bpy.data.objects.get("Head Direction")
    )
    if not head_origin:
        for obj in bpy.data.objects:
            if obj.type == "EMPTY" and (
                obj.name.startswith("Head Origin")
                or obj.name.startswith("Head Driver")
                or obj.name.startswith("Head Direction")
            ):
                head_origin = obj
                break

    if not head_origin:
        return

    # Find WGTS collection
    wgt_coll = None
    for c in bpy.data.collections:
        if c.name.startswith("WGTS") or c.name.lower() == "wgt":
            wgt_coll = c
            break
    if not wgt_coll:
        wgt_coll = bpy.data.collections.get("WGTS") or bpy.data.collections.get("wgt")
    if not wgt_coll:
        wgt_coll = bpy.data.collections.new("WGTS")
        try:
            bpy.context.scene.collection.children.link(wgt_coll)
        except Exception:
            pass

    # Ensure Child Of constraint on Head Origin
    if armature and head_name:
        con = None
        for c in head_origin.constraints:
            if c.type == "CHILD_OF":
                con = c
                break
        if not con:
            con = head_origin.constraints.new("CHILD_OF")
        con.target = armature
        con.subtarget = head_name

    def get_all_children(obj):
        res = []
        for ch in obj.children:
            res.append(ch)
            res.extend(get_all_children(ch))
        return res

    all_objs = [head_origin] + get_all_children(head_origin)
    for o in all_objs:
        if o.name not in wgt_coll.objects:
            wgt_coll.objects.link(o)
        for col in list(o.users_collection):
            if col != wgt_coll:
                try:
                    col.objects.unlink(o)
                except Exception:
                    pass
        try:
            o.hide_viewport = True
            o.hide_render = True
        except Exception:
            pass

    try:
        wgt_coll.hide_viewport = True
        wgt_coll.hide_render = True
    except Exception:
        pass


def setup_nte_eye_tracking(faceobj, armature, head_name, fwd, right, up, face_size, wgt_coll):
    """
    Create Genshin-style 3D EyeTrack controls (Eye-Track-Master + Eye.L / Eye.R)
    driven by split L/R shape keys for gaze (look_*) and pupil scale (eye_SF, eye_Stretch).
      - Move (G) Eye-Track-Master: aims both eyes.
      - Move (G) Eye.L / Eye.R: aims each eye independently.
      - Scale (S) Eye.L / Eye.R: scales each eye's pupil independently.
      - Scale (S) Eye-Track-Master: scales both eyes together.
    """
    if not faceobj or not faceobj.data or not faceobj.data.shape_keys:
        return False
    sk = faceobj.data.shape_keys
    kb = sk.key_blocks
    target_names = [
        "look_U", "look_D", "look_L", "look_R",
        "look_LU", "look_RU", "look_LD", "look_RD",
        "eye_SF", "eye_Stretch",
    ]
    present = [n for n in target_names if n in kb]
    if not present:
        return False

    pos_eye_l = feature_centroid(faceobj, ["biyan_L", "biyan_l", "EL_Happy_l_CLO"], side='L')
    pos_eye_r = feature_centroid(faceobj, ["biyan_R", "biyan_r", "EL_Happy_r_CLO"], side='R')
    head_bone = armature.data.bones.get(head_name)
    head_world = armature.matrix_world @ head_bone.head_local if head_bone else Vector((0.0, 0.0, 1.5))

    if pos_eye_l is not None and pos_eye_r is not None:
        eye_center = (pos_eye_l + pos_eye_r) * 0.5
        # Keep center plane symmetric with the head
        eye_center -= right * (eye_center - head_world).dot(right)
        half_span = max(0.02, abs((pos_eye_l - pos_eye_r).dot(right)) * 0.5)
        pos_l = eye_center + right * half_span
        pos_r = eye_center - right * half_span
    else:
        _, _, _, _, fcx = get_face_metrics(faceobj, armature, head_name)
        eye_center = fcx + up * (face_size * 0.06) + fwd * (face_size * 0.04)
        half_span = face_size * 0.16
        pos_l = eye_center + right * half_span
        pos_r = eye_center - right * half_span

    distance = face_size
    inv = armature.matrix_world.inverted()

    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')

    ebs = armature.data.edit_bones
    eb_master = ebs.get("Eye-Track-Master") or ebs.new("Eye-Track-Master")
    eb_master.head = inv @ (eye_center + fwd * distance)
    eb_master.tail = inv @ (eye_center + fwd * distance + up * face_size * 0.15)
    eb_master.align_roll(inv.to_3x3() @ fwd)
    eb_master.parent = ebs.get(head_name)
    eb_master.use_connect = False
    eb_master.use_deform = False

    for side, pos in (("L", pos_l), ("R", pos_r)):
        eb = ebs.get(f"Eye.{side}") or ebs.new(f"Eye.{side}")
        eb.head = inv @ (pos + fwd * distance)
        eb.tail = inv @ (pos + fwd * distance + up * face_size * 0.10)
        eb.align_roll(inv.to_3x3() @ fwd)
        eb.parent = eb_master
        eb.use_connect = False
        eb.use_deform = False

    # Position head-controller (and its MCH parent) cleanly below Eye-Track-Master, Genshin-style
    eye_span = abs((pos_l - pos_r).dot(right))
    half_width = max(eye_span * 0.5 + face_size * 0.12, face_size * 0.20)
    etm_half_h = (half_width / 1.3) * 0.6415  # eye controller mesh half-height is ~0.6415
    hc_scale = max(0.014, min(0.020, face_size * 0.072))
    eb_hc = ebs.get("head-controller")
    if eb_hc is not None:
        hc_len = max(0.04, eb_hc.length)
        hc_pos_world = eye_center + fwd * distance - up * (etm_half_h + hc_scale * 1.45 + face_size * 0.04)
        hc_head = inv @ hc_pos_world
        eb_hc.head = hc_head
        eb_hc.tail = hc_head + (inv.to_3x3() @ up).normalized() * hc_len
        eb_mch = ebs.get("MCH-head-controller-parent")
        if eb_mch is not None:
            mch_len = max(0.05, eb_mch.length)
            eb_mch.head = hc_head.copy()
            eb_mch.tail = hc_head + Vector((0.0, mch_len, 0.0))

    bpy.ops.object.mode_set(mode='OBJECT')

    # Configure Pose bones & Genshin-style widgets
    pb_master = armature.pose.bones["Eye-Track-Master"]
    pb_master.lock_location = (False, False, False)
    pb_master.lock_rotation = (True, True, True)
    pb_master.lock_scale = (False, False, False)
    pb_master.custom_shape = make_widget('genshin_eye_master', wgt_coll)
    pb_master.use_custom_shape_bone_size = False
    pb_master.custom_shape_scale_xyz = (half_width, half_width / 1.3, face_size * 0.10)
    pb_master.custom_shape_rotation_euler = (0.0, 0.0, 0.0)

    pb_hc = armature.pose.bones.get("head-controller")
    if pb_hc is not None:
        pb_hc.use_custom_shape_bone_size = False
        pb_hc.custom_shape_scale_xyz = (hc_scale, hc_scale, hc_scale)

    face_coll = None
    if hasattr(armature.data, 'collections'):
        face_coll = armature.data.collections.get(FACERIG_COLLECTION) or armature.data.collections.new(FACERIG_COLLECTION)
        face_coll.assign(pb_master.bone)
        face_coll.is_visible = True

    for side in ("L", "R"):
        pb = armature.pose.bones[f"Eye.{side}"]
        pb.lock_location = (False, False, False)
        pb.lock_rotation = (True, True, True)
        pb.lock_scale = (False, False, False)
        pb.custom_shape = make_widget('ring', wgt_coll)
        pb.use_custom_shape_bone_size = False
        pb.custom_shape_scale_xyz = (face_size * 0.08,) * 3
        pb.custom_shape_rotation_euler = (math.pi * 0.5, 0.0, 0.0)
        if face_coll is not None:
            face_coll.assign(pb.bone)

    # Split bilateral eye shape keys into independent .L and .R half-face shape keys.
    # For eye_SF, decompose into orthogonal horizontal (ScaleX) and vertical (ScaleZ)
    # components so scaling Eye.L/R along X, Z, or uniformly all behave independently.
    basis = kb.get("Basis") or kb[0]
    mw = faceobj.matrix_world
    mw_inv_rot = mw.inverted().to_3x3()
    n_verts = len(basis.data)
    is_left = [((mw @ basis.data[i].co) - eye_center).dot(right) >= 0.0 for i in range(n_verts)]

    split_map = {"L": {}, "R": {}}
    for src_name in present:
        src = kb[src_name]
        try:
            src.driver_remove("value")
        except Exception:
            pass
        src.value = 0.0
        if src_name == "eye_SF":
            for side in ("L", "R"):
                want_left = (side == "L")
                sx_name = f"NTE-Eye-ScaleX.{side}"
                sz_name = f"NTE-Eye-ScaleZ.{side}"
                dst_x = kb.get(sx_name) or faceobj.shape_key_add(name=sx_name, from_mix=False)
                dst_z = kb.get(sz_name) or faceobj.shape_key_add(name=sz_name, from_mix=False)
                for i in range(n_verts):
                    b_co = basis.data[i].co
                    if is_left[i] == want_left:
                        d_world = (mw @ src.data[i].co) - (mw @ b_co)
                        if d_world.length_squared > 1e-12:
                            d_fwd_half = fwd * (d_world.dot(fwd) * 0.5)
                            dx_world = right * d_world.dot(right) + d_fwd_half
                            dz_world = up * d_world.dot(up) + d_fwd_half
                            dst_x.data[i].co = b_co + (mw_inv_rot @ dx_world)
                            dst_z.data[i].co = b_co + (mw_inv_rot @ dz_world)
                        else:
                            dst_x.data[i].co = b_co
                            dst_z.data[i].co = b_co
                    else:
                        dst_x.data[i].co = b_co
                        dst_z.data[i].co = b_co
                split_map[side]["ScaleX"] = sx_name
                split_map[side]["ScaleZ"] = sz_name
            continue

        if src_name == "eye_Stretch":
            continue

        for side in ("L", "R"):
            split_name = f"NTE-Eye-{src_name}.{side}"
            dst = kb.get(split_name) or faceobj.shape_key_add(name=split_name, from_mix=False)
            want_left = (side == "L")
            for i in range(n_verts):
                dst.data[i].co = src.data[i].co if (is_left[i] == want_left) else basis.data[i].co
            split_map[side][src_name] = split_name

    def _set_eye_driver(key_name, var_specs, expr, smin=0.0, smax=1.0):
        k = kb.get(key_name)
        if k is None:
            return
        k.slider_min = min(k.slider_min, smin)
        k.slider_max = max(k.slider_max, smax)
        try:
            k.driver_remove("value")
        except Exception:
            pass
        drv = k.driver_add("value").driver
        drv.type = 'SCRIPTED'
        for vname, bname, ttype in var_specs:
            v = drv.variables.new()
            v.name = vname
            v.type = 'TRANSFORMS'
            t = v.targets[0]
            t.id = armature
            t.bone_target = bname
            t.transform_space = 'LOCAL_SPACE'
            t.transform_type = ttype
        drv.expression = f"max({smin!r}, min({smax!r}, {expr}))"

    # Bone local axes on Eye-Track-Master & Eye.L/R:
    #   Local +X = +right (Character Left -> look_L), Local -X = Character Right -> look_R
    #   Local +Y = +up (Up -> look_U),                Local -Y = Down -> look_D
    g_lim = max(0.03, face_size * 0.20)
    k = round(1.0 / g_lim, 3)
    for side in ("L", "R"):
        side_bone = f"Eye.{side}"
        skeys = split_map[side]

        gaze_vars = [
            ("mx", "Eye-Track-Master", 'LOC_X'),
            ("my", "Eye-Track-Master", 'LOC_Y'),
            ("sx", side_bone, 'LOC_X'),
            ("sy", side_bone, 'LOC_Y'),
        ]
        gx = "(mx+sx)"
        gy = "(my+sy)"

        has_diag = all(k_name in skeys for k_name in ("look_LU", "look_RU", "look_LD", "look_RD"))
        if has_diag:
            gaze_exprs = {
                "look_LU": f"min(max(0,{gx}),max(0,{gy}))*{k!r}",
                "look_RU": f"min(max(0,-{gx}),max(0,{gy}))*{k!r}",
                "look_LD": f"min(max(0,{gx}),max(0,-{gy}))*{k!r}",
                "look_RD": f"min(max(0,-{gx}),max(0,-{gy}))*{k!r}",
                "look_L":  f"max(0,{gx}-abs({gy}))*{k!r}",
                "look_R":  f"max(0,-{gx}-abs({gy}))*{k!r}",
                "look_U":  f"max(0,{gy}-abs({gx}))*{k!r}",
                "look_D":  f"max(0,-{gy}-abs({gx}))*{k!r}",
            }
        else:
            gaze_exprs = {
                "look_L": f"max(0,{gx})*{k!r}",
                "look_R": f"max(0,-{gx})*{k!r}",
                "look_U": f"max(0,{gy})*{k!r}",
                "look_D": f"max(0,-{gy})*{k!r}",
            }

        for base_k, expr in gaze_exprs.items():
            if base_k in skeys:
                _set_eye_driver(skeys[base_k], gaze_vars, expr, 0.0, 1.0)

        # Pupil Scale: independent X (horizontal) and Z (vertical -> bone local Y) scaling
        # Press S+X to scale width, S+Z to scale height, or S to scale uniformly.
        if "ScaleX" in skeys:
            _set_eye_driver(
                skeys["ScaleX"],
                [("msx", "Eye-Track-Master", 'SCALE_X'), ("ssx", side_bone, 'SCALE_X')],
                "(1.0 - msx * ssx) * 2.0",
                -0.5, 1.0,
            )
        if "ScaleZ" in skeys:
            _set_eye_driver(
                skeys["ScaleZ"],
                [("msy", "Eye-Track-Master", 'SCALE_Y'), ("ssy", side_bone, 'SCALE_Y')],
                "(1.0 - msy * ssy) * 2.0",
                -0.5, 1.0,
            )

    print(f"[NTE EyeTrack] Built Eye-Track-Master + Eye.L/R ({len(present) * 2} split shape keys) on '{armature.name}'.")
    return True


def nte_face_rig_main(armature=None, faceobj=None):
    if faceobj is None:
        faceobj = find_face_mesh(armature=armature)
    if faceobj is None:
        print("NTE Face Rig: No face mesh found.")
        return 0
    if faceobj.data.shape_keys is None:
        print("NTE Face Rig: Face mesh has no shape keys.")
        return 0

    keyblock = faceobj.data.shape_keys.key_blocks
    resolved_armature, head_name = find_armature_and_head(faceobj)
    if armature is None:
        armature = resolved_armature
    fwd, right, up, face_size, fcx = get_face_metrics(faceobj, armature, head_name)

    if CLEAN_REBUILD:
        purge_previous(armature)

    wgt_coll = get_widget_collection()
    controls = plan_nte_controls(faceobj, armature, head_name, keyblock, wgt_coll=wgt_coll, unique_tag=armature.name)

    if not controls:
        print("NTE Face Rig: No drivable shape keys found.")
        return 0

    setup_nte_face_rig(faceobj, controls, armature, head_name, fwd, up, face_size, keyblock)
    setup_nte_eye_tracking(faceobj, armature, head_name, fwd, right, up, face_size, wgt_coll)

    finalize_widget_collection(wgt_coll)

    setup_common_face_materials_if_present()
    cleanup_head_driver_to_wgts_if_present(armature, head_name)

    print(f"\nNTE Face Rig complete: {len(controls)} controls built on '{armature.name}'.\n")
    return len(controls)


class NTE_OT_CreateShapekeyPanel(bpy.types.Operator):
    """Creates or rebuilds the 3D facial shapekey control panel for an NTE character"""
    bl_idname = "neverness_to_everness.create_shapekey_panel"
    bl_label = "Create Shapekey Panel"
    bl_description = "Creates or rebuilds the 3D facial shapekey control panel for the selected NTE character"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
        armature = find_target_armature(context)
        faceobj = None
        active = context.active_object
        if active and active.type == 'MESH' and active.data and active.data.shape_keys:
            faceobj = active
            if armature is None:
                for m in active.modifiers:
                    if m.type == 'ARMATURE' and m.object:
                        armature = m.object
                        break

        try:
            count = nte_face_rig_main(armature=armature, faceobj=faceobj)
        except Exception as ex:
            self.report({'ERROR'}, f"Failed to create NTE Shapekey Panel: {ex}")
            return {'CANCELLED'}

        if not count:
            self.report({'WARNING'}, "No NTE face mesh with drivable shape keys found.")
            return {'CANCELLED'}

        self.report({'INFO'}, f"Created NTE Shapekey Panel ({count} controls).")
        return {'FINISHED'}


if __name__ == "__main__":
    nte_face_rig_main()
