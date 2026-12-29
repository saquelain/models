// Wallet with rupee coins flying out of it, built entirely from code.
// Usage:  import * as THREE from 'three';  import { createModel } from './createModel.js';  scene.add(createModel(THREE));
//
// Y up, front facing +Z, centred on the origin, inside a 2 x 2 x 2 box. No lights, camera, floor or background.
// Named parts (model.getObjectByName(name)) and their pivots:
//   wallet          covers, lining, stitching and the big sign             pivot: its middle; already tilted 15 degrees
//   clasp           strap and button, a child of wallet                    pivot: the right edge, where it wraps round
//   card1, card2    white card, peach card, children of wallet             pivot: the bottom edge of the card
//   coin1..coin7    from the opening (small) to the top (large)            pivot: their centre
// Moving or turning `wallet` takes the clasp and the cards with it. The coins are separate.

export function createModel(THREE) {
  const WHITE = 0xffffff, NAVY = 0x303289, DARK = 0x14153f, CREAM = 0xfff6f0, PEACH = 0xffb98a, ORANGE = 0xfd6101;
  const standard = (name, color, roughness) => new THREE.MeshStandardMaterial({ name, color, roughness, metalness: 0 });
  const material = {
    white: standard('white', WHITE, 0.72),
    navy: standard('navy', NAVY, 0.66),
    dark: standard('dark', DARK, 0.7),
    cream: standard('cream', CREAM, 0.8),
    peach: standard('peach', PEACH, 0.6),
    orange: standard('orange', ORANGE, 0.65),
    thread: standard('thread', WHITE, 0.9),
    card: standard('card', WHITE, 0.45),
  };

  // ---------------------------------------------------------------- geometry helpers

  /** Removes triangles without any area, such as those at the poles of turned shapes. */
  function dropEmpty(geometry) {
    const p = geometry.attributes.position, keep = [];
    const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
    for (let i = 0; i < p.count; i += 3) {
      a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1); c.fromBufferAttribute(p, i + 2);
      if (b.clone().sub(a).cross(c.clone().sub(a)).length() > 1e-10) keep.push(...a.toArray(), ...b.toArray(), ...c.toArray());
    }
    if (keep.length === p.count * 3 || geometry.groups.length) return geometry;
    return new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(keep), 3));
  }

  /** Smooths normals across soft edges and keeps edges sharper than `degrees` crisp. */
  function crease(geometry, degrees = 40) {
    const g = dropEmpty(geometry.index ? geometry.toNonIndexed() : geometry);
    const p = g.attributes.position;
    const faces = p.count / 3;
    const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
    const faceNormal = [], faceArea = [], shared = new Map(), keys = [];
    for (let f = 0; f < faces; f++) {
      a.fromBufferAttribute(p, f * 3); b.fromBufferAttribute(p, f * 3 + 1); c.fromBufferAttribute(p, f * 3 + 2);
      const n = b.sub(a).cross(c.sub(a));
      faceArea.push(n.length());
      faceNormal.push(n.clone().normalize());
      for (let k = 0; k < 3; k++) {
        const i = f * 3 + k;
        const key = `${Math.round(p.getX(i) * 1e4)},${Math.round(p.getY(i) * 1e4)},${Math.round(p.getZ(i) * 1e4)}`;
        keys.push(key);
        if (!shared.has(key)) shared.set(key, []);
        shared.get(key).push(f);
      }
    }
    const limit = Math.cos(THREE.MathUtils.degToRad(degrees));
    const out = new Float32Array(p.count * 3);
    for (let i = 0; i < p.count; i++) {
      const own = faceNormal[Math.floor(i / 3)];
      const n = new THREE.Vector3();
      for (const f of shared.get(keys[i])) if (faceNormal[f].dot(own) >= limit) n.addScaledVector(faceNormal[f], faceArea[f]);
      if (n.lengthSq() === 0) n.copy(own);
      n.normalize().toArray(out, i * 3);
    }
    g.setAttribute('normal', new THREE.BufferAttribute(out, 3));
    return g;
  }

  /** Extrudes a shape along Z, centred, with a soft edge that stays inside the outline. */
  function extrude(shape, depth, bevel, bevelSegments = 3, curveSegments = 12, creaseAngle = 40) {
    const g = new THREE.ExtrudeGeometry(shape, {
      depth: depth - bevel * 2, steps: 1, curveSegments,
      bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments,
    });
    g.translate(0, 0, -(depth - bevel * 2) / 2);
    return crease(g, creaseAngle);
  }

  /** Shape from points, with its real corners rounded (points along curves are left alone). */
  function softShape(points, radius, steps = 4) {
    const out = [];
    const count = points.length;
    points.forEach(([x, y], i) => {
      const p = new THREE.Vector2(x, y);
      const toPrev = new THREE.Vector2(...points[(i + count - 1) % count]).sub(p);
      const toNext = new THREE.Vector2(...points[(i + 1) % count]).sub(p);
      const prevLength = toPrev.length(), nextLength = toNext.length();
      toPrev.normalize(); toNext.normalize();
      const angle = Math.acos(THREE.MathUtils.clamp(toPrev.dot(toNext), -1, 1));
      const cut = Math.min(radius / Math.tan(angle / 2), prevLength * 0.45, nextLength * 0.45);
      if (angle > Math.PI * 0.86 || cut < 1e-4) { out.push(p); return; }
      const from = p.clone().addScaledVector(toPrev, cut), to = p.clone().addScaledVector(toNext, cut);
      for (let k = 0; k <= steps; k++) {
        const t = k / steps;
        out.push(new THREE.Vector2(
          (1 - t) ** 2 * from.x + 2 * t * (1 - t) * p.x + t * t * to.x,
          (1 - t) ** 2 * from.y + 2 * t * (1 - t) * p.y + t * t * to.y,
        ));
      }
    });
    return new THREE.Shape(out);
  }

  function roundedRect(w, h, r) {
    return softShape([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], r, 8);
  }

  /** Turns a (radius, height) outline round the Y axis. */
  function lathe(points, segments = 28, creaseAngle = 50) {
    return crease(new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), segments), creaseAngle);
  }

  /** Thin sheet (cloth, paper, foil). `point(u, v)` gives [x, y, z] for u and v from 0 to 1; `thick` may be a function too. */
  function sheet(point, nu, nv, thick, creaseAngle = 50) {
    const e = 1e-3, front = [], back = [];
    const P = (u, v) => new THREE.Vector3(...point(u, v));
    for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
      const u = i / nu, v = j / nv;
      const du = P(Math.min(1, u + e), v).sub(P(Math.max(0, u - e), v));
      const dv = P(u, Math.min(1, v + e)).sub(P(u, Math.max(0, v - e)));
      const n = du.cross(dv).normalize(), t = (typeof thick === 'function' ? thick(u, v) : thick) / 2, p = P(u, v);
      front.push(p.clone().addScaledVector(n, t)); back.push(p.addScaledVector(n, -t));
    }
    const out = [], w = nu + 1;
    const quad = (a, b, c, d) => { for (const p of [a, b, c, a, c, d]) out.push(p.x, p.y, p.z); };
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      const a = j * w + i, b = a + 1, c = b + w, d = a + w;
      quad(front[a], front[b], front[c], front[d]);
      quad(back[b], back[a], back[d], back[c]);
    }
    const top = nv * w;
    for (let i = 0; i < nu; i++) {
      quad(back[i], back[i + 1], front[i + 1], front[i]);
      quad(front[top + i], front[top + i + 1], back[top + i + 1], back[top + i]);
    }
    for (let j = 0; j < nv; j++) {
      const a = j * w, b = a + nu;
      quad(back[a + w], back[a], front[a], front[a + w]);
      quad(front[b + w], front[b], back[b], back[b + w]);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(out), 3));
    return crease(g, creaseAngle);
  }

  const at = (x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) =>
    new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, ry, rz)).setPosition(x, y, z);

  /** Collects geometry for one part and joins it into one mesh per colour, so the whole model stays light to draw. */
  class Part {
    constructor(name, pivot = [0, 0, 0]) {
      this.group = new THREE.Group();
      this.group.name = name;
      this.group.position.set(...pivot);
      this.pivot = pivot;
      this.byColor = new Map();
    }

    /** `color` is one name, or two for extrusions: [face, edge]. `matrix` places it in wallet coordinates. */
    add(geometry, color, matrix = at()) {
      const g = geometry.index ? geometry.toNonIndexed() : geometry.clone();
      g.applyMatrix4(matrix);
      g.translate(-this.pivot[0], -this.pivot[1], -this.pivot[2]);
      const pieces = Array.isArray(color)
        ? g.groups.map((group) => [color[group.materialIndex], group.start, group.count])
        : [[color, 0, g.attributes.position.count]];
      for (const [name, start, count] of pieces) {
        if (!this.byColor.has(name)) this.byColor.set(name, []);
        this.byColor.get(name).push({
          position: g.attributes.position.array.slice(start * 3, (start + count) * 3),
          normal: g.attributes.normal.array.slice(start * 3, (start + count) * 3),
        });
      }
      return this;
    }

    build() {
      for (const [name, list] of this.byColor) {
        const g = new THREE.BufferGeometry();
        for (const key of ['position', 'normal']) {
          const all = new Float32Array(list.reduce((sum, item) => sum + item[key].length, 0));
          let offset = 0;
          for (const item of list) { all.set(item[key], offset); offset += item[key].length; }
          g.setAttribute(key, new THREE.BufferAttribute(all, 3));
        }
        const mesh = new THREE.Mesh(g, material[name]);
        mesh.name = `${this.group.name}_${name}`;
        mesh.castShadow = mesh.receiveShadow = true;
        this.group.add(mesh);
      }
      return this.group;
    }
  }

  // ---------------------------------------------------------------- the rupee sign, as one outline
  // Two horizontal bars, a curved bowl on the right and a diagonal leg. 0.95 wide, 1.4 high, returned centred.

  function rupeeShape(height, arcSteps = 8) {
    const cx = 0.36, cy = 1.025, outer = 0.375, inner = 0.205;      // the bowl: a ring round (cx, cy)
    const topBar = [1.23, 1.40], midBar = [0.945, 1.105];
    const arc = (radius, y0, y1) => {                               // right half of the ring, from height y0 to y1
      const a0 = Math.asin(THREE.MathUtils.clamp((y0 - cy) / radius, -1, 1));
      const a1 = Math.asin(THREE.MathUtils.clamp((y1 - cy) / radius, -1, 1));
      const n = Math.max(2, Math.ceil(arcSteps * Math.abs(a1 - a0) / 1.6));
      return Array.from({ length: n + 1 }, (_, i) => {
        const a = a0 + (a1 - a0) * i / n;
        return [cx + Math.cos(a) * radius, cy + Math.sin(a) * radius];
      });
    };
    const points = [
      [0, topBar[1]], [0, topBar[0]],                               // top bar, left end
      ...arc(inner, cy + inner, midBar[1]),                         // inside of the bowl, between the bars
      [0, midBar[1]], [0, midBar[0]],                               // middle bar, left end
      ...arc(inner, midBar[0], cy - inner),                         // inside of the bowl, below the bars
      [0, cy - inner], [0, 0.655],                                  // foot of the bowl, left end
      [0.50, 0], [0.755, 0], [0.250, cy - outer],                   // diagonal leg
      ...arc(outer, cy - outer, midBar[0]),                         // outside of the bowl
      [0.95, midBar[0]], [0.95, midBar[1]],                         // middle bar, right end
      ...arc(outer, midBar[1], topBar[0]),
      [0.95, topBar[0]], [0.95, topBar[1]],                         // top bar, right end
    ];
    const s = height / 1.4;
    return softShape(points.map(([x, y]) => [(x - 0.475) * s, (y - 0.7) * s]), 0.055 * s, 3);          // must stay larger than the bevel used on it
  }

  // ---------------------------------------------------------------- wallet
  // Working units: the wallet stands on y = 0, upright. It is tilted, scaled and centred at the end.

  const W = 1.30, H = 0.94, THICK = 0.085;      // size and thickness of each padded cover
  const LEAN = 0.105, GAP = 0.075;              // covers lean apart, so the wallet is slightly open at the top
  const RIGHT = 0.15, LEFT = 0.05;              // corner radii: soft on the free side, tight at the fold
  const TILT = THREE.MathUtils.degToRad(15);
  const inner = (y) => GAP + y * Math.tan(LEAN); // half the space between the covers at height y

  /** Outline of a cover, `inset` inside its edge, as points going round anticlockwise. */
  const outline = (w, h, inset, perCorner = 9) => {
    const points = [];
    const corners = [[1, -1, RIGHT, -90], [1, 1, RIGHT, 0], [-1, 1, LEFT, 90], [-1, -1, LEFT, 180]];
    for (const [sx, sy, r, start] of corners) for (let k = 0; k <= perCorner; k++) {
      const a = THREE.MathUtils.degToRad(start + 90 * k / perCorner), radius = Math.max(r - inset, 0.004);
      const cx = sx * (w / 2 - Math.max(r, inset + 0.004)), cy = sy * (h / 2 - Math.max(r, inset + 0.004));
      points.push([cx + Math.cos(a) * radius, cy + Math.sin(a) * radius]);
    }
    return points;
  };

  /** Padded slab: the same outline repeated at each [inset, z] of the profile, closed at both ends. */
  const padded = (w, h, profile) => {
    const rings = profile.map(([inset, z]) => outline(w, h, inset).map(([x, y]) => [x, y, z]));
    const n = rings[0].length, out = [];
    for (let r = 0; r < rings.length - 1; r++) for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, a = rings[r][i], b = rings[r][j], c = rings[r + 1][j], d = rings[r + 1][i];
      out.push(...a, ...b, ...c, ...a, ...c, ...d);
    }
    const first = rings[0], last = rings[rings.length - 1];
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      out.push(0, 0, first[0][2], ...first[j], ...first[i], 0, 0, last[0][2], ...last[i], ...last[j]);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(out), 3));
    return crease(g, 55);
  };

  const wallet = new Part('wallet', [0, H / 2, 0]);
  const T = THICK / 2, SEAM = 0.062;                                // the stitched seam runs this far inside the edge
  const coverProfile = [
    [0.030, -T], [0.012, -T + 0.008], [0.002, -T + 0.026], [0, 0], [0.004, T - 0.030], [0.014, T - 0.014], [0.030, T - 0.004], [0.044, T - 0.003],
    [SEAM - 0.008, T - 0.011], [SEAM, T - 0.014], [SEAM + 0.008, T - 0.011], [SEAM + 0.024, T + 0.004], [SEAM + 0.055, T + 0.015], [SEAM + 0.10, T + 0.020],
  ];
  const cover = padded(W, H, coverProfile);
  // `front` and `back` place things on a cover: x and y from its middle, z outwards
  const coverAt = (side) => at(0, 0, side * GAP, side * LEAN).multiply(at(0, H / 2, side * T, 0, side > 0 ? 0 : Math.PI));
  const front = coverAt(1), back = coverAt(-1);
  // the back cover is a mirror image, so the fold stays on the left for both
  const mirrored = (geometry) => {
    const g = geometry.clone().scale(-1, 1, 1);
    const p = g.attributes.position.array, n = g.attributes.normal.array;
    for (const array of [p, n]) for (let i = 0; i < array.length; i += 9) for (let k = 0; k < 3; k++) {
      const swap = array[i + 3 + k]; array[i + 3 + k] = array[i + 6 + k]; array[i + 6 + k] = swap;
    }
    return g;
  };
  wallet.add(cover, 'navy', front).add(mirrored(cover), 'navy', back);

  // dark lining inside each cover, stopping a little below the top edge
  const lining = padded(W - 0.05, H - 0.05, [[0.02, -0.016], [0, -0.004], [0, 0.004], [0.012, 0.016]]);
  wallet.add(lining, 'dark', front.clone().multiply(at(0.008, -0.004, -T - 0.010)));
  wallet.add(mirrored(lining), 'dark', back.clone().multiply(at(-0.008, -0.004, -T - 0.010)));

  // soft, round-edged leather: full thickness inside, rounding off to nothing at the edges
  const soften = (distance, full, round) => {
    const t = THREE.MathUtils.clamp(distance / round, 0, 1);
    return full * Math.max(0.06, Math.sqrt(1 - (1 - t) ** 2));
  };
  const ease = (t) => 0.5 - 0.5 * Math.cos(Math.PI * t);            // more rows near the edges

  // the fold: leather running round the left side from one cover to the other
  wallet.add(sheet((u, v) => {
    const y = 0.012 + ease(v) * (H - 0.034), a = Math.PI * u, reach = inner(y) + THICK - 0.034;
    return [-W / 2 + 0.050 - Math.pow(Math.sin(a), 0.75) * 0.135, y, -Math.cos(a) * reach];
  }, 22, 14, (u, v) => soften(Math.min(Math.min(v, 1 - v) * H * 0.75, Math.min(u, 1 - u) * 0.55 + 0.004), 0.052, 0.03), 60), 'navy');

  // right side and bottom: a dark gusset folded inwards
  wallet.add(sheet((u, v) => {
    const y = 0.09 + v * (H - 0.27), k = 2 * u - 1;
    return [W / 2 - 0.085 - 0.085 * (1 - Math.abs(k)) ** 0.8, y, -k * (inner(y) + 0.012)];
  }, 12, 6, 0.016, 40), 'dark');
  wallet.add(sheet((u, v) => {
    const k = 2 * v - 1;
    return [-0.06 + (u - 0.5) * (W - 0.22), 0.045 + 0.03 * (1 - k * k), -k * (inner(0.05) + 0.015)];
  }, 4, 8, 0.02, 50), 'dark');

  // stitching: short, slightly raised threads lying in the seam of both covers
  // one stitch: a six-sided bar with rounded ends, lying along x
  const thread = crease(new THREE.LatheGeometry([[0, -0.0165], [0.0050, -0.0135], [0.0058, -0.0095], [0.0058, 0.0095], [0.0050, 0.0135], [0, 0.0165]]
    .map(([r, y]) => new THREE.Vector2(r, y)), 6), 75).rotateZ(-Math.PI / 2);
  const stitch = (points, spacing, place) => {                      // `points` is a closed line
    const curve = new THREE.CurvePath();
    points.forEach(([x, y], i) => {
      const [x2, y2] = points[(i + 1) % points.length];
      if (Math.hypot(x2 - x, y2 - y) > 1e-6) curve.add(new THREE.LineCurve(new THREE.Vector2(x, y), new THREE.Vector2(x2, y2)));
    });
    const count = Math.round(curve.getLength() / spacing);
    for (let i = 0; i < count; i++) {
      const p = curve.getPoint((i + 0.5) / count), t = curve.getTangent((i + 0.5) / count);
      wallet.add(thread, 'thread', place.clone().multiply(at(p.x, p.y, T - 0.009, 0, 0, Math.atan2(t.y, t.x))));
    }
  };
  stitch(outline(W, H, SEAM), 0.049, front);
  stitch(outline(W, H, SEAM).map(([x, y]) => [-x, y]).reverse(), 0.049, back);

  // big raised rupee sign on the front
  wallet.add(extrude(rupeeShape(0.56, 18), 0.075, 0.014, 5), 'white', front.clone().multiply(at(-0.10, 0, T + 0.020 + 0.0325)));

  // ---------------------------------------------------------------- clasp: a strap from the back, round the right side, to the front

  const CLASP_Y = H * 0.52, STRAP = 0.105, TIP = W / 2 - 0.30;      // half the strap's width, and where its round end stops
  const clasp = new Part('clasp', [W / 2, CLASP_Y, 0]);
  const strapPath = new THREE.CurvePath();
  const lift = 0.040, zs = inner(CLASP_Y) + THICK + lift - 0.004, edge = W / 2 - 0.05, roundness = 0.105;
  const V2 = (x, z) => new THREE.Vector2(x, z);
  strapPath.add(new THREE.LineCurve(V2(W / 2 - 0.34, -zs), V2(edge, -zs)));
  strapPath.add(new THREE.CubicBezierCurve(V2(edge, -zs), V2(edge + roundness * 0.75, -zs), V2(edge + roundness, -zs + 0.05), V2(edge + roundness, -zs + 0.13)));
  strapPath.add(new THREE.LineCurve(V2(edge + roundness, -zs + 0.13), V2(edge + roundness, zs - 0.13)));
  strapPath.add(new THREE.CubicBezierCurve(V2(edge + roundness, zs - 0.13), V2(edge + roundness, zs - 0.05), V2(edge + roundness * 0.75, zs), V2(edge, zs)));
  strapPath.add(new THREE.LineCurve(V2(edge, zs), V2(TIP, zs)));
  const strapLength = strapPath.getLength();
  const strapSpot = (s, across) => {                                // s from 0 at the back end to 1 at the tip; across in -1..1
    const p = strapPath.getPoint(THREE.MathUtils.clamp(s, 0, 1));
    const fromTip = Math.min(s, 1 - s) * strapLength;
    const half = fromTip < STRAP ? Math.sqrt(Math.max(0.0004, STRAP ** 2 - (STRAP - fromTip) ** 2)) : STRAP;
    const y = across * half;
    return [p.x, CLASP_Y + y, p.y + Math.sign(p.y) * y * Math.tan(LEAN) * Math.min(1, Math.abs(p.y) / zs)];
  };
  // rows bunch up at both ends, where the outline is round
  const alongStrap = (u) => u < 0.2 ? 0.13 * (1 - Math.cos(u / 0.2 * Math.PI / 2)) : u > 0.8 ? 1 - 0.13 * (1 - Math.cos((1 - u) / 0.2 * Math.PI / 2)) : 0.13 + 0.74 * (u - 0.2) / 0.6;
  clasp.add(sheet((v, u) => strapSpot(alongStrap(u), 1 - 2 * ease(v)), 12, 60, (v, u) => {
    const s = alongStrap(u);
    return soften(Math.min(Math.min(ease(v), 1 - ease(v)) * STRAP * 2, Math.min(s, 1 - s) * strapLength), 0.046, 0.024);
  }, 60), 'dark');
  const strapThread = thread.clone().scale(0.85, 0.85, 0.85);
  for (const side of [-1, 1]) for (let k = 0; k < 20; k++) {
    const s = 0.145 + 0.71 * (k + 0.5) / 20;
    const [x, y, z] = strapSpot(s, side * 0.74), [x2, , z2] = strapSpot(s + 0.004, side * 0.74);
    const dir = new THREE.Vector2(x2 - x, z2 - z).normalize();      // the outside of the strap is to the right of its direction
    clasp.add(strapThread, 'thread', at(x + dir.y * 0.0235, y, z - dir.x * 0.0235, 0, Math.atan2(-dir.y, dir.x)));
  }
  // round white button in a thin orange ring
  const button = at(TIP + STRAP, CLASP_Y, zs + 0.020, LEAN).multiply(at(0, 0, 0, Math.PI / 2));
  clasp.add(lathe([[0, 0], [0.066, 0], [0.069, 0.004], [0.066, 0.009], [0, 0.009]], 40), 'orange', button);
  clasp.add(lathe([[0, 0.004], [0.057, 0.004], [0.0605, 0.010], [0.0605, 0.020], [0.057, 0.027], [0.050, 0.031], [0.043, 0.030], [0.037, 0.0265], [0.020, 0.0255], [0, 0.0255]], 40, 60), 'white', button);

  // ---------------------------------------------------------------- two plain cards

  const CARD_W = 0.78, CARD_H = 0.56;
  const cardBody = extrude(softShape([[-CARD_W / 2, 0], [CARD_W / 2, 0], [CARD_W / 2, CARD_H], [-CARD_W / 2, CARD_H]], 0.055, 8), 0.018, 0.005, 3);
  const makeCard = (name, color, x, y, z, turn) => {
    const part = new Part(name).add(cardBody, color).build();
    part.position.set(x, y - H / 2, z);
    part.rotation.set(-LEAN * 0.8, 0, turn);
    return part;
  };

  // ---------------------------------------------------------------- coins: raised rim, milled edge, a raised sign on both sides
  // Drawn with a radius of 1, then scaled for each coin.

  const EDGE = 84, coinShape = new THREE.Shape(Array.from({ length: EDGE }, (_, i) => {
    const a = i / EDGE * Math.PI * 2, r = i % 2 ? 0.986 : 1;
    return new THREE.Vector2(Math.cos(a) * r, Math.sin(a) * r);
  }));
  const coinBody = extrude(coinShape, 0.36, 0.03, 2, 1, 25);
  const coinRim = lathe([[0.965, 0.165], [0.950, 0.203], [0.905, 0.218], [0.860, 0.203], [0.842, 0.170]], 44, 80).rotateX(Math.PI / 2);
  const coinFace = lathe([[0, -0.186], [0.846, -0.186], [0.846, 0.186], [0, 0.186]], 40).rotateX(Math.PI / 2);
  const coinMark = extrude(rupeeShape(1.06, 5), 0.10, 0.022, 1, 12);
  const makeCoin = (name, x, y, z, radius, rx, ry, rz) => {
    const part = new Part(name).add(coinBody, 'white').add(coinFace, 'cream');
    for (const side of [0, Math.PI]) {
      part.add(coinRim, 'navy', at(0, 0, 0, 0, side));
      part.add(coinMark, 'navy', at(0, 0, 0, 0, side).multiply(at(0, 0, 0.186)));
    }
    const group = part.build();
    group.position.set(x, y, z);
    group.rotation.set(rx, ry, rz);
    group.scale.setScalar(radius);
    return group;
  };

  // ---------------------------------------------------------------- put together, tilt, scale and centre

  const model = new THREE.Group();
  model.name = 'rupeeWallet';
  const walletGroup = wallet.build(), claspGroup = clasp.build();
  claspGroup.position.sub(walletGroup.position);
  walletGroup.add(
    claspGroup,
    makeCard('card1', 'card', 0.05, 0.60, -0.105, 0.03),
    makeCard('card2', 'peach', 0.06, 0.48, -0.055, -0.09),
  );
  walletGroup.rotation.z = TILT;
  const rig = new THREE.Group();
  rig.name = 'rig';
  rig.add(walletGroup);

  // the coins follow a sweeping curve: out of the opening on the left, up and over to the right, the largest on top
  const arc = new THREE.CubicBezierCurve(
    new THREE.Vector2(-0.42, 0.93), new THREE.Vector2(-0.70, 1.56), new THREE.Vector2(-0.10, 1.76), new THREE.Vector2(0.70, 1.92));
  const COINS = [                                                   // [place on the curve 0..1, z, radius, and the coin's own three angles]
    [0.000, 0.040, 0.082, -0.25, 0.55, 0.20],
    [0.121, 0.080, 0.094, -0.10, -0.62, -0.25],
    [0.257, 0.100, 0.108, -0.42, 0.30, 0.45],
    [0.410, 0.120, 0.124, 0.22, 0.62, -0.15],
    [0.583, 0.135, 0.142, -0.30, -0.50, 0.30],
    [0.779, 0.150, 0.162, -0.12, 0.66, -0.32],
    [1.000, 0.170, 0.186, -0.22, -0.25, 0.16],
  ];
  COINS.forEach(([place, z, radius, rx, ry, rz], i) => {
    const { x, y } = arc.getPointAt(place);
    rig.add(makeCoin(`coin${i + 1}`, x, y, z, radius, rx, ry, rz));
  });
  model.add(rig);

  // fit inside 2 x 2 x 2 with a little room for the coins to float
  rig.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(rig, true);
  const size = bounds.getSize(new THREE.Vector3()), centre = bounds.getCenter(new THREE.Vector3());
  const fit = 1.86 / Math.max(size.x, size.y, size.z);
  rig.scale.setScalar(fit);
  rig.position.copy(centre).multiplyScalar(-fit);
  return model;
}
