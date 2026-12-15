"""Activate the bundled Starriia extensions only when native Goo nodes exist."""
import json
import re

import bpy
from bpy.app.handlers import persistent


def is_goo_engine():
    # Check the registered native node class rather than the executable's name
    # or version: Goo forks retain Blender's version numbers.
    return getattr(bpy.types, 'ShaderNodeSetDepth', None) is not None


def _socket(sockets, identifier):
    return next((socket for socket in sockets if socket.identifier == identifier), None)


def _isolate_legacy_eye_materials():
    """Older Genshin irises share their body material after mesh joining."""
    created = {}
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH' or 'eyestar' in obj.name.lower().replace('_', ''):
            continue
        groups = {group.index for group in obj.vertex_groups if re.fullmatch(
            r'(?:def)?eye[lr]|eyebone(?:[lr])?a?0[12](?:[lr])?',
            re.sub(r'[^a-z0-9]', '', group.name.lower()))}
        if not groups:
            continue
        eye_vertices = {vertex.index for vertex in obj.data.vertices
                        if sum(g.weight for g in vertex.groups if g.group in groups) > .5}
        for polygon in obj.data.polygons:
            if not all(index in eye_vertices for index in polygon.vertices):
                continue
            source = obj.material_slots[polygon.material_index].material
            if (source is None or not source.node_tree
                    or not source.name.lower().startswith('hoyoverse - ')
                    or any(part in source.name.lower() for part in ('pupil', 'highlight', 'outline'))
                    or not any(node.type == 'GROUP' and node.node_tree
                               and node.node_tree.name.lower().startswith('hoyoverse - gi body')
                               for node in source.node_tree.nodes)):
                continue
            material = created.get(source)
            if material is None:
                material = source.copy()
                material.name = source.name + ' Eye Pupil'
                material['_gacha_legacy_eye_source'] = source.name
                created[source] = material
            slot = next((index for index, existing in enumerate(obj.data.materials)
                         if existing == material), None)
            if slot is None:
                slot = len(obj.data.materials)
                obj.data.materials.append(material)
            polygon.material_index = slot
    return list(created.values())


def _configure_eye_depth(materials):
    """Keep the split pupil/highlight materials on the bundled Goo depth path."""
    if not is_goo_engine():
        return
    eye_depth_tree = next((tree for tree in bpy.data.node_groups
                           if tree.get('_gacha_goo_eye_depth_v1')), None)
    depth_tree = next((tree for tree in bpy.data.node_groups
                       if tree.name == 'Set Depth' and any(
                           node.bl_idname == 'ShaderNodeSetDepth' for node in tree.nodes)), None)
    if eye_depth_tree is None and depth_tree is None:
        return

    def eye_depth():
        nonlocal eye_depth_tree
        if eye_depth_tree is None:
            eye_depth_tree = depth_tree.copy()
            eye_depth_tree.name = 'Goo Eye Depth'
            eye_depth_tree['_gacha_goo_eye_depth_v1'] = True
        if not eye_depth_tree.get('_gacha_goo_eye_intensity_v2'):
            # Keep occlusion detection, but use the eye's Intensity directly.
            # The face-shadow texture can override it to 1 and erase the iris.
            # Bypassing the blend entirely instead made Intensity ineffective.
            native_depth = next(node for node in eye_depth_tree.nodes
                                if node.bl_idname == 'ShaderNodeSetDepth')
            group_input = eye_depth_tree.nodes['Group Input']
            mix = eye_depth_tree.nodes['Mix']
            strength = eye_depth_tree.nodes['Math.001']
            eye_depth_tree.links.new(group_input.outputs['Intensity'], strength.inputs[1])
            eye_depth_tree.links.new(_socket(mix.outputs, 'Result_Color'), native_depth.inputs['Shader'])
            eye_depth_tree['_gacha_goo_eye_intensity_v2'] = True
        return eye_depth_tree

    for material in materials:
        name = material.name.lower()
        if (not name.startswith('hoyoverse - ') or 'outline' in name
                or not any(part in name for part in ('pupil', 'highlight'))
                or not material.node_tree):
            continue
        tree = material.node_tree
        existing_depth = [node for node in tree.nodes if node.type == 'GROUP'
                          and node.node_tree and any(child.bl_idname == 'ShaderNodeSetDepth'
                                                    for child in node.node_tree.nodes)]
        for node in existing_depth:
            node.node_tree = eye_depth()
        output = next((node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'
                       and node.is_active_output), None)
        # In Goo Engine 4.2+ (EEVEE Next), feeding ShaderNodeSetDepth into a
        # Mix Shader with Transparent BSDF on a refractive pupil material
        # evaluates to black. Bypass an inactive (Fac=0, unlinked) Mix Shader
        # on the native path so SetDepth connects directly to Material Output.
        if (output is not None and 'highlight' not in name
                and tree.get('gacha_goo_links')):
            try:
                variants = json.loads(tree['gacha_goo_links'])
                native_links = variants.get('native') or []
                updated = False
                bypassed_mixes = []
                new_native = []
                for entry in native_links:
                    src_n, src_s, dst_n, dst_s = entry
                    dst_node = tree.nodes.get(dst_n)
                    if (dst_node is not None and dst_node.type == 'MIX_SHADER'
                            and not dst_node.inputs[0].is_linked
                            and dst_node.inputs[0].default_value == 0.0
                            and any(l.to_node == output and l.to_socket.identifier == 'Surface'
                                    for l in dst_node.outputs[0].links)):
                        new_native.append([src_n, src_s, output.name, 'Surface'])
                        bypassed_mixes.append(dst_node.name)
                        updated = True
                    else:
                        new_native.append(entry)
                if updated:
                    variants['native'] = new_native
                    portable_links = list(variants.get('portable') or [])
                    for mix_name in bypassed_mixes:
                        mix_to_out = [mix_name, 'Shader', output.name, 'Surface']
                        if mix_to_out not in portable_links:
                            portable_links.append(mix_to_out)
                    variants['portable'] = portable_links
                    tree['gacha_goo_links'] = json.dumps(variants)
            except (ValueError, TypeError):
                pass
        if tree.get('gacha_goo_links') or any(
                any(socket.is_linked for socket in node.outputs) for node in existing_depth):
            continue
        if output is None or not output.inputs['Surface'].is_linked:
            continue
        if 'highlight' in name:
            # Apply depth to the lit highlights, before their alpha mix. The
            # transparent branch must remain transparent, as in Starriia's eye.
            source = next((node for node in tree.nodes if node.type == 'EMISSION'), None)
            links = [link for link in tree.links if source and link.from_node == source
                     and link.to_node.type == 'MIX_SHADER']
            if not links:
                continue
            link = links[0]
        else:
            link = output.inputs['Surface'].links[0]
        source_socket, target_socket = link.from_socket, link.to_socket
        depth = tree.nodes.new('ShaderNodeGroup')
        depth.node_tree = eye_depth()
        depth.name = 'Goo Eye Set Depth'
        depth.label = 'Goo Eye See Through'
        depth.location = (link.to_node.location.x - 220, link.to_node.location.y - 180)
        depth.inputs['Depth'].default_value = -.075
        depth.inputs['Intensity'].default_value = .5
        def signature(source, target):
            return [source.node.name, source.identifier, target.node.name, target.identifier]
        tree['gacha_goo_links'] = json.dumps({
            'native': [signature(source_socket, depth.inputs['Shader']),
                       signature(depth.outputs['Shader'], target_socket)],
            'portable': [signature(source_socket, target_socket)],
        })


def _is_goo_depth_group_node(node):
    if node.type != 'GROUP':
        return False
    if node.name == 'Goo Eye Set Depth':
        return True
    if node.node_tree and node.node_tree.name in ('Set Depth', 'Goo Eye Depth'):
        return True
    return bool(
        node.node_tree
        and any(child.bl_idname == 'ShaderNodeSetDepth' for child in node.node_tree.nodes)
    )


def _configure_portable_depth_materials(materials):
    """Disable Goo refraction/depth overhead when running in standard Blender."""
    for material in materials:
        tree = material.node_tree
        if tree is None:
            continue
        depth_nodes = [node for node in tree.nodes if _is_goo_depth_group_node(node)]
        if not tree.get('gacha_goo_links') and not depth_nodes:
            continue
        for attribute in ('use_screen_refraction', 'use_raytrace_refraction'):
            if hasattr(material, attribute):
                setattr(material, attribute, False)
        if hasattr(material, 'thickness_mode'):
            material.thickness_mode = 'SPHERE'
        material.pop('_gacha_goo_depth_defaults_v1', None)
        removed_eye_depth = False
        for node in depth_nodes:
            if not any(s.is_linked for s in node.inputs) and not any(s.is_linked for s in node.outputs):
                if node.name == 'Goo Eye Set Depth':
                    removed_eye_depth = True
                tree.nodes.remove(node)
        if removed_eye_depth:
            tree.pop('gacha_goo_links', None)
    scene = bpy.context.scene
    if scene is not None:
        scene.pop('_gacha_goo_depth_scene_v1', None)


def _configure_native_depth_materials(materials):
    """Native depth shaders need the Goo refraction pass, unlike the fallback."""
    uses_depth = False
    for material in materials:
        tree = material.node_tree
        if tree is None or not tree.get('gacha_goo_links'):
            continue
        if not any(node.type == 'GROUP' and node.node_tree
                   and any(child.bl_idname == 'ShaderNodeSetDepth' for child in node.node_tree.nodes)
                   for node in tree.nodes):
            continue
        uses_depth = True
        if material.get('_gacha_goo_depth_defaults_v1'):
            continue
        if 'highlight' not in material.name.lower():
            for attribute in ('use_screen_refraction', 'use_raytrace_refraction'):
                if hasattr(material, attribute):
                    setattr(material, attribute, True)
        if hasattr(material, 'thickness_mode'):
            material.thickness_mode = 'SLAB'
        if hasattr(material, 'blend_method'):
            material.blend_method = 'HASHED'
        if hasattr(material, 'shadow_method'):
            material.shadow_method = 'HASHED'
        material.use_backface_culling = True
        output = next((node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL'
                       and node.is_active_output), None)
        thickness = output.inputs.get('Thickness') if output else None
        if thickness is not None and not thickness.is_linked:
            thickness.default_value = 0.0
        material['_gacha_goo_depth_defaults_v1'] = True
    scene = bpy.context.scene
    if uses_depth and not scene.get('_gacha_goo_depth_scene_v1'):
        eevee = getattr(scene, 'eevee', None)
        for attribute in ('use_ssr', 'use_ssr_refraction'):
            if hasattr(eevee, attribute):
                setattr(eevee, attribute, True)
        scene['_gacha_goo_depth_scene_v1'] = True


_UNDEFINED_GOO_NODE_SIGNATURES = (
    ('ShaderNodeShaderInfo', {'Cast Shadows', 'Half-lambert factor'}),
    ('ShaderNodeCurvature', {'Scene Curvature', 'Scene Rim'}),
    ('ShaderNodeSetDepth', {'Shader'}),
    ('ShaderNodeScreenspaceInfo', {'Scene Color', 'Scene Depth'}),
)


def _repair_undefined_goo_nodes(tree):
    """Replace NodeUndefined Goo nodes (e.g. 4.4 -> 4.2 downgrade) with native nodes."""
    changed = 0
    for node in list(tree.nodes):
        if node.bl_idname != 'NodeUndefined':
            continue
        out_names = {sock.name for sock in node.outputs}
        target_idname = next(
            (bl_id for bl_id, req in _UNDEFINED_GOO_NODE_SIGNATURES
             if req.issubset(out_names) and hasattr(bpy.types, bl_id)),
            None,
        )
        if target_idname is None:
            continue
        old_name = node.name
        old_label = node.label
        old_parent = node.parent
        old_loc = tuple(node.location)
        old_width = node.width
        old_hide = node.hide
        old_mute = node.mute
        in_conns = [
            (sock.name, link.from_socket)
            for sock in node.inputs
            for link in sock.links
        ]
        out_conns = [
            (sock.name, link.to_socket)
            for sock in node.outputs
            for link in sock.links
        ]
        new_node = tree.nodes.new(target_idname)
        new_node.parent = old_parent
        new_node.location = old_loc
        new_node.label = old_label
        new_node.width = old_width
        new_node.hide = old_hide
        new_node.mute = old_mute
        for sock_name, from_sock in in_conns:
            dst = new_node.inputs.get(sock_name)
            if dst is not None:
                tree.links.new(from_sock, dst)
        for sock_name, to_sock in out_conns:
            src = new_node.outputs.get(sock_name)
            if src is not None:
                tree.links.new(src, to_sock)
        tree.nodes.remove(node)
        new_node.name = old_name
        changed += 1
    return changed


def _configure_zzz_engine_nodes(materials, trees, native):
    """Toggle ZZZ SetDepthEye (eyes through hair) and Screenspace Shadow by engine."""
    changed = 0
    uses_zzz_depth = False
    for material in materials:
        tree = material.node_tree
        if tree is None:
            continue
        set_depth = next(
            (node for node in tree.nodes
             if node.type == 'GROUP' and node.node_tree
             and node.node_tree.name.startswith('SetDepthEye')),
            None,
        )
        if set_depth is None:
            continue
        output = next(
            (node for node in tree.nodes
             if node.type == 'OUTPUT_MATERIAL' and node.is_active_output),
            None,
        )
        if output is None:
            continue
        depth_in = set_depth.inputs.get('Shader')
        depth_out = set_depth.outputs.get('Shader')
        surface = output.inputs.get('Surface')
        if depth_in is None or depth_out is None or surface is None:
            continue
        uses_zzz_depth = True
        if native:
            if not any(link.from_socket == depth_out for link in surface.links):
                tree.links.new(depth_out, surface)
                changed += 1
        elif surface.is_linked and surface.links[0].from_node == set_depth and depth_in.is_linked:
            tree.links.new(depth_in.links[0].from_socket, surface)
            changed += 1

    if native and uses_zzz_depth:
        scene = getattr(bpy.context, 'scene', None)
        eevee = getattr(scene, 'eevee', None) if scene else None
        if eevee is not None:
            for attribute in ('use_raytracing', 'use_ssr', 'use_ssr_refraction'):
                if hasattr(eevee, attribute) and not getattr(eevee, attribute):
                    setattr(eevee, attribute, True)
                    changed += 1

    for tree in trees:
        if not tree.name.startswith('Face Shader'):
            continue
        mix001 = tree.nodes.get('Mix.001')
        inv = tree.nodes.get('Invert Color')
        if mix001 is None or inv is None or mix001.type != 'MIX':
            continue
        if not any(
            node.type == 'GROUP' and node.node_tree
            and node.node_tree.name.startswith('Screenspace Shadow')
            for node in tree.nodes
        ):
            continue
        b_sock = _socket(mix001.inputs, 'B_Color')
        inv_out = inv.outputs.get('Color')
        if b_sock is None or inv_out is None:
            continue
        if native:
            if not any(link.from_socket == inv_out for link in b_sock.links):
                tree.links.new(inv_out, b_sock)
                changed += 1
        else:
            if b_sock.is_linked:
                for link in list(b_sock.links):
                    tree.links.remove(link)
                changed += 1
            b_sock.default_value = (1.0, 1.0, 1.0, 1.0)
    return changed


def configure_genshin_engine_nodes(materials=None):
    """Restore native or portable links on marked trees, including nested copies.

    The bundle stays portable on disk. Per-tree socket identifiers survive
    character isolation, unlike datablock names with generated suffixes.
    """
    native = is_goo_engine()
    candidates = list(materials if materials is not None else bpy.data.materials)
    _configure_eye_depth(candidates)
    if native:
        _configure_native_depth_materials(candidates)
    else:
        _configure_portable_depth_materials(candidates)
    roots = [m.node_tree for m in candidates
             if m.node_tree]
    if materials is None:
        roots.extend(bpy.data.node_groups)
    visited = set()
    changed = 0
    while roots:
        tree = roots.pop()
        if tree in visited:
            continue
        visited.add(tree)
        roots.extend(n.node_tree for n in tree.nodes if n.type == 'GROUP' and n.node_tree)
        if native:
            changed += _repair_undefined_goo_nodes(tree)
        if native and any(node.bl_idname == 'ShaderNodeSetDepth' for node in tree.nodes):
            # The bundled color mask is not painted consistently across
            # characters (and exists under different attribute names).
            # Removing this optional mask preserves the authored
            # input defaults, just as deleting the node in the shader editor.
            for node in list(tree.nodes):
                if node.bl_idname == 'ShaderNodeVertexColor':
                    tree.nodes.remove(node)
                    changed += 1
        data = tree.get('gacha_goo_links')
        if not data:
            continue
        variants = json.loads(data)
        desired = variants['native' if native else 'portable']
        # Resolve first so a damaged graph cannot be left half-rewired.
        resolved = []
        for source, output, target, input_id in desired:
            source_node, target_node = tree.nodes.get(source), tree.nodes.get(target)
            if source_node is None or target_node is None:
                break
            output_socket = _socket(source_node.outputs, output)
            input_socket = _socket(target_node.inputs, input_id)
            if output_socket is None or input_socket is None:
                break
            resolved.append((output_socket, input_socket))
        else:
            wanted = set(map(tuple, desired))
            optional = set(map(tuple, variants['native'] + variants['portable']))
            for link in list(tree.links):
                signature = (link.from_node.name, link.from_socket.identifier,
                             link.to_node.name, link.to_socket.identifier)
                if signature in optional and signature not in wanted:
                    tree.links.remove(link)
                    changed += 1
            for output_socket, input_socket in resolved:
                if not any(link.from_socket == output_socket for link in input_socket.links):
                    tree.links.new(output_socket, input_socket)
                    changed += 1
    changed += _configure_zzz_engine_nodes(candidates, visited, native)
    return changed


@persistent
def repair_genshin_engine_nodes(_context):
    configure_genshin_engine_nodes()


def _repair_after_register():
    configure_genshin_engine_nodes()


def register():
    for name in ('load_post', 'blend_import_post'):
        handlers = getattr(bpy.app.handlers, name, None)
        if handlers is not None and repair_genshin_engine_nodes not in handlers:
            handlers.append(repair_genshin_engine_nodes)
    # Addon registration runs with restricted bpy.data. Repair the open scene
    # on the next event loop, after Blender releases that restriction.
    if not bpy.app.timers.is_registered(_repair_after_register):
        bpy.app.timers.register(_repair_after_register, first_interval=0.0)


def unregister():
    if bpy.app.timers.is_registered(_repair_after_register):
        bpy.app.timers.unregister(_repair_after_register)
    for name in ('load_post', 'blend_import_post'):
        handlers = getattr(bpy.app.handlers, name, None)
        if handlers is not None and repair_genshin_engine_nodes in handlers:
            handlers.remove(repair_genshin_engine_nodes)
