"""Silver Palace (SP) material replacement, texture binding, and JSON parameter application."""

import os
import bpy

from setup_wizard.import_order import (
    CHARACTER_MODEL_FOLDER_FILE_PATH,
    SILVER_PALACE_ROOT_FOLDER_FILE_PATH,
    get_active_character_directory,
    get_cache,
)
from setup_wizard.utils.sp_json_parser import (
    classify_sp_material,
    find_sp_fallback_texture,
    find_sp_material_data,
    index_sp_material_jsons,
    index_sp_textures,
)


SP_TEMPLATE_MATERIALS = (
    "SP - Body",
    "SP - Skin",
    "SP - Face",
    "SP - Hair",
    "SP - Eye",
    "SP - Cornea",
    "SP - EyeTrans",
    "SP - LashShadow",
    "SP - Translucent",
    "SP - Outlines",
)


def resolve_sp_character_dir(context=None, fallback_dir=None):
    if fallback_dir and os.path.isdir(fallback_dir):
        return fallback_dir
    if context and getattr(context, "scene", None):
        from ..operators.sp_operations import _find_sp_armature
        arm = _find_sp_armature(context)
        ctrl = arm.get("_sp_control") if arm else None
        folder = (ctrl or arm).get("_sp_dir") if arm else None
        if folder and os.path.isdir(folder):
            return folder
        d = context.scene.get("setup_wizard_imported_model_dir")
        if d and os.path.isdir(d):
            return d
    d = get_active_character_directory()
    if d and os.path.isdir(d):
        return d
    cache = get_cache(True)
    for key in (SILVER_PALACE_ROOT_FOLDER_FILE_PATH, CHARACTER_MODEL_FOLDER_FILE_PATH):
        d = cache.get(key)
        if d and os.path.isdir(d):
            return d
    return None


def _load_image(filepath, colorspace="sRGB"):
    if not filepath or not os.path.isfile(filepath):
        return None
    norm = os.path.normcase(os.path.abspath(filepath))
    for img in bpy.data.images:
        try:
            if img.filepath and os.path.normcase(os.path.abspath(bpy.path.abspath(img.filepath))) == norm:
                if img.colorspace_settings.name != colorspace:
                    img.colorspace_settings.name = colorspace
                return img
        except Exception:
            pass
    img = bpy.data.images.load(filepath, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    try:
        img.alpha_mode = "STRAIGHT"
    except Exception:
        pass
    return img


def _set_blend_compat(mat, blend_mode_blender, shadow_mode="CLIP", clip_threshold=0.3333, two_sided=False):
    """Apply blend/shadow/culling settings cleanly across Blender 4.1 through 5.x."""
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = blend_mode_blender
        except Exception:
            pass
    if hasattr(mat, "shadow_method"):
        try:
            mat.shadow_method = shadow_mode
        except Exception:
            pass
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = clip_threshold
    if hasattr(mat, "surface_render_method"):
        try:
            mat.surface_render_method = "BLENDED" if blend_mode_blender == "BLEND" else "DITHERED"
        except Exception:
            pass
    mat.use_backface_culling = not two_sided


def _make_null_transparent_material(mat):
    """For UE IsNull translucent helper slots (e.g. Hair01_B / Hair01_BS)."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (200, 0)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (0, 0)
    nt.links.new(tr.outputs["BSDF"], out.inputs["Surface"])
    _set_blend_compat(mat, "BLEND", shadow_mode="NONE", two_sided=True)


def replace_sp_materials(context, directory=None):
    """Replace imported UE placeholder materials on scene meshes with SP shader templates."""
    char_dir = resolve_sp_character_dir(context, directory)
    json_index = index_sp_material_jsons(char_dir) if char_dir else {}
    tex_index = index_sp_textures(char_dir) if char_dir else {}

    replaced_map = {}
    from ..operators.sp_operations import _find_sp_armature
    from ..sp_shader.integration import source_meshes
    meshes = list(source_meshes(context, _find_sp_armature(context)))

    for mesh in meshes:
        for slot in mesh.material_slots:
            orig_mat = slot.material
            if orig_mat is None:
                continue
            orig_name = orig_mat.name
            if not orig_name.startswith("MI_"):
                continue

            if orig_name in replaced_map:
                slot.material = replaced_map[orig_name]
                continue

            mat_data = find_sp_material_data(orig_name, json_index, tex_index)
            template_name = classify_sp_material(orig_name, mat_data)
            template = bpy.data.materials.get(template_name) or bpy.data.materials.get("SP - Body")
            if template is None:
                print(f"[SP MATERIALS] Missing template '{template_name}' for '{orig_name}'")
                continue

            new_name = f"SP - {orig_name}"
            new_mat = template.copy()
            new_mat.name = new_name
            new_mat.use_fake_user = True
            new_mat["_original_material_name"] = orig_name
            new_mat["_sp_template"] = template_name
            new_mat["_sp_cast_outline"] = bool(
                mat_data.get("cast_outline", True) if mat_data else template_name not in ("SP - Cornea", "SP - EyeTrans", "SP - LashShadow", "SP - Translucent")
            )

            if mat_data and mat_data.get("is_null"):
                _make_null_transparent_material(new_mat)
                new_mat["_sp_is_null"] = True
                new_mat["_sp_cast_outline"] = False

            replaced_map[orig_name] = new_mat
            slot.material = new_mat

    print(f"[SP MATERIALS] Replaced {len(replaced_map)} material(s) using SP shader templates.")
    return replaced_map


def _find_shader_group_node(mat):
    if not mat or not mat.use_nodes or not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "GROUP" and n.node_tree and n.node_tree.name.startswith("SP - "):
            return n
    return None


def _assign_tex_node(mat, node_name, img_path, colorspace="sRGB", unlink_if_missing=True):
    if not mat or not mat.use_nodes or not mat.node_tree:
        return False
    node = mat.node_tree.nodes.get(node_name)
    if node is None or node.type != "TEX_IMAGE":
        return False
    if img_path and os.path.isfile(img_path):
        img = _load_image(img_path, colorspace=colorspace)
        if img:
            node.image = img
            return True
    if unlink_if_missing:
        for out_sock in node.outputs:
            for link in list(out_sock.links):
                mat.node_tree.links.remove(link)
    return False


def _set_input(node, name, value):
    if node is None:
        return
    sock = node.inputs.get(name)
    if sock is None or sock.is_linked:
        return
    try:
        if sock.type == "RGBA" and len(value) == 4:
            sock.default_value = tuple(value)
        elif sock.type == "VALUE":
            sock.default_value = float(value)
    except Exception:
        pass


def _first_tex(texs, keys):
    for k in keys:
        if k in texs:
            return texs[k]
    return None


def _make_iridescent_veil_material(mat, color_tex_path, mask_tex_path):
    """Build a sheer iridescent translucent veil shader for UE5 FX cloth slots (e.g. Gratia Equip01_C)."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (220, -140)
    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (220, 120)
    em.inputs["Strength"].default_value = 1.05

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-420, 200)
    lw.inputs["Blend"].default_value = 0.35

    # Soft pearl-ice base blended with iridescent ColorTex2 (T_FX_Color_255) on grazing angles
    col_mix = nt.nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    col_mix.location = (-20, 160)
    col_mix.inputs["A"].default_value = (0.80, 0.89, 1.0, 1.0)
    col_mix.inputs["B"].default_value = (0.86, 0.92, 1.0, 1.0)

    irid_fac = nt.nodes.new("ShaderNodeMath")
    irid_fac.operation = "MULTIPLY_ADD"
    irid_fac.use_clamp = True
    irid_fac.location = (-200, 240)
    irid_fac.inputs[1].default_value = 0.55
    irid_fac.inputs[2].default_value = 0.25
    nt.links.new(lw.outputs["Facing"], irid_fac.inputs[0])
    nt.links.new(irid_fac.outputs["Value"], col_mix.inputs["Factor"])

    if color_tex_path and os.path.isfile(color_tex_path):
        tc = nt.nodes.new("ShaderNodeTexImage")
        tc.name = "SP_ColorTex2"
        tc.location = (-440, -20)
        tc.image = _load_image(color_tex_path, colorspace="sRGB")
        # Lift iridescent texture toward soft pastel pearl so dark noise bands never turn muddy
        lift = nt.nodes.new("ShaderNodeMix")
        lift.data_type = "RGBA"
        lift.location = (-200, 20)
        lift.inputs["Factor"].default_value = 0.45
        lift.inputs["A"].default_value = (0.85, 0.92, 1.0, 1.0)
        nt.links.new(tc.outputs["Color"], lift.inputs["B"])
        nt.links.new(lift.outputs["Result"], col_mix.inputs["B"])

    nt.links.new(col_mix.outputs["Result"], em.inputs["Color"])

    # Sheer opacity driven by MergeTex2.G (4-panel veil mask) + Fresnel edge glow
    op_fres = nt.nodes.new("ShaderNodeMath")
    op_fres.operation = "MULTIPLY_ADD"
    op_fres.use_clamp = True
    op_fres.location = (-40, -180)
    op_fres.inputs[1].default_value = 0.42
    op_fres.inputs[2].default_value = 0.36
    nt.links.new(lw.outputs["Facing"], op_fres.inputs[0])

    op_out = op_fres.outputs["Value"]
    if mask_tex_path and os.path.isfile(mask_tex_path):
        tm = nt.nodes.new("ShaderNodeTexImage")
        tm.name = "SP_MergeTex2"
        tm.location = (-440, -280)
        tm.image = _load_image(mask_tex_path, colorspace="Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-200, -280)
        nt.links.new(tm.outputs["Color"], sep.inputs["Color"])
        op_mul = nt.nodes.new("ShaderNodeMath")
        op_mul.operation = "MULTIPLY"
        op_mul.use_clamp = True
        op_mul.location = (120, -220)
        nt.links.new(sep.outputs["Green"], op_mul.inputs[0])
        nt.links.new(op_fres.outputs["Value"], op_mul.inputs[1])
        op_out = op_mul.outputs["Value"]

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (420, 0)
    nt.links.new(op_out, mix_sh.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    _set_blend_compat(mat, "BLEND", shadow_mode="NONE", two_sided=True)
    mat["_sp_cast_outline"] = False


def _apply_single_sp_material(mat, orig_name, mat_data, tex_index):
    if mat.get("_sp_is_null"):
        return

    template = mat.get("_sp_template", "SP - Body")
    sh_node = _find_shader_group_node(mat)
    texs = mat_data.get("textures", {}) if mat_data else {}
    colors = mat_data.get("colors", {}) if mat_data else {}
    scalars = mat_data.get("scalars", {}) if mat_data else {}
    two_sided = mat_data.get("two_sided", False) if mat_data else False
    clip_val = mat_data.get("opacity_clip", 0.3333) if mat_data else 0.3333
    bm = mat_data.get("blend_mode", "BLEND_Masked") if mat_data else "BLEND_Masked"

    # Special case: UE5 translucent FX veil/cape materials (no BaseMap, uses ColorTex2 + MergeTex2 like Gratia Equip01_C)
    has_explicit_base = bool(_first_tex(texs, ("BaseMap", "PM_Diffuse")))
    if not has_explicit_base and bm == "BLEND_Translucent" and _first_tex(texs, ("ColorTex2", "MergeTex2")):
        _make_iridescent_veil_material(
            mat,
            _first_tex(texs, ("ColorTex2", "MergeTex1")),
            _first_tex(texs, ("MergeTex2",)),
        )
        return

    # BaseMap (do not fall back to another slot's _d texture if JSON has explicit FX/Central textures)
    has_fx_tex = bool(_first_tex(texs, ("Central Tex", "ColorTex2", "MergeTex1", "MergeTex2")))
    base_path = _first_tex(texs, ("BaseMap", "PM_Diffuse")) or (
        None if has_fx_tex else find_sp_fallback_texture(tex_index, orig_name, "_d")
    )
    has_base = _assign_tex_node(mat, "SP_BaseMap", base_path, colorspace="sRGB", unlink_if_missing=True)

    if template in ("SP - Body", "SP - Translucent"):
        mra_path = _first_tex(texs, ("MRA Map", "PM_SpecularMasks")) or find_sp_fallback_texture(tex_index, orig_name, "_mra")
        norm_path = _first_tex(texs, ("NormalMap", "PM_Normals")) or find_sp_fallback_texture(tex_index, orig_name, "_n")
        detail_norm_path = _first_tex(texs, ("Detail NormalMap", "DetailNormalMap"))
        aniso_path = _first_tex(texs, ("Anisotropy Mask",)) or find_sp_fallback_texture(tex_index, orig_name, "_anisomasksp")
        em_path = _first_tex(texs, ("EmissiveMap", "PM_Emissive", "EmissiveFlow Map"))

        has_mra = _assign_tex_node(mat, "SP_MRA", mra_path, colorspace="Non-Color")
        has_norm = _assign_tex_node(mat, "SP_NormalMap", norm_path, colorspace="Non-Color")
        has_detail_norm = _assign_tex_node(mat, "SP_DetailNormalMap", detail_norm_path, colorspace="Non-Color")
        has_aniso = _assign_tex_node(mat, "SP_AnisoMask", aniso_path, colorspace="Non-Color")
        has_em = _assign_tex_node(mat, "SP_EmissiveMap", em_path, colorspace="sRGB")

        if not has_norm:
            _set_input(sh_node, "Normal Strength", 0.0)
        if has_detail_norm:
            _set_input(sh_node, "Detail Normal Strength", 0.65)
            dn_map = mat.node_tree.nodes.get("SP_DetailNormalMapping") if mat.node_tree else None
            if dn_map is not None:
                tile = scalars.get("Detail Normal Tiling", scalars.get("DetailNormalTiling", 12.0))
                dn_map.inputs["Scale"].default_value = (tile, tile, 1.0)
        else:
            _set_input(sh_node, "Detail Normal Strength", 0.0)
        if not has_aniso:
            _set_input(sh_node, "Aniso Intensity", 0.0)
        if has_em:
            _set_input(sh_node, "Emission Strength", 1.2)

        # Gem / crystal / no-BaseMap materials (e.g. Red Rose ruby gems, Munin Body01_C / Equip01_B)
        if not has_base:
            central_path = _first_tex(texs, ("Central Tex",))
            if central_path:
                has_base = _assign_tex_node(mat, "SP_BaseMap", central_path, colorspace="sRGB", unlink_if_missing=True)
            gem_col = colors.get("Center Color Tint") or colors.get("Base Color") or colors.get("BaseMap Color")
            if gem_col and not has_base:
                # Boost very dark gem tint slightly so it reads as deep ruby instead of pure black
                r, g, b, a = gem_col
                if max(r, g, b) < 0.08:
                    r, g, b = min(1.0, r * 3.5 + 0.05), min(1.0, g * 3.5 + 0.01), min(1.0, b * 3.5 + 0.01)
                _set_input(sh_node, "Base Color", (r, g, b, 1.0))
            _set_input(sh_node, "Use Alpha Clip", 0.0)
            if not has_mra:
                rough = scalars.get("Roughness", 0.15)
                met = scalars.get("Metallic", 0.0)
                _set_input(sh_node, "MRA Map", (met, rough, 1.0, 1.0))

        # Apply JSON Body scalars & colors
        if "AnisotropyHighLight01 Color" in colors:
            _set_input(sh_node, "Aniso Color", colors["AnisotropyHighLight01 Color"])
        if "AnisotropyHighLight02 Intensity" in scalars and has_aniso:
            _set_input(sh_node, "Aniso Intensity", min(0.6, scalars["AnisotropyHighLight02 Intensity"]))
        if "Shadow Intensity" in scalars:
            _set_input(sh_node, "Shadow Intensity", max(0.45, min(0.85, scalars["Shadow Intensity"])))

        if template == "SP - Translucent" or bm == "BLEND_Translucent":
            _set_blend_compat(mat, "HASHED", shadow_mode="HASHED", clip_threshold=clip_val, two_sided=True)
        elif bm == "BLEND_Masked":
            _set_blend_compat(mat, "CLIP", shadow_mode="CLIP", clip_threshold=clip_val, two_sided=two_sided)
        else:
            _set_blend_compat(mat, "OPAQUE", shadow_mode="OPAQUE", clip_threshold=clip_val, two_sided=two_sided)

    elif template == "SP - Skin":
        mra_path = _first_tex(texs, ("Skin Mask", "MRA Map", "PM_SpecularMasks")) or find_sp_fallback_texture(tex_index, orig_name, "_mra")
        norm_path = _first_tex(texs, ("NormalMap", "PM_Normals")) or find_sp_fallback_texture(tex_index, orig_name, "_n")
        _assign_tex_node(mat, "SP_MRA", mra_path, colorspace="Non-Color")
        has_norm = _assign_tex_node(mat, "SP_NormalMap", norm_path, colorspace="Non-Color")
        if not has_norm:
            _set_input(sh_node, "Normal Strength", 0.0)

        if "DividingLine Color" in colors:
            _set_input(sh_node, "DividingLine Color", colors["DividingLine Color"])
        if "Fresnel In Light Color" in colors:
            _set_input(sh_node, "Fresnel Light Color", colors["Fresnel In Light Color"])
        if "Fresnel In Shade Color" in colors:
            _set_input(sh_node, "Fresnel Shade Color", colors["Fresnel In Shade Color"])
        _set_blend_compat(mat, "OPAQUE", shadow_mode="OPAQUE", two_sided=two_sided)

    elif template == "SP - Face":
        sdf_path = _first_tex(texs, ("SDF Shadow Map",)) or find_sp_fallback_texture(tex_index, orig_name, "_sdf")
        ao_path = _first_tex(texs, ("DynamicallyAO",)) or find_sp_fallback_texture(tex_index, orig_name, "_dynao")
        spec_path = _first_tex(texs, ("SDF Specular Map", "PM_SpecularMasks")) or find_sp_fallback_texture(tex_index, orig_name, "_specular")

        _assign_tex_node(mat, "SP_SDF", sdf_path, colorspace="Non-Color")
        _assign_tex_node(mat, "SP_SDF_Flipped", sdf_path, colorspace="Non-Color")
        _assign_tex_node(mat, "SP_DynAO", ao_path, colorspace="Non-Color")
        _assign_tex_node(mat, "SP_SDFSpecular", spec_path, colorspace="Non-Color")

        if "SDF DividingLine Color" in colors:
            _set_input(sh_node, "SDF DividingLine Color", colors["SDF DividingLine Color"])
        if "Substance Color" in colors:
            _set_input(sh_node, "Substance Color", colors["Substance Color"])
        _set_blend_compat(mat, "CLIP", shadow_mode="CLIP", clip_threshold=clip_val, two_sided=two_sided)

    elif template == "SP - Hair":
        # UE5 Silver Palace hair BaseMap packs OpacityBrow in Alpha (e.g. Ashley bangs A=0.26..0.60);
        # CHANNEL_PACKED prevents Blender from premultiplying RGB by Alpha (which turned bangs dark grey!).
        base_node = mat.node_tree.nodes.get("SP_BaseMap") if mat.node_tree else None
        if base_node and base_node.image:
            try:
                base_node.image.alpha_mode = "CHANNEL_PACKED"
            except Exception:
                pass
        norm_path = _first_tex(texs, ("NormalMap", "PM_Normals")) or find_sp_fallback_texture(tex_index, orig_name, "_n")
        aniso_path = _first_tex(texs, ("SpecularMask", "PM_SpecularMasks")) or find_sp_fallback_texture(tex_index, orig_name, "_anisomaskps")
        prom_path = _first_tex(texs, ("PromotionMask",)) or find_sp_fallback_texture(tex_index, orig_name, "_prommask")

        has_norm = _assign_tex_node(mat, "SP_NormalMap", norm_path, colorspace="Non-Color")
        _assign_tex_node(mat, "SP_AnisoMask", aniso_path, colorspace="Non-Color")
        _assign_tex_node(mat, "SP_PromMask", prom_path, colorspace="Non-Color")
        if not has_norm:
            _set_input(sh_node, "Normal Strength", 0.0)

        if "Kajiya1_Inner Color" in colors:
            r, g, b, a = colors["Kajiya1_Inner Color"]
            _set_input(sh_node, "Kajiya1 Inner Color", (min(1.0, r * 1.25), min(1.0, g * 1.25), min(1.0, b * 1.25), 1.0))
        if "Kajiya1_Edge Color" in colors:
            _set_input(sh_node, "Kajiya1 Edge Color", colors["Kajiya1_Edge Color"])
        if "Kajiya2_Color" in colors:
            r, g, b, a = colors["Kajiya2_Color"]
            _set_input(sh_node, "Kajiya2 Color", (min(1.0, r * 1.1), min(1.0, g * 1.1), min(1.0, b * 1.1), 1.0))
        if "Kajiya1_Specular Shift" in scalars:
            _set_input(sh_node, "Kajiya1 Shift", scalars["Kajiya1_Specular Shift"])
        if "Kajiya2_Specular Shift" in scalars:
            _set_input(sh_node, "Kajiya2 Shift", scalars["Kajiya2_Specular Shift"])
        if "Kajiya1 ON-OFF" in scalars and scalars["Kajiya1 ON-OFF"] < 0.5:
            _set_input(sh_node, "Kajiya1 Strength", 0.0)
        if "Kajiya2 ON-OFF" in scalars and scalars["Kajiya2 ON-OFF"] < 0.5:
            _set_input(sh_node, "Kajiya2 Strength", 0.0)
        _set_blend_compat(mat, "OPAQUE", shadow_mode="OPAQUE", two_sided=two_sided)

    elif template == "SP - Eye":
        em_path = _first_tex(texs, ("EmissiveMap", "PM_Emissive")) or find_sp_fallback_texture(tex_index, orig_name, "_e")
        _assign_tex_node(mat, "SP_EmissiveMap", em_path, colorspace="sRGB")
        if "Caustic TInt" in colors:
            _set_input(sh_node, "Caustic Tint", colors["Caustic TInt"])
        if "Caustic Light Strength" in scalars:
            _set_input(sh_node, "Caustic Strength", max(0.3, min(2.5, scalars["Caustic Light Strength"] * 0.7)))
        _set_blend_compat(mat, "CLIP", shadow_mode="NONE", clip_threshold=clip_val, two_sided=False)

    elif template == "SP - Cornea":
        mc_path = _first_tex(texs, ("MatcapMap",)) or find_sp_fallback_texture(tex_index, orig_name, "_mc")
        em_path = _first_tex(texs, ("EmissiveMap", "PM_Emissive")) or find_sp_fallback_texture(tex_index, orig_name, "_e")
        _assign_tex_node(mat, "SP_MatcapMap", mc_path, colorspace="sRGB")
        _assign_tex_node(mat, "SP_EmissiveMap", em_path, colorspace="sRGB")
        if "Opacity" in scalars:
            _set_input(sh_node, "Opacity", max(0.05, min(0.60, scalars["Opacity"] * 0.40)))
        if "Matcap Intensity Light" in scalars:
            _set_input(sh_node, "Matcap Intensity", max(0.15, min(2.0, scalars["Matcap Intensity Light"] * 0.30)))
        _set_blend_compat(mat, "BLEND", shadow_mode="NONE", two_sided=False)

    elif template == "SP - EyeTrans":
        if "Opacity" in scalars:
            _set_input(sh_node, "Opacity", max(0.02, min(0.15, scalars["Opacity"] * 0.14)))
        _set_blend_compat(mat, "BLEND", shadow_mode="NONE", two_sided=False)

    elif template == "SP - LashShadow":
        _set_blend_compat(mat, "BLEND", shadow_mode="NONE", two_sided=False)


def import_sp_textures(context, directory=None):
    """Bind textures and JSON parameters to all SP materials in the active scene."""
    char_dir = resolve_sp_character_dir(context, directory)
    if not char_dir:
        print("[SP TEXTURES] No character directory found.")
        return 0

    json_index = index_sp_material_jsons(char_dir)
    tex_index = index_sp_textures(char_dir)

    from ..operators.sp_operations import _find_sp_armature
    from .sp_shader_selection import character_sp_shader
    arm = _find_sp_armature(context)
    shader = character_sp_shader(context, arm)
    if arm:
        arm["sp_shader_type"] = shader
    if shader == 'NEW':
        from ..sp_shader.integration import bind, source_meshes
        count = bind(context, arm, list(source_meshes(context, arm)), json_index, tex_index,
                     _apply_single_sp_material)
        if arm and arm.get("_sp_control"):
            arm["_sp_control"]["_sp_dir"] = char_dir
        return count

    # Only this character: another one in the scene may use the other shader.
    from ..sp_shader.integration import source_meshes
    processed = set()
    for obj in source_meshes(context, arm):
        for slot in obj.material_slots:
            mat = slot.material
            if (not mat or mat.name in processed or not mat.name.startswith("SP - ")
                    or mat.get("_sp_control")):
                continue
            if mat.name in SP_TEMPLATE_MATERIALS:
                continue
            processed.add(mat.name)
            orig_name = mat.get("_original_material_name") or mat.name[5:]
            mat_data = find_sp_material_data(orig_name, json_index, tex_index)
            _apply_single_sp_material(mat, orig_name, mat_data, tex_index)

    print(f"[SP TEXTURES] Configured {len(processed)} Silver Palace material(s) from '{char_dir}'.")
    return len(processed)
