# Author: michael-gh1

from collections import defaultdict
from enum import auto
import bpy

from abc import ABC, abstractmethod
from bpy.types import Material

from setup_wizard.domain.shader_node_inputs import V4_PrimoToonShaderNodeInputNames, V1_HoYoToonShaderNodeInputNames
from setup_wizard.domain.shader_node_names import ShaderNodeNames, V4_PrimoToonShaderNodeNames, V1_HoYoToonShaderNodeNames
from setup_wizard.domain.shader_identifier_service import GenshinImpactShaders, ShaderIdentifierServiceFactory
from setup_wizard.domain.character_types import CharacterType
from setup_wizard.domain.game_types import GameType
from setup_wizard.domain.outline_material_data import OutlineMaterialGroup
from setup_wizard.domain.shader_material_names import V3_BonnyFestivityGenshinImpactMaterialNames, V4_PrimoToonGenshinImpactMaterialNames, V1_HoYoToonGenshinImpactMaterialNames
from setup_wizard.materials.defaults_store import set_socket_value_safe
from setup_wizard.materials.scope import iter_scoped_materials
from setup_wizard.utils.modifier_utils import set_modifier_property



class MaterialDataAppliersFactory:
    def create(game_type, material_data_parser, outline_material_group: OutlineMaterialGroup, character_type: CharacterType):
        if game_type == GameType.GENSHIN_IMPACT.name:
            shader_identifier_service = ShaderIdentifierServiceFactory.create(game_type)
            shader = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)
            if (outline_material_group.material is not None
                    and outline_material_group.material.get('_genshin_weapon_template')):
                return [GenshinWeaponMaterialDataApplier(material_data_parser, outline_material_group)]
            if character_type is CharacterType.GI_EQUIPMENT:
                if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER or \
                    shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER or \
                    shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                    return [
                        V2_WeaponMaterialDataApplier(material_data_parser, outline_material_group),  
                        V1_MaterialDataApplier(material_data_parser, outline_material_group),
                    ]
                elif shader is GenshinImpactShaders.V1_HOYOTOON_GENSHIN_IMPACT_SHADER:
                    return [
                        V1_HoYoToonMaterialDataApplier(material_data_parser, outline_material_group),
                    ]
                else:
                    return [
                        V4_MaterialDataApplier(material_data_parser, outline_material_group),
                        V2_WeaponMaterialDataApplier(material_data_parser, outline_material_group),
                        V1_MaterialDataApplier(material_data_parser, outline_material_group),
                    ]
            else:
                if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER or \
                    shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER or \
                    shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                    return [
                        V3_MaterialDataApplier(material_data_parser, outline_material_group),
                        V2_MaterialDataApplier(material_data_parser, outline_material_group), 
                        V1_MaterialDataApplier(material_data_parser, outline_material_group),
                    ]
                elif shader is GenshinImpactShaders.V1_HOYOTOON_GENSHIN_IMPACT_SHADER:
                    return [
                        V1_HoYoToonMaterialDataApplier(material_data_parser, outline_material_group),
                    ]
                else:
                    return [
                        V4_MaterialDataApplier(material_data_parser, outline_material_group),
                    ]
        elif game_type == GameType.HONKAI_STAR_RAIL.name:
            return [
                StellarToon_MaterialDataApplier(material_data_parser, outline_material_group),
                V2_HSR_MaterialDataApplier(material_data_parser, outline_material_group),
            ]
        elif game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            return []
        elif game_type == GameType.WUTHERING_WAVES.name:
            return []
        elif game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            return []
        elif game_type == GameType.HONKAI_IMPACT_3RD.name:
            return []
        elif game_type == GameType.HONKAI_NEXUS_ANIMA.name:
            return [
                V2_HSR_MaterialDataApplier(material_data_parser, outline_material_group),
                StellarToon_MaterialDataApplier(material_data_parser, outline_material_group),
            ]
        else:
            raise Exception(f'Unknown {GameType}: {game_type}')



class mTexEnvsKeys:
    def __init__(self, key, m_TexEnvs_key):
        self.key = key
        self.m_TexEnvs_key = m_TexEnvs_key


class MaterialDataApplier(ABC):
    outline_mapping = {
        '_OutlineColor': 'Outline Color 1',
        '_OutlineColor2': 'Outline Color 2',
        '_OutlineColor3': 'Outline Color 3',
        '_OutlineColor4': 'Outline Color 4',
        '_OutlineColor5': 'Outline Color 5'
    }

    # Tag stamped on outline materials while the diffuse fallback links below
    # are in place, so they can be removed again if outline colors show up.
    OUTLINE_DIFFUSE_FALLBACK_TAG = 'gacha_outline_diffuse_fallback'

    # Template sentinel outline colors (Outline Color 1..5). When every one of
    # these inputs still holds its template default after importing a JSON
    # without outline colors, the diffuse fallback may link them.
    OUTLINE_SENTINEL_SRGB_HEX = ('FF0000FF', 'E7FF00FF', '00FFAAFF', '00AAFFFF', 'E700FFFF')
    OUTLINE_SENTINEL_RAW_LINEAR = (
        (1.0, 0.0, 0.0, 1.0),
        (0.8, 1.0, 0.0, 1.0),
        (0.0, 1.0, 0.4, 1.0),
        (0.0, 0.4, 1.0, 1.0),
        (0.8, 0.0, 1.0, 1.0),
    )
    OUTLINE_SENTINEL_EPS = 0.01

    @staticmethod
    def _srgb_channel_to_linear(c):
        if c <= 0.04045:
            return c / 12.92
        return ((c + 0.055) / 1.055) ** 2.4

    @classmethod
    def _sentinel_rgba(cls, encoding):
        values = []
        for hex_color in cls.OUTLINE_SENTINEL_SRGB_HEX:
            channels = [int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6)]
            if encoding == 'linear':
                channels[:3] = [cls._srgb_channel_to_linear(c) for c in channels[:3]]
            values.append(tuple(channels))
        return tuple(values)

    def is_tooltip_TexEnv(self, tooltip):
        if not tooltip:
            return False
        tooltip_keys = tooltip.split(' ')
        if len(tooltip_keys) == 1:
            return False

        m_TexEnvs_key = tooltip_keys[1]
        if m_TexEnvs_key.startswith('(') and m_TexEnvs_key.endswith(')'):
            return True
        return False

    def get_TexEnv_Keys(self, tooltip):
        if not tooltip:
            return False
        tooltip_keys = tooltip.split(' ')
        if len(tooltip_keys) == 1:
            return False

        key = tooltip_keys[0]
        m_TexEnvs_key = tooltip_keys[1].replace('(', '').replace(')', '')
        
        return mTexEnvsKeys(key, m_TexEnvs_key)

    def has_normal_map(self, material_data_parser) -> bool:
        try:
            return bool(material_data_parser.m_texEnvs._BumpMap.get('m_Texture').get('Name'))
        except Exception:
            return False

    def set_toggle_normal_map(self, toggle_normal_map_input, value: bool) -> None:
        if toggle_normal_map_input:
            toggle_normal_map_input.default_value = value

    def has_lightmap_image(self) -> bool:
        try:
            mat = getattr(self, 'material', None)
            tree = getattr(mat, 'node_tree', None)
            if not tree:
                return False
            for node in tree.nodes:
                if node.type == 'TEX_IMAGE' and 'lightmap' in (getattr(node, 'name', '') or '').lower():
                    if getattr(node, 'image', None):
                        return True
            return False
        except Exception:
            return False

    def _write_socket(self, owner_id, socket, value) -> bool:
        return set_socket_value_safe(owner_id, socket, value, respect_locks=True)

    def set_toggle_lightmap_ao(self, toggle_lightmap_ao_input, value: bool) -> None:
        if toggle_lightmap_ao_input:
            self._write_socket(getattr(self, 'material', None), toggle_lightmap_ao_input, value)

    def is_not_using_eye_stencil(self) -> bool:
        return not [material for material in iter_scoped_materials() if material.name.endswith('_Mat_Pupil')]

    def set_use_eye_stencil(self, use_eye_stencil_input, value: bool) -> None:
        if use_eye_stencil_input:
            self._write_socket(getattr(self, 'material', None), use_eye_stencil_input, value)

    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup, outlines_node_tree_node_name):
        self.material_data_parser = material_data_parser
        self.material = outline_material_group.material
        self.outline_material = outline_material_group.outlines_material
        self.night_soul_outlines_material = outline_material_group.night_soul_outlines_material
        self.outlines_node_tree_node_name = outlines_node_tree_node_name
    
    @abstractmethod
    def set_up_mesh_material_data(self):
        raise NotImplementedError()

    def set_up_outline_material_data(self, body_part, file):
        pass

    def _get_outline_shader_node(self):
        if not self.outline_material or not self.outline_material.node_tree:
            return None
        nodes = self.outline_material.node_tree.nodes
        node = nodes.get(self.outlines_node_tree_node_name)
        if node:
            return node
        for n in nodes:
            if n.type == 'GROUP' and n.node_tree:
                nt_name = n.node_tree.name.lower()
                if 'outline' in nt_name:
                    return n
                if any('outline color' in inp.name.lower() for inp in n.inputs):
                    return n
        return None

    def _has_json_outline_colors(self):
        """Authored JSON colors take precedence even when they match the template."""
        parser = getattr(self, 'material_data_parser', None)
        if parser is None:
            return False
        keys = {'_OutlineColor'} | {f'_OutlineColor{i}' for i in range(9)}
        keys.update(key for key in self.outline_mapping if key.startswith('_OutlineColor'))
        return any(self.get_value_in_json_parser(parser, key) is not None for key in keys)

    def set_up_outline_colors(self):
        outline_node = self._get_outline_shader_node()
        if not outline_node or self.material_data_parser is None:
            return

        # This runs after the material JSON has been applied. Presence of an
        # authored color is decisive; comparing template defaults alone cannot
        # distinguish missing JSON colors from colors not imported yet.
        if self._has_json_outline_colors():
            self._clear_diffuse_outline_color_fallback(outline_node)
            self.apply_material_data(self.outline_mapping, outline_node.inputs)
            return

        if 'face' in (getattr(self.outline_material, 'name', '') or '').lower():
            self._clear_diffuse_outline_color_fallback(outline_node)
            return

        indexed = self._get_indexed_outline_color_inputs(outline_node)
        if self._defaults_match_sentinels(indexed):
            targets = [indexed[i] for i in (1, 2, 3, 4, 5)]
            if all(len(list(inp.links)) == 0 for inp in targets):
                self._apply_diffuse_outline_color_fallback(outline_node, targets)
            else:
                self._maintain_diffuse_outline_color_fallback(outline_node, targets)
        else:
            self._clear_diffuse_outline_color_fallback(outline_node)

    @staticmethod
    def _color_close(value, expected, eps=None):
        try:
            vals = tuple(float(v) for v in value)
        except Exception:
            return False
        if len(vals) < 4:
            return False
        tolerance = MaterialDataApplier.OUTLINE_SENTINEL_EPS if eps is None else eps
        return all(abs(a - b) <= tolerance for a, b in zip(vals[:4], expected))

    def _get_indexed_outline_color_inputs(self, outline_node):
        """'Outline Color' color inputs keyed by their trailing index."""
        indexed = {}
        for inp in self._outline_color_inputs(outline_node):
            try:
                idx = int(inp.name.split('Outline Color')[1].strip())
            except Exception:
                continue
            if idx not in indexed:
                indexed[idx] = inp
        return indexed

    @classmethod
    def _defaults_match_sentinels(cls, indexed):
        """True only when inputs 1..5 all hold exactly the template sentinel colors."""
        for key in (1, 2, 3, 4, 5):
            if key not in indexed:
                return False
        if all(cls._color_close(getattr(indexed[i], 'default_value', None), cls.OUTLINE_SENTINEL_RAW_LINEAR[i - 1], eps=cls.OUTLINE_SENTINEL_EPS) for i in (1, 2, 3, 4, 5)):
            return True
        for encoding in ('linear', 'srgb'):
            sentinels = cls._sentinel_rgba(encoding)
            if all(cls._color_close(getattr(indexed[i], 'default_value', None), sentinels[i - 1], eps=cls.OUTLINE_SENTINEL_EPS) for i in (1, 2, 3, 4, 5)):
                return True
        return False

    def _find_outline_diffuse_node(self, outline_tree):
        """Finds the diffuse image texture node in an outline material tree."""
        if outline_tree is None:
            return None
        try:
            nodes = list(outline_tree.nodes)
        except Exception:
            return None
        candidates = []
        for node in nodes:
            try:
                if getattr(node, 'type', '') != 'TEX_IMAGE':
                    continue
                node_id = ((getattr(node, 'name', '') or '') + ' ' + (getattr(node, 'label', '') or '')).lower()
            except Exception:
                continue
            if 'diffuse' not in node_id:
                continue
            if any(k in node_id for k in ['lightmap', 'normal', 'ramp', 'mask']):
                continue
            candidates.append(node)
        if not candidates:
            return None
        with_image = [n for n in candidates if getattr(n, 'image', None)]
        pool = with_image or candidates
        for node in pool:
            try:
                node_id = ((getattr(node, 'name', '') or '') + ' ' + (getattr(node, 'label', '') or '')).lower()
            except Exception:
                continue
            if 'outline' in node_id:
                return node
        return pool[0]

    def _mirror_main_diffuse_image(self, diffuse_node):
        """Shares the main material's diffuse image on an empty outline diffuse node."""
        try:
            main_tree = getattr(self.material, 'node_tree', None)
        except Exception:
            main_tree = None
        if main_tree is None or diffuse_node is None:
            return
        main_diffuse = self._find_outline_diffuse_node(main_tree)
        if main_diffuse is not None and getattr(main_diffuse, 'image', None):
            try:
                diffuse_node.image = main_diffuse.image
            except Exception:
                pass

    def _outline_color_inputs(self, outline_node):
        """All 'Outline Color' color inputs of an outline shader node."""
        found = []
        for inp in getattr(outline_node, 'inputs', []) or []:
            try:
                name = inp.name or ''
            except Exception:
                continue
            if not name.startswith('Outline Color'):
                continue
            socket_type = getattr(inp, 'type', '') or ''
            bl_idname = getattr(inp, 'bl_idname', '') or ''
            if socket_type == 'RGBA' or 'color' in bl_idname.lower():
                found.append(inp)
        return found

    def _get_fallback_diffuse_color_output(self):
        """Unhidden diffuse Color output with an image, or None.

        Uses the outline material's own diffuse node, mirroring the main
        material's diffuse image onto it when it has none.
        """
        outline_tree = getattr(self.outline_material, 'node_tree', None)
        if outline_tree is None:
            return None
        diffuse_node = self._find_outline_diffuse_node(outline_tree)
        if diffuse_node is None:
            return None
        if not getattr(diffuse_node, 'image', None):
            self._mirror_main_diffuse_image(diffuse_node)
        if not getattr(diffuse_node, 'image', None):
            print(f'[OUTLINES] No diffuse image for outline fallback on '
                  f'\'{getattr(self.outline_material, "name", "?")}\'; leaving outline colors untouched')
            return None
        try:
            outputs = diffuse_node.outputs
            color_out = outputs.get('Color') if hasattr(outputs, 'get') else None
            if color_out is None:
                color_out = outputs[0]
        except Exception:
            return None
        try:
            color_out.hide = False
        except Exception:
            pass
        return color_out

    def _link_diffuse_to_outline_input(self, color_out, inp):
        """Links the diffuse Color output to one outline color input. Returns True on success."""
        outline_tree = getattr(self.outline_material, 'node_tree', None)
        if outline_tree is None:
            return False
        try:
            inp.hide = False
        except Exception:
            pass
        try:
            for link in list(inp.links):
                outline_tree.links.remove(link)
        except Exception:
            pass
        try:
            outline_tree.links.new(color_out, inp)
            return True
        except Exception as ex:
            print(f'[OUTLINES] Notice linking diffuse to \'{getattr(inp, "name", "?")}\': {ex}')
            return False

    def _apply_diffuse_outline_color_fallback(self, outline_node, targets):
        """Fallback: drive every Outline Color input from the diffuse Color output.

        Only runs when all Outline Color inputs still hold exactly the
        template sentinel colors. Unhides the diffuse Color socket as needed
        before linking.
        """
        _ = outline_node
        color_out = self._get_fallback_diffuse_color_output()
        if color_out is None:
            return
        linked = 0
        for inp in targets:
            if self._link_diffuse_to_outline_input(color_out, inp):
                linked += 1
        if linked:
            try:
                self.outline_material[self.OUTLINE_DIFFUSE_FALLBACK_TAG] = True
            except Exception:
                pass
            print(f'[OUTLINES] Fallback: template sentinel outline colors found; linked diffuse Color to '
                  f'{linked} outline color input(s) on \'{getattr(self.outline_material, "name", "?")}\'')

    def _maintain_diffuse_outline_color_fallback(self, outline_node, targets):
        """Repairs fallback links left by a previous run (idempotency).

        Only touches unlinked inputs; anything the user wired manually is
        left alone. Runs only while the tag from a previous fallback is set.
        """
        _ = outline_node
        try:
            if not self.outline_material.get(self.OUTLINE_DIFFUSE_FALLBACK_TAG):
                return
        except Exception:
            return
        color_out = self._get_fallback_diffuse_color_output()
        if color_out is None:
            return
        for inp in targets:
            try:
                has_links = len(list(inp.links)) > 0
            except Exception:
                continue
            if not has_links:
                self._link_diffuse_to_outline_input(color_out, inp)

    def _clear_diffuse_outline_color_fallback(self, outline_node):
        """Removes fallback links so the current input values drive the outlines again."""
        try:
            if not self.outline_material.get(self.OUTLINE_DIFFUSE_FALLBACK_TAG):
                return
        except Exception:
            return
        outline_tree = getattr(self.outline_material, 'node_tree', None)
        if outline_tree is None:
            return
        diffuse = self._find_outline_diffuse_node(outline_tree)
        for inp in self._outline_color_inputs(outline_node):
            try:
                for link in list(inp.links):
                    try:
                        from_node = link.from_node
                    except Exception:
                        from_node = None
                    if from_node == diffuse and getattr(link.from_socket, 'name', '') == 'Color':
                        outline_tree.links.remove(link)
            except Exception:
                pass
        try:
            still_linked = any(link.from_node == diffuse and link.from_socket.name == 'Color'
                               for inp in self._outline_color_inputs(outline_node) for link in inp.links)
            if not still_linked and self.OUTLINE_DIFFUSE_FALLBACK_TAG in self.outline_material:
                del self.outline_material[self.OUTLINE_DIFFUSE_FALLBACK_TAG]
        except Exception:
            pass

    def apply_material_data(self, material_mapping, node_inputs):
        for material_json_name, material_node_name in material_mapping.items():
            material_node_names = material_node_name if type(material_node_name) is list else [material_node_name]

            for material_node_name in material_node_names:
                material_json_value = self.get_value_in_json_parser(self.material_data_parser, material_json_name)

                if material_json_value is None:  # explicitly check for None
                    self.__handle_material_value_not_found(material_json_name)
                    continue

                # StellarToon: handle two "Stockings Color" inputs in same shader node
                if material_node_name == 'Stockings Color':
                    stockings_color_inputs = [node_input for node_input in node_inputs if node_input.name == 'Stockings Color']
                    if len(stockings_color_inputs) > 1:
                        node_input = stockings_color_inputs[1]
                else:
                    node_input = node_inputs.get(material_node_name)
                    if node_input is None and material_node_name.startswith('Outline Color '):
                        # Handle 0-indexed vs 1-indexed fallback (e.g. Outline Color 0 <-> Outline Color 1)
                        try:
                            idx = int(material_node_name.split('Outline Color ')[1].strip())
                            for alt_idx in (idx + 1, idx - 1):
                                alt_name = f'Outline Color {alt_idx}'
                                if alt_name in node_inputs:
                                    node_input = node_inputs.get(alt_name)
                                    break
                        except Exception:
                            pass

                if node_input is None:
                    continue

                try:
                    # Convert to sRGB to Hex to RGB for Nya222 Shader 
                    # Currently it doesn't do a conversion from gamma-corrected RGB to linear color space
                    if type(self) is V2_HSR_MaterialDataApplier and type(material_json_value) is tuple:
                        material_json_value = self.convert_color_srgb_to_hex_to_rgb(material_json_value)
                    node_input.default_value = material_json_value
                except AttributeError as ex:
                    print(f'Did not find {material_node_name} in {self.material.name if self.material else "None"}/{self.outline_material.name if self.outline_material else "None"} material using {self} \
                        Falling back to next MaterialDataApplier version')
                    raise ex

    def get_value_in_json_parser(self, parser, key):
        m_floats = getattr(parser.m_floats, key, None)
        m_colors = getattr(parser.m_colors, key, None)
        m_texEnvs = getattr(parser.m_texEnvs, key, None)

        return m_floats if m_floats is not None else \
            m_colors if m_colors is not None else \
                m_texEnvs if m_texEnvs is not None else None

    def __handle_material_value_not_found(self, material_json_name):
        print(f'Info: Unable to find material data: {material_json_name} in selected JSON.')

    def convert_color_srgb_to_hex_to_rgb(self, material_json_value):
        r = material_json_value[0]
        g = material_json_value[1]
        b = material_json_value[2]
        a = material_json_value[3]

        hex_color = self.srgb_to_hex(r, g, b)
        r, g, b = self.hex_to_linear_rgb(hex_color)

        return (r, g, b, a)

    @staticmethod
    def hex_to_linear(val):
        val = int(val, 16) / 255.0
        if val <= 0.04045:
            return val / 12.92
        else:
            return ((val + 0.055) / 1.055) ** 2.4

    @staticmethod
    def hex_to_linear_rgb(hex_color):
        r = MaterialDataApplier.hex_to_linear(hex_color[1:3])
        g = MaterialDataApplier.hex_to_linear(hex_color[3:5])
        b = MaterialDataApplier.hex_to_linear(hex_color[5:7])
        return r, g, b

    @staticmethod
    def srgb_to_hex(r, g, b):
        def to_byte(val):
            val = min(max(0, val), 1)
            return int(val * 255)
        
        hex_color = "#{:02X}{:02X}{:02X}".format(to_byte(r), to_byte(g), to_byte(b))
        return hex_color

    def apply_highlight_color_from_pupil_json(self):
        """Apply _HighlightColor and _PackedHighlightRampTex from Pupil JSON to Highlight Multiply nodes."""
        if not self.material or 'pupil' not in self.material.name.lower():
            return
        hc = self.get_value_in_json_parser(self.material_data_parser, '_HighlightColor')
        if isinstance(hc, dict) and all(k in hc for k in ('r', 'g', 'b')):
            center_color = (float(hc['r']), float(hc['g']), float(hc['b']), float(hc.get('a', 1.0)))
        elif isinstance(hc, (list, tuple)) and len(hc) >= 3:
            center_color = (float(hc[0]), float(hc[1]), float(hc[2]), float(hc[3]) if len(hc) >= 4 else 1.0)
        else:
            center_color = None

        edge_color = self._sample_highlight_ramp_edge_color() or center_color
        if center_color is None and edge_color is None:
            return

        for mat in iter_scoped_materials():
            if not mat.name.lower().endswith('highlight') or not mat.use_nodes or not mat.node_tree:
                continue
            for node in mat.node_tree.nodes:
                if node.type == 'MIX' and getattr(node, 'data_type', None) == 'RGBA' and getattr(node, 'blend_type', None) == 'MULTIPLY':
                    target_color = edge_color if node.name == 'Mix.001' else (center_color or edge_color)
                    if target_color is None:
                        continue
                    for inp in node.inputs:
                        if inp.name == 'B' and inp.type == 'RGBA' and not inp.is_linked:
                            inp.default_value = target_color

    def _sample_highlight_ramp_edge_color(self):
        """Return the most saturated color from the top row of _PackedHighlightRampTex in linear RGB."""
        use_ramp = self.get_value_in_json_parser(self.material_data_parser, '_UseHighlightRamp')
        if not use_ramp:
            return None
        ramp_tex = self.get_value_in_json_parser(self.material_data_parser, '_PackedHighlightRampTex')
        if isinstance(ramp_tex, dict):
            tex_name = (ramp_tex.get('m_Texture') or {}).get('Name', '')
        elif isinstance(ramp_tex, str):
            tex_name = ramp_tex
        else:
            tex_name = ''
        if not tex_name:
            return None

        img = next(
            (i for i in bpy.data.images if i.name.rsplit('.', 1)[0].lower() == tex_name.lower()),
            None,
        )
        loaded_temp = False
        if img is None:
            import os
            from setup_wizard.import_order import get_active_character_directory
            char_dir = get_active_character_directory()
            if char_dir and os.path.isdir(char_dir):
                for root, _, files in os.walk(char_dir):
                    for fn in files:
                        if fn.rsplit('.', 1)[0].lower() == tex_name.lower() and fn.lower().endswith(('.png', '.tga', '.dds')):
                            img = bpy.data.images.load(os.path.join(root, fn))
                            loaded_temp = True
                            break
                    if img is not None:
                        break
        if img is None or not img.size[0] or not img.size[1]:
            return None

        try:
            w, h = img.size[0], img.size[1]
            px = img.pixels[:]
            y = max(0, h - 2)
            best_sat = 0.05
            best_rgb = None
            for x in range(w):
                idx = (y * w + x) * 4
                r, g, b = px[idx], px[idx + 1], px[idx + 2]
                sat = max(r, g, b) - min(r, g, b)
                if sat > best_sat:
                    best_sat = sat
                    best_rgb = (r, g, b)
            if best_rgb is None:
                return None

            def srgb_to_lin(c):
                return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

            return (srgb_to_lin(best_rgb[0]), srgb_to_lin(best_rgb[1]), srgb_to_lin(best_rgb[2]), 1.0)
        finally:
            if loaded_temp:
                bpy.data.images.remove(img)


class V1_MaterialDataApplier(MaterialDataApplier):
    local_material_mapping = {
        '_SpecMulti': 'Non-Metallic Specular Multiplier 1',
        '_SpecMulti2': 'Non-Metallic Specular Multiplier 2',
        '_SpecMulti3': 'Non-Metallic Specular Multiplier 3',
        '_SpecMulti4': 'Non-Metallic Specular Multiplier 4',
        '_SpecMulti5': 'Non-Metallic Specular Multiplier 5',
        '_Shininess': 'Non-Metallic Specular Shininess 1',
        '_Shininess2': 'Non-Metallic Specular Shininess 2',
        '_Shininess3': 'Non-Metallic Specular Shininess 3',
        '_Shininess4': 'Non-Metallic Specular Shininess 4',
        '_Shininess5': 'Non-Metallic Specular Shininess 5',
        '_MTMapLightColor': 'Metallic Light Color',
        '_MTMapDarkColor': 'Metallic Dark Color',
        '_MTShadowMultiColor': 'Metallic Shadow Multiply Color',
        '_MTMapTileScale': 'Metallic Map Tile Scale',
        '_MTMapBrightness': 'Metallic Brightness',
        '_MTSpecularColor': 'Metallic Specular Color',
        '_MTSpecularScale': 'Metallic Specular Scale',
        '_MTShininess': 'Metallic Specular Shininess',
        '_ShadowRampWidth': 'Ramp Width *NdotL only* *Ramp only*'
    }

    global_material_mapping = {
        '_MTUseSpecularRamp': 'Use Specular Ramp?',
        '_FaceBlushColor': 'Blush Color',
    }

    shader_node_tree_node_name = 'Group.001'
    global_node_group_node_name = 'Group Output'
    outlines_node_tree_node_name = 'Group.002'

    def __init__(self, material_data_parser, material: Material):
        super().__init__(material_data_parser, material, self.outlines_node_tree_node_name)

    def set_up_mesh_material_data(self):
        if 'Face' not in self.material.name:
            shader_node_tree_inputs = self.material.node_tree.nodes[self.shader_node_tree_node_name].inputs

            super().apply_material_data(
                self.local_material_mapping,
                shader_node_tree_inputs,
            )

        if 'Body' in self.material.name:
            global_material_properties_node_inputs = \
                bpy.data.node_groups["GLOBAL MATERIAL PROPERTIES"].nodes[self.global_node_group_node_name].inputs

            super().apply_material_data(
                self.global_material_mapping,
                global_material_properties_node_inputs,
            )


class V2_MaterialDataApplier(MaterialDataApplier):
    local_material_mapping = {
        '_FaceBlushColor': 'Face Blush Color',
        '_FaceBlushStrength': 'Face Blush Strength',
        # '_FaceMapSoftness': 'Face Shadow Softness',  # material data values are either 0.001 or 1E-06
        "_EmissionColor_MHY": "Emission Tint",
        "_UseMaterial2": 'Use Material 2',
        "_UseMaterial3": 'Use Material 3',
        "_UseMaterial4": 'Use Material 4',
        "_UseMaterial5": 'Use Material 5',
        '_UseBumpMap': 'Use Normal Map',
        '_ShadowRampWidth': 'Shadow Ramp Width',
        "_ShadowTransitionRange": 'Shadow Transition Range',
        "_ShadowTransitionRange2": 'Shadow Transition Range 2',
        "_ShadowTransitionRange3": 'Shadow Transition Range 3',
        "_ShadowTransitionRange4": 'Shadow Transition Range 4',
        "_ShadowTransitionRange5": 'Shadow Transition Range 5',
        "_ShadowTransitionSoftness": 'Shadow Transition Softness',
        "_ShadowTransitionSoftness2": 'Shadow Transition Softness 2',
        "_ShadowTransitionSoftness3": 'Shadow Transition Softness 3',
        "_ShadowTransitionSoftness4": 'Shadow Transition Softness 4',
        "_ShadowTransitionSoftness5": 'Shadow Transition Softness 5',
        '_MetalMaterial': 'Enable Metallics?',
        '_MTMapBrightness': 'Metallic Matcap Brightness',
        '_MTMapTileScale': 'Metallic Matcap Tile Scale',
        '_MTMapLightColor': 'Metallic Matcap Light Color',
        '_MTMapDarkColor': 'Metallic Matcap Dark Color',
        '_MTShadowMultiColor': 'Metallic Matcap Shadow Multiply Color',
        '_Shininess': 'Shininess',
        '_Shininess2': 'Shininess 2',
        '_Shininess3': 'Shininess 3',
        '_Shininess4': 'Shininess 4',
        '_Shininess5': 'Shininess 5',
        '_SpecMulti': 'Specular Multiplier',
        '_SpecMulti2': 'Specular Multiplier 2',
        '_SpecMulti3': 'Specular Multiplier 3',
        '_SpecMulti4': 'Specular Multiplier 4',
        '_SpecMulti5': 'Specular Multiplier 5',
        '_SpecularColor': 'Specular Color',
        '_MTShininess': 'Metallic Specular Shininess',
        '_MTSpecularScale': 'Metallic Specular Scale',
        '_MTSpecularAttenInShadow': 'Metallic Specular Attenuation',
        '_MTSharpLayerOffset': 'Metallic Specular Sharp Layer Offset',
        '_MTSpecularColor': 'MT Specular Color',
        '_MTSharpLayerColor': 'MT Sharp Layer Color',
        '_MTUseSpecularRamp': 'Use Specular Ramp',
        '_CoolShadowMultColor': 'Nighttime Shadow Color',
        '_CoolShadowMultColor2': 'Nighttime Shadow Color 2',
        '_CoolShadowMultColor3': 'Nighttime Shadow Color 3',
        '_CoolShadowMultColor4': 'Nighttime Shadow Color 4',
        '_CoolShadowMultColor5': 'Nighttime Shadow Color 5',
        '_FirstShadowMultColor': 'Daytime Shadow Color',
        '_FirstShadowMultColor2': 'Daytime Shadow Color 2',
        '_FirstShadowMultColor3': 'Daytime Shadow Color 3',
        '_FirstShadowMultColor4': 'Daytime Shadow Color 4',
        '_FirstShadowMultColor5': 'Daytime Shadow Color 5',
        '_UseShadowRamp': 'Use Shadow Ramp',
        '_UseLightMapColorAO': 'Use Lightmap AO',
        '_UseVertexColorAO': 'Use Vertex Color AO',
    }

    shader_node_tree_node_name = 'Group.006'
    outlines_node_tree_node_name = 'Group.006'

    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup, outlines_node_tree_node_name=None):
        if outlines_node_tree_node_name:
            self.outlines_node_tree_node_name = outlines_node_tree_node_name
        super().__init__(material_data_parser, outline_material_group, self.outlines_node_tree_node_name)

    def set_up_mesh_material_data(self):
        self.apply_highlight_color_from_pupil_json()
        base_material_shader_node_tree_inputs = self.material.node_tree.nodes[self.shader_node_tree_node_name].inputs
        outline_material_shader_node_tree_inputs = self.outline_material.node_tree.nodes[self.shader_node_tree_node_name].inputs

        super().apply_material_data(
            self.local_material_mapping,
            base_material_shader_node_tree_inputs,
        )
        self.set_up_alpha_options_material_data(base_material_shader_node_tree_inputs)
        self.set_up_alpha_options_material_data(outline_material_shader_node_tree_inputs, outlines_alpha_only=True)

        super().apply_material_data(
            self.local_material_mapping,
            outline_material_shader_node_tree_inputs
        )

    # We should consider abstracting this logic if we need to add additional logic for other material data values
    def set_up_alpha_options_material_data(self, node_inputs, outlines_alpha_only=False, _MainTexAlphaUse_mapping=None):
        _MainTexAlphaUse_name = '_MainTexAlphaUse'
        _MainTexAlphaUse_mapping = _MainTexAlphaUse_mapping if _MainTexAlphaUse_mapping else {
            0: {
                "Use Alpha": 0,
                "0 = Emission, 1 = Transparency": 0
            },
            1: {
                "Use Alpha": 1,
                "0 = Emission, 1 = Transparency": 1
            },
            2: {
                "Use Alpha": 1,
                "0 = Emission, 1 = Transparency": 0
            },
            3: {},
        }

        _MainTexAlphaUse_value_raw = self.get_value_in_json_parser(self.material_data_parser, _MainTexAlphaUse_name)
        if _MainTexAlphaUse_value_raw is None:  # explicitly check for None before casting to int
            self.__handle_material_value_not_found(_MainTexAlphaUse_name)
            return

        _MainTexAlphaUse_value = int(_MainTexAlphaUse_value_raw)
        if self.material and any(k in self.material.name.lower() for k in ('eye_eff', 'eyestar')) and _MainTexAlphaUse_value == 2:
            _MainTexAlphaUse_value = 1
        equipment_opaque = False
        if self.material and self.material.get('_genshin_equipment'):
            mode = self.get_value_in_json_parser(self.material_data_parser, '_Mode')
            alpha_test = self.get_value_in_json_parser(self.material_data_parser, '_UseAlphaTest')
            equipment_opaque = mode == 0 and not alpha_test and _MainTexAlphaUse_value == 1
            if equipment_opaque:
                _MainTexAlphaUse_value = 0
        _MainTexAlphaUse_material_node_dict = _MainTexAlphaUse_mapping.get(_MainTexAlphaUse_value)

        if outlines_alpha_only and _MainTexAlphaUse_value != 1 and not equipment_opaque:
            # For outlines ignore 0, 2
            # Only apply material data if it's 1
            return

        for material_node_name, material_json_value in _MainTexAlphaUse_material_node_dict.items():
            node_input = node_inputs.get(material_node_name)
            if not node_input:
                continue
            try:
                if type(node_input) is bpy.types.NodeSocketBool:
                    node_input.default_value = bool(material_json_value)
                else:
                    node_input.default_value = material_json_value
            except Exception as ex:
                print(f'Did not set {material_node_name} in {getattr(self, "material", None)}: {ex}')
                continue



class V3_MaterialDataApplier(V2_MaterialDataApplier):
    face_material_mapping = {
        '_FaceBlushColor': 'Face Blush Color',
        '_FaceBlushStrength': 'Face Blush Strength',
        '_FaceMapSoftness': 'Face Shadow Softness',  # material data values are either 0.001 or 1E-06
        '_CoolShadowMultColor': 'Nighttime Shadow Color',  # Teeth
        '_CoolShadowMultColor': 'Nighttime Shadow Color',  # Teeth
        '_CoolShadowMultColor2': 'Nighttime Shadow Color 2',  # Teeth
        '_CoolShadowMultColor3': 'Nighttime Shadow Color 3',  # Teeth
        '_FirstShadowMultColor': 'Daytime Shadow Color',  # Teeth
        '_FirstShadowMultColor2': 'Daytime Shadow Color 2',  # Teeth
        '_FirstShadowMultColor3': 'Daytime Shadow Color 3',  # Teeth
    }

    outline_mapping = {
        "_UseMaterial2": 'Use Material 2',
        "_UseMaterial3": 'Use Material 3',
        "_UseMaterial4": 'Use Material 4',
        "_UseMaterial5": 'Use Material 5',
        '_OutlineColor': 'Outline Color 1',
        '_OutlineColor2': 'Outline Color 2',
        '_OutlineColor3': 'Outline Color 3',
        '_OutlineColor4': 'Outline Color 4',
        '_OutlineColor5': 'Outline Color 5'
    }

    local_material_mapping = {
        "_EmissionColor_MHY": "Emission Tint",
        "_UseMaterial2": 'Use Material 2',
        "_UseMaterial3": 'Use Material 3',
        "_UseMaterial4": 'Use Material 4',
        "_UseMaterial5": 'Use Material 5',
        '_UseBumpMap': 'Use Normal Map',
        '_ShadowRampWidth': 'Shadow Ramp Width',
        "_ShadowTransitionRange": 'Shadow Transition Range',
        "_ShadowTransitionRange2": 'Shadow Transition Range 2',
        "_ShadowTransitionRange3": 'Shadow Transition Range 3',
        "_ShadowTransitionRange4": 'Shadow Transition Range 4',
        "_ShadowTransitionRange5": 'Shadow Transition Range 5',
        "_ShadowTransitionSoftness": 'Shadow Transition Softness',
        "_ShadowTransitionSoftness2": 'Shadow Transition Softness 2',
        "_ShadowTransitionSoftness3": 'Shadow Transition Softness 3',
        "_ShadowTransitionSoftness4": 'Shadow Transition Softness 4',
        "_ShadowTransitionSoftness5": 'Shadow Transition Softness 5',
        '_MetalMaterial': 'Enable Metallics?',
        '_MTMapBrightness': 'Metallic Matcap Brightness',
        '_MTMapTileScale': 'Metallic Matcap Tile Scale',
        '_MTMapLightColor': 'Metallic Matcap Light Color',
        '_MTMapDarkColor': 'Metallic Matcap Dark Color',
        '_MTShadowMultiColor': 'Metallic Matcap Shadow Multiply Color',
        '_Shininess': 'Shininess',
        '_Shininess2': 'Shininess 2',
        '_Shininess3': 'Shininess 3',
        '_Shininess4': 'Shininess 4',
        '_Shininess5': 'Shininess 5',
        '_SpecMulti': 'Specular Multiplier',
        '_SpecMulti2': 'Specular Multiplier 2',
        '_SpecMulti3': 'Specular Multiplier 3',
        '_SpecMulti4': 'Specular Multiplier 4',
        '_SpecMulti5': 'Specular Multiplier 5',
        '_SpecularColor': 'Specular Color',
        '_MTShininess': 'Metallic Specular Shininess',
        '_MTSpecularScale': 'Metallic Specular Scale',
        '_MTSpecularAttenInShadow': 'Metallic Specular Attenuation',
        '_MTSharpLayerOffset': 'Metallic Specular Sharp Layer Offset',
        '_MTSpecularColor': 'MT Specular Color',
        '_MTSharpLayerColor': 'MT Sharp Layer Color',
        '_MTUseSpecularRamp': 'Use Specular Ramp',
        '_CoolShadowMultColor': 'Nighttime Shadow Color',
        '_CoolShadowMultColor2': 'Nighttime Shadow Color 2',
        '_CoolShadowMultColor3': 'Nighttime Shadow Color 3',
        '_CoolShadowMultColor4': 'Nighttime Shadow Color 4',
        '_CoolShadowMultColor5': 'Nighttime Shadow Color 5',
        '_FirstShadowMultColor': 'Daytime Shadow Color',
        '_FirstShadowMultColor2': 'Daytime Shadow Color 2',
        '_FirstShadowMultColor3': 'Daytime Shadow Color 3',
        '_FirstShadowMultColor4': 'Daytime Shadow Color 4',
        '_FirstShadowMultColor5': 'Daytime Shadow Color 5',
        '_UseShadowRamp': 'Use Shadow Ramp',
        '_UseLightMapColorAO': 'Use Lightmap AO',
        '_UseVertexColorAO': 'Use Vertex Color AO',
        '_MainTexAlphaCutoff': 'Transparency Cutoff',
    }

    additional_local_material_mapping = {
        '_Color': 'Color',
        '_Color2': 'Color 2',
        '_Color3': 'Color 3',
        '_Color4': 'Color 4',
        '_Color5': 'Color 5',
        '_EmissionScaler': 'Emission Strength',
    }

    body_shader_node_tree_node_name = 'Body Shader'
    face_shader_node_tree_node_name = 'Face Shader'
    outlines_node_tree_node_name = 'Outlines'

    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup):
        super().__init__(material_data_parser, outline_material_group, self.outlines_node_tree_node_name)
        self.shader_node_tree_node_name = self.face_shader_node_tree_node_name if (self.material and 'Face' in self.material.name) else \
            self.body_shader_node_tree_node_name

    def set_up_mesh_material_data(self):
        self.apply_highlight_color_from_pupil_json()
        base_material_shader_node_tree_inputs = self.material.node_tree.nodes[self.shader_node_tree_node_name].inputs
        outline_material_shader_node_tree_inputs = self.outline_material.node_tree.nodes[self.outlines_node_tree_node_name].inputs

        if self.material.name == V3_BonnyFestivityGenshinImpactMaterialNames.FACE:
            super().apply_material_data(
                self.face_material_mapping,
                base_material_shader_node_tree_inputs,
            )
        else:
            super().apply_material_data(
                self.local_material_mapping,
                base_material_shader_node_tree_inputs,
            )

            # Genshin Shader V3.2 material data applying. Ignore the error, even if the shader field does not exist.
            # This is to keep backwards compatibility for those who may still be on an older version of the shader.
            try:
                super().apply_material_data(
                    self.additional_local_material_mapping,
                    base_material_shader_node_tree_inputs,
                )
            except AttributeError:
                print(f'Ignoring missing shader field. Continuing to use {type(self).__name__}.')
        self.set_up_alpha_options_material_data(base_material_shader_node_tree_inputs)
        self.set_up_alpha_options_material_data(outline_material_shader_node_tree_inputs, outlines_alpha_only=True)

        super().apply_material_data(
            self.outline_mapping,
            outline_material_shader_node_tree_inputs
        )

class V4_MaterialDataApplier(V3_MaterialDataApplier):
    class ShaderNodeType:
        INPUT = auto()
        OUTPUT = auto()

    outline_mapping = {}
    local_material_mapping = {}
    additional_local_material_mapping = {}

    body_shader_node_tree_node_name = V4_PrimoToonShaderNodeNames.BODY_SHADER
    face_shader_node_tree_node_name = V4_PrimoToonShaderNodeNames.FACE_SHADER
    vfx_shader_node_tree_node_name = V4_PrimoToonShaderNodeNames.VFX_SHADER
    outlines_node_tree_node_name = V4_PrimoToonShaderNodeNames.OUTLINES_SHADER
    shader_node_input_names = V4_PrimoToonShaderNodeInputNames

    _MainTexAlphaUse_mapping = {
        0: {
            "Toggle Alpha": False,
            "Emit / Transparency": 0.0
        },
        1: {
            "Toggle Alpha": True,
            "Emit / Transparency": 1.0
        },
        2: {
            "Toggle Alpha": True,
            "Emit / Transparency": 0.0
        },
        3: {},
    }

    def set_up_mesh_material_data(self):
        shader_node = self.material.node_tree.nodes.get(self.shader_node_tree_node_name) if self.material and self.material.node_tree else None
        outline_shader_node = self.outline_material.node_tree.nodes.get(self.outlines_node_tree_node_name) if self.outline_material and self.outline_material.node_tree else None
        vfx_shader_node = self.material.node_tree.nodes.get(self.vfx_shader_node_tree_node_name) if self.material and self.material.node_tree else None
        night_soul_outlines_shader_node = self.night_soul_outlines_material.node_tree.nodes.get(self.outlines_node_tree_node_name) if self.night_soul_outlines_material and self.night_soul_outlines_material.node_tree else None
        global_properties_interface_node = self.material.node_tree.nodes.get(ShaderNodeNames.EXTERNAL_GLOBAL_PROPERTIES) if self.material and self.material.node_tree else None
        global_properties_inputs_node = global_properties_interface_node.node_tree.nodes.get(ShaderNodeNames.INTERNAL_GLOBAL_PROPERTIES) if global_properties_interface_node and global_properties_interface_node.node_tree else None

        if shader_node:
            if self._is_transparent_eff_overlay():
                self._apply_transparent_eff_overlay(shader_node)
                return
            self.set_up_mesh_material_data_with_tooltips(shader_node, shader_node)
            self._apply_nyx_mask_channel_swizzle(shader_node)
            self._adjust_nyx_skate_eff(shader_node)
        if outline_shader_node:
            # Clear only old automatic fallback links before importing JSON;
            # otherwise linked color inputs would skip their authored values.
            if self._has_json_outline_colors():
                self._clear_diffuse_outline_color_fallback(outline_shader_node)
            self.set_up_mesh_material_data_with_tooltips(outline_shader_node, outline_shader_node, is_outlines=True)
        if night_soul_outlines_shader_node:
            self.set_up_mesh_material_data_with_tooltips(night_soul_outlines_shader_node, night_soul_outlines_shader_node, is_outlines=True)
        if vfx_shader_node and vfx_shader_node != shader_node:
            self.set_up_mesh_material_data_with_tooltips(vfx_shader_node, vfx_shader_node)
        if global_properties_interface_node and global_properties_inputs_node:
            self.set_up_mesh_material_data_with_tooltips(global_properties_interface_node, global_properties_inputs_node)

    def set_up_mesh_material_data_with_tooltips(self, interface_node, inputs_node, is_outlines=False):
        if not interface_node or not inputs_node or not getattr(interface_node, "node_tree", None):
            return
        if not hasattr(interface_node.node_tree, "interface") or not hasattr(interface_node.node_tree.interface, "items_tree"):
            return

        shader_node_interface_input_items = interface_node.node_tree.interface.items_tree.values()
        description_to_names = defaultdict(list)
        for input_item in shader_node_interface_input_items:
            if hasattr(input_item, 'description') and input_item.description:
                description_to_names[input_item.description.strip()].append(input_item.name)

        for node_interface_input in shader_node_interface_input_items:
            # Skip panels
            if hasattr(node_interface_input, 'item_type') and node_interface_input.item_type != 'SOCKET':
                continue
            if not hasattr(node_interface_input, 'description') or not node_interface_input.description:
                continue

            material_data_key = node_interface_input.description.strip()  # Tooltip
            if not material_data_key or material_data_key in ('Custom', 'Options for Shading', 'Options for Textures', 'Options for Outlines', 'Options for Post Processing (Ramps, Fresnel Lighting, Rim)'):
                continue

            socket_input = inputs_node.inputs.get(node_interface_input.name)
            if socket_input is None:
                continue

            if self.is_tooltip_TexEnv(material_data_key):
                m_TexEnvs_keys: mTexEnvsKeys = self.get_TexEnv_Keys(material_data_key)
                m_TexEnv_values = self.get_value_in_json_parser(self.material_data_parser, m_TexEnvs_keys.m_TexEnvs_key)
                if m_TexEnv_values:
                    val_data = m_TexEnv_values.get(m_TexEnvs_keys.key)
                    if isinstance(val_data, dict):
                        material_json_value = (
                            val_data.get('X', 0.0) or 0.0, 
                            val_data.get('Y', 0.0) or 0.0, 
                            val_data.get('Z', 0.0) or 0.0
                        )
                    else:
                        material_json_value = val_data
                else:
                    material_json_value = None
            else:
                material_json_value = self.get_value_in_json_parser(self.material_data_parser, material_data_key)

            if material_json_value is not None and type(material_json_value) is not dict:
                try:
                    material_json_value = self.__manipulate_material_data_to_shader_value(
                        material_data_key, 
                        material_json_value,
                        node_interface_input,
                        inputs_node
                    )

                    if material_data_key == '_MainTexAlphaUse':
                        self.set_up_alpha_options_material_data(
                            inputs_node.inputs, 
                            outlines_alpha_only=is_outlines,
                            _MainTexAlphaUse_mapping=self._MainTexAlphaUse_mapping
                        )
                    else:
                        if is_outlines and node_interface_input.name.startswith('Outline Color') and len(list(socket_input.links)) > 0:
                            pass
                        else:
                            socket_input.default_value = material_json_value

                        if material_data_key == '_Color' and description_to_names.get('_ColorAlpha'):
                            for input_name in description_to_names.get('_ColorAlpha'):
                                color_alpha_inp = inputs_node.inputs.get(input_name)
                                if color_alpha_inp and isinstance(material_json_value, (list, tuple)) and len(material_json_value) >= 4:
                                    color_alpha_inp.default_value = float(material_json_value[3])
                except Exception as ex:
                    print(f'Warning: {ex} on {node_interface_input.name} in {self.material.name} for {material_json_value}')

        # Special character materials: Leather
        if 'Leather' in self.material.name:
            toggle_leather = inputs_node.inputs.get('Toggle Leather')
            if toggle_leather:
                toggle_leather.default_value = True

        # Special character materials: Pupil
        if 'Pupil' in self.material.name:
            toggle_eye_lit = inputs_node.inputs.get('Toggle Eye Lit')
            if toggle_eye_lit:
                toggle_eye_lit.default_value = True
            self.apply_highlight_color_from_pupil_json()

        # Disable Toggle Normal Map if there is no Normal Map texture
        if not self.has_normal_map(self.material_data_parser):
            toggle_normal_map_input = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_NORMAL_MAP)
            if toggle_normal_map_input:
                self.set_toggle_normal_map(toggle_normal_map_input, False)

        # Disable Toggle Lightmap AO if there is no Lightmap texture bound
        # (ex. Columbina Pupil: game data sets _UseLightMapColorAO=1 but ships
        # no Pupil lightmap, so the shader would sample an empty image node).
        if not self.has_lightmap_image():
            toggle_lightmap_ao_input = inputs_node.inputs.get('Toggle Lightmap AO') or \
                inputs_node.inputs.get('Use Lightmap AO')
            if toggle_lightmap_ao_input is not None:
                self.set_toggle_lightmap_ao(toggle_lightmap_ao_input, False)

        # VeilShadow (ex. Columbina): no dedicated lightmap/normalmap exists,
        # but shading must keep the first 4 SHADING OPTIONS toggles enabled.
        # Everything else stays as parsed from the JSON.
        try:
            mat_name_low = (getattr(self.material, 'name', '') or '').lower()
        except Exception:
            mat_name_low = ''
        if 'veilshadow' in mat_name_low:
            for toggle_name in (
                'Toggle Lightmap AO',
                'Toggle Normal Map',
                'Toggle Vertex Color AO',
                'Toggle Material 2',
            ):
                toggle_input = inputs_node.inputs.get(toggle_name)
                if toggle_input is not None:
                    try:
                        if type(toggle_input) is bpy.types.NodeSocketBool:
                            toggle_input.default_value = True
                        else:
                            toggle_input.default_value = 1.0 if not isinstance(toggle_input.default_value, bool) else True
                    except Exception:
                        pass

        # Character-specific shader overrides (e.g. Danica face shadow colors 2 & 3)
        if not is_outlines:
            try:
                from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import (
                    CHARACTER_SHADER_OVERRIDES,
                    is_specific_character,
                )
                for char_name, parts_config in CHARACTER_SHADER_OVERRIDES.items():
                    if is_specific_character(char_name, material=self.material):
                        for part, socket_overrides in parts_config.items():
                            if part in mat_name_low:
                                for sock_name, val in socket_overrides.items():
                                    sock = inputs_node.inputs.get(sock_name)
                                    if sock is not None:
                                        sock.default_value = val
            except Exception:
                pass

        # Transparency for Glasses
        if is_outlines and self.outline_material and self.outline_material.name == f'{V4_PrimoToonGenshinImpactMaterialNames.GLASS_EFF} Outlines':
            toggle_alpha_node = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_ALPHA)
            transparency_clip_node = inputs_node.inputs.get(self.shader_node_input_names.TRANSPARENCY_CLIP_THRESHOLD)
            if toggle_alpha_node:
                toggle_alpha_node.default_value = True
            if transparency_clip_node:
                transparency_clip_node.default_value = 1.0

    def _apply_nyx_mask_channel_swizzle(self, shader_node):
        """Route the JSON-specified NYX paint mask channel into Night Soul Mask.

        Night Soul Blessing reads R for Body (0), G for Hair (1), and B for Face (2),
        but some characters (e.g. Xilonen, Kinich) pack Body/Face in different channels
        via _TempNyxStatePaintMaskChannel / _NyxStatePaintMaskChannel.
        """
        if not self.material or not self.material.node_tree or not shader_node:
            return
        ch_raw = self.get_value_in_json_parser(self.material_data_parser, '_TempNyxStatePaintMaskChannel')
        if ch_raw is None:
            ch_raw = self.get_value_in_json_parser(self.material_data_parser, '_NyxStatePaintMaskChannel')
        if ch_raw is None:
            return
        try:
            desired_ch = int(round(float(ch_raw)))
        except (TypeError, ValueError):
            return
        if desired_ch not in (0, 1, 2):
            return

        bh_inp = shader_node.inputs.get('Body / Hair')
        shader_ch = 2 if 'face' in self.material.name.lower() else 0
        if bh_inp is not None:
            try:
                shader_ch = int(round(float(bh_inp.default_value)))
            except (TypeError, ValueError):
                pass
        if desired_ch == shader_ch:
            return

        mask_inp = shader_node.inputs.get('Night Soul Mask')
        if not mask_inp or not mask_inp.links:
            return
        nt = self.material.node_tree
        sep = nt.nodes.get('NYX_Mask_Sep')
        comb = nt.nodes.get('NYX_Mask_Comb')
        if sep and comb:
            src_sock = sep.inputs['Color'].links[0].from_socket if sep.inputs['Color'].links else None
        else:
            src_sock = mask_inp.links[0].from_socket
            nt.links.remove(mask_inp.links[0])
            sep = nt.nodes.new('ShaderNodeSeparateColor')
            sep.name = 'NYX_Mask_Sep'
            sep.location = (shader_node.location.x - 420, shader_node.location.y - 260)
            comb = nt.nodes.new('ShaderNodeCombineColor')
            comb.name = 'NYX_Mask_Comb'
            comb.location = (shader_node.location.x - 220, shader_node.location.y - 260)
            if src_sock:
                nt.links.new(src_sock, sep.inputs['Color'])
            nt.links.new(comb.outputs['Color'], mask_inp)
        for ch_name in ('Red', 'Green', 'Blue'):
            for link in list(comb.inputs[ch_name].links):
                nt.links.remove(link)
            nt.links.new(sep.outputs[desired_ch], comb.inputs[ch_name])

    def _is_transparent_eff_overlay(self):
        """True for AvatarItem_*_Eff VFX overlays (e.g. Cloak_Eff, Foot_Eff) that use
        _BaseTex + alpha blending instead of the standard Avatar _MainTex shader."""
        if not self.material:
            return False
        m_low = self.material.name.lower()
        if not m_low.endswith('_eff') or 'glass_eff' in m_low:
            return False
        has_main_tex = self.get_value_in_json_parser(self.material_data_parser, '_MainTex') is not None
        has_base_tex = self.get_value_in_json_parser(self.material_data_parser, '_BaseTex') is not None
        return has_base_tex and not has_main_tex

    def _apply_transparent_eff_overlay(self, shader_node):
        """Convert transparent VFX overlay materials (Cloak_Eff, Foot_Eff) from opaque
        Body shaders to alpha-blended emissive shaders using their Main_Diffuse texture."""
        nt = self.material.node_tree
        diffuse_node = nt.nodes.get('Main_Diffuse')
        diffuse_img = diffuse_node.image if diffuse_node else None
        if not diffuse_img:
            base_tex_env = self.get_value_in_json_parser(self.material_data_parser, '_BaseTex')
            base_tex_name = base_tex_env.get('m_Texture', {}).get('Name', '') if isinstance(base_tex_env, dict) else ''
            if base_tex_name:
                diffuse_img = next(
                    (img for img in bpy.data.images if img.name.rsplit('.', 1)[0].lower() == base_tex_name.lower()),
                    None,
                )
            if diffuse_img and diffuse_node:
                diffuse_node.image = diffuse_img
        out_node = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if not diffuse_img or not out_node:
            return

        tint = self.get_value_in_json_parser(self.material_data_parser, '_TintColor') or \
               self.get_value_in_json_parser(self.material_data_parser, '_DayColor')
        tint_rgb = (1.0, 1.0, 1.0, 1.0)
        alpha_mult = 1.0
        if isinstance(tint, dict):
            tint_rgb = (float(tint.get('r', 1.0)), float(tint.get('g', 1.0)), float(tint.get('b', 1.0)), 1.0)
            alpha_mult = float(tint.get('a', 1.0))

        for link in list(out_node.inputs['Surface'].links):
            nt.links.remove(link)

        tex = nt.nodes.get('Eff_BaseTex') or nt.nodes.new('ShaderNodeTexImage')
        tex.name = 'Eff_BaseTex'
        tex.image = diffuse_img
        tex.location = (out_node.location.x - 650, out_node.location.y)

        tint_mul = nt.nodes.get('Eff_TintMul') or nt.nodes.new('ShaderNodeVectorMath')
        tint_mul.name = 'Eff_TintMul'
        tint_mul.operation = 'MULTIPLY'
        tint_mul.inputs[1].default_value = tint_rgb[:3]
        tint_mul.location = (out_node.location.x - 420, out_node.location.y + 80)

        alpha_mul = nt.nodes.get('Eff_AlphaMul') or nt.nodes.new('ShaderNodeMath')
        alpha_mul.name = 'Eff_AlphaMul'
        alpha_mul.operation = 'MULTIPLY'
        alpha_mul.inputs[1].default_value = alpha_mult
        alpha_mul.location = (out_node.location.x - 420, out_node.location.y - 120)

        em = nt.nodes.get('Eff_Emission') or nt.nodes.new('ShaderNodeEmission')
        em.name = 'Eff_Emission'
        em.location = (out_node.location.x - 220, out_node.location.y + 60)

        nt.links.new(tex.outputs['Color'], tint_mul.inputs[0])
        nt.links.new(tint_mul.outputs['Vector'], em.inputs['Color'])

        if 'foot_eff' in self.material.name.lower():
            # Foot_Eff is the opaque sock mesh above the skates
            em.inputs['Strength'].default_value = 0.85
            nt.links.new(em.outputs['Emission'], out_node.inputs['Surface'])
            return

        em.inputs['Strength'].default_value = 2.0
        transp = nt.nodes.get('Eff_Transparent') or nt.nodes.new('ShaderNodeBsdfTransparent')
        transp.name = 'Eff_Transparent'
        transp.location = (out_node.location.x - 220, out_node.location.y - 80)

        mix = nt.nodes.get('Eff_MixShader') or nt.nodes.new('ShaderNodeMixShader')
        mix.name = 'Eff_MixShader'
        mix.location = (out_node.location.x - 40, out_node.location.y)

        nt.links.new(tex.outputs['Alpha'], alpha_mul.inputs[0])
        nt.links.new(alpha_mul.outputs['Value'], mix.inputs['Fac'])
        nt.links.new(transp.outputs['BSDF'], mix.inputs[1])
        nt.links.new(em.outputs['Emission'], mix.inputs[2])
        nt.links.new(mix.outputs['Shader'], out_node.inputs['Surface'])

        try:
            self.material.blend_method = 'BLEND'
        except Exception:
            pass
        try:
            self.material.surface_render_method = 'BLENDED'
        except Exception:
            pass

    def _adjust_nyx_skate_eff(self, shader_node):
        """Prevent Skate_Eff (NyxState boots) from blowing out to pure white when
        _MainTexAlphaUse=2 and _EmissionScaler=3 on a pale texture without a lightmap."""
        if not self.material or 'skate_eff' not in self.material.name.lower():
            return
        emit_scaler = shader_node.inputs.get('Emit Scaler')
        if emit_scaler is not None and emit_scaler.default_value > 0.25:
            emit_scaler.default_value = 0.2
        tint_inp = shader_node.inputs.get('Tint')
        if tint_inp is not None and list(tint_inp.default_value)[:3] == [1.0, 1.0, 1.0]:
            tint_inp.default_value = (1.0, 0.85, 0.45, 1.0)

    def __manipulate_material_data_to_shader_value(self, material_data_key, material_json_value, node_interface_input, inputs_node=None):
        input_object = inputs_node.inputs.get(node_interface_input.name) if inputs_node else node_interface_input

        if type(input_object) is bpy.types.NodeSocketBool:
            if isinstance(material_json_value, (int, float, str)):
                try:
                    return bool(int(round(float(material_json_value))))
                except (ValueError, TypeError):
                    return bool(material_json_value)
            return bool(material_json_value)
        elif type(input_object) is bpy.types.NodeSocketColor:
            if isinstance(material_json_value, (list, tuple)):
                if len(material_json_value) == 3:
                    return list(material_json_value) + [1.0]
                elif len(material_json_value) >= 4:
                    return list(material_json_value[:4])
        elif type(input_object) is bpy.types.NodeSocketVector:
            if isinstance(material_json_value, (list, tuple)):
                return list(material_json_value[:3])
        elif type(input_object) in (bpy.types.NodeSocketFloat, bpy.types.NodeSocketFloatFactor, bpy.types.NodeSocketFloatAngle, bpy.types.NodeSocketFloatDistance):
            if isinstance(material_json_value, (int, float, str)):
                try:
                    return float(material_json_value)
                except (ValueError, TypeError):
                    pass
        elif type(input_object) is bpy.types.NodeSocketInt:
            if isinstance(material_json_value, (int, float, str)):
                try:
                    return int(round(float(material_json_value)))
                except (ValueError, TypeError):
                    pass
        return material_json_value


class GenshinWeaponMaterialDataApplier(V4_MaterialDataApplier):
    def set_up_mesh_material_data(self):
        # Keep the bundled PrimoToon outline handling.
        super().set_up_mesh_material_data()
        from setup_wizard.utils.genshin_weapon_material_utils import apply_weapon_properties, iter_shader_image_nodes
        shader = self.material.node_tree.nodes['Body Shader']
        colors = vars(self.material_data_parser.m_colors)
        floats = vars(self.material_data_parser.m_floats)
        apply_weapon_properties(self.material, shader, colors, floats)
        if self.material.get('_genshin_weapon_elements'):
            from setup_wizard.utils.genshin_weapon_elements import sync_weapon_sheathe
            for obj in bpy.context.scene.objects:
                if obj.type == 'MESH' and any(s.material == self.material for s in obj.material_slots):
                    sync_weapon_sheathe(obj.find_armature() or obj)
                    break
        # A missing ramp must not sample a texture left over from the template.
        shader.inputs['Use Specular Ramp'].default_value = float(any(
            node.get('_genshin_texture_property') == '_MTSpecularRamp' and node.image is not None
            for node in iter_shader_image_nodes(self.material.node_tree)))


class V1_HoYoToonMaterialDataApplier(V3_MaterialDataApplier):
    class ShaderNodeType:
        INPUT = auto()
        OUTPUT = auto()

    outline_mapping = {}
    local_material_mapping = {}
    additional_local_material_mapping = {}

    body_shader_node_tree_node_name = V1_HoYoToonShaderNodeNames.BODY_SHADER
    face_shader_node_tree_node_name = V1_HoYoToonShaderNodeNames.FACE_SHADER
    vfx_shader_node_tree_node_name = V1_HoYoToonShaderNodeNames.VFX_SHADER
    outlines_node_tree_node_name = V1_HoYoToonShaderNodeNames.OUTLINES_SHADER
    shader_node_input_names = V1_HoYoToonShaderNodeInputNames

    _MainTexAlphaUse_mapping = {
        0: {
            "Toggle Alpha": 0,
            "Emit / Transparency": 0
        },
        1: {
            "Toggle Alpha": 1,
            "Emit / Transparency": 1
        },
        2: {
            "Toggle Alpha": 1,
            "Emit / Transparency": 0
        },
        3: {},
    }

    def set_up_mesh_material_data(self):
        shader_node = self.material.node_tree.nodes[self.shader_node_tree_node_name]
        outline_shader_node = self.outline_material.node_tree.nodes[self.outlines_node_tree_node_name]
        vfx_shader_node = self.material.node_tree.nodes.get(self.vfx_shader_node_tree_node_name)
        night_soul_outlines_shader_node = self.night_soul_outlines_material.node_tree.nodes[self.outlines_node_tree_node_name] if self.night_soul_outlines_material else None
        global_properties_interface_node = self.material.node_tree.nodes.get(ShaderNodeNames.EXTERNAL_GLOBAL_PROPERTIES)
        global_properties_inputs_node = global_properties_interface_node.node_tree.nodes.get(ShaderNodeNames.INTERNAL_GLOBAL_PROPERTIES) if global_properties_interface_node else None

        self.set_up_mesh_material_data_with_tooltips(shader_node, shader_node)
        self.set_up_mesh_material_data_with_tooltips(outline_shader_node, outline_shader_node, is_outlines=True)
        if night_soul_outlines_shader_node:
            self.set_up_mesh_material_data_with_tooltips(night_soul_outlines_shader_node, night_soul_outlines_shader_node, is_outlines=True)
        if vfx_shader_node:
            self.set_up_mesh_material_data_with_tooltips(vfx_shader_node, vfx_shader_node)
        if global_properties_interface_node and global_properties_inputs_node:
            self.set_up_mesh_material_data_with_tooltips(global_properties_interface_node, global_properties_inputs_node)

    def set_up_mesh_material_data_with_tooltips(self, interface_node, inputs_node, is_outlines=False):
        shader_node_interface_input_items = interface_node.node_tree.interface.items_tree.values()
        description_to_names = defaultdict(list)
        for input_item in shader_node_interface_input_items:
            description_to_names[input_item.description].append(input_item.name)
        for node_interface_input in shader_node_interface_input_items:
            material_data_key = node_interface_input.description.strip()  # Tooltip

            if self.is_tooltip_TexEnv(material_data_key):
                m_TexEnvs_keys: mTexEnvsKeys = self.get_TexEnv_Keys(material_data_key)
                m_TexEnv_values = self.get_value_in_json_parser(self.material_data_parser, m_TexEnvs_keys.m_TexEnvs_key)
                if m_TexEnv_values:
                    material_json_value = m_TexEnv_values.get(m_TexEnvs_keys.key)
                    material_json_value = (
                        material_json_value.get('X') or 0.0, 
                        material_json_value.get('Y') or 0.0, 
                        material_json_value.get('Z') or 0.0
                    )
            else:
                material_json_value = self.get_value_in_json_parser(self.material_data_parser, material_data_key)
            if material_json_value is not None and type(material_json_value) is not dict:  # Explicit None check in case value is falsy
                try:
                    material_json_value = self.__manipulate_material_data_to_shader_value(
                        material_data_key, 
                        material_json_value,
                        node_interface_input,
                        inputs_node
                    )

                    if material_data_key == '_MainTexAlphaUse':
                        self.set_up_alpha_options_material_data(
                            inputs_node.inputs, 
                            outlines_alpha_only=is_outlines,
                            _MainTexAlphaUse_mapping=self._MainTexAlphaUse_mapping
                        )
                    else:
                        inputs_node.inputs.get(node_interface_input.name).default_value = material_json_value

                        if material_data_key == '_Color' and description_to_names.get('_ColorAlpha') and \
                            [inputs_node.inputs.get(input_name) for input_name in description_to_names.get('_ColorAlpha')]:
                            _ColorAlpha_input_name = description_to_names.get('_ColorAlpha')[0]
                            inputs_node.inputs.get(_ColorAlpha_input_name).default_value = material_json_value[3]

                        # Hu Tao Cherry Snow-Laden and Escoffier
                        if self.is_old_stocking_shading(material_data_key, material_json_value):
                            toggle_old_stocking_shading_input = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_OLD_STOCKING_SHADING)
                            self.set_old_stocking_shading(toggle_old_stocking_shading_input, True)
                except AttributeError as ex:
                    print(f'Did not find {node_interface_input.name} in {self.material.name}/{self.outline_material.name} material using {self} \
                        Falling back to next MaterialDataApplier version')
                    raise ex
                except TypeError as ex:
                    print(f'ERROR: {ex} on {node_interface_input.name} in {self.material.name}/{self.outline_material.name} material using {self} for {material_json_value}')

        # Disable Toggle Stencil on Face material for older characters without Pupil materials
        if self.material.name.endswith('Face') and self.is_not_using_eye_stencil():
            use_eye_stencil_input = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_STENCIL)
            self.set_use_eye_stencil(use_eye_stencil_input, False)

        if 'Pupil' in self.material.name:
            self.apply_highlight_color_from_pupil_json()

        # Disable Toggle Normal Map if there is no Normal Map texture and the material data is incorrect
        if not self.has_normal_map(self.material_data_parser):
            toggle_normal_map_input = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_NORMAL_MAP)
            if toggle_normal_map_input:
                self.set_toggle_normal_map(toggle_normal_map_input, False)

        # Disable Toggle Lightmap AO if there is no Lightmap texture bound
        # (ex. Columbina Pupil: game data sets _UseLightMapColorAO=1 but ships
        # no Pupil lightmap, so the shader would sample an empty image node).
        if not self.has_lightmap_image():
            toggle_lightmap_ao_input = inputs_node.inputs.get('Toggle Lightmap AO') or \
                inputs_node.inputs.get('Use Lightmap AO')
            if toggle_lightmap_ao_input is not None:
                self.set_toggle_lightmap_ao(toggle_lightmap_ao_input, False)

        # VeilShadow (ex. Columbina): keep the first 4 SHADING OPTIONS toggles
        # enabled even without dedicated lightmap/normalmap. Rest stays parsed.
        try:
            _mat_name_low = (getattr(self.material, 'name', '') or '').lower()
        except Exception:
            _mat_name_low = ''
        if 'veilshadow' in _mat_name_low:
            for _toggle_name in (
                'Toggle Lightmap AO',
                'Toggle Normal Map',
                'Toggle Vertex Color AO',
                'Toggle Material 2',
            ):
                _toggle_input = inputs_node.inputs.get(_toggle_name)
                if _toggle_input is not None:
                    try:
                        if type(_toggle_input) is bpy.types.NodeSocketBool:
                            _toggle_input.default_value = True
                        else:
                            _toggle_input.default_value = 1.0 if not isinstance(_toggle_input.default_value, bool) else True
                    except Exception:
                        pass

        # Character-specific shader overrides (e.g. Danica face shadow colors 2 & 3)
        if not is_outlines:
            try:
                from setup_wizard.materials.replace_default_materials_setup.game_default_material_replacers import (
                    CHARACTER_SHADER_OVERRIDES,
                    is_specific_character,
                )
                for char_name, parts_config in CHARACTER_SHADER_OVERRIDES.items():
                    if is_specific_character(char_name, material=self.material):
                        for part, socket_overrides in parts_config.items():
                            if part in _mat_name_low:
                                for sock_name, val in socket_overrides.items():
                                    sock = inputs_node.inputs.get(sock_name)
                                    if sock is not None:
                                        sock.default_value = val
            except Exception:
                pass

        # Transparency for Glasses
        if is_outlines and self.outline_material.name == f'{V1_HoYoToonGenshinImpactMaterialNames.GLASS_EFF} Outlines':
            toggle_alpha_node = inputs_node.inputs.get(self.shader_node_input_names.TOGGLE_ALPHA)
            transparency_clip_node = inputs_node.inputs.get(self.shader_node_input_names.TRANSPARENCY_CLIP_THRESHOLD)
            if toggle_alpha_node and transparency_clip_node:
                toggle_alpha_node.default_value = True
                transparency_clip_node.default_value = 1.0

    def has_normal_map(self, material_data_parser) -> bool:
        try:
            return bool(material_data_parser.m_texEnvs._BumpMap.get('m_Texture').get('Name'))
        except Exception:
            return False

    def set_toggle_normal_map(self, toggle_normal_map_input, value: bool) -> None:
        if toggle_normal_map_input:
            self._write_socket(getattr(self, 'material', None), toggle_normal_map_input, value)

    def is_not_using_eye_stencil(self) -> bool:
        return not [material for material in iter_scoped_materials() if material.name.endswith('_Mat_Pupil')]

    def set_use_eye_stencil(self, use_eye_stencil_input, value: bool) -> None:
        if use_eye_stencil_input:
            self._write_socket(getattr(self, 'material', None), use_eye_stencil_input, value)

    def is_old_stocking_shading(self, material_data_key, material_data_value) -> bool:
        TOGGLE_STOCKING_MATERIAL_DATA_KEY = '_UseCharacterStockings'
        if material_data_key != TOGGLE_STOCKING_MATERIAL_DATA_KEY or material_data_value != 1:
            return False

        try:
            VALID_CHARACTERS = ['HutaoCostumeWinter', 'Escoffier']
            diffuse_texture_name = self.material_data_parser.m_texEnvs._MainTex.get('m_Texture').get('Name')
            return any(character_name in diffuse_texture_name for character_name in VALID_CHARACTERS)
        except Exception:
            return False

    def set_old_stocking_shading(self, toggle_old_stocking_shading_input, value: bool) -> None:
        if toggle_old_stocking_shading_input:
            toggle_old_stocking_shading_input.default_value = value

    def is_tooltip_TexEnv(self, tooltip):
        tooltip_keys = tooltip.split(' ')
        if len(tooltip_keys) == 1:
            return False

        m_TexEnvs_key = tooltip_keys[1]
        if m_TexEnvs_key.startswith('(') and m_TexEnvs_key.endswith(')'):
            return True
        return False

    def get_TexEnv_Keys(self, tooltip):
        tooltip_keys = tooltip.split(' ')
        if len(tooltip_keys) == 1:
            return False

        key = tooltip_keys[0]
        m_TexEnvs_key = tooltip_keys[1].replace('(', '').replace(')', '')
        
        return mTexEnvsKeys(key, m_TexEnvs_key)

    def __manipulate_material_data_to_shader_value(self, material_data_key, material_json_value, node_interface_input, inputs_node=None):
        input_object = inputs_node.inputs.get(node_interface_input.name) if inputs_node else node_interface_input

        if (type(input_object) is bpy.types.NodeSocketBool or type(input_object) is bpy.types.NodeTreeInterfaceSocketBool) and \
            type(material_json_value) is float:
            material_json_value = bool(material_json_value)
        elif (type(input_object) is bpy.types.NodeSocketInt or type(input_object) is bpy.types.NodeTreeInterfaceSocketInt) and \
            type(material_json_value) is float:
            material_json_value = int(material_json_value) + 1  # Shader values are one-based while material data is zero-based indexing
        elif self.is_number_of_values_mismatch(input_object, material_json_value):
            material_json_value = material_json_value[:3]
        return material_json_value

    def set_up_outline_material_data(self, body_part, file):
        self.set_up_outline_material_data_with_tooltips(body_part, file)

    def set_up_outline_material_data_with_tooltips(self, body_part, file):
        for scene_object in bpy.context.scene.objects.values():
            for modifier in scene_object.modifiers:
                if f'Outlines {body_part}' in modifier.name or f'Outlines {file.name.rsplit("_", 1)[0]}' in modifier.name:
                    print(f"INFO: Modifying '{modifier.name}' using '{file.name}'")
                    sockets = [item for item in modifier.node_group.interface.items_tree if item.item_type == 'SOCKET']
                    for socket in sockets:
                        material_data_key = socket.description  # Tooltip

                        if self.is_tooltip_TexEnv(material_data_key):
                            m_TexEnvs_keys: mTexEnvsKeys = self.get_TexEnv_Keys(material_data_key)
                            m_TexEnv_values = self.get_value_in_json_parser(self.material_data_parser, m_TexEnvs_keys.m_TexEnvs_key)
                            if m_TexEnv_values:
                                material_json_value = m_TexEnv_values.get(m_TexEnvs_keys.key)
                                material_json_value = (
                                    material_json_value.get('X') or 0.0, 
                                    material_json_value.get('Y') or 0.0, 
                                    material_json_value.get('Z') or 0.0
                                )
                        else:
                            material_json_value = self.get_value_in_json_parser(self.material_data_parser, material_data_key)
                        if material_json_value is not None and type(material_json_value) is not dict:  # Explicit None check in case value is falsy
                            try:
                                material_json_value = self.__manipulate_material_data_to_shader_value(
                                    material_data_key, 
                                    material_json_value,
                                    socket
                                )
                                set_modifier_property(modifier, socket.identifier, material_json_value)
                            except AttributeError as ex:
                                print(f'Did not find {socket.name} in {self.material.name}/{self.outline_material.name} material using {self} \
                                    Falling back to next MaterialDataApplier version')
                                raise ex
                            except TypeError as ex:
                                print(f'ERROR: {ex} on {socket.name} in {self.material.name}/{self.outline_material.name} material using {self} for {material_json_value}')

    '''
    Specifically for handling `NS Anim` and `NS Scale`, which both have only 3 inputs, but material data has 4 (rgba)
    This was done on the shader because NodeSocketVectors can handle negative values while colors cannot
    '''
    def is_number_of_values_mismatch(self, input, material_json_value):
        return (type(input) is bpy.types.NodeSocketVector or type(input) is bpy.types.NodeTreeInterfaceSocketVector) and \
            len(input.default_value) == 3 and \
            len(material_json_value) == 4


class V2_WeaponMaterialDataApplier(V2_MaterialDataApplier):
    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup):
        super().__init__(material_data_parser, outline_material_group)

    def set_up_mesh_material_data(self):
        weapon_material = self.material
        shader_node_tree_inputs = weapon_material.node_tree.nodes[self.shader_node_tree_node_name].inputs

        super().apply_material_data(
            self.local_material_mapping,
            shader_node_tree_inputs,
        )


class HSROutlineColorTexMixin:
    def _find_hsr_outline_color_image(self, tex_name):
        """Locate an already-loaded or on-disk HSR _OutlineColorTex image."""
        import os
        tex_low = tex_name.lower()
        for img in bpy.data.images:
            stem = os.path.splitext(img.name)[0].lower()
            if img.name.lower() == tex_low or stem == tex_low:
                return img

        from setup_wizard.import_order import get_active_character_directory
        char_dir = get_active_character_directory()
        if not char_dir or not os.path.isdir(char_dir):
            return None

        exts = ('.png', '.tga', '.dds', '.webp', '.jpg', '.jpeg')
        for root, dirs, files in os.walk(char_dir):
            dirs[:] = sorted((d for d in dirs if d != "__MACOSX" and not d.startswith(".")), key=str.casefold)
            if "__MACOSX" in root:
                continue
            for fname in sorted(files, key=str.casefold):
                if fname.startswith("._") or fname.startswith("."):
                    continue
                stem, ext = os.path.splitext(fname)
                if stem.lower() == tex_low and ext.lower() in exts:
                    try:
                        img = bpy.data.images.load(os.path.join(root, fname), check_existing=True)
                        try:
                            img.colorspace_settings.name = 'sRGB'
                        except Exception:
                            pass
                        return img
                    except Exception:
                        return None
        return None

    def _apply_hsr_outline_color_tex(self):
        """Wire _OutlineColorTex * _OutlineColor0 into the HSR outline shader when present."""
        if not self.outline_material or not self.outline_material.node_tree or self.material_data_parser is None:
            return
        tex_env = self.get_value_in_json_parser(self.material_data_parser, '_OutlineColorTex')
        if not isinstance(tex_env, dict):
            return
        tex_info = tex_env.get('m_Texture')
        if not isinstance(tex_info, dict) or tex_info.get('IsNull', False):
            return
        tex_name = tex_info.get('Name')
        if not tex_name:
            return

        outline_node = self._get_outline_shader_node()
        if not outline_node:
            return
        target_name = self.outline_mapping.get('_OutlineColor0') or self.outline_mapping.get('_OutlineColor')
        target_input = outline_node.inputs.get(target_name) if target_name else None
        if target_input is None:
            return

        img = self._find_hsr_outline_color_image(tex_name)
        if img is None:
            return

        tree = self.outline_material.node_tree
        nodes = tree.nodes
        links = tree.links

        tex_node = nodes.get('HSR_OutlineColorTex')
        if tex_node is None:
            tex_node = nodes.new('ShaderNodeTexImage')
            tex_node.name = 'HSR_OutlineColorTex'
            tex_node.label = 'Outline Color Texture'
            tex_node.location = (outline_node.location.x - 520, outline_node.location.y - 120)
        tex_node.image = img

        mul_node = nodes.get('HSR_OutlineColorTex_Mul')
        if mul_node is None:
            mul_node = nodes.new('ShaderNodeMix')
            mul_node.name = 'HSR_OutlineColorTex_Mul'
            mul_node.label = 'Outline Color Multiply'
            mul_node.data_type = 'RGBA'
            mul_node.blend_type = 'MULTIPLY'
            mul_node.clamp_factor = True
            mul_node.location = (outline_node.location.x - 240, outline_node.location.y - 120)
        mul_node.inputs[0].default_value = 1.0
        try:
            mul_node.inputs[7].default_value = tuple(target_input.default_value)
        except Exception:
            pass

        for lk in list(target_input.links):
            links.remove(lk)
        links.new(tex_node.outputs['Color'], mul_node.inputs[6])
        links.new(mul_node.outputs[2], target_input)

    def set_up_outline_colors(self):
        super().set_up_outline_colors()
        self._apply_hsr_outline_color_tex()


class V2_HSR_MaterialDataApplier(HSROutlineColorTexMixin, V2_MaterialDataApplier):
    outline_mapping = {
        '_OutlineColor0': 'Outline Color 0',
        '_OutlineColor1': 'Outline Color 1',
        '_OutlineColor2': 'Outline Color 2',
        '_OutlineColor3': 'Outline Color 3',
        '_OutlineColor4': 'Outline Color 4',
        '_OutlineColor5': 'Outline Color 5',
        '_OutlineColor6': 'Outline Color 6',
        '_OutlineColor7': 'Outline Color 7',
    }

    face_outline_mapping = {
        '_OutlineColor': 'Outline Color 0',
    }

    local_material_mapping = {
        '_EnableAlphaCutoff': 'Use Alpha',
        '_SpecularColor0': '_SpecularColor0',
        '_SpecularColor1': '_SpecularColor1',
        '_SpecularColor2': '_SpecularColor2',
        '_SpecularColor3': '_SpecularColor3',
        '_SpecularColor4': '_SpecularColor4',
        '_SpecularColor5': '_SpecularColor5',
        '_SpecularColor6': '_SpecularColor6',
        '_SpecularColor7': '_SpecularColor7',
        '_SpecularRoughness0': '_SpecularRoughness0',
        '_SpecularRoughness1': '_SpecularRoughness1',
        '_SpecularRoughness2': '_SpecularRoughness2',
        '_SpecularRoughness3': '_SpecularRoughness3',
        '_SpecularRoughness4': '_SpecularRoughness4',
        '_SpecularRoughness5': '_SpecularRoughness5',
        '_SpecularRoughness6': '_SpecularRoughness6',
        '_SpecularRoughness7': '_SpecularRoughness7',
        '_SpecularIntensity0': '_SpecularIntensity0',
        '_SpecularIntensity1': '_SpecularIntensity1',
        '_SpecularIntensity2': '_SpecularIntensity2',
        '_SpecularIntensity3': '_SpecularIntensity3',
        '_SpecularIntensity4': '_SpecularIntensity4',
        '_SpecularIntensity5': '_SpecularIntensity5',
        '_SpecularIntensity6': '_SpecularIntensity6',
        '_SpecularIntensity7': '_SpecularIntensity7',
        '_SpecularShininess0': '_SpecularShininess0',
        '_SpecularShininess1': '_SpecularShininess1',
        '_SpecularShininess2': '_SpecularShininess2',
        '_SpecularShininess3': '_SpecularShininess3',
        '_SpecularShininess4': '_SpecularShininess4',
        '_SpecularShininess5': '_SpecularShininess5',
        '_SpecularShininess6': '_SpecularShininess6',
        '_SpecularShininess7': '_SpecularShininess7',
        '_StockDarkcolor': '_StockDarkcolor',
        '_Stockcolor': '_StockColor',
        '_StockRoughness': '_StockRoughness',
        '_Stockpower': '_Stockpower',
        '_Stockpower1': '_Stockpower1',
        '_StockDarkWidth': '_StockDarkWidth',
        '_StockSP': '_StockSP',
    }

    shader_node_tree_node_name = 'Group'
    outlines_node_tree_node_name = 'グループ.008'

    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup):
        super().__init__(material_data_parser, outline_material_group)

        mat_name = self.material.name if self.material else (self.outline_material.name if self.outline_material else '')
        if 'Face' in mat_name:
            self.outline_mapping = self.face_outline_mapping

    def set_up_mesh_material_data(self):
        if not self.material or not self.material.node_tree:
            return
        node = self.material.node_tree.nodes.get(self.shader_node_tree_node_name)
        if not node:
            return
        shader_node_tree_inputs = node.inputs

        super().apply_material_data(
            self.local_material_mapping,
            shader_node_tree_inputs,
        )


class StellarToon_MaterialDataApplier(HSROutlineColorTexMixin, V2_MaterialDataApplier):
    outline_mapping = {
        # '_OutlineColorIntensity': 'Outline Intensity',
        '_OutlineColor0': 'Outline Color 1',
        '_OutlineColor1': 'Outline Color 2',
        '_OutlineColor2': 'Outline Color 3',
        '_OutlineColor3': 'Outline Color 4',
        '_OutlineColor4': 'Outline Color 5',
        '_OutlineColor5': 'Outline Color 6',
        '_OutlineColor6': 'Outline Color 7',
        '_OutlineColor7': 'Outline Color 8',
    }

    face_outline_mapping = {
        '_OutlineColor': 'Outline Color 1',
    }

    hair_material_mapping = {
        '_SpecularColor0': 'Specular Color',
        '_SpecularRoughness0': 'Specular Roughness',
        '_SpecularIntensity0': 'Specular Intensity',
        '_SpecularShininess0': 'Specular Shininess',
        '_SpecularShadowOffset': 'Specular Shadow Offset',
        '_SpecularShadowIntensity': 'Specular Shadow Intensity',
    }

    face_material_mapping = {
        '_EyeShadowColor': 'Eye Shadow Color',
        '_ShadowColor': 'Warm Shadow Color',
        '_DarkColor': 'Cool Shadow Color',
        '_NoseLinePower': 'Nose Line Power',
        '_NoseLineColor': 'Nose Line Color',
    }

    local_material_mapping = {
        '_SpecularColor0': 'Specular Color 1',
        '_SpecularColor1': 'Specular Color 2',
        '_SpecularColor2': 'Specular Color 3',
        '_SpecularColor3': 'Specular Color 4',
        '_SpecularColor4': 'Specular Color 5',
        '_SpecularColor5': 'Specular Color 6',
        '_SpecularColor6': 'Specular Color 7',
        '_SpecularColor7': 'Specular Color 8',
        '_SpecularRoughness0': 'Specular Roughness 1',
        '_SpecularRoughness1': 'Specular Roughness 2',
        '_SpecularRoughness2': 'Specular Roughness 3',
        '_SpecularRoughness3': 'Specular Roughness 4',
        '_SpecularRoughness4': 'Specular Roughness 5',
        '_SpecularRoughness5': 'Specular Roughness 6',
        '_SpecularRoughness6': 'Specular Roughness 7',
        '_SpecularRoughness7': 'Specular Roughness 8',
        '_SpecularIntensity0': 'Specular Intensity 1',
        '_SpecularIntensity1': 'Specular Intensity 2',
        '_SpecularIntensity2': 'Specular Intensity 3',
        '_SpecularIntensity3': 'Specular Intensity 4',
        '_SpecularIntensity4': 'Specular Intensity 5',
        '_SpecularIntensity5': 'Specular Intensity 6',
        '_SpecularIntensity6': 'Specular Intensity 7',
        '_SpecularIntensity7': 'Specular Intensity 8',
        '_SpecularShininess0': 'Specular Shininess 1',
        '_SpecularShininess1': 'Specular Shininess 2',
        '_SpecularShininess2': 'Specular Shininess 3',
        '_SpecularShininess3': 'Specular Shininess 4',
        '_SpecularShininess4': 'Specular Shininess 5',
        '_SpecularShininess5': 'Specular Shininess 6',
        '_SpecularShininess6': 'Specular Shininess 7',
        '_SpecularShininess7': 'Specular Shininess 8',
        '_Stockcolor': 'Stockings Color',
        '_StockDarkcolor': 'Stockings Darkened Color',
        '_StockDarkWidth': 'Stockings Rim Width',
        '_Stockpower': 'Stockings Power',
        '_Stockpower1': 'Stockings Lighted Width',
        '_StockSP': 'Stockings Lighted Intensity',
        '_StockRoughness': 'Stockings Texture Intensity',
        '_Stockthickness': 'Stockings Thickness',
    }

    shader_node_tree_node_name = 'Group.006'
    outlines_node_tree_node_name = 'Group.006'

    def __init__(self, material_data_parser, outline_material_group: OutlineMaterialGroup):
        super().__init__(material_data_parser, outline_material_group)

        mat_name = self.material.name if self.material else (self.outline_material.name if self.outline_material else '')
        if 'Face' in mat_name:
            self.outline_mapping = self.face_outline_mapping

    def _get_mesh_shader_node(self):
        if not self.material or not self.material.node_tree:
            return None
        nodes = self.material.node_tree.nodes
        node = nodes.get(self.shader_node_tree_node_name)
        if node:
            return node
        for n in nodes:
            if n.type == 'GROUP' and n.node_tree:
                nt_name = n.node_tree.name.lower()
                if 'stellartoon' in nt_name:
                    return n
                if any(inp in n.inputs for inp in ('Specular Color 1', 'Warm Shadow Color', 'Eye Shadow Color')):
                    return n
        return None

    def set_up_mesh_material_data(self):
        if not self.material or not self.material.node_tree:
            return
        shader_node = self._get_mesh_shader_node()
        if not shader_node:
            return
        shader_node_tree_inputs = shader_node.inputs

        if 'Hair' in self.material.name:
            super().apply_material_data(
                self.hair_material_mapping,
                shader_node_tree_inputs,
            )
        elif 'Face' in self.material.name:
            super().apply_material_data(
                self.face_material_mapping,
                shader_node_tree_inputs,
            )
            enable_em = shader_node.inputs.get('Enable Emission')
            if enable_em:
                enable_em.default_value = 1.0
        else:
            super().apply_material_data(
                self.local_material_mapping,
                shader_node_tree_inputs,
            )

