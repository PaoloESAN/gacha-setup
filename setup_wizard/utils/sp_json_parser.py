"""Silver Palace (SP) Material JSON parser & texture resolver."""

import json
import os
from typing import Dict, List, Optional, Tuple


IMAGE_EXTENSIONS = (".png", ".tga", ".dds", ".jpg", ".jpeg", ".bmp", ".exr", ".webp")


def _clean_material_key(name: str) -> str:
    """Normalize a Blender material name by stripping .001 suffixes and SP - prefix."""
    if not name:
        return ""
    clean = name.strip()
    if clean.startswith("SP - "):
        clean = clean[5:]
    # Strip Blender numeric duplicate suffix like .001
    if len(clean) > 4 and clean[-4] == "." and clean[-3:].isdigit():
        clean = clean[:-4]
    return clean.strip()


def _extract_asset_stem(unreal_path: str) -> str:
    """Convert '/Game/.../T_Foo.T_Foo' -> 'T_Foo'."""
    if not unreal_path or not isinstance(unreal_path, str):
        return ""
    tail = unreal_path.replace("\\", "/").split("/")[-1]
    if "." in tail:
        tail = tail.split(".")[-1]
    return tail.strip()


def _dir_has_sp_assets(root_dir: str, want_json: bool = False, want_tex: bool = False) -> bool:
    for dirpath, _dirnames, filenames in os.walk(root_dir):
        if "__MACOSX" in dirpath:
            continue
        for fn in filenames:
            if fn.startswith("._") or fn.startswith("."):
                continue
            low = fn.lower()
            if want_json and low.endswith(".json"):
                return True
            if want_tex and low.endswith(IMAGE_EXTENSIONS):
                return True
    return False


def _is_multi_character_dir(dir_path: str) -> bool:
    try:
        entries = [os.path.join(dir_path, d) for d in os.listdir(dir_path) if os.path.isdir(os.path.join(dir_path, d))]
    except Exception:
        return False
    if len(entries) < 2:
        return False
    # If 2+ immediate subfolders each look like independent character folders (have Materials/Textures or .uemodel)
    char_like = 0
    for sub in entries:
        low_sub = os.path.basename(sub).lower()
        if low_sub in ("materials", "textures", "meshes", "mesh", "models", "model"):
            return False
        if any(os.path.isdir(os.path.join(sub, k)) for k in ("Materials", "Textures")):
            char_like += 1
        elif _dir_has_sp_assets(sub, want_json=True, want_tex=False):
            char_like += 1
        if char_like >= 2:
            return True
    return False


def resolve_sp_asset_root(path_or_dir: str, max_up: int = 5) -> Optional[str]:
    """Walk up from nested Unreal/FModel subfolders (e.g. Meshes/Combat/) to find the character asset root
    containing Materials/ and Textures/, without climbing into a multi-character parent folder."""
    if not path_or_dir:
        return None
    cur = os.path.abspath(path_or_dir if os.path.isdir(path_or_dir) else os.path.dirname(path_or_dir))
    if not os.path.isdir(cur):
        return None

    # If the starting directory already has material JSONs or textures, keep it.
    if _dir_has_sp_assets(cur, want_json=True, want_tex=True):
        return cur

    best = cur
    probe = cur
    for _ in range(max_up):
        parent = os.path.dirname(probe)
        if not parent or parent == probe or not os.path.isdir(parent):
            break
        if _is_multi_character_dir(parent):
            break
        has_mats = os.path.isdir(os.path.join(parent, "Materials")) or _dir_has_sp_assets(parent, want_json=True)
        has_texs = os.path.isdir(os.path.join(parent, "Textures")) or _dir_has_sp_assets(parent, want_tex=True)
        if has_mats or has_texs:
            best = parent
            if has_mats and has_texs:
                return best
        probe = parent
    return best


def index_sp_textures(char_dir: str) -> Dict[str, str]:
    """Return a case-insensitive map of texture stem -> absolute file path."""
    tex_map: Dict[str, str] = {}
    if not char_dir or not os.path.isdir(char_dir):
        return tex_map

    resolved_root = resolve_sp_asset_root(char_dir) or char_dir
    search_roots = [
        os.path.join(char_dir, "Textures"),
        char_dir,
        os.path.join(resolved_root, "Textures"),
        resolved_root,
    ]
    seen = set()
    for root in search_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            norm = os.path.normcase(os.path.abspath(dirpath))
            if norm in seen:
                continue
            seen.add(norm)
            for fn in filenames:
                if fn.startswith("._") or fn.startswith("."):
                    continue
                low = fn.lower()
                if low.endswith(IMAGE_EXTENSIONS):
                    stem = os.path.splitext(fn)[0].lower()
                    if stem not in tex_map:
                        tex_map[stem] = os.path.join(dirpath, fn)
    return tex_map


def index_sp_material_jsons(char_dir: str) -> Dict[str, str]:
    """Return a case-insensitive map of material JSON stem -> absolute file path."""
    json_map: Dict[str, str] = {}
    if not char_dir or not os.path.isdir(char_dir):
        return json_map

    resolved_root = resolve_sp_asset_root(char_dir) or char_dir
    search_roots = [
        os.path.join(char_dir, "Materials"),
        char_dir,
        os.path.join(resolved_root, "Materials"),
        resolved_root,
    ]
    seen = set()
    for root in search_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            norm = os.path.normcase(os.path.abspath(dirpath))
            if norm in seen:
                continue
            seen.add(norm)
            for fn in filenames:
                if fn.startswith("._") or fn.startswith("."):
                    continue
                if fn.lower().endswith(".json"):
                    stem = os.path.splitext(fn)[0].lower()
                    if stem not in json_map:
                        json_map[stem] = os.path.join(dirpath, fn)
    return json_map


def parse_sp_material_json(json_path: str, tex_index: Dict[str, str]) -> Optional[dict]:
    """Parse a Silver Palace UE material instance JSON into a structured dict."""
    if not json_path or not os.path.isfile(json_path):
        return None
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception as exc:
        print(f"[SP JSON] Failed to parse {json_path}: {exc}")
        return None

    if isinstance(raw, list):
        # Support raw FModel MaterialInstanceConstant JSON export format
        entry = next((e for e in raw if isinstance(e, dict) and isinstance(e.get("Properties"), dict)), {})
        f_props = entry.get("Properties") or {}
        textures_raw = {}
        for tv in f_props.get("TextureParameterValues") or []:
            pname = ((tv.get("ParameterInfo") or {}).get("Name") or "").strip()
            pval = (tv.get("ParameterValue") or {}).get("ObjectPath") or (tv.get("ParameterValue") or {}).get("ObjectName") or ""
            if pname and pval:
                textures_raw[pname] = pval
        raw_colors = {}
        for cv in f_props.get("VectorParameterValues") or []:
            pname = ((cv.get("ParameterInfo") or {}).get("Name") or "").strip()
            cval = cv.get("ParameterValue")
            if pname and isinstance(cval, dict):
                raw_colors[pname] = cval
        raw_scalars = {}
        for sv in f_props.get("ScalarParameterValues") or []:
            pname = ((sv.get("ParameterInfo") or {}).get("Name") or "").strip()
            if pname and "ParameterValue" in sv:
                raw_scalars[pname] = sv["ParameterValue"]
        params = {"Colors": raw_colors, "Scalars": raw_scalars}
        props = f_props.get("BasePropertyOverrides") or {}
    else:
        textures_raw = raw.get("Textures") or {}
        params = raw.get("Parameters") or {}
        props = (params.get("Properties") or {}).get("BasePropertyOverrides") or {}

    resolved_textures: Dict[str, str] = {}
    texture_stems: Dict[str, str] = {}
    for key, val in textures_raw.items():
        stem = _extract_asset_stem(val)
        if not stem:
            continue
        texture_stems[key] = stem
        found = tex_index.get(stem.lower())
        if found:
            resolved_textures[key] = found

    colors: Dict[str, Tuple[float, float, float, float]] = {}
    for k, v in (params.get("Colors") or {}).items():
        if isinstance(v, dict):
            colors[k] = (
                float(v.get("R", 1.0)),
                float(v.get("G", 1.0)),
                float(v.get("B", 1.0)),
                float(v.get("A", 1.0)),
            )

    scalars: Dict[str, float] = {}
    for k, v in (params.get("Scalars") or {}).items():
        try:
            scalars[k] = float(v)
        except (TypeError, ValueError):
            pass

    blend_mode = props.get("BlendMode")
    if not blend_mode:
        bm_int = params.get("BlendMode", 0)
        blend_mode = {
            0: "BLEND_Opaque",
            1: "BLEND_Masked",
            2: "BLEND_Translucent",
            3: "BLEND_Additive",
            4: "BLEND_Modulate",
        }.get(bm_int, "BLEND_Opaque")

    return {
        "json_path": json_path,
        "textures": resolved_textures,
        "texture_stems": texture_stems,
        "colors": colors,
        "scalars": scalars,
        "blend_mode": blend_mode,
        "shading_model": props.get("ShadingModel", "MSM_LimitedLit"),
        "toon_type": props.get("LocalLightToonType", ""),
        "two_sided": bool(props.get("TwoSided", False)),
        "cast_outline": bool(props.get("bCastOutline", True)),
        "opacity_clip": float(props.get("OpacityMaskClipValue", 0.3333)),
        "is_translucent": bool(params.get("IsTranslucent", False)) or blend_mode == "BLEND_Translucent",
        "is_null": bool(params.get("IsNull", False)) and not resolved_textures,
    }


def find_sp_material_data(
    material_name: str,
    json_index: Dict[str, str],
    tex_index: Dict[str, str],
) -> Optional[dict]:
    """Find and parse the JSON matching a Blender material slot name."""
    key = _clean_material_key(material_name).lower()
    if not key:
        return None
    if key in json_index:
        return parse_sp_material_json(json_index[key], tex_index)
    # Try substring match if prefixed/suffixed
    for jkey, jpath in json_index.items():
        if jkey == key or key.endswith(jkey) or jkey.endswith(key):
            return parse_sp_material_json(jpath, tex_index)
    return None


def classify_sp_material(material_name: str, mat_data: Optional[dict]) -> str:
    """Return the SP template material name for a given original UE material."""
    low = _clean_material_key(material_name).lower()

    if mat_data:
        bm = mat_data.get("blend_mode", "")
        toon = mat_data.get("toon_type", "")
        texs = mat_data.get("texture_stems", {})

        if mat_data.get("is_null"):
            return "SP - Translucent"
        if bm == "BLEND_Modulate" or "lashshadow" in low:
            return "SP - LashShadow"
        if bm == "BLEND_Additive" or "irisring" in low:
            return "SP - EyeTrans"
        if "cornea" in low or (bm == "BLEND_Translucent" and "MatcapMap" in texs):
            return "SP - Cornea"
        if "pupil" in low:
            return "SP - Eye"
        if "face" in low or ("special" in low and "SDF Shadow Map" in texs):
            return "SP - Face"
        if "skin" in low or toon == "SP_ToonType_NPR1" or "Skin Mask" in texs:
            return "SP - Skin"
        if "hair" in low or toon == "SP_ToonType_NPR0":
            return "SP - Hair"
        if bm == "BLEND_Translucent":
            return "SP - Translucent"
        return "SP - Body"

    # Name-only fallback when JSON is missing
    if "lashshadow" in low:
        return "SP - LashShadow"
    if "irisring" in low or "eyetrans" in low:
        return "SP - EyeTrans"
    if "cornea" in low:
        return "SP - Cornea"
    if "pupil" in low or "eye" in low:
        return "SP - Eye"
    if "face" in low or "special" in low:
        return "SP - Face"
    if "skin" in low:
        return "SP - Skin"
    if "hair" in low:
        return "SP - Hair"
    return "SP - Body"


def find_sp_fallback_texture(tex_index: Dict[str, str], material_name: str, suffix: str) -> Optional[str]:
    """Fallback texture lookup when a JSON is missing or lacks a specific entry."""
    key = _clean_material_key(material_name).lower()
    # e.g. mi_rosydefault_c_body01_a01 -> body01_a
    parts = [p for p in key.split("_") if p not in ("mi", "c")]
    suf = suffix.lower()
    for stem, path in tex_index.items():
        if not stem.endswith(suf):
            continue
        if all(p in stem for p in parts[-2:]):
            return path
    return None
