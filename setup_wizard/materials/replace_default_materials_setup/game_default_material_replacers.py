# Author: michael-gh1

import bpy
import os
import re
import json


from abc import ABC, abstractmethod
from bpy.types import Context, Operator
from setup_wizard.domain.shader_node_names import ShaderNodeNames, StellarToonShaderNodeNames, V2_GenshinShaderNodeNames, V3_GenshinShaderNodeNames, V4_PrimoToonShaderNodeNames
from setup_wizard.domain.star_cloak_types import StarCloakTypes
from setup_wizard.domain.material_identifier_service import PunishingGrayRavenMaterialIdentifierService

from setup_wizard.import_order import CHARACTER_MODEL_FOLDER_FILE_PATH, NextStepInvoker, get_actual_material_name_for_dress, get_cache, get_active_character_directory


from setup_wizard.domain.game_types import GameType
from setup_wizard.materials.scope import (
    iter_scoped_material_names,
    iter_scoped_materials,
    iter_scoped_node_groups,
    iter_template_materials,
)
from setup_wizard.domain.shader_identifier_service import GenshinImpactShaders, HonkaiStarRailShaders, ShaderIdentifierService, \
    ShaderIdentifierServiceFactory
from setup_wizard.domain.shader_material_names import StellarToonShaderMaterialNames, V3_BonnyFestivityGenshinImpactMaterialNames, V2_FestivityGenshinImpactMaterialNames, \
    ShaderMaterialNames, Nya222HonkaiStarRailShaderMaterialNames, JaredNytsPunishingGrayRavenShaderMaterialNames, V4_PrimoToonGenshinImpactMaterialNames, \
    ZenlessZoneZeroShaderMaterialNames, DURIN_DARK_EYE_MATERIAL_NAME, DURIN_NORMAL_EYE_MATERIAL_NAME, DURIN_EYE_MATERIAL_NAMES
from setup_wizard.materials.texture_import_setup.texture_importer_types import TextureImporterType, find_all_image_nodes_by_category, is_vodyanitsa_character
from setup_wizard.domain.shader_material_name_keywords import ShaderMaterialNameKeywords
from setup_wizard.utils.genshin_body_part_deducer import get_monster_body_part_name, \
    get_npc_mesh_body_part_name
from setup_wizard.utils.shader_output_utils import surface_shader_output
from setup_wizard.utils.zzz_material_json import is_untextured, load_zzz_material_jsons


def _is_vodyanitsa_for_crystal(material_name=None, mesh=None):
    """Gate Crystal transparency nodes to Vodyanitsa only."""
    try:
        if material_name and 'vodyanitsa' in str(material_name).lower():
            return True
    except Exception:
        pass
    try:
        if mesh is not None and 'vodyanitsa' in str(getattr(mesh, 'name', '')).lower():
            return True
        parent = getattr(mesh, 'parent', None) if mesh is not None else None
        if parent is not None and 'vodyanitsa' in str(getattr(parent, 'name', '')).lower():
            return True
    except Exception:
        pass
    try:
        return bool(is_vodyanitsa_character())
    except Exception:
        return False


def classify_pupil_faces(mesh_obj):
    """
    Classifies pupil mesh faces into outer layer (front/highlight) and inner layer (back/base pupil).
    In Genshin characters with the new eye system, each eye has an outer highlight layer
    and an inner base pupil layer.
    """
    import bmesh
    from mathutils import Vector

    if not mesh_obj or mesh_obj.type != 'MESH' or not mesh_obj.data.polygons:
        return set(), set()

    bm = bmesh.new()
    bm.from_mesh(mesh_obj.data)
    visited = set()
    islands = []
    for face in bm.faces:
        if face.index in visited:
            continue
        island = []
        queue = [face]
        visited.add(face.index)
        while queue:
            fl = queue.pop()
            island.append(fl)
            for edge in fl.edges:
                for linked_f in edge.link_faces:
                    if linked_f.index not in visited:
                        visited.add(linked_f.index)
                        queue.append(linked_f)
        islands.append(island)

    if not islands:
        bm.free()
        return set(), set()

    avg_normal = sum((f.normal for f in bm.faces), Vector()).normalized() if bm.faces else Vector((0, 0, 1))
    if avg_normal.length < 1e-4:
        avg_normal = Vector((0, 0, 1))

    uv_lay = bm.loops.layers.uv.active

    island_info = []
    for isl in islands:
        center = sum((f.calc_center_median() for f in isl), Vector()) / len(isl)
        depth = center.dot(avg_normal)
        uv_span = 0.0
        if uv_lay:
            uvs = [l[uv_lay].uv for f in isl for l in f.loops]
            if uvs:
                u_span = max(u.x for u in uvs) - min(u.x for u in uvs)
                v_span = max(u.y for u in uvs) - min(u.y for u in uvs)
                uv_span = max(u_span, v_span)
        island_info.append({
            'face_indices': [f.index for f in isl],
            'center': center,
            'depth': depth,
            'face_count': len(isl),
            'uv_span': uv_span
        })

    # Group by eye (left vs right) based on lateral X coordinate
    xs = [info['center'].x for info in island_info]
    if min(xs) < 0 and max(xs) > 0:
        split_x = 0.0
    else:
        split_x = (min(xs) + max(xs)) / 2.0

    left_islands = [info for info in island_info if info['center'].x < split_x]
    right_islands = [info for info in island_info if info['center'].x >= split_x]

    outer_faces = set()
    inner_faces = set()

    for side_islands in [left_islands, right_islands]:
        if len(side_islands) <= 1:
            for info in side_islands:
                inner_faces.update(info['face_indices'])
            continue

        has_100 = any(info['face_count'] == 100 for info in side_islands)
        # Compare spans within each eye: legacy pupils such as Prune use a
        # small texture-atlas region for both the iris and its highlight.
        # Absolute 0..1 thresholds miss that contrast and fall back to depth,
        # which can select the entire iris when the highlight is off-center.
        max_uv_span = max(info['uv_span'] for info in side_islands)
        full_uv_contrast = (
            any(0 < info['uv_span'] < 0.35 for info in side_islands) and
            max_uv_span > 0.70
        )
        highlight_uv_limit = 0.35 if full_uv_contrast else max_uv_span * 0.35
        has_uv_contrast = max_uv_span > 0 and any(
            0 < info['uv_span'] < highlight_uv_limit for info in side_islands
        )

        side_outer = []
        if has_uv_contrast:
            # Highlight UVs occupy a smaller region than the base pupil UVs.
            for info in side_islands:
                if 0 < info['uv_span'] < highlight_uv_limit:
                    side_outer.append(info)
        elif has_100:
            # Standard 100-face highlight discs (Vodyanitsa, Odette, Anastasya)
            for info in side_islands:
                if info['face_count'] == 100:
                    side_outer.append(info)
        else:
            outer_cand = max(side_islands, key=lambda x: x['depth'])
            side_outer.append(outer_cand)

        for info in side_islands:
            if info in side_outer:
                outer_faces.update(info['face_indices'])
            else:
                inner_faces.update(info['face_indices'])

    bm.free()
    return outer_faces, inner_faces


def join_pupil_and_highlight_meshes(material_names=None):
    """
    If separate mesh objects exist for pupil inner and outer/highlight layers,
    joins them into a single mesh object named 'Pupil' with 2 materials.
    Returns the unified mesh object (or None).
    """
    candidate_meshes = []
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        n_low = obj.name.lower()
        mat_names_low = [slot.material.name.lower() for slot in obj.material_slots if slot.material]

        if any(m.startswith('beyd_avatar_') for m in mat_names_low):
            continue

        if any(ex in n_low for ex in ['eyestar', 'star', 'brow', 'face_eye', 'body', 'hair', 'bang', 'dress', 'mic', 'tail', 'ribbon']):
            continue

        is_pupil = ('pupil' in n_low or 'pupila' in n_low or
                    any('pupil' in m or 'pupila' in m for m in mat_names_low))
        is_highlight = ('highlight' in n_low or
                        any('highlight' in m for m in mat_names_low))

        if is_pupil or is_highlight:
            from setup_wizard.utils.aether_gun_pupil import is_aether_gun
            if is_aether_gun(obj):
                continue
            candidate_meshes.append(obj)

    if not candidate_meshes:
        return None

    if len(candidate_meshes) <= 1:
        return candidate_meshes[0]

    primary = next((m for m in candidate_meshes if m.name.lower() == 'pupil'), None)
    if not primary:
        primary = max(candidate_meshes, key=lambda m: len(m.data.vertices))

    others = [m for m in candidate_meshes if m != primary]

    try:
        if bpy.context.view_layer.objects.active and bpy.context.view_layer.objects.active.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

    for o in bpy.context.selected_objects:
        o.select_set(False)

    for o in others:
        o.select_set(True)
    primary.select_set(True)
    bpy.context.view_layer.objects.active = primary

    print(f"[GENSHIN SETUP] Joining separate pupil/highlight meshes {[o.name for o in others]} into '{primary.name}'")
    try:
        bpy.ops.object.join()
    except Exception as e:
        print(f"[GENSHIN SETUP] Error joining pupil meshes: {e}")

    primary.name = "Pupil"
    setup_new_pupil_highlight_layer(primary, material_names)
    return primary


def is_specific_character(character_name: str, mesh=None, material=None, *, allow_context=True) -> bool:
    """Match a character by its objects/materials, optionally falling back to context.

    Pass allow_context=False for changes that must stay scoped to one object
    when several characters share the scene. Material names may also be strings
    from source JSON files.
    """
    if not character_name:
        return False
    target = character_name.strip().lower()

    def matches_material(candidate):
        if isinstance(candidate, str):
            return target in candidate.lower()
        if candidate:
            original_name = candidate.get('_original_material_name', '') if hasattr(candidate, 'get') else ''
            names = (getattr(candidate, 'name', ''), original_name)
            return any(target in name.lower() for name in names)
        return False

    if matches_material(material):
        return True

    if mesh:
        if target in mesh.name.lower():
            return True
        if mesh.parent and target in mesh.parent.name.lower():
            return True
        armature = mesh.find_armature() if hasattr(mesh, 'find_armature') else None
        if armature and (target in armature.name.lower() or target in armature.data.name.lower()):
            return True
        for slot in getattr(mesh, "material_slots", []):
            if matches_material(slot.material):
                return True

    if not allow_context:
        return False
    try:
        from setup_wizard.import_order import get_active_character_directory
        char_dir = get_active_character_directory() or bpy.context.scene.get("setup_wizard_imported_fbx_path", "")
        if char_dir and target in str(char_dir).lower():
            return True
    except Exception:
        pass

    if material is None and mesh is None:
        for mname in iter_scoped_material_names():
            if target in mname.lower():
                return True
        for o in bpy.data.objects:
            if target in o.name.lower():
                return True
        for img in bpy.data.images:
            if target in img.name.lower():
                return True
    return False


def is_durin_character(mesh=None):
    """Detects if the character model or context corresponds to Durin."""
    return is_specific_character('durin', mesh=mesh)


def is_danica_character(mesh=None, material=None):
    """Detects if the character model, material, or context corresponds strictly to Danica."""
    return is_specific_character('danica', mesh=mesh, material=material)


# Centralized registry for character-specific shader socket overrides:
# { character_name: { target_body_part: { socket_name: default_value } } }
CHARACTER_SHADER_OVERRIDES = {
    'danica': {
        'face': {
            'Cold Shadow Color 2': (1.0, 1.0, 1.0, 1.0),
            'Cold Shadow Color 3': (1.0, 1.0, 1.0, 1.0),
            'Warm Shadow Color 2': (1.0, 1.0, 1.0, 1.0),
            'Warm Shadow Color 3': (1.0, 1.0, 1.0, 1.0),
        }
    }
}


def apply_character_shader_overrides(material=None, mesh=None, char_name=None):
    """Scalable applier for character-specific shader overrides via the character_custom_setups registry."""
    try:
        from setup_wizard.character_custom_setups import apply_profile_shader_overrides
        apply_profile_shader_overrides(material=material, mesh=mesh, char_name=char_name)
    except Exception:
        pass
    # Also apply any legacy entries in CHARACTER_SHADER_OVERRIDES if not already covered by a profile
    for character, parts_config in CHARACTER_SHADER_OVERRIDES.items():
        if char_name:
            if char_name.lower() != character:
                continue
        elif not is_specific_character(character, mesh=mesh, material=material):
            continue

        for part, socket_overrides in parts_config.items():
            mats = [material] if material else [
                m for m in iter_scoped_materials()
                if getattr(m, 'use_nodes', False) and m.node_tree and part in m.name.lower()
            ]
            for mat in mats:
                if not mat or not getattr(mat, 'node_tree', None) or part not in mat.name.lower():
                    continue
                for node in mat.node_tree.nodes:
                    if node.type == 'GROUP' and node.node_tree:
                        for sock_name, val in socket_overrides.items():
                            sock = node.inputs.get(sock_name)
                            if sock is not None:
                                sock.default_value = val


def apply_danica_face_shadow_colors(material=None):
    """Sets Cold/Warm Shadow Color 2 and 3 to (1.0, 1.0, 1.0, 1.0) on Danica's face material(s)."""
    apply_character_shader_overrides(material=material, char_name='danica')




def _is_shader_eye_material(mat):
    """True when the material carries a shader node setup.

    Plain FBX materials only have a Principled BSDF tree, while shader
    materials expose one of the shader group nodes (PrimoToon / HoYoToon /
    Body Shader). Used to tell a properly set up eye material apart from a
    raw FBX material that was never replaced.
    """
    if mat is None or not getattr(mat, 'use_nodes', False):
        return False
    nt = getattr(mat, 'node_tree', None)
    if nt is None:
        return False
    try:
        nodes = nt.nodes
    except Exception:
        return False
    for key in ('PrimoToon', 'HoYoToon', 'Body Shader'):
        try:
            if nodes.get(key) is not None:
                return True
        except Exception:
            continue
    return False


def _ensure_durin_eye_material(current_mat, target_name, template_mat, legacy_names=()):
    """Returns the dedicated Durin eye material named ``target_name``.

    Reuses the already-correct material when present, migrates legacy
    Durin shader materials (ex. "HoYoverse - Durin New Pupil" / ".001")
    in place, repairs slots holding non-shader (raw FBX) materials, and
    otherwise copies the template. Shared templates are never renamed in
    place so other characters reusing them keep working.
    """
    # 1. Slot already holds the proper shader material.
    if (current_mat is not None and current_mat.name == target_name
            and _is_shader_eye_material(current_mat)):
        return current_mat
    # 2. Another proper material already has the right name: reuse it.
    existing = bpy.data.materials.get(target_name)
    if (existing is not None and existing is not current_mat
            and _is_shader_eye_material(existing)):
        return existing
    # 3. The name is held by a non-shader (broken) material: drop it when
    #    unused, else move it aside so the dedicated copy can take the name.
    if existing is not None and not _is_shader_eye_material(existing):
        try:
            if getattr(existing, 'users', 1) == 0:
                bpy.data.materials.remove(existing)
            else:
                base = target_name + ' (Old)'
                candidate, index = base, 1
                while bpy.data.materials.get(candidate) is not None:
                    index += 1
                    candidate = f'{base}.{index:03d}'
                existing.name = candidate
        except Exception:
            pass
        existing = bpy.data.materials.get(target_name)
        if (existing is not None and existing is not current_mat
                and _is_shader_eye_material(existing)):
            return existing
    # 4. Migrate a legacy Durin shader material in place.
    if (current_mat is not None and current_mat.name in legacy_names
            and _is_shader_eye_material(current_mat)):
        try:
            current_mat.name = target_name
        except Exception:
            pass
        if current_mat.name == target_name:
            return current_mat
    # 5. Fresh dedicated copy of the template.
    new_mat = template_mat.copy()
    try:
        new_mat.name = target_name
    except Exception:
        pass
    try:
        new_mat.use_fake_user = True
    except Exception:
        pass
    return new_mat


def setup_durin_pupil_materials(mesh, new_pupil_mat, material_names=None):
    """
    Sets up Durin's pupil materials (Durin only):
    - Slot 0 (Slot 1 in UI): "HoYoverse - Durin Dark Eye": dedicated New Pupil
      copy with PupilaTodo (dark base eyes).
    - Slot 1 (Slot 2 in UI): "HoYoverse - Durin Normal Eye": dedicated New Pupil
      copy with the Hair diffuse texture connected directly to PrimoToon's
      Diffuse Color (normal/special eyes).
    - Outer faces (highlights) -> material_index 1
    - Inner faces -> material_index 0
    """
    if not mesh or not new_pupil_mat:
        return

    while len(mesh.material_slots) < 2:
        mesh.data.materials.append(None)

    template_mat = new_pupil_mat

    # Slot 0 -> Dark Eye (dedicated copy, never the shared template).
    dark_eye = _ensure_durin_eye_material(
        mesh.material_slots[0].material if len(mesh.material_slots) > 0 else None,
        DURIN_DARK_EYE_MATERIAL_NAME,
        template_mat,
        legacy_names=('HoYoverse - Durin New Pupil',),
    )
    mesh.material_slots[0].material = dark_eye

    # Slot 1 -> Normal Eye (dedicated copy).
    new_pupil_two = _ensure_durin_eye_material(
        mesh.material_slots[1].material if len(mesh.material_slots) > 1 else None,
        DURIN_NORMAL_EYE_MATERIAL_NAME,
        template_mat,
        legacy_names=(
            'HoYoverse - Durin New Pupil.001',
            'HoYoverse - Durin New Pupil Two',
        ),
    )

    mesh.material_slots[1].material = new_pupil_two

    while len(mesh.material_slots) > 2:
        mesh.data.materials.pop(index=len(mesh.material_slots) - 1)

    # In new_pupil_two: set Hair texture on Diffuse image node and connect Color directly to PrimoToon
    if getattr(new_pupil_two, 'node_tree', None):
        nt = new_pupil_two.node_tree
        hair_img = None
        for img in bpy.data.images:
            i_low = img.name.lower()
            if 'hair' in i_low and 'diffuse' in i_low:
                hair_img = img
                break
        if not hair_img:
            for mat in iter_scoped_materials():
                if 'hair' in mat.name.lower() and getattr(mat, 'node_tree', None):
                    for n in mat.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image and 'diffuse' in n.image.name.lower():
                            hair_img = n.image
                            break
                if hair_img:
                    break
        if not hair_img:
            try:
                from setup_wizard.import_order import get_active_character_directory
                import os
                char_dir = get_active_character_directory() or bpy.context.scene.get("setup_wizard_imported_fbx_path", "")
                if char_dir:
                    base_dir = char_dir if os.path.isdir(char_dir) else os.path.dirname(char_dir)
                    tex_dir = os.path.join(base_dir, "Textures") if os.path.isdir(os.path.join(base_dir, "Textures")) else base_dir
                    if os.path.isdir(tex_dir):
                        for f in os.listdir(tex_dir):
                            if not f.startswith("._") and not f.startswith(".") and 'hair' in f.lower() and 'diffuse' in f.lower() and f.lower().endswith(('.png', '.tga', '.dds')):
                                p = os.path.normpath(os.path.join(tex_dir, f))
                                hair_img = bpy.data.images.get(f) or bpy.data.images.load(filepath=p, check_existing=True)
                                break
            except Exception:
                pass

        diffuse_node = nt.nodes.get('Main_Diffuse')
        if not diffuse_node:
            for n in nt.nodes:
                if n.type == 'TEX_IMAGE' and ('diffuse' in n.name.lower() or 'diffuse' in (n.label or '').lower()):
                    diffuse_node = n
                    break

        if diffuse_node and hair_img:
            diffuse_node.image = hair_img
            diffuse_node.label = 'Diffuse (sRGB) (Channel Packed)'
            hair_img.alpha_mode = 'CHANNEL_PACKED'
            hair_img.colorspace_settings.name = 'sRGB'

        primo_node = nt.nodes.get('PrimoToon') or nt.nodes.get('HoYoToon') or nt.nodes.get('Body Shader')
        if primo_node:
            lightmap_ao = primo_node.inputs.get('Toggle Lightmap AO')
            if lightmap_ao is not None:
                lightmap_ao.default_value = False
        if primo_node and diffuse_node:
            diffuse_sock = primo_node.inputs.get('Diffuse Color') or primo_node.inputs.get('Color')
            if diffuse_sock:
                for l in list(nt.links):
                    if l.to_socket == diffuse_sock:
                        nt.links.remove(l)
                nt.links.new(diffuse_node.outputs['Color'], diffuse_sock)

        # Mix Shader setup for Dark Eyes toggle (Fac=0.0: Special Eyes, Fac=1.0: Transparent BSDF/Dark Eyes)
        out_node = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if primo_node and out_node:
            mix_node = nt.nodes.get('Mix Shader')
            if not mix_node:
                for n in nt.nodes:
                    if n.type == 'MIX_SHADER':
                        mix_node = n
                        break
            if not mix_node:
                mix_node = nt.nodes.new(type='ShaderNodeMixShader')
                mix_node.name = 'Mix Shader'
                mix_node.label = 'Mix Shader'
                mix_node.location = (out_node.location.x - 220, out_node.location.y)

            trans_node = nt.nodes.get('Transparent BSDF')
            if not trans_node:
                for n in nt.nodes:
                    if n.type == 'BSDF_TRANSPARENT':
                        trans_node = n
                        break
            if not trans_node:
                trans_node = nt.nodes.new(type='ShaderNodeBsdfTransparent')
                trans_node.name = 'Transparent BSDF'
                trans_node.label = 'Transparent BSDF'
                trans_node.location = (mix_node.location.x - 200, mix_node.location.y - 120)

            primo_out = primo_node.outputs.get('PrimoToon') or primo_node.outputs.get('Shader') or primo_node.outputs[0]
            trans_out = trans_node.outputs.get('BSDF') or trans_node.outputs[0]

            if primo_out and not any(l.from_socket == primo_out and l.to_socket == mix_node.inputs[1] for l in nt.links):
                nt.links.new(primo_out, mix_node.inputs[1])

            if trans_out and not any(l.from_socket == trans_out and l.to_socket == mix_node.inputs[2] for l in nt.links):
                nt.links.new(trans_out, mix_node.inputs[2])

            surf_sock = out_node.inputs.get('Surface')
            if surf_sock:
                for l in list(nt.links):
                    if l.to_socket == surf_sock and l.from_node != mix_node:
                        nt.links.remove(l)
                if not any(l.from_node == mix_node and l.to_socket == surf_sock for l in nt.links):
                    nt.links.new(mix_node.outputs['Shader'], surf_sock)

            # Default Fac is 0.0 (Dark Eyes disabled by default)
            mix_node.inputs[0].default_value = 0.0

        # Transparency blend modes
        new_pupil_two.blend_method = 'HASHED'
        if hasattr(new_pupil_two, 'surface_render_method'):
            new_pupil_two.surface_render_method = 'DITHERED'

    # Assign polygon indices
    outer_faces, inner_faces = classify_pupil_faces(mesh)
    if outer_faces:
        for poly in mesh.data.polygons:
            if poly.index in outer_faces:
                poly.material_index = 1
            elif poly.index in inner_faces:
                poly.material_index = 0

    arm = mesh.find_armature() or getattr(mesh, "parent", None)
    if arm and arm.type == 'ARMATURE':
        try:
            from setup_wizard.character_custom_setups import stamp_character_profile
            stamp_character_profile(arm, "genshin_durin")
        except Exception:
            pass


def remove_set_depth_nodes_from_highlight_material(material=None):
    """
    Removes any unused 'Set Depth' node from the Genshin Highlight material.
    Does not touch the .blend source file, only cleans up the material in the scene
    after it has been imported and assigned to its corresponding object.
    """
    mats_to_check = [material] if material else [
        m for m in iter_scoped_materials()
        if m and getattr(m, "use_nodes", False) and m.node_tree and 'highlight' in m.name.lower()
    ]
    for mat in mats_to_check:
        if not mat or not getattr(mat, "use_nodes", False) or not mat.node_tree:
            continue
        variants = json.loads(mat.node_tree.get('gacha_goo_links', '{}'))
        native_nodes = {name for link in variants.get('native', []) for name in (link[0], link[2])}
        nodes_to_remove = []
        for n in mat.node_tree.nodes:
            is_set_depth = False
            if 'set depth' in n.name.lower() or 'set depth' in getattr(n, 'label', '').lower():
                is_set_depth = True
            elif n.type == 'GROUP' and n.node_tree and 'set depth' in n.node_tree.name.lower():
                is_set_depth = True

            if (is_set_depth and n.name not in native_nodes
                    and not any(socket.is_linked for socket in n.outputs)):
                nodes_to_remove.append(n)
        for n in nodes_to_remove:
            try:
                mat.node_tree.nodes.remove(n)
            except Exception:
                pass


def setup_new_pupil_highlight_layer(mesh, material_names=None):
    """
    Separates the pupil mesh into inner layer (Slot 0: New Pupil) and
    outer layer (Slot 1: Genshin Highlight) by reassigning polygon material_index.
    Ensures the mesh is unified and has exactly 2 materials.
    """
    if not mesh or mesh.type != 'MESH':
        return

    from setup_wizard.utils.aether_gun_pupil import is_aether_gun, setup_single_pupil
    if is_aether_gun(mesh):
        template = next((m for m in mesh.data.materials if m and 'new pupil' in m.name.lower()), None)
        template = template or bpy.data.materials.get(getattr(material_names, 'NEW_PUPIL', 'HoYoverse - Genshin New Pupil'))
        if template:
            setup_single_pupil(mesh, template)
        return

    # Check if there are other separate pupil/highlight mesh objects in the scene to join into this mesh
    other_pupil_meshes = [
        o for o in bpy.context.scene.objects
        if o.type == 'MESH' and o != mesh and not is_aether_gun(o) and (
            'pupil' in o.name.lower() or 'pupila' in o.name.lower() or 'highlight' in o.name.lower() or
            any('pupil' in s.name.lower() or 'highlight' in s.name.lower() for s in o.material_slots if s.material)
        ) and not any(ex in o.name.lower() for ex in ['eyestar', 'star', 'brow', 'face_eye', 'body', 'hair', 'bang', 'dress', 'mic', 'tail', 'ribbon'])
    ]
    if other_pupil_meshes:
        try:
            if bpy.context.view_layer.objects.active and bpy.context.view_layer.objects.active.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        for o in bpy.context.selected_objects:
            o.select_set(False)
        for o in other_pupil_meshes:
            o.select_set(True)
        mesh.select_set(True)
        bpy.context.view_layer.objects.active = mesh
        try:
            bpy.ops.object.join()
        except Exception as e:
            print(f"[GENSHIN SETUP] Notice joining pupil meshes into {mesh.name}: {e}")

    prefix = getattr(material_names, 'MATERIAL_PREFIX', 'HoYoverse - Genshin ') if material_names else 'HoYoverse - Genshin '
    prefix_renamed = getattr(material_names, 'MATERIAL_PREFIX_AFTER_RENAME', 'HoYoverse - ') if material_names else 'HoYoverse - '

    # Ensure slot 0 has New Pupil if available
    new_pupil_name = getattr(material_names, 'NEW_PUPIL', f'{prefix}New Pupil') if material_names else f'{prefix}New Pupil'
    new_pupil_mat = (
        bpy.data.materials.get(new_pupil_name) or
        bpy.data.materials.get(f'{prefix_renamed}New Pupil') or
        bpy.data.materials.get('HoYoverse - Durin New Pupil') or
        bpy.data.materials.get(f'{prefix_renamed}Durin New Pupil') or
        bpy.data.materials.get('HoYoverse - Genshin New Pupil') or
        bpy.data.materials.get(f'{prefix}Pupil') or
        bpy.data.materials.get('HoYoverse - Genshin Pupil')
    )

    if is_durin_character(mesh):
        setup_durin_pupil_materials(mesh, new_pupil_mat, material_names)
        return

    highlight_mat_name = getattr(material_names, 'HIGHLIGHT', f'{prefix}Highlight') if material_names else f'{prefix}Highlight'

    highlight_material = (
        bpy.data.materials.get(highlight_mat_name) or
        bpy.data.materials.get(f'{prefix_renamed}Highlight') or
        bpy.data.materials.get('HoYoverse - Genshin Highlight') or
        bpy.data.materials.get('Genshin Highlight')
    )
    if not highlight_material:
        v4_highlight = bpy.data.materials.get('HoYoverse - Genshin Highlight')
        if v4_highlight:
            highlight_material = v4_highlight
        else:
            return

    # Ensure mesh has exactly 2 material slots: Slot 0 = New Pupil, Slot 1 = Highlight
    while len(mesh.material_slots) < 2:
        mesh.data.materials.append(None)

    mesh.material_slots[0].material = new_pupil_mat
    mesh.material_slots[1].material = highlight_material

    # Remove unconnected Set Depth node from highlight material
    remove_set_depth_nodes_from_highlight_material(highlight_material)

    # Remove any extra material slots past index 1
    while len(mesh.material_slots) > 2:
        mesh.data.materials.pop(index=len(mesh.material_slots) - 1)

    outer_faces, inner_faces = classify_pupil_faces(mesh)
    if outer_faces:
        for poly in mesh.data.polygons:
            if poly.index in outer_faces:
                poly.material_index = 1
            elif poly.index in inner_faces:
                poly.material_index = 0

    from setup_wizard.utils.genshin_engine_nodes import configure_genshin_engine_nodes
    configure_genshin_engine_nodes([new_pupil_mat, highlight_material])

class GameDefaultMaterialReplacer(ABC):
    @abstractmethod
    def replace_default_materials(self):
        raise NotImplementedError()


class GameDefaultMaterialReplacerFactory:
    def create(game_type: GameType, blender_operator: Operator, context: Context):
        shader_identifier_service: ShaderIdentifierService = ShaderIdentifierServiceFactory.create(game_type)
        shader = shader_identifier_service.identify_shader(bpy.data.materials, bpy.data.node_groups)

        # Because we inject the GameType via StringProperty, we need to compare using the Enum's name (a string)
        if game_type == GameType.GENSHIN_IMPACT.name:
            if shader is GenshinImpactShaders.V1_GENSHIN_IMPACT_SHADER or shader is GenshinImpactShaders.V2_GENSHIN_IMPACT_SHADER:
                material_names = V2_FestivityGenshinImpactMaterialNames
                shader_node_names = V2_GenshinShaderNodeNames
            elif shader is GenshinImpactShaders.V3_GENSHIN_IMPACT_SHADER:
                material_names = V3_BonnyFestivityGenshinImpactMaterialNames
                shader_node_names = V3_GenshinShaderNodeNames
            elif shader is GenshinImpactShaders.V1_HOYOTOON_GENSHIN_IMPACT_SHADER:
                from setup_wizard.domain.shader_material_names import V1_HoYoToonGenshinImpactMaterialNames
                from setup_wizard.domain.shader_node_names import V1_HoYoToonShaderNodeNames
                material_names = V1_HoYoToonGenshinImpactMaterialNames
                shader_node_names = V1_HoYoToonShaderNodeNames
            else:
                material_names = V4_PrimoToonGenshinImpactMaterialNames 
                shader_node_names = V4_PrimoToonShaderNodeNames
            return GenshinImpactDefaultMaterialReplacer(blender_operator, context, material_names, shader_node_names)
        elif game_type == GameType.HONKAI_STAR_RAIL.name:
            if shader is HonkaiStarRailShaders.NYA222_HONKAI_STAR_RAIL_SHADER:
                return HonkaiStarRailDefaultMaterialReplacer(blender_operator, context, Nya222HonkaiStarRailShaderMaterialNames)
            else:  # shader is HonkaiStarRailShaders.STELLARTOON_HONKAI_STAR_RAIL_SHADER
                return StellarToonDefaultMaterialReplacer(blender_operator, context, StellarToonShaderMaterialNames)
        elif game_type == GameType.PUNISHING_GRAY_RAVEN.name:
            return PunishingGrayRavenDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.ZENLESS_ZONE_ZERO.name:
            return ZenlessZoneZeroDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.NEVERNESS_TO_EVERNESS.name:
            return NevernessToEvernessDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.WUTHERING_WAVES.name:
            return WutheringWavesDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.ARKNIGHTS_ENDFIELD.name:
            return ArknightsEndfieldDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.HONKAI_IMPACT_3RD.name:
            return HonkaiImpact3rdDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.HONKAI_NEXUS_ANIMA.name:
            return HonkaiNexusAnimaDefaultMaterialReplacer(blender_operator, context)
        elif game_type == GameType.SILVER_PALACE.name:
            return SilverPalaceDefaultMaterialReplacer(blender_operator, context)
        else:
            raise Exception(f'Unknown {GameType}: {game_type}')



class GenshinImpactDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator, context, material_names: ShaderMaterialNames, shader_node_names: ShaderNodeNames):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context
        self.material_names = material_names
        self.shader_node_names = shader_node_names

    def replace_default_materials(self):
        from setup_wizard.utils.mmd_model_adapter import replace_pmx_materials
        replace_pmx_materials(self.context, self.material_names)
        try:
            join_pupil_and_highlight_meshes(self.material_names)
        except Exception as e:
            print(f"[GENSHIN SETUP] Notice in join_pupil_and_highlight_meshes: {e}")

        mesh_ignore_list = []
        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH' and mesh.name not in mesh_ignore_list]

        for mesh in meshes:
            try:
                _ = mesh.name
            except ReferenceError:
                continue
            for material_slot in list(mesh.material_slots):
                material_name = material_slot.name
                
                # If it already has our shader prefix, it was processed previously (e.g. earlier character).
                if material_name.startswith(self.material_names.MATERIAL_PREFIX) or 'highlight' in material_name.lower():
                    continue

                if (material_name.startswith(('Equip_', 'EquipSkin_'))
                        or mesh.name.startswith(('Equip_', 'EquipSkin_'))):
                    # Keep each equipment slot distinct and use the weapons template.
                    source = material_name or mesh.name
                    folder = get_active_character_directory()
                    path = os.path.join(folder, 'Materials', source + '.json') if folder else ''
                    values = {}
                    if path and os.path.isfile(path):
                        with open(path, encoding='utf-8') as handle:
                            values = json.load(handle).get('m_SavedProperties', {}).get('m_Floats') or {}
                    effect = '_SrcBlendMode' in values and '_UseTexColor' in values
                    name = self.material_names.MATERIAL_PREFIX + ('Eff_' if effect else '') + source
                    material = bpy.data.materials.get(name)
                    if material is None:
                        template = (bpy.data.materials.get(getattr(self.material_names, 'WEAPON', ''))
                                    or bpy.data.materials.get(self.material_names.BODY))
                        if template is None:
                            raise RuntimeError('Missing Genshin equipment shader for: ' + source)
                        material = template.copy()
                        if material.get('_genshin_weapon_template'):
                            from setup_wizard.utils.genshin_weapon_material_utils import localize_weapon_texture_groups
                            localize_weapon_texture_groups(material)
                        material.name = name
                        material.use_fake_user = True
                    material['_original_material_name'] = source
                    material['_genshin_equipment'] = True
                    self.__transfer_diffuse_texture(material_slot.material, material)
                    material_slot.material = material
                    continue

                # Durin's dedicated eye materials are already set up (Dark/Normal Eye).
                if material_name in DURIN_EYE_MATERIAL_NAMES:
                    continue

                mesh_body_part_name = None
                character_type = None

                if material_name.startswith('NPC'):
                    mesh_body_part_name = get_npc_mesh_body_part_name(material_name)
                    character_type = TextureImporterType.NPC
                elif material_name.startswith('Monster'):
                    mesh_body_part_name = get_monster_body_part_name(material_name)
                    character_type = TextureImporterType.MONSTER
                elif material_name.startswith(('Equip_', 'EquipSkin_')) or (mesh and mesh.name.startswith(('Equip_', 'EquipSkin_'))):
                    mesh_body_part_name = 'Body'
                    character_type = TextureImporterType.AVATAR
                elif material_name.startswith('AvatarObj') and material_name.endswith('_Mat'):
                    # Quest object materials (ex. AvatarObj_Ani_Quest_IkhorLight_01_Mat):
                    # keep the full object name as the part so each object gets
                    # its own dedicated material. Using only the last token
                    # ('Mat') would make every object share a single material
                    # whose textures get overwritten by the last processed object.
                    mesh_body_part_name = material_name[:-len('_Mat')]
                    character_type = TextureImporterType.AVATAR
                elif material_name.startswith('Eff_'):
                    # Effect object materials (ex. Eff_Fresnel_048_NO_00): keep
                    # the full name as the part so each effect gets its own
                    # dedicated material instead of sharing one per trailing
                    # token ('00'). The 'Eff' outline ignore keyword then
                    # excludes these transparent effects from outline creation
                    # by design (no outline modifier nor outline materials).
                    mesh_body_part_name = material_name
                    character_type = TextureImporterType.AVATAR
                elif material_name.startswith('Beyd_Avatar_'):
                    from setup_wizard.milastra.milastra_utils import parse_milastra_part_name
                    mesh_body_part_name = parse_milastra_part_name(material_name) or material_name.split('_')[-1]
                    character_type = TextureImporterType.AVATAR
                elif material_name.startswith('AvatarItem_') and material_name.endswith('_Eff'):
                    # Keep distinct part names for AvatarItem_*_Eff materials (e.g. Cloak_Eff,
                    # Foot_Eff, Skate_Eff on Xilonen) so transparent VFX overlays and opaque
                    # item meshes do not collide on a single 'Eff' material.
                    parts = material_name.split('_')
                    mesh_body_part_name = '_'.join(parts[-2:]) if len(parts) >= 2 else 'Eff'
                    character_type = TextureImporterType.AVATAR
                else:
                    mesh_body_part_name = material_name.split('_')[-1]
                    character_type = TextureImporterType.AVATAR

                if material_name.startswith(ShaderMaterialNameKeywords.SKILLOBJ) and material_name.endswith('Glass_Mat'):
                    mesh_body_part_name = 'Glass'
                elif material_name.startswith(ShaderMaterialNameKeywords.SKILLOBJ) and material_name.endswith('Glass_Eff_Mat'):
                    mesh_body_part_name = 'Glass_Eff'
                elif material_name.startswith(ShaderMaterialNameKeywords.SKILLOBJ):
                    # A skill can have separate Hair, Dress and Eff materials.
                    # Keep their full identity instead of merging all Wing slots.
                    mesh_body_part_name = material_name.removesuffix('_Mat')
                elif material_name.endswith('Hand_Eff_Mat'):  # Asmoday
                    mesh_body_part_name = 'StarCloak'
                elif material_name.endswith('Eye_Eff_Mat'):  # Asmoday eye effect overlay
                    mesh_body_part_name = 'Eye_Eff'
                elif material_name.endswith('Star_Mat'):  # Asmoday eye star overlay
                    mesh_body_part_name = 'EyeStar'

                is_numbered_pupil = any(
                    f'pupil{k}' in s.lower() or f'pupil_{k}' in s.lower() or f'pupil 0{k}' in s.lower() or f'pupila{k}' in s.lower() or f'pupila_{k}' in s.lower()
                    for s in [material_name, mesh.name]
                    for k in ['01', '1', '02', '2', '03', '3', '04', '4']
                ) or any(
                    'sandrone' in s.lower() or 'marionettenew' in s.lower() or 'marionette_new' in s.lower() or 'newmarionette' in s.lower() or 'vodyanitsa' in s.lower() or 'ronova' in s.lower()
                    for s in [material_name, mesh.name] + ([mesh.parent.name] if mesh.parent else [])
                )
                if not is_numbered_pupil and material_slot.material and material_slot.material.use_nodes:
                    for n in material_slot.material.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image:
                            img_lower = n.image.name.lower()
                            if any(f'pupil{k}' in img_lower or f'pupil_{k}' in img_lower or f'pupil 0{k}' in img_lower or f'pupila{k}' in img_lower for k in ['01', '1', '02', '2', '03', '3', '04', '4']):
                                is_numbered_pupil = True
                                break

                is_pupil_part = ('pupil' in material_name.lower() or 'pupila' in material_name.lower()) or (mesh_body_part_name and ('pupil' in mesh_body_part_name.lower() or 'pupila' in mesh_body_part_name.lower()))

                has_numbered_pupil_textures = None
                if not is_numbered_pupil and is_pupil_part:
                    char_dir = get_active_character_directory() or bpy.context.scene.get("setup_wizard_imported_fbx_path", "")
                    if char_dir:
                        folder = char_dir if os.path.isdir(char_dir) else os.path.dirname(char_dir)
                        if os.path.isdir(folder):
                            try:
                                found_num_pup = False
                                for _, _, fnames in os.walk(folder):
                                    for f in fnames:
                                        if f.startswith(".") or f.startswith("._"):
                                            continue
                                        f_low = f.lower()
                                        if any(tok in f_low for tok in ('pupil01', 'pupil_01', 'pupil 01', 'pupil02', 'pupil_02', 'pupil03', 'pupil04')):
                                            found_num_pup = True
                                            break
                                    if found_num_pup:
                                        break
                                has_numbered_pupil_textures = found_num_pup
                                if found_num_pup:
                                    is_numbered_pupil = True
                            except Exception:
                                pass

                # Only fall back to the face-count heuristic when no character folder was inspected
                # (never force New Pupil / PupilaTodo when the folder has zero Pupil01..04 textures,
                # as PupilaTodo renders pitch-black without numbered pupil textures, e.g. Alice/Columbina).
                if not is_numbered_pupil and is_pupil_part and has_numbered_pupil_textures is not False and mesh and mesh.type == 'MESH':
                    try:
                        o_faces, _ = classify_pupil_faces(mesh)
                        if len(o_faces) >= 100:
                            is_numbered_pupil = True
                    except Exception:
                        pass

                if mesh_body_part_name in ['Eye', 'EyeStar', 'Eyes', 'EyeShadow']:
                    mesh_body_part_name = 'Face'
                elif is_pupil_part:
                    if material_name.startswith('Beyd_Avatar_'):
                        is_numbered_pupil = False
                    else:
                        from setup_wizard.utils.aether_gun_pupil import get_single_pupil_character, TAG as AETHER_GUN_PUPIL
                        single_pupil_char = get_single_pupil_character(mesh, material_name)
                        if single_pupil_char:
                            mesh[AETHER_GUN_PUPIL] = single_pupil_char
                            is_numbered_pupil = True
                    if is_numbered_pupil:
                        mesh_body_part_name = 'New Pupil'
                    else:
                        mesh_body_part_name = 'Pupil'

                # If material_name is ever 'Dress', 'Arm' or 'Cloak', there could be issues with get_actual_material_name_for_dress()
                material_name = self.create_shader_material_if_unique_mesh(mesh, mesh_body_part_name, material_name)
                genshin_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}') or \
                                   bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX_AFTER_RENAME}{mesh_body_part_name}') or \
                                   bpy.data.materials.get(f'HoYoverse - Genshin {mesh_body_part_name}')
                if not genshin_material and mesh_body_part_name in ['Eye', 'EyeStar', 'Eyes', 'EyeShadow', 'Brow', 'Pupil', 'Pupila', 'New Pupil']:
                    genshin_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Face') or \
                                       bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}Brow')

                if genshin_material:
                    self.__transfer_diffuse_texture(material_slot.material, genshin_material)
                    material_slot.material = genshin_material
                    if mesh_body_part_name == 'New Pupil':
                        setup_new_pupil_highlight_layer(mesh, self.material_names)
                elif material_name.startswith('Beyd_Avatar_') and mesh_body_part_name:
                    template_part = 'Hair' if 'hair' in mesh_body_part_name.lower() else (
                        'Face' if mesh_body_part_name.lower() in ('eyebrow', 'face') else 'Body'
                    )
                    genshin_material = self.__clone_material_and_rename(
                        material_slot,
                        f'{self.material_names.MATERIAL_PREFIX}{template_part}',
                        mesh_body_part_name
                    )
                    if not genshin_material:
                        self.blender_operator.report({'WARNING'}, f'Could not find template material for "{template_part}", skipping material: {material_name}')
                        continue
                    self.blender_operator.report({'INFO'}, f'Replaced Milastra material: "{material_name}" with "{mesh_body_part_name}"')
                elif mesh_body_part_name and ('Dress' in mesh_body_part_name or 'Arm' in mesh_body_part_name or 'Cloak' in mesh_body_part_name):
                    # Xiao is the only character with an Arm material
                    # Dainsleif and Paimon are the only characters with Cloak materials
                    self.blender_operator.report({'INFO'}, 'Dress detected on character model!')

                    actual_material_for_dress = get_actual_material_name_for_dress(material_name, character_type.name)
                    if actual_material_for_dress == 'Cloak' or mesh_body_part_name == 'Cloak':
                        if bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VFX'):
                            actual_material_for_dress = 'VFX'
                            mesh_body_part_name = 'StarCloak'
                        elif mesh_body_part_name == 'Cloak' and character_type == TextureImporterType.AVATAR:
                            pass  # Give Dainslief basic body shader (backwards compatibility)
                        else:
                            # short-circuit, no shader available for 'Cloak' so do nothing (Paimon)
                            continue
                    elif actual_material_for_dress == 'Effect':  # Dress2 material w/ Effect texture filename (Skirk support)
                        # (dangerous) assumption that all Dress w/ Effect texture filename are Hair-type
                        actual_material_for_dress = 'Hair'  # backwards compatible before VFX shader existed, pre-v4.0

                        if bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VFX'):
                            actual_material_for_dress = 'VFX'
                            mesh_body_part_name = 'StarCloak'
                    elif actual_material_for_dress == 'Eff':  # Asmoday support
                        # (dangerous) assumption that all Eff texture filename are Body-type
                        actual_material_for_dress = 'Body'  # backwards compatible before VFX shader existed, pre-v4.0

                        if bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}VFX'):
                            actual_material_for_dress = 'VFX'
                            mesh_body_part_name = 'StarCloak'

                    genshin_material = self.__clone_material_and_rename(
                        material_slot, 
                        f'{self.material_names.MATERIAL_PREFIX}{actual_material_for_dress}', 
                        mesh_body_part_name
                    )
                    if not genshin_material:
                        self.blender_operator.report({'WARNING'}, f'Could not find template material for "{actual_material_for_dress}", skipping material: {material_name}')
                        continue
                    if genshin_material.name == f'{self.material_names.STAR_CLOAK}':
                        self.__set_glass_star_cloak_toggle(genshin_material, True)
                        self.__set_star_cloak_type(genshin_material, material_name)  # original material name, which contains character name
                    self.blender_operator.report({'INFO'}, f'Replaced material: "{material_name}" with "{actual_material_for_dress}"')
                elif material_name == 'miHoYoDiffuse':
                    material_slot.material = bpy.data.materials.get(self.material_names.BODY)
                    continue
                else:
                    self.blender_operator.report({'WARNING'}, f'Ignoring unknown mesh body part in character model: {mesh_body_part_name} / Material: {material_name}')
                    continue

                # Deprecated: I don't think cloning and renaming groups is necessary? (original commit: 6a4772e)
                # Don't need to duplicate multiple Face shader nodes
                # if genshin_material.name != f'miHoYo - Genshin Face':
                #     genshin_main_shader_node = genshin_material.node_tree.nodes.get('Group.001')
                #     genshin_main_shader_node.node_tree = self.__clone_shader_node_and_rename(genshin_material, mesh_body_part_name)
        try:
            from setup_wizard.ui.gi_ui_setup_wizard_menu import sync_genshin_shader_properties
            sync_genshin_shader_properties()
        except Exception as e_sync:
            print(f"[GI MATERIALS] Notice syncing shader properties: {e_sync}")

        try:
            apply_character_shader_overrides()
        except Exception:
            pass

        try:
            remove_set_depth_nodes_from_highlight_material()
        except Exception:
            pass

        try:
            from setup_wizard.optimization.blender_rimlight_patch import patch_all_rimlight_groups_for_blender
            patch_all_rimlight_groups_for_blender()
        except Exception:
            pass

        self.blender_operator.report({'INFO'}, 'Replaced default materials with Genshin shader materials...')

    def create_shader_material_if_unique_mesh(self, mesh, mesh_body_part_name, material_name):
        if not mesh_body_part_name:
            return material_name
        m_low = mesh_body_part_name.lower()
        if m_low in ['body1', 'body01', 'body_01']:
            body_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if body_material:
                material_name = body_material.name
        elif m_low in ['body2', 'body02', 'body_02']:
            body_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if body_material:
                material_name = body_material.name
        elif m_low in ['dress1', 'dress01', 'dress_01', 'dress2', 'dress02', 'dress_02']:
            dress_template = bpy.data.materials.get(self.material_names.DRESS) or bpy.data.materials.get(self.material_names.BODY)
            new_material = bpy.data.materials.get(f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if not new_material and dress_template:
                new_material = dress_template.copy()
                new_material.name = f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}'
                new_material.use_fake_user = True
                self.__clear_material_images(new_material)
            material_name = new_material.name if new_material else material_name
        elif mesh_body_part_name == 'EffectHair':  # Furina
            hair_material = self.create_hair_material(self.material_names, self.material_names.EFFECT_HAIR)
            if hair_material:
                material_name = hair_material.name
        elif mesh_body_part_name == 'Effect':  # Furina (Default)
            hair_material = self.create_hair_material(self.material_names, self.material_names.EFFECT)
            if hair_material:
                material_name = hair_material.name
        elif mesh_body_part_name == 'Helmet':  # Frem
            helmet_material = self.create_hair_material(self.material_names, self.material_names.HELMET)
            if helmet_material:
                material_name = helmet_material.name
        elif mesh_body_part_name == 'HelmetEmo':  # Frem
            helmet_material = self.create_hair_material(self.material_names, self.material_names.HELMET_EMO)
            if helmet_material:
                material_name = helmet_material.name
        elif mesh_body_part_name == 'Gauntlet':  # Wrioth
            gauntlet_material = self.create_body_material(self.material_names, self.material_names.GAUNTLET)
            if gauntlet_material:
                material_name = gauntlet_material.name
        elif mesh_body_part_name == 'Leather':  # Mavuika, Natlan characters
            leather_name = self.material_names.LEATHER or f'{self.material_names.MATERIAL_PREFIX}Leather'
            leather_material = self.create_body_material(self.material_names, leather_name)
            if leather_material:
                material_name = leather_material.name
                if getattr(leather_material, 'node_tree', None):
                    primo_node = leather_material.node_tree.nodes.get('PrimoToon')
                    if primo_node:
                        toggle_leather = primo_node.inputs.get('Toggle Leather')
                        if toggle_leather:
                            toggle_leather.default_value = True
        elif mesh_body_part_name == 'Glass':
            if 'Mavuika' in material_name or 'mavuika' in material_name.lower():  # Mavuika glasses frame uses Body Shader
                glass_material = self.create_body_material(self.material_names, self.material_names.GLASS)
            else:
                glass_material = self.create_glass_material(self.material_names, self.material_names.GLASS)
                if glass_material:
                    self.__set_glass_star_cloak_toggle(glass_material, False)
                    try:
                        glass_material.use_backface_culling = True
                    except Exception:
                        pass
            if glass_material:
                material_name = glass_material.name
        elif mesh_body_part_name == 'Glass_Eff':
            glass_material = self.create_glass_material(self.material_names, self.material_names.GLASS_EFF)
            if glass_material:
                self.__set_glass_star_cloak_toggle(glass_material, False)
                try:
                    glass_material.blend_method = 'BLEND'
                except Exception:
                    pass
                try:
                    glass_material.shadow_method = 'NONE'
                except Exception:
                    pass
                try:
                    glass_material.show_transparent_back = False
                except Exception:
                    pass
                material_name = glass_material.name
        elif mesh_body_part_name and mesh_body_part_name.startswith(ShaderMaterialNameKeywords.SKILLOBJ):
            skillobj_material = self.create_body_material(
                self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if skillobj_material:
                material_name = skillobj_material.name
        elif mesh_body_part_name == 'Skirt':
            skirt_material = self.create_body_material(self.material_names, self.material_names.SKIRT)
            if skirt_material:
                material_name = skirt_material.name
        elif mesh_body_part_name == 'Pupil':
            pupil_material = self.create_body_material(self.material_names, self.material_names.PUPIL)
            if pupil_material:
                material_name = pupil_material.name
        elif mesh_body_part_name == 'New Pupil':
            new_pupil_name = getattr(self.material_names, 'NEW_PUPIL', f'{self.material_names.MATERIAL_PREFIX}New Pupil')
            pupil_material = self.create_body_material(self.material_names, new_pupil_name)
            if pupil_material:
                material_name = pupil_material.name
        elif mesh_body_part_name and 'Item' in mesh_body_part_name:  # NPCs
            item_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if item_material:
                material_name = item_material.name
        elif mesh_body_part_name and ('Screw' in mesh_body_part_name or 'Hat' in mesh_body_part_name):  # Aranaras
            new_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if new_material:
                material_name = new_material.name
        elif mesh_body_part_name in ('Eye_Eff', 'EyeStar'):
            new_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if new_material:
                if hasattr(new_material, 'blend_method'):
                    new_material.blend_method = 'HASHED'
                if hasattr(new_material, 'shadow_method'):
                    new_material.shadow_method = 'NONE'
                if new_material.use_nodes and new_material.node_tree:
                    for node in new_material.node_tree.nodes:
                        if node.type == 'GROUP':
                            for sock_name, val in (
                                ("Use Alpha", 1.0),
                                ("0 = Emission, 1 = Transparency", 1.0),
                                ("Toggle Alpha", True),
                                ("Emit / Transparency", 1.0),
                            ):
                                sock = node.inputs.get(sock_name)
                                if sock is not None:
                                    sock.default_value = bool(val) if sock.type == 'BOOLEAN' else val
                material_name = new_material.name
        elif mesh_body_part_name and 'Others' in mesh_body_part_name:  # NPCs, Frem Penguins
            new_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if new_material:
                material_name = new_material.name
        elif mesh_body_part_name and 'crystal' in mesh_body_part_name.lower():
            # Crystal transparency is Vodyanitsa-only. Other characters with a
            # part containing 'crystal' must get a plain Body material instead.
            if _is_vodyanitsa_for_crystal(material_name, mesh):
                crystal_material = self.create_crystal_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
                if crystal_material:
                    material_name = crystal_material.name
            else:
                body_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
                if body_material:
                    material_name = body_material.name
        elif mesh_body_part_name and mesh_body_part_name not in ['Face', 'Body', 'Hair', 'Eye', 'Dress', 'Arm', 'Cloak', 'VFX', 'StarCloak', 'Pupil', 'Pupila', 'New Pupil']:
            # Fallback for completely unknown materials (like 'Stockings', 'Wings', etc)
            new_material = self.create_body_material(self.material_names, f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
            if new_material:
                material_name = new_material.name
        return material_name

    def __clone_material_and_rename(self, material_slot, mesh_body_part_name_template, mesh_body_part_name):
        template_material = bpy.data.materials.get(mesh_body_part_name_template)
        if not template_material and mesh_body_part_name_template in (
                f'{self.material_names.MATERIAL_PREFIX}Body1',
                f'{self.material_names.MATERIAL_PREFIX}Body2'):
            # Newer Genshin templates use Body01/Body02, or share Body.
            # Keep the cloned Dress material distinct and transfer its texture.
            numbered_name = mesh_body_part_name_template.replace('Body', 'Body0')
            template_material = (bpy.data.materials.get(numbered_name)
                                 or bpy.data.materials.get(self.material_names.BODY))
        if not template_material:
            print(f'WARNING: Template material "{mesh_body_part_name_template}" not found, cannot clone for "{mesh_body_part_name}"')
            return None
        new_material = template_material.copy()
        new_material.name = f'{self.material_names.MATERIAL_PREFIX}{mesh_body_part_name}'
        new_material.use_fake_user = True

        self.__transfer_diffuse_texture(material_slot.material, new_material)
        material_slot.material = new_material
        return new_material

    def __transfer_diffuse_texture(self, old_material, new_material):
        if old_material and new_material and hasattr(new_material, 'get'):
            old_name = getattr(old_material, 'name', '')
            if old_name:
                if not new_material.get('_original_material_name'):
                    new_material['_original_material_name'] = old_name
                orig_list = list(new_material.get('_original_material_names', ()) or ())
                if old_name not in orig_list:
                    orig_list.append(old_name)
                    new_material['_original_material_names'] = orig_list
        if not old_material or not old_material.use_nodes or not new_material or not new_material.use_nodes:
            return
            
        old_image = None
        for node in old_material.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                old_image = node.image
                break
                
        if not old_image:
            return

        try:
            old_image.colorspace_settings.name = 'sRGB'
        except Exception:
            pass
        try:
            old_image.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass

        diffuse_nodes = find_all_image_nodes_by_category(new_material.node_tree, 'diffuse')
        for node in diffuse_nodes:
            node.image = old_image

    def __set_glass_star_cloak_toggle(self, material, value):
        if not material or not material.use_nodes or not material.node_tree:
            return
        vfx_shader_node = material.node_tree.nodes.get(self.shader_node_names.VFX_SHADER)
        if not vfx_shader_node:
            for node in material.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree and ('vfx' in node.node_tree.name.lower() or 'hoyotoon' in node.node_tree.name.lower() or 'primotoon' in node.node_tree.name.lower()):
                    vfx_shader_node = node
                    break
        if not vfx_shader_node:
            return
        toggle_input = vfx_shader_node.inputs.get(self.shader_node_names.TOGGLE_GLASS_STAR_CLOAK)
        if not toggle_input:
            for inp in vfx_shader_node.inputs:
                if 'glass' in inp.name.lower() and 'cloak' in inp.name.lower():
                    toggle_input = inp
                    break
        if toggle_input is not None:
            if toggle_input.type == 'BOOLEAN':
                toggle_input.default_value = bool(value)
            else:
                toggle_input.default_value = value

    def __set_star_cloak_type(self, material, original_material_name):
        if not material or not material.use_nodes or not material.node_tree:
            return
        for star_cloak_type in StarCloakTypes._member_names_:
            if star_cloak_type.lower() in original_material_name.lower():
                vfx_shader_node = material.node_tree.nodes.get(self.shader_node_names.VFX_SHADER)
                if not vfx_shader_node:
                    for node in material.node_tree.nodes:
                        if node.type == 'GROUP' and node.node_tree and ('vfx' in node.node_tree.name.lower() or 'hoyotoon' in node.node_tree.name.lower() or 'primotoon' in node.node_tree.name.lower()):
                            vfx_shader_node = node
                            break
                if not vfx_shader_node:
                    return
                type_input = vfx_shader_node.inputs.get(self.shader_node_names.STAR_CLOAK_TYPE)
                if not type_input:
                    for inp in vfx_shader_node.inputs:
                        if 'star cloak' in inp.name.lower() or 'starcloak' in inp.name.lower():
                            type_input = inp
                            break
                if type_input is not None:
                    type_input.default_value = float(getattr(StarCloakTypes, star_cloak_type).value)

    def create_face_material(self, shader_material_names: ShaderMaterialNames, material_name):
        face_material = bpy.data.materials.get(material_name)
        if not face_material:
            face_template = bpy.data.materials.get(shader_material_names.FACE)
            if face_template:
                face_material = face_template.copy()
                face_material.name = material_name
                face_material.use_fake_user = True
        return face_material

    def __clear_material_images(self, material):
        if not material or not material.use_nodes or not material.node_tree:
            return
        for node in material.node_tree.nodes:
            if node.type == 'TEX_IMAGE':
                node.image = None

    def create_body_material(self, shader_material_names: ShaderMaterialNames, material_name):
        if not material_name:
            return None
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_template = bpy.data.materials.get(shader_material_names.BODY)
            if body_template:
                body_material = body_template.copy()
                body_material.name = material_name
                body_material.use_fake_user = True
                self.__clear_material_images(body_material)
        return body_material

    def create_hair_material(self, shader_material_names: ShaderMaterialNames, material_name):
        if not material_name:
            return None
        hair_material = bpy.data.materials.get(material_name)
        if not hair_material:
            hair_template = bpy.data.materials.get(shader_material_names.HAIR)
            if hair_template:
                hair_material = hair_template.copy()
                hair_material.name = material_name
                hair_material.use_fake_user = True
                self.__clear_material_images(hair_material)
        return hair_material

    def create_glass_material(self, shader_material_names: ShaderMaterialNames, material_name):
        if not material_name:
            return None
        glass_material = bpy.data.materials.get(material_name)
        if glass_material:
            return glass_material
        vfx_template_material = bpy.data.materials.get(shader_material_names.VFX) if getattr(shader_material_names, 'VFX', '') else None
        template = vfx_template_material or bpy.data.materials.get(shader_material_names.BODY)
        if template:
            glass_material = template.copy()
            glass_material.name = material_name
            glass_material.use_fake_user = True
            self.__clear_material_images(glass_material)
        return glass_material

    def setup_crystal_material_nodes(self, crystal_material):
        """
        Applies the Crystal transparency shader setup:
        (Lightmap Color if present, else Diffuse Color) -> Separate Color (Red) -> Greater Than (0.5) -> Mix Shader (Factor)
        with Transparent BSDF (Shader 1) and Body Shader BSDF (Shader 2) -> Material Output (Surface).

        Vodyanitsa-only: never apply to other characters.
        """
        if not crystal_material or not crystal_material.use_nodes or not crystal_material.node_tree:
            return
        try:
            if 'crystal' in crystal_material.name.lower() and not _is_vodyanitsa_for_crystal(crystal_material.name, None):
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

        bsdf_loc_x = body_shader.location.x if body_shader else 0
        bsdf_loc_y = body_shader.location.y if body_shader else 0

        mix_node = next((n for n in tree.nodes if n.type == 'MIX_SHADER'), None)
        trans_node = next((n for n in tree.nodes if n.type == 'BSDF_TRANSPARENT'), None)
        math_node = next((n for n in tree.nodes if n.type == 'MATH' and getattr(n, 'operation', '') == 'GREATER_THAN'), None)
        sep_node = next((n for n in tree.nodes if n.type in ('SEPARATE_COLOR', 'SEPARATE_RGB')), None)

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

    def create_crystal_material(self, shader_material_names: ShaderMaterialNames, material_name):
        crystal_material = bpy.data.materials.get(material_name)
        if not crystal_material:
            body_template = bpy.data.materials.get(shader_material_names.BODY)
            if body_template:
                crystal_material = body_template.copy()
                crystal_material.name = material_name
                crystal_material.use_fake_user = True
                self.__clear_material_images(crystal_material)
                self.setup_crystal_material_nodes(crystal_material)
        else:
            self.setup_crystal_material_nodes(crystal_material)
        return crystal_material

    '''
    This method was used for V1 shader and should NOT be used for V2 shader because the group name is different.
    The intent was purely to have separate shader nodes and matching the name to the material.
    This does not seem necessary. Haven't checked if there's a performance impact
    '''
    def __clone_shader_node_and_rename(self, material, mesh_body_part_name):
        new_shader_node_tree = material.node_tree.nodes.get('Group.001').node_tree.copy()
        new_shader_node_tree.name = f'miHoYo - Genshin {mesh_body_part_name}'
        return new_shader_node_tree


class HonkaiStarRailDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    MESH_IGNORE_LIST = [
        'Face_Mask'
    ]

    def __init__(self, blender_operator, context, material_names: ShaderMaterialNames):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context
        self.shader_material_names = material_names

    def __transfer_diffuse_texture(self, old_material, new_material):
        if old_material and new_material and hasattr(new_material, 'get'):
            old_name = getattr(old_material, 'name', '')
            if old_name:
                if not new_material.get('_original_material_name'):
                    new_material['_original_material_name'] = old_name
                orig_list = list(new_material.get('_original_material_names', ()) or ())
                if old_name not in orig_list:
                    orig_list.append(old_name)
                    new_material['_original_material_names'] = orig_list
        if not old_material or not old_material.use_nodes or not new_material or not new_material.use_nodes:
            return
            
        old_image = None
        for node in old_material.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                old_image = node.image
                break
                
        if not old_image:
            return

        try:
            old_image.colorspace_settings.name = 'sRGB'
        except Exception:
            pass
        try:
            old_image.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass

        diffuse_nodes = find_all_image_nodes_by_category(new_material.node_tree, 'diffuse')
        if not diffuse_nodes:
            for node in new_material.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    n_low = (node.name + " " + (node.label or "")).lower()
                    if any(k in n_low for k in ['diffuse', 'color', 'srgb', '画像テクスチャ']) and not any(k in n_low for k in ['lightmap', 'ramp', 'normal', 'mask']):
                        diffuse_nodes.append(node)
        for node in diffuse_nodes:
            node.image = old_image

    def replace_default_materials(self):
        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH' and mesh.name not in self.MESH_IGNORE_LIST]

        for mesh in meshes:
            for material_slot in mesh.material_slots:
                material_name = material_slot.name
                
                if material_name.startswith(self.shader_material_names.MATERIAL_PREFIX):
                    continue

                mesh_body_part_name = self.find_body_part_name(material_name)

                # Another hacky-solution, some characters only have a "Body" material, but the shader materials
                # only have Body1, Body2 and Body_A. Should request Shader to have a "Body" material
                # Some characters have a mismatch between Texture and Material Data too... (Body_Color_A and Body)
                # Checklist:
                # 1. Materials
                # 2. Textures
                # 3. Material Data
                # The best fix would be to create a "Body" material via code in case the shader is updated to have the same
                if mesh_body_part_name == 'Body':
                    body_material = self.create_body_material(mesh, self.shader_material_names.BODY)
                    material_name = body_material.name
                elif mesh_body_part_name == 'Body1':  # for StellarToon
                    body_material = self.create_body_material(mesh, self.shader_material_names.BODY1)
                    material_name = body_material.name
                elif mesh_body_part_name == 'Body2':  # for StellarToon
                    body_material = self.create_body_material(mesh, self.shader_material_names.BODY2)
                    material_name = body_material.name
                elif mesh_body_part_name == 'Body3':
                    body_material = self.create_body_material(mesh, self.shader_material_names.BODY3)
                    material_name = body_material.name
                elif mesh_body_part_name ==  'Body_Trans' or mesh_body_part_name == 'Mat_Trans':
                    body_material = self.create_body_trans_material(mesh, self.shader_material_names.BODY_TRANS) 
                    mesh_body_part_name = 'Body_Trans'
                    material_name = body_material.name
                elif mesh_body_part_name ==  'Body2_Trans':
                    body_material = self.create_body_trans_material(mesh, self.shader_material_names.BODY2_TRANS) 
                    material_name = body_material.name
                elif mesh_body_part_name in ['EyeShadow', 'EyeSpecular', 'Eye_Specular', 'EyeStar']:
                    eyeshadow_material = self.create_body_material(mesh, f'{self.shader_material_names.MATERIAL_PREFIX}{mesh_body_part_name}')
                    material_name = eyeshadow_material.name
                elif mesh_body_part_name == 'Face':
                    face_material = self.create_body_material(mesh, self.shader_material_names.FACE)
                    material_name = face_material.name
                elif 'Coat' in mesh_body_part_name:
                    body_material = self.create_body_material(mesh, self.shader_material_names.COAT)
                    material_name = body_material.name
                elif 'Weapon' in mesh_body_part_name:
                    weapon_material = self.create_weapon_materials(mesh_body_part_name)
                    material_name = weapon_material.name
                elif 'Handbag' in mesh_body_part_name:
                    handbag_material = self.create_weapon_materials(mesh_body_part_name)
                    material_name = handbag_material.name
                elif 'Kendama' in mesh_body_part_name:
                    handbag_material = self.create_weapon_materials(mesh_body_part_name)
                    material_name = handbag_material.name
                else:  # Fallback, best guess attempt by creating a Body-type material for the unknown material body part
                    material_name = f'{self.shader_material_names.MATERIAL_PREFIX}{mesh_body_part_name}'
                    self.create_body_material(mesh, material_name)

                honkai_star_rail_material = bpy.data.materials.get(material_name)

                if honkai_star_rail_material:
                    # If this material is already assigned to an earlier slot on the same mesh with a different raw texture, clone it
                    for prev_slot in mesh.material_slots:
                        if prev_slot == material_slot:
                            break
                        if prev_slot.material == honkai_star_rail_material:
                            orig_tex = None
                            if material_slot.material and material_slot.material.use_nodes:
                                for node in material_slot.material.node_tree.nodes:
                                    if node.type == 'TEX_IMAGE' and node.image:
                                        orig_tex = node.image.name
                                        break
                            if orig_tex and orig_tex != honkai_star_rail_material.get("_original_fbx_texture"):
                                honkai_star_rail_material = honkai_star_rail_material.copy()
                                honkai_star_rail_material.name = f"{material_name}_{material_slot.name}"
                                break

                    if material_slot.material:
                        honkai_star_rail_material["_original_material_name"] = material_slot.material.name
                        if material_slot.material.use_nodes and material_slot.material.node_tree:
                            for node in material_slot.material.node_tree.nodes:
                                if node.type == 'TEX_IMAGE' and node.image and node.image.name:
                                    honkai_star_rail_material["_original_fbx_texture"] = node.image.name
                                    break
                    self.__transfer_diffuse_texture(material_slot.material, honkai_star_rail_material)
                    material_slot.material = honkai_star_rail_material
                else:
                    self.blender_operator.report({'WARNING'}, f'Ignoring unknown mesh body part in character model: {mesh_body_part_name} / Material: {material_name}')
                    continue
        self.blender_operator.report({'INFO'}, 'Replaced default materials with Genshin shader materials...')

    def find_body_part_name(self, material_name):
        if material_name.startswith('Eff_') or 'Eff_' in material_name or material_name.startswith('Effect_'):
            return material_name

        # Trident's HSR names put the part before numeric IDs and the material
        # suffix, e.g. Avatar_PlayerGirl_Body_034_000_000_Mat_D.
        exported_part = re.search(r'_(Body|Hair|Face|Weapon\d*)_\d+(?:_\d+)*_Mat(?:_(.+))?$', material_name)
        if exported_part:
            part, suffix = exported_part.groups()
            return f'{part}_{suffix}' if suffix else part

        if '_Mat_' in material_name:
            suffix = material_name.split('_Mat_')[1]
            return suffix

        expected_format_body_part_name = self.__expected_format_body_part_name_search(material_name)
        naive_search_body_part_name = self.__naive_body_part_name_search(material_name)
        body_part_name = ''

        # If the two are equal, then we're confident that the body part name is correct (pick either)
        # Elif the naive search found none of the expected body part names, return expected format search body part name
        # Else expected format and naive searches do not equal, use the naive search (pulls from list of expected body part names)
        if expected_format_body_part_name == naive_search_body_part_name:
            body_part_name = expected_format_body_part_name
        elif expected_format_body_part_name and not naive_search_body_part_name:
            body_part_name = expected_format_body_part_name
        else:
            return naive_search_body_part_name
        return body_part_name

    '''
    Expected Format Search: Search for body part name at expected location, at the end of the material name (ex. 'Body')
    '''
    def __expected_format_body_part_name_search(self, material_name):
        if material_name.endswith('_S') or material_name.endswith('_D'):
            return material_name.split('_')[-2]
        return material_name.split('_')[-1]

    '''
    Naive Search: Search for body part name in material name
    '''
    def __naive_body_part_name_search(self, material_name):
        EXPECTED_BODY_PART_NAMES = [
            'Hair',
            'Body1',
            'Body2_Trans',
            'Body2',
            'Body3',
            'Body_Trans',
            'Mat_Trans',
            'EyeShadow',
            'EyeSpecular',
            'Eye_Specular',
            'EyeStar',
            'Face',
            'Weapon_Trans',
            'Body',  # Important this is last in the list because it could interfere with Body1 and Body2
        ]

        for expected_body_part_name in EXPECTED_BODY_PART_NAMES:
            if expected_body_part_name in material_name:
                return expected_body_part_name

    def create_body_material(self, mesh, material_name):
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_material = bpy.data.materials.get(self.shader_material_names.BODY1).copy()
            body_material.name = material_name
            body_material.use_fake_user = True
        return body_material

    def create_body_trans_material(self, mesh, material_name):
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_material = bpy.data.materials.get(self.shader_material_names.BODY_TRANS).copy()
            body_material.name = material_name
            body_material.use_fake_user = True
        return body_material

    def create_weapon_materials(self, mesh_body_part_name):
        if mesh_body_part_name.lower() in ('weapon', 'wpn'):
            weapon_material_name = f'{self.shader_material_names.WEAPON}'
        else:
            weapon_material_name = f'{self.shader_material_names.MATERIAL_PREFIX}{mesh_body_part_name}'
        weapon_material = bpy.data.materials.get(weapon_material_name)

        if not weapon_material:
            template = (
                bpy.data.materials.get(f'{self.shader_material_names.WEAPON}')
                or bpy.data.materials.get(f'{self.shader_material_names.BODY}')
            )
            if template:
                weapon_material = template.copy()
                weapon_material.name = weapon_material_name
                weapon_material.use_fake_user = True
            else:
                weapon_material = bpy.data.materials.new(name=weapon_material_name)
        return weapon_material


class StellarToonDefaultMaterialReplacer(HonkaiStarRailDefaultMaterialReplacer):
    MESH_IGNORE_LIST = [
        'Face_Mask'
    ]

    ENABLE_TRANSPARENCY = 'Enable Transparency'

    def __init__(self, blender_operator, context, material_names: ShaderMaterialNames):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context
        self.shader_material_names = material_names

    def replace_default_materials(self):
        super().replace_default_materials()
        try:
            from setup_wizard.optimization.blender_rimlight_patch import patch_all_rimlight_groups_for_blender
            patch_all_rimlight_groups_for_blender()
        except Exception:
            pass
        for ng in iter_scoped_node_groups():
            if "globalproperties" in ng.name.lower():
                gnode = ng.nodes.get("Group")
                if gnode and "Scale" in gnode.inputs:
                    try:
                        gnode.inputs["Scale"].default_value = (0.0, 0.0, 0.0)
                    except Exception:
                        pass
                out_node = ng.nodes.get("Group Output")
                if out_node and "Scale" in out_node.inputs and not out_node.inputs["Scale"].is_linked:
                    try:
                        out_node.inputs["Scale"].default_value = (0.0, 0.0, 0.0)
                    except Exception:
                        pass

    def _is_trans_material(self, name: str) -> bool:
        n_low = name.lower()
        return ('_trans' in n_low or 
                'transparent' in n_low or 
                'eyespecular' in n_low or 
                'eye_specular' in n_low or 
                'eyeshadow' in n_low or
                'eyestar' in n_low or
                'body_d1' in n_low or
                '_d1' in n_low or
                'body1_d1' in n_low or
                ('robin' in n_low and 'd1' in n_low))

    def _set_transparency(self, material, enabled: bool):
        if not material or not material.node_tree:
            return
        val = 1.0 if enabled else 0.0
        for node in material.node_tree.nodes:
            inp = node.inputs.get(self.ENABLE_TRANSPARENCY)
            if inp:
                inp.default_value = val
            if node.type == 'GROUP' and node.node_tree:
                for sub_node in node.node_tree.nodes:
                    sub_inp = sub_node.inputs.get(self.ENABLE_TRANSPARENCY)
                    if sub_inp:
                        sub_inp.default_value = val

    def create_body_material(self, mesh, material_name):
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_material = bpy.data.materials.get(self.shader_material_names.BASE).copy()
            body_material.name = material_name
            body_material.use_fake_user = True
        is_trans = self._is_trans_material(material_name)
        self._set_transparency(body_material, is_trans)
        return body_material

    def create_body_trans_material(self, mesh, material_name):
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_material = bpy.data.materials.get(self.shader_material_names.BASE).copy()
            body_material.name = material_name
            body_material.use_fake_user = True
        self._set_transparency(body_material, True)
        return body_material

    def create_weapon_materials(self, mesh_body_part_name):
        weapon_material = super().create_weapon_materials(mesh_body_part_name)
        is_trans = self.shader_material_names.WEAPON_TRANS in weapon_material.name or '_Trans' in weapon_material.name or '_trans' in weapon_material.name or 'eff' in weapon_material.name.lower()
        self._set_transparency(weapon_material, is_trans)
        return weapon_material


class PunishingGrayRavenDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    MESH_IGNORE_LIST = []

    def __init__(self, blender_operator, context):
        self.blender_operator: Operator = blender_operator
        self.context: Context = context

    def _load_pgr_manifest(self):
        op_dir = getattr(self.blender_operator, 'file_directory', '') or ''
        op_fp = getattr(self.blender_operator, 'filepath', '') or ''
        cache_enabled = getattr(getattr(self.context, 'window_manager', None), 'cache_enabled', False)
        char_dir = (
            op_dir
            or (os.path.dirname(op_fp) if op_fp else '')
            or get_active_character_directory()
            or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH)
        )
        if not char_dir or not os.path.isdir(char_dir):
            return {}, {}
        manifest_path = os.path.join(char_dir, 'manifest.json')
        if not os.path.isfile(manifest_path):
            for folder, dirs, files in os.walk(char_dir):
                dirs[:] = [d for d in dirs if d != '__MACOSX' and not d.startswith('.')]
                if 'manifest.json' in files:
                    manifest_path = os.path.join(folder, 'manifest.json')
                    break
        if not os.path.isfile(manifest_path):
            return {}, {}
        try:
            with open(manifest_path, encoding='utf-8-sig') as stream:
                data = json.load(stream)
        except Exception:
            return {}, {}
        parts_map = {}
        for part in data.get('parts', []) or []:
            mats = [
                m for m in (part.get('materials') or [])
                if m and not m.endswith(('OL', 'SK', 'XT'))
            ] or list(part.get('materials') or [])
            if not mats:
                continue
            primary = mats[0]
            for key in (part.get('name'), part.get('mesh')):
                if key:
                    parts_map[key] = primary
                    parts_map[key.lower()] = primary
        mat_tex_map = {}
        for mname, mdata in (data.get('materials') or {}).items():
            tex = mdata.get('tex') or {}
            main_tex = (tex.get('_MainTex') or {}).get('file', '')
            mat_tex_map[mname.lower()] = os.path.basename(main_tex).lower() if main_tex else ''
        return parts_map, mat_tex_map

    def replace_default_materials(self):
        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH' and mesh.name not in self.MESH_IGNORE_LIST]
        manifest_parts_map, manifest_mat_tex_map = self._load_pgr_manifest()

        for mesh in meshes:
            if len(mesh.material_slots) == 0 and manifest_parts_map:
                base_mesh_name = re.sub(r'\.\d{3}$', '', mesh.name)
                manifest_mat_name = (
                    manifest_parts_map.get(mesh.name)
                    or manifest_parts_map.get(base_mesh_name)
                    or manifest_parts_map.get(base_mesh_name.lower())
                )
                if manifest_mat_name:
                    placeholder = bpy.data.materials.get(manifest_mat_name) or bpy.data.materials.new(manifest_mat_name)
                    mesh.data.materials.append(placeholder)

            for material_slot in mesh.material_slots:
                material_name = material_slot.name

                material_identifier_service = PunishingGrayRavenMaterialIdentifierService()
                mesh_body_part_name = material_identifier_service.get_body_part_name(material_name) or \
                    self.find_body_part_name(material_name)  # If in different naming schema, fallback to best guess mode
                mesh_body_part_name = \
                    material_identifier_service.get_body_part_name_of_shared_material(material_name) or \
                    mesh_body_part_name
                if (mesh_body_part_name and mesh_body_part_name.lower() in ('shade', 'eyeshadow', 'eye_shadow')) or \
                        re.search(r'eye[ _-]*shadow', material_name, re.IGNORECASE):
                    prefix = JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX
                    name = material_name if material_name.startswith(prefix) else f'{prefix}{material_name}'
                    eye_shadow_mat = self.create_eye_shadow_material(name)
                    if not eye_shadow_mat.get('pgr_source_material'):
                        eye_shadow_mat['pgr_source_material'] = material_name
                    material_slot.material = eye_shadow_mat
                    continue
                if material_name.startswith(JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX):
                    continue
                # Standalone equipment can use the full asset name without a
                # body-part suffix (for example E3Kurumi_longgunMd010011).
                # Preserve that name for texture/material-data matching.
                mesh_body_part_name = mesh_body_part_name or material_name
                if 'Face' in mesh_body_part_name:  # 6.Karenina_Ember (material w/ Face in it, but not called just Face)
                    mesh_body_part_name = 'Face'
                elif re.fullmatch(r'eyes?\d*', mesh_body_part_name, re.IGNORECASE):
                    mesh_body_part_name = 'Eye'
                if 'OL' in mesh_body_part_name:  # 9S (Generic), Bianca_Veritas (Ink-lit Hermit)
                    mesh_body_part_name = mesh_body_part_name.replace('OL', '')

                if 'Alpha' in mesh_body_part_name or 'alpha' in material_name.lower():
                    material_type = JaredNytsPunishingGrayRavenShaderMaterialNames.ALPHA
                elif 'Face' in mesh_body_part_name:
                    material_type = JaredNytsPunishingGrayRavenShaderMaterialNames.FACE
                elif mesh_body_part_name == 'Eye':
                    material_type = JaredNytsPunishingGrayRavenShaderMaterialNames.EYE
                elif 'Hair' in mesh_body_part_name:
                    material_type = JaredNytsPunishingGrayRavenShaderMaterialNames.HAIR
                else:
                    material_type = JaredNytsPunishingGrayRavenShaderMaterialNames.MAIN

                target_mat_name = f'{JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX}{mesh_body_part_name}'
                if manifest_mat_tex_map:
                    existing_target = bpy.data.materials.get(target_mat_name)
                    cur_src = re.sub(r'\.\d{3}$', '', material_name)
                    if existing_target and existing_target.get('pgr_source_material'):
                        existing_src = re.sub(r'\.\d{3}$', '', existing_target.get('pgr_source_material', ''))
                        if (
                            existing_src != cur_src
                            and manifest_mat_tex_map.get(existing_src.lower(), '')
                            != manifest_mat_tex_map.get(cur_src.lower(), '')
                        ):
                            target_mat_name = f'{JaredNytsPunishingGrayRavenShaderMaterialNames.MATERIAL_PREFIX}{cur_src}'
                punishing_gray_raven_material = self.create_main_material(mesh, material_type, target_mat_name)

                if punishing_gray_raven_material:
                    # Keep the exporter identity: several outfits can share a
                    # directory while referencing different color atlases.
                    source = punishing_gray_raven_material.get('pgr_source_material', '')
                    if not source or material_name.endswith(mesh_body_part_name):
                        punishing_gray_raven_material['pgr_source_material'] = material_name
                    # Record per-mesh original material name so two-pass _Cull=1/_Cull=2
                    # transparent meshes can be distinguished even when merged into one material.
                    mesh['pgr_source_material'] = material_name
                    material_slot.material = punishing_gray_raven_material
                else:
                    self.blender_operator.report({'WARNING'}, f'Ignoring unknown mesh body part in character model: {mesh_body_part_name} / Material: {material_name}')
                    continue
        self.blender_operator.report({'INFO'}, 'Replaced default materials with Genshin shader materials...')

    def create_eye_shadow_material(self, name):
        material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        material.use_nodes = True
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        nodes.clear()

        tex = nodes.new('ShaderNodeTexImage')
        tex.name = 'Body_Diffuse_UV0'
        tex.location = (-500, 100)

        emission = nodes.new('ShaderNodeEmission')
        emission.name = 'EyeShadow_Emission'
        emission.inputs['Strength'].default_value = 1.0
        emission.location = (-200, 0)

        transparent = nodes.new('ShaderNodeBsdfTransparent')
        transparent.name = 'EyeShadow_Transparent'
        transparent.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        transparent.location = (-200, 160)

        mix = nodes.new('ShaderNodeMixShader')
        mix.name = 'EyeShadow_Mix'
        mix.inputs['Fac'].default_value = 0.0  # Stays invisible until Shade texture is loaded
        mix.location = (60, 100)

        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (280, 100)

        links.new(tex.outputs['Color'], emission.inputs['Color'])
        links.new(transparent.outputs['BSDF'], mix.inputs[1])
        links.new(emission.outputs['Emission'], mix.inputs[2])
        links.new(mix.outputs['Shader'], output.inputs['Surface'])

        material.use_backface_culling = False
        if hasattr(material, 'surface_render_method'):
            material.surface_render_method = 'BLENDED'
        elif hasattr(material, 'blend_method'):
            material.blend_method = 'BLEND'
        if hasattr(material, 'use_transparency_overlap'):
            material.use_transparency_overlap = False
        return material

    def find_body_part_name(self, material_name):
        expected_format_body_part_name = self.__expected_format_body_part_name_search(material_name)
        naive_search_body_part_name = self.__naive_body_part_name_search(material_name)
        body_part_name = ''

        if expected_format_body_part_name == naive_search_body_part_name:
            body_part_name = expected_format_body_part_name
        elif expected_format_body_part_name and not naive_search_body_part_name:
            body_part_name = expected_format_body_part_name
        else:
            return naive_search_body_part_name
        return body_part_name

    '''
    Expected Format Search: Search for body part name at expected location, at the end of the material name (ex. 'Body')
    '''
    def __expected_format_body_part_name_search(self, material_name):
        arms = [object for object in bpy.data.objects if object.type == 'ARMATURE']
        if arms and arms[0].name in material_name:
            return material_name.split(arms[0].name)[-1]
        return ""

    '''
    Naive Search: Search for body part name in material name
    '''
    def __naive_body_part_name_search(self, material_name):
        EXPECTED_BODY_PART_NAMES = [
            'Alpha',
            'Alpha01',
            'Alpha02',
            'Upper',
            'Down',
            'Eye',
            'Eyes',
            'Eye01',
            'Face',
            'Cloth01',
            'Cloth02',
            'Hair01',
            'Hair02',
            'Mantilla',
            'Pipe',
            'Weapon',
            'Cloth',
            'Hair',
            'Sock',
            'Shade',
            'clock',
            'Clock',
            'Body',  # Default to Body last
        ]

        for expected_body_part_name in EXPECTED_BODY_PART_NAMES:
            if expected_body_part_name.lower() in material_name.lower():
                return expected_body_part_name

    def create_main_material(self, mesh, material_type: ShaderMaterialNames, material_name):
        body_material = bpy.data.materials.get(material_name)
        if not body_material:
            body_material = bpy.data.materials.get(material_type).copy()
            body_material.name = material_name
            body_material.use_fake_user = True
        return body_material


class ZenlessZoneZeroDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    @staticmethod
    def _set_toon_rim_default(material):
        """New Toon materials start with rim lighting off in either control mode."""
        if material.node_tree:
            for node in material.node_tree.nodes:
                socket = node.inputs.get('Enable Rim Light')
                if socket is not None and not socket.is_linked:
                    socket.default_value = False

    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        selected_shader = getattr(bpy.context.scene, 'zzz_shader_type', 'LEGACY') if hasattr(bpy, 'context') and hasattr(bpy.context, 'scene') else 'LEGACY'
        if bpy.app.version < (5, 2, 0):
            selected_shader = 'LEGACY'
        for arm in [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']:
            try:
                arm["zzz_shader_type"] = selected_shader
                if arm.data:
                    arm.data["zzz_shader_type"] = selected_shader
            except Exception:
                pass
        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH']

        # Locate Materials folder to check JSON definitions
        char_folder = self.blender_operator.file_directory if hasattr(self.blender_operator, "file_directory") and self.blender_operator.file_directory else ""
        if not char_folder and hasattr(self.blender_operator, "filepath") and self.blender_operator.filepath:
            char_folder = os.path.dirname(self.blender_operator.filepath)
        if not char_folder:
            char_folder = bpy.path.abspath("//")

        mat_jsons = load_zzz_material_jsons(char_folder)
        if not mat_jsons and char_folder:
            parent_dir = os.path.dirname(char_folder)
            if parent_dir and os.path.isdir(parent_dir):
                mat_jsons = load_zzz_material_jsons(parent_dir)

        def is_untextured_material_json(name):
            if not mat_jsons or not name:
                return False
            import re
            m_raw = re.sub(r'\.\d+$', '', name.strip())
            clean_key = lambda k: re.sub(r'\.\d+$', '', k.lower().replace("mat_", "").replace("_ui", "")).strip(" _-")
            target_clean = clean_key(m_raw)
            data = mat_jsons.get(m_raw.lower())
            if data is not None:
                return is_untextured(data)
            for j_key, j_data in mat_jsons.items():
                if clean_key(j_key) == target_clean:
                    return is_untextured(j_data)
            return False

        # Detect the floating upper-eye overlay by geometry and eye weights.
        face_mesh = next((o for o in meshes if "_face" in o.name.lower() or "face" in o.name.lower()), None)
        if face_mesh:
            try:
                from setup_wizard.operators.genshin_import_character_model import setup_zzz_eyeshadow_uv
                setup_zzz_eyeshadow_uv(face_mesh)
            except Exception as ex:
                print(f"Notice running setup_zzz_eyeshadow_uv: {ex}")

        if selected_shader == 'LEGACY':
            # --- LEGACY ZZZ SHADER REPLACEMENT ---
            for mesh in meshes:
                if len(mesh.material_slots) == 0:
                    mesh.data.materials.append(None)

                for slot in mesh.material_slots:
                    mat = slot.material
                    matname = mat.name.lower() if mat else mesh.name.lower()

                    if mat and is_untextured_material_json(mat.name):
                        continue

                    if mat and (mat.name.startswith("ZZZ Shader") or mat.name == "Eye Transparent"):
                        continue

                    target_mat_name = None
                    if "hair" in matname:
                        target_mat_name = "ZZZ Shader Hair"
                    elif "eyeglass" in matname or "glasses" in matname:
                        target_mat_name = "ZZZ Shader Body"
                    elif "eyebrow" in matname or "brow" in matname or "眉" in matname:
                        target_mat_name = "ZZZ Shader Face"
                    elif "eyehighlight" in matname or "highlight" in matname:
                        target_mat_name = "ZZZ Shader EyeHighlights" if bpy.data.materials.get("ZZZ Shader EyeHighlights") else "ZZZ Shader Face"
                    elif "eye" in matname and matname != "eye transparent":
                        target_mat_name = "ZZZ Shader Face"
                    elif "face" in matname:
                        target_mat_name = "ZZZ Shader Face"
                    elif any(k in matname for k in ["body 2", "body2", "body_2", "wing", "ala", "feather", "dress", "cape", "coat", "jacket"]):
                        target_mat_name = "ZZZ Shader Body 2"
                    elif any(k in matname for k in ["body 3", "body3", "body_3", "leg", "tail", "shoe", "boot", "foot"]):
                        target_mat_name = "ZZZ Shader Body3/Leg"
                    elif any(k in matname for k in ["weapon", "wpn", "equip", "sword", "blade", "spear", "lance", "gun", "prop"]):
                        if any(k in matname for k in ["weapon 2", "weapon2", "weapon_2", "map2"]):
                            target_mat_name = "ZZZ Shader Weapon 2" if bpy.data.materials.get("ZZZ Shader Weapon 2") else "ZZZ Shader Weapon"
                        else:
                            target_mat_name = "ZZZ Shader Weapon"
                    elif "body" in matname:
                        target_mat_name = "ZZZ Shader Body"
                    else:
                        mesh_lower = mesh.name.lower()
                        if "hair" in mesh_lower:
                            target_mat_name = "ZZZ Shader Hair"
                        elif "face" in mesh_lower:
                            target_mat_name = "ZZZ Shader Face"
                        elif any(k in mesh_lower for k in ["wing", "ala", "body2", "body 2", "dress", "cape"]):
                            target_mat_name = "ZZZ Shader Body 2"
                        elif any(k in mesh_lower for k in ["leg", "tail", "body3", "body 3"]):
                            target_mat_name = "ZZZ Shader Body3/Leg"
                        elif any(k in mesh_lower for k in ["weapon", "wpn", "sword"]):
                            target_mat_name = "ZZZ Shader Weapon"
                        else:
                            target_mat_name = "ZZZ Shader Body"

                    if target_mat_name:
                        template_mat = bpy.data.materials.get(target_mat_name)
                        if template_mat:
                            orig_tex_name = None
                            if mat and mat.node_tree:
                                for n in mat.node_tree.nodes:
                                    if n.type == 'TEX_IMAGE' and n.image and n.image.name:
                                        orig_tex_name = n.image.name
                                        break
                            new_mat = template_mat.copy()
                            if orig_tex_name:
                                new_mat["_original_fbx_texture"] = orig_tex_name
                            if mat and mat.name:
                                new_mat["_original_material_name"] = mat.name
                            name_base = mat.name if mat else mesh.name
                            new_mat.name = f"ZZZ Shader {name_base}"
                            new_mat.use_fake_user = True
                            slot.material = new_mat

            _tpl_mats = iter_template_materials() or iter_scoped_materials()
            weapon_mats = [m for m in _tpl_mats if m.name.startswith("ZZZ Shader") and "weapon" in m.name.lower()]
            main_weapon_mat = weapon_mats[0] if weapon_mats else bpy.data.materials.get("ZZZ Shader Weapon")
            for mesh in meshes:
                m_lower = mesh.name.lower()
                if any(k in m_lower for k in ["weapon", "wpn", "equip", "sword", "blade", "spear", "lance", "gun", "prop"]):
                    for slot in mesh.material_slots:
                        if not slot.material and main_weapon_mat:
                            new_mat = main_weapon_mat.copy()
                            new_mat.name = f"ZZZ Shader {mesh.name}"
                            new_mat.use_fake_user = True
                            slot.material = new_mat

            self.blender_operator.report({'INFO'}, "Replaced default materials with ZZZ Shader materials...")

        else:
            # --- KYTHERA SHADER REPLACEMENT ---
            highlight_template = bpy.data.materials.get("Kythera's ZZZ Eye Highlights")
            if highlight_template:
                highlight_template.surface_render_method = 'BLENDED'
            # Find Kythera face and main shader template materials dynamically
            _kythera_candidates = iter_template_materials() or iter_scoped_materials()
            face_template = None
            for mat in _kythera_candidates:
                if not mat.node_tree:
                    continue
                m_low = mat.name.lower()
                if ("face" in m_low or "cara" in m_low or "head" in m_low) and \
                   ("kythera" in m_low or "kyteraz" in m_low or "zzz" in m_low) and \
                   "eye shadow" not in m_low and \
                   not mat.name.startswith("ZZZ MAT_") and not mat.name.startswith("ZZZ Shader") and not mat.name.endswith("Outlines"):
                    face_template = mat
                    break

            if not face_template:
                for mat in _kythera_candidates:
                    if not mat.node_tree or mat.name.startswith("ZZZ MAT_") or mat.name.endswith("Outlines"):
                        continue
                    if any(n.type == 'GROUP' and n.node_tree and "face" in n.node_tree.name.lower() and ("kythera" in n.node_tree.name.lower() or "kyteraz" in n.node_tree.name.lower() or "zzz" in n.node_tree.name.lower()) for n in mat.node_tree.nodes):
                        face_template = mat
                        break

            shader_template = None
            for mat in _kythera_candidates:
                if not mat.node_tree:
                    continue
                m_low = mat.name.lower()
                if ("kythera" in m_low or "kyteraz" in m_low) and \
                   ("face" not in m_low and "cara" not in m_low and "head" not in m_low) and \
                   'highlight' not in m_low and 'eye shadow' not in m_low and \
                   not mat.name.startswith("ZZZ MAT_") and not mat.name.startswith("ZZZ Shader") and not mat.name.endswith("Outlines"):
                    shader_template = mat
                    break

            if not shader_template:
                for mat in _kythera_candidates:
                    if not mat.node_tree or 'highlight' in mat.name.lower() or 'eye shadow' in mat.name.lower() or mat.name.startswith("ZZZ MAT_") or mat.name.endswith("Outlines"):
                        continue
                    if any(n.type == 'GROUP' and n.node_tree and "face" not in n.node_tree.name.lower() and ("kythera" in n.node_tree.name.lower() or "kyteraz" in n.node_tree.name.lower() or "zzz" in n.node_tree.name.lower()) for n in mat.node_tree.nodes):
                        shader_template = mat
                        break

            for mesh in meshes:
                if len(mesh.material_slots) == 0:
                    mesh.data.materials.append(None)

                for slot in mesh.material_slots:
                    mat = slot.material
                    matname = mat.name.lower() if mat else mesh.name.lower()

                    # Handle hair shadow mesh / material
                    if "hairshadow" in matname or "hairshadow" in mesh.name.lower():
                        transp_mat = bpy.data.materials.get("Transp OL")
                        if transp_mat:
                            slot.material = transp_mat
                        continue

                    # If the JSON explicitly defines that this material has no textures, keep the base FBX material intact
                    if mat and is_untextured_material_json(mat.name):
                        continue

                    # If already replaced with a cloned Kythera ZZZ material, skip
                    if mat and (mat.name.startswith("ZZZ ") or mat.name.startswith("Kythera") or mat.name == "Eye Transparent" or mat.name == "Transp OL"):
                        continue

                    is_eyeglass = "eyeglass" in matname or "glasses" in matname
                    is_face = not is_eyeglass and (
                        any(k in matname for k in ["face", "eyebrow", "brow", "眉", "eye", "eyelash", "pupil", "highlight"])
                        or bool(re.search(r'(?:^|[^a-z])iris(?:$|[^a-z])', matname))
                    )
                    template_mat = (highlight_template if 'highlight' in matname and highlight_template and not is_eyeglass
                                    else face_template if is_face else shader_template)

                    if template_mat:
                        orig_tex_name = None
                        if mat and mat.node_tree:
                            for n in mat.node_tree.nodes:
                                if n.type == 'TEX_IMAGE' and n.image and n.image.name:
                                    orig_tex_name = n.image.name
                                    break

                        new_mat = template_mat.copy()
                        if orig_tex_name:
                            new_mat["_original_fbx_texture"] = orig_tex_name
                        if mat and mat.name:
                            new_mat["_original_material_name"] = mat.name
                        
                        # Ensure meaningful name preserving mesh context (e.g. Wing, Dress, Leg, Hair, Body)
                        if mat and mat.name and not mat.name.lower().startswith(("material", "default", "node", "untitled")):
                            if any(k in mesh.name.lower() for k in ["wing", "ala", "feather", "dress", "cape", "coat", "jacket", "tail", "leg", "shoe", "boot", "weapon", "wpn", "sticker", "mask"]) and mesh.name.lower() not in mat.name.lower():
                                name_base = f"{mesh.name}_{mat.name}"
                            else:
                                name_base = mat.name
                        else:
                            name_base = mesh.name

                        new_mat.name = f"ZZZ {name_base}"
                        new_mat.use_fake_user = True
                        self._set_toon_rim_default(new_mat)
                        if "mask" in mesh.name.lower():
                            new_mat["_is_mask"] = True
                            if new_mat.node_tree:
                                for node in new_mat.node_tree.nodes:
                                    if node.type == 'GROUP' and node.node_tree:
                                        nt_low = node.node_tree.name.lower()
                                        if "kythera" in nt_low or "zzz" in nt_low:
                                            if "Alpha Threshold" in node.inputs:
                                                node.inputs["Alpha Threshold"].default_value = 1.0
                                            if "Enable Rim Light" in node.inputs:
                                                node.inputs["Enable Rim Light"].default_value = False
                                                if not any(lnk.to_socket == node.inputs["Enable Rim Light"] for lnk in new_mat.node_tree.links):
                                                    val_node = new_mat.node_tree.nodes.new('ShaderNodeValue')
                                                    val_node.name = "LockRimLightZero"
                                                    val_node.outputs[0].default_value = 0.0
                                                    new_mat.node_tree.links.new(val_node.outputs[0], node.inputs["Enable Rim Light"])
                        slot.material = new_mat

            # Fallback for any meshes with empty material slots
            for mesh in meshes:
                m_lower = mesh.name.lower()
                is_face_mesh = any(k in m_lower for k in ["face", "eyebrow", "brow", "eye"])
                fallback_template = face_template if is_face_mesh else shader_template
                for slot in mesh.material_slots:
                    if not slot.material and fallback_template:
                        new_mat = fallback_template.copy()
                        new_mat.name = f"ZZZ {mesh.name}"
                        new_mat.use_fake_user = True
                        self._set_toon_rim_default(new_mat)
                        if "mask" in mesh.name.lower():
                            new_mat["_is_mask"] = True
                            if new_mat.node_tree:
                                for node in new_mat.node_tree.nodes:
                                    if node.type == 'GROUP' and node.node_tree:
                                        nt_low = node.node_tree.name.lower()
                                        if "kythera" in nt_low or "zzz" in nt_low:
                                            if "Alpha Threshold" in node.inputs:
                                                node.inputs["Alpha Threshold"].default_value = 1.0
                                            if "Enable Rim Light" in node.inputs:
                                                node.inputs["Enable Rim Light"].default_value = False
                                                if not any(lnk.to_socket == node.inputs["Enable Rim Light"] for lnk in new_mat.node_tree.links):
                                                    val_node = new_mat.node_tree.nodes.new('ShaderNodeValue')
                                                    val_node.name = "LockRimLightZero"
                                                    val_node.outputs[0].default_value = 0.0
                                                    new_mat.node_tree.links.new(val_node.outputs[0], node.inputs["Enable Rim Light"])
                        slot.material = new_mat

            self.blender_operator.report({'INFO'}, "Replaced default materials with Kythera's ZZZ Shader materials...")

        from setup_wizard.utils.zzz_eye_highlights import assign_zzz_eye_highlights
        highlight_material = bpy.data.materials.get(
            "Kythera's ZZZ Eye Highlights" if selected_shader == 'KYTHERA' else 'ZZZ Shader EyeHighlights')
        for mesh in meshes:
            assign_zzz_eye_highlights(mesh, highlight_material)

        try:
            from setup_wizard.optimization.blender_rimlight_patch import patch_all_rimlight_groups_for_blender
            patch_all_rimlight_groups_for_blender()
        except Exception:
            pass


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

    if 'face' in name_lower or 'cara' in name_lower or '面' in name_lower or 'head' in name_lower:
        candidates = [f for f in image_files if 'face' in f.lower() and matches_type(f)]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent'])]
        if specific_candidates:
            return specific_candidates[0]
        if candidates:
            return candidates[0]

    if any(k in name_lower for k in ['gaoguang', 'hi', 'high', 'bantou']):
        candidates = [f for f in image_files if 'face' in f.lower() and matches_type(f)]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
        if specific_candidates:
            return specific_candidates[0]
        if candidates:
            return candidates[0]

    if is_eye_mat:
        candidates = [f for f in image_files if ('eyes' in f.lower() or 'eye_' in f.lower() or 'eye.' in f.lower() or 'eye' in f.lower()) and matches_type(f)]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['touming', 'common', 'default', 'dummy', 'transparent'])]
        if specific_candidates:
            return specific_candidates[0]
        if not candidates:
            candidates = [f for f in image_files if 'eye' in f.lower()]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['touming', 'common', 'default', 'dummy', 'transparent'])]
            if specific_candidates:
                return specific_candidates[0]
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

    if any(k in name_lower for k in ['down', '02', '_2', 'bottom', 'skirt', 'leg']):
        candidates = [f for f in image_files if ('_02_' in f.lower() or '_2_' in f.lower() or 'down' in f.lower() or 'body2' in f.lower() or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower()) and matches_type(f)]
        if not candidates:
            candidates = [f for f in image_files if '_02_' in f.lower() or '_2_' in f.lower()]
        if candidates:
            return candidates[0]

    if any(k in name_lower for k in ['up', '01', '_1', 'top', 'upper', 'body', 'skin', 'chastener_1']):
        candidates = [f for f in image_files if ('_01_' in f.lower() or '_1_' in f.lower() or 'up' in f.lower() or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower()) and matches_type(f)]
        if not candidates:
            candidates = [f for f in image_files if '_01_' in f.lower() or '_1_' in f.lower()]
        if candidates:
            return candidates[0]

    candidates = [f for f in image_files if matches_type(f) and (is_eye_mat or not is_eye_texture(f))]
    return candidates[0] if candidates else (image_files[0] if image_files else None)


def find_nte_body_texture_by_material_name(mat_name_lower, type_keys, image_files):
    material_noise_tokens = {'player', 'oneiroi', 'oneir', 'mint', 'skin', 'lod0', 'skeleton', 'nte', 'shader', 'mi', 'mat', 'chastener'}

    clean_mat = mat_name_lower.split('.')[0] if '.' in mat_name_lower and mat_name_lower.split('.')[-1].isdigit() else mat_name_lower
    raw_tokens = [p for p in re.split(r'[-_.\s]+', clean_mat) if p]
    tokens = [p for p in raw_tokens if p not in material_noise_tokens]
    if not tokens:
        return None

    def score_file(f):
        f_lower = f.lower()
        if not any(tk in f_lower for tk in type_keys):
            return -1000
        if any(k in f.lower() for k in ['hair', 'face', 'eye', 'eyes', 'bantou', 'gaoguang', '睫毛', '眉毛']):
            return -1000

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

    return best_file if best_score > 0 else None


def ensure_hair_white_texture(folder=None, image_files=None):
    from setup_wizard.utils.texture_utils import load_or_get_image, scan_directory_for_textures
    if not folder and not image_files:
        return

    if not image_files and folder and os.path.isdir(folder):
        image_files = [os.path.basename(path) for path in scan_directory_for_textures(folder)[0].values()]

    white_file = None
    if image_files:
        white_file = next((f for f in image_files if 'linear_white' in f.lower() or 't_linear_white' in f.lower()), None) \
            or next((f for f in image_files if 'srgb_white' in f.lower() or 't_srgb_white' in f.lower()), None) \
            or next((f for f in image_files if 'white' in f.lower() and f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.webp'))), None)

    if not white_file or not folder:
        return

    img_path = os.path.join(folder, white_file)
    img = load_or_get_image(img_path, white_file)
    if not img:
        return

    # 1. Process all node groups matching 异环-头发
    for ng in iter_scoped_node_groups():
        ng_name_low = ng.name.lower()
        if '异环-头发' in ng.name or 'hair' in ng_name_low or '前发' in ng.name or '后发' in ng.name:
            for node in ng.nodes:
                if node.type == 'TEX_IMAGE':
                    is_vector_input_connected = any(
                        link.from_node.type == 'COMBINE_XYZ' or 'Combine' in getattr(link.from_node, 'name', '') 
                        for link in ng.links if link.to_node == node and getattr(link.to_socket, 'name', '') == 'Vector'
                    )
                    is_white_node = node.image is None or any(wk in (node.image.name.lower() if node.image else '') for wk in ['white', 'linear', 'srgb', 'anisotropic'])
                    is_not_main_diff_mask = not (node.image and any(k in node.image.name.lower() for k in ['_d.', '_d_', '_diff', '_m.', '_m_', '_mask']))

                    if is_vector_input_connected or is_white_node or is_not_main_diff_mask:
                        node.image = img

    # 2. Process all hair materials in scoped character materials
    for mat in iter_scoped_materials():
        if not mat.use_nodes or not mat.node_tree:
            continue
        mat_name_low = mat.name.lower()
        if any(k in mat_name_low for k in ['hair', 'pelo', '前发', '后发', 'toufa']):
            for node in mat.node_tree.nodes:
                if node.type == 'GROUP' and node.node_tree:
                    sub_tree = node.node_tree
                    if '异环-头发' in sub_tree.name or 'hair' in sub_tree.name.lower() or '前发' in sub_tree.name or '后发' in sub_tree.name:
                        for sub_node in sub_tree.nodes:
                            if sub_node.type == 'TEX_IMAGE':
                                is_vector_input_connected = any(
                                    link.from_node.type == 'COMBINE_XYZ' or 'Combine' in getattr(link.from_node, 'name', '') 
                                    for link in sub_tree.links if link.to_node == sub_node and getattr(link.to_socket, 'name', '') == 'Vector'
                                )
                                is_white_node = sub_node.image is None or any(wk in (sub_node.image.name.lower() if sub_node.image else '') for wk in ['white', 'linear', 'srgb', 'anisotropic'])
                                is_not_main_diff_mask = not (sub_node.image and any(k in sub_node.image.name.lower() for k in ['_d.', '_d_', '_diff', '_m.', '_m_', '_mask']))

                                if is_vector_input_connected or is_white_node or is_not_main_diff_mask:
                                    sub_node.image = img


NTE_TEX_NODE_TAG_MAP = {
    'nte_body_diffuse': 'body_diffuse',
    'nte_body_normal': 'body_normal',
    'nte_body_lightmap': 'body_lightmap',
    'nte_body_id': 'body_id',
    'nte_body_mask': 'body_mask',
    'nte_hair_diffuse': 'hair_diffuse',
    'nte_hair_lightmap': 'hair_lightmap',
    'nte_hair_lightmap_uv1': 'hair_lightmap',
    'nte_hair_ramp': 'hair_ramp',
    'nte_face_diffuse': 'face_diffuse',
    'nte_face_shadowmap': 'face_shadowmap',
    'nte_face_ramp': 'face_ramp',
    'nte_eye_diffuse': 'eye_diffuse',
    'nte_eyehi_diffuse': 'eyehi_diffuse',
    'nte_commonface_diffuse': 'commonface_diffuse',
}

NTE_NON_COLOR_SLOTS = {
    'body_normal', 'body_lightmap', 'body_id', 'body_mask',
    'hair_lightmap', 'face_shadowmap', 'face_ramp',
}


def _resolve_nte_tex_slot(tex_node):
    """Identify an NTE ShaderNodeTexImage slot via its semantic label/name or target socket."""
    for raw in (getattr(tex_node, 'label', '') or '', getattr(tex_node, 'name', '') or ''):
        key = raw.strip().lower().split('.')[0]
        if key in NTE_TEX_NODE_TAG_MAP:
            return NTE_TEX_NODE_TAG_MAP[key]

    # Secondary fallback: inspect the destination socket name in the owning node tree
    nt = getattr(tex_node, 'id_data', None)
    if nt and hasattr(nt, 'links'):
        for link in nt.links:
            if link.from_node != tex_node:
                continue
            to_node = link.to_node
            sock_name = getattr(link.to_socket, 'name', '')
            ng_name = to_node.node_tree.name if (to_node.type == 'GROUP' and to_node.node_tree) else ''
            if ng_name == '异环-身体':
                return {
                    'Input': 'body_diffuse',
                    'N': 'body_normal',
                    'M': 'body_lightmap',
                    'ID': 'body_id',
                    'MASK': 'body_mask',
                }.get(sock_name)
            if ng_name == '异环-头发':
                return {
                    '基础色': 'hair_diffuse',
                    'M': 'hair_lightmap',
                    'M-UV1': 'hair_lightmap',
                }.get(sock_name)
            if ng_name == '异环-面部' and sock_name == 'Color':
                return 'face_diffuse'
    return None


def replace_template_image_node(tex_node, image_files, folder, slot_mat_name="", json_database=None):
    from setup_wizard.utils.texture_utils import load_or_get_image

    tex_slot = _resolve_nte_tex_slot(tex_node)

    if not tex_node.image and not tex_slot:
        is_inside_hair = any(k in slot_mat_name.lower() for k in ['异环-头发', 'hair', '前发', '后发', 'toufa'])
        is_combine_xyz = any(
            link.from_node.type == 'COMBINE_XYZ' or 'Combine' in getattr(link.from_node, 'name', '')
            for link in getattr(getattr(tex_node, 'id_data', None), 'links', [])
            if link.to_node == tex_node and getattr(link.to_socket, 'name', '') == 'Vector'
        )
        if is_inside_hair or is_combine_xyz:
            white_file = next((f for f in image_files if 'linear_white' in f.lower() or 't_linear_white' in f.lower()), None) \
                or next((f for f in image_files if 'srgb_white' in f.lower() or 't_srgb_white' in f.lower()), None) \
                or next((f for f in image_files if 'white' in f.lower() and f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.webp'))), None)
            if white_file and folder:
                img_path = os.path.join(folder, white_file)
                img = load_or_get_image(img_path, white_file)
                if img:
                    tex_node.image = img
        return

    old_img_name = tex_node.image.name.lower() if tex_node.image else ''
    mat_name_lower = slot_mat_name.lower()
    replacement_file = None

    def _assign_image(filename):
        img_path = os.path.join(folder, filename)
        img = load_or_get_image(img_path, filename)
        if not img:
            return False
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        if tex_slot in NTE_NON_COLOR_SLOTS:
            try:
                img.colorspace_settings.name = 'Non-Color'
            except Exception:
                pass
        tex_node.image = img
        return True

    # Material 'gaoguang' / EyeHi always gets face_d texture assigned
    if 'gaoguang' in mat_name_lower or tex_slot == 'eyehi_diffuse':
        candidates = [f for f in image_files if 'face' in f.lower() and any(dk in f.lower() for dk in ['_d.', '_d_', '_diff', 'face_d', 'd_01', 'd_02'])]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
        face_d_file = specific_candidates[0] if specific_candidates else (candidates[0] if candidates else None)
        if not face_d_file:
            candidates = [f for f in image_files if 'face' in f.lower()]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
            face_d_file = specific_candidates[0] if specific_candidates else (candidates[0] if candidates else None)
        if face_d_file and folder and _assign_image(face_d_file):
            return

    # 1. First priority: Check exact JSON texture mapping for this material (using node label first, then image name)
    if json_database:
        from setup_wizard.utils.nte_json_parser import get_nte_material_data
        mat_info = get_nte_material_data(slot_mat_name, json_database)
        if mat_info:
            textures = mat_info.get("textures", {})
            handled_slot = False

            if tex_slot in ('body_diffuse', 'hair_diffuse', 'face_diffuse', 'eye_diffuse'):
                handled_slot = True
                replacement_file = textures.get("diffuse")
            elif tex_slot in ('body_lightmap', 'hair_lightmap'):
                handled_slot = True
                replacement_file = textures.get("lightmap")
            elif tex_slot == 'body_normal':
                handled_slot = True
                replacement_file = textures.get("normal")
            elif tex_slot == 'body_id':
                handled_slot = True
                replacement_file = textures.get("id")
            elif tex_slot == 'body_mask':
                handled_slot = True
                replacement_file = textures.get("mask") or textures.get("lightmap")
            elif tex_slot == 'face_shadowmap':
                handled_slot = True
                replacement_file = textures.get("lightmap") or textures.get("face_mask")
            elif tex_slot == 'face_ramp':
                handled_slot = True
                replacement_file = textures.get("face_mask") or textures.get("ramp")
            elif tex_slot == 'hair_ramp':
                handled_slot = True
                replacement_file = textures.get("ramp") or (json_database.get("ramp_atlas_file") if json_database else None)
                if not replacement_file:
                    return  # Preserve built-in ramp texture if JSON doesn't specify one
            elif any(dk in old_img_name for dk in ['_d.', '_d_', '_diff', 'd_0', 'd_1', 'd_2', 'mint_01_d', 'mint_02_d', 'hair_01_d', 'hair_02_d', 'hair_d']) or 'diffuse' in old_img_name or 'basecolor' in old_img_name or '基础色' in old_img_name:
                handled_slot = True
                replacement_file = textures.get("diffuse")

            elif any(mk in old_img_name for mk in ['_m.', '_m_', '_mask', 'm_0', 'm_1', 'm_2', 'mint_01_m', 'mint_02_m', 'hair_01_m', 'hair_02_m', 'hair_m']) or 'lightmap' in old_img_name or 'mask' in old_img_name:
                handled_slot = True
                replacement_file = textures.get("lightmap")

            elif any(nk in old_img_name for nk in ['_n.', '_n_', '_norm', 'n_0', 'n_1', 'n_2', 'mint_01_n', 'mint_02_n', 'defaultnormal']) or 'normal' in old_img_name:
                handled_slot = True
                replacement_file = textures.get("normal")

            elif any(ik in old_img_name for ik in ['_id.', '_id_', 'id_0', 'id_1', 'id_2', 'mint_01_id', 'mint_02_id']) or 'id' in old_img_name:
                handled_slot = True
                replacement_file = textures.get("id")

            elif any(rk in old_img_name for rk in ['_r.', '_r_', 'face_r', 'blush', 'facelightmask', 'facemask']):
                handled_slot = True
                replacement_file = textures.get("face_mask")

            elif any(rk in old_img_name for rk in ['ramp', 'night_dusk', 'curve', 'rampaltas', 'rampatlas']):
                handled_slot = True
                replacement_file = textures.get("ramp") or (json_database.get("ramp_atlas_file") if json_database else None)

            elif any(ek in old_img_name for ek in ['emissive', 'noise']):
                handled_slot = True
                replacement_file = textures.get("emissive")

            elif any(wk in old_img_name for wk in ['white', 'linear_white', 'srgb_white', 'anisotropic', 't_srgb_white', 't_linear_white']):
                handled_slot = True
                replacement_file = textures.get("anisotropic")
                if not replacement_file and image_files:
                    replacement_file = next((f for f in image_files if 'linear_white' in f.lower() or 't_linear_white' in f.lower()), None) \
                        or next((f for f in image_files if 'srgb_white' in f.lower() or 't_srgb_white' in f.lower()), None) \
                        or next((f for f in image_files if 'white' in f.lower() and f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.webp'))), None)

            if handled_slot:
                if replacement_file:
                    if _assign_image(replacement_file):
                        return
                else:
                    # JSON explicitly does NOT have this texture (e.g. No ID mask on Nitsa 03) -> clear template texture
                    tex_node.image = None
                    return

    # 2. Label-based heuristic fallback when JSON has no entry for this material/node group
    hair_sub_idx = '01'
    if any(k in mat_name_lower for k in ['hair_2', 'hair_02', 'hair2', '后发', 'back']):
        hair_sub_idx = '02'
    elif any(k in mat_name_lower for k in ['hair_3', 'hair_03', 'hair3']):
        hair_sub_idx = '03'
    elif '02' in old_img_name or '2' in old_img_name:
        hair_sub_idx = '02'

    if tex_slot == 'face_ramp':
        candidates = [f for f in image_files if 'face' in f.lower() and any(rk in f.lower() for rk in ['_r.', '_r_', '_r1', '_r_1', '_ramp', 'face_r', 'blush'])]
        specific = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
        replacement_file = specific[0] if specific else (candidates[0] if candidates else None)
    elif tex_slot == 'face_shadowmap':
        candidates = [f for f in image_files if 'face' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower() or '_mask' in f.lower() or 'm.' in f.lower())]
        specific = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
        replacement_file = specific[0] if specific else (candidates[0] if candidates else None)
    elif tex_slot == 'face_diffuse':
        candidates = [f for f in image_files if 'face' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower() or 'd1' in f.lower())]
        specific = [f for f in candidates if 'common' not in f.lower()]
        replacement_file = specific[0] if specific else (candidates[0] if candidates else None)
    elif tex_slot == 'commonface_diffuse':
        candidates = [f for f in image_files if 'common_face' in f.lower()]
        replacement_file = candidates[0] if candidates else None
    elif tex_slot == 'eye_diffuse':
        candidates = [
            f for f in image_files
            if ('eyes' in f.lower() or 'eye' in f.lower())
            and not any(bg in f.lower() for bg in ['bantou', 'gaoguang', 'eyelash', 'eyebrow', 'shadow', 'white'])
            and any(dk in f.lower() for dk in ['_d.', '_d_', '_d1', '_diff', 'd_0'])
        ]
        specific = [f for f in candidates if not any(k in f.lower() for k in ['touming', 'common', 'default', 'dummy', 'transparent'])]
        replacement_file = specific[0] if specific else (candidates[0] if candidates else None)
    elif tex_slot == 'hair_diffuse':
        candidates = [f for f in image_files if 'hair' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower()) and hair_sub_idx in f.lower()]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower())]
        replacement_file = candidates[0] if candidates else None
    elif tex_slot == 'hair_lightmap':
        candidates = [f for f in image_files if 'hair' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower()) and hair_sub_idx in f.lower()]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower())]
        replacement_file = candidates[0] if candidates else None
    elif tex_slot == 'hair_ramp':
        return  # Keep built-in hair ramp texture unless JSON overrides it
    elif tex_slot in ('body_diffuse', 'body_lightmap', 'body_normal', 'body_id', 'body_mask'):
        suffix_map = {
            'body_diffuse': ['_d.', '_d_', '_d1', '_diff', 'd_0', 'd_1', 'd_2'],
            'body_lightmap': ['_m.', '_m_', '_mask'],
            'body_normal': ['_n.', '_n_', '_norm'],
            'body_id': ['_id.', '_id_'],
            'body_mask': ['_mask.', '_mask_', '_m.', '_m_'],
        }
        suffixes = suffix_map[tex_slot]
        replacement_file = find_nte_body_texture_by_material_name(mat_name_lower, suffixes, image_files)
        if not replacement_file:
            body_sub_idx = '02' if any(k in mat_name_lower for k in ['_2', '_02', 'chastener_2', 'down', 'bottom', 'leg', 'skirt', 'body_2', 'body2']) else '01'
            candidates = [
                f for f in image_files
                if (f'_{body_sub_idx}_' in f.lower() or f'_{int(body_sub_idx)}_' in f.lower() or (body_sub_idx == '02' and 'down' in f.lower()) or (body_sub_idx == '01' and 'up' in f.lower()) or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower())
                and any(sk in f.lower() for sk in suffixes)
                and 'hair' not in f.lower() and 'face' not in f.lower()
                and not any(k in f.lower() for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])
            ]
            if candidates:
                replacement_file = candidates[0]

    if replacement_file:
        _assign_image(replacement_file)
        return

    if any(fk in mat_name_lower for fk in ['面部因子', 'face factor', 'face_factor']):
        is_r_node = any(rk in old_img_name for rk in ['_r.', '_r_', 'r_1', 'r_2', 'face_r', 'ramp', 'blush'])
        is_m_node = any(mk in old_img_name for mk in ['_m.', '_m_', 'm_1', 'm_2', 'face_m', '_mask'])

        if not is_r_node and not is_m_node:
            if getattr(tex_node, 'location', None) and tex_node.location.y < -50:
                is_r_node = True
            else:
                is_m_node = True

        if is_r_node and not is_m_node:
            candidates = [f for f in image_files if 'face' in f.lower() and any(rk in f.lower() for rk in ['_r.', '_r_', '_r1', '_r_1', '_ramp', 'face_r', 'blush'])]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
            if specific_candidates:
                replacement_file = specific_candidates[0]
            elif candidates:
                replacement_file = candidates[0]
        else:
            candidates = [f for f in image_files if 'face' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower() or '_mask' in f.lower() or 'm.' in f.lower())]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
            if specific_candidates:
                replacement_file = specific_candidates[0]
            elif candidates:
                replacement_file = candidates[0]

    elif any(k in old_img_name for k in ['ramp', 'night_dusk']):
        clean_old_base = old_img_name.split('.')[0].replace('.001', '').replace('.002', '').strip()
        exact_match = next((f for f in image_files if clean_old_base in f.lower() or f.lower().split('.')[0] == clean_old_base), None)
        if exact_match:
            replacement_file = exact_match
        else:
            ramp_candidates = [f for f in image_files if 't_srgb' in f.lower() or 'srgb' in f.lower() or 'ramp' in f.lower()]
            if ramp_candidates:
                replacement_file = ramp_candidates[0]

    elif any(k in old_img_name for k in ['white', 'linear_white', 'srgb_white', 'anisotropic', 't_srgb_white', 't_linear_white']):
        white_candidate = next((f for f in image_files if 'linear_white' in f.lower() or 't_linear_white' in f.lower()), None) \
            or next((f for f in image_files if 'srgb_white' in f.lower() or 't_srgb_white' in f.lower()), None) \
            or next((f for f in image_files if 'white' in f.lower() and f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.webp'))), None)
        if white_candidate:
            replacement_file = white_candidate

    elif any(k in old_img_name for k in ['matcap', 'silk']):
        clean_old_base = old_img_name.split('.')[0].replace('.001', '').replace('.002', '').strip()
        exact_match = next((f for f in image_files if clean_old_base in f.lower() or f.lower().split('.')[0] == clean_old_base), None)
        if exact_match:
            replacement_file = exact_match
        else:
            matcap_candidates = [f for f in image_files if 'matcap' in f.lower() or 'silk' in f.lower()]
            if matcap_candidates:
                replacement_file = matcap_candidates[0]

    elif 'hair' in old_img_name and any(dk in old_img_name for dk in ['_d.', '_d_', '_d1', '_d2', '_diff', 'd_0', 'd_1', 'd_2']):
        candidates = [f for f in image_files if 'hair' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower()) and hair_sub_idx in f.lower()]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower())]
        if candidates:
            replacement_file = candidates[0]

    elif 'hair' in old_img_name and any(mk in old_img_name for mk in ['_m.', '_m_', '_m1', '_m2', '_mask', 'm_0', 'm_1', 'm_2']):
        candidates = [f for f in image_files if 'hair' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower()) and hair_sub_idx in f.lower()]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower())]
        if candidates:
            replacement_file = candidates[0]

    elif 'hair' in old_img_name and any(nk in old_img_name for nk in ['_n.', '_n_', '_n1', '_n2', '_norm', 'n_0', 'n_1', 'n_2']):
        candidates = [f for f in image_files if 'hair' in f.lower() and ('_n' in f.lower() or 'n_' in f.lower()) and hair_sub_idx in f.lower()]
        if not candidates:
            candidates = [f for f in image_files if 'hair' in f.lower() and ('_n' in f.lower() or 'n_' in f.lower())]
        if candidates:
            replacement_file = candidates[0]

    elif 'face' in old_img_name and any(rk in old_img_name for rk in ['_r.', '_r_', '_r1', '_r_1', '_ramp', 'face_r', 'blush']):
        candidates = [f for f in image_files if 'face' in f.lower() and ('_r' in f.lower() or 'r_' in f.lower() or 'ramp' in f.lower())]
        specific_candidates = [f for f in candidates if 'common' not in f.lower()]
        if specific_candidates:
            replacement_file = specific_candidates[0]
        elif candidates:
            replacement_file = candidates[0]

    elif 'face' in old_img_name and any(mk in old_img_name for mk in ['_m.', '_m_', '_mask']):
        candidates = [f for f in image_files if 'face' in f.lower() and ('_m' in f.lower() or 'm_' in f.lower())]
        specific_candidates = [f for f in candidates if 'common' not in f.lower()]
        if specific_candidates:
            replacement_file = specific_candidates[0]
        elif candidates:
            replacement_file = candidates[0]

    elif 'face' in old_img_name and any(dk in old_img_name for dk in ['_d.', '_d_', '_d1', '_diff', 'd_0']):
        candidates = [f for f in image_files if 'face' in f.lower() and ('_d' in f.lower() or 'd_' in f.lower() or 'd1' in f.lower())]
        specific_candidates = [f for f in candidates if 'common' not in f.lower()]
        if specific_candidates:
            replacement_file = specific_candidates[0]
        elif candidates:
            replacement_file = candidates[0]

    elif any(gk in mat_name_lower for gk in ['gaoguang', '目hi']):
        candidates = [f for f in image_files if 'face' in f.lower() and any(dk in f.lower() for dk in ['_d.', '_d_', '_d1', '_diff', 'd_0'])]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
        if specific_candidates:
            replacement_file = specific_candidates[0]
        elif candidates:
            replacement_file = candidates[0]
        else:
            candidates = [f for f in image_files if 'face' in f.lower()]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
            if specific_candidates:
                replacement_file = specific_candidates[0]
            elif candidates:
                replacement_file = candidates[0]


    elif ('eyes' in old_img_name or 'eye' in old_img_name or 'eye' in mat_name_lower) and not any(ek in mat_name_lower for ek in ['eyelash', 'eyebrow', 'shadow', 'white', '二重', '眉', '睫', 'gaoguang', 'bantou', '目hi']):
        candidates = [
            f for f in image_files
            if ('eyes' in f.lower() or 'eye' in f.lower())
            and not any(bg in f.lower() for bg in ['bantou', 'gaoguang', 'eyelash', 'eyebrow', 'shadow', 'white'])
            and any(dk in f.lower() for dk in ['_d.', '_d_', '_d1', '_diff', 'd_0'])
        ]
        specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['touming', 'common', 'default', 'dummy', 'transparent'])]
        if specific_candidates:
            replacement_file = specific_candidates[0]
        elif candidates:
            replacement_file = candidates[0]
        if not replacement_file:
            candidates = [
                f for f in image_files
                if ('eyes' in f.lower() or 'eye' in f.lower())
                and not any(bg in f.lower() for bg in ['bantou', 'gaoguang', 'eyelash', 'eyebrow'])
            ]
            specific_candidates = [f for f in candidates if not any(k in f.lower() for k in ['touming', 'common', 'default', 'dummy', 'transparent'])]
            if specific_candidates:
                replacement_file = specific_candidates[0]
            elif candidates:
                replacement_file = candidates[0]



    elif ('mint_01_d' in old_img_name or 'mint_02_d' in old_img_name or any(dk in old_img_name for dk in ['_d.', '_d_', '_d1', '_diff'])) and 'hair' not in old_img_name and 'face' not in old_img_name:
        name_match = find_nte_body_texture_by_material_name(mat_name_lower, ['_d.', '_d_', '_d1', '_diff', 'd_0', 'd_1', 'd_2'], image_files)
        if name_match:
            replacement_file = name_match
        else:
            body_sub_idx = '01'
            if any(k in mat_name_lower for k in ['_2', '_02', 'chastener_2', 'down', 'bottom', 'leg', 'skirt', 'body_2', 'body2']):
                body_sub_idx = '02'
            candidates = [
                f for f in image_files
                if (f'_{body_sub_idx}_' in f.lower() or f'_{int(body_sub_idx)}_' in f.lower() or (body_sub_idx == '02' and 'down' in f.lower()) or (body_sub_idx == '01' and 'up' in f.lower()) or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower())
                and any(dk in f.lower() for dk in ['_d.', '_d_', '_d1', '_diff', 'd_0', 'd_1', 'd_2'])
                and 'hair' not in f.lower() and 'face' not in f.lower()
            ]
            if not candidates:
                candidates = [
                    f for f in image_files
                    if any(dk in f.lower() for dk in ['_d.', '_d_', '_d1', '_diff'])
                    and 'hair' not in f.lower() and 'face' not in f.lower()
                    and not any(k in f.lower() for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])
                ]
            if candidates:
                replacement_file = candidates[0]

    elif ('mint_01_m' in old_img_name or 'mint_02_m' in old_img_name or any(mk in old_img_name for mk in ['_m.', '_m_', '_mask'])) and 'hair' not in old_img_name and 'face' not in old_img_name:
        name_match = find_nte_body_texture_by_material_name(mat_name_lower, ['_m.', '_m_', '_mask'], image_files)
        if name_match:
            replacement_file = name_match
        else:
            body_sub_idx = '01'
            if any(k in mat_name_lower for k in ['_2', '_02', 'chastener_2', 'down', 'bottom', 'leg', 'skirt', 'body_2', 'body2']):
                body_sub_idx = '02'
            candidates = [
                f for f in image_files
                if (f'_{body_sub_idx}_' in f.lower() or f'_{int(body_sub_idx)}_' in f.lower() or (body_sub_idx == '02' and 'down' in f.lower()) or (body_sub_idx == '01' and 'up' in f.lower()) or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower())
                and any(mk in f.lower() for mk in ['_m.', '_m_', '_mask'])
                and 'hair' not in f.lower() and 'face' not in f.lower()
                and not any(k in f.lower() for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])
            ]
            if candidates:
                replacement_file = candidates[0]

    elif ('mint_01_n' in old_img_name or 'mint_02_n' in old_img_name or any(nk in old_img_name for nk in ['_n.', '_n_', '_norm'])) and 'hair' not in old_img_name and 'face' not in old_img_name:
        name_match = find_nte_body_texture_by_material_name(mat_name_lower, ['_n.', '_n_', '_norm'], image_files)
        if name_match:
            replacement_file = name_match
        else:
            body_sub_idx = '01'
            if any(k in mat_name_lower for k in ['_2', '_02', 'chastener_2', 'down', 'bottom', 'leg', 'skirt', 'body_2', 'body2']):
                body_sub_idx = '02'
            candidates = [
                f for f in image_files
                if (f'_{body_sub_idx}_' in f.lower() or f'_{int(body_sub_idx)}_' in f.lower() or (body_sub_idx == '02' and 'down' in f.lower()) or (body_sub_idx == '01' and 'up' in f.lower()) or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower())
                and any(nk in f.lower() for nk in ['_n.', '_n_', '_norm'])
                and 'hair' not in f.lower() and 'face' not in f.lower()
                and not any(k in f.lower() for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])
            ]
            if candidates:
                replacement_file = candidates[0]

    elif ('mint_01_id' in old_img_name or 'mint_02_id' in old_img_name or any(ik in old_img_name for ik in ['_id.', '_id_'])) and 'hair' not in old_img_name and 'face' not in old_img_name:
        name_match = find_nte_body_texture_by_material_name(mat_name_lower, ['_id.', '_id_'], image_files)
        if name_match:
            replacement_file = name_match
        else:
            body_sub_idx = '01'
            if any(k in mat_name_lower for k in ['_2', '_02', 'chastener_2', 'down', 'bottom', 'leg', 'skirt', 'body_2', 'body2']):
                body_sub_idx = '02'
            candidates = [
                f for f in image_files
                if (f'_{body_sub_idx}_' in f.lower() or f'_{int(body_sub_idx)}_' in f.lower() or (body_sub_idx == '02' and 'down' in f.lower()) or (body_sub_idx == '01' and 'up' in f.lower()) or 'cloth' in f.lower() or 'clothing' in f.lower() or '衣服' in f.lower())
                and any(ik in f.lower() for ik in ['_id.', '_id_'])
                and 'hair' not in f.lower() and 'face' not in f.lower()
                and not any(k in f.lower() for k in ['eye', 'eyes', 'bantou', '目', '睫毛', '眉毛', 'eyelash', 'eyebrow'])
            ]
            if candidates:
                replacement_file = candidates[0]

    if replacement_file:
        img_path = os.path.join(folder, replacement_file)
        img = load_or_get_image(img_path, replacement_file)
        if not img:
            return
        try:
            img.alpha_mode = 'CHANNEL_PACKED'
        except Exception:
            pass
        tex_node.image = img


def process_node_tree(node_tree, image_files, folder, slot_mat_name="", visited=None, json_database=None):
    if visited is None:
        visited = set()
    if not node_tree or node_tree in visited:
        return
    visited.add(node_tree)

    for node in node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            replace_template_image_node(node, image_files, folder, slot_mat_name, json_database=json_database)
        elif node.type == 'GROUP' and node.node_tree:
            sub_mat_name = f"{slot_mat_name} / {node.node_tree.name}" if slot_mat_name else node.node_tree.name
            process_node_tree(node.node_tree, image_files, folder, sub_mat_name, visited, json_database=json_database)



def setup_common_face_material(mat, folder=None, image_files=None):
    from setup_wizard.utils.texture_utils import load_or_get_image, scan_directory_for_textures
    if not mat:
        return
    mat.use_nodes = True
    nt = mat.node_tree
    if not nt:
        return
    nodes = nt.nodes
    links = nt.links
    nodes.clear()

    out_node = nodes.new('ShaderNodeOutputMaterial')
    out_node.location = (350, 0)

    mix_node = nodes.new('ShaderNodeMixShader')
    mix_node.location = (100, 50)

    trans_node = nodes.new('ShaderNodeBsdfTransparent')
    trans_node.location = (-120, 180)
    try:
        trans_node.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    except Exception:
        pass

    tex_node = nodes.new('ShaderNodeTexImage')
    tex_node.location = (-400, -50)

    img = None
    for im in bpy.data.images:
        if 'common_face' in im.name.lower():
            img = im
            break

    if not img and folder:
        cands = []
        if image_files:
            cands = [f for f in image_files if 'common_face' in f.lower()]
        elif os.path.isdir(folder):
            cands = [os.path.basename(path) for path in scan_directory_for_textures(folder)[0].values() if 'common_face' in os.path.basename(path).lower()]
        if cands:
            diff_cands = [f for f in cands if '_d.' in f.lower() or '_d_' in f.lower() or 'face_d' in f.lower()]
            picked = diff_cands[0] if diff_cands else cands[0]
            try:
                img_path = os.path.join(folder, picked)
                img = load_or_get_image(img_path, picked)
            except Exception as ex:
                print(f"Notice: Loading common_face texture: {ex}")

    if img:
        tex_node.image = img

    links.new(tex_node.outputs['Alpha'], mix_node.inputs[0])
    links.new(trans_node.outputs['BSDF'], mix_node.inputs[1])
    links.new(tex_node.outputs['Color'], mix_node.inputs[2])
    links.new(mix_node.outputs['Shader'], out_node.inputs['Surface'])

    try:
        mat.blend_method = 'BLEND'
    except Exception:
        pass
    try:
        mat.surface_render_method = 'BLENDED'
    except Exception:
        pass
    try:
        mat.shadow_method = 'NONE'
    except Exception:
        pass
    try:
        mat.show_transparent_back = False
    except Exception:
        pass


def apply_nte_fur_material_setup(mat, best_diff=None):
    """Applies WuWa-style fur alpha transparency and outline exclusion to an NTE fur material."""
    if not mat or not mat.use_nodes or not mat.node_tree:
        return False

    mat_name_lower = mat.name.lower()
    nt = mat.node_tree

    diff_node = None
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and (
            (getattr(n, 'label', '') or '').split('.')[0] in ('NTE_Body_Diffuse', 'NTE_Hair_Diffuse')
            or n.name.split('.')[0] in ('NTE_Body_Diffuse', 'NTE_Hair_Diffuse')
        ):
            diff_node = n
            break
    if diff_node is None:
        for n in nt.nodes:
            if n.type == 'TEX_IMAGE' and n.image and 'fur' in n.image.name.lower():
                diff_node = n
                break

    diff_img = diff_node.image if diff_node else None
    diff_name_low = diff_img.name.lower() if diff_img else ""
    best_diff_low = (best_diff or "").lower()
    is_fur = (
        any(k in mat_name_lower for k in ("fur", "flur"))
        or "fur" in diff_name_low
        or "fur" in best_diff_low
    )
    if not is_fur or diff_node is None or diff_img is None:
        return False

    mat["nte_no_outline"] = True
    mat["nte_is_fur"] = True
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
    try:
        diff_img.alpha_mode = 'STRAIGHT'
    except Exception:
        pass

    out_node = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if out_node is not None:
        surf_in = out_node.inputs.get("Surface")
        alpha_out = diff_node.outputs.get("Alpha")
        if surf_in is not None and alpha_out is not None and surf_in.is_linked:
            existing_mix = nt.nodes.get("NTE Fur Mix Shader")
            if existing_mix is None:
                orig_from_socket = surf_in.links[0].from_socket
                for link in list(surf_in.links):
                    nt.links.remove(link)
                trans_node = nt.nodes.get("NTE Fur Transparent")
                if trans_node is None:
                    trans_node = nt.nodes.new("ShaderNodeBsdfTransparent")
                    trans_node.name = "NTE Fur Transparent"
                    trans_node.location = (out_node.location.x - 360, out_node.location.y - 160)
                mix_node = nt.nodes.new("ShaderNodeMixShader")
                mix_node.name = "NTE Fur Mix Shader"
                mix_node.location = (out_node.location.x - 160, out_node.location.y)
                nt.links.new(alpha_out, mix_node.inputs[0])
                nt.links.new(trans_node.outputs["BSDF"], mix_node.inputs[1])
                nt.links.new(orig_from_socket, mix_node.inputs[2])
                nt.links.new(mix_node.outputs["Shader"], surf_in)
            else:
                nt.links.new(alpha_out, existing_mix.inputs[0])
    print(f"[NTE FUR] Wired '{diff_img.name}'.Alpha -> Transparent/DITHERED on '{mat.name}' (nte_no_outline=True)")
    return True


class NevernessToEvernessDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        cache_enabled = self.context.window_manager.cache_enabled
        folder = self.blender_operator.file_directory or get_cache(cache_enabled).get(CHARACTER_MODEL_FOLDER_FILE_PATH) or get_active_character_directory()
        image_files = []
        json_database = None

        if folder and os.path.isdir(folder):
            from setup_wizard.utils.nte_json_parser import load_nte_character_data, get_nte_material_data
            try:
                json_database = load_nte_character_data(folder)
                image_files = json_database.get("image_files_list", [])
            except Exception as ex:
                print(f"[NTE Replace Default Materials] Notice loading JSON database: {ex}")

            if not image_files:
                try:
                    for root, dirs, files in os.walk(folder):
                        if "__MACOSX" in root:
                            continue
                        for f in files:
                            if f.startswith("._") or f.startswith("."):
                                continue
                            if f.lower().endswith(('.png', '.tga', '.dds', '.jpg', '.jpeg', '.webp', '.hdr', '.png.001', '.tga.001', '.dds.001')):
                                image_files.append(f)
                except Exception:
                    image_files = []

        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH']

        template_names = [
            'YH-Main-UP', 'YH-Main-DOWN', '前发', '后发', '面', '肌', '目', '目Hi',
            '目影', '目白', '眉毛', '睫毛', '二重', '口', '齿舌', '表情', 'edge_clothes2', 'Dots Stroke'
        ]

        for mesh in meshes:
            if len(mesh.material_slots) == 0:
                new_mat = bpy.data.materials.new(name=mesh.name)
                mesh.data.materials.append(new_mat)

            for slot in mesh.material_slots:
                mat = slot.material
                if not mat:
                    continue

                matname = mat.name.lower()

                if "touming" in matname:
                    mat.use_nodes = True
                    nodes = mat.node_tree.nodes
                    links = mat.node_tree.links
                    nodes.clear()
                    out_node = nodes.new('ShaderNodeOutputMaterial')
                    out_node.location = (300, 0)
                    trans_node = nodes.new('ShaderNodeBsdfTransparent')
                    trans_node.location = (0, 0)
                    links.new(trans_node.outputs['BSDF'], out_node.inputs['Surface'])
                    try:
                        mat.blend_method = 'BLEND'
                    except Exception:
                        pass
                    continue

                if any(k in matname for k in ["common_face", "common_face_mask", "face_mask", "facemask"]):
                    setup_common_face_material(mat, folder=folder, image_files=image_files)
                    continue

                if mat.name in template_names or mat.name == '材质球':
                    continue

                template_to_use = None
                is_skin = 0.0

                if any(k in matname for k in ["后发", "back_hair", "hair_2", "hair_02", "hair2", "hair_3", "hair_03", "hair3"]):
                    template_to_use = "后发"
                    is_skin = 1.0
                elif any(k in matname for k in ["前发", "hair", "pelo", "toufa"]):
                    template_to_use = "前发"
                    is_skin = 1.0
                elif any(k in matname for k in ["面", "face", "cara", "head", "mian", "facio", "kao"]):
                    template_to_use = "面"
                    is_skin = 1.0
                elif any(k in matname for k in ["肌", "skin", "piel", "body_skin"]):
                    template_to_use = "肌"
                    is_skin = 1.0
                elif any(k in matname for k in ["目hi", "eye_hi", "gaoguang"]):
                    template_to_use = "目Hi"
                elif any(k in matname for k in ["睫毛", "eyelash"]):
                    template_to_use = "睫毛"
                elif any(k in matname for k in ["眉毛", "eyebrow"]):
                    template_to_use = "眉毛"
                elif any(k in matname for k in ["目影", "eye_shadow", "bantou"]):
                    template_to_use = "目影"

                elif any(k in matname for k in ["目白", "eye_white"]):
                    template_to_use = "目白"
                elif any(k in matname for k in ["二重", "double_eyelid"]):
                    template_to_use = "二重"
                elif any(k in matname for k in ["目", "eye", "iris", "pupil"]):
                    template_to_use = "目"

                elif any(k in matname for k in ["口", "mouth"]):
                    template_to_use = "口"
                elif any(k in matname for k in ["齿舌", "teeth", "tongue"]):
                    template_to_use = "齿舌"
                elif any(k in matname for k in ["down", "bottom", "skirt", "leg", "02"]):
                    template_to_use = "YH-Main-DOWN"
                elif any(k in matname for k in ["edge"]):
                    template_to_use = "edge_clothes2"
                else:
                    template_to_use = "YH-Main-UP"

                template_mat = bpy.data.materials.get(template_to_use)
                if template_mat:
                    new_mat = template_mat.copy()
                    new_mat.name = slot.material.name
                    slot.material = new_mat
                    mat = new_mat

                # The shadow template can be Dithered. eye_bantou needs alpha
                # blending on the assigned copy, including repeated setup.
                if template_to_use == "目影":
                    if hasattr(mat, 'surface_render_method'):
                        mat.surface_render_method = 'BLENDED'
                    elif hasattr(mat, 'blend_method'):
                        mat.blend_method = 'BLEND'

                if mat and mat.use_nodes and mat.node_tree:
                    nodes = mat.node_tree.nodes
                    for node in nodes:
                        if node.type == 'GROUP' and node.node_tree:
                            for inp in node.inputs:
                                if '是否为' in inp.name or '皮肤' in inp.name or inp.name == '是否为皮肤':
                                    inp.default_value = is_skin

                    if folder and image_files:
                        process_node_tree(mat.node_tree, image_files, folder, slot.material.name, json_database=json_database)

                    if json_database:
                        from setup_wizard.utils.nte_json_parser import get_nte_material_data
                        mat_info = get_nte_material_data(slot.material.name, json_database)
                        if mat_info:
                            scalars = mat_info.get("scalars", {})
                            for n in mat.node_tree.nodes:
                                if n.type == 'GROUP' and n.node_tree:
                                    for s_name, s_val in scalars.items():
                                        if s_name in n.inputs and isinstance(s_val, (int, float)):
                                            try:
                                                n.inputs[s_name].default_value = float(s_val)
                                            except Exception:
                                                pass
                            apply_nte_fur_material_setup(mat, best_diff=mat_info.get("textures", {}).get("diffuse"))
                        else:
                            apply_nte_fur_material_setup(mat)
                    else:
                        apply_nte_fur_material_setup(mat)

        if folder and image_files:
            for ng_name in ['异环-头发', '异环-身体', '异环-面部', 'Matcap采样']:
                ng = bpy.data.node_groups.get(ng_name)
                if ng:
                    process_node_tree(ng, image_files, folder, "NodeGroup_" + ng_name, json_database=json_database)

            ensure_hair_white_texture(folder, image_files)

            face_cands = [f for f in image_files if 'face' in f.lower() and any(dk in f.lower() for dk in ['_d.', '_d_', '_diff', 'face_d', 'd_01', 'd_02'])]
            face_spec = [f for f in face_cands if not any(k in f.lower() for k in ['common', 'touming', 'default', 'dummy', 'transparent', 'bantou'])]
            face_d_img_file = face_spec[0] if face_spec else (face_cands[0] if face_cands else None)
            if face_d_img_file:
                from setup_wizard.utils.texture_utils import load_or_get_image
                face_d_path = os.path.join(folder, face_d_img_file)
                face_d_img = load_or_get_image(face_d_path, face_d_img_file)
                if face_d_img:
                    for mat in iter_scoped_materials():
                        if mat.use_nodes and mat.node_tree and 'gaoguang' in mat.name.lower():
                            for node in mat.node_tree.nodes:
                                if node.type == 'TEX_IMAGE':
                                    node.image = face_d_img

        try:
            bpy.ops.neverness_to_everness.set_up_hair_specular()
        except Exception as ex:
            print(f"Notice: Handled setting up hair specular: {ex}")


        # Clean up any duplicate empties (.001, .002) safely without ReferenceError
        orig_head = bpy.data.objects.get('Head Origin')
        orig_light = bpy.data.objects.get('Light Direction')

        head_dupes = []
        light_dupes = []

        for obj in list(bpy.data.objects):
            try:
                name_low = obj.name.lower()
                has_suffix = '.00' in obj.name or '.01' in obj.name
                if has_suffix:
                    if any(k in name_low for k in ['head origin', 'head forward', 'head up']):
                        if orig_head and obj != orig_head:
                            head_dupes.append(obj)
                    elif any(k in name_low for k in ['light direction', 'sun']):
                        if orig_light and obj != orig_light:
                            light_dupes.append(obj)
            except Exception:
                pass

        for obj in head_dupes:
            try:
                if orig_head:
                    for other in list(bpy.data.objects):
                        try:
                            if getattr(other, 'parent', None) == obj:
                                other.parent = orig_head
                            for con in getattr(other, 'constraints', []):
                                if getattr(con, 'target', None) == obj:
                                    con.target = orig_head
                        except Exception:
                            pass
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass

        for obj in light_dupes:
            try:
                if orig_light:
                    for other in list(bpy.data.objects):
                        try:
                            if getattr(other, 'parent', None) == obj:
                                other.parent = orig_light
                            for con in getattr(other, 'constraints', []):
                                if getattr(con, 'target', None) == obj:
                                    con.target = orig_light
                        except Exception:
                            pass
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass

        try:
            from setup_wizard.optimization.blender_rimlight_patch import patch_all_rimlight_groups_for_blender
            patch_all_rimlight_groups_for_blender()
        except Exception as ex_rim:
            print(f"[NTE Replace Default Materials] Rimlight patch notice: {ex_rim}")

        self.blender_operator.report({'INFO'}, 'Replaced default materials with NTE template materials from nteTodo.md...')


def _is_hair_slot(name_lower):
    return 'hair' in name_lower or '头' in name_lower or 'pelo' in name_lower


def _is_face_slot(name_lower):
    return any(k in name_lower for k in ('face', '面', 'cara', 'head', 'eye', 'eyebrow', 'brow', '眉'))


def _fuse_mesh_slots_to_first(obj):
    """Point every polygon to the main material slot and drop the remaining slots.
    For face meshes, chooses the slot matching 'face' or the slot with the most polygons."""
    mesh = obj.data
    target_idx = 0
    # If this mesh is a face mesh with multiple materials, find the best face material slot
    if any(s.material and any(kw in s.material.name.lower() for kw in ('face', '面', 'cara', 'head', 'skin')) for s in obj.material_slots):
        for idx, slot in enumerate(obj.material_slots):
            if slot.material:
                s_name = slot.material.name.lower()
                if any(kw in s_name for kw in ('face', '面', 'cara', 'head', 'skin')) and not any(ign in s_name for ign in ('outline', 'shadow', 'hair')):
                    target_idx = idx
                    break
    elif len(obj.material_slots) > 1 and mesh.polygons:
        # Fallback: slot with the most polygons
        counts = {}
        for p in mesh.polygons:
            counts[p.material_index] = counts.get(p.material_index, 0) + 1
        if counts:
            target_idx = max(counts.items(), key=lambda x: x[1])[0]

    # Swap target material into slot 0 if not already at 0
    if 0 < target_idx < len(mesh.materials):
        chosen_mat = mesh.materials[target_idx]
        mesh.materials[target_idx] = mesh.materials[0]
        mesh.materials[0] = chosen_mat

    for p in mesh.polygons:
        p.material_index = 0
    while len(mesh.materials) > 1:
        mesh.materials.pop(index=1)
    try:
        mesh.update()
    except Exception:
        pass


def clean_hair_mesh_slots():
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH' and obj.data and hasattr(obj.data, "polygons"):
            obj_name_lower = obj.name.lower()
            slot_names = [slot.material.name.lower() for slot in obj.material_slots if slot.material]
            is_hair_mesh = 'hair' in obj_name_lower or any(_is_hair_slot(s) for s in slot_names)
            # Only fuse meshes whose slots are ALL hair (e.g. Hair + Hair_T).
            # Mixed meshes (e.g. Body carrying Body/Weapon/Hair slots) are left untouched.
            if is_hair_mesh and len(obj.material_slots) >= 2 and slot_names and all(_is_hair_slot(s) for s in slot_names):
                _fuse_mesh_slots_to_first(obj)


def clean_face_mesh_slots():
    # In Hoyoverse / ZZZ models, face meshes legitimately have separate material
    # slots for Face skin, Eyeballs, Eyebrows, and Eye Transparent (eyeshadow).
    # Fusing them deletes eyelids/eyeballs/eyebrows and corrupts the character's face.
    pass


class WutheringWavesDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        from setup_wizard.utils.wuwa_texture_utils import split_material_name, extract_character_name

        meshes = [obj for obj in self.context.scene.objects if obj.type == 'MESH']

        for mesh in meshes:
            if "_seethru" in mesh.name.lower():
                continue

            char_name = extract_character_name(mesh.name)

            for slot in mesh.material_slots:
                if not slot.material:
                    continue
                orig_mat_name = slot.material.name
                if orig_mat_name.startswith("WW - "):
                    continue

                base_part, version = split_material_name(orig_mat_name)
                if not base_part:
                    base_part = "Main"

                # Determine template in Gustling Waters
                template_name = "WW - Main"
                mat_low = orig_mat_name.lower()

                if "face" in mat_low or base_part.lower() == "face":
                    template_name = "WW - Face"
                    base_part = "Face"
                elif ("eye" in mat_low or base_part.lower() in ["eye", "eyes"]) and not any(k in mat_low for k in ["eyebrow", "eyelash"]):
                    template_name = "WW - Eye"
                    base_part = "Eye"
                elif "bang" in mat_low or base_part.lower() in ["bang", "bangs"]:
                    template_name = "WW - Bangs" if bpy.data.materials.get("WW - Bangs") else "WW - Hair"
                    base_part = "Bangs"
                elif "hair" in mat_low or base_part.lower() in ["hair", "toufa"]:
                    template_name = "WW - Hair"
                    base_part = "Hair"
                elif any(k in mat_low for k in ["star", "xingstar", "resonatorstar"]) or base_part.lower() == "resonatorstar":
                    template_name = "WW - ResonatorStar"
                    base_part = "ResonatorStar"
                elif bpy.data.materials.get(f"WW - {base_part}"):
                    template_name = f"WW - {base_part}"
                else:
                    template_name = "WW - Main"

                unique_mat_name = f"WW - {base_part}{version} {char_name}"
                target_mat = bpy.data.materials.get(unique_mat_name)
                if not target_mat:
                    tmpl = bpy.data.materials.get(template_name) or bpy.data.materials.get("WW - Main")
                    if tmpl:
                        target_mat = tmpl.copy()
                        target_mat.name = unique_mat_name
                        target_mat.use_fake_user = True
                        if target_mat.use_nodes and target_mat.node_tree:
                            for n in target_mat.node_tree.nodes:
                                if n.type == 'TEX_IMAGE':
                                    n.image = None
                    else:
                        target_mat = slot.material

                if target_mat:
                    target_mat["ww_original_name"] = orig_mat_name
                    target_mat["ww_base_part"] = base_part
                    slot.material = target_mat

                    # If material name or original name contains / ends with 'Alpha' or is Fur, unmute Alpha Transparency node
                    is_alpha = any(
                        k in orig_mat_name.lower() or k in base_part.lower() or k in target_mat.name.lower()
                        for k in ["alpha", "touming", "transparency", "fur", "flur"]
                    )
                    if is_alpha and target_mat.node_tree:
                        target_mat["ww_is_alpha_material"] = True
                        for n in target_mat.node_tree.nodes:
                            if (n.type == 'GROUP' and n.node_tree and "alpha transparency" in n.node_tree.name.lower()) or "alpha transparency" in n.name.lower():
                                n.mute = False
                        if hasattr(target_mat, "surface_render_method"):
                            try:
                                target_mat.surface_render_method = 'BLENDED'
                            except Exception:
                                pass
                        if hasattr(target_mat, "blend_method"):
                            try:
                                target_mat.blend_method = 'BLEND'
                            except Exception:
                                pass
                        if hasattr(target_mat, "shadow_method"):
                            try:
                                target_mat.shadow_method = 'HASHED'
                            except Exception:
                                pass
                        if hasattr(target_mat, "use_transparency_overlap"):
                            try:
                                target_mat.use_transparency_overlap = False
                            except Exception:
                                pass

            # Darken Eye vertex colors if mesh has eye polygons
            self.darken_eye_colors(mesh)

        try:
            from setup_wizard.operators.wuwa_operations import sync_wuwa_shader_properties
            sync_wuwa_shader_properties(self.context.scene)
        except Exception as e:
            print(f"[WUWA] Notice syncing shader properties: {e}")

        self.blender_operator.report({'INFO'}, 'Replaced default materials with Wuthering Waves (Gustling Waters) materials.')

    def darken_eye_colors(self, mesh):
        if not mesh.data or not hasattr(mesh.data, "polygons"):
            return

        # Find eye material slots
        eye_slot_indices = set()
        for idx, slot in enumerate(mesh.material_slots):
            if slot.material and "eye" in slot.material.name.lower():
                eye_slot_indices.add(idx)

        if not eye_slot_indices:
            return

        color_layer = None
        if hasattr(mesh.data, "color_attributes") and mesh.data.color_attributes:
            color_layer = mesh.data.color_attributes.get("COL0") or mesh.data.color_attributes.active_color
        elif hasattr(mesh.data, "vertex_colors") and mesh.data.vertex_colors:
            color_layer = mesh.data.vertex_colors.get("COL0") or mesh.data.vertex_colors.active

        if color_layer:
            try:
                for poly in mesh.data.polygons:
                    if poly.material_index in eye_slot_indices:
                        for loop_idx in poly.loop_indices:
                            color_layer.data[loop_idx].color = (0.0, 0.0, 0.0, 1.0)
            except Exception as ex:
                print(f"Notice darkening eye vertex colors: {ex}")


def clean_mesh_slots():
    clean_hair_mesh_slots()
    clean_face_mesh_slots()


class ArknightsEndfieldDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator: Operator, context: Context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        meshes = [o for o in bpy.data.objects if o.type == 'MESH']

        # Cache standard template materials from AKE.blend
        mat_map = {
            'body': bpy.data.materials.get('body_01'),
            'cloth_01': bpy.data.materials.get('cloth_01'),
            'cloth_02': bpy.data.materials.get('cloth_02'),
            'cloth_03': bpy.data.materials.get('cloth_03'),
            'cloth_04': bpy.data.materials.get('cloth_04'),
            'face_01': bpy.data.materials.get('face_01'),
            'hair_01': bpy.data.materials.get('hair_01'),
            'hairshadow_01': bpy.data.materials.get('hairshadow_01'),
            'iris': bpy.data.materials.get('iris_01'),
            'eyebrow': bpy.data.materials.get('eyebrow_01'),
            'eyeshadow': bpy.data.materials.get('eyeshadow_01'),
            'head': bpy.data.materials.get('head'),
            'weapon': bpy.data.materials.get('weapon'),
            'wing': bpy.data.materials.get('wing'),
        }

        def get_template_for_slot(raw_slot_name, mesh_name):
            slot_low = raw_slot_name.lower()
            mesh_low = mesh_name.lower()
            
            # 1. First match slot name tokens
            if any(k in slot_low for k in ['iris', 'eye_01']):
                return mat_map['iris']
            elif any(k in slot_low for k in ['eyebrow', 'brow']):
                return mat_map['eyebrow']
            elif any(k in slot_low for k in ['eyeshadow', 'eyewhite', 'whiteshadow']):
                return mat_map['eyeshadow']
            elif 'hairshadow' in slot_low:
                return mat_map['hairshadow_01']
            elif 'hair' in slot_low:
                return mat_map['hair_01']
            elif 'face' in slot_low:
                return mat_map['face_01']
            elif 'body' in slot_low:
                return mat_map['body']
            elif 'cloth_01' in slot_low or 'cloth_05' in slot_low:
                return mat_map['cloth_01']
            elif 'cloth_02' in slot_low or 'cloth_06' in slot_low:
                return mat_map['cloth_02']
            elif 'cloth_03' in slot_low:
                return mat_map['cloth_03'] or mat_map['cloth_01']
            elif 'cloth_04' in slot_low:
                return mat_map['cloth_04'] or mat_map['cloth_02']
            elif 'cloth_07' in slot_low or 'cloth_08' in slot_low:
                return mat_map['cloth_01']
            elif 'vfx' in slot_low or 'toppotential' in slot_low:
                return bpy.data.materials.get('Arknights: Endfield_Alpha') or mat_map['cloth_01']
            elif 'cloth' in slot_low:
                return mat_map['cloth_01']
            elif any(k in slot_low for k in ['wpn', 'weapon']):
                return mat_map['weapon']
            elif 'wing' in slot_low:
                return mat_map['wing']
            elif 'head' in slot_low:
                return mat_map['head']

            # 2. Fallback to mesh name tokens
            if any(k in mesh_low for k in ['iris', 'eye_01']):
                return mat_map['iris']
            elif any(k in mesh_low for k in ['eyebrow', 'brow']):
                return mat_map['eyebrow']
            elif any(k in mesh_low for k in ['eyeshadow', 'eyewhite']):
                return mat_map['eyeshadow']
            elif 'hairshadow' in mesh_low:
                return mat_map['hairshadow_01']
            elif 'hair' in mesh_low:
                return mat_map['hair_01']
            elif 'face' in mesh_low:
                return mat_map['face_01']
            elif 'body' in mesh_low:
                return mat_map['body']
            elif 'cloth_01' in mesh_low or 'cloth_05' in mesh_low:
                return mat_map['cloth_01']
            elif 'cloth_02' in mesh_low or 'cloth_06' in mesh_low:
                return mat_map['cloth_02']
            elif 'cloth_03' in mesh_low:
                return mat_map['cloth_03'] or mat_map['cloth_01']
            elif 'cloth_04' in mesh_low:
                return mat_map['cloth_04'] or mat_map['cloth_02']
            elif any(k in mesh_low for k in ['cloth_07', 'cloth_08', 'vfxpart', 'toppotential']):
                return bpy.data.materials.get('Arknights: Endfield_Alpha') or mat_map['cloth_01']
            elif 'cloth' in mesh_low:
                return mat_map['cloth_01']

            return mat_map['cloth_01']

        cloned_mats = {}

        # 1. Assign AKE materials to all mesh slots
        for mesh in meshes:
            mesh_name = mesh.name.lower()
            for slot in mesh.material_slots:
                raw_mat = slot.material
                raw_name = raw_mat.name if raw_mat else slot.name
                clean_name = raw_name.replace('__raw_fbx_', '')

                if clean_name not in cloned_mats:
                    chosen_template = get_template_for_slot(clean_name, mesh.name)
                    if not chosen_template:
                        chosen_template = mat_map['cloth_01']

                    new_mat = chosen_template.copy()
                    new_mat.name = clean_name
                    new_mat.use_fake_user = True
                    cloned_mats[clean_name] = new_mat

                slot.material = cloned_mats[clean_name]

                # Transparency settings: body must strictly be DITHERED, eyeshadow must strictly be BLENDED
                if slot.material:
                    m = slot.material
                    m_low = m.name.lower()
                    if any(k in m_low or k in mesh_name for k in ['eyeshadow', 'eyewhite', 'whiteshadow', 'eye_shadow']):
                        if hasattr(m, "surface_render_method"):
                            try:
                                m.surface_render_method = 'BLENDED'
                            except Exception:
                                pass
                        if hasattr(m, "blend_method"):
                            try:
                                m.blend_method = 'BLEND'
                            except Exception:
                                pass
                        if hasattr(m, "use_backface_culling"):
                            m.use_backface_culling = False
                        if hasattr(m, "show_transparent_back"):
                            m.show_transparent_back = False
                    elif 'body' in m_low or 'body' in mesh_name:
                        if hasattr(m, "surface_render_method"):
                            try:
                                m.surface_render_method = 'DITHERED'
                            except Exception:
                                pass
                        if hasattr(m, "use_backface_culling"):
                            m.use_backface_culling = False
                    elif any(k in m.name.lower() or k in mesh_name for k in ['cloth_03', 'cloth_04', 'cloth_05', 'cloth_06', 'cloth_07', 'cloth_08', 'vfxpart']):
                        if hasattr(m, "surface_render_method"):
                            try:
                                m.surface_render_method = 'BLENDED'
                            except Exception:
                                pass
                        if hasattr(m, "blend_method"):
                            try:
                                m.blend_method = 'BLEND'
                            except Exception:
                                pass
                        if hasattr(m, "use_backface_culling"):
                            m.use_backface_culling = False
                        if hasattr(m, "show_transparent_back"):
                            m.show_transparent_back = False

        # 2. Geometry Node Modifiers: Light, Facemat, Head Controller, Face_ALPHA
        light_ng = bpy.data.node_groups.get('Light')
        facemat_ng = bpy.data.node_groups.get('Facemat')
        head_ctrl_ng = bpy.data.node_groups.get('Head Controller')
        face_alpha_ng = bpy.data.node_groups.get('Face_ALPHA')

        hc = bpy.data.objects.get('HC')
        hf = bpy.data.objects.get('HF')
        hr = bpy.data.objects.get('HR')

        face_mat = bpy.data.materials.get('face_01')
        iris_mat = bpy.data.materials.get('iris_01')
        brow_mat = bpy.data.materials.get('eyebrow_01')
        iris_alpha_mat = bpy.data.materials.get('iris_01_ALPHA')
        brow_alpha_mat = bpy.data.materials.get('eyebrow_01_ALPHA')

        def _set_mod_socket(target_mod, ident_or_name, val):
            if hasattr(target_mod, 'properties') and target_mod.properties and hasattr(target_mod.properties, 'inputs'):
                sock = getattr(target_mod.properties.inputs, ident_or_name, None)
                if not sock and target_mod.node_group and hasattr(target_mod.node_group, 'interface'):
                    for item in target_mod.node_group.interface.items_tree:
                        if getattr(item, 'item_type', '') == 'SOCKET' and item.name == ident_or_name:
                            sock = getattr(target_mod.properties.inputs, item.identifier, None)
                            break
                if sock and hasattr(sock, 'value'):
                    try:
                        sock.value = val
                        return True
                    except Exception:
                        pass
            try:
                target_mod[ident_or_name] = val
                return True
            except Exception:
                pass
            return False

        for mesh in meshes:
            mesh_name = mesh.name.lower()
            is_face = 'face_01' in mesh_name or 'face' in mesh_name

            # Light modifier on all meshes (including hair, which reads LightDirection)
            if light_ng:
                mod_light = mesh.modifiers.get('Light')
                if not mod_light:
                    mod_light = mesh.modifiers.new('Light', 'NODES')
                mod_light.node_group = light_ng

            # Face modifiers on face mesh
            if is_face:
                if facemat_ng:
                    mod_facemat = mesh.modifiers.get('Facemat')
                    if not mod_facemat:
                        mod_facemat = mesh.modifiers.new('Facemat', 'NODES')
                    mod_facemat.node_group = facemat_ng
                    if face_mat:
                        _set_mod_socket(mod_facemat, "Socket_2", face_mat)
                        _set_mod_socket(mod_facemat, "FaceMat", face_mat)

                if head_ctrl_ng:
                    mod_hc = mesh.modifiers.get('Head Controller')
                    if not mod_hc:
                        mod_hc = mesh.modifiers.new('Head Controller', 'NODES')
                    mod_hc.node_group = head_ctrl_ng
                    if hc:
                        _set_mod_socket(mod_hc, "Socket_0", hc)
                        _set_mod_socket(mod_hc, "HC", hc)
                    if hf:
                        _set_mod_socket(mod_hc, "Socket_2", hf)
                        _set_mod_socket(mod_hc, "HF", hf)
                    if hr:
                        _set_mod_socket(mod_hc, "Socket_3", hr)
                        _set_mod_socket(mod_hc, "HR", hr)

                if face_alpha_ng:
                    mod_fa = mesh.modifiers.get('Face_ALPHA')
                    if not mod_fa:
                        mod_fa = mesh.modifiers.new('Face_ALPHA', 'NODES')
                    mod_fa.node_group = face_alpha_ng
                    if iris_mat:
                        _set_mod_socket(mod_fa, "Socket_4", iris_mat)
                        _set_mod_socket(mod_fa, "irisMat", iris_mat)
                    if brow_mat:
                        _set_mod_socket(mod_fa, "Socket_5", brow_mat)
                        _set_mod_socket(mod_fa, "browMat", brow_mat)
                    if iris_alpha_mat:
                        _set_mod_socket(mod_fa, "Socket_6", iris_alpha_mat)
                        _set_mod_socket(mod_fa, "irisAlphaMat", iris_alpha_mat)
                    if brow_alpha_mat:
                        _set_mod_socket(mod_fa, "Socket_7", brow_alpha_mat)
                        _set_mod_socket(mod_fa, "browAlphaMat", brow_alpha_mat)

        self.blender_operator.report({'INFO'}, 'Replaced default materials with Arknights: Endfield materials and configured modifiers.')


class HonkaiImpact3rdDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        import os
        meshes = [mesh for mesh in bpy.context.scene.objects if mesh.type == 'MESH']
        replaced_map = {}
        for mesh in meshes:
            for material_slot in mesh.material_slots:
                mat = material_slot.material
                if not mat:
                    continue
                mat_name = mat.name
                if mat_name.startswith("ImpactToon - "):
                    continue

                target_mat_name = f"ImpactToon - {mat_name}"
                existing = replaced_map.get(mat_name) or bpy.data.materials.get(target_mat_name)
                if existing:
                    material_slot.material = existing
                    continue

                orig_fbx_tex = None
                if mat.use_nodes and mat.node_tree:
                    for n in mat.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image:
                            raw = n.image.filepath or n.image.name
                            orig_fbx_tex = os.path.splitext(os.path.basename(raw.replace('\\', '/')))[0]
                            break

                low = mat_name.lower()
                if "face" in low and "dualface" not in low:
                    template_name = "ImpactToon - Face"
                elif "eyeshadow" in low or "shadow_eye" in low:
                    template_name = "ImpactToon - Base"
                elif "eye" in low:
                    template_name = "ImpactToon - Eye"
                elif "hair" in low:
                    template_name = "ImpactToon - Hair"
                else:
                    template_name = "ImpactToon - Base"

                tmpl = bpy.data.materials.get(template_name)
                if not tmpl:
                    continue

                new_mat = tmpl.copy()
                new_mat.name = target_mat_name
                new_mat.use_fake_user = True
                new_mat["_original_material_name"] = mat_name
                if orig_fbx_tex:
                    new_mat["_original_fbx_texture"] = orig_fbx_tex
                replaced_map[mat_name] = new_mat
                material_slot.material = new_mat

        self.blender_operator.report({'INFO'}, 'Replaced default materials with HI3 shader materials...')


class HonkaiNexusAnimaDefaultMaterialReplacer(HonkaiStarRailDefaultMaterialReplacer):
    def replace_default_materials(self):
        from setup_wizard.utils.hna_material_utils import replace_materials
        replace_materials()

    def __init__(self, blender_operator, context):
        super().__init__(blender_operator, context, Nya222HonkaiStarRailShaderMaterialNames)


class SilverPalaceDefaultMaterialReplacer(GameDefaultMaterialReplacer):
    def __init__(self, blender_operator, context):
        self.blender_operator = blender_operator
        self.context = context

    def replace_default_materials(self):
        from setup_wizard.utils.sp_material_utils import replace_sp_materials
        replace_sp_materials(self.context)
        self.blender_operator.report({'INFO'}, 'Replaced default materials with Silver Palace shader materials.')










