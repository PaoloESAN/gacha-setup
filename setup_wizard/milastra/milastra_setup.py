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
        #    and connect Main_Diffuse.Color directly to Outline Color inputs (removing any Milastra_Outline_Darken node).
        if "outlines" in m_low and pt:
            diff_node = nt.nodes.get("Main_Diffuse")
            is_face_outline = "face" in m_low
            is_hair_outline = "hair" in m_low
            is_basebody_outline = "basebody body" in m_low
            is_basebody_mask = (
                is_basebody_outline
                and diff_node
                and getattr(diff_node, "image", None)
                and "basebody_common" in diff_node.image.name.lower()
            )
            has_diffuse_color = (
                diff_node is not None
                and getattr(diff_node, "image", None) is not None
                and "Color" in diff_node.outputs
            )
            darken_node = nt.nodes.get("Milastra_Outline_Darken")

            # Milastra hair is customizable/dyable: base Hair Mat.json often keeps a placeholder
            # warm brown _OutlineColor (e.g. 0.55, 0.39, 0.25) that renders bright orange on dark/dyed hair.
            # Derive Hair Outlines directly from darkened Main_Diffuse.Color so outlines match any hair dye.
            hair_dark_out_sock = None
            if is_hair_outline and has_diffuse_color:
                hair_mult = nt.nodes.get("Milastra_Hair_Outline_Mult")
                if hair_mult is None:
                    hair_mult = nt.nodes.new("ShaderNodeMix")
                    hair_mult.name = "Milastra_Hair_Outline_Mult"
                    hair_mult.data_type = "RGBA"
                    hair_mult.blend_type = "MULTIPLY"
                    hair_mult.inputs[0].default_value = 1.0
                    hair_mult.inputs[7].default_value = (0.35, 0.35, 0.35, 1.0)
                    hair_mult.location = (diff_node.location.x + 220, diff_node.location.y - 180)
                    nt.links.new(diff_node.outputs["Color"], hair_mult.inputs[6])
                hair_dark_out_sock = hair_mult.outputs[2]

            for inp in pt.inputs:
                if not inp.name.startswith("Outline Color"):
                    continue
                if hair_dark_out_sock is not None:
                    try:
                        for l in list(inp.links):
                            nt.links.remove(l)
                        nt.links.new(hair_dark_out_sock, inp)
                    except Exception:
                        pass
                    continue
                # Case A: Already linked — bypass legacy Milastra_Outline_Darken back to raw Main_Diffuse.Color
                if inp.links:
                    src_node = inp.links[0].from_node
                    if darken_node is not None and src_node == darken_node and has_diffuse_color:
                        try:
                            for l in list(inp.links):
                                nt.links.remove(l)
                            nt.links.new(diff_node.outputs["Color"], inp)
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
                    elif has_diffuse_color:
                        nt.links.new(diff_node.outputs["Color"], inp)
                    else:
                        inp.default_value = dark_outline
                except Exception:
                    pass

            if darken_node is not None and not any(l.from_node == darken_node for l in nt.links):
                try:
                    nt.nodes.remove(darken_node)
                except Exception:
                    pass

        # 2. Fix BaseBody orange mask texture when no Mat.json was imported (only if it is actually the orange mask!)
        if not has_mat_json and "basebody body" in m_low and "outlines" not in m_low and pt:
            diff_node = nt.nodes.get("Main_Diffuse")
            if (
                diff_node
                and getattr(diff_node, "image", None)
                and "basebody_common" in diff_node.image.name.lower()
                and _is_orange_mask_image(diff_node.image)
            ):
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


def _get_milastra_shader_node(nt):
    """Return PrimoToon or Starriia/Festivity Genshin shader group node on a material."""
    if not nt:
        return None
    for name in ("PrimoToon", "HoYoverse - Genshin Body", "HoYoverse - Genshin Face", "HoYoverse - Genshin Hair"):
        n = nt.nodes.get(name)
        if n:
            return n
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree:
            low = n.node_tree.name.lower()
            if any(k in low for k in ("primotoon", "genshin", "hoyoverse")):
                return n
    return None


def _get_milastra_diffuse_node(nt, is_face: bool = False):
    """Return the Diffuse image texture node on PrimoToon or Starriia/Festivity materials."""
    if not nt:
        return None
    prefs = (
        ("Face_Diffuse", "Main_Diffuse", "Body_Diffuse_UV0")
        if is_face
        else ("Main_Diffuse", "Body_Diffuse_UV0", "Hair_Diffuse_UV0", "Face_Diffuse")
    )
    for name in prefs:
        n = nt.nodes.get(name)
        if n and n.type == "TEX_IMAGE":
            return n
    return None


def _load_milastra_mat_json_alpha_info(extract_dir: str):
    """Return dict[stem_lower -> (keywords_upper_set, floats_dict)] from *_Mat.json files."""
    info = {}
    if not extract_dir or not os.path.isdir(extract_dir):
        return info
    import json
    for jp in glob.glob(os.path.join(extract_dir, "**", "*.json"), recursive=True):
        bn = os.path.basename(jp)
        if bn.startswith("._"):
            continue
        try:
            with open(jp, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        if not isinstance(data, dict) or "m_SavedProperties" not in data:
            continue
        saved = data.get("m_SavedProperties") or {}
        raw_f = saved.get("m_Floats") or {}
        if isinstance(raw_f, dict):
            floats = {k: float(v) for k, v in raw_f.items() if isinstance(v, (int, float))}
        elif isinstance(raw_f, list):
            floats = {}
            for item in raw_f:
                if isinstance(item, dict):
                    for k, v in item.items():
                        if isinstance(v, (int, float)):
                            floats[k] = float(v)
        else:
            floats = {}
        kws = {str(k).upper() for k in (data.get("m_ValidKeywords") or data.get("m_ShaderKeywords") or [])}
        info[os.path.splitext(bn)[0].lower()] = (kws, floats)
    return info


def _json_declares_alpha_cutout(img_name: str, mat_json_info: dict):
    """Return True if matching *_Mat.json explicitly requests alpha cutout/blend, False if opaque, None if no JSON."""
    if not mat_json_info or not img_name:
        return None
    stem = os.path.splitext(img_name)[0].lower()
    base = re.sub(r"_tex_diffuse.*$", "", stem)
    matched = None
    for jkey, val in mat_json_info.items():
        if base and (base in jkey or jkey.replace("_mat", "") in base):
            matched = val
            break
    if matched is None:
        return None
    kws, floats = matched
    if floats.get("_MainTexAlphaUse", 0.0) == 2.0:
        return True
    if floats.get("_AlphaClipToggle", 0.0) >= 0.5:
        return True
    if floats.get("_DstBlend", 0.0) > 0.0 or floats.get("_DstBlendMode", 0.0) > 0.0:
        return True
    if any(k in kw for kw in kws for k in ("ALPHATEST", "ALPHA_TEST", "ALPHABLEND", "ALPHA_BLEND", "ALPHA_CLIP")):
        return True
    return False


def _uv_clipped_fraction(mat, px_hwc, clip_thresh: float):
    """Sample Diffuse alpha at the UV centroids of polygons using `mat`. Returns fraction in [0, 1] or None."""
    import numpy as np
    h, w, _ = px_hwc.shape
    alphas = []
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data:
            continue
        mat_indices = {i for i, s in enumerate(obj.material_slots) if s.material == mat}
        if not mat_indices:
            continue
        uv_layer = obj.data.uv_layers.active
        if not uv_layer:
            continue
        uv_data = uv_layer.data
        for poly in obj.data.polygons:
            if poly.material_index not in mat_indices:
                continue
            n = len(poly.loop_indices)
            if n == 0:
                continue
            u = sum(uv_data[li].uv.x for li in poly.loop_indices) / n
            v = sum(uv_data[li].uv.y for li in poly.loop_indices) / n
            xi = min(w - 1, max(0, int((u % 1.0) * w)))
            yi = min(h - 1, max(0, int((v % 1.0) * h)))
            alphas.append(float(px_hwc[yi, xi, 3]))
    if not alphas:
        return None
    arr = np.array(alphas, dtype=np.float32)
    return float((arr < clip_thresh).mean())


def _fix_milastra_alpha_cutout_materials(extract_dir: str = ""):
    """Enable PrimoToon alpha cutout ONLY on Milastra materials that genuinely use alpha cutout (never opaque/emissive masks)."""
    import numpy as np

    mat_json_info = _load_milastra_mat_json_alpha_info(extract_dir)
    skip_tokens = ("face", "basebody body", "eyebrow", "pupil", "hair", "outlines")
    for mat in list(bpy.data.materials):
        if not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        m_low = mat.name.lower()
        if any(tok in m_low for tok in skip_tokens):
            continue
        nt = mat.node_tree
        pt = nt.nodes.get("PrimoToon")
        diff_node = nt.nodes.get("Main_Diffuse")
        if not pt or not diff_node or not getattr(diff_node, "image", None):
            continue
        img = diff_node.image
        if img.size[0] <= 0 or img.size[1] <= 0:
            continue

        # 1. Authoritative check: if matching Unity *_Mat.json explicitly says opaque, NEVER enable alpha cutout!
        json_alpha = _json_declares_alpha_cutout(img.name, mat_json_info)
        if json_alpha is False:
            continue

        try:
            w, h = int(img.size[0]), int(img.size[1])
            px_hwc = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
        except Exception:
            continue
        px = px_hwc.reshape(-1, 4)
        alpha = px[:, 3]
        zero_mask = alpha < 0.02
        zero_cnt = int(zero_mask.sum())
        nz_cnt = int((alpha >= 0.05).sum())
        if zero_cnt <= 50 or nz_cnt <= 50:
            continue

        max_alpha = float(alpha.max())
        # Low-max alpha channels (e.g. 0.0..0.25) are Fresnel/material masks, NOT alpha cutout!
        if json_alpha is not True and max_alpha < 0.5:
            continue

        clip_thresh = 0.05 if max_alpha < 0.5 else 0.5

        # 2. When no JSON explicitly requested alpha cutout, verify cutout semantics:
        #    - Transparent pixels must be black cutout background (not colored cloth with alpha=0 emission mask)
        #    - Clipping must NOT make the vast majority (>=75%) of the mesh's UV-mapped polygons disappear!
        if json_alpha is not True:
            zero_rgb_mean = float(px[zero_mask, :3].mean())
            if zero_rgb_mean > 0.08:
                continue
            uv_clipped = _uv_clipped_fraction(mat, px_hwc, clip_thresh)
            if uv_clipped is not None and uv_clipped >= 0.75:
                continue

        targets = [mat]
        outline_mat = bpy.data.materials.get(f"{mat.name} Outlines")
        if outline_mat and getattr(outline_mat, "use_nodes", False) and outline_mat.node_tree:
            targets.append(outline_mat)

        for t_mat in targets:
            t_pt = t_mat.node_tree.nodes.get("PrimoToon")
            if not t_pt:
                continue
            for sock_name in ("Toggle Alpha", "Emit / Transparency"):
                if sock_name in t_pt.inputs and not t_pt.inputs[sock_name].links:
                    try:
                        t_pt.inputs[sock_name].default_value = True
                    except Exception:
                        pass
            if "Transparency Clip Threshold" in t_pt.inputs and not t_pt.inputs["Transparency Clip Threshold"].links:
                try:
                    t_pt.inputs["Transparency Clip Threshold"].default_value = clip_thresh
                except Exception:
                    pass
            if "outlines" in t_mat.name.lower():
                if "Toggle Vertex Color AO" in t_pt.inputs and not t_pt.inputs["Toggle Vertex Color AO"].links:
                    try:
                        t_pt.inputs["Toggle Vertex Color AO"].default_value = False
                    except Exception:
                        pass
            if hasattr(t_mat, "surface_render_method"):
                try:
                    t_mat.surface_render_method = "DITHERED"
                except Exception:
                    pass
            elif hasattr(t_mat, "blend_method"):
                try:
                    t_mat.blend_method = "CLIP"
                except Exception:
                    pass


def _add_weighted_shapekey(obj, name: str, terms, side_filter=None, filter_verts=None):
    """Create a shapekey on obj as Basis + sum(weight * (key[i] - Basis[i])), with value=0.0.
    If filter_verts is provided, ONLY vertices in filter_verts are displaced (non-member
    vertices such as teeth/tongue stay cleanly at Basis).
    """
    sk = obj.data.shape_keys
    kbs = sk.key_blocks
    if name in kbs:
        return kbs[name]
    basis = kbs["Basis"]
    n_verts = len(basis.data)
    new_kb = obj.shape_key_add(name=name, from_mix=False)
    new_kb.value = 0.0
    resolved = [(kbs[k], float(w)) for k, w in terms if k in kbs]
    for i in range(n_verts):
        b_co = basis.data[i].co
        if filter_verts is not None and i not in filter_verts:
            new_kb.data[i].co = b_co
            continue
        co = b_co.copy()
        mult = side_filter(b_co) if side_filter is not None else 1.0
        if mult != 0.0:
            for src_kb, w in resolved:
                delta = src_kb.data[i].co - b_co
                co += delta * (w * mult)
        new_kb.data[i].co = co
    return new_kb


def _find_milastra_face_skin_and_tongue_verts(face_obj):
    """Return (skin_verts, tongue_verts, teeth_verts) sets on Milastra Face mesh using connected mesh islands."""
    import bmesh
    me = face_obj.data
    sk = me.shape_keys
    if not sk or "Basis" not in sk.key_blocks:
        return set(), set(), set()
    basis = sk.key_blocks["Basis"].data

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    visited = set()
    islands = []
    for v in bm.verts:
        if v.index in visited:
            continue
        comp = []
        stack = [v]
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur.index)
            for e in cur.link_edges:
                o = e.other_vert(cur)
                if o.index not in visited:
                    visited.add(o.index)
                    stack.append(o)
        islands.append(comp)
    bm.free()

    if not islands:
        return set(), set(), set()

    # Largest connected component is the continuous outer face skin
    islands.sort(key=len, reverse=True)
    skin_verts = set(islands[0])

    # Identify tongue island and teeth islands among smaller mouth islands moved by Mouth_A01
    tongue_verts = set()
    teeth_verts = set()
    mouth_a = sk.key_blocks.get("Mouth_A01")
    if mouth_a:
        mouth_islands = []
        for comp in islands[1:]:
            max_d = max((mouth_a.data[i].co - basis[i].co).length for i in comp)
            if max_d < 0.0015:
                continue
            zs = [basis[i].co.z for i in comp]
            xs = [basis[i].co.x for i in comp]
            mouth_islands.append((max(zs) - min(zs), abs(sum(xs) / len(xs)), comp))
        # Tongue: centered in X, medium size (20..70 verts), largest Z depth span
        tongue_cands = [t for t in mouth_islands if 20 <= len(t[2]) <= 70 and t[1] < 0.005]
        if tongue_cands:
            tongue_cands.sort(key=lambda t: t[0], reverse=True)
            tongue_verts = set(tongue_cands[0][2])
        # Teeth: all other mouth islands moved by Mouth_A01 (upper & lower teeth rows)
        for _, _, comp in mouth_islands:
            if set(comp) != tongue_verts:
                teeth_verts.update(comp)

    return skin_verts, tongue_verts, teeth_verts


def _fix_milastra_inverted_winding():
    """Flip polygons whose geometric winding opposes their imported custom normals (fixes black underside cloth flaps in viewport, Solid View, and EEVEE)."""
    import bmesh
    from mathutils import Vector

    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or not getattr(obj.data, "has_custom_normals", False):
            continue
        me = obj.data
        flip_indices = set()
        for p in me.polygons:
            avg_n = Vector((0.0, 0.0, 0.0))
            for li in p.loop_indices:
                avg_n += me.loops[li].normal
            if avg_n.length > 1e-6 and p.normal.dot(avg_n.normalized()) < 0.0:
                flip_indices.add(p.index)
        if not flip_indices:
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        for fi in flip_indices:
            bm.faces[fi].normal_flip()
        bm.to_mesh(me)
        bm.free()
        me.update()


def _build_milastra_brow_shapekeys(brow_obj):
    """Generate exact Genshin (Amber-matched) Brow shapekeys on Milastra eyebrow mesh."""
    me = brow_obj.data
    if not me or len(me.vertices) == 0:
        return
    if not me.shape_keys:
        brow_obj.shape_key_add(name="Basis", from_mix=False)
    sk = me.shape_keys
    basis = sk.key_blocks["Basis"]
    n_verts = len(basis.data)

    from mathutils import Vector
    inv_rot = brow_obj.matrix_world.to_3x3().inverted()
    local_up = (inv_rot @ Vector((0.0, 0.0, 1.0))).normalized()
    local_right = (inv_rot @ Vector((1.0, 0.0, 0.0))).normalized()
    local_fwd = (inv_rot @ Vector((0.0, -1.0, 0.0))).normalized()

    xs = [basis.data[i].co.x for i in range(n_verts)]
    abs_xs = [abs(x) for x in xs]
    min_ax = min(abs_xs)
    max_ax = max(abs_xs)
    span_ax = max(max_ax - min_ax, 1e-4)

    if "Brow_Default" not in sk.key_blocks:
        kb = brow_obj.shape_key_add(name="Brow_Default", from_mix=False)
        kb.value = 0.0

    def _lerp3(t, v0, v1, v2):
        # Smooth piecewise-linear interpolation across inner (t=0), mid (t=0.5), outer (t=1)
        if t <= 0.5:
            u = t * 2.0
            return v0 * (1.0 - u) + v1 * u
        u = (t - 0.5) * 2.0
        return v1 * (1.0 - u) + v2 * u

    def _make_brow_key(name, side_sign, fn_mm):
        if name in sk.key_blocks:
            return
        kb = brow_obj.shape_key_add(name=name, from_mix=False)
        kb.value = 0.0
        for i in range(n_verts):
            co = basis.data[i].co.copy()
            if (side_sign > 0 and co.x >= 0.0) or (side_sign < 0 and co.x < 0.0):
                t = max(0.0, min(1.0, (abs(co.x) - min_ax) / span_ax))
                res = fn_mm(t, side_sign)
                dx_mm, dz_mm = res[0], res[1]
                df_mm = res[2] if len(res) > 2 else 0.0
                # Convert mm to meters (dx_mm is in +X for _L, mirrored by side_sign for _R)
                co += local_right * (dx_mm * 0.001 * side_sign) + local_up * (dz_mm * 0.001) + local_fwd * (df_mm * 0.001)
            kb.data[i].co = co

    for suffix, sign in (("_L", 1.0), ("_R", -1.0)):
        # Exact Genshin (Amber) inner/mid/outer mm profiles:
        _make_brow_key(f"Brow_Trouble{suffix}", sign, lambda t, s: (_lerp3(t, 1.2, 0.0, -0.1), _lerp3(t, 10.9, -1.8, -3.1)))
        _make_brow_key(f"Brow_Smily{suffix}", sign, lambda t, s: (_lerp3(t, 0.9, 0.0, -1.0), _lerp3(t, 2.3, 0.9, -7.9)))
        _make_brow_key(f"Brow_Angry{suffix}", sign, lambda t, s: (_lerp3(t, 2.6, 1.0, -2.1), _lerp3(t, -7.4, -0.3, 8.5)))
        _make_brow_key(f"Brow_Shy{suffix}", sign, lambda t, s: (_lerp3(t, 1.2, 0.0, 0.0), _lerp3(t, 6.6, -0.3, -1.4)))
        _make_brow_key(f"Brow_Up{suffix}", sign, lambda t, s: (0.0, 11.5))
        _make_brow_key(f"Brow_Down{suffix}", sign, lambda t, s: (0.0, -13.2))
        # Squeeze inward toward nose bridge while staying slightly forward of curved forehead skin
        _make_brow_key(f"Brow_Squeeze{suffix}", sign, lambda t, s: (-5.5, -0.7, 2.5))


def _standardize_milastra_face_shapekeys():
    """Rename Face/Brow and replicate exact Genshin (Amber-matched) shapekey sets on a single clean Face mesh."""
    from mathutils import Vector

    rename_map = {
        "Eye_Sad": "Eye_Wail",
        "Eye_Angry": "Eye_Hostility",
        "Mouth_A": "Mouth_A01",
        "Mouth_Small": "Mouth_Line02",
        "Mouth_Smile": "Mouth_Smile01",
        "Mouth_Angry": "Mouth_Angry01",
        "Mouth_Fury": "Mouth_Fury01",
    }

    # 1. Rename Eyebrows_* mesh to Brow and build exact Genshin Brow shapekey set
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        low = obj.name.lower()
        if "eyebrow" in low or low == "brow":
            obj.name = "Brow"
            _build_milastra_brow_shapekeys(obj)

    # 2. Keep Milastra face mesh as a single continuous Face mesh (no cheek seam, all teeth/tongue intact!)
    face_candidates = [
        o for o in list(bpy.data.objects)
        if o.type == "MESH"
        and o.data
        and getattr(o.data, "shape_keys", None)
        and "Basis" in o.data.shape_keys.key_blocks
        and any(k.name.startswith(("Eye_", "Mouth_")) for k in o.data.shape_keys.key_blocks)
    ]

    for obj in face_candidates:
        obj.name = "Face"
        sk = obj.data.shape_keys
        kbs = sk.key_blocks
        basis = kbs["Basis"]

        # Rename Milastra shapekeys to standard Genshin names
        for old_name, new_name in rename_map.items():
            if old_name in kbs and new_name not in kbs:
                kbs[old_name].name = new_name

        # Split combined Eye_WinkB into independent Eye_WinkB_L (X >= 0) and Eye_WinkB_R (X < 0)
        if "Eye_WinkB" in kbs and "Eye_WinkB_L" not in kbs and "Eye_WinkB_R" not in kbs:
            _add_weighted_shapekey(obj, "Eye_WinkB_L", [("Eye_WinkB", 1.0)], side_filter=lambda co: 1.0 if co.x >= 0.0 else 0.0)
            _add_weighted_shapekey(obj, "Eye_WinkB_R", [("Eye_WinkB", 1.0)], side_filter=lambda co: 1.0 if co.x < 0.0 else 0.0)
            try:
                obj.shape_key_remove(kbs["Eye_WinkB"])
            except Exception:
                pass

        skin_verts, tongue_verts, teeth_verts = _find_milastra_face_skin_and_tongue_verts(obj)
        inv_rot = obj.matrix_world.to_3x3().inverted()
        local_fwd = (inv_rot @ Vector((0.0, -1.0, 0.0))).normalized()
        local_up = (inv_rot @ Vector((0.0, 0.0, 1.0))).normalized()
        local_right = (inv_rot @ Vector((1.0, 0.0, 0.0))).normalized()

        # Identify mouth skin vertices (verts on skin_verts displaced by Mouth_A01 / Mouth_Smile01)
        mouth_skin_verts = set()
        for mk in ("Mouth_A01", "Mouth_Smile01", "Mouth_Angry01"):
            if mk in kbs:
                mk_d = kbs[mk].data
                for vi in skin_verts:
                    if (mk_d[vi].co - basis.data[vi].co).length > 0.0004:
                        mouth_skin_verts.add(vi)

        # Compute mouth center Y/Z (in local_up) for parametric lip edits (Neko01, Line01, Line02)
        if mouth_skin_verts:
            m_ups = [basis.data[vi].co.dot(local_up) for vi in mouth_skin_verts]
            mouth_mid_up = 0.5 * (min(m_ups) + max(m_ups))
            m_xs = [abs(basis.data[vi].co.x) for vi in mouth_skin_verts]
            mouth_half_w = max(max(m_xs), 0.015)
        else:
            mouth_mid_up = 0.0
            mouth_half_w = 0.02

        # --- FULL GENSHIN MOUTH SHAPEKEYS (matched to Jean reference) ---
        _add_weighted_shapekey(obj, "Mouth_Default", [])
        # Mouth_Open01 (Mouth-Control +Y): parted lips showing clenched teeth (skin_verts ONLY; teeth stay at Basis!)
        kb_open1 = _add_weighted_shapekey(
            obj,
            "Mouth_Open01",
            [("Mouth_A01", 0.30)],
            filter_verts=skin_verts,
        )
        if tongue_verts:
            for vi in tongue_verts:
                kb_open1.data[vi].co += local_fwd * (-0.0012) + local_up * (-0.0018)

        # Mouth_Smile02: Big happy open laugh (D-shape; full mesh so teeth & tongue open naturally like Jean)
        _add_weighted_shapekey(obj, "Mouth_Smile02", [("Mouth_Smile01", 0.95), ("Mouth_A01", 0.85)])

        # Mouth_Angry02: Grit teeth (Jean: lip_up=+5.6mm, lip_dn=-5.0mm, teeth clenched at Basis, tongue tucked)
        kb_ang2 = _add_weighted_shapekey(
            obj,
            "Mouth_Angry02",
            [("Mouth_Angry01", 0.55), ("Mouth_A01", 0.46)],
            filter_verts=skin_verts,
        )
        # Mouth_Angry03: Wider snarling grit teeth (Jean: clenched teeth framed tightly, zero bottom gap)
        kb_ang3 = _add_weighted_shapekey(
            obj,
            "Mouth_Angry03",
            [("Mouth_Angry01", 0.90), ("Mouth_A01", 0.52)],
            filter_verts=skin_verts,
        )
        # Tuck tongue slightly back & down on grit-teeth keys so clenched white teeth show cleanly like Jean
        if tongue_verts:
            for kb, fwd_d, up_d in ((kb_ang2, -0.0015, -0.0022), (kb_ang3, -0.0020, -0.0022)):
                for vi in tongue_verts:
                    kb.data[vi].co += local_fwd * fwd_d + local_up * up_d
        # Widen corners slightly & dip center upper lip on Mouth_Angry03 for Jean's classic snarl curve
        for vi in mouth_skin_verts:
            b_co = basis.data[vi].co
            ax = abs(b_co.x)
            if ax < mouth_half_w:
                kb_ang3.data[vi].co += local_right * (b_co.x * 0.14)
            if b_co.dot(local_up) >= mouth_mid_up - 0.001 and ax < mouth_half_w * 0.45:
                w = 1.0 - ax / (mouth_half_w * 0.45)
                kb_ang3.data[vi].co += local_up * (-0.0020 * w)

        # Mouth_Doya01: Closed smug asymmetric smirk (smooth left-to-right ramp on skin_verts ONLY)
        _add_weighted_shapekey(
            obj,
            "Mouth_Doya01",
            [("Mouth_Smile01", 1.05)],
            side_filter=lambda co: 0.05 + 0.95 * max(0.0, min(1.0, (co.x / mouth_half_w + 1.0) * 0.5)),
            filter_verts=skin_verts,
        )
        # Mouth_Doya02: Open smug asymmetric teeth-grin (Jean: lifted right corner, clenched teeth at Basis!)
        kb_doya2 = _add_weighted_shapekey(
            obj,
            "Mouth_Doya02",
            [("Mouth_Doya01", 1.0), ("Mouth_A01", 0.36)],
            side_filter=lambda co: 0.12 + 0.88 * max(0.0, min(1.0, (co.x / mouth_half_w + 1.0) * 0.5)),
            filter_verts=skin_verts,
        )
        if tongue_verts:
            for vi in tongue_verts:
                kb_doya2.data[vi].co += local_fwd * (-0.0012) + local_up * (-0.0018)

        # Mouth_Neko01: True cat mouth ':3' (strong center dip, rounded twin arches like Jean)
        kb_neko = _add_weighted_shapekey(obj, "Mouth_Neko01", [("Mouth_Smile01", 0.70)], filter_verts=skin_verts)
        for vi in mouth_skin_verts:
            b_co = basis.data[vi].co
            ax = abs(b_co.x)
            if ax < mouth_half_w * 0.95:
                nx = ax / mouth_half_w
                wave = (-0.0032 * max(0.0, 1.0 - nx / 0.30)) + (0.0032 * max(0.0, 1.0 - abs(nx - 0.50) / 0.32))
                kb_neko.data[vi].co += local_up * wave

        # Mouth_Pero01: Cute side tongue lick (parted smile + tongue tip out right corner like Jean)
        kb_pero1 = _add_weighted_shapekey(
            obj,
            "Mouth_Pero01",
            [("Mouth_Smile01", 0.90), ("Mouth_Open01", 0.55)],
            filter_verts=skin_verts,
        )
        # Mouth_Pero02: Cute center tongue blep (parted smile + tongue tip out center like Jean)
        kb_pero2 = _add_weighted_shapekey(
            obj,
            "Mouth_Pero02",
            [("Mouth_Smile01", 0.85), ("Mouth_Open01", 0.65)],
            filter_verts=skin_verts,
        )
        # Mouth_BigTongue01: Wide open mouth with big tongue out
        kb_bigt = _add_weighted_shapekey(obj, "Mouth_BigTongue01", [("Mouth_A01", 1.0), ("Mouth_Fury01", 0.15)])

        if tongue_verts:
            # Weight displacement from tongue root (t=0.2) to tongue tip (t=1.0) along local_fwd, matching Jean's tongue stretch
            t_fwds = [basis.data[vi].co.dot(local_fwd) for vi in tongue_verts]
            t_min_f, t_max_f = min(t_fwds), max(t_fwds)
            t_span_f = max(t_max_f - t_min_f, 1e-4)
            for kb, fwd_d, up_d, right_d, tip_narrow in (
                (kb_pero1, 0.0155, 0.0020, 0.0135, 0.35),
                (kb_pero2, 0.0145, -0.0020, 0.0, 0.25),
                (kb_bigt, 0.0110, -0.0035, 0.0, -0.15),
            ):
                for vi in tongue_verts:
                    b_co = basis.data[vi].co
                    t_norm = max(0.0, min(1.0, (b_co.dot(local_fwd) - t_min_f) / t_span_f))
                    w_t = 0.20 + 0.80 * t_norm
                    # Taper tongue tip slightly on Pero01/Pero02 so it fits cleanly between the lips
                    x_taper = -b_co.x * tip_narrow * t_norm
                    kb.data[vi].co += (
                        local_fwd * (fwd_d * w_t)
                        + local_up * (up_d * w_t)
                        + local_right * (right_d * w_t + x_taper)
                    )

        # Mouth_Line01 (Mouth-Control +X): Wide flat straight mouth (smooth falloff inside lip region only)
        kb_line1 = _add_weighted_shapekey(obj, "Mouth_Line01", [])
        lip_limit = min(mouth_half_w, 0.026)
        for vi in mouth_skin_verts:
            b_co = basis.data[vi].co
            ax = abs(b_co.x)
            if ax < lip_limit:
                falloff = 1.0 - (ax / lip_limit) ** 2
                dx = b_co.x * 0.24 * falloff
                kb_line1.data[vi].co = b_co + local_right * dx

        # Mouth_Line02 (Mouth-Control -X): Renamed directly from native Mouth_Small; fallback if absent
        if "Mouth_Line02" not in kbs:
            kb_line2 = _add_weighted_shapekey(obj, "Mouth_Line02", [], filter_verts=skin_verts)
            for vi in mouth_skin_verts:
                b_co = basis.data[vi].co
                ax = abs(b_co.x)
                if ax < lip_limit:
                    falloff = 1.0 - (ax / lip_limit) ** 2
                    dx = -b_co.x * 0.36 * falloff
                    purse = 0.0018 * falloff
                    kb_line2.data[vi].co += local_right * dx + local_fwd * purse

        # --- FULL GENSHIN EYE SHAPEKEYS (matched to Amber reference) ---
        _add_weighted_shapekey(obj, "Eye_Default", [])
        # Eye_WinkC_L/R: Flat horizontal closed eye (blend of WinkA '^' and WinkB 'u')
        _add_weighted_shapekey(obj, "Eye_WinkC_L", [("Eye_WinkA_L", 0.50), ("Eye_WinkB_L", 0.55)])
        _add_weighted_shapekey(obj, "Eye_WinkC_R", [("Eye_WinkA_R", 0.50), ("Eye_WinkB_R", 0.55)])
        # Eye_Jito: Flat half-lidded unimpressed stare (~55% closed)
        _add_weighted_shapekey(obj, "Eye_Jito", [("Eye_WinkA_L", 0.32), ("Eye_WinkA_R", 0.32), ("Eye_WinkB_L", 0.28), ("Eye_WinkB_R", 0.28)])
        # Eye_Tired: Heavy-lidded sleepy eyes (~70% closed with gentle sad droop)
        _add_weighted_shapekey(obj, "Eye_Tired", [("Eye_WinkB_L", 0.55), ("Eye_WinkB_R", 0.55), ("Eye_Wail", 0.25)])
        # Eye_WUp: Wide/raised upper lids (using native Eye_Ha!)
        _add_weighted_shapekey(obj, "Eye_WUp", [("Eye_Ha", 0.45)])
        # Eye_WDown: Gently lowered upper lids
        _add_weighted_shapekey(obj, "Eye_WDown", [("Eye_WinkB_L", 0.24), ("Eye_WinkB_R", 0.24)])
        # Eye_Lowereyelid: Raise ONLY lower-eyelid vertices (below eye vertical center)
        kb_low = _add_weighted_shapekey(obj, "Eye_Lowereyelid", [])
        if "Eye_WinkA_L" in kbs and "Eye_WinkA_R" in kbs:
            eye_verts = set()
            for ek in ("Eye_WinkA_L", "Eye_WinkA_R", "Eye_WinkB_L", "Eye_WinkB_R"):
                if ek in kbs:
                    ek_d = kbs[ek].data
                    for vi in range(len(basis.data)):
                        if (ek_d[vi].co - basis.data[vi].co).length > 0.001:
                            eye_verts.add(vi)
            if eye_verts:
                e_ups = [basis.data[vi].co.dot(local_up) for vi in eye_verts]
                e_min_u, e_max_u = min(e_ups), max(e_ups)
                e_mid_u = e_min_u + 0.42 * (e_max_u - e_min_u)
                for vi in eye_verts:
                    u = basis.data[vi].co.dot(local_up)
                    if u < e_mid_u:
                        # Smoothly lift lower eyelid up (+3.5mm peak at lower lash line)
                        w = max(0.0, 1.0 - abs(u - (e_min_u + 0.22 * (e_max_u - e_min_u))) / max(0.25 * (e_max_u - e_min_u), 1e-4))
                        kb_low.data[vi].co = basis.data[vi].co + local_up * (0.0038 * w)

        for k in obj.data.shape_keys.key_blocks:
            if k.name != "Basis":
                k.value = 0.0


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


def _is_image_already_skin_baked(img, skin_srgb, is_face: bool = False) -> bool:
    """Return True if a Body/Face diffuse image already has the target skin tone baked in (avoid double-tinting!)."""
    if not img:
        return False
    if "skintone" in img.name.lower():
        return True
    if _is_orange_mask_image(img):
        return False
    try:
        w, h = int(img.size[0]), int(img.size[1])
        if w <= 0 or h <= 0 or not img.pixels:
            return False
        y = int(h * 0.30) if is_face else (h // 2)
        idx = (y * w + (w // 2)) * 4
        r, g, b = float(img.pixels[idx]), float(img.pixels[idx + 1]), float(img.pixels[idx + 2])
        # Near-white neutral diffuse (e.g. Face_P0294 / Face_P0313 / BaseBody_Common_01) needs tinting!
        if r > 0.93 and g > 0.91 and b > 0.88:
            return False
        # Already matches target _SkinTintColor (sRGB) -> already baked!
        sr, sg, sb = float(skin_srgb[0]), float(skin_srgb[1]), float(skin_srgb[2])
        if max(abs(r - sr), abs(g - sg), abs(b - sb)) < 0.12:
            return True
    except Exception:
        pass
    return False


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
            and _get_milastra_shader_node(m.node_tree) is not None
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
            skin_srgb = colours["_SkinTintColor"]
            skin_lin = _srgb_to_linear_rgba(skin_srgb)
            warm_lin = _srgb_to_linear_rgba(colours["_FirstShadowMultColor"]) if "_FirstShadowMultColor" in colours else None
            cold_lin = _srgb_to_linear_rgba(colours["_CoolShadowMultColor"]) if "_CoolShadowMultColor" in colours else None

            for t in targets:
                if t not in ("body", "face"):
                    continue
                for mat in _find_target_mats(t):
                    nt = mat.node_tree
                    pt = _get_milastra_shader_node(nt)
                    diff_in = pt.inputs.get("Diffuse Color") or pt.inputs.get("Base Color") or pt.inputs.get("Color")
                    if not diff_in:
                        continue
                    if warm_lin and "Warm Shadow Color" in pt.inputs and not pt.inputs["Warm Shadow Color"].links:
                        pt.inputs["Warm Shadow Color"].default_value = warm_lin
                    if cold_lin and "Cold Shadow Color" in pt.inputs and not pt.inputs["Cold Shadow Color"].links:
                        pt.inputs["Cold Shadow Color"].default_value = cold_lin

                    tex_node = _get_milastra_diffuse_node(nt, is_face=(t == "face"))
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
                    if _is_image_already_skin_baked(tex_node.image, skin_srgb, is_face=(t == "face")):
                        for l in list(diff_in.links):
                            nt.links.remove(l)
                        nt.links.new(tex_node.outputs["Color"], diff_in)
                        for old_name in ("Milastra_Skin_RGB", "Milastra_Body_Skin_Color", "Milastra_Body_Skin_Mult", "Milastra_Face_Skin_Mult"):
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
                pt = _get_milastra_shader_node(nt)
                diff_in = pt.inputs.get("Diffuse Color") or pt.inputs.get("Base Color") or pt.inputs.get("Color")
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

                        # Exact Milastra shader UV1 formula:
                        # eyeAt = vec2(min(u1, 1 - u1) * 2.0 + 0.04, v1 * 2.0 - 0.6)
                        # Since min(u1, 1 - u1) = 0.5 - |u1 - 0.5|, eyeAt.x = 1.04 - 2.0 * |u1 - 0.5|
                        em_map = nt.nodes.get("Milastra_Eye_Makeup_Map") or nt.nodes.new("ShaderNodeMapping")
                        em_map.name = "Milastra_Eye_Makeup_Map"
                        em_map.vector_type = "POINT"
                        em_map.location = (-520, -150)
                        em_map.inputs["Scale"].default_value = (-2.0, 2.0, 1.0)
                        em_map.inputs["Location"].default_value = (1.04, -0.6, 0.0)
                        nt.links.new(comb.outputs["Vector"], em_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Eye_Makeup") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Eye_Makeup"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-340, -150)
                        nt.links.new(em_map.outputs["Vector"], tex_n.inputs["Vector"])

                        em_linear = float(numbers.get("_EyeMakeupLinearBlend", 1.0) or 0.0)
                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Eye_Makeup_Mix":
                            mix = nt.nodes.get("Milastra_Eye_Makeup_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Eye_Makeup_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX" if em_linear >= 0.5 else "MULTIPLY"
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

                        # Exact Milastra shader UV1 formula:
                        # off = uv1 - 0.5; rot(off, turn) * scale + 0.5 + center * scale
                        sx_fd = float(numbers.get("_FaceDecalPatternScaleX", 1.0) or 1.0)
                        sy_fd = float(numbers.get("_FaceDecalPatternScaleY", 1.0) or 1.0)
                        cx_fd = float(numbers.get("_FaceDecalPatternCenterX", 0.0) or 0.0)
                        cy_fd = float(numbers.get("_FaceDecalPatternCenterY", 0.0) or 0.0)
                        rot_fd = float(numbers.get("_FaceDecalPatternRotation", 0.0) or 0.0)

                        fd_sub = nt.nodes.get("Milastra_FD_Sub") or nt.nodes.new("ShaderNodeVectorMath")
                        fd_sub.name = "Milastra_FD_Sub"
                        fd_sub.operation = "SUBTRACT"
                        fd_sub.location = (-900, -450)
                        fd_sub.inputs[1].default_value = (0.5, 0.5, 0.0)
                        nt.links.new(uv1.outputs["UV"], fd_sub.inputs[0])

                        fd_map = nt.nodes.get("Milastra_Face_Decal_Map") or nt.nodes.new("ShaderNodeMapping")
                        fd_map.name = "Milastra_Face_Decal_Map"
                        fd_map.vector_type = "POINT"
                        fd_map.location = (-740, -450)
                        fd_map.inputs["Rotation"].default_value = (0.0, 0.0, -rot_fd)
                        fd_map.inputs["Scale"].default_value = (sx_fd, sy_fd, 1.0)
                        fd_map.inputs["Location"].default_value = (
                            0.5 + cx_fd * sx_fd,
                            0.5 + cy_fd * sy_fd,
                            0.0,
                        )
                        nt.links.new(fd_sub.outputs["Vector"], fd_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Face_Decal") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Face_Decal"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-550, -450)
                        nt.links.new(fd_map.outputs["Vector"], tex_n.inputs["Vector"])

                        fd_linear = float(numbers.get("_FaceDecalLinearBlend", 1.0) or 0.0)
                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Face_Decal_Mix":
                            mix = nt.nodes.get("Milastra_Face_Decal_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Face_Decal_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX" if fd_linear >= 0.5 else "MULTIPLY"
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

                        # Exact Milastra shader UV1 formula: lipAt = uv1 * 5.0 + (-2.0, -0.8)
                        lm_map = nt.nodes.get("Milastra_Lip_Makeup_Map") or nt.nodes.new("ShaderNodeMapping")
                        lm_map.name = "Milastra_Lip_Makeup_Map"
                        lm_map.vector_type = "POINT"
                        lm_map.location = (-780, -720)
                        lm_map.inputs["Scale"].default_value = (5.0, 5.0, 1.0)
                        lm_map.inputs["Location"].default_value = (-2.0, -0.8, 0.0)
                        nt.links.new(uv1.outputs["UV"], lm_map.inputs["Vector"])

                        tex_n = nt.nodes.get("Milastra_Lip_Makeup") or nt.nodes.new("ShaderNodeTexImage")
                        tex_n.name = "Milastra_Lip_Makeup"
                        tex_n.image = img
                        tex_n.extension = "CLIP"
                        tex_n.location = (-550, -720)
                        nt.links.new(lm_map.outputs["Vector"], tex_n.inputs["Vector"])

                        lm_linear = float(numbers.get("_LipMakeupLinearBlend", 1.0) or 0.0)
                        cur_src = diff_in.links[0].from_socket
                        if cur_src.node.name != "Milastra_Lip_Makeup_Mix":
                            mix = nt.nodes.get("Milastra_Lip_Makeup_Mix") or nt.nodes.new("ShaderNodeMix")
                            mix.name = "Milastra_Lip_Makeup_Mix"
                            mix.data_type = "RGBA"
                            mix.blend_type = "MIX" if lm_linear >= 0.5 else "MULTIPLY"
                            mix.location = (-220, -720)
                            for l in list(diff_in.links):
                                nt.links.remove(l)
                            nt.links.new(tex_n.outputs["Alpha"], mix.inputs[0])
                            nt.links.new(cur_src, mix.inputs[6])
                            nt.links.new(tex_n.outputs["Color"], mix.inputs[7])
                            nt.links.new(mix.outputs[2], diff_in)

    return applied_skin_tone


def _fix_milastra_outfit_bottom_texture(extract_dir):
    """Ensure HoYoverse - BaseBody Bottom uses the outfit's Bottom texture (e.g. S0155) rather than BaseBody underwear (S0063) when both exist."""
    if not extract_dir or not os.path.isdir(extract_dir):
        return
    bottom_mat = next(
        (m for m in bpy.data.materials if getattr(m, "use_nodes", False) and m.name.lower().endswith(" bottom") and "outlines" not in m.name.lower()),
        None,
    )
    if not bottom_mat or not bottom_mat.node_tree:
        return
    diff_n = _get_milastra_diffuse_node(bottom_mat.node_tree, is_face=False)
    if not diff_n or not getattr(diff_n, "image", None) or "s0063" not in diff_n.image.name.lower():
        return
    outfit_diffs = [
        f for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*Bottom*Diffuse*.png"), recursive=True))
        if "s0063" not in os.path.basename(f).lower() and not os.path.basename(f).startswith("._")
    ]
    if not outfit_diffs:
        return
    new_diff = bpy.data.images.load(outfit_diffs[0], check_existing=True)
    try:
        new_diff.colorspace_settings.name = "sRGB"
        new_diff.alpha_mode = "CHANNEL_PACKED"
    except Exception:
        pass
    outfit_lms = [
        f for f in sorted(glob.glob(os.path.join(extract_dir, "**", "*Bottom*Lightmap*.png"), recursive=True))
        if "s0063" not in os.path.basename(f).lower() and not os.path.basename(f).startswith("._")
    ]
    new_lm = bpy.data.images.load(outfit_lms[0], check_existing=True) if outfit_lms else None
    if new_lm:
        try:
            new_lm.colorspace_settings.name = "Non-Color"
            new_lm.alpha_mode = "CHANNEL_PACKED"
        except Exception:
            pass
    for m in (bottom_mat, bpy.data.materials.get(f"{bottom_mat.name} Outlines")):
        if not m or not getattr(m, "use_nodes", False) or not m.node_tree:
            continue
        dn = _get_milastra_diffuse_node(m.node_tree, is_face=False)
        if dn:
            dn.image = new_diff
        ln = m.node_tree.nodes.get("Main_Lightmap") or m.node_tree.nodes.get("Body_Lightmap_UV0")
        if ln and new_lm:
            ln.image = new_lm


def _apply_milastra_body_sock_overlays(extract_dir: str):
    """Composite Milastra BaseBody UV overlays (stockings & skin-tight gloves: *SockDiffuse*.png)
    onto HoYoverse - BaseBody Body so LegAcc/ArmAcc overlays render over the skin."""
    if not extract_dir or not os.path.isdir(extract_dir):
        return

    overlay_paths = []
    seen = set()

    # 1. Read explicit _ClothDiffuseTex* layer entries from custom outfit JSONs (e.g.
    #    "Feathers of Justice Stockings.json", "Whimsical Spectacle Gloves.json").
    tex_index = {}
    for root, _, files in os.walk(extract_dir):
        for fn in files:
            if fn.lower().endswith((".png", ".tga", ".dds", ".webp")):
                stem = os.path.splitext(fn)[0].lower()
                tex_index.setdefault(stem, os.path.join(root, fn))

    mat_dir = os.path.join(extract_dir, "Materials")
    if os.path.isdir(mat_dir):
        for jf in sorted(os.listdir(mat_dir)):
            if not jf.lower().endswith(".json") or jf.startswith("._"):
                continue
            try:
                with open(os.path.join(mat_dir, jf), "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except Exception:
                continue
            if not isinstance(data, dict) or not isinstance(data.get("layers"), list):
                continue
            for layer in data["layers"]:
                if not isinstance(layer, dict):
                    continue
                tex_map = layer.get("textures") or {}
                for slot_key in sorted(tex_map.keys()):
                    if "diffuse" not in slot_key.lower():
                        continue
                    tex_name = str(tex_map[slot_key] or "").strip()
                    if not tex_name:
                        continue
                    stem = os.path.splitext(os.path.basename(tex_name))[0].lower()
                    fpath = tex_index.get(stem)
                    if fpath and fpath not in seen:
                        seen.add(fpath)
                        overlay_paths.append(fpath)

    # 2. Fallback scan for any *SockDiffuse*.png not listed in a custom JSON.
    for fpath in sorted(glob.glob(os.path.join(extract_dir, "**", "*SockDiffuse*.png"), recursive=True)):
        if fpath not in seen:
            seen.add(fpath)
            overlay_paths.append(fpath)

    if not overlay_paths:
        return

    for mat in bpy.data.materials:
        if not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        m_low = mat.name.lower()
        if "basebody body" not in m_low or "outlines" in m_low:
            continue
        nt = mat.node_tree
        primotoon = nt.nodes.get("PrimoToon")
        if not primotoon:
            continue
        diff_in = primotoon.inputs.get("Diffuse Color")
        if not diff_in or not diff_in.links:
            continue

        current_color_sock = diff_in.links[0].from_socket
        base_x = getattr(current_color_sock.node, "location", (0, 0))[0]
        base_y = getattr(current_color_sock.node, "location", (0, 0))[1]

        # Milastra SockDiffuse (stockings & skin-tight gloves) are authored in UV1 space
        # (arms/hands in corners, legs in center, torso/chest collapsed to transparent (0, 0)).
        uv1_node = nt.nodes.get("Milastra_Body_SockUV1")
        if uv1_node is None:
            uv1_node = nt.nodes.new("ShaderNodeUVMap")
            uv1_node.name = "Milastra_Body_SockUV1"
            uv1_node.uv_map = "UV1"
            uv1_node.location = (base_x - 240, base_y - 300)

        for idx, fpath in enumerate(overlay_paths):
            node_name = f"Milastra_Body_SockOverlay_{idx}"
            if nt.nodes.get(node_name):
                continue
            try:
                img = bpy.data.images.load(fpath, check_existing=True)
            except Exception:
                continue
            if not img:
                continue
            try:
                img.pack()
            except Exception:
                pass
            try:
                img.colorspace_settings.name = "sRGB"
                img.alpha_mode = "CHANNEL_PACKED"
            except Exception:
                pass

            tex_node = nt.nodes.new("ShaderNodeTexImage")
            tex_node.name = node_name
            tex_node.label = f"Body Overlay ({os.path.basename(fpath)})"
            tex_node.image = img
            tex_node.extension = "CLIP"
            tex_node.location = (base_x, base_y - 300 * (idx + 1))
            nt.links.new(uv1_node.outputs["UV"], tex_node.inputs["Vector"])

            mix_node = nt.nodes.new("ShaderNodeMix")
            mix_node.name = f"Milastra_Body_SockMix_{idx}"
            mix_node.data_type = "RGBA"
            mix_node.blend_type = "MIX"
            mix_node.clamp_factor = True
            mix_node.location = (base_x + 280 * (idx + 1), base_y - 80 * idx)

            nt.links.new(tex_node.outputs["Alpha"], mix_node.inputs[0])
            nt.links.new(current_color_sock, mix_node.inputs[6])
            nt.links.new(tex_node.outputs["Color"], mix_node.inputs[7])
            current_color_sock = mix_node.outputs[2]

        for link in list(diff_in.links):
            nt.links.remove(link)
        nt.links.new(current_color_sock, diff_in)
        print(f"[MILASTRA] Composited {len(overlay_paths)} BaseBody overlay(s) onto '{mat.name}'")


def _hide_milastra_particle_vfx_meshes():
    """Hide Beyd_Eff_* / BdOnly particle-card meshes (miHoYo/Particles shaders) that render as opaque black quads."""
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or not obj.data.materials:
            continue
        mats = [m for m in obj.data.materials if m is not None]
        if not mats:
            continue
        is_all_particle_vfx = all(
            "bdonly" in m.name.lower()
            or "beyd_eff_" in str(m.get("_original_material_name", "")).lower()
            for m in mats
        )
        if is_all_particle_vfx:
            try:
                obj.hide_set(True)
            except Exception:
                pass
            obj.hide_viewport = True
            obj.hide_render = True


def apply_milastra_face_skin_tint():
    """Apply Milastra post-setup material fixes (SubXX split, BaseBody skin, Face tint, Outlines)."""
    if not _is_milastra_scene():
        return
    _rename_mesh_color_attributes(SHADER_COLOR_ATTRIBUTE_NAME)
    extract_dir = _find_extract_dir_for_milastra()
    _fix_milastra_sub_materials(extract_dir)
    _fix_milastra_outfit_bottom_texture(extract_dir)
    _fix_milastra_missing_mat_json_defaults()
    _fix_milastra_alpha_cutout_materials(extract_dir)
    applied_override_skin = _apply_milastra_override_jsons(extract_dir)
    if not applied_override_skin:
        _fix_milastra_basebody_real_skin_diffuse(extract_dir)
    _apply_milastra_body_sock_overlays(extract_dir)
    _hide_milastra_particle_vfx_meshes()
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
            _fix_milastra_inverted_winding()
            _standardize_milastra_face_shapekeys()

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
