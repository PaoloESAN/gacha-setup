"""Dark patent leather that shares an atlas with the belt and accessories."""
from . import layout
from .special_parts import PATENT_BOOTS

def apply(mat):
    if not mat or not any(name in mat.get('_original_material_name',mat.name) for name in PATENT_BOOTS):
        return False
    tree=mat.node_tree
    if not tree or tree.nodes.get("SP Boot Leather"):
        return False
    master=next((n for n in tree.nodes if n.type=='GROUP' and n.node_tree
                 and n.node_tree.get('_sp_group')=='SP Master Shader'),None)
    if not master:
        return False
    with layout.editing(tree):
        return _splice(tree,master)


def _splice(tree,master):
    inputs=master.inputs
    if not all(inputs[key].is_linked for key in ('Base Color','MRA')):
        return False
    base=inputs['Base Color'].links[0].from_socket
    mra=inputs['MRA'].links[0].from_socket
    link=tree.links.new
    def make(kind, **attrs):
        n=tree.nodes.new('ShaderNode'+kind)
        for k,v in attrs.items():
            setattr(n,k,v)
        return n
    # Rest coordinates stay attached even with the legs raised. Exclude
    # the gold hardware and the saturated blue bow on the same material.
    pos=make('Attribute',attribute_name='SP_RestMeters')
    xyz=make('SeparateXYZ')
    link(pos.outputs['Vector'],xyz.inputs[0])
    ankle=make('Math',operation='LESS_THAN')
    link(xyz.outputs['Z'],ankle.inputs[0])
    ankle.inputs[1].default_value=.205
    parts=make('SeparateColor')
    link(mra,parts.inputs[0])
    rgb=make('SeparateColor')
    link(base,rgb.inputs[0])
    blue=make('MapRange',interpolation_type='SMOOTHSTEP')
    link(rgb.outputs[2],blue.inputs[0])
    for j,value in enumerate((.072,.22,1.,0.),1):
        blue.inputs[j].default_value=value
    leather=make('Math',operation='SUBTRACT',use_clamp=True)
    link(blue.outputs[0],leather.inputs[0])
    link(parts.outputs[0],leather.inputs[1])
    mask=make('Math',operation='MULTIPLY',name='SP Boot Leather',label='Boot Leather Mask')
    link(ankle.outputs[0],mask.inputs[0])
    link(leather.outputs[0],mask.inputs[1])
    tint=make('Mix',data_type='RGBA',blend_type='MULTIPLY',label='Dark Purple Leather')
    link(mask.outputs[0],tint.inputs[0])
    link(base,tint.inputs[6])
    tint.inputs[7].default_value=(.38,.42,.68,1.)
    link(tint.outputs[2],inputs['Base Color'])
    for key,value in [('Satin',.075),('Spec Strength',.10),('Roughness Bias',-.055)]:
        if inputs[key].is_linked:
            continue
        mix=make('Mix',data_type='FLOAT',label='Boots · '+key)
        link(mask.outputs[0],mix.inputs[0])
        mix.inputs[2].default_value=inputs[key].default_value
        mix.inputs[3].default_value=value
        link(mix.outputs[0],inputs[key])
    _limit_softbox(master,mask.outputs[0])
    return True


def _limit_softbox(master, mask):
    """Keep the menu softbox from whitening the toes. Preserve other atlas users."""
    group=master.node_tree
    key="Boot Leather"
    if key not in master.inputs:
        limit_rim(group)
    master.id_data.links.new(mask,master.inputs[key])


def limit_rim(group, identifier=None):
    """Add the Boot Leather input to the clothes group. `identifier` is the one the materials already use, if any."""
    key="Boot Leather"
    with layout.editing(group):
        rim=next(n for n in group.nodes if n.type=='GROUP' and n.node_tree
                 and n.node_tree.get('_sp_group')=='SP Rim Lighting')
        targets=[link.to_socket for link in rim.outputs["Rim"].links]
        for _ in range(4000):               # Blender numbers the sockets itself
            socket=group.interface.new_socket(name=key,in_out='INPUT',socket_type='NodeSocketFloat')
            if identifier in (None,socket.identifier):
                break
            group.interface.remove(socket)
        socket.default_value=0.
        socket.min_value=0.
        socket.max_value=1.
        inp=layout.group_input(group)
        scale=group.nodes.new("ShaderNodeMath")
        scale.operation='MULTIPLY_ADD'
        scale.inputs[1].default_value=-.86
        scale.inputs[2].default_value=1.
        group.links.new(inp.outputs[key],scale.inputs[0])
        tint=group.nodes.new("ShaderNodeVectorMath")
        tint.operation='SCALE'
        group.links.new(rim.outputs['Rim'],tint.inputs[0])
        group.links.new(scale.outputs[0],tint.inputs['Scale'])
        scale.label='Softbox Limit on Boots'
        tint.label='Limited Rim Light'
        for node in (scale,tint):layout.assign(node,rim.get('sp_section') or 'Rim Light','RIM')
        for target in targets:group.links.new(tint.outputs[0],target)
