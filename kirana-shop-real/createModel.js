// Kirana shop, a little more realistic: a small Indian neighbourhood grocery, built entirely from code.
// Usage:  import * as THREE from 'three';  import { createModel } from './createModel.js';  scene.add(createModel(THREE));
//
// Y up, front facing +Z, centred on the origin, inside a 2 x 2 x 2 box. No lights, camera, floor or background.
// Named parts (model.getObjectByName(name)), each with its pivot where it is natural to animate it:
//   shop            base, walls, frame, shelves, sign board, sack, crate   pivot: ground, middle of the shop
//   awning          fabric, scalloped edge and metal arms                  pivot: where it meets the wall
//   rupeeSign       the big sign on the roof                               pivot: its foot
//   counter         the white counter                                      pivot: ground
//   paymentMachine  card machine (the receipt is its child)                pivot: where it stands on the counter
//   receipt         the paper                                              pivot: the slot it comes out of
//   coin1..coin3    floating coins, faces towards +Z                       pivot: their centre

export function createModel(THREE) {
  const WHITE = 0xffffff, NAVY = 0x303289, DARK = 0x14153f, CREAM = 0xfff6f0, PEACH = 0xffb98a, ORANGE = 0xfd6101;
  const standard = (name, color, roughness, extra = {}) => new THREE.MeshStandardMaterial({ name, color, roughness, metalness: 0, ...extra });
  const material = {
    white: standard('white', WHITE, 0.78),
    navy: standard('navy', NAVY, 0.72),
    dark: standard('dark', DARK, 0.6),
    cream: standard('cream', CREAM, 0.85),
    peach: standard('peach', PEACH, 0.8),
    orange: standard('orange', ORANGE, 0.7),
    metal: standard('metal', WHITE, 0.38, { metalness: 0.25 }),
    screen: standard('screen', DARK, 0.18),
    glass: standard('glass', WHITE, 0.12, { transparent: true, opacity: 0.26, depthWrite: false }),
  };

  // ---------------------------------------------------------------- geometry helpers

  /** Smooths normals across soft edges and keeps edges sharper than `degrees` crisp. */
  function crease(geometry, degrees = 40) {
    const g = geometry.index ? geometry.toNonIndexed() : geometry;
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

  /** Box with rounded edges; `smooth` is the number of steps in each rounded edge (0 = a plain box, for tiny details). */
  function roundedBox(w, h, d, radius = 0.02, smooth = 2) {
    if (smooth === 0) return new THREE.BoxGeometry(w, h, d);
    const r = Math.min(radius, w / 2, h / 2, d / 2);
    const steps = smooth * 2 + 1;
    const g = new THREE.BoxGeometry(1, 1, 1, steps, steps, steps);
    const p = g.attributes.position, n = g.attributes.normal, v = new THREE.Vector3(), s = new THREE.Vector3();
    const half = 0.5 / steps;
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i);
      s.set(Math.sign(v.x), Math.sign(v.y), Math.sign(v.z));
      v.addScaledVector(s, -half).normalize();
      n.setXYZ(i, v.x, v.y, v.z);
      p.setXYZ(i, s.x * (w / 2 - r) + v.x * r, s.y * (h / 2 - r) + v.y * r, s.z * (d / 2 - r) + v.z * r);
    }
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

  /** Round bar from one point to another. */
  function bar(from, to, radius, segments = 8) {
    const a = new THREE.Vector3(...from), b = new THREE.Vector3(...to), way = b.clone().sub(a);
    const g = new THREE.CylinderGeometry(radius, radius, way.length(), segments);
    return g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), way.normalize()))
      .translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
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

    /** `color` is one name, or two for extrusions: [face, edge]. `matrix` places it in shop coordinates. */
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
        mesh.castShadow = name !== 'glass';
        mesh.receiveShadow = true;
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

  // ---------------------------------------------------------------- shop
  // Working units: ground at y = 0. Everything is scaled and centred at the end.

  const X = -0.13;                       // middle of the shop; the sack and crate stand on its right
  const FLOOR = 0.10;                    // top of the paving
  const FRONT = 0.30, BACK = -0.80;      // the shop from front to back
  const WIDTH = 1.24, TOP = 1.44, WALL = 0.065;

  const shop = new Part('shop', [X, 0, 0]);

  // base: a thin rounded slab with paving let into it
  shop.add(extrude(roundedRect(1.96, 1.84, 0.16), 0.078, 0.018, 4), 'white', at(0, 0.039, 0, -Math.PI / 2));
  shop.add(extrude(roundedRect(1.815, 1.695, 0.05), 0.03, 0.004, 1), 'peach', at(0, 0.078, 0, -Math.PI / 2));
  const TILES_X = 6, TILES_Z = 6, tileX = 1.78 / TILES_X, tileZ = 1.66 / TILES_Z;
  for (let i = 0; i < TILES_X; i++) for (let j = 0; j < TILES_Z; j++) {
    const x = -0.89 + tileX * (i + 0.5), z = -0.83 + tileZ * (j + 0.5);
    if (Math.abs(x - X) < WIDTH / 2 - tileX / 2 && z > BACK + tileZ / 2 && z < FRONT - tileZ / 2) continue;   // hidden under the shop
    shop.add(roundedBox(tileX - 0.010, 0.03, tileZ - 0.010, 0.006, 0), 'cream', at(x, FLOOR - 0.015, z));
  }

  // walls, floor and flat roof with a low parapet
  const wallHeight = TOP - FLOOR, wallY = FLOOR + wallHeight / 2, depth = FRONT - BACK, midZ = (FRONT + BACK) / 2;
  shop.add(roundedBox(WIDTH, wallHeight, WALL, 0.012), 'white', at(X, wallY, BACK + WALL / 2));
  for (const side of [-1, 1]) {
    const wx = X + side * (WIDTH / 2 - WALL / 2);
    shop.add(roundedBox(WALL, wallHeight, depth, 0.012), 'white', at(wx, wallY, midZ));
    shop.add(roundedBox(WALL + 0.02, 0.085, depth + 0.01, 0.008), 'cream', at(wx, FLOOR + 0.0425, midZ));
    // a small louvred vent high on each side wall
    const vx = X + side * (WIDTH / 2 + 0.002);
    shop.add(roundedBox(0.024, 0.19, 0.27, 0.008), 'white', at(vx, 1.12, -0.42));
    shop.add(roundedBox(0.012, 0.145, 0.225, 0.003, 0), 'dark', at(vx + side * 0.0085, 1.12, -0.42));
    for (let k = 0; k < 5; k++) shop.add(roundedBox(0.006, 0.026, 0.225, 0.002, 0), 'white', at(vx + side * 0.016, 1.066 + k * 0.027, -0.42, 0, 0, side * 0.5));
  }
  shop.add(roundedBox(WIDTH + 0.02, 0.085, WALL + 0.02, 0.008), 'cream', at(X, FLOOR + 0.0425, BACK + WALL / 2));
  shop.add(roundedBox(WIDTH - 0.12, wallHeight - 0.03, 0.012, 0.003, 1), 'cream', at(X, wallY, BACK + WALL + 0.004));
  shop.add(roundedBox(WIDTH - 0.1, 0.03, depth - 0.05, 0.006, 1), 'peach', at(X, FLOOR + 0.006, midZ));
  shop.add(roundedBox(WIDTH + 0.09, 0.045, depth + 0.09, 0.012, 3), 'white', at(X, TOP + 0.005, midZ));
  shop.add(roundedBox(WIDTH, 0.075, 0.05, 0.01), 'white', at(X, TOP + 0.06, BACK + 0.03));
  for (const side of [-1, 1]) shop.add(roundedBox(0.05, 0.075, depth, 0.01), 'white', at(X + side * (WIDTH / 2 - 0.025), TOP + 0.06, midZ));

  // dark navy frame round the opening: an outer frame with a thinner step inside it
  const frameZ = FRONT + 0.012;
  for (const side of [-1, 1]) {
    shop.add(roundedBox(0.082, wallHeight - 0.03, 0.085, 0.012), 'dark', at(X + side * (WIDTH / 2 - 0.038), wallY - 0.015, frameZ));
    shop.add(roundedBox(0.026, wallHeight - 0.12, 0.05, 0.006, 1), 'navy', at(X + side * (WIDTH / 2 - 0.088), wallY - 0.03, frameZ - 0.012));
  }
  shop.add(roundedBox(WIDTH + 0.006, 0.09, 0.085, 0.012), 'dark', at(X, TOP - 0.065, frameZ));
  shop.add(roundedBox(WIDTH - 0.16, 0.024, 0.09, 0.006, 1), 'dark', at(X, FLOOR + 0.014, frameZ));

  // flat sign board above the awning, with no words: a panel in a slim frame, on two brackets
  const BOARD_Y = TOP + 0.145, BOARD_Z = FRONT + 0.075;
  shop.add(roundedBox(1.17, 0.215, 0.03, 0.008), 'navy', at(X, BOARD_Y, BOARD_Z));
  for (const side of [-1, 1]) {
    shop.add(roundedBox(1.20, 0.02, 0.05, 0.007), 'dark', at(X, BOARD_Y + side * 0.108, BOARD_Z));
    shop.add(roundedBox(0.02, 0.236, 0.05, 0.007), 'dark', at(X + side * 0.59, BOARD_Y, BOARD_Z));
    shop.add(roundedBox(0.03, 0.20, 0.03, 0.006, 1), 'dark', at(X + side * 0.42, TOP + 0.10, BOARD_Z - 0.03));
  }

  // two shelves on brackets
  const SHELF_Z = BACK + 0.22, SHELF_1 = 0.45, SHELF_2 = 0.74;
  for (const y of [SHELF_1, SHELF_2]) {
    shop.add(roundedBox(WIDTH - 2 * WALL, 0.024, 0.27, 0.006), 'navy', at(X, y - 0.012, SHELF_Z));
    for (const bx of [-0.36, 0, 0.36]) {
      shop.add(roundedBox(0.016, 0.075, 0.018, 0.004, 0), 'dark', at(X + bx, y - 0.058, BACK + 0.085));
      shop.add(roundedBox(0.016, 0.014, 0.19, 0.004, 0), 'dark', at(X + bx, y - 0.03, SHELF_Z - 0.02));
    }
  }

  // goods for the shelves; `z` moves an item towards the front (+) or the wall (-)
  const jar = (x, y, r, h, fill, level, lid, z = 0) => {
    const place = at(x, y, SHELF_Z + z), seg = 20;
    shop.add(lathe([[0, 0.002], [r * 0.86, 0.002], [r * 0.93, 0.012], [r * 0.93, h * level], [r * 0.6, h * (level + 0.035)], [0, h * (level + 0.05)]], seg), fill, place);
    shop.add(lathe([[r * 0.9, 0], [r, 0.010], [r, h * 0.70], [r * 0.94, h * 0.78], [r * 0.78, h * 0.83], [r * 0.78, h * 0.87]], seg), 'glass', place);
    shop.add(lathe([[0, h * 0.845], [r * 0.84, h * 0.845], [r * 0.86, h * 0.86], [r * 0.86, h * 0.975], [r * 0.80, h], [0, h]], seg), lid, place);
  };
  const carton = (x, y, w, h, body, mark, turn = 0, z = 0) => {
    const place = (g, color, px, py, pz) => shop.add(g, color, at(x, y, SHELF_Z + z, 0, turn).multiply(at(px, py, pz)));
    place(roundedBox(w, h, 0.09, 0.005, 1), body, 0, h / 2, 0);
    place(roundedBox(w * 1.002, h * 0.34, 0.0915, 0.004, 1), mark, 0, h * 0.40, 0);
    place(roundedBox(w * 0.5, 0.010, 0.002, 0.001, 0), body, 0, h * 0.43, 0.0462);
    place(roundedBox(w * 0.32, 0.007, 0.002, 0.001, 0), body, 0, h * 0.33, 0.0462);
  };
  // a filled pouch: puffy in the middle, flat crimped seals at both ends
  const pouch = (x, y, w, h, body, mark, turn = 0, z = 0) => {
    const place = at(x, y, SHELF_Z + z, -0.10, turn);
    const puff = (u, v) => 0.004 + 0.07 * Math.pow(Math.sin(Math.PI * u), 0.55) * Math.pow(Math.sin(Math.PI * THREE.MathUtils.clamp((v - 0.05) / 0.85, 0, 1)), 0.5);
    shop.add(sheet((u, v) => [(u - 0.5) * w * (1 - 0.07 * Math.sin(Math.PI * v)), v * h, 0], 10, 10, puff, 70), body, place);
    const label = extrude(new THREE.Shape().absellipse(0, 0, w * 0.27, h * 0.15, 0, Math.PI * 2), 0.010, 0.002, 1, 10);
    shop.add(label, mark, place.clone().multiply(at(0, h * 0.47, 0.034)));
    shop.add(roundedBox(w * 0.96, 0.005, 0.0075, 0.001, 0), mark, place.clone().multiply(at(0, h * 0.945, 0)));
  };

  jar(X - 0.475, SHELF_1, 0.057, 0.185, 'peach', 0.62, 'navy', 0.03);
  jar(X - 0.350, SHELF_1, 0.057, 0.185, 'cream', 0.52, 'navy', 0.025);
  jar(X - 0.225, SHELF_1, 0.057, 0.185, 'orange', 0.34, 'navy', 0.03);
  pouch(X - 0.095, SHELF_1, 0.125, 0.185, 'white', 'navy', 0.06, 0.03);
  pouch(X + 0.040, SHELF_1, 0.125, 0.180, 'navy', 'cream', -0.05, 0.035);
  pouch(X + 0.175, SHELF_1, 0.125, 0.185, 'peach', 'white', 0.04, 0.03);
  carton(X + 0.310, SHELF_1, 0.105, 0.165, 'white', 'navy', 0.05, 0.02);
  carton(X + 0.445, SHELF_1, 0.125, 0.070, 'peach', 'white', -0.04, 0.02);
  carton(X + 0.440, SHELF_1 + 0.070, 0.115, 0.065, 'navy', 'cream', 0.05, 0.02);

  carton(X - 0.475, SHELF_2, 0.10, 0.175, 'navy', 'cream', 0.08, 0.02);
  carton(X - 0.360, SHELF_2, 0.10, 0.175, 'white', 'peach', 0.02, 0.02);
  carton(X - 0.245, SHELF_2, 0.10, 0.145, 'peach', 'navy', -0.04, 0.02);
  jar(X - 0.120, SHELF_2, 0.055, 0.175, 'peach', 0.55, 'white', 0.03);
  jar(X + 0.002, SHELF_2, 0.055, 0.175, 'cream', 0.66, 'peach', 0.025);
  pouch(X + 0.130, SHELF_2, 0.12, 0.175, 'cream', 'orange', -0.05, 0.03);
  pouch(X + 0.258, SHELF_2, 0.12, 0.175, 'navy', 'peach', 0.05, 0.035);
  jar(X + 0.380, SHELF_2, 0.055, 0.175, 'white', 0.6, 'navy', 0.03);
  jar(X + 0.492, SHELF_2, 0.050, 0.160, 'peach', 0.6, 'navy', 0.03);

  // sack of grain: slumped cloth with folds, its mouth rolled down
  const SACK = [0.735, FLOOR, -0.02];
  const cloth = (points, segments) => {
    const g = new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), segments).toNonIndexed();
    const p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x);
      if (Math.hypot(x, z) < 1e-5) continue;
      const up = THREE.MathUtils.smoothstep(y, 0.02, 0.14), neck = THREE.MathUtils.smoothstep(y, 0.12, 0.27);
      const k = 1 + 0.05 * Math.cos(4 * a + 0.5) + up * 0.018 * Math.sin(3 * a + 11 * y)
        + neck * (0.026 * Math.sin(9 * a + 5 * y) + 0.016 * Math.sin(14 * a - 9 * y))
        + (1 - neck) * 0.012 * Math.sin(5 * a - 26 * y);
      p.setXYZ(i, x * k, y + (y > 0.26 ? 0.013 * Math.sin(2 * a + 0.6) + 0.006 * Math.sin(5 * a) : 0), z * k * 0.92);
    }
    return crease(g, 70);
  };
  shop.add(cloth([[0, 0], [0.135, 0], [0.165, 0.010], [0.180, 0.035], [0.184, 0.08], [0.181, 0.13], [0.173, 0.18], [0.162, 0.225], [0.152, 0.262],
    [0.160, 0.250], [0.171, 0.256], [0.176, 0.278], [0.172, 0.302], [0.160, 0.314], [0.147, 0.312], [0.139, 0.296], [0.137, 0.27]], 56), 'cream', at(...SACK));
  shop.add(lathe([[0.146, 0.285], [0.125, 0.306], [0.088, 0.334], [0.045, 0.350], [0, 0.355]], 24, 80), 'peach', at(...SACK));
  for (let i = 0; i < 46; i++) {                                    // grains: an even spiral over the heap
    const r = 0.128 * Math.sqrt((i + 0.5) / 46), a = i * 2.39996;
    const y = 0.359 - 3.3 * r * r - 0.02 * r;
    shop.add(crease(new THREE.OctahedronGeometry(0.0125, 1), 180), i % 5 ? 'peach' : 'cream',
      at(SACK[0] + Math.cos(a) * r, SACK[1] + y, SACK[2] + Math.sin(a) * r, 0, i * 1.7).multiply(new THREE.Matrix4().makeScale(1.35, 0.75, 0.85)));
  }

  // small wooden crate of oranges and potatoes
  const CRATE = at(0.72, FLOOR, 0.50, 0, -0.16);
  const inCrate = (geometry, color, x, y, z) => shop.add(geometry, color, CRATE.clone().multiply(at(x, y, z)));
  for (const y of [0.030, 0.082, 0.134]) {
    for (const side of [-1, 1]) {
      inCrate(roundedBox(0.36, 0.042, 0.012, 0.004, 1), 'peach', 0, y, side * 0.125);
      inCrate(roundedBox(0.012, 0.042, 0.238, 0.004, 1), 'peach', side * 0.172, y, 0);
      for (const nail of [-1, 1]) inCrate(roundedBox(0.008, 0.008, 0.004, 0.0015, 0), 'dark', nail * 0.155, y, side * 0.1315);
    }
  }
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) inCrate(roundedBox(0.026, 0.158, 0.026, 0.004, 1), 'cream', sx * 0.153, 0.080, sz * 0.106);
  for (let k = 0; k < 4; k++) inCrate(roundedBox(0.33, 0.010, 0.052, 0.003, 0), 'peach', 0, 0.008, -0.09 + k * 0.06);
  const fruit = lathe([[0, -0.048], [0.028, -0.043], [0.044, -0.026], [0.0505, 0.002], [0.044, 0.027], [0.030, 0.043], [0.014, 0.0485], [0, 0.043]], 18, 180);
  const stem = new THREE.CylinderGeometry(0.0035, 0.005, 0.014, 6);
  [[-0.108, 0.058], [-0.004, 0.062], [0.104, 0.057], [-0.106, -0.055], [0.002, -0.058], [0.106, -0.056], [-0.055, 0.004, 1], [0.052, 0, 1]].forEach(([x, z, top], i) => {
    const lean = [0.5 * Math.sin(i * 2.3), i, 0.45 * Math.cos(i * 1.7)], y = top ? 0.186 : 0.122;
    const spot = CRATE.clone().multiply(at(x, y, z, ...lean));
    shop.add(fruit, i % 3 === 1 ? 'orange' : i % 3 ? 'cream' : 'peach', spot);
    shop.add(stem, 'dark', spot.clone().multiply(at(0, 0.049, 0)));
  });

  // ---------------------------------------------------------------- awning: thin cloth over a metal frame

  const AWN_Y = TOP - 0.03, AWN_Z = FRONT + 0.055;
  const awning = new Part('awning', [X, AWN_Y, AWN_Z]);
  const STRIPES = 7, AWN_WIDTH = 1.36, stripe = AWN_WIDTH / STRIPES;
  const REACH = 0.30, DROP = 0.125;
  const lipZ = AWN_Z + REACH, lipY = AWN_Y - DROP;
  const left = X - AWN_WIDTH / 2;
  const RIBS = [0, 0.5, 1];                                         // the cloth is held up at the ribs and sags between them
  for (let i = 0; i < STRIPES; i++) {
    const color = i % 2 ? 'white' : 'navy';
    awning.add(sheet((u, v) => {
      const s = (i + u) / STRIPES, down = 1 - v;
      const sag = 0.030 * Math.sin(Math.PI * v) * Math.abs(Math.sin(Math.PI * s * (RIBS.length - 1)));
      return [left + s * AWN_WIDTH, AWN_Y - DROP * down - sag, AWN_Z + REACH * down - sag * 0.5];
    }, 6, 8, 0.010, 40), color);
    awning.add(sheet((u, v) => {                                    // hanging edge, one scallop to a stripe
      const across = 0.5 - 0.5 * Math.cos(Math.PI * u), long = 0.040 + 0.068 * Math.sin(Math.PI * u), down = (1 - v) * long;
      return [left + (i + across) * stripe, lipY + 0.004 - down, lipZ + 0.002 + 0.10 * down + 0.16 * down * Math.sin(Math.PI * 2 * u + i * 1.3)];
    }, 14, 3, 0.009, 40), color);
  }
  awning.add(bar([left + 0.004, lipY - 0.010, lipZ - 0.014], [left + AWN_WIDTH - 0.004, lipY - 0.010, lipZ - 0.014], 0.009, 10), 'metal');
  awning.add(roundedBox(AWN_WIDTH, 0.036, 0.034, 0.010), 'dark', at(X, AWN_Y + 0.008, AWN_Z - 0.010));
  for (const s of RIBS) {
    const x = left + 0.012 + s * (AWN_WIDTH - 0.024);
    awning.add(bar([x, AWN_Y - 0.012, AWN_Z], [x, lipY - 0.010, lipZ - 0.014], 0.007), 'metal');
  }
  for (const side of [-1, 1]) {                                     // folding side arms
    const x = X + side * (WIDTH / 2 - 0.02);
    awning.add(bar([x, AWN_Y - 0.33, AWN_Z + 0.005], [x, lipY - 0.012, lipZ - 0.02], 0.008), 'metal');
    awning.add(roundedBox(0.034, 0.055, 0.022, 0.006, 1), 'metal', at(x, AWN_Y - 0.33, AWN_Z + 0.004));
  }

  // ---------------------------------------------------------------- rupee sign on the roof

  const SIGN = [X, TOP + 0.02, -0.13], SIGN_HEIGHT = 0.66;
  const rupeeSign = new Part('rupeeSign', SIGN);
  rupeeSign.add(roundedBox(0.54, 0.05, 0.34, 0.010), 'dark', at(SIGN[0], SIGN[1] + 0.025, SIGN[2]));
  rupeeSign.add(roundedBox(0.48, 0.18, 0.27, 0.016, 3), 'navy', at(SIGN[0], SIGN[1] + 0.13, SIGN[2]));
  rupeeSign.add(extrude(rupeeShape(SIGN_HEIGHT, 16), 0.19, 0.012, 3), ['white', 'orange'], at(SIGN[0], SIGN[1] + 0.214 + SIGN_HEIGHT / 2, SIGN[2]));

  // ---------------------------------------------------------------- counter

  const COUNTER_Z = 0.53, COUNTER_TOP = FLOOR + 0.33;
  const counter = new Part('counter', [X, FLOOR, COUNTER_Z]);
  counter.add(roundedBox(0.96, 0.05, 0.20, 0.005, 1), 'navy', at(X, FLOOR + 0.025, COUNTER_Z));
  counter.add(roundedBox(1.02, 0.255, 0.24, 0.010, 3), 'white', at(X, FLOOR + 0.170, COUNTER_Z));
  counter.add(roundedBox(1.09, 0.034, 0.30, 0.011, 3), 'white', at(X, COUNTER_TOP - 0.017, COUNTER_Z + 0.004));
  counter.add(roundedBox(1.03, 0.010, 0.25, 0.003, 1), 'navy', at(X, COUNTER_TOP - 0.038, COUNTER_Z));
  for (const side of [-1, 0, 1]) {                                  // framed panels
    const px = X + side * 0.328, py = FLOOR + 0.166, pz = COUNTER_Z + 0.121;
    counter.add(roundedBox(0.27, 0.175, 0.006, 0.002, 1), 'cream', at(px, py, pz));
    for (const s of [-1, 1]) {
      counter.add(roundedBox(0.306, 0.022, 0.016, 0.005, 1), 'white', at(px, py + s * 0.093, pz + 0.004));
      counter.add(roundedBox(0.022, 0.206, 0.016, 0.005, 1), 'white', at(px + s * 0.142, py, pz + 0.004));
    }
  }

  // ---------------------------------------------------------------- card payment machine and receipt

  const MACHINE = [X - 0.27, COUNTER_TOP, COUNTER_Z + 0.02], YAW = 0.22;
  const paymentMachine = new Part('paymentMachine', MACHINE);
  const stand = at(...MACHINE, 0, YAW);
  // side view of the body, as (depth towards the customer, height): low at the keys, high at the paper roll
  const side = [[0.115, 0.004], [0.115, 0.034], [-0.030, 0.158], [-0.062, 0.186], [-0.100, 0.186], [-0.122, 0.158], [-0.122, 0.004]];
  paymentMachine.add(extrude(softShape(side.map(([z, y]) => [-z, y]).reverse(), 0.022, 5), 0.165, 0.012, 4, 6, 35), 'dark', stand.clone().multiply(at(0, 0, 0, 0, Math.PI / 2)));
  // the sloping face: x across, y up the slope, z out of it
  const SLOPE = Math.atan2(0.158 - 0.034, 0.115 + 0.030);
  const face = stand.clone().multiply(at(0, 0.096, 0.0425, SLOPE - Math.PI / 2));
  const onFace = (geometry, color, x, y, z) => paymentMachine.add(geometry, color, face.clone().multiply(at(x, y, z)));
  onFace(roundedBox(0.132, 0.072, 0.010, 0.004), 'screen', 0, 0.046, 0.001);
  onFace(roundedBox(0.112, 0.054, 0.004, 0.0015, 1), 'peach', 0, 0.046, 0.0055);
  onFace(roundedBox(0.060, 0.007, 0.002, 0.0008, 0), 'dark', -0.018, 0.058, 0.0078);
  onFace(roundedBox(0.082, 0.007, 0.002, 0.0008, 0), 'dark', -0.007, 0.043, 0.0078);
  for (let row = 0; row < 4; row++) for (let col = 0; col < 3; col++) {
    onFace(roundedBox(0.034, 0.0145, 0.010, 0.004, 1), row === 3 && col === 2 ? 'orange' : row === 3 && col === 0 ? 'peach' : 'white', (col - 1) * 0.043, -0.008 - row * 0.0205, 0.002);
  }
  paymentMachine.add(roundedBox(0.128, 0.004, 0.016, 0.0015, 1), 'screen', stand.clone().multiply(at(0, 0.1865, -0.081)));   // paper slot
  paymentMachine.add(roundedBox(0.090, 0.012, 0.006, 0.002, 1), 'screen', stand.clone().multiply(at(0, 0.018, 0.1145)));     // card slot

  const onSlot = stand.clone().multiply(at(0, 0.183, -0.081));
  const slot = new THREE.Vector3().setFromMatrixPosition(onSlot);
  const receipt = new Part('receipt', slot.toArray());
  const PAPER = 0.225, STEPS = 13, path = [[0, 0, 0.16]];           // [height, depth, lean]: up out of the slot, then curling forward
  for (let i = 1; i <= STEPS; i++) {
    const [y, z] = path[i - 1], lean = 0.16 - 1.25 * (i / STEPS) ** 2;
    path.push([y + Math.cos(lean) * PAPER / STEPS, z - Math.sin(lean) * PAPER / STEPS, lean]);
  }
  const along = (v) => {
    const f = THREE.MathUtils.clamp(v, 0, 1) * STEPS, i = Math.min(STEPS - 1, Math.floor(f)), t = f - i;
    return path[i].map((a, k) => a + (path[i + 1][k] - a) * t);
  };
  const TEETH = 7;
  receipt.add(sheet((u, v) => {                                     // torn edge at the free end, slightly cupped across
    const f = u * TEETH, tooth = Math.abs(f - Math.floor(f) - 0.5) * 2;
    const [y, z, lean] = along(v * (1 - 0.03 * tooth * THREE.MathUtils.smoothstep(v, 0.9, 1)));
    const cup = 0.006 * (2 * u - 1) ** 2;
    return [(u - 0.5) * 0.112, y + Math.sin(lean) * cup, z + Math.cos(lean) * cup];
  }, TEETH * 2, STEPS, 0.0022, 50), 'white', onSlot);
  [[0.30, 0.078], [0.40, 0.052], [0.50, 0.078], [0.60, 0.064], [0.74, 0.044, 'orange']].forEach(([v, width, color = 'navy']) => {
    const [y, z, lean] = along(v);                                  // printed lines, no real words
    receipt.add(roundedBox(width, 0.0065, 0.004, 0.001, 0), color, onSlot.clone().multiply(at((width - 0.078) / 2, y + Math.sin(lean) * 0.0025, z + Math.cos(lean) * 0.0025, -lean)));
  });

  // ---------------------------------------------------------------- coins: raised rim, milled edge

  const EDGE = 96, coinShape = new THREE.Shape(Array.from({ length: EDGE }, (_, i) => {
    const a = i / EDGE * Math.PI * 2, r = i % 2 ? 0.1403 : 0.142;
    return new THREE.Vector2(Math.cos(a) * r, Math.sin(a) * r);
  }));
  const coinBody = extrude(coinShape, 0.050, 0.003, 1, 1, 25);
  const coinRim = crease(new THREE.TorusGeometry(0.1245, 0.0095, 6, 30), 180);
  const coinFace = extrude(new THREE.Shape().absarc(0, 0, 0.112, 0, Math.PI * 2), 0.056, 0.002, 1, 18);
  const coinMark = extrude(rupeeShape(0.145, 5), 0.036, 0.003, 1, 12);
  const coin = (name, x, y, z, scale, turn, lean) => {
    const part = new Part(name);
    part.add(coinBody, 'peach').add(coinFace, 'cream');
    for (const s of [1, -1]) {                                      // both faces, so the sign reads correctly from either side
      part.add(coinRim, 'peach', at(0, 0, s * 0.0225));
      part.add(coinMark, 'navy', at(0, 0, s * 0.017, 0, s > 0 ? 0 : Math.PI));
    }
    const group = part.build();
    group.position.set(x, y, z);
    group.rotation.set(0, turn, lean);
    group.scale.setScalar(scale);
    return group;
  };

  // ---------------------------------------------------------------- put together, scale and centre

  const model = new THREE.Group();
  model.name = 'kiranaShop';
  const machineGroup = paymentMachine.build(), receiptGroup = receipt.build();
  receiptGroup.position.sub(machineGroup.position);                 // the receipt travels with the machine
  machineGroup.add(receiptGroup);
  const rig = new THREE.Group();
  rig.name = 'rig';
  rig.add(
    shop.build(), awning.build(), rupeeSign.build(), counter.build(), machineGroup,
    coin('coin1', X - 0.58, TOP + 0.50, 0.06, 0.95, 0.45, 0.12),
    coin('coin2', X + 0.50, TOP + 0.70, -0.02, 0.86, -0.40, -0.14),
    coin('coin3', X + 0.90, TOP + 0.34, 0.10, 1.0, -0.25, 0.10),
  );
  model.add(rig);

  // fit inside 2 x 2 x 2 with a little room for the coins to float
  rig.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(rig);
  const size = bounds.getSize(new THREE.Vector3()), centre = bounds.getCenter(new THREE.Vector3());
  const fit = 1.9 / Math.max(size.x, size.y, size.z);
  rig.scale.setScalar(fit);
  rig.position.copy(centre).multiplyScalar(-fit);
  return model;
}
