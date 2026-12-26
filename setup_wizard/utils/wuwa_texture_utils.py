# Based on Blender-WuWa-Character-Setup by @fnoji (https://github.com/fnoji/Blender-WuWa-Character-Setup)
# Gustling Waters texture mappings by @nytsjared (https://github.com/nytsjared)
# Adapted for Gacha Setup by PaoloESAN
# Licensed under GPL-3.0-or-later

import bpy
import os
import re
from typing import Optional, List, Tuple, Dict, Any

TEXTURE_TYPE_MAPPINGS_JAREDNYTS = {
    "_D": (
        "Base Color",
        "Bangs Diffuse",
        "Hair Diffuse",
        "Face Diffuse",
        "Eye Diffuse",
        "Body Diffuse",
        "Npc Diffuse",
        "NPC Diffuse",
    ),
    "_N": ("Normal Map",),
    "_HM": ("Hair HM", "Bangs HM"),
    "_HN": ("Hair HN", "Bangs HN"),
    "_HET": ("Eye HET", "Face HET", "Face_HET"),
    "_ID": ("Mask ID", "Face ID", "Texture_ID", "Face ID Texture"),
    "_RGID": ("RGID",),
    "_FX": ("FX Texture",),
    "_Skin": ("Skin",),
    "_LD": ("Texture_LD", "LD Texture", "LD", "Texture_LD(sRGB) (Channel Packed)"),
    "_FTM": ("FTM", "Texture_FTM", "Texture FTM", "Texture_FTM (Non-Color) (Channel Packed)"),
}

_MODEL_PREFIX_PATTERNS = [
    ("R2T1", re.compile(r"^R2T1")),
    ("NHT1", re.compile(r"^NHT1")),
    ("NH_",  re.compile(r"^NH_")),
    ("MB1",  re.compile(r"^MB1")),
    ("ML1",  re.compile(r"^ML1")),
    ("NA0",  re.compile(r"^NA0")),
    ("NM0",  re.compile(r"^NM0")),
]


def extract_character_name(name: str, title_case: bool = True) -> str:
    """Extract character name from mesh / armature / material name."""
    if not name:
        return "Character"
    
    if name.endswith("_Skeleton"):
        name = name[:-9]
    if name.startswith("RIG-"):
        name = name[4:]

    # R2T1 (Standard PC format with Md ID)
    if match := re.search(r"R2T1(.+?)Md\d+(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # MB1 (Monster/Boss format with Md ID)
    if match := re.search(r"MB1(.+?)Md\d+(?:_\w+)?(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # ML1 (Lord format)
    if match := re.search(r"ML1(.+?)Md\d+(?:_\w+)?(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # NA0 / NM0 (Animal format)
    if match := re.search(r"((?:NA0|NM0).+?)(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # NHT1 (NPC format)
    if match := re.search(r"NHT1(.+?)(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # NH_ (Generic NPC format)
    if match := re.search(r"NH_(.+?)(?:_LOD\d+)?", name, re.IGNORECASE):
        extracted = match.group(1)
        return extracted.title() if title_case else extracted

    # If it has underscores e.g. Chun_Body
    if "_" in name:
        parts = name.split("_")
        return parts[0].title() if title_case else parts[0]

    return name.title() if title_case else name


def split_material_name(mat_name: str) -> Tuple[str, str]:
    """
    Splits material name into (base_part, version).
    E.g. MI_R2T1ChunMd10011Down_D -> ('Down', '')
         MI_R2T1ChunMd10011Up_D   -> ('Up', '')
         MI_R2T1ChunMd10011Hair_D -> ('Hair', '')
         MI_5XingStar             -> ('ResonatorStar', '')
         MI_R2T1ChunMd10011Down03_D -> ('Down', '03')
    """
    if not mat_name:
        return "", ""

    if mat_name.endswith("_SEETHRU"):
        mat_name = mat_name[:-8]

    # Handle Star
    if any(k in mat_name.lower() for k in ["xingstar", "resonatorstar", "star"]):
        return "ResonatorStar", ""

    # If already formatted as WW - Down Chun
    if mat_name.startswith("WW - "):
        rest = mat_name[5:].split(" ")[0]
        # Check known parts
        for known in ["Down", "Up", "Hair", "Face", "Eye", "Bangs", "ResonatorStar", "Dress", "Weapon", "Acc", "Body", "Main"]:
            if rest.lower().startswith(known.lower()):
                ver = rest[len(known):]
                return known, ver
        return rest, ""

    parts = mat_name.split("_", 2)
    if len(parts) < 2:
        # Check if direct name like Down, Up, Face, Hair, Eye
        for known in ["Down", "Up", "Hair", "Face", "Eye", "Bangs", "ResonatorStar", "Dress", "Weapon", "Acc", "Body", "Main"]:
            if known.lower() in mat_name.lower():
                return known, ""
        return mat_name, ""

    category_part = parts[1]

    # Handle NPC naming
    if category_part in ["Npc", "NH", "NPC"]:
        if len(parts) > 2:
            remaining = parts[2]
            if "_" in remaining:
                suffix = remaining.rsplit("_", 1)[-1]
                if re.match(r"^\d+[A-Za-z]", suffix):
                    suffix = re.sub(r"^\d+", "", suffix)
                return suffix, ""
            if re.match(r"^\d+[A-Za-z]", remaining):
                return re.sub(r"^\d+", "", remaining), ""
            return remaining, ""
        base_part = category_part
        version = "_" + parts[2] if len(parts) > 2 else ""
        return base_part, version

    words = re.findall(r"[A-Z][a-z]*", category_part)
    if not words:
        base_part = category_part
        version = "_" + parts[2] if len(parts) > 2 else ""
    else:
        base_part = words[-1]
        try:
            version_start = category_part.rindex(base_part) + len(base_part)
            version = category_part[version_start:]
            if len(parts) > 2:
                version += "_" + parts[2]
        except ValueError:
            version = ""

    # Strip texture type suffixes from version if they came from MI_..._D
    for tex_suffix in ["_D", "_N", "_Skin", "_ID", "_RGID", "_HM", "_HN", "_FTM", "_HET", "_FX", "_LD"]:
        if version.endswith(tex_suffix):
            version = version[:-len(tex_suffix)]
        elif version.upper() == tex_suffix.upper():
            version = ""

    return base_part, version


def make_texture_patterns(base_part: str, version: str, suffix: str, original_name: str = "", mode: bool = True) -> List[str]:
    patterns = []

    if suffix == "_Skin":
        patterns.append(r"T_.*?Skin.*")
        patterns.append(r"Texture_Skin.*")
        patterns.append(r".*Skin.*")
        return patterns

    # ResonatorStar patterns
    if base_part == "ResonatorStar" or "star" in base_part.lower():
        patterns.append(rf"T_.*?XingStar.*?{suffix}")
        patterns.append(rf"T_.*?Star.*?{suffix}")
        patterns.append(rf".*?XingStar.*?{suffix}")
        patterns.append(rf".*?Star.*?{suffix}")
        return patterns

    if original_name:
        if match := re.search(r"MI_(.*)", original_name):
            base = match.group(1)
            for sfx in ["_D", "_N", "_Skin", "_ID", "_RGID", "_HM", "_HN", "_FTM", "_HET", "_FX", "_LD"]:
                if base.endswith(sfx):
                    base = base[:-len(sfx)]
                    break
            base_no_ver = re.sub(r"[0-9_]+$", "", base)

            if base.startswith("NH_"):
                base_no_nh = base[3:]
                base_no_ver_no_nh = re.sub(r"[0-9_]+$", "", base_no_nh)
                patterns.append(rf"T_{base_no_nh}{suffix}.*")
                patterns.append(rf"T_{base_no_ver_no_nh}{suffix}.*")

            if "Up02" in base:
                patterns.append(rf"T_{base}{suffix}.*")
                patterns.append(rf"T_.*?Down{suffix}.*")
                return list(dict.fromkeys(patterns))

            replacements = {"Up": "Upper", "Eye": "Eyes", "Star": "Up", "Bang": "Hair", "Bangs": "Hair"}
            for k, v in replacements.items():
                if k in base:
                    base_pat = rf"T_{base_no_ver}{suffix}.*"
                    ver_pat = rf"T_{base}{suffix}.*"
                    patterns.extend([base_pat, ver_pat] if mode else [ver_pat, base_pat])
                    patterns.extend([p.replace(k, v) for p in patterns[:]])
                    # Also add generic fallback
                    patterns.append(rf"T_.*?{base_part}{suffix}.*")
                    if k in ["Bang", "Bangs"]:
                        patterns.append(rf"T_.*?Hair{suffix}.*")
                    return list(dict.fromkeys(patterns))

            base_pat = rf"T_{base_no_ver}{suffix}.*"
            ver_pat = rf"T_{base}{suffix}.*"
            patterns.extend([base_pat, ver_pat] if mode else [ver_pat, base_pat])
            patterns.append(rf"T_.*?{base_part}{suffix}.*")
            if base_part in ["Bang", "Bangs"]:
                patterns.append(rf"T_.*?Hair{suffix}.*")
            return list(dict.fromkeys(patterns))

    # Fallback / General construction
    base_no_ver = re.sub(r"[0-9_]+$", "", base_part)
    replacements = {"Up": "Upper", "Eye": "Eyes", "Star": "Up", "Bang": "Hair", "Bangs": "Hair"}

    for k, v in replacements.items():
        if k in base_part:
            base_pat = rf"T_.*?{base_no_ver}{suffix}.*"
            ver_pat = rf"T_.*?{base_part}{version}{suffix}.*"
            patterns.extend([base_pat, ver_pat] if mode else [ver_pat, base_pat])
            patterns.extend([p.replace(k, v) for p in patterns[:]])
            if k in ["Bang", "Bangs"]:
                patterns.append(rf"T_.*?Hair{suffix}.*")
            return list(dict.fromkeys(patterns))

    base_pat = rf"T_.*?{base_no_ver}{suffix}.*"
    ver_pat = rf"T_.*?{base_part}{version}{suffix}.*"
    ver_pat = ver_pat.replace("__", "_")

    if "Npc" in base_part:
        ver_pat_joined = rf"T_.*?{base_part}{version.replace('_', '')}{suffix}.*"
        patterns.append(ver_pat_joined)

    if "Up02" in base_part:
        patterns.append(rf"T_.*?Down{suffix}.*")
        patterns.append(rf"T_Down{suffix}.*")
        patterns.append(ver_pat)
        patterns.append(base_pat)
        return list(dict.fromkeys(patterns))

    if base_part in ["Bang", "Bangs"]:
        patterns.append(rf"T_.*?Hair{suffix}.*")

    if suffix == "_FTM":
        patterns.append(rf"T_.*?{suffix}.*")

    patterns.extend([base_pat, ver_pat] if mode else [ver_pat, base_pat])
    return list(dict.fromkeys(patterns))


def load_image_safely(file_path: str, suffix: str) -> Optional[bpy.types.Image]:
    # The shared loader resolves nested Textures/ directories and alternate
    # extensions. A root-level existence check would reject those files before
    # it can resolve the filenames discovered by the recursive WuWa scan.
    from setup_wizard.utils.texture_utils import load_or_get_image
    file_name = os.path.basename(file_path)
    img = load_or_get_image(file_path, file_name)
    if img:
        img.alpha_mode = "CHANNEL_PACKED"
        needs_srgb = suffix.upper() in ["_D", "_SKIN"]
        try:
            img.colorspace_settings.name = "sRGB" if needs_srgb else "Non-Color"
        except Exception:
            pass
    return img


def find_texture_for_slot(textures_list: List[str], patterns: List[str], folder: str, suffix: str) -> Optional[bpy.types.Image]:
    for pat in patterns:
        regex = re.compile(f"^{pat}$", re.IGNORECASE)
        for fname in textures_list:
            base_name_no_ext, _ = os.path.splitext(fname)
            if regex.match(base_name_no_ext) or regex.match(fname):
                full_path = os.path.join(folder, fname)
                img = load_image_safely(full_path, suffix)
                if img:
                    return img
    return None


def classify_wuwa_json_texture(param_name: str, tex_file_stem: str, is_hair_or_bangs: bool = False, stem: str = "") -> Optional[str]:
    """
    Classifies a texture entry from a Wuthering Waves Material Instance JSON into its standard slot:
    '_D', '_N', '_ID', '_HM', '_HN', '_Skin', '_HET', '_FX', '_SDF', '_LD', '_RGID'.
    Returns None if the texture is a utility map (MatCap, Noise, CubeMap, etc.).
    """
    param_low = param_name.lower()
    tex_low = tex_file_stem.lower()
    stem_low = stem.lower()

    # Filter out utility / cube / matcap / noise maps from diffuse
    if any(k in tex_low for k in ["_mc_", "matcap", "cubemap", "shakenoise", "soundnoise", "premake05"]):
        if param_low in ["matcaptex", "pbrcubemap", "shakenoise", "noise", "noise02", "second_rgb", "r_noise_a_mask", "pm_diffuse", "maintex", "d"]:
            return None

    # Filter out Star textures from non-Star materials (e.g. Phoebe's Down.json includes T_5XingStar_D)
    is_star_material = any(k in stem_low for k in ["star", "xingstar", "resonatorstar"])
    if not is_star_material and any(k in tex_low for k in ["star", "xingstar", "shakenoise", "soundnoise"]):
        return None

    # Ignore fur noise masks for diffuse
    if "fur" in tex_low and not any(k in tex_low for k in ["_d", "cloth"]):
        return None

    # HET (Hair-Eye Transparency / Face HET / Eye HET)
    if "het" in tex_low or "heta" in tex_low or "het" in stem_low:
        if param_low in ["mask", "het", "heta", "ishet"] or "het" in tex_low or "heta" in tex_low:
            return "_HET"

    # Base Color / Diffuse (_D)
    if param_low in ["maintex", "basecolor", "diffuse"]:
        return "_D"
    if param_low == "d" and not any(k in tex_low for k in ["noise", "mc_", "matcap", "fur"]):
        return "_D"
    if param_low == "pm_diffuse" and not any(k in tex_low for k in ["_mc_", "matcap", "cubemap", "shakenoise", "soundnoise", "premake", "noise", "fur"]):
        return "_D"
    if tex_low.endswith("_d") and not any(k in tex_low for k in ["_mc_", "matcap", "cubemap", "shakenoise", "soundnoise", "premake", "noise", "fur"]):
        return "_D"

    # Normal Map (_N)
    if param_low == "normal_roughness_metallic":
        return "_N"
    if tex_low.endswith("_n") and not "flowmap" in tex_low:
        return "_N"
    if param_low in ["pm_normals", "normal", "normals", "normalmap"]:
        return "_N"
    if tex_low.endswith("_n"):
        return "_N"

    # Mask ID / TypeMask (_ID)
    if param_low in ["typemask", "mask_id", "texture_id", "id", "face_id", "facemask"] or tex_low.endswith("_id"):
        return "_ID"

    # Skin Ramp (_Skin)
    if param_low in ["ramp", "skin", "skinramp", "skincolor"] or tex_low.endswith("_skin") or "skin" in tex_low:
        return "_Skin"

    # Hair Mask (_HM) / Hair Normal (_HN)
    if tex_low.endswith("_hm") or "_hm." in tex_low:
        return "_HM"
    if tex_low.endswith("_hn") or "_hn." in tex_low:
        return "_HN"
    if param_low in ["masktex", "hairmask", "bangsmask"] and is_hair_or_bangs and not "_sdf" in tex_low:
        return "_HM"

    # SDF (_SDF)
    if param_low == "sdf" or "_sdf" in tex_low:
        return "_SDF"

    # Lightmap (_LD)
    if param_low in ["ld", "lightmap"] or tex_low.endswith("_ld"):
        return "_LD"

    # RGID (_RGID)
    if param_low in ["rgid", "mask_rgid"] or tex_low.endswith("_rgid"):
        return "_RGID"

    # FX / Emissive / HeightLight (_FX)
    if param_low in ["heightlightmap", "em", "pm_emissive", "fx"] or any(sfx in tex_low for sfx in ["_eg", "_em", "_fx"]):
        return "_FX"

    # FTM (_FTM)
    if "ftm" in param_low or tex_low.endswith("_ftm") or "_ftm" in tex_low:
        return "_FTM"

    return None


def check_material_has_metallic(scalars: dict, switches: dict) -> bool:
    if switches.get("UseMetal", False) or switches.get("UseMetallic", False):
        return True
    for k, v in scalars.items():
        k_low = k.lower()
        if "nonmetallic" in k_low or "non_metallic" in k_low or "useid" in k_low or "specular" in k_low:
            continue
        if "metallic" in k_low or k_low == "metal":
            if isinstance(v, (int, float)) and v > 0.001:
                return True
    return False


def load_wuwa_json_material_parameters(folder: str) -> Dict[str, Dict[str, Any]]:
    """
    Parses all MI_*.json files in folder and extracts shader parameters (metallic, normal, emission, alpha, etc.).
    Returns: { mat_key: { 'has_metallic': bool, 'use_normal': bool, 'normal_strength': float, 'use_emission': bool, 'is_alpha': bool, ... } }
    """
    import json
    results: Dict[str, Dict[str, Any]] = {}
    if not folder or not os.path.isdir(folder):
        return results

    json_files = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
        if "__MACOSX" in root:
            continue
        for f in sorted(files, key=str.casefold):
            if not f.startswith("._") and not f.startswith(".") and f.lower().endswith(".json") and f.startswith("MI_"):
                json_files.append((root, f))

    for root, f in json_files:
        fpath = os.path.join(root, f)
        try:
            with open(fpath, "r", encoding="utf-8") as jf:
                data = json.load(jf)
            params = data.get("Parameters", {})
            switches = params.get("Switches", {})
            scalars = params.get("Scalars", {})
            colors = params.get("Colors", {})
            base_props = params.get("Properties", {}).get("BasePropertyOverrides", {})

            stem = os.path.splitext(f)[0]
            base_part, version = split_material_name(stem)

            has_metal = check_material_has_metallic(scalars, switches)
            use_normal = switches.get("UseNormalMap", True)
            normal_str = float(scalars.get("NormalStrength", 1.0))
            use_emission = (
                switches.get("UseBreathLight", False)
                or switches.get("UseEffectMaterial", False)
                or switches.get("UseEmissive", False)
                or (scalars.get("EmissionStrength", 0) > 0)
                or (scalars.get("BreatheStrength", 0) > 0)
            )

            textures = data.get("Textures", {})
            fur_tex_stem = ""
            star_tex_stem = ""
            for tk, tv in textures.items():
                if not tv:
                    continue
                if tk.lower() in ("fur_tex", "furtex") and not fur_tex_stem:
                    fur_tex_stem = str(tv).split(".")[-1].split("/")[-1]
                elif "xingstar" in str(tv).lower() and not star_tex_stem:
                    star_tex_stem = str(tv).split("/")[-1].split(".")[0]

            entry = {
                "stem": stem,
                "base_part": base_part,
                "version": version,
                "has_metallic": has_metal,
                "use_normal": use_normal,
                "normal_strength": normal_str,
                "use_emission": use_emission,
                "use_furry": bool(switches.get("UseFurry", False)),
                "use_xinghen": bool(switches.get("UseXingHen", False)),
                "fur_tex": fur_tex_stem,
                "star_tex": star_tex_stem,
                "opacity_mask_clip_value": float(base_props.get("OpacityMaskClipValue", 0.3333)),
                "switches": switches,
                "scalars": scalars,
                "colors": colors,
            }

            results[stem.lower()] = entry
            if base_part:
                bp_low = base_part.lower()
                if bp_low not in results:
                    results[bp_low] = entry
                ver_key = f"{base_part}{version}".lower()
                if ver_key not in results:
                    results[ver_key] = entry
        except Exception as e:
            print(f"[WuWa JSON Parameters] Error parsing {f}: {e}")

    return results


def load_wuwa_json_mappings(folder: str) -> Dict[str, Dict[str, str]]:
    """
    Parses all MI_*.json files in folder and maps them by material name and base part.
    Accurately maps UE material parameters to shader texture slots, avoiding MatCap/Noise
    overwrites and merging sub-materials (_HET, _HETA, etc.) into base parts.
    Returns: { mat_key: { '_D': filename, '_HM': filename, '_ID': filename, '_N': filename, '_Skin': filename, '_HET': filename, ... } }
    """
    import json
    mappings: Dict[str, Dict[str, str]] = {}
    if not folder or not os.path.isdir(folder):
        return mappings

    # Build map of available image files on disk (case-insensitive base stem -> full filename)
    file_disk_map = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
        if "__MACOSX" in root:
            continue
        for f in sorted(files, key=str.casefold):
            if f.startswith("._") or f.startswith("."):
                continue
            ext = os.path.splitext(f)[1].lower()
            if ext in ['.png', '.tga', '.dds', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp']:
                stem_name = os.path.splitext(f)[0].lower()
                file_disk_map[stem_name] = f

    # Discover all MI_*.json files
    json_files = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
        if "__MACOSX" in root:
            continue
        for f in sorted(files, key=str.casefold):
            if not f.startswith("._") and not f.startswith(".") and f.lower().endswith(".json") and f.startswith("MI_"):
                json_files.append((root, f))

    # Sort json files so primary materials are processed before sub-materials (_HET, _HETA, _OL, _FS)
    def json_sort_key(item):
        fname = item[1].lower()
        is_sub = any(fname.endswith(sfx) or f"{sfx}." in fname for sfx in ["_het.json", "_heta.json", "_ol.json", "_fs.json", "_seethru.json"])
        return (1 if is_sub else 0, fname)

    json_files.sort(key=json_sort_key)

    for root, f in json_files:
        fpath = os.path.join(root, f)
        try:
            with open(fpath, "r", encoding="utf-8") as jf:
                data = json.load(jf)
            textures_sec = data.get("Textures", {})
            if not textures_sec:
                continue

            stem = os.path.splitext(f)[0]  # e.g. MI_R2T1ChunMd10011Bang, MI_R2T1FuluoluoMd10011Face_HET
            base_part, version = split_material_name(stem)
            is_hair_or_bangs = base_part.lower() in ["hair", "bang", "bangs", "toufa"]
            is_sub_mat = any(stem.lower().endswith(sfx) for sfx in ["_het", "_heta", "_ol", "_fs", "_seethru"])

            parsed_texs: Dict[str, str] = {}
            for tex_key, tex_val in textures_sec.items():
                if not isinstance(tex_val, str) or not tex_val:
                    continue

                # Extract texture file name stem from Unreal asset path: Client/.../T_Name.T_Name
                tex_file_raw = tex_val.split("/")[-1].split(".")[0]
                matched_fname = file_disk_map.get(tex_file_raw.lower(), tex_file_raw + ".png")

                slot = classify_wuwa_json_texture(tex_key, tex_file_raw, is_hair_or_bangs, stem)
                if slot:
                    # For diffuse, MainTex has highest priority
                    if slot == "_D":
                        if "_D" not in parsed_texs:
                            parsed_texs["_D"] = matched_fname
                        elif tex_key.lower() in ["maintex", "basecolor"]:
                            parsed_texs["_D"] = matched_fname
                    elif slot == "_N":
                        if "_N" not in parsed_texs:
                            parsed_texs["_N"] = matched_fname
                        elif "flowmap" in parsed_texs["_N"].lower() and "flowmap" not in matched_fname.lower():
                            parsed_texs["_N"] = matched_fname
                        elif tex_key.lower() == "normal_roughness_metallic":
                            parsed_texs["_N"] = matched_fname
                    else:
                        parsed_texs[slot] = matched_fname

            if parsed_texs:
                mappings[stem.lower()] = parsed_texs

                # Merge into base_part key (e.g. 'face', 'eye', 'hair', 'bangs', 'up', 'down', 'resonatorstar')
                if base_part:
                    bp_low = base_part.lower()
                    if bp_low not in mappings:
                        mappings[bp_low] = {}

                    if not is_sub_mat:
                        # Primary material sets all base slots
                        for s_key, s_val in parsed_texs.items():
                            mappings[bp_low][s_key] = s_val
                    else:
                        # Sub-material only adds auxiliary slots (like _HET) without overwriting primary slots (_D, _ID, etc.)
                        for s_key, s_val in parsed_texs.items():
                            if s_key == "_HET" or s_key not in mappings[bp_low]:
                                mappings[bp_low][s_key] = s_val

                    # Also store base_part+version key
                    ver_key = f"{base_part}{version}".lower()
                    if ver_key not in mappings:
                        mappings[ver_key] = {}
                    for s_key, s_val in parsed_texs.items():
                        if not is_sub_mat or s_key not in mappings[ver_key]:
                            mappings[ver_key][s_key] = s_val

        except Exception as e:
            print(f"[WuWa JSON Parser] Error parsing {f}: {e}")

    # Aliases and fallbacks
    if "bangs" in mappings and "bang" not in mappings:
        mappings["bang"] = mappings["bangs"]
    elif "bang" in mappings and "bangs" not in mappings:
        mappings["bangs"] = mappings["bang"]

    if "resonatorstar" in mappings:
        mappings.setdefault("star", mappings["resonatorstar"])
        mappings.setdefault("xingstar", mappings["resonatorstar"])
    elif "star" in mappings:
        mappings.setdefault("resonatorstar", mappings["star"])

    if "eye" in mappings and "eyes" not in mappings:
        mappings["eyes"] = mappings["eye"]

    # Fallback: If Bangs has no separate diffuse, fallback to Hair diffuse (e.g. Camellya)
    if "hair" in mappings and "_D" in mappings["hair"]:
        for bang_key in ["bangs", "bang"]:
            if bang_key in mappings and "_D" not in mappings[bang_key]:
                mappings[bang_key]["_D"] = mappings["hair"]["_D"]

    return mappings


def _find_gustling_waters_blend() -> Optional[str]:
    addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cand = os.path.join(addon_dir, "shaders", "wuwa", "Gustling Waters.blend")
    if os.path.isfile(cand):
        return cand
    return None


def _get_or_create_tacet_mark_decal_group(star_tex_stem: str = "", folder: str = "", recursive_images=None):
    """
    Returns a NodeTree based on 'Tacet Mark' (from Gustling Waters.blend) adapted
    as a self-contained shader overlay with 'Base Shader' and UV/side parameters.
    """
    import math
    import bpy

    standard_names = {"t_3xingstar_d", "t_5xingstar_d", "t_6xingstar_d"}
    star_low = (star_tex_stem or "").lower()
    is_custom_star = bool(star_low and star_low not in standard_names)
    group_name = f"Tacet Mark Decal ({star_tex_stem})" if is_custom_star else "Tacet Mark Decal"

    existing = bpy.data.node_groups.get(group_name)
    if (
        existing is not None
        and existing.get("ww_xinghen_uv_v2")
        and existing.interface.items_tree.get("Base Shader")
        and existing.interface.items_tree.get("UVpositionX")
    ):
        return existing

    base_ng = bpy.data.node_groups.get("Tacet Mark")
    if base_ng is None:
        blend_path = _find_gustling_waters_blend()
        if blend_path and os.path.isfile(blend_path):
            with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
                if "Tacet Mark" in data_from.node_groups:
                    data_to.node_groups = ["Tacet Mark"]
            base_ng = bpy.data.node_groups.get("Tacet Mark")

    if base_ng is None:
        return None

    ng = base_ng.copy()
    ng.name = group_name
    ng.use_fake_user = True
    ng["ww_xinghen_uv_v2"] = True

    iface = ng.interface
    if not iface.items_tree.get("Base Shader"):
        iface.new_socket(name="Base Shader", in_out='INPUT', socket_type='NodeSocketShader')
    for sock_name, default_val in (
        ("UVpositionX", 0.0),
        ("UVpositionY", 0.0),
        ("UVScaleX", 1.0),
        ("UVScaleY", 1.0),
        ("Rotation Angle (0-1)", 0.0),
        ("XingHenPosition", 0.5),
    ):
        if not iface.items_tree.get(sock_name):
            s = iface.new_socket(name=sock_name, in_out='INPUT', socket_type='NodeSocketFloat')
            s.default_value = default_val

    grp_in = next((n for n in ng.nodes if n.type == 'GROUP_INPUT'), None)
    if grp_in is None:
        grp_in = ng.nodes.new('NodeGroupInput')

    # Build internal UV0 -> XingHen UV transform
    # U: (u - 0.5) * UVScaleX - UVpositionX + 0.5
    # V: (v - 0.5) * UVScaleY + UVpositionY + 0.5
    uv0 = ng.nodes.new('ShaderNodeUVMap')
    uv0.uv_map = "UV0"
    uv0.location = (-1600, 0)
    sep0 = ng.nodes.new('ShaderNodeSeparateXYZ')
    sep0.location = (-1420, 0)
    ng.links.new(uv0.outputs['UV'], sep0.inputs['Vector'])

    def _math(op, x, y):
        n = ng.nodes.new('ShaderNodeMath')
        n.operation = op
        n.location = (x, y)
        return n

    sub_u = _math('SUBTRACT', -1240, 120); sub_u.inputs[1].default_value = 0.5
    mul_u = _math('MULTIPLY', -1080, 120)
    sub_px = _math('SUBTRACT', -920, 120)
    add_u = _math('ADD', -760, 120); add_u.inputs[1].default_value = 0.5
    ng.links.new(sep0.outputs['X'], sub_u.inputs[0])
    ng.links.new(sub_u.outputs['Value'], mul_u.inputs[0])
    ng.links.new(grp_in.outputs["UVScaleX"], mul_u.inputs[1])
    ng.links.new(mul_u.outputs['Value'], sub_px.inputs[0])
    ng.links.new(grp_in.outputs["UVpositionX"], sub_px.inputs[1])
    ng.links.new(sub_px.outputs['Value'], add_u.inputs[0])

    sub_v = _math('SUBTRACT', -1240, -120); sub_v.inputs[1].default_value = 0.5
    mul_v = _math('MULTIPLY', -1080, -120)
    add_py = _math('ADD', -920, -120)
    add_fv = _math('ADD', -760, -120); add_fv.inputs[1].default_value = 0.5
    ng.links.new(sep0.outputs['Y'], sub_v.inputs[0])
    ng.links.new(sub_v.outputs['Value'], mul_v.inputs[0])
    ng.links.new(grp_in.outputs["UVScaleY"], mul_v.inputs[1])
    ng.links.new(mul_v.outputs['Value'], add_py.inputs[0])
    ng.links.new(grp_in.outputs["UVpositionY"], add_py.inputs[1])
    ng.links.new(add_py.outputs['Value'], add_fv.inputs[0])

    comb = ng.nodes.new('ShaderNodeCombineXYZ')
    comb.location = (-440, 0)
    ng.links.new(add_u.outputs['Value'], comb.inputs['X'])
    ng.links.new(add_fv.outputs['Value'], comb.inputs['Y'])

    # Angle = -2 * pi * Rotation Angle (0-1)
    mul_ang = _math('MULTIPLY', -440, -180)
    mul_ang.inputs[1].default_value = -2.0 * math.pi
    ng.links.new(grp_in.outputs["Rotation Angle (0-1)"], mul_ang.inputs[0])

    vrot = ng.nodes.new('ShaderNodeVectorRotate')
    vrot.rotation_type = 'Z_AXIS'
    vrot.location = (-260, 0)
    vrot.inputs['Center'].default_value = (0.5, 0.5, 0.0)
    ng.links.new(comb.outputs['Vector'], vrot.inputs['Vector'])
    ng.links.new(mul_ang.outputs['Value'], vrot.inputs['Angle'])

    uv_out_sock = vrot.outputs['Vector']

    # Wire transformed UV and set CLIP on all star image textures
    tex_nodes = [n for n in ng.nodes if n.type == 'TEX_IMAGE']
    for tn in tex_nodes:
        tn.extension = 'CLIP'
        ng.links.new(uv_out_sock, tn.inputs["Vector"])

    # If custom star texture (e.g. T_6XingStar02_D), load and assign it to the matching slot
    if is_custom_star and folder:
        custom_img = None
        for root_f, _, files_f in os.walk(folder):
            if "__MACOSX" in root_f:
                continue
            for fn in files_f:
                if os.path.splitext(fn)[0].lower() == star_low:
                    custom_img = load_image_safely(os.path.join(root_f, fn), "_D")
                    break
            if custom_img is not None:
                break
        if custom_img is not None:
            for tn in tex_nodes:
                img_low = tn.image.name.lower() if tn.image else ""
                if ("3xingstar" in star_low and "3xingstar" in img_low) or \
                   ("5xingstar" in star_low and "5xingstar" in img_low) or \
                   ("6xingstar" in star_low and "6xingstar" in img_low):
                    tn.image = custom_img

    # Replace Transparent BSDF with Base Shader and multiply Fac by Side Mask & UV bounds
    grp_out = next((n for n in ng.nodes if n.type == 'GROUP_OUTPUT'), None)
    if grp_out and grp_out.inputs.get("Shader") and grp_out.inputs["Shader"].links:
        final_mix = grp_out.inputs["Shader"].links[0].from_node
        if final_mix.type == 'MIX_SHADER':
            # Shader[1] was Transparent BSDF -> replace with Base Shader
            for lk in list(final_mix.inputs[1].links):
                ng.links.remove(lk)
            ng.links.new(grp_in.outputs["Base Shader"], final_mix.inputs[1])

            fac_in = final_mix.inputs[0]
            if fac_in.links:
                orig_fac_sock = fac_in.links[0].from_socket
                ng.links.remove(fac_in.links[0])

                # 1. UV [0.005, 0.995] bounds mask
                sep_uv = ng.nodes.new('ShaderNodeSeparateXYZ')
                sep_uv.location = (final_mix.location.x - 680, final_mix.location.y + 320)
                ng.links.new(uv_out_sock, sep_uv.inputs['Vector'])

                ux_gt0 = _math('GREATER_THAN', final_mix.location.x - 520, final_mix.location.y + 380); ux_gt0.inputs[1].default_value = 0.005
                ux_lt1 = _math('LESS_THAN', final_mix.location.x - 520, final_mix.location.y + 320); ux_lt1.inputs[1].default_value = 0.995
                uy_gt0 = _math('GREATER_THAN', final_mix.location.x - 520, final_mix.location.y + 260); uy_gt0.inputs[1].default_value = 0.005
                uy_lt1 = _math('LESS_THAN', final_mix.location.x - 520, final_mix.location.y + 200); uy_lt1.inputs[1].default_value = 0.995
                ng.links.new(sep_uv.outputs['X'], ux_gt0.inputs[0])
                ng.links.new(sep_uv.outputs['X'], ux_lt1.inputs[0])
                ng.links.new(sep_uv.outputs['Y'], uy_gt0.inputs[0])
                ng.links.new(sep_uv.outputs['Y'], uy_lt1.inputs[0])

                mul_ux = _math('MULTIPLY', final_mix.location.x - 360, final_mix.location.y + 350)
                mul_uy = _math('MULTIPLY', final_mix.location.x - 360, final_mix.location.y + 230)
                mul_uv = _math('MULTIPLY', final_mix.location.x - 220, final_mix.location.y + 290)
                ng.links.new(ux_gt0.outputs['Value'], mul_ux.inputs[0])
                ng.links.new(ux_lt1.outputs['Value'], mul_ux.inputs[1])
                ng.links.new(uy_gt0.outputs['Value'], mul_uy.inputs[0])
                ng.links.new(uy_lt1.outputs['Value'], mul_uy.inputs[1])
                ng.links.new(mul_ux.outputs['Value'], mul_uv.inputs[0])
                ng.links.new(mul_uy.outputs['Value'], mul_uv.inputs[1])

                # 2. Internal Side Mask via UV3 & XingHenPosition
                uv3 = ng.nodes.new('ShaderNodeUVMap')
                uv3.uv_map = "UV3"
                uv3.location = (final_mix.location.x - 840, final_mix.location.y + 80)
                sep3 = ng.nodes.new('ShaderNodeSeparateXYZ')
                sep3.location = (final_mix.location.x - 680, final_mix.location.y + 80)
                ng.links.new(uv3.outputs['UV'], sep3.inputs['Vector'])

                uv3_gt = _math('GREATER_THAN', final_mix.location.x - 520, final_mix.location.y + 110); uv3_gt.inputs[1].default_value = 0.5
                uv3_lt = _math('LESS_THAN', final_mix.location.x - 520, final_mix.location.y + 40); uv3_lt.inputs[1].default_value = 0.5
                ng.links.new(sep3.outputs['X'], uv3_gt.inputs[0])
                ng.links.new(sep3.outputs['X'], uv3_lt.inputs[0])

                is_both = _math('LESS_THAN', final_mix.location.x - 520, final_mix.location.y - 40); is_both.inputs[1].default_value = 0.25
                is_neg = _math('GREATER_THAN', final_mix.location.x - 520, final_mix.location.y - 110); is_neg.inputs[1].default_value = 0.749
                ng.links.new(grp_in.outputs["XingHenPosition"], is_both.inputs[0])
                ng.links.new(grp_in.outputs["XingHenPosition"], is_neg.inputs[0])

                mix_lr = ng.nodes.new('ShaderNodeMix')
                mix_lr.data_type = 'FLOAT'
                mix_lr.location = (final_mix.location.x - 360, final_mix.location.y + 60)
                ng.links.new(is_neg.outputs['Value'], mix_lr.inputs['Factor'])
                ng.links.new(uv3_gt.outputs['Value'], mix_lr.inputs['A'])
                ng.links.new(uv3_lt.outputs['Value'], mix_lr.inputs['B'])

                mix_both = ng.nodes.new('ShaderNodeMix')
                mix_both.data_type = 'FLOAT'
                mix_both.location = (final_mix.location.x - 220, final_mix.location.y + 60)
                mix_both.inputs['B'].default_value = 1.0
                ng.links.new(is_both.outputs['Value'], mix_both.inputs['Factor'])
                ng.links.new(mix_lr.outputs['Result'], mix_both.inputs['A'])

                mul_side = _math('MULTIPLY', final_mix.location.x - 100, final_mix.location.y + 180)
                ng.links.new(mul_uv.outputs['Value'], mul_side.inputs[0])
                ng.links.new(mix_both.outputs['Result'], mul_side.inputs[1])

                mul_mask = _math('MULTIPLY', final_mix.location.x - 20, final_mix.location.y + 120)
                mul_mask.use_clamp = True
                ng.links.new(orig_fac_sock, mul_mask.inputs[0])
                ng.links.new(mul_side.outputs['Value'], mul_mask.inputs[1])
                ng.links.new(mul_mask.outputs['Value'], fac_in)

    return ng


def apply_wuwa_tacet_mark_decal(mat, mat_json_info: dict, folder: str = "", recursive_images=None) -> bool:
    """
    Wires a self-contained 'Tacet Mark Decal' (XingHen) overlay onto a Wuthering Waves
    material whose Material Instance JSON has 'UseXingHen': true.
    """
    import bpy

    if not mat or not mat.use_nodes or not mat.node_tree:
        return False

    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links

    star_tex_stem = (mat_json_info.get("star_tex") or "").strip()
    ng = _get_or_create_tacet_mark_decal_group(star_tex_stem, folder=folder, recursive_images=recursive_images)
    if ng is None:
        return False

    scalars = mat_json_info.get("scalars", {}) or {}
    pos_x = float(scalars.get("UVpositionX", 0.0))
    pos_y = float(scalars.get("UVpositionY", 0.0))
    scale_x = float(scalars.get("UVScaleX", 1.0))
    scale_y = float(scalars.get("UVScaleY", 1.0))
    rot_01 = float(scalars.get("Rotation Angle (0-1) (S)", 0.0)) % 1.0
    xinghen_pos = float(scalars.get("XingHenPosition", 0.5))

    # Determine star type slider: 0 = 3 Star, 1 = 5 Star, 2 = 6 Star
    star_low = star_tex_stem.lower()
    if "3xingstar" in star_low:
        tex_slider = 0.0
    elif "6xingstar" in star_low:
        tex_slider = 2.0
    else:
        tex_slider = 1.0

    # Clean up existing XingHen helper nodes if re-applying (preserve Base Shader connection)
    decal_node = next(
        (n for n in nodes if n.type == 'GROUP' and n.node_tree and n.node_tree.name.startswith("Tacet Mark Decal")),
        None,
    )
    out_node = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    if out_node is None:
        out_node = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if out_node is None:
        return False

    base_shader_sock = None
    if decal_node is not None:
        if decal_node.inputs.get("Base Shader") and decal_node.inputs["Base Shader"].links:
            base_shader_sock = decal_node.inputs["Base Shader"].links[0].from_socket
    else:
        if out_node.inputs.get("Surface") and out_node.inputs["Surface"].links:
            base_shader_sock = out_node.inputs["Surface"].links[0].from_socket

    # Remove any old external XingHen helper nodes
    for n in list(nodes):
        if n.get("ww_xinghen_node") and n != decal_node:
            nodes.remove(n)

    if decal_node is None:
        decal_node = nodes.new('ShaderNodeGroup')
        decal_node.name = "Tacet Mark Decal"
        decal_node.label = "Tacet Mark Decal"
    decal_node.node_tree = ng
    decal_node["ww_xinghen_node"] = True
    decal_node.location = (out_node.location.x - 260, out_node.location.y - 120)

    for inp_name, val in (
        ("Texture Slider", tex_slider),
        ("UVpositionX", pos_x),
        ("UVpositionY", pos_y),
        ("UVScaleX", scale_x),
        ("UVScaleY", scale_y),
        ("Rotation Angle (0-1)", rot_01),
        ("XingHenPosition", xinghen_pos),
    ):
        sock = decal_node.inputs.get(inp_name)
        if sock is not None:
            for lk in list(sock.links):
                links.remove(lk)
            sock.default_value = val

    if base_shader_sock is not None:
        links.new(base_shader_sock, decal_node.inputs['Base Shader'])
    links.new(decal_node.outputs['Shader'], out_node.inputs['Surface'])
    return True
