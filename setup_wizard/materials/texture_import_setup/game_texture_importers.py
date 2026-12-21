import bpy
import os
import re
import json

from abc import ABC, abstractmethod
from bpy.types import Operator, Context
from setup_wizard.domain.game_types import GameType

from setup_wizard.domain.shader_configurator import ShaderConfigurator
from setup_wizard.import_order import (
    CHARACTER_MODEL_FOLDER_FILE_PATH,
    NEVERNESS_TO_EVERNESS_ROOT_FOLDER_FILE_PATH,
    NextStepInvoker,
    cache_using_cache_key,
    get_cache,
    get_active_character_directory,
    set_active_character_directory,
)
from setup_wizard.materials.texture_import_setup.texture_importer_types import GenshinTextureImporter, TextureImporterFactory, TextureImporterType
from setup_wizard.utils.texture_utils import fix_missing_textures, load_or_get_image, scan_directory_for_textures
from setup_wizard.utils.zzz_material_json import load_zzz_material_jsons, texture_environments
from setup_wizard.materials.scope import (
    iter_scoped_material_names,
    iter_scoped_materials,
    iter_scoped_node_groups,
    iter_template_materials,
)


def _should_invert_wuwa_rgid(face_id_image):
    """Return True when the WuWa Face ID texture has Red > 0.55 on the majority
    of the face while inverted Alpha does not (e.g. Aemeath), meaning body RGID
    should be inverted so body shading matches the face.
    """
    if face_id_image is None:
        return False
    try:
        w, h = face_id_image.size
    except Exception:
        return False
    total_px = w * h
    if total_px <= 0:
        return False
    try:
        px = face_id_image.pixels[:]
    except Exception:
        return False
    step = max(1, total_px // 2048)
    r_shadow = 0
    a_shadow = 0
    samples = 0
    for i in range(0, total_px, step):
        o = i * 4
        if px[o] > 0.55:
            r_shadow += 1
        if (1.0 - px[o + 3]) > 0.55:
            a_shadow += 1
        samples += 1
    if samples == 0:
        return False
    r_ratio = r_shadow / samples
    a_ratio = a_shadow / samples
    return r_ratio > 0.5 and a_ratio < r_ratio


class GameTextureImporter(ABC):
    @abstractmethod
    def import_textures(self):
        raise NotImplementedError()


class GameTextureImporterFactory:
    def create(game_type: GameType, blender_operator: Operator, context: Context):
        # Because we inject the GameType via StringProperty, we need to compare using the Enum's name (a string)
        if game_type == GameType.GENSHIN_IMPACT.name:
            return GenshinImpactTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.HONKAI_STAR_RAIL.name:
            return HonkaiStarRailTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            return PunishingGrayRavenTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.ZENLESS_ZONE_ZERO.name:
            return ZenlessZoneZeroTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            return NevernessToEvernessTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.WUTHERING_WAVES.name:
            return WutheringWavesTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.ARKNIGHTS_ENDFIELD.name:
            return ArknightsEndfieldTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.HONKAI_IMPACT_3RD.name:
            return HonkaiImpact3rdTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.HONKAI_NEXUS_ANIMA.name:
            return HonkaiNexusAnimaTextureImporterFacade(blender_operator, context)
        elif game_type == GameType.SILVER_PALACE.name:
            return SilverPalaceTextureImporterFacade(blender_operator, context)
        else:
            raise Exception(f'Unknown {GameType}: {game_type}')



'''
GI Texture Importer Abstraction Layer
Facade class intended to help abstract the Blender Operator layer from the Texture Importing layer.
Also named as a Facade in order to differentiate from the actual Texture Importers.
'''
class GenshinImpactTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context

    '''
    This does look odd, but is intended to help with troubleshooting errors that users may encounter.
    The stacktrace will contain the method name (game name).
    '''
    def import_textures(self):
        return self.__import_genshin_impact_textures()

    def __import_genshin_impact_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled
        directory = self.blender_operator.file_directory \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or os.path.dirname(self.blender_operator.filepath)

        if not directory:
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.GENSHIN_IMPACT.name,
            )
            return {'SKIP'}

        texture_importer_type = ''

        def _is_avatar_token(name):
            low = (name or '').lower()
            return low.startswith('avatar_') and 'avatar_default_mat' not in low

        has_avatar_asset = (
            any(
                _is_avatar_token(m.name) or _is_avatar_token(m.get('_original_material_name', ''))
                for m in iter_scoped_materials()
            )
            or any(_is_avatar_token(obj.name) for obj in bpy.data.objects)
        )
        has_monster_asset = (
            any(
                'monster' in (m.name or '').lower()
                or 'monster' in str(m.get('_original_material_name', '')).lower()
                for m in iter_scoped_materials()
            )
            or any('monster' in obj.name.lower() for obj in bpy.data.objects)
        )
        has_npc_asset = (
            any(
                (m.name or '').lower().startswith('npc_')
                or str(m.get('_original_material_name', '')).lower().startswith('npc_')
                for m in iter_scoped_materials()
            )
            or any(obj.name.lower().startswith('npc_') for obj in bpy.data.objects)
        )
        is_avatar = (
            any('avatar' in material_name.lower() and 'avatar_default_mat' not in material_name.lower() for material_name in iter_scoped_material_names(self.context)) or
            any('avatar' in obj.name.lower() for obj in bpy.data.objects) or
            any(k in iter_scoped_materials() for k in ['Body', 'Hair', 'Face', 'HoYoverse - Genshin Body', 'HoYoverse - Genshin Hair', 'HoYoverse - Genshin Face'])
        )
        if has_avatar_asset:
            texture_importer_type = TextureImporterType.AVATAR
        elif has_monster_asset:
            texture_importer_type = TextureImporterType.MONSTER
        elif has_npc_asset:
            texture_importer_type = TextureImporterType.NPC
        elif is_avatar:
            texture_importer_type = TextureImporterType.AVATAR
        else:
            texture_importer_type = TextureImporterType.NPC

        texture_importer: GenshinTextureImporter = TextureImporterFactory.create(texture_importer_type, GameType.GENSHIN_IMPACT)
        texture_importer.import_textures(directory)
        from setup_wizard.utils.mmd_model_adapter import apply_pmx_textures
        apply_pmx_textures(self.context)
        # Equipment exports keep their own material JSON and existing texture nodes.
        for material in iter_scoped_materials():
            if not material.get('_genshin_equipment') or material.name.endswith('Outlines'):
                continue
            if material.get('_genshin_weapon_template'):
                from setup_wizard.utils.genshin_weapon_material_utils import import_weapon_textures
                import_weapon_textures(material, directory)
                continue
            source = material.get('_original_material_name')
            path = os.path.join(directory, 'Materials', source + '.json')
            if not os.path.isfile(path):
                continue
            with open(path, encoding='utf-8') as handle:
                env = json.load(handle).get('m_SavedProperties', {}).get('m_TexEnvs') or {}
            for prop, node_name, colorspace in [('_MainTex', 'Main_Diffuse', 'sRGB'),
                                                ('_LightMapTex', 'Main_Lightmap', 'Non-Color'),
                                                ('_BumpMap', 'Main_Normalmap', 'Non-Color')]:
                texture = env.get(prop, {}).get('m_Texture', {}).get('Name')
                node = material.node_tree.nodes.get(node_name)
                if not texture or node is None:
                    continue
                image = load_or_get_image(os.path.join(directory, texture), texture)
                if image is None:
                    raise RuntimeError('Missing Genshin equipment texture: ' + texture)
                image.colorspace_settings.name = colorspace
                image.alpha_mode = 'CHANNEL_PACKED'
                node.image = image

        '''
            NPCs and Monsters don't typically have shadow ramps. Turn off using shadow ramp if there are no assets for it.
            If an asset does exist, leave it as the default value (1.0).
        '''
        if (texture_importer_type is TextureImporterType.NPC or texture_importer_type is TextureImporterType.MONSTER) and \
            not any('shadow_ramp' in filename.lower() for filename in scan_directory_for_textures(directory)[0]):
            ShaderConfigurator().update_shader_value(
                materials = [
                    bpy.data.materials.get('miHoYo - Genshin Hair'),
                    bpy.data.materials.get('miHoYo - Genshin Face'),
                    bpy.data.materials.get('miHoYo - Genshin Body'),
                    bpy.data.materials.get('miHoYo - Genshin Dress'),
                ],
                node_name = 'miHoYo - Genshin Impact',
                input_name = 'Use Shadow Ramp',
                value = 0
            )
            for mat in iter_scoped_materials():
                if not getattr(mat, 'use_nodes', False) or not mat.node_tree:
                    continue
                if 'outline' in mat.name.lower():
                    continue
                for n in mat.node_tree.nodes:
                    if n.type == 'GROUP' and 'Toggle Shadow Ramp' in n.inputs:
                        n.inputs['Toggle Shadow Ramp'].default_value = False
                    elif n.type == 'GROUP' and 'Use Shadow Ramp' in n.inputs:
                        n.inputs['Use Shadow Ramp'].default_value = 0.0

        try:
            from setup_wizard.character_custom_setups import run_character_setup_stage
            run_character_setup_stage(
                "after_materials",
                context=self.context,
                game_type=GameType.GENSHIN_IMPACT.name,
                char_dir=directory,
            )
        except Exception as exc_cs:
            print(f"[GI TEXTURES] Notice in character custom setup (after_materials): {exc_cs}")

        self.blender_operator.report({'INFO'}, 'Imported textures')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.GENSHIN_IMPACT.name,
        )
        return {'FINISHED'}


'''
HSR Texture Importer Abstraction Layer
Facade class intended to help abstract the Blender Operator layer from the Texture Importing layer.
Also named as a Facade in order to differentiate from the actual Texture Importers.
'''
class HonkaiStarRailTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context

    '''
    This does look odd, but is intended to help with troubleshooting errors that users may encounter.
    The stacktrace will contain the method name (game name).
    '''
    def import_textures(self):
        return self.__import_honkai_star_rail_textures()

    def __import_honkai_star_rail_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled
        directory = self.blender_operator.file_directory \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or os.path.dirname(self.blender_operator.filepath)

        if directory and not os.path.isdir(directory):
            directory = None

        if not directory:
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.HONKAI_STAR_RAIL.name,
            )
            return {'FINISHED'}

        texture_importer_type = TextureImporterType.HSR_AVATAR
        texture_importer: GenshinTextureImporter = TextureImporterFactory.create(texture_importer_type, GameType.HONKAI_STAR_RAIL)
        texture_importer.import_textures(directory)

        try:
            from setup_wizard.character_custom_setups import run_character_setup_stage
            run_character_setup_stage(
                "after_materials",
                context=self.context,
                game_type=GameType.HONKAI_STAR_RAIL.name,
                char_dir=directory,
            )
        except Exception as exc_cs:
            print(f"[HSR TEXTURES] Notice in character custom setup (after_materials): {exc_cs}")

        self.blender_operator.report({'INFO'}, 'Imported textures')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.HONKAI_STAR_RAIL.name
        )


'''
PGR Texture Importer Abstraction Layer
Facade class intended to help abstract the Blender Operator layer from the Texture Importing layer.
Also named as a Facade in order to differentiate from the actual Texture Importers.
'''
class PunishingGrayRavenTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context

    '''
    This does look odd, but is intended to help with troubleshooting errors that users may encounter.
    The stacktrace will contain the method name (game name).
    '''
    def import_textures(self):
        return self.__import_punishing_gray_raven_textures()

    def __import_punishing_gray_raven_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled
        directory = self.blender_operator.file_directory \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or os.path.dirname(self.blender_operator.filepath)

        if not directory:
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.PUNISHING_GRAY_RAVEN.name,
            )
            return {'FINISHED'}

        texture_importer_type = TextureImporterType.PGR_AVATAR
        texture_importer: GenshinTextureImporter = TextureImporterFactory.create(texture_importer_type, GameType.PUNISHING_GRAY_RAVEN)
        texture_importer.import_textures(directory)

        try:
            from setup_wizard.utils.pgr_uv1_detail import apply_pgr_uv1_detail_maps
            apply_pgr_uv1_detail_maps(directory)
        except Exception as ex_uv1:
            print(f"[PGR UV1] Detail map notice: {ex_uv1}")

        self.blender_operator.report({'INFO'}, 'Imported textures')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.PUNISHING_GRAY_RAVEN.name
        )


class ZenlessZoneZeroTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled
        directory = self.blender_operator.file_directory \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or os.path.dirname(self.blender_operator.filepath)

        if directory and not os.path.isdir(directory):
            directory = None

        if not directory:
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.ZENLESS_ZONE_ZERO.name,
            )
            return {'FINISHED'}

        fix_missing_textures(directory)
        self.import_textures_from_folder(directory)

        self.blender_operator.report({'INFO'}, 'Imported textures')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.ZENLESS_ZONE_ZERO.name
        )
    def _clean_tokens(self, text):
        import re
        text = re.sub(r'\.\d+$', '', text)
        text = re.sub(r'zzz|kythera\'s|kythera|shader|mat|mat_|mesh|object|\+ t', '', text, flags=re.IGNORECASE)
        raw_tokens = [t.lower() for t in re.split(r'[^a-zA-Z0-9]+', text) if t]
        tokens = set()
        for t in raw_tokens:
            if len(t) > 1 or t.isdigit():
                tokens.add(t)
                m = re.match(r'^(body|map)(\d+)$', t)
                if m:
                    tokens.add(m.group(1))
                    tokens.add(m.group(2))
                    tokens.add(f"map{m.group(2)}")
                    tokens.add(f"body{m.group(2)}")
                for sub in ['player', 'phone', 'swimwear', 'hair', 'shadow', 'face', 'body', 'eye', 'clip', 'head', 'arm']:
                    if sub in t and t != sub:
                        tokens.add(sub)
        return tokens

    @staticmethod
    def _has_zzz_face_keyword(text: str, extra_keywords=()) -> bool:
        import re
        base_keywords = ('face', 'eyebrow', 'brow', 'eye', 'cara', 'head', 'rostro', 'pupil')
        if any(k in text for k in base_keywords) or any(k in text for k in extra_keywords):
            return True
        return bool(re.search(r'(?:^|[^a-z])iris(?:$|[^a-z])', text))

    def _find_best_texture(self, mat_name, mesh_names, tex_type, image_files, char_prefix=''):
        suf = f'_{tex_type.lower()}'
        candidates = [
            f for f in image_files 
            if f.lower().rsplit('.', 1)[0].endswith(suf) or f'_{tex_type.lower()}.' in f.lower()
        ]
        if not candidates:
            candidates = [f for f in image_files if f.lower().rsplit('.', 1)[0].endswith(tex_type.lower())]
        if not candidates:
            return None
        if len(candidates) == 1:
            return candidates[0]

        import re
        mat_raw = re.sub(r'\.\d+$', '', mat_name.strip())
        mat_clean = mat_raw.lower().replace("zzz", "").replace("kythera's", "").replace("kythera", "").replace("shader", "").strip(" _-")
        mat_tokens = self._clean_tokens(mat_clean)
        mesh_tokens = self._clean_tokens(" ".join(mesh_names))
        combined_lower = (mat_name + ' ' + ' '.join(mesh_names)).lower()

        is_weapon = any(k in combined_lower for k in ['weapon', 'wpn', 'equip', 'sword', 'blade', 'spear', 'gun', 'prop', 'arma', 'katana'])
        is_body3 = (any(k in combined_lower for k in ['body 3', 'body3', 'body 3', 'map3', 'map_3', 'leg', 'shoe', 'boot', 'foot', 'sock', 'stocking', 'thigh', 'tail', 'cola']) or '3' in mat_tokens) and not is_weapon
        is_body2 = ((any(k in combined_lower for k in ['body 2', 'body2', 'body 2', 'map2', 'map_2', 'wing', 'ala', 'feather', 'dress', 'cape', 'cloak', 'coat', 'jacket', 'acc', 'deco', 'extra', 'outer']) or '2' in mat_tokens) and not (is_body3 or is_weapon))
        is_body1 = ((any(k in combined_lower for k in ['body 1', 'body1', 'body 1', 'map1', 'torso', 'chest', 'main', 'skin', 'cloth', 'shirt']) or '1' in mat_tokens) and not (is_body2 or is_body3 or is_weapon))
        is_face = self._has_zzz_face_keyword(combined_lower)
        is_hair = any(k in combined_lower for k in ['hair', 'pelo', 'cabello', 'bang', 'ponytail', 'twintail', 'ahoge'])
        is_sticker = any(k in combined_lower for k in ['sticker', 'decal', 'ui', 'logo', 'badge'])
        is_swimwear = 'swimwear' in mat_clean

        has_b3_files = any(any(k in f.lower() for k in ['body_3', 'body3', 'body 3', 'map3', 'map_3', 'leg', 'tail', '_3.']) for f in candidates)
        has_b2_files = any(any(k in f.lower() for k in ['body_2', 'body2', 'body 2', 'map2', 'map_2', '_2.']) for f in candidates)

        categories = {
            'face': ['face', 'eyebrow', 'brow', 'eye', 'cara', 'head', 'rostro', 'pupil', 'iris'],
            'hair': ['hair', 'pelo', 'cabello', 'bang', 'ponytail', 'twintail', 'ahoge'],
            'weapon': ['weapon', 'wpn', 'equip', 'sword', 'blade', 'spear', 'gun', 'prop', 'arma', 'katana'],
            'sticker': ['sticker', 'decal', 'ui', 'logo', 'badge'],
            'wing': ['wing', 'ala', 'feather', 'pluma'],
            'body3': ['body3', 'body 3', 'body_3', 'map3', 'map_3', 'leg', 'shoe', 'boot', 'foot', 'sock', 'stocking', 'thigh', 'tail', 'cola'],
            'body2': ['body2', 'body 2', 'body_2', 'map2', 'map_2', 'wing', 'ala', 'feather', 'dress', 'cape', 'cloak', 'coat', 'jacket', 'acc', 'deco', 'extra', 'outer'],
            'body1': ['body1', 'body 1', 'body_1', 'map1', 'body', 'torso', 'chest', 'main', 'skin', 'cloth', 'shirt']
        }

        best_file = candidates[0]
        best_score = -999999

        for f in candidates:
            f_lower = f.lower()
            f_clean = f_lower.rsplit('.', 1)[0]
            for p in ['_d', '_m', '_a', '_n', '_diffuse', '_normal', '_lightmap']:
                if f_clean.endswith(p):
                    f_clean = f_clean[:-len(p)]
            if char_prefix and f_clean.startswith(char_prefix.lower()):
                f_clean = f_clean[len(char_prefix.lower()):].lstrip('_')
            
            f_tokens = self._clean_tokens(f_clean)
            score = 0
            
            # 1. Primary Word/Token matches from material name (high weight)
            mat_matched = len(mat_tokens.intersection(f_tokens))
            mat_extra = len(f_tokens - mat_tokens)
            score += mat_matched * 80 - mat_extra * 10

            # Secondary Word/Token matches from mesh names (moderate weight)
            mesh_matched = len(mesh_tokens.intersection(f_tokens))
            score += mesh_matched * 20

            # 2. Weapon exclusivity (Top Priority)
            f_is_weapon = any(k in f_lower for k in ['weapon', 'wpn', 'equip', 'sword', 'blade', 'spear', 'gun', 'prop', 'arma', 'katana'])
            if is_weapon:
                if f_is_weapon:
                    score += 500
                else:
                    score -= 500
            else:
                if f_is_weapon:
                    score -= 500

            # 3. Specific keyword exclusivity (swimwear, item)
            f_is_swimwear = 'swimwear' in f_lower
            if is_swimwear:
                if f_is_swimwear:
                    score += 200
                else:
                    score -= 200
            else:
                if f_is_swimwear:
                    score -= 200

            # 4. Body Tier & Number Resolution:
            f_is_3 = any(k in f_lower for k in ['body_3', 'body3', 'body 3', 'map3', 'map_3', 'leg', 'tail', '_3.'])
            f_is_2 = any(k in f_lower for k in ['body_2', 'body2', 'body 2', 'map2', 'map_2', '_2.'])
            f_is_1 = ('body_1' in f_lower or 'body1' in f_lower or 'body 1' in f_lower or 'map1' in f_lower or '_1.' in f_lower) or ('body' in f_lower and not (f_is_2 or f_is_3))

            if is_body3:
                if f_is_3:
                    score += 250
                elif not has_b3_files:
                    if f_is_2:
                        score += 180  # Fallback Body 3 to Body 2 when no Body 3 textures exist
                    elif f_is_1:
                        score -= 50
                else:
                    score -= 100

            elif is_body2:
                if f_is_2:
                    score += 250
                elif f_is_1:
                    score -= 150

            elif is_body1:
                if f_is_1:
                    score += 250
                elif f_is_2:
                    score -= 150

            # Category affinity (face, hair, sticker)
            for cat in ['face', 'hair', 'sticker']:
                keywords = categories[cat]
                mat_in_cat = self._has_zzz_face_keyword(combined_lower) if cat == 'face' else any(k in combined_lower for k in keywords)
                file_in_cat = self._has_zzz_face_keyword(f_lower) if cat == 'face' else any(k in f_lower for k in keywords)
                if mat_in_cat and file_in_cat:
                    score += 150
                elif mat_in_cat and not file_in_cat and any((self._has_zzz_face_keyword(other.lower()) if cat == 'face' else any(k in other.lower() for k in keywords)) for other in candidates):
                    score -= 150

            if score > best_score:
                best_score = score
                best_file = f

        return best_file

    def _find_best_face_lightmap(self, mat_name, mesh_names, image_files, char_prefix=''):
        lm_candidates = [
            f for f in image_files
            if 'lightmap' in f.lower() and (f.lower().endswith('.png') or f.lower().endswith('.tga') or f.lower().endswith('.dds'))
        ]
        if not lm_candidates:
            # The generic matcher can return the diffuse when no M map exists.
            # Leave this unresolved so the shader's bundled lightmap is used.
            import re
            masks = [f for f in image_files
                     if re.search(r'_m(?:[_.]|$)', f.lower())
                     and any(k in f.lower() for k in ('face', 'head', 'cara', 'rostro'))]
            return self._find_best_texture(mat_name, mesh_names, 'm', masks, char_prefix) if masks else None
        if len(lm_candidates) == 1:
            return lm_candidates[0]
        
        best = lm_candidates[0]
        best_sc = -9999
        for f in lm_candidates:
            sc = 0
            if any(k in f.lower() for k in ['face', 'head', 'cara']): sc += 50
            if char_prefix and char_prefix.lower() in f.lower(): sc += 30
            if sc > best_sc:
                best_sc = sc
                best = f
        return best

    @staticmethod
    def _set_face_lightmap_group(group, image=None, face_objects=()):
        # Only the connected image is the character slot. The other nodes hold
        # bundled alternatives and must survive imports and repeated setup.
        active = group.nodes.get('Face_Lightmap')
        if not active or active.type != 'TEX_IMAGE':
            return
        if image is None:
            reserves = [n.image for n in group.nodes
                        if n != active and n.type == 'TEX_IMAGE' and n.image
                        and 'lightmap' in n.image.name.lower()]
            from setup_wizard.utils.zzz_face_lightmap_fit import select_face_lightmap
            image = select_face_lightmap(reserves, face_objects)
            image = image or next((img for img in reserves
                          if img.name.lower().split('.png')[0] == 'female_face_lightmap'),
                         reserves[0] if reserves else None)
        if image is not None:
            image.colorspace_settings.name = 'Non-Color'
            active.image = image

    def _find_best_face_diffuse(self, mat_name, mesh_names, image_files, char_prefix=''):
        import re
        face_candidates = []
        for f in image_files:
            f_low = f.lower()
            if any(k in f_low for k in ['lightmap', 'ligthmap', 'facemap', 'expression', 'normal', 'bump', '_m.', '_m_', '_n.', '_n_', '_a.', '_a_', '_e.', '_e_', 'shadow', 'ramp', 'curve', 'lut', 'mask', 'eff_matcap']):
                continue
            if any(k in f_low for k in ['face', 'cara', 'head', 'rostro', 'eye', 'eyebrow', 'brow', '眉']):
                face_candidates.append(f)

        if not face_candidates:
            face_candidates = [
                f for f in image_files
                if not any(k in f.lower() for k in ['lightmap', 'ligthmap', 'facemap', 'expression', 'normal', 'bump', '_m.', '_m_', '_n.', '_n_', '_a.', '_a_', 'shadow', 'ramp', 'curve', 'lut', 'mask', 'eff_matcap'])
                and any(k in f.lower() for k in ['face', 'cara', 'head'])
            ]

        if not face_candidates:
            return None

        if len(face_candidates) == 1:
            return face_candidates[0]

        best = face_candidates[0]
        best_sc = -9999
        mat_raw = mat_name.lower()
        mat_nums = re.findall(r'\d+', mat_raw)

        for f in face_candidates:
            f_low = f.lower()
            sc = 0
            if any(k in f_low for k in ['_d.', '_d_', '_diffuse', '_color', '_basecolor', '_albedo', '_col']):
                sc += 100
            if 'face' in f_low or 'cara' in f_low:
                sc += 80
            if char_prefix and char_prefix.lower() in f_low:
                sc += 60

            f_nums = re.findall(r'\d+', f_low)
            for num in mat_nums:
                if num in f_nums:
                    sc += 120

            if sc > best_sc:
                best_sc = sc
                best = f

        return best

    def _build_zzz_json_texture_map(self, folder):
        # Find texture directory (case-insensitive for Linux)
        tex_dir = folder
        if os.path.isdir(folder):
            if not any(f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg')) and not f.startswith("._") and not f.startswith(".") for f in os.listdir(folder)):
                for entry in sorted(os.listdir(folder), key=str.casefold):
                    sub = os.path.join(folder, entry)
                    if os.path.isdir(sub) and entry.lower() in ("textures", "texture"):
                        tex_dir = sub
                        break

        mat_jsons = load_zzz_material_jsons(folder)
        if not mat_jsons or not os.path.isdir(tex_dir):
            return {}, tex_dir

        image_files = [os.path.basename(path) for path in scan_directory_for_textures(folder)[0].values()]
        
        def resolve_file(tex_name):
            if not tex_name:
                return None
            t_low = tex_name.lower().strip()
            for f in image_files:
                stem = os.path.splitext(f)[0].lower()
                if stem == t_low:
                    return f
            for f in image_files:
                stem = os.path.splitext(f)[0].lower()
                if stem.startswith(t_low) or t_low.startswith(stem):
                    return f
            for f in image_files:
                if t_low in f.lower():
                    return f
            return None

        mat_map = {}
        for mat_key, data in mat_jsons.items():
            tex_envs = texture_environments(data) or {}
            
            extracted = {}
            slot_mappings = {
                '_MainTex': 'd',
                '_EyeColorMap': 'd',
                '_OtherDataTex': 'm',
                '_OtherDataTex2': 'a',
                '_LightTex': 'n',
                '_BumpMap': 'n',
                '_FaceLightMap': 'n',
                '_MatCapTex': 'matcap',
                '_MatCapTex2': 'matcap2',
                '_MatCapTex3': 'matcap3',
                '_MatCapTex4': 'matcap4',
                '_MatCapTex5': 'matcap5',
            }
            
            for slot_name, map_key in slot_mappings.items():
                slot_data = tex_envs.get(slot_name, {})
                if isinstance(slot_data, dict):
                    tex_obj = slot_data.get("m_Texture", {})
                    if isinstance(tex_obj, dict) and not tex_obj.get("IsNull", True):
                        t_name = tex_obj.get("Name")
                        if t_name:
                            resolved = resolve_file(t_name)
                            if resolved:
                                if map_key == 'd' and any(k in resolved.lower() for k in ['lightmap', 'ligthmap']):
                                    extracted['lightmap'] = resolved
                                    extracted['n'] = resolved
                                else:
                                    if map_key not in extracted:
                                        extracted[map_key] = resolved

            if not extracted:
                # If Name is empty in JSON (Unity dump), infer from active slots and JSON name
                is_mat_eyeglass = 'eyeglass' in mat_key or 'glasses' in mat_key
                is_mat_face = not is_mat_eyeglass and any(k in mat_key for k in ['face', 'eye', 'head', 'cara', 'eyebrow', 'brow'])
                for slot_name, map_key in slot_mappings.items():
                    slot_data = tex_envs.get(slot_name, {})
                    if isinstance(slot_data, dict):
                        tex_obj = slot_data.get("m_Texture", {})
                        if isinstance(tex_obj, dict) and not tex_obj.get("IsNull", True):
                            if is_mat_face and slot_name in ['_LightTex', '_FaceLightMap', '_BumpMap']:
                                matched_tex = self._find_best_face_lightmap(mat_key, [], image_files)
                                if matched_tex:
                                    extracted['lightmap'] = matched_tex
                                    extracted['n'] = matched_tex
                            elif is_mat_face and map_key == 'd':
                                matched_tex = self._find_best_face_diffuse(mat_key, [], image_files)
                                if matched_tex:
                                    extracted['d'] = matched_tex
                            else:
                                matched_tex = self._find_best_texture(mat_key, [], map_key, image_files)
                                if matched_tex:
                                    extracted[map_key] = matched_tex
                                
            mat_map[mat_key] = extracted
        return mat_map, tex_dir

    def _find_json_textures_for_material(self, mat_name, json_map):
        if not json_map:
            return None
        import re
        m_raw = re.sub(r'\.\d+$', '', mat_name.strip())
        m_clean = re.sub(r'^(zzz|kythera\'s|kythera|shader)\s*', '', m_raw, flags=re.IGNORECASE).strip(" _-").lower()
        clean_key = lambda k: re.sub(r'\.\d+$', '', k.lower().replace("mat_", "").replace("_ui", "")).strip(" _-")

        # 1. Exact match
        for j_key, tex_dict in json_map.items():
            if j_key.lower() == m_clean or clean_key(j_key) == clean_key(m_clean):
                return tex_dict

        # 2. Category & Index Match
        m_tokens = set(re.split(r'[^a-zA-Z0-9]+', clean_key(m_clean))) - {'', 'mat', 'ui'}
        is_weapon = any(k in m_clean for k in ['weapon', 'wpn', 'equip', 'sword', 'gun', 'blade', 'spear', 'prop', 'arma', 'katana'])
        is_face = self._has_zzz_face_keyword(m_clean)
        is_hair = any(k in m_clean for k in ['hair', 'pelo', 'cabello', 'bang', 'ponytail', 'twintail', 'ahoge'])
        is_body3 = (any(k in m_clean for k in ['body_3', 'body3', 'body 3', 'map3', 'map_3', 'leg', 'shoe', 'boot', 'foot', 'sock', 'stocking', 'thigh', 'tail', 'cola']) or '3' in m_tokens) and not is_weapon
        is_body2 = ((any(k in m_clean for k in ['body_2', 'body2', 'body 2', 'map2', 'map_2', 'wing', 'ala', 'feather', 'dress', 'cape', 'cloak', 'coat', 'jacket', 'acc', 'deco', 'extra', 'outer']) or '2' in m_tokens) and not (is_body3 or is_weapon))
        is_body1 = ((any(k in m_clean for k in ['body_1', 'body1', 'body 1', 'map1']) or '1' in m_tokens) and not (is_body2 or is_body3 or is_weapon))

        best_key = None
        best_score = -999999

        for j_key, tex_dict in json_map.items():
            j_clean = clean_key(j_key)
            j_tokens = set(re.split(r'[^a-zA-Z0-9]+', j_clean)) - {'', 'mat', 'ui'}
            score = 0

            j_is_weapon = any(k in j_clean for k in ['weapon', 'wpn', 'equip', 'sword', 'gun', 'blade', 'spear', 'prop', 'arma', 'katana'])
            j_is_face = self._has_zzz_face_keyword(j_clean)
            j_is_hair = any(k in j_clean for k in ['hair', 'pelo', 'cabello', 'bang', 'ponytail', 'twintail', 'ahoge'])
            j_is_body3 = any(k in j_clean for k in ['body_3', 'body3', 'body 3', 'map3', 'map_3']) or '3' in j_tokens
            j_is_body2 = (any(k in j_clean for k in ['body_2', 'body2', 'body 2', 'map2', 'map_2']) or '2' in j_tokens) and not j_is_body3
            j_is_body1 = (any(k in j_clean for k in ['body_1', 'body1', 'body 1', 'map1']) or '1' in j_tokens) and not (j_is_body2 or j_is_body3)

            if is_weapon:
                if j_is_weapon: score += 500
                else: score -= 500
            elif is_face:
                if j_is_face: score += 500
                else: score -= 500
            elif is_hair:
                if j_is_hair: score += 300
                elif j_is_body2: score += 100
                else: score -= 200
            elif is_body3:
                if j_is_body3: score += 400
                elif j_is_body2: score += 250
                elif j_is_body1: score += 50
                else: score -= 200
            elif is_body2:
                if j_is_body2: score += 400
                elif j_is_hair: score += 100
                else: score -= 200
            elif is_body1:
                if j_is_body1: score += 400
                else: score -= 200

            matched = len(m_tokens.intersection(j_tokens))
            extra_in_j = len(j_tokens - m_tokens)
            extra_in_m = len(m_tokens - j_tokens)
            score += matched * 60 - extra_in_j * 40 - extra_in_m * 20

            if score > best_score:
                best_score = score
                best_key = j_key

        if best_key and best_score > 0:
            return json_map[best_key]
        return None

    def _resolve_material_textures(self, mat, mesh_names, json_map, image_files, tex_folder, folder, main_prefix):
        """
        Resolves textures according to user specified hierarchy:
        1. Base material texture from FBX import (_original_fbx_texture or existing image nodes)
        2. Materials/*.json definitions
        3. Token-based heuristic matching
        """
        import re, os
        resolved = {}
        matname = mat.name.lower()
        is_eyeglass = "eyeglass" in matname or "glasses" in matname or any("eyeglass" in m or "glasses" in m for m in mesh_names)
        is_face = not is_eyeglass and (
            self._has_zzz_face_keyword(matname, ('眉', 'eyelash', 'highlight')) or
            any(any(k in m for k in ["face", "eyebrow", "brow", "eye"]) for m in mesh_names)
        )

        # Helper to find file by stem in image_files
        def find_file_by_stem(stem_to_find, target_type='d'):
            if not stem_to_find:
                return None
            s_low = stem_to_find.lower().strip()
            for f in image_files:
                if os.path.splitext(f)[0].lower() == s_low:
                    if target_type == 'd' and any(k in f.lower() for k in ['lightmap', 'ligthmap', '_m.', '_m_', '_n.', '_n_', '_a.', '_a_']):
                        continue
                    return f
            for f in image_files:
                f_stem = os.path.splitext(f)[0].lower()
                if f_stem == f"{s_low}_{target_type}":
                    if target_type == 'd' and any(k in f.lower() for k in ['lightmap', 'ligthmap']):
                        continue
                    return f
            for f in image_files:
                f_stem = os.path.splitext(f)[0].lower()
                # A prefix match must not bind the diffuse to the normal,
                # mask or attribute input (e.g. an FBX *_D_rgb export).
                if not re.search(rf'_{re.escape(target_type)}(?:_rgb)?$', f_stem):
                    continue
                if target_type == 'd' and any(k in f.lower() for k in ['lightmap', 'ligthmap', '_m.', '_m_', '_n.', '_n_', '_a.', '_a_']):
                    continue
                if f_stem.startswith(s_low) or s_low.startswith(f_stem):
                    return f
            return None

        # 1. First priority: Base material texture from FBX import
        base_tex_name = mat.get("_original_fbx_texture")
        if not base_tex_name:
            orig_mat_name = mat.get("_original_material_name")
            if orig_mat_name:
                orig_m = bpy.data.materials.get(orig_mat_name)
                if orig_m and orig_m.node_tree:
                    for n in orig_m.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image and n.image.name:
                            i_name_low = n.image.name.lower()
                            if not any(ign in i_name_low for ign in ["female_face_lightmap", "lightmap", "ramp", "white_", "mask"]):
                                base_tex_name = n.image.name
                                break

        if base_tex_name and not any(ign in base_tex_name.lower() for ign in ["female_face_lightmap", "lightmap", "ramp", "white_", "mask"]):
            clean_base = os.path.splitext(re.sub(r'\.\d{3}$', '', base_tex_name))[0]
            stem = re.sub(r'(_d(?:_rgb)?|_diffuse|_basecolor|_color|_albedo)$', '', clean_base, flags=re.IGNORECASE)
            for t in ['d', 'm', 'n', 'a']:
                f_match = find_file_by_stem(f"{stem}_{t}", target_type=t)
                if f_match and not (t == 'd' and any(k in f_match.lower() for k in ['lightmap', 'ligthmap'])):
                    resolved[t] = f_match

            if is_face:
                lm = self._find_best_face_lightmap(matname, mesh_names, image_files, main_prefix)
                if lm:
                    resolved['lightmap'] = lm
                    resolved['n'] = lm

        # 2. Second priority: JSON material definitions
        orig_mat_name = mat.get("_original_material_name") or mat.name
        json_textures = self._find_json_textures_for_material(orig_mat_name, json_map)
        if json_textures is None and orig_mat_name != mat.name:
            json_textures = self._find_json_textures_for_material(mat.name, json_map)

        if json_textures:
            for k, val in json_textures.items():
                if k not in resolved or not resolved[k]:
                    if k == 'd' and any(ign in val.lower() for ign in ['lightmap', 'ligthmap']):
                        resolved['lightmap'] = val
                        resolved['n'] = val
                    else:
                        resolved[k] = val
                elif k in ['matcap', 'matcap2', 'matcap3', 'matcap4', 'matcap5']:
                    resolved[k] = val

        # 3. Third priority: Heuristic fallback
        if is_face:
            if 'd' not in resolved or not resolved['d'] or any(k in resolved['d'].lower() for k in ['lightmap', 'ligthmap']):
                resolved['d'] = self._find_best_face_diffuse(matname, mesh_names, image_files, main_prefix)
            if 'lightmap' not in resolved or not resolved['lightmap']:
                resolved['lightmap'] = self._find_best_face_lightmap(matname, mesh_names, image_files, main_prefix)
                resolved['n'] = resolved['lightmap']
        else:
            if 'd' not in resolved or not resolved['d']:
                resolved['d'] = self._find_best_texture(matname, mesh_names, "d", image_files, main_prefix)
            if 'm' not in resolved or not resolved['m']:
                resolved['m'] = self._find_best_texture(matname, mesh_names, "m", image_files, main_prefix)
            if 'a' not in resolved or not resolved['a']:
                resolved['a'] = self._find_best_texture(matname, mesh_names, "a", image_files, main_prefix)
            if 'n' not in resolved or not resolved['n']:
                resolved['n'] = self._find_best_texture(matname, mesh_names, "n", image_files, main_prefix)

        # Highlight geometry samples the face atlas. The eye JSON can resolve
        # Eye_E (a uniform emission texture) through the shared face mesh;
        # using it here erases Belle's shaped highlights.
        if 'highlight' in matname:
            face_atlas = self._find_best_face_diffuse(matname, mesh_names, image_files, main_prefix)
            if face_atlas:
                resolved['d'] = face_atlas

        return resolved

    def import_textures_from_folder(self, folder):
        json_map, tex_folder = self._build_zzz_json_texture_map(folder)
        if not tex_folder:
            tex_folder = folder

        texture_paths, _ = scan_directory_for_textures(folder)
        files = [os.path.basename(path) for path in texture_paths.values()]

        def texture_path(filename):
            return texture_paths.get(filename.casefold(), os.path.join(tex_folder, filename))
        
        # Try to find a character name prefix to filter the files (prevents importing other characters' textures if in same folder)
        main_prefix = ""
        armatures = [ob for ob in bpy.data.objects if ob.type == 'ARMATURE']
        if armatures:
            active_arm = bpy.context.view_layer.objects.active
            arm_obj = active_arm if (active_arm and active_arm.type == 'ARMATURE') else armatures[0]
            char_prefix = arm_obj.name.split(".")[0]
            
            # Clean up common suffixes/prefixes
            for affix in ["_Armature", "_armature", "_Rig", "_rig", "avatar_zzz_", "avatar_"]:
                if char_prefix.endswith(affix):
                    char_prefix = char_prefix[:-len(affix)]
                if char_prefix.startswith(affix):
                    char_prefix = char_prefix[len(affix):]
            
            # Use the main name prefix (e.g. "Zhenzhen" from "Zhenzhen_Dawnlight")
            main_prefix = char_prefix.split("_")[0]

        filtered_files = []
        if main_prefix:
            for filename in files:
                if main_prefix.lower() in filename.lower():
                    filtered_files.append(filename)
        
        if not filtered_files:
            filtered_files = files
        
        find_best_texture = self._find_best_texture
        find_best_face_lightmap = self._find_best_face_lightmap

        def connect_tex_to_socket(mat, group_node, socket_id, socket_names, file_name, is_color=False, y_offset=0):
            if not file_name:
                return None
            img_path = texture_path(file_name)
            if not os.path.isfile(img_path):
                img_path = os.path.join(folder, file_name)
            if not os.path.isfile(img_path):
                return None

            img = load_or_get_image(img_path, file_name)
            if not img:
                return None
            img.colorspace_settings.name = 'sRGB' if is_color else 'Non-Color'
            img.alpha_mode = 'CHANNEL_PACKED'

            nodes = mat.node_tree.nodes
            links = mat.node_tree.links

            if isinstance(socket_names, str):
                socket_names = [socket_names]

            target_socket = None
            for sname in socket_names:
                for inp in group_node.inputs:
                    if inp.name.lower().strip() == sname.lower().strip():
                        target_socket = inp
                        break
                if target_socket:
                    break

            if not target_socket:
                for sname in socket_names:
                    s_words = set(sname.lower().replace("_", " ").split())
                    for inp in group_node.inputs:
                        inp_words = set(inp.name.lower().replace("_", " ").split())
                        if s_words == inp_words:
                            target_socket = inp
                            break
                    if target_socket:
                        break

            if not target_socket:
                return None

            node_tag = f"Texture_{socket_id}"
            tex_node = None
            for link in list(links):
                if link.to_socket == target_socket:
                    if link.from_node.type == 'TEX_IMAGE' and (link.from_node.name == node_tag or (link.from_node.name.startswith(f"Texture_{socket_id}") and not any(other in link.from_node.name for other in ["_D", "_M", "_A", "_N"] if other != f"_{socket_id}"))):
                        tex_node = link.from_node
                    else:
                        links.remove(link)

            if not tex_node:
                tex_node = nodes.get(node_tag)

            if not tex_node:
                tex_node = nodes.new('ShaderNodeTexImage')
                tex_node.name = node_tag
                tex_node.label = f"Texture {socket_id}"
                tex_node.location = (group_node.location.x - 360, group_node.location.y + y_offset)

            tex_node.image = img

            if not any(link.to_socket == target_socket and link.from_node == tex_node for link in links):
                links.new(tex_node.outputs['Color'], target_socket)

            return tex_node

        def disconnect_tex_socket(mat, group_node, socket_id, socket_names):
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            if isinstance(socket_names, str):
                socket_names = [socket_names]
            for sname in socket_names:
                for inp in group_node.inputs:
                    if inp.name.lower().strip() == sname.lower().strip():
                        for link in list(links):
                            if link.to_socket == inp:
                                links.remove(link)
            node_tag = f"Texture_{socket_id}"
            tex_node = nodes.get(node_tag)
            if tex_node:
                tex_node.image = None
                for link in list(links):
                    if link.from_node == tex_node:
                        links.remove(link)

        for mat in iter_scoped_materials():
            if not mat.node_tree:
                continue

            matname = mat.name.lower()
            if "hairshadow" in matname:
                continue

            is_zzz_mat = mat.name.startswith("ZZZ") or mat.name.startswith("Kythera") or \
                any(n.type == 'GROUP' and n.node_tree and ('kythera' in n.node_tree.name.lower() or 'zzz' in n.node_tree.name.lower()) for n in mat.node_tree.nodes)
            if not is_zzz_mat:
                continue

            # Find the primary shader group node
            shader_group_node = None
            for node in mat.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree:
                    nt_low = node.node_tree.name.lower()
                    if "kythera" in nt_low or "face shader" in nt_low or "shader t" in nt_low or "shader + t" in nt_low or "shader" in nt_low or "zzz" in nt_low:
                        shader_group_node = node
                        break

            if not shader_group_node:
                for node in mat.node_tree.nodes:
                    if node.type == 'GROUP' and node.node_tree:
                        shader_group_node = node
                        break

            # Kythera's highlight material uses plain nodes, with no shader group.
            if not shader_group_node and not ('highlight' in matname and mat.node_tree.nodes.get('Face_D')):
                continue

            # Combine material name and any mesh names using this material for complete context
            mesh_names = [obj.name.lower() for obj in bpy.data.objects if obj.type == 'MESH' and any(s.material == mat for s in obj.material_slots)]
            combined_names = matname + " " + " ".join(mesh_names)
            is_alice_pingmu = "alice" in combined_names and "pingmu" in combined_names

            # Resolve textures via FBX base -> JSON -> Heuristic
            res_textures = self._resolve_material_textures(mat, mesh_names, json_map, filtered_files, tex_folder, folder, main_prefix)

            # The bundled highlight material has its own atlas image node in
            # both shader variants; its utility groups are not a body shader.
            highlight_node = mat.node_tree.nodes.get('Face_D') if 'highlight' in matname else None
            if highlight_node and highlight_node.type == 'TEX_IMAGE' and res_textures.get('d'):
                atlas = res_textures['d']
                path = texture_path(atlas)
                if not os.path.isfile(path):
                    path = os.path.join(folder, atlas)
                if os.path.isfile(path):
                    image = load_or_get_image(path, atlas)
                    if image:
                        image.colorspace_settings.name = 'sRGB'
                        image.alpha_mode = 'CHANNEL_PACKED'
                        highlight_node.image = image
                        continue

            # Check if this is a Kythera shader material
            kythera_group_node = None
            for node in mat.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree:
                    nt_low = node.node_tree.name.lower()
                    if "kythera" in nt_low:
                        kythera_group_node = node
                        break

            if kythera_group_node:
                # --- KYTHERA SHADER TEXTURE CONNECTION ---
                if is_alice_pingmu:
                    belt_path = get_belt_texture_path()
                    if belt_path and os.path.isfile(belt_path):
                        belt_img = load_or_get_image(belt_path)
                        if belt_img:
                            belt_img.colorspace_settings.name = 'sRGB'
                            belt_img.alpha_mode = 'CHANNEL_PACKED'
                        
                        target_socket = None
                        for inp in kythera_group_node.inputs:
                            if inp.name.lower().strip() in ["_d map", "_d", "diffuse", "diffuse texture"]:
                                target_socket = inp
                                break
                        if target_socket and belt_img:
                            tex_node = mat.node_tree.nodes.get("Texture_D")
                            if not tex_node:
                                tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                tex_node.name = "Texture_D"
                                tex_node.label = "Texture D"
                                tex_node.location = (kythera_group_node.location.x - 360, kythera_group_node.location.y)
                            tex_node.image = belt_img
                            if not any(l.to_socket == target_socket and l.from_node == tex_node for l in mat.node_tree.links):
                                mat.node_tree.links.new(tex_node.outputs['Color'], target_socket)

                        # Leave M, A, N empty / disconnected
                        for other_tag in ["Texture_M", "Texture_A", "Texture_N", "Texture_Lightmap"]:
                            old_n = mat.node_tree.nodes.get(other_tag)
                            if old_n:
                                for l in list(mat.node_tree.links):
                                    if l.from_node == old_n:
                                        mat.node_tree.links.remove(l)
                    continue

                is_eyeglass = "eyeglass" in combined_names or "glasses" in combined_names
                is_face = (not is_eyeglass and self._has_zzz_face_keyword(combined_names, ('眉', 'eyelash', 'highlight'))) or \
                    (kythera_group_node.node_tree and "face" in kythera_group_node.node_tree.name.lower())

                if is_face:
                    face_d = res_textures.get('d')
                    if not face_d or any(k in face_d.lower() for k in ['lightmap', 'ligthmap']):
                        face_d = self._find_best_face_diffuse(combined_names, mesh_names, filtered_files, main_prefix)

                    face_lm = res_textures.get('lightmap') or res_textures.get('n')
                    if not face_lm:
                        face_lm = self._find_best_face_lightmap(combined_names, mesh_names, filtered_files, main_prefix)

                    # 1. Face D -> _D Map / Diffuse Texture (sRGB)
                    if face_d:
                        connect_tex_to_socket(mat, kythera_group_node, "Face_D", ["_D Map", "_D", "Diffuse Texture", "Diffuse"], face_d, is_color=True, y_offset=0)
                    else:
                        disconnect_tex_socket(mat, kythera_group_node, "Face_D", ["_D Map", "_D", "Diffuse Texture", "Diffuse"])

                    # 2. Face Lightmap -> Light Map (Non-Color)
                    if face_lm:
                        lm_node = None
                        for node in mat.node_tree.nodes:
                            if node.type == 'TEX_IMAGE':
                                if (node.image and "lightmap" in node.image.name.lower()) or "lightmap" in node.name.lower() or "lightmap" in node.label.lower():
                                    lm_node = node
                                    break
                        if lm_node:
                            img_path = texture_path(face_lm)
                            if os.path.isfile(img_path):
                                img = load_or_get_image(img_path, face_lm)
                                if img:
                                    img.colorspace_settings.name = 'Non-Color'
                                    img.alpha_mode = 'CHANNEL_PACKED'
                                    lm_node.image = img
                        else:
                            connect_tex_to_socket(mat, kythera_group_node, "Face_Lightmap", ["Light Map", "LightMap", "_Lightmap"], face_lm, is_color=False, y_offset=-280)

                else:
                    # Body, Hair, Weapon, Dress, Wings, Stickers, Acc, Jiao, etc. (Kythera's ZZZ Shader)
                    tex_d = res_textures.get('d')
                    tex_m = res_textures.get('m')
                    tex_a = res_textures.get('a')
                    tex_n = res_textures.get('n')

                    # 1. Texture D -> _D Map / Diffuse (sRGB)
                    if tex_d:
                        connect_tex_to_socket(mat, kythera_group_node, "D", ["_D Map", "_D", "Diffuse", "Diffuse Texture"], tex_d, is_color=True, y_offset=0)
                    else:
                        disconnect_tex_socket(mat, kythera_group_node, "D", ["_D Map", "_D", "Diffuse", "Diffuse Texture"])

                    # 2. Texture M -> _M Map / Metallic (Non-Color)
                    if tex_m:
                        connect_tex_to_socket(mat, kythera_group_node, "M", ["_M Map", "_M", "Metallic"], tex_m, is_color=False, y_offset=-260)
                    else:
                        disconnect_tex_socket(mat, kythera_group_node, "M", ["_M Map", "_M", "Metallic"])

                    # 3. Texture A -> _A Map / Ambient (Non-Color)
                    if tex_a:
                        connect_tex_to_socket(mat, kythera_group_node, "A", ["_A Map", "_A", "Ambient"], tex_a, is_color=False, y_offset=-520)
                    else:
                        disconnect_tex_socket(mat, kythera_group_node, "A", ["_A Map", "_A", "Ambient"])

                    # 4. Texture N -> _N Map / Normal (Non-Color)
                    if tex_n:
                        connect_tex_to_socket(mat, kythera_group_node, "N", ["_N Map", "_N", "Normal"], tex_n, is_color=False, y_offset=-780)
                    else:
                        disconnect_tex_socket(mat, kythera_group_node, "N", ["_N Map", "_N", "Normal"])

            else:
                # --- LEGACY SHADER TEXTURE CONNECTION ---
                if is_alice_pingmu:
                    belt_path = get_belt_texture_path()
                    if belt_path and os.path.isfile(belt_path):
                        belt_img = load_or_get_image(belt_path)
                        if belt_img:
                            belt_img.colorspace_settings.name = 'sRGB'
                            belt_img.alpha_mode = 'CHANNEL_PACKED'

                        gmp_node = None
                        for node in mat.node_tree.nodes:
                            if "global material properties" in node.name.lower() or (node.type == 'GROUP' and node.node_tree and "global material properties" in node.node_tree.name.lower()):
                                gmp_node = node
                                break

                        if gmp_node and belt_img:
                            target_socket = None
                            for inp in gmp_node.inputs:
                                if "plug shader output" in inp.name.lower():
                                    target_socket = inp
                                    break

                            if target_socket:
                                # Remove any previous links into Plug Shader Output
                                for l in list(mat.node_tree.links):
                                    if l.to_socket == target_socket:
                                        mat.node_tree.links.remove(l)

                                # Create or reuse image texture node for Belt.png
                                tex_node = mat.node_tree.nodes.get("Texture_Belt") or mat.node_tree.nodes.get("Face_D") or mat.node_tree.nodes.get("Texture_D")
                                if not tex_node:
                                    tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                    tex_node.name = "Texture_Belt"
                                    tex_node.label = "Belt Texture"
                                tex_node.image = belt_img
                                tex_node.location = (gmp_node.location.x - 320, gmp_node.location.y - 100)
                                mat.node_tree.links.new(tex_node.outputs['Color'], target_socket)
                    continue

                is_eyeglass = "eyeglass" in combined_names or "glasses" in combined_names
                is_face = not is_eyeglass and self._has_zzz_face_keyword(combined_names, ('眉', 'eyelash', 'highlight'))

                if is_face:
                    face_d = res_textures.get('d')
                    if not face_d or any(k in face_d.lower() for k in ['lightmap', 'ligthmap']):
                        face_d = self._find_best_face_diffuse(combined_names, mesh_names, filtered_files, main_prefix)

                    if face_d:
                        img_path = texture_path(face_d)
                        if os.path.isfile(img_path):
                            img = load_or_get_image(img_path, face_d)
                            if img:
                                img.colorspace_settings.name = 'sRGB'
                                img.alpha_mode = 'CHANNEL_PACKED'
                                for node in mat.node_tree.nodes:
                                    if node.type == 'TEX_IMAGE':
                                        n_low = node.name.lower()
                                        if any(k in n_low for k in ["face_d", "texture_d", "_d", "diffuse"]):
                                            node.image = img
                                        elif not node.image and "lightmap" not in n_low and "shadow" not in n_low:
                                            node.image = img

                    face_lm = res_textures.get('lightmap') or res_textures.get('n')
                    if not face_lm:
                        face_lm = self._find_best_face_lightmap(combined_names, mesh_names, filtered_files, main_prefix)

                    if face_lm:
                        img_path = texture_path(face_lm)
                        if os.path.isfile(img_path):
                            img_lm = load_or_get_image(img_path, face_lm)
                            if img_lm:
                                img_lm.colorspace_settings.name = 'Non-Color'
                                img_lm.alpha_mode = 'CHANNEL_PACKED'
                                for node in mat.node_tree.nodes:
                                    if node.type == 'TEX_IMAGE' and "lightmap" in node.name.lower():
                                        node.image = img_lm
                                    elif node.type == 'GROUP' and node.node_tree and 'face lightmap' in node.node_tree.name.lower():
                                        self._set_face_lightmap_group(node.node_tree, img_lm)

                for node in mat.node_tree.nodes:
                    if node.type == 'TEX_IMAGE':
                        node_name_lower = node.name.lower()
                        if node.image and (is_face and any(k in node_name_lower for k in ["face_d", "texture_d", "lightmap"])):
                            continue
                        
                        suffix = None
                        for s in ["d", "m", "a", "n"]:
                            if node_name_lower.endswith(f"_{s}") or node_name_lower.endswith(s) or f"_{s}_" in node_name_lower or f"_{s}." in node_name_lower or f"texture_{s}" in node_name_lower:
                                suffix = s
                                break
                        if not suffix:
                            if any(k in node_name_lower for k in ["face_d", "diffuse", "base_color", "color"]):
                                suffix = "d"
                            elif any(k in node_name_lower for k in ["metallic", "metal"]):
                                suffix = "m"
                            elif any(k in node_name_lower for k in ["ambient", "ao"]):
                                suffix = "a"
                            elif any(k in node_name_lower for k in ["normal", "nor"]):
                                suffix = "n"
                            elif "lightmap" in node_name_lower:
                                suffix = "lightmap"

                        if suffix == "lightmap":
                            best_tex = res_textures.get('lightmap') or res_textures.get('n')
                        elif suffix:
                            best_tex = res_textures.get(suffix)
                        else:
                            best_tex = None

                        if best_tex:
                            img_path = texture_path(best_tex)
                            if os.path.isfile(img_path):
                                img = load_or_get_image(img_path, best_tex)
                                if img:
                                    img.colorspace_settings.name = 'sRGB' if suffix == 'd' else 'Non-Color'
                                    img.alpha_mode = 'CHANNEL_PACKED'
                                    node.image = img

                    elif node.type == 'GROUP' and node.node_tree and 'face lightmap' in node.node_tree.name.lower():
                        face_lm = res_textures.get('lightmap') or res_textures.get('n')
                        face_objects = [obj for obj in bpy.data.objects if obj.type == 'MESH'
                                        and any(slot.material == mat for slot in obj.material_slots)]
                        self._set_face_lightmap_group(node.node_tree, face_objects=face_objects)
                        if face_lm:
                            img_path = texture_path(face_lm)
                            if os.path.isfile(img_path):
                                img = load_or_get_image(img_path, face_lm)
                                if img:
                                    img.colorspace_settings.name = 'Non-Color'
                                    img.alpha_mode = 'CHANNEL_PACKED'
                                    self._set_face_lightmap_group(node.node_tree, img)

            # If this is a Hair material and no hair texture was found,
            # remove its material slot (Slot 2+) from mesh objects so the hair inherits Slot 1 (only for ZZZ)
            if self.blender_operator.game_type == GameType.ZENLESS_ZONE_ZERO.name and "hair" in matname:
                has_hair_texture = any(node.type == 'TEX_IMAGE' and node.image for node in mat.node_tree.nodes)
                if not has_hair_texture:
                    for obj in bpy.data.objects:
                        if obj.type == 'MESH' and obj.data and hasattr(obj.data, "materials") and hasattr(obj.data, "polygons"):
                            for i in range(len(obj.data.materials) - 1, 0, -1):
                                if obj.data.materials[i] == mat:
                                    for p in obj.data.polygons:
                                        if p.material_index == i:
                                            p.material_index = 0
                                    obj.data.materials.pop(index=i)

        # Ensure all weapon mesh objects/slots are assigned a valid weapon material (Weapon 1)
        weapon_mats = [m for m in (iter_scoped_materials() + iter_template_materials()) if (m.name.startswith("ZZZ") or m.name.startswith("Kythera")) and "weapon" in m.name.lower()]
        main_weapon_mat = weapon_mats[0] if weapon_mats else None

        for obj in bpy.data.objects:
            if obj.type == 'MESH':
                o_lower = obj.name.lower()
                is_weapon_obj = any(k in o_lower for k in ["weapon", "wpn", "equip", "sword", "blade", "spear", "lance", "gun", "prop"])
                
                for slot in obj.material_slots:
                    if is_weapon_obj and (not slot.material or not slot.material.node_tree):
                        if main_weapon_mat:
                            slot.material = main_weapon_mat
                    elif slot.material and "weapon" in slot.material.name.lower():
                        nodes = slot.material.node_tree.nodes if slot.material.node_tree else []
                        has_tex = any(n.type == 'TEX_IMAGE' and n.image for n in nodes)
                        if not has_tex and main_weapon_mat and slot.material != main_weapon_mat:
                            slot.material = main_weapon_mat

        # Sync textures from main ZZZ materials to ZZZ Outline materials if any
        sync_zzz_outline_textures(folder=folder, filtered_files=filtered_files, main_prefix=main_prefix)


def get_belt_texture_path():
    current_dir = os.path.dirname(os.path.realpath(__file__))
    candidates = [
        os.path.normpath(os.path.join(current_dir, "..", "shaders", "zzz", "Belt.png")),
        os.path.normpath(os.path.join(current_dir, "shaders", "zzz", "Belt.png")),
        os.path.normpath(os.path.join(os.path.dirname(current_dir), "shaders", "zzz", "Belt.png")),
        os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(current_dir)), "shaders", "zzz", "Belt.png")),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return ""


def sync_zzz_outline_textures(folder=None, filtered_files=None, main_prefix=None):
    if not folder:
        from setup_wizard.import_order import get_cache, CHARACTER_MODEL_FOLDER_FILE_PATH
        cache_enabled = bpy.context.window_manager.cache_enabled if hasattr(bpy.context, 'window_manager') and hasattr(bpy.context.window_manager, 'cache_enabled') else True
        folder = get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH)

    if folder and not filtered_files:
        try:
            filtered_files = [os.path.basename(path) for path in scan_directory_for_textures(folder)[0].values()]
        except Exception:
            filtered_files = []

    outline_materials = [m for m in iter_scoped_materials() if "outlines" in m.name.lower() or m.name.endswith("Outlines") or "outline" in m.name.lower()]
    main_materials = [m for m in iter_scoped_materials() if (m.name.startswith("ZZZ") or m.name.startswith("Kythera")) and m.node_tree and "outline" not in m.name.lower()]

    for outline_mat in outline_materials:
        if not outline_mat.node_tree:
            continue
        
        outline_lower = outline_mat.name.lower()
        matched_main_mat = None

        if "hair" in outline_lower:
            cand = [m for m in main_materials if "hair" in m.name.lower()]
            if cand: matched_main_mat = cand[0]
        elif "face" in outline_lower:
            cand = [m for m in main_materials if "face" in m.name.lower()]
            if cand: matched_main_mat = cand[0]
        elif any(k in outline_lower for k in ["body 2", "body2", "body_2", "dress"]):
            cand = [m for m in main_materials if any(k in m.name.lower() for k in ["body 2", "body2", "body_2", "map2"])]
            if cand: matched_main_mat = cand[0]
        elif any(k in outline_lower for k in ["body 3", "body3", "body_3", "leg"]):
            cand = [m for m in main_materials if any(k in m.name.lower() for k in ["body 3", "body3", "body_3", "map3", "leg"])]
            if cand: matched_main_mat = cand[0]
        elif "body" in outline_lower:
            cand = [m for m in main_materials if any(k in m.name.lower() for k in ["body_1", "body1", "body 1"]) or ("body" in m.name.lower() and "2" not in m.name.lower() and "3" not in m.name.lower())]
            if cand: matched_main_mat = cand[0]
        elif "weapon" in outline_lower:
            cand = [m for m in main_materials if "weapon" in m.name.lower()]
            if cand: matched_main_mat = cand[0]

        if not matched_main_mat:
            out_words = [w for w in outline_lower.replace("zzz", "").replace("outlines", "").replace("outline", "").split("_") if w]
            best_match = None
            best_score = 0
            for m in main_materials:
                m_words = [w for w in m.name.lower().replace("zzz shader", "").replace("zzz", "").replace("kythera's", "").split("_") if w]
                score = sum(1 for w in out_words if w in m_words)
                if score > best_score:
                    best_score = score
                    best_match = m
            matched_main_mat = best_match

        # 1. Sync from matched main material
        if matched_main_mat and matched_main_mat.node_tree:
            main_images = {}
            for node in matched_main_mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image:
                    suffix = node.name.rsplit("_", 1)[-1].upper() if "_" in node.name else node.name.upper()
                    main_images[suffix] = node.image
                    main_images[node.name] = node.image
                    if "face_d" in node.name.lower() or suffix == "D":
                        main_images["FACE_D"] = node.image
                        main_images["D"] = node.image
                    if "lightmap" in node.name.lower():
                        main_images["LIGHTMAP"] = node.image

            for node in outline_mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    suf = node.name.rsplit("_", 1)[-1].upper() if "_" in node.name else node.name.upper()
                    if suf in main_images:
                        node.image = main_images[suf]
                    elif node.name in main_images:
                        node.image = main_images[node.name]
                    elif "lightmap" in node.name.lower() and "LIGHTMAP" in main_images:
                        node.image = main_images["LIGHTMAP"]
                    elif (suf == "D" or "d" in node.name.lower()) and "D" in main_images:
                        node.image = main_images["D"]

        # 2. Direct folder assignment if still unassigned and folder files are available
        if folder and filtered_files:
            import re
            def clean_tok(text):
                text = re.sub(r'zzz|kythera\'s|kythera|shader|mat|mat_|mesh|object|\+ t', '', text, flags=re.IGNORECASE)
                return set([t.lower() for t in re.split(r'[^a-zA-Z0-9]+', text) if len(t) > 1 and not t.isdigit()])

            for node in outline_mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and not node.image:
                    n_low = node.name.lower()
                    if any(k in n_low for k in ["lightmap", "lm"]):
                        target_lm = None
                        if "face" in outline_lower:
                            cand_lm = [f for f in filtered_files if "lightmap" in f.lower() and any(k in f.lower() for k in ["face", "head"])]
                            if cand_lm: target_lm = cand_lm[0]
                        if not target_lm:
                            cand_lm = [f for f in filtered_files if "lightmap" in f.lower()]
                            if cand_lm: target_lm = cand_lm[0]
                        if target_lm:
                            img = load_or_get_image(os.path.join(folder, target_lm), target_lm)
                            if img:
                                img.colorspace_settings.name = 'Non-Color'
                                img.alpha_mode = 'CHANNEL_PACKED'
                                node.image = img
                    else:
                        # Diffuse / D image
                        cat_tag = "face" if "face" in outline_lower else ("hair" if "hair" in outline_lower else ("body_2" if "2" in outline_lower else "body"))
                        cand_d = [f for f in filtered_files if f.lower().rsplit(".", 1)[0].endswith("_d") and cat_tag in f.lower()]
                        if not cand_d and cat_tag == "body":
                            cand_d = [f for f in filtered_files if f.lower().rsplit(".", 1)[0].endswith("_d") and "body" in f.lower() and "2" not in f.lower() and "3" not in f.lower()]
                        if cand_d:
                            img = load_or_get_image(os.path.join(folder, cand_d[0]), cand_d[0])
                            if img:
                                img.colorspace_settings.name = 'sRGB'
                                img.alpha_mode = 'CHANNEL_PACKED'
                                node.image = img


def create_outline_image_copy(src_image, colorspace_name='Non-Color', suffix='_outline_lightmap'):
    if not src_image:
        return None
    if colorspace_name == 'Non-Color':
        copy_name = f"{src_image.name}{suffix}"
        existing = bpy.data.images.get(copy_name)
        if existing:
            return existing
        img_copy = src_image.copy()
        img_copy.name = copy_name
        img_copy.colorspace_settings.name = 'Non-Color'
        img_copy.alpha_mode = 'CHANNEL_PACKED'
        return img_copy
    else:
        if src_image.colorspace_settings.name != 'sRGB':
            src_image.colorspace_settings.name = 'sRGB'
        return src_image


def sync_genshin_outline_textures():
    """
    Scans all Genshin outline materials in iter_scoped_materials() and syncs their Diffuse & Lightmap texture nodes
    with loaded textures from corresponding main character materials.
    Creates a duplicate image datablock for lightmaps set to Non-Color so main character diffuse textures remain in sRGB.
    """
    outline_materials = [
        m for m in iter_scoped_materials() if m.use_nodes and 
        (('outlines' in m.name.lower() or m.name.endswith('Outlines')) and
         'night_soul' not in m.name.lower() and
         m.name != 'HoYoverse - Genshin Outlines')
    ]
    main_materials = [
        m for m in iter_scoped_materials() if m.use_nodes and
        ('HoYoverse' in m.name or 'miHoYo' in m.name) and
        not ('outlines' in m.name.lower() or m.name.endswith('Outlines'))
    ]

    def get_all_tex_image_nodes(node_tree):
        nodes = []
        if not node_tree:
            return nodes
        for n in node_tree.nodes:
            if n.type == 'TEX_IMAGE':
                nodes.append(n)
            elif n.type == 'GROUP' and n.node_tree:
                nodes.extend(get_all_tex_image_nodes(n.node_tree))
        return nodes

    for outline_mat in outline_materials:
        outline_lower = outline_mat.name.lower()

        # 1. Direct name matching by stripping ' Outlines' or ' outlines'
        direct_base_name = outline_mat.name.replace(' Outlines', '').replace(' outlines', '')
        matched_main_mat = bpy.data.materials.get(direct_base_name)

        # 2. Body part keyword matching if direct match fails
        if not matched_main_mat:
            body_parts = ['hair', 'body3', 'body2', 'body1', 'body', 'dress', 'skirt', 'helmet', 'gauntlet', 'leather', 'glass', 'skillobj']
            for part in body_parts:
                if part in outline_lower:
                    cand = [m for m in main_materials if part in m.name.lower()]
                    if cand:
                        matched_main_mat = cand[0]
                        break

        # 3. Fuzzy word matching score fallback
        if not matched_main_mat:
            out_words = [w for w in outline_lower.replace("hoyoverse", "").replace("mihoyo", "").replace("genshin", "").replace("outlines", "").split() if w]
            best_match = None
            best_score = 0
            for m in main_materials:
                m_words = [w for w in m.name.lower().replace("hoyoverse", "").replace("mihoyo", "").replace("genshin", "").split() if w]
                score = sum(1 for w in out_words if w in m_words)
                if score > best_score:
                    best_score = score
                    best_match = m
            matched_main_mat = best_match

        if not matched_main_mat or not matched_main_mat.use_nodes:
            continue

        # Extract active Diffuse and Lightmap images from matched_main_mat
        main_tex_nodes = get_all_tex_image_nodes(matched_main_mat.node_tree)
        main_images = [n.image for n in main_tex_nodes if n.image]

        diffuse_image = None
        lightmap_image = None

        for n in main_tex_nodes:
            if not n.image:
                continue
            nid = (n.name + " " + (n.label or "")).lower()
            if 'diffuse' in nid or 'color' in nid or 'main_diffuse' in nid or 'tex' in nid:
                if not diffuse_image and 'lightmap' not in nid:
                    diffuse_image = n.image
            elif 'lightmap' in nid or 'ligntmap' in nid:
                if not lightmap_image:
                    lightmap_image = n.image

        if not diffuse_image and main_images:
            diffuse_image = main_images[0]
        if not lightmap_image:
            lightmap_image = diffuse_image

        if not diffuse_image:
            part_name = outline_mat.name.split()[-2] if len(outline_mat.name.split()) >= 2 else ""
            if part_name:
                diffuse_image = next((img for img in bpy.data.images if part_name.lower() in img.name.lower() and 'diffuse' in img.name.lower()), None)
                lightmap_image = next((img for img in bpy.data.images if part_name.lower() in img.name.lower() and ('lightmap' in img.name.lower() or 'ligntmap' in img.name.lower())), None) or diffuse_image

        if not diffuse_image:
            continue

        # Assign images to outline_mat's TEX_IMAGE nodes
        outline_tex_nodes = get_all_tex_image_nodes(outline_mat.node_tree)
        for node in outline_tex_nodes:
            nid = (node.name + " " + (node.label or "")).lower()
            if 'diffuse' in nid or 'srgb' in nid or 'color' in nid or 'main_diffuse' in nid or 'image texture' in nid:
                if 'lightmap' not in nid:
                    node.image = create_outline_image_copy(diffuse_image, 'sRGB', '_outline_diffuse')
            if 'lightmap' in nid or 'non-color' in nid or 'ligntmap' in nid:
                if lightmap_image:
                    node.image = create_outline_image_copy(lightmap_image, 'Non-Color', '_outline_lightmap')


def find_nte_texture_for_material(mat_name, tex_type, image_files):
    name_lower = mat_name.lower()

    def matches_type(f):
        flow = f.lower()
        if tex_type == 'd':
            return any(k in flow for k in ['_d.', '_d_', '_d1', '_d2', '_diff', '_color', '_base', '_albedo'])
        elif tex_type == 'n':
            return any(k in flow for k in ['_n.', '_n_', '_n1', '_n2', '_norm', '_normal'])
        elif tex_type == 'm':
            return any(k in flow for k in ['_m.', '_m_', '_m1', '_m2', '_mask', '_lightmap'])
        elif tex_type == 'id':
            return any(k in flow for k in ['_id.', '_id_', '_id1', '_id2', '_idmap'])
        elif tex_type == 'r':
            return any(k in flow for k in ['_r.', '_r_', '_r1', '_r2', '_rim'])
        return True

    is_eye_mat = any(k in name_lower for k in ['eye', '目', 'iris', 'pupil', 'eyelash', 'eyebrow', '眉毛', '睫毛'])

    def is_eye_texture(f):
        flow = f.lower()
        return any(k in flow for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])

    if 'hair' in name_lower or 'pelo' in name_lower or '发' in name_lower:
        hair_num = None
        for p in re.split(r'[-_.\s]+', name_lower):
            if p.isdigit():
                hair_num = p
                break
        if not hair_num and ('02' in name_lower or '2' in name_lower or '后发' in name_lower):
            hair_num = '02'
        elif not hair_num:
            hair_num = '01'

        padded_num = hair_num.zfill(2)
        candidates = [f for f in image_files if 'hair' in f.lower() and matches_type(f) and (f'_{padded_num}_' in f.lower() or f'_{padded_num}.' in f.lower() or f'_{int(padded_num)}_' in f.lower() or f'_{int(padded_num)}.' in f.lower() or padded_num in f.lower())]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and matches_type(f)]
        if candidates:
            return candidates[0]

    material_noise_tokens = {'player', 'oneiroi', 'oneir', 'mint', 'skin', 'lod0', 'skeleton', 'nte', 'shader', 'mi', 'mat', 'chastener'}

    clean_mat = name_lower.split('.')[0] if '.' in name_lower and name_lower.split('.')[-1].isdigit() else name_lower
    raw_tokens = [p for p in re.split(r'[-_.\s]+', clean_mat) if p]
    tokens = [p for p in raw_tokens if p not in material_noise_tokens]

    def score_file(f):
        if not matches_type(f) or (not is_eye_mat and is_eye_texture(f)):
            return -1000
        
        f_lower = f.lower()
        f_clean = f_lower.rsplit('.', 1)[0]
        f_tokens = set(re.split(r'[-_.\s]+', f_clean))

        score = 0
        for t in tokens:
            if t.isdigit():
                t_num = str(int(t))
                t_pad = t.zfill(2)
                if t in f_tokens or t_num in f_tokens or t_pad in f_tokens or f'_{t}_' in f_lower or f'_{t_pad}_' in f_lower or f'_{t_num}_' in f_lower or f'_{t_pad}.' in f_lower or f'_{t}.' in f_lower:
                    score += 50
                elif any(f'_{num.zfill(2)}_' in f_lower or f'_{int(num)}_' in f_lower for num in ['01', '02', '03', '04', '05', '1', '2', '3', '4', '5'] if int(num) != int(t)):
                    score -= 30
            else:
                if len(t) >= 2:
                    if t in f_tokens:
                        score += 20
                    elif t in f_lower:
                        score += 10
        return score

    best_file = None
    best_score = 0
    for f in image_files:
        sc = score_file(f)
        if sc > best_score:
            best_score = sc
            best_file = f

    if best_file and best_score > 0:
        return best_file

    candidates = [f for f in image_files if matches_type(f) and (is_eye_mat or not is_eye_texture(f))]
    return candidates[0] if candidates else (image_files[0] if image_files else None)


class NevernessToEvernessTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        op = self.blender_operator
        cache_enabled = self.context.window_manager.cache_enabled

        fp = getattr(op, 'filepath', '') or getattr(op, 'import_path', '') or getattr(op, 'directory', '')
        folder = op.file_directory \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or get_cache(cache_enabled).get(NEVERNESS_TO_EVERNESS_ROOT_FOLDER_FILE_PATH) \
            or get_active_character_directory() \
            or self.context.scene.get("setup_wizard_imported_model_dir")

        if not folder and fp:
            folder = fp if os.path.isdir(fp) else os.path.dirname(fp)

        if not folder:
            for img in bpy.data.images:
                if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                    cand = os.path.dirname(bpy.path.abspath(img.filepath))
                    if os.path.isdir(cand):
                        folder = cand
                        set_active_character_directory(folder)
                        break

        has_textures = False
        if folder and os.path.isdir(folder):
            try:
                has_textures = bool(scan_directory_for_textures(folder)[0])
            except Exception:
                has_textures = False

        if not folder or not os.path.isdir(folder) or not has_textures:
            print(f"[DEBUG] Character texture folder not set or valid. Prompting user via INVOKE_DEFAULT.")
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx,
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=self.blender_operator.game_type,
            )
            return {'FINISHED'}

        from setup_wizard.utils.nte_json_parser import load_nte_character_data, get_nte_material_data

        fix_missing_textures(folder)
        database = load_nte_character_data(folder)
        image_files = database.get("image_files_list", [])
        if not image_files and os.path.isdir(folder):
            image_files = [os.path.basename(path) for path in scan_directory_for_textures(folder)[0].values()]

        texture_paths, _ = scan_directory_for_textures(folder)

        for mat in iter_scoped_materials():
            if not mat.use_nodes or not mat.node_tree or mat.name == '材质球' or 'touming' in mat.name.lower():
                continue

            mat_name_lower = mat.name.lower()

            if any(k in mat_name_lower for k in ["common_face", "common_face_mask", "face_mask", "facemask"]):
                from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import setup_common_face_material
                setup_common_face_material(mat, folder=folder, image_files=image_files)
                continue

            if 'gaoguang' in mat_name_lower:
                candidates = [f for f in image_files if 'face' in f.lower() and any(dk in f.lower() for dk in ['_d.', '_d_', '_diff', 'face_d', 'd_01', 'd_02'])]
                specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
                best_diff = specific_candidates[0] if specific_candidates else (candidates[0] if candidates else None)
                if not best_diff:
                    candidates = [f for f in image_files if 'face' in f.lower()]
                    specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
                    best_diff = specific_candidates[0] if specific_candidates else (candidates[0] if candidates else None)
                if best_diff:
                    img_path = texture_paths.get(best_diff.casefold(), os.path.join(folder, best_diff))
                    if os.path.isfile(img_path):
                        img = load_or_get_image(img_path, best_diff)
                        if img:
                            for node in mat.node_tree.nodes:
                                if node.type == 'TEX_IMAGE':
                                    node.image = img
                continue

            mat_info = get_nte_material_data(mat.name, database)
            tex_data = mat_info.get("textures", {}) if mat_info else {}

            if mat_info:
                best_diff = tex_data.get("diffuse")
                best_mask = tex_data.get("lightmap")
                best_id = tex_data.get("id")
                best_norm = tex_data.get("normal")
            else:
                best_diff = find_nte_texture_for_material(mat.name, 'd', image_files)
                best_mask = find_nte_texture_for_material(mat.name, 'm', image_files)
                best_id = find_nte_texture_for_material(mat.name, 'id', image_files)
                best_norm = find_nte_texture_for_material(mat.name, 'n', image_files)

            for node in mat.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree:
                    ng_name = node.node_tree.name
                    if ng_name in ['异环-头发', '异环-身体', '异环-面部']:
                        if ng_name == '异环-头发' or any(k in mat_name_lower for k in ['hair', 'pelo', '前发', '后发']):
                            target_socket = node.inputs.get('基础色') or node.inputs.get('Color') or node.inputs.get('Input')
                        elif ng_name == '异环-面部' or any(k in mat_name_lower for k in ['face', 'cara', '面']):
                            target_socket = node.inputs.get('Color') or node.inputs.get('Input') or node.inputs.get('基础色')
                        else:
                            target_socket = node.inputs.get('Input') or node.inputs.get('Color') or node.inputs.get('基础色')

                        if best_diff and target_socket and not target_socket.is_linked:
                            img_path = texture_paths.get(best_diff.casefold(), os.path.join(folder, best_diff))
                            if os.path.isfile(img_path):
                                img = load_or_get_image(img_path, best_diff)
                                if img:
                                    tex_node = next((n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image == img), None)
                                    if not tex_node:
                                        tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                        tex_node.image = img
                                        tex_node.location = (node.location.x - 320, node.location.y)
                                    mat.node_tree.links.new(tex_node.outputs['Color'], target_socket)

                        mask_socket = node.inputs.get('M') or node.inputs.get('MASK') or node.inputs.get('Mask')
                        if mask_socket and not mask_socket.is_linked:
                            if best_mask:
                                img_path = texture_paths.get(best_mask.casefold(), os.path.join(folder, best_mask))
                                if os.path.isfile(img_path):
                                    img = load_or_get_image(img_path, best_mask)
                                    if img:
                                        img.colorspace_settings.name = 'Non-Color'
                                        tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                        tex_node.image = img
                                        tex_node.location = (node.location.x - 320, node.location.y - 220)
                                        mat.node_tree.links.new(tex_node.outputs['Color'], mask_socket)

                        id_socket = node.inputs.get('ID') or node.inputs.get('Id') or node.inputs.get('id')
                        if id_socket and not id_socket.is_linked:
                            if best_id:
                                img_path = texture_paths.get(best_id.casefold(), os.path.join(folder, best_id))
                                if os.path.isfile(img_path):
                                    img = load_or_get_image(img_path, best_id)
                                    if img:
                                        img.colorspace_settings.name = 'Non-Color'
                                        tex_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                        tex_node.image = img
                                        tex_node.location = (node.location.x - 320, node.location.y - 440)
                                        mat.node_tree.links.new(tex_node.outputs['Color'], id_socket)

                        # Apply JSON parameters to group inputs if available
                        if mat_info:
                            scalars = mat_info.get("scalars", {})
                            for s_name, s_val in scalars.items():
                                if s_name in node.inputs and isinstance(s_val, (int, float)):
                                    try:
                                        node.inputs[s_name].default_value = float(s_val)
                                    except Exception:
                                        pass

            from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import apply_nte_fur_material_setup
            apply_nte_fur_material_setup(mat, best_diff=best_diff)

        from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import ensure_hair_white_texture
        ensure_hair_white_texture(folder, image_files)

        self.blender_operator.report({'INFO'}, 'Imported Neverness to Everness textures and JSON material data...')
        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx, 
            self.blender_operator.invoker_type, 
            file_path_to_cache=folder,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=self.blender_operator.game_type,
        )


class WutheringWavesTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        from setup_wizard.utils.wuwa_texture_utils import (
            split_material_name,
            extract_character_name,
            make_texture_patterns,
            find_texture_for_slot,
            TEXTURE_TYPE_MAPPINGS_JAREDNYTS,
        )

        cache_enabled = self.context.window_manager.cache_enabled if hasattr(self.context, 'window_manager') and hasattr(self.context.window_manager, 'cache_enabled') else True
        folder = getattr(self.blender_operator, 'filepath', None) \
            or getattr(self.blender_operator, 'file_directory', None) \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or get_active_character_directory()

        if folder and os.path.isfile(folder):
            folder = os.path.dirname(folder)

        if not folder or not os.path.isdir(folder):
            self.blender_operator.report({'WARNING'}, f"Texture folder not found: {folder}")
            NextStepInvoker().invoke(
                self.blender_operator.next_step_idx, 
                self.blender_operator.invoker_type, 
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=self.blender_operator.game_type,
            )
            return

        set_active_character_directory(folder)
        fix_missing_textures(folder)

        from setup_wizard.utils.wuwa_texture_utils import (
            split_material_name,
            extract_character_name,
            make_texture_patterns,
            find_texture_for_slot,
            load_image_safely,
            load_wuwa_json_mappings,
            load_wuwa_json_material_parameters,
            apply_wuwa_tacet_mark_decal,
            TEXTURE_TYPE_MAPPINGS_JAREDNYTS,
        )

        all_texture_files = []
        for root, _, files in os.walk(folder):
            if "__MACOSX" in root:
                continue
            for file_name in files:
                if file_name.startswith("._") or file_name.startswith("."):
                    continue
                if any(file_name.lower().endswith(ext) for ext in ['.png', '.tga', '.dds', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.webp']):
                    all_texture_files.append(file_name)

        if not all_texture_files:
            self.blender_operator.report({'WARNING'}, f"No texture image files found in: {folder}")

        json_mappings = load_wuwa_json_mappings(folder)
        json_params = load_wuwa_json_material_parameters(folder)
        from setup_wizard.materials.texture_import_setup.unified_json_texture_resolver import (
            collect_character_image_files,
            resolve_json_texture_image,
        )
        recursive_images = collect_character_image_files(folder)

        has_het_any = False
        has_id_any = False
        has_rgid_any = False
        should_invert_rgid = False

        # Process each WW - * material in the scene
        for mat in iter_scoped_materials():
            if not mat.name.startswith("WW - ") or not mat.use_nodes or not mat.node_tree:
                continue

            orig_name = mat.get("ww_original_name", "")
            base_part, version = split_material_name(mat.name)
            if mat.get("ww_base_part"):
                base_part = mat.get("ww_base_part")

            # Merge JSON mappings: base_part has aggregated entries (like _HET from sub-materials),
            # while orig_name has specific entries.
            mat_json_texs = {}
            if base_part and base_part.lower() in json_mappings:
                mat_json_texs.update(json_mappings[base_part.lower()])
            ver_key = f"{base_part}{version}".lower()
            if ver_key in json_mappings:
                mat_json_texs.update(json_mappings[ver_key])
            if orig_name and orig_name.lower() in json_mappings:
                mat_json_texs.update(json_mappings[orig_name.lower()])
            if base_part and base_part.lower() in json_mappings and "_HET" in json_mappings[base_part.lower()]:
                mat_json_texs.setdefault("_HET", json_mappings[base_part.lower()]["_HET"])

            tex_mode_prop = getattr(self.context.scene, "ww_tex_mode", "Default")
            is_default_mode = (tex_mode_prop == "Default")

            # Map texture slots
            for suffix, node_names in TEXTURE_TYPE_MAPPINGS_JAREDNYTS.items():
                img = None

                # In Version mode, check if a switch/damage/version variant exists first
                if not is_default_mode:
                    ver_patterns = make_texture_patterns(base_part, version, suffix, orig_name, mode=False)
                    img = find_texture_for_slot(all_texture_files, ver_patterns, folder, suffix)

                # Check JSON mapping (root folder first, then recursive subdirectories)
                if not img and suffix in mat_json_texs:
                    json_fname = mat_json_texs[suffix]
                    full_json_path = os.path.join(folder, json_fname)
                    img = load_image_safely(full_json_path, suffix)
                    if not img:
                        cs = "sRGB" if suffix in ("_D", "_Diffuse", "_MainTex") else "Non-Color"
                        img = resolve_json_texture_image(json_fname, recursive_images, colorspace=cs)

                # Fallback to pattern matching if not in JSON or image not found
                if not img:
                    patterns = make_texture_patterns(base_part, version, suffix, orig_name, mode=is_default_mode)
                    img = find_texture_for_slot(all_texture_files, patterns, folder, suffix)

                if img:
                    # Assign to matching Image Texture nodes
                    for target_node_name in node_names:
                        target_node = mat.node_tree.nodes.get(target_node_name)
                        if target_node and target_node.type == 'TEX_IMAGE':
                            target_node.image = img
                            if suffix == '_HET':
                                has_het_any = True
                            elif suffix == '_ID':
                                has_id_any = True
                            elif suffix == '_RGID':
                                has_rgid_any = True

                    # Fallback match by node label or lowercase node name
                    for node in mat.node_tree.nodes:
                        if node.type == 'TEX_IMAGE':
                            n_label = (node.label or "").lower()
                            n_name = node.name.lower()
                            for expected_name in node_names:
                                if expected_name.lower() in [n_label, n_name]:
                                    node.image = img
                                    if suffix == '_HET':
                                        has_het_any = True
                                    elif suffix == '_ID':
                                        has_id_any = True
                                    elif suffix == '_RGID':
                                        has_rgid_any = True

            # Special handling for Fur materials: Use Cloth_D texture for Base Color, Cloth_N for Normal
            is_fur_mat = "fur" in mat.name.lower() or base_part.lower() in ["fur", "flur"] or "fur" in orig_name.lower()
            if is_fur_mat:
                base_color_node = mat.node_tree.nodes.get("Base Color") or mat.node_tree.nodes.get("Texture_D")
                if base_color_node:
                    # Find Cloth_D texture in folder
                    cloth_d_img = None
                    for fname in all_texture_files:
                        fn_low = fname.lower()
                        if "cloth" in fn_low and (fn_low.endswith("_d.png") or "_d." in fn_low or "_d_" in fn_low):
                            cloth_d_img = load_image_safely(os.path.join(folder, fname), "_D")
                            if cloth_d_img:
                                break
                    if not cloth_d_img:
                        for fname in all_texture_files:
                            fn_low = fname.lower()
                            if any(k in fn_low for k in ["up", "body", "main"]) and (fn_low.endswith("_d.png") or "_d." in fn_low):
                                cloth_d_img = load_image_safely(os.path.join(folder, fname), "_D")
                                if cloth_d_img:
                                    break
                    if cloth_d_img:
                        base_color_node.image = cloth_d_img

                # Also ensure Normal Map uses Cloth_N if current is flowmap or None
                norm_node = mat.node_tree.nodes.get("Normal Map") or mat.node_tree.nodes.get("Texture_N")
                if norm_node and (not norm_node.image or "flowmap" in norm_node.image.name.lower()):
                    for fname in all_texture_files:
                        fn_low = fname.lower()
                        if "cloth" in fn_low and (fn_low.endswith("_n.png") or "_n." in fn_low) and "flowmap" not in fn_low:
                            cloth_n_img = load_image_safely(os.path.join(folder, fname), "_N")
                            if cloth_n_img:
                                norm_node.image = cloth_n_img
                                break

            # Fallback for Face ID texture: If no Face ID image was found, use Face Diffuse image
            if "face" in mat.name.lower() or base_part.lower() in ["face", "head"]:
                mask_id_node = (
                    mat.node_tree.nodes.get("Mask ID")
                    or mat.node_tree.nodes.get("Face ID")
                    or mat.node_tree.nodes.get("Texture_ID")
                    or mat.node_tree.nodes.get("Face ID Texture")
                )
                if not mask_id_node:
                    for n in mat.node_tree.nodes:
                        if n.type == 'TEX_IMAGE':
                            n_low = (n.name + " " + (n.label or "")).lower()
                            if any(k in n_low for k in ["mask id", "face id", "texture_id", "face_id"]):
                                mask_id_node = n
                                break

                if mask_id_node and not mask_id_node.image:
                    face_diff_node = (
                        mat.node_tree.nodes.get("Face Diffuse")
                        or mat.node_tree.nodes.get("Face_D")
                        or mat.node_tree.nodes.get("Face Texture")
                        or mat.node_tree.nodes.get("Base Color")
                    )
                    if not face_diff_node:
                        for n in mat.node_tree.nodes:
                            if n.type == 'TEX_IMAGE' and n.image:
                                n_low = (n.name + " " + (n.label or "")).lower()
                                if any(k in n_low for k in ["face diffuse", "face_d", "face texture", "diffuse"]):
                                    face_diff_node = n
                                    break
                    if face_diff_node and face_diff_node.image:
                        mask_id_node.image = face_diff_node.image
                        has_id_any = True
                        print(f"[WUWA TEXTURES] Fallback: Assigned Face Diffuse ({face_diff_node.image.name}) to {mask_id_node.name} on {mat.name}")

                if mask_id_node and mask_id_node.image and _should_invert_wuwa_rgid(mask_id_node.image):
                    should_invert_rgid = True

            # Fallback for FTM texture: If no FTM image was assigned, use Diffuse (D) image as fallback
            ftm_node = (
                mat.node_tree.nodes.get("FTM")
                or mat.node_tree.nodes.get("Texture_FTM")
                or mat.node_tree.nodes.get("Texture FTM")
            )
            if not ftm_node:
                for n in mat.node_tree.nodes:
                    if n.type == 'TEX_IMAGE':
                        n_low = (n.name + " " + (n.label or "")).lower()
                        if "ftm" in n_low:
                            ftm_node = n
                            break

            if ftm_node and not ftm_node.image:
                diff_node = (
                    mat.node_tree.nodes.get("Base Color")
                    or mat.node_tree.nodes.get("Hair Diffuse")
                    or mat.node_tree.nodes.get("Bangs Diffuse")
                    or mat.node_tree.nodes.get("Face Diffuse")
                    or mat.node_tree.nodes.get("Body Diffuse")
                    or mat.node_tree.nodes.get("Eye Diffuse")
                    or mat.node_tree.nodes.get("Texture_D")
                )
                if not diff_node or not diff_node.image:
                    for n in mat.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image and n != ftm_node:
                            n_low = (n.name + " " + (n.label or "")).lower()
                            if any(k in n_low for k in ["diffuse", "base color", "_d", "texture_d"]):
                                diff_node = n
                                break
                if diff_node and diff_node.image:
                    ftm_node.image = diff_node.image
                    print(f"[WUWA TEXTURES] Fallback: Assigned Diffuse ({diff_node.image.name}) to {ftm_node.name} on {mat.name}")

            # Fix Eye UV map
            if "eye" in mat.name.lower() or base_part.lower() in ["eye", "eyes"]:
                for node in mat.node_tree.nodes:
                    if node.type == 'UVMAP':
                        node.uv_map = "UV2"

            # Apply JSON-driven material switches & parameters
            mat_json_info = {}
            for key in [orig_name.lower(), f"{base_part}{version}".lower(), base_part.lower()]:
                if key and key in json_params:
                    mat_json_info = json_params[key]
                    break

            main_shader = None
            for n in mat.node_tree.nodes:
                if n.type == 'GROUP' and n.node_tree and any(k in n.node_tree.name.lower() for k in ["ww - main", "ww - face", "ww - hair", "main shader"]):
                    main_shader = n
                    break

            if main_shader:
                # 1. Enable Metallics
                if "Enable Metallics" in main_shader.inputs:
                    if mat_json_info:
                        main_shader.inputs["Enable Metallics"].default_value = mat_json_info.get("has_metallic", False)
                    else:
                        main_shader.inputs["Enable Metallics"].default_value = False

                # 2. Use Normal Map
                if "Use Normal Map" in main_shader.inputs:
                    norm_node = mat.node_tree.nodes.get("Normal Map") or mat.node_tree.nodes.get("Texture_N")
                    has_norm_img = bool(norm_node and norm_node.image)
                    use_norm = has_norm_img
                    if mat_json_info and not mat_json_info.get("use_normal", True):
                        use_norm = False
                    main_shader.inputs["Use Normal Map"].default_value = use_norm
                    if mat_json_info and "normal_strength" in mat_json_info and "Normal Map Strength" in main_shader.inputs:
                        main_shader.inputs["Normal Map Strength"].default_value = mat_json_info["normal_strength"]

                # 3. Use Emission
                if "Use Emission" in main_shader.inputs:
                    fx_node = mat.node_tree.nodes.get("FX Texture") or mat.node_tree.nodes.get("Emission")
                    has_fx_img = bool(fx_node and fx_node.image)
                    use_emiss = has_fx_img or (mat_json_info.get("use_emission", False) if mat_json_info else False)
                    main_shader.inputs["Use Emission"].default_value = use_emiss

            # 4. Alpha Transparency (Only for materials with alpha, touming, transparency, fur, flur in name)
            # Note: Do NOT trigger is_fur from JSON Fur_Tex / UseFurry alone because non-fur
            # materials (e.g. Cloth) inherit those shader parameters from the same UE master material.
            is_fur = (not mat.get("ww_is_fur_base")) and any(
                k in orig_name.lower() or k in base_part.lower() or k in mat.name.lower()
                for k in ["fur", "flur"]
            )
            is_alpha = is_fur or any(
                k in orig_name.lower() or k in base_part.lower() or k in mat.name.lower()
                for k in ["alpha", "touming", "transparency"]
            )
            if is_alpha:
                mat["ww_is_alpha_material"] = True
                alpha_node = None
                for node in mat.node_tree.nodes:
                    if (node.type == 'GROUP' and node.node_tree and "alpha transparency" in node.node_tree.name.lower()) or "alpha transparency" in node.name.lower():
                        node.mute = False
                        alpha_node = node
                if is_fur:
                    # Alpha-masked fur cards must not receive solid extruded outline shells,
                    # and must use DITHERED (Alpha Hashed) so overlapping fur cards sort cleanly.
                    mat["ww_no_outline"] = True
                    mat["ww_keep_dithered"] = True
                    if hasattr(mat, "surface_render_method"):
                        try:
                            mat.surface_render_method = 'DITHERED'
                        except Exception:
                            pass
                    if hasattr(mat, "blend_method"):
                        try:
                            mat.blend_method = 'HASHED'
                        except Exception:
                            pass
                    if hasattr(mat, "shadow_method"):
                        try:
                            mat.shadow_method = 'HASHED'
                        except Exception:
                            pass
                    for node in mat.node_tree.nodes:
                        if node.type == 'GROUP' and (
                            (node.node_tree and "texture converter" in node.node_tree.name.lower())
                            or "texture converter" in node.name.lower()
                        ):
                            sock = node.inputs.get("RGID Threshold")
                            if sock is not None:
                                sock.default_value = 0.5
                    # Wire UV2 -> Fur Mask (from JSON Fur_Tex or T_Fur*_M fallback) -> Alpha Transparency.FTM
                    if alpha_node is not None:
                        fur_img = None
                        fur_stem = (mat_json_info.get("fur_tex") or "").strip()
                        fur_candidates = []
                        if fur_stem:
                            fur_candidates.append(fur_stem.lower())
                        for root_f, _, files_f in os.walk(folder):
                            if "__MACOSX" in root_f:
                                continue
                            for fn in files_f:
                                if fn.startswith(".") or not fn.lower().endswith((".png", ".tga", ".dds", ".jpg", ".jpeg")):
                                    continue
                                fn_stem = os.path.splitext(fn)[0].lower()
                                if fur_stem and fn_stem == fur_stem.lower():
                                    fur_img = load_image_safely(os.path.join(root_f, fn), "_M")
                                    break
                            if fur_img is not None:
                                break
                        if fur_img is None:
                            for root_f, _, files_f in os.walk(folder):
                                if "__MACOSX" in root_f:
                                    continue
                                for fn in sorted(files_f):
                                    if fn.startswith(".") or not fn.lower().endswith((".png", ".tga", ".dds")):
                                        continue
                                    fn_low = fn.lower()
                                    if "fur" in fn_low and "_m." in fn_low and "height" not in fn_low:
                                        fur_img = load_image_safely(os.path.join(root_f, fn), "_M")
                                        break
                                if fur_img is not None:
                                    break
                        if fur_img is not None:
                            try:
                                fur_img.colorspace_settings.name = 'Non-Color'
                                fur_img.alpha_mode = 'STRAIGHT'
                            except Exception:
                                pass
                            nt = mat.node_tree
                            uv_node = nt.nodes.get("WuWa Fur UV2") or nt.nodes.get("Denia Fur UV2")
                            if uv_node is None:
                                uv_node = nt.nodes.new("ShaderNodeUVMap")
                                uv_node.name = "WuWa Fur UV2"
                                uv_node.location = (1213.0, 330.0)
                            uv_node.uv_map = "UV2"

                            tex_node = nt.nodes.get("WuWa Fur Mask") or nt.nodes.get("Denia Fur Mask")
                            if tex_node is None:
                                tex_node = nt.nodes.new("ShaderNodeTexImage")
                                tex_node.name = "WuWa Fur Mask"
                                tex_node.location = (1468.0, 440.0)
                            tex_node.image = fur_img

                            nt.links.new(uv_node.outputs["UV"], tex_node.inputs["Vector"])
                            ftm_in = alpha_node.inputs.get("FTM")
                            if ftm_in is not None:
                                for link in list(ftm_in.links):
                                    nt.links.remove(link)
                                nt.links.new(tex_node.outputs["Color"], ftm_in)
                            # Remove legacy VertexColor nodes if rebuilding
                            for old_n_name in ("WuWa Fur VertexAlpha", "WuWa Fur SolidMask", "WuWa Fur AlphaCombine"):
                                old_n = nt.nodes.get(old_n_name)
                                if old_n is not None:
                                    nt.nodes.remove(old_n)

                            # Split solid base-shell polygons (COL0.Alpha >= 0.05, used by WuWa Fur
                            # materials with UseVertexAMask=1 like Lucielle's ears/tail core) into an
                            # opaque companion slot so they never depend on shader VertexColor evaluation
                            # across Geometry Nodes / Material Preview / Blender versions.
                            solid_mat = None
                            for obj_m in bpy.data.objects:
                                if obj_m.type != 'MESH' or not obj_m.data or not obj_m.data.polygons:
                                    continue
                                mat_indices = [
                                    idx for idx, m_slot in enumerate(obj_m.data.materials)
                                    if m_slot == mat
                                ]
                                if not mat_indices:
                                    continue
                                col_attr = (
                                    obj_m.data.color_attributes.get("COL0")
                                    or (obj_m.data.color_attributes[0] if len(obj_m.data.color_attributes) > 0 else None)
                                )
                                if not col_attr:
                                    continue
                                solid_polys = []
                                card_polys = 0
                                for poly in obj_m.data.polygons:
                                    if poly.material_index not in mat_indices:
                                        continue
                                    if col_attr.domain == 'CORNER':
                                        avg_a = sum(col_attr.data[li].color[3] for li in poly.loop_indices) / max(1, len(poly.loop_indices))
                                    else:
                                        avg_a = sum(col_attr.data[vi].color[3] for vi in poly.vertices) / max(1, len(poly.vertices))
                                    if avg_a >= 0.05:
                                        solid_polys.append(poly)
                                    else:
                                        card_polys += 1
                                if solid_polys and card_polys > 0:
                                    if solid_mat is None:
                                        solid_name = f"{mat.name} Base"
                                        solid_mat = bpy.data.materials.get(solid_name)
                                        if solid_mat is None:
                                            solid_mat = mat.copy()
                                            solid_mat.name = solid_name
                                        solid_mat["ww_is_fur_base"] = True
                                        solid_mat["ww_is_alpha_material"] = False
                                        solid_mat["ww_no_outline"] = True
                                        solid_mat["ww_keep_dithered"] = True
                                        if solid_mat.node_tree:
                                            snt = solid_mat.node_tree
                                            for sn in list(snt.nodes):
                                                if (sn.type == 'GROUP' and sn.node_tree and "alpha transparency" in sn.node_tree.name.lower()) or "alpha transparency" in sn.name.lower():
                                                    bsdf_in = sn.inputs.get("BSDF")
                                                    out_sock = sn.outputs[0] if sn.outputs else None
                                                    if bsdf_in and bsdf_in.links and out_sock and out_sock.links:
                                                        src_sock = bsdf_in.links[0].from_socket
                                                        for out_link in list(out_sock.links):
                                                            dst_sock = out_link.to_socket
                                                            snt.links.remove(out_link)
                                                            snt.links.new(src_sock, dst_sock)
                                                    sn.mute = True
                                    if solid_mat.name in [m_s.name for m_s in obj_m.data.materials if m_s]:
                                        solid_idx = next(i for i, m_s in enumerate(obj_m.data.materials) if m_s == solid_mat)
                                    else:
                                        obj_m.data.materials.append(solid_mat)
                                        solid_idx = len(obj_m.data.materials) - 1
                                    for poly in solid_polys:
                                        poly.material_index = solid_idx
                                    print(f"[WUWA FUR] Split {len(solid_polys)} solid base polys -> '{solid_mat.name}' ({card_polys} fur-card polys remain on '{mat.name}')")
                            print(f"[WUWA FUR] Wired UV2 -> '{fur_img.name}' -> Alpha Transparency.FTM on '{mat.name}'")
                else:
                    if hasattr(mat, "surface_render_method"):
                        try:
                            mat.surface_render_method = 'BLENDED'
                        except Exception:
                            pass
                    if hasattr(mat, "blend_method"):
                        try:
                            mat.blend_method = 'BLEND'
                        except Exception:
                            pass
                    if hasattr(mat, "shadow_method"):
                        try:
                            mat.shadow_method = 'HASHED'
                        except Exception:
                            pass
                    if hasattr(mat, "use_transparency_overlap"):
                        try:
                            mat.use_transparency_overlap = False
                        except Exception:
                            pass

            if mat_json_info and mat_json_info.get("use_xinghen", False):
                try:
                    apply_wuwa_tacet_mark_decal(
                        mat,
                        mat_json_info,
                        folder=folder,
                        recursive_images=recursive_images,
                    )
                except Exception as ex:
                    print(f"[WUWA TEXTURES] Notice applying Tacet Mark (XingHen) on {mat.name}: {ex}")

        # If HET texture was found, enable See Through node groups
        if has_het_any:
            for mat in iter_scoped_materials():
                if mat.node_tree:
                    for node in mat.node_tree.nodes:
                        if node.type == 'GROUP' and node.node_tree and "see through" in node.node_tree.name.lower():
                            node.mute = False

        # Set global switches if ID or RGID textures found
        g_props = bpy.data.node_groups.get("Global Material Properties Main")
        if g_props and hasattr(g_props, "nodes"):
            inp = g_props.nodes.get("Group Input")
            if inp:
                if has_id_any and "Use ID Color" in inp.outputs:
                    inp.outputs["Use ID Color"].default_value = 1.0
                if has_rgid_any and "Use New Shading" in inp.outputs:
                    inp.outputs["Use New Shading"].default_value = 1.0

        # Invert RGID on body/main materials when Face ID requires it so body shadows match the face
        if should_invert_rgid:
            for mat in iter_scoped_materials():
                if not mat.node_tree:
                    continue
                for n in mat.node_tree.nodes:
                    if n.type == 'GROUP' and n.inputs.get("Invert RGID") is not None:
                        n.inputs["Invert RGID"].default_value = True
                        print(f"[WUWA TEXTURES] Set 'Invert RGID' = True on {mat.name}.{n.name}")

        # Setup WuWa Outlines Materials and LD Textures
        base_outline_mat = bpy.data.materials.get("WW - Outlines")
        if base_outline_mat:
            ol_json_ld_map = {}
            for root, _, files in os.walk(folder):
                if "__MACOSX" in root:
                    continue
                for file_name in files:
                    if file_name.startswith("._") or file_name.startswith("."):
                        continue
                    if file_name.lower().endswith("_ol.json"):
                        import json
                        try:
                            with open(os.path.join(root, file_name), 'r', encoding='utf-8') as jf:
                                jdata = json.load(jf)
                                texs = jdata.get("Textures", {})
                                for tk, tv in texs.items():
                                    if "_ld" in str(tv).lower() or "_ld" in str(tk).lower():
                                        ld_stem = str(tv).split(".")[-1].split("/")[-1]
                                        ol_json_ld_map[file_name.lower()[:-8]] = ld_stem
                        except Exception:
                            pass

            def _configure_outline_mat_nodes(target_mat, ld_img, id_img=None, d_img=None, ftm_img=None):
                if not target_mat or not target_mat.node_tree:
                    return
                nodes = target_mat.node_tree.nodes
                links = target_mat.node_tree.links
                outlines_node = nodes.get("Outlines")
                if not outlines_node:
                    return

                # 1. Disconnect Alpha Mask from Outline Converter and set Alpha socket to 0.0
                alpha_socket = outlines_node.inputs.get("Alpha") or (outlines_node.inputs[0] if len(outlines_node.inputs) > 0 else None)
                if alpha_socket:
                    for l in list(links):
                        if l.to_socket == alpha_socket:
                            links.remove(l)
                    try:
                        alpha_socket.default_value = 0.0
                    except Exception:
                        pass

                # 2. LD Texture Image node
                ld_node = nodes.get("LD") or nodes.get("Texture_LD")
                if not ld_node:
                    for n in nodes:
                        if n.type == 'TEX_IMAGE' and "ld" in (n.name + " " + (n.label or "")).lower():
                            ld_node = n
                            break

                if ld_node:
                    ld_node.image = ld_img
                    if ld_img:
                        ld_img.colorspace_settings.name = 'sRGB'
                        ld_img.alpha_mode = 'CHANNEL_PACKED'

                # 3. ID Texture Image node (Shadow Color Masks)
                id_node = nodes.get("Texture ID") or nodes.get("Texture_ID") or nodes.get("ID")
                if not id_node:
                    for n in nodes:
                        if n.type == 'TEX_IMAGE' and any(k in (n.name + " " + (n.label or "")).lower() for k in ["texture id", "texture_id", "mask id"]):
                            id_node = n
                            break

                if id_node and id_img:
                    id_node.image = id_img
                    id_img.colorspace_settings.name = 'Non-Color'
                    id_img.alpha_mode = 'CHANNEL_PACKED'

                # 4. Base Color node (Texture_D) in Outlines
                base_color_node = nodes.get("Base Color") or nodes.get("Texture_D")
                if not base_color_node:
                    for n in nodes:
                        if n.type == 'TEX_IMAGE' and any(k in (n.name + " " + (n.label or "")).lower() for k in ["base color", "texture_d", "diffuse"]):
                            base_color_node = n
                            break
                if base_color_node and d_img:
                    base_color_node.image = d_img

                # 5. FTM node (Texture_FTM) in Outlines
                ol_ftm_node = nodes.get("FTM") or nodes.get("Texture_FTM")
                if not ol_ftm_node:
                    for n in nodes:
                        if n.type == 'TEX_IMAGE' and "ftm" in (n.name + " " + (n.label or "")).lower():
                            ol_ftm_node = n
                            break
                if ol_ftm_node:
                    ol_ftm_node.image = ftm_img or d_img

                # 6. Find or create Mix Color nodes for Outline Color 1 and Outline Color 2
                mix1 = nodes.get("Mix_Outline_Color_1")
                if not mix1:
                    mix1 = nodes.new("ShaderNodeMix")
                    mix1.name = "Mix_Outline_Color_1"
                    mix1.label = "Mix Outline Color 1"
                    mix1.data_type = 'RGBA'
                    mix1.blend_type = 'MIX'
                    mix1.location = (outlines_node.location.x - 240, outlines_node.location.y - 120)

                mix2 = nodes.get("Mix_Outline_Color_2")
                if not mix2:
                    mix2 = nodes.new("ShaderNodeMix")
                    mix2.name = "Mix_Outline_Color_2"
                    mix2.label = "Mix Outline Color 2"
                    mix2.data_type = 'RGBA'
                    mix2.blend_type = 'MIX'
                    mix2.location = (outlines_node.location.x - 240, outlines_node.location.y - 260)

                sc = bpy.context.scene
                ol_mode = getattr(sc, "ww_outline_mode", "DEFAULT")
                col1 = getattr(sc, "ww_outline_color_1", (0.0, 0.0, 0.0, 1.0))
                col2 = getattr(sc, "ww_outline_color_2", (0.0, 0.0, 0.0, 1.0))

                factor_val = 1.0 if ol_mode == "CUSTOM" else 0.0
                try:
                    mix1.inputs[0].default_value = factor_val
                    mix2.inputs[0].default_value = factor_val
                except Exception:
                    pass

                # Connect LD Texture Color -> Socket A of Mix nodes
                if ld_node:
                    if not any(l.from_node == ld_node and l.to_socket == mix1.inputs[6] for l in links):
                        links.new(ld_node.outputs['Color'], mix1.inputs[6])
                    if not any(l.from_node == ld_node and l.to_socket == mix2.inputs[6] for l in links):
                        links.new(ld_node.outputs['Color'], mix2.inputs[6])

                # Set Socket B (Custom Colors)
                col1_rgba = (*col1[:3], 1.0) if len(col1) == 3 else col1
                col2_rgba = (*col2[:3], 1.0) if len(col2) == 3 else col2
                try:
                    mix1.inputs[7].default_value = col1_rgba
                    mix2.inputs[7].default_value = col2_rgba
                except Exception:
                    pass

                # Connect Mix outputs to Outlines sockets
                target_sock_1 = None
                target_sock_2 = None
                for inp in outlines_node.inputs:
                    name_clean = inp.name.strip().lower()
                    if name_clean == "outline color":
                        target_sock_1 = inp
                    elif name_clean == "outline color 2":
                        target_sock_2 = inp

                if target_sock_1:
                    for l in list(links):
                        if l.to_socket == target_sock_1 and l.from_node != mix1:
                            links.remove(l)
                    if not any(l.from_node == mix1 and l.to_socket == target_sock_1 for l in links):
                        links.new(mix1.outputs['Result'], target_sock_1)

                if target_sock_2:
                    for l in list(links):
                        if l.to_socket == target_sock_2 and l.from_node != mix2:
                            links.remove(l)
                    if not any(l.from_node == mix2 and l.to_socket == target_sock_2 for l in links):
                        links.new(mix2.outputs['Result'], target_sock_2)

            # Configure base outline material
            _configure_outline_mat_nodes(base_outline_mat, None, None)

            mesh_objs = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH' and not any(ign in obj.name.lower() for ign in ["highlight", "eye highlight", "cube"])]
            char_name = "Character"
            for mesh in mesh_objs:
                cn = extract_character_name(mesh.name)
                if cn and cn != "Character":
                    char_name = cn
                    break

            for mat in list(iter_scoped_materials()):
                if not mat.name.startswith("WW - ") or "outline" in mat.name.lower():
                    continue

                orig_name = mat.get("ww_original_name", "")
                base_part, version = split_material_name(mat.name)
                if mat.get("ww_base_part"):
                    base_part = mat.get("ww_base_part")

                if any(ign in base_part.lower() for ign in ["eye", "star", "highlight"]):
                    continue

                # Look for LD texture strictly for this material / base part
                ld_img = None
                clean_orig_key = re.sub(r"^mi_", "", orig_name.lower()) if orig_name else ""
                clean_part_key = f"{base_part}{version}".lower()

                # 1. Check exact OL JSON mapping
                for k, ld_name in ol_json_ld_map.items():
                    clean_k = re.sub(r"^mi_", "", k.lower())
                    if clean_k in [clean_orig_key, clean_part_key] or k.lower() in [orig_name.lower(), clean_part_key]:
                        for f in all_texture_files:
                            if os.path.splitext(f)[0].lower() == ld_name.lower():
                                ld_img = load_image_safely(os.path.join(folder, f), "_LD")
                                break
                        if ld_img:
                            break

                # 2. Check strict pattern matching
                if not ld_img:
                    ld_patterns = make_texture_patterns(base_part, version, "_LD", orig_name, mode=is_default_mode)
                    # Filter out variant patterns if in default mode and material is not a variant
                    if is_default_mode and not version:
                        variants = ["_switch", "_change", "_damage", "_broken", "02", "03", "04"]
                        clean_patterns = [p for p in ld_patterns if not any(v in p.lower() for v in variants if v not in base_part.lower())]
                    else:
                        clean_patterns = ld_patterns
                    ld_img = find_texture_for_slot(all_texture_files, clean_patterns, folder, "_LD")

                # Look for ID texture (Shadow Color Mask)
                id_img = None
                mat_json_texs = {}
                if base_part and base_part.lower() in json_mappings:
                    mat_json_texs.update(json_mappings[base_part.lower()])
                ver_key = f"{base_part}{version}".lower()
                if ver_key in json_mappings:
                    mat_json_texs.update(json_mappings[ver_key])
                if orig_name and orig_name.lower() in json_mappings:
                    mat_json_texs.update(json_mappings[orig_name.lower()])

                if "_ID" in mat_json_texs:
                    json_fname = mat_json_texs["_ID"]
                    full_json_path = os.path.join(folder, json_fname)
                    id_img = load_image_safely(full_json_path, "_ID")

                if not id_img:
                    id_patterns = make_texture_patterns(base_part, version, "_ID", orig_name)
                    id_img = find_texture_for_slot(all_texture_files, id_patterns, folder, "_ID")

                if not id_img:
                    for f in all_texture_files:
                        f_low = f.lower()
                        if "_id" in f_low and (base_part.lower() in f_low or (orig_name and orig_name.lower() in f_low)):
                            id_img = load_image_safely(os.path.join(folder, f), "_ID")
                            break

                if not id_img and ("face" in mat.name.lower() or base_part.lower() in ["face", "head"]):
                    if mat.node_tree and "Face Diffuse" in mat.node_tree.nodes and mat.node_tree.nodes["Face Diffuse"].image:
                        # No reutilizar el datablock del diffuse: _configure_outline_mat_nodes
                        # lo fuerza a Non-Color y contaminaria el nodo Face_D, que debe
                        # quedar sRGB + Channel Packed. Copia dedicada Non-Color.
                        id_img = create_outline_image_copy(
                            mat.node_tree.nodes["Face Diffuse"].image, 'Non-Color', '_outline_id')

                if any(ign in base_part.lower() for ign in ["alpha", "touming", "transparency", "fur", "flur"]):
                    # Masked cards have no solid inverted hull. In particular,
                    # don't clone Alpha's opaque outline onto Alpha02.
                    continue

                outline_mat_name = f"WW - Outlines {base_part}{version} {char_name}" if version else f"WW - Outlines {base_part} {char_name}"
                part_ol_mat = bpy.data.materials.get(outline_mat_name)
                if not part_ol_mat:
                    part_ol_mat = base_outline_mat.copy()
                    part_ol_mat.name = outline_mat_name
                    part_ol_mat.use_fake_user = True
                from setup_wizard.materials.scope import record_template_materials
                record_template_materials([outline_mat_name])
                d_img = None
                diff_node = (
                    mat.node_tree.nodes.get("Base Color")
                    or mat.node_tree.nodes.get("Hair Diffuse")
                    or mat.node_tree.nodes.get("Bangs Diffuse")
                    or mat.node_tree.nodes.get("Face Diffuse")
                    or mat.node_tree.nodes.get("Body Diffuse")
                )
                if diff_node and diff_node.image:
                    d_img = diff_node.image

                ftm_img = None
                mat_ftm_node = mat.node_tree.nodes.get("FTM") or mat.node_tree.nodes.get("Texture_FTM")
                if mat_ftm_node and mat_ftm_node.image:
                    ftm_img = mat_ftm_node.image
                elif d_img:
                    ftm_img = d_img

                _configure_outline_mat_nodes(part_ol_mat, ld_img, id_img, d_img=d_img, ftm_img=ftm_img)

        try:
            from setup_wizard.character_custom_setups import run_character_setup_stage
            run_character_setup_stage(
                "after_materials",
                context=self.context,
                game_type=GameType.WUTHERING_WAVES.name,
                char_dir=folder,
            )
        except Exception as exc_cs:
            print(f"[WW TEXTURES] Notice in character custom setup (after_materials): {exc_cs}")

        self.blender_operator.report({'INFO'}, 'Successfully imported and assigned Wuthering Waves textures!')
        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx, 
            self.blender_operator.invoker_type, 
            file_path_to_cache=folder,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=self.blender_operator.game_type,
        )


class ArknightsEndfieldTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator: Operator, context: Context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled
        folder = getattr(self.blender_operator, 'file_directory', None) \
            or get_cache(cache_enabled).get('arknights_endfield_folder_file_path') \
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) \
            or (os.path.dirname(self.blender_operator.filepath) if getattr(self.blender_operator, 'filepath', None) else None) \
            or get_active_character_directory() \
            or self.context.scene.get("setup_wizard_imported_model_dir")

        if not folder or not os.path.isdir(folder):
            self.blender_operator.report({'WARNING'}, f"Folder '{folder}' does not exist.")
            return

        fix_missing_textures(folder)

        # 1. Scan texture files
        texture_file_map = {}
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
            if "__MACOSX" in root:
                continue
            for f in sorted(files, key=str.casefold):
                if f.startswith("._") or f.startswith("."):
                    continue
                if f.lower().endswith(('.png', '.tga', '.jpg', '.jpeg', '.dds', '.tif', '.tiff', '.bmp', '.webp')):
                    full_p = os.path.join(root, f)
                    texture_file_map[f.lower()] = full_p
                    stem = os.path.splitext(f)[0].lower()
                    texture_file_map[stem] = full_p

        # 2. Parse JSON files in Materials/ or character folder if present
        json_tex_mappings = {}
        for root, dirs, files in os.walk(folder):
            dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
            if "__MACOSX" in root:
                continue
            for f in sorted(files, key=str.casefold):
                if f.startswith("._") or f.startswith("."):
                    continue
                if f.lower().endswith('.json'):
                    try:
                        with open(os.path.join(root, f), 'r', encoding='utf-8') as jf:
                            data = json.load(jf)
                            tex_envs = data.get('m_SavedProperties', {}).get('m_TexEnvs', {})
                            mat_stem = os.path.splitext(f)[0].lower()
                            json_tex_mappings[mat_stem] = {}
                            for prop_k, prop_v in tex_envs.items():
                                t_name = prop_v.get('m_Texture', {}).get('Name')
                                if t_name:
                                    json_tex_mappings[mat_stem][prop_k] = t_name
                    except Exception:
                        pass

        # 3. Match and assign textures to image nodes in all materials
        for mat in iter_scoped_materials():
            if not mat.use_nodes or not mat.node_tree:
                continue
            mat_name = mat.name.lower()
            if mat_name.startswith('__raw_fbx_'):
                continue

            for node in mat.node_tree.nodes:
                if node.type != 'TEX_IMAGE':
                    continue

                label_key = (node.label or node.name or "").lower().strip()
                matched_path = None

                # JSON mapping lookup
                clean_mat_name = mat_name.split('.')[0].replace('__raw_fbx_', '').lower()
                for j_mat, props in json_tex_mappings.items():
                    j_clean = j_mat.lower()
                    if j_clean in clean_mat_name or clean_mat_name in j_clean or ('brow' in clean_mat_name and 'brow' in j_clean) or ('hairshadow' in clean_mat_name and 'hairshadow' in j_clean):
                        for prop_name, tex_val in props.items():
                            prop_low = prop_name.lower()
                            tex_val_low = tex_val.lower()
                            if ('base' in prop_low or 'maintex' in prop_low or 'blend' in prop_low) and (label_key.endswith('_d') or 'diffuse' in label_key or 'hairshadow' in label_key or 'eyeshadow' in label_key or 'image texture' in label_key):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('bump' in prop_low or 'normal' in prop_low) and label_key.endswith('_n'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('param' in prop_low or 'metallicgloss' in prop_low) and label_key.endswith('_p'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('emission' in prop_low or 'emissive' in prop_low) and label_key.endswith('_e'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('mask' in prop_low or 'disturb' in prop_low) and (label_key.endswith('_m') or 'image texture' in label_key):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('splitnormal' in prop_low) and label_key.endswith('_hn'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('stroke' in prop_low or 'outlinemask' in prop_low) and label_key.endswith('_st'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('specramp' in prop_low) and label_key.endswith('_rs'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                            elif ('difframp' in prop_low) and label_key.endswith('_rd'):
                                if tex_val_low in texture_file_map:
                                    matched_path = texture_file_map[tex_val_low]
                                    break
                        if matched_path:
                            break

                # Label / node key pattern matching
                if not matched_path and label_key:
                    search_keys = [label_key]
                    if label_key == 'iris_01_d':
                        search_keys.append('eye_01_d')

                    if any(k in clean_mat_name for k in ['brow', 'eyebrow']) and any(k in label_key for k in ['face_01_d', 'image texture']):
                        search_keys.extend(['face_01_d', 'face_d', '_face_01_d'])

                    if 'hairshadow' in label_key or 'hairshadow' in clean_mat_name:
                        search_keys.extend(['hairshadow', 'hair_shadow', 'shadow_01'])
                    if 'eyeshadow' in label_key or 'eyeshadow' in clean_mat_name:
                        search_keys.extend(['eyeshadow', 'eye_shadow', 'eyewhiteshadow'])

                    if 'cloth_03' in mat_name and 'cloth_01' in label_key:
                        search_keys.insert(0, label_key.replace('cloth_01', 'cloth_03'))
                    elif 'cloth_04' in mat_name and 'cloth_02' in label_key:
                        search_keys.insert(0, label_key.replace('cloth_02', 'cloth_04'))

                    for k_search in search_keys:
                        for tf_name, tf_path in texture_file_map.items():
                            if k_search in tf_name:
                                matched_path = tf_path
                                break
                        if matched_path:
                            break

                    if not matched_path and label_key.endswith('_hn'):
                        stem = label_key[:-3]
                        for tf_name, tf_path in texture_file_map.items():
                            if stem in tf_name and ('_hn' in tf_name or '_n.' in tf_name):
                                matched_path = tf_path
                                break

                # Load and assign image
                if matched_path and os.path.isfile(matched_path):
                    img_name = os.path.basename(matched_path)
                    img = load_or_get_image(matched_path, img_name)
                    if img:
                        node.image = img
                        img.alpha_mode = 'CHANNEL_PACKED'
                        if any(x in label_key or x in img.name.lower() for x in ['_n.', '_n_', '_hn', '_m.', '_m_', '_rs', '_p.', '_p_', '_sdf', '_st', '_cm_m', '_hl_m', '_lut']):
                            try:
                                img.colorspace_settings.name = 'Non-Color'
                            except Exception:
                                pass
                        else:
                            try:
                                img.colorspace_settings.name = 'sRGB'
                            except Exception:
                                pass

        # 3.5 Update common textures in internal shader node groups if available in character folder
        for ng in iter_scoped_node_groups():
            if ng.type == 'SHADER':
                for node in ng.nodes:
                    if node.type == 'TEX_IMAGE' and node.image:
                        img_lower = node.image.name.lower()
                        for tf_name, tf_path in texture_file_map.items():
                            core_name = os.path.splitext(os.path.basename(tf_path))[0].lower()
                            if core_name in img_lower or img_lower.startswith(core_name):
                                cur_img = load_or_get_image(tf_path)
                                if cur_img:
                                    node.image = cur_img
                                    cur_img.alpha_mode = 'CHANNEL_PACKED'
                                    if any(x in img_lower for x in ['_sdf', '_cm_m', '_hl_m', '_lut', '_rs', '_rd', '_n.', '_hn']):
                                        try:
                                            cur_img.colorspace_settings.name = 'Non-Color'
                                        except Exception:
                                            pass
                                break

        # 4. Apply material JSON properties and transparency settings
        try:
            from setup_wizard.materials.texture_import_setup.material_default_value_setters import ArknightsEndfieldMaterialDefaultValueSetter
            ArknightsEndfieldMaterialDefaultValueSetter(folder).set_default_values()
        except Exception as e:
            print(f"[AKE SETUP] JSON properties setter notice: {e}")

        self.blender_operator.report({'INFO'}, 'Successfully imported and assigned Arknights: Endfield textures!')
        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx, 
            self.blender_operator.invoker_type, 
            file_path_to_cache=folder,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=self.blender_operator.game_type,
        )


'''
Honkai Impact 3rd Texture Importer Facade
'''
class HonkaiImpact3rdTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    @staticmethod
    def _extract_json_tex_envs(json_data):
        tex_map = {}
        if not isinstance(json_data, dict):
            return tex_map
        saved = json_data.get("m_SavedProperties") or {}
        tex_envs = saved.get("m_TexEnvs")
        if isinstance(tex_envs, dict):
            for k, v in tex_envs.items():
                if isinstance(v, dict):
                    tex_info = v.get("m_Texture") or {}
                    t_name = tex_info.get("Name") or ""
                    if t_name:
                        tex_map[k] = t_name
        elif isinstance(tex_envs, list):
            for entry in tex_envs:
                if isinstance(entry, dict):
                    k = entry.get("Key") or entry.get("first")
                    v = entry.get("Value") or entry.get("second") or {}
                    if k and isinstance(v, dict):
                        tex_info = v.get("m_Texture") or {}
                        t_name = tex_info.get("Name") or ""
                        if t_name:
                            tex_map[k] = t_name
        # Simplified Unity Shader Extractor format ("textures" list)
        simple_textures = json_data.get("textures")
        if isinstance(simple_textures, list):
            for entry in simple_textures:
                if not isinstance(entry, dict):
                    continue
                if entry.get("empty"):
                    continue
                slot = entry.get("slot")
                if not slot:
                    continue
                f_path = entry.get("file") or ""
                t_name = os.path.splitext(os.path.basename(f_path))[0] if f_path else (entry.get("name") or "")
                if t_name and slot not in tex_map:
                    tex_map[slot] = t_name
        return tex_map

    def import_textures(self):
        import json
        cache_enabled = self.context.window_manager.cache_enabled if hasattr(self.context, 'window_manager') and hasattr(self.context.window_manager, 'cache_enabled') else True
        directory = (
            getattr(self.blender_operator, 'file_directory', None)
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH)
            or (os.path.dirname(self.blender_operator.filepath) if hasattr(self.blender_operator, 'filepath') and self.blender_operator.filepath else None)
            or get_active_character_directory()
        )

        if not directory or not os.path.isdir(directory):
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.HONKAI_IMPACT_3RD.name,
            )
            return {'FINISHED'}

        search_roots = [os.path.normpath(directory)]
        parent_dir = os.path.dirname(os.path.normpath(directory))
        if parent_dir and os.path.isdir(parent_dir) and os.path.basename(os.path.normpath(directory)).lower() in (
            'textures', 'texture', 'texture2d', 'materials', 'material', 'images'
        ):
            if parent_dir not in search_roots:
                search_roots.insert(0, parent_dir)
        scene_model_dir = bpy.context.scene.get("setup_wizard_imported_model_dir") if hasattr(bpy.context, "scene") and bpy.context.scene else None
        if scene_model_dir and os.path.isdir(scene_model_dir):
            norm_scene_dir = os.path.normpath(scene_model_dir)
            if norm_scene_dir not in search_roots:
                search_roots.insert(0, norm_scene_dir)

        for r_dir in search_roots:
            fix_missing_textures(r_dir)

        image_exts = ('.png', '.tga', '.dds', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.webp')
        texture_file_map = {}
        material_json_map = {}
        for base_dir in search_roots:
            for root, dirs, files in os.walk(base_dir):
                dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
                if "__MACOSX" in root:
                    continue
                for f in sorted(files, key=str.casefold):
                    if f.startswith("._") or f.startswith("."):
                        continue
                    f_low = f.lower()
                    full_p = os.path.normpath(os.path.join(root, f))
                    if f_low.endswith(image_exts):
                        clean_name = os.path.splitext(f)[0].lower()
                        texture_file_map[clean_name] = full_p
                        texture_file_map[f_low] = full_p
                    elif f_low.endswith('.json'):
                        stem = os.path.splitext(f)[0].lower()
                        try:
                            with open(full_p, 'r', encoding='utf-8') as jf:
                                jdata = json.load(jf)
                            if isinstance(jdata, dict) and (
                                "m_SavedProperties" in jdata
                                or any(k in jdata for k in ("floats", "colors", "textures", "keywords"))
                            ):
                                if stem not in material_json_map:
                                    material_json_map[stem] = jdata
                                m_name = (jdata.get("m_Name") or jdata.get("name") or "").lower()
                                if m_name and m_name not in material_json_map:
                                    material_json_map[m_name] = jdata
                            elif isinstance(jdata, list):
                                for entry in jdata:
                                    if isinstance(entry, dict) and any(
                                        k in entry for k in ("m_SavedProperties", "floats", "colors", "textures", "keywords")
                                    ):
                                        m_name = (entry.get("m_Name") or entry.get("name") or "").lower()
                                        if m_name and m_name not in material_json_map:
                                            material_json_map[m_name] = entry
                        except Exception:
                            pass

        def load_img(fpath, colorspace='sRGB'):
            if not fpath or not os.path.isfile(fpath):
                return None
            fname = os.path.basename(fpath)
            img = load_or_get_image(fpath, fname)
            if img:
                img.alpha_mode = 'CHANNEL_PACKED'
                try:
                    img.colorspace_settings.name = colorspace
                except Exception:
                    pass
            return img

        def resolve_tex_by_name(tex_name, colorspace='sRGB'):
            if not tex_name:
                return None
            key = os.path.splitext(tex_name)[0].lower()
            if key in texture_file_map:
                return load_img(texture_file_map[key], colorspace)
            return None

        # Pre-locate global facemap texture if present in character folder
        global_facemap_img = None
        for k, p in texture_file_map.items():
            if 'facemap' in k:
                global_facemap_img = load_img(p, 'Non-Color')
                break

        for mat in iter_scoped_materials():
            if not mat.use_nodes or not mat.node_tree:
                continue
            m_low = mat.name.lower()
            if 'impacttoon' not in m_low and not m_low.startswith('hoyoverse -') and not m_low.startswith('mihoyo -'):
                continue
            if m_low in ('impacttoon - base', 'impacttoon - face', 'impacttoon - hair', 'impacttoon - eye', 'impacttoon - outlines'):
                continue

            orig_m = (mat.get("_original_material_name") or mat.name.replace("ImpactToon - ", "").replace(" Outlines", "")).strip()
            orig_low = orig_m.lower()

            is_face = ('face' in orig_low and 'dualface' not in orig_low) or any(
                n.type == 'GROUP' and n.node_tree and 'ImpactToon - Face' in n.node_tree.name
                for n in mat.node_tree.nodes
            )
            part_key = 'face' if is_face else \
                       'eyeshadow' if ('eyeshadow' in orig_low or 'shadow_eye' in orig_low) else \
                       'hair' if 'hair' in orig_low else \
                       'eye' if 'eye' in orig_low else \
                       'body' if 'body' in orig_low else orig_low.split('_')[-1]

            jdata = material_json_map.get(orig_low)
            if not jdata:
                for jk, jv in material_json_map.items():
                    if jk == orig_low or jk.endswith(f"_{part_key}"):
                        jdata = jv
                        break
            tex_envs = self._extract_json_tex_envs(jdata) if jdata else {}

            # 1. Match Color/Diffuse (_MainTex / _EyeMainTex / _DiffuseTex1 / BaseColor role)
            diff_img = (
                resolve_tex_by_name(tex_envs.get("_MainTex"), 'sRGB')
                or resolve_tex_by_name(tex_envs.get("_EyeMainTex"), 'sRGB')
                or resolve_tex_by_name(tex_envs.get("_DiffuseTex1"), 'sRGB')
                or resolve_tex_by_name(tex_envs.get("_BaseMap"), 'sRGB')
            )
            if not diff_img and jdata and isinstance(jdata.get("textures"), list):
                for _t_entry in jdata["textures"]:
                    if isinstance(_t_entry, dict) and not _t_entry.get("empty") and _t_entry.get("role") == "BaseColor":
                        _t_slot = _t_entry.get("slot")
                        if _t_slot and _t_slot in tex_envs:
                            diff_img = resolve_tex_by_name(tex_envs.get(_t_slot), 'sRGB')
                            if diff_img:
                                break
            if not diff_img and not jdata:
                orig_tex = mat.get('_original_fbx_texture')
                if orig_tex:
                    diff_img = resolve_tex_by_name(orig_tex, 'sRGB')
            if not diff_img and not jdata:
                for k, p in texture_file_map.items():
                    if part_key in k and any(x in k for x in ['color', 'diffuse']) and not any(x in k for x in ['lightmap', 'facemap', 'ramp', 'normal', 'mask']):
                        diff_img = load_img(p, 'sRGB')
                        break

            # 2. Match Lightmap (_LightMapTex)
            lm_img = resolve_tex_by_name(tex_envs.get("_LightMapTex"), 'Non-Color')
            if not lm_img and ("_LightMapTex" not in tex_envs if jdata else True):
                if diff_img:
                    d_stem = os.path.splitext(diff_img.name)[0].lower()
                    for pat in ['_color', '_diffuse']:
                        if pat in d_stem:
                            lm_stem = d_stem.replace(pat, '_lightmap')
                            if lm_stem in texture_file_map:
                                lm_img = load_img(texture_file_map[lm_stem], 'Non-Color')
                                break
                if not lm_img and part_key in ('body', 'hair', 'face', 'eye'):
                    for k, p in texture_file_map.items():
                        if f"_{part_key}_" in f"_{k}_" and 'lightmap' in k:
                            lm_img = load_img(p, 'Non-Color')
                            break

            # 3. Match FaceMap (_FaceMapTex) and Expression Colormask (_FacExpTex) for Face
            fm_img = None
            exp_img = None
            if is_face:
                fm_img = resolve_tex_by_name(tex_envs.get("_FaceMapTex"), 'Non-Color') or global_facemap_img
                exp_img = (
                    resolve_tex_by_name(tex_envs.get("_FaceExpTex"), 'Non-Color')
                    or resolve_tex_by_name(tex_envs.get("_FacExpTex"), 'Non-Color')
                    or resolve_tex_by_name(tex_envs.get("_ColorMaskTex"), 'Non-Color')
                )
                if not exp_img:
                    for k, p in texture_file_map.items():
                        if 'colormask' in k or 'exptex' in k or 'facexp' in k:
                            exp_img = load_img(p, 'Non-Color')
                            break

                # Assign FaceMap to _FaceMap node group
                if fm_img:
                    fm_ng = bpy.data.node_groups.get('_FaceMap')
                    if fm_ng:
                        for fn in fm_ng.nodes:
                            if fn.type == 'TEX_IMAGE':
                                fn.image = fm_img
                    for n in mat.node_tree.nodes:
                        if n.type == 'GROUP' and n.node_tree:
                            sub_fm = n.node_tree.nodes.get('Group')
                            if sub_fm and sub_fm.type == 'GROUP' and sub_fm.node_tree:
                                for fn in sub_fm.node_tree.nodes:
                                    if fn.type == 'TEX_IMAGE':
                                        fn.image = fm_img

            tex2_img = None
            if (
                diff_img
                and jdata
                and tex_envs.get("_MainTex2")
                and str(jdata.get("renderType", "")).lower() != "transparent"
                and "dualface" not in str(jdata.get("shader", "")).lower()
            ):
                tex2_img = resolve_tex_by_name(tex_envs.get("_MainTex2"), 'sRGB')

            # Assign to material nodes
            sh_node = mat.node_tree.nodes.get('Group.005') or mat.node_tree.nodes.get('Outlines')
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    n_label = (node.label or node.name).lower()
                    n_name = node.name.lower()
                    if n_name in ('hi3_maintex2',):
                        continue
                    if n_name in ('image texture.001', 'outline_diffuse') or ('maintex' in n_label or 'diffuse' in n_label or 'color' in n_label) and 'lightmap' not in n_label and 'exp' not in n_label:
                        if diff_img:
                            node.image = diff_img
                            if tex2_img and sh_node and '_MainTex' in sh_node.inputs and n_name != 'outline_diffuse':
                                tex2_node = mat.node_tree.nodes.get('HI3_MainTex2')
                                if tex2_node is None:
                                    tex2_node = mat.node_tree.nodes.new('ShaderNodeTexImage')
                                    tex2_node.name = 'HI3_MainTex2'
                                    tex2_node.label = 'MainTex2 (Cloth Overlay)'
                                    tex2_node.location = (node.location.x, node.location.y - 320)
                                tex2_node.image = tex2_img
                                mix_node = mat.node_tree.nodes.get('HI3_MainTex2_Blend')
                                if mix_node is None:
                                    mix_node = mat.node_tree.nodes.new('ShaderNodeMix')
                                    mix_node.name = 'HI3_MainTex2_Blend'
                                    mix_node.data_type = 'RGBA'
                                    mix_node.blend_type = 'MIX'
                                    mix_node.clamp_factor = True
                                    mix_node.location = (node.location.x + 300, node.location.y - 120)
                                links = mat.node_tree.links
                                main_in = sh_node.inputs['_MainTex']
                                for l in list(main_in.links):
                                    links.remove(l)
                                links.new(tex2_node.outputs['Alpha'], mix_node.inputs['Factor'])
                                links.new(node.outputs['Color'], mix_node.inputs[6])
                                links.new(tex2_node.outputs['Color'], mix_node.inputs[7])
                                links.new(mix_node.outputs[2], main_in)
                        elif jdata:
                            # A JSON with no diffuse texture uses its solid _Color;
                            # do not borrow another part's texture (e.g. EyeShadow).
                            from setup_wizard.materials.material_data_import_setup.game_material_data_importers import HonkaiImpact3rdMaterialDataImporter
                            colors, _, _ = HonkaiImpact3rdMaterialDataImporter._extract_props(jdata)
                            color = colors.get('_Color', (1.0, 1.0, 1.0, 1.0))
                            node.image = None
                            if sh_node:
                                for socket_name, value in (('_MainTex', color), ('_MainTex Alpha', color[3])):
                                    socket = sh_node.inputs.get(socket_name)
                                    if socket:
                                        for link in list(socket.links):
                                            mat.node_tree.links.remove(link)
                                        socket.default_value = value
                    elif n_name in ('image texture', 'outline_lightmap') or ('lightmap' in n_label or 'lightmap' in n_name) and 'exp' not in n_label:
                        if lm_img:
                            node.image = lm_img
                        else:
                            node.image = None
                            if sh_node and '_LightmapColor' in sh_node.inputs:
                                for l in list(sh_node.inputs['_LightmapColor'].links):
                                    mat.node_tree.links.remove(l)
                                sh_node.inputs['_LightmapColor'].default_value = (0.0, 0.5, 0.0, 1.0)
                            if sh_node and '_LightmapAlpha' in sh_node.inputs:
                                for l in list(sh_node.inputs['_LightmapAlpha'].links):
                                    mat.node_tree.links.remove(l)
                                sh_node.inputs['_LightmapAlpha'].default_value = 0.0
                    elif is_face and (n_name == 'image texture.002' or 'exp' in n_label):
                        if exp_img:
                            node.image = exp_img
                        else:
                            node.image = None
                            if sh_node and '_ExpTex' in sh_node.inputs:
                                for l in list(sh_node.inputs['_ExpTex'].links):
                                    mat.node_tree.links.remove(l)
                                sh_node.inputs['_ExpTex'].default_value = (0.0, 0.0, 0.0, 1.0)

        try:
            from setup_wizard.materials.material_data_import_setup.game_material_data_importers import HonkaiImpact3rdMaterialDataImporter
            HonkaiImpact3rdMaterialDataImporter.apply_all_hi3_material_data(self.context, directory=directory)
        except Exception as e:
            print(f"[HI3 TEXTURES] Notice applying material data: {e}")

        self.blender_operator.report({'INFO'}, 'Successfully imported Honkai Impact 3rd textures!')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.HONKAI_IMPACT_3RD.name,
        )


'''
Honkai Nexus Anima Texture Importer Facade
'''
class HonkaiNexusAnimaTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        cache_enabled = self.context.window_manager.cache_enabled if hasattr(self.context, 'window_manager') and hasattr(self.context.window_manager, 'cache_enabled') else True
        directory = (
            getattr(self.blender_operator, 'file_directory', None)
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH)
            or (os.path.dirname(self.blender_operator.filepath) if hasattr(self.blender_operator, 'filepath') and self.blender_operator.filepath else None)
            or get_active_character_directory()
        )

        if not directory or not os.path.isdir(directory):
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx, 
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.HONKAI_NEXUS_ANIMA.name,
            )
            return {'FINISHED'}

        texture_importer_type = TextureImporterType.HSR_AVATAR
        texture_importer: GenshinTextureImporter = TextureImporterFactory.create(texture_importer_type, GameType.HONKAI_STAR_RAIL)
        from setup_wizard.utils.hna_material_utils import import_textures
        import_textures(self.blender_operator)

        self.blender_operator.report({'INFO'}, 'Imported Honkai Nexus Anima textures!')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.HONKAI_NEXUS_ANIMA.name
        )


class SilverPalaceTextureImporterFacade(GameTextureImporter):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def import_textures(self):
        from setup_wizard.utils.sp_material_utils import import_sp_textures, resolve_sp_character_dir
        cache_enabled = self.context.window_manager.cache_enabled
        directory = resolve_sp_character_dir(self.context, getattr(self.blender_operator, 'file_directory', None))
        if not directory or not os.path.isdir(directory):
            bpy.ops.genshin.import_textures(
                'INVOKE_DEFAULT',
                next_step_idx=self.blender_operator.next_step_idx,
                file_directory=self.blender_operator.file_directory,
                invoker_type=self.blender_operator.invoker_type,
                high_level_step_name=self.blender_operator.high_level_step_name,
                game_type=GameType.SILVER_PALACE.name,
            )
            return {'FINISHED'}

        count = import_sp_textures(self.context, directory=directory)
        self.blender_operator.report({'INFO'}, f'Imported Silver Palace textures for {count} material(s)!')
        if cache_enabled and directory:
            cache_using_cache_key(get_cache(cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, directory)

        NextStepInvoker().invoke(
            self.blender_operator.next_step_idx,
            self.blender_operator.invoker_type,
            file_path_to_cache=directory,
            high_level_step_name=self.blender_operator.high_level_step_name,
            game_type=GameType.SILVER_PALACE.name,
        )





