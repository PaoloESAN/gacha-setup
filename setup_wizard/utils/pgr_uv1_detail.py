"""PGR AssetStudio LayerElementNormalMapUV (UV1) restoration and _DetailMap blending.

AssetStudio exports secondary UV maps (UV1) in PGR FBX files under a non-standard
``LayerElementNormalMapUV`` element that Blender's built-in FBX importer ignores.
Materials like Kurumi's ``Hair01`` (``_DetailMap = R3KurumiMd010011HairUV``) and
``Down`` (``_DetailMap = R3KurumiMd010011DownUV``) store back-of-head / skirt
diffuse regions on that UV1 layer.
"""

from __future__ import annotations

import json
import os
import re

import bpy


def restore_pgr_normalmap_uv1(fbx_path: str, imported_objects=None) -> int:
    """Restore ``LayerElementNormalMapUV`` (UV1) from a PGR FBX onto imported meshes."""
    if not fbx_path or not os.path.isfile(fbx_path) or not fbx_path.lower().endswith(".fbx"):
        return 0
    try:
        from io_scene_fbx import parse_fbx
    except Exception:
        return 0

    try:
        root, _ = parse_fbx.parse(fbx_path)
    except Exception as exc:
        print(f"[PGR UV1] Could not parse FBX '{fbx_path}': {exc}")
        return 0

    objs_elem = next((e for e in root.elems if e.id == b"Objects"), None)
    if objs_elem is None:
        return 0

    candidates = [
        o for o in (imported_objects if imported_objects is not None else bpy.data.objects)
        if o is not None and o.type == "MESH" and o.data is not None
    ]
    if not candidates:
        return 0

    restored = 0
    for elem in objs_elem.elems:
        if elem.id != b"Geometry" or len(elem.props) < 2:
            continue
        nm_uv = next((c for c in elem.elems if c.id == b"LayerElementNormalMapUV"), None)
        if nm_uv is None:
            continue
        uv_arr = next((c.props[0] for c in nm_uv.elems if c.id == b"UV" and c.props), None)
        if not uv_arr:
            continue

        gname = elem.props[1].decode("utf-8", errors="ignore").split("\x00")[0]
        n_pairs = len(uv_arr) // 2

        # Match imported mesh by exact name or Blender .001 suffix + vertex count
        target_obj = next(
            (
                o for o in candidates
                if (o.name == gname or re.sub(r"\.\d+$", "", o.name) == gname)
                and len(o.data.vertices) == n_pairs
            ),
            None,
        )
        if target_obj is None:
            continue

        mesh = target_obj.data
        uv_layer = mesh.uv_layers.get("UV1") or mesh.uv_layers.new(name="UV1")
        uv_data = uv_layer.data
        loops = mesh.loops
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                vi = loops[li].vertex_index
                uv_data[li].uv = (uv_arr[vi * 2], uv_arr[vi * 2 + 1])
        mesh["_pgr_has_real_uv1"] = True
        restored += 1

    if restored:
        print(f"[PGR UV1] Restored real UV1 (LayerElementNormalMapUV) on {restored} mesh(es).")
    return restored


def _index_pgr_detail_maps(directory: str):
    """Return (main_to_detail_stem_map, stem_to_image_path_map) from a PGR folder."""
    main_to_detail = {}
    img_by_stem = {}
    if not directory or not os.path.isdir(directory):
        return main_to_detail, img_by_stem

    for root, _, files in os.walk(directory):
        if "__MACOSX" in root:
            continue
        for fname in files:
            low = fname.lower()
            fpath = os.path.join(root, fname)
            stem = os.path.splitext(fname)[0].lower()
            if low.endswith((".png", ".tga", ".dds", ".jpg", ".jpeg")):
                img_by_stem.setdefault(stem, fpath)
            elif low.endswith(".json"):
                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        data = json.load(f)
                except Exception:
                    continue
                if not isinstance(data, dict):
                    continue
                tex_envs = (data.get("m_SavedProperties") or {}).get("m_TexEnvs") or {}
                if not isinstance(tex_envs, dict):
                    continue
                det = (tex_envs.get("_DetailMap") or {}).get("m_Texture") or {}
                det_name = (det.get("Name") or "").strip()
                if not det_name or det.get("IsNull", False):
                    continue
                main_t = (tex_envs.get("_MainTex") or {}).get("m_Texture") or {}
                main_name = (main_t.get("Name") or "").strip()
                mat_name = (data.get("m_Name") or data.get("Name") or os.path.splitext(fname)[0]).strip()
                if main_name:
                    main_to_detail[main_name.lower()] = det_name.lower()
                if mat_name:
                    main_to_detail[mat_name.lower()] = det_name.lower()

    return main_to_detail, img_by_stem


def _mesh_has_distinct_uv1(mesh) -> bool:
    if mesh.get("_pgr_has_real_uv1"):
        return True
    uv0 = mesh.uv_layers.get("UV0")
    uv1 = mesh.uv_layers.get("UV1")
    if not uv0 or not uv1:
        return False
    d0, d1 = uv0.data, uv1.data
    n = min(len(d0), len(d1), 500)
    for i in range(n):
        if abs(d0[i].uv.x - d1[i].uv.x) + abs(d0[i].uv.y - d1[i].uv.y) > 1e-4:
            return True
    return False


def apply_pgr_uv1_detail_maps(directory: str) -> int:
    """Blend PGR ``_DetailMap`` (``*UV.png``) on ``UV1`` into PGR materials whose mesh has real UV1."""
    main_to_detail, img_by_stem = _index_pgr_detail_maps(directory)
    if not img_by_stem:
        return 0

    applied = 0
    processed_mats = set()

    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or not _mesh_has_distinct_uv1(obj.data):
            continue
        for mat in obj.data.materials:
            if not mat or mat in processed_mats or not mat.use_nodes or not mat.node_tree:
                continue
            processed_mats.add(mat)

            nt = mat.node_tree
            if nt.nodes.get("PGR_UV1_DetailMix") is not None:
                continue
            diff_node = nt.nodes.get("Body_Diffuse_UV0")
            if diff_node is None or diff_node.type != "TEX_IMAGE" or not diff_node.image:
                continue

            diff_stem = re.sub(r"\.\d+$", "", os.path.splitext(diff_node.image.name)[0]).lower()
            det_stem = main_to_detail.get(diff_stem)
            if not det_stem:
                # Fallback: <stem>UV or <stem without trailing digits>UV (e.g. Hair01 -> HairUV)
                cand1 = f"{diff_stem}uv"
                cand2 = f"{re.sub(r'\d+$', '', diff_stem)}uv"
                if cand1 in img_by_stem:
                    det_stem = cand1
                elif cand2 in img_by_stem:
                    det_stem = cand2
            if not det_stem or det_stem not in img_by_stem:
                continue

            det_path = img_by_stem[det_stem]
            try:
                det_img = bpy.data.images.load(det_path, check_existing=True)
                det_img.alpha_mode = "CHANNEL_PACKED"
            except Exception as exc:
                print(f"[PGR UV1] Could not load detail image '{det_path}': {exc}")
                continue

            uv_node = nt.nodes.new("ShaderNodeUVMap")
            uv_node.name = "PGR_UV1_Map"
            uv_node.uv_map = "UV1"
            uv_node.location = (diff_node.location.x - 420, diff_node.location.y - 300)

            det_node = nt.nodes.new("ShaderNodeTexImage")
            det_node.name = "PGR_UV1_DetailTex"
            det_node.image = det_img
            det_node.location = (diff_node.location.x - 200, diff_node.location.y - 300)
            nt.links.new(uv_node.outputs["UV"], det_node.inputs["Vector"])

            bw_node = nt.nodes.new("ShaderNodeRGBToBW")
            bw_node.name = "PGR_UV1_MaskBW"
            bw_node.location = (diff_node.location.x + 80, diff_node.location.y - 240)
            nt.links.new(det_node.outputs["Color"], bw_node.inputs["Color"])

            gt_node = nt.nodes.new("ShaderNodeMath")
            gt_node.name = "PGR_UV1_MaskGT"
            gt_node.operation = "GREATER_THAN"
            gt_node.inputs[1].default_value = 0.01
            gt_node.location = (diff_node.location.x + 240, diff_node.location.y - 240)
            nt.links.new(bw_node.outputs["Val"], gt_node.inputs[0])

            mix_node = nt.nodes.new("ShaderNodeMix")
            mix_node.name = "PGR_UV1_DetailMix"
            mix_node.data_type = "RGBA"
            mix_node.location = (diff_node.location.x + 420, diff_node.location.y - 120)
            nt.links.new(gt_node.outputs["Value"], mix_node.inputs[0])
            nt.links.new(diff_node.outputs["Color"], mix_node.inputs[6])
            nt.links.new(det_node.outputs["Color"], mix_node.inputs[7])

            out_links = [
                l for l in list(nt.links)
                if l.from_node == diff_node
                and l.from_socket.name == "Color"
                and l.to_node != mix_node
            ]
            for l in out_links:
                to_sock = l.to_socket
                nt.links.remove(l)
                nt.links.new(mix_node.outputs[2], to_sock)

            applied += 1
            print(f"[PGR UV1] Blended '{os.path.basename(det_path)}' (UV1) into '{mat.name}'.")

    return applied
