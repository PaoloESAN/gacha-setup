"""Tights modelled in two pieces that cross each other.
Both pieces sit within a millimetre and come through one another in torn patches. The game models are like this, so the lower
piece is slid just under the one that covers it. Running it twice changes nothing: once below, a point is left alone."""

CLEARANCE = 0.0015  # metres kept between the two layers
REACH = 0.004       # farther than this it is another garment, not a crossing


def _slide_under(mesh, scale, low, high):
    from mathutils.bvhtree import BVHTree
    points = [v.co.copy() for v in mesh.vertices]
    tree = BVHTree.FromPolygons(points, [tuple(p.vertices) for p in high])
    normals = {}
    for p in low:
        for i in p.vertices:
            normals[i] = normals[i] + p.normal if i in normals else p.normal.copy()
    covered = {i for p in high for i in p.vertices}
    moved = 0
    for i, own in normals.items():
        if i in covered:
            continue
        near, normal, _, _ = tree.find_nearest(points[i], REACH / scale)
        if near is None or own.dot(normal) <= 0:
            continue
        height = (points[i] - near).dot(normal) + CLEARANCE / scale
        if height > 0:
            mesh.vertices[i].co = points[i] - normal * height
            moved += 1
    return moved


def tidy_tights(meshes, tights):
    """Largest piece on top: it carries the finished shading, the smaller one only fills the gap under the boots."""
    for o in meshes:
        me = o.data
        if me.shape_keys:
            continue
        slots = {i for i, s in enumerate(o.material_slots) if s.material in tights}
        if len(slots) < 2:
            continue
        faces = {i: [p for p in me.polygons if p.material_index == i] for i in slots}
        order = sorted((i for i in slots if faces[i]), key=lambda i: sum(p.area for p in faces[i]))
        scale = max(1e-9, max(abs(x) for x in o.matrix_world.to_scale()))
        for k, low in enumerate(order):
            for high in order[k + 1:]:
                moved = _slide_under(me, scale, faces[low], faces[high])
                if moved:
                    me.update()
                    print(f"[SP] Tights: {moved} points of {o.material_slots[low].material.name} under {o.material_slots[high].material.name}")
