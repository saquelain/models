// Traditional Indian fighter kite (patang) in flight, built entirely from code.
// Usage:  import * as THREE from 'three';  import { createModel } from './createModel.js';  scene.add(createModel(THREE));
//
// Y up, front facing +Z, centred on the origin, inside a 2 x 2 x 2 box. No lights, camera, floor or background.
// Named parts (model.getObjectByName(name)) and their pivots:
//   mainKite      paper, rupee sign, sticks and bridle          pivot: the middle of the kite; already tilted 25 degrees
//   fin           peach fin, a child of mainKite                pivot: the bottom tip of the kite
//   string        the long line                                 pivot: where it is tied to the bridle
//   smallKite1    white kite, further back                      pivot: its middle
//   smallKite2    navy kite, further back                       pivot: its middle
// Two extras for animating the string:
//   stringKnot    an empty child of mainKite, at the point the string is tied to
//   the string's geometry has an attribute `along`: 0 at the kite, 1 at the free end

export function createModel(THREE) {
  const WHITE = 0xffffff, NAVY = 0x303289, DARK = 0x14153f, PEACH = 0xffb98a, ORANGE = 0xfd6101;
  // Every sheet of paper is a closed solid with its own front, back and edges, so the kite is visible from both sides.
  // (THREE.DoubleSide is not needed for that, and would let hidden edges sparkle through such thin paper.)
  const matte = (name, color, roughness = 0.85) =>
    new THREE.MeshStandardMaterial({ name, color, roughness, metalness: 0 });
  const material = {
    white: matte('white', WHITE), navy: matte('navy', NAVY), dark: matte('dark', DARK),
    peach: matte('peach', PEACH), orange: matte('orange', ORANGE),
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

    /** `color` is one name, or two for extrusions: [face, edge]. `matrix` places it in kite coordinates. */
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

  /** Cuts long triangle edges in half until none is longer than `longest`, so a flat shape can be bent smoothly. */
  function refine(geometry, longest) {
    let list = Array.from((geometry.index ? geometry.toNonIndexed() : geometry).attributes.position.array);
    for (let pass = 0; pass < 8; pass++) {
      const out = [];
      let cuts = 0;
      for (let i = 0; i < list.length; i += 9) {
        const p = [0, 3, 6].map((k) => list.slice(i + k, i + k + 3));
        const mid = [0, 1, 2].map((k) => {
          const a = p[k], b = p[(k + 1) % 3];
          return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) > longest ? a.map((v, n) => (v + b[n]) / 2) : null;
        });
        const n = mid.filter(Boolean).length;
        cuts += n;
        if (n === 0) out.push(...p[0], ...p[1], ...p[2]);
        else if (n === 3) {
          out.push(...p[0], ...mid[0], ...mid[2], ...mid[0], ...p[1], ...mid[1], ...mid[2], ...mid[1], ...p[2], ...mid[0], ...mid[1], ...mid[2]);
        } else {
          const k = n === 1 ? mid.findIndex(Boolean) : (mid.findIndex((m) => !m) + 1) % 3;   // first cut edge
          const [a, b, c] = [p[k], p[(k + 1) % 3], p[(k + 2) % 3]], m = mid[k], q = mid[(k + 1) % 3];
          if (n === 1) out.push(...a, ...m, ...c, ...m, ...b, ...c);
          else out.push(...m, ...b, ...q, ...a, ...m, ...q, ...a, ...q, ...c);
        }
      }
      list = out;
      if (!cuts) break;
    }
    return new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(new Float32Array(list), 3));
  }

  // ---------------------------------------------------------------- the kite's shape
  // Drawn upright in the x-y plane, then bent by the wind. Slightly wider than tall.

  const NOSE = [0, 0.49], TAIL = [0, -0.54], WING = 0.645, WING_Y = 0.10;
  const LEFT = [-WING, WING_Y], RIGHT = [WING, WING_Y];
  const PAPER = 0.007;

  /** How far the wind bends the paper at (x, y): wings swept back, a soft belly on each side of the spine. */
  const wind = (x, y) => {
    const side = Math.abs(x) / WING;
    return -0.44 * x * x - 0.10 * (y - 0.05) ** 2 - 0.045 * Math.sin(Math.PI * Math.min(1, side)) ** 2 * Math.cos(1.6 * y) + 0.012 * Math.sin(4.4 * x + 3.0 * y);
  };
  /** Point `off` in front of the paper. */
  const onKite = (x, y, off = 0) => {
    const e = 1e-3;
    const n = new THREE.Vector3(-(wind(x + e, y) - wind(x - e, y)) / (2 * e), -(wind(x, y + e) - wind(x, y - e)) / (2 * e), 1).normalize();
    return new THREE.Vector3(x, y, wind(x, y)).addScaledVector(n, off);
  };
  /** Place on the diamond: s runs from the tail to the right wing, t from the tail to the left wing. */
  const diamond = (s, t) => [
    (1 - s) * (1 - t) * TAIL[0] + s * (1 - t) * RIGHT[0] + s * t * NOSE[0] + (1 - s) * t * LEFT[0],
    (1 - s) * (1 - t) * TAIL[1] + s * (1 - t) * RIGHT[1] + s * t * NOSE[1] + (1 - s) * t * LEFT[1],
  ];
  const wire = (points, radius, sides = 6) =>
    crease(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), points.length * 2, radius, sides, false), 180);
  /** Bends a flat shape onto the paper, `off` in front of it. */
  const bend = (geometry, longest, off, creaseAngle = 40) => {
    const g = refine(geometry, longest), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) p.setXYZ(i, ...onKite(p.getX(i), p.getY(i), off + p.getZ(i)).toArray());
    return crease(g, creaseAngle);
  };
  const bead = (radius, segments = 12) => crease(new THREE.SphereGeometry(radius, segments, Math.ceil(segments * 0.7)), 180);

  // ---------------------------------------------------------------- main kite

  const mainKite = new Part('mainKite');

  // Joined sheets of paper: a navy centre, then a white band and a dark tip across each corner.
  // Each sheet overlaps the next a little, like a glued seam.
  const LAP = 0.008, STEP = 0.0015;
  const half = (y) => WING * (y > WING_Y ? (NOSE[1] - y) / (NOSE[1] - WING_Y) : (y - TAIL[1]) / (WING_Y - TAIL[1]));   // half the kite's width at height y
  const upper = (x) => WING_Y + (NOSE[1] - WING_Y) * (1 - Math.abs(x) / WING);     // top and bottom edge at x
  const lower = (x) => WING_Y - (WING_Y - TAIL[1]) * (1 - Math.abs(x) / WING);
  const across = (y0, y1, off, color) => mainKite.add(sheet((u, v) => {            // band between two heights
    const y = y0 + (y1 - y0) * v;
    return onKite((2 * u - 1) * half(y), y, off).toArray();
  }, 16, 6, PAPER, 40), color);
  const upright = (x0, x1, off, color) => mainKite.add(sheet((u, v) => {           // band between two distances from the spine
    const x = x0 + (x1 - x0) * u;
    return onKite(x, lower(x) + (upper(x) - lower(x)) * v, off).toArray();
  }, 6, 16, PAPER, 40), color);

  const TOP_CUT = 0.315, TOP_TIP = 0.405, LOW_CUT = -0.295, LOW_TIP = -0.415, SIDE_CUT = 0.315, SIDE_TIP = 0.485;
  const middle = new THREE.Shape([
    [-half(TOP_CUT + LAP), TOP_CUT + LAP], [-SIDE_CUT - LAP, upper(SIDE_CUT + LAP)], [-SIDE_CUT - LAP, lower(SIDE_CUT + LAP)], [-half(LOW_CUT - LAP), LOW_CUT - LAP],
    [half(LOW_CUT - LAP), LOW_CUT - LAP], [SIDE_CUT + LAP, lower(SIDE_CUT + LAP)], [SIDE_CUT + LAP, upper(SIDE_CUT + LAP)], [half(TOP_CUT + LAP), TOP_CUT + LAP],
  ].map(([x, y]) => new THREE.Vector2(x, y)));
  mainKite.add(bend(extrude(middle, PAPER, 0), 0.05, 0), 'navy');
  across(TOP_CUT, TOP_TIP + LAP, STEP, 'white'); across(TOP_TIP, NOSE[1], STEP * 2, 'dark');
  across(LOW_TIP - LAP, LOW_CUT, STEP, 'white'); across(TAIL[1], LOW_TIP, STEP * 2, 'dark');
  upright(SIDE_CUT, SIDE_TIP + LAP, STEP, 'white'); upright(SIDE_TIP, WING, STEP * 2, 'dark');
  upright(-SIDE_TIP - LAP, -SIDE_CUT, STEP, 'white'); upright(-WING, -SIDE_TIP, STEP * 2, 'dark');

  // a thread sewn into the edge all round
  const corners = [TAIL, RIGHT, NOSE, LEFT];
  corners.forEach((from, i) => {
    const to = corners[(i + 1) % 4];
    mainKite.add(wire(Array.from({ length: 13 }, (_, k) => {
      const t = k / 12;
      return onKite(from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t, 0.002);
    }), 0.0065), 'dark');
  });

  // the rupee sign, bent to follow the paper
  const SIGN = 0.47, SIGN_Y = 0.01;
  const flat = extrude(rupeeShape(SIGN, 18), 0.011, 0.003, 2).translate(0, SIGN_Y, 0);
  mainKite.add(bend(flat, 0.03, PAPER / 2 + 0.0045), 'white');

  // two sticks on the back: a straight spine, and a bow from wing to wing
  const BOW_TOP = 0.285;
  const bowAt = (x) => WING_Y + (BOW_TOP - WING_Y) * (1 - (x / WING) ** 2);
  const backOf = (x, y) => onKite(x, y, -0.017);
  mainKite.add(wire(Array.from({ length: 13 }, (_, k) => backOf(0, NOSE[1] - 0.004 + (TAIL[1] - 0.05 - NOSE[1]) * k / 12)), 0.0105, 8), 'peach');
  mainKite.add(wire(Array.from({ length: 25 }, (_, k) => {
    const x = (WING - 0.006) * (k / 12 - 1);
    const p = backOf(x, bowAt(x));
    p.z -= 0.014 * (1 - Math.abs(x / WING)) ** 0.5;                 // passes behind the spine
    return p;
  }), 0.0085, 8), 'peach');
  // small paper patches that hold the sticks
  const patch = (x, y, w, h, turn, over = 0.025) => mainKite.add(sheet((u, v) => {
    const a = (u - 0.5) * w, b = (v - 0.5) * h, c = Math.cos(turn), d = Math.sin(turn);
    const px = x + a * c - b * d, py = y + a * d + b * c;
    return onKite(px, py, -0.006 - over * Math.exp(-((b / 0.016) ** 4))).toArray();
  }, 4, 14, 0.003, 60), 'white');
  patch(0, 0.40, 0.045, 0.085, Math.PI / 2); patch(0, -0.40, 0.045, 0.085, Math.PI / 2);
  for (const side of [-1, 1]) patch(side * 0.30, bowAt(0.30), 0.042, 0.068, side * -0.265, 0.034);

  // bridle on the back: two threads from the spine to one knot
  const KNOT = new THREE.Vector3(0, -0.10, -0.23);
  for (const y of [BOW_TOP, -0.36]) {
    mainKite.add(wire([backOf(0, y), backOf(0, y).lerp(KNOT, 0.5), KNOT], 0.0045), 'dark');
    mainKite.add(bead(0.016), 'orange', at(...backOf(0, y).toArray()));
  }
  mainKite.add(bead(0.02), 'orange', at(...KNOT.toArray()));

  // ---------------------------------------------------------------- fin

  const finTop = onKite(TAIL[0], TAIL[1] + 0.05, 0.020);
  const fin = new Part('fin', onKite(TAIL[0], TAIL[1]).toArray());
  const FIN_W = 0.30, FIN_H = 0.24;
  const finPoint = (u, v, off = 0) => {                             // narrow at the kite, wide and slightly fluttering at the bottom
    const down = 1 - v, x = (u - 0.5) * (0.030 + FIN_W * down);
    return [x, finTop.y - down * FIN_H + 0.05 * down * (2 * u - 1) ** 2 * 0.4,
      finTop.z + off - 0.05 * down + 0.020 * down * Math.sin(u * Math.PI * 3 + 0.6) + 0.03 * down * down];
  };
  fin.add(sheet((u, v) => finPoint(u, v), 20, 12, 0.006, 40), 'peach');
  fin.add(sheet((u, v) => finPoint(u, 0.10 + v * 0.10, 0.0045), 20, 2, 0.003, 40), 'orange');

  // ---------------------------------------------------------------- small kites: plain paper with two sticks and a fin

  const smallKite = (name, color, stick, x, y, z, size, rx, ry, rz) => {
    const part = new Part(name);
    part.add(sheet((u, v) => onKite(...diamond(u, v)).toArray(), 16, 16, 0.016, 40), color);
    part.add(sheet((u, v) => { const p = finPoint(u, v); p[2] -= 0.006; return p; }, 8, 5, 0.014, 40), color);
    part.add(wire(Array.from({ length: 7 }, (_, k) => onKite(0, 0.47 - 1.03 * k / 6, -0.026)), 0.014, 5), stick);
    part.add(wire(Array.from({ length: 13 }, (_, k) => { const bx = 0.63 * (k / 6 - 1); return onKite(bx, bowAt(bx), -0.026); }), 0.012, 5), stick);
    const group = part.build();
    group.position.set(x, y, z);
    group.rotation.set(rx, ry, rz);
    group.scale.setScalar(size);
    return group;
  };

  // ---------------------------------------------------------------- put together

  const model = new THREE.Group();
  model.name = 'patang';
  const rig = new THREE.Group();
  rig.name = 'rig';
  model.add(rig);

  const kite = mainKite.build(), finGroup = fin.build();
  kite.add(finGroup);
  const knot = new THREE.Object3D();
  knot.name = 'stringKnot';
  knot.position.copy(KNOT);
  kite.add(knot);
  kite.position.set(0.36, 0.42, 0);
  kite.rotation.set(-0.16, -0.10, THREE.MathUtils.degToRad(-25), 'ZXY');   // nose to the upper right
  rig.add(
    kite,
    smallKite('smallKite1', 'white', 'peach', -0.40, 0.56, -0.42, 0.235, -0.15, 0.25, -0.50),
    smallKite('smallKite2', 'navy', 'peach', 0.74, -0.40, -0.50, 0.20, -0.10, -0.25, -0.22),
  );

  // the string: one big S from the bridle to the lower left
  rig.updateMatrixWorld(true);
  const tied = knot.getWorldPosition(new THREE.Vector3());
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const line = new THREE.CurvePath();
  line.add(new THREE.CubicBezierCurve3(V(0, 0, 0), V(0.06, -0.78, 0.10), V(0.02, -1.28, 0.24), V(-0.50, -1.02, 0.24)));
  line.add(new THREE.CubicBezierCurve3(V(-0.50, -1.02, 0.24), V(-0.90, -0.82, 0.24), V(-1.12, -0.86, 0.20), V(-1.22, -1.26, 0.18)));
  const STEPS = 220, SIDES = 14, RADIUS = 0.0165;
  const tube = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(line.getPoints(24)), STEPS, RADIUS, SIDES, false);
  const tubePoints = tube.attributes.position, ringCentre = new THREE.Vector3(), rim = new THREE.Vector3();
  [[0, 0], [1, 0.75], [STEPS - 1, 0.75], [STEPS, 0]].forEach(([ring, scale]) => {     // rounded ends
    const first = ring * (SIDES + 1);
    ringCentre.set(0, 0, 0);
    for (let k = 0; k < SIDES; k++) ringCentre.add(rim.fromBufferAttribute(tubePoints, first + k));
    ringCentre.divideScalar(SIDES);
    for (let k = 0; k <= SIDES; k++) {
      rim.fromBufferAttribute(tubePoints, first + k).sub(ringCentre).multiplyScalar(scale).add(ringCentre);
      tubePoints.setXYZ(first + k, rim.x, rim.y, rim.z);
    }
  });
  const along = new Float32Array(tube.attributes.position.count);
  for (let i = 0; i < along.length; i++) along[i] = Math.floor(i / (SIDES + 1)) / STEPS;
  tube.setAttribute('along', new THREE.BufferAttribute(along, 1));
  const string = new THREE.Group();
  string.name = 'string';
  string.position.copy(tied);
  const stringMesh = new THREE.Mesh(tube, material.dark);
  stringMesh.name = 'string_dark';
  stringMesh.castShadow = stringMesh.receiveShadow = true;
  string.add(stringMesh);
  rig.add(string);

  // fit inside 2 x 2 x 2 with room to sway, centred
  rig.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(rig, true);
  const size = bounds.getSize(new THREE.Vector3()), centre = bounds.getCenter(new THREE.Vector3());
  const fit = 1.84 / Math.max(size.x, size.y, size.z);
  rig.scale.setScalar(fit);
  rig.position.copy(centre).multiplyScalar(-fit);
  return model;
}
