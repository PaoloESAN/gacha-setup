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


# Two sheets can also belong to two materials: the outside of a coat and its lining, at the very same place in some versions of a
# model. Hiding backs is not enough there: both sheets have other parts that must stay visible from both sides. The lining is
# slid inwards instead, which gives the cloth a thickness.
TOUCH = 0.0002   # metres. Closer than GAP: a lining that already has its own thickness is left alone
THICKNESS = 0.002
LINING = 0.03    # share of the material that has to be glued, to ignore a few stray faces


def _glued(mesh, faces, scale):
    """{(material, material behind it): [faces]} for the faces glued to an opposite face of another material."""
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], [tuple(p.vertices) for p, _ in faces])
    pairs = {}
    for p, own in faces:
        for _, normal, i, _ in tree.find_nearest_range(p.center, TOUCH / scale):
            other = faces[i][1]
            if other != own and p.normal.dot(normal) < -0.9:
                pairs.setdefault((own, other), []).append(p)
                break
    return pairs


def separate_linings(meshes, materials):
    """Slide the glued linings under the cloth. Running it twice changes nothing. Returns the number of points moved."""
    total = 0
    for o in meshes:
        mesh = o.data
        slots = {i: s.material for i, s in enumerate(o.material_slots) if s.material in materials}
        faces = [(p, slots[p.material_index]) for p in mesh.polygons if p.material_index in slots]
        if len(set(slots.values())) < 2 or not faces:
            continue
        scale = max(1e-9, max(abs(x) for x in o.matrix_world.to_scale()))
        area = {}
        for p, mat in faces:
            area[mat] = area.get(mat, 0.0) + p.area
        pairs = _glued(mesh, faces, scale)
        for (low, high), found in pairs.items():
            # The smaller material is the lining. Its faces look away from the cloth, so their own normal leads out of it.
            if (area[low], low.name) > (area[high], high.name) or sum(p.area for p in found) < LINING * area[low]:
                continue
            normals = {}
            for p in found:
                for i in p.vertices:
                    normals[i] = normals[i] + p.normal if i in normals else p.normal.copy()
            blocks = [k.data for k in mesh.shape_keys.key_blocks] if mesh.shape_keys else []
            for i, normal in normals.items():
                shift = normal.normalized() * (THICKNESS / scale)
                mesh.vertices[i].co += shift
                for block in blocks:
                    block[i].co += shift
            mesh.update()
            total += len(normals)
            print(f"[SP] Lining: {len(normals)} points of {low.name} moved under {high.name}")
    return total
