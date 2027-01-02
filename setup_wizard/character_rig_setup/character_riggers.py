# Author: michael-gh1

import re
import bpy
import os

from setup_wizard.domain.shader_material_names import ShaderMaterialNames, V2_FestivityGenshinImpactMaterialNames, V3_BonnyFestivityGenshinImpactMaterialNames, V4_PrimoToonGenshinImpactMaterialNames
from setup_wizard.domain.shader_identifier_service import GenshinImpactShaders, ShaderIdentifierService, ShaderIdentifierServiceFactory
from setup_wizard.character_rig_setup.lighting_panel_setup import LightingPanel, LightingPanelFileNames, LightingPanelFileNamesFactory
from setup_wizard.character_rig_setup.rig_script import rig_character
from setup_wizard.character_rig_setup.npc_rig_script import rig_character as rig_npc
from setup_wizard.character_rig_setup.hsr_rig_script import rig_character as hsr_rig_character
from setup_wizard.character_rig_setup.pgr_rig_script import rig_character as pgr_rig_character
from setup_wizard.character_rig_setup.hi3_rig_script import rig_character as hi3_rig_character
from setup_wizard.character_rig_setup.hna_rig_script import rig_character as hna_rig_character
from setup_wizard.character_rig_setup.zzz_rig_script import rig_character as zzz_rig_character
from setup_wizard.character_rig_setup.nte_rig_script import rig_character as nte_rig_character
from setup_wizard.character_rig_setup.wuwa_rig_script import rig_wuthering_waves_character
from setup_wizard.character_rig_setup.ake_rig_script import rig_character as ake_rig_character
from setup_wizard.character_rig_setup.zzz_face_rig import zzz_face_rig_main


from abc import ABC, abstractmethod
from bpy.types import Armature, Operator, Context

from setup_wizard.domain.game_types import GameType
from setup_wizard.import_order import GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH, NextStepInvoker, cache_using_cache_key, \
    get_cache

from setup_wizard.character_rig_setup.character_rigger_props import CharacterRiggerPropertyGroup
from setup_wizard.materials.texture_import_setup.texture_node_names import TextureNodeNames, V1_GenshinImpactTextureNodeNames, V2_GenshinImpactTextureNodeNames, V3_GenshinImpactTextureNodeNames, V4_GenshinImpactTextureNodeNames
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property

class CharacterRiggerFactory:
    def create(game_type: GameType, blender_operator: Operator, context: Context):
        shader_identifier_service: ShaderIdentifierService = ShaderIdentifierServiceFactory.create(game_type)
        shader = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)
        if game_type == GameType.GENSHIN_IMPACT.name:
            if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER:
                material_names = V2_FestivityGenshinImpactMaterialNames
                texture_node_names = V1_GenshinImpactTextureNodeNames
            elif shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER:
                material_names = V2_FestivityGenshinImpactMaterialNames
                texture_node_names = V2_GenshinImpactTextureNodeNames
            elif shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                material_names = V3_BonnyFestivityGenshinImpactMaterialNames
                texture_node_names = V3_GenshinImpactTextureNodeNames
            else:
                material_names = V4_PrimoToonGenshinImpactMaterialNames
                texture_node_names = V4_GenshinImpactTextureNodeNames
            return GenshinImpactCharacterRigger(blender_operator, context, material_names, texture_node_names, shader)
        elif game_type == GameType.HONKAI_STAR_RAIL.name:
            return HonkaiStarRailCharacterRigger(blender_operator, context)
        elif game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            return PunishingGrayRavenCharacterRigger(blender_operator, context)
        elif game_type == GameType.ZENLESS_ZONE_ZERO.name:
            return ZenlessZoneZeroCharacterRigger(blender_operator, context)
        elif game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            return NevernessToEvernessCharacterRigger(blender_operator, context)
        elif game_type == GameType.WUTHERING_WAVES.name:
            return WutheringWavesCharacterRigger(blender_operator, context)
        elif game_type == GameType.ARKNIGHTS_ENDFIELD.name:
            return ArknightsEndfieldCharacterRigger(blender_operator, context)
        elif game_type == GameType.HONKAI_IMPACT_3RD.name:
            return HonkaiImpact3rdCharacterRigger(blender_operator, context)
        elif game_type == GameType.HONKAI_NEXUS_ANIMA.name:
            return HonkaiNexusAnimaCharacterRigger(blender_operator, context)
        elif game_type == GameType.SILVER_PALACE.name:
            return SilverPalaceCharacterRigger(blender_operator, context)
        else:
            raise Exception(f'Unexpected input GameType "{game_type}" for CharacterRiggerFactory')



class CharacterRigger(ABC):
    def __init__(self):
        pass

    @abstractmethod
    def rig_character(self):
        raise NotImplementedError


def _get_character_armature(context):
    selected_armatures = [
        obj for obj in context.selected_objects
        if obj.type == 'ARMATURE' and not obj.data.get("rig_id") and not obj.name.endswith("Rig")
        and not any(ign in obj.name.lower() for ign in ['eyerig', 'facerig', 'lighting', 'metarig', 'wgt'])
    ]
    if selected_armatures:
        return selected_armatures[0]

    view_layer_objs = getattr(context.view_layer, 'objects', context.scene.objects)
    view_armatures = [obj for obj in view_layer_objs if obj.type == 'ARMATURE']

    for obj in view_armatures:
        if any(ign in obj.name.lower() for ign in ['eyerig', 'facerig', 'lighting', 'metarig', 'wgt']):
            continue
        if obj.data.get("rig_id") or obj.name.endswith("Rig"):
            continue
        return obj

    for obj in view_armatures:
        if not any(ign in obj.name.lower() for ign in ['eyerig', 'facerig', 'lighting', 'metarig', 'wgt']):
            return obj

    return view_armatures[0] if view_armatures else None


def _is_bangboo_character(context, armature):
    """Detect Bangboo names on the imported file or this character's objects."""
    # Agents can carry Bangboo accessories (Nicole's Low/HighBangboo meshes).
    # Those names must never override an agent's humanoid skeleton.
    if ('DEF-spine.006' in armature.data.bones or any(
        b.name.startswith('Bip') and b.name.endswith(' Pelvis')
        for b in armature.data.bones
    )):
        return False
    names = [armature.name, armature.data.name]
    character_objects = [armature]
    for obj in context.scene.objects:
        if obj.type != 'MESH':
            continue
        if obj.parent == armature or any(
            mod.type == 'ARMATURE' and mod.object == armature
            for mod in obj.modifiers
        ):
            character_objects.append(obj)
            names.append(obj.name)
            names.append(obj.data.name)
    for obj in character_objects:
        names.extend(coll.name for coll in obj.users_collection)
    if any('bangboo' in name.lower() for name in names):
        return True
    fbx_path = context.scene.get('setup_wizard_imported_fbx_path', '')
    # Accept both separator styles, including saved scenes opened on another OS.
    fbx_name = fbx_path.replace('\\', '/').rsplit('/', 1)[-1]
    return 'bangboo' in fbx_name.lower()


def _merge_bangboo_lighting_panel(context, rig):
    """Attach the existing shader lighting panel to the smaller Bangboo rig."""
    from mathutils import Matrix, Vector

    panel = bpy.data.objects.get('Lighting Panel')
    if panel is None or panel.type != 'ARMATURE':
        return
    panel_bone = panel.data.bones.get('Lighting Panel')
    if panel_bone is None:
        return
    unit = rig.data['bangboo_widget_unit']
    head = panel.matrix_world @ panel_bone.head_local
    points = [panel.matrix_world @ point for bone in panel.data.bones
              for point in (bone.head_local, bone.tail_local)]
    height = max(p.z for p in points) - min(p.z for p in points)
    scale = unit * 0.65 / max(height, 1e-4)
    target = rig.matrix_world @ Vector((-unit * 0.95, 0.0, unit * 0.35))
    transform = (Matrix.Translation(target) @ Matrix.Scale(scale, 4)
                 @ Matrix.Translation(-head))
    # Joining bakes the armature's scale into its rest bones, but does not
    # rescale bone-parented helpers or local constraint distances. Preserve
    # the entire panel, including the wheel/picker coordinates used by GN.
    helpers = {obj: transform @ obj.matrix_world for obj in bpy.data.objects
               if obj.parent == panel}
    locations = {pb.name: pb.location.copy() * scale for pb in panel.pose.bones}
    limits = []
    for pb in panel.pose.bones:
        for con in pb.constraints:
            if con.type == 'LIMIT_DISTANCE':
                limits.append((pb.name, con.name, {'distance': con.distance * scale}))
            elif con.type == 'LIMIT_LOCATION' and con.owner_space == 'LOCAL':
                limits.append((pb.name, con.name,
                               {key: getattr(con, key) * scale for key in
                                ('min_x', 'max_x', 'min_y', 'max_y', 'min_z', 'max_z')}))
    panel.matrix_world = transform @ panel.matrix_world
    lighting_names = [bone.name for bone in panel.data.bones]
    # The shader's panel starts in an excluded widget collection. Link the
    # armature to the visible rig collection before selecting and joining it.
    rig_collection = rig.users_collection[0]
    if panel.name not in rig_collection.objects:
        rig_collection.objects.link(panel)
    context.view_layer.update()
    panel.hide_viewport = False
    panel.hide_set(False)
    bpy.ops.object.select_all(action='DESELECT')
    panel.select_set(True)
    rig.select_set(True)
    context.view_layer.objects.active = rig
    bpy.ops.object.join()
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = rig.data.edit_bones
    root = edit_bones['Lighting Panel']
    root.use_connect = False
    root.parent = edit_bones['DEF-spine.006']
    bpy.ops.object.mode_set(mode='OBJECT')
    for name, location in locations.items():
        rig.pose.bones[name].location = location
    for name, constraint, values in limits:
        con = rig.pose.bones[name].constraints[constraint]
        for key, value in values.items():
            setattr(con, key, value)
    context.view_layer.update()
    for obj, matrix in helpers.items():
        obj.matrix_world = matrix
    context.view_layer.update()
    lighting = rig.data.collections.get('Lighting') or rig.data.collections.new('Lighting')
    for name in lighting_names:
        bone = rig.data.bones[name]
        lighting.assign(bone)
        for collection in list(bone.collections):
            if collection != lighting:
                collection.unassign(bone)
    lighting.is_visible = True


class GenshinImpactCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context, material_names, texture_node_names, shader):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH
        self.material_names: ShaderMaterialNames = material_names
        self.texture_node_names: TextureNodeNames = texture_node_names
        self.lighting_panel_file_names: LightingPanelFileNames = LightingPanelFileNamesFactory.create(shader)

    def rig_character(self):
        fbx_path = self.context.scene.get("setup_wizard_imported_fbx_path", "")
        fbx_name = os.path.basename(fbx_path) if fbx_path else ""
        if fbx_name and not fbx_name.startswith("Avatar_") and (fbx_name.startswith(("Equip_", "EquipSkin_")) or "equip" in fbx_name.lower()):
            self.blender_operator.report({'INFO'}, 'Rigging skipped for weapon / equipment (Equip_ / EquipSkin_ detected).')
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        if getattr(character_rigger_props, "disable_rigging", False):
            self.blender_operator.report({'INFO'}, 'Rigging skipped. Disable Rigging is enabled.')
            return

        cache_enabled = self.context.window_manager.cache_enabled
        filepath = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path) or self.blender_operator.filepath

        if not filepath:
            filepath = self.lighting_panel_file_names.ROOT_SHAPE_FILEPATH

        light_vectors_modifiers = [modifier for obj in bpy.data.objects.values() if 
                                   obj.type == 'MESH' for modifier in obj.modifiers if 
                                   'Light Vectors' in modifier.name]

        armature: Armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        hand_bones = [bone for bone in armature.pose.bones.values() if 'Hand' in bone.name]
        number_of_hand_bone_children = max([len(hand_bone.children) for hand_bone in hand_bones]) if hand_bones else 0
        is_player_hand = number_of_hand_bone_children >= 5
        avatar_in_texture_name = self.__get_body_diffuse_texture_name().startswith('Avatar')
        has_spine2 = 'Bip001 Spine2' in armature.data.bones
        is_playable_character = has_spine2 and (avatar_in_texture_name or is_player_hand)

        # Lighting Panel is an Armature, so it's important this goes after the armature variable initialization above
        # Genshin Shader >= v3.4
        if character_rigger_props.set_up_lighting_panel and not getattr(self.blender_operator, "skip_lighting_panel", False):
            for modifier in light_vectors_modifiers:
                LightingPanel(self.lighting_panel_file_names.LIGHTING_PANEL_FILEPATH).set_up_lighting_panel(modifier)

        # Important that the Armature is selected before performing rigging operations
        # Ensure we are in OBJECT mode before manipulating selection (Blender 5.0 compatibility)
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except RuntimeError:
            pass
        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        meshes_joined = not (bpy.data.objects.get('Body') and bpy.data.objects.get('Face'))
        from setup_wizard.import_order import get_active_character_directory
        # Shader replacement may remove every original material name. Resolve
        # Paimon from the imported character, not other characters' materials.
        is_paimon = any('paimon' in str(value).casefold() for value in (
            fbx_path, armature.name, get_active_character_directory(),
            self.__get_body_diffuse_texture_name(),
        ))
        if is_paimon:
            rig_npc(
                filepath,
                not character_rigger_props.allow_arm_ik_stretch,
                not character_rigger_props.allow_leg_ik_stretch,
                character_rigger_props.use_arm_ik_poles,
                character_rigger_props.use_leg_ik_poles,
                character_rigger_props.add_children_of_constraints,
                character_rigger_props.use_head_tracker,
            )
        elif not is_playable_character:
            if 'Bip001 Head' not in armature.data.bones and 'Bip001 Pelvis' not in armature.data.bones:
                from setup_wizard.character_rig_setup.custom_npc_rig import rig_custom_npc
                rig_custom_npc(
                    armature,
                    disallow_arm_ik_stretch=not character_rigger_props.allow_arm_ik_stretch,
                    use_arm_ik_poles=character_rigger_props.use_arm_ik_poles,
                )
            else:
                rig_npc(
                    filepath,
                    not character_rigger_props.allow_arm_ik_stretch,
                    not character_rigger_props.allow_leg_ik_stretch,
                    character_rigger_props.use_arm_ik_poles,
                    character_rigger_props.use_leg_ik_poles,
                    character_rigger_props.add_children_of_constraints,
                    character_rigger_props.use_head_tracker,
                )                                 
        else:
            rig_character(
                filepath,
                self.lighting_panel_file_names.VERSION,
                not character_rigger_props.allow_arm_ik_stretch,
                not character_rigger_props.allow_leg_ik_stretch,
                character_rigger_props.use_arm_ik_poles,
                character_rigger_props.use_leg_ik_poles,
                character_rigger_props.add_children_of_constraints,
                character_rigger_props.use_head_tracker,
                meshes_joined=meshes_joined
            )

        # Refresh Light Vectors modifiers since empties are renamed/appended during rigging
        def refresh_light_vectors_modifiers():
            char_name = armature.name.replace("Rig", "")
            for obj in bpy.data.objects:
                if obj.type == 'MESH':
                    o_lower = obj.name.lower()
                    if "lightpanelwgt" in o_lower or "lightpanelselector" in o_lower or "wgtplane" in o_lower or "selectorwgt" in o_lower:
                        continue
                    for modifier in obj.modifiers:
                        if modifier.type == 'NODES' and modifier.node_group and 'Light Vectors' in modifier.node_group.name:
                            def assign_empty(socket, empty_name):
                                empty_obj = bpy.data.objects.get(f"{empty_name}_{char_name}") or bpy.data.objects.get(empty_name)
                                if empty_obj:
                                    set_modifier_property(modifier, socket, empty_obj)

                            assign_empty('Input_3', 'Light Direction')
                            if not get_modifier_property(modifier, 'Input_3'):
                                assign_empty('Input_3', 'Main Light Direction')
                            assign_empty('Input_4', 'Head Origin')
                            assign_empty('Input_5', 'Head Forward')
                            assign_empty('Input_6', 'Head Up')

        refresh_light_vectors_modifiers()

        # Ensure all 3 root bones (root, root.001, root.002) and plate-settings are in Root collection and visible
        target_rig = (
            bpy.data.objects.get(f"{armature.name}Rig")
            or bpy.data.objects.get(f"{armature.name.replace('Rig', '')}Rig")
            or next((o for o in bpy.data.objects if o.type == 'ARMATURE' and o.name.endswith("Rig")), None)
            or _get_character_armature(self.context)
        )
        from setup_wizard.character_rig_setup.genshin_wrist_twist import setup_wrist_twist
        setup_wrist_twist(target_rig)
        from setup_wizard.utils.mmd_model_adapter import bind_pmx_face_morphs
        bind_pmx_face_morphs(self.context, target_rig)

        if target_rig and hasattr(target_rig.data, "collections"):
            colls = target_rig.data.collections
            root_coll = colls.get("Root") or colls.new("Root")
            other_coll = colls.get("Other")
            face_coll = colls.get("Face")
            for r_name in ["root", "root.001", "root.002", "plate-settings"]:
                rb = target_rig.data.bones.get(r_name)
                if rb:
                    root_coll.assign(rb)
                    if "Offsets" in colls:
                        colls["Offsets"].unassign(rb)
                    if other_coll:
                        other_coll.unassign(rb)
                    if r_name == "plate-settings" and face_coll:
                        face_coll.unassign(rb)
            root_coll.is_visible = True

        # Ensure Eye-WinkA-Control is set
        try:
            if target_rig and hasattr(target_rig, "pose") and target_rig.pose:
                pb_wink_a = target_rig.pose.bones.get("Eye-WinkA-Control")
                if pb_wink_a:
                    pb_wink_a.location.x = 0.3
        except Exception as e_post:
            print(f"[GI RIGGER] Post-rig setup notice: {e_post}")


        # Clean up dangling constraints targeting non-existent bones (e.g. palm.L, palm.R)
        if target_rig and getattr(target_rig, "pose", None):
            for pb in target_rig.pose.bones:
                for c in list(pb.constraints):
                    subtarget = getattr(c, "subtarget", None)
                    target_obj = getattr(c, "target", None)
                    if subtarget:
                        if target_obj == target_rig or target_obj is None:
                            if subtarget not in target_rig.data.bones:
                                pb.constraints.remove(c)

        # Sync gi_lighting_control_type and gi_light_mode tags with armature and scene
        if target_rig:
            if character_rigger_props.set_up_lighting_panel and not getattr(self.blender_operator, "skip_lighting_panel", False):
                target_rig["gi_lighting_control_type"] = "PANEL"
                target_rig["gi_light_mode"] = "0"
                self.context.scene.gi_lighting_control_type = "PANEL"
                self.context.scene.gi_light_mode = "0"
            else:
                target_rig["gi_lighting_control_type"] = "THIS_PANEL"
                target_rig["gi_light_mode"] = "0"
                self.context.scene.gi_lighting_control_type = "THIS_PANEL"
                self.context.scene.gi_light_mode = "0"

        if getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False):
            from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics, find_target_armature
            target_rig = find_target_armature(self.context, armature)
            apply_hair_and_clothes_physics(target_rig, self.context)

        cache_enabled = self.context.window_manager.cache_enabled
        if cache_enabled and filepath:
            cache_using_cache_key(get_cache(cache_enabled), self.rigify_bone_shapes_file_path, filepath)

        self.blender_operator.report({'INFO'}, 'Successfully rigged character')

    def __get_body_diffuse_texture_name(self):
        body_material = self.__get_body_material()
        if not body_material:
            return ''

        body_diffuse_node = self.__get_body_diffuse_node(body_material, self.texture_node_names)
        body_diffuse_texture = self.__get_body_diffuse_texture(body_material, body_diffuse_node)
        return body_diffuse_texture.name if body_diffuse_texture else ''

    def __get_body_material(self):
        pattern = fr"^{self.material_names.MATERIAL_PREFIX_AFTER_RENAME}.*Body$"
        for material in bpy.data.materials.values():
            if re.match(pattern, material.name):
                return material

    def __get_body_diffuse_node(self, material, texture_node_names):
        body_diffuse_node_names = [
            texture_node_names.BODY_DIFFUSE_UV0,  # Genshin
            texture_node_names.MAIN_DIFFUSE,  # Genshin >= v4.0
        ]

        for node_name in body_diffuse_node_names:
            if material and material.node_tree.nodes.get(node_name):
                return material.node_tree.nodes.get(node_name)

    def __get_body_diffuse_texture(self, body_material, body_diffuse_node):
        return body_material.node_tree.nodes.get(body_diffuse_node.name).image


class HonkaiStarRailCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path)
        op_path = getattr(self.blender_operator, 'filepath', '')
        filepath = cached or (op_path if op_path and op_path.lower().endswith('.blend') else '')

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        # Ensure multi-branch duplicated armature (e.g. Stelle) is unified before rigging
        try:
            from setup_wizard.character_rig_setup.armature_unification import unify_multi_branch_armature
            unify_multi_branch_armature(armature)
        except Exception as e:
            print(f"[HSR RIGGER] Armature unification notice: {e}")

        # Ensure transformations are applied so rigify and facerig coordinate systems match
        if any(abs(r) > 1e-4 for r in armature.rotation_euler) or any(abs(s - 1.0) > 1e-4 for s in armature.scale):
            try:
                bpy.ops.genshin.fix_transformations(game_type=GameType.HONKAI_STAR_RAIL.name)
            except Exception:
                pass

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        meshes_joined = not (bpy.data.objects.get('Body') and bpy.data.objects.get('Face'))

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        hsr_rig_character(
            filepath,
            not character_rigger_props.allow_arm_ik_stretch,
            not character_rigger_props.allow_leg_ik_stretch,
            character_rigger_props.use_arm_ik_poles,
            character_rigger_props.use_leg_ik_poles,
            character_rigger_props.add_children_of_constraints,
            character_rigger_props.use_head_tracker,
            meshes_joined=meshes_joined
        )

        target_rig = (
            bpy.data.objects.get(f"{armature.name}Rig")
            or bpy.data.objects.get("ArmatureRig")
            or next((o for o in bpy.data.objects if o.type == 'ARMATURE' and "Rig" in o.name), None)
            or bpy.context.active_object
        )

        try:
            from setup_wizard.character_rig_setup.hsr_face_rig import hsr_face_rig_main
            hsr_face_rig_main()
            print("[HSR RIG] 2D Face slider controls built successfully.")
        except Exception as e:
            print(f"[HSR RIG Warning] HSR face rig skipped: {e}")

        def fuse_isaac_face_rig(body_rig):
            import os
            blend_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'isaacfacerig.blend')
            if not os.path.exists(blend_path):
                print(f"[FACE RIG] File not found: {blend_path}")
                return

            body_head_bone_name = None
            for candidate in ["DEF-spine.006", "head", "Head", "Head_M"]:
                if candidate in body_rig.data.bones:
                    body_head_bone_name = candidate
                    break
            if not body_head_bone_name:
                for b in body_rig.data.bones.keys():
                    if "head" in b.lower() or "spine.006" in b.lower():
                        body_head_bone_name = b
                        break

            if not body_head_bone_name:
                print("[FACE RIG] Error: Could not find head bone on body rig.")
                return

            # 1. Clean up dumb FBX facial deformation bones from body_rig so they don't collide
            # with the fully-rigged bones from isaac FaceRig (avoiding .001 suffixes)
            dumb_face_bones = set()
            if "joint_face" in body_rig.data.bones:
                def _collect_descendants(b):
                    dumb_face_bones.add(b.name)
                    for ch in b.children:
                        _collect_descendants(ch)
                _collect_descendants(body_rig.data.bones["joint_face"])

            # Clean up raw FBX/rigify eye bones as well
            eye_bone_candidates = [
                "eye_L", "eye_R", "eyeEnd_L", "eyeEnd_R", "eyeEnd_01_L", "eyeEnd_01_R",
                "eye.L", "eye.R", "DEF-eye.L", "DEF-eye.R", "ORG-eye.L", "ORG-eye.R",
                "eyetrack", "eyetrack_L", "eyetrack_R", "EyeTrack", "EyeTrack_L", "EyeTrack_R",
                "+EyeBone R A01.001", "+EyeBone L A01.001", "+EyeBone L A01", "+EyeBone R A01",
                "+EyeBoneA02.L", "+EyeBoneA02.R"
            ]
            for eb_name in eye_bone_candidates:
                if eb_name in body_rig.data.bones:
                    dumb_face_bones.add(eb_name)

            if dumb_face_bones:
                orig_active = self.context.view_layer.objects.active
                self.context.view_layer.objects.active = body_rig
                bpy.ops.object.mode_set(mode='EDIT')
                for bname in dumb_face_bones:
                    eb = body_rig.data.edit_bones.get(bname)
                    if eb:
                        body_rig.data.edit_bones.remove(eb)
                bpy.ops.object.mode_set(mode='OBJECT')
                if orig_active:
                    self.context.view_layer.objects.active = orig_active
                print(f"[FACE RIG] Cleared {len(dumb_face_bones)} unrigged FBX face bones from body rig to allow Isaac FaceRig binding.")

            # 2. Append isaac FaceRig from isaacfacerig.blend
            objects_before = set(bpy.data.objects)
            facerig_obj = None
            appended_coll = None

            try:
                with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
                    if data_from.collections:
                        first_coll_name = data_from.collections[0]
                        data_to.collections = [first_coll_name]
                        print(f"[FACE RIG] Detected collection in blend: '{first_coll_name}'")

                for collection in data_to.collections:
                    if collection:
                        appended_coll = collection
                        if collection.name not in self.context.scene.collection.children:
                            self.context.scene.collection.children.link(collection)
            except Exception as err:
                print(f"[FACE RIG] Library load error: {err}")

            new_objects = set(bpy.data.objects) - objects_before
            for obj in new_objects:
                if obj.type == 'ARMATURE':
                    facerig_obj = obj
                    break

            if not facerig_obj:
                facerig_obj = bpy.data.objects.get("isaac FaceRig")
                if not facerig_obj:
                    for obj in bpy.data.objects:
                        if obj.type == 'ARMATURE' and any(k in obj.name.lower() for k in ['facerig', 'isaac']):
                            facerig_obj = obj
                            break

            if not facerig_obj:
                print("[FACE RIG] Error: Could not find 'isaac FaceRig' object.")
                return

            print(f"[FACE RIG] Successfully imported FaceRig armature: '{facerig_obj.name}'")

            # Isaac FaceRig carries 650+ junk body drivers from an old character rig
            # which clobber Head Follow, Neck Follow, etc. when joined. Clear them:
            facerig_obj.animation_data_clear()

            # Move facerig_obj to character collection and widget planes to WGTS collection
            target_armature_coll = body_rig.users_collection[0] if body_rig.users_collection else self.context.scene.collection
            if facerig_obj.name not in target_armature_coll.objects:
                target_armature_coll.objects.link(facerig_obj)

            try:
                _char_tag = body_rig.get("gacha_character")
            except Exception:
                _char_tag = None
            _char_name = _char_tag or target_armature_coll.name or body_rig.name.replace("Rig", "")
            try:
                from setup_wizard.character_rig_setup.wgts_isolation import get_or_create_char_wgts
                wgt_coll = get_or_create_char_wgts(target_armature_coll, _char_name)
            except Exception:
                wgt_coll = bpy.data.collections.get(f"WGTS_{_char_name}")
                if wgt_coll is None:
                    wgt_coll = bpy.data.collections.get("WGTS") or bpy.data.collections.new(f"WGTS_{_char_name}")
                    try:
                        if wgt_coll.name not in target_armature_coll.children:
                            target_armature_coll.children.link(wgt_coll)
                    except Exception:
                        pass

            plane_objs = [obj for obj in new_objects if obj != facerig_obj]
            if appended_coll:
                plane_objs.extend([obj for obj in appended_coll.objects if obj != facerig_obj and obj not in plane_objs])

            for p_obj in plane_objs:
                if p_obj.name not in wgt_coll.objects:
                    wgt_coll.objects.link(p_obj)
                for coll in list(p_obj.users_collection):
                    if coll != wgt_coll:
                        coll.objects.unlink(p_obj)

            if appended_coll:
                try:
                    for parent_coll in bpy.data.collections:
                        if appended_coll.name in parent_coll.children:
                            parent_coll.children.unlink(appended_coll)
                    if appended_coll.name in self.context.scene.collection.children:
                        self.context.scene.collection.children.unlink(appended_coll)
                    bpy.data.collections.remove(appended_coll, do_unlink=True)
                except Exception:
                    pass

            # 3. Align FaceRig world matrix with body head bone
            facerig_head_bone_name = "DEF-spine.006" if "DEF-spine.006" in facerig_obj.data.bones else facerig_obj.data.bones[0].name
            try:
                body_head_matrix_world = body_rig.matrix_world @ body_rig.pose.bones[body_head_bone_name].matrix
                facerig_head_matrix_local = facerig_obj.pose.bones[facerig_head_bone_name].matrix
                facerig_obj.matrix_world = body_head_matrix_world @ facerig_head_matrix_local.inverted()
            except Exception as e:
                print(f"[FACE RIG] Matrix alignment warning: {e}")

            self.context.view_layer.update()

            # In facerig_obj Edit Mode, remove DEF-spine.006 so it doesn't collide with body_rig's DEF-spine.006
            self.context.view_layer.objects.active = facerig_obj
            bpy.ops.object.mode_set(mode='EDIT')
            eb_def_spine = facerig_obj.data.edit_bones.get(facerig_head_bone_name)
            if eb_def_spine:
                facerig_obj.data.edit_bones.remove(eb_def_spine)
            bpy.ops.object.mode_set(mode='OBJECT')

            # 4. Join FaceRig into body_rig
            bpy.ops.object.select_all(action='DESELECT')
            facerig_obj.select_set(True)
            body_rig.select_set(True)
            self.context.view_layer.objects.active = body_rig
            bpy.ops.object.join()
            print(f"[FACE RIG] Successfully fused FaceRig into '{body_rig.name}'")

            # 5. Parent facial root bones to body head bone in Edit Mode
            self.context.view_layer.objects.active = body_rig
            bpy.ops.object.mode_set(mode='EDIT')
            head_eb = body_rig.data.edit_bones.get(body_head_bone_name)
            if head_eb:
                # Only joint_face needs to be parented to head_eb.
                # Eye-Track-Follow.L/R and Eye-Scale-Control.L/R must NOT have head_eb as parent,
                # as Eye-Track-Follow is controlled by Child Of constraint to Eye-Track-Master
                face_roots = ["joint_face"]
                for bname in face_roots:
                    eb = body_rig.data.edit_bones.get(bname)
                    if eb:
                        eb.parent = head_eb
                        print(f"[FACE RIG] Parented '{bname}' to '{head_eb.name}'")
            bpy.ops.object.mode_set(mode='OBJECT')

            # 5b. Update Child Of constraints on Eye-Track-Follow bones
            # isaacfacerig.blend contains baked inverse_matrix values for a template character (Z=1.45m).
            # When joined to characters of different height (e.g. Ashveil Z=1.69m), the outdated inverse_matrix
            # causes Child Of to push the eye tracking targets and eye scale controls high up into the forehead
            # or sunglasses, causing the eyes to roll up unnaturally.
            self.context.view_layer.update()
            for bname in ["Eye-Track-Follow.L", "Eye-Track-Follow.R"]:
                pb = body_rig.pose.bones.get(bname)
                if pb:
                    c = pb.constraints.get("Child Of")
                    if c:
                        c.target = body_rig
                        if not c.subtarget:
                            c.subtarget = "Eye-Track-Master"
                        if c.subtarget in body_rig.pose.bones:
                            tgt_pbone = body_rig.pose.bones[c.subtarget]
                            c.inverse_matrix = tgt_pbone.matrix.inverted()
                            print(f"[FACE RIG] Updated Child Of inverse_matrix on '{bname}' for '{tgt_pbone.name}'")

            # Ensure all constraints on fused facerig bones point to body_rig
            for pb in body_rig.pose.bones:
                for c in pb.constraints:
                    if hasattr(c, "target") and c.target and c.target != body_rig and "isaac" in c.target.name.lower():
                        c.target = body_rig

            # 5c. Fix Eye-Scale-Control axis alignment via MCH-EyeScale.{side}:
            # eyeEnd_L/R have a rotated rest orientation, so copying Eye-Scale-Control's scale
            # directly in LOCAL space skews X/Y/Z scaling diagonally. Route Copy Scale through
            # a hidden mechanism bone aligned to Eye-Scale-Control.{side}.
            self.context.view_layer.objects.active = body_rig
            bpy.ops.object.mode_set(mode='OBJECT')
            for side in ('L', 'R'):
                pb_end = body_rig.pose.bones.get(f"eyeEnd_{side}")
                if pb_end:
                    for c in list(pb_end.constraints):
                        if c.type == 'COPY_SCALE':
                            pb_end.constraints.remove(c)
            bpy.ops.object.mode_set(mode='EDIT')
            ebs = body_rig.data.edit_bones
            created_mch_sides = []
            for side in ('L', 'R'):
                eb_end = ebs.get(f"eyeEnd_{side}")
                eb_ctrl = ebs.get(f"Eye-Scale-Control.{side}")
                eb_eye = ebs.get(f"eye_{side}")
                if eb_end and eb_ctrl and eb_eye:
                    mch_name = f"MCH-EyeScale.{side}"
                    mch = ebs.get(mch_name) or ebs.new(mch_name)
                    mch.use_deform = False
                    mch.use_connect = False
                    mch.head = eb_end.head.copy()
                    mch.tail = eb_end.head + (eb_ctrl.tail - eb_ctrl.head).normalized() * max(eb_end.length, 0.01)
                    mch.align_roll(eb_ctrl.z_axis)
                    mch.parent = eb_eye
                    eb_end.use_connect = False
                    eb_end.parent = mch
                    created_mch_sides.append(side)
            bpy.ops.object.mode_set(mode='OBJECT')
            other_coll = body_rig.data.collections.get("Other")
            if not other_coll:
                other_coll = body_rig.data.collections.new("Other")
                other_coll.is_visible = False
            for side in created_mch_sides:
                mch_pb = body_rig.pose.bones.get(f"MCH-EyeScale.{side}")
                if mch_pb:
                    mch_pb.bone.collections.clear()
                    other_coll.assign(mch_pb.bone)
                    mch_pb.bone.hide = True
                    for c in list(mch_pb.constraints):
                        mch_pb.constraints.remove(c)
                    con = mch_pb.constraints.new('COPY_SCALE')
                    con.name = f"Copy Scale Eye.{side}"
                    con.target = body_rig
                    con.subtarget = f"Eye-Scale-Control.{side}"
                    con.owner_space = 'LOCAL'
                    con.target_space = 'LOCAL'

            # 5d. Apply JD-inspired Isaac FaceRig enhancements (independent Eye-Scale-Control.L/R
            # gaze tracking + scaling, master Eye-Track-Master iris scale, clamped limits, colors, side rings)
            try:
                from setup_wizard.character_rig_setup.isaac_facerig_enhancements import enhance_isaac_face_rig
                enhance_isaac_face_rig(body_rig, self.context)
            except Exception as enh_err:
                print(f"[FACE RIG] JD enhancements notice: {enh_err}")

            # 6. Ensure all meshes with Armature modifiers point to body_rig
            # and restore eye vertex groups renamed to DEF-eye.L/R before Isaac FaceRig replaced those bones with eye_L/R
            eye_vg_remap = {
                "DEF-eye.L": "eye_L",
                "DEF-eye.R": "eye_R",
                "eye.L": "eye_L",
                "eye.R": "eye_R",
            }
            for obj in bpy.data.objects:
                if obj.type == 'MESH':
                    has_body_arm = False
                    for mod in obj.modifiers:
                        if mod.type == 'ARMATURE':
                            mod.object = body_rig
                            has_body_arm = True
                    if has_body_arm and obj.vertex_groups:
                        for src_name, dst_name in eye_vg_remap.items():
                            if dst_name not in body_rig.data.bones or src_name in body_rig.data.bones:
                                continue
                            vg_src = obj.vertex_groups.get(src_name)
                            if not vg_src:
                                continue
                            vg_dst = obj.vertex_groups.get(dst_name)
                            if vg_dst:
                                for v in obj.data.vertices:
                                    try:
                                        w_src = vg_src.weight(v.index)
                                    except RuntimeError:
                                        continue
                                    try:
                                        w_dst = vg_dst.weight(v.index)
                                    except RuntimeError:
                                        w_dst = 0.0
                                    vg_dst.add([v.index], min(1.0, w_dst + w_src), 'REPLACE')
                                obj.vertex_groups.remove(vg_src)
                            else:
                                vg_src.name = dst_name

            # 7. Setup Eye Correction (Adjust Pupil Distance) on eye_L and eye_R
            has_plate = "plate-settings" in body_rig.pose.bones
            corr_prop_name = None
            if has_plate:
                if "Adjust Pupil Distance" in body_rig.pose.bones["plate-settings"]:
                    corr_prop_name = "Adjust Pupil Distance"
                elif "EyeCorrection" in body_rig.pose.bones["plate-settings"]:
                    corr_prop_name = "EyeCorrection"

            if corr_prop_name:
                # Find eye shape keys across character meshes
                eye_shapekeys_L = []
                eye_shapekeys_R = []

                def is_eye_shapekey(name):
                    low = name.lower()
                    if "basis" in low or "default" in low:
                        return False
                    eye_words = ["eye", "wink", "close", "blink", "pupil", "jito", "wail", "hostility", "tired", "squint"]
                    return any(w in low for w in eye_words)

                def is_left_sk(name):
                    low = name.lower()
                    return low.endswith(("_l", ".l")) or "_l_" in low or "_left" in low or ".left" in low

                def is_right_sk(name):
                    low = name.lower()
                    return low.endswith(("_r", ".r")) or "_r_" in low or "_right" in low or ".right" in low

                for obj in bpy.data.objects:
                    if obj.type == 'MESH' and obj.data and obj.data.shape_keys:
                        has_arm = any((m.type == 'ARMATURE' and m.object == body_rig) for m in obj.modifiers)
                        if has_arm or "face" in obj.name.lower() or "head" in obj.name.lower():
                            for sk in obj.data.shape_keys.key_blocks:
                                if is_eye_shapekey(sk.name):
                                    is_l = is_left_sk(sk.name)
                                    is_r = is_right_sk(sk.name)
                                    if is_l:
                                        eye_shapekeys_L.append((obj, sk.name))
                                    elif is_r:
                                        eye_shapekeys_R.append((obj, sk.name))
                                    else:
                                        eye_shapekeys_L.append((obj, sk.name))
                                        eye_shapekeys_R.append((obj, sk.name))

                for side in ["L", "R"]:
                    b_eye_name = f"eye_{side}"
                    pb_eye = body_rig.pose.bones.get(b_eye_name)
                    if not pb_eye:
                        continue
                    # Enable use_offset on Copy Location constraint so location driver works as offset
                    for c in pb_eye.constraints:
                        if c.type == 'COPY_LOCATION':
                            c.use_offset = True

                    blink_3d_name = f"Eye-Blink-Top.{side}"
                    close_2d_candidates = ["CTRL-Eye_Close", f"CTRL-Eye_Close_{side}", f"CTRL-Eye_Close.{side}", "CTRL-00_Close01_Eye"]
                    close_2d_name = None
                    for cand in close_2d_candidates:
                        if cand in body_rig.pose.bones:
                            close_2d_name = cand
                            break

                    try:
                        pb_eye.driver_remove("location", 1)
                    except Exception:
                        pass

                    fc = pb_eye.driver_add("location", 1)
                    drv = fc.driver
                    drv.type = 'SCRIPTED'

                    v_corr = drv.variables.new()
                    v_corr.name = "corr"
                    v_corr.type = 'SINGLE_PROP'
                    v_corr.targets[0].id = body_rig
                    v_corr.targets[0].data_path = f'pose.bones["plate-settings"]["{corr_prop_name}"]'

                    expr_terms = ["0.0"]
                    if blink_3d_name in body_rig.pose.bones:
                        pb_b3d = body_rig.pose.bones.get(blink_3d_name)
                        lim_3d = 0.03
                        if pb_b3d:
                            for c in pb_b3d.constraints:
                                if c.type == 'LIMIT_LOCATION' and c.use_min_z:
                                    if abs(c.min_z) > 0.0001:
                                        lim_3d = abs(c.min_z)
                                        break
                        v_3d = drv.variables.new()
                        v_3d.name = "w3d"
                        v_3d.type = 'TRANSFORMS'
                        v_3d.targets[0].id = body_rig
                        v_3d.targets[0].bone_target = blink_3d_name
                        v_3d.targets[0].transform_space = 'LOCAL_SPACE'
                        v_3d.targets[0].transform_type = 'LOC_Z'
                        expr_terms.append(f"-w3d/{lim_3d:.4f}")

                    if close_2d_name:
                        pb_close = body_rig.pose.bones.get(close_2d_name)
                        lim_2d = 0.02
                        if pb_close:
                            for c in pb_close.constraints:
                                if c.type == 'LIMIT_LOCATION' and c.use_min_z:
                                    if abs(c.min_z) > 0.0001:
                                        lim_2d = abs(c.min_z)
                                        break
                        v_2d = drv.variables.new()
                        v_2d.name = "w2d"
                        v_2d.type = 'TRANSFORMS'
                        v_2d.targets[0].id = body_rig
                        v_2d.targets[0].bone_target = close_2d_name
                        v_2d.targets[0].transform_space = 'LOCAL_SPACE'
                        v_2d.targets[0].transform_type = 'LOC_Z'
                        expr_terms.append(f"-w2d/{lim_2d:.4f}")

                    # Add shape key variables compactly
                    sks_for_side = eye_shapekeys_L if side == "L" else eye_shapekeys_R
                    for idx, (mesh_obj, sk_name) in enumerate(sks_for_side):
                        v_name = f"s{idx}"
                        test_terms = expr_terms + [v_name]
                        test_expr = f"-(0.005*min(1.0,max({','.join(test_terms)})))*corr"
                        if len(test_expr) > 245:
                            break
                        v_sk = drv.variables.new()
                        v_sk.name = v_name
                        v_sk.type = 'SINGLE_PROP'
                        v_sk.targets[0].id_type = 'KEY'
                        v_sk.targets[0].id = mesh_obj.data.shape_keys
                        v_sk.targets[0].data_path = f'key_blocks["{sk_name}"].value'
                        expr_terms.append(v_name)

                    drv.expression = f"-(0.005*min(1.0,max({','.join(expr_terms)})))*corr"
                print(f"[FACE RIG] Eye pushback (Adjust Pupil Distance) drivers configured on eye_L and eye_R with {len(eye_shapekeys_L)} L-keys and {len(eye_shapekeys_R)} R-keys.")

            print("[FACE RIG] Fusion and armature modifier targets verified.")
            self.context.view_layer.update()

        if target_rig:
            try:
                fuse_isaac_face_rig(target_rig)
            except Exception as e:
                print(f"[HSR RIG Warning] Isaac face rig fusion skipped: {e}")


        def join_extra_armatures(body_rig):
            if not body_rig:
                return
            body_rig_name = body_rig.name
            # Check for any unmerged armatures (Lighting Panel, FaceRig, etc.)
            for obj in list(bpy.data.objects):
                try:
                    if obj.type != 'ARMATURE' or obj == body_rig or obj.name == body_rig_name:
                        continue
                    o_low = obj.name.lower()
                    if any(k in o_low for k in ['lighting', 'panel', 'facerig', 'isaac']):
                        obj_name = obj.name
                        try:
                            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                                bpy.ops.object.mode_set(mode='OBJECT')
                        except Exception:
                            pass
                        try:
                            if ('lighting' in o_low or 'panel' in o_low) and abs(obj.location.x) < 0.01:
                                obj.location.x -= 0.25
                            bpy.ops.object.select_all(action='DESELECT')
                            obj.select_set(True)
                            body_rig.select_set(True)
                            bpy.context.view_layer.objects.active = body_rig
                            bpy.ops.object.join()
                            print(f"[HSR RIG] Joined '{obj_name}' into '{body_rig_name}' with bpy.ops.object.join()")
                        except Exception as join_err:
                            print(f"[HSR RIG Warning] Failed to join '{obj_name}' into '{body_rig_name}': {join_err}")
                except ReferenceError:
                    pass
                except Exception as loop_err:
                    print(f"[HSR RIG Warning] Join check notice: {loop_err}")

        if target_rig:
            join_extra_armatures(target_rig)

        def cleanup_facerig_and_props_collections(body_rig):
            if hasattr(body_rig.data, "collections"):
                colls = body_rig.data.collections
                face_coll = colls.get("Face") or colls.new("Face")
                root_coll = colls.get("Root") or colls.new("Root")
                other_coll = colls.get("Other") or colls.new("Other")
                to_remove = []
                for c in colls:
                    c_low = c.name.lower()
                    if "facerig" in c_low or "face hook" in c_low:
                        for b in list(c.bones):
                            if "hook" in b.name.lower():
                                other_coll.assign(b)
                            else:
                                face_coll.assign(b)
                        to_remove.append(c)
                    elif c.name in ["Props", "props"]:
                        w_coll = colls.get("Weapon") or colls.new("Weapon")
                        for b in list(c.bones):
                            w_coll.assign(b)
                        to_remove.append(c)
                    elif "weaponbox" in c_low:
                        target_c = colls.get("Clothes") or colls.get("Other")
                        if target_c:
                            for b in list(c.bones):
                                target_c.assign(b)
                        to_remove.append(c)
                for c in to_remove:
                    try:
                        colls.remove(c)
                    except Exception:
                        pass

                # Move all hook bones to Other and remove from Face
                for b in body_rig.data.bones:
                    if "hook" in b.name.lower():
                        other_coll.assign(b)
                        if face_coll:
                            face_coll.unassign(b)

                # Ensure all 3 root bones (root, root.001, root.002) and plate-settings are in Root collection
                for r_name in ["root", "root.001", "root.002", "plate-settings"]:
                    rb = body_rig.data.bones.get(r_name)
                    if rb:
                        root_coll.assign(rb)
                        if "Offsets" in colls:
                            colls["Offsets"].unassign(rb)
                        if other_coll:
                            other_coll.unassign(rb)
                        if r_name == "plate-settings" and face_coll:
                            face_coll.unassign(rb)

                face_coll.is_visible = True
                root_coll.is_visible = True
                if "Weapon" in colls:
                    actual_w_bones = [b for b in colls["Weapon"].bones if b.name not in ["prop.L", "prop.R"]]
                    colls["Weapon"].is_visible = len(actual_w_bones) > 0

        cleanup_facerig_and_props_collections(armature)

        active_rig = target_rig or armature
        # Configure HSR Lighting Panel bones, Child Of constraint, and GlobalProperties links
        if active_rig and active_rig.type == 'ARMATURE' and active_rig.data.bones.get("Lighting Panel"):
            try:
                if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                self.context.view_layer.objects.active = active_rig
                bpy.ops.object.mode_set(mode='EDIT')
                eb_lp = active_rig.data.edit_bones.get("Lighting Panel")
                if eb_lp:
                    eb_lp.parent = None
                bpy.ops.object.mode_set(mode='POSE')
                lp_pb = active_rig.pose.bones.get("Lighting Panel")
                if lp_pb:
                    target_lp = None
                    for cand in ("DEF-spine.006", "head", "Head", "root.002", "root_2", "root002", "root.001", "root"):
                        if cand in active_rig.pose.bones:
                            target_lp = cand
                            break
                    if target_lp:
                        con_lp = lp_pb.constraints.get("Child Of") or lp_pb.constraints.new('CHILD_OF')
                        con_lp.name = "Child Of"
                        con_lp.target = active_rig
                        con_lp.subtarget = target_lp
                        active_rig.data.bones.active = active_rig.data.bones["Lighting Panel"]
                        try:
                            bpy.ops.constraint.childof_set_inverse(constraint=con_lp.name, owner='BONE')
                        except Exception:
                            r_bone = active_rig.data.bones.get(target_lp)
                            p_bone = active_rig.data.bones.get("Lighting Panel")
                            if r_bone and p_bone:
                                con_lp.inverse_matrix = r_bone.matrix_local.inverted() @ p_bone.matrix_local
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception as e_lp_con:
                print(f"[HSR Rig Warning] Ensure Lighting Panel Child Of: {e_lp_con}")

            try:
                wgt_selector = bpy.data.objects.get("LightPanelSelectorWGT")
                wgt_plane = bpy.data.objects.get("LightPanelWGTPlane")

                lighting_coll = None
                if hasattr(active_rig.data, "collections"):
                    lighting_coll = active_rig.data.collections.get("Lighting") or active_rig.data.collections.get("Light Panel")
                    if not lighting_coll:
                        lighting_coll = active_rig.data.collections.new("Lighting")
                    lighting_coll.is_visible = True
                    lp_extras = active_rig.data.collections.get("Light Panel Extras")
                    if lp_extras:
                        lp_extras.is_visible = False

                other_coll = active_rig.data.collections.get("Other") if hasattr(active_rig.data, "collections") else None
                panel_bones = ("Lighting Panel", "Rim Lit", "Shadow", "Lit", "Ambient", "RimShadow", "Rim.L", "Rim.R", "RimX", "RimY")
                for pb_name in panel_bones:
                    b = active_rig.data.bones.get(pb_name)
                    pb = active_rig.pose.bones.get(pb_name)
                    if b and pb:
                        b.hide = False
                        b.hide_select = False
                        if lighting_coll:
                            lighting_coll.assign(b)
                            if other_coll:
                                try:
                                    other_coll.unassign(b)
                                except Exception:
                                    pass
                        if pb_name == "Lighting Panel" and wgt_plane:
                            pb.custom_shape = wgt_plane
                            pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
                            pb.use_custom_shape_bone_size = True
                        elif pb_name != "Lighting Panel" and wgt_selector:
                            pb.custom_shape = wgt_selector
                            pb.custom_shape_scale_xyz = (0.15, 0.15, 0.15)
                            pb.use_custom_shape_bone_size = True

                from setup_wizard.utils.zzz_lighting_panel import bake_zzz_rim_slider_defaults
                bake_zzz_rim_slider_defaults(active_rig, force=True)

                # Keep ColorWheels in the character collection and hidden from render
                char_coll = next((c for c in active_rig.users_collection if not c.name.startswith("WGTS") and c.name.lower() != "wgt"), None)
                for obj in bpy.data.objects:
                    if "colorwheel" in obj.name.lower():
                        obj.hide_render = True
                        if char_coll and obj.name not in char_coll.objects:
                            for c in list(obj.users_collection):
                                try:
                                    c.objects.unlink(obj)
                                except Exception:
                                    pass
                            char_coll.objects.link(obj)
            except Exception as e_lp_bones:
                print(f"[HSR Rig Warning] Configure Lighting Panel bones: {e_lp_bones}")

            try:
                from setup_wizard.character_rig_setup.lighting_panel_setup import (
                    connect_hsr_lighting_panel,
                    disconnect_hsr_lighting_panel,
                    set_lighting_panel_visibility,
                )
                from setup_wizard.ui.character_settings_utils import get_character_materials, ensure_character_node_trees_isolated

                _, hsr_mats = get_character_materials(self.context, active_rig)
                if hsr_mats:
                    ensure_character_node_trees_isolated(active_rig, hsr_mats)

                ctrl_type = getattr(self.context.scene, "hsr_lighting_control_type", "PANEL")
                if ctrl_type not in ("PANEL", "THIS_PANEL"):
                    ctrl_type = "PANEL"
                active_rig["hsr_lighting_control_type"] = ctrl_type
                if hasattr(self.context.scene, "hsr_lighting_control_type"):
                    self.context.scene.hsr_lighting_control_type = ctrl_type

                if ctrl_type == "PANEL":
                    connect_hsr_lighting_panel(target_materials=hsr_mats or None)
                    set_lighting_panel_visibility(active_rig, True)
                else:
                    disconnect_hsr_lighting_panel(target_materials=hsr_mats or None)
                    set_lighting_panel_visibility(active_rig, False)
            except Exception as e_lp_conn:
                print(f"[HSR Rig Warning] Connect HSR Lighting Panel: {e_lp_conn}")

        # Final sweep: planes (Plane.001...) + Head Origin into WGTS_<Char>
        try:
            from setup_wizard.character_rig_setup.wgts_isolation import isolate_wgts_for_character
            try:
                _cn = armature.get("gacha_character")
            except Exception:
                _cn = None
            isolate_wgts_for_character(active_rig, _cn or active_rig.name.replace("Rig", ""))
        except Exception as e_iso:
            print(f"[HSR RIG] Final WGTS sweep notice: {e_iso}")

        # Keep LightPanelWGTPlane / LightPanelSelectorWGT viewport-enabled inside excluded WGTS_<Char>
        # so Blender draws the Lighting Panel frame, text, and selector bone custom shapes.
        for wgt_name in ("LightPanelWGTPlane", "LightPanelSelectorWGT"):
            wgt_obj = bpy.data.objects.get(wgt_name)
            if wgt_obj:
                try:
                    wgt_obj.hide_viewport = False
                    wgt_obj.hide_render = True
                except Exception:
                    pass

        def refresh_light_vectors_modifiers():
            char_name = armature.name.replace("Rig", "")
            for obj in bpy.data.objects:
                if obj.type == 'MESH':
                    o_lower = obj.name.lower()
                    if "lightpanelwgt" in o_lower or "lightpanelselector" in o_lower or "wgtplane" in o_lower or "selectorwgt" in o_lower:
                        continue
                    for modifier in obj.modifiers:
                        if modifier.type == 'NODES' and modifier.node_group and 'Light Vectors' in modifier.node_group.name:
                            def assign_empty(socket, empty_name):
                                empty_obj = bpy.data.objects.get(f"{empty_name}_{char_name}") or bpy.data.objects.get(empty_name)
                                if empty_obj:
                                    set_modifier_property(modifier, socket, empty_obj)

                            assign_empty('Input_3', 'Light Direction')
                            if not get_modifier_property(modifier, 'Input_3'):
                                assign_empty('Input_3', 'Main Light Direction')
                            assign_empty('Input_4', 'Head Origin')
                            assign_empty('Input_5', 'Head Forward')
                            assign_empty('Input_6', 'Head Up')

        refresh_light_vectors_modifiers()

        if getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False):
            from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics, find_target_armature
            target_rig = find_target_armature(self.context, armature)
            apply_hair_and_clothes_physics(target_rig, self.context)

        cache_enabled = self.context.window_manager.cache_enabled
        if cache_enabled and filepath:
            cache_using_cache_key(get_cache(cache_enabled), self.rigify_bone_shapes_file_path, filepath)

        from setup_wizard.materials.geometry_nodes_setup.geometry_nodes_setups import refresh_hsr_outline_scale
        refresh_hsr_outline_scale(self.context)

        self.blender_operator.report({'INFO'}, 'Successfully rigged HSR character')


class PunishingGrayRavenCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path)
        filepath = cached if (cached and os.path.isfile(cached)) else (self.blender_operator.filepath if (self.blender_operator.filepath and os.path.isfile(self.blender_operator.filepath)) else None)

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        if getattr(character_rigger_props, "disable_rigging", False):
            self.blender_operator.report({'INFO'}, 'Rigging disabled by user settings.')
            return

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        pgr_rig_character(
            filepath,
            not character_rigger_props.allow_arm_ik_stretch,
            not character_rigger_props.allow_leg_ik_stretch,
            character_rigger_props.use_arm_ik_poles,
            character_rigger_props.use_leg_ik_poles,
            character_rigger_props.add_children_of_constraints,
            character_rigger_props.use_head_tracker,
            meshes_joined=True
        )

        try:
            from setup_wizard.character_rig_setup.pgr_face_rig import pgr_face_rig_main
            pgr_face_rig_main()
        except Exception as e_face:
            print(f"[PGR FACE RIG] Warning during face rig generation: {e_face}")


class HonkaiImpact3rdCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path)
        filepath = cached if (cached and os.path.isfile(cached)) else (self.blender_operator.filepath if (self.blender_operator.filepath and os.path.isfile(self.blender_operator.filepath)) else None)

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        if getattr(character_rigger_props, "disable_rigging", False):
            self.blender_operator.report({'INFO'}, 'Rigging disabled by user settings.')
            return

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        hi3_rig_character(
            filepath,
            not character_rigger_props.allow_arm_ik_stretch,
            not character_rigger_props.allow_leg_ik_stretch,
            character_rigger_props.use_arm_ik_poles,
            character_rigger_props.use_leg_ik_poles,
            character_rigger_props.add_children_of_constraints,
            character_rigger_props.use_head_tracker,
            meshes_joined=True
        )

        try:
            from setup_wizard.character_rig_setup.hi3_face_rig import hi3_face_rig_main
            hi3_face_rig_main()
        except Exception as e_face:
            print(f"[HI3 FACE RIG] Warning during face rig generation: {e_face}")

        try:
            char_name = armature.name.replace("Rig", "")
            for obj in bpy.data.objects:
                if obj.type == 'MESH':
                    o_lower = obj.name.lower()
                    if any(k in o_lower for k in ["lightpanelwgt", "lightpanelselector", "wgtplane", "selectorwgt"]) or obj.name.startswith("WGT-"):
                        continue
                    for modifier in obj.modifiers:
                        if modifier.type == 'NODES' and modifier.node_group and 'Light Vectors' in modifier.node_group.name:
                            for sock, emp_name in [
                                ('Input_3', 'Light Direction'),
                                ('Input_4', 'Head Origin'),
                                ('Input_5', 'Head Forward'),
                                ('Input_6', 'Head Up'),
                            ]:
                                empty_obj = bpy.data.objects.get(f"{emp_name}_{char_name}") or bpy.data.objects.get(emp_name)
                                if empty_obj:
                                    set_modifier_property(modifier, sock, empty_obj)
        except Exception as e_lv:
            print(f"[HI3 RIG] Notice refreshing Light Vectors: {e_lv}")


class HonkaiNexusAnimaCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path)
        filepath = cached if (cached and os.path.isfile(cached)) else (self.blender_operator.filepath if (self.blender_operator.filepath and os.path.isfile(self.blender_operator.filepath)) else None)

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        if getattr(character_rigger_props, "disable_rigging", False):
            self.blender_operator.report({'INFO'}, 'Rigging disabled by user settings.')
            return

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        hna_rig_character(
            filepath,
            not character_rigger_props.allow_arm_ik_stretch,
            not character_rigger_props.allow_leg_ik_stretch,
            character_rigger_props.use_arm_ik_poles,
            character_rigger_props.use_leg_ik_poles,
            character_rigger_props.add_children_of_constraints,
            character_rigger_props.use_head_tracker,
            meshes_joined=True
        )

        from setup_wizard.character_rig_setup.hna_face_rig import hna_face_rig_main
        hna_face_rig_main(self.context)


class ZenlessZoneZeroCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path)
        filepath = cached if (cached and os.path.isfile(cached)) else (self.blender_operator.filepath if (self.blender_operator.filepath and os.path.isfile(self.blender_operator.filepath)) else None)

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        if _is_bangboo_character(self.context, armature):
            from setup_wizard.character_rig_setup.bangboo_rig import (
                run as bangboo_rig, organize_bangboo_collections,
            )

            # Bangboo builds its own body and facial rig and replaces the source
            # armature, so the regular ZZZ post-processing must not run afterward.
            rig, slots = bangboo_rig(src=armature)
            if self.context.scene.character_rigger_props.set_up_lighting_panel and not getattr(self.blender_operator, "skip_lighting_panel", False):
                _merge_bangboo_lighting_panel(self.context, rig)
            organize_bangboo_collections(rig, self.context)
            print('Bangboo rig built:', rig.name, '| face slots:', ', '.join(slots))
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        meshes_joined = not (bpy.data.objects.get('Body') and bpy.data.objects.get('Face'))

        use_lighting_panel = (
            character_rigger_props.set_up_lighting_panel
            and not getattr(self.blender_operator, "skip_lighting_panel", False)
        )

        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except RuntimeError:
            pass

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        try:
            zzz_rig_character(
                filepath,
                4 if use_lighting_panel else 0, # lighting_panel_version
                not character_rigger_props.allow_arm_ik_stretch,
                not character_rigger_props.allow_leg_ik_stretch,
                character_rigger_props.use_arm_ik_poles,
                character_rigger_props.use_leg_ik_poles,
                character_rigger_props.add_children_of_constraints,
                character_rigger_props.use_head_tracker,
                meshes_joined=meshes_joined
            )
        except Exception as e:
            print(f"[ZZZ Rig Error] zzz_rig_character failed: {e}")
            raise
        finally:
            try:
                if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass

        try:
            zzz_face_rig_main()
        except Exception as e:
            print(f"[ZZZ Rig Warning] Face rig skipped: {e}")
            pass
        finally:
            try:
                if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass

        def join_extra_armatures(body_rig):
            # Check for any unmerged armatures (Lighting Panel, FaceRig, etc.)
            for obj in list(bpy.data.objects):
                if obj.type == 'ARMATURE' and obj != body_rig and obj.name != body_rig.name:
                    o_low = obj.name.lower()
                    if any(k in o_low for k in ['lighting', 'panel', 'facerig', 'isaac']):
                        joined_name = obj.name
                        try:
                            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                                bpy.ops.object.mode_set(mode='OBJECT')
                        except Exception:
                            pass
                        try:
                            if ('lighting' in o_low or 'panel' in o_low) and abs(obj.location.x) < 0.01:
                                obj.location.x -= 0.25
                            bpy.ops.object.select_all(action='DESELECT')
                            obj.select_set(True)
                            body_rig.select_set(True)
                            bpy.context.view_layer.objects.active = body_rig
                            bpy.ops.object.join()
                            print(f"[ZZZ RIG] Joined '{joined_name}' into '{body_rig.name}' with bpy.ops.object.join()")
                        except Exception as join_err:
                            print(f"[ZZZ RIG Warning] Failed to join '{joined_name}' into '{body_rig.name}': {join_err}")

        join_extra_armatures(armature)

        def cleanup_facerig_and_props_collections(body_rig):
            if hasattr(body_rig.data, "collections"):
                colls = body_rig.data.collections
                face_coll = colls.get("Face") or colls.new("Face")
                face_detail_coll = colls.get("Face (Detail)") or colls.new("Face (Detail)")
                root_coll = colls.get("Root") or colls.new("Root")
                other_coll = colls.get("Other") or colls.new("Other")
                to_remove = []
                for c in colls:
                    c_low = c.name.lower()
                    if c.name in ["Face", "Face (Detail)", "Root", "Other", "Weapon", "Clothes"]:
                        continue
                    if "facerig" in c_low or "face hook" in c_low:
                        for b in list(c.bones):
                            if "hook" in b.name.lower():
                                other_coll.assign(b)
                            elif b.name.endswith(" Bone") or b.name in ("Facerig Root", "Facerig Controls"):
                                face_detail_coll.assign(b)
                            else:
                                face_coll.assign(b)
                        to_remove.append(c)
                    elif c.name in ["Props", "props"]:
                        w_coll = colls.get("Weapon") or colls.new("Weapon")
                        for b in list(c.bones):
                            w_coll.assign(b)
                        to_remove.append(c)
                    elif "weaponbox" in c_low:
                        target_c = colls.get("Clothes") or colls.get("Other")
                        if target_c:
                            for b in list(c.bones):
                                target_c.assign(b)
                        to_remove.append(c)
                for c in to_remove:
                    try:
                        colls.remove(c)
                    except Exception:
                        pass

                # Move all hook and mechanism MCH bones to Other and remove from Face / Face (Detail)
                for b in body_rig.data.bones:
                    if "hook" in b.name.lower() or b.name.startswith("MCH-"):
                        other_coll.assign(b)
                        if face_coll:
                            face_coll.unassign(b)
                        if face_detail_coll:
                            face_detail_coll.unassign(b)
                    elif b.name.endswith(" Bone") or b.name == "Facerig Root":
                        face_detail_coll.assign(b)
                        if face_coll:
                            face_coll.unassign(b)

                # Ensure all 3 root bones (root, root.001, root.002) are in Root collection
                for r_name in ["root", "root.001", "root.002"]:
                    rb = body_rig.data.bones.get(r_name)
                    if rb:
                        root_coll.assign(rb)
                        if "Offsets" in colls:
                            colls["Offsets"].unassign(rb)
                        if other_coll:
                            other_coll.unassign(rb)

                face_coll.is_visible = True
                face_detail_coll.is_visible = True
                root_coll.is_visible = True
                if "Weapon" in colls:
                    actual_w_bones = [b for b in colls["Weapon"].bones if b.name not in ["prop.L", "prop.R"]]
                    colls["Weapon"].is_visible = len(actual_w_bones) > 0

        cleanup_facerig_and_props_collections(armature)

        # Ensure Facerig Root has Child Of constraint targeting root.002
        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            self.context.view_layer.objects.active = armature
            bpy.ops.object.mode_set(mode='EDIT')
            eb_faceroot = armature.data.edit_bones.get("Facerig Root")
            if eb_faceroot:
                eb_faceroot.parent = None
            bpy.ops.object.mode_set(mode='POSE')
            root_pb = armature.pose.bones.get("Facerig Root")
            target_root = None
            for cand in ["root.002", "root_2", "root002", "root.001", "root"]:
                if cand in armature.pose.bones:
                    target_root = cand
                    break
            if root_pb and target_root:
                con_root = root_pb.constraints.get("Child Of") or root_pb.constraints.new('CHILD_OF')
                con_root.name = "Child Of"
                con_root.target = armature
                con_root.subtarget = target_root
                armature.data.bones.active = armature.data.bones["Facerig Root"]
                try:
                    bpy.ops.constraint.childof_set_inverse(constraint=con_root.name, owner='BONE')
                except Exception:
                    r_bone = armature.data.bones.get(target_root)
                    p_bone = armature.data.bones.get("Facerig Root")
                    if r_bone and p_bone:
                        con_root.inverse_matrix = r_bone.matrix_local.inverted() @ p_bone.matrix_local
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception as e_parent:
            print(f"[ZZZ Rig Warning] Ensure Facerig Root Child Of: {e_parent}")

        # Ensure Lighting Panel bone has Child Of constraint targeting DEF-spine.006 or root.002 (matching Phoenix.blend)
        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            self.context.view_layer.objects.active = armature
            bpy.ops.object.mode_set(mode='EDIT')
            eb_lp = armature.data.edit_bones.get("Lighting Panel")
            if eb_lp:
                eb_lp.parent = None
            bpy.ops.object.mode_set(mode='POSE')
            lp_pb = armature.pose.bones.get("Lighting Panel")
            if lp_pb:
                target_lp = None
                for cand in ["DEF-spine.006", "head", "Head", "root.002", "root_2", "root002", "root.001", "root"]:
                    if cand in armature.pose.bones:
                        target_lp = cand
                        break
                if target_lp:
                    con_lp = lp_pb.constraints.get("Child Of") or lp_pb.constraints.new('CHILD_OF')
                    con_lp.name = "Child Of"
                    con_lp.target = armature
                    con_lp.subtarget = target_lp
                    armature.data.bones.active = armature.data.bones["Lighting Panel"]
                    try:
                        bpy.ops.constraint.childof_set_inverse(constraint=con_lp.name, owner='BONE')
                    except Exception:
                        r_bone = armature.data.bones.get(target_lp)
                        p_bone = armature.data.bones.get("Lighting Panel")
                        if r_bone and p_bone:
                            con_lp.inverse_matrix = r_bone.matrix_local.inverted() @ p_bone.matrix_local
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception as e_lp_con:
            print(f"[ZZZ Rig Warning] Ensure Lighting Panel Child Of: {e_lp_con}")

        # Ensure Lighting Panel bones, including Rim.L and Rim.R, are in the Lighting collection and visible
        try:
            wgt_selector = bpy.data.objects.get("LightPanelSelectorWGT")
            wgt_plane = bpy.data.objects.get("LightPanelWGTPlane")
            
            lighting_coll = None
            if hasattr(armature.data, "collections"):
                lighting_coll = armature.data.collections.get("Lighting") or armature.data.collections.get("Light Panel")
                if not lighting_coll:
                    lighting_coll = armature.data.collections.new("Lighting")
                lighting_coll.is_visible = True
            
            other_coll = armature.data.collections.get("Other") if hasattr(armature.data, "collections") else None
            
            panel_bones = ["Lighting Panel", "Rim Lit", "Shadow", "Lit", "Ambient", "RimShadow", "Rim.L", "Rim.R", "RimX", "RimY"]
            for pb_name in panel_bones:
                b = armature.data.bones.get(pb_name)
                pb = armature.pose.bones.get(pb_name)
                if b and pb:
                    b.hide = False
                    b.hide_select = False
                    if lighting_coll:
                        lighting_coll.assign(b)
                        if other_coll:
                            try:
                                other_coll.unassign(b)
                            except Exception:
                                pass
                    if pb_name == "Lighting Panel" and wgt_plane:
                        pb.custom_shape = wgt_plane
                        pb.custom_shape_scale_xyz = (1.0, 1.0, 1.0)
                        pb.use_custom_shape_bone_size = True
                    elif pb_name in ["Rim Lit", "Shadow", "Lit", "Ambient", "RimShadow", "Rim.L", "Rim.R", "RimX", "RimY"] and wgt_selector:
                        pb.custom_shape = wgt_selector
                        pb.custom_shape_scale_xyz = (0.15, 0.15, 0.15)
                        pb.use_custom_shape_bone_size = True

            # If Kythera shader is used, place Rim.L (RimX) and Rim.R (RimY) sliders in the middle
            scene = bpy.context.scene
            shader_type = getattr(scene, "zzz_shader_type", "LEGACY")
            if shader_type == "KYTHERA":
                for pb_name in ["Rim.L", "Rim.R"]:
                    pb = armature.pose.bones.get(pb_name)
                    if pb:
                        con = next((c for c in pb.constraints if c.type == 'LIMIT_LOCATION'), None)
                        if con and con.use_min_x and con.use_max_x:
                            pb.location.x = (con.min_x + con.max_x) / 2.0
                        elif pb_name == "Rim.L":
                            pb.location.x = 0.0425
                        elif pb_name == "Rim.R":
                            pb.location.x = 0.050
            from setup_wizard.utils.zzz_lighting_panel import bake_zzz_rim_slider_defaults
            bake_zzz_rim_slider_defaults(armature, force=True)
        except Exception as e_lp_bones:
            print(f"[ZZZ Rig Warning] Configure Lighting Panel bones: {e_lp_bones}")

        # Ensure all tail bones have the tweak custom shape (exclude IK bones)
        tweak_shape = (
            next((o for o in bpy.data.objects if o.type == 'MESH' and "tweak_spine" in o.name), None)
            or next((o for o in bpy.data.objects if o.type == 'MESH' and "_tweak" in o.name), None)
        )
        if tweak_shape and hasattr(armature, "pose") and armature.pose:
            for pb in armature.pose.bones:
                if ("_tail_" in pb.name.lower() or "_tail" in pb.name.lower() or pb.name.lower().startswith("tail")) and "ik" not in pb.name.lower():
                    pb.custom_shape = tweak_shape
                    pb.use_custom_shape_bone_size = False
                    pb.custom_shape_scale_xyz = (0.08, 0.08, 0.08)
                    pb.rotation_mode = 'XYZ'



        def refresh_light_vectors_modifiers():
            char_name = armature.name.replace("Rig", "")
            for obj in bpy.data.objects:
                if obj.type == 'MESH':
                    o_lower = obj.name.lower()
                    if any(k in o_lower for k in [
                        "colorwheel", "colorpicker", "slider-rim", "origin-rim",
                        "lightpanelwgt", "lightpanelselector", "wgtplane", "selectorwgt",
                        "face widget"
                    ]) or obj.name.startswith("WGT-"):
                        continue
                    for modifier in obj.modifiers:
                        if modifier.type == 'NODES' and modifier.node_group and 'Light Vectors' in modifier.node_group.name:
                            def assign_empty(socket, empty_name):
                                empty_obj = bpy.data.objects.get(f"{empty_name}_{char_name}") or bpy.data.objects.get(empty_name)
                                if empty_obj:
                                    set_modifier_property(modifier, socket, empty_obj)

                            assign_empty('Input_3', 'Light Direction')
                            if not get_modifier_property(modifier, 'Input_3'):
                                assign_empty('Input_3', 'Main Light Direction')
                            assign_empty('Input_4', 'Head Origin')
                            assign_empty('Input_5', 'Head Forward')
                            assign_empty('Input_6', 'Head Up')

        try:
            refresh_light_vectors_modifiers()
        except Exception as e_light:
            print(f"[ZZZ Rig Warning] refresh_light_vectors_modifiers error: {e_light}")

        if getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False):
            try:
                from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics, find_target_armature
                target_rig = find_target_armature(self.context, armature)
                apply_hair_and_clothes_physics(target_rig, self.context)
            except Exception as e_phys:
                print(f"[ZZZ Rig Warning] apply_hair_and_clothes_physics error: {e_phys}")

        cache_enabled = self.context.window_manager.cache_enabled
        if cache_enabled and filepath:
            cache_using_cache_key(get_cache(cache_enabled), self.rigify_bone_shapes_file_path, filepath)

        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
        except Exception:
            pass

        self.blender_operator.report({'INFO'}, 'Successfully rigged ZZZ character')


class NevernessToEvernessCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def rig_character(self):
        armature = _get_character_armature(self.context)
        if armature:
            self.context.view_layer.objects.active = armature
            armature.select_set(True)

        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH)
        op_path = getattr(self.blender_operator, 'filepath', '')
        filepath = cached if (cached and os.path.isfile(cached)) else (op_path if (op_path and os.path.isfile(op_path)) else None)

        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props

        if armature:
            try:
                nte_rig_character(
                    filepath,
                    not character_rigger_props.allow_arm_ik_stretch,
                    not character_rigger_props.allow_leg_ik_stretch,
                    character_rigger_props.use_arm_ik_poles,
                    character_rigger_props.use_leg_ik_poles,
                    character_rigger_props.add_children_of_constraints,
                    character_rigger_props.use_head_tracker
                )
            except Exception as ex:
                raise RuntimeError(f"Failed to rig NTE character: {ex}") from ex

        if not getattr(self.blender_operator, "skip_face_rig", False):
            try:
                from setup_wizard.character_rig_setup.nte_face_rig import nte_face_rig_main
                nte_face_rig_main()
            except Exception as e:
                print(f"NTE face rig skipped/notice: {e}")

        # Attach ZZZ/HSR-style 3D Lighting Panel to NTE rig & connect to Global Material Properties
        if not getattr(self.blender_operator, "skip_lighting_panel", False):
            try:
                from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
                from setup_wizard.character_rig_setup.lighting_panel_setup import (
                    import_nte_lighting_panel,
                    attach_nte_lighting_panel_to_rig,
                    connect_nte_lighting_panel,
                    disconnect_nte_lighting_panel,
                    set_lighting_panel_visibility,
                )
                from setup_wizard.ui.character_settings_utils import (
                    get_character_materials,
                    ensure_character_node_trees_isolated,
                )

                active_rig = find_target_armature(self.context, armature) or armature
                if active_rig and active_rig.type == 'ARMATURE':
                    if import_nte_lighting_panel():
                        attached = attach_nte_lighting_panel_to_rig(self.context, active_rig)
                        if attached:
                            _, nte_mats = get_character_materials(self.context, active_rig)
                            if nte_mats:
                                ensure_character_node_trees_isolated(active_rig, nte_mats)
                            ctrl_type = getattr(self.context.scene, "nte_lighting_control_type", "PANEL")
                            if ctrl_type not in ("PANEL", "THIS_PANEL"):
                                ctrl_type = "PANEL"
                            active_rig["nte_lighting_control_type"] = ctrl_type
                            if hasattr(self.context.scene, "nte_lighting_control_type"):
                                self.context.scene.nte_lighting_control_type = ctrl_type
                            if ctrl_type == "PANEL":
                                connect_nte_lighting_panel(target_materials=nte_mats or None)
                                set_lighting_panel_visibility(active_rig, True)
                            else:
                                disconnect_nte_lighting_panel(target_materials=nte_mats or None)
                                set_lighting_panel_visibility(active_rig, False)
            except Exception as e_lp:
                print(f"[NTE RIG] Lighting Panel setup notice: {e_lp}")

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        if not getattr(self.blender_operator, "skip_physics", False) and (getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False)):
            from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics, find_target_armature
            target_rig = find_target_armature(self.context, armature)
            apply_hair_and_clothes_physics(target_rig, self.context)

        # Final sweep: merge dupe WGTS_* into the single canonical WGTS_<Char>
        try:
            from setup_wizard.character_rig_setup.wgts_isolation import isolate_wgts_for_character
            from setup_wizard.ui.character_settings_utils import resolve_character_name
            _cn = resolve_character_name(armature, getattr(armature, "name", "").replace("Rig", ""))
            isolate_wgts_for_character(armature, _cn)
        except Exception as e_iso:
            print(f"[NTE RIG] Final WGTS sweep notice: {e_iso}")

        cache_enabled = self.context.window_manager.cache_enabled
        if cache_enabled and filepath:
            cache_using_cache_key(get_cache(cache_enabled), GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH, filepath)

        self.blender_operator.report({'INFO'}, 'Successfully rigged NTE character')


class WutheringWavesCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def rig_character(self):
        try:
            success = rig_wuthering_waves_character(self.context)
            if success:
                character_rigger_props = self.context.scene.character_rigger_props
                if getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False):
                    from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics
                    armature = self.context.active_object
                    if armature:
                        apply_hair_and_clothes_physics(armature, self.context)
                self.blender_operator.report({'INFO'}, 'Successfully rigged Wuthering Waves character!')
            else:
                self.blender_operator.report({'WARNING'}, 'Rigify generation for Wuthering Waves completed with warnings.')
        except Exception as ex:
            self.blender_operator.report({'ERROR'}, f"Failed to rig Wuthering Waves character: {ex}")
            raise ex


class ArknightsEndfieldCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.rigify_bone_shapes_file_path = GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH

    def rig_character(self):
        cache_enabled = self.context.window_manager.cache_enabled
        filepath = get_cache(cache_enabled).get(self.rigify_bone_shapes_file_path) or self.blender_operator.filepath

        if not filepath:
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        armature = _get_character_armature(self.context)
        if not armature:
            if getattr(self.blender_operator, 'next_step_idx', 0):
                print('[SETUP WIZARD] No armature found; skipping rigging.')
            else:
                self.blender_operator.report({'ERROR'}, 'No armature found. Please import or select a character.')
            return

        character_rigger_props: CharacterRiggerPropertyGroup = self.context.scene.character_rigger_props
        meshes_joined = not (bpy.data.objects.get('Body') and bpy.data.objects.get('Face'))

        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass

        bpy.ops.object.select_all(action='DESELECT')
        try:
            armature.hide_set(False)
        except Exception:
            pass
        self.context.view_layer.objects.active = armature
        armature.select_set(True)

        ake_rig_character(
            filepath,
            not character_rigger_props.allow_arm_ik_stretch,
            not character_rigger_props.allow_leg_ik_stretch,
            character_rigger_props.use_arm_ik_poles,
            character_rigger_props.use_leg_ik_poles,
            character_rigger_props.add_children_of_constraints,
            character_rigger_props.use_head_tracker,
            meshes_joined=meshes_joined,
        )

        if getattr(character_rigger_props, "enable_hair_clothes_physics", False) or getattr(character_rigger_props, "enable_hair_dress_physics", False) or getattr(self.context.scene, "enable_hair_clothes_physics", False) or getattr(self.context.scene, "enable_hair_dress_physics", False):
            try:
                from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics, find_target_armature
                target_rig = find_target_armature(self.context, armature)
                apply_hair_and_clothes_physics(target_rig, self.context)
            except Exception as e_phys:
                print(f"[AKE Rig Warning] apply_hair_and_clothes_physics error: {e_phys}")

        try:
            from setup_wizard.character_rig_setup.ake_face_rig import setup_endfield_isaac_face_rig
            from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature
            target_rig = find_target_armature(self.context, armature)
            setup_endfield_isaac_face_rig(target_rig, self.context)
        except Exception as e_face:
            print(f"[AKE Rig Warning] Isaac face rig setup error: {e_face}")

        try:
            from setup_wizard.operators.set_up_head_driver import setup_ake_head_driver_system
            setup_ake_head_driver_system(self.context)
        except Exception as e_hd:
            print(f"[AKE Rig Warning] Head driver setup notice: {e_hd}")

        cache_enabled = self.context.window_manager.cache_enabled
        if cache_enabled and filepath:
            cache_using_cache_key(get_cache(cache_enabled), self.rigify_bone_shapes_file_path, filepath)

        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
        except Exception:
            pass

        self.blender_operator.report({'INFO'}, 'Successfully rigged Arknights: Endfield character')


class SilverPalaceCharacterRigger(CharacterRigger):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def rig_character(self):
        from setup_wizard.character_rig_setup.sp_rig_script import rig_character as sp_rig_character
        from setup_wizard.character_rig_setup.sp_face_rig import create_sp_face_rig
        from setup_wizard.character_rig_setup.rig_ui_utils import find_target_armature

        armature = _get_character_armature(self.context)
        if armature:
            self.context.view_layer.objects.active = armature
            armature.select_set(True)

        cache_enabled = self.context.window_manager.cache_enabled
        cached = get_cache(cache_enabled).get(GENSHIN_RIGIFY_BONE_SHAPES_FILE_PATH)
        op_path = getattr(self.blender_operator, 'filepath', '')
        filepath = cached if (cached and os.path.isfile(cached)) else (op_path if (op_path and os.path.isfile(op_path)) else None)
        if not filepath or not os.path.isfile(filepath):
            filepath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'RootShape.blend')

        props = self.context.scene.character_rigger_props

        if armature:
            sp_rig_character(
                filepath,
                not props.allow_arm_ik_stretch,
                not props.allow_leg_ik_stretch,
                props.use_arm_ik_poles,
                props.use_leg_ik_poles,
                props.add_children_of_constraints,
                props.use_head_tracker,
            )

        active_rig = find_target_armature(self.context, armature) or armature
        if active_rig and active_rig.type == 'ARMATURE':
            active_rig["gacha_game"] = GameType.SILVER_PALACE.name
            if active_rig.data:
                active_rig.data["gacha_game"] = GameType.SILVER_PALACE.name
            if not getattr(self.blender_operator, "skip_face_rig", False):
                try:
                    create_sp_face_rig(armature=active_rig)
                except Exception as exc:
                    print(f"[SP RIG] Face panel notice: {exc}")

            # Attach 3D Lighting Panel & connect to Global Material Properties (same as NTE/HSR/ZZZ)
            if not getattr(self.blender_operator, "skip_lighting_panel", False):
                try:
                    from setup_wizard.character_rig_setup.lighting_panel_setup import (
                        import_nte_lighting_panel,
                        attach_nte_lighting_panel_to_rig,
                        connect_nte_lighting_panel,
                        disconnect_nte_lighting_panel,
                        set_lighting_panel_visibility,
                    )
                    from setup_wizard.ui.character_settings_utils import (
                        get_character_materials,
                        ensure_character_node_trees_isolated,
                    )
                    if import_nte_lighting_panel():
                        attached = attach_nte_lighting_panel_to_rig(self.context, active_rig)
                        if attached:
                            _, sp_mats = get_character_materials(self.context, active_rig)
                            if sp_mats:
                                ensure_character_node_trees_isolated(active_rig, sp_mats)
                            ctrl_type = getattr(self.context.scene, "sp_lighting_control_type", "PANEL")
                            if ctrl_type not in ("PANEL", "THIS_PANEL"):
                                ctrl_type = "PANEL"
                            active_rig["sp_lighting_control_type"] = ctrl_type
                            if ctrl_type == "PANEL":
                                connect_nte_lighting_panel(target_materials=sp_mats or None)
                                set_lighting_panel_visibility(active_rig, True)
                            else:
                                disconnect_nte_lighting_panel(target_materials=sp_mats or None)
                                set_lighting_panel_visibility(active_rig, False)
                except Exception as exc:
                    print(f"[SP RIG] Lighting Panel notice: {exc}")

            if not getattr(self.blender_operator, "skip_physics", False) and (getattr(props, "enable_hair_clothes_physics", False) or getattr(props, "enable_hair_dress_physics", False)):
                try:
                    from setup_wizard.character_rig_setup.rig_ui_utils import apply_hair_and_clothes_physics
                    apply_hair_and_clothes_physics(active_rig, self.context)
                except Exception as exc:
                    print(f"[SP RIG] Physics notice: {exc}")

            try:
                from setup_wizard.character_rig_setup.wgts_isolation import isolate_wgts_for_character
                from setup_wizard.ui.character_settings_utils import resolve_character_name
                _cn = resolve_character_name(active_rig, getattr(active_rig, "name", "").replace("Rig", ""))
                isolate_wgts_for_character(active_rig, _cn)
            except Exception as exc:
                print(f"[SP RIG] WGTS isolation notice: {exc}")

        try:
            if bpy.context.object and bpy.context.object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')
        except Exception:
            pass

        self.blender_operator.report({'INFO'}, 'Successfully rigged Silver Palace character')




