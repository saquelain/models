"""Captain Drizzle: an original cartoon storm hero, modelled from code. See PARTS.md.

Bodies are signed distance functions (smooth blends of simple shapes) turned into meshes, so every
join and edge is rounded by construction. Units are metres, front is -Y, Z is up.
    python build_hero.py [--render front,side,face] [--glb] [--tag T] [--samples N] [--scale F]
"""
import argparse
import math
import os
import sys

import bpy  # must come before bmesh and mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--render", default="")
ap.add_argument("--glb", action="store_true")
ap.add_argument("--tag", default="out")
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--scale", type=float, default=.6)
A = ap.parse_args()
VOX = 1.7 if A.glb else 1.0                       # voxel multiplier: coarser for the web file
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
rng = np.random.default_rng(4)
V = lambda *a: np.array(a, dtype=np.float32)
unit = lambda v: np.asarray(v, np.float32) / np.linalg.norm(v)

# ------------------------------------------------------------ distance functions; p is an (N, 3) array


def ell(c, r):
    c, r = V(*c), V(*r)

    def f(p):
        q = (p - c) / r
        k0 = np.linalg.norm(q, axis=1)
        return k0 * (k0 - 1) / np.maximum(np.linalg.norm(q / r, axis=1), 1e-6)
    return f


def ball(c, r):
    c = V(*c)
    return lambda p: np.linalg.norm(p - c, axis=1) - r


def cone(a, b, ra, rb):
    """Capsule whose radius goes from ra to rb."""
    a, b = V(*a), V(*b)
    ab = b - a

    def f(p):
        t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
        return np.linalg.norm(p - a - t[:, None] * ab, axis=1) - (ra + (rb - ra) * t)
    return f


def arc(R, r, a0, a1, h):
    """Piece of a ring around local Z: how a finger wraps a handle."""
    mid, half = math.radians((a0 + a1) / 2), math.radians((a1 - a0) / 2)

    def f(p):
        a = np.arctan2(p[:, 1], p[:, 0]) - mid
        a = np.clip((a + math.pi) % (2 * math.pi) - math.pi, -half, half) + mid
        return np.sqrt((p[:, 0] - R * np.cos(a)) ** 2 + (p[:, 1] - R * np.sin(a)) ** 2 + (p[:, 2] - h) ** 2) - r
    return f


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4


def smax(a, b, k):
    return -smin(-a, -b, k)


def join(k, *fs):
    def f(p):
        d = fs[0](p)
        for g in fs[1:]:
            d = smin(d, g(p), k)
        return d
    return f


def cut(f, g, k=.006):
    return lambda p: smax(f(p), -g(p), k)


def both(f, g, k=.006):
    return lambda p: smax(f(p), g(p), k)


def placed(f, M):
    """Move a shape: M is a 4x4 local -> world matrix without scale."""
    R, t = np.array(M.to_3x3(), np.float32), np.array(M.translation, np.float32)
    return lambda p: f((p - t) @ R)


def shell(base, region, out, k=.005, depth=.006):
    """Something thin worn on a surface, limited to a region, with soft edges."""
    return lambda p: smax(smax((d := base(p)) - out, -(d + depth), .001), region(p), k)


def poly(pts, r=0):
    """2D polygon distance for (N, 2) points, rounded by r."""
    P = np.array(pts, np.float32)

    def f(q):
        d = np.full(len(q), 1e9, np.float32)
        s = np.ones(len(q), np.float32)
        for i in range(len(P)):
            a, b = P[i], P[i - 1]
            e, w = b - a, q - a
            d = np.minimum(d, ((w - np.clip(w @ e / (e @ e), 0, 1)[:, None] * e) ** 2).sum(1))
            c1, c2, c3 = q[:, 1] >= a[1], q[:, 1] < b[1], e[0] * w[:, 1] > e[1] * w[:, 0]
            s = np.where((c1 & c2 & c3) | (~c1 & ~c2 & ~c3), -s, s)
        return s * np.sqrt(d) - r
    return f


# ------------------------------------------------------------ meshing
def mesh_sdf(f, vox):
    vox *= VOX
    g = np.arange(-.75, .75, .02, np.float32)
    z = np.arange(-.05, 1.6, .02, np.float32)
    G = np.stack(np.meshgrid(g, g, z, indexing="ij"), -1).reshape(-1, 3)
    near = G[f(G) < .03]
    lo, hi = near.min(0) - .025, near.max(0) + .025
    n = np.ceil((hi - lo) / vox).astype(int) + 1
    # coarse pass first, then only refine cells close to the surface
    c = 4
    nc = np.ceil(n / c).astype(int) + 1
    ax = [lo[i] + np.arange(nc[i], dtype=np.float32) * vox * c for i in range(3)]
    D = f(np.stack(np.meshgrid(*ax, indexing="ij"), -1).reshape(-1, 3)).reshape(nc)
    F = np.repeat(np.repeat(np.repeat(D, c, 0), c, 1), c, 2).astype(np.float32)
    idx = np.argwhere(np.abs(F) < vox * c * 2.4)
    F[tuple(idx.T)] = f(lo + idx.astype(np.float32) * vox)
    v, t, _, _ = marching_cubes(F, 0)
    v = (v * vox + lo).astype(np.float32)

    def grad(p, e=.0006):
        o = np.stack([f(p + e * V(*ax_)) - f(p - e * V(*ax_)) for ax_ in np.eye(3)], 1)
        return o / np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-9)
    for _ in range(2):                             # pull vertices exactly onto the surface
        v -= np.clip(f(v), -vox, vox)[:, None] * grad(v) * .9
    return v, t[:, ::-1], grad(v)


MATS, TILE = {}, {}


def box_uv(me, tile):
    uv = me.uv_layers.new(name="UVMap")
    n = len(me.loops)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    vi = np.empty(n, np.int64)
    me.loops.foreach_get("vertex_index", vi)
    pn = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", pn)
    tot = np.empty(len(me.polygons), np.int64)
    me.polygons.foreach_get("loop_total", tot)
    a = np.repeat(np.abs(pn.reshape(-1, 3)).argmax(1), tot)
    c = co[vi]
    uv.data.foreach_set("uv", (np.column_stack([np.where(a == 0, c[:, 1], c[:, 0]), np.where(a == 2, c[:, 1], c[:, 2])]) / tile).ravel())


ROOT = bpy.data.objects.new("CaptainDrizzle", None)
scene.collection.objects.link(ROOT)
HEADM = Matrix.Translation((0, 0, .77)) @ Matrix.Rotation(math.radians(-9), 4, "Z") @ Matrix.Rotation(math.radians(4), 4, "Y") @ Matrix.Rotation(math.radians(-2), 4, "X") @ Matrix.Translation((0, 0, -.77))
total = [0]


def solid(name, f, material, vox=.0035, head=False):
    v, t, n = mesh_sdf(f, vox)
    # orient triangles to agree with the outward gradient
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    if (fn * n[t[:, 0]]).sum() < 0:
        t = t[:, ::-1]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], t.tolist())
    me.shade_smooth()
    box_uv(me, TILE[material])
    me.normals_split_custom_set_from_vertices(n.tolist())
    me.materials.append(MATS[material])
    if head:
        me.transform(HEADM)
    ob = bpy.data.objects.new(name, me)
    ob.parent = ROOT
    scene.collection.objects.link(ob)
    total[0] += len(t)
    return ob


# ------------------------------------------------------------ textures and materials
def image(name, arr, data):
    h, w, _ = arr.shape
    im = bpy.data.images.new(name, w, h)
    if data:
        im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack([arr, np.ones((h, w))]).astype(np.float32).ravel())
    im.pack()
    return im


def normal_map(name, h, s):
    dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * s, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * s
    n = np.dstack([-dx, -dy, np.ones_like(h)])
    return image(name, n / np.linalg.norm(n, axis=2, keepdims=True) * .5 + .5, True)


def blur(a, s):
    fy, fx = np.fft.fftfreq(a.shape[0])[:, None], np.fft.fftfreq(a.shape[1])[None]
    r = np.real(np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * np.pi ** 2 * s * s * (fx * fx + fy * fy))))
    return (r - r.min()) / np.ptp(r)


y, x = np.mgrid[0:256, 0:256] / 256
T_knit = normal_map("knit", np.abs(np.sin(np.pi * 8 * (x + .5 * np.abs(((y * 8) % 1) - .5) / 4))) ** .7 * (.7 + .3 * np.abs(np.sin(np.pi * 8 * y))), 1.6)
T_weave = normal_map("weave", np.where((np.floor(x * 16) + np.floor(y * 16)) % 2 == 0, np.abs(np.sin(np.pi * 16 * x)), np.abs(np.sin(np.pi * 16 * y))), .8)
T_grain = normal_map("grain", blur(rng.random((256, 256)), 1.8), 1.2)
T_puff = normal_map("puff", blur(rng.random((256, 256)), 5), 2.4)


def mat(name, col, rough, nrm=None, ns=.5, tile=.05, metal=0, **kw):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for k, v in kw.items():
        b.inputs[k.replace("_", " ")].default_value = v
    if nrm:
        t, nm = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeNormalMap")
        t.image = nrm
        nm.inputs["Strength"].default_value = ns
        nt.links.new(t.outputs[0], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    MATS[name], TILE[name] = m, tile
    return name


sss = dict(Subsurface_Weight=.25, Subsurface_Scale=.02)
SKIN = mat("Skin", (.36, .150, .068), .52, T_grain, .12, .03, Subsurface_Weight=.3, Subsurface_Scale=.02, Subsurface_Radius=(1, .35, .2))
CLOUD = mat("Cloud", (.84, .88, .93), .85, T_puff, .35, .12, Sheen_Weight=.3, Subsurface_Weight=.4, Subsurface_Scale=.05, Subsurface_Radius=(.8, .9, 1))
HAIR = mat("Cloud_StormBlue", (.26, .55, .80), .8, T_puff, .3, .12, Sheen_Weight=.35, Subsurface_Weight=.3, Subsurface_Scale=.04, Subsurface_Radius=(.6, .85, 1))
SUIT = mat("Suit_Knit", (.008, .115, .150), .62, T_knit, .45, .022, Sheen_Weight=.25)
CORAL = mat("Rubber_Coral", (.78, .060, .030), .36, T_grain, .15, .03)
GLOVE = mat("Glove_MatteRubber", (.88, .47, .025), .50, T_grain, .3, .03)
BOOT = mat("Boot_GlossRubber", (.88, .45, .02), .34, Coat_Weight=.2, Coat_Roughness=.3)
SOLE = mat("Sole_Rubber", (.055, .06, .07), .75, T_grain, .5, .03)
CAPE = mat("Raincoat_Cloth", (.88, .45, .02), .42, T_weave, .35, .03, Coat_Weight=.25, Coat_Roughness=.25)
METAL = mat("Brushed_Metal", (.75, .76, .78), .28, T_grain, .15, .03, 1)
WHITE = mat("Print_White", (.85, .87, .88), .45)
PRINTY = mat("Print_Yellow", (.92, .50, .02), .40)
EYE = mat("Eye_White", (.88, .89, .90), .12, Coat_Weight=1, Coat_Roughness=.02)
IRIS = mat("Eye_Iris", (.02, .30, .42), .10, Coat_Weight=1, Coat_Roughness=.02)
PUPIL = mat("Eye_Pupil", (.003, .004, .006), .05, Coat_Weight=1, Coat_Roughness=.02)
GLINT = mat("Eye_Glint", (1, 1, 1), .1, Emission_Color=(1, 1, 1, 1), Emission_Strength=.9)
TEETH = mat("Teeth", (.86, .85, .80), .18, Coat_Weight=.6)
TONGUE = mat("Tongue", (.62, .11, .12), .35)
MOUTH = mat("Mouth_Lining", (.10, .008, .012), .5)
BOLT = mat("Lightning", (.10, .50, .85), .25, Emission_Color=(.03, .42, 1, 1), Emission_Strength=1.5)
CORE = mat("Lightning_Core", (.8, .95, 1), .3, Emission_Color=(.62, .93, 1, 1), Emission_Strength=2.2)

# ============================================================ HEAD (built upright, then turned with HEADM)
EY, EZ = -.172, .980
eye_c = [(s * .082, EY, EZ) for s in (-1, 1)]
eye_r = (.065, .053, .079)
eyes = [ell(c, eye_r) for c in eye_c]
skull = join(.07, ell((0, 0, .995), (.222, .205, .205)), ell((0, -.030, .875), (.150, .140, .108)))
skull = join(.05, skull, ball((-.108, -.108, .898), .066), ball((.108, -.108, .898), .066))
skull = join(.03, skull, ell((0, -.212, .925), (.027, .030, .023)))
ears = join(.02, ell((-.226, .012, .945), (.030, .042, .056)), ell((.226, .012, .945), (.030, .042, .056)))
ears = cut(ears, join(.01, ell((-.250, -.012, .948), (.020, .026, .036)), ell((.250, -.012, .948), (.020, .026, .036))), .012)
face = join(.02, skull, ears)


def smile2d(p, grow=0.0):
    """Open grin seen from the front, one corner higher."""
    a = math.radians(-6)
    X, Z = p[:, 0] - .008, p[:, 2] - .858
    X, Z = X * math.cos(a) - Z * math.sin(a), X * math.sin(a) + Z * math.cos(a)
    up, lo = 1.6 * X * X + .010, 9.0 * X * X - .040
    return smax((Z - up) / np.sqrt(1 + (3.2 * X) ** 2), (lo - Z) / np.sqrt(1 + (18 * X) ** 2), .008) - grow


cavity = lambda p: smax(smile2d(p), p[:, 1] + .100, .02)
cavity_big = lambda p: smax(smile2d(p, .004), p[:, 1] + .094, .02)
head_s = cut(face, cavity, .010)
solid("Head", head_s, SKIN, .0030, True)
solid("MouthLining", cut(both(cavity_big, lambda p: face(p) + .009, .004), lambda p: smax(smile2d(p, -.0015), p[:, 1] + .1015, .02), .001), MOUTH, .0022, True)
solid("Teeth", both(both(lambda p: smile2d(p, .002), lambda p: -(p[:, 2] - .8560 - .10 * (p[:, 0] - .008) - 1.6 * (p[:, 0] - .008) ** 2), .006), lambda p: np.abs(face(p) + .016) - .006, .006), TEETH, .0018, True)
solid("Tongue", both(ell((.008, -.128, .820), (.040, .050, .020)), lambda p: smile2d(p, .003), .004), TONGUE, .0022, True)

# mask: a band around the eyes that points up at the temples


def mask2d(p):
    X, Z = np.abs(p[:, 0]), p[:, 2] - EZ
    top = .083 + .10 * X - .035 * np.exp(-(X / .03) ** 2)
    bot = -.098 + 1.3 * np.maximum(X - .10, 0) ** 1.3 * 2 + .040 * np.exp(-(X / .035) ** 2)
    return smax(smax(Z - top, bot - Z, .02), p[:, 1] - .03, .01)


mask = shell(join(.03, skull, *[ell(c, tuple(r * .90 for r in eye_r)) for c in eye_c]), mask2d, .008, .007)
for c in eye_c:                                    # openings, a little smaller than the eyeballs behind them
    mask = cut(mask, lambda p, c=c: smax((np.sqrt(((p[:, 0] - c[0]) / (eye_r[0] * .93)) ** 2 + ((p[:, 2] - c[2]) / (eye_r[2] * .93)) ** 2) - 1) * .06, p[:, 1], .002), .006)
solid("Mask", mask, CORAL, .0024, True)

gaze = unit((-.06, -1, .01))
for i, (c, e) in enumerate(zip(eye_c, eyes)):
    s = -1 if i == 0 else 1
    solid("EyeWhite", e, EYE, .0024, True)
    g = unit(gaze + V(-s * .10, 0, 0))
    up = V(0, 0, 1)
    sx = unit(np.cross(up, g))
    c0 = V(*c)

    def disc(r, ox=0.0, oz=0.0, lift=.001, e=e, c0=c0, sx=sx, g=g):
        def f(p):
            q = p - c0
            d2 = np.sqrt((q @ sx - ox) ** 2 + ((q[:, 2] - oz) / 1.10) ** 2) - r
            return smax(smax(e(p) - lift, -(e(p) + .004), .0005), smax(d2, -(q @ g), .002), .0012)
        return f
    solid("Iris", disc(.0390, lift=.0010), IRIS, .0016, True)
    solid("Pupil", disc(.0215, lift=.0018), PUPIL, .0014, True)
    solid("Glint", disc(.0095, .014, .018, .0027), GLINT, .0012, True)
    solid("Glint2", disc(.0040, -.012, -.014, .0027), GLINT, .0010, True)
    # upper lid: slants down towards the nose, for a confident look
    lid = lambda p, c0=c0, s=s: -(p[:, 2] - c0[2] - (.040 if s < 0 else .047) - .17 * s * (p[:, 0] - c0[0]) * 1.0)
    solid("UpperLid", shell(e, lid, .0075, .005, .002), CORAL, .0020, True)

# cloud hair and brows
pf = []
for a, z, r, d in [(-112, 1.085, .070, .205), (-86, 1.125, .072, .200), (-58, 1.172, .066, .190), (-30, 1.200, .066, .180), (0, 1.212, .070, .180), (32, 1.202, .068, .180), (60, 1.172, .064, .190), (88, 1.122, .074, .200), (114, 1.080, .068, .205),
                   (140, 1.03, .080, .195), (168, 1.00, .084, .195), (196, 1.00, .082, .195), (222, 1.03, .080, .195), (155, .925, .062, .165), (182, .905, .064, .165), (208, .925, .062, .165)]:
    t = math.radians(a)
    pf.append(ball((d * math.sin(t), -d * math.cos(t), z), r))
for a, z, r, d in [(-70, 1.245, .088, .125), (-15, 1.270, .100, .110), (40, 1.255, .092, .120), (100, 1.235, .090, .130), (160, 1.200, .100, .130), (225, 1.215, .096, .130)]:
    t = math.radians(a)
    pf.append(ball((d * math.sin(t), -d * math.cos(t), z), r))
pf += [ball((-.050, .00, 1.315), .082), ball((.045, -.03, 1.330), .084), ball((.125, -.055, 1.330), .064), ball((.188, -.065, 1.352), .044), ball((.226, -.065, 1.385), .028), ell((0, .03, 1.12), (.20, .17, .17))]
hair = cut(join(.020, *pf), lambda p: skull(p) + .012, .010)
solid("Hair", hair, HAIR, .0040, True)
for s, dz, tilt in ((-1, .000, .25), (1, .016, .10)):
    pts = [(.030, -.001, .016), (.048, .005, .020), (.066, .009, .022), (.084, .011, .022), (.102, .009, .019), (.120, .003, .014)]
    b = []
    for X, Z, r in pts:
        X2, Z2 = s * X, EZ + .112 + dz + Z + tilt * (X - .08)
        Y2 = -math.sqrt(max(0, 1 - (X2 / .222) ** 2 - ((Z2 - .995) / .205) ** 2)) * .205 - .012
        b.append(ball((X2, Y2, Z2), r))
    solid("Brow", join(.024, *b), HAIR, .0024, True)

# ============================================================ BODY
torso = join(.07, ell((0, 0, .655), (.138, .100, .105)), ell((0, -.008, .545), (.112, .096, .100)), ell((0, 0, .455), (.120, .098, .072)))
SH = .690
aL = ((.132, 0, SH), (.272, .035, .585), (.185, -.035, .492))       # character's left: fist on hip
aR = ((-.132, 0, SH), (-.262, .030, .585), (-.335, -.110, .665))    # character's right: holds the bolt
lL = ((.066, 0, .440), (.098, -.018, .285), (.118, .006, .120))
lR = ((-.066, 0, .440), (-.128, -.110, .365), (-.138, -.095, .240))
limb = lambda j, r: join(.03, cone(j[0], j[1], r[0], r[1]), cone(j[1], j[2], r[1], r[2]))
arms = join(.03, limb(aL, (.052, .043, .038)), limb(aR, (.052, .043, .038)))
legs = join(.03, limb(lL, (.076, .060, .050)), limb(lR, (.076, .060, .050)))
body = join(.045, torso, arms, legs)
solid("Suit", body, SUIT, .0034)
solid("Neck", cone((0, .005, .72), (0, 0, .84), .062, .062), SKIN, .004)
# chest badge: a cloud with a bolt through it
BZ = .640


def flat(f2):
    return lambda p: smax(f2(p[:, [0, 2]] - V(0, BZ)), p[:, 1], .004)


def cloud2(q):
    d = None
    for cx, cz, r in ((-.036, -.004, .024), (0, .012, .031), (.036, -.002, .025), (.012, -.008, .024), (-.014, -.010, .022)):
        e = np.hypot(q[:, 0] - cx, q[:, 1] - cz) - r
        d = e if d is None else smin(d, e, .004)
    return smax(d, -.022 - q[:, 1], .008)


zig = poly([(.010, .026), (-.020, -.012), (-.004, -.012), (-.014, -.046), (.020, -.002), (.004, -.002), (.018, .026)], .0012)
solid("BadgeCloud", shell(torso, flat(cloud2), .0055, .003, .004), WHITE, .0018)
solid("BadgeBolt", shell(torso, flat(zig), .0095, .0025, .002), PRINTY, .0015)
# belt
wide = join(.03, torso, lambda p: legs(p) + .004)
solid("Belt", shell(wide, lambda p: np.abs(p[:, 2] - .478) - .018, .009, .006), CORAL, .0024)
bk = lambda p: smax(np.hypot(p[:, 0], (p[:, 2] - .478)) - .030, np.abs(p[:, 1] + .110) - .010, .008)
solid("Buckle", cut(bk, lambda p: smax(np.abs(np.hypot(p[:, 0], p[:, 2] - .478) - .0225) - .0016, p[:, 1] + .1165, .001), .002), METAL, .0015)


# gloves: three fingers and a thumb wrapped round a handle on local Z, forearm along local X
def fist(sgn):
    fing = [arc(.032, .0186, -100, 128, h) for h in (.036, 0, -.036)]
    if sgn < 0:
        fing = [arc(.032, .0186, -128, 100, h) for h in (.036, 0, -.036)]
    palm = ell((-.018, -.006 * sgn, 0), (.040, .044, .050))
    f = join(.003, *fing)
    f = join(.009, f, palm)
    th = join(.012, cone((-.022, -.046 * sgn, .020), (.014, -.058 * sgn, .012), .021, .020), cone((.014, -.058 * sgn, .012), (.040, -.046 * sgn, -.004), .020, .0175))
    return join(.003, f, th)


def frame(o, fwd, axis):
    x_ = Vector(fwd).normalized()
    z_ = (Vector(axis) - x_ * Vector(axis).dot(x_)).normalized()
    y_ = z_.cross(x_)
    M = Matrix((x_, y_, z_)).transposed().to_4x4()
    M.translation = o
    return M


def glove(name, elbow, wrist, axis, sgn):
    d = (Vector(wrist) - Vector(elbow)).normalized()
    M = frame(Vector(wrist) + d * .056, d, axis)
    cuff = join(.012, cone((-.050, 0, 0), (-.088, 0, 0), .040, .050), cone((-.060, 0, 0), (-.050, 0, 0), .036, .036))
    solid(name, placed(join(.020, fist(sgn), lambda p: smax(cuff(p), -.098 - p[:, 0], .006)), M), GLOVE, .0024)
    # rolled coral trim on the cuff
    trim = lambda p: np.sqrt((np.hypot(p[:, 1], p[:, 2]) - .0500) ** 2 + (p[:, 0] + .094) ** 2) - .0088
    solid(name + "Trim", placed(trim, M), CORAL, .0024)
    return M


glove("GloveL", aL[1], aL[2], (.25, -.75, .75), 1)
BM = glove("GloveR", aR[1], aR[2], (-.42, -.12, 1), -1)
# bolt, held through the fist
bolt2 = poly([(.075, .330), (-.078, .085), (-.020, .080), (-.036, -.062), (.002, -.060), (-.075, -.290), (.080, -.020), (.034, -.016), (.066, .118), (.012, .122)], .004)
bolt = lambda p: smax(bolt2(p[:, [1, 2]]), np.abs(p[:, 0]) - .017, .012)
want = BM.to_3x3().inverted() @ Vector((-.35, -1, 0))
BT = BM @ Matrix.Rotation(math.atan2(want.y, want.x), 4, "Z")
solid("Bolt", placed(bolt, BT), BOLT, .0026)
core = lambda p: smax(bolt2(p[:, [1, 2]]) + .0125, np.abs(p[:, 0]) - .0195, .004)
solid("BoltCore", placed(core, BT), CORE, .0020)

# ------------------------------------------------------------ boots
for nm, ank, foot, ang, top in (("BootL", lL[2], (.122, .006, 0), 20, .215), ("BootR", lR[2], (-.140, -.100, .118), -16, .345)):
    M = Matrix.Translation(foot) @ Matrix.Rotation(math.radians(ang), 4, "Z")
    Mi = M.inverted()
    kn = Mi @ Vector(lL[1] if nm == "BootL" else lR[1])
    an = Vector((0, .012, .085))
    d = (kn - an).normalized()
    tp = an + d * .115
    shaft = cone(an, tp, .057, .067)
    ft = join(.05, cone((0, .018, .058), (0, -.098, .056), .053, .064), shaft)
    bt = lambda p, tp=tp, d=d, ft=ft: smax(smax(ft(p), .012 - p[:, 2], .006), (p - V(*tp)) @ V(*d), .010)
    solid(nm, placed(bt, M), BOOT, .0028)
    q = V(*d)

    def rim(p, tp=V(*tp), q=q):
        w = p - tp
        h = w @ q
        return np.sqrt((np.linalg.norm(w - h[:, None] * q, axis=1) - .0655) ** 2 + h ** 2) - .0110
    solid(nm + "Rim", placed(rim, M), CORAL, .0024)

    def sole(p):
        t = np.clip((.018 - p[:, 1]) / .116, 0, 1)
        r = np.hypot(p[:, 0], p[:, 1] - .018 + .116 * t) - (.056 + .011 * t)
        s_ = smax(r, np.abs(p[:, 2] - .0125) - .0125, .008)
        return smax(s_, -(smax(np.abs(p[:, 1] + .028) - .012, p[:, 2] - .008, .004)), .004)
    solid(nm + "Sole", placed(sole, M), SOLE, .0026)
    band = shell(ft, lambda p: np.abs(p[:, 2] - .036) - .004, .0035, .003, .003)
    solid(nm + "Band", placed(band, M), CORAL, .0020)

# step cloud under the raised boot
step = join(.022, ell((-.140, -.130, .060), (.125, .115, .060)), ball((-.235, -.110, .058), .058), ball((-.060, -.165, .052), .052), ball((-.200, -.200, .055), .055), ball((-.120, -.225, .050), .050),
            ball((-.080, -.060, .050), .050), ball((-.190, -.040, .056), .056), ball((-.275, -.150, .036), .036), ball((-.030, -.115, .036), .036))
solid("StepCloud", both(step, lambda p: -p[:, 2], .010), CLOUD, .0034)

# ------------------------------------------------------------ collar and cape
collar = lambda p: np.sqrt((np.hypot(p[:, 0] / 1.12, p[:, 1] - .004) - .094) ** 2 + ((p[:, 2] - .752 - .16 * (p[:, 1])) / 1.0) ** 2) - (.033 + .0022 * np.sin(np.arctan2(p[:, 1], p[:, 0]) * 5 + p[:, 2] * 60 + 1))
solid("Collar", collar, CAPE, .0030)
for s in (-1, 1):
    M = frame(Vector((s * .088, -.088, .722)), (s * .45, -.85, .1), (0, 0, 1))
    stud = lambda p: smax(np.hypot(p[:, 1], p[:, 2]) - .017, np.abs(p[:, 0] - .006) - .010, .008)
    solid("CapeStud", placed(stud, M), METAL, .0016)
nu, nv = (40, 30) if A.glb else (90, 70)
bm = bmesh.new()
g = []
for j in range(nv + 1):
    v = j / nv
    row = []
    for i in range(nu + 1):
        u = i / nu * 2 - 1
        a = u * math.radians(100)
        x0, y0 = .142 * math.sin(a), .020 + .092 * math.cos(a)
        flare = 1 + 1.25 * v ** .9
        fold = math.sin(u * 8.5 + 1.2 * v + .6) * .046 * v ** .8 + math.sin(u * 17 - 1.5 * v) * .014 * v ** .7
        X = x0 * flare * (1 - .10 * max(0, v - .7) / .3 * abs(u) ** 4) + .13 * v ** 1.8 + .02 * math.sin(3 * v + u)
        Y = y0 + (.045 + .055 * math.cos(a)) * min(1, v * 6) * .55 + .20 * v ** 1.5 + fold
        Z = .742 - .035 * abs(u) ** 2 - .50 * v * (1 - .10 * u * u) + .055 * v ** 3 * math.sin(u * 2.2 + .8) + .020 * math.cos(u * 8.5 + .6) * v ** 2 + .10 * max(0, abs(u) - .55) ** 2 / .2 * v ** 5
        row.append(bm.verts.new((X, Y, Z)))
    g.append(row)
for j in range(nv):
    for i in range(nu):
        bm.faces.new((g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i]))
me = bpy.data.meshes.new("Cape")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("Cape", me)
ob.parent = ROOT
scene.collection.objects.link(ob)
m = ob.modifiers.new("s", "SOLIDIFY")
m.thickness, m.offset = .0065, 0
m = ob.modifiers.new("b", "BEVEL")
m.width, m.segments, m.limit_method, m.angle_limit = .0028, 2, "ANGLE", math.radians(60)
dg = bpy.context.evaluated_depsgraph_get()
me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
ob.modifiers.clear()
ob.data = me2
me2.shade_smooth()
box_uv(me2, TILE[CAPE])
me2.materials.append(MATS[CAPE])

bpy.context.view_layer.update()
pts = np.vstack([np.array([o.matrix_world @ Vector(c) for c in o.bound_box]) for o in scene.objects if o.type == "MESH"])
print("SIZE m:", np.round(np.ptp(pts, axis=0), 3), "floor z %.4f" % pts[:, 2].min(), "parts", len(scene.objects) - 1, "materials", len({o.data.materials[0].name for o in scene.objects if o.type == "MESH"}),
      "triangles", sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in scene.objects if o.type == "MESH"), flush=True)

if A.glb:
    bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "captain_drizzle.glb"), export_format="GLB", export_yup=True, export_image_format="WEBP")
    print("GLB bytes", os.path.getsize(os.path.join(HERE, "captain_drizzle.glb")))
    sys.exit(0)

# ------------------------------------------------------------ studio
def area(loc, tgt, size, power, col=(1, 1, 1)):
    L = bpy.data.lights.new("Area", "AREA")
    L.size, L.energy, L.color, L.spread = size, power, col, math.radians(120)
    o = bpy.data.objects.new("Area", L)
    o.location = loc
    o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(o)


BACK = mat("Studio_Paper", (.12, .27, .37), .8)
prof = [(-6, 0)] + [(1.6 + 1.2 * math.sin(t), 1.2 - 1.2 * math.cos(t)) for t in np.linspace(0, math.pi / 2, 24)] + [(2.8, 7)]
verts = [(x_, y_, z_) for y_, z_ in prof for x_ in (-9, 9)]
me = bpy.data.meshes.new("Sweep")
me.from_pydata(verts, [], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(prof) - 1)])
me.shade_smooth()
me.materials.append(MATS[BACK])
sweep = bpy.data.objects.new("Sweep", me)
scene.collection.objects.link(sweep)
c = (0, 0, .75)
area((-1.7, -2.4, 2.5), c, 1.7, 66, (1, .96, .90))
area((2.4, -1.6, 1.3), c, 1.8, 22, (.80, .90, 1))
area((1.3, 1.9, 2.2), c, 1.1, 48, (1, .95, .88))
area((-1.6, 1.7, 1.5), c, 1.1, 32, (.70, .88, 1))
w = scene.world = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.62, .74, .85, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = .35
cd = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cd)
scene.collection.objects.link(cam)
scene.camera = cam
VIEWS = {"front": ((-.75, -3.55, .95), (-.02, 0, .705), 80, 0), "side": ((2.75, -2.35, 1.05), (.02, .02, .705), 76, 25), "back": ((1.6, 3.2, 1.25), (.02, .05, .70), 76, 180),
         "face": ((-.42, -1.75, 1.06), (-.02, -.05, 1.00), 70, 0), "hand": ((-1.0, -1.35, .95), (-.24, -.10, .66), 70, -20)}
r = scene.render
r.engine = "CYCLES"
cy = scene.cycles
cy.device, cy.samples, cy.use_denoising, cy.adaptive_threshold = "CPU", A.samples, True, .05 if A.samples < 50 else .02
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 5, 3, 3
cy.sample_clamp_indirect = 4
r.use_persistent_data = True
scene.view_settings.view_transform = "Khronos PBR Neutral"
r.resolution_x, r.resolution_y = int(1200 * A.scale), int(1500 * A.scale)
for v in [v for v in A.render.split(",") if v]:
    loc, tgt, cd.lens, rot = VIEWS[v]
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sweep.rotation_euler = (0, 0, math.radians(rot))
    r.filepath = os.path.join(HERE, "renders", f"{A.tag}_{v}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", v, flush=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "captain_drizzle.blend"), compress=True)
