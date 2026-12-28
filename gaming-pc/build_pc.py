"""Gaming PC, built entirely from code with Blender's bpy module. See PARTS.md for the parts list.

    python build_pc.py                         build and save gaming_pc.blend
    python build_pc.py --render hero,inside    also render those views to renders/<tag>_<view>.png
    python build_pc.py --glb                   also export gaming_pc.glb (lighter, for real-time use)
Options: --tag NAME  --samples N  --scale F (1.0 = 1600x1200)

Units are metres. X = width (glass at -X), Y = depth (front at -Y), Z = up.
"""
import argparse
import math
import os
import random
import sys

import bpy  # must come before bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--render", default="")
ap.add_argument("--glb", action="store_true")
ap.add_argument("--tag", default="out")
ap.add_argument("--samples", type=int, default=96)
ap.add_argument("--scale", type=float, default=1.0)
A = ap.parse_args()
WEB = A.glb                     # the web build swaps drilled holes for a texture and uses fewer segments
SEG = 1 if WEB else 3           # bevel segments
random.seed(7)
rng = np.random.default_rng(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

# ------------------------------------------------------------------ textures (tileable, made with numpy)
TEX = os.path.join(HERE, "textures")
os.makedirs(TEX, exist_ok=True)


def save_img(name, arr, data=False):
    """arr: HxWx3 or HxWx4 floats 0..1, row 0 at the bottom."""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.dstack([arr, np.ones((h, w))])
    im = bpy.data.images.new(name, w, h, alpha=True)
    if data:
        im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(arr.astype(np.float32).ravel())
    im.filepath_raw = os.path.join(TEX, name + ".png")
    im.file_format = "PNG"
    im.save()
    im.pack()
    return im


def blur(a, sx, sy):
    """Periodic gaussian blur, so the result still tiles."""
    fy = np.fft.fftfreq(a.shape[0])[:, None]
    fx = np.fft.fftfreq(a.shape[1])[None, :]
    g = np.exp(-2 * (np.pi ** 2) * ((fx * sx) ** 2 + (fy * sy) ** 2))
    r = np.real(np.fft.ifft2(np.fft.fft2(a) * g))
    r -= r.min()
    return r / r.max()


def normal_map(name, h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-dx, -dy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return save_img(name, n * 0.5 + 0.5, data=True)


def grey(name, h, lo, hi):
    v = lo + (hi - lo) * h
    return save_img(name, np.dstack([v, v, v]), data=True)


S = 512
_n = rng.random((S, S))
powder_h = blur(_n, 3.5, 3.5) - blur(_n, 9, 9)          # band-pass: orange peel only, nothing big enough to show repeats
powder_h = (powder_h - powder_h.min()) / np.ptp(powder_h)
T_powder_n = normal_map("powder_normal", powder_h, 1.6)
T_smudge_r = grey("smudge_rough", blur(rng.random((S, S)), 26, 26), 0.40, 0.52)
brush_h = blur(rng.random((S, S)), 70, 0.6)
T_brush_n = normal_map("brushed_normal", brush_h, 0.9)
T_brush_r = grey("brushed_rough", brush_h, 0.22, 0.44)
plastic_h = blur(rng.random((S, S)), 1.4, 1.4)
T_plastic_n = normal_map("plastic_normal", plastic_h, 1.0)


def braid():
    """Over-under weave seen on nylon sleeving; u runs along the cable, v around it."""
    y, x = np.mgrid[0:256, 0:256] / 256
    n = 8
    a, b = (x * n + y * n), (x * n - y * n)
    ra, rb = np.abs(np.sin(np.pi * a)), np.abs(np.sin(np.pi * b))
    over = ((np.floor(a) + np.floor(b)) % 2) == 0
    return np.where(over, 0.35 + 0.65 * ra, 0.35 + 0.65 * rb)


_b = braid()
T_braid_n = normal_map("braid_normal", _b, 1.4)
T_braid_c = save_img("braid_color", np.dstack([0.07 + 0.11 * _b] * 3))


def leds():
    """Diffuser brightness: soft hot spots where the LEDs sit, 8 mm apart."""
    y, x = np.mgrid[0:128, 0:128] / 128
    v = 0.62 + 0.38 * (0.5 + 0.5 * np.cos(2 * np.pi * x)) * (0.5 + 0.5 * np.cos(2 * np.pi * y))
    c = np.dstack([v ** 2.6 * 0.05, v ** 1.5 * 0.42, v])
    return save_img("led_emission", c ** (1 / 2.2))


T_led = leds()


def pcb():
    """Black solder mask with faint copper traces, vias and white silkscreen marks."""
    n = 1024
    base = np.zeros((n, n))
    taken = np.zeros((n, n), bool)
    r = random.Random(3)
    for _ in range(900):                       # bundles of parallel traces with one 45 degree jog
        x, y = r.randrange(n), r.randrange(n)
        L1, L2, L3 = r.randrange(30, 170), r.randrange(10, 60), r.randrange(30, 170)
        horiz, sgn = r.random() < 0.5, r.choice((-1, 1))
        path = []
        for k in range(r.randrange(2, 8)):
            px, py = (x, y + k * 10) if horiz else (x + k * 10, y)
            for seg, L in ((0, L1), (1, L2), (2, L3)):
                for _i in range(L):
                    if seg == 1:
                        px, py = (px + 1, py + sgn) if horiz else (px + sgn, py + 1)
                    elif horiz:
                        px += 1
                    else:
                        py += 1
                    path += [((py + (w if horiz else 0)) % n, (px + (0 if horiz else w)) % n) for w in range(4)]
        iy, ix = np.array(path).T
        if not taken[iy, ix].any():            # real traces never cross on one layer
            base[iy, ix] = 1
            for d in range(-9, 10, 3):         # keep a clearance around them
                taken[(iy + d) % n, ix] = taken[iy, (ix + d) % n] = True
    col = np.zeros((n, n, 3))
    col[:] = (0.014, 0.016, 0.019)
    col += base[..., None] * np.array((0.040, 0.047, 0.054))
    yy, xx = np.mgrid[0:n, 0:n]
    for _ in range(420):                       # vias
        x, y = r.randrange(4, n - 4), r.randrange(4, n - 4)
        sl = (slice(y - 4, y + 4), slice(x - 4, x + 4))
        d = np.hypot(xx[sl] - x, yy[sl] - y)
        col[sl][d < 2.6] = (0.10, 0.085, 0.05)
        col[sl][d < 1.2] = (0.004, 0.004, 0.004)
    return save_img("pcb_color", col ** (1 / 2.2)), normal_map("pcb_normal", blur(base, .7, .7), 0.35)


T_pcb_c, T_pcb_n = pcb()


def hexmask():
    """One repeat of a hexagonal hole pattern: sqrt(3) x 1 pitches. Alpha 0 in the holes."""
    w, h = 444, 256
    y, x = np.mgrid[0:h, 0:w]
    x, y = x / w * math.sqrt(3), y / h
    d = np.full(x.shape, 9.0)
    for cx, cy in ((0, 0), (0, 1), (math.sqrt(3), 0), (math.sqrt(3), 1), (math.sqrt(3) / 2, .5)):
        dx, dy = np.abs(x - cx), np.abs(y - cy)
        d = np.minimum(d, np.maximum(dy, dx * math.sqrt(3) / 2 + dy / 2))
    a = np.clip((d - 0.39) * 60, 0, 1)
    return save_img("hexmask", np.dstack([np.full(d.shape, .16)] * 3 + [a]))


T_hex = hexmask() if WEB else None

# ------------------------------------------------------------------ materials: one per real material
MATS, TILE = {}, {}


def mat(name, col, rough=0.5, metal=0.0, tile=0.05, nrm=None, nstr=1.0, rtex=None, ctex=None, etex=None, rtile=None, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for k, v in kw.items():
        b.inputs[k.replace("_", " ")].default_value = v

    def img(im):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = im
        return t
    if nrm:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstr
        nt.links.new(img(nrm).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if rtex:
        sep = nt.nodes.new("ShaderNodeSeparateColor")      # green channel, as glTF expects
        rt = img(rtex)
        if rtile:                                        # roughness varies over a larger area than the grain
            uvn, mp = nt.nodes.new("ShaderNodeUVMap"), nt.nodes.new("ShaderNodeMapping")
            uvn.uv_map = "UVMap"
            mp.inputs["Scale"].default_value = (tile / rtile,) * 3
            nt.links.new(uvn.outputs["UV"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], rt.inputs["Vector"])
        nt.links.new(rt.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
    if ctex:
        t = img(ctex)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if ctex is T_hex:
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if etex:
        nt.links.new(img(etex).outputs["Color"], b.inputs["Emission Color"])
    MATS[name] = m
    TILE[name] = tile
    return name


ICE = (0.07, 0.55, 1.0)
STEEL = mat("Steel_PowderCoat", (0.018, 0.019, 0.021), 0.48, 0.0, 0.04, T_powder_n, 0.5, T_smudge_r, rtile=0.31)
STEELIN = mat("Steel_Interior", (0.034, 0.035, 0.038), 0.5, 0.0, 0.04, T_powder_n, 0.45)
ABS = mat("Plastic_ABS", (0.014, 0.014, 0.016), 0.42, 0.0, 0.012, T_plastic_n, 0.35)
PBT = mat("Plastic_PBT_Fan", (0.020, 0.020, 0.022), 0.52, 0.0, 0.012, T_plastic_n, 0.4)
CONN = mat("Plastic_Nylon_Connector", (0.012, 0.012, 0.013), 0.36)
GUNM = mat("Aluminium_GunmetalAnodised", (0.24, 0.25, 0.27), 0.34, 1.0, 0.05, T_brush_n, 0.4, T_brush_r)
ALU = mat("Aluminium_BlackAnodised", (0.115, 0.119, 0.130), 0.32, 1.0, 0.05, T_brush_n, 0.35, T_brush_r)
SILVER = mat("Aluminium_Silver", (0.72, 0.73, 0.75), 0.28, 1.0, 0.05, T_brush_n, 0.4, T_brush_r)
NICKEL = mat("Steel_Nickel", (0.60, 0.58, 0.55), 0.24, 1.0)
BLKSCREW = mat("Steel_BlackOxide", (0.09, 0.09, 0.095), 0.35, 1.0)
BRASS = mat("Brass", (0.78, 0.53, 0.22), 0.28, 1.0)
GOLD = mat("Gold_Contacts", (0.95, 0.64, 0.25), 0.22, 1.0)
COPPER = mat("Copper", (0.86, 0.42, 0.27), 0.25, 1.0)
PCB = mat("FR4_BlackSolderMask", (0.012, 0.013, 0.015), 0.34, 0.0, 0.115, T_pcb_n, 0.6, None, T_pcb_c, Coat_Weight=0.3)
EPOXY = mat("Epoxy_Chip", (0.016, 0.016, 0.017), 0.5, 0.0, 0.012, T_plastic_n, 0.5)
CAPS = mat("Capacitor_Aluminium", (0.55, 0.56, 0.58), 0.33, 1.0)
CERAMIC = mat("Ceramic_SMD", (0.30, 0.22, 0.15), 0.5)
FINS = mat("Radiator_PaintedFins", (0.015, 0.015, 0.016), 0.45, 0.2)
RUBBER = mat("Rubber", (0.012, 0.012, 0.012), 0.82, 0.0, 0.012, T_plastic_n, 0.6)
BRAID = mat("Nylon_Braid", (0.03, 0.03, 0.03), 0.62, 0.0, 0.012, T_braid_n, 1.0, None, T_braid_c, Sheen_Weight=0.04)
SLEEVE_W = mat("Sleeve_White", (0.62, 0.64, 0.66), 0.68, 0.0, 0.006, T_braid_n, 0.8, Sheen_Weight=0.2)
SLEEVE_K = mat("Sleeve_Black", (0.022, 0.022, 0.024), 0.66, 0.0, 0.006, T_braid_n, 0.8, Sheen_Weight=0.2)
BLADE = mat("Polycarbonate_Frosted", (0.17, 0.20, 0.23) if WEB else (0.55, 0.62, 0.68), 0.38, 0.0, Alpha=1.0,
            Transmission_Weight=0.0 if WEB else 0.55, IOR=1.58)
LED = mat("Acrylic_LED_Diffuser", (0.10, 0.22, 0.32), 0.30, 0.0, 0.008, etex=T_led, Emission_Strength=1.7)
LEDW = mat("LED_White", (0.8, 0.8, 0.8), 0.4, 0.0, Emission_Color=(0.75, 0.9, 1, 1), Emission_Strength=1.6)
ACRYL = mat("Acrylic_Gloss_Black", (0.006, 0.006, 0.008), 0.06, 0.0, Coat_Weight=1.0)
INK = mat("Ink_White", (0.62, 0.63, 0.64), 0.55)
INKG = mat("Ink_Grey", (0.16, 0.165, 0.17), 0.5)
LABEL = mat("Label_Foil", (0.05, 0.052, 0.056), 0.35)
PORTBLUE = mat("Plastic_Port_Blue", (0.01, 0.09, 0.42), 0.4)
PORTRED = mat("Plastic_Port_Teal", (0.0, 0.25, 0.27), 0.4)
FRIT = mat("Glass_PrintedBorder", (0.002, 0.002, 0.002), 0.75, Specular_IOR_Level=0.1)
DARK = mat("Void_Dark", (0.002, 0.002, 0.002), 0.9)
FILTER = mat("Nylon_DustFilter", (0.010, 0.010, 0.011), 0.8, Alpha=0.28 if WEB else 1.0)
if WEB:
    MESH = mat("Steel_Mesh", (0.02, 0.02, 0.022), 0.5, 0.0, 0.006, ctex=T_hex)
else:
    MESH = STEEL
GLASS = mat("Glass_Tempered", (0.80, 0.84, 0.85), 0.0, 0.0, IOR=1.5,
            **({"Alpha": 0.16} if WEB else {"Transmission_Weight": 1.0}))
if WEB:
    MATS[GLASS].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
else:
    # Real panes let straight light through; without this Cycles treats glass as opaque to lamps.
    nt = MATS[GLASS].node_tree
    lp, tr, mx = (nt.nodes.new(n) for n in ("ShaderNodeLightPath", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader"))
    tr.inputs[0].default_value = (0.82, 0.85, 0.86, 1)
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    nt.links.new(nt.nodes["Principled BSDF"].outputs[0], mx.inputs[1])
    nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

# ------------------------------------------------------------------ geometry helpers
GROUP = {}
_current = [None]


def group(name):
    """Start a new assembly: an empty that its parts are parented to."""
    e = GROUP.get(name)
    if not e:
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = 0.02
        scene.collection.objects.link(e)
        GROUP[name] = e
    _current[0] = e
    return e


def box_uv(me, tile, swap=False):
    """Project UVs from the dominant axis, in real metres, so texture grain has one physical size."""
    uv = me.uv_layers.new(name="UVMap") if not me.uv_layers else me.uv_layers[0]
    n = len(me.loops)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    vi = np.empty(n, dtype=np.int64)
    me.loops.foreach_get("vertex_index", vi)
    pn = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", pn)
    pn = np.abs(pn.reshape(-1, 3))
    tot = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", tot)
    ax = np.repeat(pn.argmax(1), tot)
    c = co[vi]
    u = np.where(ax == 0, c[:, 1], c[:, 0])
    v = np.where(ax == 2, c[:, 1], c[:, 2])
    if swap:
        u, v = v, u
    uv.data.foreach_set("uv", np.column_stack([u, v]).ravel() / tile)


def orient(bm):
    """Make every closed piece face outwards. Blender's own recalculation guesses, and guesses wrong on thin plates."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    todo = set(bm.faces)
    flip = []
    while todo:
        st = [todo.pop()]
        isl = []
        while st:
            f = st.pop()
            isl.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g in todo:
                        todo.remove(g)
                        st.append(g)
        o = isl[0].verts[0].co.copy()
        vol = 0.0
        for f in isl:
            c = [v.co - o for v in f.verts]
            for i in range(1, len(c) - 1):
                vol += c[0].dot(c[i].cross(c[i + 1]))
        if vol < 0:
            flip += isl
    if flip:
        bmesh.ops.reverse_faces(bm, faces=flip)


def finish(bm, name, material, bevel=0.0, smooth=True, seg=None, uv=True, swap=False, angle=35, loc=None, weld=False):
    if weld:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    orient(bm)
    if bevel > 0:
        es = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(angle)]
        bmesh.ops.bevel(bm, geom=es, offset=bevel, segments=seg or SEG, profile=0.5, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return wrap(me, name, material, smooth, uv, swap, loc, bevel > 0)


def wrap(me, name, material, smooth=True, uv=True, swap=False, loc=None, weighted=False):
    if smooth:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(42))
    if uv:
        box_uv(me, TILE[material], swap)
    me.materials.append(MATS[material])
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    if _current[0]:
        ob.parent = _current[0]
    if loc:
        ob.location = loc
    if weighted:                     # keeps large flat faces flat while the rounded edges catch light
        ob.modifiers.new("wn", "WEIGHTED_NORMAL").keep_sharp = True
    return ob


def box(name, lo, hi, material, bevel=0.0006, **k):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    lo, hi = Vector(lo), Vector(hi)
    a = Vector(map(min, lo, hi))
    b = Vector(map(max, lo, hi))
    d = b - a
    for v in bm.verts:
        v.co = Vector((a.x + (v.co.x + .5) * d.x, a.y + (v.co.y + .5) * d.y, a.z + (v.co.z + .5) * d.z))
    return finish(bm, name, material, min(bevel, min(d) * 0.45), **k)


def axis_matrix(axis):
    """Rotation that takes local +Z to the given axis, e.g. '-x'."""
    d = {"x": (1, 0, 0), "-x": (-1, 0, 0), "y": (0, 1, 0), "-y": (0, -1, 0), "z": (0, 0, 1), "-z": (0, 0, -1)}[axis]
    return Vector((0, 0, 1)).rotation_difference(Vector(d)).to_matrix().to_4x4()


def lathe(name, prof, material, at=(0, 0, 0), axis="z", n=48, closed=False, **k):
    """Spin a profile [(radius, height), ...] around an axis."""
    if WEB:
        n = max(10, n // 2)
    bm = bmesh.new()
    rings = []
    for r, h in prof:
        if r < 1e-7:
            rings.append([bm.verts.new((0, 0, h))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), h)) for i in range(n)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for p, q in pairs:
        for i in range(n):
            j = (i + 1) % n
            f = [p[i % len(p)], p[j % len(p)], q[j % len(q)], q[i % len(q)]]
            f = list(dict.fromkeys(f))
            if len(f) > 2:
                bm.faces.new(f)
    bm.transform(Matrix.Translation(at) @ axis_matrix(axis))
    return finish(bm, name, material, **k)


def rcyl(r, h, b):
    """Profile of a cylinder with rounded rims."""
    pts = [(0, 0), (r - b, 0)]
    for i in range(1, 4):
        t = math.pi / 2 * i / 3
        pts.append((r - b + b * math.sin(t), b - b * math.cos(t)))
    for i in range(0, 4):
        t = math.pi / 2 * i / 3
        pts.append((r - b + b * math.cos(t), h - b + b * math.sin(t)))
    pts.append((0, h))
    return pts


def cyl(name, at, r, h, material, axis="z", b=0.0004, n=32, **k):
    return lathe(name, rcyl(r, h, min(b, r * .45, h * .45)), material, at, axis, n, **k)


def ring(name, at, r0, r1, h, material, axis="z", b=0.0004, n=64, **k):
    b = min(b, (r1 - r0) * .4, h * .4)
    prof = [(r0 + b, 0), (r1 - b, 0), (r1, b), (r1, h - b), (r1 - b, h), (r0 + b, h), (r0, h - b), (r0, b)]
    return lathe(name, prof, material, at, axis, n, closed=True, **k)


def rrect(cx, cy, w, h, r, n=6):
    """Rounded rectangle outline, counter-clockwise."""
    if r <= 0:
        return [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
    p = []
    for sx, sy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            p.append((cx + sx * (w / 2 - r) + r * math.cos(a), cy + sy * (h / 2 - r) + r * math.sin(a)))
    return p


def circle(cx, cy, r, n=48):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def hexagon(cx, cy, r):
    return [(cx + r * math.cos(math.pi / 3 * i), cy + r * math.sin(math.pi / 3 * i)) for i in range(6)]


# plane matrices: local (u, v, thickness) -> world
PLANES = {
    "xz": Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1))),     # u=x v=z, thickness +y
    "yz": Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))),     # u=y v=z, thickness +x
    "xy": Matrix.Identity(4),                                                   # u=x v=y, thickness +z
}


def sheet(name, plane, pos, thick, outer, holes, material, bevel=0.0003, **k):
    """Flat plate with any holes, extruded, with rounded rims. pos = start of thickness."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    bevel = min(bevel, thick * 0.4)
    cu.extrude = thick / 2 - bevel
    cu.bevel_depth = bevel
    cu.bevel_resolution = 0 if WEB else 1
    cu.offset = -bevel
    for pts in [outer] + list(holes):
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, (u, v) in zip(sp.points, pts):
            p.co = (u, v, 0, 1)
        sp.use_cyclic_u = True
    tmp = bpy.data.objects.new("tmp", cu)
    scene.collection.objects.link(tmp)
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.transform(PLANES[plane] @ Matrix.Translation((0, 0, pos + thick / 2)))
    return finish(bm, name, material, **k)


def perforated(name, plane, pos, rect, material, pitch=0.006, hole=0.78, thick=0.0008, keep=None):
    """Steel sheet punched with hexagonal holes. rect = (u0, v0, u1, v1)."""
    u0, v0, u1, v1 = rect
    bm = bmesh.new()
    if WEB:
        vs = [bm.verts.new((u, v, 0)) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        bm.faces.new(vs)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        uv = me.uv_layers.new(name="UVMap")
        for lp_ in me.loops:
            c = me.vertices[lp_.vertex_index].co
            uv.data[lp_.index].uv = (c.x / (pitch * math.sqrt(3)), c.y / pitch)
        me.transform(PLANES[plane] @ Matrix.Translation((0, 0, pos)))
        return wrap(me, name, MESH, smooth=False, uv=False)
    R = pitch / math.sqrt(3)
    r = R * hole
    chamfer = 0.00015
    nu, nv = int((u1 - u0) / (1.5 * R)), int((v1 - v0) / pitch)
    ou, ov = (u0 + u1) / 2 - (nu - 1) * 1.5 * R / 2, (v0 + v1) / 2 - (nv - 1) * pitch / 2
    for i in range(nu):
        for j in range(nv - (i % 2)):
            cu, cv = ou + i * 1.5 * R, ov + (j + (i % 2) * .5) * pitch
            if keep and not keep(cu, cv):
                continue
            rows = [[bm.verts.new((*p, z)) for p in hexagon(cu, cv, rad)]
                    for rad, z in ((R, thick), (r + chamfer, thick), (r, thick - chamfer), (r, chamfer), (r + chamfer, 0), (R, 0))]
            for a, b in zip(rows, rows[1:]):
                for q in range(6):
                    w = (q + 1) % 6
                    bm.faces.new((a[q], a[w], b[w], b[q]))
    me = bpy.data.meshes.new(name)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.transform(PLANES[plane] @ Matrix.Translation((0, 0, pos)))
    orient(bm)
    bm.to_mesh(me)
    bm.free()
    return wrap(me, name, material, smooth=False)


def catmull(pts, n=10):
    P = [Vector(p) for p in pts]
    P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        a, b, c, d = P[i - 1:i + 3]
        for k in range(n):
            t = k / n
            out.append(.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(P[-2])
    return out


def tube(name, pts, r, material, n=14, sm=10, raw=False):
    """Round cable swept along a smooth path, with UVs that follow it."""
    if WEB:
        n, sm = max(6, n // 2), max(4, sm // 2)
    path = [Vector(p) for p in pts] if raw else catmull(pts, sm)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    T = (path[1] - path[0]).normalized()
    N = T.orthogonal().normalized()
    rings, dist, L = [], [], 0
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        N = (N - t * N.dot(t)).normalized()
        B = t.cross(N)
        if i:
            L += (p - path[i - 1]).length
        dist.append(L)
        rings.append([bm.verts.new(p + r * (math.cos(2 * math.pi * k / n) * N + math.sin(2 * math.pi * k / n) * B)) for k in range(n)])
    around = max(1, round(2 * math.pi * r / TILE[material]))
    for i in range(len(path) - 1):
        for k in range(n):
            j = (k + 1) % n
            f = bm.faces.new((rings[i][k], rings[i][j], rings[i + 1][j], rings[i + 1][k]))
            for lp_, (d, a) in zip(f.loops, ((dist[i], k), (dist[i], k + 1), (dist[i + 1], k + 1), (dist[i + 1], k))):
                lp_[uvl].uv = (d / TILE[material], a / n * around)
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return finish(bm, name, material, uv=False)


def text(name, s, size, at, material, facing="-x", extrude=0.00015, align="CENTER", up=None):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = s
    cu.size = size
    cu.align_x, cu.align_y = align, "CENTER"
    cu.extrude = extrude
    cu.resolution_u = 2 if WEB else 6
    cu.space_character = 1.08
    tmp = bpy.data.objects.new("tmp", cu)
    scene.collection.objects.link(tmp)
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp)
    Z = Vector({"-x": (-1, 0, 0), "x": (1, 0, 0), "y": (0, 1, 0), "-y": (0, -1, 0), "z": (0, 0, 1)}[facing])
    Y = Vector(up or ((0, 0, 1) if facing != "z" else (0, 1, 0)))
    X = Y.cross(Z)
    M = Matrix((X, Y, Z)).transposed().to_4x4()
    me.transform(Matrix.Translation(at) @ M)
    me.materials.clear()
    return wrap(me, name, material, smooth=False)


def instance(objs, M, name):
    """Linked copies of a set of objects (they share mesh data)."""
    for o in objs:
        c = o.copy()
        c.name = f"{name}_{o.name}"
        c.parent = _current[0]
        c.matrix_world = M @ o.matrix_world
        scene.collection.objects.link(c)


# ------------------------------------------------------------------ small hardware
def screw_proto(kind):
    """Pan head screw with a real cross recess; head points to +Z, seat at Z = 0."""
    r, h = {"m3": (0.0030, 0.0018), "m2": (0.0019, 0.0011), "fan": (0.0038, 0.0019)}[kind]
    o = _current[0]
    _current[0] = None
    n = 24
    bm = bmesh.new()
    # head as stacked rings, with a cross-shaped inner ring sunk down
    prof = [(r * .97, 0), (r, h * .25), (r * .93, h * .62), (r * .72, h * .92), (r * .62, h)]
    rows = [[bm.verts.new((a * math.cos(2 * math.pi * i / n), a * math.sin(2 * math.pi * i / n), z)) for i in range(n)] for a, z in prof]

    def cross(i, s, z):
        a = 2 * math.pi * i / n
        k = i % 6
        rad = (0.55 if k == 0 else 0.56 if k in (1, 5) else 0.22) * r * s
        aa = a if k == 0 else (round(i / 6) * math.pi / 2 + (0.26 if k == 1 else -0.26)) if k in (1, 5) else math.pi / 4 + (i // 6) * math.pi / 2 + (k - 3) * .25
        return (rad * math.cos(aa), rad * math.sin(aa), z)
    rows.append([bm.verts.new(cross(i, 1, h * 1.0)) for i in range(n)])
    rows.append([bm.verts.new(cross(i, .8, h * .3)) for i in range(n)])
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rows[-1])
    ob = finish(bm, "proto_" + kind, NICKEL, uv=False)
    ob.hide_render = ob.hide_viewport = True
    _current[0] = o
    return ob


SCREWS = {k: screw_proto(k) for k in ("m3", "m2", "fan")}


def screw(at, axis, kind="m3", material=NICKEL):
    p = SCREWS[kind]
    c = p.copy()
    if material != NICKEL:
        key = p.data.name + material
        c.data = bpy.data.meshes.get(key) or p.data.copy()
        c.data.name = key
        c.data.materials[0] = MATS[material]
    c.hide_render = c.hide_viewport = False
    c.name = "Screw_" + kind
    c.parent = _current[0]
    c.matrix_world = Matrix.Translation(at) @ axis_matrix(axis) @ Matrix.Rotation(random.uniform(0, 1.5), 4, "Z")
    scene.collection.objects.link(c)


def thumbscrew(at, axis):
    n = 48
    M = Matrix.Translation(at) @ axis_matrix(axis)
    bm = bmesh.new()
    prof = [(.0042, 0), (.0042, .001), (.0058, .0014), (.0062, .002), (.0062, .0068), (.0056, .0075), (.0034, .0075), (.0032, .0062)]
    rows = []
    for q, (r, h) in enumerate(prof):
        rows.append([bm.verts.new(((r - (.00045 if q in (3, 4) and i % 2 else 0)) * math.cos(2 * math.pi * i / n),
                                   (r - (.00045 if q in (3, 4) and i % 2 else 0)) * math.sin(2 * math.pi * i / n), h)) for i in range(n)])
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rows[-1])
    bm.transform(M)
    finish(bm, "Thumbscrew", BLKSCREW, uv=False)


# ------------------------------------------------------------------ fan (120 mm), modelled once and shared
def build_fan():
    """Centre at the origin, air leaves through +Z, intake face at -Z. 0.120 x 0.120 x 0.025."""
    keep = _current[0]
    _current[0] = None
    out = []
    H, hw = .120, .0125
    holes = [circle(sx * .0525, sy * .0525, .0022, 12) for sx in (-1, 1) for sy in (-1, 1)]
    n = 48 if WEB else 96
    for z in (-hw, hw - .0036):
        out.append(sheet("fan_flange", "xy", z, .0036, rrect(0, 0, H, H, .007), [circle(0, 0, .0575, n)] + holes, PBT, .0006))
    out.append(lathe("fan_barrel", [(.0575, -hw + .002), (.0592, -hw + .002), (.0592, hw - .002), (.0575, hw - .002)], PBT, n=96, closed=True))
    for sx in (-1, 1):                                       # corner posts and rubber pads
        for sy in (-1, 1):
            out.append(cyl("fan_post", (sx * .0525, sy * .0525, -.009), .0042, .018, PBT, n=16))
            for z, h in ((-hw - .0006, .0012), (hw - .0006, .0012)):
                out.append(sheet("fan_pad", "xy", z, h, rrect(sx * .0525, sy * .0525, .0125, .0125, .004), [circle(sx * .0525, sy * .0525, .0036, 16)], RUBBER, .0003))
    out.append(ring("fan_led", (0, 0, -hw - .0001), .0548, .0576, .0030, LED, b=.0007, n=96))
    # rotor
    out.append(lathe("fan_hub", [(0, -.0098), (.0165, -.0098), (.0192, -.0090), (.0202, -.0072), (.0205, -.004), (.0205, .008), (.0190, .008), (0, .008)], PBT, n=64))
    out.append(cyl("fan_cap", (0, 0, -.0101), .0140, .0012, ALU, n=48, b=.0003))
    bm = bmesh.new()
    NB, nr, nc = 9, (5 if WEB else 12), (4 if WEB else 10)
    for b in range(NB):
        a0 = 2 * math.pi * b / NB
        grid = {}
        for side in (0, 1):
            for i in range(nr + 1):
                t = i / nr
                r = .0195 + t * (.0540 - .0195)
                chord = math.radians(43 - 6 * t)
                sweep = math.radians(26) * t ** 1.4
                pitch = .0125 - .0035 * t
                for j in range(nc + 1):
                    s = j / nc
                    if t > .8:                       # rounded tip corners
                        s = .5 + (s - .5) * (1 - .16 * ((t - .8) / .2) ** 2)
                    a = a0 + sweep + (s - .5) * chord
                    z = (s - .5) * pitch + .0018 * math.sin(math.pi * s)
                    th = (.0014 * math.sin(math.pi * min(1, .06 + s * .9)) ** .5 + .0003) / 2
                    grid[side, i, j] = bm.verts.new((r * math.cos(a), r * math.sin(a), z + (th if side else -th)))
        for i in range(nr):
            for j in range(nc):
                bm.faces.new([grid[0, i, j], grid[0, i, j + 1], grid[0, i + 1, j + 1], grid[0, i + 1, j]])
                bm.faces.new([grid[1, i, j], grid[1, i + 1, j], grid[1, i + 1, j + 1], grid[1, i, j + 1]])
        rim = [(i, 0) for i in range(nr)] + [(nr, j) for j in range(nc)] + [(i, nc) for i in range(nr, 0, -1)] + [(0, j) for j in range(nc, 0, -1)]
        for (i, j), (p, q) in zip(rim, rim[1:] + rim[:1]):
            bm.faces.new([grid[0, i, j], grid[0, p, q], grid[1, p, q], grid[1, i, j]])
    out.append(finish(bm, "fan_blades", BLADE))
    # motor mount and 4 stator struts at the outlet side
    out.append(cyl("fan_motor", (0, 0, .0085), .0200, .0036, PBT, n=48))
    out.append(cyl("fan_sticker", (0, 0, .01205), .0165, .0002, LABEL, n=48, b=.00005))
    for str_, dy, sz in (("VANTA", .0050, .0062), ("F12 PWM", -.0018, .0036), ("DC 12V  0.18A", -.0070, .0026)):
        out.append(text("fan_text", str_, sz, (0, dy, .01228), INK, "z", .00002))
    for k in range(4):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        a = math.radians(45 + 90 * k)
        bm.transform(Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((.0385, 0, .0100)) @ Matrix.Rotation(.12, 4, "Z") @ Matrix.Diagonal((.0400, .0032, .0040, 1)))
        out.append(finish(bm, "fan_strut", PBT, .0006))
    _current[0] = keep
    # merge same-material pieces so each fan is only a handful of meshes
    bpy.context.view_layer.update()
    merged = join_by_material(out, "fan")
    for o in merged:
        o.hide_render = o.hide_viewport = True
    return merged


def join_by_material(objs, name):
    by = {}
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    for o in objs:
        by.setdefault(o.data.materials[0].name, []).append(o)
    res = []
    for m, lst in by.items():
        bm = bmesh.new()
        for o in lst:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            me.transform(o.matrix_world)
            if o.matrix_world.determinant() < 0:
                me.flip_normals()
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
        me = bpy.data.meshes.new(f"{name}_{m}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(MATS[m])
        parent = lst[0].parent
        for o in lst:
            bpy.data.objects.remove(o)
        ob = bpy.data.objects.new(f"{name}_{m}", me)
        ob.parent = parent
        scene.collection.objects.link(ob)
        ob.modifiers.new("wn", "WEIGHTED_NORMAL").keep_sharp = True
        res.append(ob)
    return res


FAN = build_fan()


def fan(name, at, axis, spin=0.0, screws=None):
    c = Matrix.Translation(at) @ axis_matrix(axis)
    if axis == "y":
        c = c @ Matrix.Rotation(math.pi, 4, "Z")       # label the right way up
    for o in FAN:
        k = o.copy()
        k.hide_render = k.hide_viewport = False
        k.name = f"{name}_{o.name}"
        k.parent = _current[0]
        k.matrix_world = c @ (Matrix.Rotation(spin, 4, "Z") if "Polycarb" in o.name else Matrix.Identity(4))
        scene.collection.objects.link(k)


# ================================================================== CASE
# outer shell: x -.115..+.115, y -.225 (mesh face)..+.225 (rear), z .018..+.505
X0, X1, YF, YR, ZB, ZT = -.115, .115, -.225, .225, .018, .505
YC = -.203                                 # steel chassis starts here, front panel clips on in front
SHROUD = .118
TRAY = .085

group("Case")
for sx in (-1, 1):
    for y in (-.150, .165):
        sheet("Foot", "xy", .003, .0152, rrect(sx * .085, y, .030, .060, .012), [], ABS, .002)
        sheet("FootPad", "xy", 0, .0045, rrect(sx * .085, y, .023, .052, .010), [], RUBBER, .0008)

# floor pan with PSU intake
sheet("FloorPan", "xy", ZB, .001, rrect(0, (YC + YR) / 2, .226, YR - YC, .002), [rrect(.030, .145, .120, .120, .006)], STEEL)
perforated("PSU_Filter", "xy", ZB, (-.032, .083, .092, .207), MESH if WEB else STEELIN, .005, .8)

# roof with a radiator opening, covered by a mesh filter in a plastic frame
roof_open = rrect(-.012, .075, .130, .276, .006)
IO_Y = -.150
io_holes = [circle(-.062, IO_Y, .0082, 40), rrect(-.034, IO_Y, .0136, .0062, .0008), rrect(-.010, IO_Y, .0136, .0062, .0008),
            rrect(.012, IO_Y, .0094, .0036, .0017), circle(.030, IO_Y, .0022, 20), circle(.045, IO_Y, .0016, 16)]
# IO holes are listed along x; the strip sits on the front edge of the roof
sheet("Roof", "xy", ZT - .0012, .0012, rrect(0, (YC + YR) / 2, .230, YR - YC, .0025), [roof_open] + io_holes, STEEL, .0005)
for sx in (-1, 1):
    box("RoofFlange", (sx * .1148, YC, ZT - .012), (sx * .1138, YR, ZT - .0008), STEEL, .0003)
perforated("RoofMesh", "xy", ZT + .0004, (-.080, -.067, .056, .217), STEEL, .0045, .78, .0007)
sheet("RoofMeshFrame", "xy", ZT - .0002, .0026, rrect(-.012, .075, .146, .292, .008), [rrect(-.012, .075, .1335, .2795, .005)], ABS, .0008)

# rear panel: IO cutout, fan grille, slot area, PSU cutout
FAN_R = (-.030, .372)
PSU_C = (.030, .064)
IO_RECT = (.0555, .3515, .043, .159)         # centre x, centre z, w, h
SLOT0 = .2510                               # height of the first expansion slot
rear_holes = [rrect(IO_RECT[0], IO_RECT[1], IO_RECT[2], IO_RECT[3], .001), rrect(PSU_C[0], PSU_C[1], .142, .080, .003),
              circle(*FAN_R, .0585, 72)]
for k in range(7):
    rear_holes.append(rrect(.0065, SLOT0 - .003 - k * .02032, .095, .0135, .001))
for sx in (-1, 1):
    for sz in (-1, 1):
        rear_holes.append(circle(FAN_R[0] + sx * .0525, FAN_R[1] + sz * .0525, .0023, 14))
sheet("RearPanel", "xz", YR - .001, .001, rrect(0, (ZB + ZT) / 2, .228, ZT - ZB - .002, .002), rear_holes, STEEL)
perforated("RearFanGrille", "xz", YR - .0012, (FAN_R[0] - .060, FAN_R[1] - .060, FAN_R[0] + .060, FAN_R[1] + .060), STEEL, .0062, .84, .0009,
           keep=lambda u, v: math.hypot(u - FAN_R[0], v - FAN_R[1]) < .0600)
for z in (.070, .455):
    for x in (-.1085, .1085):
        thumbscrew((x, YR + .0002, z), "y")
        box("PanelTab", (x - .0055, YR - .0002, z - .011), (x + .0055, YR + .0008, z + .011), STEEL, .0004)

# front steel frame behind the plastic front
sheet("FrontChassis", "xz", YC, .001, rrect(0, (ZB + ZT) / 2, .226, ZT - ZB - .003, .002),
      [circle(0, .185 + i * .1205, .0578, 64) for i in range(3)] + [rrect(0, .072, .16, .07, .006)], STEELIN)

# corner posts, so the shell reads as folded sheet
for x in (-.1110, .1125):          # left posts sit behind the glass, whose inner face is at -.1115
    s = 1 if x > 0 else -1
    box("PostFront", (x, YC, ZB), (x - s * .012, YC + .0012, ZT - .002), STEELIN, .0003)
    box("PostFrontLip", (x, YC, ZB), (x - s * .001, YC + .016, ZT - .002), STEELIN, .0003)
    box("PostRearLip", (x, YR - .016, ZB), (x - s * .001, YR, ZT - .002), STEELIN, .0003)
    box("SillBottom", (x, YC, ZB), (x - s * .001, YR, ZB + .012), STEELIN, .0003)

# tray with grommets and an opening behind the CPU
slots = [rrect(-.058, z, .026, .062, .010) for z in (.175, .275, .375)]
top_slots = [rrect(y, .4505, .040, .014, .006) for y in (.165, .060)]
sheet("Tray", "yz", TRAY, .001, rrect((YC + YR) / 2, (SHROUD + ZT) / 2, YR - YC - .004, ZT - SHROUD - .006, .002), slots + top_slots, STEELIN)
for y, z, w, h, r in [(-.058, z, .026, .062, .010) for z in (.175, .275, .375)] + [(y, .4505, .040, .014, .006) for y in (.165, .060)]:
    sheet("Grommet", "yz", TRAY - .0022, .0054, rrect(y, z, w + .006, h + .006, r + .003), [rrect(y, z, w - .003, h - .003, r - .0015)], RUBBER, .0011)
    sheet("GrommetFlap", "yz", TRAY + .0002, .0006, rrect(y, z, w - .002, h - .002, r - .001), [], RUBBER, .0002)
    if h > .03:
        for q in range(-4, 5):
            box("GrommetSlit", (TRAY - .0001, y - w / 2 + .003, z + q * .0058 - .0002), (TRAY + .0002, y + w / 2 - .003, z + q * .0058 + .0002), DARK, 0)
for z in (.150, .225, .325, .43):            # cable tie anchors pressed out of the tray
    box("TieAnchor", (TRAY - .003, -.098, z - .004), (TRAY, -.086, z + .004), STEELIN, .001)

# PSU shroud, with vents and an opening for the GPU cable
vent = [rrect(-.055 + 0 * i, .060 + i * .012, .070, .005, .0024) for i in range(9)]
sheet("ShroudTop", "xy", SHROUD - .001, .001, rrect(-.0135, (YC + .030 + YR) / 2, .195, YR - YC - .034, .002), vent + [rrect(.050, -.090, .040, .070, .008)], STEELIN)
box("ShroudSide", (-.1105, YC + .032, ZB + .001), (-.1095, YR - .002, SHROUD - .0003), STEELIN, .0003)
box("ShroudFold", (-.1108, YC + .032, SHROUD - .0016), (-.1090, YR - .002, SHROUD), STEELIN, .0007)
sheet("ShroudGrommet", "xy", SHROUD - .002, .0042, rrect(.050, -.090, .046, .076, .010), [rrect(.050, -.090, .037, .067, .007)], RUBBER, .0011)
text("ShroudMark", "VANTA", .020, (-.1106, -.105, .068), INKG)

# 2.5 inch SSD on the tray in front of the motherboard
SY, SZ = -.1360, .3050
box("SSD_Sled", (TRAY, SY - .0365, SZ - .0530), (TRAY - .0022, SY + .0365, SZ + .0530), STEELIN, .0006)
box("SSD_Body", (TRAY - .0022, SY - .0349, SZ - .0500), (TRAY - .0092, SY + .0349, SZ + .0500), GUNM, .0010)
sheet("SSD_Label", "yz", TRAY - .0094, .0003, rrect(SY, SZ, .056, .078, .002), [], LABEL, .00005)
text("SSD_Text", "VANTA", .0110, (TRAY - .00945, SY, SZ + .0200), INK)
text("SSD_Text2", "SSD  2 TB", .0062, (TRAY - .00945, SY, SZ + .0060), INK)
text("SSD_Text3", "SATA 6 Gb/s   5V  1.2A", .0032, (TRAY - .00945, SY, SZ - .0270), INK)
for sy_ in (-1, 1):
    for sz_ in (-1, 1):
        screw((TRAY - .0093, SY + sy_ * .0315, SZ + sz_ * .0460), "-x", "m2")

# right side panel
box("SidePanelRight", (.1140, YC + .001, ZB + .003), (.1150, YR - .001, ZT - .0125), STEEL, .0004)

group("GlassPanel")
g_y0, g_y1, g_z0, g_z1 = YC + .001, YR - .001, ZB + .003, ZT - .0125
sheet("Glass", "yz", -.1155, .004, rrect((g_y0 + g_y1) / 2, (g_z0 + g_z1) / 2, g_y1 - g_y0, g_z1 - g_z0, .004), [], GLASS, .0007)
sheet("GlassBorder", "yz", -.11145, .00012, rrect((g_y0 + g_y1) / 2, (g_z0 + g_z1) / 2, g_y1 - g_y0 - .001, g_z1 - g_z0 - .001, .0035),
      [rrect((g_y0 + g_y1) / 2, (g_z0 + g_z1) / 2, g_y1 - g_y0 - .024, g_z1 - g_z0 - .024, .005)], FRIT, .00001)

# ---------------- front panel
group("FrontPanel")
sheet("FrontFrame", "xz", YF, .0215, rrect(0, (ZB + ZT) / 2, .230, ZT - ZB, .009), [rrect(0, (ZB + ZT) / 2, .206, ZT - ZB - .024, .005)], ABS, .0022)
perforated("FrontMesh", "xz", YF + .0032, (-.1045, ZB + .011, .1045, ZT - .011), STEEL, .0052, .80, .0009)
perforated("FrontDustFilter", "xz", YF + .012, (-.1035, ZB + .012, .1035, ZT - .012), FILTER, .0030, .80, .0004) if not WEB else box("FrontDustFilter", (-.1035, YF + .012, ZB + .012), (.1035, YF + .0122, ZT - .012), FILTER, 0)
box("FrontBadge", (-.015, YF + .0020, .0365), (.015, YF + .0036, .0445), ALU, .0006)
text("FrontBadgeText", "VANTA", .0062, (0, YF + .0019, .0405), INK, "-y")

# ---------------- top IO: power button, 2x USB-A, USB-C, audio, reset
group("TopIO")
ring("PowerRing", (-.062, IO_Y, ZT - .001), .0068, .0080, .0014, LEDW, b=.0003)
cyl("PowerButton", (-.062, IO_Y, ZT - .004), .0066, .0050, ALU, n=64, b=.0006)
for x in (-.034, -.010):
    box("USB_A_Shell", (x - .0066, IO_Y - .0029, ZT - .014), (x + .0066, IO_Y + .0029, ZT - .0045), DARK, 0)
    sheet("USB_A_Rim", "xy", ZT - .010, .0094, rrect(x, IO_Y, .0134, .0060, .0007), [rrect(x, IO_Y, .0124, .0050, .0004)], NICKEL, .00015)
    box("USB_A_Tongue", (x - .0056, IO_Y + .0002, ZT - .012), (x + .0056, IO_Y + .0020, ZT - .0022), PORTBLUE, .0003)
    for q in range(4):
        box("USB_A_Pin", (x - .0042 + q * .0025, IO_Y - .0001, ZT - .010), (x - .0032 + q * .0025, IO_Y + .0003, ZT - .003), GOLD, .0001)
sheet("USB_C_Rim", "xy", ZT - .008, .0076, rrect(.012, IO_Y, .0092, .0034, .0016), [rrect(.012, IO_Y, .0084, .0026, .0012)], NICKEL, .00012)
box("USB_C_Tongue", (.0088, IO_Y - .00035, ZT - .008), (.0152, IO_Y + .00035, ZT - .0014), CONN, .0002)
box("USB_C_Void", (.0076, IO_Y - .0015, ZT - .009), (.0164, IO_Y + .0015, ZT - .0068), DARK, 0)
ring("AudioRing", (.030, IO_Y, ZT - .006), .0017, .0022, .0060, NICKEL, b=.0001, n=32)
cyl("AudioVoid", (.030, IO_Y, ZT - .007), .0018, .0015, DARK, n=20)
cyl("ResetButton", (.045, IO_Y, ZT - .003), .0014, .0032, ABS, n=20, b=.0003)
for x, s in ((-.022, "USB"), (.012, "C"), (.030, "AUDIO"), (.045, "RST")):
    text("IO_Label", s, .0030, (x, IO_Y - .0085, ZT + .00005), INKG, "z", .00003)

# ================================================================== MOTHERBOARD
group("Motherboard")
BX = .0785                                  # board back face; components grow towards -X
F = BX - .0016                              # component side
B_Y0, B_Y1, B_Z0, B_Z1 = -.029, .215, .130, .435
standoffs = [(y, z) for y in (.206, .049, -.022) for z in (.425, .268, .140)]
sheet("PCB", "yz", F, .0016, rrect((B_Y0 + B_Y1) / 2, (B_Z0 + B_Z1) / 2, B_Y1 - B_Y0, B_Z1 - B_Z0, .003), [circle(y, z, .0019, 16) for y, z in standoffs], PCB, .0003)
for y, z in standoffs:
    cyl("Standoff", (BX, y, z), .0028, TRAY - BX, BRASS, "x", n=6)
    ring("ScrewPad", (F - .00005, y, z), .0019, .0040, .0001, SILVER, "x", n=24)
    screw((F - .0001, y, z), "-x")


def on_board(name, y, z, w, h, d, material, bevel=.0004, **k):
    """Block sitting on the board: w along Y, h along Z, d out of the board."""
    return box(name, (F - d, y - w / 2, z - h / 2), (F, y + w / 2, z + h / 2), material, bevel, **k)


CPU = (.118, .352)
RAM_Y = [.0640, .0545, .0450, .0355]
# VRM heatsinks: finned blocks joined by a heatpipe
on_board("VRM_BaseLeft", .176, .357, .022, .100, .010, ALU, .001, swap=True)
for i in range(9):
    on_board("VRM_Fin", .176, .313 + i * .011, .020, .0068, .026, GUNM, .0009)
on_board("VRM_BaseTop", .112, .417, .088, .018, .010, ALU, .001)
for i in range(8):
    on_board("VRM_FinTop", .0735 + i * .011, .417, .0068, .017, .022, GUNM, .0009)
tube("VRM_Heatpipe", [(F - .006, .176, .395), (F - .006, .176, .408), (F - .006, .170, .4165), (F - .006, .150, .417)], .003, COPPER)
# IO cover
sheet("IO_Cover", "yz", F - .036, .036, [(.190, .272), (.2145, .272), (.2145, .4335), (.166, .4335), (.166, .418), (.190, .400)], [], ABS, .0016)
box("IO_CoverInlay", (F - .0366, .1945, .285), (F - .0355, .2105, .395), ALU, .0004, swap=True)
text("IO_CoverText", "VANTA  X9", .0080, (F - .0367, .2025, .340), INK, "-x", up=(0, 1, 0))
box("IO_CoverLED", (F - .0364, .1905, .285), (F - .0352, .1922, .395), LED, .0004)
# chokes and capacitors around the socket
for i in range(9):
    on_board("Choke", .1575, .3135 + i * .0098, .0085, .0085, .0065, EPOXY, .0008)
for i in range(7):
    on_board("ChokeTop", .0850 + i * .0098, .4000, .0085, .0085, .0065, EPOXY, .0008)
for i in range(8):
    cyl("Cap", (F, .1475, .3150 + i * .0105), .0028, .0085, CAPS, "-x", n=24, b=.0005)
for i in range(6):
    cyl("Cap", (F, .0890 + i * .0098, .3905), .0028, .0085, CAPS, "-x", n=24, b=.0005)
# DIMM slots and RAM
for i, y in enumerate(RAM_Y):
    on_board("DIMM_Slot", y, .352, .0066, .142, .0080, CONN, .0006)
    for s in (-1, 1):
        on_board("DIMM_Latch", y, .352 + s * .0725, .0060, .0070, .0150, CONN, .0012)

group("RAM")
for i, y in enumerate(RAM_Y):
    a, b = F - .0052, F - .0052 - .036
    box("RAM_PCB", (a, y - .0006, .352 - .0665), (b + .004, y + .0006, .352 + .0665), PCB, .0002)
    for s in (-1, 1):                        # two folded spreader plates with a stepped top edge
        pr = [(-.0655, .006), (.0655, .006), (.0655, .030), (.058, .0345), (.024, .0345), (.019, .0315), (-.019, .0315), (-.024, .0345), (-.058, .0345), (-.0655, .030)]
        o = sheet("RAM_Spreader", "xy", 0, .0011, pr, [], GUNM, .0003, uv=False)
        o.data.transform(Matrix(((0, -1, 0, a), (0, 0, s, y + s * .0022), (1, 0, 0, .352), (0, 0, 0, 1))))
        bm = bmesh.new()
        bm.from_mesh(o.data)
        orient(bm)
        bm.to_mesh(o.data)
        bm.free()
        box_uv(o.data, TILE[GUNM], True)
        for q in (-.048, .048):
            box("RAM_Groove", (a - .010, y + s * .00325, .352 + q - .012), (a - .027, y + s * .00345, .352 + q + .012), ABS, .0001) if i in (0, 3) else None
    sheet_pts = .1300
    box("RAM_LightBar", (b + .0040, y - .0026, .352 - sheet_pts / 2), (b - .0028, y + .0026, .352 + sheet_pts / 2), LED, .0014)
    box("RAM_EndCapA", (a - .024, y - .0034, .352 + .0640), (b - .0022, y + .0034, .352 + .0668), ABS, .0006)
    box("RAM_EndCapB", (a - .024, y - .0034, .352 - .0640), (b - .0022, y + .0034, .352 - .0668), ABS, .0006)

group("Motherboard")
# 24-pin, CPU power, SATA, front USB, fan headers
on_board("ATX24_Socket", -.0185, .357, .0110, .0530, .0125, CONN, .0006)
for q in range(2):
    on_board("EPS_Socket", .158 - q * .023, .4305, .0195, .0095, .0125, CONN, .0005)
for q in range(3):
    on_board("SATA_Socket", -.0220, .168 + q * .0165, .0125, .0145, .0085, CONN, .0006)
on_board("USB3_Header", -.0200, .3150, .0095, .0220, .0100, CONN, .0006)
for y, z in ((.020, .4295), (.004, .4295), (-.020, .3950)):
    on_board("FanHeader", y, z, .0102, .0035, .0035, CONN, .0003)
    for q in range(4):
        cyl("Pin", (F, y - .0038 + q * .00254, z + .0008), .00032, .0060, GOLD, "-x", n=8, b=.0001)
# M.2 heatsinks and chipset
on_board("M2_Heatsink_Top", .0750, .2800, .1120, .0170, .0100, GUNM, .0012)
for q in range(4):
    on_board("M2_TopGroove", .0400 + q * .0032, .2800, .0010, .0172, .0101, DARK, 0)
screw((F - .0101, .0255, .2800), "-x", "m2")
on_board("M2_Heatsink_Low", .0900, .1960, .1000, .0230, .0100, GUNM, .0012)
screw((F - .0101, .0450, .1960), "-x", "m2")
sheet("Chipset_Heatsink", "yz", F - .0110, .0110, [(-.008, .150), (.034, .150), (.034, .186), (.024, .212), (-.008, .212)], [], GUNM, .0014)
box("Chipset_Line", (F - .0113, -.004, .1810), (F - .0108, .028, .1826), LED, .0003)
text("Chipset_Text", "X9", .0140, (F - .0112, .012, .166), INK)
# PCIe slots
SLOTZ = .2560


def pcie(z, length, reinforced):
    on_board("PCIe_Slot", .1660 - length / 2 - .002, z, length, .0075, .0110, CONN, .0005)
    if reinforced:
        for s in (-1, 1):
            on_board("PCIe_Armour", .1640 - length / 2, z + s * .0040, length + .001, .0006, .0112, NICKEL, .0002)
    on_board("PCIe_Contacts", .1640 - length / 2, z, length - .006, .0016, .01105, DARK, 0)


pcie(SLOTZ, .089, True)
pcie(.1560, .089, False)
pcie(.1380, .025, False)
# coin cell, audio capacitors, chips and scattered SMD parts
cyl("CMOS_Holder", (F, .1300, .2200), .0112, .0035, CONN, "-x", n=48)
cyl("CMOS_Cell", (F - .0030, .1300, .2200), .0100, .0014, SILVER, "-x", n=48, b=.0004)
for i in range(6):
    cyl("AudioCap", (F, .1960, .1480 + i * .0085), .0032, .0090, BRASS if i % 2 else CAPS, "-x", n=24, b=.0005)
on_board("AudioChip", .1800, .1600, .0095, .0095, .0011, EPOXY, .0002)
on_board("LAN_Chip", .1800, .2300, .0080, .0080, .0011, EPOXY, .0002)
on_board("SuperIO", .0100, .2350, .0120, .0120, .0014, EPOXY, .0002)
on_board("BIOS_Chip", .0100, .2580, .0052, .0052, .0016, EPOXY, .0002)
busy = [(CPU[0], CPU[1], .046, .046)]
smd = []
r_ = random.Random(11)
for zone in ((.140, .160, .30, .40), (.075, .088, .30, .39), (-.026, .028, .285, .43), (.030, .195, .205, .258), (.040, .200, .135, .185), (.095, .140, .30, .318)):
    for _ in range(46):
        y, z = r_.uniform(*zone[:2]), r_.uniform(*zone[2:])
        if any(abs(y - a) < .0024 and abs(z - b) < .0024 for a, b in smd):
            continue
        smd.append((y, z))
bms = {m: bmesh.new() for m in (CERAMIC, EPOXY, SILVER)}
for i, (y, z) in enumerate(smd):
    w, h = (.0010, .0018) if i % 2 else (.0018, .0010)
    m = CERAMIC if i % 3 else EPOXY
    for mm, a, b, d in ((m, w, h, .0007), (SILVER, w * (1 if i % 2 else 1.35), h * (1.35 if i % 2 else 1), .0005)):
        bmesh.ops.create_cube(bms[mm], size=1, matrix=Matrix.Translation((F - d / 2, y, z)) @ Matrix.Diagonal((d, a, b, 1)))
for m, bm in bms.items():
    finish(bm, "SMD_" + m, m, 0 if WEB else .00012, seg=1)
for s, y, z, sz in (("DIMM_A1", .0020, .2790, .0030), ("ATX_PWR", -.0095, .3250, .0030), ("CPU_FAN", .0200, .4245, .0028), ("PCIEX16_1", .0550, .2667, .0028), ("VANTA X9 DDR5", .0050, .2460, .0042)):
    text("Silk", s, sz, (F - .00002, y, z), INK, "-x", .00003)

# rear IO plate and ports
group("RearIO")
IOX, IOZ = IO_RECT[:2]
ports = []            # (x, z, w, h, kind)
for i in range(4):
    ports += [(IOX - .007, .288 + i * .0165, .0132, .0058, PORTBLUE if i < 2 else PORTRED), (IOX - .007, .2955 + i * .0165, .0132, .0058, PORTBLUE if i < 2 else PORTRED)]
port_holes = [rrect(x, z, w, h, .0005) for x, z, w, h, _ in ports]
port_holes += [rrect(IOX - .007, .364, .0092, .0034, .0016), rrect(IOX - .007, .371, .0092, .0034, .0016), rrect(IOX - .007, .388, .0150, .0055, .0006),
               rrect(IOX - .007, .400, .0162, .0058, .0006), rrect(IOX + .011, .295, .0150, .0130, .0006), circle(IOX + .011, .392, .0030, 24), circle(IOX + .011, .404, .0030, 24)]
jacks = [(IOX + (.011 if c else -.007) * 1.0, .412 + 0 * c + r * .0, c) for r in range(1) for c in range(2)]
aud = [(IOX + dx, dz) for dx in (.004, .016) for dz in (.318, .331, .344)]
port_holes += [circle(x, z, .0040, 28) for x, z in aud]
sheet("IO_Shield", "xz", YR - .0022, .0010, rrect(IOX, IOZ, .0425, .1585, .001), port_holes, ALU, .0002)
for x, z, w, h, m in ports:
    sheet("RearUSB_Rim", "xz", YR - .012, .0110, rrect(x, z, w - .0002, h - .0002, .0004), [rrect(x, z, w - .0012, h - .0012, .0003)], NICKEL, .0001)
    box("RearUSB_Tongue", (x - .0055, YR - .012, z + .0002), (x + .0055, YR - .0028, z + .0020), m, .0002)
box("RearIO_Void", (IOX - .020, YR - .0135, .274), (IOX + .020, YR - .0118, .428), DARK, 0)
for z in (.364, .371):
    sheet("RearUSBC_Rim", "xz", YR - .010, .0090, rrect(IOX - .007, z, .0091, .0033, .0015), [rrect(IOX - .007, z, .0083, .0025, .0011)], NICKEL, .0001)
    box("RearUSBC_Tongue", (IOX - .0102, YR - .010, z - .0003), (IOX - .0038, YR - .0024, z + .0003), CONN, .0001)
for z, w in ((.388, .0150), (.400, .0162)):
    sheet("Video_Rim", "xz", YR - .010, .0088, rrect(IOX - .007, z, w - .0002, .0053, .0005), [rrect(IOX - .007, z, w - .0012, .0043, .0004)], NICKEL, .0001)
    box("Video_Tongue", (IOX - .007 - w * .36, YR - .010, z - .0006), (IOX - .007 + w * .36, YR - .0028, z + .0006), CONN, .0001)
sheet("LAN_Rim", "xz", YR - .012, .0110, rrect(IOX + .011, .295, .0148, .0128, .0005), [rrect(IOX + .011, .2945, .0118, .0092, .0004)], NICKEL, .0002)
for q in range(8):
    box("LAN_Pin", (IOX + .0070 + q * .00110, YR - .010, .2972), (IOX + .0075 + q * .00110, YR - .004, .2977), GOLD, .0001)
for z in (.392, .404):
    ring("WiFi_Nut", (IOX + .011, YR - .003, z), .0021, .0031, .0070, GOLD, "y", n=32, b=.0002)
    cyl("WiFi_Pin", (IOX + .011, YR - .004, z), .0005, .0060, GOLD, "y", n=10)
for i, (x, z) in enumerate(aud):
    ring("Audio_Ring", (x, YR - .010, z), .0018, .0038, .0098, (NICKEL if i else GOLD), "y", n=32, b=.0004)

for str_, x, z in (("DP / HDMI", IOX - .007, .4075), ("USB-C 20G", IOX - .007, .3785), ("USB 10G", IOX - .007, .3535), ("LAN 2.5G", IOX + .0105, .3055), ("WI-FI 7", IOX + .0110, .4120), ("AUDIO", IOX + .0100, .3520)):
    text("Port_Label", str_, .0026, (x, YR - .00115, z), INK, "y", .00003)

# ================================================================== CPU COOLER
group("Cooler")
on_board("Socket_Frame", CPU[0], CPU[1], .0600, .0600, .0050, BLKSCREW, .0010)
on_board("Pump_Coldplate", CPU[0], CPU[1], .0540, .0540, .0090, COPPER, .0008)
for sy in (-1, 1):
    for sz in (-1, 1):
        y, z = CPU[0] + sy * .0385, CPU[1] + sz * .0385
        o = box("Pump_Arm", (-.0085, -.0045, -.0013), (.0165, .0045, .0013), BLKSCREW, .0008)
        o.matrix_world = Matrix.Translation((F - .0125, y, z)) @ Matrix((( 0, 0, -1, 0), (-sy * .7071, sz * .7071, 0, 0), (-sz * .7071, -sy * .7071, 0, 0), (0, 0, 0, 1)))
        cyl("Pump_Post", (F, y, z), .0022, .0115, NICKEL, "-x", n=20)
        lathe("Pump_Nut", [(0, 0), (.0048, 0), (.0050, .0004), (.0050, .0056), (.0042, .0066), (0, .0066)], NICKEL, (F - .0138, y, z), "-x", 24)
PX = F - .0090
lathe("Pump_Body", [(.0290, 0), (.0325, .0010), (.0335, .0030), (.0335, .0290), (.0325, .0305), (.0, .0305)], ABS, (PX, *CPU), "-x", 96)
ring("Pump_LightRing", (PX - .0300, *CPU), .0290, .0333, .0030, LED, "-x", .0008, 96)
ring("Pump_MetalRing", (PX - .0328, *CPU), .0295, .0350, .0080, ALU, "-x", .0012, 96)
lathe("Pump_Cap", [(.0, 0), (.0296, 0), (.0296, .0072), (.0290, .0080), (.0, .0082)], ACRYL, (PX - .0328, *CPU), "-x", 96)
CAPX = PX - .0328 - .0083
ring("Pump_Dial", (CAPX + .0001, *CPU), .0205, .0211, .0002, LEDW, "-x", .00005, 96)
for q in range(40):
    if q % 40 > 29:
        continue
    a = math.radians(225 - q * 9)
    o = box("Pump_Tick", (-.0001, -.00025, -.0010), (.0001, .00025, .0010), LEDW if q < 14 else INKG, 0)
    o.matrix_world = Matrix.Translation((CAPX, CPU[0] - math.cos(a) * .0238, CPU[1] + math.sin(a) * .0238)) @ Matrix.Rotation(-(math.pi / 2 - a) * -1, 4, "X")
text("Pump_Temp", "42°", .0170, (CAPX, CPU[0] - .0012, CPU[1] + .0015), LEDW)
text("Pump_Unit", "CPU", .0048, (CAPX, CPU[0], CPU[1] - .0115), INKG)

# radiator 240 under the roof, tanks at both ends
RX, RY0, RY1 = -.012, -.062, .215
RZ1 = ZT - .0025
RZ0 = RZ1 - .027
for y0, y1 in ((RY0, RY0 + .020), (RY1 - .014, RY1)):
    box("Rad_Tank", (RX - .060, y0, RZ0), (RX + .060, y1, RZ1), FINS, .003)
for s in (-1, 1):
    box("Rad_Side", (RX + s * .060, RY0 + .018, RZ0), (RX + s * .0588, RY1 - .012, RZ1), FINS, .0004)
nt_ = 12
for i in range(nt_):
    x = RX - .0545 + i * .109 / (nt_ - 1)
    box("Rad_Tube", (x - .0010, RY0 + .018, RZ0 + .003), (x + .0010, RY1 - .012, RZ1 - .003), FINS, .0005)
bm = bmesh.new()                              # louvred fin stock as a zig-zag ribbon between tubes
step = .0016 if not WEB else .006
for i in range(nt_ - 1):
    xa, xb = RX - .0545 + i * .109 / (nt_ - 1) + .001, RX - .0545 + (i + 1) * .109 / (nt_ - 1) - .001
    y, k, prev = RY0 + .020, 0, None
    while y < RY1 - .014:
        x = xa if k % 2 else xb
        cur = (bm.verts.new((x, y, RZ0 + .0035)), bm.verts.new((x, y, RZ1 - .0035)))
        if prev:
            bm.faces.new((prev[0], cur[0], cur[1], prev[1]))
        prev, k, y = cur, k + 1, y + step
finish(bm, "Rad_Fins", FINS, smooth=False)
for i in range(2):
    fan(f"RadFan{i}", (RX, .018 + i * .1205, RZ0 - .0133), "z", .3 + i)
# tubes from the pump to the front tank
for k, x in enumerate((RX + .022, RX - .012)):
    fz, fy = RZ0, RY0 + .0085
    cyl("Fitting", (x, fy, fz), .0078, .0100, ALU, "-z", n=48, b=.0008)
    ring("Fitting_Collar", (x, fy, fz - .019), .0060, .0080, .0100, ABS, "z", n=48, b=.0008)
    pz = CPU[1] + (.0100 if k else -.0100)
    px, py = F - .0270, .0765
    cyl("Pump_Port", (px, .0870, pz), .0064, .0110, ALU, "-y", n=48, b=.0008)
    cyl("Pump_Elbow", (px + .0070, py, pz), .0066, .0215, ALU, "-x", n=48, b=.0016)
    ring("Pump_Collar", (px - .0135, py, pz), .0058, .0073, .0095, ABS, "-x", n=48, b=.0008)
    tube("Coolant_Tube", [(px - .010, py, pz), (px - .0260, py - .0010, pz), (px - .0400, py - .0130, pz + .0005), (px - .0450, .0380, pz + .002),
                          ((px - .045 + x) / 2, -.0060, pz + .010), (x + .001, -.0420, pz + (.034 if k else .046)), (x, fy - .0005, fz - .030), (x, fy, fz - .018), (x, fy, fz - .008)], .0061, BRAID, n=24, sm=16)

# ================================================================== FANS
group("Fans")
for i in range(3):
    fan(f"FrontFan{i}", (0, YC + .0010 + .0133, .185 + i * .1205), "y", .4 * i)
fan("RearFan", (FAN_R[0], YR - .0018 - .0133, FAN_R[1]), "y", .2)
for sx in (-1, 1):
    for sz in (-1, 1):
        screw((FAN_R[0] + sx * .0525, YR + .0001, FAN_R[1] + sz * .0525), "y", "fan", BLKSCREW)
    for i in range(3):
        for sz in (-1, 1):
            screw((sx * .0525, YC - .0001, .185 + i * .1205 + sz * .0525), "-y", "fan", BLKSCREW)

# ================================================================== GRAPHICS CARD (hangs from the x16 slot, fans down)
group("GPU")
GZ1 = SLOTZ + .0085                         # top of the backplate
GZ0 = GZ1 - .060
GXI, GXO = .0600, -.0720                    # side near the board, side near the glass
GY1, GY0 = YR - .010, -.095
box("GPU_PCB", (GXI + .002, GY0 + .060, SLOTZ - .0008), (GXO + .012, GY1, SLOTZ + .0008), PCB, .0003)
box("GPU_EdgeConnector", (F - .0095, .1620, SLOTZ - .0008), (GXI + .004, .0770, SLOTZ + .0008), PCB, .0002)
for s in (-1, 1):
    for q in range(40):
        box("GPU_Finger", (F - .0112, .1600 - q * .0020, SLOTZ + s * .00082), (F - .0180 + .0035, .1587 - q * .0020, SLOTZ + s * .00090), GOLD, 0) if not WEB else None
bp_vents = [rrect(-.006, GY0 + .018 + i * .0062, .088, .0032, .0015) for i in range(9)]
sheet("GPU_Backplate", "xy", GZ1 - .0016, .0016, [(GXO + .001, GY0 + .008), (GXO + .009, GY0), (GXI - .004, GY0), (GXI, GY0 + .004), (GXI, GY1 - .002), (GXO + .001, GY1 - .002)], bp_vents, ALU, .0004)
for x in (GXO + .012, GXI - .010):
    for y in (GY0 + .082, .060, .130, GY1 - .012):
        screw((x, y, GZ1), "z", "m2", BLKSCREW)
for sx in (-1, 1):
    for sy in (-1, 1):
        screw((-.004 + sx * .024, .108 + sy * .024, GZ1), "z", "m3", NICKEL)
text("GPU_BackText", "VANTA  RX-90", .0115, (-.0440, .036, GZ1 + .00005), INKG, "z", .00003, up=(1, 0, 0))
# shroud: main shell with fan openings below, stepped side facing the glass
gfan = [(-.006, GY0 + .0545 + i * .1015) for i in range(3)]
sheet("GPU_ShroudFace", "xy", GZ0, .0075, [(GXO, GY0 + .010), (GXO + .010, GY0), (GXI - .006, GY0), (GXI, GY0 + .006), (GXI, GY1), (GXO, GY1)],
      [circle(*c, .0480, 72) for c in gfan], ABS, .0018)
# side wall towards the glass, split into three bodies with an angular gap that shows the fin stack
YA, YB, YC2 = GY0 + .010, GY0 + .118, GY0 + .214
zt = GZ1 - .0060
sheet("GPU_SideFront", "yz", GXO - .0020, .0060, [(GY0 + .004, GZ0 + .010), (GY0 + .014, GZ0 + .001), (YB, GZ0 + .001), (YB - .024, zt), (GY0 + .004, zt)], [], ABS, .0014)
sheet("GPU_SideRear", "yz", GXO - .0020, .0060, [(YC2 - .024, GZ0 + .001), (GY1, GZ0 + .001), (GY1, zt), (YC2, zt)], [], ABS, .0014)
sheet("GPU_SideMid", "yz", GXO + .0005, .0040, [(YB - .002, GZ0 + .001), (YC2 - .020, GZ0 + .001), (YC2 - .012, GZ0 + .020), (YB - .010, GZ0 + .020)], [], ABS, .0010)
box("GPU_LightBar", (GXO - .0026, GY0 + .020, GZ0 + .0090), (GXO - .0010, YB - .012, GZ0 + .0112), LED, .0005)
box("GPU_LightBar2", (GXO - .0026, YC2 - .010, GZ0 + .0090), (GXO - .0010, GY1 - .008, GZ0 + .0112), LED, .0005)
text("GPU_SideText", "VANTA", .0210, (GXO - .00205, YC2 + .0435, GZ0 + .0325), INK)
text("GPU_SideText2", "RX-90   24 GB", .0068, (GXO - .00205, GY0 + .0480, GZ0 + .0300), INK)
box("GPU_FrontCap", (GXO - .0012, GY0 - .0005, GZ0 + .002), (GXI - .003, GY0 + .0060, zt), ABS, .0014)
box("GPU_InnerWall", (GXI - .002, GY0 + .005, GZ0 + .002), (GXI, GY1, zt), ABS, .0008)
# fin stack and heatpipes
bm = bmesh.new()
y = GY0 + .008
while y < GY1 - .012:
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation(((GXI + GXO) / 2 + .001, y, (GZ0 + .0125 + zt) / 2)) @ Matrix.Diagonal((GXI - GXO - .012, .0004, zt - GZ0 - .0135, 1)))
    y += .0019 if not WEB else .0050
finish(bm, "GPU_Fins", SILVER)
for i in range(5):
    z = GZ0 + .0180 + (i % 2) * .0090
    x = GXO + .0060 + 0 * i
    tube("GPU_Heatpipe", [(x + .0010 + (i % 2) * .001, GY0 + .100 + i * .0002, GZ0 + .024 + i * .0052), (x + .001, GY0 + .150, GZ0 + .024 + i * .0052), (x + .001, GY0 + .222, GZ0 + .024 + i * .0052)], .0021, COPPER if i % 2 == 0 else NICKEL)
# its own fans
for k, (cx, cy) in enumerate(gfan):
    for o in [x for x in FAN if "Polycarb" in x.name]:
        c = o.copy()
        c.data = bpy.data.meshes.get("gpu_blades") or o.data.copy()
        c.data.name = "gpu_blades"
        c.data.materials[0] = MATS[PBT]
        c.hide_render = c.hide_viewport = False
        c.name = f"GPU_Fan{k}"
        c.parent = _current[0]
        c.matrix_world = Matrix.Translation((cx, cy, GZ0 + .0062)) @ Matrix.Diagonal((.865, .865 if k != 1 else -.865, .62, 1)) @ Matrix.Rotation(.5 * k, 4, "Z")
        scene.collection.objects.link(c)
    lathe("GPU_FanHub", [(0, 0), (.0150, 0), (.0172, .0012), (.0176, .003), (.0176, .010), (0, .010)], PBT, (cx, cy, GZ0 + .0008), "z", 48)
    ring("GPU_FanRing", (cx, cy, GZ0 + .0030), .0462, .0472, .0050, PBT, "z", .0003, 72)
# rear bracket with display outputs, covering 3 slots
bz1 = SLOTZ - .0080 + .0088
bz0 = bz1 - .0582
bh = [rrect(.0405 - i * .0225, SLOTZ - .0080, .0165, .0058, .0007) for i in range(4)]
for r in range(4):
    for c in range(14):
        bh.append(hexagon(.0485 - c * .0064, SLOTZ - .0080 - .02032 * (1 + r // 2) + (r % 2 - .5) * .0056 + (c % 2) * .0028 - .0014, .0026))
sheet("GPU_Bracket", "xz", YR - .0034, .0010, rrect(.0065, (bz0 + bz1) / 2, .101, bz1 - bz0, .0015), bh, NICKEL, .0002)
for i in range(4):
    x = .0405 - i * .0225
    sheet("GPU_PortRim", "xz", YR - .012, .0098, rrect(x, SLOTZ - .0080, .0163, .0056, .0006), [rrect(x, SLOTZ - .0080, .0151, .0044, .0005)], NICKEL, .0001)
    box("GPU_PortTongue", (x - .0056, YR - .012, SLOTZ - .0088), (x + .0056, YR - .0040, SLOTZ - .0074), CONN, .0002)
box("GPU_PortVoid", (-.040, YR - .0130, SLOTZ - .0130), (.0515, YR - .0118, SLOTZ - .0030), DARK, 0)

# unused slot covers, each with its screw on the ledge
group("Case")
for k in range(3, 7):
    z = SLOT0 - .003 - k * .02032
    sheet("SlotCover", "xz", YR - .0022, .0009, rrect(.0065, z, .114, .0176, .001),
          [rrect(.0065 - .040 + q * .0100, z, .0066, .0085, .0015) for q in range(9)], STEEL, .0002)
box("SlotLedge", (-.0560, YR - .0005, .1190), (-.0510, YR + .0120, .2620), STEEL, .0005)
for k in range(7):
    z = SLOT0 - .003 - k * .02032
    screw((-.0560, YR + .0060, z), "-x", "fan")

# ================================================================== POWER SUPPLY
group("PSU")
px0, px1, pz0, pz1 = PSU_C[0] - .075, PSU_C[0] + .075, ZB + .0025, ZB + .0885
box("PSU_Body", (px0, YR - .151, pz0), (px1, YR - .0032, pz1), STEEL, .0012)
psu_h = [rrect(px1 - .026, PSU_C[1] + .008, .0275, .0225, .003), rrect(px1 - .026, PSU_C[1] - .0230, .0135, .0195, .001)]
sheet("PSU_RearPlate", "xz", YR - .0032, .0012, rrect(PSU_C[0], (pz0 + pz1) / 2, .150, .086, .002), psu_h + [rrect(PSU_C[0] - .0210, PSU_C[1], .0880, .0660, .003)], STEEL, .0003)
perforated("PSU_Grille", "xz", YR - .0030, (PSU_C[0] - .0660, PSU_C[1] - .0340, PSU_C[0] + .0240, PSU_C[1] + .0340), STEEL, .0055, .82, .0009)
box("PSU_Void", (PSU_C[0] - .070, YR - .0033, pz0 + .004), (px1 - .004, YR - .00315, pz1 - .004), DARK, 0)
sheet("PSU_Inlet", "xz", YR - .0100, .0100, rrect(px1 - .026, PSU_C[1] + .008, .0270, .0220, .0028), [rrect(px1 - .026, PSU_C[1] + .008, .0225, .0170, .0035)], CONN, .0005)
for dx, dz in ((-.0065, -.0015), (.0065, -.0015), (0, .0028)):
    box("PSU_InletPin", (px1 - .026 + dx - .0010, YR - .0100, PSU_C[1] + .008 + dz - .0025), (px1 - .026 + dx + .0010, YR - .0018, PSU_C[1] + .008 + dz + .0025), NICKEL, .0003)
sheet("PSU_SwitchFrame", "xz", YR - .0035, .0040, rrect(px1 - .026, PSU_C[1] - .0230, .0150, .0210, .0012), [rrect(px1 - .026, PSU_C[1] - .0230, .0112, .0170, .0006)], CONN, .0005)
o = box("PSU_Rocker", (-.0053, -.0030, -.0082), (.0053, .0030, .0082), ABS, .0010)
o.matrix_world = Matrix.Translation((px1 - .026, YR - .0012, PSU_C[1] - .0230)) @ Matrix.Rotation(.16, 4, "X")
text("PSU_On", "I", .0055, (px1 - .026, YR + .0022, PSU_C[1] - .0190), INK, "y")
text("PSU_Off", "O", .0050, (px1 - .026, YR + .0014, PSU_C[1] - .0275), INK, "y")
for dx, dz in ((-.069, .037), (.069, .037), (-.069, -.037), (.069, -.037)):
    screw((PSU_C[0] + dx, YR + .0001, PSU_C[1] + dz), "y", "fan", BLKSCREW)
text("RearBrand", "VANTA", .0085, (-.080, YR + .00005, .1230), INKG, "y", .00003)

# ================================================================== CABLES
group("Cables")


def ribbon(name, starts, mids, ends, r=.0018, colors=None, combs=()):
    """Bundle of sleeved wires. starts/ends: lists of points; mids: functions index -> waypoints."""
    for i, (a, b) in enumerate(zip(starts, ends)):
        pts = [a] + mids(i) + [b]
        j = [Vector(p) for p in pts]
        tube(name, j, r, colors[i], n=10, sm=8)


# 24-pin: 12 rows x 2, white and black sleeves, from the socket over the board edge into the grommet
Zs = [.357 + (i - 5.5) * .0042 for i in range(12)]
box("ATX24_Plug", (F - .0110, -.0185 - .0052, .357 - .0262), (F - .0235, -.0185 + .0052, .357 + .0262), CONN, .0008)
box("ATX24_Clip", (F - .0060, -.0128, .357 - .0050), (F - .0215, -.0112, .357 + .0050), CONN, .0006)
S_, E_, C_ = [], [], []
for c in range(2):
    for z in Zs:
        S_.append((F - .0225, -.0185 + (.0022 if c == 0 else -.0022), z))
        E_.append((TRAY + .012, -.0550 - (0 if c == 0 else -.0040), .375 + (z - .357) * .95))
        C_.append(SLEEVE_W)


def m24(i):
    c, z = i // 12, S_[i][2]
    o_ = .0038 if c == 0 else 0
    return [(F - .0330 - o_, S_[i][1] - .001, z), (F - .0400 - o_, -.0330 - o_ * .3, .357 + (z - .357) * 1.0 + .003), (F - .0290 - o_, -.0530 - o_, .366 + (z - .357)), (TRAY - .006, -.0590 - o_ + .002, .374 + (z - .357) * .97)]


ribbon("ATX24_Wire", S_, m24, E_, .00185, C_)
# GPU 12V-2x6 plug on the card's glass side; two 6-wire rows run forward and down through the shroud
GP = (GXO + .0100, GY0 + .1660, SLOTZ - .0060)
box("GPU_PowerSocket", (GP[0] + .010, GP[1] - .0110, GP[2] - .0050), (GP[0] - .0085, GP[1] + .0110, GP[2] + .0050), CONN, .0006)
box("GPU_PowerPlug", (GP[0] - .0060, GP[1] - .0100, GP[2] - .0042), (GP[0] - .0170, GP[1] + .0100, GP[2] + .0042), CONN, .0010)
S_, E_, C_ = [], [], []
for c in range(2):
    for q in range(6):
        S_.append((GP[0] - .0160, GP[1] + (q - 2.5) * .0030, GP[2] + (.0017 if c else -.0017)))
        E_.append((.040 + (.0040 if c else 0) + 0 * q, -.090 + (q - 2.5) * .0038, .095))
        C_.append(SLEEVE_W)


def mgpu(i):
    c, q = i // 6, i % 6
    k, w = (q - 2.5), (.0034 if c else 0)
    return [(GP[0] - .0230 - w * .5, GP[1] + k * .0031, GP[2] - .0010 + w * .4), (GP[0] - .0285 - w * .7, GP[1] - .008 + k * .0032, GP[2] - .0160),
            (GP[0] - .0250 - w, GP[1] - .030 + k * .0033, GP[2] - .0500), (-.0520 - w * .7, GP[1] - .070 + k * .0035, .1620 - w * .8), (.0080 - w * .3, -.062 + k * .0037, .1450 - w * .9), (.0360 + w * .4, -.086 + k * .0038, .1260)]


ribbon("GPU_Wire", S_, mgpu, E_, .00145, C_)
box("GPU_Comb", (GP[0] - .0360, GP[1] - .0185, GP[2] - .0175), (GP[0] - .0250, GP[1] + .0030, GP[2] - .0150), CONN, .0008)
box("ATX24_Comb", (F - .0465, -.0345, .3600 - .0258), (F - .0374, -.0320, .3600 + .0258), CONN, .0008)
# CPU power: 2 x 8 wires, up over the board edge
for p in range(2):
    y0 = .158 - p * .023
    box("EPS_Plug", (F - .0110, y0 - .0088, .4262), (F - .0220, y0 + .0088, .4348), CONN, .0008)
    S_, E_, C_ = [], [], []
    for c in range(2):
        for q in range(4):
            S_.append((F - .0210, y0 + (q - 1.5) * .0042, .4305 + (.0021 if c else -.0021)))
            E_.append((TRAY + .012, .165 + (q - 1.5) * .0042 - p * .017 + .008, .4500 + (.001 if c else -.003)))
            C_.append(SLEEVE_W)
    ribbon("EPS_Wire", S_, lambda i: [(F - .0290 - (0 if i // 4 else .0035), S_[i][1], S_[i][2] + .0025), (F - .0240 - (0 if i // 4 else .0035), S_[i][1], .4480 - (0 if i // 4 else -.0005)), (TRAY - .005, E_[i][1], E_[i][2] + .001)], E_, .00185, C_)
# rear fan lead
tube("FanLead", [(FAN_R[0] + .050, YR - .024, FAN_R[1] + .056), (.030, .190, .4395), (.045, .150, .4420), (.058, .060, .4400), (F - .006, .022, .4330), (F - .005, .020, .4295)], .0013, SLEEVE_K, n=8)

# ================================================================== merge pieces per assembly and material
bpy.context.view_layer.update()
for o in list(scene.objects):                # protos are no longer needed
    if o.hide_render and o.type == "MESH":
        bpy.data.objects.remove(o)
for gname, e in GROUP.items():
    kids = [o for o in e.children if o.type == "MESH" and o.data.users == 1]
    join_by_material(kids, gname)
root = bpy.data.objects.new("GamingPC", None)
scene.collection.objects.link(root)
for e in GROUP.values():
    e.parent = root
bpy.context.view_layer.update()

dg = bpy.context.evaluated_depsgraph_get()
lo, hi, tris = Vector((9, 9, 9)), Vector((-9, -9, -9)), 0
for o in scene.objects:
    if o.type == "MESH":
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
print("SIZE m: %.3f x %.3f x %.3f   floor z=%.4f" % (*(hi - lo), lo.z), " objects:", len([o for o in scene.objects if o.type == "MESH"]), " triangles:", tris,
      " materials:", len({m.name for o in scene.objects if o.type == "MESH" for m in o.data.materials}))

# ================================================================== output
if A.glb:
    for o in scene.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "gaming_pc.glb"), export_format="GLB", export_yup=True, export_apply=True,
                              export_image_format="WEBP", export_image_quality=85, export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
    # punched mesh: cut-out instead of blended, so it needs no depth sorting
    import json
    import struct
    fp = os.path.join(HERE, "gaming_pc.glb")
    raw = open(fp, "rb").read()
    jl = struct.unpack("<I", raw[12:16])[0]
    j = json.loads(raw[20:20 + jl])
    for m in j["materials"]:
        if m["name"] == "Steel_Mesh":
            m.update(alphaMode="MASK", alphaCutoff=0.5)
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    rest = raw[20 + jl:]
    open(fp, "wb").write(struct.pack("<III", 0x46546C67, 2, 20 + len(js) + len(rest)) + struct.pack("<II", len(js), 0x4E4F534A) + js + rest)
    print("GLB bytes:", os.path.getsize(os.path.join(HERE, "gaming_pc.glb")))
    sys.exit(0)

# ---------------- studio
studio = bpy.data.collections.new("Studio")
scene.collection.children.link(studio)


def area(name, loc, target, size, power, color=(1, 1, 1), size_y=None):
    L = bpy.data.lights.new(name, "AREA")
    L.shape = "RECTANGLE"
    L.size, L.size_y = size, size_y or size
    L.energy, L.color = power, color
    o = bpy.data.objects.new(name, L)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    studio.objects.link(o)
    return o


bm = bmesh.new()                              # seamless paper sweep
prof = [(-3.0, 0)] + [(1.2 + .8 * math.sin(t), .8 - .8 * math.cos(t)) for t in np.linspace(0, math.pi / 2, 20)] + [(2.0, 3.5)]
rows = [[bm.verts.new((x, y, z)) for x in (-5, 5)] for y, z in prof]
for a, b in zip(rows, rows[1:]):
    bm.faces.new((a[0], a[1], b[1], b[0]))
SWEEP = mat("Studio_Paper", (0.17, 0.175, 0.185), 0.6)
_current[0] = None
sweep = finish(bm, "Sweep", SWEEP)
scene.collection.objects.unlink(sweep)
studio.objects.link(sweep)
pivot = bpy.data.objects.new("StudioPivot", None)
studio.objects.link(pivot)

w = scene.world = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.68, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.10

VIEWS = {  # camera, target, lens mm, f-stop, light set
    "hero": ((-1.02, -1.02, .62), (.0, .005, .245), 62, 11, "front"),
    "inside": ((-.66, -.150, .42), (.02, .020, .305), 44, 9, "side"),
    "rear": ((-.52, 1.00, .47), (-.004, .10, .285), 62, 11, "rear"),
    "top": ((-.34, -.62, .80), (-.010, -.125, .490), 75, 11, "front"),
    "gpu": ((-.40, -.17, .135), (-.03, .045, .215), 40, 9, "side"),
    "under": ((-.37, -.10, .128), (-.02, .040, .200), 34, 11, "side"),
    "board": ((-.42, -.075, .43), (.03, .060, .352), 55, 9, "side"),
}


def light(kind):
    for o in [o for o in studio.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    c = (0, 0, .25)
    if kind == "rear":
        area("Key", (-.9, 1.7, 1.5), c, 1.0, 62)
        area("Strip", (1.4, .9, .8), c, .35, 34, (.85, .92, 1), 1.5)
        area("Top", (0, .2, 1.8), c, 1.2, 22)
        sweep.rotation_euler = (0, 0, math.pi)
    else:
        area("Key", (-.5, -1.9, 1.5), c, 1.0, 40)
        area("Strip", (1.5, -.6, .9), c, .4, 22, (.85, .92, 1), 1.6)
        area("Top", (.1, .4, 1.8), c, 1.2, 26)
        # inside light, as a photographer would hide one: aimed through the glass from high up
        area("Inside", (-1.1, .10, 1.25), (0, .03, .28), .5, 46 if kind == "side" else 40)
        area("Board", (-1.05, -.95 if kind == "front" else -1.0, .60), (.05, .08, .33), .45, 26 if kind == "side" else 20)
        sweep.rotation_euler = (0, 0, 0)
        if kind == "side":
            sweep.rotation_euler = (0, 0, -math.pi / 2)


cam_d = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_d)
studio.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "CPU"
cy.samples = A.samples
cy.use_adaptive_sampling = True
cy.adaptive_threshold = .03 if A.samples > 60 else .06
cy.use_denoising = True
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transmission_bounces, cy.transparent_max_bounces = 10, 3, 4, 8, 12
cy.sample_clamp_indirect = 4
cy.caustics_reflective = cy.caustics_refractive = False
scene.render.use_persistent_data = True
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.resolution_x, scene.render.resolution_y = int(1600 * A.scale), int(1200 * A.scale)
scene.render.image_settings.file_format = "PNG"


def aim(view):
    loc, tgt, lens, fstop, kind = VIEWS[view]
    light(kind)
    cam.location = loc
    d = Vector(tgt) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam_d.lens = lens
    cam_d.clip_start = .01
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = d.length * .97
    cam_d.dof.aperture_fstop = fstop


for v in [v for v in A.render.split(",") if v]:
    aim(v)
    scene.render.filepath = os.path.join(HERE, "renders", f"{A.tag}_{v}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", v, flush=True)
aim("hero")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "gaming_pc.blend"), compress=True)
