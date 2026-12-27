"""Cloth made of two sheets glued back to back.
The game never draws the back of either sheet. Blender draws both at the same depth and the wrong one wins in patches that
change with the camera. A material built that way hides its backs, like in the game. The others stay visible from both sides."""

GAP = 0.0005  # metres between the two sheets
SHARE = 0.3   # measured on 12 characters: 58 to 90 % on doubled cloth, 6 % at most elsewhere


def find(meshes, materials):
    """Materials whose faces are glued to an opposite face of the same material, with the share of their area."""
    from mathutils.bvhtree import BVHTree
    area = {}
    for o in meshes:
        me = o.data
        scale = max(1e-9, max(abs(x) for x in o.matrix_world.to_scale()))
        points = None
        for slot, holder in enumerate(o.material_slots):
            if holder.material not in materials:
                continue
            faces = [p for p in me.polygons if p.material_index == slot]
            if not faces:
                continue
            points = points or [v.co for v in me.vertices]
            tree = BVHTree.FromPolygons(points, [tuple(p.vertices) for p in faces])
            entry = area.setdefault(holder.material, [0.0, 0.0])
            for k, p in enumerate(faces):
                normal = p.normal
                entry[0] += p.area
                if any(i != k and normal.dot(n) < -0.9 for _, n, i, _ in tree.find_nearest_range(p.center, GAP / scale)):
                    entry[1] += p.area
    return {mat: twin / total for mat, (total, twin) in area.items() if total}


def hide_backs(meshes, materials):
    for mat, share in find(meshes, materials).items():
        mat["_sp_double"] = share
        if share > SHARE:
            mat.use_backface_culling = True
            print(f"[SP] Double cloth {share:.0%}", mat.name)
