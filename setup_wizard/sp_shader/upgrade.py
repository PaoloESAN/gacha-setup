"""Give the current hair modules and node organisation to characters built with an earlier version.

`modernise` rebuilds the groups with the current modules. `organise` never touches the maths: a reference copy of the groups is generated,
its frames and labels are copied to the matching nodes, and it is then deleted.
"""
import json
from collections import defaultdict

import bpy

from . import blush, boots, build_groups, builders, control, cornea, layout, shadows, structure, surfaces
from .session import building

_PROPS = ("operation", "blend_type", "data_type", "interpolation_type", "use_clamp", "clamp", "clamp_result", "distribution",
          "attribute_name", "uv_map", "direction_type", "vector_type", "convert_from", "convert_to", "feature")


def _value(socket):
    value = getattr(socket, "default_value", None)
    if value is None or isinstance(value, str):
        return value
    try:
        return tuple(round(v, 5) for v in value)
    except TypeError:
        return round(float(value), 5)


def _local(node, linked):
    own = [node.bl_idname] + [str(getattr(node, p, "")) for p in _PROPS]
    if node.type == "GROUP":
        own.append(node.node_tree.get("_sp_group", node.node_tree.name) if node.node_tree else "")
    if node.type in {"VALUE", "RGB"}:
        own.append(node.label if node.label.startswith("SP_") else node.name)
    own += [(s.name, "linked" if s.as_pointer() in linked else _value(s)) for s in node.inputs]
    return own


def signatures(tree):
    """Describe each node by what it computes. Returns {name: (alone, with everything upstream)}."""
    sources = {l.to_socket.as_pointer(): l.from_socket for l in tree.links}
    memo = {}

    def sign(node):
        if node.name not in memo:
            alone = _local(node, sources)
            deep = list(alone)
            for socket in node.inputs:
                source = sources.get(socket.as_pointer())
                if source and source.node.type == "GROUP_INPUT":
                    deep.append(source.name)
                elif source:
                    deep.append((source.identifier, sign(source.node)[1]))
            memo[node.name] = hash(repr(alone)), hash(repr(deep))
        return memo[node.name]
    return {n.name: sign(n) for n in tree.nodes if n.type != "GROUP_INPUT"}


def _copy_tags(source, target):
    """Returns the nodes of `target` that the reference does not know."""
    ours, theirs = signatures(target), signatures(source)
    match = {}

    def pair(rule):
        pool = defaultdict(list)
        taken = set(match.values())
        for name, sign in theirs.items():
            if name not in taken:
                pool[rule(name, sign)].append(name)
        for name, sign in ours.items():
            found = pool.get(rule(name, sign))
            if name not in match and found:
                match[name] = found.pop(0)
    pair(lambda name, sign: (name, sign[1]))     # same node, same inputs
    pair(lambda name, sign: sign[1])             # renamed
    pair(lambda name, sign: (name, sign[0]))     # something was spliced upstream
    for name, model in match.items():
        node, model = target.nodes[name], source.nodes[model]
        for key in ("sp_section", "sp_block"):
            if key in model:
                node[key] = model[key]
            elif key in node:
                del node[key]
        node.label = model.label
    for key in ("sp_sections", "sp_notes", "sp_early"):
        if key in source:
            target[key] = source[key]
    return [n for n in ours if n not in match]


def _live(tree):
    output = next(n for n in tree.nodes if n.type == "GROUP_OUTPUT")
    before = defaultdict(list)
    for link in tree.links:
        before[link.to_node.name].append(link.from_node.name)
    seen, todo = set(), [output.name]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(before[name])
    return seen


def rebuild_group(ctrl, name, builder):
    """Replace one group by the current builder. Materials keep their links, values and drivers."""
    with building(ctrl) as session:
        old = session.groups.pop(name)
        before = structure._order(old)
        builder()
        new = session.groups[name]
        if structure._order(new) != before:
            bpy.data.node_groups.remove(new)
            raise RuntimeError(f"{name}: the interface changed, materials would lose their settings")
        title = old.name
        old.user_remap(new)
        bpy.data.node_groups.remove(old)
        new.name = title
        return new


def modernise(ctrl):
    """Rebuild every group of an earlier character with the current modules. Materials keep their links, values and drivers."""
    with building(ctrl) as session:
        old = dict(session.groups)
        if "SP Skin Tone" in old or "SP Master Shader" not in old:
            return False
        views = session.groups.pop("SP Hair Debug", None)        # its inputs changed; only the hair group used it
        if views:
            del views["_sp_group"]                               # no longer found by name
        build_groups()
        order = [name for name, _ in builders() if name in old and name != "SP Hair Debug"]
    boot = next((i.identifier for i in old["SP Master Shader"].interface.items_tree if i.name == "Boot Leather" and i.item_type == "SOCKET"), None)
    neck = shadows.BLEND in old

    def clothes():
        tree = surfaces.build_master()
        if boot:
            boots.limit_rim(tree, boot)
        return tree
    special = {"SP Master Shader": clothes}
    for name, builder in builders():
        if name in order and name != "SP Atmosphere":        # two groups in one builder, unchanged
            rebuild_group(ctrl, name, special.get(name, builder))
    for name, builder in (("SP Cornea", cornea.build), (blush.GROUP, lambda: blush._build(ctrl))):
        if name in old:
            rebuild_group(ctrl, name, builder)
    with building(ctrl) as session:
        if neck:
            shadows.insert_blend(session.groups)
    if blush.GROUP in old:
        blush.install(ctrl)
    with building(ctrl) as session:
        shadows.insert_chin(session.groups)
    if views and not views.users:
        bpy.data.node_groups.remove(views)
    return True


def organise(ctrl):
    """Organise every SP group and material of one character. Safe to repeat."""
    kept = set(bpy.data.node_groups), set(bpy.data.images)
    temp = bpy.data.objects.new("SP organise", None)
    control.initialize(temp, ctrl.get("_sp_character", "Generic"))
    unknown = {}
    try:
        with building(temp) as session:
            build_groups()
            cornea.install(temp)
            blush.install(temp)
            shadows.insert_blend(session.groups)
            shadows.insert_chin(session.groups)
        with building(temp) as session:
            models = dict(session.groups)
        with building(ctrl) as session:
            for name, tree in session.groups.items():
                layout.flatten(tree)
            for name, tree in session.groups.items():
                if name not in models:
                    continue
                extra = _copy_tags(models[name], tree)
                live = _live(tree)
                for node_name in extra:
                    node = tree.nodes[node_name]
                    if node_name not in live and node.type != "GROUP_INPUT":
                        layout.assign(node, "Unused · kept from an older version", "DEBUG")
                        continue
                    near = [l.from_node for l in tree.links if l.to_node == node] + [l.to_node for l in tree.links if l.from_node == node]
                    near = [n["sp_section"] for n in near if n.get("sp_section")]
                    if near:
                        node["sp_section"] = near[0]
                    unknown.setdefault(name, []).append(node_name)
                layout.arrange(tree)
    finally:
        for group in set(bpy.data.node_groups) - kept[0]:
            bpy.data.node_groups.remove(group)
        for image in set(bpy.data.images) - kept[1]:
            bpy.data.images.remove(image)
        bpy.data.objects.remove(temp)
    for mat in bpy.data.materials:
        if mat.get("_sp_control") == ctrl and mat.node_tree:
            layout.arrange(mat.node_tree)
    return unknown
