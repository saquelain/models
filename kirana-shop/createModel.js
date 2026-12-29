// Kirana shop: a toy-like Indian neighbourhood grocery, built entirely from code.
// Usage:  import * as THREE from 'three';  import { createModel } from './createModel.js';  scene.add(createModel(THREE));
//
// Y up, front facing +Z, centred on the origin, inside a 2 x 2 x 2 box. No lights, camera, floor or background.
// Named parts (model.getObjectByName(name)), each with its pivot where it is natural to animate it:
//   shop            base, walls, frame, shelves, sign board, sack, crate   pivot: ground, middle of the shop
//   awning          stripes and scallops                                   pivot: where it meets the wall
//   rupeeSign       the big sign on the roof                               pivot: its foot
//   counter         the white counter                                      pivot: ground
//   paymentMachine  card machine (the receipt is its child)                pivot: where it stands on the counter
//   receipt         the paper                                              pivot: the slot it comes out of
//   coin1..coin3    floating coins, faces towards +Z                       pivot: their centre

export function createModel(THREE) {
  const COLOR = {
    white: 0xffffff, navy: 0x303289, dark: 0x14153f, cream: 0xfff6f0, peach: 0xffb98a, orange: 0xfd6101,
  };
  const material = {};
  for (const [name, color] of Object.entries(COLOR)) {
    material[name] = new THREE.MeshStandardMaterial({ name, color, roughness: 0.82, metalness: 0 });
  }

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

  /** Box with rounded edges; `smooth` is the number of steps in each rounded edge. */
  function roundedBox(w, h, d, radius = 0.02, smooth = 2) {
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

  // ---------------------------------------------------------------- shop
  // Working units: ground at y = 0. Everything is scaled and centred at the end.

  const X = -0.13;                       // middle of the shop; the sack and crate stand on its right
  const FLOOR = 0.12;                    // top of the base
  const FRONT = 0.30, BACK = -0.66;      // the shop from front to back
  const WIDTH = 1.24, TOP = 1.40;

  const shop = new Part('shop', [X, 0, 0]);

  // base: two soft slabs
  shop.add(extrude(roundedRect(1.96, 1.72, 0.24), 0.075, 0.03, 4), 'white', at(0, 0.0375, 0, -Math.PI / 2));
  shop.add(extrude(roundedRect(1.84, 1.60, 0.20), 0.06, 0.02, 3), 'cream', at(0, FLOOR - 0.03, 0, -Math.PI / 2));

  // walls, floor and roof
  const wallHeight = TOP - FLOOR, wallY = FLOOR + wallHeight / 2, depth = FRONT - BACK, midZ = (FRONT + BACK) / 2;
  shop.add(roundedBox(WIDTH, wallHeight, 0.08, 0.03), 'white', at(X, wallY, BACK + 0.04));
  for (const side of [-1, 1]) {
    shop.add(roundedBox(0.08, wallHeight, depth, 0.03), 'white', at(X + side * (WIDTH / 2 - 0.04), wallY, midZ));
  }
  shop.add(roundedBox(WIDTH - 0.12, wallHeight - 0.06, 0.02, 0.005, 1), 'cream', at(X, wallY, BACK + 0.085));
  shop.add(roundedBox(WIDTH - 0.1, 0.03, depth - 0.06, 0.01, 1), 'peach', at(X, FLOOR + 0.012, midZ));
  shop.add(roundedBox(WIDTH + 0.08, 0.09, depth + 0.08, 0.04, 3), 'white', at(X, TOP + 0.01, midZ));

  // dark navy frame round the opening
  for (const side of [-1, 1]) {
    shop.add(roundedBox(0.10, wallHeight - 0.05, 0.11, 0.028, 3), 'dark', at(X + side * (WIDTH / 2 - 0.045), wallY - 0.025, FRONT + 0.015));
  }
  shop.add(roundedBox(WIDTH + 0.01, 0.12, 0.11, 0.028, 3), 'dark', at(X, TOP - 0.075, FRONT + 0.015));
  shop.add(roundedBox(WIDTH + 0.01, 0.05, 0.12, 0.02), 'dark', at(X, FLOOR + 0.022, FRONT + 0.015));

  // flat sign board above the awning, with no words
  shop.add(extrude(roundedRect(1.16, 0.22, 0.06), 0.07, 0.022, 4), 'navy', at(X, TOP + 0.15, FRONT + 0.05));
  for (const side of [-1, 1]) {
    shop.add(roundedBox(0.05, 0.10, 0.05, 0.015), 'dark', at(X + side * 0.42, TOP + 0.06, FRONT - 0.01));
  }

  // two shelves
  const SHELF_Z = BACK + 0.20, SHELF_1 = 0.44, SHELF_2 = 0.72;
  for (const y of [SHELF_1, SHELF_2]) {
    shop.add(roundedBox(WIDTH - 0.17, 0.035, 0.21, 0.014), 'navy', at(X, y - 0.0175, SHELF_Z));
  }

  const jar = (x, y, r, h, body, lid) => {
    shop.add(lathe([[0, 0], [r * 0.8, 0], [r * 0.95, 0.008], [r, 0.025], [r, h * 0.66], [r * 0.93, h * 0.76], [r * 0.74, h * 0.82], [0, h * 0.82]], 20), body, at(x, y, SHELF_Z + 0.01));
    shop.add(lathe([[0, h * 0.80], [r * 0.80, h * 0.80], [r * 0.84, h * 0.82], [r * 0.84, h * 0.95], [r * 0.74, h], [0, h]], 20), lid, at(x, y, SHELF_Z + 0.01));
  };
  const box = (x, y, w, h, body, band, turn = 0) => {
    shop.add(roundedBox(w, h, 0.10, 0.014), body, at(x, y + h / 2, SHELF_Z + 0.01, 0, turn));
    shop.add(roundedBox(w + 0.004, h * 0.30, 0.104, 0.008, 1), band, at(x, y + h * 0.48, SHELF_Z + 0.01, 0, turn));
  };
  const packet = (x, y, w, h, body, mark, tilt = 0) => {
    shop.add(roundedBox(w, h * 0.86, 0.075, 0.034, 3), body, at(x, y + h * 0.43, SHELF_Z + 0.02, tilt));
    shop.add(roundedBox(w * 0.96, h * 0.16, 0.018, 0.006, 1), body, at(x, y + h * 0.90, SHELF_Z + 0.02 - Math.abs(tilt) * 0.09, tilt));
    shop.add(extrude(new THREE.Shape().absarc(0, 0, w * 0.27, 0, Math.PI * 2), 0.012, 0.003, 1, 9), mark, at(x, y + h * 0.42, SHELF_Z + 0.06, tilt));
  };

  jar(X - 0.44, SHELF_1, 0.062, 0.176, 'peach', 'navy');
  jar(X - 0.295, SHELF_1, 0.062, 0.176, 'white', 'orange');
  box(X - 0.145, SHELF_1, 0.12, 0.15, 'navy', 'cream');
  packet(X + 0.005, SHELF_1, 0.13, 0.167, 'white', 'peach', -0.08);
  packet(X + 0.155, SHELF_1, 0.13, 0.167, 'peach', 'white', -0.08);
  box(X + 0.30, SHELF_1, 0.11, 0.185, 'white', 'navy', 0.12);
  jar(X + 0.44, SHELF_1, 0.062, 0.15, 'navy', 'peach');

  packet(X - 0.435, SHELF_2, 0.13, 0.176, 'navy', 'white', -0.08);
  box(X - 0.285, SHELF_2, 0.12, 0.176, 'peach', 'white', -0.1);
  box(X - 0.145, SHELF_2, 0.11, 0.14, 'white', 'orange');
  jar(X + 0.0, SHELF_2, 0.062, 0.185, 'cream', 'navy');
  jar(X + 0.145, SHELF_2, 0.062, 0.185, 'peach', 'white');
  packet(X + 0.30, SHELF_2, 0.13, 0.176, 'white', 'navy', -0.08);
  box(X + 0.445, SHELF_2, 0.11, 0.141, 'navy', 'peach');

  // sack of grain with a rolled top
  const SACK = [0.735, FLOOR, 0.02];
  const slump = (geometry) => {                                     // squarish, uneven cloth, not a turned pot
    const p = geometry.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), y = p.getY(i), z = p.getZ(i), r = Math.hypot(x, z), a = Math.atan2(z, x);
      if (r < 1e-5) continue;
      const cloth = THREE.MathUtils.smoothstep(y, 0.02, 0.10);
      const k = 1 + 0.055 * Math.cos(4 * a) + cloth * (0.022 * Math.sin(3 * a + 9 * y) + 0.018 * Math.sin(7 * a - 14 * y));
      p.setXYZ(i, x * k, y + (y > 0.25 ? 0.014 * Math.sin(2 * a + 0.6) + 0.007 * Math.sin(5 * a) : 0), z * k * 0.94);
    }
    return crease(geometry, 60);
  };
  const turned = (points, segments) => slump(new THREE.LatheGeometry(points.map(([r, y]) => new THREE.Vector2(r, y)), segments).toNonIndexed());
  shop.add(turned([[0, 0], [0.13, 0], [0.166, 0.016], [0.180, 0.05], [0.181, 0.10], [0.176, 0.16], [0.166, 0.22], [0.156, 0.262],
    [0.168, 0.258], [0.180, 0.270], [0.182, 0.295], [0.174, 0.318], [0.156, 0.326], [0.138, 0.318], [0.132, 0.29], [0, 0.29]], 36), 'cream', at(...SACK));
  shop.add(extrude(roundedRect(0.13, 0.10, 0.02), 0.012, 0.004, 1), 'navy', at(SACK[0], SACK[1] + 0.135, SACK[2] + 0.172, -0.05));
  shop.add(extrude(roundedRect(0.075, 0.016, 0.006), 0.01, 0.002, 1), 'cream', at(SACK[0], SACK[1] + 0.150, SACK[2] + 0.178, -0.05));
  shop.add(extrude(roundedRect(0.045, 0.016, 0.006), 0.01, 0.002, 1), 'cream', at(SACK[0], SACK[1] + 0.120, SACK[2] + 0.180, -0.05));
  shop.add(lathe([[0.140, 0.300], [0.120, 0.330], [0.085, 0.358], [0.042, 0.374], [0, 0.379]], 20, 80), 'peach', at(...SACK));
  for (let i = 0; i < 26; i++) {                                    // grains: an even spiral over the heap
    const r = 0.115 * Math.sqrt((i + 0.5) / 26), a = i * 2.39996;
    const y = 0.378 - 3.3 * r * r;
    shop.add(crease(new THREE.SphereGeometry(0.0135, 6, 4), 180), i % 4 ? 'peach' : 'cream',
      at(SACK[0] + Math.cos(a) * r, SACK[1] + y, SACK[2] + Math.sin(a) * r).multiply(new THREE.Matrix4().makeScale(1.25, 0.8, 0.9)));
  }

  // small crate with round fruit
  const CRATE = at(0.725, FLOOR, 0.475, 0, -0.16);
  const inCrate = (geometry, color, x, y, z) => shop.add(geometry, color, CRATE.clone().multiply(at(x, y, z)));
  for (const y of [0.045, 0.125]) {
    for (const side of [-1, 1]) {
      inCrate(roundedBox(0.34, 0.062, 0.022, 0.009), 'peach', 0, y, side * 0.115);
      inCrate(roundedBox(0.022, 0.062, 0.23, 0.009), 'peach', side * 0.160, y, 0);
    }
  }
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) inCrate(roundedBox(0.032, 0.17, 0.032, 0.009), 'cream', sx * 0.147, 0.085, sz * 0.101);
  inCrate(roundedBox(0.31, 0.02, 0.22, 0.006, 1), 'peach', 0, 0.012, 0);
  [[-0.092, 0.045], [0, 0.05], [0.092, 0.045], [-0.092, -0.045], [0, -0.05], [0.092, -0.045], [-0.046, 0, 1], [0.048, 0, 1]].forEach(([x, z, top], i) => {
    inCrate(crease(new THREE.SphereGeometry(0.052, 14, 10), 180), i === 1 || i === 6 ? 'orange' : i % 2 ? 'white' : 'peach', x, top ? 0.205 : 0.142, z);
  });

  // ---------------------------------------------------------------- awning

  const AWN_Y = TOP - 0.02, AWN_Z = FRONT + 0.06;
  const awning = new Part('awning', [X, AWN_Y, AWN_Z]);
  const STRIPES = 7, AWN_WIDTH = 1.40, stripe = AWN_WIDTH / STRIPES;
  const lip = { z: AWN_Z + 0.25, y: AWN_Y - 0.15 };
  const slope = Array.from({ length: 9 }, (_, i) => {               // a gentle outward curve from the wall to the lip
    const t = i / 8;
    return [AWN_Z * (1 - t) ** 2 + 2 * t * (1 - t) * (AWN_Z + 0.17) + lip.z * t * t, AWN_Y * (1 - t) ** 2 + 2 * t * (1 - t) * (AWN_Y - 0.01) + lip.y * t * t];
  });
  const under = slope.map(([z, y], i) => {                          // the same curve, one thickness lower
    const [z0, y0] = slope[Math.max(0, i - 1)], [z1, y1] = slope[Math.min(8, i + 1)];
    const length = Math.hypot(z1 - z0, y1 - y0), thick = 0.042;
    return [z + (y1 - y0) / length * thick, y - (z1 - z0) / length * thick];
  }).reverse();
  // drawn in (-z, y) so that the extrusion runs along x after a quarter turn
  const strip = extrude(softShape([...slope, ...under].map(([z, y]) => [-z, y]).reverse(), 0.012, 2), stripe + 0.001, 0.007, 2, 6, 35);
  const scallop = new THREE.Shape();
  scallop.moveTo(-stripe / 2, 0.035);
  scallop.lineTo(-stripe / 2, -0.005);
  scallop.absarc(0, -0.005, stripe / 2, Math.PI, Math.PI * 2, false);
  scallop.lineTo(stripe / 2, 0.035);
  const flap = extrude(scallop, 0.042, 0.012, 3, 10);
  for (let i = 0; i < STRIPES; i++) {
    const x = X - AWN_WIDTH / 2 + stripe * (i + 0.5), color = i % 2 ? 'white' : 'navy';
    awning.add(strip, color, at(x, 0, 0, 0, Math.PI / 2));
    awning.add(flap, color, at(x, lip.y - 0.03, lip.z - 0.012));
  }

  // ---------------------------------------------------------------- rupee sign on the roof

  const SIGN = [X, TOP + 0.05, -0.12], SIGN_HEIGHT = 0.70;
  const rupeeSign = new Part('rupeeSign', SIGN);
  rupeeSign.add(roundedBox(0.52, 0.21, 0.32, 0.04, 3), 'navy', at(SIGN[0], SIGN[1] + 0.095, SIGN[2]));
  rupeeSign.add(extrude(rupeeShape(SIGN_HEIGHT, 14), 0.22, 0.017, 4), ['white', 'orange'], at(SIGN[0], SIGN[1] + 0.190 + SIGN_HEIGHT / 2, SIGN[2]));

  // ---------------------------------------------------------------- counter

  const COUNTER_Z = 0.52, COUNTER_TOP = FLOOR + 0.32;
  const counter = new Part('counter', [X, FLOOR, COUNTER_Z]);
  counter.add(roundedBox(1.02, 0.29, 0.22, 0.035, 3), 'white', at(X, FLOOR + 0.145, COUNTER_Z));
  counter.add(roundedBox(1.10, 0.05, 0.28, 0.022, 3), 'white', at(X, COUNTER_TOP - 0.025, COUNTER_Z));
  counter.add(roundedBox(1.03, 0.045, 0.23, 0.018), 'navy', at(X, FLOOR + 0.0225, COUNTER_Z));
  for (const side of [-1, 0, 1]) {
    counter.add(extrude(roundedRect(0.27, 0.15, 0.035), 0.02, 0.007, 2), 'cream', at(X + side * 0.315, FLOOR + 0.16, COUNTER_Z + 0.112));
  }

  // ---------------------------------------------------------------- card payment machine and receipt

  const MACHINE = [X - 0.27, COUNTER_TOP, COUNTER_Z + 0.015];
  const TILT = -0.62;                                               // leans back, screen towards the customer
  const paymentMachine = new Part('paymentMachine', MACHINE);
  const onMachine = at(MACHINE[0], MACHINE[1] + 0.128, MACHINE[2], TILT, -0.12);
  const machine = (geometry, color, x, y, z, rx = 0) => paymentMachine.add(geometry, color, onMachine.clone().multiply(at(x, y, z, rx)));
  machine(roundedBox(0.19, 0.27, 0.07, 0.028, 3), 'dark', 0, 0, 0);
  machine(roundedBox(0.15, 0.10, 0.02, 0.009), 'white', 0, 0.062, 0.032);
  machine(roundedBox(0.118, 0.068, 0.02, 0.006, 1), 'peach', 0, 0.062, 0.0345);
  for (let row = 0; row < 3; row++) for (let col = 0; col < 3; col++) {
    machine(roundedBox(0.037, 0.026, 0.02, 0.008), row === 2 && col === 2 ? 'orange' : 'white', (col - 1) * 0.05, -0.022 - row * 0.038, 0.034);
  }
  paymentMachine.add(roundedBox(0.16, 0.10, 0.12, 0.03, 3), 'dark', at(MACHINE[0], MACHINE[1] + 0.05, MACHINE[2] - 0.03, 0, -0.12));

  const slot = new THREE.Vector3(0, 0.128, -0.006).applyMatrix4(onMachine);
  const receipt = new Part('receipt', slot.toArray());
  const paper = (s) => {                                            // the paper's path: up out of the slot, then curling forward
    const angle = 0.30 - 1.15 * s ** 1.6;
    return { angle };
  };
  const PAPER = 0.25, STEPS = 14;
  const path = [{ y: 0, z: 0, angle: paper(0).angle }];
  for (let i = 1; i <= STEPS; i++) {
    const last = path[i - 1], { angle } = paper(i / STEPS);
    path.push({ y: last.y + Math.cos(angle) * PAPER / STEPS, z: last.z - Math.sin(angle) * PAPER / STEPS, angle });
  }
  const sheet = new THREE.Shape([
    ...path.map(({ y, z, angle }) => new THREE.Vector2(-(z + Math.cos(angle) * 0.004), y + Math.sin(angle) * 0.004)),
    ...path.map(({ y, z, angle }) => new THREE.Vector2(-(z - Math.cos(angle) * 0.004), y - Math.sin(angle) * 0.004)).reverse(),
  ]);
  const onSlot = at(...slot.toArray(), 0, -0.12);
  receipt.add(extrude(sheet, 0.125, 0, 1, 4, 30), 'white', onSlot.clone().multiply(at(0, 0, 0, 0, Math.PI / 2)));
  [[4, 0.085], [6, 0.06], [8, 0.085], [10, 0.045, 'orange']].forEach(([i, width, color = 'navy']) => {
    const { y, z, angle } = path[i];                                // printed lines, no real words
    receipt.add(roundedBox(width, 0.0085, 0.004, 0.0015, 1), color,
      onSlot.clone().multiply(at((width - 0.085) / 2, y + Math.sin(angle) * 0.0045, z + Math.cos(angle) * 0.0045, -angle)));
  });

  // ---------------------------------------------------------------- coins

  const coinBody = crease(new THREE.LatheGeometry([[0, -0.028], [0.108, -0.028], [0.113, -0.036], [0.128, -0.036], [0.138, -0.030], [0.142, -0.020],
    [0.142, 0.020], [0.138, 0.030], [0.128, 0.036], [0.113, 0.036], [0.108, 0.028], [0, 0.028]].map(([r, y]) => new THREE.Vector2(r, y)), 36), 50);
  const coinFace = extrude(new THREE.Shape().absarc(0, 0, 0.107, 0, Math.PI * 2), 0.062, 0.002, 1, 14);
  const coin = (name, x, y, z, scale, turn, lean) => {
    const part = new Part(name, [0, 0, 0]);
    part.add(coinBody, 'peach', at(0, 0, 0, Math.PI / 2));
    part.add(coinFace, 'cream');
    // one mark for each face, so ₹ reads correctly from the front and from the back
    part.add(extrude(rupeeShape(0.15, 5), 0.036, 0.003, 1, 12), 'navy', at(0, 0, 0.021));
    part.add(extrude(rupeeShape(0.15, 5), 0.036, 0.003, 1, 12), 'navy', at(0, 0, -0.021, 0, Math.PI));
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
  const parts = [
    shop.build(), awning.build(), rupeeSign.build(), counter.build(), machineGroup,
    coin('coin1', X - 0.60, TOP + 0.42, 0.06, 1.0, 0.45, 0.12),
    coin('coin2', X + 0.56, TOP + 0.55, -0.02, 0.90, -0.40, -0.14),
    coin('coin3', X + 0.93, TOP + 0.13, 0.10, 1.08, -0.25, 0.10),
  ];
  const rig = new THREE.Group();
  rig.name = 'rig';
  rig.add(...parts);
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
