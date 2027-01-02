# Genshin Impact Animate Mode.
# Mirrors WuWa's `wuthering_waves.toggle_animate_mode` (see wuwa_operations.py):
# swaps full shader materials for lightweight unlit materials (diffuse wired
# straight into Material Output) for smooth animation playback. On top of
# that, outline Geometry Nodes modifiers are disabled during Animate Mode.
# Light Vectors stay enabled to preserve lighting attributes on restoration.

import bpy
from bpy.types import Operator


ANIMATE_MODE_SUFFIX = "_Low"
ANIMATE_MODE_SCENE_KEY = "gi_animate_mode"
ANIMATE_ORIG_MAT_KEY = "_gi_animate_orig_mat"
OUTLINE_DRIVER_STATES_KEY = "_gi_animate_outline_driver_states"


def is_low_material(mat) -> bool:
    if not mat:
        return False
    return mat.name.endswith(ANIMATE_MODE_SUFFIX) or bool(mat.get(ANIMATE_ORIG_MAT_KEY))


def find_orig_material(low_mat):
    if not low_mat:
        return None
    orig_name = low_mat.get(ANIMATE_ORIG_MAT_KEY)
    if not orig_name and low_mat.name.endswith(ANIMATE_MODE_SUFFIX):
        orig_name = low_mat.name[:-len(ANIMATE_MODE_SUFFIX)]
    if not orig_name:
        return None
    orig_mat = bpy.data.materials.get(orig_name)
    if not orig_mat:
        for m in bpy.data.materials:
            if m.name == orig_name or m.name.startswith(orig_name + "."):
                orig_mat = m
                break
    return orig_mat


def _is_eye_through_hair_source(mat) -> bool:
    if not mat:
        return False
    name_low = mat.name.lower()
    if "_eyethroughhair" in name_low or "_seethrough" in name_low:
        return True
    tree = getattr(mat, "node_tree", None) if getattr(mat, "use_nodes", False) else None
    if tree:
        aov_names = {
            (getattr(n, "aov_name", "") or "").lower()
            for n in tree.nodes
            if n.type == 'OUTPUT_AOV'
        }
        if "eye color" in aov_names and "eye mask" in aov_names:
            return True
    return False


def _copy_render_visibility_settings(src_mat, dst_mat):
    if not src_mat or not dst_mat:
        return
    for attr in ("surface_render_method", "blend_method", "use_transparency_overlap", "use_backface_culling", "alpha_threshold"):
        if hasattr(src_mat, attr) and hasattr(dst_mat, attr):
            try:
                setattr(dst_mat, attr, getattr(src_mat, attr))
            except Exception:
                pass


def _is_bad_texture_name(name: str) -> bool:
    if not name:
        return False
    n_low = name.lower()
    # Explicitly avoid substring false positives like 'ao' in 'xiao'/'yaoyao' or 'light' in 'highlight'
    bad_tokens = [
        'lightmap', 'light_map', '_lm.', '_lm_', '_ld.', '_ld_', '_id.', '_id_',
        'normal', '_norm.', '_norm_', '_n.', '_n_', 'bump',
        'ramp', 'shadow', '_mask.', '_mask_', 'mask_',
        'metal', 'metallic', 'specular', '_spec.', '_spec_',
        'roughness', 'curvature', 'nyx', 'height', 'depth',
        'ambient_occlusion', 'ambientocclusion', '_ao.', '_ao_', 'ao_'
    ]
    return any(tok in n_low for tok in bad_tokens)


def _find_diffuse_image(mat):
    """Follow Diffuse Color first, then try named color textures.

    The shader connection takes priority over names and image creation order.
    Fallback searches exclude lightmaps, normals, ramps and masks.
    """
    if not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return None

    tree = mat.node_tree

    # 1. Trace backwards from Material Output -> Surface -> Main Shader
    output = None
    for n in tree.nodes:
        if n.type == 'OUTPUT_MATERIAL' and getattr(n, 'is_active_output', True):
            output = n
            break
    if not output:
        output = next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL'), None)

    candidate_nodes = []
    visited = set()

    def shader_candidates(node):
        if node is None or node.as_pointer() in visited:
            return
        visited.add(node.as_pointer())
        candidate_nodes.append(node)
        for inp in node.inputs:
            if node.type == 'REROUTE' or inp.type == 'SHADER':
                for link in inp.links:
                    shader_candidates(link.from_node)

    if output and "Surface" in output.inputs and output.inputs["Surface"].is_linked:
        for link in output.inputs["Surface"].links:
            shader_candidates(link.from_node)

    # Fallback candidate nodes if not found directly through output
    for node in tree.nodes:
        if node.type in ('GROUP', 'BSDF_PRINCIPLED', 'EMISSION') and node not in candidate_nodes:
            candidate_nodes.append(node)

    def connected_image(inp, seen=None):
        seen = seen if seen is not None else set()
        if inp.as_pointer() in seen:
            return None
        seen.add(inp.as_pointer())
        for link in inp.links:
            source = link.from_node
            if source.type == 'TEX_IMAGE' and source.image:
                return source.image
            if source.type == 'REROUTE':
                image = connected_image(source.inputs[0], seen)
                if image:
                    return image
            elif source.type in ('MIX_RGB', 'MIX'):
                # Factors can be masks/lightmaps; inspect the color inputs.
                for color in source.inputs:
                    if color.type == 'RGBA' and color.enabled:
                        image = connected_image(color, seen)
                        if image:
                            return image
        return None

    # The original shader connection is authoritative, including unnamed or
    # unusually named images. Check it before any filename or node-order guess.
    for node in candidate_nodes:
        diffuse = node.inputs.get('Diffuse Color')
        if diffuse is not None:
            image = connected_image(diffuse)
            if image:
                return image

    for node in candidate_nodes:
        target_inputs = []
        for inp_name in ('Diffuse', 'Diffuse (sRGB)', 'Main Diffuse', 'Base Color', 'BaseColor', 'Color', '_MainTex', '_DiffuseTex1'):
            inp = node.inputs.get(inp_name)
            if inp and inp.is_linked:
                target_inputs.append((inp_name, inp))

        for inp_name, inp in target_inputs:
            for link in inp.links:
                from_node = link.from_node
                while from_node and from_node.type == 'REROUTE':
                    from_socket = from_node.inputs[0] if from_node.inputs else None
                    if from_socket and from_socket.is_linked:
                        from_node = from_socket.links[0].from_node
                    else:
                        break
                # Handle Mix RGB / Mix nodes
                if from_node and from_node.type in ('MIX_RGB', 'MIX'):
                    for mix_inp in from_node.inputs:
                        if mix_inp.is_linked:
                            fn = mix_inp.links[0].from_node
                            if fn and fn.type == 'TEX_IMAGE' and getattr(fn, "image", None):
                                if not _is_bad_texture_name(fn.image.name):
                                    return fn.image
                if from_node and from_node.type == 'TEX_IMAGE' and getattr(from_node, "image", None):
                    if inp_name == 'Color' and _is_bad_texture_name(from_node.image.name):
                        continue
                    if not _is_bad_texture_name(from_node.image.name):
                        return from_node.image

    # 2. Node name explicitly indicates diffuse (e.g. Main_Diffuse, Face_Diffuse)
    diff_name_keywords = [
        'diffuse', 'main_diff', 'body_diff', 'face_diff', 'hair_diff',
        'dress_diff', 'basecolor', 'base_color', '_diff', 'albedo',
        'maintex', '_color', '基礎色', '基础色'
    ]
    for node in tree.nodes:
        if node.type == 'TEX_IMAGE' and getattr(node, "image", None):
            n_low = node.name.lower()
            label_low = getattr(node, "label", "").lower()
            if any(k in n_low or k in label_low for k in diff_name_keywords):
                if not _is_bad_texture_name(n_low) and not _is_bad_texture_name(label_low) and not _is_bad_texture_name(node.image.name):
                    return node.image

    # 3. Image filename has diffuse keywords and does NOT contain bad keywords
    for node in tree.nodes:
        if node.type == 'TEX_IMAGE' and getattr(node, "image", None):
            img_low = node.image.name.lower()
            if any(k in img_low for k in ['_d.', '_d_', 'diff', 'basecolor', 'base_color', 'albedo', 'diffuse']):
                if not _is_bad_texture_name(img_low):
                    return node.image

    # 4. Any TEX_IMAGE node that does NOT have bad keywords in node name or image name
    for node in tree.nodes:
        if node.type == 'TEX_IMAGE' and getattr(node, "image", None):
            img_low = node.image.name.lower()
            node_low = node.name.lower()
            if not _is_bad_texture_name(img_low) and not _is_bad_texture_name(node_low):
                return node.image

    return None


def _find_pupilatodo_node(mat):
    """Finds the PupilaTodo node inside a material."""
    if not getattr(mat, "use_nodes", False) or not mat.node_tree:
        return None
    for node in mat.node_tree.nodes:
        if node.type == 'GROUP' and node.node_tree:
            g_name = node.node_tree.name.lower()
            if "pupilatodo" in g_name or "pupila_todo" in g_name:
                return node
        elif "pupilatodo" in node.name.lower() or "pupila_todo" in node.name.lower():
            return node
    return None


def _is_new_pupil(mat) -> bool:
    if not mat:
        return False
    name_low = mat.name.lower()
    return "new pupil" in name_low or "newpupil" in name_low or (_find_pupilatodo_node(mat) is not None)


def _is_color_wheel(obj_or_mat) -> bool:
    if not obj_or_mat:
        return False
    name_low = getattr(obj_or_mat, "name", "").lower()
    return "colorwheel" in name_low or "color-wheel" in name_low or "color_wheel" in name_low


def _ensure_channel_packed(image):
    if image is not None and image.get("_sp_source"):
        # SP diffuse and data textures have distinct channel conventions.
        return
    if image is not None and getattr(image, "alpha_mode", None) != 'CHANNEL_PACKED':
        try:
            image.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass


def _ensure_low_material_setup(low_mat, src_mat):
    """Wires the diffuse into an Emission shader straight into Material Output Surface
    (flat unlit passthrough, fully compatible with classic EEVEE and Goo Engine).
    For New Pupil materials, wires PupilaTodo through Emission into Material Output Surface.
    Idempotent, and upgrades _Low materials created previously."""
    tree = getattr(low_mat, "node_tree", None)
    if not tree:
        return
    if src_mat is not None:
        try:
            low_mat[ANIMATE_ORIG_MAT_KEY] = src_mat.name
        except Exception:
            pass
        _copy_render_visibility_settings(src_mat, low_mat)
    output = next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL'
                   and n.is_active_output), None)
    if not output:
        output = tree.nodes.new("ShaderNodeOutputMaterial")
    if "Surface" not in output.inputs:
        return
    surface = output.inputs["Surface"]

    # Use a ShaderNodeEmission so that the socket plugged into Surface is always a valid SHADER socket
    # (avoiding classic EEVEE / Goo Engine GLSL errors or green shader fallbacks from RGBA->Shader socket mismatch).
    emission = tree.nodes.get("Low_Emission") or tree.nodes.get("Emission")
    if not emission:
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.name = "Low_Emission"
        emission.label = "Unlit Emission"

    if not any(link.from_node == emission for link in surface.links):
        for link in list(surface.links):
            tree.links.remove(link)
        try:
            tree.links.new(emission.outputs["Emission"], surface)
        except Exception:
            pass

    # Special handling for New Pupil: wire PupilaTodo directly to Emission Color
    src_pt = _find_pupilatodo_node(src_mat)
    if src_pt or _is_new_pupil(src_mat):
        for n in list(tree.nodes):
            if n.type in ('TEX_IMAGE', 'BSDF_PRINCIPLED') and n != emission:
                tree.nodes.remove(n)

        low_pt = _find_pupilatodo_node(low_mat)
        if not low_pt:
            low_pt = tree.nodes.new("ShaderNodeGroup")
            if src_pt and src_pt.node_tree:
                low_pt.node_tree = src_pt.node_tree
            else:
                ng = bpy.data.node_groups.get("PupilaTodo")
                if not ng:
                    for g in bpy.data.node_groups:
                        if "pupilatodo" in g.name.lower():
                            ng = g
                            break
                if ng:
                    low_pt.node_tree = ng
            low_pt.name = "PupilaTodo"

        out_socket = (
            low_pt.outputs.get("Result")
            or low_pt.outputs.get("Color")
            or (low_pt.outputs[0] if low_pt.outputs else None)
        )
        if out_socket:
            color_in = emission.inputs.get("Color")
            if color_in:
                for l in list(color_in.links):
                    if l.from_socket != out_socket:
                        tree.links.remove(l)
                if not any(l.from_socket == out_socket for l in color_in.links):
                    tree.links.new(out_socket, color_in)

        if low_pt.node_tree:
            for n in low_pt.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and getattr(n, "image", None):
                    _ensure_channel_packed(n.image)

        if "Vector" in low_pt.inputs and not low_pt.inputs["Vector"].links:
            uv_lerp_src = src_mat.node_tree.nodes.get("UV Lerp") if (src_mat and src_mat.node_tree) else None
            if uv_lerp_src and uv_lerp_src.node_tree:
                low_uv_lerp = tree.nodes.get("UV Lerp")
                if not low_uv_lerp:
                    low_uv_lerp = tree.nodes.new("ShaderNodeGroup")
                    low_uv_lerp.node_tree = uv_lerp_src.node_tree
                    low_uv_lerp.name = "UV Lerp"
                tree.links.new(low_uv_lerp.outputs["UV"], low_pt.inputs["Vector"])

                uv0 = tree.nodes.get("UV0") or tree.nodes.new("ShaderNodeUVMap")
                uv0.name = "UV0"
                uv0.uv_map = "UV0"
                uv1 = tree.nodes.get("UV1") or tree.nodes.new("ShaderNodeUVMap")
                uv1.name = "UV1"
                uv1.uv_map = "UV1"
                if "UV0" in low_uv_lerp.inputs and not low_uv_lerp.inputs["UV0"].links:
                    tree.links.new(uv0.outputs["UV"], low_uv_lerp.inputs["UV0"])
                if "UV1" in low_uv_lerp.inputs and not low_uv_lerp.inputs["UV1"].links:
                    tree.links.new(uv1.outputs["UV"], low_uv_lerp.inputs["UV1"])
            else:
                uv_node = tree.nodes.get("UV Map") or tree.nodes.new("ShaderNodeUVMap")
                uv_node.name = "UV Map"
                tree.links.new(uv_node.outputs["UV"], low_pt.inputs["Vector"])
    else:
        diff_img = _find_diffuse_image(src_mat)
        # Existing _Low materials may have a lightmap wired to their output. Reuse
        # only a node holding the source diffuse, never the first loaded image.
        tex_node = next((node for node in tree.nodes
                         if node.type == 'TEX_IMAGE' and diff_img is not None
                         and node.image == diff_img), None)
        if tex_node is None and diff_img is not None:
            tex_node = tree.nodes.get('Low_Diffuse')
            if tex_node is not None and tex_node.type != 'TEX_IMAGE':
                tex_node = None
        if tex_node is None and diff_img is not None:
            tex_node = tree.nodes.new("ShaderNodeTexImage")
            tex_node.name = 'Low_Diffuse'
        if tex_node is not None and diff_img is not None:
            _ensure_channel_packed(diff_img)
            tex_node.image = diff_img
        for n in tree.nodes:
            if n.type == 'TEX_IMAGE' and getattr(n, "image", None):
                _ensure_channel_packed(n.image)

        color_in = emission.inputs.get("Color")
        if color_in:
            if tex_node and getattr(tex_node, "image", None):
                if not any(link.from_node == tex_node for link in color_in.links):
                    for l in list(color_in.links):
                        tree.links.remove(l)
                    try:
                        tree.links.new(tex_node.outputs["Color"], color_in)
                    except Exception:
                        pass
            else:
                # No texture: remove invalid links so Emission never evaluates pitch black
                for l in list(color_in.links):
                    tree.links.remove(l)
                src_bsdf = next((n for n in src_mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if (src_mat and src_mat.node_tree) else None
                if src_bsdf and "Base Color" in src_bsdf.inputs and not src_bsdf.inputs["Base Color"].is_linked:
                    try:
                        color_in.default_value = src_bsdf.inputs["Base Color"].default_value
                    except Exception:
                        color_in.default_value = (1.0, 1.0, 1.0, 1.0)
                else:
                    color_in.default_value = (1.0, 1.0, 1.0, 1.0)

        for node in [n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED']:
            try:
                tree.nodes.remove(node)
            except Exception:
                pass

    if _is_eye_through_hair_source(src_mat):
        try:
            from setup_wizard.utilities.eye_through_hair import (
                supports_eye_through_hair,
                configure_material_eye_through_hair_nodes,
            )
            if supports_eye_through_hair():
                configure_material_eye_through_hair_nodes(low_mat)
                _copy_render_visibility_settings(src_mat, low_mat)
        except Exception:
            pass


def _get_low_material(mat):
    """Returns (creating if needed) the lightweight counterpart of a material."""
    if is_low_material(mat):
        return mat
    try:
        mat.use_fake_user = True
    except Exception:
        pass
    low_name = mat.name + ANIMATE_MODE_SUFFIX
    low_mat = bpy.data.materials.get(low_name)
    if not low_mat:
        for candidate in bpy.data.materials:
            if candidate.get(ANIMATE_ORIG_MAT_KEY) == mat.name:
                low_mat = candidate
                break
    if not low_mat:
        low_mat = bpy.data.materials.new(name=low_name)
        low_mat.use_nodes = True
    _ensure_low_material_setup(low_mat, mat)
    return low_mat


def _is_face_expressions_material(mat) -> bool:
    """Returns True if the material is a Genshin Face Expressions overlay/selector material."""
    if not mat:
        return False
    name_low = mat.name.lower()
    if name_low.endswith(" - expressions") or " - expressions" in name_low or "face_expressions" in name_low:
        return True
    tree = getattr(mat, "node_tree", None) if getattr(mat, "use_nodes", False) else None
    if tree:
        if tree.nodes.get("Genshin Face Expressions") is not None:
            return True
        for node in tree.nodes:
            ng = getattr(node, "node_tree", None)
            if node.type == 'GROUP' and ng and ng.name == "Genshin - Face Expressions":
                return True
    return False


def _is_exempt_from_animate_mode(mat, obj=None) -> bool:
    """Returns True if the material should NOT be replaced by Animate Mode.
    Exempts eye highlight materials, face expression materials, and Color-Wheel objects/materials."""
    if not mat:
        return True
    if _is_color_wheel(mat) or _is_face_expressions_material(mat):
        return True
    if obj is not None and (_is_color_wheel(obj) or _is_helper_object(obj)):
        return True

    name_low = mat.name.lower()
    exempt_keywords = [
        "highlight",
        "eyelight",
        "eye_highlight",
        "eyehighlight",
        "eyeshadow",
        "eye_shadow",
        "eyespecular",
        "eye_specular",
        "eyestar",
        "eye_star",
        "eyewhite",
        "eye_white",
        "whiteshadow",
        "hairshadow",
        "hair_shadow",
        "face_mask",
        "facemask",
        "common_face",
        "touming",
        "bantou",
        "gaoguang",
        "目hi",
        "目影",
        "transp ol",
        "eye transparent",
        "avatar oqaque",
        "avatar opaque",
        "colorwheel",
        "color-wheel",
        "color_wheel",
    ]
    if any(k in name_low for k in exempt_keywords):
        return True

    if obj is not None and getattr(obj, "type", None) == 'MESH':
        obj_name_low = obj.name.lower()
        if any(k in obj_name_low for k in ["highlight", "eyelight", "eyeshadow", "hairshadow", "eyewhite"]):
            if any(k in name_low for k in ["highlight", "eye", "shadow", "trans"]):
                return True

    return False


def _is_helper_object(obj):
    if not obj:
        return False
    if getattr(obj, "get", None) and obj.get("csw_hair_shadow_proxy"):
        return True
    name_low = obj.name.lower()
    if name_low.startswith('wgt-'):
        return True
    if _is_color_wheel(obj):
        return True
    try:
        for coll in obj.users_collection:
            c_low = coll.name.lower()
            if c_low == "wgt" or c_low.startswith("wgts_") or "wheel" in c_low:
                return True
    except Exception:
        pass
    return False


def _get_mesh_armature(mesh):
    """Finds the armature object associated with a mesh, if any."""
    if not mesh or getattr(mesh, "type", None) != 'MESH':
        return None
    if mesh.get(ANIMATE_MODE_SCENE_KEY) is not None:
        return mesh
    try:
        arm = mesh.find_armature()
        if arm and getattr(arm, "type", None) == 'ARMATURE':
            return arm
    except Exception:
        pass
    for mod in getattr(mesh, "modifiers", []) or []:
        try:
            if mod.type == 'ARMATURE' and getattr(mod, "object", None) and mod.object.type == 'ARMATURE':
                return mod.object
        except Exception:
            continue
    p = getattr(mesh, "parent", None)
    while p:
        if getattr(p, "type", None) == 'ARMATURE':
            return p
        p = getattr(p, "parent", None)
    return None


def _mesh_has_low_materials(mesh) -> bool:
    """Returns True if the mesh has any _Low material."""
    if not mesh or getattr(mesh, "type", None) != 'MESH':
        return False
    for slot in getattr(mesh, "material_slots", []) or []:
        mat = getattr(slot, "material", None)
        if is_low_material(mat):
            return True
    return False


def _restore_mesh_materials(mesh) -> bool:
    """Restores original materials and modifiers for a mesh with _Low materials."""
    if not mesh or getattr(mesh, "type", None) != 'MESH':
        return False
    restored_any = False
    for slot in getattr(mesh, "material_slots", []) or []:
        mat = getattr(slot, "material", None)
        if not is_low_material(mat):
            continue
        try:
            mat.use_fake_user = False
        except Exception:
            pass
        orig_mat = find_orig_material(mat)
        if orig_mat:
            slot.material = orig_mat
            restored_any = True
    if restored_any:
        _set_gn_modifiers_visible(True, meshes=[mesh])
        try:
            from setup_wizard.utils.modifier_utils import set_modifier_property
            for mod in getattr(mesh, "modifiers", []) or []:
                if mod.type == 'NODES' and mod.node_group and ("outline" in mod.node_group.name.lower() or "描边" in mod.node_group.name):
                    set_modifier_property(mod, "Socket_24", True)
                    set_modifier_property(mod, "Toggle Outlines", True)
        except Exception:
            pass
        try:
            mesh.update_tag()
        except Exception:
            pass
    return restored_any


def _redraw_view3d(context=None):
    try:
        ctx = context or getattr(bpy, "context", None)
        if ctx and getattr(ctx, "view_layer", None):
            ctx.view_layer.update()
    except Exception:
        pass
    try:
        wm = getattr(bpy.context, "window_manager", None)
        if wm:
            for win in getattr(wm, 'windows', []) or []:
                screen = getattr(win, 'screen', None)
                if screen:
                    for area in screen.areas:
                        if area.type == 'VIEW_3D':
                            area.tag_redraw()
    except Exception:
        pass



def _set_gn_modifiers_visible(visible, meshes=None):
    """Shows/hides Genshin Geometry Nodes outline modifiers.
    Note: Light Vectors modifiers are intentionally kept visible so lighting
    direction attributes on meshes are preserved when toggling animated mode."""
    if meshes is None:
        target_objs = [obj for obj in bpy.data.objects if obj.type == 'MESH' and not _is_helper_object(obj)]
    else:
        target_objs = [obj for obj in meshes if getattr(obj, "type", None) == 'MESH' and not _is_helper_object(obj)]
    for obj in target_objs:
        states = {name: dict(value) for name, value in obj.get(OUTLINE_DRIVER_STATES_KEY, {}).items()}
        drivers = obj.animation_data.drivers if obj.animation_data else []
        for mod in getattr(obj, "modifiers", []) or []:
            if mod.type != 'NODES' or not mod.node_group:
                continue
            ng_low = mod.node_group.name.lower()
            mod_low = getattr(mod, "name", "").lower()
            if "outline" in ng_low or "outline" in mod_low or "描边" in ng_low or "描边" in mod_low:
                # A rig/animation driver overrides direct visibility writes
                # on the next depsgraph update. Pause only these visibility
                # drivers and persist their previous mute states with the mesh
                # so save/reload and repeated enables remain reversible.
                for prop in ('show_viewport', 'show_render'):
                    path = mod.path_from_id(prop)
                    curve = next((d for d in drivers if d.data_path == path), None)
                    if not visible:
                        if curve:
                            states.setdefault(mod.name, {}).setdefault(prop, bool(curve.mute))
                            curve.mute = True
                    elif prop in states.get(mod.name, {}):
                        muted = states[mod.name].pop(prop)
                        if curve:
                            curve.mute = bool(muted)
                        if not states[mod.name]:
                            del states[mod.name]
                try:
                    mod.show_viewport = visible
                except Exception:
                    pass

                try:
                    mod.show_render = visible
                except Exception:
                    pass
            elif "light vector" in ng_low or "light vector" in mod_low or "灯光矢量" in ng_low or "灯光矢量" in mod_low:
                # Disable Light Vectors in the viewport during Animate Mode
                # (all _Low materials and Solid view ignore lightDir/lightPanel
                # vertex attributes, and evaluating 4 POINT-domain attributes
                # across 20+ meshes on Milastra/Genshin more than doubles
                # per-frame depsgraph cost). Always keep show_render = True and
                # restore show_viewport = True when leaving Animate Mode.
                try:
                    mod.show_viewport = bool(visible)
                except Exception:
                    pass
                try:
                    mod.show_render = True
                except Exception:
                    pass

        if states:
            obj[OUTLINE_DRIVER_STATES_KEY] = states
        elif OUTLINE_DRIVER_STATES_KEY in obj:
            del obj[OUTLINE_DRIVER_STATES_KEY]


def is_genshin_animate_mode(arm=None, context=None) -> bool:
    """Returns True if the specified character (or currently selected character) is in animate mode."""
    if arm is None and context is not None:
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            arm = resolve_settings_armature(context)
        except Exception:
            pass
    if arm is None:
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            arm = resolve_settings_armature(getattr(bpy, "context", None))
        except Exception:
            pass

    if arm is not None:
        val = arm.get(ANIMATE_MODE_SCENE_KEY)
        if val is not None:
            return bool(val)
        # Fallback heuristic: check if any material assigned to the character's meshes has the low suffix
        try:
            from setup_wizard.ui.character_settings_utils import _iter_rig_meshes
            for mesh in _iter_rig_meshes(arm):
                if _is_helper_object(mesh):
                    continue
                for slot in getattr(mesh, "material_slots", []) or []:
                    mat = getattr(slot, "material", None)
                    if is_low_material(mat):
                        if not _is_exempt_from_animate_mode(mat, obj=mesh):
                            return True
        except Exception:
            pass
        return False

    scene = getattr(bpy.context, "scene", None) if hasattr(bpy, "context") else None
    return bool(scene.get(ANIMATE_MODE_SCENE_KEY, False)) if scene else False


def set_genshin_animate_mode(enable: bool, arm=None, context=None):
    """Swaps materials to lightweight versions and toggles GN modifiers for the selected character.
    Includes fallback / migration for legacy global animate mode so that props, scenery,
    and legacy characters are not left stuck in _Low forever."""
    if arm is None and context is not None:
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            arm = resolve_settings_armature(context)
        except Exception:
            pass
    if arm is None:
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            arm = resolve_settings_armature(getattr(bpy, "context", None))
        except Exception:
            pass

    if arm is None:
        return False

    from setup_wizard.ui.character_settings_utils import _iter_rig_meshes
    target_meshes = [obj for obj in _iter_rig_meshes(arm) if not _is_helper_object(obj)]
    if not target_meshes:
        return False

    # Property callbacks and depsgraph updates during the material swap must
    # already see the new mode, especially when restoring outline settings.
    arm[ANIMATE_MODE_SCENE_KEY] = bool(enable)

    for obj in target_meshes:
        for slot in getattr(obj, "material_slots", []) or []:
            mat = slot.material
            if not mat:
                continue

            if _is_exempt_from_animate_mode(mat, obj=obj):
                # If an exempt material had previously been turned into _Low, restore it
                if is_low_material(mat):
                    orig_mat = find_orig_material(mat)
                    if orig_mat:
                        slot.material = orig_mat
                continue

            if enable:
                if is_low_material(mat):
                    orig_mat = find_orig_material(mat)
                    if orig_mat:
                        _ensure_low_material_setup(mat, orig_mat)
                    continue
                try:
                    mat.use_fake_user = True
                except Exception:
                    pass
                slot.material = _get_low_material(mat)
            else:
                if is_low_material(mat):
                    try:
                        mat.use_fake_user = False
                    except Exception:
                        pass
                    orig_mat = find_orig_material(mat)
                    if orig_mat:
                        slot.material = orig_mat

    # Disable outline evaluation, including driven modifiers, while animating.
    # Restoring re-applies the current Character Settings checkbox state so a
    # toggle changed mid-animate-mode is honoured on exit.
    if enable:
        _set_gn_modifiers_visible(False, meshes=target_meshes)
    else:
        _set_gn_modifiers_visible(True, meshes=target_meshes)
        try:
            from setup_wizard.ui.character_settings_utils import detect_armature_game
            detected_game = detect_armature_game(arm) if arm is not None else None
        except Exception:
            detected_game = None
        if detected_game in (None, "GENSHIN_IMPACT", "MILASTRA_WONDERLAND"):
            try:
                from setup_wizard.ui.gi_ui_setup_wizard_menu import _apply_outlines_and_night_soul
                from setup_wizard.utils.modifier_utils import get_modifier_property
                outlines_on = True
                ns_on = False
                found_socket = False
                for mesh in target_meshes:
                    for mod in getattr(mesh, "modifiers", []) or []:
                        if mod.type == 'NODES' and mod.node_group and "outlines" in mod.node_group.name.lower():
                            v24 = get_modifier_property(mod, "Socket_24")
                            if v24 is None:
                                v24 = get_modifier_property(mod, "Toggle Outlines")
                            if v24 is not None:
                                outlines_on = bool(v24)
                                found_socket = True
                            v23 = get_modifier_property(mod, "Socket_23")
                            if v23 is None:
                                v23 = get_modifier_property(mod, "Toggle Night Soul State")
                            if v23 is not None:
                                ns_on = bool(v23)
                            break
                    if found_socket:
                        break
                if not found_socket:
                    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
                    if scene:
                        outlines_on = bool(getattr(scene, "gi_enable_outlines", True))
                        ns_on = bool(getattr(scene, "gi_enable_night_soul", False))
                _apply_outlines_and_night_soul(context or getattr(bpy, "context", None), outlines_on, ns_on, arm=arm)
            except Exception:
                pass

        # FALLBACK / MIGRATION FOR LEGACY SCENES & OTHER OBJECTS:
        # If any other mesh in the scene has _Low materials:
        # If it belongs to NO armature, or belongs to an armature where gi_animate_mode is NOT True
        # (e.g. legacy global animate mode file), restore it so it's not stuck in _Low forever!
        target_meshes_set = set(target_meshes)
        for obj in bpy.data.objects:
            if getattr(obj, "type", None) != 'MESH' or _is_helper_object(obj) or obj in target_meshes_set:
                continue
            if _mesh_has_low_materials(obj):
                mesh_arm = _get_mesh_armature(obj)
                if mesh_arm is None or not mesh_arm.get(ANIMATE_MODE_SCENE_KEY, False):
                    _restore_mesh_materials(obj)
                    if mesh_arm is not None:
                        try:
                            mesh_arm[ANIMATE_MODE_SCENE_KEY] = False
                        except Exception:
                            pass

    try:
        scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
        if scene:
            scene[ANIMATE_MODE_SCENE_KEY] = bool(enable)
    except Exception:
        pass

    try:
        for obj in target_meshes:
            try:
                obj.update_tag()
            except Exception:
                pass
            if getattr(obj, "data", None) and getattr(obj, "mode", 'OBJECT') != 'EDIT':
                try:
                    obj.data.update()
                except Exception:
                    pass
    except Exception:
        pass

    _redraw_view3d(context)
    return True


class GI_OT_ToggleAnimateMode(Operator):
    bl_idname = "genshin.toggle_animate_mode"
    bl_label = "Toggle Animate Mode"
    bl_description = "Switch between full shaders and lightweight materials for smooth animation playback (also disables outlines)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not context:
            return False
        try:
            from setup_wizard.ui.character_settings_utils import resolve_settings_armature
            return resolve_settings_armature(context) is not None
        except Exception:
            return False

    def execute(self, context):
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature, resolve_character_name
        arm = resolve_settings_armature(context)
        if not arm:
            self.report({'WARNING'}, "No character selected for Animate Mode")
            return {'CANCELLED'}

        current = is_genshin_animate_mode(arm, context=context)
        new_val = not current
        success = set_genshin_animate_mode(new_val, arm=arm, context=context)
        if not success:
            self.report({'WARNING'}, "Could not toggle Animate Mode (no meshes found for character)")
            return {'CANCELLED'}

        status = "Enabled (Fast Playback)" if new_val else "Disabled (Full Shaders)"
        char_name = resolve_character_name(arm, getattr(arm, "name", "Character"))
        self.report({'INFO'}, f"Animate Mode {status} for {char_name}")
        return {'FINISHED'}


from contextlib import contextmanager


@contextmanager
def pause_genshin_animate_mode(context, target_objs=None, include_scene_low_meshes=False):
    """Temporarily exit Genshin Animate Mode so material-modifying tools operate
    on the full-quality materials, then re-enable Animate Mode on exit."""
    reactivate_arms = []
    reactivate_meshes = []
    try:
        from setup_wizard.ui.character_settings_utils import resolve_settings_armature

        candidate_arms = []
        resolved_arm = resolve_settings_armature(context)
        if resolved_arm is not None:
            candidate_arms.append(resolved_arm)
        for obj in target_objs or ():
            arm_obj = _get_mesh_armature(obj)
            if arm_obj is not None and arm_obj not in candidate_arms:
                candidate_arms.append(arm_obj)
        if include_scene_low_meshes:
            for obj in bpy.data.objects:
                if getattr(obj, "type", None) != 'MESH' or _is_helper_object(obj):
                    continue
                if _mesh_has_low_materials(obj):
                    arm_obj = _get_mesh_armature(obj)
                    if arm_obj is not None and arm_obj not in candidate_arms:
                        candidate_arms.append(arm_obj)

        for arm_obj in candidate_arms:
            if is_genshin_animate_mode(arm_obj, context):
                if set_genshin_animate_mode(False, arm=arm_obj, context=context):
                    reactivate_arms.append(arm_obj)

        # Fallback: also temporarily restore any target/scene mesh still holding
        # orphaned _Low materials without a tagged armature.
        objs_to_check = list(bpy.data.objects) if include_scene_low_meshes else list(target_objs or ())
        for obj in objs_to_check:
            if getattr(obj, "type", None) == 'MESH' and not _is_helper_object(obj) and _mesh_has_low_materials(obj):
                if _restore_mesh_materials(obj):
                    reactivate_meshes.append(obj)
    except Exception:
        pass

    try:
        yield
    finally:
        for obj in reactivate_meshes:
            try:
                for slot in getattr(obj, "material_slots", []) or []:
                    mat = slot.material
                    if mat and not _is_exempt_from_animate_mode(mat, obj=obj):
                        slot.material = _get_low_material(mat)
                _set_gn_modifiers_visible(False, meshes=[obj])
            except Exception:
                pass
        for arm_obj in reactivate_arms:
            try:
                set_genshin_animate_mode(True, arm=arm_obj, context=context)
            except Exception:
                pass


register, unregister = bpy.utils.register_classes_factory([GI_OT_ToggleAnimateMode])
