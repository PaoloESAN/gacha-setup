"""Generate a posed-with-the-mesh fade for fringe cards from the rest-pose pupil bounds."""
def paint(meshes):
    points=[]
    for o in meshes:
        if o.type!='MESH' or o.hide_render:continue
        slots={i for i,s in enumerate(o.material_slots) if "_Pupil0" in s.name}
        if slots:
            points.extend(o.matrix_world @ o.data.vertices[k].co for p in o.data.polygons if p.material_index in slots for k in p.vertices)
    if not points: return
    x,y,z=zip(*points)
    cx,cy,cz=[(min(a)+max(a))/2 for a in (x,y,z)]
    width=(max(x)-min(x))*0.5
    if width < 1e-6: return
    def fade(v,lo,hi):
        u=max(0,min(1,(v-lo)/(hi-lo)))
        return u*u*(3-2*u)
    for o in meshes:
        if o.type!='MESH':continue
        slots={i for i,s in enumerate(o.material_slots) if "_Hair0" in s.name and "_A02" in s.name}
        if not slots:continue
        mesh=o.data
        mask=mesh.attributes.get("SP_Fringe") or mesh.attributes.new("SP_Fringe","FLOAT","POINT")
        matrix=o.matrix_world.copy()
        for k in {v for p in mesh.polygons if p.material_index in slots for v in p.vertices}:
            x,y,z=matrix @ mesh.vertices[k].co
            u,v,d=abs(x-cx)/width,(z-cz)/width,(cy-y)/width
            mask.data[k].value=fade(u,1.58,0.93)*fade(v,-0.75,-0.22)*fade(v,1.04,0.24)*fade(d,-0.12,0.36)
        print("FRINGE",o.name,sum(p.value>0.1 for p in mask.data))

