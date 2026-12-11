import re
import bpy
import math
from mathutils import Vector, Matrix

from setup_wizard.character_rig_setup.shape_keys_panel import (
    build_shape_keys_panel,
    COL_BROW,
    COL_EYE,
    COL_EYELID as PANEL_COL_EYELID,
    COL_MOUTH as PANEL_COL_MOUTH,
    COL_VISEME as PANEL_COL_VISEME,
    COL_EXPRESSION as PANEL_COL_EXPRESSION,
    COL_EMOTION,
    COL_PHONEME,
    COL_EXTRA,
)

HEAD_BONE_NAME = None
CLEAN_REBUILD = True
FLIP_HORIZONTAL = True
FLIP_VERTICAL = False
FLIP_EYE_LR = False

BONE_LEN_F = 0.020
OFFSET_F = 0.120
TRAVEL_F = 0.050
SPACING_F = 0.045
WIDGET_F = 1.0
FACERIG_COLLECTION = "Face"
RIGIFY_UI_ROW = 1

EYE_HL_F = 0.013
TRI_F = 0.022
EMOTE_W_F = 0.011
EMOTE_H_F = 0.006
EMOTE_LIM_F = 0.022
EMOTE_SPACING_F = 0.040
EMOTE_FWD_F = 0.050
MOUTH_SHIFT_F = 0.55
MOUTH_RAISE_F = 0.040

COL_MOUTH = (0.90, 0.20, 0.20)
COL_CORNER = (0.15, 0.85, 0.30)
COL_VISEME = (0.95, 0.85, 0.20)
COL_EYELID = (0.90, 0.15, 0.15)
COL_EYEAIM = (0.20, 0.85, 0.90)
COL_EXPRESSION = (0.65, 0.35, 0.90)
COL_LABEL = (0.95, 0.95, 0.95)

HEAD_CANDIDATES = [
    "DEF-spine.006", "spine.006", "head", "Head", "Head_M", "head_M",
    "Bip001 Head", "Bip001_Head", "Bip001Head"
]


def is_blender_3():
    return bpy.app.version[0] == 3


def find_armature_and_head(mesh_obj):
    armature = None
    for m in mesh_obj.modifiers:
        if m.type == 'ARMATURE' and m.object:
            armature = m.object
            break
    if armature is None:
        for o in bpy.data.objects:
            if o.type == 'ARMATURE' and o.name in bpy.context.view_layer.objects:
                armature = o
                break
    if armature is None:
        raise Exception("No armature found to attach the HSR face rig to.")

    names = [HEAD_BONE_NAME] if HEAD_BONE_NAME else []
    names += HEAD_CANDIDATES
    head_name = None
    for cand in names:
        if cand and cand in armature.data.bones:
            head_name = cand
            break
    if head_name is None:
        for b in armature.data.bones:
            if 'head' in b.name.lower():
                head_name = b.name
                break
    if head_name is None:
        head_name = armature.data.bones[0].name
    return armature, head_name


def face_frame(mesh_obj):
    mw = mesh_obj.matrix_world
    # Setup normalizes characters to face -Y, with Z upright. Averaging face
    # normals pitches the entire panel according to the character's topology
    # (Blade's controls tilted about 19 degrees). Keep sliders and labels in
    # the normalized frontal plane, like the other expression panels.
    fwd = Vector((0.0, -1.0, 0.0))
    world_up = Vector((0.0, 0.0, 1.0))
    right = world_up.cross(fwd).normalized()
    up = fwd.cross(right).normalized()

    corners = [mw @ Vector(c) for c in mesh_obj.bound_box]
    mn = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    mx = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    face_size = (mx - mn).length
    return fwd, right, up, face_size


def feature_centroid(mesh_obj, key_names):
    kb = mesh_obj.data.shape_keys.key_blocks
    basis = kb.get("Basis")
    if basis is None:
        return None
    key = None
    for kn in key_names:
        if kn in kb:
            key = kb[kn]
            break
    if key is None:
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

    c = Vector((0.0, 0.0, 0.0))
    for i in idx:
        c += basis.data[i].co
    c /= len(idx)
    return mesh_obj.matrix_world @ c


def pick_primary_key(keyblock, candidates):
    for c in candidates:
        if c in keyblock:
            return c
    return None


def _strip_hsr_char_prefix(name):
    """Strip character-specific Emo_<Char>_ prefixes (e.g. Emo_Maid_, Emo_TheHerta_00_)."""
    s = re.sub(r'^Emo_[A-Za-z0-9]+_(?:0\d_)?', '', name)
    return s


def _hsr_clean_label(raw_name, strip_prefix_re, keep_variant=False):
    s = _strip_hsr_char_prefix(raw_name)
    m_var = re.search(r'_(0\d)_', s)
    var_tag = m_var.group(1) if (keep_variant and m_var) else ""
    s = re.sub(strip_prefix_re, '', s, flags=re.IGNORECASE)
    s = re.sub(r'^0\d_', '', s)
    s = s.replace('_', ' ').strip()
    if var_tag and var_tag not in s:
        s = f"{s} {var_tag}"
    return s or raw_name


def _hsr_find_key(keyblock, suffix_candidates, prefer_tag=None):
    """Find a matching HSR mouth/eye/brow key across naming conventions."""
    all_keys = list(keyblock.keys())
    # Prefer keys matching prefer_tag (e.g. 'Mouth_00_' or 'Mouth_01_') first
    ordered = all_keys
    if prefer_tag:
        ordered = [k for k in all_keys if prefer_tag in k] + [k for k in all_keys if prefer_tag not in k]
    for cand in suffix_candidates:
        cand_low = cand.lower()
        for k in ordered:
            kl = k.lower()
            if kl == cand_low or _strip_hsr_char_prefix(k).lower() == cand_low:
                return k
    return None


def split_bilateral_shapekey_lr(mesh_obj, key_name, fcx, right, feather=0.002):
    """Split a bilateral eye-close shape key into independent _L and _R shape keys.

    Uses world-space projection onto ``right`` (+right = viewer right = character .L,
    -right = viewer left = character .R) with a tiny centerline feather so that
    ``L + R == original`` identically at weight 1.0.
    Returns ``(name_L, name_R)`` or ``(None, None)`` if the key is already single-sided.
    """
    if not mesh_obj or not mesh_obj.data or not mesh_obj.data.shape_keys:
        return None, None
    kl = key_name.lower()
    if kl.endswith(("_l", "_r", ".l", ".r")):
        return None, None

    kb = mesh_obj.data.shape_keys.key_blocks
    basis = kb.get("Basis")
    src = kb.get(key_name)
    if basis is None or src is None:
        return None, None

    mw = mesh_obj.matrix_world
    n = len(basis.data)
    deltas = [None] * n
    dots = [0.0] * n
    max_pos = 0.0
    max_neg = 0.0

    for i in range(n):
        d = src.data[i].co - basis.data[i].co
        d_len = d.length
        if d_len > 1e-6:
            deltas[i] = d
            wco = mw @ basis.data[i].co
            dot = (wco - fcx).dot(right)
            dots[i] = dot
            if dot > feather and d_len > max_pos:
                max_pos = d_len
            elif dot < -feather and d_len > max_neg:
                max_neg = d_len

    # Only split if both left and right sides actually deform
    if max_pos <= 1e-5 or max_neg <= 1e-5:
        return None, None

    name_L = f"{key_name}_L"
    name_R = f"{key_name}_R"

    sk_L = kb.get(name_L) or mesh_obj.shape_key_add(name=name_L, from_mix=False)
    sk_R = kb.get(name_R) or mesh_obj.shape_key_add(name=name_R, from_mix=False)
    sk_L.slider_min = 0.0
    sk_L.slider_max = 1.0
    sk_L.value = 0.0
    sk_R.slider_min = 0.0
    sk_R.slider_max = 1.0
    sk_R.value = 0.0

    inv_2f = 1.0 / (2.0 * feather) if feather > 1e-9 else 0.0
    for i in range(n):
        bco = basis.data[i].co
        d = deltas[i]
        if d is None:
            sk_L.data[i].co = bco.copy()
            sk_R.data[i].co = bco.copy()
            continue
        dot = dots[i]
        if dot >= feather:
            w_l = 1.0
        elif dot <= -feather:
            w_l = 0.0
        else:
            w_l = (dot + feather) * inv_2f
        w_r = 1.0 - w_l
        sk_L.data[i].co = bco + d * w_l
        sk_R.data[i].co = bco + d * w_r

    return name_L, name_R


def _active_shape_keys(mesh_obj, min_delta=0.0002):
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


def _mesh_weighted_bones(mesh_obj, min_weight=0.01):
    """Return set of vertex group (bone) names that actually deform mesh_obj."""
    if not mesh_obj or not mesh_obj.data or not mesh_obj.vertex_groups:
        return set()
    idx_to_name = {vg.index: vg.name for vg in mesh_obj.vertex_groups}
    weighted = set()
    for v in mesh_obj.data.vertices:
        for g in v.groups:
            if g.weight >= min_weight:
                name = idx_to_name.get(g.group)
                if name:
                    weighted.add(name)
    return weighted


def plan_hsr_controls(mesh_obj, fwd, right, up, face_size, keyblock, wgt_coll=None, unique_tag="", armature=None):
    OFFSET = face_size * OFFSET_F
    LIM = face_size * TRAVEL_F

    def place(feature, h=0.0, v=0.0):
        return feature + fwd * OFFSET + right * h + up * v

    controls = []
    handled_keys = set()

    all_keys = list(keyblock.keys())
    active_sk = _active_shape_keys(mesh_obj, min_delta=0.0002)
    weighted_bones = _mesh_weighted_bones(mesh_obj, min_weight=0.01)

    # 0. Ignore default / rest utility keys and dead (zero-delta) shape keys
    for k in all_keys:
        kl = k.lower()
        stripped = _strip_hsr_char_prefix(k).lower()
        if (
            kl == "basis"
            or kl == "default"
            or "default" in kl
            or k not in active_sk
            or stripped.endswith(("_n", "_max", "_minimum"))
            or stripped in ("mouth_00_n", "mouth_01_n", "mouth_n")
        ):
            handled_keys.add(k)

    # Locate facial centroids for direct eye-close control and panel anchor
    mouth_keys = [k for k in all_keys if ("mouth" in k.lower() or "mth" in k.lower()) and k not in handled_keys]
    eye_keys = [k for k in all_keys if "eye" in k.lower() and "brow" not in k.lower() and k not in handled_keys]
    brow_keys = [k for k in all_keys if ("brow" in k.lower() or "ebr" in k.lower()) and k not in handled_keys]

    fcx = mesh_obj.matrix_world @ (0.125 * sum((Vector(c) for c in mesh_obj.bound_box), Vector()))

    # =========================================================================
    # 2. GENSHIN-STYLE FRAMED CONTROL PANEL (to the viewer's right of the head)
    # =========================================================================
    main_sections = []   # Column 1: Brows + Eyes
    mouth_sections = []  # Column 2: Mouth + Emotions
    side_sections = []   # Column 3: Phonemes + Mouth Alt + Extra

    # --- 2.A + 2.B BROWS & EYES SECTION (2D Expression Grid Pads + Eyelids) ---
    brow_list = [k for k in brow_keys if k not in handled_keys]
    eye_list = [k for k in eye_keys if k not in handled_keys]

    # Split Eye keys into eyelid Close keys vs expression keys
    base_close_keys = [
        k for k in eye_list
        if "close" in k.lower()
        and "ani_" not in k.lower()
        and not (k.endswith(("_L", "_R")) and k[:-2] in keyblock)
    ]
    split_close_children = {
        k for k in eye_list
        if k.endswith(("_L", "_R")) and k[:-2] in base_close_keys
    }
    expr_eye_keys = [
        k for k in eye_list
        if k not in base_close_keys
        and k not in split_close_children
        and "ani_" not in k.lower()
    ]

    def _collect_variant_keys(pool, prefix_re, suffix_name, variants):
        """Return ordered list of active keys for `suffix_name` across sorted `variants`."""
        found = []
        suf_low = suffix_name.lower()
        if variants:
            for v in variants:
                pat = re.compile(rf'{prefix_re}_{v}_{re.escape(suffix_name)}$', re.IGNORECASE)
                match = next((k for k in pool if pat.search(k)), None)
                if match:
                    found.append((v, match))
        else:
            pat = re.compile(rf'{prefix_re}_(?:0\d_)?{re.escape(suffix_name)}$', re.IGNORECASE)
            match = next((k for k in pool if pat.search(k)), None)
            if match:
                found.append(('00', match))
        return found

    grid_pads = []
    style_sliders = []
    extra_brow_eye_items = []

    # 1. Eyebrows 2x2 Grid Pad (all 8 HSR brow expressions around center rest)
    if brow_list:
        brow_variants = sorted({m.group(1) for k in brow_list for m in [re.search(r'Brow_(0\d)_', k, re.IGNORECASE)] if m})
        brow_grid_spec = [
            ("Trbl", "Trouble",  -1, +1),
            ("Up",   "Up",        0, +1),
            ("Surp", "Surprise", +1, +1),
            ("Angr", "Angry",    -1,  0),
            ("Gntl", "Gentle",   +1,  0),
            ("Dbt",  "Doubt",    -1, -1),
            ("Dn",   "Down",      0, -1),
            ("Shy",  "Shy",      +1, -1),
        ]
        brow_targets = []
        brow_used_variants = set()
        for short_lbl, suf, gx, gz in brow_grid_spec:
            vkeys = _collect_variant_keys(brow_list, r'(?:Brow|Ebr)', suf, brow_variants)
            if vkeys:
                for vtag, vk in vkeys:
                    handled_keys.add(vk)
                    brow_used_variants.add(vtag)
                brow_targets.append({
                    'label': short_lbl,
                    'key': vkeys[0][1],
                    'gx': gx,
                    'gz': gz,
                    'style_variants': [vk for _, vk in vkeys] if len(vkeys) > 1 else None,
                })
        if len(brow_targets) >= 3:
            b_style_bone = 'CTRL-Brow_Style' if len(brow_used_variants) > 1 else None
            grid_pads.append({
                'name': 'CTRL-Brow_Pad',
                'title': 'Eyebrows',
                'grid_cols': 2,
                'grid_rows': 2,
                'width': face_size * 0.44,
                'height': face_size * 0.44,
                'color': COL_BROW,
                'group': 'Face Eyebrow',
                'style_bone': b_style_bone,
                'targets': brow_targets,
            })
            if b_style_bone:
                v_str = "/".join(sorted(brow_used_variants))
                style_sliders.append({
                    'name': b_style_bone,
                    'label': f'Brow Style ({v_str})',
                    'color': COL_BROW,
                    'group': 'Face Eyebrow',
                    'drivers': [],
                })
        # Any non-standard brow keys remain accessible in fallback grid
        for k in sorted(k for k in brow_list if k not in handled_keys):
            handled_keys.add(k)
            extra_brow_eye_items.append({
                'name': f"CTRL-{k}",
                'label': _hsr_clean_label(k, r'^(?:Brow_|Ebr_)', keep_variant=len(brow_variants) > 1),
                'color': COL_BROW,
                'group': 'Face Eyebrow',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })

    # 2. Eyes 4x2 Rectangular Grid Pad (all 10 HSR eye expressions: 01 top row, 02 bottom row, neutral center)
    if expr_eye_keys:
        eye_variants = sorted({m.group(1) for k in expr_eye_keys for m in [re.search(r'Eye_(0\d)_', k, re.IGNORECASE)] if m})
        eye_grid_spec = [
            ("Ang1", "Angry01",    -2, +1),
            ("Dbt1", "Doubt01",    -1, +1),
            ("Sur1", "Surprise01",  0, +1),
            ("Gnt1", "Gentle01",   +1, +1),
            ("Swt1", "Sweat01",    +2, +1),
            ("Ang2", "Angry02",    -2, -1),
            ("Dbt2", "Doubt02",    -1, -1),
            ("Sur2", "Surprise02",  0, -1),
            ("Gnt2", "Gentle02",   +1, -1),
            ("Swt2", "Sweat02",    +2, -1),
        ]
        eye_targets = []
        eye_used_variants = set()
        for short_lbl, suf, gx, gz in eye_grid_spec:
            vkeys = _collect_variant_keys(expr_eye_keys, r'Eye', suf, eye_variants)
            if vkeys:
                for vtag, vk in vkeys:
                    handled_keys.add(vk)
                    eye_used_variants.add(vtag)
                eye_targets.append({
                    'label': short_lbl,
                    'key': vkeys[0][1],
                    'gx': gx,
                    'gz': gz,
                    'style_variants': [vk for _, vk in vkeys] if len(vkeys) > 1 else None,
                })
        if len(eye_targets) >= 3:
            e_style_bone = 'CTRL-Eye_Style' if len(eye_used_variants) > 1 else None
            grid_pads.append({
                'name': 'CTRL-Eye_Pad',
                'title': 'Eyes',
                'grid_cols': 4,
                'grid_rows': 2,
                'width': face_size * 0.72,
                'height': face_size * 0.44,
                'color': COL_EYE,
                'group': 'Face Eye Expressions',
                'style_bone': e_style_bone,
                'targets': eye_targets,
            })
            if e_style_bone:
                v_str = "/".join(sorted(eye_used_variants))
                style_sliders.append({
                    'name': e_style_bone,
                    'label': f'Eye Style ({v_str})',
                    'color': COL_EYE,
                    'group': 'Face Eye Expressions',
                    'drivers': [],
                })
        # Any non-standard eye keys remain accessible in fallback grid
        for k in sorted(k for k in expr_eye_keys if k not in handled_keys):
            handled_keys.add(k)
            extra_brow_eye_items.append({
                'name': f"CTRL-{k}",
                'label': _hsr_clean_label(k, r'^Eye_', keep_variant=len(eye_variants) > 1),
                'color': COL_EYE,
                'group': 'Face Eye Expressions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })

    be_rows = []
    if grid_pads:
        be_rows.append({'type': 'grid_pads_row', 'pads': grid_pads})

    # 3. Eyelids Controls
    #    - When multiple close styles exist (e.g. Close01/02/03 on Robin/Firefly):
    #      classic Genshin layout -> [Eye R] [Eye L] on left, stacked [Close01/02/03] in middle
    #      (with Close01 ON by default at rest), and [Brow Style / Eye Style] on the right.
    #    - When only 1 close key exists (e.g. Evernight): clean L/R vertical sliders.
    placed_style_sliders = False
    if base_close_keys:
        sorted_close = sorted(base_close_keys)
        if len(sorted_close) >= 2:
            eye_r_name = 'CTRL-Panel_Eye_Close_R'
            eye_l_name = 'CTRL-Panel_Eye_Close_L'

            left_v = {
                'name': eye_r_name,
                'label': 'Eye R',
                'color': PANEL_COL_EYELID,
                'group': 'Face Eyelid',
                'range': 'neg',
                'drivers': [],
            }
            right_v = {
                'name': eye_l_name,
                'label': 'Eye L',
                'color': PANEL_COL_EYELID,
                'group': 'Face Eyelid',
                'range': 'neg',
                'drivers': [],
            }

            center_hsliders = []
            for idx_c, k in enumerate(sorted_close):
                handled_keys.add(k)
                lbl = _hsr_clean_label(k, r'^(?:Eye_|0\d_)', keep_variant=False)
                lbl = lbl.replace(' Eye', '').strip() or f'Close {idx_c + 1}'
                is_default_on = (idx_c == 0)
                sk_L, sk_R = split_bilateral_shapekey_lr(mesh_obj, k, fcx, right)
                drv_list = []
                if sk_L and sk_R:
                    handled_keys.add(sk_L)
                    handled_keys.add(sk_R)
                    drv_list.append({
                        'key': sk_R,
                        'type': 'eyelid_mul',
                        'eye_bone': eye_r_name,
                        'default_on': is_default_on,
                    })
                    drv_list.append({
                        'key': sk_L,
                        'type': 'eyelid_mul',
                        'eye_bone': eye_l_name,
                        'default_on': is_default_on,
                    })
                else:
                    drv_list.append({
                        'key': k,
                        'type': 'eyelid_mul',
                        'eye_bone': eye_r_name,
                        'default_on': is_default_on,
                    })
                center_hsliders.append({
                    'name': f"CTRL-Panel_{k}",
                    'label': lbl,
                    'color': PANEL_COL_EYELID,
                    'group': 'Face Eyelid',
                    'range': 'neg' if is_default_on else 'pos',
                    'drivers': drv_list,
                })

            be_rows.append({
                'type': 'eyelids_genshin',
                'left_vslider': left_v,
                'right_vslider': right_v,
                'hsliders': center_hsliders,
                'right_hsliders': style_sliders,
                'v_height': face_size * 0.28,
            })
            placed_style_sliders = True
        else:
            if style_sliders:
                be_rows.append({'type': 'grid', 'cols': len(style_sliders), 'items': style_sliders})
                placed_style_sliders = True
            vsliders = []
            for k in sorted_close:
                handled_keys.add(k)
                lbl = _hsr_clean_label(k, r'^(?:Eye_|0\d_)', keep_variant=False)
                lbl = lbl.replace(' Eye', '').strip() or 'Close'
                sk_L, sk_R = split_bilateral_shapekey_lr(mesh_obj, k, fcx, right)
                if sk_L and sk_R:
                    handled_keys.add(sk_L)
                    handled_keys.add(sk_R)
                    # Viewer's Left = Character's Right (.R), Viewer's Right = Character's Left (.L)
                    vsliders.append({
                        'name': f"CTRL-Panel_{sk_R}",
                        'label': f"{lbl} R",
                        'color': PANEL_COL_EYELID,
                        'group': 'Face Eyelid',
                        'range': 'neg',
                        'drivers': [{'key': sk_R, 'axis': 'Z', 'dir': -1}],
                    })
                    vsliders.append({
                        'name': f"CTRL-Panel_{sk_L}",
                        'label': f"{lbl} L",
                        'color': PANEL_COL_EYELID,
                        'group': 'Face Eyelid',
                        'range': 'neg',
                        'drivers': [{'key': sk_L, 'axis': 'Z', 'dir': -1}],
                    })
                else:
                    vsliders.append({
                        'name': f"CTRL-Panel_{k}",
                        'label': lbl,
                        'color': PANEL_COL_EYELID,
                        'group': 'Face Eyelid',
                        'range': 'neg',
                        'drivers': [{'key': k, 'axis': 'Z', 'dir': -1}],
                    })
            be_rows.append({'type': 'vsliders_and_pad', 'pad': None, 'vsliders': vsliders, 'v_height': face_size * 0.28})

    if style_sliders and not placed_style_sliders:
        be_rows.append({'type': 'grid', 'cols': len(style_sliders), 'items': style_sliders})

    if extra_brow_eye_items:
        be_rows.append({'type': 'grid', 'cols': 2, 'items': extra_brow_eye_items})

    if be_rows:
        sec_title = 'Brows & Eyes' if (brow_list and (expr_eye_keys or base_close_keys)) else ('Brows' if brow_list else 'Eyes')
        main_sections.append({'title': sec_title, 'rows': be_rows})

    # --- 2.C MOUTH SECTION (Jason Osipa / Stop Staring Anatomical Panel) ---
    has_m00 = any("Mouth_00_" in k for k in mouth_keys)
    has_m01 = any("Mouth_01_" in k for k in mouth_keys)
    primary_m_tag = "Mouth_00_" if has_m00 else ("Mouth_01_" if has_m01 else None)
    secondary_m_tag = "Mouth_01_" if (has_m00 and has_m01) else None
    arm_bones = armature.data.bones if armature else {}

    def _find_m(names):
        k = _hsr_find_key(keyblock, names, prefer_tag=primary_m_tag)
        return k if (k and k in active_sk) else None

    # 1. Main 2D Mouth Joystick (Up/Down = Close/Open, Right/Left = Wide/O-U)
    k_open   = _find_m(["Mouth_00_A", "Mouth_01_A", "Mouth_A"])
    k_close  = _find_m(["Mouth_00_Phoneme_cn_b", "Mouth_01_Phoneme_cn_b", "Mouth_00_Up", "Mouth_01_Up", "Mouth_Up"])
    k_wide   = _find_m(["Mouth_00_Wide", "Mouth_01_Wide", "Mouth_Wide", "Mouth_00_I", "Mouth_01_I", "Mouth_I"])
    k_pucker = _find_m(["Mouth_00_U", "Mouth_01_U", "Mouth_U", "Mouth_00_O", "Mouth_01_O", "Mouth_O", "Mouth_00_Narrow", "Mouth_01_Narrow"])

    main_mouth_drv = []
    for key_m, ax, dr in ((k_wide, 'X', +1), (k_pucker, 'X', -1), (k_close, 'Z', +1), (k_open, 'Z', -1)):
        if key_m and key_m not in handled_keys:
            main_mouth_drv.append({'key': key_m, 'axis': ax, 'dir': dr})
            if "phoneme" not in key_m.lower():
                handled_keys.add(key_m)

    # 2. Independent Jaw Vertical Slider (pure shape-key driven: opens mouth cleanly)
    jaw_sk_drv = []
    k_jaw_open = _find_m(["Mouth_00_Down", "Mouth_01_Down", "Mouth_Down"])
    if k_open:
        jaw_sk_drv.append({'key': k_open, 'axis': 'Z', 'dir': -1})
    if k_jaw_open and k_jaw_open != k_open:
        jaw_sk_drv.append({'key': k_jaw_open, 'axis': 'Z', 'dir': -1})
        handled_keys.add(k_jaw_open)

    # 3. Independent Left / Right Mouth Corners (split bilateral Smile & Frown into L/R for asymmetry)
    k_smile_base = _find_m(["Mouth_00_Smile02", "Mouth_01_Smile02", "Mouth_00_Smile01", "Mouth_01_Smile01", "Mouth_Smile01"])
    k_frown_base = _find_m(["Mouth_00_Angry02", "Mouth_01_Angry02", "Mouth_00_Worry02", "Mouth_01_Worry02", "Mouth_00_Pain02", "Mouth_01_Pain02", "Mouth_00_Angry01", "Mouth_01_Angry01"])

    smile_L, smile_R = (split_bilateral_shapekey_lr(mesh_obj, k_smile_base, fcx, right, feather=0.004)
                        if k_smile_base else (None, None))
    frown_L, frown_R = (split_bilateral_shapekey_lr(mesh_obj, k_frown_base, fcx, right, feather=0.004)
                        if k_frown_base else (None, None))
    for sk_c in (smile_L, smile_R, frown_L, frown_R):
        if sk_c:
            handled_keys.add(sk_c)

    # Also split paired Mouth_01_ corner keys if present so Alt Mouth works on L/R corners too
    corner_alt_pairs = {}
    if primary_m_tag and secondary_m_tag:
        for base_k, sL, sR in ((k_smile_base, smile_L, smile_R), (k_frown_base, frown_L, frown_R)):
            if base_k and primary_m_tag in base_k and sL and sR:
                alt_base = base_k.replace(primary_m_tag, secondary_m_tag, 1)
                if alt_base in keyblock:
                    aL, aR = split_bilateral_shapekey_lr(mesh_obj, alt_base, fcx, right, feather=0.004)
                    if aL and aR:
                        handled_keys.add(aL)
                        handled_keys.add(aR)
                        corner_alt_pairs[sL] = aL
                        corner_alt_pairs[sR] = aR

    vsliders_mouth = []
    if jaw_sk_drv:
        vsliders_mouth.append({
            'name': 'CTRL-Mouth_Jaw',
            'label': 'Jaw',
            'color': COL_EMOTION,
            'group': 'Face Mouth',
            'range': 'neg',
            'drivers': jaw_sk_drv,
        })
    if smile_R or frown_R:
        cr_drv = []
        if smile_R:
            cr_drv.append({'key': smile_R, 'axis': 'Z', 'dir': +1})
        if frown_R:
            cr_drv.append({'key': frown_R, 'axis': 'Z', 'dir': -1})
        vsliders_mouth.append({
            'name': 'CTRL-Mouth_Corner_R',
            'label': 'Crnr R',
            'color': COL_CORNER,
            'group': 'Face Mouth',
            'range': 'both',
            'drivers': cr_drv,
        })
    if smile_L or frown_L:
        cl_drv = []
        if smile_L:
            cl_drv.append({'key': smile_L, 'axis': 'Z', 'dir': +1})
        if frown_L:
            cl_drv.append({'key': frown_L, 'axis': 'Z', 'dir': -1})
        vsliders_mouth.append({
            'name': 'CTRL-Mouth_Corner_L',
            'label': 'Crnr L',
            'color': COL_CORNER,
            'group': 'Face Mouth',
            'range': 'both',
            'drivers': cl_drv,
        })

    # 4. Upper & Lower Lip Roll / Funnel Horizontal Sliders (In/F-V <-> Out/Pout)
    k_up_in  = _find_m(["Mouth_00_Narrow", "Mouth_01_Narrow", "Mouth_Narrow"])
    k_up_out = _find_m(["Mouth_00_Pout", "Mouth_01_Pout", "Mouth_Pout", "Mouth_00_Up", "Mouth_01_Up"])
    k_lo_in  = _find_m(["Mouth_00_Phoneme_cn_f", "Mouth_01_Phoneme_cn_f", "Mouth_00_Down", "Mouth_01_Down"])
    k_lo_out = _find_m(["Mouth_00_O", "Mouth_01_O", "Mouth_O", "Mouth_00_Down", "Mouth_01_Down"])

    lip_sliders = []
    up_lip_drv = []
    if k_up_in and k_up_in not in handled_keys:
        up_lip_drv.append({'key': k_up_in, 'axis': 'X', 'dir': -1})
        handled_keys.add(k_up_in)
    if k_up_out and k_up_out not in handled_keys:
        up_lip_drv.append({'key': k_up_out, 'axis': 'X', 'dir': +1})
        handled_keys.add(k_up_out)
    if up_lip_drv:
        lip_sliders.append({
            'name': 'CTRL-Mouth_UpperLip',
            'label': 'Upper Lip',
            'left_label': 'In',
            'right_label': 'Out',
            'range': 'both',
            'color': PANEL_COL_VISEME,
            'group': 'Face Mouth',
            'drivers': up_lip_drv,
        })

    lo_lip_drv = []
    if k_lo_in and k_lo_in not in handled_keys:
        lo_lip_drv.append({'key': k_lo_in, 'axis': 'X', 'dir': -1})
        if "phoneme" not in k_lo_in.lower():
            handled_keys.add(k_lo_in)
    if k_lo_out and k_lo_out not in handled_keys:
        lo_lip_drv.append({'key': k_lo_out, 'axis': 'X', 'dir': +1})
        handled_keys.add(k_lo_out)
    if lo_lip_drv:
        lip_sliders.append({
            'name': 'CTRL-Mouth_LowerLip',
            'label': 'Lower Lip',
            'left_label': 'F/V',
            'right_label': 'Out',
            'range': 'both',
            'color': PANEL_COL_VISEME,
            'group': 'Face Mouth',
            'drivers': lo_lip_drv,
        })

    # 5. Classic Preston Blair / AdvancedSkeleton Viseme Console (up to 10 vertical faders)
    viseme_specs = [
        ("A",   ["Mouth_00_A", "Mouth_01_A", "Mouth_A", "Mouth_00_Phoneme_cn_a", "Mouth_01_Phoneme_cn_a"], PANEL_COL_VISEME),
        ("E",   ["Mouth_00_E", "Mouth_01_E", "Mouth_E", "Mouth_00_Phoneme_cn_e", "Mouth_01_Phoneme_cn_e"], PANEL_COL_VISEME),
        ("I",   ["Mouth_00_I", "Mouth_01_I", "Mouth_I", "Mouth_00_Phoneme_cn_i", "Mouth_01_Phoneme_cn_i"], PANEL_COL_VISEME),
        ("O",   ["Mouth_00_O", "Mouth_01_O", "Mouth_O", "Mouth_00_Phoneme_cn_o", "Mouth_01_Phoneme_cn_o"], PANEL_COL_VISEME),
        ("U",   ["Mouth_00_U", "Mouth_01_U", "Mouth_U", "Mouth_00_Phoneme_cn_u", "Mouth_01_Phoneme_cn_u"], PANEL_COL_VISEME),
        ("MBP", ["Mouth_00_Phoneme_cn_b", "Mouth_01_Phoneme_cn_b", "Mouth_00_Phoneme_cn_stop", "Mouth_01_Phoneme_cn_stop"], COL_PHONEME),
        ("FV",  ["Mouth_00_Phoneme_cn_f", "Mouth_01_Phoneme_cn_f"], COL_PHONEME),
        ("SZ",  ["Mouth_00_Phoneme_cn_z", "Mouth_01_Phoneme_cn_z", "Mouth_00_Phoneme_cn_j", "Mouth_01_Phoneme_cn_j"], COL_PHONEME),
        ("LN",  ["Mouth_00_Phoneme_cn_l", "Mouth_01_Phoneme_cn_l", "Mouth_00_Phoneme_cn_n", "Mouth_01_Phoneme_cn_n", "Mouth_00_Phoneme_cn_d", "Mouth_01_Phoneme_cn_d"], COL_PHONEME),
        ("SHW", ["Mouth_00_Phoneme_cn_zh", "Mouth_01_Phoneme_cn_zh", "Mouth_00_Phoneme_cn_w", "Mouth_01_Phoneme_cn_w", "Mouth_00_Phoneme_cn_r", "Mouth_01_Phoneme_cn_r"], COL_PHONEME),
    ]
    viseme_console = []
    for v_lbl, v_cands, v_col in viseme_specs:
        vk = _find_m(v_cands)
        if vk:
            handled_keys.add(vk)
            viseme_console.append({
                'name': f"CTRL-Viseme_{v_lbl}",
                'label': v_lbl,
                'color': v_col,
                'group': 'Face Visemes',
                'range': 'pos',
                'drivers': [{'key': vk, 'axis': 'Z', 'dir': +1}],
            })

    # Mark remaining raw phoneme / utility mouth keys as handled so they don't spill into Extra
    secondary_ph = []
    for k in mouth_keys:
        kl = k.lower()
        stripped = _strip_hsr_char_prefix(k).lower()
        if "phoneme" in kl or stripped in (
            "mouth_00_e", "mouth_01_e", "mouth_e",
            "mouth_00_i", "mouth_01_i", "mouth_i",
            "mouth_00_o", "mouth_01_o", "mouth_o",
            "mouth_00_up", "mouth_01_up", "mouth_up",
            "mouth_00_down", "mouth_01_down", "mouth_down",
        ):
            handled_keys.add(k)

    # Remaining primary mouth stylized expressions (Smile01..04, Angry01..04, Worry, Pain, Delta, Proud, Twisted)
    primary_mouth_exprs = []
    secondary_mouth_exprs = []
    for k in mouth_keys:
        if k in handled_keys:
            continue
        if secondary_m_tag and secondary_m_tag in k:
            secondary_mouth_exprs.append(k)
        else:
            primary_mouth_exprs.append(k)

    mouth_rows = []
    if main_mouth_drv or vsliders_mouth:
        main_pad_spec = {
            'name': 'CTRL-Mouth_Main',
            'label': 'Mouth',
            'edge_labels': ('Wide', 'O/U', 'Close', 'Open'),
            'color': PANEL_COL_MOUTH,
            'group': 'Face Mouth',
            'drivers': main_mouth_drv,
        } if main_mouth_drv else None
        mouth_rows.append({
            'type': 'vsliders_and_pad',
            'pad': main_pad_spec,
            'pad_size': face_size * 0.44,
            'vsliders': vsliders_mouth,
            'v_height': face_size * 0.44,
        })

    if lip_sliders:
        mouth_rows.append({'type': 'grid', 'cols': 2, 'items': lip_sliders})

    if viseme_console:
        mouth_rows.append({
            'type': 'vsliders_and_pad',
            'pad': None,
            'vsliders': viseme_console,
            'v_height': face_size * 0.24,
        })

    # 7. Mouth Expressions 2x2 Grid Pad (8 families x up to 4 intensity levels via CTRL-Mouth_Expr_Level)
    mouth_expr_pad = None
    mouth_expr_level_slider = None
    leftover_mouth_exprs = []
    if primary_mouth_exprs:
        m_family_spec = [
            ("Prd",  "Proud",   -1, +1),
            ("Sml",  "Smile",    0, +1),
            ("Tng",  "Tongue",  +1, +1),
            ("Ang",  "Angry",   -1,  0),
            ("Dlt",  "Delta",   +1,  0),
            ("Pain", "Pain",    -1, -1),
            ("Wry",  "Worry",    0, -1),
            ("Twst", "Twisted", +1, -1),
        ]
        m_expr_targets = []
        max_levels = 1
        for short_lbl, fam_name, gx, gz in m_family_spec:
            pat = re.compile(rf'(?:Mouth_(?:0\d_)?){re.escape(fam_name)}(\d*)$', re.IGNORECASE)
            matches = sorted(
                (k for k in primary_mouth_exprs if k not in handled_keys and pat.search(k)),
                key=lambda s: s.lower(),
            )
            if matches:
                for mk in matches:
                    handled_keys.add(mk)
                max_levels = max(max_levels, len(matches))
                m_expr_targets.append({
                    'label': short_lbl,
                    'key': matches[0],
                    'gx': gx,
                    'gz': gz,
                    'style_variants': matches if len(matches) > 1 else None,
                })
        if len(m_expr_targets) >= 3:
            lvl_bone = 'CTRL-Mouth_Expr_Level' if max_levels > 1 else None
            mouth_expr_pad = {
                'name': 'CTRL-Mouth_Expr_Pad',
                'title': 'Mouth Expr',
                'grid_cols': 2,
                'grid_rows': 2,
                'width': face_size * 0.44,
                'height': face_size * 0.44,
                'color': PANEL_COL_EXPRESSION,
                'group': 'Face Expressions',
                'style_bone': lvl_bone,
                'targets': m_expr_targets,
            }
            if lvl_bone:
                lvl_str = "/".join(f"{i:02d}" for i in range(1, max_levels + 1))
                mouth_expr_level_slider = {
                    'name': lvl_bone,
                    'label': f'Expr Level ({lvl_str})',
                    'color': PANEL_COL_EXPRESSION,
                    'group': 'Face Expressions',
                    'drivers': [],
                }
        leftover_mouth_exprs = [k for k in primary_mouth_exprs if k not in handled_keys]

    # 8. Emotions / Ani Presets 2D Grid Pad (up to 10 presets on 2x2 or 4x2 grid)
    emotion_keys = sorted(
        k for k in all_keys
        if k not in handled_keys
        and ("emotion_" in k.lower() or "_ani_" in k.lower())
    )
    emotions_pad = None
    leftover_emotions = []
    if len(emotion_keys) >= 3:
        pad_emo_keys = emotion_keys[:10]
        leftover_emotions = emotion_keys[10:]
        if len(pad_emo_keys) <= 8:
            e_cols, e_rows = 2, 2
            e_w = face_size * 0.44
            e_coords = [(-1, +1), (0, +1), (+1, +1), (-1, 0), (+1, 0), (-1, -1), (0, -1), (+1, -1)]
        else:
            e_cols, e_rows = 4, 2
            e_w = face_size * 0.72
            e_coords = [
                (-2, +1), (-1, +1), (0, +1), (+1, +1), (+2, +1),
                (-2, -1), (-1, -1), (0, -1), (+1, -1), (+2, -1),
            ]
        emo_targets = []
        for ek, (gx, gz) in zip(pad_emo_keys, e_coords):
            handled_keys.add(ek)
            lbl = _hsr_clean_label(ek, r'^(?:Emotion_|Ani_PhotoGraph_|Ani_Battle_|Ani_)', keep_variant=False)
            short = lbl[:5] if len(lbl) > 6 else lbl
            emo_targets.append({'label': short, 'key': ek, 'gx': gx, 'gz': gz})
        emotions_pad = {
            'name': 'CTRL-Emotions_Pad',
            'title': 'Emotions',
            'grid_cols': e_cols,
            'grid_rows': e_rows,
            'width': e_w,
            'height': face_size * 0.44,
            'color': COL_EMOTION,
            'group': 'Face Emotions',
            'targets': emo_targets,
        }
    else:
        leftover_emotions = emotion_keys

    bottom_grid_pads = [p for p in (mouth_expr_pad, emotions_pad) if p is not None]
    if bottom_grid_pads:
        mouth_rows.append({'type': 'grid_pads_row', 'pads': bottom_grid_pads})
    if mouth_expr_level_slider:
        mouth_rows.append({'type': 'grid', 'cols': 1, 'items': [mouth_expr_level_slider]})

    if leftover_mouth_exprs:
        m_items = []
        for k in sorted(leftover_mouth_exprs):
            handled_keys.add(k)
            lbl = _hsr_clean_label(k, r'^Mouth_(?:0\d_)?', keep_variant=False)
            clean_c = _strip_hsr_char_prefix(k).replace("Mouth_00_", "").replace("Mouth_01_", "").replace("Mouth_", "")
            m_items.append({
                'name': f"CTRL-Expr_{clean_c}",
                'label': lbl,
                'color': PANEL_COL_EXPRESSION,
                'group': 'Face Expressions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        mouth_rows.append({'type': 'grid', 'cols': 3, 'items': m_items})

    # If the model has paired Mouth_00_ / Mouth_01_ keys (e.g. Robin, Firefly),
    # expose a single "Alt Mouth (00 -> 01)" blend slider at the top of Mouth
    # so the exact same Osipa joysticks, corners, lips, visemes and expression pad drive Mouth_01_.
    if primary_m_tag and secondary_m_tag and mouth_rows:
        alt_pair_map = dict(corner_alt_pairs)
        for k in list(handled_keys):
            if primary_m_tag in k:
                alt_k = k.replace(primary_m_tag, secondary_m_tag, 1)
                if alt_k in keyblock and alt_k in active_sk:
                    alt_pair_map[k] = alt_k
        if alt_pair_map:
            for alt_k in alt_pair_map.values():
                handled_keys.add(alt_k)
            secondary_mouth_exprs = [k for k in secondary_mouth_exprs if k not in handled_keys]
            secondary_ph = [k for k in secondary_ph if k not in handled_keys]
            mouth_rows.insert(0, {
                'type': 'grid',
                'cols': 1,
                'items': [{
                    'name': 'CTRL-Mouth_Alt',
                    'label': 'Alt Mouth  (00 -> 01)',
                    'color': COL_EMOTION,
                    'group': 'Face Mouth',
                    'drivers': [],
                    'alt_pair_map': alt_pair_map,
                }],
            })

    if mouth_rows:
        mouth_sections.append({'title': 'Mouth & Lip-Sync', 'rows': mouth_rows})

    # --- 2.D LEFTOVER EMOTIONS FALLBACK (if >10 or <3 emotion presets) ---
    if leftover_emotions:
        emo_items = []
        for k in sorted(leftover_emotions):
            handled_keys.add(k)
            lbl = _hsr_clean_label(k, r'^(?:Emotion_|Ani_PhotoGraph_|Ani_Battle_|Ani_)', keep_variant=False)
            emo_items.append({
                'name': f"CTRL-{k}",
                'label': lbl,
                'color': COL_EMOTION,
                'group': 'Face Emotions',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        mouth_sections.append({
            'title': 'Emotions',
            'rows': [{'type': 'grid', 'cols': 2, 'items': emo_items}],
        })

    # --- 2.E SECONDARY COLUMN: MOUTH ALT (when model has both Mouth_00_ and Mouth_01_) ---
    if secondary_mouth_exprs or secondary_ph:
        alt_items = []
        for k in sorted(secondary_mouth_exprs + secondary_ph):
            handled_keys.add(k)
            lbl = _hsr_clean_label(k, r'^Mouth_(?:0\d_)?(?:Phoneme_cn_)?', keep_variant=False)
            alt_items.append({
                'name': f"CTRL-{k}",
                'label': lbl,
                'color': COL_EXTRA,
                'group': 'Face Mouth Alt',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        side_sections.append({
            'title': 'Mouth Alt',
            'rows': [{'type': 'grid', 'cols': 2, 'items': alt_items}],
        })

    # --- 2.G EXTRA FALLBACK (any remaining shapekeys) ---
    remaining = [k for k in all_keys if k not in handled_keys]
    if remaining:
        rem_items = []
        for k in sorted(remaining):
            handled_keys.add(k)
            rem_items.append({
                'name': f"CTRL-{k}",
                'label': _strip_hsr_char_prefix(k).replace('_', ' '),
                'color': COL_EXTRA,
                'group': 'Face Extra Keys',
                'drivers': [{'key': k, 'axis': 'X', 'dir': +1}],
            })
        target_sec_list = side_sections if side_sections else main_sections
        target_sec_list.append({
            'title': 'Extra',
            'rows': [{'type': 'grid', 'cols': 2, 'items': rem_items}],
        })

    panel_columns = []
    if main_sections:
        panel_columns.append({'title': 'Brows & Eyes', 'sections': main_sections})
    if mouth_sections:
        panel_columns.append({'title': 'Mouth', 'sections': mouth_sections})
    if side_sections:
        panel_columns.append({'title': 'Phonemes & Extra', 'sections': side_sections})

    if panel_columns and wgt_coll is not None:
        # Place panel cleanly to the viewer's right (+right) of the head, aligned with Lighting Panel height
        panel_origin = fcx + right * (face_size * 2.35) + up * (face_size * 0.72) + fwd * (face_size * 0.05)
        _, panel_ctrls = build_shape_keys_panel(
            panel_columns=panel_columns,
            origin_world=panel_origin,
            right=right,
            up=up,
            fwd=fwd,
            face_size=face_size,
            wgt_coll=wgt_coll,
            game_tag="HSR",
            unique_tag=unique_tag,
            collection_name=FACERIG_COLLECTION,
            armature=armature,
            face_center=fcx,
        )
        controls.extend(panel_ctrls)

    return controls


def make_widget(kind, coll):
    name = "WGT-Face_" + kind
    obj = bpy.data.objects.get(name)
    if obj:
        return obj
    if kind == 'pad':
        s = 1.0
        verts = [(-s, 0, -s), (s, 0, -s), (s, 0, s), (-s, 0, s)]
        edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    elif kind == 'slider':
        verts = [(0, 0, -1), (0, 0, 1), (-0.35, 0, 1), (0.35, 0, 1)]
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
    # Remove any legacy CSW_Mouth_* constraints before deleting CTRL- bones
    if armature and armature.pose:
        for pb in armature.pose.bones:
            for con in [c for c in pb.constraints if c.name.startswith("CSW_Mouth_")]:
                pb.constraints.remove(con)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode='EDIT')
    eb = armature.data.edit_bones
    for b in list(eb):
        if b.name.startswith("CTRL-") or b.name.startswith("LABEL-") or b.name in ("Face-Root", "FacePanel-Root", "FacePanel-Board"):
            eb.remove(b)
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in list(bpy.data.objects):
        if o.name.startswith("WGT-Face_"):
            bpy.data.objects.remove(o, do_unlink=True)


def get_widget_collection(name="WGTS_FaceRig"):
    # Prefer per-character WGTS_<Char> (Append-safe): resolve from active/selected rig
    try:
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature, resolve_character_name
        arm = resolve_settings_armature(bpy.context)
        if arm is not None:
            char_name = resolve_character_name(arm)
            if char_name:
                per_char = bpy.data.collections.get(f"WGTS_{char_name}")
                if per_char is not None:
                    return per_char
                # If the rig already lives in a character collection, create nested WGTS there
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

    coll = bpy.data.collections.new(name)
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


def setup_hsr_face_rig(mesh_obj, controls, armature, head_name, fwd, up, face_size, keyblock):
    print(f"Building {len(controls)} HSR face controls on '{armature.name}' under '{head_name}'")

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
        # Panel-space bones point into -fwd (+Y screen depth) so local +X = viewer right and +Z = up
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
            # Movable and scalable panel root handle; keep upright by locking rotation
            pb.lock_location = (False, False, False)
            pb.lock_rotation = (True, True, True)
            pb.lock_rotation_w = True
            pb.lock_scale = (False, False, False)
        elif is_lbl or is_panel_board:
            # Lock all transforms for non-interactive labels and wireframe board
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

    # Build Drivers on Shape Keys
    ctrl_lims = {c['name']: round(float(c['lim']), 6) for c in controls}
    agg = {}
    alt_ctrl = None
    alt_pair_map = {}
    for c in controls:
        if c.get('alt_pair_map'):
            alt_ctrl = (c['name'], round(float(c['lim']), 6))
            alt_pair_map = c['alt_pair_map']
        for d in c.get('drivers', []):
            dtype = d.get('type', 'axis')
            if dtype == 'grid2d':
                svars = d.get('style_variants')
                sbone = d.get('style_bone')
                if svars and len(svars) > 1 and sbone and sbone in ctrl_lims:
                    n_sv = len(svars)
                    s_lim = ctrl_lims[sbone]
                    for v_idx, v_key in enumerate(svars):
                        agg.setdefault(v_key, []).append({
                            'type': 'grid2d',
                            'bone': c['name'],
                            'lim_x': d['lim_x'],
                            'lim_z': d['lim_z'],
                            'half_c': d['half_c'],
                            'half_r': d['half_r'],
                            'gx': d['gx'],
                            'gz': d['gz'],
                            'style_bone': sbone,
                            'style_lim': s_lim,
                            'style_idx': v_idx,
                            'style_count': n_sv,
                            'bidir': False,
                        })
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
            elif dtype == 'eyelid_mul':
                agg.setdefault(d['key'], []).append({
                    'type': 'eyelid_mul',
                    'style_bone': c['name'],
                    'style_lim': c['lim'],
                    'eye_bone': d['eye_bone'],
                    'eye_lim': ctrl_lims.get(d['eye_bone'], c['lim']),
                    'default_on': bool(d.get('default_on', False)),
                    'bidir': False,
                })
            elif dtype == 'radial':
                agg.setdefault(d['key'], []).append({
                    'type': 'radial',
                    'bone': c['name'],
                    'lim': c['lim'],
                    'tx': d['tx'],
                    'tz': d['tz'],
                    'radius': d.get('radius', 0.95),
                    'bidir': False,
                })
            elif dtype == 'phoneme_mix':
                agg.setdefault(d['key'], []).append({
                    'type': 'phoneme_mix',
                    'slot1_bone': d['slot1_bone'],
                    'slot2_bone': d['slot2_bone'],
                    'blend_bone': d['blend_bone'],
                    'step': d['step'],
                    'index': d['index'],
                    'blend_lim': d['blend_lim'],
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
                })

    def _add_loc_var(drv, name, bone_name, axis):
        var = drv.variables.new()
        var.name = name
        var.type = 'TRANSFORMS'
        tgt = var.targets[0]
        tgt.id = armature
        tgt.bone_target = bone_name
        tgt.transform_type = 'LOC_' + axis
        tgt.transform_space = 'LOCAL_SPACE'
        return name

    def _build_sk_driver(key, entries, alt_mode=None):
        """Build driver on shape key `key`. alt_mode: None | 'primary' | 'alt'."""
        sk = keyblock.get(key)
        if sk is None:
            return
        sk.slider_min = -1.0 if any(e['bidir'] for e in entries) else 0.0
        try:
            sk.driver_remove("value")
        except Exception:
            pass
        drv = sk.driver_add("value").driver
        drv.type = 'SCRIPTED'
        terms = []
        for i, e in enumerate(entries):
            etype = e.get('type', 'axis')
            if etype == 'grid2d':
                vx = _add_loc_var(drv, f"x{i}", e['bone'], 'X')
                vz = _add_loc_var(drv, f"z{i}", e['bone'], 'Z')
                lx = round(float(e['lim_x']), 6)
                lz = round(float(e['lim_z']), 6)
                hc = round(float(e['half_c']), 4)
                hr = round(float(e['half_r']), 4)
                gx = round(float(e['gx']), 4)
                gz = round(float(e['gz']), 4)
                base_g = f"(max(0,1-abs({vx}/{lx!r}*{hc!r}-{gx!r}))*max(0,1-abs({vz}/{lz!r}*{hr!r}-{gz!r})))"
                if e.get('style_bone') and e.get('style_count', 1) > 1:
                    vs = _add_loc_var(drv, f"s{i}", e['style_bone'], 'X')
                    sl = round(float(e['style_lim']), 6)
                    sc = int(e['style_count']) - 1
                    si = int(e['style_idx'])
                    terms.append(f"(max(0,1-abs({vs}/{sl!r}*{sc}-{si}))*{base_g})")
                else:
                    terms.append(base_g)
            elif etype == 'eyelid_mul':
                ve = _add_loc_var(drv, f"e{i}", e['eye_bone'], 'Z')
                vs = _add_loc_var(drv, f"s{i}", e['style_bone'], 'X')
                el = round(float(e['eye_lim']), 6)
                sl = round(float(e['style_lim']), 6)
                s_term = f"max(0,1+{vs}/{sl!r})" if e.get('default_on') else f"max(0,{vs}/{sl!r})"
                terms.append(f"(max(0,-{ve}/{el!r})*{s_term})")
            elif etype == 'radial':
                vx = _add_loc_var(drv, f"x{i}", e['bone'], 'X')
                vz = _add_loc_var(drv, f"z{i}", e['bone'], 'Z')
                lim = round(float(e['lim']), 6)
                tx = round(float(e['tx']), 4)
                tz = round(float(e['tz']), 4)
                rad = round(float(e['radius']), 4)
                terms.append(
                    f"max(0,1-(({vx}/{lim!r}-{tx!r})**2+({vz}/{lim!r}-{tz!r})**2)**.5/{rad!r})"
                )
            elif etype == 'phoneme_mix':
                s1 = _add_loc_var(drv, f"a{i}", e['slot1_bone'], 'X')
                s2 = _add_loc_var(drv, f"b{i}", e['slot2_bone'], 'X')
                bl = _add_loc_var(drv, f"t{i}", e['blend_bone'], 'X')
                step = round(float(e['step']), 6)
                blim = round(float(e['blend_lim']), 6)
                idx = int(e['index'])
                b_expr = f"min(1,max(0,{bl}/{blim!r}))"
                terms.append(
                    f"((1-{b_expr})*max(0,1-abs({s1}/{step!r}-{idx}))+{b_expr}*max(0,1-abs({s2}/{step!r}-{idx})))"
                )
            else:
                vn = _add_loc_var(drv, f"v{i}", e['bone'], e['axis'])
                sign = '' if e['dir'] > 0 else '-'
                lim = round(float(e['lim']), 6)
                if e['bidir']:
                    terms.append(f"{sign}{vn}/{lim!r}")
                else:
                    terms.append(f"max(0,{sign}{vn}/{lim!r})")
        base_expr = terms[0] if len(terms) == 1 else "max(" + ",".join(terms) + ")"
        if alt_mode and alt_ctrl is not None:
            alt_bone, alt_lim = alt_ctrl
            gv = _add_loc_var(drv, "g", alt_bone, 'X')
            g_expr = f"min(1,max(0,{gv}/{alt_lim!r}))"
            if alt_mode == 'primary':
                drv.expression = f"(1-{g_expr})*({base_expr})"
            else:
                drv.expression = f"{g_expr}*({base_expr})"
        else:
            drv.expression = base_expr

    for key, entries in agg.items():
        if alt_ctrl is not None and key in alt_pair_map:
            _build_sk_driver(key, entries, alt_mode='primary')
            _build_sk_driver(alt_pair_map[key], entries, alt_mode='alt')
        else:
            _build_sk_driver(key, entries, alt_mode=None)

    # Build Native TRANSFORM Bone Constraints (Jaw rotation, Tongue, Upper/Lower Teeth)
    # Native C++ constraints evaluate live in the viewport even with Auto Run Python Scripts off
    # and avoid same-armature scripted driver lag.
    cleaned_targets = set()
    for c in controls:
        bdrvs = c.get('bone_drivers') or []
        if not bdrvs:
            continue
        lim = float(c['lim'])
        if lim <= 1e-6:
            continue
        for bd_idx, bd in enumerate(bdrvs):
            tname = bd['target_bone']
            tpb = armature.pose.bones.get(tname)
            if tpb is None:
                continue
            if tname not in cleaned_targets:
                cleaned_targets.add(tname)
                # Remove stale CSW constraints and old scripted bone drivers from earlier builds
                for old_con in [con for con in tpb.constraints if con.name.startswith("CSW_Mouth_")]:
                    tpb.constraints.remove(old_con)
                for prop_clean in ("location", "rotation_euler"):
                    for ax_i in range(3):
                        try:
                            tpb.driver_remove(prop_clean, ax_i)
                        except Exception:
                            pass
            con = tpb.constraints.new(type='TRANSFORM')
            con.name = f"CSW_Mouth_{c['name']}_{bd_idx}"
            con.target = armature
            con.subtarget = c['name']
            con.target_space = 'LOCAL'
            con.owner_space = 'LOCAL'
            con.use_motion_extrapolate = False
            con.map_from = 'LOCATION'
            map_to = bd.get('map_to', 'LOCATION')
            con.map_to = map_to
            f_ax = bd['from_axis'].lower()
            t_ax = bd['to_axis'].lower()
            setattr(con, f"map_to_{t_ax}_from", bd['from_axis'].upper())
            setattr(con, f"from_min_{f_ax}", bd['from_min'] * lim)
            setattr(con, f"from_max_{f_ax}", bd['from_max'] * lim)
            if map_to == 'ROTATION':
                try:
                    con.mix_mode_rot = 'ADD'
                except Exception:
                    pass
                setattr(con, f"to_min_{t_ax}_rot", bd['to_min'])
                setattr(con, f"to_max_{t_ax}_rot", bd['to_max'])
            else:
                try:
                    con.mix_mode = 'ADD'
                except Exception:
                    pass
                setattr(con, f"to_min_{t_ax}", bd['to_min'])
                setattr(con, f"to_max_{t_ax}", bd['to_max'])

    # Hide stick facial bones, extra bones, tweak collections, FK collections, Fingers (Detail), and Face-Root
    hidden_colls = [
        "DEF", "ORG", "MCH", "Face", "Face (Secondary)", "Face (Primary)", "Face (Tweaks)", "Face Bones", "Face_Bones",
        "Extra Bones", "Extra_Bones", "Extra",
        "Torso (Tweak)", "Arm.L (Tweak)", "Arm.R (Tweak)", "Leg.L (Tweak)", "Leg.R (Tweak)",
        "Arm.L (FK)", "Arm.R (FK)", "Leg.L (FK)", "Leg.R (FK)",
        "Fingers (Detail)"
    ]
    for cn in hidden_colls:
        c = armature.data.collections.get(cn)
        if c:
            try:
                c.is_visible = False
            except Exception:
                pass

    palms_coll = armature.data.collections.get("Palms")
    if palms_coll:
        palms_coll.is_visible = True

    # Create visible "Face" collection for eye/face control bones
    facerig_coll = armature.data.collections.get("Face") or armature.data.collections.get("Facerig") or armature.data.collections.new("Face")
    facerig_coll.is_visible = True

    eye_ctrl_bone_names = ["Eye-Track-Master", "Eye-Track.L", "Eye-Track.R"]
    for bname in eye_ctrl_bone_names:
        if bname in armature.data.bones:
            b = armature.data.bones[bname]
            try:
                facerig_coll.assign(b)
                b.hide = False
            except Exception:
                pass

    # Hide helper tracking bones (+EyeBone L/R A01.001)
    for bname in ["+EyeBone L A01.001", "+EyeBone R A01.001"]:
        if bname in armature.data.bones:
            try:
                armature.data.bones[bname].hide = True
            except Exception:
                pass

    face_bones_coll = armature.data.collections.get("Face Bones") or armature.data.collections.new("Face Bones")
    face_bones_coll.is_visible = False

    extra_bones_coll = armature.data.collections.get("Extra Bones") or armature.data.collections.new("Extra Bones")
    extra_bones_coll.is_visible = False

    face_keywords = [
        "joint_", "brow", "eye", "eyelid", "cheek", "nose", 
        "mouth", "lip", "jaw", "teeth", "tongue", "skn", "face-root"
    ]
    main_ctrls = ["root", "torso", "hips", "chest", "neck", "head"]

    for bone in armature.data.bones:
        b_name = bone.name
        b_low = b_name.lower()
        if b_name.startswith("CTRL-") or b_name.startswith("LABEL-") or b_name in ("FacePanel-Root", "FacePanel-Board") or b_name in main_ctrls or b_name in eye_ctrl_bone_names:
            continue

        is_face_bone = any(kw in b_low for kw in face_keywords)
        target_coll = face_bones_coll if is_face_bone else extra_bones_coll

        if is_face_bone or b_low.startswith("def-") or b_low.startswith("org-") or b_low.startswith("mch-") or len(bone.collections) == 0:
            try:
                target_coll.assign(bone)
            except Exception:
                pass
            for c in list(bone.collections):
                if c != target_coll and c != facerig_coll and c.name not in hidden_colls:
                    try:
                        c.unassign(bone)
                    except Exception:
                        pass
            bone.hide = True

    # Set up dynamic Y location drivers for eye bones driven by eye shape key activation (up to -0.0040 max offset)
    setup_dynamic_eye_y_drivers(mesh_obj, armature, max_offset=-0.0040)

    print("HSR Face rig build complete.")


def setup_dynamic_eye_y_drivers(mesh_obj, armature, max_offset=-0.0040):
    """
    Drives eye.L and eye.R Y location backwards up to max_offset (-0.0040)
    proportionally when eye expression/close shape keys are activated by the facial rig.
    Replaces static fixed eye location offset hack.
    """
    candidate_eye_L = ["eye.L", "DEF-eye.L", "+EyeBone L A01", "+EyeBone L A02", "EYE_L", "Eye_L"]
    candidate_eye_R = ["eye.R", "DEF-eye.R", "+EyeBone R A01", "+EyeBone R A02", "EYE_R", "Eye_R"]

    eye_L_pbone = next((armature.pose.bones.get(b) for b in candidate_eye_L if armature.pose.bones.get(b)), None)
    eye_R_pbone = next((armature.pose.bones.get(b) for b in candidate_eye_R if armature.pose.bones.get(b)), None)

    # Reset any static pose location offsets
    if eye_L_pbone:
        eye_L_pbone.location = (0.0, 0.0, 0.0)
    if eye_R_pbone:
        eye_R_pbone.location = (0.0, 0.0, 0.0)

    if not mesh_obj or not mesh_obj.data or not mesh_obj.data.shape_keys:
        return

    keyblock = mesh_obj.data.shape_keys.key_blocks
    sk_id = mesh_obj.data.shape_keys

    eye_sk_L = []
    eye_sk_R = []

    for k_name in keyblock.keys():
        kl = k_name.lower()
        if "default" in kl or kl == "basis":
            continue
        # Only select eye shape keys (excluding brow/mouth)
        if any(kw in kl for kw in ["eye", "wink"]) and not any(ex in kl for ex in ["brow", "mouth"]):
            is_r_only = kl.endswith("_r") or kl.endswith(".r") or kl.endswith("right") or "_r_" in kl
            is_l_only = kl.endswith("_l") or kl.endswith(".l") or kl.endswith("left") or "_l_" in kl

            if not is_r_only:
                eye_sk_L.append(k_name)
            if not is_l_only:
                eye_sk_R.append(k_name)

    def attach_driver(pbone, sk_list):
        if not pbone or not sk_list:
            return
        try:
            pbone.driver_remove("location", 1)
        except Exception:
            pass

        driver_obj = pbone.driver_add("location", 1)
        drv = driver_obj.driver
        drv.type = 'SCRIPTED'

        var_names = []
        for i, sk_name in enumerate(sk_list):
            vn = f"v{i}"
            var = drv.variables.new()
            var.name = vn
            var.type = 'SINGLE_PROP'
            tgt = var.targets[0]
            try:
                tgt.id_type = 'KEY'
            except Exception:
                pass
            tgt.id = sk_id
            tgt.data_path = f'key_blocks["{sk_name}"].value'
            var_names.append(vn)

        if len(var_names) == 1:
            drv.expression = f"{max_offset!r} * max(0.0, min(1.0, {var_names[0]}))"
        else:
            terms_str = ", ".join(var_names)
            drv.expression = f"{max_offset!r} * max(0.0, min(1.0, max({terms_str})))"

    if eye_L_pbone:
        attach_driver(eye_L_pbone, eye_sk_L)
    if eye_R_pbone:
        attach_driver(eye_R_pbone, eye_sk_R)


def _find_hsr_face_mesh(armature=None):
    def _is_hsr_face(obj):
        if obj.type != 'MESH' or obj.name not in bpy.context.view_layer.objects:
            return False
        if not obj.data or not obj.data.shape_keys:
            return False
        n = obj.name.lower()
        return "face" in n or any(
            k.startswith(("Mouth_", "Brow_", "Eye_"))
            for k in obj.data.shape_keys.key_blocks.keys()
        )

    def _rank_face_mesh(obj):
        sk_count = sum(
            1 for k in obj.data.shape_keys.key_blocks.keys()
            if k.startswith(("Mouth_", "Brow_", "Eye_"))
        )
        return ("face" in obj.name.lower(), sk_count)

    if armature is not None:
        # Prefer meshes directly deformed by or parented to the target armature
        arm_meshes = []
        for obj in bpy.data.objects:
            if not _is_hsr_face(obj):
                continue
            has_mod = any(m.type == 'ARMATURE' and m.object == armature for m in obj.modifiers)
            if has_mod or obj.parent == armature:
                arm_meshes.append(obj)
        if arm_meshes:
            return max(arm_meshes, key=_rank_face_mesh)

        arm_colls = set(armature.users_collection)
        coll_meshes = [
            obj for obj in bpy.data.objects
            if _is_hsr_face(obj) and (arm_colls & set(obj.users_collection))
        ]
        if coll_meshes:
            return max(coll_meshes, key=_rank_face_mesh)

    candidates = [obj for obj in bpy.data.objects if _is_hsr_face(obj)]
    if candidates:
        return max(candidates, key=_rank_face_mesh)
    return None


def hsr_face_rig_main(armature=None, faceobj=None):
    if faceobj is None:
        faceobj = _find_hsr_face_mesh(armature=armature)

    if faceobj is None:
        print("HSR Face Rig: No face mesh found.")
        return 0
    if faceobj.data.shape_keys is None:
        print("HSR Face Rig: Face mesh has no shape keys.")
        return 0

    from setup_wizard.utils.hsr_expression_reference import rebase_baked_expressions
    rebased = rebase_baked_expressions(faceobj)
    if rebased:
        print(f'HSR Face Rig: restored neutral references for {rebased} baked expressions.')

    keyblock = faceobj.data.shape_keys.key_blocks
    resolved_armature, head_name = find_armature_and_head(faceobj)
    if armature is None:
        armature = resolved_armature
    fwd, right, up, face_size = face_frame(faceobj)

    if CLEAN_REBUILD:
        purge_previous(armature)

    wgt_coll = get_widget_collection()
    controls = plan_hsr_controls(faceobj, fwd, right, up, face_size, keyblock, wgt_coll=wgt_coll, unique_tag=armature.name, armature=armature)

    if not controls:
        print("HSR Face Rig: No drivable shape keys found.")
        return 0

    setup_hsr_face_rig(faceobj, controls, armature, head_name, fwd, up, face_size, keyblock)

    finalize_widget_collection(wgt_coll)

    print(f"\nHSR Face Rig complete: {len(controls)} controls built on '{armature.name}'.\n")
    return len(controls)


class HSR_OT_CreateShapekeyPanel(bpy.types.Operator):
    """Creates or rebuilds the 3D facial shapekey control panel for an HSR character"""
    bl_idname = "honkai_star_rail.create_shapekey_panel"
    bl_label = "Create Shapekey Panel"
    bl_description = "Creates or rebuilds the 3D facial shapekey control panel for the selected HSR character"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
        armature = find_target_armature(context)
        faceobj = None
        active = context.active_object
        if active and active.type == 'MESH' and active.data and active.data.shape_keys:
            if "face" in active.name.lower():
                faceobj = active
                if armature is None:
                    for m in active.modifiers:
                        if m.type == 'ARMATURE' and m.object:
                            armature = m.object
                            break

        try:
            count = hsr_face_rig_main(armature=armature, faceobj=faceobj)
        except Exception as ex:
            self.report({'ERROR'}, f"Failed to create HSR Shapekey Panel: {ex}")
            return {'CANCELLED'}

        if not count:
            self.report({'WARNING'}, "No HSR face mesh with drivable shape keys found.")
            return {'CANCELLED'}

        self.report({'INFO'}, f"Created HSR Shapekey Panel ({count} controls).")
        return {'FINISHED'}
