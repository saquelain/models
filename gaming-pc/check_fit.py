"""Fit checks on the saved model: nothing inside the glass, and the gaps promised in PARTS.md."""
import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath="gaming_pc.blend"); bpy.context.view_layer.update()
P={}
for o in bpy.data.objects:
    if o.type!="MESH" or o.name=="Sweep": continue
    a=np.empty(len(o.data.vertices)*3); o.data.vertices.foreach_get("co",a); m=np.array(o.matrix_world)
    P[o.name]=a.reshape(-1,3)@m[:3,:3].T+m[:3,3]
bad=[n for n,v in P.items() if "Glass_Tempered" not in n and ((v[:,0]>-.1154)&(v[:,0]<-.1116)&(v[:,1]>-.200)&(v[:,1]<.222)&(v[:,2]>.024)&(v[:,2]<.490)).any()]
g=lambda k:np.vstack([v for n,v in P.items() if n.startswith(k)])
print("inside the glass:",bad or "nothing")
print("GPU to front fans  %.3f m"%(g("GPU")[:,1].min()-g("FrontFan")[:,1].max()))
print("pump to glass      %.3f m"%(g("Cooler_Acrylic")[:,0].min()+.1115))
print("cables to glass    %.3f m"%(g("Cables")[:,0].min()+.1115))
print("GPU to shroud      %.3f m"%(g("GPU")[:,2].min()-.118))
t=g("Cooler_Nylon_Braid"); r=g("RAM"); print("tubes to RAM       %.4f m"%(r[:,0].min()-t[(t[:,1]>r[:,1].min())&(t[:,1]<r[:,1].max())][:,0].max()))
print("top fans to board  %.3f m"%(g("RadFan")[:,2].min()-.435))
