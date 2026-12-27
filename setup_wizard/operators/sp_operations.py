"""Silver Palace (SP) setup wizard operators: Outlines, Head Driver, Finish Setup, and Basic Setup."""

import os
import bpy
from bpy.types import Operator
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper

from setup_wizard.domain.game_types import GameType
from setup_wizard.import_order import (
    CHARACTER_MODEL_FOLDER_FILE_PATH,
    SILVER_PALACE_ROOT_FOLDER_FILE_PATH,
    SILVER_PALACE_SHADER_FILE_PATH,
    NextStepInvoker,
    cache_using_cache_key,
    get_cache,
    set_active_character_directory,
)
from setup_wizard.setup_wizard_operator_base_classes import (
    BasicSetupUIOperator,
    CustomOperatorProperties,
)


SP_HEAD_BONE_CANDIDATES = (
    "DEF-spine.006",
    "ORG-spine.006",
    "spine.006",
    "head",
    "Head",
    "Head_M",
    "head_M",
)


def _find_sp_armature(context):
    obj = getattr(context, "active_object", None)
    if obj and obj.type == "ARMATURE" and "metarig" not in obj.name.lower():
        return obj
    if obj and obj.type == "MESH":
        for m in obj.modifiers:
            if m.type == "ARMATURE" and m.object:
                return m.object
        if obj.parent and obj.parent.type == "ARMATURE":
            return obj.parent
    # Prefer armature tagged as SILVER_PALACE or owning SP materials
    arms = [o for o in context.scene.objects if o.type == "ARMATURE" and "metarig" not in o.name.lower()]
    for a in reversed(arms):
        if a.get("gacha_game_type") == GameType.SILVER_PALACE.name:
            return a
    for a in reversed(arms):
        for o in context.scene.objects:
            if o.type == "MESH" and (o.parent == a or any(m.type == "ARMATURE" and m.object == a for m in o.modifiers)):
                if any(s.material and s.material.name.startswith("SP - ") for s in o.material_slots):
                    return a
    return arms[-1] if arms else None


def _get_sp_meshes(context, arm=None):
    meshes = []
    for o in context.scene.objects:
        if o.type != "MESH":
            continue
        if arm is not None:
            linked = (o.parent == arm) or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)
            if not linked:
                continue
        if any(s.material and s.material.name.startswith("SP - ") for s in o.material_slots):
            meshes.append(o)
    return meshes


def _get_character_collection(context, arm):
    if arm and arm.users_collection:
        for col in arm.users_collection:
            if col != context.scene.collection:
                return col
    return context.scene.collection


def _find_head_bone_name(arm):
    if not arm or arm.type != "ARMATURE":
        return None
    for cand in SP_HEAD_BONE_CANDIDATES:
        if cand in arm.data.bones:
            return cand
    for b in arm.data.bones:
        if b.name.lower() == "head":
            return b.name
    return None


def _add_vec_diff_driver(target_input, idx, obj_a, obj_b):
    try:
        target_input.driver_remove("default_value", idx)
    except Exception:
        pass
    fcurve = target_input.driver_add("default_value", idx)
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    axis = ("LOC_X", "LOC_Y", "LOC_Z")[idx]

    va = drv.variables.new()
    va.name = "a"
    va.type = "TRANSFORMS"
    va.targets[0].id = obj_a
    va.targets[0].transform_type = axis
    va.targets[0].transform_space = "WORLD_SPACE"

    vb = drv.variables.new()
    vb.name = "b"
    vb.type = "TRANSFORMS"
    vb.targets[0].id = obj_b
    vb.targets[0].transform_type = axis
    vb.targets[0].transform_space = "WORLD_SPACE"

    drv.expression = "a - b"


def setup_sp_head_driver(context, arm=None):
    """Set up Head Forward / Head Right / Light Direction drivers on SP Global Material Properties."""
    if arm is None:
        arm = _find_sp_armature(context)
    if arm is None:
        print("[SP HEAD DRIVER] No armature found.")
        return False

    meshes = _get_sp_meshes(context, arm)
    mats = []
    seen = set()
    for m in meshes:
        for s in m.material_slots:
            if s.material and s.material.name not in seen:
                seen.add(s.material.name)
                mats.append(s.material)

    from ..sp_shader.integration import controller, setup_light
    ctrl = controller(mats)
    if not ctrl:
        from setup_wizard.ui.sp_character_settings import prepare_sp_character_settings
        if prepare_sp_character_settings(arm, mats) is None:
            print("[SP HEAD DRIVER] No compatible Silver Palace shader.")
            return False

    col = _get_character_collection(context, arm)
    prefix = ctrl.name if ctrl else arm.name
    head_bone_name = _find_head_bone_name(arm)

    def _get_or_create_empty(name, display_size=0.05):
        e = bpy.data.objects.get(name)
        if e is None:
            e = bpy.data.objects.new(name, None)
            e.empty_display_type = "PLAIN_AXES"
            e.empty_display_size = display_size
            col.objects.link(e)
        elif e.name not in col.objects:
            col.objects.link(e)
        e["_sp_helper"] = True
        e.hide_viewport = True
        e.hide_render = True
        return e

    head_origin = _get_or_create_empty(f"SP_Head_Origin_{prefix}", 0.04)
    head_fwd = _get_or_create_empty(f"SP_Head_Forward_{prefix}", 0.03)
    head_right = _get_or_create_empty(f"SP_Head_Right_{prefix}", 0.03)

    if head_bone_name:
        head_origin.parent = arm
        head_origin.parent_type = "BONE"
        head_origin.parent_bone = head_bone_name
        head_origin.matrix_parent_inverse.identity()
        head_origin.location = (0.0, 0.0, 0.0)
        head_origin.rotation_euler = (0.0, 0.0, 0.0)

        # In world/armature space, characters face -Y and right is +X.
        # Compute local offsets relative to head bone orientation so Head Forward always points to -Y world at rest.
        bone_mat = arm.matrix_world @ arm.data.bones[head_bone_name].matrix_local
        inv_rot = bone_mat.to_3x3().inverted()
        from mathutils import Vector
        local_fwd = inv_rot @ Vector((0.0, -1.0, 0.0))
        local_right = inv_rot @ Vector((1.0, 0.0, 0.0))

        head_fwd.parent = head_origin
        head_fwd.matrix_parent_inverse.identity()
        head_fwd.location = local_fwd * 0.25

        head_right.parent = head_origin
        head_right.matrix_parent_inverse.identity()
        head_right.location = local_right * 0.25
    else:
        head_origin.location = (0.0, 0.0, 1.5)
        head_fwd.parent = head_origin
        head_fwd.location = (0.0, -0.25, 0.0)
        head_right.parent = head_origin
        head_right.location = (0.25, 0.0, 0.0)

    # Create/reuse WuWa-style Light Direction empty matching ejemploshader.blend 1:1
    import math
    light_dir_name = "Light Direction"
    if ctrl:
        suffix = arm.name[:-3] if arm.name.endswith("Rig") else arm.name
        light_dir_name += "_" + suffix
    sun = ctrl.get("_sp_sun") if ctrl else None
    light_dir = sun.parent if sun else bpy.data.objects.get(light_dir_name)
    if light_dir is None:
        light_dir = bpy.data.objects.new(light_dir_name, None)
        light_dir.empty_display_type = "SINGLE_ARROW"
        light_dir.empty_display_size = 3.8
        light_dir.location = (0.0, 0.0, 0.0)
        # Straight back (+Y) rest orientation (-90 deg X, 0 deg Z) so arrow lies straight behind feet
        light_dir.rotation_euler = (-math.pi / 2.0, 0.0, 0.0)
        col.objects.link(light_dir)
    elif light_dir.name not in col.objects:
        col.objects.link(light_dir)

    # Flush transform to matrix_world before setup_light_direction_bone reads source_empty.matrix_world!
    context.view_layer.update()

    # Wire SP - Light Vectors (Face) & ultra-fast SP - Light Dir Only (Body/Hair/Hat)
    gn_lv = bpy.data.node_groups.get("SP - Light Vectors")
    gn_ld_only = bpy.data.node_groups.get("SP - Light Dir Only") or gn_lv
    if gn_lv is not None:
        for mesh in meshes:
            is_face_mesh = "face" in mesh.name.lower() or any(
                m and "face" in m.name.lower() for m in mesh.data.materials
            )
            target_gn = gn_lv if is_face_mesh else gn_ld_only
            lv_mod = mesh.modifiers.get("SP Light Vectors")
            if lv_mod is None:
                lv_mod = mesh.modifiers.new(name="SP Light Vectors", type="NODES")
            lv_mod.node_group = target_gn
            _set_gn_input(lv_mod, target_gn, "Light Direction", light_dir)
            if target_gn == gn_lv:
                _set_gn_input(lv_mod, target_gn, "Head Origin", head_origin)
                _set_gn_input(lv_mod, target_gn, "Head Forward", head_fwd)
                _set_gn_input(lv_mod, target_gn, "Head Right", head_right)
            # Place SP Light Vectors BEFORE SP Outlines (same order as WuWa: Armature -> Light Vectors -> Outlines)
            out_idx = next((i for i, m in enumerate(mesh.modifiers) if m.name == "SP Outlines"), None)
            lv_idx = next((i for i, m in enumerate(mesh.modifiers) if m.name == "SP Light Vectors"), None)
            if out_idx is not None and lv_idx is not None and lv_idx > out_idx:
                try:
                    mesh.modifiers.move(lv_idx, out_idx)
                except Exception:
                    pass

    # Convert Light Direction empty into the standard rig bone (same as WuWa/NTE/GI)
    try:
        from setup_wizard.character_rig_setup.light_direction_bone import setup_light_direction_bone
        attached = any(c.type == "COPY_TRANSFORMS" and c.target == arm and
                       c.subtarget == "Light Direction" for c in light_dir.constraints)
        if not (ctrl and attached and "Light Direction" in arm.pose.bones):
            setup_light_direction_bone(context, GameType.SILVER_PALACE.name, rig_obj=arm)
    except Exception as exc:
        print(f"[SP HEAD DRIVER] Light Direction bone notice: {exc}")

    if ctrl:
        setup_light(context, arm, meshes, light_dir, ctrl)
        from ..sp_shader.shadows import configure_goo
        configure_goo(context.scene, arm)

    # Clean any stale Z-axis finger curl drivers injected when LightingPanel is joined into the rig!
    try:
        from setup_wizard.character_rig_setup.sp_rig_script import _fix_sp_finger_curl_drivers
        _fix_sp_finger_curl_drivers(context)
    except Exception as exc:
        print(f"[SP HEAD DRIVER] Finger driver cleanup notice: {exc}")

    print(f"[SP HEAD DRIVER] Wired SP Light Vectors GN & Light Direction bone on '{arm.name}'.")
    return True


def _set_gn_input(mod, node_group, socket_name, value):
    if not node_group or not hasattr(node_group, "interface"):
        return
    for item in node_group.interface.items_tree:
        if getattr(item, "item_type", "") == "SOCKET" and getattr(item, "in_out", "") == "INPUT" and item.name == socket_name:
            ident = getattr(item, "identifier", "")
            if not ident:
                return
            if hasattr(mod, "properties") and hasattr(mod.properties, "inputs"):
                sock = getattr(mod.properties.inputs, ident, None)
                if sock and hasattr(sock, "value"):
                    try:
                        sock.value = value
                        return
                    except Exception:
                        pass
            try:
                mod[ident] = value
            except Exception:
                pass
            return


def _create_sp_eye_outline_mask(face_mesh):
    """Create 'SP_OutlineMask' float attribute on Face mesh (0.0 around eyes/lashes like HSR/ZZZ, 1.0 elsewhere)."""
    if face_mesh is None or face_mesh.type != "MESH" or not face_mesh.data:
        return
    me = face_mesh.data
    n_verts = len(me.vertices)
    if n_verts == 0:
        return

    mask = [1.0] * n_verts

    # 1. Mark all vertices belonging to Eye / Pupil / Cornea / LashShadow / EyeTrans slots as 0.0
    eye_slots = set()
    for idx, slot in enumerate(face_mesh.material_slots):
        m = slot.material
        if not m:
            continue
        low = (m.name + " " + str(m.get("_original_material_name", ""))).lower()
        tpl = str(m.get("_sp_template", ""))
        if tpl in ("SP - Eye", "SP - Cornea", "SP - EyeTrans", "SP - LashShadow") or any(
            kw in low for kw in ("eye", "pupil", "iris", "cornea", "lashshadow")
        ):
            eye_slots.add(idx)

    eye_vert_indices = set()
    for poly in me.polygons:
        if poly.material_index in eye_slots:
            for vi in poly.vertices:
                eye_vert_indices.add(vi)
                mask[vi] = 0.0

    # 2. Also collect vertices skinned to eyeBall_l / eyeBall_r / eye_L / eye_R bones (ZZZ KDTree clearance)
    from mathutils.kdtree import KDTree
    eye_vgroups = {
        vg.index for vg in face_mesh.vertex_groups
        if any(kw in vg.name.lower() for kw in ("eyeball", "eye_l", "eye_r", "pupil", "iris"))
        and not any(kw in vg.name.lower() for kw in ("brow", "lid", "lash", "shadow", "track", "ctrl"))
    }
    eye_clusters = []
    for vg_idx in eye_vgroups:
        pts = []
        for v in me.vertices:
            for g in v.groups:
                if g.group == vg_idx and g.weight > 0.1:
                    pts.append(v.co.copy())
                    mask[v.index] = 0.0
                    break
        if pts:
            eye_clusters.append((pts, 0.42))

    if not eye_clusters and eye_vert_indices:
        pts = [me.vertices[vi].co.copy() for vi in eye_vert_indices]
        if pts:
            eye_clusters.append((pts, 0.07))

    for pts, clearance in eye_clusters:
        span = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
        if span <= 1e-5:
            continue
        kd = KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
        kd.balance()
        radius = span * clearance
        for v in me.vertices:
            if mask[v.index] > 0.0 and kd.find(v.co)[2] <= radius:
                mask[v.index] = 0.0

    attr = me.attributes.get("SP_OutlineMask")
    if attr is not None:
        me.attributes.remove(attr)
    attr = me.attributes.new(name="SP_OutlineMask", type="FLOAT", domain="POINT")
    attr.data.foreach_set("value", mask)
    masked_count = sum(1 for x in mask if x < 0.5)
    print(f"[SP OUTLINES] Built Eye Outline Mask 'SP_OutlineMask' on '{face_mesh.name}' ({masked_count}/{n_verts} eye verts masked).")


def setup_sp_outlines(context, arm=None):
    """Add Geometry Nodes 'SP - Outlines' modifier (like WuWa/NTE) to Silver Palace meshes."""
    if arm is None:
        arm = _find_sp_armature(context)
    meshes = _get_sp_meshes(context, arm)
    outline_tpl = bpy.data.materials.get("SP - Outlines")
    gn_outlines = bpy.data.node_groups.get("SP - Outlines")
    if outline_tpl is None:
        print("[SP OUTLINES] Missing 'SP - Outlines' template material.")
        return 0

    added = 0
    for mesh in meshes:
        if "SP Outlines" in mesh.modifiers or "SP - Outlines" in mesh.modifiers:
            continue

        cast_mats = []
        exclude_mats = []
        for s in mesh.material_slots:
            m = s.material
            if not m:
                continue
            tpl = m.get("_sp_template", "")
            if (
                not m.get("_sp_cast_outline", True)
                or m.get("_sp_is_null")
                or tpl in ("SP - Cornea", "SP - EyeTrans", "SP - LashShadow", "SP - Translucent", "SP - Eye")
            ):
                if m not in exclude_mats:
                    exclude_mats.append(m)
            else:
                if m not in cast_mats:
                    cast_mats.append(m)

        if not cast_mats:
            continue

        is_face = "face" in mesh.name.lower()
        if is_face:
            _create_sp_eye_outline_mask(mesh)

        def _get_or_make_outline_mat(src_mat, suffix):
            om_name = f"SP - Outlines - {suffix}"
            if src_mat.get("_sp_control"):
                from ..sp_shader.integration import set_outline
                om = next((m for m in bpy.data.materials if m.get("_sp_source_mat") == src_mat), None)
                if om is None:
                    om = outline_tpl.copy()
                    om.name = "SP - Outlines - " + src_mat.name.removeprefix("SP - ")
                    set_outline(om, src_mat)
                return om
            om = bpy.data.materials.get(om_name)
            if om is None:
                om = outline_tpl.copy()
                om.name = om_name
                om.use_fake_user = True
                if src_mat and src_mat.use_nodes and src_mat.node_tree:
                    src_tex = src_mat.node_tree.nodes.get("SP_BaseMap")
                    dst_tex = om.node_tree.nodes.get("SP_BaseMap")
                    if src_tex and dst_tex and src_tex.image:
                        dst_tex.image = src_tex.image
            return om

        out_mat = _get_or_make_outline_mat(cast_mats[0], mesh.name)

        if gn_outlines is not None:
            mod = mesh.modifiers.new(name="SP Outlines", type="NODES")
            mod.node_group = gn_outlines
            _set_gn_input(mod, gn_outlines, "Outline Thickness", 0.0005)
            _set_gn_input(mod, gn_outlines, "Outline Material", out_mat)
            for idx, ex_mat in enumerate(exclude_mats[:5], start=1):
                _set_gn_input(mod, gn_outlines, f"Exclude Material {idx}", ex_mat)
            # Map each unique casting material to its OWN outline material carrying its exact BaseMap alpha!
            # Fixes black outline triangles showing through alpha-clipped burned dress holes / lace!
            seen_cast = []
            for cm in cast_mats:
                if cm not in seen_cast:
                    seen_cast.append(cm)
            if len(seen_cast) > 1:
                for idx, cm in enumerate(seen_cast[:5], start=1):
                    slot_om = _get_or_make_outline_mat(cm, cm.name.replace("SP - ", ""))
                    _set_gn_input(mod, gn_outlines, f"Source Material {idx}", cm)
                    _set_gn_input(mod, gn_outlines, f"Outline Material {idx}", slot_om)
            mod.show_viewport = True
            mod.show_render = True
        else:
            # Fallback if node group missing
            mesh.data.materials.append(out_mat)
            mod = mesh.modifiers.new(name="SP Outlines", type="SOLIDIFY")
            mod.thickness = 0.0005 if is_face else 0.0010
            mod.offset = 1.0
            mod.use_flip_normals = True
            mod.use_rim = False
            mod.material_offset = len(mesh.material_slots) - 1
        added += 1

    print(f"[SP OUTLINES] Added Geometry Nodes SP Outlines modifier to {added} mesh(es).")

    # Hide alternate variant meshes (e.g. Munin Hair02 hatless variant, State01_* combat body) when primary mesh exists
    # so they stay rigged and toggleable in the Outliner without clipping through hats or z-fighting on import!
    scene_meshes = meshes
    mesh_names_low = [o.name.lower() for o in scene_meshes]
    has_hat01 = any("hat01" in n for n in mesh_names_low)
    has_body01 = any("body01" in n and "state01" not in n for n in mesh_names_low)
    hair01 = next((o for o in scene_meshes if "hair01" in o.name.lower()), None)

    def same_hairstyle(other):
        """Hair02 is an alternative of Hair01 when a good part of it sits exactly on the same points."""
        points = {tuple(round(v, 4) for v in p.co) for p in hair01.data.vertices}
        shared = sum(tuple(round(v, 4) for v in p.co) in points for p in other.data.vertices)
        return shared > 0.25 * len(other.data.vertices)

    for o in scene_meshes:
        low = o.name.lower()
        if (hair01 and "hair02" in low and (has_hat01 or same_hairstyle(o))) or (has_body01 and "state01_" in low):
            o.hide_viewport = True
            o.hide_render = True
            print(f"[SP VARIANTS] Auto-hid alternate variant mesh '{o.name}' (toggleable in Outliner).")

    return added


class SP_OT_SilverPalaceSetupWizardUI(Operator, BasicSetupUIOperator):
    """Runs through entire setup process for Silver Palace"""
    bl_idname = "silver_palace.setup_wizard_ui"
    bl_label = "Silver Palace: Setup Wizard (UI)"

    def execute(self, context):
        next_step_index = 0
        NextStepInvoker().invoke(
            next_step_index,
            "invoke_next_step_ui",
            high_level_step_name=self.bl_idname if bpy.app.version >= (3, 3, 0) else self.bl_idname + "_no_outlines",
            game_type=GameType.SILVER_PALACE.name,
        )
        return {"FINISHED"}


class SP_OT_SetUpCharacter(Operator, ImportHelper, CustomOperatorProperties):
    """Import Silver Palace .uemodel files"""
    bl_idname = "silver_palace.set_up_character"
    bl_label = "Set Up Silver Palace Character"
    bl_options = {"REGISTER", "UNDO"}

    filter_glob: StringProperty(default="*.*", options={"HIDDEN"}, maxlen=255)

    def invoke(self, context, event):
        from setup_wizard.operators.genshin_import_character_model import _invoke_fileselect_clear_filename
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        draw_file_browser_setup_settings(self.layout, context, game_type=GameType.SILVER_PALACE.name, operator=self)

    def execute(self, context):
        if not self.filepath:
            return {"CANCELLED"}
        bpy.ops.genshin.import_model(
            "EXEC_DEFAULT",
            filepath=self.filepath,
            file_directory=os.path.dirname(self.filepath) if os.path.isfile(self.filepath) else self.filepath,
            game_type=GameType.SILVER_PALACE.name,
        )
        return {"FINISHED"}


class SP_OT_SetUpMaterials(Operator, CustomOperatorProperties):
    """Import Silver Palace shader, replace materials, and bind textures"""
    bl_idname = "silver_palace.set_up_materials"
    bl_label = "Set Up Silver Palace Materials"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        NextStepInvoker().invoke(
            0,
            "invoke_next_step_ui",
            high_level_step_name="silver_palace.set_up_materials",
            game_type=GameType.SILVER_PALACE.name,
        )
        return {"FINISHED"}


class SP_OT_SetUpOutlines(Operator, CustomOperatorProperties):
    """Set up Silver Palace outlines"""
    bl_idname = "silver_palace.set_up_outlines"
    bl_label = "Silver Palace: Set Up Outlines"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        setup_sp_outlines(context)
        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                high_level_step_name=self.high_level_step_name,
                game_type=GameType.SILVER_PALACE.name,
            )
        return {"FINISHED"}


class SP_OT_SetUpHeadDriver(Operator, CustomOperatorProperties):
    """Set up Silver Palace Head Driver for Face SDF"""
    bl_idname = "silver_palace.setup_head_driver"
    bl_label = "Silver Palace: Set Up Head Driver"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        setup_sp_head_driver(context)
        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                high_level_step_name=self.high_level_step_name,
                game_type=GameType.SILVER_PALACE.name,
            )
        return {"FINISHED"}


class SP_OT_FinishSetup(Operator, CustomOperatorProperties):
    """Finish Silver Palace character setup"""
    bl_idname = "silver_palace.finish_setup"
    bl_label = "Silver Palace: Finish Setup"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        arm = _find_sp_armature(context)
        if arm is not None:
            arm["gacha_game"] = GameType.SILVER_PALACE.name
            if arm.data:
                arm.data["gacha_game"] = GameType.SILVER_PALACE.name
            meshes = _get_sp_meshes(context, arm)
            mats = []
            seen = set()
            for m in meshes:
                for s in m.material_slots:
                    if s.material and s.material.name not in seen:
                        seen.add(s.material.name)
                        mats.append(s.material)
            try:
                from setup_wizard.ui.sp_character_settings import prepare_sp_character_settings
                prepare_sp_character_settings(arm, mats)
            except Exception as exc:
                print(f"[SP FINISH] Notice preparing character settings: {exc}")

        if arm and arm.get("_sp_control"):
            from ..sp_shader.shadows import configure_goo, configure_preview
            configure_preview(context.scene, context.screen)
            configure_goo(context.scene, arm)

        # Set clean viewport shading if in GUI
        try:
            for screen in bpy.data.screens:
                for area in screen.areas:
                    if area.type == "VIEW_3D":
                        for space in area.spaces:
                            if space.type == "VIEW_3D":
                                space.shading.type = "MATERIAL"
        except Exception:
            pass

        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                high_level_step_name=self.high_level_step_name,
                game_type=GameType.SILVER_PALACE.name,
            )
        self.report({"INFO"}, "Finished Silver Palace character setup!")
        return {"FINISHED"}


class SP_OT_CreateShapekeyPanel(Operator):
    """Create 3D facial shapekey control panel for Silver Palace character"""
    bl_idname = "silver_palace.create_shapekey_panel"
    bl_label = "Create Shapekey Panel"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        from setup_wizard.character_rig_setup.sp_face_rig import create_sp_face_rig
        arm = _find_sp_armature(context)
        ok = create_sp_face_rig(armature=arm)
        if not ok:
            self.report({"WARNING"}, "No Silver Palace face mesh with shape keys found.")
            return {"CANCELLED"}
        self.report({"INFO"}, "Created Silver Palace Shapekey Panel!")
        return {"FINISHED"}
