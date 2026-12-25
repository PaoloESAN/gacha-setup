import glob
import os
import re
import shutil
import tempfile
import zipfile

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ImportHelper

from setup_wizard.domain.game_types import GameType
from setup_wizard.operators.genshin_import_character_model import (
    SHADER_COLOR_ATTRIBUTE_NAME,
    _execute_fbx_import,
    clear_armature_pose,
    is_rigging_disabled,
    reorient_armature_bones,
)
from setup_wizard.import_order import (
    CHARACTER_MODEL_FOLDER_FILE_PATH,
    NextStepInvoker,
    cache_using_cache_key,
    get_cache,
    set_active_character_directory,
)
from setup_wizard.setup_wizard_operator_base_classes import CustomOperatorProperties
from setup_wizard.utils import material_utils


def _get_milastra_assets_dir():
    setup_wizard_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(setup_wizard_root, "assets", "milastra")


def _resolve_selected_folder(filepath: str, directory: str, file_directory: str) -> str:
    for candidate in (filepath, directory, file_directory):
        if not candidate:
            continue
        if os.path.isdir(candidate):
            return os.path.normpath(candidate)
        parent = os.path.dirname(candidate)
        if parent and os.path.isdir(parent):
            return os.path.normpath(parent)
    return ""


def _detect_exclusive_outfit_gender(extract_dir: str, requested_gender: str) -> str:
    """Auto-detect BOY or GIRL from FBX filenames and Beyd_Avatar_* core assets."""
    all_fbxs = [
        os.path.basename(f).lower()
        for f in glob.glob(os.path.join(extract_dir, "**", "*.fbx"), recursive=True)
        if not os.path.basename(f).startswith("._")
    ]
    girl_re = re.compile(r"(?:^|[^a-z])(girl|female|woman|manekina)(?:[^a-z]|$)")
    boy_re = re.compile(r"(?:^|[^a-z])(boy|male|man|manekin)(?:[^a-z]|$)")
    has_boy_fbx = any(boy_re.search(name) for name in all_fbxs)
    has_girl_fbx = any(girl_re.search(name) for name in all_fbxs)
    if has_boy_fbx and not has_girl_fbx:
        return "BOY"
    if has_girl_fbx and not has_boy_fbx:
        return "GIRL"

    core_parts = ("basebody", "top", "bottom", "hair", "shoe", "face", "glove", "dress", "coat")
    boy_core = 0
    girl_core = 0
    for _, _, files in os.walk(extract_dir):
        for fname in files:
            if fname.startswith("._"):
                continue
            f_low = fname.lower()
            if not f_low.startswith("beyd_avatar_"):
                continue
            if not any(f"_{p}_" in f_low for p in core_parts):
                continue
            if f_low.startswith("beyd_avatar_boy_"):
                boy_core += 1
            elif f_low.startswith("beyd_avatar_girl_"):
                girl_core += 1
    if boy_core > 0 and girl_core == 0:
        return "BOY"
    if girl_core > 0 and boy_core == 0:
        return "GIRL"

    if requested_gender in ("GIRL", "BOY"):
        return requested_gender
    return "BOY" if boy_core > girl_core else "GIRL"


def _copy_basebody_assets(extract_dir: str, gender: str):
    assets_dir = _get_milastra_assets_dir()
    prefix = "Beyd_Avatar_Boy_BaseBody_Common" if gender == "BOY" else "Beyd_Avatar_Girl_BaseBody_Common"

    existing_fbxs = [
        f for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*.fbx"), recursive=True))
        if not os.path.basename(f).startswith("._")
    ]
    existing_complete_fbx = next(
        (
            f for f in existing_fbxs
            if any(k in os.path.basename(f).lower() for k in ("outfit", "basebody"))
        ),
        None,
    )

    if existing_complete_fbx:
        # Complete character FBX (e.g. Beyd_Avatar_Girl_Outfit.fbx / Beyd_Avatar_Boy_Outfit.fbx)
        # already includes BaseBody + Face + Skeleton. Do NOT inject duplicate BaseBody/Face FBXs.
        fbx_dst = existing_complete_fbx
    else:
        fbx_src = os.path.join(assets_dir, f"{prefix}.fbx")
        if not os.path.isfile(fbx_src):
            raise FileNotFoundError(f"Missing Milastra BaseBody FBX: {fbx_src}")
        fbx_dst = os.path.join(extract_dir, f"{prefix}.fbx")
        shutil.copy2(fbx_src, fbx_dst)

        existing_face_fbx = [
            f for f in existing_fbxs
            if "face" in os.path.basename(f).lower()
        ]
        face_fbx_src = os.path.join(assets_dir, "Face_P0146.fbx")
        if not existing_face_fbx and os.path.isfile(face_fbx_src):
            shutil.copy2(face_fbx_src, os.path.join(extract_dir, "Face_P0146.fbx"))

    tex_src = os.path.join(assets_dir, f"{prefix}_01_Tex_Diffuse.png")
    if os.path.isfile(tex_src):
        existing_tex = glob.glob(
            os.path.join(extract_dir, "**", "*BaseBody*Diffuse*.png"),
            recursive=True,
        )
        if not existing_tex:
            shutil.copy2(tex_src, os.path.join(extract_dir, f"{prefix}_01_Tex_Diffuse.png"))

    existing_face_sdf = glob.glob(
        os.path.join(extract_dir, "**", "*Face*SDF*.png"),
        recursive=True,
    )
    face_sdf_src = os.path.join(assets_dir, "Beyd_Avatar_Girl_Face_Tex_SDF.png")
    if not existing_face_sdf and os.path.isfile(face_sdf_src):
        shutil.copy2(face_sdf_src, os.path.join(extract_dir, "Beyd_Avatar_Girl_Face_Tex_SDF.png"))

    existing_face_diff = glob.glob(
        os.path.join(extract_dir, "**", "*Face*Diffuse*.png"),
        recursive=True,
    )
    face_diff_src = os.path.join(assets_dir, "Beyd_Avatar_Girl_Face_P0144_01_Tex_Diffuse.png")
    if not existing_face_diff and os.path.isfile(face_diff_src):
        shutil.copy2(face_diff_src, os.path.join(extract_dir, "Beyd_Avatar_Girl_Face_P0144_01_Tex_Diffuse.png"))

    return fbx_dst


def _remove_opposite_gender_files(extract_dir: str, gender: str):
    opposite_dir = "boy" if gender == "GIRL" else "girl"
    target_dir = "girl" if gender == "GIRL" else "boy"
    has_target_dir = any(
        d.lower() == target_dir
        for _, dirs, _ in os.walk(extract_dir)
        for d in dirs
    )
    if has_target_dir:
        for root, dirs, _ in os.walk(extract_dir, topdown=True):
            for d in list(dirs):
                if d.lower() == opposite_dir:
                    try:
                        shutil.rmtree(os.path.join(root, d))
                    except OSError:
                        pass
                    dirs.remove(d)

    target_prefix = "Beyd_Avatar_Girl_" if gender == "GIRL" else "Beyd_Avatar_Boy_"
    opposite_prefix = "Beyd_Avatar_Boy_" if gender == "GIRL" else "Beyd_Avatar_Girl_"

    # Collect part categories (e.g. "basebody", "top", "bottom", "hair", "shoe") that have
    # same-gender files so we only delete opposite-gender files when a same-gender counterpart
    # actually exists (preserving cross-gender/unisex parts like Pupil, Eyebrow, Backwear, etc.).
    target_parts = {"basebody"}
    for _, _, files in os.walk(extract_dir):
        for fname in files:
            if fname.startswith(target_prefix):
                rest = fname[len(target_prefix):]
                part = rest.split("_", 1)[0].lower()
                if part:
                    target_parts.add(part)

    for root, _, files in os.walk(extract_dir):
        for fname in files:
            if fname.startswith(opposite_prefix):
                f_low = fname.lower()
                if any(k in f_low for k in ("pupil", "eyebrow", "face", "eye", "eyelash")):
                    continue
                rest = fname[len(opposite_prefix):]
                part = rest.split("_", 1)[0].lower()
                if part not in target_parts:
                    continue
                try:
                    os.remove(os.path.join(root, fname))
                except OSError:
                    pass


def _merge_sub_armature_into_base(base_arm, sub_arm, new_meshes):
    from mathutils import Vector
    base_scale = base_arm.matrix_world.to_scale()
    sub_scale = sub_arm.matrix_world.to_scale()
    applied_delta = None
    # Some standalone assets (e.g. Face_P0146.fbx, Pupil_P0466.fbx) are exported at 1.0
    # meter scale while BaseBody FBXs are 0.01; align sub_arm scale & head height before join.
    scale_mismatch = (
        abs(base_scale.x) > 1e-6
        and abs(sub_scale.x / base_scale.x) > 10.0
    )
    if scale_mismatch:
        ratio = base_scale.x / sub_scale.x
        sub_arm.scale = (
            sub_arm.scale.x * ratio,
            sub_arm.scale.y * ratio,
            sub_arm.scale.z * ratio,
        )
    else:
        ratio = 1.0

    base_head = base_arm.data.bones.get("Bip001 Head")
    sub_head = sub_arm.data.bones.get("Bip001 Head")
    if base_head and sub_head and "Bip001 L Calf" not in sub_arm.data.bones:
        base_head_w = base_arm.matrix_world @ base_head.head_local
        sub_head_w = sub_arm.matrix_world @ sub_head.head_local
        if (sub_head_w.z * ratio) > (0.5 * base_head_w.z):
            dz = base_head_w.z - (sub_head_w.z * ratio)
            dy = 0.0
            face_mesh = next((m for m in new_meshes if "face" in m.name.lower()), None)
            ear_mesh = next((o for o in bpy.data.objects if o.type == "MESH" and o.parent == base_arm and "earwear" in o.name.lower()), None)
            if face_mesh and ear_mesh:
                ear_pts = [ear_mesh.matrix_world @ Vector(c) for c in ear_mesh.bound_box]
                ear_min_y = min(p.y for p in ear_pts)
                ear_ctr_z = 0.5 * (min(p.z for p in ear_pts) + max(p.z for p in ear_pts))
                face_max_y = max((face_mesh.matrix_world @ Vector(c)).y for c in face_mesh.bound_box) * ratio
                dy = (ear_min_y + 0.0082 * abs(base_scale.x)) - face_max_y
                dz = ear_ctr_z - (sub_head_w.z * ratio + 0.0516 * abs(base_scale.x))
            delta = Vector((0.0, dy, dz))
            if delta.length > 0.005 * abs(base_scale.x):
                sub_arm.location += delta
                applied_delta = delta
        else:
            # Local-origin sub-armatures (e.g. Pupil, Eyebrow, Headwear) have their meshes
            # at world head height while their bones sit near origin; shift edit bones only.
            bone_delta_w = base_head_w - (sub_head_w * ratio)
            bpy.context.view_layer.update()
            bone_delta_local = sub_arm.matrix_world.inverted().to_3x3() @ bone_delta_w
            bpy.ops.object.select_all(action="DESELECT")
            sub_arm.select_set(True)
            bpy.context.view_layer.objects.active = sub_arm
            bpy.ops.object.mode_set(mode="EDIT")
            for eb in sub_arm.data.edit_bones:
                eb.head += bone_delta_local
                eb.tail += bone_delta_local
            bpy.ops.object.mode_set(mode="OBJECT")

    bpy.context.view_layer.update()
    base_inv = base_arm.matrix_world.inverted()
    for mesh in new_meshes:
        mw = mesh.matrix_world.copy()
        mesh.parent = base_arm
        mesh.matrix_parent_inverse = base_inv
        mesh.matrix_world = mw
        for mod in mesh.modifiers:
            if mod.type == "ARMATURE":
                mod.object = base_arm

    bpy.ops.object.select_all(action="DESELECT")
    sub_arm.select_set(True)
    base_arm.select_set(True)
    bpy.context.view_layer.objects.active = base_arm
    bpy.ops.object.join()
    return applied_delta


def _cleanup_duplicate_bones(base_arm):
    bpy.ops.object.select_all(action="DESELECT")
    base_arm.select_set(True)
    bpy.context.view_layer.objects.active = base_arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        edit_bones = base_arm.data.edit_bones
        dup_pattern = re.compile(r"^(.+)\.(\d{3})$")
        to_delete = []
        for bone in list(edit_bones):
            match = dup_pattern.match(bone.name)
            if match and match.group(1) in edit_bones:
                canonical = edit_bones[match.group(1)]
                for child in list(bone.children):
                    child.parent = canonical
                to_delete.append(bone)
        for bone in to_delete:
            edit_bones.remove(bone)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def _rename_mesh_color_attributes(target_name: str):
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.color_attributes:
            if target_name in obj.data.color_attributes:
                continue
            for attr in obj.data.color_attributes:
                if attr.name.lower() in ("attribute", "col", "color", "col0", "color0", "vertexcolor"):
                    attr.name = target_name
                    break


def _find_extract_dir_for_milastra():
    scene = getattr(bpy.context, "scene", None)
    if scene and scene.get("setup_wizard_temp_extract_dir"):
        d = scene.get("setup_wizard_temp_extract_dir")
        if d and os.path.isdir(d):
            return d
    try:
        from setup_wizard.import_order import get_active_character_directory
        active_dir = get_active_character_directory()
        if active_dir and os.path.isdir(active_dir):
            return active_dir
    except Exception:
        pass
    for img in bpy.data.images:
        fp = getattr(img, "filepath", "") or ""
        if fp and "milastra_" in fp.lower():
            p = fp
            while p and os.path.basename(p).lower() != "" and not os.path.basename(p).lower().startswith("milastra_"):
                p = os.path.dirname(p)
            if p and os.path.isdir(p):
                return p
    return ""


def _is_milastra_scene() -> bool:
    if getattr(bpy.context.scene, "game_type_dropdown", "") == "MILASTRA_WONDERLAND":
        return True
    for img in bpy.data.images:
        if "beyd_avatar_" in img.name.lower():
            return True
    for obj in bpy.data.objects:
        if "beyd_avatar_" in obj.name.lower():
            return True
    return False


_PRIMOTOON_PLACEHOLDER_OUTLINE_RGBS = (
    (1.0, 0.0, 0.0),   # Outline Color 1 default (pure red)
    (0.8, 1.0, 0.0),   # Outline Color 2 default (neon yellow-green)
    (0.0, 1.0, 0.4),   # Outline Color 3 default (neon green)
    (0.0, 0.4, 1.0),   # Outline Color 4 default (neon blue)
    (0.8, 0.0, 1.0),   # Outline Color 5 default (neon magenta)
)


def _is_placeholder_outline_color(val) -> bool:
    try:
        r, g, b = float(val[0]), float(val[1]), float(val[2])
    except Exception:
        return False
    for pr, pg, pb in _PRIMOTOON_PLACEHOLDER_OUTLINE_RGBS:
        if abs(r - pr) < 0.03 and abs(g - pg) < 0.03 and abs(b - pb) < 0.03:
            return True
    return False


def _is_pure_white_face_diffuse(img) -> bool:
    """Return True if the Face_Diffuse image is the untinted pure-white fallback asset."""
    try:
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0 or not img.pixels:
            return False
        # Sample near cheek/chin area (center x, ~30% from bottom in Blender's bottom-up pixel array)
        idx = ((int(h * 0.3) * w) + (w // 2)) * 4
        r, g, b = img.pixels[idx], img.pixels[idx + 1], img.pixels[idx + 2]
        return r > 0.985 and g > 0.985 and b > 0.985
    except Exception:
        return False


def _fix_milastra_sub_materials(extract_dir):
    """Give _Sub01 / _Sub02 meshes their own material copy with matching SubXX Diffuse/Lightmap."""
    if not extract_dir or not os.path.isdir(extract_dir):
        return
    sub_re = re.compile(r"^(.*?)_(Sub\d+)(?:_.*)?$", re.IGNORECASE)
    mat_cache = {}
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        m = sub_re.match(obj.name)
        if not m:
            continue
        prefix_part, sub_tag = m.group(1), m.group(2)
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
                continue
            if "outlines" in mat.name.lower():
                continue
            diff_node = mat.node_tree.nodes.get("Main_Diffuse")
            if not diff_node or not getattr(diff_node, "image", None):
                continue
            if sub_tag.lower() in diff_node.image.name.lower():
                continue
            cache_key = (mat.name, prefix_part.lower(), sub_tag.lower())
            if cache_key in mat_cache:
                slot.material = mat_cache[cache_key]
                continue
            diff_matches = glob.glob(
                os.path.join(extract_dir, "**", f"*{prefix_part}*{sub_tag}*Diffuse*.png"),
                recursive=True,
            )
            lm_matches = glob.glob(
                os.path.join(extract_dir, "**", f"*{prefix_part}*{sub_tag}*Lightmap*.png"),
                recursive=True,
            )
            if not diff_matches:
                continue
            new_mat = mat.copy()
            new_mat.name = f"{mat.name}_{sub_tag}"
            n_diff = new_mat.node_tree.nodes.get("Main_Diffuse")
            diff_img = bpy.data.images.load(diff_matches[0], check_existing=True)
            try:
                diff_img.alpha_mode = "CHANNEL_PACKED"
            except Exception:
                pass
            if n_diff:
                n_diff.image = diff_img
            lm_img = None
            n_lm = new_mat.node_tree.nodes.get("Main_Lightmap")
            if n_lm and lm_matches:
                lm_img = bpy.data.images.load(lm_matches[0], check_existing=True)
                try:
                    lm_img.colorspace_settings.name = "Non-Color"
                    lm_img.alpha_mode = "CHANNEL_PACKED"
                except Exception:
                    pass
                n_lm.image = lm_img
            slot.material = new_mat
            mat_cache[cache_key] = new_mat

            # Also clone the corresponding Outlines material and remap Outlines GN modifier sockets
            old_outline_mat = bpy.data.materials.get(f"{mat.name} Outlines")
            new_outline_mat = None
            if old_outline_mat:
                out_name = f"{new_mat.name} Outlines"
                new_outline_mat = bpy.data.materials.get(out_name)
                if new_outline_mat is None:
                    new_outline_mat = old_outline_mat.copy()
                    new_outline_mat.name = out_name
                    if new_outline_mat.node_tree:
                        on_diff = new_outline_mat.node_tree.nodes.get("Main_Diffuse")
                        if on_diff:
                            on_diff.image = diff_img
                        on_lm = new_outline_mat.node_tree.nodes.get("Main_Lightmap")
                        if on_lm and lm_img:
                            on_lm.image = lm_img

            try:
                from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property
                for mod in obj.modifiers:
                    if mod.type != "NODES" or not mod.node_group:
                        continue
                    for item in mod.node_group.interface.items_tree:
                        if item.item_type != "SOCKET" or item.in_out != "INPUT":
                            continue
                        if getattr(item, "socket_type", "") != "NodeSocketMaterial":
                            continue
                        cur_val = get_modifier_property(mod, item.identifier)
                        if cur_val == mat:
                            set_modifier_property(mod, item.identifier, new_mat)
                        elif old_outline_mat and new_outline_mat and cur_val == old_outline_mat:
                            set_modifier_property(mod, item.identifier, new_outline_mat)
            except Exception as ex_mod:
                print(f"[MILASTRA] Notice remapping SubXX outline sockets on {obj.name}: {ex_mod}")


def _fix_milastra_missing_mat_json_defaults():
    """Fix placeholder rainbow Outlines (including Face Outlines), Eyebrow outlines, and orange BaseBody."""
    extract_dir = _find_extract_dir_for_milastra()
    has_mat_json = bool(
        extract_dir and glob.glob(os.path.join(extract_dir, "**", "*_Mat.json"), recursive=True)
    )

    skin_rgba = (1.0, 0.76, 0.62, 1.0)
    # Linear equivalent of Genshin/Milastra Face _OutlineColor sRGB (0.625, 0.329, 0.303)
    face_outline_rgba = (0.34, 0.088, 0.074, 1.0)
    dark_outline = (0.12, 0.07, 0.07, 1.0)

    # 0. Remove Outlines modifiers from Eyebrow / Eyelash / Pupil meshes
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        o_low = obj.name.lower()
        if any(k in o_low for k in ("eyebrow", "eyelash", "pupil")):
            for mod in list(obj.modifiers):
                if mod.type == "NODES" and "outline" in mod.name.lower():
                    try:
                        obj.modifiers.remove(mod)
                    except Exception:
                        pass

    for mat in bpy.data.materials:
        if not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        nt = mat.node_tree
        m_low = mat.name.lower()
        pt = nt.nodes.get("PrimoToon")

        # 1. Replace placeholder rainbow Outline Color defaults on ANY outline material (including Face Outlines),
        #    and darken any raw Main_Diffuse -> Outline Color links so outlines are actually visible on light parts.
        if "outlines" in m_low and pt:
            diff_node = nt.nodes.get("Main_Diffuse")
            is_face_outline = "face" in m_low
            is_basebody_outline = "basebody body" in m_low
            is_basebody_mask = (
                is_basebody_outline
                and diff_node
                and getattr(diff_node, "image", None)
                and "basebody_common" in diff_node.image.name.lower()
            )

            # Helper to get or create a darkened Hue/Sat/Val node from Main_Diffuse.Color
            def _get_darkened_diffuse_out():
                if not diff_node or not getattr(diff_node, "image", None) or "Color" not in diff_node.outputs:
                    return None
                hsv = nt.nodes.get("Milastra_Outline_Darken")
                if hsv is None:
                    hsv = nt.nodes.new("ShaderNodeHueSaturation")
                    hsv.name = "Milastra_Outline_Darken"
                    hsv.label = "Milastra Outline Darken"
                    hsv.location = (diff_node.location.x + 220, diff_node.location.y - 120)
                    hsv.inputs["Hue"].default_value = 0.5
                    hsv.inputs["Saturation"].default_value = 1.25
                    hsv.inputs["Value"].default_value = 0.14
                    nt.links.new(diff_node.outputs["Color"], hsv.inputs["Color"])
                return hsv.outputs["Color"]

            for inp in pt.inputs:
                if not inp.name.startswith("Outline Color"):
                    continue
                # Case A: Already linked directly to Main_Diffuse.Color (bright/invisible!) -> route through darken node
                if inp.links:
                    src_node = inp.links[0].from_node
                    if src_node == diff_node:
                        dark_out = _get_darkened_diffuse_out()
                        if dark_out is not None:
                            try:
                                for l in list(inp.links):
                                    nt.links.remove(l)
                                nt.links.new(dark_out, inp)
                            except Exception:
                                pass
                    continue

                if not hasattr(inp, "default_value"):
                    continue

                # Case B: Unlinked Face/Body outline with raw sRGB (0.625, 0.329, 0.303) -> linearize to crisp warm brown
                if (is_face_outline or is_basebody_outline):
                    try:
                        r, g, b = float(inp.default_value[0]), float(inp.default_value[1]), float(inp.default_value[2])
                        if abs(r - 0.625) < 0.03 and abs(g - 0.329) < 0.03 and abs(b - 0.303) < 0.03:
                            inp.default_value = face_outline_rgba
                            continue
                    except Exception:
                        pass

                # Case C: Unlinked placeholder rainbow sentinel colors
                if has_mat_json and not _is_placeholder_outline_color(inp.default_value):
                    continue
                try:
                    if is_face_outline or is_basebody_mask:
                        inp.default_value = face_outline_rgba
                    else:
                        dark_out = _get_darkened_diffuse_out()
                        if dark_out is not None:
                            nt.links.new(dark_out, inp)
                        else:
                            inp.default_value = dark_outline
                except Exception:
                    pass

        # 2. Fix BaseBody orange mask texture when no Mat.json was imported
        if not has_mat_json and "basebody body" in m_low and "outlines" not in m_low and pt:
            diff_node = nt.nodes.get("Main_Diffuse")
            if diff_node and getattr(diff_node, "image", None) and "basebody_common" in diff_node.image.name.lower():
                diff_in = pt.inputs.get("Diffuse Color")
                if diff_in and not nt.nodes.get("Milastra_Body_Skin_Color"):
                    rgb = nt.nodes.new("ShaderNodeRGB")
                    rgb.name = "Milastra_Body_Skin_Color"
                    rgb.location = (diff_node.location.x + 220, diff_node.location.y)
                    rgb.outputs[0].default_value = skin_rgba
                    for l in list(diff_in.links):
                        nt.links.remove(l)
                    nt.links.new(rgb.outputs[0], diff_in)
            for inp in pt.inputs:
                if inp.name in ("Toggle Lightmap AO", "Toggle Shadow Ramp") and not inp.links:
                    try:
                        inp.default_value = False
                    except Exception:
                        pass


def _restore_milastra_face_shadow():
    """Ensure Shadow Alpha.Face_Shadow uses PrimoToon's Face_Shadow mask rather than an SDF lightmap."""
    shadow_alpha = bpy.data.node_groups.get("Shadow Alpha")
    fs_node = shadow_alpha.nodes.get("Face_Shadow") if shadow_alpha else None
    if not fs_node:
        return
    cur_img = getattr(fs_node, "image", None)
    if cur_img and not any(k in cur_img.name.lower() for k in ("sdf", "facelightmap", "face_lightmap")):
        return

    fs_img = bpy.data.images.get("Avatar_Tex_Face_Shadow.png")
    if fs_img is None:
        shader_blend = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "shaders",
            "gi",
            "HoYoverse - PrimoToon v4.0.blend",
        )
        if os.path.isfile(shader_blend):
            with bpy.data.libraries.load(shader_blend, link=False) as (df, dt):
                if "Avatar_Tex_Face_Shadow.png" in df.images:
                    dt.images = ["Avatar_Tex_Face_Shadow.png"]
            fs_img = bpy.data.images.get("Avatar_Tex_Face_Shadow.png")

    if fs_img:
        try:
            fs_img.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
        fs_node.image = fs_img


def _is_orange_mask_image(img) -> bool:
    """Return True if an image is the (255, 128, 0) BaseBody orange mask texture."""
    try:
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0 or not img.pixels:
            return False
        idx = ((h // 2) * w + (w // 2)) * 4
        r, g, b = img.pixels[idx], img.pixels[idx + 1], img.pixels[idx + 2]
        return r > 0.90 and 0.15 < g < 0.65 and b < 0.10
    except Exception:
        return False


def _sample_image_center_linear(img):
    """Return (r, g, b) linear RGB sampled from center of an sRGB image, or None."""
    try:
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0 or not img.pixels:
            return None
        idx = ((h // 2) * w + (w // 2)) * 4
        sr, sg, sb = img.pixels[idx], img.pixels[idx + 1], img.pixels[idx + 2]
        def _s2l(c):
            return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return (_s2l(sr), _s2l(sg), _s2l(sb))
    except Exception:
        return None


def _find_milastra_skintone_body_texture(extract_dir: str):
    if not extract_dir or not os.path.isdir(extract_dir):
        return None
    skintone_candidates = [
        f for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*BaseBody*Diffuse*skintone*.png"), recursive=True))
        if not os.path.basename(f).startswith("._")
    ]
    for fpath in skintone_candidates:
        img = bpy.data.images.load(fpath, check_existing=True)
        if not _is_orange_mask_image(img):
            return img
    return None


def _fix_milastra_basebody_real_skin_diffuse(extract_dir):
    """Use the real baked BaseBody_*_Tex_Diffuse.png (e.g. dark skin) instead of hardcoded peach Milastra_Skin_RGB."""
    if not extract_dir or not os.path.isdir(extract_dir):
        return
    real_skin_img = _find_milastra_skintone_body_texture(extract_dir)
    if real_skin_img is None:
        candidates = [
            f for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*BaseBody*Diffuse*.png"), recursive=True))
            if "_diffuse_base" not in os.path.basename(f).lower()
            and not os.path.basename(f).startswith("._")
        ]
        for fpath in candidates:
            img = bpy.data.images.load(fpath, check_existing=True)
            if not _is_orange_mask_image(img):
                real_skin_img = img
                break
    if real_skin_img is None:
        return
    try:
        real_skin_img.colorspace_settings.name = "sRGB"
        real_skin_img.alpha_mode = "CHANNEL_PACKED"
    except Exception:
        pass

    skin_lin = _sample_image_center_linear(real_skin_img)
    is_dark_skin = bool(skin_lin and max(skin_lin) < 0.25)
    dark_outline_rgba = (
        (skin_lin[0] * 0.45, skin_lin[1] * 0.40, skin_lin[2] * 0.40, 1.0)
        if skin_lin else None
    )

    for mat in bpy.data.materials:
        if not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        nt = mat.node_tree
        m_low = mat.name.lower()
        pt = nt.nodes.get("PrimoToon")
        if not pt:
            continue

        if "basebody body" in m_low and "outlines" not in m_low:
            n_diff = nt.nodes.get("Main_Diffuse")
            if n_diff:
                n_diff.image = real_skin_img
                diff_in = pt.inputs.get("Diffuse Color")
                if diff_in:
                    for l in list(diff_in.links):
                        nt.links.remove(l)
                    nt.links.new(n_diff.outputs["Color"], diff_in)
                for old_name in ("Milastra_Skin_RGB", "Milastra_Body_Skin_Color", "Milastra_Body_Skin_Mult"):
                    old_node = nt.nodes.get(old_name)
                    if old_node:
                        nt.nodes.remove(old_node)
        elif "basebody body" in m_low and "outlines" in m_low:
            n_diff = nt.nodes.get("Main_Diffuse")
            if n_diff:
                n_diff.image = real_skin_img
            if is_dark_skin and dark_outline_rgba:
                for inp in pt.inputs:
                    if inp.name.startswith("Outline Color") and not inp.links and hasattr(inp, "default_value"):
                        try:
                            inp.default_value = dark_outline_rgba
                        except Exception:
                            pass
        elif "face" in m_low and "outlines" not in m_low:
            # Remove Milastra_Face_Skin_Mult peach tint when real baked BaseBody+Face skin diffuse is used
            mult = nt.nodes.get("Milastra_Face_Skin_Mult")
            face_diff = nt.nodes.get("Face_Diffuse")
            diff_in = pt.inputs.get("Diffuse Color")
            if mult and face_diff and diff_in and not _is_pure_white_face_diffuse(face_diff.image):
                for l in list(diff_in.links):
                    nt.links.remove(l)
                nt.links.new(face_diff.outputs["Color"], diff_in)
        elif "face" in m_low and "outlines" in m_low and is_dark_skin and dark_outline_rgba:
            for inp in pt.inputs:
                if inp.name.startswith("Outline Color") and not inp.links and hasattr(inp, "default_value"):
                    try:
                        inp.default_value = dark_outline_rgba
                    except Exception:
                        pass


def _srgb_to_linear_rgba(col):
    def _s2l(c):
        c = float(c)
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r = _s2l(col[0])
    g = _s2l(col[1])
    b = _s2l(col[2])
    a = float(col[3]) if len(col) > 3 else 1.0
    return (r, g, b, a)


def _find_texture_by_stem(extract_dir: str, stem: str):
    if not extract_dir or not stem or not os.path.isdir(extract_dir):
        return None
    target_low = f"{stem.lower()}.png"
    for root, _, files in os.walk(extract_dir):
        for fn in files:
            if fn.lower() == target_low and not fn.startswith("._"):
                return os.path.join(root, fn)
    return None


def _apply_milastra_override_jsons(extract_dir: str) -> bool:
    """Apply skin tone and facial makeup override JSONs (e.g. Cream White.json, Citrus Juice.json)."""
    if not extract_dir or not os.path.isdir(extract_dir):
        return False
    import json

    override_jsons = []
    for jp in sorted(glob.glob(os.path.join(extract_dir, "**", "*.json"), recursive=True)):
        bn = os.path.basename(jp)
        if bn.startswith("._") or bn.lower().endswith("_mat.json"):
            continue
        try:
            with open(jp, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("materials"), list):
                override_jsons.append((jp, data))
        except Exception:
            continue

    if not override_jsons:
        return False

    applied_skin_tone = False

    def _find_target_mats(target_name: str):
        t_low = target_name.lower()
        return [
            m for m in bpy.data.materials
            if getattr(m, "use_nodes", False)
            and m.node_tree
            and "outlines" not in m.name.lower()
            and m.name.lower().endswith(f" {t_low}")
            and m.node_tree.nodes.get("PrimoToon")
        ]

    # Pass 1: Skin Tone overrides
    skintone_body_img = _find_milastra_skintone_body_texture(extract_dir)
    if skintone_body_img is not None:
        try:
            skintone_body_img.colorspace_settings.name = "sRGB"
            skintone_body_img.alpha_mode = "CHANNEL_PACKED"
        except Exception:
            pass

    for _, data in override_jsons:
        for entry in data.get("materials", []):
            colours = entry.get("colours") or {}
            if "_SkinTintColor" not in colours:
                continue
            targets = [str(t).lower() for t in entry.get("targets", [])]
            skin_lin = _srgb_to_linear_rgba(colours["_SkinTintColor"])
            warm_lin = _srgb_to_linear_rgba(colours["_FirstShadowMultColor"]) if "_FirstShadowMultColor" in colours else None
            cold_lin = _srgb_to_linear_rgba(colours["_CoolShadowMultColor"]) if "_CoolShadowMultColor" in colours else None

            for t in targets:
                if t not in ("body", "face"):
                    continue
                for mat in _find_target_mats(t):
                    nt = mat.node_tree
                    pt = nt.nodes.get("PrimoToon")
                    diff_in = pt.inputs.get("Diffuse Color")
                    if not diff_in:
                        continue
                    if warm_lin and "Warm Shadow Color" in pt.inputs and not pt.inputs["Warm Shadow Color"].links:
                        pt.inputs["Warm Shadow Color"].default_value = warm_lin
                    if cold_lin and "Cold Shadow Color" in pt.inputs and not pt.inputs["Cold Shadow Color"].links:
                        pt.inputs["Cold Shadow Color"].default_value = cold_lin

                    tex_node = nt.nodes.get("Face_Diffuse" if t == "face" else "Main_Diffuse")
                    if not tex_node or not getattr(tex_node, "image", None):
                        continue
                    if t == "body" and skintone_body_img is not None:
                        tex_node.image = skintone_body_img
                        for l in list(diff_in.links):
                            nt.links.remove(l)
                        nt.links.new(tex_node.outputs["Color"], diff_in)
                        for old_name in ("Milastra_Skin_RGB", "Milastra_Body_Skin_Color", "Milastra_Body_Skin_Mult"):
                            old_node = nt.nodes.get(old_name)
                            if old_node:
                                nt.nodes.remove(old_node)
                        applied_skin_tone = True
                        continue
                    mult_name = "Milastra_Face_Skin_Mult" if t == "face" else "Milastra_Body_Skin_Mult"
                    mult = nt.nodes.get(mult_name) or nt.nodes.new("ShaderNodeMix")
                    mult.name = mult_name
                    mult.label = f"Milastra {t.title()} Skin Tint"
                    mult.data_type = "RGBA"
                    mult.blend_type = "MULTIPLY"
                    mult.location = (tex_node.location.x + 260, tex_node.location.y)
                    mult.inputs[0].default_value = 1.0
                    mult.inputs[7].default_value = skin_lin
                    for l in list(diff_in.links):
                        nt.links.remove(l)
                    nt.links.new(tex_node.outputs["Color"], mult.inputs[6])
                    nt.links.new(mult.outputs[2], diff_in)
                    if t == "body":
                        for old_name in ("Milastra_Skin_RGB", "Milastra_Body_Skin_Color"):
                            old_node = nt.nodes.get(old_name)
                            if old_node:
                                nt.nodes.remove(old_node)
                    applied_skin_tone = True

    # Pass 2: Eye Makeup & Face Decal overlays (blended on top of Face diffuse)
    for _, data in override_jsons:
        for entry in data.get("materials", []):
            targets = [str(t).lower() for t in entry.get("targets", [])]
            if "face" not in targets:
                continue
            numbers = entry.get("numbers") or {}
            colours = entry.get("colours") or {}
            textures = entry.get("textures") or {}

            for mat in _find_target_mats("face"):
                nt = mat.node_tree
                pt = nt.nodes.get("PrimoToon")
                diff_in = pt.inputs.get("Diffuse Color")
                if not diff_in or not diff_in.links:
                    continue

                if textures.get("_EyeMakeupTex") and numbers.get("_UseEyeMakeup", 1):
                    tex_path = _find_texture_by_stem(extract_dir, textures["_EyeMakeupTex"])
                    if tex_path:
                        img = bpy.data.images.load(tex_path, check_existing=True)
                        try:
                            img.colorspace_settings.name = "sRGB"
                            img.alpha_mode = "STRAIGHT"
                        except Exception:
                            pass
                        uv1 = nt.nodes.get("Milastra_UV1") or nt.nodes.new("ShaderNodeUVMap")
                        uv1.name = "Milastra_UV1"
                        uv1.uv_map = "UV1"
                        uv1.location = (-1350, -150)

                        # Mirror UV1 around u=0.5 so single-eye 256x256 EyeShadow maps cleanly to both eyes
                        sep = nt.nodes.get("Milastra_EM_Sep") or nt.nodes.new("ShaderNodeSeparateXYZ")
                        sep.name = "Milastra_EM_Sep"
                        sep.location = (-1160, -150)
                        nt.links.new(uv1.outputs["UV"], sep.inputs["Vector"])

                        sub_half = nt.nodes.get("Milastra_EM_SubHalf") or nt.nodes.new("ShaderNodeMath")
                        sub_half.name = "Milastra_EM_SubHalf"
                        sub_half.operation = "SUBTRACT"
                        sub_half.location = (-1000, -80)
                        sub_half.inputs[1].default_value = 0.5
                        nt.links.new(sep.outputs["X"], sub_half.inputs[0])

                        abs_u = nt.nodes.get("Milastra_EM_AbsU") or nt.nodes.new("ShaderNodeMath")
                        abs_u.name = "Milastra_EM_AbsU"
                        abs_u.operation = "ABSOLUTE"
                        abs_u.location = (-840, -80)
                        nt.links.new(sub_half.outputs["Value"], abs_u.inputs[0])

                        comb = nt.nodes.get("Milastra_EM_Comb") or nt.nodes.new("ShaderNodeCombineXYZ")
                        comb.name = "Milastra_EM_Comb"
                        comb.location = (-680, -150)
                        nt.links.new(abs_u.outputs["Value"], comb.inputs["X"])
                        nt.links.new(sep.outputs["Y"], comb.inputs["Y"])

                        # Map symmetric UV1 eye region (|u1-0.5|~0.235, v1~0.53) -> EyeShadow 256x256
                        em_map = nt.nodes.get("Milastra_Eye_Makeup_Map") or nt.nodes.new("ShaderNodeMapping")
                        em_map.name = "Milastra_Eye_Makeup_Map"
                        em_map.vector_type = "POINT"
                        em_map.location = (-520, -150)
                        em_map.inputs["Scale"].default_value = (2.6, 2.2, 1.0)
                        em_map.inputs["Location"].default_value = (-0.216, -0.706, 0.0)
                        nt.links.new(comb.outputs["Vector"], em_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Eye_Makeup") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Eye_Makeup"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-340, -150)
                        nt.links.new(em_map.outputs["Vector"], tex_n.inputs["Vector"])

                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Eye_Makeup_Mix":
                            mix = nt.nodes.get("Milastra_Eye_Makeup_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Eye_Makeup_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX"
                            mix.location = (-120, -150)
                            for l in list(diff_in.links):
                                nt.links.remove(l)
                            nt.links.new(tex_n.outputs["Alpha"], mix.inputs[0])
                            nt.links.new(cur_src, mix.inputs[6])
                            nt.links.new(tex_n.outputs["Color"], mix.inputs[7])
                            nt.links.new(mix.outputs[2], diff_in)

                if textures.get("_FaceDecalTex") and numbers.get("_UseFaceDecal", 1):
                    tex_path = _find_texture_by_stem(extract_dir, textures["_FaceDecalTex"])
                    if tex_path:
                        img = bpy.data.images.load(tex_path, check_existing=True)
                        try:
                            img.colorspace_settings.name = "sRGB"
                            img.alpha_mode = "STRAIGHT"
                        except Exception:
                            pass
                        uv1 = nt.nodes.get("Milastra_UV1") or nt.nodes.new("ShaderNodeUVMap")
                        uv1.name = "Milastra_UV1"
                        uv1.uv_map = "UV1"
                        uv1.location = (-1000, -450)

                        sx_fd = float(numbers.get("_FaceDecalPatternScaleX", 1.0) or 1.0)
                        sy_fd = float(numbers.get("_FaceDecalPatternScaleY", 1.0) or 1.0)
                        cx_fd = float(numbers.get("_FaceDecalPatternCenterX", 0.0) or 0.0)
                        cy_fd = float(numbers.get("_FaceDecalPatternCenterY", 0.0) or 0.0)
                        fd_map = nt.nodes.get("Milastra_Face_Decal_Map") or nt.nodes.new("ShaderNodeMapping")
                        fd_map.name = "Milastra_Face_Decal_Map"
                        fd_map.vector_type = "POINT"
                        fd_map.location = (-780, -450)
                        fd_map.inputs["Scale"].default_value = (sx_fd, sy_fd, 1.0)
                        fd_map.inputs["Location"].default_value = (
                            0.5 - 0.5 * sx_fd - cx_fd,
                            0.5 - 0.5 * sy_fd + cy_fd,
                            0.0,
                        )
                        nt.links.new(uv1.outputs["UV"], fd_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Face_Decal") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Face_Decal"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-550, -450)
                        nt.links.new(fd_map.outputs["Vector"], tex_n.inputs["Vector"])

                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Face_Decal_Mix":
                            mix = nt.nodes.get("Milastra_Face_Decal_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Face_Decal_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX"
                            mix.location = (-220, -450)
                            for l in list(diff_in.links):
                                nt.links.remove(l)
                            nt.links.new(tex_n.outputs["Alpha"], mix.inputs[0])
                            nt.links.new(cur_src, mix.inputs[6])
                            nt.links.new(tex_n.outputs["Color"], mix.inputs[7])
                            nt.links.new(mix.outputs[2], diff_in)

                if textures.get("_LipMakeupTex") and numbers.get("_UseLipMakeup", 1):
                    tex_path = _find_texture_by_stem(extract_dir, textures["_LipMakeupTex"])
                    if tex_path:
                        img = bpy.data.images.load(tex_path, check_existing=True)
                        try:
                            img.colorspace_settings.name = "sRGB"
                            img.alpha_mode = "STRAIGHT"
                        except Exception:
                            pass
                        uv1 = nt.nodes.get("Milastra_UV1") or nt.nodes.new("ShaderNodeUVMap")
                        uv1.name = "Milastra_UV1"
                        uv1.uv_map = "UV1"
                        uv1.location = (-1000, -720)

                        # Map UV1 mouth region (u~0.41..0.59, lip_crease_v~0.29) -> Lipstick 256x256 (center u=0.5, v=0.58)
                        lm_map = nt.nodes.get("Milastra_Lip_Makeup_Map") or nt.nodes.new("ShaderNodeMapping")
                        lm_map.name = "Milastra_Lip_Makeup_Map"
                        lm_map.vector_type = "POINT"
                        lm_map.location = (-780, -720)
                        sx_lm, sy_lm = 4.0, 4.0
                        lm_map.inputs["Scale"].default_value = (sx_lm, sy_lm, 1.0)
                        lm_map.inputs["Location"].default_value = (0.5 - 0.5 * sx_lm, 0.58 - 0.29 * sy_lm, 0.0)
                        nt.links.new(uv1.outputs["UV"], lm_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Lip_Makeup") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Lip_Makeup"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-550, -720)
                        nt.links.new(lm_map.outputs["Vector"], tex_n.inputs["Vector"])

                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Lip_Makeup_Mix":
                            mix = nt.nodes.get("Milastra_Lip_Makeup_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Lip_Makeup_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX"
                            mix.location = (-220, -720)
                            for l in list(diff_in.links):
                                nt.links.remove(l)
                            nt.links.new(tex_n.outputs["Alpha"], mix.inputs[0])
                            nt.links.new(cur_src, mix.inputs[6])
                            nt.links.new(tex_n.outputs["Color"], mix.inputs[7])
                            nt.links.new(mix.outputs[2], diff_in)

    return applied_skin_tone


def apply_milastra_face_skin_tint():
    """Apply Milastra post-setup material fixes (SubXX split, BaseBody skin, Face tint, Outlines)."""
    if not _is_milastra_scene():
        return
    _rename_mesh_color_attributes(SHADER_COLOR_ATTRIBUTE_NAME)
    extract_dir = _find_extract_dir_for_milastra()
    _fix_milastra_sub_materials(extract_dir)
    _fix_milastra_missing_mat_json_defaults()
    applied_override_skin = _apply_milastra_override_jsons(extract_dir)
    if not applied_override_skin:
        _fix_milastra_basebody_real_skin_diffuse(extract_dir)
    _restore_milastra_face_shadow()
    try:
        from setup_wizard.ui.character_settings_tabs import hide_registered_rig_layers
        hide_registered_rig_layers()
    except Exception:
        pass

    for mat in bpy.data.materials:
        if not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        if "face" not in mat.name.lower():
            continue
        nt = mat.node_tree
        face_diff = nt.nodes.get("Face_Diffuse")
        primotoon = nt.nodes.get("PrimoToon")
        if not face_diff or not primotoon or not getattr(face_diff, "image", None):
            continue
        if "face_p0144" not in face_diff.image.name.lower():
            continue
        if not _is_pure_white_face_diffuse(face_diff.image):
            continue
        if nt.nodes.get("Milastra_Face_Skin_Tint"):
            continue
        diff_in = primotoon.inputs.get("Diffuse Color")
        if not diff_in:
            continue
        mix = nt.nodes.new("ShaderNodeMix")
        mix.name = "Milastra_Face_Skin_Tint"
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.location = (face_diff.location.x + 260, face_diff.location.y)
        mix.inputs[0].default_value = 1.0  # Factor
        # Warm peach skin tint (linear) matching Beyd_Avatar_Girl_BaseBody neck/body
        mix.inputs[7].default_value = (1.0, 0.85, 0.64, 1.0)
        body_mat = next(
            (m for m in bpy.data.materials if "basebody body" in m.name.lower() and "outlines" not in m.name.lower() and getattr(m, "use_nodes", False)),
            None,
        )
        body_pt = body_mat.node_tree.nodes.get("PrimoToon") if body_mat and body_mat.node_tree else None
        if body_pt:
            for sock_name in ("Cold Shadow Color", "Warm Shadow Color"):
                if sock_name in body_pt.inputs and sock_name in primotoon.inputs and not primotoon.inputs[sock_name].links:
                    try:
                        primotoon.inputs[sock_name].default_value = body_pt.inputs[sock_name].default_value
                    except Exception:
                        pass
        for l in list(diff_in.links):
            nt.links.remove(l)
        nt.links.new(face_diff.outputs["Color"], mix.inputs[6])
        nt.links.new(mix.outputs[2], diff_in)


class MILASTRA_OT_SetupWizardUI(Operator, ImportHelper, CustomOperatorProperties):
    """Select a Milastra Wonderland .zip set or folder containing .zip files and choose gender"""
    bl_idname = "milastra_wonderland.setup_wizard_ui"
    bl_label = "Milastra Wonderland: Select .zip or Folder"

    filename_ext = ""

    filter_glob: StringProperty(
        default="*.zip;*.fbx",
        options={"HIDDEN"},
        maxlen=255,
    )

    directory: StringProperty(
        name="Directory",
        description="Folder containing Milastra Wonderland .zip files",
        default="",
        subtype="DIR_PATH",
    )

    gender: EnumProperty(
        name="Base Model",
        description="Auto-detect Girl or Boy BaseBody",
        items=[
            ("AUTO", "Auto", "Automatically detect Girl or Boy BaseBody"),
            ("GIRL", "Girl", "Use Girl BaseBody (Beyd_Avatar_Girl)"),
            ("BOY", "Boy", "Use Boy BaseBody (Beyd_Avatar_Boy)"),
        ],
        default="AUTO",
    )

    def invoke(self, context, event):
        from setup_wizard.operators.genshin_import_character_model import _invoke_fileselect_clear_filename
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        draw_file_browser_setup_settings(
            self.layout,
            context,
            game_type=GameType.MILASTRA_WONDERLAND.name,
            operator=self,
        )

    def execute(self, context):
        selected_zip = (
            self.filepath
            if self.filepath and os.path.isfile(self.filepath) and self.filepath.lower().endswith(".zip")
            else None
        )
        if selected_zip:
            zip_files = [selected_zip]
            char_target = selected_zip
        else:
            selected_folder = _resolve_selected_folder(self.filepath, self.directory, self.file_directory)
            if not selected_folder or not os.path.isdir(selected_folder):
                self.report({"ERROR"}, "Please select a .zip file or a valid folder containing .zip files.")
                return {"CANCELLED"}

            zip_files = sorted(
                os.path.join(selected_folder, f)
                for f in os.listdir(selected_folder)
                if f.lower().endswith(".zip") and not f.startswith("._")
            )
            if not zip_files:
                has_fbx = any(
                    not os.path.basename(f).startswith("._")
                    for f in glob.glob(os.path.join(selected_folder, "**", "*.fbx"), recursive=True)
                )
                if not has_fbx:
                    self.report({"ERROR"}, f"No .zip or .fbx files found in: {selected_folder}")
                    return {"CANCELLED"}
            char_target = selected_folder

        from setup_wizard.services.isolation import isolation_service
        if (
            os.environ.get("GACHA_SETUP_ISOLATED_WORKER") != "1"
            and isolation_service.is_isolated_mode_enabled()
        ):
            try:
                job_char_dir = os.path.dirname(char_target) if selected_zip else char_target
                return isolation_service.launch_job(
                    context,
                    self,
                    character_dir=job_char_dir,
                    game_type=GameType.MILASTRA_WONDERLAND.name,
                    high_level_step_name=self.bl_idname,
                    extra_job_data={
                        "milastra_gender": self.gender,
                        "milastra_source": char_target,
                        "is_archive": True,
                    },
                )
            finally:
                super().clear_custom_properties()

        extract_dir = tempfile.mkdtemp(prefix="milastra_")
        context.scene["setup_wizard_temp_extract_dir"] = extract_dir

        if zip_files:
            for zpath in zip_files:
                with zipfile.ZipFile(zpath, "r") as zf:
                    zf.extractall(extract_dir)
        else:
            shutil.copytree(char_target, extract_dir, dirs_exist_ok=True)

        effective_gender = _detect_exclusive_outfit_gender(extract_dir, self.gender)
        _remove_opposite_gender_files(extract_dir, effective_gender)

        try:
            base_fbx = _copy_basebody_assets(extract_dir, effective_gender)
        except Exception as ex:
            self.report({"ERROR"}, str(ex))
            return {"CANCELLED"}

        other_fbxs = [
            f
            for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*.fbx"), recursive=True))
            if os.path.abspath(f) != os.path.abspath(base_fbx)
            and not os.path.basename(f).startswith("._")
        ]

        existing_materials = list(bpy.data.materials.values())
        try:
            _execute_fbx_import(base_fbx)
            base_arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
            if not base_arm:
                self.report({"ERROR"}, f"Failed to import BaseBody armature from {base_fbx}")
                return {"CANCELLED"}

            face_shift_delta = None
            facial_feature_meshes = []
            for fbx_path in other_fbxs:
                before = set(bpy.data.objects)
                _execute_fbx_import(fbx_path)
                new_objs = set(bpy.data.objects) - before
                sub_arms = [o for o in new_objs if o.type == "ARMATURE"]
                new_meshes = [o for o in new_objs if o.type == "MESH"]
                for sub_arm in sub_arms:
                    applied_delta = _merge_sub_armature_into_base(base_arm, sub_arm, new_meshes)
                    if applied_delta is not None and any("face" in m.name.lower() for m in new_meshes):
                        face_shift_delta = applied_delta
                    elif applied_delta is None:
                        for m in new_meshes:
                            if any(k in m.name.lower() for k in ("pupil", "eyebrow", "eyelash")):
                                facial_feature_meshes.append(m)

            if face_shift_delta is not None:
                from mathutils import Vector
                base_head = base_arm.data.bones.get("Bip001 Head")
                if base_head:
                    base_head_z = (base_arm.matrix_world @ base_head.head_local).z
                    base_scale_x = abs(base_arm.matrix_world.to_scale().x) or 1.0
                    threshold_z = base_head_z + 0.03 * base_scale_x
                    for m in facial_feature_meshes:
                        pts = [m.matrix_world @ Vector(c) for c in m.bound_box]
                        ctr_z = sum(p.z for p in pts) / 8.0
                        if ctr_z < threshold_z:
                            m.location += face_shift_delta

            _cleanup_duplicate_bones(base_arm)

            if not is_rigging_disabled(context):
                clear_armature_pose(base_arm)
                reorient_armature_bones(base_arm)

            try:
                from setup_wizard.ui.character_settings_utils import tag_armature_game
                tag_armature_game(base_arm, GameType.GENSHIN_IMPACT.name)
            except Exception:
                pass

            _rename_mesh_color_attributes(SHADER_COLOR_ATTRIBUTE_NAME)

            set_active_character_directory(extract_dir)
            if context.window_manager.cache_enabled:
                cache_using_cache_key(
                    get_cache(context.window_manager.cache_enabled),
                    CHARACTER_MODEL_FOLDER_FILE_PATH,
                    extract_dir,
                )

            from setup_wizard.utils.texture_utils import fix_missing_textures
            fix_missing_textures(extract_dir)

            materials_imported = [
                m for m in bpy.data.materials.values() if m not in existing_materials
            ]
            material_utils.add_fake_user_to_materials(materials_imported)

            genshin_step_name = (
                "genshin.setup_wizard_ui"
                if bpy.app.version >= (3, 3, 0)
                else "genshin.setup_wizard_ui_no_outlines"
            )
            NextStepInvoker().invoke(
                1,
                "invoke_next_step_ui",
                file_path_to_cache=extract_dir,
                high_level_step_name=genshin_step_name,
                game_type=GameType.GENSHIN_IMPACT.name,
            )
        finally:
            super().clear_custom_properties()

        return {"FINISHED"}
