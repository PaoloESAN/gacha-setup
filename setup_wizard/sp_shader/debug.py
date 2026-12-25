"""Diagnostic views, one group per surface. The final colour is only replaced when Debug asks for a view that exists."""
from .dsl import G

HALF, LIGHT, PLAIN = "direction shown as a colour", "light shown at normal strength", "as is"
_KINDS = {"color": (0, 0, 0, 1), "float": 0.0, "vector": (0, 0, 1)}
# Same numbers on clothes and skin
_COMMON = {20: ("Base Color", "Base Color", "color", PLAIN), 22: ("Shading Normal", "Normal", "vector", HALF), 24: ("Key Light", "Key Color", "color", LIGHT),
           25: ("Ambient Light", "Ambient Color", "color", LIGHT), 26: ("Diffuse Light", "Light", "color", PLAIN), 27: ("Lit Mask", "Lit", "float", PLAIN)}


def _build(name, own, common=False, later=()):
    """own: {number: (title, input, type, how to show it)}. `later`: numbers whose view is added by the calling group."""
    views = {**own, **_COMMON} if common else dict(own)
    sockets = {}
    for _, socket, kind, _ in views.values():
        sockets.setdefault(socket, (socket, kind, _KINDS[kind], {"hide_value": True} if kind == "vector" else {}))
    g = G(name, [("Debug", "int", 0)] + ([("Reference Intensity", "float", 3.0)] if any(v[3] == LIGHT for v in views.values()) else [])
          + list(sockets.values()), [("View", "color"), ("On", "float")], compact=True)
    I = g.inp
    half = lambda label, v: g.tag(label, g.vmath("MULTIPLY_ADD", v, (0.5,) * 3, (0.5,) * 3))
    g.section("1 · Prepare the Views", "INPUT", "Directions and lights become visible colors")
    ready = {}
    for title, socket, _, how in views.values():
        if socket not in ready:
            ready[socket] = half(title, I[socket]) if how == HALF else I[socket]
            if how == LIGHT:
                ready[socket] = g.tag(title, g.cscale(I[socket], g.div(1.0, I["Reference Intensity"])))
    shown = {n: (title, ready[socket]) for n, (title, socket, *_) in views.items()}
    if common:
        mesh = g.node("ShaderNodeNewGeometry").outputs["Normal"]
        tangent = g.node("ShaderNodeTangent", direction_type="UV_MAP", uv_map="UV0").outputs["Tangent"]
        shown[21] = "Mesh Normal", half("Mesh Normal", mesh)
        shown[23] = "UV Tangent", half("UV Tangent", tangent)
        shown[28] = "Normal Map Strength", g.tag("Normal Map Strength", g.mul(g.sub(1.0, g.sat(g.vdot(I["Normal"], mesh))), 8.0))
    col = (0, 0, 0, 1)
    for n, (title, view) in sorted(shown.items()):
        g.section("2 · Views 1 to 12" if n < 20 else "3 · Views 20 to 28", "DEBUG", "Each number shows one step of the shader")
        col = g.tag(f"{n} · {title}", g.mixc(g.tag(f"Debug = {n}", g.math("COMPARE", I["Debug"], float(n), 0.5)), col, view))
    g.section("Is a View Chosen?", "DEBUG")
    ranges = []
    for n in sorted({*shown, *later}):
        if ranges and ranges[-1][1] == n - 1:
            ranges[-1][1] = n
        else:
            ranges.append([n, n])
    on = None
    for a, b in ranges:
        inside = g.tag(f"Debug {a} to {b}", g.math("COMPARE", I["Debug"], (a + b) / 2, (b - a) / 2 + 0.1))
        on = inside if on is None else g.add(on, inside)
    g.out(View=col, On=on)
    return g.ng


def build_clothes():
    return _build("SP Surface Debug", {
        1: ("Lit Mask", "Lit", "float", PLAIN), 2: ("Light Direction", "Light Dir", "vector", HALF), 3: ("Key Light", "Key Color", "color", LIGHT),
        4: ("Ambient Light", "Ambient Color", "color", LIGHT), 5: ("Diffuse Light", "Light", "color", PLAIN), 7: ("Shading Normal", "Normal", "vector", HALF),
        8: ("Fabric", "Fabric", "color", PLAIN), 9: ("Metal", "Metal", "color", PLAIN), 10: ("Metallic", "Metallic", "float", PLAIN),
        11: ("Wet Film", "Film", "float", PLAIN), 12: ("Water Beads", "Drops", "float", PLAIN)}, common=True, later=(6,))


def build_skin():
    return _build("SP Skin Debug", {
        1: ("Lit Mask", "Lit", "float", PLAIN), 2: ("Soft Light", "Lit Soft", "float", PLAIN), 3: ("Shadow Border", "Border", "float", PLAIN),
        4: ("Fresnel", "Fresnel", "color", PLAIN), 5: ("Highlight", "Highlight", "color", PLAIN), 6: ("Soft Blend Mask", "Soft Blend", "float", PLAIN),
        7: ("Roughness", "Roughness", "float", PLAIN), 8: ("Ambient Occlusion", "AO", "float", PLAIN),
        11: ("Wet Film", "Film", "float", PLAIN), 12: ("Water Beads", "Drops", "float", PLAIN)}, common=True)


def build_face():
    return _build("SP Face Debug", {
        1: ("Lit Mask", "Lit", "float", PLAIN), 2: ("Light Phase", "Half Phase", "float", PLAIN), 3: ("Painted Shadow", "Painted Shadow", "float", PLAIN),
        4: ("SDF Map", "SDF Sample", "color", PLAIN), 5: ("Light Direction", "Light Dir", "vector", HALF)})


def build_eyes():
    return _build("SP Eye Debug", {1: ("Lit Mask", "Lit", "float", PLAIN), 2: ("Painted Shadow", "Painted Shadow", "float", PLAIN), 3: ("Caustic", "Caustic", "color", PLAIN)})


def build_hair():
    return _build("SP Hair Debug", {
        1: ("Lit Mask", "Lit", "float", PLAIN), 2: ("Highlights", "Highlights", "color", PLAIN), 3: ("Primary Lobe", "Primary", "float", PLAIN),
        4: ("Secondary Lobe", "Secondary", "float", PLAIN), 5: ("Base Lobe", "Base", "float", PLAIN), 6: ("Primary Mask", "Primary Mask", "float", PLAIN),
        7: ("Secondary Mask", "Secondary Mask", "float", PLAIN), 8: ("Strand Direction", "Strand Direction", "vector", HALF),
        9: ("Strand Shift", "Strand Shift", "float", PLAIN), 11: ("Wet Film", "Film", "float", PLAIN), 12: ("Water Beads", "Drops", "float", PLAIN)})
