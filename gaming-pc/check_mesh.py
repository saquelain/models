"""Mesh health: per loose piece, find open edges and inside-out normals. Usage: python check_mesh.py [file.blend]"""
import sys, bpy, bmesh
bpy.ops.wm.open_mainfile(filepath=sys.argv[1] if len(sys.argv)>1 else "gaming_pc.blend")
seen=set(); bad=0
for o in bpy.data.objects:
    if o.type!="MESH" or o.data.name in seen or o.name=="Sweep": continue
    seen.add(o.data.name)
    bm=bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    todo=set(bm.verts); inv=opn=pieces=0
    while todo:
        st=[todo.pop()]; fs=set()
        while st:
            v=st.pop()
            for e in v.link_edges:
                w=e.other_vert(v)
                if w in todo: todo.remove(w); st.append(w)
            fs.update(v.link_faces)
        pieces+=1
        if any(len(e.link_faces)==1 for f in fs for e in f.edges): opn+=1; continue
        vol=0
        for f in fs:
            c=[l.vert.co for l in f.loops]
            for i in range(1,len(c)-1): vol+=c[0].dot(c[i].cross(c[i+1]))
        if vol<0: inv+=1
    if inv or opn: bad+=1; print(f"{o.data.name:45s} pieces {pieces:5d} inside-out {inv:4d} open {opn:4d}")
print("meshes with issues:",bad,"of",len(seen))
