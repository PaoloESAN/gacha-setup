"""Readable node trees: functional frames, local Group Inputs and routed wires.

Everything here is cosmetic. `arrange` only adds frames, reroutes and extra Group
Inputs (the last flagged `sp_layout`, like the frames) and moves the other nodes. `flatten` removes
that dressing again, so code that edits a tree always sees the plain graph:

    with layout.editing(tree):
        ...  # add nodes, follow links

Blender walks every node of every instance of a group each time it prepares a
material, dressing included. So the dressing stays light: few reroutes, few
Group Inputs, and no custom property left on the nodes once they are in place.

Nodes are sorted into frames from two custom properties written by the builders,
then read back from the frames themselves, so moving a node to another frame is enough:
    node["sp_section"]  title of the large coloured frame
    node["sp_block"]    "Title|id" of a small helper frame, e.g. "Luminance|12"
Colours and socket panels live in structure.py.
"""
from bisect import bisect_right
from collections import defaultdict
from contextlib import contextmanager
import json

from . import structure

FLAG = "sp_layout"
COLUMN_GAP, ROW_GAP, WIRE_GAP = 60, 34, 26
FRAME_PAD, FRAME_HEAD = 34, 74
BLOCK_PAD, BLOCK_HEAD = 16, 34
NOTE_HEAD = 50


# ---------------------------------------------------------------- plain graph

def is_ui(node):
    return node.type == "REROUTE" or bool(node.get(FLAG))


def _read_frames(tree):
    """Put the frame of each node back in its properties."""
    for node in tree.nodes:
        box = node.parent
        if is_ui(node) or not box or not box.get(FLAG) or node.type in {"GROUP_INPUT", "GROUP_OUTPUT"} or "sp_section" in node:
            continue
        if box.parent:
            node["sp_block"] = f"{box.label}|{box.name}"
            box = box.parent
        node["sp_section"] = box.label


def _clean(tree):
    for node in tree.nodes:
        for key in ("sp_section", "sp_block", "sp_auto_label"):
            if key in node:
                del node[key]


def _resolve(socket):
    """Follow our own reroutes and Group Input copies back to the real socket."""
    node = socket.node
    while node.type == "REROUTE" and node.inputs[0].is_linked:
        socket = node.inputs[0].links[0].from_socket
        node = socket.node
    if node.type == "GROUP_INPUT" and node.get(FLAG):
        first = group_input(node.id_data)
        return next(s for s in first.outputs if s.identifier == socket.identifier)
    return socket


def assign(node, title, kind):
    """Put a node added outside the builders into a frame."""
    tree = node.id_data
    kinds = json.loads(tree.get("sp_sections", "{}"))
    kinds.setdefault(title, kind)
    tree["sp_sections"] = json.dumps(kinds)
    node["sp_section"] = title


def group_input(tree):
    """The original Group Input. Copies made for readability are skipped."""
    return next((n for n in tree.nodes if n.type == "GROUP_INPUT" and not n.get(FLAG)), None)


def flatten(tree):
    """Remove the dressing. Every functional node keeps its name, values and links."""
    _read_frames(tree)
    wires = []
    for link in tree.links:
        if not is_ui(link.to_node) and is_ui(link.from_node):
            source = _resolve(link.from_socket)
            if source.node.type != "REROUTE":
                wires.append((source, link.to_socket))
    for source, target in wires:
        tree.links.new(source, target)
    for node in tree.nodes:
        if node.parent and node.parent.get(FLAG):
            node.parent = None
    for node in [n for n in tree.nodes if is_ui(n)]:
        tree.nodes.remove(node)
    first = group_input(tree)
    if first:
        for socket in first.outputs:
            socket.hide = False
    structure.remove_panels(tree)


@contextmanager
def editing(tree):
    """Edit the plain graph, then restore the organised view if there was one."""
    dressed = any(is_ui(n) for n in tree.nodes)
    flatten(tree)
    try:
        yield tree
    finally:
        if dressed:
            arrange(tree)


# ---------------------------------------------------------------- node metrics

HEADER, ROW, VECTOR = 26, 24.5, 84      # measured in the node editor of Blender 5.3
_ROWS = {"MATH": 2, "VECT_MATH": 1, "MIX": 2, "MAP_RANGE": 2, "TEX_IMAGE": 7, "VALTORGB": 4.7,
         "NORMAL_MAP": 4, "UVMAP": 1, "ATTRIBUTE": 2, "TANGENT": 2, "VECT_TRANSFORM": 3, "GROUP": 1,
         "MAPPING": 1.2, "BSDF_GLOSSY": 1, "SEPARATE_COLOR": 1, "COMBINE_COLOR": 1, "TEX_VORONOI": 4,
         "VALUE": 1, "RGB": 7, "OUTPUT_MATERIAL": 1, "TEX_COORD": 2}
_WIDTH = {"GROUP": 240, "TEX_IMAGE": 240, "VALTORGB": 260, "GROUP_INPUT": 170, "GROUP_OUTPUT": 150,
          "MAPPING": 200, "UVMAP": 160, "ATTRIBUTE": 170, "MIX": 170, "MATH": 170, "VECT_MATH": 170,
          "MAP_RANGE": 170}


def _shown(sockets):
    return [s for s in sockets if s.enabled and (not s.hide or s.is_linked)]


def _measure(node):
    """Width, height and the height of each socket. Blender has no sizes in background mode."""
    if node.hide:
        ports = {s.as_pointer(): 14 for s in (*node.inputs, *node.outputs)}
        return node.width, 38 if node.type.endswith("COLOR") else 28, ports
    y, ports = HEADER, {}
    for socket in _shown(node.outputs):
        ports[socket.as_pointer()] = y + 11
        y += 22
    y += ROW * (_ROWS.get(node.type, 0) + 2 * (node.type == "MIX" and node.data_type == "RGBA"))
    if node.type == "GROUP" and node.node_tree:
        y += 25 * structure.panel_count(node.node_tree)
    for socket in _shown(node.inputs):
        ports[socket.as_pointer()] = y + 11
        vector = socket.type == "VECTOR" and not socket.is_linked and not socket.hide_value
        y += VECTOR if vector else 22
    return node.width, y, ports


# ---------------------------------------------------------------- layered layout

class Item:
    """A node, a finished frame, or one bend of a wire."""
    def __init__(self, w, h, ports, place, wire=False, order=0, pin=None):
        self.w, self.h, self.ports, self.place = w, h, ports, place
        self.wire, self.order, self.pin = wire, order, pin
        self.rank = self.x = self.y = 0


def _spread(items, wanted, gaps):
    """Closest positions to `wanted` that keep the order and the gaps (weighted least squares)."""
    offset, blocks = 0, []
    offsets = []
    for i, item in enumerate(items):
        offsets.append(offset)
        weight = 6 if item.wire else 1
        blocks.append([wanted[i] - offset, weight, 1])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            v, w, n = blocks.pop()
            a = blocks[-1]
            a[0] = (a[0] * a[1] + v * w) / (a[1] + w)
            a[1] += w
            a[2] += n
        if i < len(items) - 1:
            offset += item.h + gaps(item, items[i + 1])
    result = [v for v, _, n in blocks for _ in range(n)]
    return [v + o for v, o in zip(result, offsets)]


def _gap(a, b):
    return 4 if a.wire and b.wire else ROW_GAP


def _crossings(pairs):
    pairs.sort()
    total, seen = 0, []
    for i, (_, b) in enumerate(pairs):
        place = bisect_right(seen, b)
        total += i - place
        seen.insert(place, b)
    return total


def _layers(items, edges, gap=COLUMN_GAP, flat=False, one_row=False):
    """Rank right to left, bend long wires, order rows, then settle heights.

    edges: (source item, port, target item, port). Sets the position of every
    item. Returns, per edge, the points (key, x, y) its wire must go through,
    then the total width and height.
    """
    after, before = defaultdict(list), defaultdict(list)
    for s, _, t, _ in edges:
        after[s].append(t)
        before[t].append(s)
    todo, state = [], {}
    for root in items:          # depth first, targets before sources
        stack = [(root, iter(after[root]))]
        if root in state:
            continue
        state[root] = 1
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                todo.append(node)
                state[node] = 2
                stack.pop()
            elif child not in state:
                state[child] = 1
                stack.append((child, iter(after[child])))
            elif state[child] == 1:
                raise ValueError("cycle between frames")
    for item in todo:
        item.rank = max((t.rank + 1 for t in after[item]), default=0)
        if item.pin != "right" and any(i.pin == "right" for i in items):
            item.rank = max(item.rank, 1)
    for item in reversed(todo):          # sources first
        if getattr(item, "early", False) and before[item]:
            item.rank = min(s.rank for s in before[item]) - 1
    last = max((i.rank for i in items), default=0)
    if any(i.pin == "left" for i in items):
        if any(i.rank == last and i.pin != "left" for i in items):
            last += 1
        for item in items:
            if item.pin == "left":
                item.rank = last
    columns = [[] for _ in range(last + 1)]
    for item in items:
        columns[last - item.rank].append(item)

    # Signals used far away travel in straight lanes above everything else.
    reach = {}
    for s, sp, t, _ in edges:
        reach[s, sp] = min(reach.get((s, sp), s.rank), t.rank)
    express = {k for k, end in reach.items() if k[0].rank - end > (1 if flat else 3)}
    lanes = [[] for _ in columns]
    bends, routes, segments = {}, [], []
    for s, sp, t, tp in edges:
        chain, here = [], (s, sp)
        for rank in range(s.rank - 1, t.rank, -1):
            key = (s, sp, rank)
            if key not in bends:
                bends[key] = item = Item(10, 20, {0: 10}, None, wire=True)
                item.rank, item.order = rank, s.order
                (lanes if (s, sp) in express else columns)[last - rank].append(item)
                item.lane = (s, sp) if (s, sp) in express else None
                segments.append((*here, item, 0))
            chain.append(bends[key])
            here = (bends[key], 0)
        segments.append((*here, t, tp))
        routes.append(chain)

    for column in columns:
        column.sort(key=lambda i: i.order)
    left, right = defaultdict(list), defaultdict(list)
    for a, ap, b, bp in segments:
        if not getattr(a, "lane", None) and not getattr(b, "lane", None):
            right[a].append((ap, b, bp))
            left[b].append((bp, a, ap))

    gates = [i for i in items if i.pin and 0 in i.ports and not left[i] and not right[i]
             and any((s, sp) in express for s, sp, t, _ in edges if i in (s, t))]
    gates = [] if flat else gates
    for item in gates:
        columns[last - item.rank].remove(item)

    def port_y(item, port):
        return item.y + item.ports.get(port, 10)

    def stack():
        for column in columns:
            y = 0
            for n, item in enumerate(column):
                item.y = y
                y += item.h + (_gap(item, column[n + 1]) if n + 1 < len(column) else 0)
            for item in column:
                item.y -= y / 2

    def score():
        total = 0
        per = defaultdict(list)
        for a, ap, b, bp in segments:
            if getattr(a, "lane", None) or getattr(b, "lane", None):
                continue
            per[a.rank].append((port_y(a, ap), port_y(b, bp)))
        for pairs in per.values():
            total += _crossings(pairs)
        return total

    stack()
    best, order = score(), [list(c) for c in columns]
    for sweep in range(14):
        forward = sweep % 2 == 0
        sides = left if forward else right
        for column in (columns if forward else reversed(columns)):
            def centre(item):
                near = sides[item]
                if not near:
                    return item.y + item.h / 2
                return sum(port_y(o, op) - item.ports.get(p, 10) + item.h / 2 for p, o, op in near) / len(near)
            keys = {item: centre(item) for item in column}
            column.sort(key=lambda i: keys[i])
            y = -sum(i.h + ROW_GAP for i in column) / 2
            for item in column:
                item.y = y
                y += item.h + ROW_GAP
        stack()
        value = score()
        if value < best:
            best, order = value, [list(c) for c in columns]
    for column, saved in zip(columns, order):
        column[:] = saved
    stack()
    for sweep in range(24):
        for column in (columns if sweep % 2 == 0 else reversed(columns)):
            wanted = []
            for item in column:
                near = left[item] + right[item] if sweep > 3 else (left if sweep % 2 == 0 else right)[item]
                wanted.append(sum(port_y(o, op) - item.ports.get(p, 10) for p, o, op in near) / len(near)
                              if near else item.y)
            for item, y in zip(column, _spread(column, wanted, _gap)):
                item.y = y

    if flat:                             # frames share a top line instead of drifting down
        for column in columns:
            top = min((i.y for i in column if not i.wire), default=0)
            for item in column:
                item.y -= top
    ceiling = min((i.y for c in columns for i in c), default=0) - 30
    busy = []                            # lane -> spans already in use. Short trips stay closest to the nodes
    level = {}
    for key in sorted(express, key=lambda k: (k[0].rank - reach[k], -k[0].rank)):
        start, end = key[0].rank, reach[key]
        lane = next((n for n, spans in enumerate(busy) if all(start < b or end > a for a, b in spans)), len(busy))
        if lane == len(busy):
            busy.append([])
        busy[lane].append((start, end))
        level[key] = ceiling - 20 - lane * WIRE_GAP
        for rank in range(start - 1, end, -1):
            bends[(*key, rank)].y = level[key]
    for item in gates:                   # borders reached only by a lane sit on that lane
        wire = next(k for k in ([(s, sp) for s, sp, t, _ in edges if item in (s, t)]) if k in level)
        item.y = level[wire] + 10 - item.ports[0]
        columns[last - item.rank].append(item)
    lines = [columns] if one_row else _wrap(columns, segments, gap)
    for column, above in zip(columns, lanes):
        column.extend(above)
    hops, floor, total = {}, 0, 0
    leaving_ports = defaultdict(set)
    for a, ap, _, _ in segments:
        leaving_ports[a.rank].add((a, ap))
    for line, row in enumerate(lines):
        x = 0
        for column in row:
            wide = max((i.w for i in column if not i.wire), default=10)
            for item in column:
                item.edge = x + wide
                if item.wire:
                    item.x, item.w = x, wide
                else:
                    item.x = x + (wide - item.w if item.pin == "left" else 0 if item.w > 300 or wide > 300 else (wide - item.w) / 2)
            wires = len(leaving_ports[column[0].rank])
            x += wide + gap + min(gap * 3, wires * 7)
        everything = [i for column in row for i in column]
        top = min(i.y for i in everything)
        for item in everything:
            item.y += floor - top
        width = max(i.x + i.w for i in everything)
        floor = max(i.y + i.h for i in everything)
        total = max(total, width)
        if line + 1 < len(lines):        # wires going on to the next row run back below this one
            leaving = []
            for a, ap, b, _ in segments:
                if a.rank == row[-1][0].rank and (a, ap) not in leaving:
                    leaving.append((a, ap))
            leaving.sort(key=lambda s: -port_y(*s))
            for n, (a, ap) in enumerate(leaving):
                lane, right = floor + 40 + n * WIRE_GAP, width + 40 + n * 14
                hops[a, ap] = [(right, port_y(a, ap)), (right, lane), (-60 - n * 14, lane)]
                total = max(total, right)
            floor += 40 + len(leaving) * WIRE_GAP + 60

    # A bend on a straight line adds nothing. Bends as wide as their column keep wires off the frames.
    lists, keep, slack = [], defaultdict(set), 2
    boxes = [i for i in items if i.w > 10]

    def clear(a, b):
        """True when a wire drawn from a to b meets no node on its way."""
        wide = b[0] - a[0]
        if wide <= 0 or abs(b[1] - a[1]) > min(500, wide * 1.6):     # long falls stay vertical, on their bends
            return False
        near = [i for i in boxes if i.x < b[0] - 2 and i.x + i.w > a[0] + 2]
        for step in range(25):               # same curve as the node editor: flat at both ends
            t = step / 24
            x = a[0] + wide * (1.5 * t * (1 - t) ** 2 + 1.5 * t * t * (1 - t) + t ** 3)
            y = a[1] + (b[1] - a[1]) * (3 * t * t - 2 * t ** 3)
            if any(i.x + 2 < x < i.x + i.w - 2 and i.y - 7 < y < i.y + i.h + 7 for i in near):
                return False
        return True

    for route, (s, sp, t, tp) in zip(routes, edges):
        points, here = [], (s, sp)
        if s.edge - s.x - s.w > 60:
            points.append(((here, "side"), s.edge, port_y(s, sp)))
        for item in [*route, None]:
            if here in hops:
                points += [((here, n), x, y) for n, (x, y) in enumerate(hops[here])]
            if item:
                points += [((item, "in"), item.x, item.y + 10), ((item, "out"), item.x + item.w, item.y + 10)]
                here = (item, 0)
        if not flat:                     # keep a bend only where the wire would run over a node
            stops = [(s.x + s.w, port_y(s, sp)), *((x, y) for _, x, y in points), (t.x, port_y(t, tp))]
            n = 0
            while n < len(points):
                far = next((k for k in range(len(stops) - 1, n + 1, -1) if clear(stops[n], stops[k])), n + 1)
                if far <= len(points):
                    keep[points[far - 1][0][0]].add(points[far - 1][0][1])
                n = far
            lists.append(points)
            continue
        heights = [port_y(s, sp), *(y for _, _, y in points), port_y(t, tp)]
        level = heights[0]
        for n, (key, _, _) in enumerate(points, 1):
            if not isinstance(key[1], str) or abs(heights[n] - level) > slack or abs(heights[n] - heights[n + 1]) > slack:
                keep[key[0]].add(key[1])
                level = heights[n]
        lists.append(points)
    result = []
    for points in lists:
        kept = []
        for key, x, y in points:
            if key[1] in keep[key[0]]:
                if isinstance(key[1], str) and x and kept and abs(kept[-1][1] - x) < 60 and kept[-1][2] == y:
                    continue
                kept.append((key, x, y))
        result.append(kept)
    return result, total, floor


def _wrap(columns, segments, gap):
    """Break a very long row into several lines, where few wires have to follow."""
    widths = [max((i.w for i in c if not i.wire), default=10) + gap for c in columns]
    heights = [sum(i.h + ROW_GAP for i in c) for c in columns]
    total, height = sum(widths), max(heights, default=1)
    count = min(4, round((total / (height * 2.2)) ** .5), max(1, len(columns) // 3))
    if count < 2 or total < 4200:
        return [columns]
    ports = defaultdict(set)
    for a, ap, _, _ in segments:
        ports[a.rank].add((a, ap))
    crossing = [len(ports[c[0].rank]) for c in columns]
    lines, start = [], 0
    for n in range(1, count):
        goal, best = total * n / count, None
        for k in range(start + 1, len(columns) - (count - n)):
            off = abs(sum(widths[:k + 1]) - goal) / (total / count)
            cost = off * 2.5 + crossing[k] * .1
            if off < .45 and (best is None or cost < best[0]):
                best = (cost, k)
        if best:
            lines.append(columns[start:best[1] + 1])
            start = best[1] + 1
    lines.append(columns[start:])
    return lines


# ---------------------------------------------------------------- organise a tree

class _Tree:
    def __init__(self, tree):
        self.tree = tree
        self.count = 0

    def new(self, kind, label="", parent=None):
        node = self.tree.nodes.new(kind)
        if kind != "NodeReroute":
            node[FLAG] = True
        node.label = label
        node.select = False
        if parent:
            node.parent = parent
        return node

    def link(self, source, target):
        """Accepts sockets or reroutes. Blender rebuilds the sockets of a reroute, so they are never stored."""
        source = source.outputs[0] if source.bl_rna.identifier == "NodeReroute" else source
        target = target.inputs[0] if target.bl_rna.identifier == "NodeReroute" else target
        self.tree.links.new(source, target)

    def frame(self, title, colour, size, parent=None):
        node = self.new("NodeFrame", title, parent)
        node.use_custom_color = True
        node.color = colour
        node.label_size = size
        node.shrink = True
        return node

    def reroute(self, source, parent, label=""):
        node = self.new("NodeReroute", label, parent)
        if hasattr(node, "socket_idname"):
            node.socket_idname = source.bl_idname
        return node


def _at(node, x, y):
    pos = (round(x), round(-y))
    if hasattr(node, "location_absolute"):
        node.location_absolute = pos
    else:
        ox, oy = 0.0, 0.0
        p = node.parent
        while p is not None:
            ox += p.location.x
            oy += p.location.y
            p = p.parent
        node.location = (pos[0] - ox, pos[1] - oy)


def _signal(socket):
    """Readable wire name shown on the reroutes at a frame border."""
    node = socket.node
    if node.type == "GROUP":
        return socket.name
    if node.type == "ATTRIBUTE":
        return node.label or node.attribute_name
    if node.type == "NEW_GEOMETRY":
        return {"Normal": "Mesh Normal", "Incoming": "View Direction"}.get(socket.name, socket.name)
    if node.type in {"SEPARATE_COLOR", "SEPXYZ"} and node.inputs[0].is_linked:
        source = _resolve(node.inputs[0].links[0].from_socket)
        name = source.name if source.node.type == "GROUP_INPUT" else _signal(source)
        return f"{name.removesuffix(' · Color')} · {socket.name}"
    if node.type == "TEX_IMAGE":
        return f"{node.label} · {socket.name}"
    return node.label or (socket.name if socket.name not in {"Value", "Result", "Vector", "Color"} else "")


def _sections(tree):
    """Title -> functional nodes, following the builders' tags."""
    kinds = json.loads(tree.get("sp_sections", "{}"))
    groups = defaultdict(list)
    for node in tree.nodes:
        if node.type == "GROUP_INPUT" and not node.get("sp_section"):
            continue
        if node.type == "GROUP_OUTPUT":
            title = "Output"
        else:
            title = node.get("sp_section") or "Shading"
        groups[title].append(node)
    return groups, kinds


def arrange(tree):
    """Lay out a tree from left to right in functional frames."""
    flatten(tree)
    if "_sp_group" in tree:
        structure.add_panels(tree)
    else:
        from .materials import assign as sort_material
        sort_material(tree)
    ui = _Tree(tree)
    sections, kinds = _sections(tree)
    notes = json.loads(tree.get("sp_notes", "{}"))
    order = {n.as_pointer(): i for i, n in enumerate(tree.nodes)}
    first = group_input(tree)
    for node in tree.nodes:
        node.select = False
        if node.type == "GROUP" and node.node_tree:
            node.width = 240
        elif node.type in _WIDTH:
            node.width = _WIDTH[node.type]
        node.hide = bool(node.get("sp_block")) and node.type in {
            "MATH", "SEPARATE_COLOR", "COMBINE_COLOR", "SEPXYZ", "COMBXYZ", "VECT_MATH"}

    home = {n.as_pointer(): title for title, nodes in sections.items() for n in nodes}
    links = [(l.from_socket, l.to_socket) for l in tree.links]
    inner, outer, inputs = defaultdict(list), [], defaultdict(list)
    for a, b in links:
        target = home[b.node.as_pointer()]
        if a.node == first:
            inputs[target].append((a, b))
        elif home[a.node.as_pointer()] == target:
            inner[target].append((a, b))
        else:
            outer.append((a, b))
    spare_first = [first] if first else []
    built = {}
    index = {}
    for number, (title, nodes) in enumerate(sections.items()):
        colour = structure.colour(kinds.get(title), title)
        frame = ui.frame(title, colour, 40)
        entries = [(a, b) for a, b in outer if home[b.node.as_pointer()] == title]
        exits = [a for a, b in outer if home[a.node.as_pointer()] == title]
        built[title] = _with_note(ui, frame, notes.get(title), title, _section(
            ui, frame, colour, nodes, inner[title], inputs[title], entries, exits, order, spare_first))
        index[title] = min(order[n.as_pointer()] for n in nodes)

    # The frames themselves follow the same rules as the nodes inside them.
    items, edges, wires = {}, [], []
    for title, sec in built.items():
        items[title] = Item(sec["w"], sec["h"], sec["ports"], None, order=index[title])
    for title in json.loads(tree.get("sp_early", "[]")):
        if title in items:
            items[title].early = True
    if "Output" in items and len(items) > 1:
        items["Output"].pin = "right"
    done = set()
    for a, b in outer:
        s, t, key = home[a.node.as_pointer()], home[b.node.as_pointer()], a.as_pointer()
        if (key, t) in done:
            continue
        done.add((key, t))
        edges.append((items[s], ("out", key), items[t], ("in", key)))
        wires.append((a, built[s]["exits"][key], built[t]["entries"][key]))

    routes, width, height = _layers(list(items.values()), edges, 150, flat=True, one_row=bool(notes))
    ox, oy = -width / 2, -height / 2
    made = {}
    for title, sec in built.items():
        sec["place"](items[title].x + ox, items[title].y + oy)
    for (a, start, end), route in zip(wires, routes):
        here = start
        for key, x, y in route:
            if key not in made:
                made[key] = node = ui.reroute(a, None)
                _at(node, x + ox, y + oy)
                ui.link(here, node)
            here = made[key]
        ui.link(here, end)
    if spare_first:                      # unused Group Input: keep it, out of the way
        _at(first, ox - 260, oy)
    if first:
        for node in tree.nodes:
            if node.type == "GROUP_INPUT":
                for socket in node.outputs:
                    socket.hide = not socket.is_linked
    _clean(tree)


def _with_note(ui, frame, note, title, sec):
    """Room for the whole title, and one line of help under it."""
    head = NOTE_HEAD if note else 0
    inner, wide = sec["place"], max(sec["w"], 21 * len(title) + 50, 9.5 * len(note or "") + 2 * FRAME_PAD + 20)
    shift = (wide - sec["w"]) / 2

    def place(x, y):
        inner(x + shift, y + head)
        if note or shift:                # an empty frame also keeps the coloured one wide enough
            box = ui.frame(note or "", structure.darker(frame.color), 18, frame)
            box.shrink = False
            box.width, box.height = wide - 2 * FRAME_PAD, 34
            _at(box, x + FRAME_PAD, y + FRAME_HEAD - 14)
    ports = {k: v + head for k, v in sec["ports"].items()}
    return dict(sec, w=wide, h=sec["h"] + head, ports=ports, place=place)


def _block(ui, frame, colour, title, nodes, links, order):
    """A small helper frame, e.g. the six nodes of a luminance."""
    items = {}
    for node in nodes:
        w, h, ports = _measure(node)
        items[node.as_pointer()] = Item(w, h, ports, None, order=order[node.as_pointer()])
    edges = [(items[a.node.as_pointer()], a.as_pointer(), items[b.node.as_pointer()], b.as_pointer())
             for a, b in links]
    routes, width, height = _layers(list(items.values()), edges, 40)
    box = ui.frame(title, structure.darker(colour), 16, frame)
    ports = {}
    for node in nodes:
        item = items[node.as_pointer()]
        for key, y in item.ports.items():
            ports[key] = item.y + y + BLOCK_HEAD

    def place(x, y):
        for node in nodes:
            item = items[node.as_pointer()]
            node.parent = box
            _at(node, x + BLOCK_PAD + item.x, y + BLOCK_HEAD + item.y)
    return Item(width + 2 * BLOCK_PAD, height + BLOCK_HEAD + BLOCK_PAD, ports, place,
                order=min(order[n.as_pointer()] for n in nodes))


def _section(ui, frame, colour, nodes, inner, inputs, entries, exits, order, spare_first):
    tree = ui.tree
    owner, items, blocks = {}, [], defaultdict(list)
    for node in nodes:
        if node.get("sp_block"):
            blocks[node["sp_block"]].append(node)
        else:
            w, h, ports = _measure(node)

            def place(x, y, node=node):
                node.parent = frame
                _at(node, x, y)
            owner[node.as_pointer()] = item = Item(w, h, ports, place, order=order[node.as_pointer()])
            items.append(item)
    for key, members in blocks.items():
        pointers = {n.as_pointer() for n in members}
        own = [(a, b) for a, b in inner if a.node.as_pointer() in pointers and b.node.as_pointer() in pointers]
        item = _block(ui, frame, colour, key.split("|")[0], members, own, order)
        items.append(item)
        for pointer in pointers:
            owner[pointer] = item
    edges, wires = [], []
    for a, b in inner:
        s, t = owner[a.node.as_pointer()], owner[b.node.as_pointer()]
        if s is not t:
            edges.append((s, a.as_pointer(), t, b.as_pointer()))
            wires.append((a, a, b))
    gates_in, gates_out = {}, {}

    def gate(source, side, bucket):
        key = source.as_pointer()
        if key not in bucket:
            node = ui.reroute(source, frame, _signal(source))
            item = Item(10, 34, {0: 22}, lambda x, y: _at(node, x + 5, y + 22), order=order[source.node.as_pointer()], pin=side)
            bucket[key] = (node, item)
            items.append(item)
        return bucket[key]
    _rank(items, edges)
    first_column = max(i.rank for i in items)
    fed = {owner[b.node.as_pointer()] for _, b in inputs}
    uses = defaultdict(list)
    for a, b in entries:
        uses[a.as_pointer()].append(b)
    straight = {}
    for a, b in entries:
        target = owner[b.node.as_pointer()]
        if len(uses[a.as_pointer()]) == 1 and target.rank == first_column and target not in fed:
            straight[a.as_pointer()] = b, target     # nothing in the way: no reroute needed
            continue
        node, item = gate(a, "left", gates_in)
        edges.append((item, 0, owner[b.node.as_pointer()], b.as_pointer()))
        wires.append((a, node, b))
    busy, direct = {s for s, *_ in edges}, {}
    for a in exits:
        if a.as_pointer() in gates_out or a.as_pointer() in direct:
            continue
        source = owner[a.node.as_pointer()]
        if source not in busy:           # already against the right border
            direct[a.as_pointer()] = a, source
            continue
        node, item = gate(a, "right", gates_out)
        edges.append((owner[a.node.as_pointer()], a.as_pointer(), item, 0))
        wires.append((a, a, node))

    # One small Group Input next to each column that needs one.
    if inputs:
        probe = list(items)
        _rank(probe, edges)
        wanted = defaultdict(list)
        for a, b in inputs:
            wanted[owner[b.node.as_pointer()].rank].append((a, b))
        first = group_input(tree)
        leader = None
        for rank in sorted(wanted, reverse=True):
            if leader is not None and 2 * (leader - rank) * len({a.identifier for a, _ in wanted[rank]}) <= 6 + len(first.outputs) / 8:
                wanted[leader] += wanted.pop(rank)
            else:
                leader = rank
        for rank, pairs in wanted.items():
            local = spare_first.pop() if spare_first else ui.new("NodeGroupInput", "", frame)
            if local == first:
                local.parent = frame
            local.width = 170
            names = {a.identifier for a, _ in pairs}
            ports, y = {}, HEADER
            for socket in local.outputs:
                if socket.identifier in names:
                    ports[socket.as_pointer()] = y + 11
                    y += 22
            item = Item(170, y, ports, lambda x, y, node=local: _at(node, x, y),
                        order=min(order[b.node.as_pointer()] for _, b in pairs) - .5)
            items.append(item)
            for a, b in pairs:
                socket = next(s for s in local.outputs if s.identifier == a.identifier)
                edges.append((item, socket.as_pointer(), owner[b.node.as_pointer()], b.as_pointer()))
                wires.append((a, socket, b))

    routes, width, height = _layers(items, edges)
    ports = {("in", k): i.y + 22 + FRAME_HEAD for k, (_, i) in gates_in.items()}
    ports.update({("in", k): i.y + i.ports.get(b.as_pointer(), 10) + FRAME_HEAD for k, (b, i) in straight.items()})
    ports.update({("out", k): i.y + 22 + FRAME_HEAD for k, (_, i) in gates_out.items()})
    ports.update({("out", k): i.y + i.ports.get(k, 10) + FRAME_HEAD for k, (_, i) in direct.items()})

    def place(x, y):
        x, y = x + FRAME_PAD, y + FRAME_HEAD
        for item in items:
            item.place(x + item.x, y + item.y)
        made = {}
        for (source, start, end), route in zip(wires, routes):
            here = start
            for key, px, py in route:
                if key not in made:
                    made[key] = node = ui.reroute(source, frame)
                    _at(node, x + px, y + py)
                    ui.link(here, node)
                here = made[key]
            ui.link(here, end)
    return dict(w=width + 2 * FRAME_PAD, h=height + FRAME_HEAD + FRAME_PAD, ports=ports, place=place,
                entries={k: n for k, (n, _) in (*gates_in.items(), *straight.items())}, exits={k: n for k, (n, _) in (*gates_out.items(), *direct.items())})


def _rank(items, edges):
    """Distance to the right border, used to find where a Group Input belongs."""
    after = defaultdict(list)
    for s, _, t, _ in edges:
        after[s].append(t)
    right = any(i.pin == "right" for i in items)
    memo = {}

    def rank(item):
        if item not in memo:
            memo[item] = max((rank(t) + 1 for t in after[item]), default=int(right and item.pin != "right"))
        return memo[item]
    for item in items:
        item.rank = rank(item)
