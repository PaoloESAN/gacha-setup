"""Blender 5.3 NPR Sun + PointLight system and multi-game shader adapters."""
import json
import math
from pathlib import Path

import bpy
from bpy.app.handlers import persistent

NPR_NODE_TAG = '_gacha_npr_node'
NPR_TREE_TAG = '_gacha_npr_tree'
HIDDEN_BCOLLS_PROP = '_gacha_npr_hidden_bcolls'
HIDDEN_SCOLLS_PROP = '_gacha_npr_hidden_scolls'

LIGHT_DIR_ATTRS = frozenset({
    'lightDir',
    'legacyLightDir',
    'LightDirection',
    'SUN',
})

LIGHTING_COLLECTION_NAMES = frozenset({
    'lighting',
    'lights',
    'light',
    'light panel',
    'lighting panel',
})

SUN_COLOR_PROPS = (
    'Sharp Lit Colour',
    'Sharp Shadow Colour',
)

# Maps lowercase exact socket names to (NPR Sun Properties output name, op)
_SUN_PROP_EXACT = {
    # Sharp Lit / Main Light
    'lit': ('Sharp Lit Colour', 'MUL_RGB'),
    'sharp lit': ('Sharp Lit Colour', 'MUL_RGB'),
    'sharp lit colour': ('Sharp Lit Colour', 'MUL_RGB'),
    'sharp lit color': ('Sharp Lit Colour', 'MUL_RGB'),
    'custom sharp lit color': ('Sharp Lit Colour', 'MUL_RGB'),
    'sharp light': ('Sharp Lit Colour', 'MUL_RGB'),
    'light colour': ('Sharp Lit Colour', 'MUL_RGB'),
    'light color': ('Sharp Lit Colour', 'MUL_RGB'),
    'lit colour': ('Sharp Lit Colour', 'MUL_RGB'),
    'lit color': ('Sharp Lit Colour', 'MUL_RGB'),
    'dirlight_lightcolor': ('Sharp Lit Colour', 'MUL_RGB'),
    # Sharp Shadow / Main Shadow
    'shad': ('Sharp Shadow Colour', 'MUL_RGB'),
    'sharp shadow': ('Sharp Shadow Colour', 'MUL_RGB'),
    'sharp shadow colour': ('Sharp Shadow Colour', 'MUL_RGB'),
    'sharp shadow color': ('Sharp Shadow Colour', 'MUL_RGB'),
    'custom sharp shadow color': ('Sharp Shadow Colour', 'MUL_RGB'),
    'custom shadow color': ('Sharp Shadow Colour', 'MUL_RGB'),
    'shadow colour': ('Sharp Shadow Colour', 'MUL_RGB'),
    'shadow color': ('Sharp Shadow Colour', 'MUL_RGB'),
    'shadow tint': ('Sharp Shadow Colour', 'MUL_RGB'),
}


def _match_sun_prop_rule(socket_name, socket_type):
    low = socket_name.strip().lower()
    rule = _SUN_PROP_EXACT.get(low)
    if rule is None:
        return None, None
    prop_name, op = rule
    if op == 'MUL_RGB' and socket_type != 'RGBA':
        return None, None
    if op in {'MUL_FLOAT', 'ADD_FLOAT', 'MAX_FLOAT'} and socket_type not in {'VALUE', 'INT', 'BOOLEAN'}:
        return None, None
    return prop_name, op


# ---------------------------------------------------------------------------
# Light creation & custom properties
# ---------------------------------------------------------------------------

def configure_sun_properties(light_data):
    """Ensure Sharp Lit Colour and Sharp Shadow Colour exist on a SUN light."""
    for prop in SUN_COLOR_PROPS:
        if prop not in light_data:
            light_data[prop] = (1.0, 1.0, 1.0)
        try:
            light_data.id_properties_ui(prop).update(
                subtype='COLOR', min=0.0, max=1.0, default=(1.0, 1.0, 1.0)
            )
        except Exception:
            pass


def configure_point_properties(light_data):
    """Ensure NPR PointLight custom properties exist on a POINT light data-block."""
    if 'PointLight' not in light_data:
        light_data['PointLight'] = True
    try:
        light_data.id_properties_ui('PointLight').update(
            default=True,
            description='Enable point diffuse lighting (uncheck for RimLight-only mode)',
        )
    except Exception:
        pass

    if 'RimLight' not in light_data:
        light_data['RimLight'] = True
    try:
        light_data.id_properties_ui('RimLight').update(
            default=True,
            description='Enable directional RimLight from this light',
        )
    except Exception:
        pass

    if 'AnimePointLight_RimColor' not in light_data:
        light_data['AnimePointLight_RimColor'] = (1.0, 1.0, 1.0)
    try:
        light_data.id_properties_ui('AnimePointLight_RimColor').update(
            subtype='COLOR', min=0.0, max=1.0, default=(1.0, 1.0, 1.0)
        )
    except Exception:
        pass

    if 'AnimePointLight_RimBrightness' not in light_data:
        light_data['AnimePointLight_RimBrightness'] = 1.0
    try:
        light_data.id_properties_ui('AnimePointLight_RimBrightness').update(
            min=0.0, max=100.0, default=1.0
        )
    except Exception:
        pass

    if 'Rim Size' not in light_data:
        light_data['Rim Size'] = 0.28
    try:
        light_data.id_properties_ui('Rim Size').update(
            min=0.01, max=0.95, default=0.28,
            description='RimLight edge thickness',
        )
    except Exception:
        pass

    if 'Rim Focus' not in light_data:
        light_data['Rim Focus'] = 0.35
    try:
        light_data.id_properties_ui('Rim Focus').update(
            min=0.0, max=0.95, default=0.35,
            description='Directional cutoff to keep RimLight on one side and avoid overshoot',
        )
    except Exception:
        pass

    if 'Range' not in light_data:
        light_data['Range'] = 0.0
    try:
        light_data.id_properties_ui('Range').update(
            min=0.0, max=100.0, default=0.0,
            description='Spherical light cutoff range in meters (0 = unlimited normal falloff)',
        )
    except Exception:
        pass

    if 'Fade Size' not in light_data:
        light_data['Fade Size'] = 0.5
    try:
        light_data.id_properties_ui('Fade Size').update(
            min=0.0, max=1.0, default=0.5,
            description='Falloff softness inside Range',
        )
    except Exception:
        pass


def _character_head_top_location(owner):
    """Return a world-space position slightly above the character's head."""
    if owner is None:
        return (0.0, 0.0, 2.0)
    from mathutils import Vector
    from setup_wizard.utilites.new_lights import character_objects, is_color_wheel

    xs, ys, zs = [], [], []
    for obj in character_objects(owner):
        if obj.type != 'MESH' or is_color_wheel(obj) or not obj.bound_box:
            continue
        mw = obj.matrix_world
        for corner in obj.bound_box:
            w = mw @ Vector(corner)
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    if zs:
        cx = (min(xs) + max(xs)) * 0.5
        cy = (min(ys) + max(ys)) * 0.5
        return (cx, cy, max(zs) + 0.35)
    loc = owner.matrix_world.translation
    return (loc.x, loc.y, loc.z + 2.0)


def is_npr_sun(obj):
    if obj is None or obj.type != 'LIGHT' or not obj.data or obj.data.type != 'SUN':
        return False
    return (
        obj.name == 'NPR_Sun'
        or obj.name.startswith('NPR_Sun.')
        or bool(obj.get('is_npr_sun'))
    )


def is_npr_point(obj):
    if obj is None or obj.type != 'LIGHT' or not obj.data or obj.data.type != 'POINT':
        return False
    return (
        obj.name == 'NPR_PointLight'
        or obj.name.startswith('NPR_PointLight.')
        or bool(obj.get('is_npr_point'))
    )


def ensure_npr_scene_lights(context=None, owner=None):
    """Ensure dedicated NPR_Sun and NPR_PointLight objects exist in the scene,
    even if generic Sun or Point lights were already present beforehand."""
    scene = getattr(context, 'scene', None) if context else bpy.context.scene
    if scene is None:
        return None, None

    npr_suns = [o for o in scene.objects if is_npr_sun(o)]
    npr_points = [o for o in scene.objects if is_npr_point(o)]

    if npr_suns:
        sun_obj = npr_suns[0]
        for s in npr_suns:
            configure_sun_properties(s.data)
            s['is_npr_sun'] = True
    else:
        sun_data = bpy.data.lights.new(name='NPR_Sun', type='SUN')
        sun_data.energy = 1.0
        sun_data.color = (1.0, 1.0, 1.0)
        configure_sun_properties(sun_data)
        sun_obj = bpy.data.objects.new(name='NPR_Sun', object_data=sun_data)
        sun_obj['is_npr_sun'] = True
        sun_obj.location = _character_head_top_location(owner)
        sun_obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
        scene.collection.objects.link(sun_obj)

    if npr_points:
        pt_obj = npr_points[0]
        for p in npr_points:
            configure_point_properties(p.data)
            p['is_npr_point'] = True
    else:
        pt_data = bpy.data.lights.new(name='NPR_PointLight', type='POINT')
        pt_data.energy = 10.0
        pt_data.color = (1.0, 1.0, 1.0)
        configure_point_properties(pt_data)
        pt_obj = bpy.data.objects.new(name='NPR_PointLight', object_data=pt_data)
        pt_obj['is_npr_point'] = True
        sx, sy, sz = sun_obj.location
        pt_obj.location = (sx - 1.2, sy - 0.4, max(sz - 0.6, 0.8))
        scene.collection.objects.link(pt_obj)

    return sun_obj, pt_obj


# ---------------------------------------------------------------------------
# Hide / restore legacy Lighting Panel collections
# ---------------------------------------------------------------------------

def _iter_layer_collections(lc):
    yield lc
    for child in lc.children:
        yield from _iter_layer_collections(child)


def _collection_has_scene_lights(coll):
    for obj in coll.all_objects:
        if obj.type == 'LIGHT':
            return True
    return False


def set_lighting_collections_hidden(owner, hidden, context=None):
    """Hide legacy Lighting Panel bone/scene collections in NPR mode and restore otherwise."""
    view_layer = getattr(context, 'view_layer', None) if context else getattr(bpy.context, 'view_layer', None)

    if hidden:
        hidden_bcolls = []
        if owner is not None and owner.type == 'ARMATURE' and hasattr(owner.data, 'collections'):
            for bcoll in owner.data.collections:
                if bcoll.name.strip().lower() in LIGHTING_COLLECTION_NAMES and bcoll.is_visible:
                    bcoll.is_visible = False
                    hidden_bcolls.append(bcoll.name)
        if hidden_bcolls:
            existing = set(json.loads(owner.get(HIDDEN_BCOLLS_PROP, '[]')))
            owner[HIDDEN_BCOLLS_PROP] = json.dumps(sorted(existing | set(hidden_bcolls)))

        hidden_scolls = []
        if view_layer is not None:
            for lc in _iter_layer_collections(view_layer.layer_collection):
                if lc == view_layer.layer_collection:
                    continue
                if lc.name.strip().lower() in LIGHTING_COLLECTION_NAMES:
                    if _collection_has_scene_lights(lc.collection):
                        continue
                    if not lc.hide_viewport:
                        lc.hide_viewport = True
                        hidden_scolls.append(lc.name)
        if hidden_scolls and owner is not None:
            existing = set(json.loads(owner.get(HIDDEN_SCOLLS_PROP, '[]')))
            owner[HIDDEN_SCOLLS_PROP] = json.dumps(sorted(existing | set(hidden_scolls)))
    else:
        if owner is not None and HIDDEN_BCOLLS_PROP in owner:
            try:
                names = json.loads(owner[HIDDEN_BCOLLS_PROP])
            except (TypeError, ValueError):
                names = []
            if owner.type == 'ARMATURE' and hasattr(owner.data, 'collections'):
                for name in names:
                    bcoll = owner.data.collections.get(name)
                    if bcoll:
                        bcoll.is_visible = True
            del owner[HIDDEN_BCOLLS_PROP]

        if owner is not None and HIDDEN_SCOLLS_PROP in owner:
            try:
                names = set(json.loads(owner[HIDDEN_SCOLLS_PROP]))
            except (TypeError, ValueError):
                names = set()
            if view_layer is not None and names:
                for lc in _iter_layer_collections(view_layer.layer_collection):
                    if lc.name in names:
                        lc.hide_viewport = False
            del owner[HIDDEN_SCOLLS_PROP]


# ---------------------------------------------------------------------------
# NPR Sun Properties node group loader
# ---------------------------------------------------------------------------

def sun_properties_group():
    """Return the shared 'NPR Sun Properties' node group, loading from NewLights.blend."""
    ng = bpy.data.node_groups.get('NPR Sun Properties')
    if ng is not None:
        return ng
    path = Path(__file__).with_name('NewLights.blend')
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        if 'NPR Sun Properties' in source.node_groups:
            target.node_groups = ['NPR Sun Properties']
    if target.node_groups:
        return target.node_groups[0]
    return None


# ---------------------------------------------------------------------------
# Shader inspection & recursive NPR cloning engine
# ---------------------------------------------------------------------------

def _is_light_dir_attr(node):
    return (
        node.bl_idname == 'ShaderNodeAttribute'
        and node.attribute_type == 'GEOMETRY'
        and node.attribute_name in LIGHT_DIR_ATTRS
    )


def _tree_has_light_drivers(tree):
    if not tree.animation_data or not tree.animation_data.drivers:
        return False
    for fcurve in tree.animation_data.drivers:
        if not fcurve.driver:
            continue
        for var in fcurve.driver.variables:
            for tgt in var.targets:
                tid = getattr(tgt, 'id', None)
                tname = tid.name.lower() if tid else ''
                dpath = (getattr(tgt, 'data_path', '') or '').lower()
                if 'light' in tname or 'sun' in tname or 'light' in dpath:
                    return True
    return False


def _tree_depends_on_light(tree, memo=None):
    if memo is None:
        memo = {}
    if tree in memo:
        return memo[tree]
    memo[tree] = False
    if _tree_has_light_drivers(tree):
        memo[tree] = True
        return True
    for node in tree.nodes:
        if _is_light_dir_attr(node):
            memo[tree] = True
            return True
        if node.type == 'GROUP' and node.node_tree:
            if _tree_depends_on_light(node.node_tree, memo):
                memo[tree] = True
                return True
    return False


def _tree_has_shader_to_rgb(tree, memo=None):
    if memo is None:
        memo = {}
    if tree in memo:
        return memo[tree]
    memo[tree] = False
    for node in tree.nodes:
        if node.bl_idname == 'ShaderNodeShaderToRGB':
            memo[tree] = True
            return True
        if node.type == 'GROUP' and node.node_tree:
            if _tree_has_shader_to_rgb(node.node_tree, memo):
                memo[tree] = True
                return True
    return False


def _is_lighting_palette_tree(tree):
    """Detect Global Material Properties / Lighting Main / Color Palette sub-groups."""
    low = tree.name.lower()
    return any(k in low for k in (
        'global material properties',
        'lighting main',
        'genshin lighting',
        'apply light modifications',
        'color palette',
        'fresnel',
        'depth-based rim',
        'zzzlightpanelattr',
    ))


def _inject_sun_properties(tree, sun_props_ng):
    """Multiply/offset lighting sockets inside a cloned NPR tree with NPR Sun Properties."""
    if sun_props_ng is None:
        return

    sp_node = None

    def get_sp_node():
        nonlocal sp_node
        if sp_node is None:
            sp_node = tree.nodes.new('ShaderNodeGroup')
            sp_node.node_tree = sun_props_ng
            sp_node.name = 'NPR Sun Properties'
            sp_node.location = (-900, 500)
        return sp_node

    def splice_output(from_socket, prop_name, op):
        links_to_rewire = list(from_socket.links)
        if not links_to_rewire:
            return
        sp = get_sp_node()
        sp_out = sp.outputs.get(prop_name)
        if sp_out is None:
            return

        if op == 'MUL_RGB':
            mod = tree.nodes.new('ShaderNodeMix')
            mod.data_type = 'RGBA'
            mod.blend_type = 'MULTIPLY'
            mod.clamp_factor = True
            mod.clamp_result = False
            mod.inputs[0].default_value = 1.0
            mod.location = (from_socket.node.location.x + 180, from_socket.node.location.y)
            tree.links.new(from_socket, mod.inputs[6])
            tree.links.new(sp_out, mod.inputs[7])
            out_sock = mod.outputs[2]
        elif op == 'MUL_FLOAT':
            mod = tree.nodes.new('ShaderNodeMath')
            mod.operation = 'MULTIPLY'
            mod.location = (from_socket.node.location.x + 180, from_socket.node.location.y)
            tree.links.new(from_socket, mod.inputs[0])
            tree.links.new(sp_out, mod.inputs[1])
            out_sock = mod.outputs[0]
        elif op == 'ADD_FLOAT':
            mod = tree.nodes.new('ShaderNodeMath')
            mod.operation = 'ADD'
            mod.location = (from_socket.node.location.x + 180, from_socket.node.location.y)
            tree.links.new(from_socket, mod.inputs[0])
            tree.links.new(sp_out, mod.inputs[1])
            out_sock = mod.outputs[0]
        elif op == 'MAX_FLOAT':
            mod = tree.nodes.new('ShaderNodeMath')
            mod.operation = 'MAXIMUM'
            mod.location = (from_socket.node.location.x + 180, from_socket.node.location.y)
            tree.links.new(from_socket, mod.inputs[0])
            tree.links.new(sp_out, mod.inputs[1])
            out_sock = mod.outputs[0]
        else:
            return

        for link in links_to_rewire:
            to_sock = link.to_socket
            tree.links.remove(link)
            tree.links.new(out_sock, to_sock)

    # 1. Splice on Group Input outputs matching lighting property names
    for node in list(tree.nodes):
        if node.bl_idname == 'NodeGroupInput':
            for out_sock in node.outputs:
                if not out_sock.is_linked:
                    continue
                prop_name, op = _match_sun_prop_rule(out_sock.name, out_sock.type)
                if prop_name:
                    splice_output(out_sock, prop_name, op)
        # 2. Splice on outputs of Global Material Properties / Lighting palette sub-groups
        elif node.type == 'GROUP' and node.node_tree and _is_lighting_palette_tree(node.node_tree):
            for out_sock in node.outputs:
                if not out_sock.is_linked:
                    continue
                prop_name, op = _match_sun_prop_rule(out_sock.name, out_sock.type)
                if prop_name:
                    splice_output(out_sock, prop_name, op)


def _replace_light_drivers_with_eval(tree):
    """For driver-based shaders (e.g. HNA), replace light-driven vectors with Light Evaluation."""
    if not tree.animation_data or not tree.animation_data.drivers:
        return
    driven_nodes = set()
    to_remove = []
    for fcurve in list(tree.animation_data.drivers):
        if not fcurve.driver:
            continue
        is_light = False
        for var in fcurve.driver.variables:
            for tgt in var.targets:
                tid = getattr(tgt, 'id', None)
                tname = tid.name.lower() if tid else ''
                dpath = (getattr(tgt, 'data_path', '') or '').lower()
                if 'light' in tname or 'sun' in tname or 'light' in dpath:
                    is_light = True
                    break
        if is_light:
            to_remove.append(fcurve.data_path)
            # Parse node name from data_path like nodes["Combine XYZ"].inputs[0].default_value
            dp = fcurve.data_path
            if dp.startswith('nodes["'):
                end = dp.find('"]', 7)
                if end != -1:
                    n = tree.nodes.get(dp[7:end])
                    if n is not None:
                        driven_nodes.add(n)

    for dp in to_remove:
        try:
            tree.driver_remove(dp)
        except Exception:
            pass

    if not driven_nodes:
        return

    le = tree.nodes.new('ShaderNodeLightEvaluation')
    le.mode = 'DIFFUSE'
    le.location = (-600, 200)
    for n in driven_nodes:
        if n.bl_idname in {'ShaderNodeCombineXYZ', 'ShaderNodeVectorMath', 'ShaderNodeMapping'}:
            for out_s in n.outputs:
                if out_s.type == 'VECTOR':
                    for link in list(out_s.links):
                        to_s = link.to_socket
                        tree.links.remove(link)
                        tree.links.new(le.outputs['Direction'], to_s)


def _ensure_rgb_output_on_cloned_tree(tree, visited=None, passthrough_inputs=None):
    """Ensure the cloned NPR tree exposes an RGBA 'NPR Color' output socket."""
    if visited is None:
        visited = set()
    if tree in visited:
        return _find_color_output_name(tree)
    visited.add(tree)

    # Check if already has NPR Color or a direct Color output (e.g. NTE shaders)
    existing = _find_color_output_name(tree)
    if existing:
        return existing

    go = next((n for n in tree.nodes if n.bl_idname == 'NodeGroupOutput' and n.is_active_output), None)
    if go is None:
        go = next((n for n in tree.nodes if n.bl_idname == 'NodeGroupOutput'), None)
    if go is None:
        return None

    shader_in = next((s for s in go.inputs if s.type == 'SHADER' and s.is_linked), None)
    if shader_in is None:
        return None

    rgb_socket = _extract_color_from_shader_socket(
        tree, shader_in.links[0].from_socket, visited, passthrough_inputs
    )
    if rgb_socket is None:
        return None

    tree.interface.new_socket(name='NPR Color', in_out='OUTPUT', socket_type='NodeSocketColor')
    tree.links.new(rgb_socket, go.inputs['NPR Color'])
    return 'NPR Color'


def _find_color_output_name(tree):
    has_shader_out = False
    first_color_out = None
    for item in tree.interface.items_tree:
        if item.item_type == 'SOCKET' and item.in_out == 'OUTPUT':
            if item.name == 'NPR Color':
                return 'NPR Color'
            if item.socket_type == 'NodeSocketShader':
                has_shader_out = True
            elif item.socket_type == 'NodeSocketColor' and first_color_out is None:
                first_color_out = item.name
    # Only reuse an existing Color output when the group is color-only (e.g. NTE shaders),
    # never auxiliary color outputs like 'Emission Factor' on shader-outputting groups.
    if not has_shader_out and first_color_out is not None:
        return first_color_out
    return None


def _resolve_reroute(socket):
    seen = set()
    while socket is not None and socket.node.bl_idname == 'NodeReroute':
        if socket.node in seen or not socket.node.inputs[0].is_linked:
            break
        seen.add(socket.node)
        socket = socket.node.inputs[0].links[0].from_socket
    return socket


def _extract_color_from_shader_socket(tree, from_socket, visited=None, passthrough_inputs=None):
    """Trace upstream from a SHADER socket to obtain an equivalent RGB Color socket.

    If a SHADER-typed Group Input is encountered inside a utility sub-group
    (e.g. PrimoToon's 'Genshin Alpha'), a matching Color input 'NPR Input <idx>'
    is added to the cloned sub-group and recorded in `passthrough_inputs` so the
    caller can wire the upstream color into it.
    """
    from_socket = _resolve_reroute(from_socket)
    if from_socket is None:
        return None
    if from_socket.type in {'RGBA', 'VECTOR', 'VALUE'}:
        return from_socket

    node = from_socket.node
    if node.bl_idname == 'ShaderNodeShaderToRGB':
        sh_in = node.inputs.get('Shader')
        if sh_in and sh_in.is_linked:
            return _extract_color_from_shader_socket(
                tree, sh_in.links[0].from_socket, visited, passthrough_inputs
            )
        return None
    if node.bl_idname == 'NodeGroupInput' and from_socket.type == 'SHADER':
        orig_idx = list(node.outputs).index(from_socket)
        in_name = f'NPR Input {orig_idx}'
        existing = next(
            (it for it in tree.interface.items_tree
             if it.item_type == 'SOCKET' and it.in_out == 'INPUT' and it.name == in_name),
            None,
        )
        if existing is None:
            s = tree.interface.new_socket(name=in_name, in_out='INPUT', socket_type='NodeSocketColor')
            s.default_value = (1.0, 1.0, 1.0, 1.0)
        if passthrough_inputs is not None:
            passthrough_inputs[orig_idx] = in_name
        return node.outputs[in_name]

    if node.bl_idname == 'ShaderNodeEmission':
        col_in = node.inputs['Color']
        str_in = node.inputs['Strength']
        col_src = col_in.links[0].from_socket if col_in.is_linked else None
        if col_src is None:
            rgb = tree.nodes.new('ShaderNodeRGB')
            rgb.outputs[0].default_value = tuple(col_in.default_value)
            col_src = rgb.outputs[0]
        if str_in.is_linked or abs(str_in.default_value - 1.0) > 1e-4:
            scale = tree.nodes.new('ShaderNodeVectorMath')
            scale.operation = 'SCALE'
            scale.location = (node.location.x + 160, node.location.y - 120)
            tree.links.new(col_src, scale.inputs[0])
            if str_in.is_linked:
                tree.links.new(str_in.links[0].from_socket, scale.inputs[3])
            else:
                scale.inputs[3].default_value = str_in.default_value
            return scale.outputs['Vector']
        return col_src

    if node.bl_idname == 'ShaderNodeBsdfPrincipled':
        bc = node.inputs.get('Base Color')
        if bc and bc.is_linked:
            return bc.links[0].from_socket
        if bc:
            rgb = tree.nodes.new('ShaderNodeRGB')
            rgb.outputs[0].default_value = tuple(bc.default_value)
            return rgb.outputs[0]

    if node.bl_idname == 'ShaderNodeBsdfDiffuse':
        c = node.inputs.get('Color')
        if c and c.is_linked:
            return c.links[0].from_socket

    if node.bl_idname == 'ShaderNodeMixShader':
        s1 = _resolve_reroute(node.inputs[1].links[0].from_socket) if node.inputs[1].is_linked else None
        s2 = _resolve_reroute(node.inputs[2].links[0].from_socket) if node.inputs[2].is_linked else None
        is_t1 = s1 is not None and s1.node.bl_idname == 'ShaderNodeBsdfTransparent'
        is_t2 = s2 is not None and s2.node.bl_idname == 'ShaderNodeBsdfTransparent'
        if is_t1 and s2 is not None:
            return _extract_color_from_shader_socket(tree, s2, visited, passthrough_inputs)
        if is_t2 and s1 is not None:
            return _extract_color_from_shader_socket(tree, s1, visited, passthrough_inputs)
        c1 = _extract_color_from_shader_socket(tree, s1, visited, passthrough_inputs) if s1 else None
        c2 = _extract_color_from_shader_socket(tree, s2, visited, passthrough_inputs) if s2 else None
        if c1 and c2:
            mix = tree.nodes.new('ShaderNodeMix')
            mix.data_type = 'RGBA'
            mix.blend_type = 'MIX'
            mix.clamp_factor = True
            mix.location = (node.location.x + 180, node.location.y - 120)
            fac = node.inputs[0]
            if fac.is_linked:
                tree.links.new(fac.links[0].from_socket, mix.inputs[0])
            else:
                mix.inputs[0].default_value = fac.default_value
            tree.links.new(c1, mix.inputs[6])
            tree.links.new(c2, mix.inputs[7])
            return mix.outputs[2]
        return c1 or c2

    if node.bl_idname == 'ShaderNodeAddShader':
        s1 = _resolve_reroute(node.inputs[0].links[0].from_socket) if node.inputs[0].is_linked else None
        s2 = _resolve_reroute(node.inputs[1].links[0].from_socket) if node.inputs[1].is_linked else None
        c1 = _extract_color_from_shader_socket(tree, s1, visited, passthrough_inputs) if s1 else None
        c2 = _extract_color_from_shader_socket(tree, s2, visited, passthrough_inputs) if s2 else None
        if c1 and c2:
            add = tree.nodes.new('ShaderNodeMix')
            add.data_type = 'RGBA'
            add.blend_type = 'ADD'
            add.clamp_factor = True
            add.clamp_result = False
            add.inputs[0].default_value = 1.0
            add.location = (node.location.x + 180, node.location.y - 120)
            tree.links.new(c1, add.inputs[6])
            tree.links.new(c2, add.inputs[7])
            return add.outputs[2]
        return c1 or c2

    if node.type == 'GROUP' and node.node_tree:
        sub_tree = node.node_tree
        # Clone non-NPR utility sub-groups before adding NPR Color / NPR Input sockets
        if not sub_tree.get(NPR_TREE_TAG):
            npr_name = f'{sub_tree.name} NPR'
            existing = bpy.data.node_groups.get(npr_name)
            if existing is not None and existing.get(NPR_TREE_TAG) == sub_tree.name:
                sub_npr = existing
            else:
                sub_npr = sub_tree.copy()
                sub_npr.name = npr_name
                sub_npr[NPR_TREE_TAG] = sub_tree.name
            saved = {
                i: (tuple(s.default_value) if hasattr(s.default_value, '__len__') else s.default_value)
                for i, s in enumerate(node.inputs)
                if not s.is_linked and hasattr(s, 'default_value')
            }
            node.node_tree = sub_npr
            for i, s in enumerate(node.inputs):
                if not s.is_linked and i in saved:
                    try:
                        s.default_value = saved[i]
                    except Exception:
                        pass
            sub_tree = sub_npr

        sub_passthrough = {}
        col_name = _ensure_rgb_output_on_cloned_tree(sub_tree, visited, sub_passthrough)
        # Wire any passthrough NPR Input sockets from the caller's upstream color
        for item in sub_tree.interface.items_tree:
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.name.startswith('NPR Input '):
                try:
                    orig_idx = int(item.name.split()[-1])
                except ValueError:
                    continue
                if orig_idx < len(node.inputs) and node.inputs[orig_idx].is_linked:
                    up_col = _extract_color_from_shader_socket(
                        tree, node.inputs[orig_idx].links[0].from_socket, visited, passthrough_inputs
                    )
                    dst_in = node.inputs.get(item.name)
                    if up_col is not None and dst_in is not None:
                        tree.links.new(up_col, dst_in)
        if col_name and col_name in node.outputs:
            return node.outputs[col_name]

    return None


def _vector_rotate_sign_for_euler_light(vr_node):
    """Determine whether a VectorRotate(Rotation=lightDir) outputs +L or -L.

    In Blender 5.3, LightEvaluation.Direction points surface-to-light (+L), so
    dot(Normal, +Direction) > 0 on the side facing the Sun.
    In HSR/HI3/WuWa/PGR/ZZZ/NTE:
    - Dot Creation computes VectorRotate(P - (P + (0,0,1)), lightDir) -> +Direction
    - Face Factor  computes VectorRotate(P - (P - (0,0,1)), lightDir) -> -Direction
    """
    vi = vr_node.inputs.get('Vector')
    if vi is None:
        return 1.0
    if vi.is_linked:
        src = _resolve_reroute(vi.links[0].from_socket).node
        if src.bl_idname == 'ShaderNodeVectorMath' and src.operation == 'SUBTRACT':
            in1 = src.inputs[1]
            if in1.is_linked:
                src1 = _resolve_reroute(in1.links[0].from_socket).node
                if src1.bl_idname == 'ShaderNodeVectorMath':
                    if src1.operation == 'SUBTRACT':
                        # P - (P - (0,0,1)) = (0,0,+1) -> opposite of Dot Creation
                        return -1.0
                    if src1.operation == 'ADD':
                        # P - (P + (0,0,1)) = (0,0,-1) -> same as Dot Creation (+L)
                        return 1.0
    else:
        v = vi.default_value
        if v[2] > 0.5:
            return -1.0
    return 1.0


def clone_tree_for_npr(orig_tree, sun_props_ng=None, cache=None):
    """Clone a shader NodeTree recursively, replacing lightDir with Light Evaluation."""
    if cache is None:
        cache = {}
    if orig_tree in cache:
        return cache[orig_tree]

    npr_name = f'{orig_tree.name} NPR'
    existing = bpy.data.node_groups.get(npr_name)
    if existing is not None and existing.get(NPR_TREE_TAG) == orig_tree.name:
        cache[orig_tree] = existing
        return existing

    cloned = orig_tree.copy()
    cloned.name = npr_name
    cloned[NPR_TREE_TAG] = orig_tree.name
    cache[orig_tree] = cloned

    # Replace geometry lightDir attributes with Light Evaluation.Direction
    le_node = None
    neg_le_node = None

    def get_le(sign=1.0):
        nonlocal le_node, neg_le_node
        if le_node is None:
            le_node = cloned.nodes.new('ShaderNodeLightEvaluation')
            le_node.mode = 'DIFFUSE'
            le_node.location = (-700, 200)
        if sign >= 0.0:
            return le_node.outputs['Direction']
        if neg_le_node is None:
            neg_le_node = cloned.nodes.new('ShaderNodeVectorMath')
            neg_le_node.operation = 'SCALE'
            neg_le_node.inputs[3].default_value = -1.0
            neg_le_node.location = (-500, 200)
            cloned.links.new(le_node.outputs['Direction'], neg_le_node.inputs[0])
        return neg_le_node.outputs['Vector']

    for node in list(cloned.nodes):
        if _is_light_dir_attr(node):
            keep_attr = False
            for out_name in ('Vector', 'Color'):
                out_s = node.outputs.get(out_name)
                if not out_s:
                    continue
                for link in list(out_s.links):
                    to_s = link.to_socket
                    to_n = link.to_node
                    # Case A: PrimoToon v4 packed spherical lightDir -> SeparateXYZ -> Uncompress
                    # X = lightDir (replace Uncompress output with LightEvaluation.Direction)
                    # Y = headForward, Z = headUp (MUST keep ATTR('lightDir') intact!)
                    if to_n.bl_idname == 'ShaderNodeSeparateXYZ':
                        uses_uncompress = any(
                            l2.to_node.type == 'GROUP'
                            and l2.to_node.node_tree
                            and 'uncompress' in l2.to_node.node_tree.name.lower()
                            for sep_out in to_n.outputs
                            for l2 in sep_out.links
                        )
                        if uses_uncompress:
                            x_out = to_n.outputs.get('X')
                            if x_out and x_out.is_linked:
                                for l2 in list(x_out.links):
                                    uc_node = l2.to_node
                                    if (
                                        uc_node.type == 'GROUP'
                                        and uc_node.node_tree
                                        and 'uncompress' in uc_node.node_tree.name.lower()
                                    ):
                                        dir_sock = get_le(1.0)
                                        for uc_out in uc_node.outputs:
                                            for uc_l in list(uc_out.links):
                                                uc_dst = uc_l.to_socket
                                                cloned.links.remove(uc_l)
                                                cloned.links.new(dir_sock, uc_dst)
                                        cloned.links.remove(l2)
                            # Keep ATTR('lightDir') if Y (headForward) or Z (headUp) is used
                            if any(to_n.outputs[ch].is_linked for ch in ('Y', 'Z')):
                                keep_attr = True
                            else:
                                cloned.links.remove(link)
                            continue
                    # Case B: Euler-rotation lightDir feeding VectorRotate.Rotation (HSR/HI3/WuWa/PGR/ZZZ/NTE)
                    if (
                        to_n.bl_idname == 'ShaderNodeVectorRotate'
                        and to_n.rotation_type == 'EULER_XYZ'
                        and to_s.name == 'Rotation'
                    ):
                        sign = _vector_rotate_sign_for_euler_light(to_n)
                        dir_sock = get_le(sign)
                        cloned.links.remove(link)
                        for vr_link in list(to_n.outputs['Vector'].links):
                            vr_dst = vr_link.to_socket
                            cloned.links.remove(vr_link)
                            cloned.links.new(dir_sock, vr_dst)
                    else:
                        # Case C: Direct vector lightDir (GI v3.4, AKE, ZZZ v2)
                        dir_sock = get_le(1.0)
                        cloned.links.remove(link)
                        cloned.links.new(dir_sock, to_s)
            if not keep_attr:
                cloned.nodes.remove(node)

    # Replace driver-based light directions (e.g. HNA)
    if _tree_has_light_drivers(cloned):
        _replace_light_drivers_with_eval(cloned)

    # Recurse into child groups that depend on light direction, ShaderToRGB, or lighting palette
    light_memo = {}
    s2rgb_memo = {}
    for node in list(cloned.nodes):
        if node.type == 'GROUP' and node.node_tree and (
            _tree_depends_on_light(node.node_tree, light_memo)
            or _tree_has_shader_to_rgb(node.node_tree, s2rgb_memo)
            or (
                _is_lighting_palette_tree(node.node_tree)
                and any(s.type == 'SHADER' for s in node.outputs)
            )
        ):
            child_npr = clone_tree_for_npr(node.node_tree, sun_props_ng=sun_props_ng, cache=cache)
            # Save current input defaults by index before swapping node_tree
            saved_defaults = {}
            for idx, s in enumerate(node.inputs):
                if not s.is_linked and hasattr(s, 'default_value'):
                    val = s.default_value
                    saved_defaults[idx] = tuple(val) if hasattr(val, '__len__') else val
            node.node_tree = child_npr
            for idx, s in enumerate(node.inputs):
                if not s.is_linked and idx in saved_defaults:
                    try:
                        s.default_value = saved_defaults[idx]
                    except Exception:
                        pass
            # Wire any passthrough 'NPR Input <idx>' sockets created on child_npr
            for item in child_npr.interface.items_tree:
                if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.name.startswith('NPR Input '):
                    try:
                        orig_idx = int(item.name.split()[-1])
                    except ValueError:
                        continue
                    if orig_idx < len(node.inputs) and node.inputs[orig_idx].is_linked:
                        up_col = _extract_color_from_shader_socket(
                            cloned, node.inputs[orig_idx].links[0].from_socket
                        )
                        dst_in = node.inputs.get(item.name)
                        if up_col is not None and dst_in is not None:
                            cloned.links.new(up_col, dst_in)

    # Bypass ShaderNodeShaderToRGB inside cloned NPR trees when fed by a light-dependent group
    # or a SHADER Group Input (e.g. PGR 'See Through')
    for node in list(cloned.nodes):
        if node.bl_idname == 'ShaderNodeShaderToRGB' and node.inputs['Shader'].is_linked:
            src_s = _resolve_reroute(node.inputs['Shader'].links[0].from_socket)
            if src_s and src_s.node.type == 'GROUP' and src_s.node.node_tree and src_s.node.node_tree.get(NPR_TREE_TAG):
                col_name = _ensure_rgb_output_on_cloned_tree(src_s.node.node_tree)
                if col_name and col_name in src_s.node.outputs:
                    for out_l in list(node.outputs['Color'].links):
                        dst_s = out_l.to_socket
                        cloned.links.remove(out_l)
                        cloned.links.new(src_s.node.outputs[col_name], dst_s)
            elif src_s and src_s.node.bl_idname == 'NodeGroupInput' and src_s.type == 'SHADER':
                orig_idx = list(src_s.node.outputs).index(src_s)
                in_name = f'NPR Input {orig_idx}'
                existing_in = next(
                    (it for it in cloned.interface.items_tree
                     if it.item_type == 'SOCKET' and it.in_out == 'INPUT' and it.name == in_name),
                    None,
                )
                if existing_in is None:
                    s = cloned.interface.new_socket(name=in_name, in_out='INPUT', socket_type='NodeSocketColor')
                    s.default_value = (1.0, 1.0, 1.0, 1.0)
                for out_l in list(node.outputs['Color'].links):
                    dst_s = out_l.to_socket
                    cloned.links.remove(out_l)
                    cloned.links.new(src_s.node.outputs[in_name], dst_s)

    # Inject NPR Sun Properties multipliers/offsets into lighting inputs
    _inject_sun_properties(cloned, sun_props_ng)

    return cloned


def _find_base_color_socket(tree, source_socket, visited=None):
    """Best-effort search for the material's albedo/diffuse color socket for PointLight."""
    if visited is None:
        visited = set()
    if source_socket is None:
        return None
    node = source_socket.node
    if node in visited:
        return None
    visited.add(node)

    if node.type == 'GROUP':
        # Look for diffuse / base color / albedo / main texture inputs first
        preferred = ('base color', 'diffuse', 'albedo', 'main tex', 'basecolor', 'color', 'texture')
        for pref in preferred:
            for inp in node.inputs:
                if inp.type == 'RGBA' and inp.is_linked and pref in inp.name.lower():
                    if not any(b in inp.name.lower() for b in ('shadow', 'rim', 'light', 'fresnel', 'outline', 'emission', 'ambient')):
                        return inp.links[0].from_socket
        # Any linked RGBA image texture input
        for inp in node.inputs:
            if inp.type == 'RGBA' and inp.is_linked:
                src_n = inp.links[0].from_node
                if src_n.bl_idname == 'ShaderNodeTexImage':
                    img_name = (src_n.image.name.lower() if src_n.image else '') + ' ' + src_n.name.lower()
                    if any(k in img_name for k in ('diffuse', 'base', 'albedo', 'color', '_d', 'face', 'body', 'hair')):
                        return inp.links[0].from_socket

    if node.bl_idname in {'ShaderNodeMixShader', 'ShaderNodeAddShader', 'NodeReroute', 'ShaderNodeEmission'}:
        for inp in node.inputs:
            if inp.is_linked and inp.type in {'SHADER', 'RGBA'}:
                res = _find_base_color_socket(tree, inp.links[0].from_socket, visited)
                if res is not None:
                    return res

    # Fallback: scan material for a diffuse image texture
    for n in tree.nodes:
        if n.bl_idname == 'ShaderNodeTexImage' and n.image:
            nm = (n.image.name + ' ' + n.name).lower()
            if any(k in nm for k in ('diffuse', 'albedo', 'basecolor', 'base_color', '_d.')):
                return n.outputs['Color']
    return None


def cleanup_npr_nodes(tree):
    """Remove previously created NPR helper nodes from a material node tree."""
    for node in list(tree.nodes):
        if node.get(NPR_NODE_TAG):
            tree.nodes.remove(node)


def _wire_eye_and_expression_masks(tree, source_socket, light_node):
    """Connect shader-driven Sclera / Pupil / Expr masks on `light_node`.

    For unified face shaders like HSR's `StellarToon - Face`:
    - `Eye Factor` (FaceMap.R in 0.49..0.51) -> `Pupil Mask` (exact iris/pupil)
    - `Face Lightmap.Face Lightmap Color.X > 0.75` -> `Sclera Mask` (exact white sclera)
    - `ExpressionMap` * (`Expression Cheek/Shy Intensity`) -> `Expr Mask`
    """
    sclera_mask_in = light_node.inputs.get('Sclera Mask')
    pupil_mask_in = light_node.inputs.get('Pupil Mask')
    eye_mask_in = light_node.inputs.get('Eye Mask')
    expr_mask_in = light_node.inputs.get('Expr Mask')
    expr_col_in = light_node.inputs.get('Expr Color')
    if not any((sclera_mask_in, pupil_mask_in, eye_mask_in, expr_mask_in)):
        return

    # Find the main face shader group node (preferring the direct source node)
    candidates = []
    if source_socket is not None:
        src = _resolve_reroute(source_socket).node
        if src.type == 'GROUP' and src.node_tree and not src.get(NPR_NODE_TAG):
            candidates.append(src)
    for n in tree.nodes:
        if n.type == 'GROUP' and n.node_tree and not n.get(NPR_NODE_TAG) and n not in candidates:
            candidates.append(n)

    # 1. Pupil Mask: HSR `StellarToon - Face` outputs `Eye Factor` (exact iris/pupil)
    if pupil_mask_in is not None and not pupil_mask_in.is_linked:
        for grp_node in candidates:
            eye_out = grp_node.outputs.get('Eye Factor')
            if eye_out is not None:
                tree.links.new(eye_out, pupil_mask_in)
                break

    # 2. Sclera Mask: HSR `Face Lightmap` (FaceMap.R > 0.75 is the white sclera behind the iris)
    if sclera_mask_in is not None and not sclera_mask_in.is_linked:
        for grp_node in candidates:
            flm_out = grp_node.outputs.get('Face Lightmap Color')
            if flm_out is not None:
                sep = tree.nodes.new('ShaderNodeSeparateXYZ')
                sep[NPR_NODE_TAG] = True
                sep.location = (light_node.location.x - 420, light_node.location.y - 120)
                tree.links.new(flm_out, sep.inputs['Vector'])

                gt = tree.nodes.new('ShaderNodeMath')
                gt.operation = 'GREATER_THAN'
                gt.inputs[1].default_value = 0.75
                gt[NPR_NODE_TAG] = True
                gt.location = (light_node.location.x - 220, light_node.location.y - 120)
                tree.links.new(sep.outputs['X'], gt.inputs[0])
                tree.links.new(gt.outputs['Value'], sclera_mask_in)
                break

    if expr_mask_in is not None and not expr_mask_in.is_linked:
        for grp_node in candidates:
            expr_map_in = grp_node.inputs.get('Expression Map Color')
            cheek_in = grp_node.inputs.get('Expression Cheek Intensity')
            shy_in = grp_node.inputs.get('Expression Shy Intensity')
            if expr_map_in is None or not expr_map_in.is_linked or (cheek_in is None and shy_in is None):
                continue

            comb = tree.nodes.new('ShaderNodeCombineXYZ')
            comb[NPR_NODE_TAG] = True
            comb.location = (light_node.location.x - 520, light_node.location.y - 260)
            if cheek_in is not None:
                if cheek_in.is_linked:
                    tree.links.new(cheek_in.links[0].from_socket, comb.inputs['X'])
                else:
                    comb.inputs['X'].default_value = float(cheek_in.default_value)
            if shy_in is not None:
                if shy_in.is_linked:
                    tree.links.new(shy_in.links[0].from_socket, comb.inputs['Y'])
                else:
                    comb.inputs['Y'].default_value = float(shy_in.default_value)
            comb.inputs['Z'].default_value = 0.0

            dot = tree.nodes.new('ShaderNodeVectorMath')
            dot.operation = 'DOT_PRODUCT'
            dot[NPR_NODE_TAG] = True
            dot.location = (light_node.location.x - 340, light_node.location.y - 260)
            tree.links.new(expr_map_in.links[0].from_socket, dot.inputs[0])
            tree.links.new(comb.outputs['Vector'], dot.inputs[1])

            clamp = tree.nodes.new('ShaderNodeClamp')
            clamp[NPR_NODE_TAG] = True
            clamp.inputs['Min'].default_value = 0.0
            clamp.inputs['Max'].default_value = 1.0
            clamp.location = (light_node.location.x - 180, light_node.location.y - 260)
            tree.links.new(dot.outputs['Value'], clamp.inputs['Value'])
            tree.links.new(clamp.outputs['Result'], expr_mask_in)

            if expr_col_in is not None:
                cheek_col_in = grp_node.inputs.get('Expression Cheek Color')
                if cheek_col_in is not None:
                    if cheek_col_in.is_linked:
                        tree.links.new(cheek_col_in.links[0].from_socket, expr_col_in)
                    else:
                        expr_col_in.default_value = tuple(cheek_col_in.default_value)
            break


def wire_npr_inputs(material, tree, source_socket, light_node, clone_cache=None):
    """Wire 'NPR Color', 'Base Color', and Eye/Expression masks on a 'New Light Type' group node."""
    npr_in = light_node.inputs.get('NPR Color')
    base_in = light_node.inputs.get('Base Color')
    if npr_in is None:
        return False

    sun_props_ng = sun_properties_group()
    if clone_cache is None:
        clone_cache = {}

    npr_color_socket = _build_npr_color_for_socket(tree, source_socket, sun_props_ng, clone_cache)
    if npr_color_socket is not None:
        tree.links.new(npr_color_socket, npr_in)

    if base_in is not None:
        base_sock = _find_base_color_socket(tree, source_socket)
        if base_sock is not None:
            tree.links.new(base_sock, base_in)
        elif npr_color_socket is not None:
            tree.links.new(npr_color_socket, base_in)

    _wire_eye_and_expression_masks(tree, source_socket, light_node)

    return npr_color_socket is not None


def _node_has_upstream_light(node, visited=None):
    """Return True if `node` or any upstream node feeding it depends on light direction."""
    if visited is None:
        visited = set()
    if node in visited:
        return False
    visited.add(node)
    if node.type == 'GROUP' and node.node_tree and _tree_depends_on_light(node.node_tree):
        return True
    for inp in node.inputs:
        if inp.is_linked:
            if _node_has_upstream_light(inp.links[0].from_node, visited):
                return True
    return False


def _clone_material_node_for_npr(tree, orig_node, sun_props_ng, clone_cache, node_map):
    """Clone a material-level node (and its upstream light-dependent chain) for NPR."""
    if orig_node in node_map:
        return node_map[orig_node]

    if orig_node.type == 'GROUP' and orig_node.node_tree:
        needs_clone = _tree_depends_on_light(orig_node.node_tree) or _is_lighting_palette_tree(orig_node.node_tree)
        has_upstream = any(
            inp.is_linked and _node_has_upstream_light(inp.links[0].from_node)
            for inp in orig_node.inputs
        )
        if not needs_clone and not has_upstream:
            return orig_node

        npr_tree = clone_tree_for_npr(orig_node.node_tree, sun_props_ng=sun_props_ng, cache=clone_cache)
        _ensure_rgb_output_on_cloned_tree(npr_tree)

        npr_group_node = tree.nodes.new('ShaderNodeGroup')
        npr_group_node.node_tree = npr_tree
        npr_group_node.name = f'{orig_node.name} NPR'
        npr_group_node[NPR_NODE_TAG] = True
        npr_group_node.location = (orig_node.location.x, orig_node.location.y - 420)
        npr_group_node.width = orig_node.width
        node_map[orig_node] = npr_group_node

        for orig_inp, dst_inp in zip(orig_node.inputs, npr_group_node.inputs):
            if orig_inp.is_linked:
                up_sock = orig_inp.links[0].from_socket
                up_node = up_sock.node
                if _node_has_upstream_light(up_node):
                    # Bypass ShaderToRGB when connecting upstream light-dependent group's NPR Color
                    if up_node.bl_idname == 'ShaderNodeShaderToRGB' and up_node.inputs['Shader'].is_linked:
                        sh_src = _resolve_reroute(up_node.inputs['Shader'].links[0].from_socket)
                        cloned_up = _clone_material_node_for_npr(tree, sh_src.node, sun_props_ng, clone_cache, node_map)
                        col_name = _find_color_output_name(cloned_up.node_tree) if cloned_up.type == 'GROUP' and cloned_up.node_tree else None
                        if col_name and col_name in cloned_up.outputs:
                            tree.links.new(cloned_up.outputs[col_name], dst_inp)
                            continue
                    cloned_up = _clone_material_node_for_npr(tree, up_node, sun_props_ng, clone_cache, node_map)
                    out_idx = list(up_node.outputs).index(up_sock)
                    if out_idx < len(cloned_up.outputs):
                        tree.links.new(cloned_up.outputs[out_idx], dst_inp)
                        continue
                tree.links.new(up_sock, dst_inp)
            elif hasattr(orig_inp, 'default_value') and hasattr(dst_inp, 'default_value'):
                try:
                    dst_inp.default_value = orig_inp.default_value
                except Exception:
                    pass

        # Wire any passthrough 'NPR Input <idx>' sockets created on npr_tree (e.g. PGR See Through)
        for item in npr_tree.interface.items_tree:
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT' and item.name.startswith('NPR Input '):
                try:
                    orig_idx = int(item.name.split()[-1])
                except ValueError:
                    continue
                if orig_idx < len(orig_node.inputs) and orig_node.inputs[orig_idx].is_linked:
                    up_sock = orig_node.inputs[orig_idx].links[0].from_socket
                    up_col = _build_npr_color_for_socket(tree, up_sock, sun_props_ng, clone_cache, node_map)
                    dst_in = npr_group_node.inputs.get(item.name)
                    if up_col is not None and dst_in is not None:
                        tree.links.new(up_col, dst_in)
        return npr_group_node

    return orig_node


def _build_npr_color_for_socket(tree, source_socket, sun_props_ng, clone_cache, node_map=None):
    """Return an RGBA socket in `tree` producing the NPR Sun-driven color for `source_socket`."""
    if source_socket is None:
        return None
    if node_map is None:
        node_map = {}
    source_socket = _resolve_reroute(source_socket)
    src_node = source_socket.node

    # Case 1: Group node (covers GI, HSR, HNA, ZZZ, WuWa, HI3, PGR, AKE, NTE)
    if src_node.type == 'GROUP' and src_node.node_tree:
        if _node_has_upstream_light(src_node):
            npr_group_node = _clone_material_node_for_npr(tree, src_node, sun_props_ng, clone_cache, node_map)
            col_out_name = _ensure_rgb_output_on_cloned_tree(npr_group_node.node_tree)
            if col_out_name and col_out_name in npr_group_node.outputs:
                return npr_group_node.outputs[col_out_name]

        # Group doesn't depend on light direction (e.g. simple unlit/outline wrapper)
        return _extract_color_from_shader_socket(tree, source_socket)

    # Case 2: Mix Shader (e.g. alpha cutout or dual-shader mix)
    if src_node.bl_idname == 'ShaderNodeMixShader':
        s1 = _resolve_reroute(src_node.inputs[1].links[0].from_socket) if src_node.inputs[1].is_linked else None
        s2 = _resolve_reroute(src_node.inputs[2].links[0].from_socket) if src_node.inputs[2].is_linked else None
        is_t1 = s1 is not None and s1.node.bl_idname == 'ShaderNodeBsdfTransparent'
        is_t2 = s2 is not None and s2.node.bl_idname == 'ShaderNodeBsdfTransparent'
        if is_t1 and s2 is not None:
            return _build_npr_color_for_socket(tree, s2, sun_props_ng, clone_cache, node_map)
        if is_t2 and s1 is not None:
            return _build_npr_color_for_socket(tree, s1, sun_props_ng, clone_cache, node_map)
        c1 = _build_npr_color_for_socket(tree, s1, sun_props_ng, clone_cache, node_map) if s1 else None
        c2 = _build_npr_color_for_socket(tree, s2, sun_props_ng, clone_cache, node_map) if s2 else None
        if c1 and c2:
            mix = tree.nodes.new('ShaderNodeMix')
            mix.data_type = 'RGBA'
            mix.blend_type = 'MIX'
            mix.clamp_factor = True
            mix[NPR_NODE_TAG] = True
            mix.location = (src_node.location.x, src_node.location.y - 320)
            fac = src_node.inputs[0]
            if fac.is_linked:
                tree.links.new(fac.links[0].from_socket, mix.inputs[0])
            else:
                mix.inputs[0].default_value = fac.default_value
            tree.links.new(c1, mix.inputs[6])
            tree.links.new(c2, mix.inputs[7])
            return mix.outputs[2]
        return c1 or c2

    # Case 3: Emission wrapping a light-dependent Color group (e.g. NTE YH Shader)
    if src_node.bl_idname == 'ShaderNodeEmission':
        col_in = src_node.inputs['Color']
        if col_in.is_linked:
            inner_col = _build_npr_color_for_socket(
                tree, col_in.links[0].from_socket, sun_props_ng, clone_cache, node_map
            )
            if inner_col is not None:
                str_in = src_node.inputs['Strength']
                if str_in.is_linked or abs(str_in.default_value - 1.0) > 1e-4:
                    scale = tree.nodes.new('ShaderNodeVectorMath')
                    scale.operation = 'SCALE'
                    scale[NPR_NODE_TAG] = True
                    scale.location = (src_node.location.x, src_node.location.y - 320)
                    tree.links.new(inner_col, scale.inputs[0])
                    if str_in.is_linked:
                        tree.links.new(str_in.links[0].from_socket, scale.inputs[3])
                    else:
                        scale.inputs[3].default_value = str_in.default_value
                    return scale.outputs['Vector']
                return inner_col
        return _extract_color_from_shader_socket(tree, source_socket)

    # Case 4: Generic fallback (Principled / Diffuse / unknown shader)
    return _extract_color_from_shader_socket(tree, source_socket)


def _read_world_color_and_strength(scene):
    """Extract (r, g, b, strength) from the active Blender World shader."""
    world = getattr(scene, 'world', None) if scene else None
    if world is None:
        return (0.0, 0.0, 0.0), 0.0

    if getattr(world, 'use_nodes', False) and world.node_tree:
        nt = world.node_tree
        bg = None
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output), None)
        if out is None:
            out = next((n for n in nt.nodes if n.type == 'OUTPUT_WORLD'), None)
        if out and out.inputs.get('Surface') and out.inputs['Surface'].is_linked:
            src = _resolve_reroute(out.inputs['Surface'].links[0].from_socket).node
            if src.type == 'BACKGROUND':
                bg = src
        if bg is None:
            bg = next((n for n in nt.nodes if n.type == 'BACKGROUND'), None)
        if bg is not None:
            strength_in = bg.inputs.get('Strength')
            strength = float(strength_in.default_value) if strength_in is not None else 1.0
            col_in = bg.inputs.get('Color')
            if col_in is not None:
                if col_in.is_linked:
                    csrc = _resolve_reroute(col_in.links[0].from_socket).node
                    if csrc.type == 'RGB':
                        c = csrc.outputs[0].default_value
                        return (float(c[0]), float(c[1]), float(c[2])), strength
                    # Fallback for linked Environment/Sky textures
                    wc = getattr(world, 'color', (1.0, 1.0, 1.0))
                    return (float(wc[0]), float(wc[1]), float(wc[2])), strength
                c = col_in.default_value
                return (float(c[0]), float(c[1]), float(c[2])), strength

    wc = getattr(world, 'color', (0.05, 0.05, 0.05))
    return (float(wc[0]), float(wc[1]), float(wc[2])), 1.0


def _scene_has_active_sun(scene, is_render=False):
    """Return True if the scene has at least one visible, non-zero-energy SUN light."""
    if scene is None:
        return False
    for obj in scene.objects:
        if obj.type != 'LIGHT' or obj.data is None or obj.data.type != 'SUN':
            continue
        if float(getattr(obj.data, 'energy', 0.0)) <= 1e-4:
            continue
        if is_render:
            if not obj.hide_render:
                return True
        else:
            try:
                if obj.visible_get():
                    return True
            except Exception:
                if not obj.hide_viewport and not obj.hide_get():
                    return True
    return False


def sync_npr_world_light(scene=None, is_render=False):
    """Sync NPR shader's World fallback color/strength when no SUN light is active."""
    if scene is None:
        scene = getattr(bpy.context, 'scene', None)
    if scene is None:
        return

    npr_groups = [
        g for g in bpy.data.node_groups
        if g.nodes.get('NPR_WorldColor') is not None and g.nodes.get('NPR_WorldStrength') is not None
    ]
    if not npr_groups:
        return

    if _scene_has_active_sun(scene, is_render=is_render):
        target_col = None
        target_str = 0.0
    else:
        target_col, target_str = _read_world_color_and_strength(scene)

    for grp in npr_groups:
        col_node = grp.nodes.get('NPR_WorldColor')
        str_node = grp.nodes.get('NPR_WorldStrength')
        changed = False
        if target_col is not None and col_node is not None:
            cur = col_node.outputs[0].default_value
            if (abs(cur[0] - target_col[0]) > 1e-5
                    or abs(cur[1] - target_col[1]) > 1e-5
                    or abs(cur[2] - target_col[2]) > 1e-5):
                col_node.outputs[0].default_value = (target_col[0], target_col[1], target_col[2], 1.0)
                changed = True
        if str_node is not None:
            cur_s = float(str_node.outputs[0].default_value)
            if abs(cur_s - target_str) > 1e-5:
                str_node.outputs[0].default_value = float(target_str)
                changed = True
        if changed:
            grp.update_tag()


_NPR_EYE_EXPR_NODE_NAMES = (
    'NPR_ScleraTint',
    'NPR_ScleraEmission',
    'NPR_PupilTint',
    'NPR_PupilEmission',
    'NPR_ExprEmission',
)


def find_npr_eye_expr_group():
    """Return the shared NPR ShaderNodeTree containing the Sclera/Pupil/Expr nodes."""
    for grp in bpy.data.node_groups:
        if grp.bl_idname != 'ShaderNodeTree':
            continue
        if any(grp.nodes.get(name) is not None for name in _NPR_EYE_EXPR_NODE_NAMES):
            return grp
    return None


_NPR_EXPOSED_EYE_EXPR_SPECS = (
    ('Sclera Color', 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0), 'NPR_ScleraTint', 'MULTIPLY'),
    ('Sclera Glow', 'NodeSocketFloat', 0.0, 'NPR_ScleraEmission', 'ADD'),
    ('Pupil Color', 'NodeSocketColor', (1.0, 1.0, 1.0, 1.0), 'NPR_PupilTint', 'MULTIPLY'),
    ('Pupil Glow', 'NodeSocketFloat', 0.0, 'NPR_PupilEmission', 'ADD'),
    ('Expressions Glow', 'NodeSocketFloat', 0.0, 'NPR_ExprEmission', 'ADD'),
)


def _ensure_group_input_socket(tree, name, socket_type, default_value):
    if hasattr(tree, 'interface'):
        for item in tree.interface.items_tree:
            if getattr(item, 'item_type', '') == 'SOCKET' and item.in_out == 'INPUT' and item.name == name:
                return item
        sock = tree.interface.new_socket(name=name, in_out='INPUT', socket_type=socket_type)
        sock.default_value = default_value
        if socket_type == 'NodeSocketFloat':
            sock.min_value = 0.0
            sock.max_value = 5.0
        return sock
    if name in tree.inputs:
        return tree.inputs[name]
    sock = tree.inputs.new(socket_type, name)
    sock.default_value = default_value
    if socket_type == 'NodeSocketFloat':
        sock.min_value = 0.0
        sock.max_value = 5.0
    return sock


def ensure_npr_eye_expr_exposed(light_group=None):
    """Expose Sclera/Pupil/Expressions controls directly on `NPR` and `New Light Type` nodes."""
    npr_grp = None
    if light_group is not None:
        for n in light_group.nodes:
            if n.type == 'GROUP' and n.node_tree and any(
                n.node_tree.nodes.get(name) is not None for name in _NPR_EYE_EXPR_NODE_NAMES
            ):
                npr_grp = n.node_tree
                break
    if npr_grp is None:
        npr_grp = find_npr_eye_expr_group()
    if npr_grp is None:
        return
    gi_npr = next((n for n in npr_grp.nodes if n.type == 'GROUP_INPUT'), None)
    if gi_npr is None:
        return

    changed_npr = False
    for sock_name, sock_type, default_val, src_node_name, op in _NPR_EXPOSED_EYE_EXPR_SPECS:
        _ensure_group_input_socket(npr_grp, sock_name, sock_type, default_val)
        src_node = npr_grp.nodes.get(src_node_name)
        gi_out = gi_npr.outputs.get(sock_name)
        if src_node is None or gi_out is None:
            continue
        comb_name = f'NPR_Exposed_{src_node_name}'
        if npr_grp.nodes.get(comb_name) is not None:
            continue
        outgoing = [l.to_socket for l in list(src_node.outputs[0].links)]
        if not outgoing:
            continue
        if op == 'MULTIPLY':
            comb = npr_grp.nodes.new('ShaderNodeMix')
            comb.data_type = 'RGBA'
            comb.blend_type = 'MULTIPLY'
            comb.inputs['Factor'].default_value = 1.0
            comb.name = comb_name
            comb.location = (src_node.location.x + 180, src_node.location.y)
            npr_grp.links.new(src_node.outputs[0], comb.inputs['A'])
            npr_grp.links.new(gi_out, comb.inputs['B'])
            out_sock = comb.outputs['Result']
        else:
            comb = npr_grp.nodes.new('ShaderNodeMath')
            comb.operation = 'ADD'
            comb.name = comb_name
            comb.location = (src_node.location.x + 180, src_node.location.y)
            npr_grp.links.new(src_node.outputs[0], comb.inputs[0])
            npr_grp.links.new(gi_out, comb.inputs[1])
            out_sock = comb.outputs['Value']
        for dst in outgoing:
            npr_grp.links.new(out_sock, dst)
        changed_npr = True
    if changed_npr:
        npr_grp.update_tag()

    # Forward the 5 sockets through any wrapper `New Light Type` group that instances `npr_grp`
    targets = [light_group] if light_group is not None else [
        g for g in bpy.data.node_groups if g.bl_idname == 'ShaderNodeTree'
    ]
    for grp in targets:
        if grp is None or grp == npr_grp:
            continue
        npr_nodes = [n for n in grp.nodes if n.type == 'GROUP' and n.node_tree == npr_grp]
        if not npr_nodes:
            continue
        gi = next((n for n in grp.nodes if n.type == 'GROUP_INPUT'), None)
        if gi is None:
            continue
        changed_lg = False
        for sock_name, sock_type, default_val, _, _ in _NPR_EXPOSED_EYE_EXPR_SPECS:
            _ensure_group_input_socket(grp, sock_name, sock_type, default_val)
            gi_out = gi.outputs.get(sock_name)
            if gi_out is None:
                continue
            for nn in npr_nodes:
                nn_in = nn.inputs.get(sock_name)
                if nn_in is not None and not nn_in.is_linked:
                    grp.links.new(gi_out, nn_in)
                    changed_lg = True
        if changed_lg:
            grp.update_tag()

    # Keep the 5 exposed sockets visible on every `New Light Type` node in materials
    exposed_names = {spec[0] for spec in _NPR_EXPOSED_EYE_EXPR_SPECS}
    for mat in bpy.data.materials:
        nt = getattr(mat, 'node_tree', None)
        if not nt:
            continue
        for node in nt.nodes:
            if node.type == 'GROUP' and node.node_tree and any(n in node.inputs for n in exposed_names):
                for name in exposed_names:
                    inp = node.inputs.get(name)
                    if inp is not None and inp.hide:
                        inp.hide = False


def sync_npr_eye_expr_settings(scene=None):
    """Ensure NPR Sclera / Pupil / Expressions sockets are exposed directly on New Light Type."""
    ensure_npr_eye_expr_exposed()


@persistent
def _on_depsgraph_update_npr_world(scene, depsgraph=None):
    try:
        sync_npr_world_light(scene, is_render=False)
    except Exception:
        pass


@persistent
def _on_load_post_npr_world(_dummy=None):
    try:
        scene = getattr(bpy.context, 'scene', None)
        sync_npr_world_light(scene, is_render=False)
        sync_npr_eye_expr_settings(scene)
    except Exception:
        pass


@persistent
def _on_render_pre_npr_world(scene, _dummy=None):
    try:
        sync_npr_world_light(scene, is_render=True)
    except Exception:
        pass


@persistent
def _on_render_post_npr_world(scene, _dummy=None):
    try:
        sync_npr_world_light(scene, is_render=False)
    except Exception:
        pass


def register_world_sync_handlers():
    pairs = (
        (bpy.app.handlers.depsgraph_update_post, _on_depsgraph_update_npr_world),
        (bpy.app.handlers.load_post, _on_load_post_npr_world),
        (bpy.app.handlers.render_pre, _on_render_pre_npr_world),
        (bpy.app.handlers.render_post, _on_render_post_npr_world),
    )
    for handler_list, fn in pairs:
        if fn not in handler_list:
            handler_list.append(fn)


def unregister_world_sync_handlers():
    pairs = (
        (bpy.app.handlers.depsgraph_update_post, _on_depsgraph_update_npr_world),
        (bpy.app.handlers.load_post, _on_load_post_npr_world),
        (bpy.app.handlers.render_pre, _on_render_pre_npr_world),
        (bpy.app.handlers.render_post, _on_render_post_npr_world),
    )
    for handler_list, fn in pairs:
        while fn in handler_list:
            handler_list.remove(fn)
