# Author: michael-gh1

from typing import List
import bpy

from abc import ABC, abstractmethod
from bpy.types import Operator, Context

from setup_wizard.domain.node_group_names import ShaderNodeGroupNames
from setup_wizard.domain.star_cloak_types import StarCloakTypes
from setup_wizard.domain.mesh_names import MeshNames
from setup_wizard.domain.shader_material_name_keywords import ShaderMaterialNameKeywords
from setup_wizard.domain.shader_material import ShaderMaterial
from setup_wizard.domain.shader_node_names import ShaderNodeNames, StellarToonShaderNodeNames, V3_GenshinShaderNodeNames, V4_PrimoToonShaderNodeNames
from setup_wizard.domain.shader_identifier_service import GenshinImpactShaders, HonkaiStarRailShaders, ShaderIdentifierService, ShaderIdentifierServiceFactory
from setup_wizard.domain.shader_material_names import JaredNytsPunishingGrayRavenShaderMaterialNames, StellarToonShaderMaterialNames, V3_BonnyFestivityGenshinImpactMaterialNames, V2_FestivityGenshinImpactMaterialNames, ShaderMaterialNames, Nya222HonkaiStarRailShaderMaterialNames, V4_PrimoToonGenshinImpactMaterialNames, DURIN_DARK_EYE_MATERIAL_NAME, DURIN_NORMAL_EYE_MATERIAL_NAME, HonkaiImpact3rdShaderMaterialNames

from setup_wizard.domain.game_types import GameType
from setup_wizard.materials.material_import_setup.empty_names import LightDirectionEmptyNames
from setup_wizard.materials.outline_import_setup.outline_node_groups import OutlineNodeGroupNames
from setup_wizard.materials.texture_import_setup.texture_node_names import V4_GenshinImpactTextureNodeNames
from setup_wizard.materials.outlines_gn import (
    configure_outline_modifier,
    set_outline_modifier_property_safe,
)
from setup_wizard.materials.scope import (
    iter_scoped_materials,
    iter_scoped_node_groups,
    iter_scoped_outline_materials,
    iter_template_materials,
    iter_template_node_groups,
    record_template_materials,
)
from setup_wizard.utils.modifier_utils import get_modifier_property, set_modifier_property, get_modifier_inputs, get_modifier_outputs, set_property_field



# Constants
NAME_OF_GEOMETRY_NODES_MODIFIER = 'Outlines'
NAME_OF_VERTEX_COLORS_INPUT = 'Input_3'
OUTLINE_THICKNESS_INPUT = 'Input_7'
BODY_PART_SUFFIX = ''

# These are actually the Materials
NAME_OF_OUTLINE_1_MASK_INPUT = 'Input_10'  # Hair
NAME_OF_OUTLINE_2_MASK_INPUT = 'Input_11'  # Body
NAME_OF_OUTLINE_3_MASK_INPUT = 'Input_14'  # Face
NAME_OF_OUTLINE_4_MASK_INPUT = 'Input_18'  # Dress
NAME_OF_DRESS2_MASK_INPUT = 'Input_24'  # Dress 2
NAME_OF_LEATHER_MASK_INPUT = 'Socket_0'
NAME_OF_OUTLINE_OTHER_MASK_INPUT = 'Input_26'
NAME_OF_VFX_MASK_INPUT = 'Socket_1'

# These are actually the Outlines
NAME_OF_OUTLINE_1_MATERIAL_INPUT = 'Input_5'  # Hair
NAME_OF_OUTLINE_2_MATERIAL_INPUT = 'Input_9'  # Body
NAME_OF_OUTLINE_3_MATERIAL_INPUT = 'Input_15'  # Face
NAME_OF_OUTLINE_4_MATERIAL_INPUT = 'Input_19'  # Dress
NAME_OF_DRESS2_MATERIAL_INPUT = 'Input_25'  # Dress 2
NAME_OF_LEATHER_MATERIAL_INPUT = 'Socket_2'
NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT = 'Input_27'
NAME_OF_VFX_MATERIAL_INPUT = 'Socket_3'

LIGHT_VECTORS_LIGHT_DIRECTION = 'Input_3'
LIGHT_VECTORS_HEAD_ORIGIN = 'Input_4'
LIGHT_VECTORS_HEAD_FORWARD = 'Input_5'
LIGHT_VECTORS_HEAD_UP = 'Input_6'


outline_mask_to_material_mapping = {
    NAME_OF_OUTLINE_1_MASK_INPUT: NAME_OF_OUTLINE_1_MATERIAL_INPUT,
    NAME_OF_OUTLINE_2_MASK_INPUT: NAME_OF_OUTLINE_2_MATERIAL_INPUT,
    NAME_OF_OUTLINE_3_MASK_INPUT: NAME_OF_OUTLINE_3_MATERIAL_INPUT,
    NAME_OF_OUTLINE_4_MASK_INPUT: NAME_OF_OUTLINE_4_MATERIAL_INPUT
}

available_outline_mask_to_material_mapping = {
    NAME_OF_OUTLINE_1_MASK_INPUT: NAME_OF_OUTLINE_1_MATERIAL_INPUT,
    NAME_OF_OUTLINE_2_MASK_INPUT: NAME_OF_OUTLINE_2_MATERIAL_INPUT,
    NAME_OF_OUTLINE_3_MASK_INPUT: NAME_OF_OUTLINE_3_MATERIAL_INPUT,
    NAME_OF_OUTLINE_4_MASK_INPUT: NAME_OF_OUTLINE_4_MATERIAL_INPUT,
    NAME_OF_DRESS2_MASK_INPUT: NAME_OF_DRESS2_MATERIAL_INPUT,
    NAME_OF_LEATHER_MASK_INPUT: NAME_OF_LEATHER_MATERIAL_INPUT,
    NAME_OF_OUTLINE_OTHER_MASK_INPUT: NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT,
    NAME_OF_VFX_MASK_INPUT: NAME_OF_VFX_MATERIAL_INPUT
}  # For smart assignment

gi_meshes_to_create_outlines_on = [
    'Bang',
    'Body',
    'Body1',
    'Body2',
    'Dress',
    'Dress1',
    'Dress2',
    'Face',
    'Face_Eye',
    'EffectHair',
    'Mask',
    'Cap',
    'Clothes',
    'Hair',
    'Handcuffs',
    'Hat',
    'Helmet',
    'SkillObj_Mavuika_Glass_Model',
    'Skirt',
    'Wriothesley_Gauntlet_L_Model',
    'Wriothesley_Gauntlet_R_Model',
    'Screw',  # Aranara
    'Hat',  # Aranara
    'StarCloak',
    'Tail',
    'Wing',
    'Wing01',
    'Wing02',
    'Wings',
]

hsr_meshes_to_create_outlines_on = [
    'Basis',
    'basis',
    'Base',
    'base',
    'Body',
    'Body1',
    'Body2',
    'Body3',
    'Body4',
    'Body01',
    'Body02',
    'Body03',
    'Body04',
    'Body_01',
    'Body_02',
    'Body_03',
    'Body_04',
    'Hair',
    'Weapon',
    'Weapon01',
    'Weapon02',
]

pgr_meshes_to_create_outlines_on = [
    'Down',
    'Upper',
    'Cloth',
    'Clothes',
]

mesh_keywords_to_create_geometry_nodes_on = [
    ShaderMaterialNameKeywords.SKILLOBJ,
]

# Meshes that represent a single toggleable character part (e.g. Durin's
# Wing01/Wing02) must keep all of their materials as one mesh object.
# Splitting them by material dissolves the part into generic Hair/Dress
# meshes (wing faces get joined into the back-hair / horns meshes),
# making the part impossible to toggle on/off.
# Matched case-insensitively as a substring of the mesh object name.
meshes_to_keep_intact_keywords = [
    'wing',
]

# HSR outline depth offset socket in the StellarToon outline node group.
# Like the thickness, it is consumed in mesh-local units by the GN.
HSR_OUTLINE_DEPTH_OFFSET_INPUT = 'Input_8'
HSR_OUTLINE_DEFAULT_DEPTH_OFFSET = 0.0075


def get_mesh_world_scale(mesh):
    """Effective (uniform) world scale of a mesh, following parent chain.

    Newer HSR exports (FBX 7500, e.g. Cerydra/Cyrene) come in centimeters with
    the armature at 0.01 scale, while older ones (Evernight/Firefly) are in
    meters at 1.0. Geometry-nodes outline offsets are computed in mesh-local
    units, so an absolute thickness only matches the author's intent at 1.0.
    Returns 1.0 when the scale cannot be determined.
    """
    try:
        sx, sy, sz = mesh.matrix_world.to_scale()
        vals = [abs(float(v)) for v in (sx, sy, sz) if v]
        if not vals:
            return 1.0
        scale = sum(vals) / len(vals)
        if scale < 1e-6:
            return 1.0
        return scale
    except Exception:
        return 1.0


def refresh_hsr_outline_scale(context):
    """Reconcile compensated offsets after rigging applies the FBX scale.

    Preserve the live settings, including custom widths, and only touch meshes
    whose compensation was recorded by the HSR geometry setup.
    """
    context.view_layer.update()
    for mesh in context.scene.objects:
        previous_scale = mesh.get('gacha_hsr_outline_scale') if mesh.type == 'MESH' else None
        if previous_scale is None:
            continue
        scale = get_mesh_world_scale(mesh)
        if abs(scale - previous_scale) < 1e-6:
            continue
        for modifier in mesh.modifiers:
            if modifier.type != 'NODES' or not modifier.node_group:
                continue
            is_face_outline = modifier.node_group.get('gacha_hsr_face_outlines')
            if (not is_face_outline and modifier.node_group.name.split('.')[0] not in
                    OutlineNodeGroupNames.STELLARTOON_HSR_OUTLINES + OutlineNodeGroupNames.NYA222_HSR_OUTLINES):
                continue
            for key in (OUTLINE_THICKNESS_INPUT, HSR_OUTLINE_DEPTH_OFFSET_INPUT):
                value = get_modifier_property(modifier, key)
                if isinstance(value, (int, float)):
                    set_modifier_property(modifier, key, value * previous_scale / scale)
        mesh['gacha_hsr_outline_scale'] = scale


meshes_to_create_outlines_on = \
    gi_meshes_to_create_outlines_on + \
    hsr_meshes_to_create_outlines_on + \
    pgr_meshes_to_create_outlines_on

meshes_to_create_light_vectors_on = meshes_to_create_outlines_on + [
    'Brow',
    'EyeStar',
]

material_keywords_to_not_create_outlines_on = [
    'Eff',
    'Pupil',
    'Eyebrow',
    'Eyelash',
    'EyeStar',
    'eyestar',
    'Eye_Star',
    'EyeSpecular',
    'Eye_Specular',
    # Durin's dedicated eye materials (renamed from New Pupil): pupils get no
    # outlines, same as before the rename.
    DURIN_DARK_EYE_MATERIAL_NAME,
    DURIN_NORMAL_EYE_MATERIAL_NAME,
]


class GameGeometryNodesSetupFactory:
    def create(game_type: GameType, blender_operator: Operator, context: Context):
        shader_identifier_service: ShaderIdentifierService = ShaderIdentifierServiceFactory.create(game_type)
        shader = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

        if game_type == GameType.GENSHIN_IMPACT.name:
            if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER or shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER:
                return GenshinImpactGeometryNodesSetup(blender_operator, context)
            elif shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                return V3_GenshinImpactGeometryNodesSetup(blender_operator, context)
            else:
                return V4_GenshinImpactGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.HONKAI_STAR_RAIL.name:
            if shader is HonkaiStarRailShaders.NYA222_HONKAI_STAR_RAIL_SHADER:
                return HonkaiStarRailGeometryNodesSetup(
                    blender_operator, 
                    context, 
                    Nya222HonkaiStarRailShaderMaterialNames, 
                    OutlineNodeGroupNames.NYA222_HSR_OUTLINES
                )
            else:  # is HonkaiStarRailShaders.STELLARTOON_HONKAI_STAR_RAIL_SHADER
                return StellarToonGeometryNodesSetup(
                    blender_operator, 
                    context, 
                    StellarToonShaderMaterialNames, 
                    OutlineNodeGroupNames.STELLARTOON_HSR_OUTLINES,
                    OutlineNodeGroupNames.STELLARTOON_LIGHT_VECTORS_GEOMETRY_NODES
                )
        elif game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            for outline_node_group_name in OutlineNodeGroupNames.V2_JAREDNYTS_PGR_OUTLINES:
                if bpy.data.node_groups.get(outline_node_group_name):
                    return V2_PunishingGrayRavenGeometryNodesSetup(blender_operator, context)
            return PunishingGrayRavenGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.ZENLESS_ZONE_ZERO.name:
            return ZenlessZoneZeroGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            return NevernessToEvernessGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.WUTHERING_WAVES.name:
            return WutheringWavesGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.HONKAI_IMPACT_3RD.name:
            return HonkaiImpact3rdGeometryNodesSetup(blender_operator, context)
        elif game_type == GameType.HONKAI_NEXUS_ANIMA.name:
            from setup_wizard.utils.hna_material_utils import GeometrySetup
            return GeometrySetup(blender_operator)
        else:
            raise Exception(f'Unknown {GameType}: {game_type}')


class GameGeometryNodesSetup(ABC):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = [
        'EyeStar',
        'Eye_Star',
        'eyestar',
        'EyeSpecular',
        'Eye_Specular',
    ]
    DEFAULT_OUTLINE_THICKNESS = 0.25
    ENABLE_TRANSPARENCY = 'Enable Transparency'

    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context
        self.light_vectors_node_group_names = []
        self.shader_node_names = ShaderNodeNames

    @abstractmethod
    def setup_geometry_nodes(self):
        raise NotImplementedError

    def clone_outlines(self, game_material_names: ShaderMaterialNames):
        materials = [
            material for material in iter_scoped_materials(self.context)
            if material.name not in self.GEOMETRY_NODES_MATERIAL_IGNORE_LIST
            and not any(ign.lower() in material.name.lower() for ign in ['eyestar', 'eye_star', 'eyespecular', 'eye_specular'])
        ]

        for material in materials:
            if game_material_names.MATERIAL_PREFIX in material.name and material.name != game_material_names.OUTLINES and \
                not material.name.endswith('Outlines'):
                outline_material = bpy.data.materials.get(game_material_names.OUTLINES)
                new_outline_name = f'{material.name} Outlines'

                if not bpy.data.materials.get(new_outline_name) and not ShaderMaterial(material, self.shader_node_names).get_outlines_material():
                    new_outline_material = outline_material.copy()
                    new_outline_material.name = new_outline_name
                    new_outline_material.use_fake_user = True
                    record_template_materials([new_outline_name])
                if type(self) is StellarToonGeometryNodesSetup:
                    new_outline_material = bpy.data.materials.get(new_outline_name)
                    if new_outline_material and new_outline_material.node_tree:
                        is_trans = '_Trans' in new_outline_name or '_trans' in new_outline_name
                        for node in new_outline_material.node_tree.nodes:
                            inp = node.inputs.get(self.ENABLE_TRANSPARENCY)
                            if inp:
                                inp.default_value = 1.0 if is_trans else 0.0

    def set_face_outlines_material_default_values(self, game_material_names: ShaderMaterialNames, outlines_shader_node_name: str):
        face_outlines_material = bpy.data.materials.get(f'{game_material_names.FACE} Outlines')
        if face_outlines_material:
            input_names = [
                'Use Face Shader',
                'Use Face Outlines'  # >= v4.0 Genshin Shader
            ]
            for input_name in input_names:
                face_outlines_node_input = face_outlines_material.node_tree.nodes.get(outlines_shader_node_name).inputs.get(input_name)
                if  face_outlines_node_input:
                    face_outlines_node_input.default_value = 1.0

    def set_up_modifier_default_values(self, modifier, mesh):
        try:
            modifier[f'{NAME_OF_VERTEX_COLORS_INPUT}_use_attribute'] = 1
        except Exception:
            pass
        try:
            modifier['Vertex Colors_use_attribute'] = 1
        except Exception:
            pass

        props = getattr(modifier, "properties", None)
        if props and hasattr(props, "inputs"):
            for k in [NAME_OF_VERTEX_COLORS_INPUT, "Vertex Colors", "Vertex Color"]:
                if hasattr(props.inputs, k):
                    inp = getattr(props.inputs, k)
                    try:
                        inp.type = 'ATTRIBUTE'
                    except Exception:
                        pass
                    try:
                        inp.attribute_name = 'Col'
                    except Exception:
                        pass

        set_modifier_property(modifier, f'{NAME_OF_VERTEX_COLORS_INPUT}_attribute_name', 'Col')
        set_modifier_property(modifier, 'Vertex Colors_attribute_name', 'Col')
        set_modifier_property(modifier, 'Vertex Color_attribute_name', 'Col')
        set_outline_modifier_property_safe(mesh, modifier, OUTLINE_THICKNESS_INPUT, self.DEFAULT_OUTLINE_THICKNESS)

        # Toggle Screen Space Scaling must always be disabled (False) by default
        configure_outline_modifier(
            mesh,
            modifier,
            toggles={
                'Toggle Screen Space Scaling': False,
                'Input_6': False,
            },
        )

        for (mask_input, material_input), material in zip(outline_mask_to_material_mapping.items(), mesh.material_slots):
            if bpy.data.materials.get(material.name) and bpy.data.materials.get(f'{material.name} Outlines'):
                if material.name not in self.GEOMETRY_NODES_MATERIAL_IGNORE_LIST:
                    set_modifier_property(modifier, mask_input, bpy.data.materials.get(material.name))
                    set_modifier_property(modifier, material_input, bpy.data.materials.get(f'{material.name} Outlines'))

    def disable_face_eye_outlines(self, modifier):
        # Specifically do not try to get modifiers from context because context does not have newly
        # created geometry nodes yet during the setup_wizard!! (or it just doesn't work in general)
        # face_eye_outlines = bpy.context.object.modifiers.get('GeometryNodes Face_Eye')  # Bad!
        set_modifier_property(modifier, getattr(self, 'OUTLINE_THICKNESS_INPUT', OUTLINE_THICKNESS_INPUT), 0.0)

    '''
        Necessary otherwise meshes/textures on character are visually messed up
        Steps to Reproduce: Run `Basic Setup` (not entire setup) without this function
    '''
    def fix_meshes_by_setting_genshin_materials(self, mesh_name):
        for material_slot_name, material_slot in bpy.context.scene.objects[mesh_name].material_slots.items():
            bpy.context.scene.objects[mesh_name].material_slots.get(material_slot_name).material = material_slot.material

    '''
        A very specific fix for Face outlines not showing up correctly after setup when importing using BetterFBX
    '''
    def fix_face_outlines_by_reordering_material_slots(self, face_meshes):
        for face_mesh in face_meshes:
            face_mesh_object = bpy.data.objects.get(face_mesh.name) if hasattr(face_mesh, 'name') else None
            if not face_mesh_object or face_mesh_object.type != 'MESH':
                continue
            face_mesh_data = face_mesh_object.data
            if not face_mesh_data:
                continue
            try:
                bpy.context.view_layer.objects.active = face_mesh_object  # Select 'Face' mesh before swapping material slots
                face_mesh_data.materials.append(None)  # Add a "dummy" empty material slot
                bpy.ops.object.material_slot_move(direction='DOWN')  # Move the selected material down
                bpy.ops.object.material_slot_move(direction='UP')  # Return selected material to original position
                face_mesh_data.materials.pop()  # Remove "dummy" empty material slot
            except Exception:
                pass

    def create_light_vectors_modifier(self, mesh_name):
        mesh = bpy.context.scene.objects[mesh_name]

        for light_vectors_node_group_name in self.light_vectors_node_group_names:
            light_vectors_node_group = bpy.data.node_groups.get(light_vectors_node_group_name)
            light_vectors_modifier = mesh.modifiers.get(f'{light_vectors_node_group_name} {mesh_name}')

            if not light_vectors_node_group:
                continue

            if not light_vectors_modifier:
                light_vectors_modifier = mesh.modifiers.new(f'{light_vectors_node_group_name} {mesh_name}', 'NODES')
                light_vectors_modifier.node_group = light_vectors_node_group
                self.set_up_light_vectors_modifier(light_vectors_modifier)
        print(f'Light Vector Setup Completed for {mesh_name}')
        return light_vectors_modifier

    '''
    Use existing object if it exists, otherwise attempt to set it with known object names for GI or HSR shaders
    '''
    def set_up_light_vectors_modifier(self, light_vectors_modifier):
        armature = [obj for obj in bpy.context.selected_objects if obj.type == 'ARMATURE']
        if not armature:
            armature = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE']
        char_name = armature[0].name.replace("Rig", "") if armature else ""

        def get_empty(name):
            return bpy.data.objects.get(f"{name}_{char_name}") or bpy.data.objects.get(name)

        set_modifier_property(light_vectors_modifier, LIGHT_VECTORS_LIGHT_DIRECTION,
            get_modifier_property(light_vectors_modifier, LIGHT_VECTORS_LIGHT_DIRECTION) or \
            get_empty(LightDirectionEmptyNames.LIGHT_DIRECTION) or \
            get_empty(LightDirectionEmptyNames.MAIN_LIGHT_DIRECTION))
        set_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_ORIGIN, get_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_ORIGIN) or get_empty(LightDirectionEmptyNames.HEAD_ORIGIN))
        set_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_FORWARD, get_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_FORWARD) or get_empty(LightDirectionEmptyNames.HEAD_FORWARD))
        set_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_UP, get_modifier_property(light_vectors_modifier, LIGHT_VECTORS_HEAD_UP) or get_empty(LightDirectionEmptyNames.HEAD_UP)) 


class GenshinImpactGeometryNodesSetup(GameGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = V2_FestivityGenshinImpactMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.FESTIVITY_GENSHIN_OUTLINES

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)
        for mesh_name in meshes_to_create_outlines_on:
            for object_name, object_data in bpy.context.scene.objects.items():
                object_name_matches = (mesh_name == object_name or object_name.startswith(f"{mesh_name}.") or f'_{mesh_name}' in object_name)
                if object_data.type == 'MESH' and object_name_matches:
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'Face' in mesh_name and 'Face_Eye' not in mesh_name]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)

    def create_geometry_nodes_modifier(self, mesh_name):
        if any(ign in mesh_name.lower() for ign in ['eyestar', 'eye_star', 'eye star', 'eyespecular', 'eye_specular']):
            return None
        mesh = bpy.context.scene.objects.get(mesh_name) or bpy.data.objects.get(mesh_name)
        if not mesh:
            return None
        non_outline_mats = [
            s.material for s in mesh.material_slots
            if s and s.material and 'outline' not in s.material.name.lower()
        ]
        if non_outline_mats and all(_is_pgr_transparent_material(m) for m in non_outline_mats):
            return None

        for outlines_node_group_name in self.outlines_node_group_names:
            outlines_node_group = bpy.data.node_groups.get(outlines_node_group_name)
            geometry_nodes_modifier = mesh.modifiers.get(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}')

            if not outlines_node_group:
                continue
                
            if not geometry_nodes_modifier:
                geometry_nodes_modifier = mesh.modifiers.new(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}', 'NODES')
                geometry_nodes_modifier.node_group = outlines_node_group
                self.set_up_modifier_default_values(geometry_nodes_modifier, mesh)
            if mesh.name == 'Face_Eye' or mesh.name.startswith('Face_Eye.'):
                self.disable_face_eye_outlines(geometry_nodes_modifier)
        return geometry_nodes_modifier


class V3_GenshinImpactGeometryNodesSetup(GameGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []
    BASE_GEOMETRY_INPUT = 'Input_12'
    USE_VERTEX_COLORS_INPUT = 'Input_13'
    OUTLINE_THICKNESS_INPUT = 'Input_7'

    outline_to_material_mapping = {
        'Hair': (NAME_OF_OUTLINE_1_MASK_INPUT, NAME_OF_OUTLINE_1_MATERIAL_INPUT),
        'Body': (NAME_OF_OUTLINE_2_MASK_INPUT, NAME_OF_OUTLINE_2_MATERIAL_INPUT),
        'Face': (NAME_OF_OUTLINE_3_MASK_INPUT, NAME_OF_OUTLINE_3_MATERIAL_INPUT),
        'Dress': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Dress1': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Helmet': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Dress2': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        'Arm': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Effect': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'EffectHair': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Gauntlet': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'HelmetEmo': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
    }

    npc_outline_to_material_mapping = {
        'Item_01': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Hat': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        'Item_02': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        'Crown': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        'Screw': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Item_03': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Others': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
    }

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = V3_BonnyFestivityGenshinImpactMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.V3_BONNY_FESTIVITY_GENSHIN_OUTLINES
        self.light_vectors_node_group_names = OutlineNodeGroupNames.V3_LIGHT_VECTORS_GEOMETRY_NODES
        self.outlines_shader_node_name = V3_GenshinShaderNodeNames.OUTLINES_SHADER
        self.shader_node_names = V3_GenshinShaderNodeNames

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)
        self.set_face_outlines_material_default_values(self.material_names, self.outlines_shader_node_name)
        # Originally was just checked the meshes list, then we checked character meshes, then we went back to the original way
        # Keeping this here in case we run into bugs
        # character_armature = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE'][0]  # Expecting 1 armature in scene
        # character_armature_mesh_names = [obj.name for obj in character_armature.children if obj.type == 'MESH']

        # Set up Light Vectors for ALL MESHES in scene (Eyes, Ribbon, Dress, Hair, Body, etc.)
        for object_name, object_data in bpy.context.scene.objects.items():
            if object_data.type == 'MESH':
                o_lower = object_name.lower()
                if "lightpanelwgt" in o_lower or "lightpanelselector" in o_lower or "wgtplane" in o_lower or "selectorwgt" in o_lower:
                    continue
                self.create_light_vectors_modifier(f'{object_name}{BODY_PART_SUFFIX}')

        # Set up Outlines for meshes that match the expected mesh name list
        for mesh_name in meshes_to_create_outlines_on:
            for object_name, object_data in bpy.context.scene.objects.items():
                object_name_matches = (mesh_name == object_name or object_name.startswith(f"{mesh_name}.") or f'_{mesh_name}' in object_name)
                if object_data.type == 'MESH' and object_name_matches:
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)
        # Set up Outlines for meshes that have keywords in their names (Ex. SkillObj)
        for object_name, object_data in bpy.context.scene.objects.items():
            object_name_matches = [object_name for mesh_keyword in mesh_keywords_to_create_geometry_nodes_on if mesh_keyword in object_name]
            if object_data.type == 'MESH' and object_name_matches:
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'Face' in mesh_name and 'Face_Eye' not in mesh_name]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)

    def create_geometry_nodes_modifier(self, mesh_name):
        if any(ign in mesh_name.lower() for ign in ['eyestar', 'eye_star', 'eye star', 'eyespecular', 'eye_specular']):
            return None
        mesh = bpy.context.scene.objects.get(mesh_name) or bpy.data.objects.get(mesh_name)
        if not mesh:
            return None
        non_outline_mats = [
            s.material for s in mesh.material_slots
            if s and s.material and 'outline' not in s.material.name.lower()
        ]
        if non_outline_mats and all(_is_pgr_transparent_material(m) for m in non_outline_mats):
            return None

        from setup_wizard.utils.neuvillette_wings import is_neuvillette_wing, configure_neuvillette_wings
        if is_neuvillette_wing(mesh):
            configure_neuvillette_wings([mesh])
            return None

        for outlines_node_group_name in self.outlines_node_group_names:
            outlines_node_group = bpy.data.node_groups.get(outlines_node_group_name)
            geometry_nodes_modifier = mesh.modifiers.get(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}')

            if not outlines_node_group:
                continue

            if not geometry_nodes_modifier:
                geometry_nodes_modifier = mesh.modifiers.new(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}', 'NODES')
                geometry_nodes_modifier.node_group = outlines_node_group
                self.set_up_modifier_default_values(geometry_nodes_modifier, mesh)
            if mesh.name == 'Face_Eye' or mesh.name.startswith('Face_Eye.'):
                self.disable_face_eye_outlines(geometry_nodes_modifier)
        return geometry_nodes_modifier 

    def set_up_modifier_default_values(self, modifier, mesh):
        set_modifier_property(modifier, self.BASE_GEOMETRY_INPUT, True)
        set_modifier_property(modifier, self.USE_VERTEX_COLORS_INPUT, True)
        set_modifier_property(modifier, self.OUTLINE_THICKNESS_INPUT, 0.25)

        try:
            modifier['Input_3_use_attribute'] = 1
        except Exception:
            pass
        set_modifier_property(modifier, 'Input_3_attribute_name', 'Col')
        set_modifier_property(modifier, 'Vertex Colors_attribute_name', 'Col')
        set_modifier_property(modifier, 'Vertex Color_attribute_name', 'Col')

        # Toggle Screen Space Scaling must always be disabled (False) by default
        configure_outline_modifier(
            mesh,
            modifier,
            toggles={
                'Toggle Screen Space Scaling': False,
                'Input_6': False,
            },
        )

        self.assign_all_genshin_outline_modifier_slots(modifier, mesh)

    def assign_all_genshin_outline_modifier_slots(self, modifier, mesh=None):
        scoped_outlines = iter_scoped_outline_materials(self.context, meshes=[mesh] if mesh else None)
        scoped_mats_pool = list(iter_scoped_materials(self.context))
        seen_pool_ids = {id(m) for m in scoped_mats_pool}
        for tm in iter_template_materials():
            if id(tm) not in seen_pool_ids:
                scoped_mats_pool.append(tm)
                seen_pool_ids.add(id(tm))

        def find_outline_mat(base_mat):
            if base_mat:
                for suffix in [' Outlines', ' Outline', 'Outlines', 'Outline']:
                    ol = bpy.data.materials.get(f'{base_mat.name}{suffix}')
                    if ol:
                        return ol
                b_name_low = base_mat.name.lower()
                for m in scoped_outlines:
                    m_l = m.name.lower()
                    if 'outline' in m_l:
                        words = [w for w in b_name_low.split() if w not in ['hoyoverse', 'mihoyo', '-', 'genshin', 'outlines', 'outline', 'mat']]
                        if words and all(w in m_l for w in words):
                            return m
            return None

        # Reset all outline material inputs on the modifier first
        for mask_sock, ol_sock in available_outline_mask_to_material_mapping.items():
            set_modifier_property(modifier, mask_sock, None)
            set_modifier_property(modifier, ol_sock, None)

        if not mesh:
            return

        # Get list of material slots on this specific mesh
        slots = []
        if hasattr(mesh, 'material_slots'):
            slots = [s.material for s in mesh.material_slots if s.material]
        elif hasattr(mesh, 'materials'):
            slots = [m for m in mesh.materials if m]

        valid_prefixes = [
            getattr(self.material_names, 'MATERIAL_PREFIX', 'HoYoverse -').lower(),
            getattr(self.material_names, 'MATERIAL_PREFIX_AFTER_RENAME', 'HoYoverse -').lower(),
            'hoyoverse',
            'mihoyo',
        ]

        assigned_pairs = set()

        for slot_mat in slots:
            mat = slot_mat
            m_low = mat.name.lower()

            # If the slot is an FBX raw import (Avatar_... / Monster_...), find its converted HoYoverse shader material
            if m_low.startswith(('avatar_', 'monster_', 'npc_', 'mat_')) or not any(m_low.startswith(pfx) or pfx in m_low for pfx in valid_prefixes):
                suffix_part = mat.name.split('_')[-1].lower()
                found_shader_mat = None
                for m in scoped_mats_pool:
                    cand_low = m.name.lower()
                    if 'outline' in cand_low:
                        continue
                    if any(cand_low.startswith(pfx) or pfx in cand_low for pfx in valid_prefixes):
                        if suffix_part in cand_low:
                            found_shader_mat = m
                            break
                if found_shader_mat:
                    mat = found_shader_mat
                    m_low = mat.name.lower()

            if 'outline' in m_low or any(ign in m_low for ign in ['eyestar', 'eye_star', 'eyespecular', 'eye_specular']):
                continue

            outline_mat = find_outline_mat(mat)
            if not outline_mat:
                # Create outline material if not existing
                outline_template = bpy.data.materials.get(getattr(self.material_names, 'OUTLINES', 'HoYoverse - Outlines'))
                if outline_template:
                    new_ol_name = f'{mat.name} Outlines'
                    outline_mat = bpy.data.materials.get(new_ol_name)
                    if not outline_mat:
                        outline_mat = outline_template.copy()
                        outline_mat.name = new_ol_name
                        outline_mat.use_fake_user = True
                        record_template_materials([new_ol_name])
                        scoped_outlines.append(outline_mat)

            # Determine best socket pair for this material
            pair = None
            if 'hair' in m_low and 'effecthair' not in m_low:
                pair = (NAME_OF_OUTLINE_1_MASK_INPUT, NAME_OF_OUTLINE_1_MATERIAL_INPUT)
            elif 'face' in m_low and 'face_eye' not in m_low:
                pair = (NAME_OF_OUTLINE_3_MASK_INPUT, NAME_OF_OUTLINE_3_MATERIAL_INPUT)
            elif 'dress' in m_low and not any(k in m_low for k in ['dress01', 'dress1', 'dress_01', 'dress2', 'dress_02', 'dress02', 'dress 2', 'dress 1']):
                pair = (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT)
            elif any(k in m_low for k in ['dress01', 'dress_01', 'dress 2', 'dress2', 'dress1', 'helmet', 'hat', 'crown']):
                pair = (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT)
            elif 'body' in m_low and not any(k in m_low for k in ['body01', 'body1', 'body_01', 'body2', 'body_02', 'body02', 'body 2', 'body 1']):
                pair = (NAME_OF_OUTLINE_2_MASK_INPUT, NAME_OF_OUTLINE_2_MATERIAL_INPUT)
            elif 'leather' in m_low:
                pair = (NAME_OF_LEATHER_MASK_INPUT, NAME_OF_LEATHER_MATERIAL_INPUT)
            elif any(k in m_low for k in ['starcloak', 'glass_eff', 'vfx']):
                pair = (NAME_OF_VFX_MASK_INPUT, NAME_OF_VFX_MATERIAL_INPUT)
            else:
                pair = (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT)

            mask_sock, ol_sock = pair
            # If the preferred pair is already taken on this mesh, find the first unused pair
            if mask_sock in assigned_pairs:
                for avail_mask, avail_ol in available_outline_mask_to_material_mapping.items():
                    if avail_mask not in assigned_pairs:
                        mask_sock, ol_sock = avail_mask, avail_ol
                        break

            assigned_pairs.add(mask_sock)
            set_modifier_property(modifier, mask_sock, mat)
            if outline_mat:
                set_modifier_property(modifier, ol_sock, outline_mat)


class V4_GenshinImpactGeometryNodesSetup(V3_GenshinImpactGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []
    BASE_GEOMETRY_INPUT = 'Input_12'
    USE_VERTEX_COLORS_INPUT = 'Input_13'
    OUTLINE_THICKNESS_INPUT = 'Input_7'
    NIGHT_SOUL_OUTLINE_SOCKET = 'Socket_10'
    FACE_LIGHTMAP_SOCKET = 'Socket_31'
    TOGGLE_OUTLINES_SOCKET = 'Socket_24'

    outline_to_material_mapping = {
        'Hair': (NAME_OF_OUTLINE_1_MASK_INPUT, NAME_OF_OUTLINE_1_MATERIAL_INPUT),
        'Body': (NAME_OF_OUTLINE_2_MASK_INPUT, NAME_OF_OUTLINE_2_MATERIAL_INPUT),
        'Face': (NAME_OF_OUTLINE_3_MASK_INPUT, NAME_OF_OUTLINE_3_MATERIAL_INPUT),
        'Dress': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Dress1': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Helmet': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),
        'Dress2': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        'Leather': (NAME_OF_LEATHER_MASK_INPUT, NAME_OF_LEATHER_MATERIAL_INPUT),
        'Arm': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Effect': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'EffectHair': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Gauntlet': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'HelmetEmo': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Glass': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        'Glass_Eff': (NAME_OF_VFX_MASK_INPUT, NAME_OF_VFX_MATERIAL_INPUT),
        'StarCloak': (NAME_OF_VFX_MASK_INPUT, NAME_OF_VFX_MATERIAL_INPUT),
        'Crystal': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
    }

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = V4_PrimoToonGenshinImpactMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.V3_BONNY_FESTIVITY_GENSHIN_OUTLINES
        self.light_vectors_node_group_names = OutlineNodeGroupNames.V3_LIGHT_VECTORS_GEOMETRY_NODES
        self.shader_node_names = V4_PrimoToonShaderNodeNames
        self.outlines_shader_node_name = V4_PrimoToonShaderNodeNames.OUTLINES_SHADER
        self.texture_node_names = V4_GenshinImpactTextureNodeNames

    def setup_geometry_nodes(self):
        for mesh in [obj for obj in bpy.data.objects.values() if obj.type == 'MESH']:
            self.__separate_materials_into_unique_meshes(mesh)
        super().setup_geometry_nodes()
        self.clone_night_soul_outlines()

        for mesh in [obj for obj in bpy.data.objects.values() if obj.type == 'MESH']:
            o_lower = mesh.name.lower()
            if any(ign in o_lower for ign in ["lightpanelwgt", "lightpanelselector", "wgtplane", "selectorwgt", "eyestar", "eye_star"]):
                continue

            # Create Light Vectors for ALL mesh parts with material slots
            if mesh.material_slots:
                self.create_light_vectors_modifier(mesh.name)

            create_outlines = [
                material_slot.material for material_slot in mesh.material_slots if 
                material_slot.material and
                (material_slot.material.name.startswith(self.material_names.MATERIAL_PREFIX_AFTER_RENAME) or
                 material_slot.material.name.startswith(self.material_names.MATERIAL_PREFIX) or
                 'outlines' in material_slot.material.name.lower() or
                 ShaderMaterial(material_slot.material, self.shader_node_names).is_outlines_material() or
                 any(part in material_slot.material.name for part in ['Body', 'Hair', 'Dress', 'Face', 'Eye', 'Helmet', 'Gauntlet', 'Leather', 'Skirt', 'Pupil', 'Brow', 'Crystal'])) and
                not any(keyword in material_slot.material.name for keyword in material_keywords_to_not_create_outlines_on)
            ]  # Only create Outlines on meshes with Shader materials and not in the ignore list (e.g. 'Eff' materials)
            if create_outlines:
                self.create_geometry_nodes_modifier(mesh.name)

        for material in iter_scoped_outline_materials(self.context):
            if 'Face Outlines' in material.name:
                outline_shader_node = material.node_tree.nodes.get(self.outlines_shader_node_name)
                if outline_shader_node and hasattr(outline_shader_node, 'inputs'):
                    face_toggle_input = outline_shader_node.inputs.get(self.shader_node_names.TOGGLE_FACE_OUTLINES)
                    if face_toggle_input:
                        face_toggle_input.default_value = True

        starcloak_material = bpy.data.materials.get(self.material_names.STAR_CLOAK)
        if starcloak_material:
            self.__connect_shader_node_to_vfx_node(starcloak_material, [StarCloakTypes.ASMODA])

    def clone_night_soul_outlines(self):
        materials = [
            material for material in iter_scoped_materials(self.context)
            if material.name not in self.GEOMETRY_NODES_MATERIAL_IGNORE_LIST
            and not any(ign.lower() in material.name.lower() for ign in ['eyestar', 'eye_star', 'eyespecular', 'eye_specular'])
        ]
        outline_material = bpy.data.materials.get(self.material_names.NIGHT_SOUL_OUTLINES) or \
                           bpy.data.materials.get('HoYoverse - Genshin Night Soul Outlines')

        if not outline_material:
            return

        for material in materials:
            if self.material_names.MATERIAL_PREFIX in material.name and material.name != self.material_names.NIGHT_SOUL_OUTLINES and \
                not material.name.endswith('Outlines') and \
                'Eff_' not in material.name:
                # Note: 'Eff_' effect materials are excluded on purpose (same
                # as the 'Eff' outline ignore keyword): transparent effects
                # get no outline modifiers nor outline materials.
                new_outline_name = f'{material.name} {self.material_names.NIGHT_SOUL_OUTLINES_SUFFIX}'

                if not bpy.data.materials.get(new_outline_name) and not ShaderMaterial(material, self.shader_node_names).get_night_soul_outlines_material():
                    new_outline_material = outline_material.copy()
                    new_outline_material.name = new_outline_name
                    new_outline_material.use_fake_user = True
                    record_template_materials([new_outline_name])

    def set_up_modifier_default_values(self, modifier, mesh):
        super().set_up_modifier_default_values(modifier, mesh)
        self.assign_night_soul_outlines_material(mesh, modifier)
        self.assign_face_lightmap_texture(modifier)
        self.__disable_outlines(mesh, modifier, ['Paimon'])
        modifier.show_viewport = bpy.context.window_manager.enable_viewport_outlines
        print(f'Geometry Node Default Values Set for {modifier.name}: {mesh.name}')

    def assign_materials_to_empty_modifier_slots(self, mesh, modifier):
        prefix = getattr(self.material_names, 'MATERIAL_PREFIX', '')
        prefix_renamed = getattr(self.material_names, 'MATERIAL_PREFIX_AFTER_RENAME', '')
        for material_slot in mesh.material_slots:
            material = material_slot.material
            if not material:
                continue
            m_low = material.name.lower()
            if m_low.startswith(('avatar_', 'monster_', 'npc_', 'mat_')) or 'outline' in m_low:
                continue
            is_valid_mat = (
                (prefix and material.name.startswith(prefix)) or
                (prefix_renamed and material.name.startswith(prefix_renamed)) or
                'HoYoverse' in material.name or 'miHoYo' in material.name
            )
            if not is_valid_mat:
                continue
            already_assigned = False
            for _, (mask_input, material_input) in self.outline_to_material_mapping.items():
                if get_modifier_property(modifier, mask_input) == material:
                    already_assigned = True
            if not already_assigned:
                for available_mask_input, available_material_input in available_outline_mask_to_material_mapping.items():
                    if not get_modifier_property(modifier, available_mask_input) and not get_modifier_property(modifier, available_material_input):
                        target_outline_mat = bpy.data.materials.get(material.name + ' Outlines') or \
                                             bpy.data.materials.get(material.name.replace('Genshin ', '') + ' Outlines') or \
                                             next((m for m in iter_scoped_outline_materials(self.context, meshes=[mesh]) if material.name in m.name and 'Outlines' in m.name), None)
                        if target_outline_mat:
                            set_modifier_property(modifier, available_mask_input, material)
                            set_modifier_property(modifier, available_material_input, target_outline_mat)
                            break

    def assign_night_soul_outlines_material(self, mesh, modifier):
        scoped_outlines = iter_scoped_outline_materials(self.context, meshes=[mesh])
        night_soul_outlines_material_using_mesh_name = [
            material for material in scoped_outlines if
            f'{mesh.name} {self.material_names.NIGHT_SOUL_OUTLINES_SUFFIX}' in material.name
        ]
        night_soul_outlines_material_using_mesh_material_name = [
            material for material in scoped_outlines if [
                material_slot.material for material_slot in mesh.material_slots if
                material_slot.material and
                material_slot.material.name.split(' ')[-1] in material.name and
                material.name.endswith(self.material_names.NIGHT_SOUL_OUTLINES_SUFFIX)
            ]
        ]  # If, in the mesh, the last word in the material name is in a Night Soul Outlines material
        night_soul_outlines_material = night_soul_outlines_material_using_mesh_name or \
            night_soul_outlines_material_using_mesh_material_name

        if night_soul_outlines_material:
            set_modifier_property(modifier, self.NIGHT_SOUL_OUTLINE_SOCKET, night_soul_outlines_material[0])
        else:
            base_ns = bpy.data.materials.get(self.material_names.NIGHT_SOUL_OUTLINES) or \
                      bpy.data.materials.get('HoYoverse - Genshin Night Soul Outlines')
            if base_ns:
                set_modifier_property(modifier, self.NIGHT_SOUL_OUTLINE_SOCKET, base_ns)

        mesh_low = mesh.name.lower()
        if not any(k in mesh_low for k in ('face', 'brow', 'eye')):
            configure_outline_modifier(
                mesh,
                modifier,
                extra_properties={
                    'Socket_13': 5.0,
                    'NS Outline Thickness': 5.0,
                },
            )

    def assign_face_lightmap_texture(self, modifier):
        face_lightmap_node_group = bpy.data.node_groups.get(self.texture_node_names.FACE_LIGHTMAP_NODE_GROUP)
        if face_lightmap_node_group:
            set_modifier_property(modifier, self.FACE_LIGHTMAP_SOCKET, face_lightmap_node_group.nodes[self.texture_node_names.FACE_LIGHTMAP].image)

    def __separate_materials_into_unique_meshes(self, mesh):
        from setup_wizard.utils.neuvillette_wings import is_neuvillette_wing
        if is_neuvillette_wing(mesh):
            return
        # Keep toggleable part meshes (e.g. Durin Wing01/Wing02) intact:
        # they are named after the body part, not after a material, so
        # separating them by material would dissolve them into the generic
        # Hair/Dress meshes and the wings could no longer be toggled.
        mesh_name_low = (getattr(mesh, "name", "") or "").lower()
        if (any(kw in mesh_name_low for kw in meshes_to_keep_intact_keywords)
                or any(slot.material and slot.material.get('_genshin_equipment')
                       for slot in mesh.material_slots)):
            print(f'Keeping part mesh intact (skipping material separation): {mesh.name}')
            return
        if len(mesh.material_slots) > 1:
            separated_materials = []
            for material_slot in mesh.material_slots:
                bpy.context.view_layer.objects.active = mesh
                expected_mesh_name = material_slot.material.name.rsplit(' ')[-1]
                expected_mesh = bpy.data.objects.get(expected_mesh_name)
                if not expected_mesh or expected_mesh != mesh:
                    # Only record on SUCCESS: a failed separation ("Nothing
                    # selected") must keep its slot, otherwise its faces get
                    # orphaned onto a wrong material (ex. Dress mesh Body01 /
                    # Dress01 / Crystal01 faces ending up on Dress).
                    if self.__separate_material_from_mesh(mesh, material_slot, expected_mesh_name):
                        separated_materials += [material_slot.material]

            # If we've separated all of the materials from the mesh, delete the original mesh
            if len(separated_materials) == len(mesh.material_slots):
                bpy.data.objects.remove(mesh)
            else:
                self.__remove_material_slots(mesh, separated_materials)

    def __separate_material_from_mesh(self, mesh, material_slot, new_mesh_name):
        print(f'Separating material for: {material_slot.material.name} from {mesh.name}')
        # Reset selection/object state (a previous join leaves stale active
        # object and selection, which made material_slot_select select nothing
        # and the separation fail with "Nothing selected").
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        # Isolate selection: a previous join leaves several objects selected,
        # which puts multiple objects in Edit mode and material_slot_select
        # ends up selecting nothing ("Nothing selected" on Dress Body01/Dress01).
        try:
            bpy.ops.object.select_all(action='DESELECT')
        except Exception:
            pass

        was_hidden = False
        try:
            was_hidden = mesh.hide_get()
            if was_hidden:
                mesh.hide_set(False)
        except Exception:
            pass

        was_hide_vp = getattr(mesh, "hide_viewport", False)
        if was_hide_vp:
            try:
                mesh.hide_viewport = False
            except Exception:
                pass

        bpy.context.view_layer.objects.active = mesh
        try:
            mesh.select_set(True)
        except Exception:
            pass

        try:
            bpy.ops.object.mode_set(mode='EDIT')
        except RuntimeError as error:
            print(f'Cannot enter EDIT mode on {mesh.name}: {error}')
            if was_hidden:
                try:
                    mesh.hide_set(True)
                except Exception:
                    pass
            if was_hide_vp:
                try:
                    mesh.hide_viewport = True
                except Exception:
                    pass
            return False

        try:
            bpy.ops.mesh.select_all(action='DESELECT')
        except Exception:
            pass
        mesh.active_material_index = mesh.material_slots.get(material_slot.material.name).slot_index
        bpy.ops.object.material_slot_select()
        try:
            bpy.ops.mesh.separate(type='SELECTED')
        except RuntimeError as error:
            print(f'Skipping, failed to separate material for: {material_slot.material.name} from {mesh.name}')
            print(error)
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
            if was_hidden:
                try:
                    mesh.hide_set(True)
                except Exception:
                    pass
            if was_hide_vp:
                try:
                    mesh.hide_viewport = True
                except Exception:
                    pass
            return False
        bpy.ops.object.mode_set(mode='OBJECT')
        if was_hidden:
            try:
                mesh.hide_set(True)
            except Exception:
                pass
        if was_hide_vp:
            try:
                mesh.hide_viewport = True
            except Exception:
                pass

        # OR-check added for Blender < 4.1 where the separated mesh name is different than the parent mesh name
        # Body [Mesh] --(Hair Material Selected)--> Body.001 [Mesh] (Blender >= 4.1)
        # Body [Mesh] --(Hair Material Selected)--> Hair.001 [Mesh] (Blender <  4.0)
        new_separated_mesh = bpy.data.objects.get(f'{mesh.name}.001') or bpy.data.objects.get(f'{new_mesh_name}.001')
        new_mesh_name_mesh = bpy.data.objects.get(new_mesh_name)

        # Clean the separated mesh of any other materials
        self.__remove_material_slots(new_separated_mesh, [material_slot.material], exclude=True)

        if not new_mesh_name_mesh:
            print(f'Renaming {new_separated_mesh.name} to {new_mesh_name}')
            new_separated_mesh.name = new_mesh_name
            # The split inherits the temporary visibility used for Edit mode.
            # Hidden effect parts must remain hidden after setup as well.
            new_separated_mesh.hide_set(was_hidden)
            new_separated_mesh.hide_viewport = was_hide_vp
            return new_separated_mesh
        else:
            # Join meshes
            bpy.ops.object.select_all(action='DESELECT')
            new_separated_mesh.select_set(True)
            new_mesh_name_mesh.select_set(True)
            bpy.context.view_layer.objects.active = new_mesh_name_mesh
            print(f'Joining {new_separated_mesh} to {new_mesh_name_mesh}')
            bpy.ops.object.join()
            # The joined mesh must keep the name of the material just merged in,
            # NOT slot[0] (ex. joining Dress faces into the Dress mesh renamed it
            # to "Body" because slot[0] was Body, orphaning every later "Dress"
            # lookup and leaving Body/Body01 faces on wrong meshes).
            renamed_mesh_name = material_slot.material.name.rsplit(' ')[-1]
            print(f'Renaming {new_mesh_name_mesh.name} to {renamed_mesh_name}')
            new_mesh_name_mesh.name = renamed_mesh_name
            return True


    def __remove_material_slots(self, mesh, materials, exclude=False):
        # Separation already returned to Object mode. Use the data API here:
        # the active source may have had its hidden state restored, making
        # mode_set/material_slot_remove fail even for another visible mesh.
        # Snapshot face -> material BEFORE removing slots: Blender shifts
        # polygon material_index down on slot removal without remapping faces
        # of the removed slot, so surviving faces would point at wrong
        # materials (ex. Body faces rendering with Body01).
        mesh_data = mesh.data
        face_materials = [None] * len(mesh_data.polygons)
        try:
            slot_mats = [s.material for s in mesh.material_slots]
            for poly in mesh_data.polygons:
                try:
                    face_materials[poly.index] = slot_mats[poly.material_index] if 0 <= poly.material_index < len(slot_mats) else None
                except Exception:
                    face_materials[poly.index] = None
        except Exception:
            face_materials = []
        # Reversing is IMPORTANT in order to avoid index errors while removing during runtime
        for slot_index in reversed(range(len(mesh.material_slots))):
            material_slot_material = mesh.material_slots[slot_index]
            if (not exclude and material_slot_material.material in materials) or (exclude and material_slot_material.material not in materials):
                print(f'Removing material: {getattr(material_slot_material.material, "name", None)} from {mesh.name}')
                mesh_data.materials.pop(index=slot_index)
        # Remap surviving faces back to their original materials
        if face_materials:
            try:
                new_slot_mats = [s.material for s in mesh.material_slots]
                for poly in mesh_data.polygons:
                    try:
                        orig_mat = face_materials[poly.index]
                    except Exception:
                        continue
                    if orig_mat is None:
                        continue
                    try:
                        if poly.material_index < len(new_slot_mats) and new_slot_mats[poly.material_index] == orig_mat:
                            continue
                    except Exception:
                        pass
                    try:
                        new_index = new_slot_mats.index(orig_mat)
                    except ValueError:
                        continue
                    try:
                        poly.material_index = new_index
                    except Exception:
                        continue
            except Exception:
                pass

    '''
    Very targeted method for disabling outlines on Paimon's cloak
    May require refactoring if used for other purposes.
    '''
    def __disable_outlines(self, mesh, modifier, character_names):
        for material_slot in mesh.material_slots:
            material = material_slot.material
            if not material or not getattr(material, 'node_tree', None):
                continue
            for character_name in character_names:
                vfx_node = material.node_tree.nodes.get(self.texture_node_names.VFX_DIFFUSE)
                img_name = getattr(getattr(vfx_node, 'image', None), 'name', '')
                if material.name == self.material_names.STAR_CLOAK and (
                    character_name.lower() in img_name.lower() or
                    character_name.lower() in mesh.name.lower() or
                    character_name.lower() in material.name.lower() or
                    any(character_name.lower() in o.name.lower() for o in bpy.data.objects)
                ):
                    set_modifier_property(modifier, self.TOGGLE_OUTLINES_SOCKET, False)

    def __connect_shader_node_to_vfx_node(self, material, starcloak_types: List[StarCloakTypes]):
        MAIN_SHADER_NODE_NAME = f'{self.shader_node_names.BODY_SHADER}.001'
        MAIN_SHADER_OUTPUT_NAME = self.shader_node_names.BODY_SHADER_OUTPUT
        VFX_SHADER_NODE_NAME = self.shader_node_names.VFX_SHADER
        VFX_SHADER_INPUT_NAME = self.shader_node_names.VFX_SHADER_INPUT

        vfx_shader_node = material.node_tree.nodes.get(VFX_SHADER_NODE_NAME)
        if not vfx_shader_node:
            return
        star_cloak_input = vfx_shader_node.inputs.get(self.shader_node_names.STAR_CLOAK_TYPE)
        if not star_cloak_input:
            return
        for starcloak_type in starcloak_types:
            if star_cloak_input.default_value == starcloak_type.value:
                self.__connect_main_shader_to_vfx_shader(material, MAIN_SHADER_NODE_NAME, MAIN_SHADER_OUTPUT_NAME, VFX_SHADER_NODE_NAME, VFX_SHADER_INPUT_NAME)
                vfx_main_shader = material.node_tree.nodes.get(MAIN_SHADER_NODE_NAME)
                if vfx_main_shader:
                    vfx_main_shader.mute = False

    def __connect_main_shader_to_vfx_shader(self, 
                                            material, 
                                            main_shader_node_name, 
                                            main_shader_output_name, 
                                            vfx_shader_node_name, 
                                            vfx_shader_input_name
                                            ):
        nt = material.node_tree
        main_shader_node = nt.nodes.get(main_shader_node_name)
        vfx_shader_node = nt.nodes.get(vfx_shader_node_name)
        if not vfx_shader_node:
            return

        if not main_shader_node:
            body_mat = bpy.data.materials.get(self.material_names.BODY)
            body_template = body_mat.node_tree.nodes.get(self.shader_node_names.BODY_SHADER) if body_mat and body_mat.node_tree else None
            body_ng = getattr(body_template, 'node_tree', None) or bpy.data.node_groups.get('HoYoverse - GI Body')
            if not body_ng:
                return
            main_shader_node = nt.nodes.new('ShaderNodeGroup')
            main_shader_node.name = main_shader_node_name
            main_shader_node.node_tree = body_ng
            main_shader_node.location = (vfx_shader_node.location.x - 350, vfx_shader_node.location.y - 250)

            gp = nt.nodes.get('Global Properties')
            if gp:
                for out_s in gp.outputs:
                    if out_s.name in main_shader_node.inputs:
                        nt.links.new(out_s, main_shader_node.inputs[out_s.name])
                    elif out_s.name == 'Sharp Lit Colour' and 'Sharp Light Colour' in main_shader_node.inputs:
                        nt.links.new(out_s, main_shader_node.inputs['Sharp Light Colour'])
                    elif out_s.name == 'Soft Lit Colour' and 'Soft Light Colour' in main_shader_node.inputs:
                        nt.links.new(out_s, main_shader_node.inputs['Soft Light Colour'])

            uv_lerp = nt.nodes.get('UV Lerp')
            if uv_lerp and 'UV' in main_shader_node.inputs:
                nt.links.new(uv_lerp.outputs[0], main_shader_node.inputs['UV'])

            diffuse = nt.nodes.get('Glass_Diffuse') or nt.nodes.get('Main_Diffuse')
            if diffuse:
                if 'Diffuse Color' in main_shader_node.inputs:
                    nt.links.new(diffuse.outputs['Color'], main_shader_node.inputs['Diffuse Color'])
                if 'Diffuse Alpha' in main_shader_node.inputs:
                    nt.links.new(diffuse.outputs['Alpha'], main_shader_node.inputs['Diffuse Alpha'])

        output = main_shader_node.outputs.get(main_shader_output_name) or (main_shader_node.outputs[0] if main_shader_node.outputs else None)
        input = vfx_shader_node.inputs.get(vfx_shader_input_name)
        if output and input:
            nt.links.new(output, input)

def configure_hsr_hair_transparency():
    """
    HSR import defaults: Dithered hair and inverted-hull outlines.

    Camera backface culling belongs only on the outline material. Eye Through
    Hair switches both materials to Blended when the user adds that effect.
    Older Eevee versions use Alpha Hashed for these import defaults.
    """
    processed = set()
    hair_keywords = ('hair', 'pelo', 'bangs')
    outline_keywords = ('outline', '_ol')

    def apply_settings(mat, is_outline: bool):
        if not mat or mat.name in processed:
            return
        processed.add(mat.name)

        if hasattr(mat, "surface_render_method"):
            try:
                mat.surface_render_method = 'DITHERED'
            except Exception:
                pass
        elif hasattr(mat, "blend_method"):
            try:
                mat.blend_method = 'HASHED'
            except Exception:
                pass
        mat.use_backface_culling = is_outline
        if hasattr(mat, "use_transparent_shadow"):
            mat.use_transparent_shadow = True
        if hasattr(mat, "use_transparency_overlap"):
            try:
                mat.use_transparency_overlap = False
            except Exception:
                pass

    # 1. Check mesh objects in scene
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH':
            is_hair_obj = any(h in obj.name.lower() for h in hair_keywords)
            is_outline_obj = any(ol in obj.name.lower() for ol in outline_keywords)
            if is_hair_obj:
                for slot in obj.material_slots:
                    if slot.material:
                        is_mat_outline = is_outline_obj or any(ol in slot.material.name.lower() for ol in outline_keywords)
                        apply_settings(slot.material, is_outline=is_mat_outline)

    # 2. Check scoped character materials and outline materials
    seen_ids = set()
    for mat in iter_scoped_materials() + iter_scoped_outline_materials():
        if id(mat) in seen_ids:
            continue
        seen_ids.add(id(mat))
        m_low = mat.name.lower()
        if any(h in m_low for h in hair_keywords):
            is_mat_outline = any(ol in m_low for ol in outline_keywords)
            apply_settings(mat, is_outline=is_mat_outline)


# Alias for backward compatibility
configure_hsr_hair_outlines_transparency = configure_hsr_hair_transparency


class HonkaiStarRailGeometryNodesSetup(GameGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []

    def __init__(self, blender_operator, context, material_names, outline_node_group_names):
        super().__init__(blender_operator, context)
        self.material_names = material_names
        self.outlines_node_group_names = outline_node_group_names

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)
        for mesh_name in meshes_to_create_outlines_on:
            for object_name, object_data in bpy.context.scene.objects.items():
                object_name_matches = (
                    mesh_name.lower() == object_name.lower()
                    or object_name.lower().startswith(f"{mesh_name.lower()}.")
                    or f'_{mesh_name.lower()}' in object_name.lower()
                    or object_name.lower().startswith(f"{mesh_name.lower()}_")
                )
                if object_data.type == 'MESH' and object_name_matches:
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'Face' in mesh_name and 'Face_Mask' not in mesh_name]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)
        self.apply_hsr_hair_cleanup_and_vertex_paint()
        self.configure_hair_outlines_transparency()

    def configure_hair_outlines_transparency(self):
        configure_hsr_hair_outlines_transparency()

    def set_up_modifier_default_values(self, modifier, mesh):
        super().set_up_modifier_default_values(modifier, mesh)
        self.compensate_outline_scale(modifier, mesh)

    def compensate_outline_scale(self, modifier, mesh):
        """Scale outline offsets for non-meter characters.

        The outline node group displaces vertices in mesh-local units, so on
        centimeter-scale characters (armature at 0.01, e.g. Cerydra/Cyrene)
        the default thickness/depth produce a ~100x too thin, invisible
        outline. Dividing by the mesh's effective world scale restores the
        intended world-space width. Meter-scale characters divide by 1.0
        (no-op). Assignment (not *=) keeps re-running the setup idempotent,
        and compensation is refreshed after rigging if it applies that scale.
        """
        scale = get_mesh_world_scale(mesh)
        mesh['gacha_hsr_outline_scale'] = scale
        if abs(scale - 1.0) < 1e-3:
            return
        # Always derive from the class defaults (not the live value) so that
        # re-running the setup is idempotent instead of compounding.
        try:
            set_modifier_property(modifier, OUTLINE_THICKNESS_INPUT,
                                  self.DEFAULT_OUTLINE_THICKNESS / scale)
        except Exception as ex:
            print(f"[HSR outlines] Notice: could not scale outline thickness on {mesh.name}: {ex}")
        try:
            set_modifier_property(modifier, HSR_OUTLINE_DEPTH_OFFSET_INPUT,
                                  HSR_OUTLINE_DEFAULT_DEPTH_OFFSET / scale)
        except Exception as ex:
            print(f"[HSR outlines] Notice: could not scale outline depth offset on {mesh.name}: {ex}")

    def apply_hsr_hair_cleanup_and_vertex_paint(self):
        hair_objs = [
            obj for obj in bpy.context.scene.objects
            if obj.type == 'MESH'
            and 'hair' in obj.name.lower()
            and not any(k in obj.name.lower() for k in ("lightpanel", "colorwheel", "wgt"))
            and not obj.name.startswith("WGT-")
        ]
        for obj in hair_objs:
            mesh = obj.data

            col_layer = mesh.color_attributes.get('Col') or mesh.color_attributes.get('Color')
            original_colors_by_pos = {}
            
            if col_layer and hasattr(col_layer, "data"):
                if col_layer.domain == 'POINT':
                    for v_idx, el in enumerate(col_layer.data):
                        if v_idx < len(mesh.vertices):
                            v_co = mesh.vertices[v_idx].co
                            pos_key = (round(v_co.x, 3), round(v_co.y, 3), round(v_co.z, 3))
                            original_colors_by_pos[pos_key] = (el.color[0], el.color[1], el.color[2], el.color[3])
                elif col_layer.domain == 'CORNER':
                    for loop_idx, el in enumerate(col_layer.data):
                        if loop_idx < len(mesh.loops):
                            v_idx = mesh.loops[loop_idx].vertex_index
                            v_co = mesh.vertices[v_idx].co
                            pos_key = (round(v_co.x, 3), round(v_co.y, 3), round(v_co.z, 3))
                            original_colors_by_pos[pos_key] = (el.color[0], el.color[1], el.color[2], el.color[3])

            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

            try:
                bpy.ops.object.select_all(action='DESELECT')
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
            except Exception:
                pass

            try:
                bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            except Exception:
                pass

            try:
                bpy.context.view_layer.objects.active = obj
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='SELECT')
                try:
                    bpy.ops.mesh.remove_doubles(threshold=0.0001)
                except Exception:
                    pass
                try:
                    bpy.ops.mesh.clear_sharp()
                except Exception:
                    pass
                try:
                    bpy.ops.mesh.delete_loose()
                    bpy.ops.mesh.dissolve_degenerate()
                except Exception:
                    pass
                try:
                    bpy.ops.mesh.normals_make_consistent(inside=False)
                except Exception:
                    pass
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                if bpy.context.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')

            attr_names_to_remove = []
            for attr in list(mesh.attributes):
                aname = attr.name
                if (aname in ["N", "custom_normals", "corner_normal", "split_normals"] or "normal" in aname.lower()) and not getattr(attr, "is_internal", False):
                    attr_names_to_remove.append(aname)

            for name in attr_names_to_remove:
                target_attr = mesh.attributes.get(name)
                if target_attr:
                    try:
                        mesh.attributes.remove(target_attr)
                    except Exception:
                        pass

            if hasattr(mesh, "clear_custom_normals"):
                try:
                    mesh.clear_custom_normals()
                except Exception:
                    pass

            for e in mesh.edges:
                e.use_edge_sharp = False

            for p in mesh.polygons:
                p.use_smooth = True

            if len(mesh.vertices) > 0:
                world_verts_z = [(obj.matrix_world @ v.co).z for v in mesh.vertices]
                min_z = min(world_verts_z)
                max_z = max(world_verts_z)
                height_range = max_z - min_z
                cutoff_z = min_z + (height_range * 0.45)

                col_layer = mesh.color_attributes.get('Col') or mesh.color_attributes.get('Color')
                if not col_layer:
                    col_layer = mesh.color_attributes.new(name='Col', type='FLOAT_COLOR', domain='POINT')

                if hasattr(col_layer, "data"):
                    if col_layer.domain == 'POINT':
                        for i, el in enumerate(col_layer.data):
                            if i < len(mesh.vertices):
                                v_co = mesh.vertices[i].co
                                v_z = (obj.matrix_world @ v_co).z
                                pos_key = (round(v_co.x, 3), round(v_co.y, 3), round(v_co.z, 3))
                                
                                if v_z >= cutoff_z and pos_key in original_colors_by_pos:
                                    el.color = (*original_colors_by_pos[pos_key][:3], el.color[3])
                                else:
                                    # StellarToon reads alpha as the outline width mask.
                                    # Cleaning the shading RGB must preserve authored width.
                                    el.color = (1.0, 1.0, 1.0, el.color[3])
                    elif col_layer.domain == 'CORNER':
                        for i, el in enumerate(col_layer.data):
                            if i < len(mesh.loops):
                                v_idx = mesh.loops[i].vertex_index
                                v_co = mesh.vertices[v_idx].co
                                v_z = (obj.matrix_world @ v_co).z
                                pos_key = (round(v_co.x, 3), round(v_co.y, 3), round(v_co.z, 3))
                                
                                if v_z >= cutoff_z and pos_key in original_colors_by_pos:
                                    el.color = (*original_colors_by_pos[pos_key][:3], el.color[3])
                                else:
                                    el.color = (1.0, 1.0, 1.0, el.color[3])

            mesh.update()

    def create_geometry_nodes_modifier(self, mesh_name):
        if any(ign in mesh_name.lower() for ign in ['eyestar', 'eye_star', 'eye star', 'eyespecular', 'eye_specular']):
            return None
        mesh = bpy.context.scene.objects.get(mesh_name) or bpy.data.objects.get(mesh_name)
        if not mesh:
            return None
        non_outline_mats = [
            s.material for s in mesh.material_slots
            if s and s.material and 'outline' not in s.material.name.lower()
        ]
        if non_outline_mats and all(_is_pgr_transparent_material(m) for m in non_outline_mats):
            return None

        for outlines_node_group_name in self.outlines_node_group_names:
            outlines_node_group = bpy.data.node_groups.get(outlines_node_group_name)
            geometry_nodes_modifier = mesh.modifiers.get(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}')

            if not outlines_node_group or outlines_node_group.bl_idname != 'GeometryNodeTree':
                continue

            if not geometry_nodes_modifier:
                geometry_nodes_modifier = mesh.modifiers.new(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}', 'NODES')
                geometry_nodes_modifier.node_group = outlines_node_group
                self.set_up_modifier_default_values(geometry_nodes_modifier, mesh)
            if mesh.name == 'Face_Eye' or mesh.name.startswith('Face_Eye.'):
                self.disable_face_eye_outlines(geometry_nodes_modifier)
        return geometry_nodes_modifier


class StellarToonGeometryNodesSetup(HonkaiStarRailGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []
    LIGHTDIR_OUTPUT_ATTRIBUTE = 'Output_7_attribute_name'
    HEADFORWARD_OUTPUT_ATTRIBUTE = 'Output_8_attribute_name'
    HEADUP_OUTPUT_ATTRIBUTE = 'Output_9_attribute_name'

    def __init__(self, blender_operator, context, material_names, outline_node_group_names, light_vector_node_group_names):
        super().__init__(blender_operator, context, material_names, outline_node_group_names)
        self.material_names = material_names
        self.outlines_node_group_names = outline_node_group_names
        self.light_vectors_node_group_names = light_vector_node_group_names or []

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)

        from setup_wizard.character_rig_setup.lighting_panel_setup import (
            HSR_LIGHT_PANEL_GN_NAME,
            HSR_LIGHT_PANEL_MODIFIER_NAME,
        )
        lp_gn = bpy.data.node_groups.get(HSR_LIGHT_PANEL_GN_NAME)

        def _is_lp_or_wgt_mesh(obj):
            o_low = obj.name.lower()
            return (
                any(k in o_low for k in (
                    "colorwheel", "colorpicker", "slider", "origin-rim",
                    "lightpanel", "selector", "wgtplane", "face widget",
                    "limitdistance", "facerig", "wgt", "controls", "panel",
                ))
                or obj.name.startswith("WGT-")
            )

        if self.light_vectors_node_group_names:
            armatures = [obj for obj in bpy.context.selected_objects if obj.type == 'ARMATURE' and 'lighting panel' not in obj.name.lower()]
            if not armatures:
                armatures = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE' and 'lighting panel' not in obj.name.lower()]
            character_armature = armatures[0] if armatures else [obj for obj in bpy.data.objects if obj.type == 'ARMATURE'][0]
            character_armature_mesh_names = [
                obj.name for obj in character_armature.children
                if obj.type == 'MESH' and not _is_lp_or_wgt_mesh(obj)
            ]
            for mesh_name in character_armature_mesh_names:  # It is important that this is created and placed before Outlines!!
                for object_name, object_data in bpy.context.scene.objects.items():
                    if object_data.type == 'MESH' and not _is_lp_or_wgt_mesh(object_data) and (mesh_name == object_name or f'_{mesh_name}' in object_name):
                        light_vectors_modifier = self.create_light_vectors_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                        self.__set_light_vectors_default_output_attributes(light_vectors_modifier)
                        if lp_gn:
                            self.__setup_hsr_light_panel_modifier(object_data, lp_gn, HSR_LIGHT_PANEL_MODIFIER_NAME)
        for mesh_name in meshes_to_create_outlines_on:
            for object_name, object_data in bpy.context.scene.objects.items():
                if object_data.type != 'MESH' or _is_lp_or_wgt_mesh(object_data):
                    continue
                object_name_matches = (
                    mesh_name.lower() == object_name.lower()
                    or object_name.lower().startswith(f"{mesh_name.lower()}.")
                    or f'_{mesh_name.lower()}' in object_name.lower()
                    or object_name.lower().startswith(f"{mesh_name.lower()}_")
                )
                if object_name_matches:
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'Face' in mesh_name and 'Face_Mask' not in mesh_name]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)
        self.apply_hsr_hair_cleanup_and_vertex_paint()
        self.configure_hair_outlines_transparency()

    def __setup_hsr_light_panel_modifier(self, obj, lp_gn, mod_name):
        mod = next(
            (m for m in obj.modifiers if m.type == 'NODES' and (m.name == mod_name or (m.node_group and m.node_group.name == lp_gn.name))),
            None,
        )
        if not mod:
            mod = obj.modifiers.new(name=mod_name, type='NODES')
        mod.node_group = lp_gn

        socket_mapping = {
            "Ambient Color Wheel": "ColorWheel-Ambient",
            "Ambient Color Picker": "ColorPicker-Ambient",
            "Lit Color Wheel": "ColorWheel-Lit",
            "Lit Color Picker": "ColorPicker-Lit",
            "Shadow Color Wheel": "ColorWheel-Shadow",
            "Shadow Color Picker": "ColorPicker-Shadow",
            "Rim Lit Color Wheel": "ColorWheel-RimLit",
            "Rim Lit Color Picker": "ColorPicker-RimLit",
            "Rim Shadow Color Wheel": "ColorWheel-RimShadow",
            "Rim Shadow Color Picker": "ColorPicker-RimShadow",
            "Rim X Size Origin": "Origin-RimX",
            "Rim X Size Slider": "Slider-RimX",
            "Rim Y Size Origin": "Origin-RimY",
            "Rim Y Size Slider": "Slider-RimY",
            "Socket_0": "ColorWheel-Ambient",
            "Socket_1": "ColorPicker-Ambient",
            "Socket_2": "ColorWheel-Lit",
            "Socket_3": "ColorPicker-Lit",
            "Socket_4": "ColorWheel-Shadow",
            "Socket_5": "ColorPicker-Shadow",
            "Socket_6": "ColorWheel-RimLit",
            "Socket_7": "ColorPicker-RimLit",
            "Socket_8": "ColorWheel-RimShadow",
            "Socket_9": "ColorPicker-RimShadow",
            "Socket_26": "Origin-RimX",
            "Socket_27": "Slider-RimX",
            "Socket_28": "Origin-RimY",
            "Socket_29": "Slider-RimY",
        }
        for socket_name, target_name in socket_mapping.items():
            target_obj = bpy.data.objects.get(target_name)
            if target_obj:
                set_modifier_property(mod, socket_name, target_obj)

        # Leave lightDir/headForward/headUp attribute names empty so HSR's Light Vectors stays authoritative.
        clear_outputs = ("Output_2", "Output_7", "Output_8", "lightDir", "headForward", "headUp")
        outputs = get_modifier_outputs(mod)
        for sock_ident in clear_outputs:
            set_modifier_property(mod, f"{sock_ident}_attribute_name", "")
            if outputs is not None:
                if hasattr(outputs, "keys") and sock_ident in outputs.keys():
                    set_property_field(outputs[sock_ident], "attribute_name", "")
                elif hasattr(outputs, sock_ident):
                    set_property_field(getattr(outputs, sock_ident), "attribute_name", "")

        lp_output_mapping = {
            "Socket_10": "Ambient",
            "Socket_11": "Lit",
            "Socket_12": "Shadow",
            "Socket_13": "RimLit",
            "Socket_14": "RimShadow",
            "Socket_30": "Rim",
            "Ambient": "Ambient",
            "Lit": "Lit",
            "Shadow": "Shadow",
            "Rim Lit": "RimLit",
            "Rim Shadow": "RimShadow",
            "Rim": "Rim",
        }
        for sock_ident, attr_name in lp_output_mapping.items():
            set_modifier_property(mod, sock_ident, attr_name)
            set_modifier_property(mod, f"{sock_ident}_attribute_name", attr_name)
            if outputs is not None:
                if hasattr(outputs, "keys") and sock_ident in outputs.keys():
                    set_property_field(outputs[sock_ident], "attribute_name", attr_name)
                elif hasattr(outputs, sock_ident):
                    set_property_field(getattr(outputs, sock_ident), "attribute_name", attr_name)

    def __set_light_vectors_default_output_attributes(self, light_vectors_modifier):
        set_modifier_property(light_vectors_modifier, self.LIGHTDIR_OUTPUT_ATTRIBUTE, 'lightDir')
        set_modifier_property(light_vectors_modifier, self.HEADFORWARD_OUTPUT_ATTRIBUTE, 'headForward')
        set_modifier_property(light_vectors_modifier, self.HEADUP_OUTPUT_ATTRIBUTE, 'headUp')

    def create_geometry_nodes_modifier(self, mesh_name):
        modifier = super().create_geometry_nodes_modifier(mesh_name)
        if modifier:
            from setup_wizard.utils.hsr_face_outlines import configure_face_outlines
            configure_face_outlines(self.context, bpy.data.objects[mesh_name], modifier)
        return modifier


def _is_pgr_transparent_material(mat) -> bool:
    if not mat:
        return False
    if getattr(mat, 'surface_render_method', None) == 'BLENDED':
        return True
    if getattr(mat, 'blend_method', None) == 'BLEND':
        return True
    nt = getattr(mat, 'node_tree', None)
    if nt:
        if nt.nodes.get('EyeShadow_Mix') is not None:
            return True
        for node in nt.nodes:
            if node.type == 'GROUP' and 'Enable Alpha' in node.inputs:
                if node.inputs['Enable Alpha'].default_value >= 0.5:
                    return True
    return False


class PunishingGrayRavenGeometryNodesSetup(V3_GenshinImpactGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []
    MESH_IGNORE_LIST = [
        JaredNytsPunishingGrayRavenShaderMaterialNames.EYE
    ]

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = JaredNytsPunishingGrayRavenShaderMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.V3_JAREDNYTS_PGR_OUTLINES

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)
        armatures = [obj for obj in bpy.context.selected_objects if obj.type == 'ARMATURE']
        character_armature = armatures[0] if armatures else [obj for obj in bpy.data.objects if obj.type == 'ARMATURE'][0]
        character_armature_mesh_names = [obj.name for obj in character_armature.children if obj.type == 'MESH']

        for mesh_name in character_armature_mesh_names:  # It is important that this is created and placed before Outlines!!
            for object_name, object_data in bpy.context.scene.objects.items():
                if object_data.type == 'MESH' and (mesh_name == object_name or f'_{mesh_name}' in object_name):
                    self.create_light_vectors_modifier(f'{object_name}{BODY_PART_SUFFIX}')

        local_mesh_names_to_create_geometry_nodes_on = [
            mesh.name for mesh in bpy.data.meshes if [
                material for material in mesh.materials if material and material.name.startswith(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX)
            ]
        ]
        local_mesh_names_to_create_geometry_nodes_on = [
            mesh_name for mesh_name in local_mesh_names_to_create_geometry_nodes_on if 
                mesh_name not in self.MESH_IGNORE_LIST and
                'Alpha' not in mesh_name
        ]
        for mesh_name in [item for item in local_mesh_names_to_create_geometry_nodes_on]:
            for object_name, object_data in bpy.context.scene.objects.items():
                if object_data.type == 'MESH' and (mesh_name.lower() in object_name.lower()):
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'face' in mesh_name.lower()]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)

    def create_geometry_nodes_modifier(self, mesh_name):
        mesh = bpy.context.scene.objects[mesh_name]
        non_outline_mats = [
            s.material for s in mesh.material_slots
            if s and s.material and 'outline' not in s.material.name.lower()
        ]
        if non_outline_mats and all(_is_pgr_transparent_material(m) for m in non_outline_mats):
            return None

        for outlines_node_group_name in self.outlines_node_group_names:
            outlines_node_group = bpy.data.node_groups.get(outlines_node_group_name)
            geometry_nodes_modifier = mesh.modifiers.get(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}')

            if not outlines_node_group:
                continue

            if not geometry_nodes_modifier:
                geometry_nodes_modifier = mesh.modifiers.new(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}', 'NODES')
                geometry_nodes_modifier.node_group = outlines_node_group
                self.set_up_modifier_default_values(geometry_nodes_modifier, mesh)
            if mesh.name == 'Face_Eye' or mesh.name.startswith('Face_Eye.'):
                self.disable_face_eye_outlines(geometry_nodes_modifier)
        return geometry_nodes_modifier

    def set_up_modifier_default_values(self, modifier, mesh):
        set_modifier_property(modifier, self.BASE_GEOMETRY_INPUT, True)
        set_modifier_property(modifier, self.USE_VERTEX_COLORS_INPUT, True)
        set_modifier_property(modifier, self.OUTLINE_THICKNESS_INPUT, 0.1)

        # V2
        self.DEFAULT_OUTLINE_THICKNESS = 0.1
        GenshinImpactGeometryNodesSetup.set_up_modifier_default_values(self, modifier, mesh)

        # V3
        # outline_to_material_mapping = {
        #     'Hair': (NAME_OF_OUTLINE_1_MASK_INPUT, NAME_OF_OUTLINE_1_MATERIAL_INPUT),
        #     'Hair01': (NAME_OF_OUTLINE_1_MASK_INPUT, NAME_OF_OUTLINE_1_MATERIAL_INPUT),
        #     'Body': (NAME_OF_OUTLINE_2_MASK_INPUT, NAME_OF_OUTLINE_2_MATERIAL_INPUT),
        #     'Face': (NAME_OF_OUTLINE_3_MASK_INPUT, NAME_OF_OUTLINE_3_MATERIAL_INPUT),
        #     'Down': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),  # Dress slot
        #     'Cloth': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),  # Dress slot
        #     'Clothes': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),  # Dress slot
        #     'Cloth01': (NAME_OF_OUTLINE_4_MASK_INPUT, NAME_OF_OUTLINE_4_MATERIAL_INPUT),  # Dress slot
        #     'Cloth02': (NAME_OF_DRESS2_MASK_INPUT, NAME_OF_DRESS2_MATERIAL_INPUT),
        #     'Hair02': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        #     'Upper': (NAME_OF_OUTLINE_OTHER_MASK_INPUT, NAME_OF_OUTLINE_OTHER_MATERIAL_INPUT),
        # }

        # for input_name, (material_input_accessor, outline_material_input_accessor) in outline_to_material_mapping.items():
        #     material_name = f'{self.material_names.MATERIAL_PREFIX}{input_name}'
        #     outline_material_name = f'{self.material_names.MATERIAL_PREFIX}{input_name} Outlines'

        #     if bpy.data.materials.get(material_name) and bpy.data.materials.get(outline_material_name):
        #         modifier[material_input_accessor] = bpy.data.materials.get(material_name)
        #         modifier[outline_material_input_accessor] = bpy.data.materials.get(outline_material_name)


class V2_PunishingGrayRavenGeometryNodesSetup(GameGeometryNodesSetup):
    GEOMETRY_NODES_MATERIAL_IGNORE_LIST = []
    MESH_IGNORE_LIST = []
    DEFAULT_OUTLINE_THICKNESS = 0.1

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = JaredNytsPunishingGrayRavenShaderMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.V2_JAREDNYTS_PGR_OUTLINES
        self.light_vectors_node_group_names = OutlineNodeGroupNames.V3_LIGHT_VECTORS_GEOMETRY_NODES  # support V3 Light Vectors w/ V2 Outlines

    def setup_geometry_nodes(self):
        self.clone_outlines(self.material_names)
        armatures = [obj for obj in bpy.context.selected_objects if obj.type == 'ARMATURE']
        character_armature = armatures[0] if armatures else [obj for obj in bpy.data.objects if obj.type == 'ARMATURE'][0]
        character_armature_mesh_names = [obj.name for obj in character_armature.children if obj.type == 'MESH']

        for mesh_name in character_armature_mesh_names:  # It is important that this is created and placed before Outlines!!
            for object_name, object_data in bpy.context.scene.objects.items():
                if object_data.type == 'MESH' and (mesh_name == object_name or f'_{mesh_name}' in object_name):
                    self.create_light_vectors_modifier(f'{object_name}{BODY_PART_SUFFIX}')

        local_mesh_names_to_create_geometry_nodes_on = [
            mesh.name for mesh in bpy.data.meshes if [
                material for material in mesh.materials if material and material.name.startswith(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX)
            ]
        ]
        local_mesh_names_to_create_geometry_nodes_on = [
            mesh_name for mesh_name in local_mesh_names_to_create_geometry_nodes_on if 
                'Eye' not in mesh_name and
                'Alpha' not in mesh_name
        ]
        for mesh_name in [item for item in local_mesh_names_to_create_geometry_nodes_on]:
            for object_name, object_data in bpy.context.scene.objects.items():
                if object_data.type == 'MESH' and (mesh_name.lower() in object_name.lower()):
                    self.create_geometry_nodes_modifier(f'{object_name}{BODY_PART_SUFFIX}')
                    self.fix_meshes_by_setting_genshin_materials(object_name)

        face_meshes = [mesh for mesh_name, mesh in bpy.data.meshes.items() if 'face' in mesh_name.lower()]
        self.fix_face_outlines_by_reordering_material_slots(face_meshes)

    def create_geometry_nodes_modifier(self, mesh_name):
        if any(ign in mesh_name.lower() for ign in ['eyestar', 'eye_star', 'eye star', 'eyespecular', 'eye_specular']):
            return None
        mesh = bpy.context.scene.objects.get(mesh_name) or bpy.data.objects.get(mesh_name)
        if not mesh:
            return None
        non_outline_mats = [
            s.material for s in mesh.material_slots
            if s and s.material and 'outline' not in s.material.name.lower()
        ]
        if non_outline_mats and all(_is_pgr_transparent_material(m) for m in non_outline_mats):
            return None

        for outlines_node_group_name in self.outlines_node_group_names:
            outlines_node_group = bpy.data.node_groups.get(outlines_node_group_name)
            geometry_nodes_modifier = mesh.modifiers.get(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}')

            if not outlines_node_group:
                continue

            if not geometry_nodes_modifier:
                geometry_nodes_modifier = mesh.modifiers.new(f'{NAME_OF_GEOMETRY_NODES_MODIFIER} {mesh_name}', 'NODES')
                geometry_nodes_modifier.node_group = outlines_node_group
                self.set_up_modifier_default_values(geometry_nodes_modifier, mesh)
            if mesh.name == 'Face_Eye' or mesh.name.startswith('Face_Eye.'):
                self.disable_face_eye_outlines(geometry_nodes_modifier)
        return geometry_nodes_modifier


class ZenlessZoneZeroGeometryNodesSetup(GameGeometryNodesSetup):
    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)

    def setup_geometry_nodes(self):
        from setup_wizard.utils.zzz_kythera_lighting import is_kythera_vectors_group
        kythera_group_candidates = list(iter_scoped_node_groups(self.context))
        seen_ng_ids = {id(g) for g in kythera_group_candidates}
        for ng in iter_template_node_groups():
            if id(ng) not in seen_ng_ids:
                kythera_group_candidates.append(ng)
                seen_ng_ids.add(id(ng))
        for fallback_ng_name in ("Kythera's ZZZ Face Vectors", "Kythera Face Vectors"):
            ng = bpy.data.node_groups.get(fallback_ng_name)
            if ng is not None and id(ng) not in seen_ng_ids:
                kythera_group_candidates.append(ng)
                seen_ng_ids.add(id(ng))
        use_kythera_sun = (getattr(self.context.scene, 'zzz_shader_type', 'LEGACY') == 'KYTHERA'
                           and any(is_kythera_vectors_group(group) for group in kythera_group_candidates))
        if use_kythera_sun:
            from setup_wizard.utils.zzz_kythera_lighting import setup_kythera_lighting
            setup_kythera_lighting(self.context)
        suns_by_owner = {
            obj.get('zzz_kythera_owner'): obj
            for obj in self.context.scene.objects
            if obj.type == 'LIGHT' and obj.get('zzz_kythera_owner')
        }
        for obj in self.context.scene.objects:
            if obj.type == 'MESH':
                for mod in obj.modifiers:
                    if mod.type == 'NODES' and mod.node_group and mod.node_group.get('zzz_kythera_owner'):
                        owner = mod.node_group.get('zzz_kythera_owner')
                        if owner not in suns_by_owner:
                            obj_info = mod.node_group.nodes.get('Object Info')
                            sun_val = obj_info.inputs['Object'].default_value if obj_info and 'Object' in obj_info.inputs else None
                            if sun_val is not None:
                                suns_by_owner[owner] = sun_val
        light_vectors_gn = bpy.data.node_groups.get("Light Vectors")
        extra_fx_gn = bpy.data.node_groups.get("Extra FX Geonode")
        zzz_outlines_gn = bpy.data.node_groups.get("ZZZ Outlines")
        zzz_face_outlines_gn = bpy.data.node_groups.get("face_outlines")

        if self.blender_operator.game_type == GameType.ZENLESS_ZONE_ZERO.name:
            if not extra_fx_gn or not light_vectors_gn or not zzz_outlines_gn or not zzz_face_outlines_gn:
                try:
                    import os
                    from setup_wizard.import_order import get_shader_file_path
                    blend_path = get_shader_file_path(GameType.ZENLESS_ZONE_ZERO.name, 'outlines')
                    if blend_path and os.path.isfile(blend_path):
                        with bpy.data.libraries.load(blend_path, link=False) as (df, dt):
                            to_load = [ng for ng in ['Extra FX Geonode', 'Light Vectors', 'ZZZ Outlines', 'face_outlines'] if ng in df.node_groups and not bpy.data.node_groups.get(ng)]
                            if to_load:
                                dt.node_groups = to_load
                        extra_fx_gn = bpy.data.node_groups.get("Extra FX Geonode")
                        light_vectors_gn = bpy.data.node_groups.get("Light Vectors")
                        zzz_outlines_gn = bpy.data.node_groups.get("ZZZ Outlines")
                        zzz_face_outlines_gn = bpy.data.node_groups.get("face_outlines")
                except Exception as ex:
                    print(f"Notice loading ZZZ node groups in setup_geometry_nodes: {ex}")

        char_name = ""
        for ob in bpy.data.objects:
            if ob.type == 'ARMATURE' and "Rig" in ob.name:
                char_name = ob.name.replace("Rig", "")
                break

        # Find the main body object for drivers (bod)
        bod = None
        for obj in bpy.data.objects:
            if obj.type == 'MESH' and ("body_1" in obj.name.lower() or obj.name[-5:].lower() == "_body" or obj.name.endswith("Body1")):
                bod = obj
                break

        # Configure Armature Bone Collections for Light Panel vs Light Panel Extras
        for arm_obj in bpy.data.objects:
            if arm_obj.type == 'ARMATURE' and arm_obj.data:
                arm = arm_obj.data
                if hasattr(arm, "collections"):
                    if "Light Panel Extras" in arm.collections:
                        arm.collections["Light Panel Extras"].is_visible = False
                    if "Light Panel" in arm.collections:
                        arm.collections["Light Panel"].is_visible = True

        for obj in bpy.data.objects:
            if obj.type == 'MESH':
                o_lower = obj.name.lower()
                # Skip lighting panel widgets, facerig widgets, colorwheels, and UI meshes from receiving geometry nodes modifiers
                is_lp_or_wgt = any(k in o_lower for k in [
                    "colorwheel", "colorpicker", "slider", "origin-rim",
                    "lightpanel", "selector", "wgtplane",
                    "face widget", "limitdistance", "facerig", "wgt", "controls", "panel"
                ]) or obj.name.startswith("WGT-") or any(c.name.startswith("WGTS") or "wgt" in c.name.lower() or "facerig" in c.name.lower() for c in obj.users_collection)

                if is_lp_or_wgt:
                    obj.modifiers.clear()
                    if any(k in o_lower for k in ["colorwheel", "lightpanelwgt", "lightpanelselector", "wgtplane", "selectorwgt"]):
                        try:
                            obj.hide_viewport = False
                            obj.hide_render = True
                        except Exception:
                            pass
                    continue

                # Light Vectors
                # The lighting panel still needs its color attributes in V2.
                # Its direction input uses the real Sun, not the legacy empty.
                if light_vectors_gn:
                    mod = next((m for m in obj.modifiers if m.type == 'NODES' and (m.name.startswith("Light Vectors") or (m.node_group and ("Light Vectors" in m.node_group.name or "灯光矢量" in m.node_group.name)))), None)
                    if not mod:
                        mod = obj.modifiers.new(name="Light Vectors", type='NODES')
                        mod.node_group = light_vectors_gn
                    
                    socket_mapping = {
                        # Direction Empties
                        "Light Direction": "Light Direction",
                        "Head Origin": "Head Direction",
                        "Head Forward": "Head Forward",
                        "Head Up": "Head Up",
                        "Input_3": "Light Direction",
                        "Input_7": "Head Direction",
                        "Input_4": "Head Direction",
                        "Input_5": "Head Forward",
                        "Input_6": "Head Up",
                        # Color Wheels & Pickers
                        "Ambient Color Wheel": "ColorWheel-Ambient",
                        "Ambient Color Picker": "ColorPicker-Ambient",
                        "Lit Color Wheel": "ColorWheel-Lit",
                        "Lit Color Picker": "ColorPicker-Lit",
                        "Shadow Color Wheel": "ColorWheel-Shadow",
                        "Shadow Color Picker": "ColorPicker-Shadow",
                        "Rim Lit Color Wheel": "ColorWheel-RimLit",
                        "Rim Lit Color Picker": "ColorPicker-RimLit",
                        "Rim Shadow Color Wheel": "ColorWheel-RimShadow",
                        "Rim Shadow Color Picker": "ColorPicker-RimShadow",
                        # Sliders & Origins
                        "Rim X Size Origin": "Origin-RimX",
                        "Rim X Size Slider": "Slider-RimX",
                        "Rim Y Size Origin": "Origin-RimY",
                        "Rim Y Size Slider": "Slider-RimY",
                        # Legacy socket fallback IDs
                        "Socket_0": "ColorWheel-Ambient",
                        "Socket_1": "ColorPicker-Ambient",
                        "Socket_2": "ColorWheel-Lit",
                        "Socket_3": "ColorPicker-Lit",
                        "Socket_4": "ColorWheel-Shadow",
                        "Socket_5": "ColorPicker-Shadow",
                        "Socket_6": "ColorWheel-RimLit",
                        "Socket_7": "ColorPicker-RimLit",
                        "Socket_8": "ColorWheel-RimShadow",
                        "Socket_9": "ColorPicker-RimShadow",
                        "Socket_26": "Origin-RimX",
                        "Socket_27": "Slider-RimX",
                        "Socket_28": "Origin-RimY",
                        "Socket_29": "Slider-RimY",
                    }
                    for socket_name, target_name in socket_mapping.items():
                        target_obj = None
                        if use_kythera_sun and target_name == 'Light Direction':
                            target_obj = suns_by_owner.get(obj.find_armature() or obj.parent)
                        if char_name:
                            target_obj = target_obj or bpy.data.objects.get(f"{target_name}_{char_name}")
                        if not target_obj:
                            target_obj = bpy.data.objects.get(target_name)
                        if target_obj:
                            set_modifier_property(mod, socket_name, target_obj)

                    lv_output_mapping = {
                        "Output_2": "lightDir",
                        "Output_7": "headForward",
                        "Output_8": "headUp",
                        "lightDir": "lightDir",
                        "headForward": "headForward",
                        "headUp": "headUp",
                        "Socket_10": "Ambient",
                        "Socket_11": "Lit",
                        "Socket_12": "Shadow",
                        "Socket_13": "RimLit",
                        "Socket_14": "RimShadow",
                        "Socket_30": "Rim",
                        "Ambient": "Ambient",
                        "Lit": "Lit",
                        "Shadow": "Shadow",
                        "Rim Lit": "RimLit",
                        "Rim Shadow": "RimShadow",
                        "Rim": "Rim",
                    }
                    for sock_ident, attr_name in lv_output_mapping.items():
                        set_modifier_property(mod, sock_ident, attr_name)
                        set_modifier_property(mod, f"{sock_ident}_attribute_name", attr_name)

                # Extra FX
                if extra_fx_gn:
                    mod = obj.modifiers.get("Extra FX")
                    if not mod:
                        mod = obj.modifiers.new(name="Extra FX", type='NODES')
                        mod.node_group = extra_fx_gn
                    obj.modifiers.move(len(obj.modifiers) - 1, min(1, len(obj.modifiers) - 1))

                    is_face_obj = "face" in obj.name.lower()

                    # 1. Direct Blender 5+ modifier properties setting matching Phoenix.blend
                    outputs = get_modifier_outputs(mod)
                    if outputs is not None:
                        out_attrs = {
                            "Socket_0": "cast shadow",
                            "Socket_11": "shadowsharpness",
                            "Output_2": "blend" if is_face_obj else "",
                            "Output_3": "depth" if is_face_obj else "",
                            "Socket_5": "face shadow" if is_face_obj else "",
                            "Socket_9": "faceshadadjust" if is_face_obj else "",
                        }
                        for sock_id, attr_val in out_attrs.items():
                            if hasattr(outputs, "keys") and sock_id in outputs.keys():
                                set_property_field(outputs[sock_id], 'attribute_name', attr_val)
                            elif hasattr(outputs, sock_id):
                                set_property_field(getattr(outputs, sock_id), 'attribute_name', attr_val)

                    inputs = get_modifier_inputs(mod)
                    if inputs is not None:
                        in_vals = {
                            "Input_4": 0.3 if is_face_obj else 0.0,
                            "Input_5": 0.08,
                            "Socket_2": 1.0 if is_face_obj else 0.0,
                            "Socket_8": 0.0,
                            "Socket_1": 0.0,
                            "Socket_10": 1.090,
                        }
                        for sock_id, val in in_vals.items():
                            if hasattr(inputs, "keys") and sock_id in inputs.keys():
                                set_property_field(inputs[sock_id], 'value', val)
                            elif hasattr(inputs, sock_id):
                                set_property_field(getattr(inputs, sock_id), 'value', val)

                    # 2. General fallback setting via set_modifier_property for pre-Blender 5
                    set_modifier_property(mod, "Socket_0_attribute_name", "cast shadow")
                    set_modifier_property(mod, "Socket_11_attribute_name", "shadowsharpness")
                    set_modifier_property(mod, "Output_2_attribute_name", "blend" if is_face_obj else "")
                    set_modifier_property(mod, "Output_3_attribute_name", "depth" if is_face_obj else "")
                    set_modifier_property(mod, "Socket_5_attribute_name", "face shadow" if is_face_obj else "")
                    set_modifier_property(mod, "Socket_9_attribute_name", "faceshadadjust" if is_face_obj else "")

                    set_modifier_property(mod, "Input_4", 0.3 if is_face_obj else 0.0)
                    set_modifier_property(mod, "Input_5", 0.08)
                    set_modifier_property(mod, "Socket_2", 1.0 if is_face_obj else 0.0)
                    set_modifier_property(mod, "Socket_8", 0.0)
                    set_modifier_property(mod, "Socket_1", 0.0)
                    set_modifier_property(mod, "Socket_10", 1.090)

                # Outlines vs Solidify
                is_zzz_game = self.blender_operator.game_type == GameType.ZENLESS_ZONE_ZERO.name
                is_face = "face" in obj.name.lower()
                is_brow = ("eyebrow" in o_lower or "brow" in o_lower or "眉" in o_lower) or any(
                    slot.material and any(kw in slot.material.name.lower() for kw in ["eyebrow", "brow", "眉"])
                    for slot in obj.material_slots
                )

                from setup_wizard.services.zzz_outline_mask_service import is_face_detail_object
                if is_zzz_game and (is_brow and not is_face or is_face_detail_object(obj)):
                    # Separate eyes, mouth interiors and brows bypass the body
                    # hull as well as the face mask path. Include rerun copies.
                    for detail_mod in list(obj.modifiers):
                        if detail_mod.type == 'SOLIDIFY' or (
                            detail_mod.type == 'NODES' and (
                                detail_mod.name.startswith("Outlines") or
                                detail_mod.node_group and detail_mod.node_group.name.startswith(("ZZZ Outlines", "face_outlines"))
                            )
                        ):
                            obj.modifiers.remove(detail_mod)
                    continue

                # fix_zzz_eye_shadow disabled

                    # Remove any Solidify modifier on Face objects (user requested Geometry Nodes Outlines instead)
                    mod_sol = obj.modifiers.get("Solidify")
                    if mod_sol:
                        try:
                            obj.modifiers.remove(mod_sol)
                        except Exception:
                            pass

                if is_zzz_game and zzz_outlines_gn:
                    # Remove any Solidify modifier on character objects in ZZZ
                    mod_sol = obj.modifiers.get("Solidify")
                    if mod_sol:
                        try:
                            obj.modifiers.remove(mod_sol)
                        except Exception:
                            pass

                    is_face_obj = ("face" in obj.name.lower() and "shadow" not in obj.name.lower()) or any(
                        slot.material and "face" in slot.material.name.lower() and "shadow" not in slot.material.name.lower()
                        for slot in obj.material_slots
                    )

                    target_gn = (zzz_face_outlines_gn or zzz_outlines_gn) if is_face_obj else zzz_outlines_gn

                    mod = obj.modifiers.get("Outlines")
                    if not mod:
                        mod = obj.modifiers.new(name="Outlines", type='NODES')
                    mod.node_group = target_gn

                    # Dynamic material resolution for actual character materials & outlines based on mesh slots
                    obj_mats = [slot.material for slot in obj.material_slots if slot.material]

                    def find_mat(keywords, fallback_name):
                        # 1. Prioritize materials assigned directly to this mesh object
                        for mat in obj_mats:
                            m_lower = mat.name.lower()
                            if any(kw in m_lower for kw in keywords):
                                return mat
                        # 2. Scoped search across character and template materials
                        for mat in iter_scoped_materials(self.context) + iter_template_materials():
                            if (mat.name.startswith("ZZZ") or mat.name.startswith("Kythera")) and mat.name.lower() != fallback_name.lower():
                                m_lower = mat.name.lower()
                                if any(kw in m_lower for kw in keywords):
                                    return mat
                        # 3. Fallback to active material on object if present
                        if obj_mats:
                            return obj_mats[0]
                        return bpy.data.materials.get(fallback_name)

                    def get_outline_mat(main_mat):
                        if not main_mat:
                            return None
                        m_lower = main_mat.name.lower()
                        if "hair" in m_lower:
                            return bpy.data.materials.get("ZZZ Hair Outlines")
                        elif "face" in m_lower:
                            return bpy.data.materials.get("ZZZ Face Outlines") or bpy.data.materials.get("ZZZ Face Outline")
                        elif "body 2" in m_lower or "body2" in m_lower or "body_2" in m_lower or "dress" in m_lower:
                            return bpy.data.materials.get("ZZZ Body 2 Outlines")
                        elif "body 3" in m_lower or "body3" in m_lower or "body_3" in m_lower or "leg" in m_lower:
                            return bpy.data.materials.get("ZZZ Body3/Leg Outlines")
                        elif "body" in m_lower:
                            return bpy.data.materials.get("ZZZ Body Outlines")
                        elif "weapon" in m_lower:
                            return bpy.data.materials.get("ZZZ Weapon Outlines")
                        return None

                    mat_body1 = find_mat(["body_1", "body1", "body_01"], "ZZZ Shader Body") or find_mat(["body"], "ZZZ Shader Body")
                    mat_body1_ol = get_outline_mat(mat_body1) or bpy.data.materials.get("ZZZ Body Outlines")

                    mat_hair = find_mat(["hair"], "ZZZ Shader Hair")
                    mat_hair_ol = get_outline_mat(mat_hair) or bpy.data.materials.get("ZZZ Hair Outlines")

                    mat_face = find_mat(["face"], "ZZZ Shader Face")
                    mat_face_ol = get_outline_mat(mat_face) or bpy.data.materials.get("ZZZ Face Outlines") or bpy.data.materials.get("ZZZ Face Outline")

                    mat_body2 = find_mat(["body_2", "body2", "body_02", "dress"], "ZZZ Shader Body 2")
                    mat_body2_ol = get_outline_mat(mat_body2) or bpy.data.materials.get("ZZZ Body 2 Outlines")

                    mat_body3 = find_mat(["body_3", "body3", "body_03", "leg"], "ZZZ Shader Body3/Leg")
                    mat_body3_ol = get_outline_mat(mat_body3) or bpy.data.materials.get("ZZZ Body3/Leg Outlines")

                    mat_weapon = find_mat(["weapon"], "ZZZ Shader Weapon")
                    mat_weapon_ol = get_outline_mat(mat_weapon) or bpy.data.materials.get("ZZZ Weapon Outlines")

                    cam_obj = bpy.data.objects.get("Camera") or getattr(self.context.scene, "camera", None)
                    is_body = (
                        ("body" in obj.name.lower())
                        or (obj.data and "body" in obj.data.name.lower())
                    )
                    is_hair = not is_body and (
                        ("hair" in obj.name.lower() and "shadow" not in obj.name.lower())
                        or (obj.data and "hair" in obj.data.name.lower() and "shadow" not in obj.data.name.lower())
                        or any(slot.material and "hair" in slot.material.name.lower() and "shadow" not in slot.material.name.lower() for slot in obj.material_slots)
                    )
                    is_face = not is_body and (
                        ("face" in obj.name.lower() and "shadow" not in obj.name.lower())
                        or (obj.data and "face" in obj.data.name.lower() and "shadow" not in obj.data.name.lower())
                        or any(slot.material and "face" in slot.material.name.lower() and "shadow" not in slot.material.name.lower() for slot in obj.material_slots)
                    )
                    outline_thickness = 0.075

                    target_settings = [
                        # Base Geometry = True
                        (["Base Geometry", "Input_12", "Input_0"], True),
                        # Use Vertex Colors? = True
                        (["Use Vertex Colors?", "Use Vertex Colors", "Input_13"], True),
                        # Vertex Colors = #000000FF black
                        (["Vertex Colors", "Vertex Color", "Input_3"], (0.0, 0.0, 0.0, 1.0)),
                        # Outline Thickness = 0.075 for all without exception
                        (["Outline Thickness", "Input_7", "Input_2"], outline_thickness),
                        # Camera
                        (["Camera", "Input_1", "Input_4"], cam_obj),
                        # Hair
                        (["Hair", "Input_10"], mat_hair),
                        (["Hair Outline", "Input_5"], mat_hair_ol),
                        # Body
                        (["Body", "Input_11"], mat_body1),
                        (["Body Outline", "Input_9"], mat_body1_ol),
                        # Face
                        (["Face", "Input_14"], mat_face),
                        (["Face Outline", "Input_15"], mat_face_ol),
                        # Dress / Dress 2
                        (["Dress", "Input_18"], mat_body2),
                        (["Dress Outline", "Input_19"], mat_body2_ol),
                        (["Dress 2", "Input_24"], mat_body2),
                        (["Dress 2 Outline", "Input_25"], mat_body2_ol),
                        # Body3 / Leg
                        (["Body3/Leg", "Socket_0"], mat_body3),
                        (["Body3/Leg Outline", "Socket_1"], mat_body3_ol),
                        # Other / Weapon
                        (["Other", "Input_26"], mat_weapon),
                        (["Other Outline", "Input_27"], mat_weapon_ol),
                    ]

                    for keys, val in target_settings:
                        if val is not None:
                            for key in keys:
                                set_modifier_property(mod, key, val)

                    # Bind the painted mask after generic socket defaults; in
                    # Blender 5 assigning a socket value can reset its mode.
                    if is_face_obj:
                        try:
                            from setup_wizard.services.zzz_outline_mask_service import create_face_outline_mask
                            create_face_outline_mask(obj, configure_modifier=True)
                        except Exception as e_mask:
                            print(f"[ZZZ] Notice setting up face outline mask: {e_mask}")

                    # For non-face meshes: ensure Vertex Colors socket is VALUE mode with black color (0,0,0,1)
                    if not is_face_obj:
                        props = getattr(mod, "properties", None)
                        if props and hasattr(props, "inputs"):
                            for vc_key in ["Input_3", "Vertex Colors"]:
                                if hasattr(props.inputs, vc_key):
                                    inp_item = getattr(props.inputs, vc_key)
                                    try:
                                        inp_item.type = 'VALUE'
                                    except Exception:
                                        pass
                                    try:
                                        inp_item.value = (0.0, 0.0, 0.0, 1.0)
                                    except Exception:
                                        try:
                                            inp_item.value[0] = 0.0
                                            inp_item.value[1] = 0.0
                                            inp_item.value[2] = 0.0
                                            inp_item.value[3] = 1.0
                                        except Exception:
                                            pass
                        try:
                            mod['Input_3_use_attribute'] = 0
                            mod['Input_3'] = (0.0, 0.0, 0.0, 1.0)
                        except Exception:
                            pass

                    # Ensure outline thickness is 0.075 on all objects without exception
                    try:
                        mod["Input_7"] = 0.075
                    except Exception:
                        pass
                    try:
                        set_modifier_property(mod, "Outline Thickness", 0.075)
                        set_modifier_property(mod, "Input_7", 0.075)
                    except Exception:
                        pass
                    if bod and obj != bod:
                        try:
                            mod.driver_remove('["Input_7"]')
                        except Exception:
                            pass
                        try:
                            d = None
                            data_path = 'modifiers["Outlines"]["Input_7"]'
                            if hasattr(mod, "properties") and hasattr(mod.properties, "inputs") and hasattr(mod.properties.inputs, "Input_7"):
                                try:
                                    fc = mod.properties.inputs.Input_7.driver_add("value")
                                    d = fc.driver if hasattr(fc, "driver") else fc
                                    data_path = 'modifiers["Outlines"].properties.inputs.Input_7.value'
                                except Exception:
                                    pass
                            if not d:
                                d = mod.driver_add('["Input_7"]').driver
                            if d:
                                d.type = "AVERAGE"
                                v = d.variables.new()
                                v.name = "Input_7"
                                v.targets[0].id = bod
                                v.targets[0].data_path = data_path
                        except Exception as e:
                            print("Error adding outline driver:", e)

        # Cast shadow drivers
        faceobj = None
        for obj in bpy.data.objects:
            if obj.type == 'MESH' and "face" in obj.name.lower() and not any(k in obj.name.lower() for k in ["wgt", "facerig", "panel", "control", "shadow", "plane"]):
                faceobj = obj
                break

        if faceobj:
            face_mod = faceobj.modifiers.get("Extra FX") or next((m for m in faceobj.modifiers if m.type == 'NODES' and "Extra FX" in m.name), None)
            if face_mod:
                for ob in bpy.data.objects:
                    if ob.type == 'MESH' and ob != faceobj:
                        extra_fx_mod = ob.modifiers.get("Extra FX")
                        if extra_fx_mod:
                            for sock_name in ["Socket_1", "Socket_10"]:
                                driver_added = False
                                # 1. Modern Blender 5+ driver on modifier property input
                                data_path_5 = f'modifiers["{extra_fx_mod.name}"].properties.inputs.{sock_name}.value'
                                target_path_5 = f'modifiers["{face_mod.name}"].properties.inputs.{sock_name}.value'
                                try:
                                    ob.driver_remove(data_path_5)
                                except Exception:
                                    pass
                                try:
                                    fcurve = ob.driver_add(data_path_5)
                                    d = fcurve.driver
                                    d.type = "AVERAGE"
                                    for v in list(d.variables):
                                        d.variables.remove(v)
                                    v = d.variables.new()
                                    v.name = sock_name
                                    v.targets[0].id = faceobj
                                    v.targets[0].data_path = target_path_5
                                    driver_added = True
                                except Exception:
                                    pass

                                # 2. Fallback for older Blender versions
                                if not driver_added:
                                    try:
                                        extra_fx_mod.driver_remove(sock_name)
                                    except Exception:
                                        pass
                                    try:
                                        d = extra_fx_mod.driver_add(sock_name).driver
                                        d.type = "AVERAGE"
                                        for v in list(d.variables):
                                            d.variables.remove(v)
                                        v = d.variables.new()
                                        v.name = sock_name
                                        v.targets[0].id = faceobj
                                        v.targets[0].data_path = f'modifiers["{face_mod.name}"]["{sock_name}"]'
                                    except Exception as e:
                                        print(f"Error adding extra fx driver for {sock_name} on {ob.name}:", e)

        if use_kythera_sun:
            from setup_wizard.utils.zzz_kythera_lighting import setup_kythera_lighting
            setup_kythera_lighting(self.context)
        self.outlineshader_sync()

        # GI_OT_SetUpGeometryNodes advances the workflow after this returns.
        # Advancing here too reruns all later steps against an already built rig.

    def outlineshader_sync(self):
        def findimg(name):
            for img in bpy.data.images:
                if img.name.endswith(name):
                    return img
            return None

        for mat in iter_scoped_outline_materials(self.context):
            if "Outlines" in mat.name or "Outline" in mat.name:
                nodes = mat.node_tree.nodes if mat.node_tree else None
                if not nodes:
                    continue
                
                diffuse_node = nodes.get("Outline_Diffuse")
                lightmap_node = nodes.get("Outline_Lightmap")
                
                if "Body 2 Outlines" in mat.name:
                    sh_body2 = bpy.data.materials.get("ZZZ Shader Body 2")
                    if sh_body2 and sh_body2.node_tree:
                        body_d_img = sh_body2.node_tree.nodes.get("Body_D")
                        if body_d_img and body_d_img.image:
                            if diffuse_node:
                                diffuse_node.image = findimg("Body_Map2_D.png") or findimg("Body_2_D.png")
                                if diffuse_node.image:
                                    diffuse_node.image.alpha_mode = 'CHANNEL_PACKED'
                            if lightmap_node:
                                lightmap_node.image = findimg("Body_Map2_M.png") or findimg("Body_2_M.png")
                                if lightmap_node.image:
                                    lightmap_node.image.colorspace_settings.name = 'Non-Color'
                                    lightmap_node.image.alpha_mode = 'CHANNEL_PACKED'
                                    
                elif "Body3/Leg Outlines" in mat.name:
                    sh_body3 = bpy.data.materials.get("ZZZ Shader Body3/Leg")
                    if sh_body3 and sh_body3.node_tree:
                        body_d_img = sh_body3.node_tree.nodes.get("Body_D")
                        if body_d_img and body_d_img.image:
                            if diffuse_node:
                                diffuse_node.image = findimg("Body_Map3_D.png") or findimg("Body_3_D.png") or findimg("Leg_D.png") or findimg("Tail_Map1_D.png")
                                if diffuse_node.image:
                                    diffuse_node.image.alpha_mode = 'CHANNEL_PACKED'
                            if lightmap_node:
                                lightmap_node.image = findimg("Body_Map3_M.png") or findimg("Body_3_M.png") or findimg("Leg_M.png") or findimg("Tail_Map1_M.png")
                                if lightmap_node.image:
                                    lightmap_node.image.colorspace_settings.name = 'Non-Color'
                                    lightmap_node.image.alpha_mode = 'CHANNEL_PACKED'
                                    
                elif "Body Outlines" in mat.name:
                    if diffuse_node:
                        for name in ["Body_Map1_D.png", "Body_D.png", "Body_1_D.png", "Weapon_Map2_D.png"]:
                            diffuse_node.image = findimg(name)
                            if diffuse_node.image:
                                break
                        if diffuse_node.image:
                            diffuse_node.image.alpha_mode = 'CHANNEL_PACKED'
                    if lightmap_node:
                        for name in ["Body_Map1_M.png", "Body_M.png", "Body_1_M.png", "Weapon_Map2_M.png"]:
                            lightmap_node.image = findimg(name)
                            if lightmap_node.image:
                                break
                        if lightmap_node.image:
                            lightmap_node.image.colorspace_settings.name = 'Non-Color'
                            lightmap_node.image.alpha_mode = 'CHANNEL_PACKED'
                    
                elif "Hair Outlines" in mat.name:
                    if diffuse_node:
                        diffuse_node.image = findimg("Hair_D.png")
                        if diffuse_node.image:
                            diffuse_node.image.alpha_mode = 'CHANNEL_PACKED'
                    if lightmap_node:
                        lightmap_node.image = findimg("Hair_M.png")
                        if lightmap_node.image:
                            lightmap_node.image.colorspace_settings.name = 'Non-Color'
                            lightmap_node.image.alpha_mode = 'CHANNEL_PACKED'
                    
                elif "Weapon Outlines" in mat.name:
                    if diffuse_node:
                        for name in ["Weapon_D.png", "Weapon_01_D.png", "Weapon_Map1_D.png", "Weapon_Map2_D.png", "weapon_Map_D.png"]:
                            diffuse_node.image = findimg(name)
                            if diffuse_node.image:
                                break
                        if diffuse_node.image:
                            diffuse_node.image.alpha_mode = 'CHANNEL_PACKED'
                    if lightmap_node:
                        for name in ["Weapon_M.png", "Weapon_01_M.png", "Weapon_Map1_M.png", "Weapon_Map2_M.png", "weapon_Map_M.png"]:
                            lightmap_node.image = findimg(name)
                            if lightmap_node.image:
                                break
                        if lightmap_node.image:
                            lightmap_node.image.colorspace_settings.name = 'Non-Color'
                            lightmap_node.image.alpha_mode = 'CHANNEL_PACKED'
                elif "Face Outline" in mat.name:
                    sh_face = bpy.data.materials.get("ZZZ Shader Face")
                    if sh_face and sh_face.node_tree:
                        face_d_img = sh_face.node_tree.nodes.get("Face_D")
                        face_outline_d = nodes.get("Face_D")
                        if face_d_img and face_outline_d:
                            face_outline_d.image = face_d_img.image

        try:
            from setup_wizard.operators.set_up_head_driver import move_lighting_and_head_driver_to_lights
            move_lighting_and_head_driver_to_lights()
        except Exception:
            pass


class NevernessToEvernessGeometryNodesSetup(GameGeometryNodesSetup):
    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)

    def setup_geometry_nodes(self):
        pass


class WutheringWavesGeometryNodesSetup(GameGeometryNodesSetup):
    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)

    def setup_geometry_nodes(self):
        meshes = [obj for obj in self.context.scene.objects if obj.type == 'MESH']

        lv_group = bpy.data.node_groups.get("Light Vectors")
        outlines_group = bpy.data.node_groups.get("WW - Outlines")
        star_group = bpy.data.node_groups.get("ResonatorStar Move")

        head_origin = bpy.data.objects.get("Head Origin")
        head_forward = bpy.data.objects.get("Head Forward")
        head_up = bpy.data.objects.get("Head Up")
        light_dir = bpy.data.objects.get("Light Direction")
        highlight_top = bpy.data.objects.get("Highlight Top")
        highlight_bottom = bpy.data.objects.get("Highlight Bottom")

        controls = {
            'Light Direction': light_dir,
            'Head Origin': head_origin,
            'Head Forward': head_forward,
            'Head Up': head_up,
            'Highlight Top': highlight_top,
            'Highlight Bottom': highlight_bottom,
        }

        helper_names = ['highlight top', 'highlight bottom', 'eye highlight', 'sun', 'circle', 'cube', 'light direction', 'head origin', 'head forward', 'head up', 'wgt', 'rootshape', 'isaacfacerig', 'lightingpanel', 'eyestar', 'eye_star', 'eye star']

        for mesh in meshes:
            name_low = mesh.name.lower()
            if "_seethru" in name_low or any(h in name_low for h in helper_names):
                continue
            if any(c.name.startswith("WGTS") or c.name.lower() == "wgt" for c in mesh.users_collection):
                continue

            # 1. Add Light Vectors Geometry Nodes Modifier
            if lv_group:
                mod_name = f"Light Vectors {mesh.name}"
                lv_mods = [
                    m for m in mesh.modifiers
                    if m.type == 'NODES' and m.node_group and (
                        m.node_group == lv_group or 'light vectors' in m.node_group.name.lower()
                    )
                ]
                mod = lv_mods[0] if lv_mods else None
                for dup in lv_mods[1:]:
                    mesh.modifiers.remove(dup)
                if not mod:
                    mod = mesh.modifiers.new(name=mod_name, type='NODES')
                    mod.node_group = lv_group
                active_lv_group = mod.node_group or lv_group

                # Assign object inputs using Blender 5.2 sock.value and dictionary fallbacks
                if hasattr(active_lv_group, "interface") and hasattr(active_lv_group.interface, "items_tree"):
                    for item in active_lv_group.interface.items_tree:
                        if getattr(item, 'item_type', '') == 'SOCKET' and getattr(item, 'in_out', '') == 'INPUT':
                            ident = getattr(item, 'identifier', '')
                            name = item.name
                            target = controls.get(name)
                            if target:
                                if hasattr(mod, 'properties') and hasattr(mod.properties, 'inputs'):
                                    sock = getattr(mod.properties.inputs, ident, None)
                                    if sock and hasattr(sock, 'value'):
                                        try:
                                            sock.value = target
                                        except Exception:
                                            pass
                                try:
                                    mod[ident] = target
                                except Exception:
                                    pass

            # 2. Add WW - Outlines Geometry Nodes Modifier
            if outlines_group:
                mod_name = f"WW - Outlines {mesh.name}"
                ol_mods = [
                    m for m in mesh.modifiers
                    if m.type == 'NODES' and m.node_group and (
                        m.node_group == outlines_group or 'outline' in m.node_group.name.lower()
                    )
                ]
                mod = ol_mods[0] if ol_mods else None
                for dup in ol_mods[1:]:
                    mesh.modifiers.remove(dup)
                if not mod:
                    mod = mesh.modifiers.new(name=mod_name, type='NODES')
                    mod.node_group = outlines_group
                active_ol_group = mod.node_group or outlines_group

                # Assign camera and outline materials
                outline_mat = bpy.data.materials.get("WW - Outlines")
                char_materials = []
                excluded_outline_materials = []
                for slot in mesh.material_slots:
                    if slot.material and slot.material not in char_materials:
                        if slot.material.get("ww_no_outline"):
                            if slot.material not in excluded_outline_materials:
                                excluded_outline_materials.append(slot.material)
                            continue
                        mat_low = slot.material.name.lower()
                        original_low = str(slot.material.get("ww_original_name", "")).lower()
                        # Layered alpha cards must keep their own transparency.
                        # An opaque/flipped outline hull covers their interior
                        # and appears as large black patches on the clothing.
                        if slot.material.get("ww_is_alpha_material") or any(
                            k in mat_low or k in original_low
                            for k in ["alpha", "touming", "transparency", "fur", "flur"]
                        ):
                            if slot.material not in excluded_outline_materials:
                                excluded_outline_materials.append(slot.material)
                            continue
                        if not any(ign in mat_low for ign in ["eye", "star", "highlight", "outline"]):
                            char_materials.append(slot.material)

                # A color socket cannot be assigned the attribute's name directly.
                # In Blender/Goo 4.1 that leaves Vertex Colors in VALUE mode and
                # reports "Property type does not match input socket". Use the
                # companion attribute fields through the cross-version helper.
                set_modifier_property(mod, 'Input_3_use_attribute', True)
                set_modifier_property(mod, 'Input_3_attribute_name', 'Col')

                def _set_outline_input(socket_name, val):
                    if hasattr(active_ol_group, "interface") and hasattr(active_ol_group.interface, "items_tree"):
                        for item in active_ol_group.interface.items_tree:
                            if getattr(item, 'item_type', '') == 'SOCKET' and getattr(item, 'in_out', '') == 'INPUT':
                                if item.name.strip() == socket_name.strip():
                                    ident = item.identifier
                                    sock_type = getattr(item, 'socket_type', '')
                                    if hasattr(mod, 'properties') and hasattr(mod.properties, 'inputs'):
                                        sock = getattr(mod.properties.inputs, ident, None)
                                        if sock:
                                            if isinstance(val, str):
                                                try:
                                                    if hasattr(sock, 'type'):
                                                        sock.type = 'ATTRIBUTE'
                                                    if hasattr(sock, 'attribute_name'):
                                                        sock.attribute_name = val
                                                    break
                                                except Exception:
                                                    pass
                                            if hasattr(sock, 'value'):
                                                try:
                                                    if sock_type == 'NodeSocketInt':
                                                        sock.value = int(val)
                                                    elif sock_type == 'NodeSocketFloat':
                                                        sock.value = float(val)
                                                    elif sock_type == 'NodeSocketBool':
                                                        sock.value = bool(val)
                                                    else:
                                                        sock.value = val
                                                    break
                                                except Exception:
                                                    pass
                                    try:
                                        mod[ident] = val
                                    except Exception:
                                        pass
                                    break

                outline_configs = {
                    'Rotate Normals **UNUSED**': 90,
                    'Use Base Geometry?': 1,
                    'Use Vertex Colors?': 1,
                    'Screen Space Switch': 0.0,
                    'Outline Thickness': float(getattr(bpy.context.scene, "ww_outline_thickness", 0.2)),
                    'Clamp Minimum Distance Mult?': False,
                    'Minimum Distance Mult': 0.0,
                    'Clamp Maximum Distance Mult?': False,
                    'Maximum Distance Mult': 100.0,
                    'Depth Offset': 0.0,
                }
                from setup_wizard.materials.defaults_store import is_socket_locked
                for cfg_k, cfg_v in outline_configs.items():
                    if not is_socket_locked(mesh, cfg_k) and not (mod.node_group and is_socket_locked(mod.node_group, cfg_k)):
                        _set_outline_input(cfg_k, cfg_v)

                if bpy.context.scene.camera:
                    _set_outline_input("Camera", bpy.context.scene.camera)

                for idx, c_mat in enumerate(char_materials[:7], start=1):
                    _set_outline_input(f"Outline {idx} Mask", c_mat)
                    
                    part_mat_name = c_mat.name
                    specific_ol_mat = None
                    if part_mat_name.startswith("WW - "):
                        base_p = part_mat_name[5:]
                        specific_ol_mat = bpy.data.materials.get(f"WW - Outlines {base_p}")
                    if not specific_ol_mat:
                        # Match the longest complete part name. In particular,
                        # Alpha02 must not fall back to Alpha's outline/texture.
                        candidates = []
                        for m in iter_scoped_outline_materials(self.context, meshes=[mesh]):
                            if not m.name.startswith("WW - Outlines "):
                                continue
                            if part_mat_name.startswith(m.name.replace("WW - Outlines ", "WW - ")):
                                candidates.append(m)
                        specific_ol_mat = max(candidates, key=lambda m: len(m.name), default=None)
                    target_ol = specific_ol_mat or outline_mat
                    if target_ol:
                        _set_outline_input(f"Outline {idx} Material", target_ol)

                if excluded_outline_materials:
                    from setup_wizard.utils.wuwa_fur import exclude_materials_from_wuwa_outline_modifier
                    exclude_materials_from_wuwa_outline_modifier(mesh, mod, excluded_outline_materials)

            # 3. Add ResonatorStar Move if mesh has ResonatorStar material
            has_star = any(s.material and "star" in s.material.name.lower() for s in mesh.material_slots)
            if has_star and star_group:
                mod_name = f"ResonatorStar Move {mesh.name}"
                mod = mesh.modifiers.get(mod_name) or mesh.modifiers.get("ResonatorStar Move")
                if not mod:
                    mod = mesh.modifiers.new(name=mod_name, type='NODES')
                mod.node_group = star_group

        try:
            from setup_wizard.character_custom_setups import run_character_setup_stage
            run_character_setup_stage(
                "after_outlines",
                context=self.context,
                game_type=GameType.WUTHERING_WAVES.name,
            )
        except Exception as exc_cs:
            print(f"[WW OUTLINES] Notice in character custom setup (after_outlines): {exc_cs}")

        self.blender_operator.report({'INFO'}, 'Configured Geometry Nodes and Outlines for Wuthering Waves.')


class HonkaiImpact3rdGeometryNodesSetup(GameGeometryNodesSetup):
    DEFAULT_OUTLINE_THICKNESS = 0.15

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context)
        self.material_names = HonkaiImpact3rdShaderMaterialNames
        self.outlines_node_group_names = OutlineNodeGroupNames.HONKAI_IMPACT_3RD_OUTLINES

    def setup_geometry_nodes(self):
        outline_ng = bpy.data.node_groups.get("ImpactToon - Honkai Impact 3rd Outlines")
        lv_ng = bpy.data.node_groups.get("Light Vectors")
        outlines_mat = bpy.data.materials.get("ImpactToon - Outlines")

        light_dir_obj = bpy.data.objects.get("Light Direction")
        head_origin_obj = bpy.data.objects.get("Head Origin")
        head_fwd_obj = bpy.data.objects.get("Head Forward")
        head_up_obj = bpy.data.objects.get("Head Up")

        if head_origin_obj and head_fwd_obj:
            mw = head_fwd_obj.matrix_world.copy()
            dist_y = abs(mw.translation.y - head_origin_obj.matrix_world.translation.y) or 0.7827
            mw.translation.y = head_origin_obj.matrix_world.translation.y + dist_y
            head_fwd_obj.matrix_world = mw

        if head_origin_obj and head_up_obj:
            mw = head_up_obj.matrix_world.copy()
            dist_z = abs(mw.translation.z - head_origin_obj.matrix_world.translation.z) or 0.5384
            mw.translation.z = head_origin_obj.matrix_world.translation.z - dist_z
            head_up_obj.matrix_world = mw

        meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
        for obj in meshes:
            obj_low = obj.name.lower()
            if any(ign in obj_low for ign in ['shadow', 'effect']):
                continue
            has_hi3_mat = any(slot.material and slot.material.name.startswith("ImpactToon - ") for slot in obj.material_slots)
            if not has_hi3_mat:
                continue

            # 1. Light Vectors modifier (apply to all character meshes including Eyebrow, EyeShape, Eye)
            if lv_ng:
                mod_lv = obj.modifiers.get("Light Vectors")
                if not mod_lv:
                    old_mod = next((m for m in obj.modifiers if m.type == 'NODES' and m.node_group == lv_ng), None)
                    if old_mod:
                        old_mod.name = "Light Vectors"
                        mod_lv = old_mod
                    else:
                        mod_lv = obj.modifiers.new("Light Vectors", 'NODES')
                mod_lv.node_group = lv_ng

                # Set input control objects
                for sock_name, target_obj in [
                    ("Light Direction", light_dir_obj),
                    ("Input_3", light_dir_obj),
                    ("Head Origin", head_origin_obj),
                    ("Input_4", head_origin_obj),
                    ("Head Forward", head_fwd_obj),
                    ("Input_5", head_fwd_obj),
                    ("Head Up", head_up_obj),
                    ("Input_6", head_up_obj),
                ]:
                    if target_obj:
                        set_modifier_property(mod_lv, sock_name, target_obj)

                # Set output attributes
                for out_ident, out_name in [
                    ("Output_2", "lightDir"),
                    ("Output_7", "headForward"),
                    ("Output_8", "headUp"),
                    ("Socket_10", "Ambient"),
                    ("Socket_11", "Lit"),
                    ("Socket_12", "Shadow"),
                    ("Socket_13", "RimLit"),
                    ("Socket_14", "RimShadow"),
                    ("Socket_30", "Rim"),
                    ("lightDir", "lightDir"),
                    ("headForward", "headForward"),
                    ("headUp", "headUp"),
                    ("Ambient", "Ambient"),
                    ("Lit", "Lit"),
                    ("Shadow", "Shadow"),
                    ("Rim Lit", "RimLit"),
                    ("Rim Shadow", "RimShadow"),
                    ("Rim", "Rim"),
                ]:
                    set_modifier_property(mod_lv, out_ident, out_name)
                    set_modifier_property(mod_lv, out_name, out_name)
                    set_modifier_property(mod_lv, f"{out_ident}_attribute_name", out_name)
                    set_modifier_property(mod_lv, f"{out_name}_attribute_name", out_name)
                    if hasattr(mod_lv, "properties") and hasattr(mod_lv.properties, "outputs"):
                        sock = getattr(mod_lv.properties.outputs, out_ident, None) or getattr(mod_lv.properties.outputs, out_name, None)
                        if sock and hasattr(sock, "attribute_name"):
                            try:
                                sock.attribute_name = out_name
                            except Exception:
                                pass

            # 2. Outlines modifier (skip Eye, Eyes, Eyes2, Eye_L, Eye_R, Eyebrow, EyeShape, Mouth)
            if obj_low in ('eye', 'eyes', 'eyes2', 'eye_l', 'eye_r', 'eyebrow', 'eyeshape', 'mouth') or any(ign in obj_low for ign in ['eyebrow', 'eyeshape', 'eyestar', 'eye_l', 'eye_r']) or obj_low.endswith(('_eye', '.eye', '_eyes', '.eyes')):
                continue

            if outline_ng:
                mod_ol = obj.modifiers.get("Outlines")
                if not mod_ol:
                    old_mod = next((m for m in obj.modifiers if m.type == 'NODES' and m.node_group == outline_ng), None)
                    if old_mod:
                        old_mod.name = "Outlines"
                        mod_ol = old_mod
                    else:
                        mod_ol = obj.modifiers.new("Outlines", 'NODES')
                mod_ol.node_group = outline_ng

                use_vcol = True
                col_attr_name = None
                if obj.data and hasattr(obj.data, "color_attributes") and len(obj.data.color_attributes) > 0:
                    col_attr = obj.data.color_attributes[0]
                    col_attr_name = col_attr.name
                    try:
                        if len(col_attr.data) > 0:
                            sample_step = max(1, len(col_attr.data) // 200)
                            max_alpha = max(col_attr.data[i].color[3] for i in range(0, len(col_attr.data), sample_step))
                            if max_alpha <= 0.001:
                                use_vcol = False
                    except Exception:
                        pass
                else:
                    use_vcol = False

                set_modifier_property(mod_ol, "Base Geometry", True)
                set_modifier_property(mod_ol, "Input_12", True)
                set_modifier_property(mod_ol, "Use Vertex Colors?", use_vcol)
                set_modifier_property(mod_ol, "Input_13", use_vcol)
                set_modifier_property(mod_ol, "Outline Thickness", self.DEFAULT_OUTLINE_THICKNESS)
                set_modifier_property(mod_ol, "Input_7", self.DEFAULT_OUTLINE_THICKNESS)

                if getattr(bpy.context.scene, "camera", None):
                    set_modifier_property(mod_ol, "Camera", bpy.context.scene.camera)
                    set_modifier_property(mod_ol, "Input_4", bpy.context.scene.camera)

                if col_attr_name:
                    set_modifier_property(mod_ol, "Input_3_use_attribute", True)
                    set_modifier_property(mod_ol, "Input_3_attribute_name", col_attr_name)
                    try:
                        mod_ol["Input_3_use_attribute"] = True
                        mod_ol["Input_3_attribute_name"] = col_attr_name
                    except Exception:
                        pass

                if outlines_mat:
                    base_mats = []
                    for slot in obj.material_slots:
                        m = slot.material
                        if m and m.name.startswith("ImpactToon - ") and not m.name.endswith("Outlines"):
                            if m not in base_mats:
                                base_mats.append(m)

                    pair_map = {
                        ("Hair", "Hair Outline"): ("Input_10", "Input_5"),
                        ("Body", "Body Outline"): ("Input_11", "Input_9"),
                        ("Face", "Face Outline"): ("Input_14", "Input_15"),
                        ("Dress", "Dress Outline"): ("Input_18", "Input_19"),
                        ("Dress 2", "Dress 2 Outline"): ("Input_24", "Input_25"),
                        ("Other", "Other Outline"): ("Input_26", "Input_27"),
                    }
                    used_pairs = set()

                    for b_mat in base_mats:
                        ol_mat_name = f"{b_mat.name} Outlines"
                        ol_mat = bpy.data.materials.get(ol_mat_name)
                        if not ol_mat:
                            ol_mat = outlines_mat.copy()
                            ol_mat.name = ol_mat_name
                            ol_mat.use_fake_user = True
                        ol_mat["_original_material_name"] = b_mat.get("_original_material_name") or b_mat.name.replace("ImpactToon - ", "")

                        # Copy diffuse and lightmap textures from base material to outline material
                        if b_mat.use_nodes and b_mat.node_tree and ol_mat.use_nodes and ol_mat.node_tree:
                            src_diff = b_mat.node_tree.nodes.get("Image Texture.001")
                            src_lm = b_mat.node_tree.nodes.get("Image Texture")
                            dst_diff = ol_mat.node_tree.nodes.get("Outline_Diffuse")
                            dst_lm = ol_mat.node_tree.nodes.get("Outline_Lightmap")
                            if src_diff and dst_diff and src_diff.image:
                                dst_diff.image = src_diff.image
                            if src_lm and dst_lm:
                                dst_lm.image = src_lm.image

                        if ol_mat.name not in obj.data.materials:
                            obj.data.materials.append(ol_mat)

                        b_low = b_mat.name.lower()
                        chosen_pair = None
                        if "hair" in b_low and ("Hair", "Hair Outline") not in used_pairs:
                            chosen_pair = ("Hair", "Hair Outline")
                        elif "body" in b_low and ("Body", "Body Outline") not in used_pairs:
                            chosen_pair = ("Body", "Body Outline")
                        elif "face" in b_low and "dualface" not in b_low and ("Face", "Face Outline") not in used_pairs:
                            chosen_pair = ("Face", "Face Outline")
                        else:
                            for p in [
                                ("Dress", "Dress Outline"),
                                ("Dress 2", "Dress 2 Outline"),
                                ("Other", "Other Outline"),
                                ("Body", "Body Outline"),
                                ("Hair", "Hair Outline"),
                                ("Face", "Face Outline"),
                            ]:
                                if p not in used_pairs:
                                    chosen_pair = p
                                    break

                        if chosen_pair:
                            used_pairs.add(chosen_pair)
                            base_ident, ol_ident = pair_map[chosen_pair]
                            set_modifier_property(mod_ol, chosen_pair[0], b_mat)
                            set_modifier_property(mod_ol, base_ident, b_mat)
                            set_modifier_property(mod_ol, chosen_pair[1], ol_mat)
                            set_modifier_property(mod_ol, ol_ident, ol_mat)
                            try:
                                mod_ol[base_ident] = b_mat
                                mod_ol[ol_ident] = ol_mat
                            except Exception:
                                pass

        try:
            from setup_wizard.materials.material_data_import_setup.game_material_data_importers import HonkaiImpact3rdMaterialDataImporter
            HonkaiImpact3rdMaterialDataImporter.apply_all_hi3_material_data(self.context)
        except Exception as e:
            print(f"[HI3 GEOMETRY NODES] Notice applying material data: {e}")
        # GI_OT_SetUpGeometryNodes advances the workflow after this returns.
        # Advancing here too runs all following steps twice, rebuilding an
        # already generated rig and binding its widget meshes to the body.

