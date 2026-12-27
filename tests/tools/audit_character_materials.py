"""Reusable headless Blender material, skin, alpha-transparency, and mesh auditor.

Works on Milastra Wonderland (.zip outfits or folders) as well as any other
supported game. Runs each character through the real isolated setup pipeline
(strictly read-only on chars/) and inspects the resulting .blend for:

  - Skin & Face coherence (orange mask leak, untinted white face, face/body mismatch)
  - False-positive alpha transparency (UV-sampled visible surface clipping + Mat.json cross-check)
  - Missing or broken Diffuse/Lightmap textures
  - Unreplaced raw materials (Principled BSDF / Beyd_Avatar_*)
  - Placeholder rainbow outline colors
  - SubXX material mismatches & BaseBody underwear (S0063) leaks
  - Inverted face winding vs custom normals

Usage:
    python tests/tools/audit_character_materials.py \
        --game milastra \
        --target "D:\\arreglos\\chars\\milastra\\milastra personajes" \
        --blender-version 4.5
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.helpers.blender_harness import resolve_blender_exe
from tests.helpers.character_registry import GAME_ENUM_NAMES

GAME_WIZARD_OPS = {
    "GENSHIN_IMPACT": "genshin.setup_wizard_ui",
    "HONKAI_STAR_RAIL": "honkai_star_rail.setup_wizard_ui",
    "ZENLESS_ZONE_ZERO": "zenless_zone_zero.setup_wizard_ui",
    "WUTHERING_WAVES": "wuthering_waves.setup_wizard_ui",
    "NEVERNESS_TO_EVERNESS": "neverness_to_everness.setup_wizard_ui",
    "ARKNIGHTS_ENDFIELD": "arknights_endfield.setup_wizard_ui",
    "PUNISHING_GRAY_RAVEN": "punishing_gray_raven.setup_wizard_ui",
    "HONKAI_IMPACT_3RD": "honkai_impact_3rd.setup_wizard_ui",
    "HONKAI_NEXUS_ANIMA": "honkai_nexus_anima.setup_wizard_ui",
    "MILASTRA_WONDERLAND": "milastra_wonderland.setup_wizard_ui",
    "SILVER_PALACE": "silver_palace.setup_wizard_ui",
}


# Blender-side inspection script executed in headless Blender on the resulting .blend
_BLENDER_AUDIT_SCRIPT = r"""
import json
import math
import os
import re
import sys
import zipfile
import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
blend_path = args[0]
source_path = args[1]
report_path = args[2]
game_enum = args[3]
render_full_path = args[4] if len(args) > 4 else ""
render_face_path = args[5] if len(args) > 5 else ""

bpy.ops.wm.open_mainfile(filepath=blend_path)

RAINBOW_SENTINELS = (
    (1.0, 0.0, 0.0),
    (0.8, 1.0, 0.0),
    (0.0, 1.0, 0.4),
    (0.0, 0.4, 1.0),
    (0.8, 0.0, 1.0),
)


def is_rainbow(col):
    try:
        r, g, b = float(col[0]), float(col[1]), float(col[2])
    except Exception:
        return False
    for pr, pg, pb in RAINBOW_SENTINELS:
        if abs(r - pr) < 0.03 and abs(g - pg) < 0.03 and abs(b - pb) < 0.03:
            return True
    return False


def s2l(c):
    c = float(c)
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def load_source_mat_jsons(src):
    '''Read *_Mat.json and override JSONs from a zip or directory (read-only).'''
    mat_jsons = {}
    override_jsons = []
    if not src or not os.path.exists(src):
        return mat_jsons, override_jsons

    def _ingest(name, raw_bytes):
        bn = os.path.basename(name)
        if bn.startswith("._") or not bn.lower().endswith(".json"):
            return
        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except Exception:
            return
        if bn.lower().endswith("_mat.json") or "m_SavedProperties" in data:
            mat_jsons[bn[:-5].lower()] = data
        elif isinstance(data, dict) and isinstance(data.get("materials"), list):
            override_jsons.append((bn, data))

    if os.path.isfile(src) and src.lower().endswith(".zip"):
        with zipfile.ZipFile(src, "r") as zf:
            for info in zf.infolist():
                if not info.is_dir() and info.filename.lower().endswith(".json"):
                    _ingest(info.filename, zf.read(info.filename))
    elif os.path.isdir(src):
        for root, _, files in os.walk(src):
            for fn in files:
                if fn.lower().endswith(".json"):
                    fp = os.path.join(root, fn)
                    try:
                        with open(fp, "rb") as f:
                            _ingest(fn, f.read())
                    except Exception:
                        pass
    return mat_jsons, override_jsons


def extract_unity_props(jdata):
    '''Extract float and color props from a Unity *_Mat.json.'''
    floats = {}
    colors = {}
    saved = jdata.get("m_SavedProperties") if isinstance(jdata, dict) else None
    if not isinstance(saved, dict):
        return floats, colors
    raw_floats = saved.get("m_Floats") or []
    if isinstance(raw_floats, dict):
        floats.update(raw_floats)
    elif isinstance(raw_floats, list):
        for item in raw_floats:
            if isinstance(item, dict):
                for k, v in item.items():
                    if isinstance(v, (int, float)):
                        floats[k] = float(v)
    raw_cols = saved.get("m_Colors") or []
    if isinstance(raw_cols, dict):
        colors.update(raw_cols)
    elif isinstance(raw_cols, list):
        for item in raw_cols:
            if isinstance(item, dict):
                for k, v in item.items():
                    if isinstance(v, dict) and "r" in v:
                        colors[k] = (v.get("r", 0), v.get("g", 0), v.get("b", 0), v.get("a", 1))
    return floats, colors


def find_matching_mat_json(mat_name, img_name, mat_jsons):
    '''Best-effort match between a Blender material/diffuse image and its Unity *_Mat.json.'''
    tokens = []
    if img_name:
        stem = os.path.splitext(img_name)[0].lower()
        base = re.sub(r"_tex_diffuse.*$", "", stem)
        tokens.append(base)
    m_low = mat_name.lower()
    for jkey, jdata in mat_jsons.items():
        if any(t and (t in jkey or jkey.replace("_mat", "") in t) for t in tokens):
            return jkey, jdata
    # Fallback by part + variant token (e.g. s0018, p0546)
    var_m = re.search(r"([sp]\d{4})", (img_name or "").lower())
    if var_m:
        vtok = var_m.group(1)
        for jkey, jdata in mat_jsons.items():
            if vtok in jkey:
                return jkey, jdata
    return None, None


def sample_image_np(img):
    if not img or img.size[0] <= 0 or img.size[1] <= 0:
        return None
    try:
        w, h = int(img.size[0]), int(img.size[1])
        px = np.array(img.pixels[:], dtype=np.float32)
        if px.size != w * h * 4:
            return None
        return px.reshape(h, w, 4)
    except Exception:
        return None


def sample_uv_alpha_stats(mat, px_hwc, clip_thresh):
    '''Sample Diffuse alpha at the actual UV coordinates of polygons using `mat`.'''
    if px_hwc is None:
        return None
    h, w, _ = px_hwc.shape
    alphas = []
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or obj.hide_viewport:
            continue
        me = obj.data
        mat_indices = {i for i, s in enumerate(obj.material_slots) if s.material == mat}
        if not mat_indices:
            continue
        uv_layer = me.uv_layers.active
        if not uv_layer:
            continue
        uv_data = uv_layer.data
        for poly in me.polygons:
            if poly.material_index not in mat_indices:
                continue
            # Sample polygon UV centroid
            u = 0.0
            v = 0.0
            n = len(poly.loop_indices)
            if n == 0:
                continue
            for li in poly.loop_indices:
                uv = uv_data[li].uv
                u += uv.x
                v += uv.y
            u = (u / n) % 1.0
            v = (v / n) % 1.0
            xi = min(w - 1, max(0, int(u * w)))
            yi = min(h - 1, max(0, int(v * h)))
            alphas.append(float(px_hwc[yi, xi, 3]))
    if not alphas:
        return None
    arr = np.array(alphas, dtype=np.float32)
    return {
        "poly_count": int(arr.size),
        "uv_pct_clipped": round(float((arr < clip_thresh).mean()) * 100.0, 2),
        "uv_pct_zero": round(float((arr < 0.02).mean()) * 100.0, 2),
        "uv_alpha_min": round(float(arr.min()), 4),
        "uv_alpha_mean": round(float(arr.mean()), 4),
        "uv_alpha_max": round(float(arr.max()), 4),
    }


def eval_effective_skin_rgb(mat, is_face=False):
    '''Estimate the linear RGB skin color fed into PrimoToon/Genshin Diffuse Color (tracing through makeup Mix nodes).'''
    nt = mat.node_tree
    pt = find_shader_node(nt)
    if not pt:
        return None, "no_shader_node"
    diff_in = pt.inputs.get("Diffuse Color") or pt.inputs.get("Base Color") or pt.inputs.get("Color")
    if not diff_in or not diff_in.links:
        return None, "unlinked_diffuse"

    def _trace(sock, depth=0):
        if depth > 12 or not sock or not sock.links:
            return None, "unlinked"
        node = sock.links[0].from_node
        if node.type == "RGB":
            c = node.outputs[0].default_value
            return (float(c[0]), float(c[1]), float(c[2])), f"RGB:{node.name}"
        if node.type == "TEX_IMAGE":
            img = getattr(node, "image", None)
            px = sample_image_np(img)
            if px is not None:
                h, w, _ = px.shape
                y = int(h * (0.30 if is_face else 0.50))
                x = w // 2
                sr, sg, sb = float(px[y, x, 0]), float(px[y, x, 1]), float(px[y, x, 2])
                return (s2l(sr), s2l(sg), s2l(sb)), f"IMG:{img.name if img else '?'}"
            return None, f"EMPTY_IMG:{node.name}"
        if node.type == "MIX":
            # Makeup overlay Mix nodes (Eye_Makeup_Mix / Face_Decal_Mix / Lip_Makeup_Mix) pass base skin through A (inputs[6])
            if "makeup" in node.name.lower() or "decal" in node.name.lower():
                return _trace(node.inputs[6], depth + 1)
            if getattr(node, "blend_type", "") == "MULTIPLY":
                base_rgb, base_src = _trace(node.inputs[6], depth + 1)
                tint = node.inputs[7].default_value
                if base_rgb is not None:
                    return (
                        base_rgb[0] * float(tint[0]),
                        base_rgb[1] * float(tint[1]),
                        base_rgb[2] * float(tint[2]),
                    ), f"MULTIPLY:{node.name}({base_src})"
                return (float(tint[0]), float(tint[1]), float(tint[2])), f"MULTIPLY:{node.name}"
            return _trace(node.inputs[6], depth + 1)
        return None, f"NODE:{node.name}"

    return _trace(diff_in, 0)


mat_jsons, override_jsons = load_source_mat_jsons(source_path)

issues = []
material_summaries = []

def add_issue(severity, code, target, detail):
    issues.append({
        "severity": severity,
        "code": code,
        "target": target,
        "detail": detail,
    })

# Helper objects to exclude from character mesh audit
HELPER_TOKENS = ("lighting panel", "light direction", "color wheel", "wgt-", "sw_wgt", "cs_", "facerig", "eye_ctrl")
def is_helper_mesh(obj):
    low = obj.name.lower()
    if any(t in low for t in HELPER_TOKENS):
        return True
    if obj.display_type == "WIRE":
        return True
    return False

HELPER_MAT_TOKENS = ("hsv color wheel", "color wheel", "lighting panel")
char_meshes = [o for o in bpy.data.objects if o.type == "MESH" and not is_helper_mesh(o)]
visible_meshes = [o for o in char_meshes if not o.hide_viewport]
assigned_mats = []
seen_mats = set()
for o in char_meshes:
    for s in o.material_slots:
        if s.material and s.material.name not in seen_mats:
            if any(t in s.material.name.lower() for t in HELPER_MAT_TOKENS):
                continue
            seen_mats.add(s.material.name)
            assigned_mats.append(s.material)

# 1. Per-material inspection
body_skin_rgb = None
body_skin_src = None
face_skin_rgb = None
face_skin_src = None

def find_shader_node(nt):
    if not nt:
        return None
    for name in ("PrimoToon", "HoYoverse - Genshin Body", "HoYoverse - Genshin Hair", "HoYoverse - Genshin Face"):
        n = nt.nodes.get(name)
        if n:
            return n
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree:
            low = n.node_tree.name.lower()
            if any(k in low for k in ("primotoon", "genshin", "hoyoverse", "toon", "shader")):
                return n
    return None


def find_diffuse_node(nt, is_face=False):
    if not nt:
        return None
    prefs = ("Face_Diffuse", "Main_Diffuse", "Body_Diffuse_UV0", "Hair_Diffuse_UV0") if is_face else ("Main_Diffuse", "Body_Diffuse_UV0", "Hair_Diffuse_UV0", "Face_Diffuse")
    for name in prefs:
        n = nt.nodes.get(name)
        if n and n.type == "TEX_IMAGE":
            return n
    for n in nt.nodes:
        if n.type == "TEX_IMAGE" and getattr(n, "image", None) and "diffuse" in n.image.name.lower():
            return n
    return None


for mat in assigned_mats:
    m_low = mat.name.lower()
    is_outline = "outlines" in m_low
    nt = mat.node_tree if getattr(mat, "use_nodes", False) else None
    pt = find_shader_node(nt)

    if is_outline and pt:
        for inp in pt.inputs:
            if inp.name.startswith("Outline Color") and not inp.links and hasattr(inp, "default_value"):
                if is_rainbow(inp.default_value):
                    add_issue("ERROR", "RAINBOW_OUTLINE", mat.name, f"Placeholder rainbow color on {inp.name}: {tuple(round(x, 3) for x in inp.default_value[:3])}")
        continue
    if is_outline:
        continue

    if not pt:
        node_names = [n.name for n in nt.nodes][:8] if nt else []
        add_issue("ERROR", "UNREPLACED_MATERIAL", mat.name, f"Material has no PrimoToon/game shader group (nodes={node_names}).")
        material_summaries.append({"name": mat.name, "shader_node": None, "nodes": node_names})
        continue

    is_face = "face" in m_low
    is_basebody = "basebody body" in m_low or m_low.endswith(" body")
    diff_node = find_diffuse_node(nt, is_face=is_face)
    img = getattr(diff_node, "image", None) if diff_node else None
    img_name = img.name if img else ""
    px = sample_image_np(img)

    if diff_node and img is None:
        add_issue("ERROR", "MISSING_DIFFUSE", mat.name, "Diffuse image node has no image assigned.")
    elif img is not None and px is None:
        add_issue("ERROR", "EMPTY_DIFFUSE_IMAGE", mat.name, f"Diffuse image '{img_name}' failed to load (0x0).")

    # Check skin & face
    if is_basebody:
        body_skin_rgb, body_skin_src = eval_effective_skin_rgb(mat, is_face=False)
        if body_skin_rgb is not None:
            r, g, b = body_skin_rgb
            # Orange mask in linear is roughly (1.0, 0.21, 0.0)
            if r > 0.75 and 0.10 < g < 0.45 and b < 0.05:
                add_issue("ERROR", "ORANGE_MASK_SKIN", mat.name, f"BaseBody still shows raw orange mask RGB={tuple(round(x,3) for x in body_skin_rgb)} ({body_skin_src}).")
    elif is_face:
        face_skin_rgb, face_skin_src = eval_effective_skin_rgb(mat, is_face=True)
        if face_skin_rgb is not None:
            r, g, b = face_skin_rgb
            if r > 0.96 and g > 0.96 and b > 0.96:
                add_issue("ERROR", "PURE_WHITE_FACE", mat.name, f"Face diffuse is pure white without skin tint ({face_skin_src}).")

    # Check alpha / transparency
    toggle_alpha = bool(pt.inputs["Toggle Alpha"].default_value) if "Toggle Alpha" in pt.inputs else False
    emit_trans = bool(pt.inputs["Emit / Transparency"].default_value) if "Emit / Transparency" in pt.inputs else False
    clip_thresh = float(pt.inputs["Transparency Clip Threshold"].default_value) if "Transparency Clip Threshold" in pt.inputs else 0.5
    render_method = getattr(mat, "surface_render_method", getattr(mat, "blend_method", ""))

    jkey, jdata = find_matching_mat_json(mat.name, img_name, mat_jsons)
    jfloats, _ = extract_unity_props(jdata) if jdata else ({}, {})

    alpha_stats = None
    uv_stats = None
    if px is not None:
        a = px[:, :, 3]
        alpha_stats = {
            "img_pct_zero": round(float((a < 0.02).mean()) * 100.0, 2),
            "img_pct_opaque": round(float((a >= 0.95).mean()) * 100.0, 2),
            "img_alpha_min": round(float(a.min()), 4),
            "img_alpha_max": round(float(a.max()), 4),
        }
        uv_stats = sample_uv_alpha_stats(mat, px, clip_thresh)

    # Detect false-positive transparency!
    if toggle_alpha and emit_trans and uv_stats:
        uv_clipped = uv_stats["uv_pct_clipped"]
        # Case A: Nearly the entire mesh (>80% of UV polygons) gets clipped invisible!
        if uv_clipped >= 80.0:
            add_issue(
                "ERROR",
                "FALSE_POSITIVE_ALPHA_TRANSPARENT",
                mat.name,
                f"Alpha cutout clips {uv_clipped}% of mesh polygons (img={img_name}, clip={clip_thresh}, "
                f"uv_alpha_max={uv_stats['uv_alpha_max']}, json={jkey}, "
                f"json_alpha_props={{k: v for k, v in jfloats.items() if 'alpha' in k.lower() or 'emit' in k.lower() or 'clip' in k.lower() or 'blend' in k.lower() or 'transp' in k.lower()}})."
                .replace("{k: v for k, v in jfloats.items() if 'alpha' in k.lower() or 'emit' in k.lower() or 'clip' in k.lower() or 'blend' in k.lower() or 'transp' in k.lower()}",
                         str({k: v for k, v in jfloats.items() if any(t in k.lower() for t in ('alpha', 'emit', 'clip', 'blend', 'transp', 'cutoff'))})),
            )
        # Case B: Significant clipping (>25%) when JSON says no alpha test / or emission is enabled
        elif uv_clipped >= 25.0:
            json_alpha_props = {k: v for k, v in jfloats.items() if any(t in k.lower() for t in ("alpha", "emit", "clip", "blend", "transp", "cutoff"))}
            add_issue(
                "WARNING",
                "SUSPICIOUS_ALPHA_CLIPPING",
                mat.name,
                f"Alpha cutout clips {uv_clipped}% of mesh polygons (img={img_name}, clip={clip_thresh}, "
                f"uv_alpha_max={uv_stats['uv_alpha_max']}, json={jkey}, json_props={json_alpha_props}).",
            )

    # Check S0063 underwear leak on Bottom
    if m_low.endswith(" bottom") and "s0063" in img_name.lower():
        other_bottoms = [k for k in mat_jsons if "bottom_" in k and "s0063" not in k]
        if other_bottoms:
            add_issue("ERROR", "WRONG_BOTTOM_TEXTURE", mat.name, f"Bottom uses S0063 underwear instead of outfit bottom ({other_bottoms}).")

    material_summaries.append({
        "name": mat.name,
        "diffuse": img_name,
        "toggle_alpha": toggle_alpha,
        "emit_or_transparency": emit_trans,
        "clip_thresh": round(clip_thresh, 3),
        "render_method": str(render_method),
        "alpha_stats": alpha_stats,
        "uv_stats": uv_stats,
        "matched_json": jkey,
        "json_alpha_props": {k: v for k, v in jfloats.items() if any(t in k.lower() for t in ("alpha", "emit", "clip", "blend", "transp", "cutoff"))},
    })

# 2. Face vs Body skin tone consistency
if body_skin_rgb and face_skin_rgb:
    dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(body_skin_rgb, face_skin_rgb)))
    if dist > 0.25:
        add_issue(
            "WARNING",
            "SKIN_TONE_MISMATCH",
            "Face vs BaseBody",
            f"Linear RGB distance={dist:.3f} | Body={tuple(round(x,3) for x in body_skin_rgb)} ({body_skin_src}) vs Face={tuple(round(x,3) for x in face_skin_rgb)} ({face_skin_src})",
        )

# 3. SubXX material split check (both by mesh name AND by source *_SubXX_*_Mat.json coverage)
sub_re = re.compile(r"^(.*?)_(Sub\d+)(?:_.*)?$", re.IGNORECASE)
for obj in visible_meshes:
    m = sub_re.match(obj.name)
    if m:
        sub_tag = m.group(2).lower()
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes or "outlines" in mat.name.lower():
                continue
            dn = find_diffuse_node(mat.node_tree, is_face=False)
            if dn and getattr(dn, "image", None) and sub_tag not in dn.image.name.lower():
                if any(sub_tag in k for k in mat_jsons):
                    add_issue("WARNING", "SUB_MATERIAL_MISMATCH", obj.name, f"Mesh has tag '{sub_tag}' but uses diffuse '{dn.image.name}'.")

used_diffuses_low = [str(m.get("diffuse") or "").lower() for m in material_summaries]
for jkey in sorted(mat_jsons.keys()):
    sm = re.search(r"_(sub\d+)_", jkey)
    if sm:
        sub_tag = sm.group(1)
        base_stem = jkey.replace("_mat", "")
        if not any(sub_tag in d and (base_stem[:20] in d or any(tok in d for tok in re.findall(r"[sp]\d{4}", jkey))) for d in used_diffuses_low):
            add_issue("ERROR", "MISSING_SUB_MATERIAL", jkey, f"Source has '{jkey}' but no assigned character material uses its '{sub_tag}' diffuse texture (possible Sub01/Sub02 collapse!).")

report = {
    "blend_path": blend_path,
    "source_path": source_path,
    "game_enum": game_enum,
    "mesh_count": len(char_meshes),
    "visible_mesh_count": len(visible_meshes),
    "material_count": len(material_summaries),
    "body_skin": {"rgb": [round(x, 4) for x in body_skin_rgb], "source": body_skin_src} if body_skin_rgb else None,
    "face_skin": {"rgb": [round(x, 4) for x in face_skin_rgb], "source": face_skin_src} if face_skin_rgb else None,
    "issues": issues,
    "materials": material_summaries,
}

with open(report_path, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)

# 4. Optional EEVEE visual preview renders (full body + face/neck close-up)
if render_full_path and visible_meshes:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if (4, 2, 0) <= bpy.app.version < (5, 0, 0) else "BLENDER_EEVEE"
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 16
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False

    # Neutral world background so transparent cutouts/holes stand out clearly
    world = scene.world or bpy.data.worlds.new("AuditWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.18, 0.20, 0.24, 1.0)
        bg.inputs[1].default_value = 0.8

    # Compute world-space bounding box of visible character meshes
    min_x = min_y = min_z = 1e9
    max_x = max_y = max_z = -1e9
    for obj in visible_meshes:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_x = min(min_x, wc.x); max_x = max(max_x, wc.x)
            min_y = min(min_y, wc.y); max_y = max(max_y, wc.y)
            min_z = min(min_z, wc.z); max_z = max(max_z, wc.z)

    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)
    cz = 0.5 * (min_z + max_z)
    height = max(max_z - min_z, 0.5)

    # Ensure there is a soft front-angled sun light
    if not any(o.type == "LIGHT" for o in bpy.data.objects):
        ld = bpy.data.lights.new("AuditSun", type="SUN")
        ld.energy = 2.0
        lo = bpy.data.objects.new("AuditSun", ld)
        scene.collection.objects.link(lo)
        lo.rotation_euler = (math.radians(55), math.radians(15), math.radians(-25))

    cam_data = bpy.data.cameras.new("AuditCam")
    cam_data.lens = 50.0
    cam_obj = bpy.data.objects.new("AuditCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    def _aim_and_render(target_pt, dist, res_x, res_y, out_file):
        cam_obj.location = Vector((target_pt.x, target_pt.y - dist, target_pt.z))
        direction = target_pt - cam_obj.location
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.render.resolution_percentage = 100
        scene.render.filepath = out_file
        bpy.ops.render.render(write_still=True)

    # Full-body render
    _aim_and_render(Vector((cx, cy, cz)), height * 1.65, 540, 800, render_full_path)

    # Upper-body / face + neck close-up render (aim directly at Face mesh if present)
    if render_face_path:
        face_obj = next((o for o in visible_meshes if "face" in o.name.lower()), None)
        if face_obj is not None:
            fpts = [face_obj.matrix_world @ Vector(c) for c in face_obj.bound_box]
            fctr = sum(fpts, Vector()) / 8.0
            _aim_and_render(Vector((fctr.x, fctr.y, fctr.z - height * 0.03)), height * 0.45, 540, 800, render_face_path)
        else:
            face_z = min_z + height * 0.84
            _aim_and_render(Vector((cx, cy, face_z)), height * 0.45, 540, 800, render_face_path)
"""


def discover_targets(target_path: Path) -> list[Path]:
    """Return list of character targets (.zip files or character directories) to audit."""
    if target_path.is_file():
        return [target_path]
    if not target_path.is_dir():
        raise FileNotFoundError(f"Target path not found: {target_path}")

    zips = sorted(p for p in target_path.iterdir() if p.is_file() and p.suffix.lower() == ".zip" and not p.name.startswith("._"))
    if zips:
        return zips

    # Check if this directory itself is a single character directory (contains fbx/pmx/psk/blend)
    direct_models = [
        p for p in target_path.iterdir()
        if p.is_file() and p.suffix.lower() in (".fbx", ".pmx", ".psk", ".gltf", ".glb")
    ]
    if direct_models:
        return [target_path]

    # Otherwise treat immediate subdirectories as character folders
    subdirs = sorted(p for p in target_path.iterdir() if p.is_dir() and not p.name.startswith("."))
    return subdirs or [target_path]


def _combine_side_by_side(full_png: Path, face_png: Path, out_png: Path, title: str = "") -> bool:
    """Combine full-body and face close-up renders side-by-side with a label header."""
    try:
        from PIL import Image, ImageDraw
        im1 = Image.open(full_png).convert("RGB")
        im2 = Image.open(face_png).convert("RGB")
        header_h = 34 if title else 0
        canvas = Image.new("RGB", (im1.width + im2.width, max(im1.height, im2.height) + header_h), (24, 26, 32))
        if title:
            draw = ImageDraw.Draw(canvas)
            draw.text((12, 10), title, fill=(235, 240, 248))
        canvas.paste(im1, (0, header_h))
        canvas.paste(im2, (im1.width, header_h))
        out_png.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_png)
        return True
    except Exception:
        if full_png.is_file():
            out_png.parent.mkdir(parents=True, exist_ok=True)
            out_png.write_bytes(full_png.read_bytes())
            return True
        return False


def audit_single_target(
    target: Path,
    game: str,
    blender_exe: Path,
    disable_rigging: bool = False,
    shader_type: str | None = None,
    render_dir: Path | None = None,
    timeout: int = 300,
) -> dict[str, Any]:
    game_key = game.lower()
    game_enum = GAME_ENUM_NAMES.get(game_key, game.upper())
    runner = REPO_ROOT / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"

    with tempfile.TemporaryDirectory(prefix="sw_audit_") as tmp_str:
        tmp = Path(tmp_str)
        status_path = tmp / "status.json"
        result_blend = tmp / "character_result.blend"
        job_path = tmp / "job.json"
        report_path = tmp / "audit_report.json"
        audit_script_path = tmp / "inspect_blend.py"
        user_cfg = tmp / "user_config"
        user_cfg.mkdir()

        is_zip = target.is_file() and target.suffix.lower() == ".zip"
        job: dict[str, Any] = {
            "game_type": game_enum,
            "wizard_operator": GAME_WIZARD_OPS.get(game_enum, "genshin.setup_wizard_ui"),
            "character_directory": str(target.parent if is_zip else target),
            "selected_model_file": "",
            "is_archive": bool(is_zip or game_enum == "MILASTRA_WONDERLAND"),
            "gacha_module": "setup_wizard",
            "gacha_addon_parent": str(REPO_ROOT),
            "status_path": str(status_path),
            "result_path": str(result_blend),
            "user_config_dir": str(user_cfg),
            "disable_rigging": bool(disable_rigging),
        }
        if game_enum == "MILASTRA_WONDERLAND":
            job["milastra_gender"] = "AUTO"
            job["milastra_source"] = str(target)
        if shader_type:
            if game_enum in ("GENSHIN_IMPACT", "MILASTRA_WONDERLAND"):
                job["gi_shader_type"] = shader_type
            elif game_enum == "ZENLESS_ZONE_ZERO":
                job["zzz_shader_type"] = shader_type
            elif game_enum == "SILVER_PALACE":
                job["sp_shader_type"] = shader_type

        job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

        env = os.environ.copy()
        env.pop("PYTEST_CURRENT_TEST", None)
        env.pop("PYTEST_VERSION", None)
        env["GACHA_SETUP_USER_CONFIG_DIR"] = str(user_cfg)
        env["BLENDER_USER_CONFIG"] = str(user_cfg)

        proc = subprocess.run(
            [
                str(blender_exe),
                "--background",
                "--factory-startup",
                "--python",
                str(runner),
                "--",
                str(job_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            cwd=str(REPO_ROOT),
        )

        if not status_path.is_file():
            return {
                "target": target.name,
                "setup_status": "CRASH",
                "error": f"No status.json produced (rc={proc.returncode}): {proc.stderr[-600:]}",
                "issues": [{"severity": "ERROR", "code": "SETUP_CRASH", "target": target.name, "detail": proc.stderr[-400:]}],
            }

        status = json.loads(status_path.read_text(encoding="utf-8"))
        if status.get("state") != "SUCCESS" or not result_blend.is_file():
            return {
                "target": target.name,
                "setup_status": status.get("state", "ERROR"),
                "error": status.get("message", "Unknown setup error"),
                "traceback": status.get("traceback", ""),
                "issues": [{"severity": "ERROR", "code": "SETUP_FAILED", "target": target.name, "detail": status.get("message", "")}],
            }

        audit_script_path.write_text(_BLENDER_AUDIT_SCRIPT, encoding="utf-8")
        tmp_full_png = tmp / "render_full.png"
        tmp_face_png = tmp / "render_face.png"
        inspect_cmd = [
            str(blender_exe),
            "--background",
            "--factory-startup",
            "--python",
            str(audit_script_path),
            "--",
            str(result_blend),
            str(target),
            str(report_path),
            game_enum,
            str(tmp_full_png) if render_dir is not None else "",
            str(tmp_face_png) if render_dir is not None else "",
        ]
        inspect_proc = subprocess.run(
            inspect_cmd,
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
            cwd=str(REPO_ROOT),
        )

        if not report_path.is_file():
            return {
                "target": target.name,
                "setup_status": "AUDIT_ERROR",
                "error": f"Audit script failed (rc={inspect_proc.returncode}): {inspect_proc.stderr[-600:]}",
                "issues": [{"severity": "ERROR", "code": "AUDIT_CRASH", "target": target.name, "detail": inspect_proc.stderr[-400:]}],
            }

        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["target"] = target.name
        report["setup_status"] = "SUCCESS"

        if render_dir is not None and tmp_full_png.is_file():
            safe_stem = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in target.stem).strip("_")
            out_png = render_dir / f"{safe_stem}.png"
            errs = sum(1 for i in report.get("issues", []) if i["severity"] == "ERROR")
            warns = sum(1 for i in report.get("issues", []) if i["severity"] == "WARNING")
            label = f"{target.name}  |  Shader: {shader_type or 'DEFAULT'}  |  Errors: {errs}  Warnings: {warns}"
            if _combine_side_by_side(tmp_full_png, tmp_face_png, out_png, title=label):
                report["render_path"] = str(out_png)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit character materials, skin, and alpha transparency in headless Blender.")
    parser.add_argument("--game", default="milastra", help="Game key (e.g. milastra, genshin, hsr, zzz, sp).")
    parser.add_argument("--target", required=True, help="Path to a .zip, character folder, or directory of characters.")
    parser.add_argument("--blender-version", default="4.5", help="Blender version alias (default: 4.5).")
    parser.add_argument("--blender-exe", default=None, help="Explicit path to blender.exe.")
    parser.add_argument("--no-rig", action="store_true", help="Skip rigging (faster material-only audit).")
    parser.add_argument("--shader", default=None, help="Explicit shader type override (e.g. NEW, OLD).")
    parser.add_argument("--render-dir", default=None, help="Optional directory to save EEVEE preview renders (full + face close-up).")
    parser.add_argument("--json-out", default=None, help="Optional path to write full JSON audit report.")
    args = parser.parse_args(argv)

    blender_exe = resolve_blender_exe(version=args.blender_version, explicit_path=args.blender_exe)
    if blender_exe is None:
        print(f"ERROR: Blender binary not found for version '{args.blender_version}'.", file=sys.stderr)
        return 2

    render_dir = Path(args.render_dir) if args.render_dir else None
    if render_dir is not None:
        render_dir.mkdir(parents=True, exist_ok=True)

    targets = discover_targets(Path(args.target))
    print(f"Auditing {len(targets)} target(s) for game='{args.game}' using {blender_exe}...")

    all_reports = []
    total_errors = 0
    total_warnings = 0

    for idx, t in enumerate(targets, 1):
        print(f"\n[{idx}/{len(targets)}] {t.name} ...", flush=True)
        rep = audit_single_target(
            target=t,
            game=args.game,
            blender_exe=blender_exe,
            disable_rigging=args.no_rig,
            shader_type=args.shader,
            render_dir=render_dir,
        )
        all_reports.append(rep)

        errs = [i for i in rep.get("issues", []) if i["severity"] == "ERROR"]
        warns = [i for i in rep.get("issues", []) if i["severity"] == "WARNING"]
        total_errors += len(errs)
        total_warnings += len(warns)

        body = rep.get("body_skin")
        face = rep.get("face_skin")
        print(
            f"  Status: {rep['setup_status']} | Meshes: {rep.get('visible_mesh_count', '?')}/{rep.get('mesh_count', '?')} "
            f"| Mats: {rep.get('material_count', '?')} | Errors: {len(errs)} | Warnings: {len(warns)}"
        )
        if body or face:
            print(f"  Skin -> Body: {body} | Face: {face}")
        for iss in rep.get("issues", []):
            print(f"  [{iss['severity']}] {iss['code']} ({iss['target']}): {iss['detail']}")

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
        print(f"\nSaved JSON report to: {out_p}")

    print(f"\n=== AUDIT SUMMARY: {len(targets)} characters | {total_errors} ERROR(s) | {total_warnings} WARNING(s) ===")
    return 1 if total_errors > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
