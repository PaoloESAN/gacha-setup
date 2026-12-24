# Author: michael-gh1

# Kudos to M4urlcl0 for bringing up adding the UV map (UV1) and
# the armature bone settings when importing the FBX model

import os
import math
import pathlib

import bpy
from mathutils import Matrix, Vector
from bpy.props import StringProperty
from bpy.types import Operator

# ImportHelper is a helper class, defines filename and
# invoke() function which calls the file selector.
from bpy_extras.io_utils import ImportHelper

from setup_wizard.domain.game_types import GameType
from setup_wizard.import_order import (
    CHARACTER_MODEL_FOLDER_FILE_PATH,
    NEVERNESS_TO_EVERNESS_ROOT_FOLDER_FILE_PATH,
    NEVERNESS_TO_EVERNESS_SHADER_FILE_PATH,
    WUTHERING_WAVES_ROOT_FOLDER_FILE_PATH,
    WUTHERING_WAVES_SHADER_FILE_PATH,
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
from setup_wizard.utils import material_utils
from setup_wizard.utils.optional_addons import temporary_addon
from setup_wizard.utils.sp_ueformat import with_ueformat

SHADER_COLOR_ATTRIBUTE_NAME = "Col"

# Session variable to track if character was imported via the automatic wizard flow in this session
IMPORTED_VIA_WIZARD = False


@with_ueformat
def _import_nte_uemodel(context, filepath):
    """Require a registered importer and a real mesh before continuing setup."""
    operator = bpy.ops.uf.import_uemodel
    try:
        operator.get_rna_type()
    except (KeyError, AttributeError, RuntimeError) as exc:
        raise RuntimeError("UEFormat is required. Install the bundled UEFormat add-on.") from exc

    if hasattr(context.scene, 'uf_settings'):
        context.scene.uf_settings.reorient_bones = True
    existing = set(context.scene.objects)
    result = operator(
        'EXEC_DEFAULT', filepath=filepath, directory=os.path.dirname(filepath),
        files=[{"name": os.path.basename(filepath)}],
    )
    if result != {'FINISHED'}:
        raise RuntimeError(f"UEFormat import failed: {result}")
    if not any(obj.type == 'MESH' for obj in set(context.scene.objects) - existing):
        raise RuntimeError(f"UEFormat imported no mesh objects from {filepath}")


@with_ueformat
def _import_wuwa_uemodel(context, filepath):
    if hasattr(context.scene, 'uf_settings'):
        settings = context.scene.uf_settings
        for name, value in (
            ('import_collision', False), ('import_morph_targets', True),
            ('import_sockets', True), ('import_virtual_bones', False),
            ('reorient_bones', True), ('bone_length', 4.0),
        ):
            if hasattr(settings, name):
                setattr(settings, name, value)
    existing = set(context.scene.objects)
    result = bpy.ops.uf.import_uemodel(
        'EXEC_DEFAULT', filepath=filepath, directory=os.path.dirname(filepath),
        files=[{'name': os.path.basename(filepath)}],
    )
    if result != {'FINISHED'} or not any(
        obj.type == 'MESH' for obj in set(context.scene.objects)-existing
    ):
        raise RuntimeError(f'UEFormat imported no mesh objects from {filepath}')


def is_rigging_disabled(context=None):
    """
    Checks if 'Disable Rigging' is enabled in the setup wizard settings.
    When True, the original FBX/armature structure (rolls, tails, rest pose)
    is preserved intact for animation compatibility.
    """
    if context is None:
        context = bpy.context
    scene = getattr(context, "scene", None)
    if not scene:
        return False
    props = getattr(scene, "character_rigger_props", None)
    return getattr(props, "disable_rigging", getattr(scene, "disable_rigging", False))


def _execute_fbx_import(filepath):
    """Prefer native FBX on 4.5+, with Python fallback for rejected files."""
    if os.path.basename(filepath).startswith("._"):
        real_candidate = os.path.join(os.path.dirname(filepath), os.path.basename(filepath)[2:])
        if os.path.isfile(real_candidate):
            filepath = real_candidate
        else:
            raise RuntimeError(f"Cannot import invalid macOS metadata file: {filepath}")
    from setup_wizard.utils.better_fbx_utils import operator_is_registered, import_with_better_fbx
    if bpy.app.version < (4, 5, 0) or not operator_is_registered(bpy.ops.wm.fbx_import):
        return import_with_better_fbx(filepath)
    options = dict(
        filepath=filepath, global_scale=1.0,
        mtl_name_collision_mode='MAKE_UNIQUE', import_colors='SRGB',
        use_custom_normals=True, use_custom_props=True,
        use_custom_props_enum_as_string=True, import_subdivision=False,
        ignore_leaf_bones=False, validate_meshes=True, use_anim=True, anim_offset=1.0,
    )
    supported = bpy.ops.wm.fbx_import.get_rna_type().properties
    before = set(bpy.data.objects)
    try:
        result = bpy.ops.wm.fbx_import(**{name: value for name, value in options.items() if name in supported})
        if result != {'FINISHED'}:
            raise RuntimeError(f'Native FBX import failed: {result}')
        return result
    except RuntimeError as native_error:
        # A failed importer may already have created objects. Do not leave a
        # duplicate partial character behind when retrying with Python FBX.
        for obj in set(bpy.data.objects) - before:
            bpy.data.objects.remove(obj, do_unlink=True)
        print(f'[FBX IMPORT] Native importer failed; retrying Python FBX: {native_error}')
        try:
            with temporary_addon('io_scene_fbx'):
                result = bpy.ops.import_scene.fbx(
                    'EXEC_DEFAULT', filepath=filepath, global_scale=1.0,
                    use_custom_normals=True, use_custom_props=True,
                    use_custom_props_enum_as_string=True, use_subsurf=False,
                    ignore_leaf_bones=False, use_anim=True, anim_offset=1.0,
                )
            if result != {'FINISHED'} or not any(
                obj.type == 'MESH' for obj in set(bpy.data.objects) - before
            ):
                raise RuntimeError(f'Python FBX import did not create meshes: {result}')
        except Exception as fallback_error:
            for obj in set(bpy.data.objects) - before:
                bpy.data.objects.remove(obj, do_unlink=True)
            raise RuntimeError(
                f'Native FBX import failed: {native_error}\n'
                f'Python FBX fallback failed: {fallback_error}'
            ) from fallback_error
        print('[FBX IMPORT] Imported with Python FBX fallback (import_scene.fbx)')
        return result


def connect_armature_bone_chains(armature):
    """
    Connects edit bone chains where parent tails do not connect to child heads
    (such as models imported via wm.fbx_import). Specifically ensures finger,
    thumb, and single-child chains point accurately from joint to joint,
    and tip/leaf bones extend cleanly along their parent chain.
    """
    if not armature or armature.type != 'ARMATURE':
        return

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        armature.hide_viewport = False
        armature.hide_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature

        bpy.ops.object.mode_set(mode='EDIT')
        ebs = armature.data.edit_bones

        # 1. Connect parent tail to child head for single-child bones (e.g. finger segments)
        #    and for core Biped limb bones that also carry twist/skirt/helper children.
        primary_limb_children = {
            "bip001 l thigh": "bip001 l calf",
            "bip001 r thigh": "bip001 r calf",
            "bip001 l calf": "bip001 l foot",
            "bip001 r calf": "bip001 r foot",
            "bip001 l foot": "bip001 l toe0",
            "bip001 r foot": "bip001 r toe0",
            "bip001 l upperarm": "bip001 l forearm",
            "bip001 r upperarm": "bip001 r forearm",
            "bip001 l forearm": "bip001 l hand",
            "bip001 r forearm": "bip001 r hand",
        }
        for eb in ebs:
            if len(eb.children) == 1:
                child = eb.children[0]
                vec = child.head - eb.head
                if vec.length > 0.0005:
                    eb.tail = child.head.copy()
            elif len(eb.children) > 1:
                target_child_low = primary_limb_children.get(eb.name.lower())
                if target_child_low:
                    child = next((c for c in eb.children if c.name.lower() == target_child_low), None)
                    if child:
                        vec = child.head - eb.head
                        if vec.length > 0.0005:
                            eb.tail = child.head.copy()

        # 2. For leaf bones with a parent (e.g. fingertip bones), extend along parent bone direction.
        #    For Toe0 leaf bones, extend horizontally forward rather than downward into the floor.
        for eb in ebs:
            if len(eb.children) == 0 and eb.parent:
                eb_low = eb.name.lower()
                if "toe0" in eb_low or eb_low in ("toes_l", "toes_r"):
                    p = eb.parent
                    p_vec = eb.head - p.head
                    if abs(eb.head.y) > 0.3 and abs(eb.head.z) < 0.3:
                        # Y-up raw FBX space: forward is +Z or -Z depending on foot direction
                        fwd_z = p_vec.z if abs(p_vec.z) > 1e-4 else 0.05
                        eb.tail = Vector((eb.head.x, eb.head.y, eb.head.z + (0.05 if fwd_z >= 0 else -0.05)))
                    else:
                        # Z-up space: forward is -Y
                        fwd_y = p_vec.y if abs(p_vec.y) > 1e-4 else -0.05
                        eb.tail = Vector((eb.head.x, eb.head.y + (-0.05 if fwd_y <= 0 else 0.05), eb.head.z))
                    eb.roll = 0.0
                    continue
                p = eb.parent
                p_vec = p.tail - p.head
                if p_vec.length > 0.0005:
                    eb.tail = eb.head + p_vec.normalized() * p_vec.length
    except Exception as ex:
        print(f"[CONNECT BONE CHAINS] Warning: {ex}")
    finally:
        try:
            if bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


def align_eye_bones(armature):
    """
    Fixes asymmetric or skewed eye pivot bones (e.g. from experimental wm.fbx_import)
    where +EyeBone L/R A01 midpoints do not match the pupil bones +EyeBone L/R A02.
    Repairs A02 heads outside the bound pupil geometry, preserving authored
    pivots inside it. Centers A01 along X, repairs substantial height errors,
    and points A01 tails to A02. Sclera fitting is limited to validated exports.
    Detects coordinate orientation (whether Y or Z is vertical height).
    """
    if not armature or armature.type != 'ARMATURE':
        return

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        armature.hide_viewport = False
        armature.hide_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature

        bpy.ops.object.mode_set(mode='EDIT')
        eb = armature.data.edit_bones

        eye_l1 = eb.get("+EyeBone L A01") or eb.get("+EyeBoneA01.L") or eb.get("Bone_EyeBoneA01_L")
        eye_r1 = eb.get("+EyeBone R A01") or eb.get("+EyeBoneA01.R") or eb.get("Bone_EyeBoneA01_R")
        eye_l2 = eb.get("+EyeBone L A02") or eb.get("+EyeBoneA02.L") or eb.get("Bone_EyeBoneA02_L")
        eye_r2 = eb.get("+EyeBone R A02") or eb.get("+EyeBoneA02.R") or eb.get("Bone_EyeBoneA02_R")

        if eye_l2 and eye_r2:
            # Snap A02 heads to the actual pupil mesh centers. The pupil
            # resizer drivers scale these bones, and bone scale pivots on the
            # head: on some models (e.g. Columbina) the FBX A02 heads sit
            # centimeters away from the pupil, so scaling translates the pupil
            # instead of resizing it in place. Translate head AND tail by the
            # same delta to preserve bone orientation (local-space drivers).
            try:
                bpy.context.view_layer.update()
            except Exception:
                pass
            try:
                arm_inv = armature.matrix_world.inverted()
            except Exception:
                arm_inv = None
            if arm_inv is not None:
                for a02 in (eye_l2, eye_r2):
                    try:
                        acc = Vector((0.0, 0.0, 0.0))
                        wsum = 0.0
                        pupil_points = []
                        for obj in bpy.data.objects:
                            if obj.type != 'MESH' or not getattr(obj, "data", None):
                                continue
                            if obj.find_armature() != armature or 'star' in obj.name.casefold():
                                continue
                            vg = obj.vertex_groups.get(a02.name)
                            if vg is None:
                                continue
                            try:
                                to_arm = arm_inv @ obj.matrix_world
                            except Exception:
                                continue
                            gi = vg.index
                            verts = obj.data.vertices
                            for v in verts:
                                w = 0.0
                                for g in v.groups:
                                    if g.group == gi:
                                        w = g.weight
                                        break
                                if w > 0.001:
                                    co = to_arm @ v.co
                                    acc += co * w
                                    wsum += w
                                    pupil_points.append(co)
                        if wsum > 1e-6:
                            center = acc / wsum
                            delta = center - a02.head
                            # Authored pupil pivots need not equal a vertex
                            # average (Kinich's are intentionally off-center).
                            # Repair only pivots outside the pupil's bounds.
                            inside = all(min(p[i] for p in pupil_points) - .003 <= a02.head[i]
                                         <= max(p[i] for p in pupil_points) + .003 for i in range(3))
                            if delta.length > 0.003 and not inside:
                                print(f"[ALIGN EYE BONES] Snapping {a02.name} head to pupil center (offset: {delta.length:.6f})")
                                a02.head = center.copy()
                                a02.tail = a02.tail + delta
                    except Exception as e:
                        print(f"[ALIGN EYE BONES] Notice snapping {getattr(a02, 'name', '?')}: {e}")

        if eye_l1 and eye_r1 and eye_l2 and eye_r2:
            center_x_1 = (eye_l1.head.x + eye_r1.head.x) / 2.0
            center_x_2 = (eye_l2.head.x + eye_r2.head.x) / 2.0
            offset_x = center_x_1 - center_x_2
            if abs(offset_x) > 0.001:
                print(f"[ALIGN EYE BONES] Correcting eye bone X offset: {offset_x:.6f}")
                eye_l1.head.x -= offset_x
                eye_r1.head.x -= offset_x

            # Determine vertical height axis (value > 0.5, typically ~1.45)
            if abs(eye_l1.head.y) > 0.5:
                # Y is height, Z is depth (raw FBX orientation)
                avg_h = (eye_l2.head.y + eye_r2.head.y) / 2.0
                if max(abs(b.head.y - avg_h) for b in (eye_l1, eye_r1)) > .003:
                    eye_l1.head.y = avg_h
                    eye_r1.head.y = avg_h
            elif abs(eye_l1.head.z) > 0.5:
                # Z is height, Y is depth (after standing-up rotation)
                avg_h = (eye_l2.head.z + eye_r2.head.z) / 2.0
                if max(abs(b.head.z - avg_h) for b in (eye_l1, eye_r1)) > .003:
                    eye_l1.head.z = avg_h
                    eye_r1.head.z = avg_h

            # Point A01 tail directly to A02 head (pupil center)
            eye_l1.tail = eye_l2.head.copy()
            eye_r1.tail = eye_r2.head.copy()

        from setup_wizard.utils.genshin_eye_pivots import calibrate_eye_pivots
        corrected = calibrate_eye_pivots(armature)
        if corrected:
            print(f'[ALIGN EYE BONES] Calibrated sclera pivots: {corrected}')
    except Exception as e:
        print(f"[ALIGN EYE BONES] Notice: {e}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


def apply_spine_rest_pose(armature):
    """
    Selects Bip001 Spine and Bip001 Spine1 (and common variants) in pose mode,
    and applies them as rest pose to fix torso offset / separation issues.
    """
    if not armature or armature.type != 'ARMATURE':
        return

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        armature.hide_viewport = False
        armature.hide_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature

        bpy.ops.object.mode_set(mode='POSE')
        bpy.ops.pose.select_all(action='DESELECT')

        target_names = {
            "bip001 spine", "bip001 spine1", "bip001 spine 1",
            "bip001-spine", "bip001-spine1", "bip001_spine", "bip001_spine1",
            "bip001 spine.001", "bip001 spine 01",
            "spine", "spine1", "spine 1", "spine.001"
        }

        selected_any = False
        if armature.pose:
            for pbone in armature.pose.bones:
                low = pbone.name.lower().strip()
                low_clean = low.replace("-", " ").replace("_", " ")
                if low in target_names or low_clean in target_names or ("spine" in low and ("1" in low or low.endswith("spine"))):
                    if hasattr(pbone, "select"):
                        pbone.select = True
                    if hasattr(pbone, "bone") and hasattr(pbone.bone, "select"):
                        pbone.bone.select = True
                    selected_any = True

        if selected_any:
            bpy.ops.pose.armature_apply(selected=True)
    except Exception as e:
        print(f"[APPLY SPINE REST POSE] Notice: {e}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


def normalize_zzz_spine_bind_pose(armature):
    """Correct inverted FBX spine bind joints before discarding import offsets."""
    bones = armature.data.bones
    spine = [bone for bone in bones if bone.name == 'Bip001 Spine'
             or (bone.name.startswith('Bip001 Spine')
                 and bone.name[len('Bip001 Spine'):].isdigit())]
    pelvis, head = bones.get('Bip001 Pelvis'), bones.get('Bip001 Head')
    if len(spine) < 2 or not pelvis or not head:
        return
    bpy.context.view_layer.update()
    axis = head.head_local - pelvis.head_local
    if axis.length < 1e-5:
        return
    axis.normalize()
    matrices = {bone.name: armature.pose.bones[bone.name].matrix.copy() for bone in spine}
    inverted = [bone for bone in spine if bone.parent in spine
                and (bone.head_local - bone.parent.head_local).dot(axis) < -0.001]
    if not inverted or any((matrices[bone.name].translation
                            - matrices[bone.parent.name].translation).dot(axis) <= 0.001
                           for bone in inverted):
        return
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name, matrix in matrices.items():
        armature.data.edit_bones[name].matrix = matrix
    bpy.ops.object.mode_set(mode='OBJECT')
    for name in matrices:
        armature.pose.bones[name].matrix_basis.identity()
    bpy.context.view_layer.update()
    print('[ZZZ IMPORT] Corrected inverted spine bind joints:', ', '.join(matrices))


def clear_armature_pose(armature):
    """
    Clears all pose transformations (location, rotation, scale) for all bones in the armature.
    Also unlinks active animation actions so keyframes do not override the rest pose during rigging.
    Switches to POSE mode, selects all bones, and clears transforms to reset the pose.
    """
    if not armature or armature.type != 'ARMATURE':
        return

    # If armature has an active animation action driving the pose, unlink it (preserving it via fake user)
    # so the bones return to neutral rest pose before rigging.
    if armature.animation_data and armature.animation_data.action:
        try:
            armature.animation_data.action.use_fake_user = True
            armature.animation_data.action = None
        except Exception as e:
            print(f"[CLEAR POSE] Action notice: {e}")

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        armature.hide_viewport = False
        armature.hide_set(False)
        bpy.context.view_layer.objects.active = armature
        armature.select_set(True)

        bpy.ops.object.mode_set(mode='POSE')
        try:
            bpy.ops.pose.select_all(action='SELECT')
            bpy.ops.pose.transforms_clear()
        except Exception:
            pass

        # Also reset directly on all pose bones to guarantee every bone is reset
        if armature.pose:
            for pbone in armature.pose.bones:
                pbone.location = (0.0, 0.0, 0.0)
                pbone.rotation_euler = (0.0, 0.0, 0.0)
                if hasattr(pbone, 'rotation_quaternion'):
                    pbone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                if hasattr(pbone, 'rotation_axis_angle'):
                    pbone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
                pbone.scale = (1.0, 1.0, 1.0)
    except Exception as e:
        print(f"[CLEAR POSE] Notice: {e}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


def reorient_armature_bones(armature):
    """
    Reorients edit bone tails towards their children's average position
    and recalculates bone roll along the global +Y axis.
    Applied exclusively for Genshin Impact, Honkai: Star Rail, and Zenless Zone Zero.
    """
    if not armature or armature.type != 'ARMATURE':
        return

    # Connect bone chains from joint to joint (e.g. for wm.fbx_import)
    connect_armature_bone_chains(armature)

    # Reset any imported pose offsets to rest (do NOT bake them).
    # Baking spine pose into rest (old apply_spine_rest_pose) displaced
    # head/arms by ~20cm on models like Remielle-Origin whose FBX carries
    # a non-identity Spine/Spine1 pose offset. Clearing restores the FBX rest.
    clear_armature_pose(armature)

    # Align eye bones if they have import offset
    align_eye_bones(armature)

    orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'

    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        armature.hide_viewport = False
        armature.hide_set(False)
        armature.select_set(True)
        bpy.context.view_layer.objects.active = armature

        bpy.ops.object.mode_set(mode='EDIT')
        edit_bones = armature.data.edit_bones

        for bone in edit_bones:
            if bone.children:
                # Prefer main Bip001 chain children over accessory (Skn_/Ctr_/wing/cloth)
                # so wings or twists don't pull spine/arm tails away from the body.
                main_children = [c for c in bone.children if c.name.startswith("Bip001")]
                use_children = main_children if main_children else list(bone.children)
                avg_child_pos = sum((child.head for child in use_children), use_children[0].head * 0) / len(use_children)
                if (avg_child_pos - bone.head).length > 0.001:
                    bone.tail = avg_child_pos

        for bone in edit_bones:
            if not bone.children and bone.parent:
                p_dir = bone.head - bone.parent.head
                if p_dir.length > 0.001:
                    length = bone.length if bone.length > 0.001 else 0.05
                    bone.tail = bone.head + p_dir.normalized() * length

        for bone in edit_bones:
            b_low = bone.name.lower()
            bone.select = not any(k in b_low for k in ['finger', 'thumb', 'f_'])
        bpy.ops.armature.calculate_roll(type='GLOBAL_POS_Y')
    except Exception as e:
        print(f"[REORIENT BONES] Notice: {e}")
    finally:
        try:
            bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
        except Exception:
            pass


class GI_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "genshin.set_up_character"
    bl_label = "Genshin: Set Up Character (UI)"


class HSR_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "honkai_star_rail.set_up_character"
    bl_label = "Honkai Star Rail: Set Up Character (UI)"


class ZZZ_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "zenless_zone_zero.set_up_character"
    bl_label = "Zenless Zone Zero: Set Up Character (UI)"


class PGR_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "punishing_gray_raven.set_up_character"
    bl_label = "Punishing Gray Raven: Set Up Character (UI)"


class HI3_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "honkai_impact_3rd.set_up_character"
    bl_label = "Honkai Impact 3rd: Set Up Character (UI)"


class HNA_OT_SetUpCharacter(Operator, BasicSetupUIOperator):
    """Sets Up Character"""

    bl_idname = "honkai_nexus_anima.set_up_character"
    bl_label = "Honkai: Nexus Anima: Set Up Character (UI)"


def find_all_uemodel_files(directory_or_file, include_siblings=False):
    """
    Finds all .uemodel / .ueformat files in the given directory (sorted largest first),
    or returns [file] when given a single .uemodel / .ueformat file path (unless
    ``include_siblings=True``, in which case it scans the parent directory).
    """
    if not directory_or_file:
        return []

    exts = (".uemodel", ".ueformat")

    if os.path.isfile(directory_or_file):
        if os.path.basename(directory_or_file).startswith("._"):
            real_cand = os.path.join(os.path.dirname(directory_or_file), os.path.basename(directory_or_file)[2:])
            if os.path.isfile(real_cand) and real_cand.lower().endswith(exts):
                if not include_siblings:
                    return [real_cand]
                directory_or_file = os.path.dirname(real_cand)
        elif directory_or_file.lower().endswith(exts):
            if not include_siblings:
                return [directory_or_file]
            directory_or_file = os.path.dirname(directory_or_file)
        else:
            directory_or_file = os.path.dirname(directory_or_file)

    if not os.path.isdir(directory_or_file):
        return []

    uemodel_files = []
    for root, _, files in os.walk(directory_or_file):
        if "__MACOSX" in root:
            continue
        for file_name in files:
            if file_name.startswith("._") or file_name.startswith("."):
                continue
            if file_name.lower().endswith(exts):
                full_path = os.path.join(root, file_name)
                try:
                    size = os.path.getsize(full_path)
                    uemodel_files.append((size, full_path))
                except Exception:
                    uemodel_files.append((0, full_path))

    if not uemodel_files:
        return []

    uemodel_files.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in uemodel_files]


def find_largest_uemodel_file(directory_or_file):
    """
    Finds the largest .uemodel file in the given directory or file path.
    Selecting the largest file ensures we import the full detailed character model (e.g. LOD0)
    rather than a low-poly LOD, accessory, or sub-mesh.
    """
    uemodel_files = find_all_uemodel_files(directory_or_file)
    if not uemodel_files:
        return None
    largest_file = uemodel_files[0]
    try:
        size = os.path.getsize(largest_file)
    except Exception:
        size = 0
    print(f"[NTE IMPORT] Scanned {len(uemodel_files)} .uemodel files. Selected largest ({size} bytes): {largest_file}")
    return largest_file


def _derive_nte_character_name(uemodel_path, folder, new_objects):
    """Derives a clean character name for NTE (folder > uemodel file > armature > mesh)."""
    try:
        from setup_wizard.character_rig_setup.rig_ui_utils import (
            extract_clean_character_name,
            _parse_folder_name,
            _parse_stem_name,
            _is_generic_rig_name,
        )
    except Exception:
        return "Character"

    generic = {"character", "model", "mesh", "textures", "texture", "materials",
               "material", "maps", "images", "uemodel", "collection", "armature", "skeleton"}

    # 1. Folder basename via folder parser (drops noise tokens, spaces, and digits: e.g. "Iroi rpg 3" -> "Iroi")
    if folder:
        cleaned = _parse_folder_name(folder)
        if cleaned and cleaned.lower() not in generic and not _is_generic_rig_name(cleaned):
            return cleaned

    # 2. Uemodel filename stem
    if uemodel_path:
        stem = os.path.splitext(os.path.basename(uemodel_path))[0]
        cleaned = _parse_folder_name(stem) or _parse_stem_name(stem, prefer="first")
        if cleaned and cleaned.lower() not in generic and not _is_generic_rig_name(cleaned):
            return cleaned

    # 3. Armatures
    armatures = [o for o in (new_objects or []) if getattr(o, "type", None) == "ARMATURE"]
    if armatures:
        cleaned = extract_clean_character_name(armatures[0].name)
        if cleaned and cleaned.lower() not in generic and not _is_generic_rig_name(cleaned):
            return cleaned

    # 4. Meshes
    meshes = [o for o in (new_objects or []) if getattr(o, "type", None) == "MESH"]
    if meshes:
        for m in meshes:
            cleaned = _parse_stem_name(m.name, prefer="first")
            if cleaned and cleaned.lower() not in generic and not _is_generic_rig_name(cleaned):
                return cleaned

    return "Character"


_NTE_ADJUST_BONE_MAP = {
    "Pelvis_adjust": "Bip001-Pelvis",
    "spine_adjust": "Bip001-Spine",
    "spine_01_adjust": "Bip001-Spine1",
    "spine_02_adjust": "Bip001-Spine2",
    "neck_01_adjust": "Bip001-Neck",
    "head_adjust": "Bip001-Head",
    "clavicle_l_adjust": "Bip001-L-Clavicle",
    "upperarm_l_adjust": "Bip001-L-UpperArm",
    "forearm_l_adjust": "Bip001-L-Forearm",
    "hand_l_adjust": "Bip001-L-Hand",
    "clavicle_r_adjust": "Bip001-R-Clavicle",
    "upperarm_r_adjust": "Bip001-R-UpperArm",
    "forearm_r_adjust": "Bip001-R-Forearm",
    "hand_r_adjust": "Bip001-R-Hand",
    "ThighL_adjust": "Bip001-L-Thigh",
    "Thigh_L_adjust": "Bip001-L-Thigh",
    "ThighR_adjust": "Bip001-R-Thigh",
    "Thigh_R_adjust": "Bip001-R-Thigh",
}


def _compute_nte_adjust_transform(primary_arm, sub_arm):
    """Compute rigid 4x4 transform from sub_arm local space to primary_arm local space using *_adjust bones."""
    from mathutils import Matrix, Vector
    import numpy as np

    pairs = []
    for adj_name, main_name in _NTE_ADJUST_BONE_MAP.items():
        sb = sub_arm.data.bones.get(adj_name)
        mb = primary_arm.data.bones.get(main_name)
        if sb and mb:
            pairs.append((adj_name, main_name, sb.head_local.copy(), mb.head_local.copy()))

    if len(pairs) < 3:
        return None, None, None

    src_pts = np.array([[p[2].x, p[2].y, p[2].z] for p in pairs], dtype=np.float64)
    dst_pts = np.array([[p[3].x, p[3].y, p[3].z] for p in pairs], dtype=np.float64)
    c_src = src_pts.mean(axis=0)
    c_dst = dst_pts.mean(axis=0)
    H = (src_pts - c_src).T @ (dst_pts - c_dst)
    U, _, Vt = np.linalg.svd(H)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1, :] *= -1
        R = Vt.T @ U.T
    t = c_dst - R @ c_src

    mat = Matrix((
        (R[0, 0], R[0, 1], R[0, 2], t[0]),
        (R[1, 0], R[1, 1], R[1, 2], t[1]),
        (R[2, 0], R[2, 1], R[2, 2], t[2]),
        (0.0, 0.0, 0.0, 1.0),
    ))
    errs = [((mat @ p[2]) - p[3]).length for p in pairs]
    rms = (sum(e * e for e in errs) / len(errs)) ** 0.5

    # Attach to the primary Bip001 bone closest to the sub-armature origin in primary space
    origin_in_primary = mat @ Vector((0.0, 0.0, 0.0))
    bip_candidates = [b for b in primary_arm.data.bones if b.name.startswith("Bip001-") and "Twist" not in b.name]
    closest_bone = min(
        bip_candidates or list(primary_arm.data.bones),
        key=lambda b: (b.head_local - origin_in_primary).length,
    ).name
    return mat, closest_bone, rms


def _merge_nte_secondary_armatures(context, new_objects):
    """Merge secondary NTE .uemodel armatures into the primary armature and align socket-local attachments."""
    from mathutils import Matrix, Vector

    armatures = [o for o in new_objects if getattr(o, "type", None) == "ARMATURE"]
    if len(armatures) <= 1:
        return

    # Primary armature is the one with the most bones (main body skeleton)
    primary_arm = max(armatures, key=lambda a: len(a.data.bones) if a.data else 0)
    secondary_arms = [a for a in armatures if a != primary_arm]
    head_bone_name = next((b for b in ("Bip001-Head", "Head", "head") if b in primary_arm.data.bones), None)
    head_offset = primary_arm.data.bones[head_bone_name].head_local.copy() if head_bone_name else Vector((0.0, 0.0, 0.0))

    prev_active = context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else "OBJECT"
    if prev_active and prev_mode != "OBJECT":
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass

    mesh_objs = [o for o in new_objects if o not in armatures and getattr(o, "type", None) == "MESH"]
    for sub_arm in secondary_arms:
        sub_meshes = [
            o for o in mesh_objs
            if (
                o.parent == sub_arm
                or any(m.type == "ARMATURE" and m.object == sub_arm for m in o.modifiers)
            )
        ]
        align_mat, attach_parent, rms = _compute_nte_adjust_transform(primary_arm, sub_arm)
        if align_mat is not None and rms is not None and rms < 0.05:
            mode_tag = f"adjust_rms={rms:.4f}"
        else:
            sub_bone_names = set(sub_arm.data.bones.keys())
            has_head_adjust = "head_adjust" in sub_bone_names
            lacks_body = not any(b in sub_bone_names for b in ("Bip001-Pelvis", "Bip001-Spine", "Bip001-Head"))
            mesh_z_max = max((v.co.z for m in sub_meshes for v in m.data.vertices), default=0.0)
            is_head_attachment = bool(head_bone_name and has_head_adjust and lacks_body and mesh_z_max < 0.8)
            align_mat = Matrix.Translation(head_offset) if is_head_attachment else Matrix.Identity(4)
            attach_parent = head_bone_name if is_head_attachment else ("root" if "root" in primary_arm.data.bones else None)
            mode_tag = f"head_fallback={is_head_attachment}"

        # Transform mesh vertices into primary_arm local space
        is_identity = all(
            abs(align_mat[i][j] - (1.0 if i == j else 0.0)) < 1e-5
            for i in range(4) for j in range(4)
        )
        if not is_identity:
            for m in sub_meshes:
                m.data.transform(align_mat)
                m.data.update()

        # Copy unique non-adjust bones into primary_arm
        sub_bones_data = [
            (b.name, b.parent.name if b.parent else None, align_mat @ b.matrix_local, b.length)
            for b in sub_arm.data.bones
            if not b.name.endswith("_adjust")
        ]

        context.view_layer.objects.active = primary_arm
        bpy.ops.object.mode_set(mode="EDIT")
        ebones = primary_arm.data.edit_bones
        created = {}
        for bname, _, mat, length in sub_bones_data:
            if bname == "root" or bname in ebones:
                continue
            eb = ebones.new(bname)
            eb.head = mat.translation
            y_axis = mat.to_3x3() @ Vector((0.0, 1.0, 0.0))
            eb.tail = eb.head + (y_axis.normalized() * max(length, 1e-3))
            eb.matrix = mat
            created[bname] = eb

        for bname, pname, _, _ in sub_bones_data:
            eb = created.get(bname)
            if not eb:
                continue
            if pname and pname in created:
                eb.parent = created[pname]
            elif pname and pname != "root" and pname in ebones:
                eb.parent = ebones[pname]
            elif attach_parent and attach_parent in ebones:
                eb.parent = ebones[attach_parent]

        bpy.ops.object.mode_set(mode="OBJECT")

        for m in sub_meshes:
            m.parent = primary_arm
            m.matrix_parent_inverse = Matrix.Identity(4)
            for mod in m.modifiers:
                if mod.type == "ARMATURE" and mod.object == sub_arm:
                    mod.object = primary_arm

        sub_arm_name = sub_arm.name
        try:
            bpy.data.objects.remove(sub_arm, do_unlink=True)
        except Exception:
            pass
        print(f"[NTE IMPORT] Merged '{sub_arm_name}' into '{primary_arm.name}' ({mode_tag}, attach='{attach_parent}')")


def _attach_nte_static_weapons(new_objects):
    """Attach unweighted NTE weapon meshes (e.g. Lacrimosa) to Lhand/Rhand weapon socket bones."""
    from mathutils import Matrix

    armatures = [o for o in new_objects if getattr(o, "type", None) == "ARMATURE"]
    if not armatures:
        return
    primary_arm = max(armatures, key=lambda a: len(a.data.bones) if a.data else 0)

    l_bone = next((b for b in ("Lhand_Weapon2", "Lhand_Weapon") if b in primary_arm.data.bones), None)
    r_bone = next((b for b in ("Rhand_Weapon2", "Rhand_Weapon") if b in primary_arm.data.bones), None)
    hand_bones = [b for b in (l_bone, r_bone) if b]
    if not hand_bones:
        return

    weapon_meshes = [
        o for o in list(new_objects)
        if getattr(o, "type", None) == "MESH"
        and o.parent is None
        and len(o.vertex_groups) == 0
        and "weapon" in o.name.lower()
    ]
    for w in weapon_meshes:
        base_data = w.data
        base_name = w.name
        # Pre-create target objects before mutating modifiers/vertex_groups on w
        targets = []
        for idx, bname in enumerate(hand_bones):
            if idx == 0:
                target = w
                target.data = base_data.copy()
            else:
                target = w.copy()
                target.data = base_data.copy()
                for col in w.users_collection:
                    col.objects.link(target)
                new_objects.append(target)
            if len(hand_bones) > 1:
                suffix = "_L" if bname == l_bone else "_R"
                target.name = f"{base_name}{suffix}"
            targets.append((target, bname))

        for target, bname in targets:
            bone = primary_arm.data.bones[bname]
            target.data.transform(bone.matrix_local)
            target.data.update()
            target.vertex_groups.clear()
            for m in [m for m in target.modifiers if m.type == "ARMATURE"]:
                target.modifiers.remove(m)
            vg = target.vertex_groups.new(name=bname)
            vg.add(list(range(len(target.data.vertices))), 1.0, "REPLACE")
            mod = target.modifiers.new(name="Armature", type="ARMATURE")
            mod.object = primary_arm
            target.parent = primary_arm
            target.matrix_parent_inverse = Matrix.Identity(4)
            print(f"[NTE IMPORT] Attached static weapon '{target.name}' to '{primary_arm.name}:{bname}'")


def _package_nte_import_into_collection(context, uemodel_path, folder, existing_objects):
    """Moves freshly UEFormat-imported NTE objects into a top-level collection named after the character.

    Mirrors the WuWa import packaging so the isolated worker manifest captures a single
    '<CharName>' collection and append_result can link it as one unit (multi-character safe).
    Returns the character/collection name.
    """
    scene = context.scene if context and getattr(context, "scene", None) else bpy.context.scene
    new_objects = [obj for obj in scene.objects if obj not in existing_objects]
    if not new_objects:
        return "Character"

    char_name = _derive_nte_character_name(uemodel_path, folder, new_objects) or "Character"

    char_col = bpy.data.collections.get(char_name)
    if not char_col:
        char_col = bpy.data.collections.new(char_name)
    if char_col.name not in scene.collection.children:
        try:
            scene.collection.children.link(char_col)
        except Exception as e_link:
            print(f"[NTE SETUP] Notice linking character collection '{char_name}': {e_link}")

    for obj in list(new_objects):
        try:
            if obj.name not in char_col.objects:
                char_col.objects.link(obj)
        except Exception:
            continue
        for col in list(obj.users_collection):
            if col != char_col:
                try:
                    col.objects.unlink(obj)
                except Exception:
                    pass

    # Clean up any empty collections left over from the import (e.g. from UEFormat)
    for col in list(bpy.data.collections):
        if col != char_col and col.name not in ("Collection", "Master Collection", "Scene Collection"):
            if not col.name.startswith(("WGTS", "wgt")) and len(getattr(col, "objects", []) or []) == 0 and len(getattr(col, "children", []) or []) == 0:
                try:
                    if col.name in scene.collection.children:
                        scene.collection.children.unlink(col)
                except Exception:
                    pass
                try:
                    bpy.data.collections.remove(col, do_unlink=True)
                except Exception:
                    pass

    print(f"[NTE SETUP] Packaged {len(new_objects)} imported objects into collection '{char_name}'")
    return char_name


def _invoke_fileselect_clear_filename(operator, context):
    """Open the File Browser with an empty filename field (never pre-filling a saved .blend name)."""
    raw = (getattr(operator, "filepath", "") or "").strip()
    if raw and os.path.isdir(raw):
        base_dir = raw
    elif raw:
        base_dir = os.path.dirname(raw)
    else:
        base_dir = (getattr(operator, "file_directory", "") or "").strip()
        if not base_dir and bpy.data.filepath:
            base_dir = os.path.dirname(bpy.data.filepath)
        if not base_dir:
            base_dir = os.path.expanduser("~")
    if base_dir and not base_dir.endswith(("/", "\\")):
        base_dir += os.sep
    operator.filepath = base_dir
    if hasattr(operator, "filename"):
        try:
            operator.filename = ""
        except Exception:
            pass
    context.window_manager.fileselect_add(operator)
    return {'RUNNING_MODAL'}


class NTE_OT_SetUpCharacter(Operator, ImportHelper, CustomOperatorProperties):
    """Sets Up Character for Neverness to Everness"""

    bl_idname = "neverness_to_everness.set_up_character"
    bl_label = "Select NTE Character Folder, Archive (.zip/.7z), or .uemodel"

    filename_ext = "*.*"
    filter_glob: StringProperty(
        default="*.*",
        options={'HIDDEN'},
        maxlen=255,
    )

    def invoke(self, context, event):
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        draw_file_browser_setup_settings(self.layout, context, game_type=GameType.NEVERNESS_TO_EVERNESS.name, operator=self)

    def execute(self, context):
        if not self.filepath:
            return {"CANCELLED"}

        from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive
        if is_archive_file(self.filepath):
            try:
                char_dir, m_file = extract_character_archive(self.filepath)
                self.filepath = m_file or char_dir
                context.scene["setup_wizard_temp_extract_dir"] = char_dir
                print(f"[NTE SETUP] Extracted archive to {char_dir}")
            except Exception as e_ext:
                self.report({"ERROR"}, f"Failed to extract archive: {e_ext}")
                return {"CANCELLED"}

        uemodel_paths = find_all_uemodel_files(self.filepath, include_siblings=True)
        if not uemodel_paths or not os.path.isfile(uemodel_paths[0]):
            self.report({"ERROR"}, f"No .uemodel file found in: {self.filepath}")
            return {"CANCELLED"}

        primary_uemodel = uemodel_paths[0]
        folder = self.filepath if os.path.isdir(self.filepath) else os.path.dirname(primary_uemodel)
        filename = os.path.basename(primary_uemodel)
        set_active_character_directory(folder)
        cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), NEVERNESS_TO_EVERNESS_ROOT_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), NEVERNESS_TO_EVERNESS_SHADER_FILE_PATH, folder)
        context.scene["setup_wizard_imported_model_dir"] = folder
        context.scene["setup_wizard_imported_uemodel_path"] = primary_uemodel
        print(f"[NTE SETUP] Cached character folder: {folder} ({len(uemodel_paths)} .uemodel files, primary: {filename})")

        existing_objects = set(context.scene.objects)

        for uemodel_path in uemodel_paths:
            _import_nte_uemodel(context, uemodel_path)
        new_nte_objects = [o for o in context.scene.objects if o not in existing_objects]
        _merge_nte_secondary_armatures(context, new_nte_objects)
        new_nte_objects = [o for o in context.scene.objects if o not in existing_objects]
        _attach_nte_static_weapons(new_nte_objects)
        _package_nte_import_into_collection(context, primary_uemodel, folder, existing_objects)
        self.report({"INFO"}, f"Imported {len(uemodel_paths)} NTE .uemodel file(s) (primary: {filename})")

        return {"FINISHED"}


def _import_wuwa_uemodels_with_profiles(context, folder, primary_uemodel_path):
    """Imports the primary WuWa .uemodel, and if a matching character profile
    requests ``import_all_uemodels=True`` (e.g. Denia), imports all remaining
    ``.uemodel`` files in ``folder`` (minus any excluded substrings) and unifies
    their secondary meshes onto the primary skeleton so a single rig drives all variants."""
    try:
        from setup_wizard.character_custom_setups import get_uemodel_import_config
        import_all, exclude_subs = get_uemodel_import_config(GameType.WUTHERING_WAVES.name, folder, context=context)
    except Exception:
        import_all, exclude_subs = False, ()

    if not import_all:
        _import_wuwa_uemodel(context, primary_uemodel_path)
        return

    all_uemodels = find_all_uemodel_files(folder)
    if not all_uemodels:
        _import_wuwa_uemodel(context, primary_uemodel_path)
        return

    # Ensure primary_uemodel_path is imported first, filtering out any excluded variants
    primary_abs = os.path.normcase(os.path.abspath(primary_uemodel_path))
    ordered = [primary_uemodel_path] + [
        p for p in all_uemodels
        if os.path.normcase(os.path.abspath(p)) != primary_abs
        and not any(sub in os.path.basename(p).lower() for sub in exclude_subs)
    ]
    print(f"[WW IMPORT] Profile requested all .uemodel files ({len(ordered)} found): {[os.path.basename(p) for p in ordered]}")

    before_primary = set(context.scene.objects)
    _import_wuwa_uemodel(context, ordered[0])
    primary_new = [o for o in context.scene.objects if o not in before_primary]
    primary_arm = next((o for o in primary_new if o.type == 'ARMATURE'), None)

    for sec_path in ordered[1:]:
        before_sec = set(context.scene.objects)
        try:
            _import_wuwa_uemodel(context, sec_path)
        except Exception as exc:
            print(f"[WW IMPORT] Warning importing secondary .uemodel {os.path.basename(sec_path)}: {exc}")
            continue
        sec_new = [o for o in context.scene.objects if o not in before_sec]
        sec_arms = [o for o in sec_new if o.type == 'ARMATURE']
        sec_meshes = [o for o in sec_new if o.type == 'MESH']

        if primary_arm is not None:
            for mesh in sec_meshes:
                mesh.parent = primary_arm
                mesh.matrix_parent_inverse.identity()
                arm_mod = next((m for m in mesh.modifiers if m.type == 'ARMATURE'), None)
                if arm_mod is None:
                    arm_mod = mesh.modifiers.new(name=primary_arm.name, type='ARMATURE')
                arm_mod.object = primary_arm

            # Remove duplicate secondary skeletons now that meshes share primary_arm
            for sec_arm in sec_arms:
                if sec_arm != primary_arm:
                    arm_data = sec_arm.data
                    try:
                        bpy.data.objects.remove(sec_arm, do_unlink=True)
                    except Exception:
                        pass
                    if arm_data and arm_data.users == 0:
                        try:
                            bpy.data.armatures.remove(arm_data)
                        except Exception:
                            pass


class WW_OT_SetUpCharacter(Operator, ImportHelper, CustomOperatorProperties):
    """Sets Up Character for Wuthering Waves"""

    bl_idname = "wuthering_waves.set_up_character"
    bl_label = "Select WuWa Character Folder, Archive (.zip/.7z), .uemodel, or .fbx"

    filename_ext = "*.*"
    filter_glob: StringProperty(
        default="*.*",
        options={'HIDDEN'},
        maxlen=255,
    )

    def invoke(self, context, event):
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        draw_file_browser_setup_settings(self.layout, context, game_type=GameType.WUTHERING_WAVES.name, operator=self)

    def execute(self, context):
        if not self.filepath:
            return {"CANCELLED"}

        from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive
        if is_archive_file(self.filepath):
            try:
                char_dir, m_file = extract_character_archive(self.filepath)
                self.filepath = m_file or char_dir
                context.scene["setup_wizard_temp_extract_dir"] = char_dir
                print(f"[WW SETUP] Extracted archive to {char_dir}")
            except Exception as e_ext:
                self.report({"ERROR"}, f"Failed to extract archive: {e_ext}")
                return {"CANCELLED"}

        folder = self.filepath if os.path.isdir(self.filepath) else os.path.dirname(self.filepath)
        uemodel_path = find_largest_uemodel_file(self.filepath)

        fbx_path = None
        if not uemodel_path:
            if not os.path.isdir(self.filepath) and self.filepath.lower().endswith(".fbx"):
                if os.path.basename(self.filepath).startswith("._"):
                    real_c = os.path.join(os.path.dirname(self.filepath), os.path.basename(self.filepath)[2:])
                    fbx_path = real_c if os.path.isfile(real_c) else None
                else:
                    fbx_path = self.filepath
            elif os.path.isdir(self.filepath):
                for root, _, files in os.walk(self.filepath):
                    if "__MACOSX" in root:
                        continue
                    for f in files:
                        if f.startswith("._") or f.startswith("."):
                            continue
                        if f.lower().endswith(".fbx"):
                            fbx_path = os.path.join(root, f)
                            break
                    if fbx_path:
                        break

        from setup_wizard.import_order import (
            WUTHERING_WAVES_ROOT_FOLDER_FILE_PATH,
            WUTHERING_WAVES_SHADER_FILE_PATH,
        )

        set_active_character_directory(folder)
        cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), WUTHERING_WAVES_ROOT_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), WUTHERING_WAVES_SHADER_FILE_PATH, folder)

        existing_objects = set(context.scene.objects)

        if uemodel_path:
            try:
                _import_wuwa_uemodels_with_profiles(context, folder, uemodel_path)
            except Exception as exc:
                self.report({'ERROR'}, f'Error importing .uemodel: {exc}')
                return {'CANCELLED'}
        elif fbx_path and os.path.isfile(fbx_path):
            _execute_fbx_import(fbx_path)
        else:
            self.report({"ERROR"}, f"No valid .uemodel or .fbx found in {self.filepath}")
            return {"CANCELLED"}

        # Organize imported objects
        new_objects = [obj for obj in context.scene.objects if obj not in existing_objects]
        armatures = [o for o in new_objects if o.type == 'ARMATURE']
        meshes = [o for o in new_objects if o.type == 'MESH']

        from setup_wizard.character_rig_setup.wuwa_rig_script import (
            extract_clean_character_name,
            get_model_prefix,
        )

        char_name = None
        if armatures:
            arm = armatures[0]
            prefix = get_model_prefix(arm.name)
            if prefix:
                arm["ww_model_prefix"] = prefix
            char_name = extract_clean_character_name(arm.name)
            arm.name = f"{char_name}_Skeleton"

        if not char_name and meshes:
            char_name = extract_clean_character_name(meshes[0].name)

        char_name = char_name or "Character"

        for m in meshes:
            if not m.name.startswith(char_name):
                m.name = f"{char_name}_{m.name}"

        # Create character collection
        char_col = bpy.data.collections.get(char_name)
        if not char_col:
            char_col = bpy.data.collections.new(char_name)
            context.scene.collection.children.link(char_col)

        for obj in new_objects:
            if obj.name not in char_col.objects:
                char_col.objects.link(obj)
            for col in list(obj.users_collection):
                if col != char_col:
                    col.objects.unlink(obj)

        try:
            from setup_wizard.character_custom_setups import run_character_setup_stage
            run_character_setup_stage(
                "after_import",
                context=context,
                game_type=GameType.WUTHERING_WAVES.name,
                char_dir=folder,
                meshes=meshes,
                armature=armatures[0] if armatures else None,
            )
        except Exception as exc_cs:
            print(f"[WW SETUP] Notice in character custom setup (after_import): {exc_cs}")

        self.report({"INFO"}, f"Imported Wuthering Waves character: {char_name}")
        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                file_path_to_cache=folder,
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type or GameType.WUTHERING_WAVES.name,
            )
        super().clear_custom_properties()
        return {"FINISHED"}


def compute_ake_smoothnormal_ws(mesh_obj):
    """Calculates corner-domain smoothnormalWS attribute for Arknights: Endfield meshes."""
    if not mesh_obj or mesh_obj.type != 'MESH':
        return
    mesh = mesh_obj.data
    if "smoothnormalWS" in mesh.attributes:
        return
    try:
        if mesh.uv_layers.active:
            mesh.calc_tangents(uvmap=mesh.uv_layers.active.name)
        elif mesh.uv_layers:
            mesh.calc_tangents(uvmap=mesh.uv_layers[0].name)
    except Exception:
        pass

    if not mesh.uv_layers.get("UV0") and mesh.uv_layers.active:
        try:
            mesh.uv_layers.new(name="UV0")
        except Exception:
            pass

    try:
        smooth_attr = mesh.attributes.new(name="smoothnormalWS", type='FLOAT_VECTOR', domain='CORNER')
        vert_normals = [Vector((0.0, 0.0, 0.0)) for _ in mesh.vertices]
        for poly in mesh.polygons:
            p_norm = poly.normal
            p_area = poly.area
            for vert_idx in poly.vertices:
                vert_normals[vert_idx] += p_norm * p_area

        for v_i in range(len(vert_normals)):
            if vert_normals[v_i].length > 1e-6:
                vert_normals[v_i].normalize()
            else:
                vert_normals[v_i] = mesh.vertices[v_i].normal

        for loop in mesh.loops:
            smooth_attr.data[loop.index].vector = vert_normals[loop.vertex_index]
    except Exception as e:
        print(f"[AKE SETUP] smoothnormalWS notice for {mesh_obj.name}: {e}")


def ensure_ake_upright(armature, objects, context):
    """Choose a quarter-turn from anatomical landmarks in world rest space.

    Keep upright models unchanged. Missing/degenerate landmarks are ambiguous:
    accessory bounds and root rotations alone cannot identify a body's up axis.
    """
    def find_bone(*names):
        normalized = {''.join(c for c in b.name.lower() if c.isalnum()): b
                      for b in armature.data.bones}
        return next((normalized[name] for name in names if name in normalized), None)

    head = find_bone('bip001head', 'head', 'headjoint')
    pelvis = find_bone('bip001pelvis', 'pelvis', 'hips', 'hipjoint')
    if head is None or pelvis is None:
        print(f"[AKE SETUP] {armature.name}: orientation unknown (missing head/pelvis); skipped rotation.")
        return False

    context.view_layer.update()
    world = armature.matrix_world.copy()
    up = world.to_3x3() @ (head.head_local - pelvis.head_local)
    if up.length < 1e-6:
        print(f"[AKE SETUP] {armature.name}: orientation unknown (coincident landmarks); skipped rotation.")
        return False
    up.normalize()
    # Use the feet as a second anatomical check when available.
    feet = [b for b in (find_bone('bip001lfoot', 'footl'),
                        find_bone('bip001rfoot', 'footr')) if b is not None]
    body_up = up.copy()
    if feet:
        feet_center = sum((b.head_local for b in feet), Vector()) / len(feet)
        body_up = world.to_3x3() @ (head.head_local - feet_center)
        if body_up.length < 1e-6:
            return False
        body_up.normalize()

    if min(up.z, body_up.z) >= 0.85:
        print(f"[AKE SETUP] {armature.name}: already upright; no rotation needed.")
        return False

    candidates = [(axis, degrees, Matrix.Rotation(math.radians(degrees), 4, axis))
                  for axis in ('X', 'Y') for degrees in (90, -90, 180)]
    axis, degrees, rotation = max(
        candidates, key=lambda item: min((item[2].to_3x3() @ up).z,
                                        (item[2].to_3x3() @ body_up).z))
    if min((rotation.to_3x3() @ up).z, (rotation.to_3x3() @ body_up).z) < 0.85:
        print(f"[AKE SETUP] {armature.name}: ambiguous body orientation; skipped rotation.")
        return False

    # Rotate imported hierarchy roots together, including detached mesh siblings.
    # Snapshot matrices first so a parent update cannot cause a second rotation.
    objects = set(objects)
    roots = [(obj, obj.matrix_world.copy()) for obj in objects if obj.parent not in objects]
    pivot = world.translation
    correction = Matrix.Translation(pivot) @ rotation @ Matrix.Translation(-pivot)
    for obj, matrix in roots:
        obj.matrix_world = correction @ matrix
    context.view_layer.update()
    print(f"[AKE SETUP] {armature.name}: corrected orientation ({degrees:+d} degrees on {axis}).")
    return True


def handle_ake_post_import(context, imported_objects=None):
    """Normalize imported AKE orientation, normals, colors and face subparts."""
    objects = list(imported_objects if imported_objects is not None else context.selected_objects)
    # 0. Clear baked import pose, then inspect anatomical orientation.
    armatures = [o for o in objects if o.type == 'ARMATURE']
    if armatures:
        armature = armatures[0]
        orig_mode = bpy.context.object.mode if bpy.context.object else 'OBJECT'
        try:
            if bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            armature.hide_viewport = False
            try:
                armature.hide_set(False)
            except Exception:
                pass
            armature.select_set(True)
            context.view_layer.objects.active = armature

            # Some NPC irises are rigid meshes parented to an FBX LOD bone.
            # Bone-chain cleanup changes that bone's tail, which Blender uses
            # as the rigid parent origin. Preserve the imported world position
            # before editing bones; iris weights below provide head/eye motion.
            context.view_layer.update()
            for mesh in objects:
                if (mesh.type == 'MESH' and 'iris' in mesh.name.lower()
                        and mesh.parent == armature and mesh.parent_type == 'BONE'):
                    world = mesh.matrix_world.copy()
                    mesh.parent_type = 'OBJECT'
                    mesh.parent_bone = ''
                    mesh.matrix_parent_inverse = armature.matrix_world.inverted()
                    mesh.matrix_world = world
            context.view_layer.update()

            # Select all in pose mode and clear all pose transforms
            bpy.ops.object.mode_set(mode='POSE')
            bpy.ops.pose.select_all(action='SELECT')
            bpy.ops.pose.transforms_clear()
            bpy.ops.object.mode_set(mode='OBJECT')

            ensure_ake_upright(armature, objects, context)

            # Bake only this import's armature/mesh rotations for rig generation.
            meshes = [o for o in objects if o.type == 'MESH']
            bpy.ops.object.select_all(action='DESELECT')
            armature.select_set(True)
            for m in meshes:
                m.select_set(True)
            context.view_layer.objects.active = armature
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
            context.view_layer.update()
            from setup_wizard.utils.ake_skin_weights import bind_lod_accessories
            bind_lod_accessories(armature, objects)
            if not is_rigging_disabled(context):
                reorient_armature_bones(armature)
        except Exception as e:
            print(f"[AKE SETUP] Pose clear / orientation notice: {e}")
        finally:
            try:
                if bpy.ops.object.mode_set.poll():
                    bpy.ops.object.mode_set(mode=orig_mode if orig_mode in ('OBJECT', 'EDIT', 'POSE') else 'OBJECT')
            except Exception:
                pass

    # 1. Compute smoothnormalWS and ensure Color vertex attribute exists for all meshes
    for obj in objects:
        if obj.type == 'MESH':
            compute_ake_smoothnormal_ws(obj)
            mesh = obj.data
            if 'Color' not in mesh.color_attributes:
                try:
                    col_attr = mesh.color_attributes.new(name='Color', type='FLOAT_COLOR', domain='CORNER')
                    for col in col_attr.data:
                        col.color = (1.0, 1.0, 1.0, 1.0)
                except Exception:
                    pass

    # 2. Fix vertex group weighting for face subparts before joining
    meshes = [o for o in objects if o.type == 'MESH']
    face_mesh = next((o for o in meshes if 'face_01' in o.name.lower() or 'face' in o.name.lower()), None)
    iris_mesh = next((o for o in meshes if 'iris_01' in o.name.lower() or 'iris' in o.name.lower()), None)
    join_targets = [
        o for o in meshes
        if o != face_mesh and any(k in o.name.lower() for k in ['eyebrow', 'brow', 'iris', 'eyeshadow', 'eyewhite'])
    ]

    # Iris joints inherit the head transform without duplicate deform weights.
    if iris_mesh:
        vg_head = iris_mesh.vertex_groups.get('Bip001_Head')
        if vg_head:
            iris_mesh.vertex_groups.remove(vg_head)

        vg_lf = iris_mesh.vertex_groups.get('faceLfIrisJoint') or iris_mesh.vertex_groups.new(name='faceLfIrisJoint')
        vg_rt = iris_mesh.vertex_groups.get('faceRtIrisJoint') or iris_mesh.vertex_groups.new(name='faceRtIrisJoint')
        for v in iris_mesh.data.vertices:
            if v.co.x > 0:
                vg_lf.add([v.index], 1.0, 'REPLACE')
            else:
                vg_rt.add([v.index], 1.0, 'REPLACE')

    # Only rigid/unskinned subparts need fallback head weights. Adding head=1
    # over existing eyelash/eyelid weights halves their facial deformation.
    from setup_wizard.utils.ake_skin_weights import ensure_head_fallback_weights
    for obj in join_targets:
        if obj and obj != iris_mesh and armatures:
            ensure_head_fallback_weights(obj, armatures[0])

    # Join face subparts into face_mesh
    if face_mesh and join_targets:
        try:
            if bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
            face_mesh.select_set(True)
            context.view_layer.objects.active = face_mesh
            for o in join_targets:
                o.select_set(True)
            remaining_objects = [o for o in objects if o not in join_targets]
            bpy.ops.object.join()
            objects = remaining_objects
        except Exception as e:
            print(f"[AKE SETUP] Face join notice: {e}")


    # 4. Hide auxiliary vfxpart meshes
    for o in objects:
        if o.type == 'MESH' and ('vfxpart' in o.name.lower() or 'eyestar' in o.name.lower()):
            try:
                o.hide_viewport = True
                o.hide_render = True
            except Exception:
                pass


class AKE_OT_SetUpCharacter(Operator, ImportHelper, CustomOperatorProperties):
    """Sets Up Character for Arknights: Endfield"""

    bl_idname = "arknights_endfield.set_up_character"
    bl_label = "Select Arknights Endfield Character Folder, Archive (.zip/.7z), or .fbx"

    filename_ext = "*.*"
    filter_glob: StringProperty(
        default="*.*",
        options={'HIDDEN'},
        maxlen=255,
    )

    def invoke(self, context, event):
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        draw_file_browser_setup_settings(self.layout, context, game_type=GameType.ARKNIGHTS_ENDFIELD.name, operator=self)

    def execute(self, context):
        if not self.filepath:
            return {"CANCELLED"}

        from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive
        if is_archive_file(self.filepath):
            try:
                char_dir, m_file = extract_character_archive(self.filepath)
                self.filepath = m_file or char_dir
                context.scene["setup_wizard_temp_extract_dir"] = char_dir
                print(f"[AKE SETUP] Extracted archive to {char_dir}")
            except Exception as e_ext:
                self.report({"ERROR"}, f"Failed to extract archive: {e_ext}")
                return {"CANCELLED"}

        folder = self.filepath if os.path.isdir(self.filepath) else os.path.dirname(self.filepath)
        fbx_path = None
        if not os.path.isdir(self.filepath) and self.filepath.lower().endswith(".fbx"):
            if os.path.basename(self.filepath).startswith("._"):
                real_c = os.path.join(os.path.dirname(self.filepath), os.path.basename(self.filepath)[2:])
                fbx_path = real_c if os.path.isfile(real_c) else None
            else:
                fbx_path = self.filepath
        elif os.path.isdir(self.filepath):
            for root, _, files in os.walk(self.filepath):
                if "__MACOSX" in root:
                    continue
                for f in files:
                    if f.startswith("._") or f.startswith("."):
                        continue
                    if f.lower().endswith(".fbx"):
                        fbx_path = os.path.join(root, f)
                        break
                if fbx_path:
                    break

        from setup_wizard.import_order import (
            ARKNIGHTS_ENDFIELD_ROOT_FOLDER_FILE_PATH,
            ARKNIGHTS_ENDFIELD_SHADER_FILE_PATH,
        )

        set_active_character_directory(folder)
        cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), ARKNIGHTS_ENDFIELD_ROOT_FOLDER_FILE_PATH, folder)
        cache_using_cache_key(get_cache(True), ARKNIGHTS_ENDFIELD_SHADER_FILE_PATH, folder)
        try:
            bpy.context.scene["setup_wizard_imported_model_dir"] = folder
            if fbx_path:
                bpy.context.scene["setup_wizard_imported_fbx_path"] = fbx_path
        except Exception:
            pass

        existing_objects = set(bpy.data.objects)
        if fbx_path:
            _execute_fbx_import(fbx_path)

        handle_ake_post_import(context, [o for o in bpy.data.objects if o not in existing_objects])

        self.report({"INFO"}, f"Imported Arknights: Endfield character model")
        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                file_path_to_cache=folder,
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type or GameType.ARKNIGHTS_ENDFIELD.name,
            )
        super().clear_custom_properties()
        return {"FINISHED"}


def setup_zzz_eyeshadow_uv(faceobj=None):
    """
    Detects floating upper-eye overlays geometrically and assigns 'Eye Transparent'.
    The historical function name is retained for callers; UV coordinates are not used.
    Guarantees that 'Eye Transparent' is always a secondary/separate slot, never slot 0 alone.
    """
    if faceobj is None:
        for obj in bpy.data.objects:
            if obj.type == "MESH" and "_face" in obj.name.lower() and "weapon" not in obj.name.lower() and "gun" not in obj.name.lower():
                faceobj = obj
                break
        if not faceobj:
            for obj in bpy.data.objects:
                if obj.type == "MESH" and "face" in obj.name.lower():
                    faceobj = obj
                    break
    if not faceobj or faceobj.type != 'MESH' or not faceobj.data:
        return False

    for obj in bpy.data.objects:
        if "NPC" in obj.name:
            return False

    mesh = faceobj.data
    from setup_wizard.utils.zzz_eyeshadow_geometry import classify_zzz_eyeshadow_faces
    eyeshadow_face_indices = classify_zzz_eyeshadow_faces(faceobj)
    if not eyeshadow_face_indices:
        return False

    # Ensure faceobj has a primary material slot for the face skin/head
    # (Eye Transparent must ALWAYS be a secondary / separate material slot, never slot 0 alone!)
    had_no_slots = (len(faceobj.material_slots) == 0)
    if had_no_slots:
        faceobj.data.materials.append(None)
        for p in mesh.polygons:
            p.material_index = 0
    elif len(faceobj.material_slots) == 1 and faceobj.material_slots[0].material and faceobj.material_slots[0].material.name == "Eye Transparent":
        # Slot 0 was previously erroneously set to Eye Transparent alone; clear it so it receives the face shader
        faceobj.material_slots[0].material = None
        for p in mesh.polygons:
            p.material_index = 0
        had_no_slots = True

    # Recompute on every run so prior UV false positives on the iris are repaired.
    for idx, slot in enumerate(faceobj.material_slots):
        if idx > 0 and slot.material and slot.material.name == "Eye Transparent":
            for polygon in mesh.polygons:
                if polygon.material_index == idx and polygon.index not in eyeshadow_face_indices:
                    polygon.material_index = 0

    # Find or add 'Eye Transparent' material slot as a separate slot (idx > 0)
    eye_transp_slot_idx = None
    for idx, slot in enumerate(faceobj.material_slots):
        if idx > 0 and slot.material and slot.material.name == "Eye Transparent":
            eye_transp_slot_idx = idx
            break

    if eye_transp_slot_idx is None:
        eye_transp_mat = bpy.data.materials.get("Eye Transparent")
        if not eye_transp_mat:
            import os
            from setup_wizard.import_order import get_shader_file_path
            from setup_wizard.domain.game_types import GameType
            blend_path = get_shader_file_path(GameType.ZENLESS_ZONE_ZERO.name, 'outlines')
            if blend_path and os.path.isfile(blend_path):
                try:
                    with bpy.data.libraries.load(blend_path, link=False) as (df, dt):
                        if "Eye Transparent" in df.materials:
                            dt.materials = ["Eye Transparent"]
                    eye_transp_mat = bpy.data.materials.get("Eye Transparent")
                except Exception as ex:
                    print(f"Notice loading Eye Transparent: {ex}")
        if not eye_transp_mat:
            eye_transp_mat = bpy.data.materials.new(name="Eye Transparent")
            eye_transp_mat.use_nodes = True

        faceobj.data.materials.append(eye_transp_mat)
        eye_transp_slot_idx = len(faceobj.material_slots) - 1

    # If the mesh originally had only 1 material slot for the entire face, make sure
    # all non-eyeshadow faces are assigned to slot 0 (the face material)
    if had_no_slots or len(faceobj.material_slots) <= 2:
        for p in mesh.polygons:
            if p.index not in eyeshadow_face_indices:
                p.material_index = 0

    # Assign eyeshadow polygons to Eye Transparent slot
    for p_idx in eyeshadow_face_indices:
        mesh.polygons[p_idx].material_index = eye_transp_slot_idx

    try:
        from setup_wizard.services.zzz_outline_mask_service import create_face_outline_mask
        create_face_outline_mask(faceobj)
    except Exception as ex_mask:
        print(f"Notice setting up face outline mask: {ex_mask}")

    return True

fix_zzz_eye_shadow = setup_zzz_eyeshadow_uv




class GI_OT_GenshinImportModel(Operator, ImportHelper, CustomOperatorProperties):
    """Select the folder with the desired model to import"""

    bl_idname = "genshin.import_model"  # important since its how we chain file dialogs
    bl_label = "Select Character Folder or Archive (.zip, .7z)"

    # ImportHelper mixin class uses this
    filename_ext = "*.*"

    import_path: StringProperty(
        name="Path",
        description="Path to the folder or archive of the Model",
        default="",
        subtype="DIR_PATH",
    )

    filter_glob: StringProperty(
        default="*.*",
        options={"HIDDEN"},
        maxlen=255,  # Max internal buffer length, longer would be clamped.
    )

    def invoke(self, context, event):
        return _invoke_fileselect_clear_filename(self, context)

    def draw(self, context):
        from setup_wizard.ui.unified_ui_setup_wizard_menu import draw_file_browser_setup_settings
        game_type = self.game_type or getattr(context.scene, "game_type_dropdown", GameType.GENSHIN_IMPACT.name)
        draw_file_browser_setup_settings(self.layout, context, game_type=game_type, operator=self)

    def execute(self, context):
        from setup_wizard.utils.archive_extractor import is_archive_file, extract_character_archive

        is_archive = is_archive_file(self.filepath)
        is_character_model_file = not os.path.isdir(self.filepath) and self.filepath
        character_model_directory = (
            os.path.dirname(self.filepath) or self.file_directory
        )
        character_model_file_path_or_directory = (
            self.filepath
            if is_character_model_file
            else (self.file_directory or character_model_directory)
        )

        if not character_model_file_path_or_directory:
            bpy.ops.genshin.import_model(
                "INVOKE_DEFAULT",
                next_step_idx=self.next_step_idx,
                file_directory=self.file_directory,
                invoker_type=self.invoker_type,
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type,
            )
            return {"FINISHED"}

        from setup_wizard.services.isolation import isolation_service

        if (
            self.invoker_type == "invoke_next_step_ui"
            and os.environ.get("GACHA_SETUP_ISOLATED_WORKER") != "1"
            and isolation_service.is_isolated_mode_enabled()
        ):
            selected_file = self.filepath if is_character_model_file else ""
            char_dir = character_model_directory or (
                os.path.dirname(selected_file) if selected_file else ""
            )
            try:
                return isolation_service.launch_job(
                    context,
                    self,
                    character_dir=char_dir,
                    selected_model_file=selected_file,
                    game_type=self.game_type,
                    high_level_step_name=self.high_level_step_name,
                )
            finally:
                super().clear_custom_properties()

        if is_archive:
            try:
                char_dir, m_file = extract_character_archive(self.filepath)
                character_model_directory = char_dir
                character_model_file_path_or_directory = m_file or char_dir
                is_character_model_file = bool(m_file)
                context.scene["setup_wizard_temp_extract_dir"] = char_dir
            except Exception as e_ext:
                self.report({"ERROR"}, f"Failed to extract archive: {e_ext}")
                return {"CANCELLED"}

        existing_materials = (
            bpy.data.materials.values()
        )  # used to track materials before and after importing character model
        try:
            self.import_character_model(
                character_model_file_path_or_directory, is_character_model_file
            )
            # If rigging is disabled, keep the imported armature untouched (preserve rest pose,
            # bone orientations, tails, and rolls for animation compatibility).
            if not is_rigging_disabled(context):
                armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
                if self.game_type == GameType.SILVER_PALACE.name:
                    armatures = [arm for arm in armatures if arm == context.active_object]
                from setup_wizard.character_rig_setup.mmd_rig import is_mmd_armature
                armatures = [arm for arm in armatures if not is_mmd_armature(arm)]
                for arm in armatures:
                    try:
                        from setup_wizard.character_rig_setup.armature_unification import (
                            bake_mirror_pose_bones,
                            is_sam_character,
                            unify_mirror_bones,
                            unify_multi_branch_armature,
                        )
                        is_hsr_sam = (
                            self.game_type == GameType.HONKAI_STAR_RAIL.name
                            and is_sam_character(arm)
                        )
                        if is_hsr_sam:
                            bake_mirror_pose_bones(arm)
                        unify_multi_branch_armature(arm)
                        if is_hsr_sam:
                            unify_mirror_bones(arm)
                    except Exception as e:
                        print(f"[ARMATURE UNIFY] Notice: {e}")
                    clear_armature_pose(arm)

                if self.game_type in (
                    GameType.GENSHIN_IMPACT.name,
                    GameType.HONKAI_STAR_RAIL.name,
                    GameType.ZENLESS_ZONE_ZERO.name,
                    GameType.ARKNIGHTS_ENDFIELD.name,
                ):
                    if armatures:
                        bone_parented_meshes = [
                            (m, m.matrix_world.copy())
                            for m in bpy.data.objects
                            if m.type == "MESH" and m.parent == armatures[0] and m.parent_type == "BONE"
                        ]
                        reorient_armature_bones(armatures[0])
                        if bone_parented_meshes:
                            context.view_layer.update()
                            for m, world_mat in bone_parented_meshes:
                                m.matrix_world = world_mat

            self.rename_mesh_color_attribute_name(
                SHADER_COLOR_ATTRIBUTE_NAME
            )  # Blender 3.4 changed default name to 'Attribute', revert it

            if character_model_directory:
                set_active_character_directory(character_model_directory)
                from setup_wizard.utils.texture_utils import fix_missing_textures
                fix_missing_textures(character_model_directory)

            global IMPORTED_VIA_WIZARD
            IMPORTED_VIA_WIZARD = True

            # Add fake user to all materials that were added when importing character model (to prevent unused materials from being cleaned up)
            materials_imported_from_character_model = [
                material
                for material in bpy.data.materials.values()
                if material not in existing_materials
            ]
            material_utils.add_fake_user_to_materials(
                materials_imported_from_character_model
            )

            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                file_path_to_cache=character_model_directory,
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type,
            )
        finally:
            super().clear_custom_properties()
        return {"FINISHED"}

    def import_character_model(
        self, character_model_file_path_or_directory, is_character_model_file
    ):
        from setup_wizard.character_rig_setup.mmd_rig import find_pmx, import_pmx
        pmx = find_pmx(character_model_file_path_or_directory)
        if pmx:
            with temporary_addon('mmd_tools'):
                import_pmx(bpy.context, pmx)
                from setup_wizard.utils.mmd_model_adapter import prepare_pmx_for_setup
                prepare_pmx_for_setup(bpy.context, self.game_type)
            return
        if 'setup_wizard_imported_pmx_path' in bpy.context.scene:
            del bpy.context.scene['setup_wizard_imported_pmx_path']
        if character_model_file_path_or_directory and os.path.isfile(character_model_file_path_or_directory):
            if os.path.basename(character_model_file_path_or_directory).startswith("._"):
                real_f = os.path.join(
                    os.path.dirname(character_model_file_path_or_directory),
                    os.path.basename(character_model_file_path_or_directory)[2:]
                )
                if os.path.isfile(real_f):
                    character_model_file_path_or_directory = real_f

        if self.game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            uemodel_paths = find_all_uemodel_files(character_model_file_path_or_directory, include_siblings=True)
            if not uemodel_paths or not os.path.isfile(uemodel_paths[0]):
                self.report({"ERROR"}, f"No .uemodel file found in: {character_model_file_path_or_directory}")
                raise RuntimeError(f"No .uemodel file found in: {character_model_file_path_or_directory}")

            primary_uemodel = uemodel_paths[0]
            folder = (
                character_model_file_path_or_directory
                if os.path.isdir(character_model_file_path_or_directory)
                else os.path.dirname(primary_uemodel)
            )
            filename = os.path.basename(primary_uemodel)
            set_active_character_directory(folder)
            cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), NEVERNESS_TO_EVERNESS_ROOT_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), NEVERNESS_TO_EVERNESS_SHADER_FILE_PATH, folder)
            try:
                bpy.context.scene["setup_wizard_imported_model_dir"] = folder
                bpy.context.scene["setup_wizard_imported_uemodel_path"] = primary_uemodel
            except Exception:
                pass

            existing_nte_objects = set(bpy.context.scene.objects)
            for uemodel_path in uemodel_paths:
                _import_nte_uemodel(bpy.context, uemodel_path)
            new_nte_objects = [o for o in bpy.context.scene.objects if o not in existing_nte_objects]
            _merge_nte_secondary_armatures(bpy.context, new_nte_objects)
            new_nte_objects = [o for o in bpy.context.scene.objects if o not in existing_nte_objects]
            _attach_nte_static_weapons(new_nte_objects)
            _package_nte_import_into_collection(
                bpy.context, primary_uemodel, folder, existing_nte_objects)
            self.report({"INFO"}, f"Imported {len(uemodel_paths)} NTE .uemodel file(s) (primary: {filename})")
            return

        if self.game_type == GameType.SILVER_PALACE.name:
            from setup_wizard.utils.sp_json_parser import resolve_sp_asset_root
            sp_root = resolve_sp_asset_root(character_model_file_path_or_directory)
            scan_target = (
                sp_root
                if (sp_root and os.path.isdir(sp_root) and not os.path.isdir(character_model_file_path_or_directory))
                else character_model_file_path_or_directory
            )
            uemodel_paths = find_all_uemodel_files(scan_target, include_siblings=True)
            if not uemodel_paths or not os.path.isfile(uemodel_paths[0]):
                uemodel_paths = find_all_uemodel_files(character_model_file_path_or_directory, include_siblings=True)
            if not uemodel_paths or not os.path.isfile(uemodel_paths[0]):
                self.report({"ERROR"}, f"No .uemodel file found in: {character_model_file_path_or_directory}")
                raise RuntimeError(f"No .uemodel file found in: {character_model_file_path_or_directory}")

            # Prefer Body01 as primary so the main armature is the Body skeleton
            uemodel_paths.sort(key=lambda p: (0 if "body" in os.path.basename(p).lower() else 1, os.path.basename(p).lower()))
            primary_uemodel = uemodel_paths[0]
            folder = (
                sp_root
                if (sp_root and os.path.isdir(sp_root))
                else (
                    character_model_file_path_or_directory
                    if os.path.isdir(character_model_file_path_or_directory)
                    else os.path.dirname(primary_uemodel)
                )
            )
            filename = os.path.basename(primary_uemodel)
            set_active_character_directory(folder)
            cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), SILVER_PALACE_ROOT_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), SILVER_PALACE_SHADER_FILE_PATH, folder)
            try:
                bpy.context.scene["setup_wizard_imported_model_dir"] = folder
                bpy.context.scene["setup_wizard_imported_uemodel_path"] = primary_uemodel
            except Exception:
                pass

            existing_sp_objects = set(bpy.context.scene.objects)
            from setup_wizard.utils.sp_ueformat import sp_importer
            with sp_importer():
                for uemodel_path in uemodel_paths:
                    _import_wuwa_uemodel(bpy.context, uemodel_path)
            new_sp_objects = [o for o in bpy.context.scene.objects if o not in existing_sp_objects]
            _merge_nte_secondary_armatures(bpy.context, new_sp_objects)
            _package_nte_import_into_collection(
                bpy.context, primary_uemodel, folder, existing_sp_objects)
            rig = next((o for o in bpy.context.scene.objects
                        if o not in existing_sp_objects and o.type == "ARMATURE"), None)
            if rig:
                bpy.ops.object.select_all(action="DESELECT")
                rig.select_set(True)
                bpy.context.view_layer.objects.active = rig
                rig["gacha_game"] = GameType.SILVER_PALACE.name
                rig["_sp_dir"] = folder
            self.report({"INFO"}, f"Imported {len(uemodel_paths)} Silver Palace .uemodel file(s) (primary: {filename})")
            return

        if self.game_type == GameType.WUTHERING_WAVES.name:
            uemodel_path = find_largest_uemodel_file(character_model_file_path_or_directory)
            fbx_path = None
            if not uemodel_path:
                if is_character_model_file and character_model_file_path_or_directory.lower().endswith(".fbx"):
                    fbx_path = character_model_file_path_or_directory
                else:
                    fbx_path = self.__find_fbx_file(character_model_file_path_or_directory)

            if not uemodel_path and not fbx_path:
                self.report({"ERROR"}, f"No .uemodel or .fbx file found in: {character_model_file_path_or_directory}")
                raise RuntimeError(f"No .uemodel or .fbx file found in: {character_model_file_path_or_directory}")

            folder = os.path.dirname(uemodel_path or fbx_path)
            set_active_character_directory(folder)
            cache_using_cache_key(get_cache(True), CHARACTER_MODEL_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), WUTHERING_WAVES_ROOT_FOLDER_FILE_PATH, folder)
            cache_using_cache_key(get_cache(True), WUTHERING_WAVES_SHADER_FILE_PATH, folder)
            try:
                bpy.context.scene["setup_wizard_imported_model_dir"] = folder
                if uemodel_path:
                    bpy.context.scene["setup_wizard_imported_uemodel_path"] = uemodel_path
                elif fbx_path:
                    bpy.context.scene["setup_wizard_imported_fbx_path"] = fbx_path
            except Exception:
                pass

            existing_objects = set(bpy.context.scene.objects)
            if uemodel_path:
                _import_wuwa_uemodels_with_profiles(bpy.context, folder, uemodel_path)
            elif fbx_path:
                _execute_fbx_import(fbx_path)

            # Organize imported objects
            new_objects = [obj for obj in bpy.context.scene.objects if obj not in existing_objects]
            armatures = [o for o in new_objects if o.type == 'ARMATURE']
            meshes = [o for o in new_objects if o.type == 'MESH']

            from setup_wizard.character_rig_setup.wuwa_rig_script import (
                extract_clean_character_name,
                get_model_prefix,
            )

            char_name = None
            if armatures:
                arm = armatures[0]
                prefix = get_model_prefix(arm.name)
                if prefix:
                    arm["ww_model_prefix"] = prefix
                char_name = extract_clean_character_name(arm.name)
                arm.name = f"{char_name}_Skeleton"

            if not char_name and meshes:
                char_name = extract_clean_character_name(meshes[0].name)

            char_name = char_name or "Character"

            for m in meshes:
                if not m.name.startswith(char_name):
                    m.name = f"{char_name}_{m.name}"

            # Create character collection
            char_col = bpy.data.collections.get(char_name)
            if not char_col:
                char_col = bpy.data.collections.new(char_name)
                bpy.context.scene.collection.children.link(char_col)

            for obj in new_objects:
                if obj.name not in char_col.objects:
                    char_col.objects.link(obj)
                for col in list(obj.users_collection):
                    if col != char_col:
                        col.objects.unlink(obj)

            try:
                from setup_wizard.character_custom_setups import run_character_setup_stage
                run_character_setup_stage(
                    "after_import",
                    context=bpy.context,
                    game_type=GameType.WUTHERING_WAVES.name,
                    char_dir=folder,
                    meshes=meshes,
                    armature=armatures[0] if armatures else None,
                )
            except Exception as exc_cs:
                print(f"[WW IMPORT] Notice in character custom setup (after_import): {exc_cs}")

            self.report({"INFO"}, f"Imported Wuthering Waves character: {char_name}")
            return

        character_model_file_path = (
            character_model_file_path_or_directory
            if is_character_model_file
            else self.__find_fbx_file(character_model_file_path_or_directory)
        )

        if not character_model_file_path:
            self.report(
                {"ERROR"},
                f"No FBX file found in: {character_model_file_path_or_directory}",
            )
            raise RuntimeError(
                f"No FBX file found in: {character_model_file_path_or_directory}"
            )

        # Persist the real FBX path for later steps (e.g. Finish Setup renaming)
        try:
            bpy.context.scene["setup_wizard_imported_fbx_path"] = (
                character_model_file_path
            )
            bpy.context.scene["setup_wizard_imported_model_dir"] = os.path.dirname(
                character_model_file_path
            )
        except Exception:
            pass

        # Ensure clean context for import (no active/selected objects to interfere)
        try:
            if bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.select_all(action="DESELECT")
            bpy.context.view_layer.objects.active = None
        except Exception as e:
            self.report({"WARNING"}, f"Failed to clear selection context: {e}")

        # Keep track of existing objects to see if anything gets imported even if an exception is raised
        existing_objects = set(bpy.data.objects.keys())

        if self.game_type == GameType.ZENLESS_ZONE_ZERO.name:
            try:
                _execute_fbx_import(character_model_file_path)
                from setup_wizard.utils.zzz_normal_repairs import repair_lindverne_body_normals
                repair_lindverne_body_normals([
                    imported for imported in bpy.context.scene.objects
                    if imported.name not in existing_objects])
                # Capture the FBX facial bind correction before any edit-mode
                # bone cleanup can discard it, including chain connection.
                if not is_rigging_disabled(bpy.context):
                    from setup_wizard.character_rig_setup.character_riggers import _is_bangboo_character
                    from setup_wizard.character_rig_setup.bangboo_rig import preserve_face_bind_rest
                    for imported in bpy.context.scene.objects:
                        if imported.name not in existing_objects and imported.type == 'ARMATURE':
                            if _is_bangboo_character(bpy.context, imported):
                                preserve_face_bind_rest(imported)
                            else:
                                from setup_wizard.utils.zzz_bind_pose import restore_zzz_bind_pose
                                restore_zzz_bind_pose(character_model_file_path, imported)
                                normalize_zzz_spine_bind_pose(imported)
            except Exception as e:
                # Clean up newly created objects
                new_objects = [
                    bpy.data.objects[name]
                    for name in bpy.data.objects.keys()
                    if name not in existing_objects
                ]
                for ob in new_objects:
                    try:
                        bpy.data.objects.remove(ob)
                    except Exception:
                        pass

                error_message = f"FBX import failed: {e}"
                self.report({"ERROR"}, error_message)
                raise RuntimeError(error_message) from e

            obj = None
            new_objects = [
                bpy.data.objects[name]
                for name in (set(bpy.data.objects.keys()) - existing_objects)
                if name in bpy.data.objects
            ]
            new_armatures = [o for o in new_objects if o.type == "ARMATURE"]
            if new_armatures:
                obj = new_armatures[0]

            if not obj:
                for ob in bpy.data.objects:
                    if ob.type == "ARMATURE" and (
                        "avatar" in ob.name.lower() or "npc" in ob.name.lower()
                    ):
                        obj = ob
                        break
            if not obj:
                armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
                if armatures:
                    obj = armatures[0]
            if not obj:
                obj = bpy.data.objects.get("Armature")

            if obj:
                if obj.name in bpy.context.view_layer.objects:
                    obj.hide_set(False)
                    obj.hide_viewport = False
                    bpy.context.view_layer.objects.active = obj
                    obj.select_set(True)
                if bpy.ops.object.mode_set.poll():
                    bpy.ops.object.mode_set(mode="OBJECT")
                bpy.ops.object.select_all(action="DESELECT")

                # Find top-most parent object (e.g. root empty like Avatar_Female_Size02_ZhenzhenDawnlight_UI)
                top_root = obj
                while top_root.parent is not None:
                    top_root = top_root.parent

                import math

                def get_world_bone_extents(arm):
                    mw = arm.matrix_world
                    # Check head and pelvis first to accurately detect humanoid posture
                    head_b = None
                    pelvis_b = None
                    for b in arm.data.bones:
                        name = b.name.lower()
                        if not head_b and ("head" in name and not any(x in name for x in ["shadow", "hair", "acc", "cloth", "rope", "prop"])):
                            head_b = b
                        if not pelvis_b and any(x in name for x in ["pelvis", "hips", "hip"]):
                            pelvis_b = b
                    if head_b and pelvis_b:
                        delta = (mw @ head_b.head_local) - (mw @ pelvis_b.head_local)
                        # delta.z is vertical height (head above pelvis), abs(delta.y) is horizontal forward/backward displacement
                        return abs(delta.y), delta.z

                    # Exclude accessory / rope / weapon bones that can stretch along the floor
                    exclude_keywords = [
                        "rope", "weapon", "prop", "wep", "cloth", "skirt",
                        "hair", "tail", "shadow", "fx", "point", "ball"
                    ]
                    body_bones = [
                        b for b in arm.data.bones
                        if not any(x in b.name.lower() for x in exclude_keywords)
                    ]
                    if not body_bones:
                        body_bones = arm.data.bones

                    max_wy = max(abs((mw @ b.head_local).y) for b in body_bones) if body_bones else 0
                    max_wz = max((mw @ b.head_local).z for b in body_bones) if body_bones else 0
                    return max_wy, max_wz

                bpy.context.view_layer.update()
                wy, wz = get_world_bone_extents(obj)

                if wy > wz:
                    orig_rot = top_root.rotation_euler.copy()
                    best_rot = None
                    for test_deg in [90, -90, 180, -180]:
                        top_root.rotation_euler = orig_rot.copy()
                        top_root.rotation_euler[0] += math.radians(test_deg)
                        bpy.context.view_layer.update()
                        test_y, test_z = get_world_bone_extents(obj)
                        if test_z > test_y and test_z > 0.2:
                            best_rot = test_deg
                            break

                    if best_rot is None:
                        top_root.rotation_euler = orig_rot

                    # Select top_root and all children to apply transform
                    def select_hierarchy(o):
                        o.select_set(True)
                        for c in o.children:
                            select_hierarchy(c)

                    bpy.ops.object.select_all(action="DESELECT")
                    select_hierarchy(top_root)
                    bpy.context.view_layer.objects.active = top_root

                    try:
                        bpy.ops.object.transform_apply(
                            location=False, rotation=True, scale=True
                        )
                    except Exception as e:
                        print("Failed to apply rotation/scale transforms:", e)

                    # If top_root is an empty, unparent armature so it's clean
                    if top_root.type == "EMPTY" and obj.parent == top_root:
                        mw = obj.matrix_world.copy()
                        obj.parent = None
                        obj.matrix_world = mw



                if (
                    obj.parent
                    and obj.parent.type == "EMPTY"
                    and obj.parent.name == obj.name
                ):
                    empty_parent = obj.parent
                    matrix_world = obj.matrix_world.copy()
                    obj.parent = None
                    obj.matrix_world = matrix_world
                    bpy.data.objects.remove(empty_parent)

                def _has_non_fx_mesh(armature_obj):
                    char_meshes = [
                        m for m in bpy.data.objects
                        if m.type == "MESH" and (
                            m.parent == armature_obj
                            or any(mod.type == "ARMATURE" and mod.object == armature_obj for mod in m.modifiers)
                        )
                    ] if armature_obj else []
                    if not char_meshes:
                        char_meshes = [m for m in bpy.data.objects if m.type == "MESH"]
                    return any(
                        not any(k in m.name.lower() for k in ("effectmesh", "eyestar", "hairshadow", "fx"))
                        for m in char_meshes
                    )

                hide_fx_meshes = _has_non_fx_mesh(obj)
                for mesh_obj in bpy.data.objects:
                    if mesh_obj.type == "MESH" and (
                        "hairshadow" in mesh_obj.name.lower()
                        or (hide_fx_meshes and "fx" in mesh_obj.name.lower())
                    ):
                        mesh_obj.hide_viewport = True
                        mesh_obj.hide_render = True

                # ZZZ eye shadow mesh detection disabled

                if obj and not is_rigging_disabled(bpy.context) and self.game_type in (
                    GameType.GENSHIN_IMPACT.name,
                    GameType.HONKAI_STAR_RAIL.name,
                    GameType.ZENLESS_ZONE_ZERO.name,
                    GameType.ARKNIGHTS_ENDFIELD.name,
                ):
                    reorient_armature_bones(obj)

            for object in bpy.data.objects:
                if object.type == "MESH" and not object.data.uv_layers.get("UV1"):
                    object.data.uv_layers.new(name="UV1")

            for object in bpy.data.objects:
                if "EffectMesh" in object.name or "EyeStar" in object.name or "eyestar" in object.name.lower():
                    try:
                        object.hide_set(True)
                    except Exception:
                        pass
                    object.hide_viewport = True
                    object.hide_render = True

            return

        # Import using recommended settings
        try:
            _execute_fbx_import(character_model_file_path)
        except Exception as e:
            # Clean up newly created objects
            new_objects = [
                bpy.data.objects[name]
                for name in bpy.data.objects.keys()
                if name not in existing_objects
            ]
            for ob in new_objects:
                try:
                    bpy.data.objects.remove(ob)
                except Exception:
                    pass

            error_message = f"FBX import failed: {e}"
            self.report({"ERROR"}, error_message)
            raise RuntimeError(error_message) from e

        if self.game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            imported = [obj for obj in bpy.data.objects if obj.name not in existing_objects]
            try:
                from setup_wizard.utils.pgr_uv1_detail import restore_pgr_normalmap_uv1
                restore_pgr_normalmap_uv1(character_model_file_path, imported)
            except Exception as ex_uv1:
                print(f"[PGR UV1] Notice: {ex_uv1}")
            if not is_rigging_disabled(bpy.context):
                from setup_wizard.utils.pgr_bind_pose import (
                    restore_pgr_bind_pose, bind_unskinned_pgr_faces, bind_unskinned_bianca_bands,
                )
                restore_pgr_bind_pose(character_model_file_path, imported)
                bind_unskinned_pgr_faces(imported)
                bind_unskinned_bianca_bands(imported)

        if self.game_type == GameType.GENSHIN_IMPACT.name:
            import uuid
            model_id = uuid.uuid4().hex
            imported_objects = [o for o in bpy.data.objects if o.name not in existing_objects]
            if not is_rigging_disabled(bpy.context):
                from setup_wizard.utils.genshin_scene_coordinates import normalize_cutscene_coordinates
                for imported in imported_objects:
                    if imported.type == 'ARMATURE':
                        normalize_cutscene_coordinates(imported, imported_objects)
            for imported in bpy.data.objects:
                if imported.name not in existing_objects:
                    imported['_setup_wizard_model_id'] = model_id

        for object in bpy.data.objects:
            if object.type == "MESH" and not object.data.uv_layers.get("UV1"):
                object.data.uv_layers.new(name="UV1")
        # Quick-fix, just want to shove this in here for now...
        # Hide EffectMesh (gets deleted later on) and EyeStar
        for object in bpy.data.objects:
            if "EffectMesh" in object.name or "EyeStar" in object.name or "eyestar" in object.name.lower():
                try:
                    object.hide_set(True)
                except Exception:
                    pass
                object.hide_viewport = True
                object.hide_render = True

        if self.game_type == GameType.HONKAI_IMPACT_3RD.name:
            from setup_wizard.utils.hi3_model_utils import (
                hide_hi3_body_shadow_meshes,
                align_hi3_skeleton_to_body,
                ground_hi3_character_to_floor,
            )
            hi3_imported = [obj for obj in bpy.context.scene.objects
                            if obj.name not in existing_objects]
            hide_hi3_body_shadow_meshes(hi3_imported)
            for imported in hi3_imported:
                if imported.type == 'ARMATURE':
                    align_hi3_skeleton_to_body(imported, hi3_imported)
                    ground_hi3_character_to_floor(imported, hi3_imported)

        if self.game_type == GameType.ARKNIGHTS_ENDFIELD.name:
            handle_ake_post_import(bpy.context, [o for o in bpy.data.objects
                                                  if o.name not in existing_objects])

        # Align eye bones and connect bone chains if imported FBX has offsets
        for obj in bpy.data.objects:
            if obj.type == "ARMATURE":
                if not is_rigging_disabled(bpy.context):
                    connect_armature_bone_chains(obj)
                    align_eye_bones(obj)
                try:
                    from setup_wizard.ui.character_settings_utils import stamp_rig_game
                    stamp_rig_game(obj, self.game_type)
                except Exception:
                    pass

    def fix_zzz_eye_shadow(self, faceobj=None):
        return fix_zzz_eye_shadow(faceobj)

    def reset_pose_location_and_rotation(self):
        armatures = [
            object for object in bpy.data.objects if object.type == "ARMATURE"
        ]
        if not armatures:
            return  # No armature found (e.g. for static meshes, weapons, etc.), skip gracefully
        armature = armatures[0]
        try:
            bpy.context.view_layer.objects.active = armature
            if armature.mode != "OBJECT" and bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set(mode="OBJECT")
            bpy.ops.object.mode_set(mode="POSE")
            bpy.ops.pose.loc_clear()
            bpy.ops.pose.rot_clear()
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception as e:
            print(f"Notice: reset_pose_location_and_rotation skipped ({e})")

    """
        NOTE: This will rename the Color Attributes for ALL meshes
        Currently expecting character setup to be performed in a fresh (new) file
    """

    def rename_mesh_color_attribute_name(self, name):
        meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items()]

        for mesh in meshes:
            if len(mesh.color_attributes) == 1:
                mesh.color_attributes[
                    0
                ].name = (
                    name  # PGR: Named "VertexColors" and may not be the active color
                )
            else:
                if mesh.color_attributes.active_color:
                    mesh.color_attributes.active_color.name = name

    def __find_fbx_file(self, directory):
        for root, folder, files in os.walk(directory):
            if "__MACOSX" in root:
                continue
            for file_name in files:
                if file_name.startswith("._") or file_name.startswith("."):
                    continue
                if pathlib.Path(file_name).suffix.lower() == ".fbx":
                    return os.path.join(root, file_name)


"""
    This Operator should be executed AFTER importing the character model and
    BEFORE importing Genshin materials.
    That way there is no chance of deleting empties used by Festivity's shaders.
"""


class GI_OT_DeleteEmpties(Operator, CustomOperatorProperties):
    """Deletes Empties (except Head Driver's empties)"""

    bl_idname = "genshin.delete_empties"
    bl_label = "Genshin: Delete empties (except Head Driver's empties)"

    def execute(self, context):
        if self.game_type == GameType.ZENLESS_ZONE_ZERO.name:
            global IMPORTED_VIA_WIZARD
            if not IMPORTED_VIA_WIZARD:
                # Clear character model folder file path from cache to force manual folder selection for textures/outlines
                cache = get_cache()
                if CHARACTER_MODEL_FOLDER_FILE_PATH in cache:
                    cache.pop(CHARACTER_MODEL_FOLDER_FILE_PATH, None)
                    from setup_wizard.import_order import write_to_blender_cache

                    write_to_blender_cache(cache)
            else:
                # Reset the session variable
                IMPORTED_VIA_WIZARD = False

            obj = None
            for ob in bpy.data.objects:
                if ob.type == "ARMATURE" and (
                    "avatar" in ob.name.lower() or "npc" in ob.name.lower()
                ):
                    obj = ob
                    break
            if not obj:
                armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
                if armatures:
                    obj = armatures[0]
            if not obj:
                obj = bpy.data.objects.get("Armature")

            if obj:
                if not is_rigging_disabled(context):
                    from setup_wizard.character_rig_setup.character_riggers import _is_bangboo_character
                    from setup_wizard.character_rig_setup.bangboo_rig import preserve_face_markers
                    if _is_bangboo_character(context, obj):
                        preserve_face_markers(obj)

                for object in bpy.data.objects:
                    if object.type == "MESH" and not object.data.uv_layers.get("UV1"):
                        object.data.uv_layers.new(name="UV1")

                char_meshes = [
                    m for m in bpy.data.objects
                    if m.type == "MESH" and (
                        m.parent == obj
                        or any(mod.type == "ARMATURE" and mod.object == obj for mod in m.modifiers)
                    )
                ]
                if not char_meshes:
                    char_meshes = [m for m in bpy.data.objects if m.type == "MESH"]
                hide_fx_meshes = any(
                    not any(k in m.name.lower() for k in ("effectmesh", "eyestar", "hairshadow", "fx"))
                    for m in char_meshes
                )
                for object in bpy.data.objects:
                    if object.type == "MESH" and (
                        "EffectMesh" in object.name
                        or "EyeStar" in object.name
                        or "hairshadow" in object.name.lower()
                        or (hide_fx_meshes and "fx" in object.name.lower())
                    ):
                        try:
                            bpy.data.objects[object.name].hide_set(True)
                        except:
                            bpy.data.objects[object.name].hide_viewport = True
                        bpy.data.objects[object.name].hide_render = True

        scene = bpy.context.scene
        empties_to_not_delete = [
            "Head Forward",
            "Head Up",
            "Light Direction",
            "Main Light Direction",
            "Face Light Direction",
            "Head Driver",
            "Head Origin",
        ]
        for object in scene.objects:
            if object.type == "EMPTY":
                if self.game_type == GameType.SILVER_PALACE.name:
                    # UEFormat creates sockets under the imported character.
                    rig = context.active_object
                    parent = object.parent
                    while parent and parent != rig:
                        parent = parent.parent
                    if not rig or rig.type != "ARMATURE" or parent != rig:
                        continue
                if getattr(object, 'mmd_type', 'NONE') != 'NONE':
                    continue
                if object.get("_sp_character") or object.get("_sp_helper"):
                    continue
                should_delete = True
                for name_to_keep in empties_to_not_delete:
                    if object.name.startswith(name_to_keep):
                        should_delete = False
                        break
                if should_delete:
                    # If this empty is a root scaling node (e.g. FBX unit scaling 0.01) whose children
                    # already have coordinate data in meters, resetting the empty's scale to 1.0 prevents
                    # shrinking the character down to 1 cm.
                    if any(abs(s - 0.01) < 0.005 for s in object.scale):
                        already_in_meters = False
                        for child in object.children:
                            if child.type == "ARMATURE" and child.data and child.data.bones:
                                max_b = max((max(abs(c) for c in b.head_local) for b in child.data.bones), default=0.0)
                                if 0.2 < max_b < 10.0:
                                    already_in_meters = True
                                    break
                            elif child.type == "MESH" and child.data and child.data.vertices:
                                max_v = max((abs(v.co.z) for v in child.data.vertices[:min(100, len(child.data.vertices))]), default=0.0)
                                if 0.2 < max_v < 10.0:
                                    already_in_meters = True
                                    break
                        if already_in_meters:
                            object.scale = (1.0, 1.0, 1.0)
                            bpy.context.view_layer.update()

                    # Unparent any children of this empty, keeping their world transforms
                    for child in object.children:
                        matrix_world = child.matrix_world.copy()
                        child.parent = None
                        child.matrix_world = matrix_world
                    bpy.data.objects.remove(object)

        self.report({"INFO"}, "Deleted Empties")
        if self.next_step_idx:
            NextStepInvoker().invoke(
                self.next_step_idx,
                self.invoker_type,
                high_level_step_name=self.high_level_step_name,
                game_type=self.game_type,
            )
        return {"FINISHED"}


class GI_OT_ClearPose(Operator, CustomOperatorProperties):
    """Clears pose transforms (location, rotation, scale) for all bones in the armature"""

    bl_idname = "genshin.clear_pose"
    bl_label = "Clear Pose"

    def execute(self, context):
        armature = context.active_object
        if not armature or armature.type != "ARMATURE":
            armatures = [o for o in context.selected_objects if o.type == "ARMATURE"]
            if not armatures:
                armatures = [
                    o for o in context.scene.objects
                    if o.type == "ARMATURE" and not any(ign in o.name.lower() for ign in ["eyerig", "facerig", "lighting", "metarig"])
                ]
            if armatures:
                armature = armatures[0]

        if not armature or armature.type != "ARMATURE":
            self.report({"ERROR"}, "Please select a character armature first.")
            return {"CANCELLED"}

        clear_armature_pose(armature)
        self.report({"INFO"}, f"Successfully cleared pose for '{armature.name}'.")
        return {"FINISHED"}


class GI_OT_ReorientBones(Operator, CustomOperatorProperties):
    """Reorients armature bones toward children and recalculates roll along global +Y axis"""

    bl_idname = "genshin.reorient_bones"
    bl_label = "Fix Orientation"

    def execute(self, context):
        armature = context.active_object
        if not armature or armature.type != "ARMATURE":
            armatures = [o for o in context.selected_objects if o.type == "ARMATURE"]
            if not armatures:
                armatures = [
                    o for o in context.scene.objects
                    if o.type == "ARMATURE" and not any(ign in o.name.lower() for ign in ["eyerig", "facerig", "lighting", "metarig"])
                ]
            if armatures:
                armature = armatures[0]

        if not armature or armature.type != "ARMATURE":
            self.report({"ERROR"}, "Please select a character armature first.")
            return {"CANCELLED"}

        game_type = self.game_type
        if not game_type and hasattr(context.scene, "game_type_dropdown"):
            game_type = context.scene.game_type_dropdown
        if not game_type:
            game_type = GameType.GENSHIN_IMPACT.name

        if game_type == GameType.GENSHIN_IMPACT.name:
            clear_armature_pose(armature)

        reorient_armature_bones(armature)
        self.report({"INFO"}, f"Successfully fixed bone orientation for '{armature.name}'.")
        return {"FINISHED"}


register, unregister = bpy.utils.register_classes_factory(
    [
        GI_OT_GenshinImportModel,
        GI_OT_DeleteEmpties,
        GI_OT_ClearPose,
        GI_OT_ReorientBones,
        GI_OT_SetUpCharacter,
        HSR_OT_SetUpCharacter,
        ZZZ_OT_SetUpCharacter,
        NTE_OT_SetUpCharacter,
        WW_OT_SetUpCharacter,
        AKE_OT_SetUpCharacter,
        PGR_OT_SetUpCharacter,
        HI3_OT_SetUpCharacter,
        HNA_OT_SetUpCharacter,
    ]
)
