import math
import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from typing import List, Tuple, Set, Optional

try:
    from ..utils.modifier_utils import get_modifier_property, set_modifier_property
except ImportError:
    try:
        from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property
    except ImportError:
        get_modifier_property = None
        set_modifier_property = None


def _assign_to_genshin_other_material_option(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if not obj or not getattr(obj, "modifiers", None) or not mat:
        return
    for mod in obj.modifiers:
        if getattr(mod, "type", None) != 'NODES':
            continue
        ng = getattr(mod, "node_group", None)
        if not ng:
            continue
        ng_name = (getattr(ng, "name", "") or "").lower()
        mod_name = (getattr(mod, "name", "") or "").lower()
        if "genshin impact" in ng_name or "genshin impact" in mod_name:
            if set_modifier_property:
                set_modifier_property(mod, 'Input_26', mat)
            try:
                if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                    if 'Input_26' in mod.properties.inputs:
                        mod.properties.inputs['Input_26']['value'] = mat
            except Exception:
                pass
            try:
                mod['Input_26'] = mat
            except Exception:
                pass


EYE_THROUGH_HAIR_S2RGB_LABEL = "Eye Through Hair Shader to RGB"
EYE_THROUGH_HAIR_AOV_COLOR_LABEL = "Eye Through Hair Color"
EYE_THROUGH_HAIR_AOV_MASK_LABEL = "Eye Through Hair Mask"
EYE_THROUGH_HAIR_SUFFIX = "_EyeThroughHair"
EYE_THROUGH_HAIR_MIN_VERSION = (5, 2, 0)


def supports_eye_through_hair():
    """Supported utility baseline; this is not the introduction version of AOVs."""
    return (bpy.app.version >= EYE_THROUGH_HAIR_MIN_VERSION
            and 'aovs' in bpy.types.ViewLayer.bl_rna.properties
            and hasattr(bpy.types, 'ShaderNodeOutputAOV')
            and hasattr(bpy.types, 'ShaderNodeShaderToRGB'))


def ensure_aov_passes(view_layer: bpy.types.ViewLayer) -> Tuple[bool, bool]:
    """Ensure that 'Eye color' and 'Eye mask' AOV passes exist in the view layer."""
    existing_aovs = {aov.name: aov for aov in view_layer.aovs}
    
    if "Eye color" not in existing_aovs:
        aov = view_layer.aovs.add()
        aov.name = "Eye color"
        if hasattr(aov, "type"):
            aov.type = 'COLOR'

    if "Eye mask" not in existing_aovs:
        aov = view_layer.aovs.add()
        aov.name = "Eye mask"
        if hasattr(aov, "type"):
            aov.type = 'COLOR'

    # Repair passes created manually or by older setups with the wrong type.
    for aov in view_layer.aovs:
        if aov.name in ('Eye color', 'Eye mask'):
            aov.type = 'COLOR'

    from .compositor_effects import order_aov_passes
    order_aov_passes(bpy.context.scene, view_layer)
    return True, True


def get_selected_faces_and_materials(obj: bpy.types.Object) -> Tuple[List[int], dict]:
    """
    Returns a list of selected face indices and a map of {material_index: [face_indices]}.
    Works both in EDIT mode and OBJECT mode.
    """
    selected_face_indices = []
    mat_index_to_faces = {}

    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        # Check faces directly selected
        faces = [f for f in bm.faces if f.select]
        if not faces:
            # Fallback: if user selected vertices or edges, find faces touching selected verts
            faces = [f for f in bm.faces if any(v.select for v in f.verts)]
        
        for f in faces:
            selected_face_indices.append(f.index)
            mat_index_to_faces.setdefault(f.material_index, []).append(f.index)
    else:
        for poly in obj.data.polygons:
            if poly.select:
                selected_face_indices.append(poly.index)
                mat_index_to_faces.setdefault(poly.material_index, []).append(poly.index)

    return selected_face_indices, mat_index_to_faces


def configure_material_eye_through_hair_nodes(mat: bpy.types.Material) -> bool:
    """
    Configures shader nodes in the duplicated material:
    - Finds Material Output Surface link.
    - Connects that surface shader into a DEDICATED Shader to RGB node.
      (Never reuses any internal Shader to RGB node already present in the material)
    - Connects that Shader to RGB Color into an AOV Output named 'Eye color'.
    - Adds an AOV Output named 'Eye mask' with pure white color (1.0, 1.0, 1.0, 1.0).
    """
    if hasattr(mat, "use_nodes"):
        try:
            mat.use_nodes = True
        except Exception:
            pass

    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'HASHED'
        except Exception:
            pass

    tree = getattr(mat, "node_tree", None)
    if not tree:
        return False

    nodes = tree.nodes
    links = tree.links

    # Find the active material output node
    output_node = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and getattr(n, "is_active_output", False)), None)
    if not output_node:
        output_node = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL'), None)

    if not output_node:
        return False

    surface_input = output_node.inputs.get("Surface")
    if not surface_input or not surface_input.is_linked:
        return False

    source_shader_socket = surface_input.links[0].from_socket

    # ONLY reuse a Shader to RGB node if it was specifically created by this eye-through-hair tool.
    # NEVER hijack internal Shader to RGB nodes that belong to the material.
    s2rgb_node = next(
        (n for n in nodes if (n.type == 'SHADER_TO_RGB' or n.bl_idname == 'ShaderNodeShaderToRGB')
         and getattr(n, "label", "") in (EYE_THROUGH_HAIR_S2RGB_LABEL, "See-Through Shader to RGB")),
        None
    )
    if not s2rgb_node:
        s2rgb_node = nodes.new(type='ShaderNodeShaderToRGB')
        s2rgb_node.name = "Shader to RGB (Eye Through Hair)"
        s2rgb_node.label = EYE_THROUGH_HAIR_S2RGB_LABEL
        s2rgb_node.location = (output_node.location.x - 220, output_node.location.y - 140)
    else:
        s2rgb_node.label = EYE_THROUGH_HAIR_S2RGB_LABEL

    # Connect surface shader output to our dedicated Shader to RGB
    links.new(source_shader_socket, s2rgb_node.inputs.get("Shader") or s2rgb_node.inputs[0])

    # AOV Output: Eye color
    aov_color = next(
        (n for n in nodes if getattr(n, "aov_name", "") == "Eye color"
         and getattr(n, "label", "") in (EYE_THROUGH_HAIR_AOV_COLOR_LABEL, "See-Through Eye Color")),
        None
    )
    if not aov_color:
        aov_color = next((n for n in nodes if getattr(n, "aov_name", "") == "Eye color"), None)

    if not aov_color:
        aov_color = nodes.new(type='ShaderNodeOutputAOV')
        aov_color.name = "AOV Output (Eye Color)"
        aov_color.label = EYE_THROUGH_HAIR_AOV_COLOR_LABEL
        aov_color.aov_name = "Eye color"
        aov_color.location = (s2rgb_node.location.x + 220, s2rgb_node.location.y)
    else:
        aov_color.label = EYE_THROUGH_HAIR_AOV_COLOR_LABEL

    # Ensure Eye color AOV is linked from OUR dedicated s2rgb node
    color_in = aov_color.inputs.get("Color") or aov_color.inputs[0]
    links.new(s2rgb_node.outputs.get("Color") or s2rgb_node.outputs[0], color_in)
    if "Value" in aov_color.inputs:
        aov_color.inputs["Value"].default_value = 0.0

    # AOV Output: Eye mask
    aov_mask = next(
        (n for n in nodes if getattr(n, "aov_name", "") == "Eye mask"
         and getattr(n, "label", "") in (EYE_THROUGH_HAIR_AOV_MASK_LABEL, "See-Through Eye Mask")),
        None
    )
    if not aov_mask:
        aov_mask = next((n for n in nodes if getattr(n, "aov_name", "") == "Eye mask"), None)

    if not aov_mask:
        aov_mask = nodes.new(type='ShaderNodeOutputAOV')
        aov_mask.name = "AOV Output (Eye Mask)"
        aov_mask.label = EYE_THROUGH_HAIR_AOV_MASK_LABEL
        aov_mask.aov_name = "Eye mask"
        aov_mask.location = (aov_color.location.x, aov_color.location.y - 120)
    else:
        aov_mask.label = EYE_THROUGH_HAIR_AOV_MASK_LABEL

    mask_color_input = aov_mask.inputs.get("Color") or aov_mask.inputs[0]
    for l in list(mask_color_input.links):
        links.remove(l)
    mask_color_input.default_value = (1.0, 1.0, 1.0, 1.0)
    if "Value" in aov_mask.inputs:
        aov_mask.inputs["Value"].default_value = 0.0

    # Prevent duplicated EyeThroughHair materials from writing Hair Shadows face/hair masks
    for n in list(nodes):
        if n.type == 'OUTPUT_AOV' and n.get('csw_hair_shadow_output'):
            aov_lower = (getattr(n, "aov_name", "") or "").lower()
            if "face mask" in aov_lower or "hair mask" in aov_lower:
                nodes.remove(n)

    return True


def _is_eye_through_hair_material(mat: bpy.types.Material) -> bool:
    name_lower = mat.name.lower()
    return "_eyethroughhair" in name_lower or "_seethrough" in name_lower


def _unwrap_low_material(mat: Optional[bpy.types.Material]) -> Optional[bpy.types.Material]:
    if not mat:
        return mat
    try:
        from setup_wizard.operators.genshin_animate_mode import is_low_material, find_orig_material
        if is_low_material(mat):
            orig = find_orig_material(mat)
            if orig is not None:
                return orig
    except Exception:
        pass
    return mat


def _set_dithered_blend(mat: bpy.types.Material) -> None:
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'HASHED'
        except Exception:
            pass


def _get_or_create_eye_through_hair_slot(
    obj: bpy.types.Object, orig_mat: bpy.types.Material
) -> Tuple[bpy.types.Material, int]:
    """Reuse or duplicate {orig_mat.name}_EyeThroughHair and assign its slot on obj."""
    orig_mat = _unwrap_low_material(orig_mat) or orig_mat
    target_name = f"{orig_mat.name}{EYE_THROUGH_HAIR_SUFFIX}"
    existing_slot = next(
        (i for i, s in enumerate(obj.material_slots) if s.material and s.material.name == target_name),
        None,
    )
    if existing_slot is not None:
        return obj.material_slots[existing_slot].material, existing_slot

    existing_mat = bpy.data.materials.get(target_name)
    if existing_mat:
        new_mat = existing_mat
    else:
        new_mat = orig_mat.copy()
        new_mat.name = target_name

    obj.data.materials.append(new_mat)
    return new_mat, len(obj.material_slots) - 1


def isolate_and_assign_eye_through_hair_materials(obj: bpy.types.Object) -> List[bpy.types.Material]:
    """
    Duplicates the selected faces on an object (like Shift+D in Edit Mode), then
    duplicates their materials into {mat}_EyeThroughHair and assigns those exclusively
    to the duplicated faces, leaving the original faces untouched.
    Reuses existing EyeThroughHair faces/slots without double-duplicating geometry.
    """
    was_edit_mode = (obj.mode == 'EDIT')
    if not was_edit_mode:
        has_sel = any(p.select for p in obj.data.polygons) or any(v.select for v in obj.data.vertices)
        if not has_sel:
            return []

    view_layer = bpy.context.view_layer
    prev_active = None
    prev_selected = []
    if not was_edit_mode:
        prev_active = view_layer.objects.active
        prev_selected = list(getattr(bpy.context, "selected_objects", []))
        for o in prev_selected:
            o.select_set(False)
        obj.select_set(True)
        view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode='EDIT')

    created_materials: List[bpy.types.Material] = []
    seen_created: Set[str] = set()

    try:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()

        selected_faces = [f for f in bm.faces if f.select]
        if not selected_faces:
            selected_faces = [f for f in bm.faces if any(v.select for v in f.verts)]
        if not selected_faces:
            return []

        faces_to_dup: List[bmesh.types.BMFace] = []
        existing_eth_faces: List[bmesh.types.BMFace] = []
        for f in selected_faces:
            if f.material_index < 0 or f.material_index >= len(obj.material_slots):
                continue
            mat = obj.material_slots[f.material_index].material
            if not mat:
                continue
            if _is_eye_through_hair_material(mat):
                existing_eth_faces.append(f)
            else:
                faces_to_dup.append(f)

        # Reconfigure already-isolated eye-through-hair faces without duplicating again
        for f in existing_eth_faces:
            mat = obj.material_slots[f.material_index].material
            if mat.name not in seen_created:
                configure_material_eye_through_hair_nodes(mat)
                _set_dithered_blend(mat)
                _assign_to_genshin_other_material_option(obj, mat)
                created_materials.append(mat)
                seen_created.add(mat.name)

        if faces_to_dup:
            # Capture original materials before appending new slots shifts slot count
            face_orig_mats = [obj.material_slots[f.material_index].material for f in faces_to_dup]
            verts_to_dup = list({v for f in faces_to_dup for v in f.verts})
            edges_to_dup = list({e for f in faces_to_dup for e in f.edges})
            geom_to_dup = verts_to_dup + edges_to_dup + faces_to_dup

            ret = bmesh.ops.duplicate(bm, geom=geom_to_dup)
            dup_faces = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMFace)]

            for elem in geom_to_dup:
                elem.select = False
            for f in existing_eth_faces:
                f.select = True
                for e in f.edges:
                    e.select = True
                for v in f.verts:
                    v.select = True
            for elem in ret["geom"]:
                elem.select = True

            # Map duplicated faces to their respective source material index
            mat_index_to_dup_faces: dict = {}
            for df in dup_faces:
                mat_index_to_dup_faces.setdefault(df.material_index, []).append(df)

            orig_by_index = {}
            for f, mat in zip(faces_to_dup, face_orig_mats):
                orig_by_index.setdefault(f.material_index, mat)

            for mat_idx, grp_faces in mat_index_to_dup_faces.items():
                orig_mat = orig_by_index.get(mat_idx)
                if not orig_mat:
                    continue
                new_mat, new_slot_idx = _get_or_create_eye_through_hair_slot(obj, orig_mat)
                if new_mat.name not in seen_created:
                    configure_material_eye_through_hair_nodes(new_mat)
                    _set_dithered_blend(new_mat)
                    _assign_to_genshin_other_material_option(obj, new_mat)
                    created_materials.append(new_mat)
                    seen_created.add(new_mat.name)

                for df in grp_faces:
                    df.material_index = new_slot_idx

        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data)
    finally:
        if not was_edit_mode:
            bpy.ops.object.mode_set(mode='OBJECT')
            for o in list(getattr(bpy.context, "selected_objects", [])):
                o.select_set(False)
            for o in prev_selected:
                if o and o.name in bpy.data.objects:
                    o.select_set(True)
            if prev_active and prev_active.name in bpy.data.objects:
                view_layer.objects.active = prev_active

    return created_materials


def _eye_ray_span(rays: List[Tuple[Vector, Vector]]) -> float:
    """Characteristic lateral/vertical span of selected eye faces (handles 0.01x unrigged FBX and 1.0x rigged)."""
    if not rays:
        return 0.1
    center, _avg_n, right, up = _eye_ray_frame(rays)
    us = [(pt - center).dot(right) for pt, _ in rays]
    vs = [(pt - center).dot(up) for pt, _ in rays]
    return max(max(us) - min(us), max(vs) - min(vs), 1e-4)


def _infer_head_outward_direction(objs: List[bpy.types.Object], eye_center: Vector, min_offset: float = 1e-4) -> Optional[Vector]:
    """Infer outward face-forward direction from head/face/hair geometry so inverted eye normals point outward."""
    scene = getattr(bpy.context, "scene", None)
    if scene is None:
        return None
    target_arms = set()
    for o in objs:
        if o and o.type == 'MESH':
            arm = o.find_armature()
            if arm is None and o.parent and o.parent.type == 'ARMATURE':
                arm = o.parent
            if arm is not None:
                target_arms.add(arm)

    def same_rig(o: bpy.types.Object) -> bool:
        if not target_arms:
            return True
        arm = o.find_armature()
        if arm is None and o.parent and o.parent.type == 'ARMATURE':
            arm = o.parent
        return arm in target_arms

    # Find pose delta of the head bone (if rigged) so rest-pose vertical eye/eyelid bias is removed
    # while genuinely posed head pitches/tilts are still respected.
    pose_rot = None
    for arm in target_arms:
        if arm.type == 'ARMATURE' and arm.pose:
            for pb in arm.pose.bones:
                b_low = pb.name.lower()
                if ("head" in b_low or "spine.006" in b_low) and "eye" not in b_low and "band" not in b_low:
                    try:
                        arm_r = arm.matrix_world.to_3x3()
                        rest_r = arm_r @ pb.bone.matrix_local.to_3x3()
                        curr_r = arm_r @ pb.matrix.to_3x3()
                        pose_rot = curr_r @ rest_r.inverted()
                        break
                    except Exception:
                        pass
            if pose_rot is not None:
                break

    def normalize_outward(delta: Vector) -> Vector:
        if pose_rot is not None:
            try:
                local_d = pose_rot.inverted() @ delta
                local_horiz = Vector((local_d.x, local_d.y, 0.0))
                if local_horiz.length > min_offset * 0.5:
                    return (pose_rot @ local_horiz.normalized()).normalized()
            except Exception:
                pass
        horiz = Vector((delta.x, delta.y, 0.0))
        if horiz.length > min_offset * 0.5 and abs(delta.z) < horiz.length * 1.5:
            return horiz.normalized()
        return delta.normalized()

    # 1. Combined Hair meshes center near eye height spans the full back-to-front skull -> cleanest outward vector.
    #    Aggregate across ALL hair meshes of the rig (ignoring front-only 'bang'/'front' meshes when others exist)
    #    so a standalone Hair_Front/Bangs object in front of the eyes never flips the vector backward.
    all_hair_objs = [
        o for o in scene.objects
        if o.type == 'MESH' and o.data and o.data.vertices and same_rig(o)
        and any(k in o.name.lower() for k in ("hair", "pelo", "bang"))
        and "outline" not in o.name.lower() and "shadow" not in o.name.lower()
    ]
    non_front_hair = [
        o for o in all_hair_objs
        if "bang" not in o.name.lower() and "front" not in o.name.lower()
    ]
    hair_ref_objs = non_front_hair or all_hair_objs
    if hair_ref_objs:
        pts = []
        for o in hair_ref_objs:
            mw = o.matrix_world
            pts.extend(mw @ v.co for v in o.data.vertices)
        if pts:
            z_band = max(min_offset * 30.0, 0.002)
            near = [p for p in pts if abs(p.z - eye_center.z) < z_band]
            ref_pts = near or pts
            center = sum(ref_pts, Vector()) / len(ref_pts)
            delta = eye_center - center
            if delta.length > min_offset * 2.0:
                return normalize_outward(delta)

    # 2. Full Face mesh center at eye height sits behind the front eye surface -> (eye_center - face_center) points outward.
    face_ignored = ("face_eye", "eyestar", "eye_star", "pupil", "brow", "lash", "eyelash")
    depsgraph = None
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()
    except Exception:
        depsgraph = None
    for o in scene.objects:
        if o.type != 'MESH' or not o.data or not o.bound_box or not same_rig(o):
            continue
        o_low = o.name.lower()
        if "face" in o_low and not any(k in o_low for k in face_ignored):
            mw = o.matrix_world
            pts = []
            try:
                src_mesh = o.evaluated_get(depsgraph).data if depsgraph and o.find_armature() else o.data
                pts = [mw @ v.co for v in src_mesh.vertices]
            except Exception:
                pts = [mw @ v.co for v in o.data.vertices]
            if pts:
                z_band = max(min_offset * 6.0, 0.03)
                near = [p for p in pts if abs(p.z - eye_center.z) < z_band]
                if len(near) >= 8:
                    center = sum(near, Vector()) / len(near)
                else:
                    center = sum((mw @ Vector(b) for b in o.bound_box), Vector()) / 8.0
            else:
                center = sum((mw @ Vector(b) for b in o.bound_box), Vector()) / 8.0
            delta = eye_center - center
            if delta.length > min_offset:
                return normalize_outward(delta)

    # 3. Head bone fallback.
    for arm in target_arms:
        if arm.type == 'ARMATURE' and arm.pose:
            for pb in arm.pose.bones:
                b_low = pb.name.lower()
                if "head" in b_low and "eye" not in b_low and "band" not in b_low:
                    head_pos = arm.matrix_world @ ((pb.head + pb.tail) * 0.5)
                    delta = eye_center - head_pos
                    if delta.length > min_offset * 2.0:
                        return normalize_outward(delta)

    return None


def _collect_selected_face_rays(objs: List[bpy.types.Object]) -> List[Tuple[Vector, Vector]]:
    """Collect outward world-space (center, normal) rays from selected faces on target meshes."""
    rays: List[Tuple[Vector, Vector]] = []
    for obj in objs:
        if not obj or obj.type != 'MESH' or not obj.data:
            continue
        mw = obj.matrix_world
        try:
            nm = mw.to_3x3().inverted().transposed()
        except ValueError:
            nm = mw.to_3x3()
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            bm.faces.ensure_lookup_table()
            faces = [f for f in bm.faces if f.select]
            if not faces:
                faces = [f for f in bm.faces if any(v.select for v in f.verts)]
            for f in faces:
                n = (nm @ f.normal)
                if n.length > 1e-6:
                    rays.append((mw @ f.calc_center_median(), n.normalized()))
        else:
            for p in obj.data.polygons:
                if p.select:
                    n = (nm @ p.normal)
                    if n.length > 1e-6:
                        rays.append((mw @ p.center, n.normalized()))
    if not rays:
        return rays

    eye_center = sum((pt for pt, _ in rays), Vector()) / len(rays)
    pts_span = max(
        (max((pt - eye_center).length for pt, _ in rays) if rays else 0.0),
        1e-4,
    )
    outward_dir = _infer_head_outward_direction(objs, eye_center, min_offset=min(0.005, pts_span * 0.05))
    if outward_dir is not None:
        # Concave iris/eye meshes (e.g. Genshin Face_Eye) have inward-pointing normals;
        # flip inward normals outward before computing the average forward direction.
        rays = [(pt, (-n if n.dot(outward_dir) < 0 else n)) for pt, n in rays]

    if len(rays) > 1:
        ref_dir = outward_dir
        if ref_dir is None:
            avg_n = sum((n for _, n in rays), Vector())
            ref_dir = avg_n.normalized() if avg_n.length > 1e-6 else None
        if ref_dir is not None:
            front_rays = [(pt, n) for pt, n in rays if n.dot(ref_dir) > 0.3]
            if front_rays:
                rays = front_rays
            avg_n = sum((n for _, n in rays), Vector())
            if avg_n.length > 1e-6 and outward_dir is not None and avg_n.normalized().dot(outward_dir) < 0.96:
                # Concave/tilted eyelid & cornea normals often skew downward toward the chest;
                # align the ray forward axis with the head's outward direction while keeping lateral spread.
                aligned = []
                for pt, n in rays:
                    tangent = n - outward_dir * n.dot(outward_dir)
                    d = outward_dir + tangent * 0.25
                    aligned.append((pt, d.normalized() if d.length > 1e-6 else outward_dir))
                rays = aligned
    return rays


def _is_outline_material_shared_with_non_hair(
    ol_mat: bpy.types.Material,
    hair_objs: Set[bpy.types.Object],
) -> bool:
    """Return True if ol_mat is referenced by any Outlines modifier on a non-hair mesh."""
    if not ol_mat or not get_modifier_property:
        return False
    for o in bpy.data.objects:
        if o.type != 'MESH' or o in hair_objs or not getattr(o, "modifiers", None):
            continue
        for mod in o.modifiers:
            if getattr(mod, "type", None) != 'NODES' or not getattr(mod, "node_group", None):
                continue
            ng = mod.node_group
            if "outline" not in (mod.name or "").lower() and "outline" not in (ng.name or "").lower():
                continue
            for item in ng.interface.items_tree:
                if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.socket_type == 'NodeSocketMaterial':
                    if get_modifier_property(mod, item.identifier) == ol_mat:
                        return True
    return False


def _collect_paired_outline_materials(
    obj: bpy.types.Object,
    hair_mats: Set[bpy.types.Material],
    hair_objs: Optional[Set[bpy.types.Object]] = None,
) -> List[Tuple[bpy.types.Material, bool]]:
    """Find outline materials paired with hair_mats in Geometry Nodes Outlines modifiers.

    Returns list of (material, force_no_overlap) tuples.
    Supports both multi-slot modifiers (Genshin/HSR/ZZZ: '<Slot>' + '<Slot> Outline')
    and single-outline-material modifiers (e.g. AKE 'Outlines' with socket '描边材质' -> 'Dots Stroke').
    When a single outline material is shared with non-hair meshes, clones it into '<mat>_HairBlended'
    and reassigns the hair modifier socket so non-hair outlines remain DITHERED.
    """
    if not obj or not getattr(obj, "modifiers", None) or not hair_mats or not get_modifier_property:
        return []
    paired: List[Tuple[bpy.types.Material, bool]] = []
    seen_names: Set[str] = set()
    all_hair_objs = hair_objs if hair_objs is not None else {obj}

    single_ol_socket_keywords = ("描边材质", "outline material", "stroke", "outline")
    single_ol_mat_keywords = ("dots stroke", "outline", "_ol", "描边")

    for mod in obj.modifiers:
        if getattr(mod, "type", None) != 'NODES' or not getattr(mod, "node_group", None):
            continue
        ng = mod.node_group
        if "outline" not in (mod.name or "").lower() and "outline" not in (ng.name or "").lower():
            continue
        sockets_by_name = {}
        for item in ng.interface.items_tree:
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.socket_type == 'NodeSocketMaterial':
                sockets_by_name[item.name] = item.identifier

        matched_multi_slot = False
        for s_name, s_id in sockets_by_name.items():
            s_low = s_name.lower()
            if s_low.endswith("outline") or s_low.startswith("outline material"):
                continue
            val = get_modifier_property(mod, s_id)
            if val in hair_mats:
                ol_id = sockets_by_name.get(f"{s_name} Outline")
                if not ol_id and s_low.startswith("source material"):
                    suffix = s_name[len("Source Material"):]
                    ol_id = sockets_by_name.get(f"Outline Material{suffix}")
                if ol_id:
                    matched_multi_slot = True
                    ol_mat = get_modifier_property(mod, ol_id)
                    if isinstance(ol_mat, bpy.types.Material) and ol_mat.name not in seen_names:
                        seen_names.add(ol_mat.name)
                        paired.append((ol_mat, False))

        # Single-outline-material modifiers (e.g. AKE 'Outlines' -> '描边材质': 'Dots Stroke')
        if not matched_multi_slot:
            for s_name, s_id in sockets_by_name.items():
                val = get_modifier_property(mod, s_id)
                if not isinstance(val, bpy.types.Material) or val in hair_mats:
                    continue
                s_low = (s_name or "").lower()
                m_low = (val.name or "").lower()
                if any(k in s_low for k in single_ol_socket_keywords) or any(k in m_low for k in single_ol_mat_keywords):
                    target_mat = val
                    if not target_mat.name.endswith("_HairBlended") and _is_outline_material_shared_with_non_hair(target_mat, all_hair_objs):
                        cloned_name = f"{target_mat.name}_HairBlended"
                        cloned = bpy.data.materials.get(cloned_name)
                        if cloned is None:
                            cloned = target_mat.copy()
                            cloned.name = cloned_name
                        if set_modifier_property:
                            set_modifier_property(mod, s_id, cloned)
                        target_mat = cloned
                    if target_mat.name not in seen_names:
                        seen_names.add(target_mat.name)
                        paired.append((target_mat, True))
    return paired


def _detect_occluding_hair_materials(
    context: bpy.types.Context,
    target_objs: List[bpy.types.Object],
    selected_eye_rays: List[Tuple[Vector, Vector]],
) -> List[Tuple[bpy.types.Object, bpy.types.Material]]:
    """
    Detect hair materials that don't have 'hair' in their mesh/material name
    (e.g. ZZZ characters like Rina/Belle/Wise/Robin/Vivian whose hair lives in Body_2).
    Uses:
    1. Forward raycasts from selected eye/eyebrow faces onto visible non-target meshes.
    2. Hair-bone vertex-group fallback on meshes sharing the same armature.
    """
    detected: List[Tuple[bpy.types.Object, bpy.types.Material]] = []
    seen: Set[Tuple[str, str]] = set()
    target_set = set(target_objs or [])
    target_armatures = {o.find_armature() for o in target_set if o.type == 'MESH' and o.find_armature()}
    ignored_obj_keywords = ("hairshadow", "wgt", "colorwheel", "panel", "widget", "eyeglass", "glasses", "eyestar", "pupil", "brow", "mouth")
    hair_vg_keywords = ("hair", "hari", "pelo", "bang", "ahoge", "ponytail", "twintail")

    # Subsample rays if there are many selected faces to keep it fast
    rays = selected_eye_rays or []
    if len(rays) > 256:
        step = max(1, len(rays) // 256)
        rays = rays[::step]
    eye_center = (sum((pt for pt, _ in rays), Vector()) / len(rays)) if rays else None
    if rays:
        eye_center, avg_n, ray_right, ray_up = _eye_ray_frame(rays)
        eye_span = _eye_ray_span(rays)
    else:
        avg_n = Vector((0.0, -1.0, 0.0))
        ray_right = Vector((1.0, 0.0, 0.0))
        ray_up = Vector((0.0, 0.0, 1.0))
        eye_span = 0.1
    has_explicit_hair_mesh = any(
        so.type == 'MESH'
        and not so.hide_viewport
        and not so.hide_render
        and not so.get("csw_hair_shadow_proxy")
        and any(k in so.name.lower() for k in ("hair", "pelo", "bangs", "mrim"))
        for so in context.scene.objects
    )

    def add_mat(obj: bpy.types.Object, mat: Optional[bpy.types.Material]):
        if not mat or _is_eye_through_hair_material(mat) or _is_back_hair_dithered_material(mat):
            return
        m_low = mat.name.lower()
        if any(k in m_low for k in ("eye transparent", "eyeglass", "glasses", "transp ol", "face", "brow", "pupil", "eyestar", "mouth", "skin")):
            return
        key = (obj.name, mat.name)
        if key not in seen:
            seen.add(key)
            detected.append((obj, mat))

    for obj in context.scene.objects:
        if obj.type != 'MESH' or obj in target_set or not obj.data or not obj.data.polygons:
            continue
        if obj.hide_viewport or obj.hide_render or obj.get("csw_hair_shadow_proxy"):
            continue
        o_low = obj.name.lower()
        if any(k in o_low for k in ignored_obj_keywords) or "face" in o_low or "weapon" in o_low:
            continue

        # 1. Geometric raycast in front of selected eye/eyebrow faces
        if rays:
            mw = obj.matrix_world
            verts = [mw @ v.co for v in obj.data.vertices]
            polys = [list(p.vertices) for p in obj.data.polygons]
            try:
                bvh = BVHTree.FromPolygons(verts, polys)
            except Exception:
                bvh = None
            if bvh:
                hit_slots: Set[int] = set()
                max_dist = min(0.18, max(eye_span * 1.4, 0.015))
                for pt, n in rays:
                    loc, _norm, idx, _dist = bvh.ray_cast(pt + n * 0.001, n, max_dist)
                    if loc is not None and 0 <= idx < len(obj.data.polygons):
                        delta = loc - eye_center
                        if abs(delta.dot(ray_up)) <= eye_span * 0.85 and abs(delta.dot(ray_right)) <= eye_span * 1.1:
                            hit_slots.add(obj.data.polygons[idx].material_index)
                for slot_idx in hit_slots:
                    if 0 <= slot_idx < len(obj.material_slots):
                        add_mat(obj, obj.material_slots[slot_idx].material)

        # 2. Hair-bone vertex group fallback for same-character meshes near the eyes/head
        #    Only used when no explicit Hair object exists (e.g. ZZZ characters whose hair lives in Body_2).
        if not has_explicit_hair_mesh and target_armatures and obj.find_armature() in target_armatures and obj.vertex_groups:
            hair_vg_indices = {
                vg.index for vg in obj.vertex_groups
                if any(k in vg.name.lower() for k in hair_vg_keywords)
            }
            if hair_vg_indices:
                mw = obj.matrix_world
                vg_radius = max(eye_span * 2.0, 0.02) if rays else 0.35
                hair_verts = {
                    v.index for v in obj.data.vertices
                    if any(g.group in hair_vg_indices and g.weight > 0.2 for g in v.groups)
                    and (
                        eye_center is None
                        or (
                            ((mw @ v.co) - eye_center).length < vg_radius
                            and ((mw @ v.co) - eye_center).dot(avg_n) > -eye_span * 0.8
                        )
                    )
                }
                if hair_verts:
                    slot_hits: Set[int] = set()
                    for p in obj.data.polygons:
                        if any(vi in hair_verts for vi in p.vertices):
                            slot_hits.add(p.material_index)
                    for slot_idx in slot_hits:
                        if 0 <= slot_idx < len(obj.material_slots):
                            add_mat(obj, obj.material_slots[slot_idx].material)

    return detected


def _is_hair_shadow_dithered_material(mat: bpy.types.Material) -> bool:
    if not mat:
        return False
    return bool(mat.get("csw_hair_shadow_dithered")) or "_hairshadowdithered" in mat.name.lower()


def _is_back_hair_dithered_material(mat: bpy.types.Material) -> bool:
    if not mat:
        return False
    return bool(mat.get("csw_eye_through_back_dithered")) or "_backdithered" in mat.name.lower()


def _eye_ray_frame(rays: List[Tuple[Vector, Vector]]) -> Tuple[Vector, Vector, Vector, Vector]:
    """Return (center, forward, right, up) basis derived from selected eye face rays."""
    center = sum((pt for pt, _ in rays), Vector()) / len(rays)
    avg_n = sum((n for _, n in rays), Vector())
    if avg_n.length <= 1e-6:
        avg_n = Vector((0.0, -1.0, 0.0))
    else:
        avg_n.normalize()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(avg_n.z) < 0.9 else Vector((0.0, 1.0, 0.0))
    right = avg_n.cross(up_ref).normalized()
    up = right.cross(avg_n).normalized()
    return center, avg_n, right, up


def _raycast_hit_polys(obj: bpy.types.Object, rays: List[Tuple[Vector, Vector]]) -> Set[int]:
    """Return polygon indices of `obj` hit by forward rays (and 3/4 view fan) from selected eye/eyebrow faces."""
    if not obj or obj.type != 'MESH' or not obj.data or not obj.data.polygons or not rays:
        return set()
    if len(rays) > 128:
        step = max(1, len(rays) // 128)
        rays = rays[::step]
    mw = obj.matrix_world
    verts = [mw @ v.co for v in obj.data.vertices]
    polys = [list(p.vertices) for p in obj.data.polygons]
    try:
        bvh = BVHTree.FromPolygons(verts, polys)
    except Exception:
        return set()

    _center, avg_n, right, up = _eye_ray_frame(rays)
    fan_dirs = [avg_n]
    for yaw_deg in (-45, -30, -15, 15, 30, 45):
        rad = math.radians(yaw_deg)
        fan_dirs.append((avg_n * math.cos(rad) + right * math.sin(rad)).normalized())
    for pitch_deg in (-15, 15, 30, 45):
        rad = math.radians(pitch_deg)
        fan_dirs.append((avg_n * math.cos(rad) + up * math.sin(rad)).normalized())

    hit_polys: Set[int] = set()
    span = _eye_ray_span(rays)
    eps = max(1e-5, min(0.001, span * 0.01))
    max_dist = max(0.25, span * 3.0)
    for pt, n in rays:
        dirs = [n] + fan_dirs
        for d in dirs:
            loc, _norm, idx, _dist = bvh.ray_cast(pt + d * eps, d, max_dist)
            if loc is not None and 0 <= idx < len(obj.data.polygons):
                hit_polys.add(idx)
    return hit_polys


def _collect_front_bang_island_polys(
    obj: bpy.types.Object,
    rays: List[Tuple[Vector, Vector]],
    seed_polys: Set[int],
) -> Set[int]:
    """Expand `seed_polys` to islands and also catch adjacent front-bang islands in front of the eyes."""
    if not obj or obj.type != 'MESH' or not obj.data or not obj.data.polygons:
        return set()
    polys = obj.data.polygons
    vert_to_polys: dict = {}
    for p in polys:
        for vi in p.vertices:
            vert_to_polys.setdefault(vi, []).append(p.index)

    # Partition mesh into connected islands once
    visited: Set[int] = set()
    islands: List[Set[int]] = []
    for p in polys:
        if p.index in visited:
            continue
        isl: Set[int] = set()
        stack = [p.index]
        visited.add(p.index)
        while stack:
            pi = stack.pop()
            isl.add(pi)
            for vi in polys[pi].vertices:
                for npi in vert_to_polys.get(vi, ()):
                    if npi not in visited:
                        visited.add(npi)
                        stack.append(npi)
        islands.append(isl)

    selected: Set[int] = set()
    for isl in islands:
        if isl & seed_polys:
            selected.update(isl)

    if not rays:
        return selected

    eye_center, avg_n, right, up = _eye_ray_frame(rays)
    eye_us = [(pt - eye_center).dot(right) for pt, _ in rays]
    eye_vs = [(pt - eye_center).dot(up) for pt, _ in rays]
    span = max(max(eye_us) - min(eye_us), max(eye_vs) - min(eye_vs), 1e-4)
    min_u, max_u = min(eye_us) - span * 0.3, max(eye_us) + span * 0.3
    min_v, max_v = min(eye_vs) - span * 0.25, max(eye_vs) + span * 0.55

    mw = obj.matrix_world
    for isl in islands:
        if isl & selected:
            continue
        centers = [mw @ polys[pi].center for pi in isl]
        fwd = [(c - eye_center).dot(avg_n) for c in centers]
        avg_fwd = sum(fwd) / len(fwd)
        front_ratio = sum(1 for f in fwd if f > 0.0) / len(fwd)
        # Only catch hair islands whose bulk sits in front of the eye plane
        if front_ratio < 0.5 or avg_fwd <= -span * 0.05 or min(fwd) < -span * 0.6 or max(fwd) > span * 3.0:
            continue
        us = [(c - eye_center).dot(right) for c in centers]
        vs = [(c - eye_center).dot(up) for c in centers]
        if max(us) >= min_u and min(us) <= max_u and max(vs) >= min_v and min(vs) <= max_v:
            selected.update(isl)

    return selected


def _expand_hit_polys_to_islands(obj: bpy.types.Object, hit_polys: Set[int]) -> Set[int]:
    """Expand `hit_polys` to full connected mesh islands (by shared vertices)."""
    if not hit_polys or not obj or obj.type != 'MESH' or not obj.data:
        return set(hit_polys)
    polys = obj.data.polygons
    vert_to_polys: dict = {}
    for p in polys:
        for vi in p.vertices:
            vert_to_polys.setdefault(vi, []).append(p.index)
    visited: Set[int] = set(hit_polys)
    stack = list(hit_polys)
    while stack:
        pi = stack.pop()
        for vi in polys[pi].vertices:
            for npi in vert_to_polys.get(vi, ()):
                if npi not in visited:
                    visited.add(npi)
                    stack.append(npi)
    return visited


def _replace_material_on_object_and_outlines(
    obj: bpy.types.Object, old_mat: bpy.types.Material, new_mat: bpy.types.Material
) -> None:
    """Replace `old_mat` with `new_mat` on `obj` slots and its Outlines Geometry Nodes modifiers."""
    if not obj or not old_mat or not new_mat or old_mat == new_mat:
        return
    for slot in obj.material_slots:
        if slot.material == old_mat:
            slot.material = new_mat
    if not get_modifier_property or not set_modifier_property:
        return
    for mod in getattr(obj, "modifiers", []) or []:
        if getattr(mod, "type", None) != 'NODES' or not getattr(mod, "node_group", None):
            continue
        ng = mod.node_group
        if "outline" not in (mod.name or "").lower() and "outline" not in (ng.name or "").lower():
            continue
        for item in ng.interface.items_tree:
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.socket_type == 'NodeSocketMaterial':
                if get_modifier_property(mod, item.identifier) == old_mat:
                    set_modifier_property(mod, item.identifier, new_mat)


def _get_or_clone_back_dithered_material(orig_mat: bpy.types.Material) -> bpy.types.Material:
    """Clone `orig_mat` for back hair so it stays DITHERED while front hair becomes BLENDED."""
    target_name = f"{orig_mat.name}_BackDithered"
    mat = bpy.data.materials.get(target_name)
    if mat is None:
        mat = orig_mat.copy()
        mat.name = target_name
    mat["csw_eye_through_back_dithered"] = True
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'DITHERED'
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = 'HASHED'
        except Exception:
            pass
    if hasattr(mat, "use_transparency_overlap"):
        mat.use_transparency_overlap = False
    return mat


def _is_front_blended_material(mat: bpy.types.Material) -> bool:
    if not mat:
        return False
    return bool(mat.get("csw_eye_through_front_blended") or mat.name.endswith("_FrontBlended"))


def _merge_legacy_front_blended_slots(obj: bpy.types.Object) -> None:
    """Restore polygons from legacy *_FrontBlended slots back to their original hair material."""
    if not obj or obj.type != 'MESH' or not obj.data or not obj.material_slots:
        return
    remap = {}
    slots_to_remove = []
    for s_idx, slot in enumerate(obj.material_slots):
        mat = slot.material
        if not _is_front_blended_material(mat):
            continue
        orig_name = mat.get("csw_eye_through_front_blended")
        if not orig_name and mat.name.endswith("_FrontBlended"):
            orig_name = mat.name[:-len("_FrontBlended")]
        if not orig_name:
            continue
        orig_idx = next(
            (
                i for i, s in enumerate(obj.material_slots)
                if i != s_idx and s.material and (s.material.name == orig_name or s.material.name.startswith(f"{orig_name}."))
            ),
            None,
        )
        if orig_idx is not None:
            remap[s_idx] = orig_idx
            slots_to_remove.append(s_idx)

    if remap:
        for p in obj.data.polygons:
            if p.material_index in remap:
                p.material_index = remap[p.material_index]
        obj.data.update()

    if slots_to_remove:
        for s_idx in sorted(slots_to_remove, reverse=True):
            for p in obj.data.polygons:
                if p.material_index > s_idx:
                    p.material_index -= 1
            obj.data.materials.pop(index=s_idx)
        obj.data.update()


def configure_hair_materials_blended(
    context: bpy.types.Context,
    target_objs: Optional[List[bpy.types.Object]] = None,
    selected_eye_rays: Optional[List[Tuple[Vector, Vector]]] = None,
) -> int:
    """
    Finds hair objects and materials in the scene (including NTE 'mrim' material
    and ZZZ characters whose hair is inside a Body_* mesh)
    and ensures ONLY the front/occluding hair uses 'BLENDED' (Eevee Next) / 'BLEND' (legacy Eevee),
    while back hair (and the face) stays 'DITHERED' so eyes do not show through from behind.
    When front and back hair share the same material, clones the back hair material as
    '<mat>_BackDithered' (or isolates front bang islands into '<mat>_FrontBlended' on combined meshes).
    """
    scene = getattr(context, "scene", None)
    view_layer = getattr(context, "view_layer", None)
    edit_objs = (
        [o for o in scene.objects if o.type == 'MESH' and o.mode == 'EDIT']
        if scene is not None
        else []
    )
    prev_active = view_layer.objects.active if view_layer else None
    prev_selected = [o for o in getattr(context, "selected_objects", []) if o]

    if edit_objs and view_layer is not None:
        if prev_active not in edit_objs:
            view_layer.objects.active = edit_objs[0]
        bpy.ops.object.mode_set(mode='OBJECT')

    try:
        return _configure_hair_materials_blended_impl(
            context, target_objs=target_objs, selected_eye_rays=selected_eye_rays
        )
    finally:
        if edit_objs and view_layer is not None:
            for o in list(getattr(context, "selected_objects", [])):
                try:
                    o.select_set(False)
                except Exception:
                    pass
            live_edit = [o for o in edit_objs if o and o.name in bpy.data.objects]
            for o in live_edit:
                try:
                    o.select_set(True)
                except Exception:
                    pass
            if live_edit:
                if prev_active in live_edit:
                    view_layer.objects.active = prev_active
                else:
                    view_layer.objects.active = live_edit[0]
                try:
                    bpy.ops.object.mode_set(mode='EDIT')
                except Exception:
                    pass
        elif view_layer is not None and prev_selected:
            for o in list(getattr(context, "selected_objects", [])):
                try:
                    o.select_set(False)
                except Exception:
                    pass
            for o in prev_selected:
                if o and o.name in bpy.data.objects:
                    try:
                        o.select_set(True)
                    except Exception:
                        pass
            if prev_active and prev_active.name in bpy.data.objects:
                view_layer.objects.active = prev_active


def _configure_hair_materials_blended_impl(
    context: bpy.types.Context,
    target_objs: Optional[List[bpy.types.Object]] = None,
    selected_eye_rays: Optional[List[Tuple[Vector, Vector]]] = None,
) -> int:
    count = 0
    hair_keywords = ("hair", "pelo", "bangs", "mrim")
    outline_keywords = ("outline", "_ol", "mrim")
    processed_materials = set()
    blended_hair_mats_by_obj: dict = {}

    def process_material(mat: bpy.types.Material, is_hair_mesh_obj: bool, is_outline_obj: bool, force_no_overlap: bool = False):
        nonlocal count
        if not mat or mat.name in processed_materials:
            return
        if _is_eye_through_hair_material(mat) or _is_hair_shadow_dithered_material(mat) or _is_back_hair_dithered_material(mat):
            return
        processed_materials.add(mat.name)

        is_outline = is_outline_obj or any(k in mat.name.lower() for k in outline_keywords)
        modified = False

        if hasattr(mat, "surface_render_method") and mat.surface_render_method != 'BLENDED':
            mat.surface_render_method = 'BLENDED'
            modified = True
        if hasattr(mat, "blend_method") and mat.blend_method != 'BLEND':
            mat.blend_method = 'BLEND'
            modified = True

        is_hsr_outline = is_outline and mat.name.lower().startswith(('stellartoon', 'hsr -'))
        is_zzz_outline = is_outline and mat.name.lower().startswith('zzz ')
        is_sp_outline = is_outline and mat.name.lower().startswith('sp - outlines')
        if not is_outline or is_hsr_outline or is_zzz_outline or is_sp_outline or force_no_overlap:
            if hasattr(mat, "use_transparency_overlap") and mat.use_transparency_overlap:
                mat.use_transparency_overlap = False
                modified = True

        if modified:
            count += 1

    # 1. Gather candidate hair mesh objects & materials
    candidate_hair_objs: List[bpy.types.Object] = []
    outline_only_objs: List[bpy.types.Object] = []
    for o in context.scene.objects:
        if o.type != 'MESH' or o.get("csw_hair_shadow_proxy"):
            continue
        if o.hide_viewport or o.hide_render:
            continue
        o_low = o.name.lower()
        if "face" in o_low:
            continue
        is_hair_obj = any(k in o_low for k in hair_keywords) or "bang" in o_low
        is_outline_obj = any(k in o_low for k in outline_keywords)
        has_hair_mat = any(
            s.material
            and not _is_eye_through_hair_material(s.material)
            and not _is_hair_shadow_dithered_material(s.material)
            and not _is_back_hair_dithered_material(s.material)
            and any(k in s.material.name.lower() for k in hair_keywords)
            for s in o.material_slots
        )
        if is_hair_obj or has_hair_mat:
            if is_outline_obj:
                outline_only_objs.append(o)
            else:
                candidate_hair_objs.append(o)

    # Include ZZZ/Body_* occluding hair meshes detected via rays or hair vertex groups
    detected_by_obj: dict = {}
    if target_objs or selected_eye_rays:
        for obj, mat in _detect_occluding_hair_materials(context, target_objs or [], selected_eye_rays or []):
            detected_by_obj.setdefault(obj, set()).add(mat)
            if obj not in candidate_hair_objs:
                candidate_hair_objs.append(obj)

    occluding_mats: Set[bpy.types.Material] = set()
    non_occluding_objs: List[bpy.types.Object] = []

    if selected_eye_rays:
        eye_center, _avg_n, _right, _up = _eye_ray_frame(selected_eye_rays)

        for o in candidate_hair_objs:
            _merge_legacy_front_blended_slots(o)
            o_low = o.name.lower()
            is_hair_named_obj = any(k in o_low for k in hair_keywords) or "bang" in o_low
            hit_polys = _raycast_hit_polys(o, selected_eye_rays)
            if is_hair_named_obj:
                front_polys = _collect_front_bang_island_polys(o, selected_eye_rays, hit_polys)
            elif hit_polys:
                front_polys = hit_polys
            else:
                front_polys = set()

            if not front_polys:
                # Separate back hair / non-occluding hair object: keep DITHERED!
                non_occluding_objs.append(o)
                continue

            # Determine which materials on `o` are hair/occluding materials
            obj_hair_mats: Set[bpy.types.Material] = set(detected_by_obj.get(o, ()))
            for slot in o.material_slots:
                mat = slot.material
                if not mat or _is_eye_through_hair_material(mat) or _is_hair_shadow_dithered_material(mat) or _is_back_hair_dithered_material(mat):
                    continue
                if is_hair_named_obj or any(k in mat.name.lower() for k in hair_keywords):
                    obj_hair_mats.add(mat)

            # Apply BLENDED directly to the hit/front hair material(s) without splitting
            # polygons into a cloned material (which breaks outlines and shading).
            hit_slot_indices = {o.data.polygons[pi].material_index for pi in front_polys}
            for s_idx in hit_slot_indices:
                if not (0 <= s_idx < len(o.material_slots)):
                    continue
                orig_mat = o.material_slots[s_idx].material
                if orig_mat not in obj_hair_mats:
                    continue
                occluding_mats.add(orig_mat)
                blended_hair_mats_by_obj.setdefault(o, set()).add(orig_mat)

        # Fallback: if no hair object was hit by eye rays at all, first prefer dedicated
        # front-hair materials (predominantly in front of eye_center.y), otherwise fall back to all hair materials.
        if not occluding_mats:
            front_mats_found = False
            for o in candidate_hair_objs:
                o_low = o.name.lower()
                for s_idx, slot in enumerate(o.material_slots):
                    mat = slot.material
                    if not mat or not (any(k in o_low for k in hair_keywords) or "bang" in o_low or any(k in mat.name.lower() for k in hair_keywords)):
                        continue
                    mat_polys = [p for p in o.data.polygons if p.material_index == s_idx]
                    if not mat_polys:
                        continue
                    back_count = sum(1 for p in mat_polys if (o.matrix_world @ p.center).y > eye_center.y + 0.03)
                    has_front = any((o.matrix_world @ p.center).y < eye_center.y for p in mat_polys)
                    if has_front and (back_count / len(mat_polys)) <= 0.35:
                        occluding_mats.add(mat)
                        blended_hair_mats_by_obj.setdefault(o, set()).add(mat)
                        front_mats_found = True

            if front_mats_found:
                non_occluding_objs = [
                    o for o in candidate_hair_objs
                    if any(s.material and s.material not in occluding_mats for s in o.material_slots)
                ]
            else:
                for o in candidate_hair_objs:
                    for slot in o.material_slots:
                        mat = slot.material
                        if mat and (any(k in o.name.lower() for k in hair_keywords) or any(k in mat.name.lower() for k in hair_keywords)):
                            occluding_mats.add(mat)
                            blended_hair_mats_by_obj.setdefault(o, set()).add(mat)
                non_occluding_objs.clear()
        else:
            # Separate shared materials on non-occluding back hair so back hair stays DITHERED
            for o in non_occluding_objs:
                for slot in list(o.material_slots):
                    mat = slot.material
                    if not mat or _is_eye_through_hair_material(mat) or _is_hair_shadow_dithered_material(mat):
                        continue
                    if mat in occluding_mats:
                        dithered_mat = _get_or_clone_back_dithered_material(mat)
                        _replace_material_on_object_and_outlines(o, mat, dithered_mat)
                    elif any(k in o.name.lower() for k in hair_keywords) or any(k in mat.name.lower() for k in hair_keywords):
                        if hasattr(mat, "surface_render_method") and mat.surface_render_method != 'DITHERED':
                            mat.surface_render_method = 'DITHERED'
                        if hasattr(mat, "use_transparency_overlap") and mat.use_transparency_overlap:
                            mat.use_transparency_overlap = False

        for mat in occluding_mats:
            process_material(mat, is_hair_mesh_obj=True, is_outline_obj=False)

        for o in outline_only_objs:
            for slot in o.material_slots:
                if slot.material and (any(k in o.name.lower() for k in hair_keywords) or any(k in slot.material.name.lower() for k in hair_keywords)):
                    process_material(slot.material, is_hair_mesh_obj=False, is_outline_obj=True)
    else:
        for o in candidate_hair_objs:
            is_hair_obj = any(k in o.name.lower() for k in hair_keywords)
            for slot in o.material_slots:
                mat = slot.material
                if not mat or _is_eye_through_hair_material(mat) or _is_hair_shadow_dithered_material(mat) or _is_back_hair_dithered_material(mat):
                    continue
                if is_hair_obj or any(k in mat.name.lower() for k in hair_keywords):
                    process_material(mat, is_hair_mesh_obj=is_hair_obj, is_outline_obj=False)
                    blended_hair_mats_by_obj.setdefault(o, set()).add(mat)

        for o in outline_only_objs:
            for slot in o.material_slots:
                if slot.material:
                    process_material(slot.material, is_hair_mesh_obj=False, is_outline_obj=True)

        # 2. Check all materials in bpy.data.materials as fallback when no eye rays were provided
        for mat in bpy.data.materials:
            if _is_eye_through_hair_material(mat) or _is_hair_shadow_dithered_material(mat) or _is_back_hair_dithered_material(mat):
                continue
            if any(k in mat.name.lower() for k in hair_keywords):
                process_material(mat, is_hair_mesh_obj=True, is_outline_obj=False)

    # 3. Also set paired Geometry Nodes outline materials (e.g. ZZZ Body 2 Outlines, AKE Dots Stroke) to BLENDED
    hair_objs = set(blended_hair_mats_by_obj.keys())
    for obj, mats in blended_hair_mats_by_obj.items():
        for ol_mat, force_no_overlap in _collect_paired_outline_materials(obj, mats, hair_objs=hair_objs):
            process_material(ol_mat, is_hair_mesh_obj=False, is_outline_obj=True, force_no_overlap=force_no_overlap)

    return count


def get_or_create_compositor_tree(scene: bpy.types.Scene) -> bpy.types.NodeTree:
    """
    Retrieves or creates the compositor node tree across Blender 4.x / Goo Engine
    and Blender 5.x.
    """
    scene.render.use_compositing = True
    if hasattr(scene, "compositing_node_group"):
        if not scene.compositing_node_group:
            scene.compositing_node_group = bpy.data.node_groups.new("Compositing Nodetree", "CompositorNodeTree")
        return scene.compositing_node_group
    else:
        if hasattr(scene, "use_nodes"):
            scene.use_nodes = True
        return getattr(scene, "node_tree", None)


def setup_compositor_nodes(scene: bpy.types.Scene) -> bool:
    """Expose the effect as one Eye See Through group with an Opacity control."""
    from .compositor_effects import setup_eye_group
    tree = get_or_create_compositor_tree(scene)
    return bool(tree and setup_eye_group(scene, tree))


def set_viewport_compositor_always(context: bpy.types.Context) -> None:
    """Sets Viewport Compositor to 'ALWAYS' across all 3D View spaces."""
    screens: Set[bpy.types.Screen] = set()
    if hasattr(context, "screen") and context.screen:
        screens.add(context.screen)
    for scr in bpy.data.screens:
        screens.add(scr)
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            if win.screen:
                screens.add(win.screen)

    for scr in screens:
        for area in scr.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D' and hasattr(space, "shading"):
                        if hasattr(space.shading, "use_compositor"):
                            try:
                                space.shading.use_compositor = 'ALWAYS'
                            except Exception:
                                pass


def get_target_mesh_objects(context: bpy.types.Context) -> List[bpy.types.Object]:
    """
    Returns all candidate mesh objects:
    - Objects currently in Edit mode (multi-object editing)
    - Selected mesh objects
    - Active mesh object
    """
    target_objs = []
    
    # 1. Objects in Edit mode (multi-object editing in Blender 2.8+)
    if hasattr(context, "objects_in_mode") and context.objects_in_mode:
        for o in context.objects_in_mode:
            if o.type == 'MESH' and o not in target_objs:
                target_objs.append(o)

    # 2. Selected objects
    for o in getattr(context, "selected_objects", []):
        if o.type == 'MESH' and o not in target_objs:
            target_objs.append(o)

    # 3. Active object fallback
    act = context.active_object or context.object
    if act and act.type == 'MESH' and act not in target_objs:
        target_objs.append(act)

    return target_objs


def execute_eye_through_hair(context: bpy.types.Context) -> Tuple[bool, str]:
    """
    Full pipeline execution:
    1. Ensures AOV passes in ViewLayer.
    2. Isolates materials for selected faces on ALL target mesh objects (multi-object support).
    3. Configures hair materials to blended render method.
    4. Sets up Compositor nodes.
    5. Sets viewport compositor to ALWAYS.
    """
    if not supports_eye_through_hair():
        return False, 'Eye Through Hair requires Blender 5.2 or newer with shader AOV support.'
    target_objs = get_target_mesh_objects(context)
    if not target_objs:
        return False, "No mesh objects found in selection or active context."

    from setup_wizard.operators.genshin_animate_mode import pause_genshin_animate_mode
    with pause_genshin_animate_mode(context, target_objs, include_scene_low_meshes=True):
        return _execute_eye_through_hair_impl(context, target_objs)


def _execute_eye_through_hair_impl(
    context: bpy.types.Context, target_objs: List[bpy.types.Object]
) -> Tuple[bool, str]:

    # Step 1: Ensure AOVs
    view_layer = context.view_layer
    ensure_aov_passes(view_layer)

    # Collect world-space rays from selected faces before duplication alters selection
    selected_eye_rays = _collect_selected_face_rays(target_objs)

    # Step 2: Isolate materials & configure shader nodes across all target objects
    all_created_materials = []
    processed_objects = []

    for obj in target_objs:
        created = isolate_and_assign_eye_through_hair_materials(obj)
        if created:
            all_created_materials.extend(created)
            processed_objects.append(obj.name)

    if not all_created_materials:
        return False, "No faces were selected on any target mesh. Please select eye/eyebrow faces in Edit Mode."

    # Step 3: Hair materials to BLENDED
    hair_count = configure_hair_materials_blended(
        context, target_objs=target_objs, selected_eye_rays=selected_eye_rays
    )

    # Step 3b: Ensure all eye through hair materials are set to DITHERED
    for mat in all_created_materials:
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = 'DITHERED'
        if hasattr(mat, "blend_method"):
            try:
                mat.blend_method = 'HASHED'
            except Exception:
                pass
    for mat in bpy.data.materials:
        if "_eyethroughhair" in mat.name.lower() or "_seethrough" in mat.name.lower():
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = 'DITHERED'
            if hasattr(mat, "blend_method"):
                try:
                    mat.blend_method = 'HASHED'
                except Exception:
                    pass

    # Step 4: Compositor setup
    comp_ok = setup_compositor_nodes(context.scene)
    if not comp_ok:
        return False, "Failed to configure Compositor node tree."

    # Step 5: Set viewport compositor to ALWAYS
    set_viewport_compositor_always(context)

    obj_names_str = ", ".join(processed_objects)
    return True, (
        f"Successfully applied Eye Through Hair on {len(processed_objects)} object(s) [{obj_names_str}] "
        f"({len(all_created_materials)} materials isolated as Dithered, {hair_count} hair materials set to Blended). "
        f"Viewport Compositor set to ALWAYS."
    )


class CSW_OT_EyeThroughHair(bpy.types.Operator):
    """Configure eye through hair effect for selected mesh faces with AOVs and Compositor"""
    bl_idname = "setup_wizard.eye_through_hair"
    bl_label = "Eye Through Hair"
    bl_description = "Duplicate selected eye/eyebrow faces and assign EyeThroughHair materials to the duplicates, add AOVs, set hair to Blended, and set Compositor to Always"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not supports_eye_through_hair():
            cls.poll_message_set('Eye Through Hair requires Blender 5.2 or newer with shader AOV support.')
            return False
        if context.active_object and context.active_object.type == 'MESH':
            return True
        if any(o.type == 'MESH' for o in getattr(context, 'selected_objects', [])):
            return True
        if any(o.type == 'MESH' for o in getattr(context, 'objects_in_mode', [])):
            return True
        return False

    def execute(self, context):
        success, message = execute_eye_through_hair(context)
        if success:
            self.report({'INFO'}, message)
            return {'FINISHED'}
        else:
            self.report({'ERROR'}, message)
            return {'CANCELLED'}
