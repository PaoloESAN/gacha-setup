from enum import Enum, auto
from typing import List
import bpy

import os
import re
import json
from setup_wizard.domain.material_identifier_service import PunishingGrayRavenMaterialIdentifierService
from setup_wizard.domain.game_types import GameType
from setup_wizard.domain.shader_identifier_service import GenshinImpactShaders, HonkaiStarRailShaders, ShaderIdentifierService, \
    ShaderIdentifierServiceFactory
from setup_wizard.domain.shader_material_names import JaredNytsPunishingGrayRavenShaderMaterialNames, StellarToonShaderMaterialNames, V3_BonnyFestivityGenshinImpactMaterialNames, V2_FestivityGenshinImpactMaterialNames, \
    ShaderMaterialNames, Nya222HonkaiStarRailShaderMaterialNames, V4_PrimoToonGenshinImpactMaterialNames, DURIN_DARK_EYE_MATERIAL_NAME, DURIN_EYE_MATERIAL_NAMES
from setup_wizard.domain.shader_node_names import JaredNyts_PunishingGrayRavenNodeNames, ShaderNodeNames, StellarToonShaderNodeNames
from setup_wizard.domain.shader_material_name_keywords import ShaderMaterialNameKeywords

from setup_wizard.import_order import get_actual_material_name_for_dress
from setup_wizard.materials.texture_import_setup.texture_node_names import JaredNytsPunishingGrayRavenTextureNodeNames, Nya222HonkaiStarRailTextureNodeNames, StellarToonTextureNodeNames, TextureNodeNames, V4_GenshinImpactTextureNodeNames
from setup_wizard.materials.texture_import_setup.original_texture_locator_utils import OriginalTextureLocatorUtils
from setup_wizard.utils.texture_utils import fix_missing_textures, load_or_get_image
from setup_wizard.utils.shader_output_utils import surface_shader_output
from setup_wizard.materials.texture_import_setup.genshin_texture_binding import find_genshin_texture_nodes, texture_role
from setup_wizard.materials.scope import (
    iter_scoped_material_names,
    iter_scoped_materials,
    iter_scoped_node_groups,
    iter_template_materials,
)


def get_or_create_white_texture(name="White_Shadow_Ramp"):
    img = bpy.data.images.get(name)
    if not img:
        img = bpy.data.images.new(name, width=16, height=16, alpha=True)
    try:
        img.generated_color = (1.0, 1.0, 1.0, 1.0)
    except Exception:
        pass
    try:
        pixels = [1.0] * (len(img.pixels) if len(img.pixels) > 0 else 16 * 16 * 4)
        img.pixels[:] = pixels
    except Exception:
        pass
    img.colorspace_settings.name = 'sRGB'
    img.update()
    return img


def set_use_alpha_on_material(material, value=1.0):
    if not material or not material.use_nodes:
        return
    for node in material.node_tree.nodes:
        if 'Use Alpha' in node.inputs:
            node.inputs['Use Alpha'].default_value = value
        if node.type == 'GROUP' and node.node_tree:
            for sub_node in node.node_tree.nodes:
                if 'Use Alpha' in sub_node.inputs:
                    sub_node.inputs['Use Alpha'].default_value = value


def is_mat_part_match(mat_name, part):
    """
    Checks if a material name matches a body/dress part token exactly.
    Ensures 'dress' matches 'HoYoverse - Genshin Dress' but NOT 'HoYoverse - Genshin Dress01'.
    """
    m_low = mat_name.lower()
    part_clean = part.lower().replace('_', '')
    if bool(re.search(rf'(?:^|[\s\-_]){re.escape(part.lower())}$', m_low)):
        return True
    m_tokens = re.split(r'[\s\-_]+', m_low)
    if m_tokens and m_tokens[-1].replace('_', '') == part_clean:
        return True
    return False


def is_vodyanitsa_character(directory=None, files=None):
    """
    Returns True only for Vodyanitsa (Avatar_Girl_Catalyst_Vodyanitsa).
    Used to gate the Crystal transparency nodes, which must NOT be applied
    to every material containing 'crystal' in other characters.
    Checks (in order): explicit directory, file list, active character
    directory, and current Blender objects/materials.
    """
    if directory:
        try:
            if 'vodyanitsa' in str(directory).lower():
                return True
        except Exception:
            pass
    if files:
        try:
            for f in files:
                try:
                    if 'vodyanitsa' in str(f).lower():
                        return True
                except Exception:
                    continue
        except Exception:
            pass
    try:
        from setup_wizard.import_order import get_active_character_directory
        char_dir = get_active_character_directory()
        if char_dir and 'vodyanitsa' in str(char_dir).lower():
            return True
    except Exception:
        pass
    try:
        for obj in bpy.data.objects:
            try:
                if 'vodyanitsa' in obj.name.lower():
                    return True
            except Exception:
                continue
    except Exception:
        pass
    try:
        for mat in iter_scoped_materials():
            try:
                if 'vodyanitsa' in mat.name.lower():
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def is_night_soul_mask_file(filename):
    """
    True only for genuine Night Soul / NYX paint masks.
    Generic '*_Tex_*_Mask' files (Tail_Mask/GelPlaneTex, pupil matcap masks,
    Eff masks, face masks, etc.) must NEVER become a Night Soul mask globally.
    Genuine masks come from _TempNyxStatePaintMaskTex / _MaterialMasksTex JSON
    (ex. Mavuika_Tex_Mask) or have nyx/night-soul/paint/materialmasks in name.
    """
    try:
        f_low = str(filename).lower()
    except Exception:
        return False
    # Explicit exclusions first: known non-NYX masks
    if any(k in f_low for k in [
        'tail_mask', 'tailmask', 'gelplane', 'gel_plane',
        'magforce', 'stages_magforce', 'pupil', 'pupila', 'matcap',
        'eyehighlight', 'eye_highlight', 'highlight',
        'appear_face', 'face_mask', 'facemask', 'face01',
        'lightmap', 'diffuse', 'normal', 'specular', 'ramp',
        'eff_mask', 'eff_stages',
    ]):
        return False
    if any(k in f_low for k in [
        'nyxmask', 'nyx_mask', 'paintmask', 'paint_mask',
        'materialmasks', 'material_masks', 'night_soul', 'nightsoul',
        'nyxstate_paint', 'tempnyx',
    ]):
        return True
    if 'nyx' in f_low and 'mask' in f_low:
        return True
    return False


def is_night_soul_noise_file(filename):
    """
    True only for Night Soul outline noise textures (e.g. Eff_Avatar_NyxState.png,
    Eff_Avatar_NyxState_Bit.png, *_nyx_noise.*).
    Must NOT match AvatarItem_*_NyxState_*_Mask or *_Diffuse or *_Ramp files,
    otherwise those overwrite Eff_Avatar_NyxState.png in Night Soul Blessing.
    """
    try:
        f_low = str(filename).lower()
    except Exception:
        return False
    if any(k in f_low for k in ('avataritem_', 'mask', 'diffuse', 'ramp', 'lightmap', 'normal')):
        return False
    return 'nyx_noise' in f_low or f_low.startswith('eff_avatar_nyxstate')


def find_all_image_nodes_by_category(node_tree, category):
    """
    Recursively finds ALL Image Texture nodes in node_tree and nested GROUP node_trees (e.g. Textures)
    belonging to a category ('diffuse', 'lightmap', 'normal', 'ramp').
    """
    found = []
    if not node_tree:
        return found

    for node in node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            node_id = (node.name + " " + (node.label or "")).lower()
            if category == 'diffuse':
                if 'diffuse' in node_id or 'main_diffuse' in node_id:
                    if not any(k in node_id for k in ['lightmap', 'normal', 'ramp', 'mask']):
                        found.append(node)
            elif category == 'lightmap':
                if 'lightmap' in node_id or 'main_lightmap' in node_id:
                    if not any(k in node_id for k in ['diffuse', 'normal', 'ramp', 'mask', 'face']):
                        found.append(node)
            elif category == 'normal':
                if 'normal' in node_id or 'main_normal' in node_id:
                    if not any(k in node_id for k in ['diffuse', 'lightmap', 'ramp', 'mask']):
                        found.append(node)
            elif category in ['ramp', 'shadow_ramp']:
                if 'ramp' in node_id or 'shadow' in node_id:
                    if not any(k in node_id for k in ['diffuse', 'lightmap', 'normal']):
                        found.append(node)

    for node in node_tree.nodes:
        if node.type == 'GROUP' and node.node_tree:
            ng_name = node.node_tree.name.lower()
            # NEVER recurse into Face Factor, Face Shader, Shader Textures, or internal calculation node groups
            if any(ign in ng_name for ign in ['face factor', 'face shader', 'eyeshadow', 'gi face', 'primotoon', 'hoyotoon', 'outline', 'shader textures']):
                continue
            sub_found = find_all_image_nodes_by_category(node.node_tree, category)
            for sub_node in sub_found:
                if sub_node not in found:
                    found.append(sub_node)

    return found


def make_dedicated_lightmap_copy(src_img, suffix='_Lightmap'):
    """
    Returns a dedicated Non-Color copy of src_img for use as a lightmap.
    Needed when no dedicated lightmap texture exists (ex. Columbina VeilShadow,
    which only ships a Veil Diffuse) and the diffuse image would otherwise be
    shared directly: a single image datablock cannot be sRGB (diffuse) and
    Non-Color (lightmap) at the same time.
    """
    if not src_img:
        return None
    try:
        base_name = src_img.name
    except Exception:
        return src_img
    # If it already is a dedicated lightmap copy, just enforce Non-Color.
    # Covers both pure lightmaps and copies already split from a diffuse
    # (their names end with the copy suffix).
    if base_name.lower().endswith(suffix.lower()) or \
            ('lightmap' in base_name.lower() and 'diffuse' not in base_name.lower()):
        try:
            src_img.colorspace_settings.name = 'Non-Color'
        except Exception:
            pass
        try:
            src_img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        return src_img
    copy_name = f"{base_name}{suffix}"
    try:
        existing = bpy.data.images.get(copy_name)
    except Exception:
        existing = None
    if existing:
        try:
            existing.colorspace_settings.name = 'Non-Color'
        except Exception:
            pass
        try:
            existing.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        return existing
    try:
        img_copy = src_img.copy()
    except Exception:
        return src_img
    try:
        img_copy.name = copy_name
    except Exception:
        pass
    try:
        img_copy.colorspace_settings.name = 'Non-Color'
    except Exception:
        pass
    try:
        img_copy.alpha_mode = 'CHANNEL_PACKED'
    except Exception:
        pass
    return img_copy


def sync_material_category_textures(material):
    """
    Ensures that for a given material, all Image Texture nodes in each category
    (diffuse, lightmap, normal map) share the active loaded texture for that category.
    """
    if not material or not hasattr(material, 'node_tree') or not material.node_tree:
        return

    m_low = material.name.lower()
    # Face, Pupil, Eye, Brow, Outlines must NEVER have their internal category textures synced
    if any(k in m_low for k in ['pupil', 'pupila', 'face', 'brow', 'eye', 'outlines', 'outline']):
        return

    diffuse_nodes = find_genshin_texture_nodes(material.node_tree, 'diffuse')
    lightmap_nodes = find_genshin_texture_nodes(material.node_tree, 'lightmap')
    normal_nodes = find_genshin_texture_nodes(material.node_tree, 'normal')

    def unique_image(nodes, category):
        images = {n.image for n in nodes if n.image and texture_role(n.image.name) in (None, category)}
        # Distinct UV layers may intentionally use different textures. Node
        # creation order must never decide which one overwrites all the others.
        return next(iter(images)) if len(images) == 1 else None

    diffuse_img = unique_image(diffuse_nodes, 'diffuse')
    lightmap_img = unique_image(lightmap_nodes, 'lightmap')
    normal_img = unique_image(normal_nodes, 'normal')

    if diffuse_img:
        for n in diffuse_nodes:
            if not n.image or texture_role(n.image.name) not in (None, 'diffuse'):
                n.image = diffuse_img

    if lightmap_img:
        # If lightmap nodes share the diffuse datablock (ex. VeilShadow fallback),
        # split into a dedicated Non-Color copy so diffuse stays sRGB.
        if diffuse_img and lightmap_img.name == diffuse_img.name:
            lightmap_img = make_dedicated_lightmap_copy(diffuse_img)
        elif 'diffuse' in lightmap_img.name.lower():
            lightmap_img = make_dedicated_lightmap_copy(lightmap_img)
        else:
            try:
                lightmap_img.colorspace_settings.name = 'Non-Color'
            except Exception:
                pass
        for n in lightmap_nodes:
            if not n.image or n.image == diffuse_img:
                n.image = lightmap_img

    if normal_img:
        normal_img.colorspace_settings.name = 'Non-Color'
        for n in normal_nodes:
            if not n.image:
                n.image = normal_img


def find_texture_nodes(node_tree, possible_names):
    """
    Recursively searches node_tree and nested GROUP node_trees (e.g. Textures, Shader Textures, HoYoToon)
    for Image Texture nodes matching possible_names (by exact name, label, or partial string match).
    Returns ALL matching ShaderNodeTexImage nodes.
    """
    found_nodes = []
    if not node_tree:
        return found_nodes

    # 1. Exact name/label match in current node_tree
    for node in node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            for name in possible_names:
                if name == node.name or (node.label and name == node.label):
                    if node not in found_nodes:
                        found_nodes.append(node)

    # 2. Case-insensitive / partial substring match for remaining nodes in current node_tree
    for node in node_tree.nodes:
        if node.type == 'TEX_IMAGE' and node not in found_nodes:
            combined_name = (node.name + " " + (node.label or "")).lower()
            for name in possible_names:
                if name.lower() in combined_name:
                    if node not in found_nodes:
                        found_nodes.append(node)

    # 3. Recurse into nested GROUP nodes
    for node in node_tree.nodes:
        if node.type == 'GROUP' and node.node_tree:
            sub_found = find_texture_nodes(node.node_tree, possible_names)
            for sub_node in sub_found:
                if sub_node not in found_nodes:
                    found_nodes.append(sub_node)

    return found_nodes


def setup_crystal_material_nodes(crystal_material):
    """
    Applies the Crystal transparency shader setup:
    (Lightmap Color if present, else Diffuse Color) -> Separate Color (Red) -> Greater Than (0.5) -> Mix Shader (Factor)
    with Transparent BSDF (Shader 1) and Body Shader BSDF (Shader 2) -> Material Output (Surface).

    Vodyanitsa-only: this must NOT be applied to every material containing
    'crystal' in other characters.
    """
    if not crystal_material or not crystal_material.use_nodes or not crystal_material.node_tree:
        return
    try:
        if 'crystal' in crystal_material.name.lower() and not is_vodyanitsa_character():
            return
    except Exception:
        pass

    tree = crystal_material.node_tree

    output_node = next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if not output_node:
        return

    body_shader = tree.nodes.get('PrimoToon') or tree.nodes.get('Body Shader')

    lightmap_img_nodes = [n for n in tree.nodes if n.type == 'TEX_IMAGE' and 'lightmap' in (n.name + " " + (n.label or "")).lower()]
    has_lightmap_image = any(n.image is not None for n in lightmap_img_nodes)

    color_source_socket = None
    # 1. Try Lightmap if an image is loaded
    if has_lightmap_image:
        if body_shader and 'Lightmap Color' in body_shader.inputs and body_shader.inputs['Lightmap Color'].links:
            color_source_socket = body_shader.inputs['Lightmap Color'].links[0].from_socket
        elif tree.nodes.get('Lightmap Lerp') and 'Color' in tree.nodes['Lightmap Lerp'].outputs:
            color_source_socket = tree.nodes['Lightmap Lerp'].outputs['Color']
        elif lightmap_img_nodes:
            for n in lightmap_img_nodes:
                if n.image and 'Color' in n.outputs:
                    color_source_socket = n.outputs['Color']
                    break

    # 2. Fallback to Diffuse Lerp / Diffuse Color
    if not color_source_socket:
        if body_shader and 'Diffuse Color' in body_shader.inputs and body_shader.inputs['Diffuse Color'].links:
            color_source_socket = body_shader.inputs['Diffuse Color'].links[0].from_socket
        elif tree.nodes.get('Diffuse Lerp') and 'Color' in tree.nodes['Diffuse Lerp'].outputs:
            color_source_socket = tree.nodes['Diffuse Lerp'].outputs['Color']
        else:
            diffuse_nodes = [n for n in tree.nodes if n.type == 'TEX_IMAGE' and 'diffuse' in (n.name + " " + (n.label or "")).lower()]
            if diffuse_nodes and 'Color' in diffuse_nodes[0].outputs:
                color_source_socket = diffuse_nodes[0].outputs['Color']

    mix_node = next((n for n in tree.nodes if n.type == 'MIX_SHADER'), None)
    trans_node = next((n for n in tree.nodes if n.type == 'BSDF_TRANSPARENT'), None)
    math_node = next((n for n in tree.nodes if n.type == 'MATH' and getattr(n, 'operation', '') == 'GREATER_THAN'), None)
    sep_node = next((n for n in tree.nodes if n.type in ('SEPARATE_COLOR', 'SEPARATE_RGB')), None)

    bsdf_loc_x = body_shader.location.x if body_shader else 0
    bsdf_loc_y = body_shader.location.y if body_shader else 0

    if not mix_node:
        mix_node = tree.nodes.new('ShaderNodeMixShader')
        mix_node.location = (bsdf_loc_x + 300, bsdf_loc_y)

    if not trans_node:
        trans_node = tree.nodes.new('ShaderNodeBsdfTransparent')
        trans_node.location = (bsdf_loc_x + 300, bsdf_loc_y - 150)
        if 'Color' in trans_node.inputs:
            trans_node.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)

    if not math_node:
        math_node = tree.nodes.new('ShaderNodeMath')
        math_node.location = (bsdf_loc_x + 100, bsdf_loc_y - 300)
        math_node.operation = 'GREATER_THAN'
        math_node.inputs[1].default_value = 0.5
        math_node.use_clamp = False

    if not sep_node:
        if hasattr(bpy.types, "ShaderNodeSeparateColor"):
            sep_node = tree.nodes.new('ShaderNodeSeparateColor')
            if hasattr(sep_node, "mode"):
                sep_node.mode = 'RGB'
        else:
            sep_node = tree.nodes.new('ShaderNodeSeparateRGB')
        sep_node.location = (bsdf_loc_x - 100, bsdf_loc_y - 300)

    if color_source_socket:
        if sep_node.inputs[0].links:
            for l in list(sep_node.inputs[0].links):
                tree.links.remove(l)
        tree.links.new(color_source_socket, sep_node.inputs[0])

    red_socket = sep_node.outputs.get('Red') or sep_node.outputs.get('R') or sep_node.outputs[0]
    if not math_node.inputs[0].links:
        tree.links.new(red_socket, math_node.inputs[0])

    if not mix_node.inputs[0].links:
        tree.links.new(math_node.outputs[0], mix_node.inputs[0])

    if not mix_node.inputs[1].links:
        tree.links.new(trans_node.outputs[0], mix_node.inputs[1])

    shader_output = surface_shader_output(body_shader)
    if shader_output is not None and (not mix_node.inputs[2].links
            or mix_node.inputs[2].links[0].from_socket != shader_output):
        tree.links.new(shader_output, mix_node.inputs[2])

    if not output_node.inputs['Surface'].links or output_node.inputs['Surface'].links[0].from_node != mix_node:
        tree.links.new(mix_node.outputs[0], output_node.inputs['Surface'])

    try:
        crystal_material.blend_method = 'BLEND'
    except Exception:
        pass

    try:
        crystal_material.shadow_method = 'NONE'
    except Exception:
        pass

    try:
        crystal_material.show_transparent_back = False
    except Exception:
        pass


class TextureImporterType(Enum):
    AVATAR = auto()
    MONSTER = auto()
    NPC = auto()
    HSR_AVATAR = auto()
    PGR_AVATAR = auto()
    PGR_CHIBI = auto()


class TextureType(Enum):
    HAIR = 'Hair'
    BODY = 'Body'
    BODY2 = 'Body2'
    FACE = 'Face'
    WEAPON = 'Weapon'


class TextureImporterFactory:
    def create(texture_importer_type, game_type: GameType):
        shader_identifier_service: ShaderIdentifierService = ShaderIdentifierServiceFactory.create(game_type.name)

        if game_type is GameType.GENSHIN_IMPACT:
            shader: GenshinImpactShaders = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

            if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER or shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER:
                # Not sure why IDE says code is unreachable, it is used
                material_names = V2_FestivityGenshinImpactMaterialNames  # V1/V2 have the same material names
            elif shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                # Not sure why IDE says code is unreachable, it is used
                material_names = V3_BonnyFestivityGenshinImpactMaterialNames
            else:
                material_names = V4_PrimoToonGenshinImpactMaterialNames

            if texture_importer_type == TextureImporterType.AVATAR:
                return GenshinAvatarTextureImporter(material_names)
            elif texture_importer_type == TextureImporterType.NPC:
                return GenshinNPCTextureImporter(material_names)
            elif texture_importer_type == TextureImporterType.MONSTER:
                return GenshinMonsterTextureImporter(material_names)
            else:
                print(f'Unknown TextureImporterType: {texture_importer_type}')
        elif game_type is GameType.HONKAI_STAR_RAIL:
            shader: HonkaiStarRailShaders = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

            if shader is HonkaiStarRailShaders.NYA222_HONKAI_STAR_RAIL_SHADER:
                material_names = Nya222HonkaiStarRailShaderMaterialNames
                texture_names = Nya222HonkaiStarRailTextureNodeNames
            else:  # shader is HonkaiStarRailShaders.STELLARTOON_HONKAI_STAR_RAIL_SHADER
                material_names = StellarToonShaderMaterialNames
                texture_names = StellarToonTextureNodeNames

            if texture_importer_type == TextureImporterType.HSR_AVATAR:
                return HonkaiStarRailAvatarTextureImporter(material_names, texture_names)
            else:
                print(f'Unknown TextureImporterType: {texture_importer_type}')
        elif game_type is GameType.PUNISHING_GRAY_RAVEN:
            if texture_importer_type == TextureImporterType.PGR_AVATAR:
                return PunishingGrayRavenAvatarTextureImporter(JaredNytsPunishingGrayRavenShaderMaterialNames,
                                                               JaredNytsPunishingGrayRavenTextureNodeNames)
            else:
                print(f'Unknown TextureImporterType: {texture_importer_type}')
        else:
            print(f'Unknown game_type: {game_type}')


class GenshinTextureImporter:
    def __init__(self, game_type: GameType, character_type: TextureImporterType):
        self.game_type = game_type
        self.character_type = character_type
        self.shader_identifier_service: ShaderIdentifierService
        self.genshin_shader_version: GenshinImpactShaders

    def import_textures(self, directory):
        raise NotImplementedError()

    '''
    Checks if all texture identifiers are in the texture name
    Use Case: I want to check if a texture has [X, Y, Z] in it.
    '''
    def is_texture_identifiers_in_texture_name(self, texture_identifiers: List[str], texture_name: str):
        assert(type(texture_identifiers) is list)  # TODO: Write unit test, programming error, input is wrong type!
        texture_identifier: str

        for texture_identifier in texture_identifiers:
            if texture_identifier.lower() not in texture_name.lower():
                return False
        return True

    def is_one_texture_identifier_in_texture_name(self, texture_identifiers: List[str], texture_name: str, normalize=False):
        for texture_identifier in texture_identifiers:
            if normalize:
                if texture_identifier.lower() in texture_name.lower():
                    return True
            else:
                if texture_identifier in texture_name:
                    return True
        return False

    '''
    Checks a groups of files to see if there is a file that has all texture identifiers in the filename
    Use Case: I want to check if there is a file with [X, Y, Z] in a group of files
    '''
    def is_texture_identifiers_in_files(self, texture_identifiers, files):
        file: str

        for file in files:
            if self.is_texture_identifiers_in_texture_name(texture_identifiers, file.lower()):
                return True
        return False

    '''
    Checks if no texture identifiers exist in each file
    Use Case: I want to check if a group of files does not have [X, Y, Z] in each filename
    '''
    def is_no_texture_identifiers_in_files(self, texture_identifiers: List[str], files: List[str]):
        for file in files:
            for texture_identifier in texture_identifiers:
                if texture_identifier.lower() in file.lower():
                    return False
        return True

    def _is_vodyanitsa_character(self):
        """True only for Vodyanitsa, so Crystal nodes are not applied globally."""
        try:
            directory = getattr(self, 'directory', None)
        except Exception:
            directory = None
        try:
            files = getattr(self, 'files', None)
        except Exception:
            files = None
        return is_vodyanitsa_character(directory, files)

    def _is_night_soul_mask_file(self, filename):
        return is_night_soul_mask_file(filename)

    def _is_genshin_shader_material(self, material):
        """
        Returns True only for replaced Genshin shader materials.
        Original FBX materials (ex. 'Avatar_Lady_Claymore_Mavuika_Mat_Leather' with a
        Principled BSDF) must NEVER receive textures via the generic
        'Image Texture' fallback, otherwise they look "textured" while still
        using the wrong shader (see Mavuika Leather bug).
        """
        if not material or not getattr(material, 'use_nodes', False) or not material.node_tree:
            return False
        prefixes = ('miHoYo - Genshin ', 'miHoYo - ', 'HoYoverse - Genshin ', 'HoYoverse - ')
        if hasattr(self, 'material_names') and getattr(self.material_names, 'MATERIAL_PREFIX', None):
            prefixes = tuple(dict.fromkeys(
                prefixes + (
                    self.material_names.MATERIAL_PREFIX,
                    getattr(self.material_names, 'MATERIAL_PREFIX_AFTER_RENAME', '') or '',
                )
            ))
            prefixes = tuple(p for p in prefixes if p)
        if material.name.startswith(prefixes):
            return True
        try:
            for n in material.node_tree.nodes:
                if n.type == 'GROUP' and n.node_tree:
                    ng = (n.node_tree.name or '').lower()
                    if any(k in ng for k in ['genshin', 'primotoon', 'hoyotoon', 'body shader', 'face shader', 'hair shader']):
                        return True
        except Exception:
            pass
        return False

    def set_diffuse_texture(self, texture_type: TextureType, material, img, override=True):
        if not material or not material.use_nodes:
            return

        if not self._is_genshin_shader_material(material):
            return

        image_filename = os.path.basename(img.filepath.replace('\\', '/')) if img and img.filepath else (img.name if img else '')
        if img and texture_role(image_filename) in ('lightmap', 'normal'):
            print(f'[GENSHIN TEXTURES] Refusing data map as diffuse: {img.name} on {material.name}')
            return

        if img:
            img.colorspace_settings.name = 'sRGB'

        nodes = find_genshin_texture_nodes(material.node_tree, 'diffuse')

        for node in nodes:
            if override or not node.image:
                node.image = img

        if material and 'crystal' in material.name.lower() and self._is_vodyanitsa_character():
            setup_crystal_material_nodes(material)

    def set_lightmap_texture(self, texture_type: TextureType, material, img, override=True):
        from setup_wizard.utils.aether_gun_pupil import disable_lightmap
        if disable_lightmap(material):
            return
        if not material or not material.use_nodes:
            return

        if not self._is_genshin_shader_material(material):
            return

        if img:
            # Never share a diffuse datablock as lightmap: Blender stores
            # colorspace per image, so sharing forces diffuse and lightmap to
            # use the same colorspace. Use a dedicated Non-Color copy instead
            # (ex. Columbina VeilShadow only has a Veil Diffuse).
            if ('diffuse' in img.name.lower()
                    or any(n.image == img for n in find_genshin_texture_nodes(material.node_tree, 'diffuse'))):
                img = make_dedicated_lightmap_copy(img)
            else:
                try:
                    img.colorspace_settings.name = 'Non-Color'
                except Exception:
                    pass
                try:
                    img.alpha_mode = 'CHANNEL_PACKED'
                except Exception:
                    pass
        nodes = find_genshin_texture_nodes(material.node_tree, 'lightmap')

        for node in nodes:
            if override or not node.image:
                node.image = img

        if material and 'crystal' in material.name.lower() and self._is_vodyanitsa_character():
            setup_crystal_material_nodes(material)

    def set_normalmap_texture(self, type: TextureType, material, img, override=True):
        if not material or not material.use_nodes:
            return

        if not self._is_genshin_shader_material(material):
            return

        img.colorspace_settings.name = 'Non-Color'
        nodes = find_genshin_texture_nodes(material.node_tree, 'normal')

        for node in nodes:
            if override or not node.image:
                node.image = img

        if self.game_type == GameType.GENSHIN_IMPACT:
            body_shader = material.node_tree.nodes.get('Body Shader') or material.node_tree.nodes.get('PrimoToon') or material.node_tree.nodes.get('HoYoToon') or material.node_tree.nodes.get('Group.006')
            if not body_shader:
                for n in material.node_tree.nodes:
                    if n.type == 'GROUP' and n.node_tree and ('Use Normal Map' in n.inputs or 'Toggle Normal Map' in n.inputs):
                        body_shader = n
                        break
            if body_shader:
                has_normal = any(n.image is not None for n in nodes)
                if 'Use Normal Map' in body_shader.inputs:
                    body_shader.inputs['Use Normal Map'].default_value = 1.0 if has_normal else 0.0
                if 'Toggle Normal Map' in body_shader.inputs:
                    body_shader.inputs['Toggle Normal Map'].default_value = bool(has_normal)

        # Deprecated. Tries only if it exists. Only for V1 Shader
        self.plug_normal_map(f'miHoYo - Genshin {type.value}', 'MUTE IF ONLY 1 UV MAP EXISTS')
        self.plug_normal_map('miHoYo - Genshin Dress', 'MUTE IF ONLY 1 UV MAP EXISTS')
        self.plug_normal_map('miHoYo - Genshin Dress1', 'MUTE IF ONLY 1 UV MAP EXISTS')
        self.plug_normal_map('miHoYo - Genshin Dress2', 'MUTE IF ONLY 1 UV MAP EXISTS')

    def set_shadow_ramp_texture(self, type: TextureType, img):
        if not img:
            return
        img.colorspace_settings.name = 'sRGB'

        img_name_low = (img.name or "").lower()
        is_hair = ('hair' in img_name_low and 'body' not in img_name_low) or type == TextureType.HAIR
        is_body2 = any(k in img_name_low for k in ['body2', 'body_2', 'body02', 'body_02', 'body1', 'body_1', 'body01', 'body_01']) or type == TextureType.BODY2
        is_aux_name = any(k in img_name_low for k in ['dress', 'shell', 'cloth', 'skirt', 'tail', 'cloak', 'gauze', 'crystal'])
        is_canonical_body = ('body' in img_name_low and not is_body2 and not is_hair and not is_aux_name) or (type == TextureType.BODY and not is_body2 and not is_hair and not is_aux_name)
        is_aux = not (is_hair or is_body2 or is_canonical_body)

        def is_valid_shadow_ramp_node(n):
            n_id = f"{n.name} {n.label or ''}".lower()
            if any(ign in n_id for ign in ['diffuse', 'lightmap', 'normal', 'mask', 'specular', 'metal', 'ao', 'face_shadow', 'face shadow']):
                return False
            return 'shadow' in n_id or 'ramp' in n_id

        # 1. Target node groups (e.g. "Body Shadow Ramp", "Hair Shadow Ramp", "Shader Textures")
        for ng in iter_scoped_node_groups():
            if not hasattr(ng, 'nodes'):
                continue
            ng_low = ng.name.lower()
            if any(ign in ng_low for ign in ['face', 'pupil', 'pupila', 'metal', 'specular', 'ao']):
                continue

            for n in ng.nodes:
                if n.type == 'TEX_IMAGE' and is_valid_shadow_ramp_node(n):
                    node_title = f"{n.name} {n.label or ''}".lower()
                    if 'hair' in node_title or ('hair' in ng_low and 'body' not in node_title):
                        if is_hair:
                            n.image = img
                        elif n.image is None and is_aux:
                            n.image = img
                    elif any(k in node_title for k in ['body2', 'body02', 'body_2', 'body1', 'body01', 'body_1']):
                        if is_body2:
                            n.image = img
                    elif 'body' in node_title or ('body' in ng_low and 'hair' not in node_title):
                        if is_canonical_body:
                            # Highest authority: canonical body ramp always takes precedence
                            n.image = img
                        elif is_aux or is_body2:
                            # Only assign as fallback if node has no image or current image is not a canonical body ramp
                            cur_name = (n.image.name.lower() if n.image else "")
                            has_canonical = n.image and ('body' in cur_name and not any(k in cur_name for k in ['body2', 'body02', 'body_2', 'body1', 'body01', 'body_1', 'dress', 'shell', 'hair', 'cloth', 'cloak', 'gauze', 'crystal']))
                            if not has_canonical:
                                if n.image is None or 'dress' in img_name_low:
                                    n.image = img

        # 2. Target materials
        for mat in iter_scoped_materials():
            if not getattr(mat, 'use_nodes', False) or not mat.node_tree:
                continue
            m_low = mat.name.lower()
            if any(k in m_low for k in ['outlines', 'outline', 'face', 'pupil', 'pupila', 'brow', 'eye']):
                continue

            for n in mat.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and is_valid_shadow_ramp_node(n):
                    node_title = f"{n.name} {n.label or ''}".lower()
                    if is_hair and ('hair' in node_title or ('hair' in m_low and 'body' not in node_title)):
                        n.image = img
                    elif is_body2 and any(k in node_title for k in ['body2', 'body02', 'body_2', 'body1', 'body01', 'body_1']):
                        n.image = img
                    elif is_canonical_body and ('body' in node_title or ('body' in m_low and 'hair' not in node_title)):
                        n.image = img
                    elif is_aux and any(p in img_name_low and p in m_low for p in ['dress', 'shell', 'cloth', 'skirt', 'tail', 'cloak', 'gauze', 'crystal']):
                        n.image = img

    def set_specular_ramp_texture(self, type: TextureType, img):
        specular_ramp_node_exists = bpy.data.node_groups.get(f'{type.value} Specular Ramp')

        if specular_ramp_node_exists:
            img.colorspace_settings.name='Non-Color'
            bpy.data.node_groups[f'{type.value} Specular Ramp'].nodes[f'{type.value}_Specular_Ramp'].image = img

    def set_face_diffuse_texture(self, face_material, img):
        self.set_diffuse_texture(TextureType.FACE, face_material, img)

        # Set Built-In Face Lightmap Value for the V3 Shader
        face_shader_node = face_material.node_tree.nodes.get('Face Shader')
        if face_shader_node:
            face_lightmap_input = face_shader_node.inputs.get('[Loli/Boy/Girl/Male/Lady]')
            global_properties = face_material.node_tree.nodes.get(ShaderNodeNames.EXTERNAL_GLOBAL_PROPERTIES)

            if not face_lightmap_input and global_properties:
                face_lightmap_input = global_properties.node_tree.nodes.get(
                    ShaderNodeNames.INTERNAL_GLOBAL_PROPERTIES).inputs.get('[Loli/Boy/Girl/Male/Lady]')

            if face_lightmap_input:
                if 'Loli' in img.name:
                    face_lightmap_input.default_value = 1.0
                elif 'Boy' in img.name:
                    face_lightmap_input.default_value = 2.0
                elif 'Girl' in img.name or 'Female' in img.name:
                    face_lightmap_input.default_value = 3.0
                elif 'Male' in img.name:
                    face_lightmap_input.default_value = 4.0
                elif 'Lady' in img.name:
                    face_lightmap_input.default_value = 5.0

    def set_face_shadow_texture(self, face_material, img):
        # V1/V2 - Node
        face_shadow_node = face_material.node_tree.nodes.get('Face_Shadow')
        if face_shadow_node:
            img.colorspace_settings.name='Non-Color'
            face_material.node_tree.nodes['Face_Shadow'].image = img

        # V4 - Node Group
        texture_node_names = self.shader_identifier_service.get_shader_texture_node_names(self.genshin_shader_version)
        face_shadow_map_node_group = bpy.data.node_groups.get(texture_node_names.FACE_SHADOW_MAP_NODE_GROUP)

        if face_shadow_map_node_group and texture_node_names.FACE_SHADOW_MAP in face_shadow_map_node_group.nodes:
            img.colorspace_settings.name='Non-Color'
            face_shadow_map_node_group.nodes[texture_node_names.FACE_SHADOW_MAP].image = img

        shadow_alpha_group = bpy.data.node_groups.get('Shadow Alpha')
        if shadow_alpha_group and 'Face_Shadow' in shadow_alpha_group.nodes:
            img.colorspace_settings.name='Non-Color'
            shadow_alpha_group.nodes['Face_Shadow'].image = img


    def set_face_lightmap_texture(self, img):
        if not img:
            return
        img.colorspace_settings.name = 'Non-Color'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass

        # 1. Direct assignment in PrimoToon v4.0 'Shader Textures' node group
        st_group = bpy.data.node_groups.get('Shader Textures')
        if st_group and 'Face_Lightmap' in st_group.nodes:
            st_group.nodes['Face_Lightmap'].image = img

        # 2. Genshin Impact Shader V1/V2/V4 via configured node names
        try:
            texture_node_names = self.shader_identifier_service.get_shader_texture_node_names(self.genshin_shader_version)
            face_lightmap_node_group = bpy.data.node_groups.get(texture_node_names.FACE_LIGHTMAP_NODE_GROUP)
            if face_lightmap_node_group and texture_node_names.FACE_LIGHTMAP in face_lightmap_node_group.nodes:
                face_lightmap_node_group.nodes[texture_node_names.FACE_LIGHTMAP].image = img
        except Exception:
            pass

        # 3. Direct node in Face material or any other material
        for mat in iter_scoped_materials():
            if 'face' in mat.name.lower() and mat.use_nodes and mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.name == 'Face_Lightmap' or (node.type == 'TEX_IMAGE' and 'face_lightmap' in node.name.lower()):
                        node.image = img

    def set_metalmap_texture(self, img):
        metallic_matcap_node_exists = bpy.data.node_groups.get('Metallic Matcap')

        if metallic_matcap_node_exists:
            bpy.data.node_groups['Metallic Matcap'].nodes['MetalMap'].image = img

    def set_glass_diffuse_texture(self, material, img):
        if not material or not material.use_nodes or not material.node_tree or not img:
            return
        img.colorspace_settings.name = 'sRGB'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        nodes = [
            material.node_tree.nodes.get('Glass_Diffuse'),
            material.node_tree.nodes.get(V4_GenshinImpactTextureNodeNames.GLASS_DIFFUSE),
            material.node_tree.nodes.get(V4_GenshinImpactTextureNodeNames.VFX_DIFFUSE),
            material.node_tree.nodes.get('Main_Diffuse'),
            material.node_tree.nodes.get('Diffuse (sRGB) (Channel Packed)'),
        ]
        assigned = False
        for node in nodes:
            if node:
                node.image = img
                assigned = True
        if not assigned:
            for node in material.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and ('diffuse' in node.name.lower() or 'diffuse' in (node.label or '').lower()):
                    node.image = img
                    assigned = True

    def set_glass_specular_texture(self, img):
        if not img:
            return
        img.colorspace_settings.name = 'Non-Color'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        for gg_name in ['Genshin Glass', 'HoYoverse - Genshin Glass']:
            gg_group = bpy.data.node_groups.get(gg_name)
            if gg_group:
                for node in gg_group.nodes:
                    if node.type == 'TEX_IMAGE':
                        node.image = img

    def set_nyx_color_ramp_texture(self, img):
        if not img:
            return
        img.colorspace_settings.name = 'sRGB'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        possible_nyx_color_ramp_node_group_names = [
            V4_GenshinImpactTextureNodeNames.SHADER_TEXTURES_NODE_GROUP,
            'Shader Textures',
        ]
        for nyx_color_ramp_node_group_name in possible_nyx_color_ramp_node_group_names:
            nyx_color_ramp_node_group = bpy.data.node_groups.get(nyx_color_ramp_node_group_name)
            if nyx_color_ramp_node_group:
                nyx_color_ramp_node = nyx_color_ramp_node_group.nodes.get(V4_GenshinImpactTextureNodeNames.NYX_COLOR_RAMP) or \
                                      nyx_color_ramp_node_group.nodes.get('NYX_Color_Ramp')
                if nyx_color_ramp_node:
                    nyx_color_ramp_node.image = img

    def set_up_night_soul_mask_texture(self, material, img):
        if not material or not material.use_nodes or not material.node_tree:
            return
        img.colorspace_settings.name = 'Non-Color'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        m_low = material.name.lower()
        is_face = 'face' in m_low
        target_node_name = 'Face_NYXmask' if is_face else 'Main_NYXmask'
        node = material.node_tree.nodes.get(target_node_name) or \
               material.node_tree.nodes.get('Main_NYXmask') or \
               material.node_tree.nodes.get('Face_NYXmask')
        if not node:
            try:
                texture_node_names = self.shader_identifier_service.get_shader_texture_node_names(self.genshin_shader_version)
                node = material.node_tree.nodes.get(texture_node_names.FACE_NIGHT_SOUL_MASK if is_face else texture_node_names.NIGHT_SOUL_MASK)
            except Exception:
                pass
        if node:
            node.image = img

    def set_nyx_noise_texture(self, img):
        if not img:
            return
        img.colorspace_settings.name = 'Non-Color'
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        ns_group = bpy.data.node_groups.get('Night Soul Blessing')
        if ns_group:
            for node in ns_group.nodes:
                if node.type == 'TEX_IMAGE':
                    node.image = img

    def has_dedicated_texture(self, part_name, tex_type):
        if not hasattr(self, 'files') or not self.files:
            return False
        return any(part_name.lower() in f.lower() and tex_type.lower() in f.lower() for f in self.files)

    def _fix_night_soul_blessing_set_depth(self):
        ng = bpy.data.node_groups.get('Night Soul Blessing')
        if not ng:
            return
        sd = ng.nodes.get('Set Depth')
        if not sd or sd.bl_idname != 'NodeUndefined':
            return
        in_sock = sd.inputs[0].links[0].from_socket if sd.inputs and sd.inputs[0].links else None
        out_targets = [l.to_socket for l in sd.outputs[0].links] if sd.outputs else []
        em = ng.nodes.new('ShaderNodeEmission')
        em.location = sd.location
        em.inputs['Strength'].default_value = 5.0
        if in_sock:
            ng.links.new(in_sock, em.inputs['Color'])
        for ts in out_targets:
            ng.links.new(em.outputs['Emission'], ts)
        ng.nodes.remove(sd)

    def set_up_night_soul_outlines_material(self):
        self._fix_night_soul_blessing_set_depth()
        night_soul_outline_material = self.create_night_soul_outlines()
        if not night_soul_outline_material or not night_soul_outline_material.node_tree:
            return None
        shader_node_names: ShaderNodeNames = self.shader_identifier_service.get_shader_node_names(self.genshin_shader_version)

        body_shader = night_soul_outline_material.node_tree.nodes.get(shader_node_names.BODY_SHADER)
        if not body_shader:
            for node in night_soul_outline_material.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree and ('outlines' in node.node_tree.name.lower() or 'hoyotoon' in node.node_tree.name.lower() or 'primotoon' in node.node_tree.name.lower()):
                    body_shader = node
                    break
        if not body_shader:
            return night_soul_outline_material

        output = body_shader.outputs.get(shader_node_names.NIGHT_SOUL_OUTPUT)
        if not output:
            for out in body_shader.outputs:
                if 'night' in out.name.lower() and 'soul' in out.name.lower():
                    output = out
                    break
        if not output:
            return night_soul_outline_material

        out_node = night_soul_outline_material.node_tree.nodes.get(shader_node_names.MATERIAL_OUTPUT_NODE)
        if not out_node:
            for node in night_soul_outline_material.node_tree.nodes:
                if node.type == 'OUTPUT_MATERIAL':
                    out_node = node
                    break
        if out_node:
            input_sock = out_node.inputs.get(shader_node_names.MATERIAL_OUTPUT_SHADER_INPUT) or out_node.inputs.get('Surface')
            if input_sock:
                night_soul_outline_material.node_tree.links.new(output, input_sock)
        try:
            night_soul_outline_material.use_screen_refraction = True
        except Exception:
            pass
        return night_soul_outline_material

    def create_night_soul_outlines(self):
        shader_material_names: ShaderMaterialNames = self.shader_identifier_service.get_shader_material_names_using_shader(self.genshin_shader_version)
        ns_name = shader_material_names.NIGHT_SOUL_OUTLINES or f'{getattr(shader_material_names, "MATERIAL_PREFIX", "HoYoverse - Genshin ")}Night Soul Outlines'
        existing = bpy.data.materials.get(ns_name)
        if existing:
            return existing

        outline_material = bpy.data.materials.get(shader_material_names.OUTLINES) or \
                           bpy.data.materials.get('HoYoverse - Genshin Outlines') or \
                           bpy.data.materials.get('miHoYo - Genshin Outlines')
        if not outline_material:
            return None
        night_soul_outlines_material = outline_material.copy()
        night_soul_outlines_material.name = ns_name
        night_soul_outlines_material.use_fake_user = True
        return night_soul_outlines_material

    def setup_dress_textures(self, texture_name, texture_img, character_type: TextureImporterType):
        shader_dress_materials = [material for material in iter_scoped_materials() if
                                  ('Genshin Dress' in material.name or 'Dress' in material.name) and 'Outlines' not in material.name and not material.name.endswith('_Mat')]
        shader_cloak_materials = [material for material in iter_scoped_materials()
                                  if 'Genshin Arm' in material.name or 'Genshin Cloak' in material.name]

        tex_name_lower = texture_name.lower()
        if 'normal' in tex_name_lower:
            target_node_names = [texture_name, 'Main_Normalmap', 'Normal Map (Non-Color) (Channel Packed)']
        elif 'lightmap' in tex_name_lower:
            target_node_names = [texture_name, 'Main_Lightmap', 'Lightmap (Non-Color) (Channel Packed)', 'Lightmap UV1 (Non-Color) (Channel Packed)']
        else:
            target_node_names = [texture_name, 'Main_Diffuse', 'Diffuse (sRGB) (Channel Packed)', 'Diffuse UV1 (sRGB) (Channel Packed)']

        if shader_cloak_materials:
            matching_orig = [material for material in iter_scoped_materials() if material.name.endswith(shader_cloak_materials[0].name.split(' ')[-1])]
            if matching_orig:
                original_cloak_material = matching_orig[0]
                actual_cloak_material = get_actual_material_name_for_dress(original_cloak_material.name, character_type.name)
                if actual_cloak_material in texture_img.name:
                    cloak_mat = bpy.data.materials.get(shader_cloak_materials[0].name)
                    if cloak_mat and cloak_mat.use_nodes:
                        nodes = find_texture_nodes(cloak_mat.node_tree, target_node_names)
                        for n in nodes:
                            n.image = texture_img

        for shader_dress_material in shader_dress_materials:
            original_dress_material = self.get_original_dress_material(shader_dress_material)
            if not original_dress_material:
                continue

            if character_type == TextureImporterType.MONSTER:
                actual_material = OriginalTextureLocatorUtils.get_monster_original_texture_part(original_dress_material)
            else:
                actual_material = get_actual_material_name_for_dress(original_dress_material.name, character_type.name)

            is_match = (
                actual_material and (
                    actual_material in texture_img.name or
                    actual_material.replace('1', '01') in texture_img.name or
                    actual_material.replace('2', '02') in texture_img.name or
                    (actual_material == 'Body1' and ('Body01' in texture_img.name or 'Body1' in texture_img.name or 'Dress01' in texture_img.name or 'Dress1' in texture_img.name)) or
                    (actual_material == 'Body2' and ('Body02' in texture_img.name or 'Body2' in texture_img.name or 'Dress02' in texture_img.name or 'Dress2' in texture_img.name))
                )
            )

            if is_match:
                print(f'Importing texture "{texture_name}" onto material "{shader_dress_material.name}"')
                if shader_dress_material.use_nodes:
                    nodes = find_texture_nodes(shader_dress_material.node_tree, target_node_names)
                    for n in nodes:
                        n.image = texture_img

    def import_textures_from_json(self, directory):
        """
        Reads material JSON files from 'Materials/' subfolder or directory if present,
        and resolves explicit shader references before scoped filename fallbacks.
        """
        candidates = [
            os.path.join(directory, "Materials"),
            os.path.join(directory, "Material"),
            directory
        ]
        materials_dir = None
        for d in candidates:
            if os.path.isdir(d) and any(not f.startswith("._") and not f.startswith(".") and f.lower().endswith('.json') and not f.startswith('Avatar_Default_Mat') for f in os.listdir(d)):
                materials_dir = d
                break

        if not materials_dir:
            return False

        image_files = []
        for root, _, files in os.walk(directory):
            if "__MACOSX" in root:
                continue
            for f in files:
                if f.startswith("._") or f.startswith("."):
                    continue
                if f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')):
                    image_files.append((f, os.path.join(root, f)))

        def is_generic_tex(fname):
            f_low = fname.lower()
            return f_low.startswith('avatar_tex_') or f_low.startswith('tex_')

        def is_related_tex(fpath):
            rel = os.path.relpath(fpath, directory).lower().replace('\\', '/')
            return '/related/' in f'/{rel}'

        # Prioritize primary character textures over generic and related/ fallback textures
        image_files.sort(key=lambda item: (is_related_tex(item[1]), is_generic_tex(item[0]), item[0].casefold(), item[1].casefold()))

        def resolve_img(tex_name, category=None):
            if not tex_name:
                return None
            t_low = os.path.splitext(tex_name.replace('\\', '/').rsplit('/', 1)[-1])[0].casefold().strip()
            category = 'ramp' if category == 'shadow_ramp' else category
            candidates = [(fname, fpath) for fname, fpath in image_files
                          if category is None or texture_role(fname) in (None, category)]

            core_part = None
            if is_generic_tex(t_low):
                core_part = t_low.replace('avatar_tex_', '').replace('tex_', '')

            # 1. Exact match with non-generic (character-specific) files first
            for fname, fpath in image_files:
                if is_generic_tex(fname):
                    continue
                stem = os.path.splitext(fname)[0].lower()
                if stem == t_low:
                    img = load_or_get_image(fpath, fname)
                    if img:
                        img.alpha_mode = 'CHANNEL_PACKED'
                        return img

            # 2. Check if a character-specific texture matches the core part suffix (e.g. Crystal_Diffuse)
            if core_part:
                matches = [(fname, fpath) for fname, fpath in candidates
                           if not is_generic_tex(fname)
                           and os.path.splitext(fname)[0].casefold().endswith('_' + core_part)]
                if len(matches) == 1:
                    fname, fpath = matches[0]
                    return load_or_get_image(fpath, fname)

            # 3. Exact stem match across all files
            for fname, fpath in image_files:
                stem = os.path.splitext(fname)[0].lower()
                if stem == t_low:
                    img = load_or_get_image(fpath, fname)
                    if img:
                        img.alpha_mode = 'CHANNEL_PACKED'
                        return img

            # A missing diffuse must not resolve to a prefix-related mask or
            # lightmap. Only accept a unique suffix variant of the same role.
            matches = [(fname, fpath) for fname, fpath in candidates
                       if os.path.splitext(fname)[0].casefold().startswith(t_low + '_')]
            if len(matches) == 1:
                fname, fpath = matches[0]
                return load_or_get_image(fpath, fname)

            return None

        imported_any = False

        def find_img_for_part(part_name, category, material_name):
            p_low = part_name.lower()
            matches = []
            for fname, fpath in image_files:
                f_low = fname.lower()
                if not re.search(r'(?:^|[ _-])' + re.escape(p_low) + r'(?:[ _.-]|$)', f_low):
                    continue
                if category == 'shadow_ramp' and any(x in f_low for x in ('specular', 'spec_ramp', 'nyx', 'holographic', 'pupil')):
                    continue
                role = 'ramp' if category == 'shadow_ramp' else category
                if texture_role(fname) == role and not any(x in f_low for x in ('eff_', 'effect', 'mask')):
                    matches.append((fname, fpath))
            # Old exports omit texture names in JSON. Match their character
            # prefix before considering generic textures from the same folder.
            prefix = re.split(r'_mat(?:_|$)', material_name.casefold())[0]
            specific = [(f, p) for f, p in matches if f.casefold().startswith(prefix + '_')]
            matches = specific or matches
            if category == 'shadow_ramp' and len(matches) > 1:
                shadow_only = [(f, p) for f, p in matches if 'shadow' in f.lower()]
                if shadow_only:
                    matches = shadow_only
            if len({os.path.splitext(f)[0].casefold() for f, _ in matches}) != 1:
                return None
            for fname, fpath in matches:
                img = load_or_get_image(fpath, fname)
                if img:
                    return img
            return None

        # Pre-pass: read JSONs and map known primary parts' pathIDs to image files
        json_data_list = []
        path_id_to_img = {}
        def reference_key(ref, category):
            return category, ref.get('m_FileID', 0), ref.get('m_PathID')

        def reference_image(properties, category):
            for prop in properties:
                ref = tex_envs.get(prop, {}).get('m_Texture', {})
                image = path_id_to_img.get(reference_key(ref, category))
                if image:
                    return image
            return None

        for jf in sorted(os.listdir(materials_dir), key=str.casefold):
            if jf.startswith("._") or jf.startswith(".") or not jf.lower().endswith('.json') or jf.startswith('Avatar_Default_Mat'):
                continue
            jpath = os.path.join(materials_dir, jf)
            try:
                with open(jpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            except Exception:
                continue
            raw_name = os.path.splitext(jf)[0]
            if raw_name.lower().endswith('.mat'):
                raw_name = raw_name[:-4]
            clean_name = raw_name[:-4] if raw_name.lower().endswith('_mat') else raw_name
            c_low = clean_name.lower()
            if 'glass_eff' in c_low:
                mat_part = 'Glass_Eff'
            elif 'glass' in c_low:
                mat_part = 'Glass'
            elif 'starcloak' in c_low or 'star_cloak' in c_low:
                mat_part = 'StarCloak'
            elif 'veilshadow' in c_low:
                mat_part = 'VeilShadow'
            elif 'effecthair' in c_low:
                mat_part = 'EffectHair'
            elif 'helmetemo' in c_low:
                mat_part = 'HelmetEmo'
            elif c_low.startswith('avatarobj'):
                # Quest object materials (ex. AvatarObj_Ani_Quest_IkhorLight_01_Mat):
                # keep the full object name so each maps to its own dedicated
                # shader material instead of collapsing to a bare index ('01').
                mat_part = clean_name
            elif c_low.startswith('skillobj'):
                # Skill Hair/Dress JSONs belong to their own materials, never
                # to the avatar's Hair/Dress shaders.
                mat_part = clean_name
            elif c_low.startswith('eff_'):
                # Effect object materials (ex. Eff_Fresnel_048_NO_00): keep the
                # full name so each effect maps to its own dedicated shader
                # material instead of collapsing to a bare index ('00').
                mat_part = clean_name
            else:
                mat_part = clean_name.split('_')[-1]
            json_data_list.append((jf, raw_name, mat_part, data))

            def _get_normalized_tex_envs(d):
                raw = d.get('m_SavedProperties', {}).get('m_TexEnvs', {})
                if isinstance(raw, dict) and raw:
                    return raw
                if isinstance(raw, list) and raw:
                    res = {}
                    for entry in raw:
                        if isinstance(entry, dict):
                            k = entry.get('Key') or (entry.get('first', {}).get('name') if isinstance(entry.get('first'), dict) else entry.get('first'))
                            v = entry.get('Value') or entry.get('second')
                            if k:
                                res[k] = v if isinstance(v, dict) else {}
                    if res:
                        return res
                # Flat Reliquary / HJT Studio JSON format: {"textures": [{"slot": "_MainTex", "name": "...", "file": "...", "empty": false}, ...]}
                raw_textures = d.get('textures')
                if isinstance(raw_textures, list):
                    res = {}
                    for entry in raw_textures:
                        if not isinstance(entry, dict) or entry.get('empty'):
                            continue
                        slot = entry.get('slot')
                        tex_name = entry.get('name') or ''
                        tex_file = entry.get('file') or ''
                        if slot and (tex_name or tex_file):
                            res[slot] = {
                                'm_Texture': {
                                    'Name': tex_name or os.path.splitext(os.path.basename(tex_file))[0],
                                    'File': tex_file,
                                }
                            }
                    if res:
                        return res
                return {}

            tex_envs = _get_normalized_tex_envs(data)
            if mat_part.lower() in ['hair', 'body', 'body1', 'body2', 'face', 'cloak']:
                for prop, cat in [
                    ('_MainTex', 'diffuse'), ('_BaseTexV2', 'diffuse'), ('_BaseTex', 'diffuse'),
                    ('_LightMapTex', 'lightmap'),
                    ('_BumpMap', 'normal'),
                    ('_PackedShadowRampTex', 'shadow_ramp'), ('_ShadowRampTex', 'shadow_ramp')
                ]:
                    tex_obj = tex_envs.get(prop, {}).get('m_Texture', {})
                    pid = tex_obj.get('m_PathID')
                    pname = tex_obj.get('Name')
                    key = reference_key(tex_obj, cat)
                    if pid and pid != 0 and key not in path_id_to_img:
                        if pname:
                            img = resolve_img(pname, cat)
                            if img:
                                path_id_to_img[key] = img
                        if key not in path_id_to_img:
                            img = find_img_for_part(mat_part, cat, raw_name)
                            if img:
                                path_id_to_img[key] = img

        for jf, raw_name, mat_part, data in json_data_list:
            tex_envs = _get_normalized_tex_envs(data)

            target_mat = None
            if mat_part.lower() == 'pupil':
                target_mat = bpy.data.materials.get(getattr(self.material_names, 'NEW_PUPIL', f'{self.material_names.MATERIAL_PREFIX}New Pupil')) or \
                             bpy.data.materials.get('HoYoverse - Genshin New Pupil') or \
                             bpy.data.materials.get('miHoYo - Genshin New Pupil') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}{mat_part}') or \
                             bpy.data.materials.get('HoYoverse - Genshin Pupil')
            elif mat_part.lower() == 'cloak':
                target_mat = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}StarCloak') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Cloak') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VFX') or \
                             next((m for m in iter_scoped_materials() if 'starcloak' in m.name.lower() or 'cloak' in m.name.lower() or 'vfx' in m.name.lower()), None)
            elif hasattr(self, 'material_names') and hasattr(self.material_names, 'MATERIAL_PREFIX'):
                target_mat = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}{mat_part}')

            if not target_mat:
                # Prefer shader materials over original FBX materials (ex. Mavuika Leather).
                for mat in iter_scoped_materials():
                    if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower():
                        if is_mat_part_match(mat.name, mat_part) and self._is_genshin_shader_material(mat):
                            target_mat = mat
                            break
                if not target_mat:
                    for mat in iter_scoped_materials():
                        if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower():
                            if is_mat_part_match(mat.name, mat_part):
                                target_mat = mat
                                break

            if not target_mat and mat_part.lower() == 'pupil':
                target_mat = bpy.data.materials.get(getattr(self.material_names, 'NEW_PUPIL', f'{self.material_names.MATERIAL_PREFIX}New Pupil')) or \
                             bpy.data.materials.get('HoYoverse - Genshin New Pupil') or \
                             bpy.data.materials.get('miHoYo - Genshin New Pupil') or \
                             bpy.data.materials.get(getattr(self.material_names, 'PUPIL', f'{self.material_names.MATERIAL_PREFIX}Pupil')) or \
                             next((m for m in iter_scoped_materials() if 'pupil' in m.name.lower() and 'outlines' not in m.name.lower()), None)

            if not target_mat and mat_part.lower() == 'brow':
                target_mat = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Brow') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Face')

            if not target_mat and mat_part.lower() == 'cloak':
                target_mat = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}StarCloak') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Cloak') or \
                             bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VFX')

            if not target_mat:
                for mat in iter_scoped_materials():
                    if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower():
                        if raw_name.lower() in mat.name.lower() and self._is_genshin_shader_material(mat):
                            target_mat = mat
                            break
                if not target_mat:
                    for mat in iter_scoped_materials():
                        if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower():
                            if raw_name.lower() in mat.name.lower():
                                target_mat = mat
                                break

            if not target_mat:
                target_mat = bpy.data.materials.get(raw_name)

            if not target_mat:
                continue

            diffuse_img = None
            diffuse_tex_name = tex_envs.get('_MainTex', {}).get('m_Texture', {}).get('Name') or \
                               tex_envs.get('_BaseTexV2', {}).get('m_Texture', {}).get('Name') or \
                               tex_envs.get('_BaseTex', {}).get('m_Texture', {}).get('Name')
            if diffuse_tex_name:
                diffuse_img = resolve_img(diffuse_tex_name, 'diffuse')
            if not diffuse_img:
                diffuse_img = reference_image(('_MainTex', '_BaseTexV2', '_BaseTex'), 'diffuse')
            if not diffuse_img:
                diffuse_img = find_img_for_part(mat_part, 'diffuse', raw_name)
            if not diffuse_img and mat_part.lower() == 'dress':
                if 'collei' in directory.lower() or 'collei' in raw_name.lower():
                    diffuse_img = find_img_for_part('Hair', 'diffuse', raw_name)
                else:
                    diffuse_img = find_img_for_part('Body', 'diffuse', raw_name)

            is_hair_mat = (
                mat_part.lower() in ['hair', 'effecthair', 'helmet', 'helmetemo'] or
                (mat_part.lower() == 'dress' and (
                    (diffuse_img and 'hair' in diffuse_img.name.lower()) or
                    'collei' in directory.lower() or 'collei' in raw_name.lower()
                ))
            )
            tex_type = TextureType.HAIR if is_hair_mat else TextureType.BODY

            if diffuse_img:
                if mat_part.lower() == 'face':
                    self.set_face_diffuse_texture(target_mat, diffuse_img)
                elif mat_part.lower() in ['pupil', 'pupila', 'new pupil'] or ('pupil' in target_mat.name.lower() and 'outlines' not in target_mat.name.lower()):
                    pass  # Handled below by multi-pupil resolver
                elif mat_part.lower() in ['glass', 'glass_eff', 'starcloak'] or any(k in target_mat.name.lower() for k in ['glass', 'vfx', 'starcloak']):
                    self.set_glass_diffuse_texture(target_mat, diffuse_img)
                    self.set_diffuse_texture(tex_type, target_mat, diffuse_img)
                else:
                    self.set_diffuse_texture(tex_type, target_mat, diffuse_img)
                imported_any = True

            # Glass Specular Texture (Eff_Mask_171.png)
            glass_spec_name = tex_envs.get('_GlassSpecularTex', {}).get('m_Texture', {}).get('Name')
            if glass_spec_name:
                g_spec_img = resolve_img(glass_spec_name)
                if g_spec_img:
                    self.set_glass_specular_texture(g_spec_img)
                    imported_any = True
            elif mat_part.lower() in ['glass', 'glass_eff']:
                for fname, fpath in image_files:
                    if 'eff_mask_171' in fname.lower() or 'glassspecular' in fname.lower() or 'glass_specular' in fname.lower():
                        g_spec_img = resolve_img(os.path.splitext(fname)[0])
                        if g_spec_img:
                            self.set_glass_specular_texture(g_spec_img)
                            imported_any = True
                            break

            if mat_part.lower() == 'face':
                # Face Lightmap
                face_lm_name = tex_envs.get('_FaceMapTex', {}).get('m_Texture', {}).get('Name') or \
                               tex_envs.get('_FaceLightmap', {}).get('m_Texture', {}).get('Name')
                face_lm_img = resolve_img(face_lm_name) if face_lm_name else None
                if not face_lm_img:
                    for fname, fpath in image_files:
                        f_low = fname.lower()
                        if any(k in f_low for k in ['facelightmap', 'face_lightmap', 'face lightmap']):
                            face_lm_img = resolve_img(os.path.splitext(fname)[0])
                            if face_lm_img:
                                break
                if face_lm_img:
                    self.set_face_lightmap_texture(face_lm_img)
                    imported_any = True

                # Face Shadow Map
                face_shadow_name = tex_envs.get('_LightMapTex', {}).get('m_Texture', {}).get('Name') or \
                                  tex_envs.get('_FaceShadow', {}).get('m_Texture', {}).get('Name') or \
                                  tex_envs.get('_FaceShadowMap', {}).get('m_Texture', {}).get('Name')
                face_shadow_img = resolve_img(face_shadow_name) if face_shadow_name else None
                if not face_shadow_img:
                    for fname, fpath in image_files:
                        f_low = fname.lower()
                        if ('face' in f_low and 'shadow' in f_low and 'ramp' not in f_low) or 'face_shadow' in f_low:
                            face_shadow_img = resolve_img(os.path.splitext(fname)[0])
                            if face_shadow_img:
                                break
                if face_shadow_img:
                    self.set_face_shadow_texture(target_mat, face_shadow_img)
                    imported_any = True

            # Metal Map (check for all materials, e.g., Face, Glass, Body)
            metal_name = tex_envs.get('_MTMap', {}).get('m_Texture', {}).get('Name') or \
                         tex_envs.get('_MetalMap', {}).get('m_Texture', {}).get('Name')
            metal_img = resolve_img(metal_name) if metal_name else None
            if not metal_img and mat_part.lower() in ['face', 'glass', 'body']:
                for fname, fpath in image_files:
                    if 'metalmap' in fname.lower() or 'metal_map' in fname.lower():
                        metal_img = resolve_img(os.path.splitext(fname)[0])
                        if metal_img:
                            break
            if metal_img:
                self.set_metalmap_texture(metal_img)
                imported_any = True

            if mat_part.lower() not in ['face', 'pupil', 'pupila', 'new pupil'] and not any(k in target_mat.name.lower() for k in ['face', 'pupil', 'pupila']):
                lightmap_img = None
                lightmap_tex_name = tex_envs.get('_LightMapTex', {}).get('m_Texture', {}).get('Name')
                if lightmap_tex_name:
                    lightmap_img = resolve_img(lightmap_tex_name, 'lightmap')
                if not lightmap_img:
                    lightmap_img = reference_image(('_LightMapTex',), 'lightmap')
                if not lightmap_img:
                    lightmap_img = find_img_for_part(mat_part, 'lightmap', raw_name)
                if not lightmap_img and mat_part.lower() == 'dress':
                    if is_hair_mat:
                        lightmap_img = find_img_for_part('Hair', 'lightmap', raw_name)
                    else:
                        lightmap_img = find_img_for_part('Body', 'lightmap', raw_name)

                # If no lightmap exists, fallback to diffuse image
                if not lightmap_img and diffuse_img:
                    lightmap_img = diffuse_img

                if lightmap_img:
                    self.set_lightmap_texture(tex_type, target_mat, lightmap_img)
                    imported_any = True

                bump_img = None
                bump_tex_name = tex_envs.get('_BumpMap', {}).get('m_Texture', {}).get('Name')
                if bump_tex_name:
                    bump_img = resolve_img(bump_tex_name, 'normal')
                if not bump_img:
                    bump_img = reference_image(('_BumpMap',), 'normal')
                if not bump_img:
                    bump_img = find_img_for_part(mat_part, 'normal', raw_name)
                if not bump_img and mat_part.lower() == 'dress':
                    if is_hair_mat:
                        bump_img = find_img_for_part('Hair', 'normal', raw_name)
                    else:
                        bump_img = find_img_for_part('Body', 'normal', raw_name)

                if bump_img:
                    self.set_normalmap_texture(tex_type, target_mat, bump_img)
                    imported_any = True

                shadow_ramp_img = None
                shadow_ramp_name = tex_envs.get('_PackedShadowRampTex', {}).get('m_Texture', {}).get('Name') or \
                                   tex_envs.get('_ShadowRampTex', {}).get('m_Texture', {}).get('Name')
                if shadow_ramp_name:
                    shadow_ramp_img = resolve_img(shadow_ramp_name, 'shadow_ramp')
                if not shadow_ramp_img:
                    shadow_ramp_img = reference_image(('_PackedShadowRampTex', '_ShadowRampTex'), 'shadow_ramp')
                if not shadow_ramp_img:
                    shadow_ramp_img = find_img_for_part(mat_part, 'shadow_ramp', raw_name)
                if not shadow_ramp_img and mat_part.lower() == 'dress':
                    if is_hair_mat:
                        shadow_ramp_img = find_img_for_part('Hair', 'shadow_ramp', raw_name)
                    else:
                        shadow_ramp_img = find_img_for_part('Body', 'shadow_ramp', raw_name)

                if shadow_ramp_img:
                    s_name_low = ((shadow_ramp_name or "") + " " + shadow_ramp_img.name).lower()
                    if 'hair' in s_name_low and 'body' not in s_name_low:
                        ramp_tex_type = TextureType.HAIR
                    elif 'body2' in s_name_low:
                        ramp_tex_type = TextureType.BODY2
                    elif 'body' in s_name_low and 'hair' not in s_name_low:
                        ramp_tex_type = TextureType.BODY
                    else:
                        ramp_tex_type = tex_type
                    self.set_shadow_ramp_texture(ramp_tex_type, shadow_ramp_img)
                    imported_any = True

            # If equipment, assign white shadow ramp and set Use Alpha = 1
            is_mat_equip = target_mat.name.lower().startswith(('equip_', 'equipskin_')) or \
                           any(obj.name.startswith(('Equip_', 'EquipSkin_')) for obj in bpy.data.objects)
            if is_mat_equip:
                white_ramp = get_or_create_white_texture("White_Shadow_Ramp")
                self.set_shadow_ramp_texture(TextureType.BODY, white_ramp)
                set_use_alpha_on_material(target_mat, 1.0)

            # Pupil diffuse textures, ramp, and highlight (for Pupil and New Pupil)
            if mat_part.lower() in ['pupil', 'pupila', 'new pupil'] or ('pupil' in target_mat.name.lower() and 'outlines' not in target_mat.name.lower()):
                pupil_imgs = {}
                for fname, fpath in image_files:
                    f_low = fname.lower()
                    if ('pupil' in f_low or 'pupila' in f_low or 'eyepupil' in f_low) and 'diffuse' in f_low and f_low.endswith(('.png', '.tga', '.dds', '.jpg')):
                        p_img = resolve_img(os.path.splitext(fname)[0])
                        if p_img:
                            p_img.alpha_mode = 'CHANNEL_PACKED'
                            p_img.colorspace_settings.name = 'sRGB'
                            after_pupil = f_low.split('pupil', 1)[-1]
                            if any(k in after_pupil for k in ['01', '1']):
                                pupil_imgs['01'] = p_img
                                pupil_imgs['1'] = p_img
                            elif any(k in after_pupil for k in ['02', '2']):
                                pupil_imgs['02'] = p_img
                                pupil_imgs['2'] = p_img
                            elif any(k in after_pupil for k in ['03', '3']):
                                pupil_imgs['03'] = p_img
                                pupil_imgs['3'] = p_img
                            elif any(k in after_pupil for k in ['04', '4']):
                                pupil_imgs['04'] = p_img
                                pupil_imgs['4'] = p_img
                            else:
                                pupil_imgs['01'] = p_img
                                pupil_imgs['1'] = p_img
                if diffuse_tex_name and '01' not in pupil_imgs:
                    p1_img = resolve_img(diffuse_tex_name)
                    if p1_img:
                        p1_img.alpha_mode = 'CHANNEL_PACKED'
                        p1_img.colorspace_settings.name = 'sRGB'
                        pupil_imgs['01'] = p1_img
                        pupil_imgs['1'] = p1_img

                # Pupil Blend / Packed Ramp
                pupil_ramp_tex_name = tex_envs.get('_PupilBlendRamp', {}).get('m_Texture', {}).get('Name') or \
                                      tex_envs.get('_PupilPackedRamp', {}).get('m_Texture', {}).get('Name') or \
                                      tex_envs.get('_PupilRamp', {}).get('m_Texture', {}).get('Name')
                pupil_ramp_img = resolve_img(pupil_ramp_tex_name) if pupil_ramp_tex_name else None
                if not pupil_ramp_img:
                    ramp_candidates = []
                    for fname, fpath in image_files:
                        f_low = fname.lower()
                        if 'pupil' in f_low and 'blend' in f_low and 'ramp' in f_low:
                            ramp_candidates.append((5, fname))
                        elif 'pupil' in f_low and 'blend' in f_low:
                            ramp_candidates.append((4, fname))
                        elif 'pupil' in f_low and 'packed' in f_low and 'ramp' in f_low:
                            ramp_candidates.append((3, fname))
                        elif 'pupil' in f_low and 'packed' in f_low:
                            ramp_candidates.append((2, fname))
                        elif 'pupil' in f_low and 'ramp' in f_low:
                            ramp_candidates.append((1, fname))
                    if ramp_candidates:
                        ramp_candidates.sort(key=lambda x: x[0], reverse=True)
                        pupil_ramp_img = resolve_img(os.path.splitext(ramp_candidates[0][1])[0])

                # Eye Highlight / Highlight Mask
                highlight_tex_name = tex_envs.get('_EyeHighlightTex', {}).get('m_Texture', {}).get('Name') or \
                                     tex_envs.get('_HighlightMask', {}).get('m_Texture', {}).get('Name') or \
                                     tex_envs.get('_EyeLightTex', {}).get('m_Texture', {}).get('Name') or \
                                     tex_envs.get('_HighlightTex', {}).get('m_Texture', {}).get('Name') or \
                                     tex_envs.get('_EyeHighlight', {}).get('m_Texture', {}).get('Name') or \
                                     tex_envs.get('_SDFGradientMap', {}).get('m_Texture', {}).get('Name')
                h_img = resolve_img(highlight_tex_name) if highlight_tex_name else None
                if not h_img:
                    for fname, fpath in image_files:
                        f_low = fname.lower()
                        if ('eyehighlight' in f_low or 'eyelight' in f_low or 'eye_highlight' in f_low or 'eye_light' in f_low) or ('highlight' in f_low and ('diffuse' in f_low or 'mask' in f_low)):
                            h_img = resolve_img(os.path.splitext(fname)[0])
                            if h_img:
                                break

                target_mats = [target_mat] if target_mat else []
                from setup_wizard.utils.aether_gun_pupil import is_aether_gun, TAG as AETHER_GUN_PUPIL
                if is_aether_gun(material_name=raw_name):
                    target_mats.extend(m for m in iter_scoped_materials() if m.get(AETHER_GUN_PUPIL) and m not in target_mats)
                new_pupil_mat = bpy.data.materials.get('HoYoverse - Genshin New Pupil') or \
                                bpy.data.materials.get(getattr(self.material_names, 'NEW_PUPIL', None))
                if new_pupil_mat and new_pupil_mat not in target_mats:
                    target_mats.append(new_pupil_mat)
                for tmat in target_mats:
                    self.set_new_pupil_material_textures(tmat, pupil_imgs, pupil_ramp_img, None)
                if h_img:
                    hl_mats = [
                        m for m in iter_scoped_materials()
                        if m.use_nodes and 'highlight' in m.name.lower() and 'outlines' not in m.name.lower()
                    ]
                    if not hl_mats:
                        hl_mat = bpy.data.materials.get(getattr(self.material_names, 'HIGHLIGHT', f'{self.material_names.MATERIAL_PREFIX}Highlight')) or \
                                 bpy.data.materials.get('HoYoverse - Genshin Highlight') or \
                                 bpy.data.materials.get('Genshin Highlight')
                        if hl_mat:
                            hl_mats = [hl_mat]
                    for hl_mat in hl_mats:
                        self.set_highlight_mask_texture(hl_mat, h_img)

                try:
                    from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import setup_new_pupil_highlight_layer
                    for obj in bpy.data.objects:
                        if obj.type == 'MESH':
                            mats = [s.material for s in obj.material_slots if s.material]
                            if any('new pupil' in m.name.lower() or m.name in DURIN_EYE_MATERIAL_NAMES for m in mats) and not any('highlight' in m.name.lower() for m in mats):
                                setup_new_pupil_highlight_layer(obj, self.material_names)
                except Exception as e_hl_split:
                    print(f"[HIGHLIGHT LAYER] Notice ensuring pupil highlight layer: {e_hl_split}")
                imported_any = True

            stockings_name = tex_envs.get('_ShiningCustomIDMask_V2', {}).get('m_Texture', {}).get('Name')
            if stockings_name:
                stock_img = resolve_img(stockings_name)
                if stock_img:
                    self.set_stocking_texture(stock_img)
                    imported_any = True

            # Night Soul / NYX Properties
            nyx_ramp_name = tex_envs.get('_NyxStateOutlineColorRamp', {}).get('m_Texture', {}).get('Name')
            if nyx_ramp_name:
                nyx_ramp_img = resolve_img(nyx_ramp_name)
                if nyx_ramp_img:
                    self.set_nyx_color_ramp_texture(nyx_ramp_img)
                    self.set_up_night_soul_outlines_material()
                    imported_any = True

            nyx_mask_name = tex_envs.get('_TempNyxStatePaintMaskTex', {}).get('m_Texture', {}).get('Name') or \
                            tex_envs.get('_MaterialMasksTex', {}).get('m_Texture', {}).get('Name')
            if nyx_mask_name:
                nyx_mask_img = resolve_img(nyx_mask_name)
                if nyx_mask_img:
                    self.set_up_night_soul_mask_texture(target_mat, nyx_mask_img)
                    # Propagate body mask to other body-like materials (Leather, Clothes, SkillObj)
                    if any(k in target_mat.name.lower() for k in ['body', 'face']):
                        for mat in iter_scoped_materials():
                            if mat.use_nodes and 'outlines' not in mat.name.lower():
                                self.set_up_night_soul_mask_texture(mat, nyx_mask_img)
                    self.set_up_night_soul_outlines_material()
                    imported_any = True

            nyx_noise_name = tex_envs.get('_NyxStateOutlineNoise', {}).get('m_Texture', {}).get('Name')
            if nyx_noise_name:
                nyx_noise_img = resolve_img(nyx_noise_name)
                if nyx_noise_img:
                    self.set_nyx_noise_texture(nyx_noise_img)
                    self.set_up_night_soul_outlines_material()
                    imported_any = True

        # Global fallback: ensure Face Lightmap is set if present in image files
        st_group = bpy.data.node_groups.get('Shader Textures')
        if st_group and 'Face_Lightmap' in st_group.nodes and not st_group.nodes['Face_Lightmap'].image:
            for fname, fpath in image_files:
                f_low = fname.lower()
                if any(k in f_low for k in ['facelightmap', 'face_lightmap', 'face lightmap']):
                    flm = resolve_img(os.path.splitext(fname)[0])
                    if flm:
                        self.set_face_lightmap_texture(flm)
                        imported_any = True
                        break

        # Fallback for Specular Ramp
        for fname, fpath in image_files:
            f_low = fname.lower()
            if 'specular_ramp' in f_low:
                spec_img = resolve_img(os.path.splitext(fname)[0])
                if spec_img:
                    self.set_specular_ramp_texture(TextureType.BODY, spec_img)
                    imported_any = True
                    break

        # Fallback for Night Soul (NYX) Color Ramp
        st_group = bpy.data.node_groups.get('Shader Textures')
        nyx_node = st_group.nodes.get('NYX_Color_Ramp') if st_group else None
        if nyx_node and not nyx_node.image:
            for fname, fpath in image_files:
                f_low = fname.lower()
                if ('nyx' in f_low and 'ramp' in f_low) or 'nyxstate_ramp' in f_low:
                    nyx_img = resolve_img(os.path.splitext(fname)[0])
                    if nyx_img:
                        self.set_nyx_color_ramp_texture(nyx_img)
                        self.set_up_night_soul_outlines_material()
                        imported_any = True
                        break

        # Fallback for Night Soul Mask across materials.
        # NOTE: generic '*_Mask' files such as Tail_Mask (GelPlaneTex) or
        # Eff_Stages_MagForce_13_Mask must NEVER become a NYX mask. Only true
        # Night Soul masks (nyx / night soul / paintmask / materialmasks) qualify.
        # Vodyanitsa has no NYX mask at all, so nothing should be assigned.
        has_any_mask = any(
            (m.node_tree.nodes.get('Main_NYXmask') and m.node_tree.nodes['Main_NYXmask'].image) or
            (m.node_tree.nodes.get('Face_NYXmask') and m.node_tree.nodes['Face_NYXmask'].image)
            for m in iter_scoped_materials() if m.use_nodes and m.node_tree
        )
        if not has_any_mask:
            for fname, fpath in image_files:
                if not is_night_soul_mask_file(fname):
                    continue
                mask_img = resolve_img(os.path.splitext(fname)[0])
                if mask_img:
                    for mat in iter_scoped_materials():
                        if mat.use_nodes:
                            self.set_up_night_soul_mask_texture(mat, mask_img)
                    self.set_up_night_soul_outlines_material()
                    imported_any = True
                    break

        # Fallback for Night Soul Outline Noise
        for fname, fpath in image_files:
            if is_night_soul_noise_file(fname):
                noise_img = resolve_img(os.path.splitext(fname)[0])
                if noise_img:
                    self.set_nyx_noise_texture(noise_img)
                    self.set_up_night_soul_outlines_material()
                    imported_any = True
                    break

        return imported_any

    def import_part_texture_to_matching_materials(self, file, img):
        """
        Dynamically matches textures for Body01..04, Body1..4, Dress01..04, Dress1..4, Dress, Tail, Ribbon, VeilShadow, Stockings, Arm, Cloak, Helmet, etc.
        to their corresponding materials and assigns Diffuse, Lightmap, or Normal Map nodes via find_texture_nodes.
        """
        f_lower = file.lower()
        is_diffuse = 'diffuse' in f_lower
        is_lightmap = 'lightmap' in f_lower or 'light_map' in f_lower
        is_normal = 'normal' in f_lower or 'normalmap' in f_lower
        is_shadow_ramp = 'shadow_ramp' in f_lower
        is_sdf = 'sdf' in f_lower

        if not (is_diffuse or is_lightmap or is_normal or is_shadow_ramp or is_sdf):
            return False

        if any(k in f_lower for k in ['facelightmap', 'face_lightmap', 'face lightmap', 'face_shadow', 'face_diffuse']):
            return False

        matched_any = False

        if file.startswith('Beyd_Avatar_'):
            from setup_wizard.milastra.milastra_utils import parse_milastra_part_name
            part = parse_milastra_part_name(file)
            if part:
                part_lower = part.lower()
                tex_type = (
                    TextureType.HAIR if part_lower in ('hair', 'headwear')
                    else TextureType.FACE if part_lower in ('face', 'eyebrow', 'pupil')
                    else TextureType.BODY
                )
                target_materials = [
                    mat for mat in iter_scoped_materials()
                    if mat.use_nodes
                    and 'outlines' not in mat.name.lower()
                    and 'outline' not in mat.name.lower()
                    and mat.name.lower().endswith(f' {part_lower}')
                    and self._is_genshin_shader_material(mat)
                ]
                for target_mat in target_materials:
                    if part_lower == 'face':
                        if is_diffuse:
                            self.set_face_diffuse_texture(target_mat, img)
                            matched_any = True
                        elif is_lightmap or 'sdf' in f_lower or 'shadow' in f_lower:
                            self.set_face_shadow_texture(target_mat, img)
                            self.set_face_lightmap_texture(img)
                            matched_any = True
                    else:
                        if is_diffuse:
                            self.set_diffuse_texture(tex_type, target_mat, img)
                            matched_any = True
                        elif is_lightmap:
                            self.set_lightmap_texture(tex_type, target_mat, img)
                            matched_any = True
                        elif is_normal:
                            self.set_normalmap_texture(tex_type, target_mat, img)
                            matched_any = True
                if is_shadow_ramp:
                    self.set_shadow_ramp_texture(tex_type, img)
                    matched_any = True
                if matched_any:
                    return True

        # Match equipment / weapon textures directly
        if f_lower.startswith(('equip_', 'equipskin_')) or 'equip' in f_lower:
            equip_materials = [
                mat for mat in iter_scoped_materials()
                if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower() and ('body' in mat.name.lower() or 'equip' in mat.name.lower())
                and self._is_genshin_shader_material(mat)
            ]
            if not equip_materials:
                equip_materials = [
                    mat for mat in iter_scoped_materials()
                    if mat.use_nodes and 'outlines' not in mat.name.lower() and 'pupil' not in mat.name.lower() and 'face' not in mat.name.lower()
                    and self._is_genshin_shader_material(mat)
                ]
            for target_mat in equip_materials:
                if is_diffuse:
                    self.set_diffuse_texture(TextureType.BODY, target_mat, img)
                    matched_any = True
                elif is_lightmap:
                    self.set_lightmap_texture(TextureType.BODY, target_mat, img)
                    matched_any = True
                elif is_normal:
                    self.set_normalmap_texture(TextureType.BODY, target_mat, img)
                    matched_any = True
                elif is_shadow_ramp:
                    self.set_shadow_ramp_texture(TextureType.BODY, img)
                    matched_any = True
            if matched_any:
                return True

        parts_to_check = [
            'body04', 'body03', 'body02', 'body01', 'body_04', 'body_03', 'body_02', 'body_01', 'body4', 'body3', 'body2', 'body1',
            'dress04', 'dress03', 'dress02', 'dress01', 'dress_04', 'dress_03', 'dress_02', 'dress_01', 'dress4', 'dress3', 'dress2', 'dress1',
            'tail', 'ribbon', 'veilshadow', 'veil', 'stockings', 'arm', 'cloak', 'helmetemo', 'helmet', 'gauntlet', 'leather', 'skirt',
            'glass_eff', 'glass', 'starcloak', 'wing', 'wings', 'crystal', 'dress', 'body'
        ]

        for part in parts_to_check:
            if part in f_lower:
                # If this file is generic (e.g. Avatar_Tex_Crystal_Diffuse.png) and a character-specific file exists in the directory, skip it
                if f_lower.startswith('avatar_tex_') or f_lower.startswith('tex_'):
                    if hasattr(self, 'files') and self.files:
                        category_key = 'diffuse' if is_diffuse else 'lightmap' if is_lightmap else 'normal' if is_normal else 'shadow_ramp'
                        has_character_specific = any(
                            part in f.lower() and category_key in f.lower() and not f.lower().startswith('avatar_tex_') and not f.lower().startswith('tex_')
                            for f in self.files
                        )
                        if has_character_specific:
                            return False

                matching_materials = [
                    mat for mat in iter_scoped_materials()
                    if mat.use_nodes and 'outlines' not in mat.name.lower() and 'outline' not in mat.name.lower() and is_mat_part_match(mat.name, part)
                    and self._is_genshin_shader_material(mat)
                ]

                if matching_materials:
                    for target_mat in matching_materials:
                        if is_diffuse:
                            self.set_diffuse_texture(TextureType.BODY, target_mat, img)
                            matched_any = True
                        elif is_lightmap:
                            self.set_lightmap_texture(TextureType.BODY, target_mat, img)
                            matched_any = True
                        elif is_normal:
                            self.set_normalmap_texture(TextureType.BODY, target_mat, img)
                            matched_any = True
                        elif is_shadow_ramp:
                            self.set_shadow_ramp_texture(TextureType.BODY, img)
                            matched_any = True
                    break

        return matched_any

    def get_original_dress_material(self, shader_dress_material):
        for material in iter_scoped_materials():
            is_not_original_material = (self.material_names.MATERIAL_PREFIX and material.name.startswith(self.material_names.MATERIAL_PREFIX)) or \
                                       (self.material_names.MATERIAL_PREFIX_AFTER_RENAME and material.name.startswith(self.material_names.MATERIAL_PREFIX_AFTER_RENAME))
            if is_not_original_material:
                continue

            is_playable_character_original_material = material.name.endswith(shader_dress_material.name.split(' ')[-1])
            # ex. 'Monster_Fatuus_Agent_01_Fire_Dress_Mat' and 'HoYoverse - Genshin Dress'
            # ex. 'Monster_Eremite_Male_Strong_Katar_01_Rock_Dress_Mat' and 'HoYoverse - Genshin Dress'
            is_npc_original_material = len(material.name.split('_')) > 2 and material.name.split('_')[-2].endswith(shader_dress_material.name.split(' ')[-1])

            if is_playable_character_original_material or is_npc_original_material:
                return material  # material that ends with 'Dress', 'Dress1', 'Dress2'

    def does_dress_texture_exist_in_directory_files(self):
        dress_texture_detected = False
        for file in self.files:
            if 'Dress' in file and '.png' in file:
                dress_texture_detected = True
        return dress_texture_detected

    def set_face_material_id(self, face_material, image):
        character_to_face_material_id_map = {
            'Collei': 5,
            'Cyno': 3,
            'DilucCostumeFlamme': 3,
            'Faruzan': 3,
            'AyakaCostumeFruhling': 5,
            'Ayato': 3,
            'KleeCostumeWitch': 3,
            'Linette': 3,  # Lynette
            'Liney': 3,  # Lyney
            'Nilou': 3,
            'Kokomi': 3,
            'Tighnari': 3,
            'Yelan': 3,
        }

        shader_has_face_material_id = self.genshin_shader_version is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER

        # No longer a field in V3 shader
        if shader_has_face_material_id:
            for character_name in character_to_face_material_id_map.keys():
                if character_name in image.name:
                    shader_node_names = self.shader_identifier_service.get_shader_node_names(self.genshin_shader_version)
                    if face_material.node_tree.nodes.get(shader_node_names.FACE_SHADER):
                        face_shader_node = face_material.node_tree.nodes[shader_node_names.FACE_SHADER]
                        face_shader_node.inputs[shader_node_names.FACE_MATERIAL_ID].default_value = \
                            character_to_face_material_id_map[character_name]

    def set_body_hair_output_on_face_shader(self, face_material, image):
        characters_needing_hair_output = [
            'Funingna',  # Furina
        ]

        shader_has_body_hair_output = self.genshin_shader_version is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER

        if shader_has_body_hair_output:
            for character_name in characters_needing_hair_output:
                shader_node_names = self.shader_identifier_service.get_shader_node_names(self.genshin_shader_version)
                if character_name in image.name and face_material.node_tree.nodes.get(shader_node_names.FACE_SHADER):
                    face_shader_node = face_material.node_tree.nodes[shader_node_names.FACE_SHADER]
                    face_shader_node_hair_output = face_shader_node.outputs.get('Hair')

                    depth_based_rim_node = face_material.node_tree.nodes.get(shader_node_names.DEPTH_BASED_RIM)
                    is_depth_based_rim_node = depth_based_rim_node and depth_based_rim_node.inputs.get('Lit Factor')

                    if is_depth_based_rim_node:
                        depth_based_rim_node_input = depth_based_rim_node.inputs.get('Input')
                        face_material.node_tree.links.new(
                            face_shader_node_hair_output,
                            depth_based_rim_node_input
                        )
                    else:
                        material_output_node = face_material.node_tree.nodes.get('Material Output')
                        material_output_node_surface_input = material_output_node.inputs.get('Surface')
                        face_material.node_tree.links.new(
                            face_shader_node_hair_output,
                            material_output_node_surface_input
                        )

    def star_cloak_uses_body_texture(self, file):
        texture_name_identifiers = [
            'Dainslaif',
        ]
        for identifier in texture_name_identifiers:
            if identifier in file:
                return True
        return False

    '''
    Deprecated: No longer needed after shader rewrite because normal map is plugged by default
    Still maintains backward compatibility by only trying this if `label_name` is found in the node tree.
    '''
    def plug_normal_map(self, shader_material_name, label_name):
        shader_group_material_name = 'Group.001'
        shader_material = bpy.data.materials.get(shader_material_name)

        if shader_material:
            normal_map_node_color_outputs = [node.outputs.get('Color') for node in shader_material.node_tree.nodes \
                if node.label == label_name and not node.outputs.get('Color').is_linked]

            if normal_map_node_color_outputs:
                normal_map_node_color_output = normal_map_node_color_outputs[0]
                normal_map_input = shader_material.node_tree.nodes.get(shader_group_material_name).inputs.get('Normal Map')

                bpy.data.materials.get(shader_material_name).node_tree.links.new(
                    normal_map_node_color_output,
                    normal_map_input
                )

    def set_stocking_texture(self, img):
        possible_shadow_ramp_node_group_names = [
            V4_GenshinImpactTextureNodeNames.SHADER_TEXTURES_NODE_GROUP,
        ]
        for shadow_ramp_node_name in possible_shadow_ramp_node_group_names:
            shadow_ramp_node_group = bpy.data.node_groups.get(shadow_ramp_node_name)
            if shadow_ramp_node_group:
                shader_node_names = self.shader_identifier_service.get_shader_node_names(self.genshin_shader_version)
                img.colorspace_settings.name='Non-Color'
                stocking_node = shadow_ramp_node_group.nodes.get(shader_node_names.STOCKINGS_DETAIL)
                if stocking_node:
                    stocking_node.image = img


    def get_transparent_texture(self, name="Transparent_Texture"):
        for candidate_name in [name, "Transparent_Texture", "Transparent_Pupil_Texture", "Transparent_Highlight_Mask", "Transparent_Pupil_Ramp"]:
            img = bpy.data.images.get(candidate_name)
            if img:
                return img
        for img in bpy.data.images:
            if 'transparent' in img.name.lower():
                return img
        img = bpy.data.images.new("Transparent_Texture", width=16, height=16, alpha=True)
        img.generated_type = 'BLANK'
        img.generated_color = (0.0, 0.0, 0.0, 0.0)
        img.alpha_mode = 'STRAIGHT'
        img.colorspace_settings.name = 'sRGB'
        img.pixels = [0.0, 0.0, 0.0, 0.0] * (16 * 16)
        img.use_fake_user = True
        img.update()
        return img

    def set_highlight_mask_texture(self, material, img):
        if not material or not material.use_nodes or not material.node_tree:
            return

        m_low = material.name.lower()
        if any(k in m_low for k in ['face', 'body', 'hair', 'dress', 'arm', 'cloak', 'glass', 'tail', 'wing', 'skirt', 'gauntlet', 'leather', 'outlines']):
            return

        if img:
            img.colorspace_settings.name = 'sRGB'
            img.alpha_mode = 'CHANNEL_PACKED'
        else:
            img = self.get_transparent_texture("Transparent_Texture")

        for n in material.node_tree.nodes:
            if n.type == 'TEX_IMAGE':
                n_id = (n.name + " " + (n.label or "")).lower()
                if any(k in n_id for k in ['highlight', 'eyelight', 'eyehighlight']):
                    n.image = img

        try:
            from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import remove_set_depth_nodes_from_highlight_material
            remove_set_depth_nodes_from_highlight_material(material)
        except Exception:
            pass

    def set_new_pupil_material_textures(self, material, pupil_images_dict, ramp_img=None, highlight_img=None):
        if not material or not material.use_nodes or not material.node_tree:
            return

        m_low = material.name.lower()
        if any(k in m_low for k in ['face', 'body', 'hair', 'dress', 'arm', 'cloak', 'glass', 'tail', 'wing', 'skirt', 'gauntlet', 'leather', 'outlines']):
            return

        transparent_img = self.get_transparent_texture("Transparent_Texture")

        # 1. Outside group in material: Highlight Mask (inner layer no longer gets highlight)
        self.set_highlight_mask_texture(material, None)

        # 2. Inside group (PupilaTodo only):
        group_trees = []
        for n in material.node_tree.nodes:
            if n.type == 'GROUP' and n.node_tree:
                g_name = n.node_tree.name.lower()
                if 'pupilatodo' in g_name or (('pupila' in g_name or 'pupil' in g_name) and not any(ign in g_name for ign in ['body', 'hair', 'face', 'shadow', 'specular', 'metallic', 'outline', 'lightmap'])):
                    if n.node_tree not in group_trees:
                        group_trees.append(n.node_tree)
        has_ramp = (ramp_img is not None)
        actual_ramp = ramp_img if has_ramp else transparent_img
        if ramp_img:
            ramp_img.alpha_mode = 'CHANNEL_PACKED'

        p1 = pupil_images_dict.get('01') or pupil_images_dict.get('1') or transparent_img
        p2 = pupil_images_dict.get('02') or pupil_images_dict.get('2') or transparent_img
        p3 = pupil_images_dict.get('03') or pupil_images_dict.get('3') or transparent_img
        p4 = pupil_images_dict.get('04') or pupil_images_dict.get('4') or transparent_img
        pupil_diffuses = [p1, p2, p3, p4]

        for p_img in pupil_diffuses:
            if p_img and p_img != transparent_img:
                p_img.colorspace_settings.name = 'sRGB'
                p_img.alpha_mode = 'CHANNEL_PACKED'

        for gtree in group_trees:
            tex_nodes = [n for n in gtree.nodes if n.type == 'TEX_IMAGE']
            if not tex_nodes:
                continue

            ramp_nodes = []
            diffuse_nodes = []

            for n in tex_nodes:
                n_id = (n.name + " " + (n.label or "")).lower()
                if any(k in n_id for k in ['ramp', 'blend', 'pupil_ramp', 'pupilramp']):
                    ramp_nodes.append(n)
                else:
                    diffuse_nodes.append(n)

            # Sort ramp nodes top to bottom (Y descending): 1st is top ramp, 2nd is bottom ramp
            ramp_nodes.sort(key=lambda n: n.location.y, reverse=True)
            for r_node in ramp_nodes:
                r_node.image = actual_ramp

            # Diffuse nodes in group:
            p_node_map = {}
            for n in diffuse_nodes:
                n_id = (n.name + " " + (n.label or "")).lower()
                for idx, key in enumerate(['01', '02', '03', '04']):
                    k_num = str(int(key))
                    k_0num = f'{int(key):02d}'
                    if any(p in n_id for p in [f'diffuse{k_0num}', f'diffuse{k_num}', f'diffuse {k_0num}', f'diffuse {k_num}', f'pupil{k_0num}', f'pupil{k_num}']):
                        p_node_map[idx] = n
                        n.image = pupil_diffuses[idx]
                        break

            if len(p_node_map) < len(diffuse_nodes):
                diffuse_nodes.sort(key=lambda n: n.location.y, reverse=True)
                for idx, n in enumerate(diffuse_nodes):
                    if idx not in p_node_map:
                        p_node_map[idx] = n
                    if idx < len(pupil_diffuses):
                        n.image = pupil_diffuses[idx]
                    else:
                        n.image = transparent_img

            p1_node = p_node_map.get(0)
            p2_node = p_node_map.get(1)
            p3_node = p_node_map.get(2)
            p4_node = p_node_map.get(3)

            mix_001 = gtree.nodes.get('Mix.001')
            mix_main = gtree.nodes.get('Mix')
            mix_color_002 = gtree.nodes.get('Mix Color.002') or gtree.nodes.get('Mix.002') or gtree.nodes.get('Mix Shader.002')
            mix_color_main = gtree.nodes.get('Mix Color') or gtree.nodes.get('Mix.003') or gtree.nodes.get('Mix Shader')

            if not mix_001 or not mix_main:
                mix_nodes = [n for n in gtree.nodes if n.type == 'MIX']
                for mn in mix_nodes:
                    if '001' in mn.name:
                        mix_001 = mn
                    elif mn.name == 'Mix':
                        mix_main = mn

            if not mix_color_002 or not mix_color_main:
                mc_nodes = [n for n in gtree.nodes if n.type in ('MIX', 'MIX_SHADER')]
                for mcn in mc_nodes:
                    if '002' in mcn.name:
                        mix_color_002 = mcn
                    elif '003' in mcn.name or 'color' in mcn.name.lower() or 'shader' in mcn.name.lower():
                        mix_color_main = mcn

            dir_str = getattr(self, 'directory', '') or ''
            is_marionette_new = (
                'marionettenew' in dir_str.lower() or
                any('marionettenew' in obj.name.lower() for obj in bpy.data.objects) or
                any('marionettenew' in f.lower() for f in getattr(self, 'files', [])) or
                any('marionettenew' in n.lower() for n in iter_scoped_material_names())
            )

            if has_ramp and is_marionette_new:
                # Mix Color: RGB A/B are sockets 6/7 and Result is output 2.
                # Name lookup can select the float sockets; leave Fac links intact.
                # With ramp: Pupil_ramp1 & Pupil04 -> Mix.001 -> Mix Color.002
                if mix_001 and mix_color_002:
                    for link in list(gtree.links):
                        if (p4_node and link.from_node == p4_node
                                and link.to_node == mix_color_002 and link.from_socket.name == 'Color'):
                            gtree.links.remove(link)
                    ramp1_node = ramp_nodes[0] if ramp_nodes else None
                    if ramp1_node and 'Color' in ramp1_node.outputs:
                        a_sock = mix_001.inputs[6]
                        if a_sock:
                            gtree.links.new(ramp1_node.outputs['Color'], a_sock)
                    if p4_node and 'Color' in p4_node.outputs:
                        b_sock = mix_001.inputs[7]
                        if b_sock:
                            gtree.links.new(p4_node.outputs['Color'], b_sock)
                    res_sock = mix_001.outputs[2]
                    color_in_sock = mix_color_002.inputs[7] if mix_color_002.type == 'MIX' else mix_color_002.inputs[2]
                    if res_sock and color_in_sock:
                        gtree.links.new(res_sock, color_in_sock)

                # With ramp: Pupil_ramp2 & Pupil02 -> Mix -> Mix Color
                if mix_main and mix_color_main:
                    for link in list(gtree.links):
                        if (p2_node and link.from_node == p2_node
                                and link.to_node == mix_color_main and link.from_socket.name == 'Color'):
                            gtree.links.remove(link)
                    ramp2_node = ramp_nodes[1] if len(ramp_nodes) > 1 else (ramp_nodes[0] if ramp_nodes else None)
                    if ramp2_node and 'Color' in ramp2_node.outputs:
                        a_sock = mix_main.inputs[6]
                        if a_sock:
                            gtree.links.new(ramp2_node.outputs['Color'], a_sock)
                    if p2_node and 'Color' in p2_node.outputs:
                        b_sock = mix_main.inputs[7]
                        if b_sock:
                            gtree.links.new(p2_node.outputs['Color'], b_sock)
                    res_sock = mix_main.outputs[2]
                    color_in_sock = mix_color_main.inputs[7] if mix_color_main.type == 'MIX' else mix_color_main.inputs[2]
                    if res_sock and color_in_sock:
                        gtree.links.new(res_sock, color_in_sock)
            elif not is_marionette_new:
                # Disconnect Mix/Mix.001: Pupil04 and Pupil02 go directly to Mix Color nodes if NOT MarionetteNew
                if p4_node and mix_color_002:
                    for link in list(gtree.links):
                        if mix_001 and link.from_node == mix_001 and link.to_node == mix_color_002:
                            gtree.links.remove(link)
                    color_in_sock = mix_color_002.inputs[7] if mix_color_002.type == 'MIX' else mix_color_002.inputs[2]
                    if color_in_sock:
                        gtree.links.new(p4_node.outputs['Color'], color_in_sock)

                if p2_node and mix_color_main:
                    for link in list(gtree.links):
                        if mix_main and link.from_node == mix_main and link.to_node == mix_color_main:
                            gtree.links.remove(link)
                    color_in_sock = mix_color_main.inputs[7] if mix_color_main.type == 'MIX' else mix_color_main.inputs[2]
                    if color_in_sock:
                        gtree.links.new(p2_node.outputs['Color'], color_in_sock)

    def set_multi_pupil_textures(self, material, pupil_images_dict, ramp_img=None, highlight_img=None):
        self.set_new_pupil_material_textures(material, pupil_images_dict, ramp_img, highlight_img)


def _disable_missing_eye_lightmap_ao():
    """Disable Lightmap AO toggles on eye/pupil materials that have no Lightmap image bound."""
    for mat in iter_scoped_materials():
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        m_low = mat.name.lower()
        if not any(k in m_low for k in ('pupil', 'pupila', 'eye')):
            continue
        if any(ex in m_low for ex in ('outline', 'outlines', 'face', 'eyeshadow', 'eyestar', 'brow', 'highlight', 'veilshadow')):
            continue
        lm_nodes = [
            n for n in mat.node_tree.nodes
            if n.type == 'TEX_IMAGE' and 'lightmap' in (f"{n.name} {n.label or ''}").lower()
        ]
        if not lm_nodes or any(getattr(n, 'image', None) for n in lm_nodes):
            continue
        for n in mat.node_tree.nodes:
            if n.type != 'GROUP':
                continue
            for sock_name in ('Toggle Lightmap AO', 'Use Lightmap AO', 'Use Lightmap'):
                inp = n.inputs.get(sock_name)
                if inp is not None:
                    try:
                        if isinstance(inp.default_value, bool) or type(inp) is bpy.types.NodeSocketBool:
                            inp.default_value = False
                        else:
                            inp.default_value = 0.0
                    except Exception:
                        pass


class GenshinAvatarTextureImporter(GenshinTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames):
        super().__init__(GameType.GENSHIN_IMPACT, TextureImporterType.AVATAR)
        self.material_names = material_names

        self.shader_identifier_service = ShaderIdentifierServiceFactory.create(GameType.GENSHIN_IMPACT.name)
        self.genshin_shader_version = self.shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

    def import_textures(self, directory):
        self.directory = directory
        fix_missing_textures(directory)
        is_milastra = any(
            f.startswith('Beyd_Avatar_')
            for _, _, files_in_dir in os.walk(directory)
            for f in files_in_dir
        )
        if not is_milastra and self.import_textures_from_json(directory):
            for mat in iter_scoped_materials():
                if mat.use_nodes and not any(k in mat.name.lower() for k in ['outlines', 'outline', 'face', 'pupil', 'brow', 'eye']):
                    sync_material_category_textures(mat)
            _disable_missing_eye_lightmap_ao()
            return

        for name, folder, files in os.walk(directory):
            folder.sort(key=str.casefold)
            files = sorted(files, key=str.casefold)
            if "__MACOSX" in name:
                continue
            files = [f for f in files if not f.startswith("._") and not f.startswith(".")]
            self.files = files
            dir_lower = os.path.abspath(directory).lower()
            is_sandrone = any(
                'sandrone' in f.lower() or 'marionettenew' in f.lower() or 'marionette_new' in f.lower() or 'newmarionette' in f.lower()
                for f in files
            ) or any(
                k in dir_lower for k in ['sandrone', 'marionettenew', 'marionette_new', 'newmarionette']
            )
            is_equip = any(f.lower().startswith(('equip_', 'equipskin_')) for f in files) or \
                       any(k in dir_lower for k in ['equip_', 'equipskin_']) or \
                       any(obj.name.startswith(('Equip_', 'EquipSkin_')) for obj in bpy.data.objects)

            pupil_diffuse_images = {}
            highlight_img = None
            pupil_ramp_img = None
            for f_name in files:
                f_lower = f_name.lower()
                if (('eyehighlight' in f_lower or 'eyelight' in f_lower or 'eye_highlight' in f_lower or 'eye_light' in f_lower) and f_lower.endswith(('.png', '.tga', '.dds'))) or \
                   ('highlight' in f_lower and ('diffuse' in f_lower or 'mask' in f_lower) and f_lower.endswith(('.png', '.tga', '.dds'))):
                    img_p = os.path.normpath(os.path.join(name, f_name))
                    highlight_img = load_or_get_image(img_p, f_name)
                    if highlight_img:
                        highlight_img.alpha_mode = 'CHANNEL_PACKED'
                        highlight_img.colorspace_settings.name = 'sRGB'

            # Find pupil blend / packed ramp with priority
            ramp_candidates = []
            for f_name in files:
                f_lower = f_name.lower()
                if f_lower.endswith(('.png', '.tga', '.dds')):
                    if 'pupil' in f_lower and 'blend' in f_lower and 'ramp' in f_lower:
                        ramp_candidates.append((5, f_name))
                    elif 'pupil' in f_lower and 'blend' in f_lower:
                        ramp_candidates.append((4, f_name))
                    elif 'pupil' in f_lower and 'packed' in f_lower and 'ramp' in f_lower:
                        ramp_candidates.append((3, f_name))
                    elif 'pupil' in f_lower and 'packed' in f_lower:
                        ramp_candidates.append((2, f_name))
                    elif 'pupil' in f_lower and 'ramp' in f_lower:
                        ramp_candidates.append((1, f_name))
            if ramp_candidates:
                ramp_candidates.sort(key=lambda x: x[0], reverse=True)
                best_ramp_file = ramp_candidates[0][1]
                img_p = os.path.normpath(os.path.join(name, best_ramp_file))
                pupil_ramp_img = load_or_get_image(img_p, best_ramp_file)
                if pupil_ramp_img:
                    pupil_ramp_img.alpha_mode = 'CHANNEL_PACKED'
                    pupil_ramp_img.colorspace_settings.name = 'sRGB'

            for f_name in files:
                f_lower = f_name.lower()
                if ('pupil' in f_lower or 'pupila' in f_lower or 'eyepupil' in f_lower) and 'diffuse' in f_lower and f_lower.endswith(('.png', '.tga', '.dds', '.jpg')):
                    matched_numbered = False
                    for k in ['01', '02', '03', '04', '1', '2', '3', '4']:
                        k_num = str(int(k))
                        k_0num = f'{int(k):02d}'
                        if (f'pupil{k_0num}' in f_lower or f'pupil{k_num}' in f_lower or f'pupil_{k_0num}' in f_lower or f'pupil_{k_num}' in f_lower or
                            f'pupil 0{k_num}' in f_lower or f'pupil 00{k_num}' in f_lower or f'pupil{k_0num}_' in f_lower or f'pupil{k_num}_' in f_lower or
                            f'pupila{k_0num}' in f_lower or f'pupila{k_num}' in f_lower or f'pupila_{k_0num}' in f_lower or f'pupila_{k_num}' in f_lower):
                            img_p = os.path.normpath(os.path.join(name, f_name))
                            img_obj = load_or_get_image(img_p, f_name)
                            if img_obj:
                                img_obj.alpha_mode = 'CHANNEL_PACKED'
                                img_obj.colorspace_settings.name = 'sRGB'
                                pupil_diffuse_images[k_0num] = img_obj
                                pupil_diffuse_images[k_num] = img_obj
                            matched_numbered = True
                            break
                    if not matched_numbered and '01' not in pupil_diffuse_images:
                        img_p = os.path.normpath(os.path.join(name, f_name))
                        img_obj = load_or_get_image(img_p, f_name)
                        if img_obj:
                            img_obj.alpha_mode = 'CHANNEL_PACKED'
                            img_obj.colorspace_settings.name = 'sRGB'
                            pupil_diffuse_images['01'] = img_obj
                            pupil_diffuse_images['1'] = img_obj

            has_multiple_pupil_diffuse = len(set(pupil_diffuse_images.values())) > 1
            is_milastra_scene = any(n.startswith('Beyd_Avatar_') for n in iter_scoped_material_names())
            has_new_pupil_setup = has_multiple_pupil_diffuse or is_sandrone or any('new pupil' in m.name.lower() or m.name in DURIN_EYE_MATERIAL_NAMES for m in iter_scoped_materials())
            if is_milastra_scene:
                # Milastra uses a single Pupil material with Diffuse + Lightmap, never Genshin's New Pupil.
                has_new_pupil_setup = False
            elif bpy.context.scene.get('setup_wizard_imported_pmx_path'):
                # PMX assigns its eye atlas explicitly. Merely appending the
                # unused New Pupil template must not replace that assignment.
                has_new_pupil_setup = has_multiple_pupil_diffuse

            if has_new_pupil_setup:
                # Durin's slot 0 ("Durin Dark Eye") receives pupil textures like
                # New Pupil; slot 1 ("Durin Normal Eye") keeps its Hair diffuse
                # wired by setup and is intentionally excluded from targets.
                def _is_pupil_texture_target(m):
                    n_low = m.name.lower()
                    if 'outlines' in n_low:
                        return False
                    if m.name == DURIN_DARK_EYE_MATERIAL_NAME:
                        return True
                    return 'new pupil' in n_low and not m.name.endswith('.001') and 'two' not in n_low
                target_pupil_mats = [
                    m for m in iter_scoped_materials()
                    if m.use_nodes and _is_pupil_texture_target(m)
                ]
                if not target_pupil_mats:
                    new_pupil_mat = bpy.data.materials.get(getattr(self.material_names, 'NEW_PUPIL', f'{self.material_names.MATERIAL_PREFIX}New Pupil')) or \
                                    bpy.data.materials.get('HoYoverse - Genshin New Pupil') or \
                                    bpy.data.materials.get('miHoYo - Genshin New Pupil') or \
                                    bpy.data.materials.get('HoYoverse - New Pupil')
                    if new_pupil_mat:
                        target_pupil_mats = [new_pupil_mat]
                if pupil_diffuse_images or pupil_ramp_img:
                    for target_pupil_mat in target_pupil_mats:
                        self.set_new_pupil_material_textures(target_pupil_mat, pupil_diffuse_images, pupil_ramp_img, None)
                if target_pupil_mats:
                    primary_pupil_mat = target_pupil_mats[0]
                    for obj in bpy.data.objects:
                        if obj.type == 'MESH':
                            for slot in obj.material_slots:
                                if slot.material and slot.material not in target_pupil_mats:
                                    m_low = slot.material.name.lower()
                                    if m_low.endswith('.001') or 'two' in m_low:
                                        continue
                                    if ('pupil' in m_low or 'pupila' in m_low) and not any(x in m_low for x in ['face', 'eyestar', 'eyeshadow', 'brow', 'outlines', 'highlight']):
                                        if not slot.material.get("setup_wizard_aether_gun_pupil"):
                                            slot.material = primary_pupil_mat

                # Outer layer: Genshin Highlight material receives highlight texture
                hl_mats = [
                    m for m in iter_scoped_materials()
                    if m.use_nodes and 'highlight' in m.name.lower() and 'outlines' not in m.name.lower()
                ]
                if not hl_mats:
                    hl_mat = bpy.data.materials.get(getattr(self.material_names, 'HIGHLIGHT', f'{self.material_names.MATERIAL_PREFIX}Highlight')) or \
                             bpy.data.materials.get('HoYoverse - Genshin Highlight') or \
                             bpy.data.materials.get('Genshin Highlight')
                    if hl_mat:
                        hl_mats = [hl_mat]

                if highlight_img and hl_mats:
                    for hl_mat in hl_mats:
                        self.set_highlight_mask_texture(hl_mat, highlight_img)

                try:
                    from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import setup_new_pupil_highlight_layer
                    for obj in bpy.data.objects:
                        if obj.type == 'MESH':
                            mats = [s.material for s in obj.material_slots if s.material]
                            if any('new pupil' in m.name.lower() or m.name in DURIN_EYE_MATERIAL_NAMES for m in mats) and not any('highlight' in m.name.lower() for m in mats):
                                setup_new_pupil_highlight_layer(obj, self.material_names)
                except Exception as e_hl_split:
                    print(f"[HIGHLIGHT LAYER] Notice ensuring pupil highlight layer: {e_hl_split}")
            elif highlight_img:
                for mat_candidate in [
                    bpy.data.materials.get(getattr(self.material_names, 'NEW_PUPIL', None)),
                    bpy.data.materials.get('HoYoverse - Genshin New Pupil'),
                    bpy.data.materials.get(getattr(self.material_names, 'PUPIL', None)),
                    bpy.data.materials.get('HoYoverse - Genshin Pupil')
                ]:
                    if mat_candidate:
                        self.set_highlight_mask_texture(mat_candidate, highlight_img)

            for file in files:
                # load the file with the correct alpha mode
                img_path = os.path.normpath(os.path.join(name, file))
                img = load_or_get_image(img_path, file)
                if not img:
                    continue
                img.alpha_mode = 'CHANNEL_PACKED'

                effect_hair_material = bpy.data.materials.get(f'{self.material_names.EFFECT_HAIR}') or \
                    bpy.data.materials.get(f'{self.material_names.EFFECT}')
                hair_material = bpy.data.materials.get(f'{self.material_names.HAIR}')
                helmet_material = bpy.data.materials.get(f'{self.material_names.HELMET}')
                helmet_emotion_material = bpy.data.materials.get(f'{self.material_names.HELMET_EMO}')
                face_material = bpy.data.materials.get(f'{self.material_names.FACE}')
                body_material = bpy.data.materials.get(f'{self.material_names.BODY}')
                body1_material = bpy.data.materials.get(f'{self.material_names.BODY1}')
                body2_material = bpy.data.materials.get(f'{self.material_names.BODY2}')
                dress_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Dress') or \
                                 bpy.data.materials.get('HoYoverse - Genshin Dress') or \
                                 bpy.data.materials.get('miHoYo - Genshin Dress')
                dress2_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Dress2')
                gauntlet_material = bpy.data.materials.get(f'{self.material_names.GAUNTLET}')
                glass_material = bpy.data.materials.get(f'{self.material_names.GLASS}')
                glass_eff_material = bpy.data.materials.get(f'{self.material_names.GLASS_EFF}')
                leather_material = bpy.data.materials.get(f'{self.material_names.LEATHER}')
                pupil_material = bpy.data.materials.get(f'{self.material_names.PUPIL}') or \
                                 bpy.data.materials.get('HoYoverse - Genshin Pupil') or \
                                 bpy.data.materials.get('HoYoverse - Pupil') or \
                                 next((m for m in iter_scoped_materials() if 'Pupil' in m.name and 'Outlines' not in m.name), None)
                skirt_material = bpy.data.materials.get(f'{self.material_names.SKIRT}')
                star_cloak_material = bpy.data.materials.get(f'{self.material_names.STAR_CLOAK}')
                ribbon_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Ribbon') or \
                                  bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX_AFTER_RENAME}Ribbon')
                veilshadow_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VeilShadow') or \
                                      bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX_AFTER_RENAME}VeilShadow')
                stockings_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Stockings') or \
                                     bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX_AFTER_RENAME}Stockings')

                # Implement the texture in the correct node
                print(f'Importing texture {file} using {self.__class__.__name__}')
                if self.import_part_texture_to_matching_materials(file, img):
                    pass
                elif "Hair_Diffuse" in file and "Eff" not in file:
                    self.set_diffuse_texture(TextureType.HAIR, hair_material, img)
                elif "EffectHair_Diffuse" in file:
                    self.set_diffuse_texture(TextureType.HAIR, effect_hair_material, img)
                elif 'Helmet_Tex_Diffuse' in file:
                    self.set_diffuse_texture(TextureType.HAIR, helmet_material, img)
                elif 'HelmetEmo_Tex_Diffuse' in file:
                    self.set_diffuse_texture(TextureType.HAIR, helmet_emotion_material, img)
                elif "Hair_Lightmap" in file and "Eff" not in file:
                    self.set_lightmap_texture(TextureType.HAIR, hair_material, img)
                elif "EffectHair_Lightmap" in file:
                    self.set_lightmap_texture(TextureType.HAIR, effect_hair_material, img)
                elif 'Helmet_Tex_Lightmap' in file:
                    self.set_lightmap_texture(TextureType.HAIR, helmet_material, img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.HAIR, ShaderMaterialNameKeywords.NORMAL_MAP], file):
                    self.set_normalmap_texture(TextureType.HAIR, hair_material, img)
                elif "Hair_Shadow_Ramp" in file:
                    self.set_shadow_ramp_texture(TextureType.HAIR, img)
                elif self.is_one_texture_identifier_in_texture_name(
                    [
                        ShaderMaterialNameKeywords.BODY_DIFFUSE,
                        ShaderMaterialNameKeywords.BODY1_DIFFUSE,
                        ShaderMaterialNameKeywords.BODY2_DIFFUSE,
                    ], file):
                    selected_body_material = \
                        body_material if ShaderMaterialNameKeywords.BODY_DIFFUSE in file else \
                        body1_material if ShaderMaterialNameKeywords.BODY1_DIFFUSE in file else \
                        body2_material if ShaderMaterialNameKeywords.BODY2_DIFFUSE in file else body_material
                    self.set_diffuse_texture(TextureType.BODY, selected_body_material, img)
                    # If no lightmap exists in files, fallback to diffuse image for lightmap
                    has_body_lightmap = any(
                        self.is_one_texture_identifier_in_texture_name(
                            [ShaderMaterialNameKeywords.BODY_LIGHTMAP, ShaderMaterialNameKeywords.BODY1_LIGHTMAP, ShaderMaterialNameKeywords.BODY2_LIGHTMAP], f
                        ) or 'lightmap' in f.lower()
                        for f in files
                    )
                    if not has_body_lightmap:
                        self.set_lightmap_texture(TextureType.BODY, selected_body_material, img)
                    # Set Face Id in Body_Diffuse because not all Face Diffuse filenames have the full costume name
                    # Ex. Diluc's costume does not have DilucCostumeFlamme, but just Diluc
                    self.set_face_material_id(face_material, img)
                    self.set_body_hair_output_on_face_shader(face_material, img)
                    extra_mapping = [('Leather', leather_material), ('Gauntlet', gauntlet_material), ('Ribbon', ribbon_material), ('Veil', veilshadow_material), ('Stockings', stockings_material)]
                    for extra_name, extra_mat in extra_mapping:
                        if extra_mat and not self.has_dedicated_texture(extra_name, 'Diffuse'):
                            self.set_diffuse_texture(TextureType.BODY, extra_mat, img, override=False)
                    if not has_new_pupil_setup:
                        self.set_diffuse_texture(TextureType.BODY, pupil_material, img) if pupil_material and selected_body_material is body1_material else None
                    if star_cloak_material and self.star_cloak_uses_body_texture(file):
                        self.set_diffuse_texture(TextureType.BODY, star_cloak_material, img)
                elif self.is_one_texture_identifier_in_texture_name(
                    [
                        ShaderMaterialNameKeywords.BODY_LIGHTMAP,
                        ShaderMaterialNameKeywords.BODY1_LIGHTMAP,
                        ShaderMaterialNameKeywords.BODY2_LIGHTMAP,
                    ], file):
                    selected_body_material = \
                        body_material if ShaderMaterialNameKeywords.BODY_LIGHTMAP in file else \
                        body1_material if ShaderMaterialNameKeywords.BODY1_LIGHTMAP in file else \
                        body2_material if ShaderMaterialNameKeywords.BODY2_LIGHTMAP in file else body_material
                    self.set_lightmap_texture(TextureType.BODY, selected_body_material, img)
                elif any(k in file.lower() for k in ['eyehighlight', 'eyelight', 'eye_highlight', 'eye_light']) or ('highlight' in file.lower() and ('diffuse' in file.lower() or 'mask' in file.lower())):
                    if has_new_pupil_setup:
                        hl_mat = bpy.data.materials.get(getattr(self.material_names, 'HIGHLIGHT', f'{self.material_names.MATERIAL_PREFIX}Highlight')) or \
                                 bpy.data.materials.get('HoYoverse - Genshin Highlight') or \
                                 bpy.data.materials.get('Genshin Highlight')
                        if hl_mat:
                            self.set_highlight_mask_texture(hl_mat, img)
                    else:
                        for p_name in [getattr(self.material_names, 'PUPIL', None), 'HoYoverse - Genshin Pupil']:
                            if p_name:
                                p_mat = bpy.data.materials.get(p_name)
                                if p_mat:
                                    self.set_highlight_mask_texture(p_mat, img)
                        for mat in iter_scoped_materials():
                            if 'pupil' in mat.name.lower() and 'outlines' not in mat.name.lower() and 'new pupil' not in mat.name.lower():
                                self.set_highlight_mask_texture(mat, img)
                elif "Pupil" in file and "Diffuse" in file:
                    if not has_new_pupil_setup:
                        self.set_diffuse_texture(TextureType.BODY, pupil_material, img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.BODY, ShaderMaterialNameKeywords.NORMAL_MAP], file):
                    self.set_normalmap_texture(TextureType.BODY, body_material, img)
                elif self.is_one_texture_identifier_in_texture_name(
                    [
                        ShaderMaterialNameKeywords.BODY_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY01_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY1_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY02_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY2_SHADOW_RAMP,
                    ], file):
                    if any(k in file for k in [
                        ShaderMaterialNameKeywords.BODY2_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY02_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY1_SHADOW_RAMP,
                        ShaderMaterialNameKeywords.BODY01_SHADOW_RAMP,
                    ]):
                        self.set_shadow_ramp_texture(TextureType.BODY2, img)
                    else:  # Body
                        self.set_shadow_ramp_texture(TextureType.BODY, img)
                elif "Body_Specular_Ramp" in file or "Tex_Specular_Ramp" in file:
                    self.set_specular_ramp_texture(TextureType.BODY, img)
                elif "Face_Diffuse" in file:
                    self.set_face_diffuse_texture(face_material, img)
                elif self.is_texture_identifiers_in_texture_name(['Face', 'Shadow'], file):
                    self.set_face_shadow_texture(face_material, img)
                elif self.is_texture_identifiers_in_texture_name(['Face', 'Lightmap'], file) or any(k in file.lower() for k in ['facelightmap', 'face_lightmap', 'face lightmap']):
                    self.set_face_lightmap_texture(img)
                elif "MetalMap" in file:
                    self.set_metalmap_texture(img)
                elif self.is_texture_identifiers_in_texture_name(['Glass', 'Diffuse'], file):
                    if glass_material:
                        self.set_glass_diffuse_texture(glass_material, img)
                    if glass_eff_material:
                        self.set_glass_diffuse_texture(glass_eff_material, img)
                elif self.is_texture_identifiers_in_texture_name(['Glass', 'Lightmap'], file):
                    if glass_material:
                        self.set_lightmap_texture(TextureType.BODY, glass_material, img)
                    if glass_eff_material:
                        self.set_lightmap_texture(TextureType.BODY, glass_eff_material, img)
                elif "Gauntlet_Diffuse" in file:
                    self.set_diffuse_texture(TextureType.BODY, gauntlet_material, img)
                elif "Gauntlet_Ligntmap" in file:
                    self.set_lightmap_texture(TextureType.BODY, gauntlet_material, img)
                elif "Gauntlet_Normalmap" in file:
                    self.set_normalmap_texture(TextureType.BODY, gauntlet_material, img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.TAIL, 'Diffuse'], file):
                    if skirt_material:
                        self.set_diffuse_texture(TextureType.BODY, skirt_material, img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.SKILLOBJ, 'Diffuse'], file):
                    expected_skillobj_identifier = file.split('_')[2]
                    skillobj_material = bpy.data.materials.get(f'{self.material_names.SKILLOBJ} {expected_skillobj_identifier}')
                    if skillobj_material:
                        self.set_diffuse_texture(TextureType.BODY, skillobj_material, img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.SKILLOBJ, 'Lightmap'], file):
                    expected_skillobj_identifier = file.split('_')[2]
                    skillobj_material = bpy.data.materials.get(f'{self.material_names.SKILLOBJ} {expected_skillobj_identifier}')
                    if skillobj_material:
                        self.set_lightmap_texture(TextureType.BODY, skillobj_material, img)
                elif "Effect_Diffuse" in file:  # keep at bottom as a last resort check (Skirk support)
                    if star_cloak_material:
                        self.set_diffuse_texture(TextureType.HAIR, star_cloak_material, img)
                    else:  # backwards compatible before VFX shader existed, pre-v4.0
                        self.set_diffuse_texture(TextureType.HAIR, dress2_material, img)
                elif "Effect_Lightmap" in file:  # keep at bottom as a last resort check (Skirk support)
                    if star_cloak_material:  # No lightmap texture node as of this commit
                        self.set_lightmap_texture(TextureType.HAIR, star_cloak_material, img)
                    else:  # backwards compatible before VFX shader existed, pre-v4.0
                        self.set_lightmap_texture(TextureType.HAIR, dress2_material, img)
                elif ('nyx' in file.lower() and 'ramp' in file.lower()) or self.is_one_texture_identifier_in_texture_name([  # Nyx Color Ramp
                    "NyxState_Ramp",
                    "Nyx_Ramp",
                    "Tex_Ramp"
                ], file):
                    self.set_nyx_color_ramp_texture(img)
                    self.set_up_night_soul_outlines_material()
                elif self._is_night_soul_mask_file(file):
                    for material in iter_scoped_materials():
                        self.set_up_night_soul_mask_texture(material, img)
                elif is_night_soul_noise_file(file):
                    self.set_nyx_noise_texture(img)
                elif self.is_texture_identifiers_in_texture_name([ShaderMaterialNameKeywords.STOCKINGS_DETAILMAP], file):
                    self.set_stocking_texture(img)
                elif f_lower.startswith(('equip_', 'equipskin_')) or (is_equip and ('diffuse' in f_lower or 'lightmap' in f_lower or 'normal' in f_lower or 'shadow_ramp' in f_lower)):
                    weapon_materials = [
                        mat for mat in iter_scoped_materials()
                        if mat.use_nodes and 'outlines' not in mat.name.lower() and ('body' in mat.name.lower() or 'equip' in mat.name.lower())
                    ] or [body_material or selected_body_material]
                    if 'lightmap' in f_lower:
                        for mat in weapon_materials:
                            if mat:
                                self.set_lightmap_texture(TextureType.BODY, mat, img)
                    elif 'diffuse' in f_lower:
                        for mat in weapon_materials:
                            if mat:
                                self.set_diffuse_texture(TextureType.BODY, mat, img)
                    elif 'normal' in f_lower:
                        for mat in weapon_materials:
                            if mat:
                                self.set_normalmap_texture(TextureType.BODY, mat, img)
                    elif 'shadow_ramp' in f_lower:
                        self.set_shadow_ramp_texture(TextureType.BODY, img)
                elif "Dress_Diffuse" in file:
                    self.set_diffuse_texture(TextureType.BODY, dress_material, img)
                elif "Dress_Lightmap" in file:
                    self.set_lightmap_texture(TextureType.BODY, dress_material, img)
                elif "Dress_Normalmap" in file or ("Dress" in file and "Normal" in file):
                    self.set_normalmap_texture(TextureType.BODY, dress_material, img)
                elif "Dress_Shadow_Ramp" in file:
                    self.set_shadow_ramp_texture(TextureType.BODY, img)
                elif self.is_texture_identifiers_in_texture_name(['Cloak', 'Diffuse'], file) or "Cloak_Diffuse" in file:
                    target_mat = star_cloak_material or dress_material
                    if target_mat:
                        self.set_diffuse_texture(TextureType.HAIR, target_mat, img)
                elif self.is_texture_identifiers_in_texture_name(['Cloak', 'Lightmap'], file) or "Cloak_Lightmap" in file:
                    target_mat = star_cloak_material or dress_material
                    if target_mat:
                        self.set_lightmap_texture(TextureType.HAIR, target_mat, img)
                elif self.import_part_texture_to_matching_materials(file, img):
                    pass
                else:
                    print(f'WARN: Ignoring texture {file}')

        # Fallback: if Dress material exists but has no diffuse texture assigned, inherit from Hair (e.g. Collei) or Body
        dress_mat_candidates = [
            bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Dress'),
            bpy.data.materials.get('HoYoverse - Genshin Dress'),
            bpy.data.materials.get('miHoYo - Genshin Dress'),
        ]
        target_dress_mat = next((m for m in dress_mat_candidates if m and m.use_nodes), None)
        if target_dress_mat:
            dress_diff_nodes = find_all_image_nodes_by_category(target_dress_mat.node_tree, 'diffuse')
            has_dress_diff = any(n.image for n in dress_diff_nodes)
            if not has_dress_diff:
                from setup_wizard.import_order import get_actual_material_name_for_dress
                dress_src_part = get_actual_material_name_for_dress('Dress', 'AVATAR')
                is_hair_dress = (
                    dress_src_part == 'Hair' or
                    'collei' in os.path.abspath(directory).lower() or
                    any('collei' in f.lower() for f in files)
                )
                src_mat = hair_material if is_hair_dress else (body_material or selected_body_material)
                t_type = TextureType.HAIR if is_hair_dress else TextureType.BODY
                if src_mat and src_mat.use_nodes:
                    src_diff = next((n.image for n in find_all_image_nodes_by_category(src_mat.node_tree, 'diffuse') if n.image), None)
                    src_lm = next((n.image for n in find_all_image_nodes_by_category(src_mat.node_tree, 'lightmap') if n.image), None)
                    src_nm = next((n.image for n in find_all_image_nodes_by_category(src_mat.node_tree, 'normal') if n.image), None)
                    if src_diff:
                        self.set_diffuse_texture(t_type, target_dress_mat, src_diff)
                    if src_lm:
                        self.set_lightmap_texture(t_type, target_dress_mat, src_lm)
                    if src_nm:
                        self.set_normalmap_texture(t_type, target_dress_mat, src_nm)

        # Fallback: for any material with unassigned lightmaps, assign a dedicated
        # Non-Color copy of the diffuse texture (never share the datablock).
        for mat in iter_scoped_materials():
            if mat.use_nodes and not any(k in mat.name.lower() for k in ['outlines', 'outline', 'face', 'pupil', 'brow', 'eye']):
                lm_nodes = find_all_image_nodes_by_category(mat.node_tree, 'lightmap')
                unassigned_lm = [n for n in lm_nodes if not n.image]
                if unassigned_lm:
                    diff_nodes = find_all_image_nodes_by_category(mat.node_tree, 'diffuse')
                    diff_img = next((n.image for n in diff_nodes if n.image), None)
                    if diff_img:
                        lm_copy = make_dedicated_lightmap_copy(diff_img)
                        for n in unassigned_lm:
                            n.image = lm_copy

        for mat in iter_scoped_materials():
            if mat.use_nodes and not any(k in mat.name.lower() for k in ['outlines', 'outline', 'face', 'pupil', 'brow', 'eye']):
                sync_material_category_textures(mat)
        _disable_missing_eye_lightmap_ao()

        if is_equip:
            white_ramp = get_or_create_white_texture("White_Shadow_Ramp")
            self.set_shadow_ramp_texture(TextureType.BODY, white_ramp)
            for mat in iter_scoped_materials():
                if mat.use_nodes and 'outlines' not in mat.name.lower():
                    set_use_alpha_on_material(mat, 1.0)

            def _delete_hierarchy_by_name(obj_name):
                target = bpy.data.objects.get(obj_name)
                if not target:
                    return
                child_names = [c.name for c in bpy.data.objects if getattr(c, "parent", None) and c.parent.name == obj_name]
                for child_name in child_names:
                    _delete_hierarchy_by_name(child_name)
                obj_to_remove = bpy.data.objects.get(obj_name)
                if obj_to_remove:
                    try:
                        bpy.data.objects.remove(obj_to_remove, do_unlink=True)
                    except Exception:
                        pass

            matching_names = [o.name for o in bpy.data.objects if "head origin" in o.name.lower()]
            for name in matching_names:
                _delete_hierarchy_by_name(name)


def _is_split_channel_texture(filename):
    """Return True for AssetStudio single-channel split files (_A/_R/_G/_B) that clobber RGBA maps."""
    stem = os.path.splitext(os.path.basename(str(filename or '')))[0].lower()
    if re.search(r'_(?:diffuse|normal|normalmap|lightmap|ligthmap)_[rgba]$', stem):
        return True
    if re.search(r'_facelightmap_b$', stem):
        return True
    return False


class GenshinNPCTextureImporter(GenshinTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames):
        super().__init__(GameType.GENSHIN_IMPACT, TextureImporterType.NPC)
        self.material_names = material_names

        self.shader_identifier_service = ShaderIdentifierServiceFactory.create(GameType.GENSHIN_IMPACT.name)
        self.genshin_shader_version = self.shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)
        self.shader_material_names = self.shader_identifier_service.get_shader_material_names_using_shader(self.genshin_shader_version)

    def _collect_npc_texture_files(self, directory, image_exts):
        """Walk directory once, returning ordered (file, img_path) pairs excluding split channels."""
        entries = []
        stem_map = {}
        for name, folder, files in os.walk(directory):
            folder.sort(key=str.casefold)
            if "__MACOSX" in name:
                continue
            for file in sorted(files, key=str.casefold):
                if file.startswith("._") or file.startswith("."):
                    continue
                if not file.lower().endswith(image_exts):
                    continue
                if _is_split_channel_texture(file):
                    continue
                img_path = os.path.normpath(os.path.join(name, file))
                entries.append((file, img_path))
                stem_key = os.path.splitext(file)[0].lower()
                stem_map.setdefault(stem_key, (file, img_path))
        return entries, stem_map

    def _active_npc_materials(self):
        """Return deduplicated Genshin shader materials currently assigned to scene meshes."""
        mats = []
        seen = set()
        for obj in bpy.data.objects:
            if obj.type != 'MESH':
                continue
            for slot in obj.material_slots:
                mat = slot.material
                if not mat or mat in seen or not getattr(mat, 'use_nodes', False) or not mat.node_tree:
                    continue
                if 'outline' in mat.name.lower():
                    continue
                if self._is_genshin_shader_material(mat):
                    seen.add(mat)
                    mats.append(mat)
        return mats

    def _match_npc_materials_by_diffuse_stem(self, stem_map):
        """Match active NPC shader materials (Body003, WhiteSpirit, Item_*, 01, 02, Hair) via diffuse stem."""
        for mat in self._active_npc_materials():
            m_low = mat.name.lower()
            if any(k in m_low for k in ('face', 'pupil', 'pupila', 'brow', 'eye', 'highlight')):
                continue
            tex_type = TextureType.HAIR if 'hair' in m_low and 'item' not in m_low else TextureType.BODY
            diff_nodes = find_genshin_texture_nodes(mat.node_tree, 'diffuse')
            current_img = next((n.image for n in diff_nodes if n.image), None)
            if not current_img:
                continue
            raw_name = os.path.basename(current_img.filepath.replace('\\', '/')) if current_img.filepath else current_img.name
            stem = os.path.splitext(raw_name)[0].lower()
            base_stem = re.sub(r'(?:_tex)?_diffuse(?:_colored)?$', '', stem)
            if not base_stem or base_stem == stem:
                continue

            for diff_cand in (f'{base_stem}_tex_diffuse_colored', f'{base_stem}_diffuse_colored',
                              f'{base_stem}_tex_diffuse', f'{base_stem}_diffuse'):
                if diff_cand in stem_map:
                    fn, fp = stem_map[diff_cand]
                    img = load_or_get_image(fp, fn)
                    if img:
                        img.alpha_mode = 'CHANNEL_PACKED'
                        self.set_diffuse_texture(tex_type, mat, img)
                    break

            for lm_cand in (f'{base_stem}_tex_lightmap', f'{base_stem}_lightmap',
                            f'{base_stem}_tex_ligthmap', f'{base_stem}_ligthmap'):
                if lm_cand in stem_map:
                    fn, fp = stem_map[lm_cand]
                    img = load_or_get_image(fp, fn)
                    if img:
                        img.alpha_mode = 'CHANNEL_PACKED'
                        self.set_lightmap_texture(tex_type, mat, img)
                    break

            for nm_cand in (f'{base_stem}_tex_normal', f'{base_stem}_tex_normalmap',
                            f'{base_stem}_normal', f'{base_stem}_normalmap'):
                if nm_cand in stem_map:
                    fn, fp = stem_map[nm_cand]
                    img = load_or_get_image(fp, fn)
                    if img:
                        img.alpha_mode = 'CHANNEL_PACKED'
                        self.set_normalmap_texture(tex_type, mat, img)
                    break

    @staticmethod
    def _should_skip_non_colored_override(material, file):
        """Avoid overwriting an already-assigned _Colored diffuse with a plain uncolored diffuse."""
        if not material or not getattr(material, 'use_nodes', False) or '_colored' in file.lower():
            return False
        for node in find_genshin_texture_nodes(material.node_tree, 'diffuse'):
            if node.image and '_colored' in node.image.name.lower():
                return True
        return False

    def import_textures(self, directory):
        fix_missing_textures(directory)
        is_milastra = any(
            f.startswith('Beyd_Avatar_')
            for _, _, files_in_dir in os.walk(directory)
            for f in files_in_dir
        )
        if not is_milastra and self.import_textures_from_json(directory):
            for mat in iter_scoped_materials():
                if mat.use_nodes and not any(k in mat.name.lower() for k in ['outlines', 'outline', 'face', 'pupil', 'brow', 'eye']):
                    sync_material_category_textures(mat)
            return

        image_exts = ('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')
        entries, stem_map = self._collect_npc_texture_files(directory, image_exts)
        self.files = [f for f, _ in entries]

        self._match_npc_materials_by_diffuse_stem(stem_map)

        hair_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Hair')
        face_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Face')
        body_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Body')
        star_cloak_material = bpy.data.materials.get(f'{self.material_names.STAR_CLOAK}')

        for file, img_path in entries:
            img = load_or_get_image(img_path, file)
            if not img:
                continue
            img.alpha_mode = 'CHANNEL_PACKED'
            f_low = file.lower()

            # Implement the texture in the correct node
            print(f'Importing texture {file} using {self.__class__.__name__}')
            if self.is_texture_identifiers_in_texture_name(['Item', 'Diffuse'], file):
                item_materials = [
                    material for material in iter_scoped_materials()
                    if self._is_genshin_shader_material(material)
                    and 'outline' not in material.name.lower()
                    and material.name.split('_Mat')[0].replace(self.shader_material_names.MATERIAL_PREFIX, '') in file
                ]
                for item_material in item_materials:
                    if not self._should_skip_non_colored_override(item_material, file):
                        self.set_diffuse_texture(TextureType.BODY, item_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Item', 'Lightmap'], file):
                item_materials = [
                    material for material in iter_scoped_materials()
                    if self._is_genshin_shader_material(material)
                    and 'outline' not in material.name.lower()
                    and material.name.split('_Mat')[0].replace(self.shader_material_names.MATERIAL_PREFIX, '') in file
                ]
                for item_material in item_materials:
                    self.set_lightmap_texture(TextureType.BODY, item_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Item', 'Normal'], file):
                item_materials = [
                    material for material in iter_scoped_materials()
                    if self._is_genshin_shader_material(material)
                    and 'outline' not in material.name.lower()
                    and material.name.split('_Mat')[0].replace(self.shader_material_names.MATERIAL_PREFIX, '') in file
                ]
                for item_material in item_materials:
                    self.set_normalmap_texture(TextureType.BODY, item_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Hair', 'Diffuse'], file) and \
                not self.is_texture_identifiers_in_texture_name(['Eff'], file):
                if not self._should_skip_non_colored_override(hair_material, file):
                    self.set_diffuse_texture(TextureType.HAIR, hair_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Hair', 'Lightmap'], file):
                self.set_lightmap_texture(TextureType.HAIR, hair_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Hair', 'Normal'], file):
                self.set_normalmap_texture(TextureType.HAIR, hair_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Hair', 'Shadow_Ramp'], file):
                self.set_shadow_ramp_texture(TextureType.HAIR, img)

            elif self.is_texture_identifiers_in_texture_name(['Body', 'Diffuse'], file):
                if not self._should_skip_non_colored_override(body_material, file):
                    self.set_diffuse_texture(TextureType.BODY, body_material, img)
                self.import_part_texture_to_matching_materials(file, img)

            elif self.is_texture_identifiers_in_texture_name(['Body', 'Lightmap'], file):
                self.set_lightmap_texture(TextureType.BODY, body_material, img)
                self.import_part_texture_to_matching_materials(file, img)

            elif self.is_texture_identifiers_in_texture_name(['Body', 'Normal'], file):
                self.set_normalmap_texture(TextureType.BODY, body_material, img)
                self.import_part_texture_to_matching_materials(file, img)

            elif self.is_texture_identifiers_in_texture_name(['Body', 'Shadow_Ramp'], file):
                self.set_shadow_ramp_texture(TextureType.BODY, img)

            elif self.is_texture_identifiers_in_texture_name(['Body', 'Specular_Ramp'], file) or \
                self.is_texture_identifiers_in_texture_name(['Tex', 'Specular_Ramp'], file):
                self.set_specular_ramp_texture(TextureType.BODY, img)

            elif self.is_texture_identifiers_in_texture_name(['Face', 'Diffuse'], file):
                if not self._should_skip_non_colored_override(face_material, file):
                    self.set_face_diffuse_texture(face_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Face', 'Shadow'], file) or \
                (self.is_texture_identifiers_in_texture_name(['NPC', 'Face', 'Lightmap'], file) and
                    not self.is_texture_identifiers_in_files(['Face', 'Shadow'], self.files)):
                # If Face Shadow exists, use that texture
                # If Face Shadow does not exist in this folder, use "Face Lightmap" (actually an NPC Face Shadow texture)
                self.set_face_shadow_texture(face_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Face', 'Lightmap'], file):
                self.set_face_lightmap_texture(img)

            elif self.is_texture_identifiers_in_texture_name(['MetalMap'], file):
                self.set_metalmap_texture(img)

            elif self.is_texture_identifiers_in_texture_name(['Cloak', 'Diffuse'], file):  # Paimon - VFX support
                if star_cloak_material:
                    self.set_diffuse_texture(TextureType.HAIR, star_cloak_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Hat', 'Diffuse'], file):
                hat_materials = [material for material in iter_scoped_materials() if 'Hat' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if hat_materials:
                    hat_material = hat_materials[0]
                    self.set_diffuse_texture(TextureType.BODY, hat_material, img)
            elif self.is_texture_identifiers_in_texture_name(['Hat', 'Lightmap'], file):
                hat_materials = [material for material in iter_scoped_materials() if 'Hat' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if hat_materials:
                    hat_material = hat_materials[0]
                    self.set_lightmap_texture(TextureType.BODY, hat_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Screw', 'Diffuse'], file):
                screw_materials = [material for material in iter_scoped_materials() if 'Screw' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if screw_materials:
                    screw_material = screw_materials[0]
                    self.set_diffuse_texture(TextureType.BODY, screw_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Screw', 'Lightmap'], file):
                screw_materials = [material for material in iter_scoped_materials() if 'Screw' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if screw_materials:
                    screw_material = screw_materials[0]
                    self.set_lightmap_texture(TextureType.BODY, screw_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Dress', 'Diffuse'], file):
                dress_materials = [material for material in iter_scoped_materials() if 'Dress' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if dress_materials:
                    self.set_diffuse_texture(TextureType.BODY, dress_materials[0], img)

            elif self.is_texture_identifiers_in_texture_name(['Dress', 'Lightmap'], file):
                dress_materials = [material for material in iter_scoped_materials() if 'Dress' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if dress_materials:
                    self.set_lightmap_texture(TextureType.BODY, dress_materials[0], img)

            elif self.is_texture_identifiers_in_texture_name(['Dress', 'Normalmap'], file):
                dress_materials = [material for material in iter_scoped_materials() if 'Dress' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if dress_materials:
                    self.set_normalmap_texture(TextureType.BODY, dress_materials[0], img)

            elif self.is_texture_identifiers_in_texture_name(['Dress', 'Shadow_Ramp'], file):
                self.set_shadow_ramp_texture(TextureType.BODY, img)

            elif self.is_texture_identifiers_in_texture_name(['Others', 'Diffuse'], re.sub(r'^NPC_Others_', 'NPC_', file, flags=re.IGNORECASE)):
                others_materials = [material for material in iter_scoped_materials() if 'Others' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if others_materials:
                    others_material = others_materials[0]
                    self.set_diffuse_texture(TextureType.BODY, others_material, img)

            elif self.is_texture_identifiers_in_texture_name(['Others', 'Lightmap'], re.sub(r'^NPC_Others_', 'NPC_', file, flags=re.IGNORECASE)):
                others_materials = [material for material in iter_scoped_materials() if 'Others' in material.name and
                                 self.shader_material_names.MATERIAL_PREFIX in material.name]
                if others_materials:
                    others_material = others_materials[0]
                    self.set_lightmap_texture(TextureType.BODY, others_material, img)

            elif any(k in f_low for k in ['eyehighlight', 'eyelight', 'eye_highlight', 'eye_light']) or ('highlight' in f_low and ('diffuse' in f_low or 'mask' in f_low)):
                has_new_pupil = any('new pupil' in m.name.lower() or m.name in DURIN_EYE_MATERIAL_NAMES for m in iter_scoped_materials())
                if has_new_pupil:
                    hl_mat = bpy.data.materials.get(getattr(self.material_names, 'HIGHLIGHT', f'{self.material_names.MATERIAL_PREFIX}Highlight')) or \
                             bpy.data.materials.get('HoYoverse - Genshin Highlight') or \
                             bpy.data.materials.get('Genshin Highlight')
                    if hl_mat:
                        self.set_highlight_mask_texture(hl_mat, img)
                else:
                    for p_name in [getattr(self.material_names, 'PUPIL', None), 'HoYoverse - Genshin Pupil']:
                        if p_name:
                            p_mat = bpy.data.materials.get(p_name)
                            if p_mat:
                                self.set_highlight_mask_texture(p_mat, img)
                    for mat in iter_scoped_materials():
                        if 'pupil' in mat.name.lower() and 'outlines' not in mat.name.lower() and 'new pupil' not in mat.name.lower():
                            self.set_highlight_mask_texture(mat, img)
            elif self.import_part_texture_to_matching_materials(file, img):
                pass
            else:
                print(f'WARN: Ignoring texture {file}')

        # Sync category textures and disable Lightmap AO on materials with no real lightmap (e.g. Aroni Hair)
        for mat in self._active_npc_materials():
            m_low = mat.name.lower()
            if any(k in m_low for k in ('face', 'pupil', 'pupila', 'brow', 'eye', 'highlight')):
                continue
            sync_material_category_textures(mat)
            lm_nodes = find_all_image_nodes_by_category(mat.node_tree, 'lightmap')
            if not any(n.image for n in lm_nodes):
                for n in mat.node_tree.nodes:
                    if n.type == 'GROUP' and 'Toggle Lightmap AO' in n.inputs:
                        n.inputs['Toggle Lightmap AO'].default_value = False
        _disable_missing_eye_lightmap_ao()


class GenshinMonsterTextureImporter(GenshinTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames):
        super().__init__(GameType.GENSHIN_IMPACT, TextureImporterType.MONSTER)
        self.material_names = material_names

        self.shader_identifier_service = ShaderIdentifierServiceFactory.create(GameType.GENSHIN_IMPACT.name)
        self.genshin_shader_version = self.shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

    def import_textures(self, directory):
        fix_missing_textures(directory)
        is_milastra = any(
            f.startswith('Beyd_Avatar_')
            for _, _, files_in_dir in os.walk(directory)
            for f in files_in_dir
        )
        if not is_milastra and self.import_textures_from_json(directory):
            for mat in iter_scoped_materials():
                if mat.use_nodes and not any(k in mat.name.lower() for k in ['outlines', 'outline', 'face', 'pupil', 'brow', 'eye']):
                    sync_material_category_textures(mat)
            return

        image_exts = ('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')
        for name, folder, files in os.walk(directory):
            if "__MACOSX" in name:
                continue
            files = [f for f in files if not f.startswith("._") and not f.startswith(".")]
            self.files = files
            for file in files:
                if not file.lower().endswith(image_exts):
                    continue
                # load the file with the correct alpha mode
                img_path = os.path.normpath(os.path.join(name, file))
                img = load_or_get_image(img_path, file)
                if not img:
                    continue
                img.alpha_mode = 'CHANNEL_PACKED'

                hair_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Hair')
                face_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Face')
                body_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Body')
                star_cloak_material = bpy.data.materials.get(f'{self.material_names.STAR_CLOAK}')

                # Implement the texture in the correct node
                print(f'Importing texture {file} using {self.__class__.__name__}')

                if self.is_texture_identifiers_in_texture_name(['Body', 'Tex', 'Diffuse'], file) or \
                    (self.is_texture_identifiers_in_texture_name(['Tex', 'Diffuse'], file) and \
                    not self.is_texture_identifiers_in_files(['Hair'], files)):
                    self.set_diffuse_texture(TextureType.BODY, body_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Body', 'Tex', 'Lightmap'], file) or \
                    (self.is_texture_identifiers_in_texture_name(['Tex', 'Lightmap'], file) and \
                    not self.is_texture_identifiers_in_files(['Hair'], files)):
                    self.set_lightmap_texture(TextureType.BODY, body_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Hair', 'Tex', 'Diffuse'], file) or \
                    (self.is_texture_identifiers_in_texture_name(['Tex', 'Diffuse'], file) and \
                    not self.is_texture_identifiers_in_files(['Body'], files)):
                    self.set_diffuse_texture(TextureType.HAIR, hair_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Hair', 'Tex', 'Lightmap'], file) or \
                    (self.is_texture_identifiers_in_texture_name(['Tex', 'Lightmap'], file) and \
                    not self.is_texture_identifiers_in_files(['Body'], files)):
                    self.set_lightmap_texture(TextureType.HAIR, hair_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Body_Shadow_Ramp'], file):
                    self.set_shadow_ramp_texture(TextureType.BODY, img)
                elif self.is_texture_identifiers_in_texture_name(['Hair_Shadow_Ramp'], file):
                    self.set_shadow_ramp_texture(TextureType.HAIR, img)
                elif self.is_texture_identifiers_in_texture_name(['Tex', 'Specular_Ramp'], file):
                    self.set_specular_ramp_texture(TextureType.BODY, img)

                elif self.is_texture_identifiers_in_texture_name(['Face', 'Diffuse'], file):
                    self.set_face_diffuse_texture(face_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Face', 'Shadow'], file) or \
                    (self.is_texture_identifiers_in_texture_name(['NPC', 'Face', 'Lightmap'], file) and
                        not self.is_texture_identifiers_in_files(['Face', 'Shadow'], files)):
                    # If Face Shadow exists, use that texture
                    # If Face Shadow does not exist in this folder, use "Face Lightmap" (actually an NPC Face Shadow texture)
                    self.set_face_shadow_texture(face_material, img)

                elif self.is_texture_identifiers_in_texture_name(['Face', 'Lightmap'], file):
                    self.set_face_lightmap_texture(img)

                elif self.is_texture_identifiers_in_texture_name(['MetalMap'], file):
                    self.set_metalmap_texture(img)

                elif self.is_texture_identifiers_in_texture_name(['Hand', 'Tex', 'Eff'], file):  # Asmoday - VFX Support
                    self.set_diffuse_texture(TextureType.BODY, star_cloak_material, img)

                else:
                    print(f'WARN: Ignoring texture {file}')


class HonkaiStarRailTextureImporter(GenshinTextureImporter):
    def __init__(self, game_type: GameType, character_type: TextureImporterType, material_names: ShaderMaterialNames, texture_node_names: TextureNodeNames):
        super().__init__(game_type, character_type)
        self.material_names = material_names
        self.texture_node_names: TextureNodeNames = texture_node_names

    '''
    Helper: find Image Texture nodes in a material by searching named candidates first,
    then falling back to matching node names/labels containing keywords.
    '''
    def _find_image_nodes(self, material, named_nodes, type_key):
        if not material or not material.node_tree:
            return []
        found = [n for n in named_nodes if n]
        if not found:
            for node in material.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    name_lower = node.name.lower()
                    label_lower = node.label.lower()

                    if type_key == 'diffuse':
                        # Look for diffuse / color / sRGB keywords
                        if ('diffuse' in name_lower or 'diffuse' in label_lower or \
                            'color' in name_lower or 'color' in label_lower or \
                            'srgb' in name_lower or 'srgb' in label_lower or \
                            'image texture.001' in name_lower) and not \
                           ('ramp' in name_lower or 'ramp' in label_lower or \
                            'lightmap' in name_lower or 'lightmap' in label_lower or \
                            'non-color' in name_lower or 'non-color' in label_lower or \
                            'non_color' in name_lower or 'non_color' in label_lower or \
                            'mask' in name_lower or 'mask' in label_lower or \
                            'expression' in name_lower or 'expression' in label_lower):
                            found.append(node)
                    elif type_key == 'lightmap':
                        # Look for lightmap / non-color keywords
                        if ('lightmap' in name_lower or 'lightmap' in label_lower or \
                            'non-color' in name_lower or 'non-color' in label_lower or \
                            'non_color' in name_lower or 'non_color' in label_lower or \
                            'image texture.002' in name_lower) and not \
                           ('ramp' in name_lower or 'ramp' in label_lower or \
                            'diffuse' in name_lower or 'diffuse' in label_lower or \
                            'srgb' in name_lower or 'srgb' in label_lower or \
                            'color' in name_lower or 'color' in label_lower or \
                            'mask' in name_lower or 'mask' in label_lower or \
                            'expression' in name_lower or 'expression' in label_lower):
                            found.append(node)
        return found

    '''
    Lazy attempt at setting all known diffuses across Nya222 HSR Shader and StellarToon
    If the material has the texture node, set it.
    When the texture type is FACE and a face-specific color node exists, skip the generic
    nya222/outline diffuse node to avoid overwriting the body diffuse slot in face materials.
    '''
    def set_diffuse_texture(self, type: TextureType, material, img):
        if not material or not material.node_tree or not img:
            return
        try:
            img.colorspace_settings.name = 'sRGB'
        except Exception:
            pass
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        nya222_or_outline_diffuse_node = material.node_tree.nodes.get(self.texture_node_names.DIFFUSE)
        # Support alternative node naming (e.g. 'Diffuse (sRGB) (Channel Packed)')
        diffuse_alt_node = material.node_tree.nodes.get(getattr(self.texture_node_names, 'DIFFUSE_ALT', ''))
        diffuse_uv0_node = material.node_tree.nodes.get(f'{type.value}{self.texture_node_names.DIFFUSE_UV0_SUFFIX}')
        diffuse_uv1_node = material.node_tree.nodes.get(f'{type.value}{self.texture_node_names.DIFFUSE_UV1_SUFFIX}')
        face_color_node = material.node_tree.nodes.get(f'{type.value}{self.texture_node_names.FACE_COLOR_SUFFIX}')

        # If a face-specific color node exists (StellarToon), do NOT also write to the
        # generic nya222/outline diffuse node ('Image Texture.001') – that node is shared
        # with body-type materials and would end up holding the wrong texture.
        # However, 'Diffuse (sRGB) (Channel Packed)' (diffuse_alt_node) is the explicit
        # diffuse texture node on StellarToon materials (including Face) and MUST receive img.
        skip_generic_diffuse = (type is TextureType.FACE and face_color_node is not None)

        named_candidates = [
            None if skip_generic_diffuse else nya222_or_outline_diffuse_node,
            diffuse_alt_node,
            diffuse_uv0_node,
            diffuse_uv1_node,
            face_color_node,
        ]

        for diffuse_node in self._find_image_nodes(material, named_candidates, 'diffuse'):
            diffuse_node.image = img

        # Ensure any image on a diffuse/channel-packed node in this material uses Channel Packed alpha
        for node in material.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                node_id = (node.name + " " + (node.label or "")).lower()
                if 'channel packed' in node_id or 'diffuse' in node_id or '_color' in node_id:
                    try:
                        node.image.alpha_mode = 'CHANNEL_PACKED'
                    except Exception:
                        pass

    '''
    Lazy attempt at setting all known lightmaps across Nya222 HSR Shader and StellarToon.
    If the material has the texture node, set it.
    '''
    def set_lightmap_texture(self, type: TextureType, material, img):
        if not material or not material.node_tree or not img:
            return
        try:
            img.colorspace_settings.name = 'Non-Color'
        except Exception:
            pass
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        lightmap_nya222_node = material.node_tree.nodes.get(self.texture_node_names.LIGHTMAP)
        # Support alternative node naming (e.g. 'Lightmap (Non-Color) (Channel Packed)')
        lightmap_alt_node = material.node_tree.nodes.get(getattr(self.texture_node_names, 'LIGHTMAP_ALT', ''))
        lightmap_uv0_node = material.node_tree.nodes.get(f'{type.value}{self.texture_node_names.LIGHTMAP_UV0_SUFFIX}')
        lightmap_uv1_node = material.node_tree.nodes.get(f'{type.value}{self.texture_node_names.LIGHTMAP_UV1_SUFFIX}')

        for lightmap_node in self._find_image_nodes(
            material,
            [lightmap_nya222_node, lightmap_alt_node, lightmap_uv0_node, lightmap_uv1_node],
            'lightmap'
        ):
            lightmap_node.image = img

    def set_warm_shadow_ramp_texture(self, type: TextureType, img):
        if type is TextureType.WEAPON:
            self.set_weapon_ramp_texture(img, override=True)
            return
        ramp_node_name = \
            self.texture_node_names.BODY_WARM_RAMP if type is TextureType.BODY else \
            self.texture_node_names.HAIR_WARM_RAMP

        ramp_texture_node = bpy.data.node_groups.get(self.texture_node_names.BODY_WARM_RAMP_NODE_GROUP).nodes[ramp_node_name] if \
            type is TextureType.BODY else bpy.data.node_groups.get(self.texture_node_names.HAIR_WARM_RAMP_NODE_GROUP).nodes[ramp_node_name]
        ramp_texture_node.image = img
        if type is TextureType.HAIR and getattr(ramp_texture_node, "interpolation", None) == "Closest":
            ramp_texture_node.interpolation = "Linear"

    def set_cool_shadow_ramp_texture(self, type: TextureType, img):
        if type is TextureType.WEAPON:
            return  # HSR weapon shaders expose a single warm-ramp group.
        if not bpy.data.node_groups.get(self.texture_node_names.BODY_COOL_RAMP_NODE_GROUP) or \
            not bpy.data.node_groups.get(self.texture_node_names.HAIR_COOL_RAMP_NODE_GROUP):
            return

        ramp_node_name = \
            self.texture_node_names.BODY_COOL_RAMP if type is TextureType.BODY else \
            self.texture_node_names.HAIR_COOL_RAMP

        ramp_texture_node = bpy.data.node_groups.get(self.texture_node_names.BODY_COOL_RAMP_NODE_GROUP).nodes[ramp_node_name] if \
            type is TextureType.BODY else bpy.data.node_groups.get(self.texture_node_names.HAIR_COOL_RAMP_NODE_GROUP).nodes[ramp_node_name]
        ramp_texture_node.image = img
        if type is TextureType.HAIR and getattr(ramp_texture_node, "interpolation", None) == "Closest":
            ramp_texture_node.interpolation = "Linear"

    def set_weapon_ramp_texture(self, img, override=False):
        weapon_ramp_node = bpy.data.node_groups[f'{self.texture_node_names.WEAPON_RAMP_NODE_GROUP}'].nodes[
            self.texture_node_names.WEAPON_RAMP
        ]

        if override or not weapon_ramp_node.image:
            weapon_ramp_node.image = img

    def set_facemap_texture(self, img):
        img.colorspace_settings.name = 'Non-Color'
        group_name = getattr(self.texture_node_names, "FACE_LIGHTMAP_NODE_GROUP", "")
        node_name = getattr(self.texture_node_names, "FACE_LIGHTMAP", "Face_Lightmap")
        ng = bpy.data.node_groups.get(group_name)
        if ng and node_name in ng.nodes:
            ng.nodes[node_name].image = img
        else:
            for group in iter_scoped_node_groups():
                node = group.nodes.get(node_name) or group.nodes.get("Face_Lightmap") or group.nodes.get("Lightmap")
                if node and hasattr(node, "image"):
                    node.image = img
                    break

    def set_face_expression_texture(self, face_material, img):
        img.colorspace_settings.name='Non-Color'

        # Nya222 Shader has it inside a node group
        face_expression_node_group = bpy.data.node_groups.get(self.texture_node_names.FACE_EXPRESSION_NODE_GROUP)
        if face_expression_node_group:
            face_expression_node_group.nodes[self.texture_node_names.FACE_EXPRESSION_MAP].image = img

        # Stellartoon
        face_expression_node = face_material.node_tree.nodes.get(self.texture_node_names.FACE_EXPRESSION_MAP)
        if face_expression_node:
            face_expression_node.image = img

    def set_stocking_texture(self, type: TextureType, material, img):
        body_material = bpy.data.materials.get(self.material_names.BODY)
        body1_material = bpy.data.materials.get(self.material_names.BODY1)
        body2_material = bpy.data.materials.get(self.material_names.BODY2)
        img.colorspace_settings.name='Non-Color'

        # If Body material or Body1 material apply to Body1 Stockings
        # Else Body2 material or Body Stockings texture with Body1/Body2 materials apply to Body2 Stockings
        if (body_material and material is body_material) or (body1_material and material is body1_material):
            stockings_body1_node_group = bpy.data.node_groups.get(self.texture_node_names.STOCKINGS_BODY1_NODE_GROUP)

            if stockings_body1_node_group:  # Nya222
                stockings_body1_node_group.nodes[self.texture_node_names.STOCKINGS].image = img

            # StellarToon Shader
            self.set_up_stellartoon_stocking_texture(material, img)  # Body or Body1 material
        else:
            stockings_body2_node_group = bpy.data.node_groups.get(self.texture_node_names.STOCKINGS_BODY2_NODE_GROUP)
            if stockings_body2_node_group:  # Nya222
                stockings_body2_node_group.nodes[self.texture_node_names.STOCKINGS].image = img

            # StellarToon Shader
            self.set_up_stellartoon_stocking_texture(body2_material, img)

    def set_up_stellartoon_stocking_texture(self, material, img):
        if not material or not material.node_tree:
            body_stockings_node_group = bpy.data.node_groups.get(self.texture_node_names.STOCKINGS_NODE_GROUP)
            if body_stockings_node_group and self.texture_node_names.STOCKINGS in body_stockings_node_group.nodes:
                body_stockings_node_group.nodes[self.texture_node_names.STOCKINGS].image = img
            return

        body_stockings_node = material.node_tree.nodes.get(self.texture_node_names.STOCKINGS)
        body_stockings_node_group = bpy.data.node_groups.get(self.texture_node_names.STOCKINGS_NODE_GROUP)

        if body_stockings_node:
            body_stockings_node.image = img
            body_shader = material.node_tree.nodes.get(StellarToonShaderNodeNames.BODY_SHADER)
            if body_shader and body_shader.inputs.get(StellarToonShaderNodeNames.ENABLE_STOCKINGS):
                body_shader.inputs.get(StellarToonShaderNodeNames.ENABLE_STOCKINGS).default_value = 1.0
        if body_stockings_node_group and self.texture_node_names.STOCKINGS in body_stockings_node_group.nodes:
            body_stockings_node_group.nodes[self.texture_node_names.STOCKINGS].image = img

class HonkaiStarRailAvatarTextureImporter(HonkaiStarRailTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames, texture_node_names: TextureNodeNames):
        super().__init__(
            GameType.HONKAI_STAR_RAIL,
            TextureImporterType.HSR_AVATAR,
            material_names,
            texture_node_names
        )
        self.material_names = material_names

    def _collect_image_files(self, directory):
        image_exts = ('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')
        candidates = [
            directory,
            os.path.join(directory, "Textures"),
        ]
        seen_paths = set()
        image_files = []

        for d in candidates:
            if not d or not os.path.isdir(d):
                continue
            for root, dirs, files in os.walk(d):
                dirs[:] = sorted((sub for sub in dirs if sub != "__MACOSX" and not sub.startswith(".")), key=str.casefold)
                if "__MACOSX" in root:
                    continue
                for f in sorted(files, key=str.casefold):
                    if f.startswith(("._", ".")):
                        continue
                    if f.lower().endswith(image_exts):
                        full_p = os.path.normpath(os.path.join(root, f))
                        if full_p not in seen_paths:
                            seen_paths.add(full_p)
                            image_files.append((f, full_p))
        return image_files

    def _resolve_image(self, tex_name, image_files):
        if not tex_name:
            return None

        # Check if an existing image with the same name actually belongs to the character folder
        existing_img = bpy.data.images.get(tex_name)
        if existing_img and (existing_img.has_data or (hasattr(existing_img, 'filepath') and existing_img.filepath)):
            img_fp = getattr(existing_img, 'filepath', '')
            if img_fp and any(os.path.samefile(img_fp, fp) for _, fp in image_files if os.path.exists(img_fp) and os.path.exists(fp)):
                existing_img.alpha_mode = 'CHANNEL_PACKED'
                return existing_img

        t_clean = os.path.splitext(tex_name)[0].strip()
        t_low = t_clean.lower()

        # 1. Exact stem match
        for fname, fpath in image_files:
            stem = os.path.splitext(fname)[0]
            if stem.lower() == t_low:
                img = load_or_get_image(fpath, fname)
                if img:
                    img.alpha_mode = 'CHANNEL_PACKED'
                    return img

        # 2. Match ignoring common prefixes
        t_no_prefix = re.sub(r'^(avatar_tex_|tex_avatar_|tex_|avatar_)', '', t_low)
        for fname, fpath in image_files:
            stem = os.path.splitext(fname)[0].lower()
            stem_no_prefix = re.sub(r'^(avatar_tex_|tex_avatar_|tex_|avatar_)', '', stem)
            if stem_no_prefix == t_no_prefix or stem == t_no_prefix or stem_no_prefix == t_low:
                img = load_or_get_image(fpath, fname)
                if img:
                    img.alpha_mode = 'CHANNEL_PACKED'
                    return img

        # 3. Prefix / Suffix match
        for fname, fpath in image_files:
            stem = os.path.splitext(fname)[0].lower()
            if stem.startswith(t_low) or t_low.startswith(stem) or stem.endswith(t_low) or t_low.endswith(stem):
                img = load_or_get_image(fpath, fname)
                if img:
                    img.alpha_mode = 'CHANNEL_PACKED'
                    return img

        # 4. Substring match
        for fname, fpath in image_files:
            if t_low in fname.lower() or fname.lower() in t_low:
                img = load_or_get_image(fpath, fname)
                if img:
                    img.alpha_mode = 'CHANNEL_PACKED'
                    return img

        return None

    def _build_hsr_json_texture_map(self, directory):
        candidates = [
            os.path.join(directory, "Materials"),
            directory,
        ]
        if os.path.basename(os.path.normpath(directory)).casefold() == 'textures':
            candidates.append(os.path.join(os.path.dirname(os.path.normpath(directory)), 'Materials'))
        materials_dirs = []
        for d in candidates:
            if d and os.path.isdir(d) and d not in materials_dirs:
                if any(f.lower().endswith('.json') and not f.startswith('config') and not f.startswith('character_setup_wizard') for f in os.listdir(d)):
                    materials_dirs.append(d)

        json_map = {}
        for m_dir in materials_dirs:
            for jf in sorted(os.listdir(m_dir), key=str.casefold):
                if jf.startswith(("._", ".")) or not jf.lower().endswith('.json') or jf.startswith('config') or jf.startswith('character_setup_wizard'):
                    continue
                jpath = os.path.join(m_dir, jf)
                try:
                    with open(jpath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except Exception:
                    continue

                tex_envs = {}
                if isinstance(data, dict):
                    saved_props = data.get('m_SavedProperties') or data.get('0 UnityPropertySheet m_SavedProperties') or {}
                    raw_envs = saved_props.get('m_TexEnvs') or saved_props.get('0 map m_TexEnvs') or data.get('m_TexEnvs') or {}

                    if isinstance(raw_envs, dict):
                        tex_envs = raw_envs
                    elif isinstance(raw_envs, list):
                        for item in raw_envs:
                            if isinstance(item, dict):
                                k = item.get('Key') or item.get('0 pair data', {}).get('1 string first')
                                v = item.get('Value') or item.get('0 pair data', {}).get('0 TextureEnv second')
                                if k:
                                    tex_envs[k] = v

                def extract_tex_name(slot_keys):
                    for k in slot_keys:
                        slot = tex_envs.get(k)
                        if not slot:
                            continue
                        if isinstance(slot, dict):
                            tex_obj = slot.get('m_Texture') or slot.get('m_Texture2D') or slot.get('0 PPtr<Texture> m_Texture') or {}
                            if isinstance(tex_obj, dict):
                                name = tex_obj.get('Name') or tex_obj.get('m_Name') or tex_obj.get('1 string m_Name')
                                if name:
                                    return name
                            elif isinstance(slot.get('Name'), str):
                                return slot.get('Name')
                        elif isinstance(slot, str):
                            return slot
                    return None

                extracted = {
                    'diffuse': extract_tex_name(['_MainTex', '_BaseTex', '_BaseTexV2', '_ColorTex', '_Diffuse', '_Tex', '_EyeColorMap']),
                    'lightmap': extract_tex_name(['_LightMapTex', '_LightMap', '_Lightmap', '_LightmapTex', '_MainLightmap', '_LightTex']),
                    'warm_ramp': extract_tex_name(['_DiffuseRampMultiTex', '_WarmRampTex', '_WarmRamp', '_ShadowRampTex', '_PackedShadowRampTex', '_Body_Warm_Ramp', '_Hair_Warm_Ramp', '_RampTex']),
                    'cool_ramp': extract_tex_name(['_DiffuseCoolRampMultiTex', '_CoolRampTex', '_CoolRamp', '_Body_Cool_Ramp', '_Hair_Cool_Ramp']),
                    'stockings': extract_tex_name(['_StockingsTex', '_StockingTex', '_Stockings', '_Body_Stockings', '_StockRangeTex', '_StockRange', '_StockingRangeTex']),
                    'facemap': extract_tex_name(['_FaceMapTex', '_FaceMap', '_FaceLightMap', '_Face_LightMap', '_FaceShadow']),
                    'expression': extract_tex_name(['_FaceExpression', '_ExpressionMap', '_Face_ExpressionMap', '_FaceExpressionMap', '_Expression']),
                    'normal': extract_tex_name(['_BumpMap', '_NormalMap', '_NormalTex']),
                }

                mat_key = os.path.splitext(jf)[0].lower()
                json_map[mat_key] = extracted

        return json_map

    def _find_json_textures_for_material(self, mat, json_map):
        if not json_map:
            return None

        orig_mat_name = mat.get("_original_material_name") or ""
        mat_name = mat.name

        def clean_key(name):
            k = re.sub(r'\.\d+$', '', name.lower())
            k = re.sub(r'^(mihoyo - honkai star rail |hoyoverse - star rail |mihoyo - genshin |hoyoverse - genshin |stellartoon )', '', k)
            k = k.replace('mat_', '').replace('_mat', '').replace('material', '')
            return k.strip(' _-')

        m_clean = clean_key(mat_name)
        orig_clean = clean_key(orig_mat_name) if orig_mat_name else ""

        # 1. Exact match on candidates
        for candidate in [mat_name.lower(), orig_mat_name.lower(), m_clean, orig_clean]:
            if candidate and candidate in json_map:
                return json_map[candidate]
            for j_key, tex_dict in json_map.items():
                if candidate and (j_key == candidate or clean_key(j_key) == candidate):
                    return tex_dict

        # 2. Body part matching
        parts = ['hair', 'face', 'body_trans', 'body2_trans', 'body3', 'body2', 'body1', 'body_leather', 'body_tuoma', 'body_stockings', 'body_s', 'body_d', 'body', 'coat', 'weapon', 'handbag', 'kendama', 'eyeshadow', 'eyespecular', 'eyestar']
        target_part = None
        for p in parts:
            if p in m_clean or (orig_clean and p in orig_clean):
                target_part = p
                break

        if target_part:
            for j_key, tex_dict in json_map.items():
                j_clean = clean_key(j_key)
                if target_part in j_clean:
                    return tex_dict
            # Never cross-match a known body part (e.g. Weapon) to an unrelated part's JSON
            # (e.g. Face) via generic tokens like '00'; let Priority 2/3 resolve its textures.
            return None

        # 3. Token similarity (exclude pure numeric tokens like '00'/'01' to avoid false matches)
        _stop = {'', 'mat', 'mihoyo', 'hoyoverse', 'star', 'rail'}
        m_tokens = {t for t in re.split(r'[^a-zA-Z0-9]+', m_clean + " " + orig_clean) if t not in _stop and not t.isdigit()}
        best_match = None
        best_score = 0
        for j_key, tex_dict in json_map.items():
            j_tokens = {t for t in re.split(r'[^a-zA-Z0-9]+', clean_key(j_key)) if t not in _stop and not t.isdigit()}
            score = len(m_tokens.intersection(j_tokens))
            if score > best_score:
                best_score = score
                best_match = tex_dict

        if best_match and best_score > 0:
            return best_match

        return None

    def _get_current_material_texture(self, material):
        if not material:
            return None

        def _ensure_channel_packed(img):
            if img:
                try:
                    img.alpha_mode = 'CHANNEL_PACKED'
                except Exception:
                    pass
            return img

        # 1. Diffuse node image
        if material.use_nodes and material.node_tree:
            diffuse_nodes = find_all_image_nodes_by_category(material.node_tree, 'diffuse')
            for n in diffuse_nodes:
                if n.image and n.image.name and not n.image.name.startswith('White_'):
                    return _ensure_channel_packed(n.image)

        # 2. _original_fbx_texture property
        orig_tex_name = material.get('_original_fbx_texture')
        if orig_tex_name:
            img = bpy.data.images.get(orig_tex_name)
            if img:
                return _ensure_channel_packed(img)

        # 3. Any non-ramp image node
        if material.use_nodes and material.node_tree:
            for n in material.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image and n.image.name:
                    i_low = n.image.name.lower()
                    if not any(k in i_low for k in ['ramp', 'white_', 'mask', 'curve']):
                        return _ensure_channel_packed(n.image)

        # 4. Check original material if recorded
        orig_mat_name = material.get('_original_material_name')
        if orig_mat_name:
            orig_mat = bpy.data.materials.get(orig_mat_name)
            if orig_mat and orig_mat.use_nodes and orig_mat.node_tree:
                for n in orig_mat.node_tree.nodes:
                    if n.type == 'TEX_IMAGE' and n.image and n.image.name:
                        return _ensure_channel_packed(n.image)

        return None

    def _find_matching_lightmap_for_texture(self, tex_name, image_files):
        if not tex_name:
            return None

        stem = os.path.splitext(tex_name)[0].strip()
        tex_clean = re.sub(r'\.\d+$', '', stem)

        candidates = []
        sub_patterns = [
            (r'_Color_A_L$', '_LightMap_L'),
            (r'_Color_A$', '_LightMap_A'),
            (r'_Color_L$', '_LightMap_L'),
            (r'_Color_0(\d)$', r'_LightMap_0\1'),
            (r'_Color$', '_LightMap'),
            (r'_Diffuse$', '_LightMap'),
            (r'_Col$', '_LightMap'),
            (r'_BaseColor$', '_LightMap'),
        ]
        for pat, repl in sub_patterns:
            cand = re.sub(pat, repl, tex_clean, flags=re.IGNORECASE)
            if cand != tex_clean and cand not in candidates:
                candidates.append(cand)
                candidates.append(cand.replace('_LightMap', '_Lightmap'))
                candidates.append(cand.replace('_LightMap', '_LM'))

        base_prefix = re.sub(r'(_color|_diffuse|_col|_basecolor|_tex_diffuse|_tex|_basetex|_albedo)(_a_l|_a|_l|_0\d)?$', '', tex_clean, flags=re.IGNORECASE)
        base_prefix_clean = re.sub(r'(_d|_s)$', '', base_prefix, flags=re.IGNORECASE)

        for bp in [base_prefix, base_prefix_clean]:
            for suffix in ['_LightMap_L', '_LightMap', '_Lightmap_L', '_Lightmap', '_LigthMap', '_LM', '_M']:
                c = f"{bp}{suffix}"
                if c not in candidates:
                    candidates.append(c)

        filtered_candidates = [c for c in candidates if c.lower() != tex_clean.lower() and not any(k in c.lower() for k in ['color', 'diffuse'])]

        for cand in filtered_candidates:
            img = self._resolve_image(cand, image_files)
            if img and img.name.lower() != tex_name.lower() and not any(k in img.name.lower() for k in ['color', 'diffuse']):
                return img

        bp_low = base_prefix_clean.lower()
        for fname, fpath in image_files:
            f_low = fname.lower()
            if ('lightmap' in f_low or 'ligthmap' in f_low) and bp_low in f_low and not any(k in f_low for k in ['color', 'diffuse', 'eff', 'lut', 'curve', 'materialid']):
                img = load_or_get_image(fpath, fname)
                if img:
                    img.alpha_mode = 'CHANNEL_PACKED'
                    return img

        return None

    def _assign_global_character_textures(self, image_files, json_map):
        for fname, fpath in image_files:
            f_low = fname.lower()
            if any(k in f_low for k in ['eff', 'lut', 'curve', 'materialid']):
                continue

            # Hair Warm Ramp
            if 'hair' in f_low and ('warm_ramp' in f_low or 'warmramp' in f_low or 'hair_ramp' in f_low):
                img = self._resolve_image(fname, image_files)
                if img: self.set_warm_shadow_ramp_texture(TextureType.HAIR, img)
            # Hair Cool Ramp
            elif 'hair' in f_low and ('cool_ramp' in f_low or 'coolramp' in f_low):
                img = self._resolve_image(fname, image_files)
                if img: self.set_cool_shadow_ramp_texture(TextureType.HAIR, img)
            # Body Warm Ramp
            elif ('body_warm_ramp' in f_low or 'body_ramp' in f_low or ('warm_ramp' in f_low and 'body' in f_low) or ('warm_ramp' in f_low and not any(k in f_low for k in ['hair', 'weapon']))) and not any(k in f_low for k in ['weapon', 'hair']):
                img = self._resolve_image(fname, image_files)
                if img:
                    self.set_warm_shadow_ramp_texture(TextureType.BODY, img)
                    self.set_weapon_ramp_texture(img)
            # Body Cool Ramp
            elif ('body_cool_ramp' in f_low or ('cool_ramp' in f_low and 'body' in f_low) or ('cool_ramp' in f_low and not any(k in f_low for k in ['hair', 'weapon']))) and not any(k in f_low for k in ['weapon', 'hair']):
                img = self._resolve_image(fname, image_files)
                if img: self.set_cool_shadow_ramp_texture(TextureType.BODY, img)
            # Weapon Ramp
            elif 'weapon' in f_low and 'ramp' in f_low and not any(k in f_low for k in ['body', 'hair', 'cool']):
                img = self._resolve_image(fname, image_files)
                if img: self.set_weapon_ramp_texture(img, override=True)
            # Face Map
            elif 'facemap' in f_low or ('face' in f_low and 'lightmap' in f_low):
                img = self._resolve_image(fname, image_files)
                if img: self.set_facemap_texture(img)
            # Face Expression
            elif 'expressionmap' in f_low or 'expression' in f_low:
                img = self._resolve_image(fname, image_files)
                if img:
                    face_material = bpy.data.materials.get(self.material_names.FACE)
                    if face_material:
                        self.set_face_expression_texture(face_material, img)
            # Stockings
            elif ('stockings' in f_low or 'stocking' in f_low) and not any(k in f_low for k in ['lut', 'materialid']):
                img = self._resolve_image(fname, image_files)
                if img:
                    body_mat = bpy.data.materials.get(self.material_names.BODY) or \
                               bpy.data.materials.get(self.material_names.BODY1) or \
                               bpy.data.materials.get(self.material_names.BODY2) or \
                               bpy.data.materials.get(f"{getattr(self.material_names, 'MATERIAL_PREFIX', '')}Body_Stockings")
                    if body_mat is None:
                        # Characters with Body variants (Body_D/Body_S/Body_D1/...) have
                        # no plain BODY/BODY1/BODY2 material; use any Body material so
                        # the shared Stockings group still gets the texture.
                        prefix = getattr(self.material_names, 'MATERIAL_PREFIX', '')
                        for mat in iter_scoped_materials():
                            if mat.name.startswith(prefix) and 'body' in mat.name.lower() \
                                    and 'outline' not in mat.name.lower():
                                body_mat = mat
                                break
                    if body_mat:
                        self.set_stocking_texture(TextureType.BODY, body_mat, img)

    def import_textures(self, directory):
        fix_missing_textures(directory)
        image_files = self._collect_image_files(directory)
        json_map = self._build_hsr_json_texture_map(directory)

        prefix = getattr(self.material_names, 'MATERIAL_PREFIX', '')
        character_materials = []
        for mat in iter_scoped_materials():
            if not mat.use_nodes:
                continue
            if 'outlines' in mat.name.lower() or 'outline' in mat.name.lower():
                continue
            if prefix and mat.name.startswith(prefix):
                character_materials.append(mat)

        for obj in bpy.context.scene.objects:
            if obj.type == 'MESH':
                for slot in obj.material_slots:
                    if slot.material and slot.material not in character_materials and 'outline' not in slot.material.name.lower():
                        if prefix and slot.material.name.startswith(prefix):
                            character_materials.append(slot.material)

        for material in character_materials:
            mat_low = material.name.lower()
            orig_low = (material.get("_original_material_name") or "").lower()

            if 'hair' in mat_low or 'hair' in orig_low:
                tex_type = TextureType.HAIR
            elif 'face' in mat_low or 'face' in orig_low:
                tex_type = TextureType.FACE
            elif any(k in mat_low or k in orig_low for k in ['weapon', 'handbag', 'kendama']):
                tex_type = TextureType.WEAPON
            else:
                tex_type = TextureType.BODY

            diffuse_img = None
            lightmap_img = None

            # PRIORITY 1: Use Material JSON first (matches Genshin's deterministic resolution)
            json_data = self._find_json_textures_for_material(material, json_map)
            if json_data:
                if json_data.get('diffuse'):
                    diffuse_img = self._resolve_image(json_data['diffuse'], image_files)
                    if diffuse_img:
                        self.set_diffuse_texture(tex_type, material, diffuse_img)

                if json_data.get('lightmap'):
                    lightmap_img = self._resolve_image(json_data['lightmap'], image_files)
                    if lightmap_img:
                        self.set_lightmap_texture(tex_type, material, lightmap_img)

                # Ramps / Stockings / Maps from JSON
                if json_data.get('warm_ramp'):
                    w_ramp = self._resolve_image(json_data['warm_ramp'], image_files)
                    if w_ramp:
                        self.set_warm_shadow_ramp_texture(tex_type, w_ramp)
                        if tex_type == TextureType.BODY:
                            self.set_weapon_ramp_texture(w_ramp)

                if json_data.get('cool_ramp'):
                    c_ramp = self._resolve_image(json_data['cool_ramp'], image_files)
                    if c_ramp:
                        self.set_cool_shadow_ramp_texture(tex_type, c_ramp)

                if json_data.get('stockings'):
                    stocking_img = self._resolve_image(json_data['stockings'], image_files)
                    if stocking_img:
                        self.set_stocking_texture(tex_type, material, stocking_img)

                if json_data.get('facemap'):
                    fmap = self._resolve_image(json_data['facemap'], image_files)
                    if fmap:
                        self.set_facemap_texture(fmap)

                if json_data.get('expression'):
                    exp_map = self._resolve_image(json_data['expression'], image_files)
                    if exp_map:
                        self.set_face_expression_texture(material, exp_map)

            # PRIORITY 2: Fallback to existing texture on the material / derived lightmap
            if not diffuse_img or not lightmap_img:
                current_tex = self._get_current_material_texture(material)
                if current_tex:
                    if not diffuse_img:
                        diffuse_img = current_tex
                        self.set_diffuse_texture(tex_type, material, diffuse_img)
                    if not lightmap_img:
                        lightmap_img = self._find_matching_lightmap_for_texture(current_tex.name, image_files)
                        if lightmap_img:
                            self.set_lightmap_texture(tex_type, material, lightmap_img)
                elif diffuse_img and not lightmap_img:
                    lightmap_img = self._find_matching_lightmap_for_texture(diffuse_img.name, image_files)
                    if lightmap_img:
                        self.set_lightmap_texture(tex_type, material, lightmap_img)

            # PRIORITY 3: Fallback heuristic scan if still missing diffuse or lightmap
            if not diffuse_img or not lightmap_img:
                part_kw = 'Hair' if tex_type == TextureType.HAIR else \
                          'Face' if tex_type == TextureType.FACE else \
                          'Weapon' if tex_type == TextureType.WEAPON else \
                          'Body'
                if 'body1' in mat_low: part_kw = 'Body1'
                elif 'body2' in mat_low: part_kw = 'Body2'
                elif 'body3' in mat_low: part_kw = 'Body3'
                elif 'coat' in mat_low: part_kw = 'Coat'
                elif 'handbag' in mat_low: part_kw = 'Handbag'
                elif 'kendama' in mat_low: part_kw = 'Kendama'

                if not diffuse_img:
                    for fname, fpath in image_files:
                        f_low = fname.lower()
                        if part_kw.lower() in f_low and any(k in f_low for k in ['color', 'diffuse']) and not any(k in f_low for k in ['ramp', 'eff', 'lightmap', 'mask', 'stocking', 'matcap']):
                            diffuse_img = self._resolve_image(fname, image_files)
                            if diffuse_img:
                                self.set_diffuse_texture(tex_type, material, diffuse_img)
                                break

                if not lightmap_img:
                    if diffuse_img:
                        lightmap_img = self._find_matching_lightmap_for_texture(diffuse_img.name, image_files)
                    if not lightmap_img:
                        for fname, fpath in image_files:
                            f_low = fname.lower()
                            if part_kw.lower() in f_low and any(k in f_low for k in ['lightmap', 'ligthmap', 'facemap']) and 'eff' not in f_low:
                                lightmap_img = self._resolve_image(fname, image_files)
                                if lightmap_img:
                                    break
                    if lightmap_img:
                        self.set_lightmap_texture(tex_type, material, lightmap_img)

        # Global Pass: Character Ramps, Stockings, Face Maps
        self._assign_global_character_textures(image_files, json_map)

        # Synchronize categories & set color spaces on all materials
        for material in character_materials:
            sync_material_category_textures(material)



class PunishingGrayRavenTextureImporter(GenshinTextureImporter):
    def __init__(self, game_type: GameType, character_type: TextureImporterType, texture_node_names: TextureNodeNames):
        super().__init__(game_type, character_type)
        self.texture_node_names: TextureNodeNames = texture_node_names

    def set_diffuse_texture(self, type: TextureType, material, img, override=False):
        img.colorspace_settings.name = 'sRGB'

        if type is TextureType.FACE:
            texture_image = material.node_tree.nodes[self.texture_node_names.FACE_DIFFUSE].image
            if texture_image and not override:
                return
            material.node_tree.nodes[self.texture_node_names.FACE_DIFFUSE].image = img
        else:
            texture_image = material.node_tree.nodes[self.texture_node_names.DIFFUSE].image
            if texture_image and not override:
                return
            material.node_tree.nodes[self.texture_node_names.DIFFUSE].image = img

    def set_lightmap_texture(self, type: TextureType, material, img):
        img.colorspace_settings.name = 'Non-Color'
        lightmap_node = material.node_tree.nodes.get(self.texture_node_names.LIGHTMAP)

        if lightmap_node:
            lightmap_node.image = img

    def set_pbr_texture(self, type: TextureType, material, img):
        # Hair and face shaders do not expose the body's PBR texture input.
        # Exports can still include PBR maps for those parts.
        pbr_node = material.node_tree.nodes.get(self.texture_node_names.PBR)
        if pbr_node is not None:
            img.colorspace_settings.name = 'Non-Color'
            pbr_node.image = img

    _pgr_blue_nm_cache = {}

    @classmethod
    def _is_blue_normal_map(cls, img):
        if not img:
            return False
        key = (img.name, getattr(img, 'filepath', ''))
        if key in cls._pgr_blue_nm_cache:
            return cls._pgr_blue_nm_cache[key]
        is_blue = False
        try:
            import numpy as np
            n_vals = len(img.pixels)
            if n_vals >= 4:
                px = np.asarray(img.pixels[:], dtype=np.float32).reshape(-1, 4)
                step = max(1, len(px) // 4096)
                sample = px[::step]
                non_black = sample[sample[:, :3].sum(axis=1) > 0.05]
                if len(non_black) > 0:
                    sample = non_black
                r_mean = float(sample[:, 0].mean())
                b_mean = float(sample[:, 2].mean())
                a_mean = float(sample[:, 3].mean())
                is_blue = (b_mean > r_mean + 0.15 and a_mean > 0.85)
        except Exception:
            is_blue = False
        cls._pgr_blue_nm_cache[key] = is_blue
        return is_blue

    def _configure_pgr_normal_map_mode(self, material, img):
        if not material or not material.node_tree or not img:
            return
        tc = material.node_tree.nodes.get('Texture Converter')
        if tc and 'Blue = 0 / Red = 1' in tc.inputs:
            tc.inputs['Blue = 0 / Red = 1'].default_value = 0.0 if self._is_blue_normal_map(img) else 1.0

    def set_normalmap_texture(self, type: TextureType, material, img):
        img.colorspace_settings.name = 'Non-Color'
        normal_map_node = material.node_tree.nodes.get(self.texture_node_names.NORMALMAP)

        if normal_map_node:
            normal_map_node.image = img
        self._configure_pgr_normal_map_mode(material, img)

    def set_lut_texture(self, type: TextureType, material, img):
        if type is TextureType.FACE:
            lut_node = material.node_tree.nodes.get(self.texture_node_names.FACE_LUT)
        else:
            lut_node = material.node_tree.nodes.get(self.texture_node_names.LUT)

        if lut_node:
            lut_node.image = img
            shader_node_name = JaredNyts_PunishingGrayRavenNodeNames.FACE_SHADER if type is TextureType.FACE else \
                JaredNyts_PunishingGrayRavenNodeNames.MAIN_SHADER
            if type is not TextureType.FACE:  # TODO: Something is wrong when LUT enabled on face
                self.set_lut_value(material, shader_node_name, True)

    def set_lut_value(self, material, shader_node_name, enabled):
        lut_value = 1.0 if enabled else 0.0

        material.node_tree.nodes.get(shader_node_name) \
            .inputs.get(JaredNyts_PunishingGrayRavenNodeNames.USE_LUT).default_value = lut_value

    def set_eye_diffuse_texture(self, material, img):
        if not material or not material.node_tree:
            return
        eye_node = material.node_tree.nodes.get(self.texture_node_names.EYE)

        if eye_node:
            img.colorspace_settings.name = 'sRGB'
            eye_node.image = img

    def set_face_heao_texture(self, img):
        face_heao_node = bpy.data.node_groups.get(self.texture_node_names.FACE_HEAO_NODE_GROUP)

        if face_heao_node:
            img.colorspace_settings.name = 'Non-Color'
            face_heao_node.nodes.get(self.texture_node_names.FACE_HEAO).image = img

    def set_metalmap_texture(self, img):
        metallic_matcap_node = bpy.data.node_groups.get(self.texture_node_names.METALLIC_MATCAP_NODE_GROUP)

        if metallic_matcap_node:
            metallic_matcap_node.nodes[self.texture_node_names.METALLIC_MATCAP].image = img


class PunishingGrayRavenAvatarTextureImporter(PunishingGrayRavenTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames, texture_node_names: TextureNodeNames):
        super().__init__(GameType.PUNISHING_GRAY_RAVEN, TextureImporterType.PGR_AVATAR, texture_node_names)
        self.material_names = material_names

        shader_identifier_service = ShaderIdentifierServiceFactory.create(GameType.PUNISHING_GRAY_RAVEN.name)
        self.genshin_shader_version = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

    def import_textures(self, directory):
        fix_missing_textures(directory)
        for name, folder, files in os.walk(directory):
            if "__MACOSX" in name:
                continue
            image_exts = ('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')
            for file in files:
                if file.startswith("._") or file.startswith("."):
                    continue
                if not file.lower().endswith(image_exts):
                    continue
                # load the file with the correct alpha mode
                img_path = os.path.join(name, file)
                img = load_or_get_image(img_path, file)
                if not img:
                    continue
                img.alpha_mode = 'CHANNEL_PACKED'

                alpha_material = bpy.data.materials.get(f'{self.material_names.ALPHA}')
                eye_material = bpy.data.materials.get(f'{self.material_names.EYE}')

                # Implement the texture in the correct node
                print(f'Importing texture {file} using {self.__class__.__name__}')

                # Eyes (exclude WingEye / accessory eyes so they don't overwrite character Eye)
                if self.is_texture_identifiers_in_texture_name(['Eye'], file) and 'wingeye' not in file.lower():
                    # Animator exports include EyeNM, EyeSpec and EyeHEAO.
                    # Only the color atlas belongs in the eye diffuse socket;
                    # otherwise the last auxiliary map overwrites the iris.
                    if re.search(r'eyes?\d*$', os.path.splitext(file)[0], re.IGNORECASE):
                        self.set_eye_diffuse_texture(eye_material, img)

                else:
                    material_identifer_service = PunishingGrayRavenMaterialIdentifierService()
                    texture_body_part_name = material_identifer_service.get_body_part_name(file)

                    if not texture_body_part_name or '.fbx' in file or 'Mt4Ejector' in file or 'Mb1Motor' in file or \
                        'Mt2Machinehand' in file:
                        continue

                    materials = [material for material in iter_scoped_materials() if material.name.replace(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX, '') in texture_body_part_name]
                    matched_by_name = False

                    # Check cases where textures are not prefixed with body part names
                    if not materials:
                        texture_body_part_name = material_identifer_service.search_original_material_user_for_body_part_name(file)
                        if texture_body_part_name:
                            materials = [material for material in iter_scoped_materials() if material.name.replace(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX, '') in texture_body_part_name]
                    if not materials:
                        # Some accessories put the part before the model ID
                        # (R3Kurumi_clockMd010011.png), not after it.
                        normalized_file = re.sub(r'[^a-z0-9]', '', os.path.splitext(file)[0].lower())
                        used_materials = {slot.material for obj in bpy.context.scene.objects if obj.type == 'MESH'
                                          for slot in obj.material_slots if slot.material}
                        prefix = JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX
                        materials = [material for material in used_materials
                                     if material.name.startswith(prefix) and material.node_tree
                                     and material.node_tree.nodes.get(self.texture_node_names.DIFFUSE)
                                     and re.sub(r'[^a-z0-9]', '', material.name[len(prefix):].lower()) in normalized_file]
                        matched_by_name = bool(materials)

                    if materials:
                        material = bpy.data.materials.get(max([material.name for material in materials], key=len))
                        body_part_name = material.name.replace(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX, '')
                        img = self.reload_texture(img, img_path)  # reloads only if the texture already exists

                        if 'AO' in file and \
                            not self.is_one_texture_identifier_in_texture_name(['HEAO'], file):
                            if 'Face' in file:
                                self.set_face_heao_texture(img)
                            elif 'Cloth' in body_part_name and 'UV' not in file:
                                cloth_materials = [material for material in iter_scoped_materials() if 'Cloth' in material.name]
                                for material in cloth_materials:
                                    self.set_lightmap_texture(TextureType.BODY, material, img)
                            else:
                                self.set_lightmap_texture(TextureType.BODY, material, img)
                        elif 'HEAO' in file:
                            if 'Face' in file:
                                self.set_face_heao_texture(img)
                            else:
                                self.set_lightmap_texture(TextureType.BODY, material, img)
                        elif 'NM' in file:
                            self.set_normalmap_texture(TextureType.BODY, material, img)
                        elif 'PBR' in file:
                            self.set_pbr_texture(TextureType.BODY, material, img)
                        elif 'Skin' in file:
                            if 'Face' in file:
                                self.set_lut_texture(TextureType.FACE, material, img)
                            else:
                                self.set_lut_texture(TextureType.BODY, material, img)
                        elif file.endswith(f'{body_part_name}.png') or (matched_by_name and
                                not self.is_one_texture_identifier_in_texture_name(['UV', 'MC', 'HET'], file)):
                            if 'Face' in file:
                                self.set_diffuse_texture(TextureType.FACE, material, img)
                            else:
                                self.set_diffuse_texture(TextureType.BODY, material, img)
                        else:
                            print(f'WARN: Unexpected texture {file}')
                            if file.endswith(f'{body_part_name}.png') or \
                                material.name == JaredNytsPunishingGrayRavenShaderMaterialNames.XDEFAULTMATERIAL:
                                print(f'WARN: Default setting Diffuse to {material.name}')
                                try:
                                    self.set_diffuse_texture(TextureType.BODY, material, img)
                                except:
                                    pass  # Unexpected or unused textures hit here!
                            elif ('Body' in body_part_name or 'Cloth' in body_part_name) and \
                                not self.is_one_texture_identifier_in_texture_name(['UV', 'MC'], file):
                                print(f'WARN: Default setting Diffuse to {material.name}')
                                try:
                                    fallback_materials = [material for material in iter_scoped_materials() if
                                                       JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX and
                                                       ('Body' in material.name or 'Cloth' in material.name)]
                                    for material in fallback_materials:
                                        self.set_diffuse_texture(TextureType.BODY, material, img)
                                except:
                                    pass  # Unexpected or unused textures hit here!

        self.import_material_texture_references(directory)

    @staticmethod
    def _extract_pgr_json_floats(definition_data):
        saved = definition_data.get('m_SavedProperties', {}) or {}
        raw = saved.get('m_Floats', {})
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, list):
            out = {}
            for item in raw:
                if isinstance(item, dict):
                    k = item.get('first') or item.get('Key')
                    if k is not None:
                        out[k] = item.get('second', item.get('Value'))
            return out
        return {}

    @staticmethod
    def _is_image_alpha_uniformly_opaque(image):
        try:
            if not image or not image.pixels:
                return False
            # Fast subsampled check across alpha channel (every 64th pixel)
            px = image.pixels[:]
            step = max(4, (len(px) // 4 // 4096) * 4)
            for idx in range(3, len(px), step):
                if px[idx] < 0.98:
                    return False
            return True
        except Exception:
            return False

    @staticmethod
    def _enable_pgr_material_transparency(material, translucent_fac_override=None):
        if not material or not material.node_tree:
            return
        alpha_mask = None
        for node in material.node_tree.nodes:
            if node.type == 'GROUP' and 'Enable Alpha' in node.inputs:
                alpha_mask = node
                node.inputs['Enable Alpha'].default_value = 1.0
        if translucent_fac_override is not None and alpha_mask is not None and 'Fac' in alpha_mask.inputs:
            fac_input = alpha_mask.inputs['Fac']
            for link in list(fac_input.links):
                material.node_tree.links.remove(link)
            fac_input.default_value = float(translucent_fac_override)
        if hasattr(material, 'surface_render_method'):
            material.surface_render_method = 'BLENDED'
        elif hasattr(material, 'blend_method'):
            material.blend_method = 'BLEND'
        if hasattr(material, 'use_transparency_overlap'):
            material.use_transparency_overlap = False

    def _hide_redundant_pgr_backface_pass_meshes(self, definitions):
        """Hide Unity two-pass _Cull=1 duplicate meshes when an identical _Cull=2 twin exists."""
        import mathutils
        mesh_cull = {}
        for obj in bpy.context.scene.objects:
            if obj.type != 'MESH' or not obj.data:
                continue
            src = re.sub(r'\.\d{3}$', '', obj.get('pgr_source_material', ''))
            if not src:
                continue
            def_path = definitions.get(src.lower())
            if not def_path:
                continue
            try:
                with open(def_path, encoding='utf-8-sig') as stream:
                    jdata = json.load(stream)
                floats = self._extract_pgr_json_floats(jdata)
                cull = floats.get('_Cull')
                bm = floats.get('_BlendMode')
                zwrite = floats.get('_ZWrite')
                is_trans = (bm is not None and float(bm) >= 1.0) or (zwrite == 0.0)
                if cull in (1.0, 2.0) and is_trans:
                    bb = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
                    mins = (round(min(v.x for v in bb), 2), round(min(v.y for v in bb), 2), round(min(v.z for v in bb), 2))
                    maxs = (round(max(v.x for v in bb), 2), round(max(v.y for v in bb), 2), round(max(v.z for v in bb), 2))
                    sig = (len(obj.data.vertices), len(obj.data.polygons), mins, maxs)
                    mesh_cull.setdefault(sig, []).append((obj, float(cull)))
            except Exception:
                continue

        for sig, entries in mesh_cull.items():
            if len(entries) < 2:
                continue
            has_front = any(c == 2.0 for _, c in entries)
            has_back = any(c == 1.0 for _, c in entries)
            if has_front and has_back:
                for obj, c in entries:
                    if c == 1.0:
                        obj.hide_viewport = True
                        obj.hide_render = True

    def _hide_redundant_pgr_duplicate_variant_meshes(self):
        """Hide coincident duplicate/EX-form meshes (same verts, polys, bounds) to prevent Z-fighting.

        Some PGR multi-form FBXs (e.g. Lucia: Inverse Crown) include both Base and EX-form
        meshes (Upper01 + Upper01EX, Hair01 + Hair01EX, FaceVC + FaceVC.001, etc.) stacked at
        the exact same coordinates. Keep the primary Base mesh visible and hide coincident twins.
        """
        import mathutils
        groups = {}
        for obj in bpy.context.scene.objects:
            if obj.type != 'MESH' or not obj.data or obj.hide_viewport:
                continue
            if len(obj.data.vertices) == 0 or len(obj.data.polygons) == 0:
                continue
            bb = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
            mins = (round(min(v.x for v in bb), 2), round(min(v.y for v in bb), 2), round(min(v.z for v in bb), 2))
            maxs = (round(max(v.x for v in bb), 2), round(max(v.y for v in bb), 2), round(max(v.z for v in bb), 2))
            sig = (len(obj.data.vertices), len(obj.data.polygons), mins, maxs)
            src = re.sub(r'\.\d{3}$', '', obj.get('pgr_source_material', ''))
            if not src:
                for slot in obj.material_slots:
                    if slot and slot.material and 'outline' not in slot.material.name.lower():
                        src = re.sub(r'\.\d{3}$', '', slot.material.get('pgr_source_material', '') or slot.material.name)
                        if src:
                            break
            is_ex = bool(re.search(r'ex\d*$', src, re.IGNORECASE))
            groups.setdefault(sig, []).append((obj, src, is_ex))

        for sig, entries in groups.items():
            if len(entries) < 2:
                continue
            non_ex = [e for e in entries if not e[2]]
            ex_list = [e for e in entries if e[2]]
            if non_ex and ex_list:
                # Hide coincident EX-form twins when a Base-form twin exists
                for obj, _, _ in ex_list:
                    obj.hide_viewport = True
                    obj.hide_render = True
                remaining = non_ex
            else:
                remaining = entries

            # If multiple identical-geometry meshes still remain (e.g. FaceVC + FaceVC.001 or BodyEX + BodyEX02),
            # keep the primary one (without .00X suffix) and hide the extra coincident copy.
            if len(remaining) > 1:
                remaining.sort(key=lambda e: (bool(re.search(r'\.\d{3}$', e[0].name)), e[0].name))
                for obj, _, _ in remaining[1:]:
                    obj.hide_viewport = True
                    obj.hide_render = True

    def _wire_pgr_eyeshadow_alpha(self, material, tex_node, mix_node):
        """Wires eyeshadow opacity into EyeShadow_Mix.Fac.

        Most PGR *Shade.png textures carry a semi-transparent alpha gradient (avg ~0.5).
        Some characters (e.g. Kurumi's R3KurumiMd010011Shade.png) ship a uniform solid
        dark color with Alpha=1.0 everywhere; linking Alpha directly makes the eyelid
        shadow an opaque black bar. For uniformly opaque Shade textures, drive opacity
        with a soft vertical UV gradient fading from 0 at the lower edge to 0.38 at the top.
        """
        nt = material.node_tree
        fac_in = mix_node.inputs.get('Fac')
        if fac_in is None:
            return
        for lnk in list(fac_in.links):
            nt.links.remove(lnk)

        if tex_node and tex_node.image and self._is_image_alpha_uniformly_opaque(tex_node.image):
            uv_node = nt.nodes.get('EyeShadow_TexCoord') or nt.nodes.new('ShaderNodeTexCoord')
            uv_node.name = 'EyeShadow_TexCoord'
            uv_node.location = (-720, -180)

            sep_node = nt.nodes.get('EyeShadow_SepUV') or nt.nodes.new('ShaderNodeSeparateXYZ')
            sep_node.name = 'EyeShadow_SepUV'
            sep_node.location = (-520, -180)

            map_node = nt.nodes.get('EyeShadow_AlphaFade') or nt.nodes.new('ShaderNodeMapRange')
            map_node.name = 'EyeShadow_AlphaFade'
            map_node.clamp = True
            map_node.inputs['From Min'].default_value = 0.20
            map_node.inputs['From Max'].default_value = 0.75
            map_node.inputs['To Min'].default_value = 0.0
            map_node.inputs['To Max'].default_value = 0.38
            map_node.location = (-300, -180)

            nt.links.new(uv_node.outputs['UV'], sep_node.inputs['Vector'])
            nt.links.new(sep_node.outputs['Y'], map_node.inputs['Value'])
            nt.links.new(map_node.outputs['Result'], fac_in)
        elif tex_node and tex_node.image:
            nt.links.new(tex_node.outputs['Alpha'], fac_in)

    def import_material_texture_references(self, directory):
        """Prefer the exported material's texture references over part guesses."""
        images, definitions = {}, {}
        manifest_materials = {}
        for folder, dirs, files in os.walk(directory):
            dirs[:] = sorted((d for d in dirs if d != '__MACOSX' and not d.startswith('.')), key=str.casefold)
            if '__MACOSX' in folder:
                continue
            for filename in sorted(files, key=str.casefold):
                if filename.startswith('.'):
                    continue
                stem, extension = os.path.splitext(filename)
                path = os.path.join(folder, filename)
                if filename.lower() == 'manifest.json' and not manifest_materials:
                    try:
                        with open(path, encoding='utf-8-sig') as stream:
                            mdata = json.load(stream)
                        for mname, minfo in (mdata.get('materials') or {}).items():
                            manifest_materials[mname.lower()] = minfo
                    except Exception:
                        pass
                elif extension.lower() == '.json':
                    definitions[stem.lower()] = path
                elif extension.lower() in {'.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp'}:
                    images[stem.lower()] = path
        materials = {slot.material for obj in bpy.context.scene.objects if obj.type == 'MESH'
                     for slot in obj.material_slots if slot.material}
        for material in materials:
            if not material.node_tree:
                continue
            # Always disable transparency overlap on BLENDED PGR materials (fixes EEVEE sorting artifacts)
            if getattr(material, 'surface_render_method', None) == 'BLENDED' and hasattr(material, 'use_transparency_overlap'):
                material.use_transparency_overlap = False

            source = re.sub(r'\.\d{3}$', '', material.get('pgr_source_material', '') or material.get('_original_material_name', ''))
            definition = definitions.get(source.lower())
            manifest_mat = manifest_materials.get(source.lower())
            is_eye_shadow = material.node_tree.nodes.get('EyeShadow_Mix') is not None

            if not definition and not manifest_mat:
                # Fallback for eyeshadow materials without JSON: match *shade*.png directly
                if is_eye_shadow:
                    shade_path = images.get(source.lower())
                    if not shade_path:
                        for stem_key, img_path in images.items():
                            if stem_key.endswith('shade'):
                                shade_path = img_path
                                break
                    if shade_path:
                        tex_node = material.node_tree.nodes.get(self.texture_node_names.DIFFUSE)
                        mix_node = material.node_tree.nodes.get('EyeShadow_Mix')
                        image = load_or_get_image(shade_path)
                        if image and tex_node and mix_node:
                            image.alpha_mode = 'CHANNEL_PACKED'
                            image.colorspace_settings.name = 'sRGB'
                            tex_node.image = image
                            self._wire_pgr_eyeshadow_alpha(material, tex_node, mix_node)
                continue

            definition_data = {}
            if definition:
                with open(definition, encoding='utf-8-sig') as stream:
                    definition_data = json.load(stream)
            tex_envs = definition_data.get('m_SavedProperties', {}).get('m_TexEnvs', {})
            manifest_tex = (manifest_mat or {}).get('tex', {})
            is_eye = material.name == self.material_names.EYE
            is_face = material.node_tree.nodes.get(self.texture_node_names.FACE_DIFFUSE) is not None
            mappings = {
                '_MainTex': self.texture_node_names.EYE if is_eye else
                            self.texture_node_names.FACE_DIFFUSE if is_face else self.texture_node_names.DIFFUSE,
                '_BumpMap': self.texture_node_names.NORMALMAP,
                '_MaskTex': self.texture_node_names.LIGHTMAP,
                '_PBRMask': self.texture_node_names.PBR,
                '_SkinRamp': self.texture_node_names.FACE_LUT if is_face else self.texture_node_names.LUT,
            }
            for key, node_name in mappings.items():
                # The eye shader's Image Texture is exclusively the color atlas.
                if is_eye and key != '_MainTex':
                    continue
                texture = tex_envs.get(key, {}).get('m_Texture', {})
                tex_name = texture.get('Name', '') if isinstance(texture, dict) else ''
                if key == '_MainTex' and not tex_name:
                    # EffectCharacter shaders (e.g. Lucia Alpha04EX) store diffuse in _Effect_MainTex
                    eff_tex = tex_envs.get('_Effect_MainTex', {}).get('m_Texture', {})
                    tex_name = eff_tex.get('Name', '') if isinstance(eff_tex, dict) else ''
                if not tex_name and manifest_tex:
                    m_file = (manifest_tex.get(key) or {}).get('file', '')
                    if not m_file and key == '_MainTex':
                        m_file = (manifest_tex.get('_Effect_MainTex') or {}).get('file', '')
                    if m_file:
                        tex_name = os.path.splitext(os.path.basename(m_file))[0]
                path = images.get(tex_name.lower())
                node = material.node_tree.nodes.get(node_name)
                if not path or node is None:
                    continue
                image = load_or_get_image(path)
                if image:
                    image.alpha_mode = 'CHANNEL_PACKED'
                    image.colorspace_settings.name = 'sRGB' if key == '_MainTex' else 'Non-Color'
                    node.image = image
                    if key == '_BumpMap':
                        self._configure_pgr_normal_map_mode(material, image)

            # Wire eyeshadow alpha once texture is loaded
            if is_eye_shadow:
                tex_node = material.node_tree.nodes.get(self.texture_node_names.DIFFUSE)
                mix_node = material.node_tree.nodes.get('EyeShadow_Mix')
                if tex_node and tex_node.image and mix_node:
                    self._wire_pgr_eyeshadow_alpha(material, tex_node, mix_node)
                continue

            # Apply JSON-driven transparency for non-Alpha-named transparent materials
            # (e.g. Jetavie Silk, Lucia BodyEX/BodyEX02, Karenina coatings, Leia WobbleWater)
            floats = self._extract_pgr_json_floats(definition_data)
            if not floats and manifest_mat:
                floats = manifest_mat.get('f', {}) or {}
            bm = floats.get('_BlendMode')
            src_b = floats.get('_SrcBlend')
            dst_b = floats.get('_DstBlend')
            zwrite = floats.get('_ZWrite')
            sh_mask = floats.get('IF_MAIN_ALPHA_FOR_SHADOWMASK', 0.0)
            is_json_transparent = (sh_mask != 1.0) and (
                (bm is not None and float(bm) >= 1.0)
                or (src_b == 5.0 and dst_b == 10.0)
                or (zwrite == 0.0)
            )
            if is_json_transparent and not is_eye and not is_face:
                diffuse_node = material.node_tree.nodes.get(mappings['_MainTex'])
                fac_override = None
                if zwrite == 0.0 and bm is None and diffuse_node and diffuse_node.image:
                    # Custom translucent water/crystal shader (e.g. Leia WobbleWater) with opaque PNG alpha
                    if self._is_image_alpha_uniformly_opaque(diffuse_node.image):
                        fac_override = 0.55
                self._enable_pgr_material_transparency(material, translucent_fac_override=fac_override)

            # Drive PGR metallic/specular highlights from Unity JSON so non-metallic hair
            # (_PBRMode=0, _Metallic=0) and low-specular fabrics (_PBRSpecularIntensity <= 0.35,
            # e.g. Kurumi Cloth/Down) do not get blown-out chrome/pink matcap patches.
            if not is_eye and not is_face:
                pbr_mode = floats.get('_PBRMode')
                metallic_val = floats.get('_Metallic')
                pbr_spec = floats.get('_PBRSpecularIntensity')
                disable_metallic = (
                    (pbr_mode is not None and float(pbr_mode) == 0.0 and metallic_val is not None and float(metallic_val) == 0.0)
                    or (pbr_spec is not None and float(pbr_spec) <= 0.35)
                )
                if disable_metallic:
                    for n in material.node_tree.nodes:
                        if n.type == 'GROUP' and n.node_tree and 'ww - main' in n.node_tree.name.lower():
                            en_met = n.inputs.get('Enable Metallics?')
                            if en_met is not None and not en_met.is_linked:
                                en_met.default_value = 0.0
                            met_spec = n.inputs.get('Metallic Specular Scale')
                            if met_spec is not None and not met_spec.is_linked:
                                met_spec.default_value = 0.0
                            if pbr_spec is not None and float(pbr_spec) <= 0.35:
                                spec_mul = n.inputs.get('Specular Multiplier')
                                if spec_mul is not None and not spec_mul.is_linked:
                                    spec_mul.default_value = round(min(0.1, max(0.0, float(pbr_spec) * 0.2)), 4)

            from setup_wizard.utils.pgr_chibi_face import configure_chibi_face
            diffuse = material.node_tree.nodes.get(mappings['_MainTex'])
            if diffuse is not None:
                configure_chibi_face(material, definition_data, images, diffuse)

        self._hide_redundant_pgr_backface_pass_meshes(definitions)
        self._hide_redundant_pgr_duplicate_variant_meshes()

    # Fix characters with blank textures in their original material texture
    # We do this by deleting the original texture and loading the new texture
    # This happens on characters with textures named the same as their model
    # MUST BE DONE AFTER search_original_material_user_for_body_part_name() is called
    # Ex. Sophia_Silverfang
    def reload_texture(self, img, img_path):
        image_exists = [image for image in bpy.data.images.values() if image.name == img.name]
        if image_exists:
            print(f'Reloading texture! {img}')
            bpy.data.images.remove(image_exists[0])
            img = load_or_get_image(img_path)
            if img:
                img.alpha_mode = 'CHANNEL_PACKED'
        return img

class PunishingGrayRavenChibiTextureImporter(PunishingGrayRavenTextureImporter):
    def __init__(self, material_names: ShaderMaterialNames, texture_node_names: TextureNodeNames):
        super().__init__(GameType.PUNISHING_GRAY_RAVEN, TextureImporterType.PGR_CHIBI, texture_node_names)
        self.material_names = material_names

        shader_identifier_service = ShaderIdentifierServiceFactory.create(GameType.PUNISHING_GRAY_RAVEN.name)
        self.genshin_shader_version = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

    def import_textures(self, directory):
        pass
