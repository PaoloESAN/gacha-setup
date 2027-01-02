"""Unified pure-Python material JSON parser supporting all built-in game schemas.

Normalizes:
- Unity HoyoStudio (dict or list-of-pair m_TexEnvs / m_Floats / m_Colors)
- Unity UABE (m_TexEnvs.Array / m_Floats.Array / m_Colors.Array with first/second)
- UE5 / FModel (NTE & Silver Palace: list-of-exports OR flat dict)
- UE4 (Wuthering Waves: Textures / Scalars / Vectors / Parameters)
- ZZZ Material JSON (IsNull + Textures / Properties)
- PGR Manifest (materials / textures maps)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_IMAGE_EXTS = (".png", ".dds", ".tga", ".jpg", ".jpeg", ".webp", ".bmp")


@dataclass
class ParsedMaterialData:
    name: str = ""
    shader_name: str = ""
    textures: Dict[str, str] = field(default_factory=dict)
    floats: Dict[str, float] = field(default_factory=dict)
    colors: Dict[str, Tuple[float, float, float, float]] = field(default_factory=dict)
    vectors: Dict[str, Tuple[float, ...]] = field(default_factory=dict)
    flags: Dict[str, bool] = field(default_factory=dict)
    raw: Any = None


def _extract_stem(value: str) -> str:
    if not value:
        return ""
    s = str(value).replace("\\", "/")
    base = s.rsplit("/", 1)[-1]
    if "." in base:
        # Handle Unreal asset paths like T_Body_D.T_Body_D or file.png
        left, right = base.rsplit(".", 1)
        if right.lower() in ("png", "dds", "tga", "jpg", "jpeg", "webp", "bmp", "uasset") or left == right:
            return left
    return base


def _coerce_color(raw: Any) -> Optional[Tuple[float, float, float, float]]:
    if isinstance(raw, Mapping):
        r = raw.get("r", raw.get("R"))
        g = raw.get("g", raw.get("G"))
        b = raw.get("b", raw.get("B"))
        a = raw.get("a", raw.get("A", 1.0))
        if r is not None and g is not None and b is not None:
            return (float(r), float(g), float(b), float(a))
    elif isinstance(raw, (list, tuple)) and len(raw) >= 3:
        a = float(raw[3]) if len(raw) >= 4 else 1.0
        return (float(raw[0]), float(raw[1]), float(raw[2]), a)
    return None


def _extract_unity_kv_pairs(container: Any) -> List[Tuple[str, Any]]:
    if isinstance(container, Mapping):
        arr = container.get("Array")
        if isinstance(arr, list):
            pairs: List[Tuple[str, Any]] = []
            for item in arr:
                if isinstance(item, Mapping) and "first" in item:
                    pairs.append((str(item["first"]), item.get("second")))
            return pairs
        return [(str(k), v) for k, v in container.items()]
    if isinstance(container, list):
        pairs = []
        for item in container:
            if isinstance(item, Mapping):
                if "first" in item:
                    pairs.append((str(item["first"]), item.get("second")))
                else:
                    for k, v in item.items():
                        pairs.append((str(k), v))
        return pairs
    return []


def _parse_unity_saved_props(saved: Mapping[str, Any], out: ParsedMaterialData) -> None:
    for key, val in _extract_unity_kv_pairs(saved.get("m_TexEnvs")):
        tex_name = ""
        if isinstance(val, Mapping):
            m_tex = val.get("m_Texture")
            if isinstance(m_tex, Mapping):
                tex_name = str(m_tex.get("Name") or m_tex.get("m_Name") or "")
            elif isinstance(m_tex, str):
                tex_name = m_tex
        elif isinstance(val, str):
            tex_name = val
        if tex_name:
            out.textures[key] = _extract_stem(tex_name)

    for key, val in _extract_unity_kv_pairs(saved.get("m_Floats")):
        if isinstance(val, (int, float)):
            out.floats[key] = float(val)

    for key, val in _extract_unity_kv_pairs(saved.get("m_Colors")):
        col = _coerce_color(val)
        if col is not None:
            out.colors[key] = col


def _parse_ue_properties(props: Mapping[str, Any], out: ParsedMaterialData) -> None:
    for item in props.get("TextureParameterValues") or ():
        if not isinstance(item, Mapping):
            continue
        pinfo = item.get("ParameterInfo") or {}
        pname = str(pinfo.get("Name") or item.get("Name") or "").strip()
        pval = item.get("ParameterValue") or {}
        raw_path = ""
        if isinstance(pval, Mapping):
            raw_path = str(pval.get("ObjectName") or pval.get("ObjectPath") or "")
            if "'" in raw_path:
                raw_path = raw_path.split("'")[1]
        elif isinstance(pval, str):
            raw_path = pval
        if pname and raw_path:
            out.textures[pname] = _extract_stem(raw_path)

    for item in props.get("ScalarParameterValues") or ():
        if not isinstance(item, Mapping):
            continue
        pinfo = item.get("ParameterInfo") or {}
        pname = str(pinfo.get("Name") or item.get("Name") or "").strip()
        pval = item.get("ParameterValue")
        if pname and isinstance(pval, (int, float)):
            out.floats[pname] = float(pval)

    for item in props.get("VectorParameterValues") or ():
        if not isinstance(item, Mapping):
            continue
        pinfo = item.get("ParameterInfo") or {}
        pname = str(pinfo.get("Name") or item.get("Name") or "").strip()
        col = _coerce_color(item.get("ParameterValue"))
        if pname and col is not None:
            out.colors[pname] = col


def _parse_flat_dict(data: Mapping[str, Any], out: ParsedMaterialData) -> None:
    if data.get("IsNull") is not None:
        out.flags["is_null"] = bool(data["IsNull"])

    tex_map = data.get("Textures") or data.get("textures")
    if isinstance(tex_map, Mapping):
        for k, v in tex_map.items():
            if isinstance(v, str) and v:
                out.textures[str(k)] = _extract_stem(v)
            elif isinstance(v, Mapping):
                name = str(v.get("ObjectName") or v.get("Name") or v.get("Path") or "")
                if name:
                    out.textures[str(k)] = _extract_stem(name)

    scalars = data.get("Scalars") or data.get("scalars")
    if isinstance(scalars, Mapping):
        for k, v in scalars.items():
            if isinstance(v, (int, float)):
                out.floats[str(k)] = float(v)

    colors = data.get("Colors") or data.get("colors")
    if isinstance(colors, Mapping):
        for k, v in colors.items():
            col = _coerce_color(v)
            if col is not None:
                out.colors[str(k)] = col

    vectors = data.get("Vectors") or data.get("vectors")
    if isinstance(vectors, Mapping):
        for k, v in vectors.items():
            col = _coerce_color(v)
            if col is not None:
                out.colors[str(k)] = col
                out.vectors[str(k)] = col[:3]


def parse_material_json(
    data: Any,
    *,
    name: str = "",
    schema: str = "auto",
) -> ParsedMaterialData:
    """Parse any supported material JSON object/list into a normalized ``ParsedMaterialData``."""
    out = ParsedMaterialData(name=name, raw=data)
    if not data:
        return out

    # UE5 FModel array of export objects
    if isinstance(data, list):
        for entry in data:
            if not isinstance(entry, Mapping):
                continue
            if not out.name and entry.get("Name"):
                out.name = str(entry["Name"])
            if not out.shader_name and entry.get("Type"):
                out.shader_name = str(entry["Type"])
            props = entry.get("Properties")
            if isinstance(props, Mapping):
                _parse_ue_properties(props, out)
                parent = props.get("Parent")
                if isinstance(parent, Mapping) and not out.shader_name:
                    out.shader_name = str(parent.get("ObjectName") or "")
        return out

    if not isinstance(data, Mapping):
        return out

    if not out.name:
        out.name = str(data.get("m_Name") or data.get("Name") or "")

    shader = data.get("m_Shader")
    if isinstance(shader, Mapping):
        out.shader_name = str(shader.get("Name") or shader.get("m_Name") or "")
    elif isinstance(shader, str):
        out.shader_name = shader

    saved = data.get("m_SavedProperties")
    if isinstance(saved, Mapping):
        _parse_unity_saved_props(saved, out)
    elif isinstance(data.get("Properties"), Mapping):
        _parse_ue_properties(data["Properties"], out)

    _parse_flat_dict(data, out)
    return out


def parse_material_json_file(path: Path) -> ParsedMaterialData:
    data = json.loads(Path(path).read_text(encoding="utf-8", errors="replace"))
    return parse_material_json(data, name=Path(path).stem)


def index_material_jsons(char_dir: Path) -> Dict[str, Path]:
    """Index ``.json`` files under ``char_dir`` by lowercase stem, ignoring AppleDouble."""
    index: Dict[str, Path] = {}
    if not char_dir or not char_dir.is_dir():
        return index
    for root, dirs, files in os.walk(str(char_dir)):
        dirs[:] = [d for d in dirs if d != "__MACOSX" and not d.startswith(".")]
        if "__MACOSX" in root:
            continue
        for fname in files:
            if fname.startswith("._") or fname.startswith("."):
                continue
            if fname.lower().endswith(".json"):
                p = Path(root) / fname
                index.setdefault(p.stem.lower(), p)
    return index


def index_image_files(char_dir: Path, extensions: Sequence[str] = _IMAGE_EXTS) -> Dict[str, Path]:
    """Index image files under ``char_dir`` by lowercase stem, ignoring AppleDouble."""
    index: Dict[str, Path] = {}
    if not char_dir or not char_dir.is_dir():
        return index
    norm_exts = tuple(e.lower() for e in extensions)
    for root, dirs, files in os.walk(str(char_dir)):
        dirs[:] = [d for d in dirs if d != "__MACOSX" and not d.startswith(".")]
        if "__MACOSX" in root:
            continue
        for fname in files:
            if fname.startswith("._") or fname.startswith("."):
                continue
            if fname.lower().endswith(norm_exts):
                p = Path(root) / fname
                index.setdefault(p.stem.lower(), p)
    return index
