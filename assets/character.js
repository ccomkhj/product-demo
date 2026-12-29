/*
 * The 3D presenter of a stage page: a small stylised person at the right edge who talks, looks at the viewer and
 * points at what the voice names. It is built here from a look (scripts/character.py), or is a ready-made character whose
 * file lies in the page (character-ready.js). scripts/stage_page.py puts it and its look (#character) in front of every 3D figure, unless
 * the user switched it off. A look with a head gets that one, an anime portrait (head-anime.js) or a realistic one
 * fitted to a photo (head.js); any other gets the sculpted one below.
 *
 * It knows nothing of the figure. It listens on the document to what a tour (tour-player.js) and a film (film.js) say:
 *   tour:speaking  true or false   it moves only while the voice speaks: a page at rest must be still
 *   tour:voice     0 to 1          how loud the voice is now, which opens the mouth
 *   tour:aim       a move or null  what the voice is about to name: { part } or { state }, and the spec's words for it
 *                                  in { target }. The arm goes to the [data-part] or [data-go] on show and follows it;
 *                                  that element has .aimed meanwhile
 * and it gives the page .demo-character, the box it stands in, so a figure can keep clear of it.
 */
(() => {
  const look = JSON.parse(document.getElementById("character").textContent);
  const made = window.VRMKit ? readyMade(document.getElementById("character-model").textContent) : null; // a ready-made character
  const T = made ? VRMKit.THREE : THREE, TAU = 2 * Math.PI;
  const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const mix = (a, b, k) => a + (b - a) * k;
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const css = (c) => `#${c.getHexString()}`;
  /** The same colour, lighter or darker by a share. */
  function tone(hex, by) {
    const c = new T.Color(hex), h = {};
    c.getHSL(h);
    return c.setHSL(h.h, h.s, clamp(h.l * (1 + by), 0, 1));
  }
  /** The same numbers on every load: a take must look like the last one. */
  function randomFrom(seed) {
    return () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  }

  // --- sculpting: rounded shapes that melt into each other, each given as the distance from a point to its surface
  const ball = (p, c, r) => Math.hypot(p[0] - c[0], p[1] - c[1], p[2] - c[2]) - r;
  function egg(p, c, r) {
    const x = p[0] - c[0], y = p[1] - c[1], z = p[2] - c[2];
    const k = Math.hypot(x / r[0], y / r[1], z / r[2]), g = Math.hypot(x / r[0] ** 2, y / r[1] ** 2, z / r[2] ** 2);
    return g ? (k * (k - 1)) / g : -Math.min(...r);
  }
  function stick(p, a, b, ra, rb = ra) {
    const d = b.map((v, i) => v - a[i]), q = p.map((v, i) => v - a[i]);
    const t = clamp((q[0] * d[0] + q[1] * d[1] + q[2] * d[2]) / (d[0] ** 2 + d[1] ** 2 + d[2] ** 2), 0, 1);
    return Math.hypot(q[0] - d[0] * t, q[1] - d[1] * t, q[2] - d[2] * t) - mix(ra, rb, t);
  }
  const melt = (a, b, k) => Math.min(a, b) - (Math.max(k - Math.abs(a - b), 0) / k) ** 2 * k * 0.25;
  const carve = (a, b, k) => Math.max(a, -b) + (Math.max(k - Math.abs(a + b), 0) / k) ** 2 * k * 0.25;
  const mirrored = (p) => [Math.abs(p[0]), p[1], p[2]];

  /** How far a shape's surface is from `c` in direction `d`, looking in from outside. */
  function reach(shape, c, d, from = 3) {
    let r = from;
    for (let i = 0; i < 90 && r > 0; i++) {
      const gap = shape([c[0] + d[0] * r, c[1] + d[1] * r, c[2] + d[2] * r]);
      if (gap < 0.0005) break;
      r -= gap * 0.6; // less than the gap: a bent shape is nearer than its distance says
    }
    return Math.max(r, 0);
  }
  /** A shape as a mesh's geometry: a sphere pushed onto its surface, seen from `c` inside it. */
  function sculpt(shape, c = [0, 0, 0], across = 96, down = 72) {
    const g = new T.SphereGeometry(1, across, down), p = g.attributes.position, n = g.attributes.normal, e = 0.004;
    for (let i = 0; i < p.count; i++) {
      const d = [p.getX(i), p.getY(i), p.getZ(i)], r = reach(shape, c, d), q = d.map((v, k) => c[k] + v * r);
      const beside = (k, s) => shape(q.map((v, j) => (j === k ? v + s : v)));
      const m = [0, 1, 2].map((k) => beside(k, e) - beside(k, -e)), l = Math.hypot(...m) || 1;
      p.setXYZ(i, ...q);
      n.setXYZ(i, m[0] / l, m[1] / l, m[2] / l);
    }
    return g;
  }
  /** Only the triangles whose three corners pass. */
  function keepOnly(g, passes) {
    const kept = [];
    for (let i = 0; i < g.index.count; i += 3) {
      const corners = [0, 1, 2].map((k) => g.index.getX(i + k));
      if (corners.every(passes)) kept.push(...corners);
    }
    g.setIndex(kept);
    return g;
  }
  function mesh(geometry, material) {
    const m = new T.Mesh(geometry, material);
    m.castShadow = m.receiveShadow = true;
    return m;
  }
  const anime = Boolean(look.head?.drawn), HEAD = (anime ? 1.62 : 0.93) * look.body.head; // the head's size on the shoulders
  const matte = (color, more = {}) => (anime ? toon(color, more) : new T.MeshStandardMaterial({ color, roughness: 0.9, ...more }));
  const sided = { side: T.DoubleSide };
  /** A thin surface through rows of points. */
  function sheet(rows, material) {
    const g = new T.PlaneGeometry(1, 1, rows[0].length - 1, rows.length - 1);
    rows.flat().forEach((q, i) => g.attributes.position.setXYZ(i, ...q));
    g.computeVertexNormals();
    return mesh(g, material);
  }

  const skin = anime ? toon(look.skin) : new T.MeshStandardMaterial({ color: look.skin, roughness: 0.55 });
  const real = look.head && !anime ? buildHead(look, JSON.parse(document.getElementById("head-mesh").textContent)) : null;

  /** The sculpted head: { group, pose }, as head.js gives it. */
  function sculptHead() {

  // --- the head, about 1.1 tall around its own middle, face towards +z
  const { width: W, length: L, jaw: J } = look.face, N = look.nose.width;
  function headShape(p) {
    const q = mirrored(p);
    q[0] *= 1 + Math.max(0, 1 - J) * 1.1 * smooth(0, -0.5 * L, q[1]); // the lower face runs together towards a pointed chin
    let s = egg(q, [0, 0.13, -0.05], [0.405 * W, 0.4, 0.45]); // skull
    s = melt(s, egg(q, [0, -0.12 * L, 0.08], [0.33 * W, 0.4 * L, 0.33]), 0.12); // face
    s = melt(s, ball(q, [0.2 * W * J, -0.27 * L, 0.08], 0.125), 0.2); // jaw
    s = melt(s, egg(q, [0, -0.425 * L, 0.1 + 0.1 * look.face.chin], [0.15 * J, 0.1, 0.12]), 0.18); // chin
    s = melt(s, ball(q, [0.19 * W, -0.09 * L, 0.25], 0.12 * look.face.cheeks), 0.12); // cheeks
    s = melt(s, stick(q, [0.04, 0.12, 0.35], [0.2, 0.11, 0.3], 0.05), 0.1); // brow
    s = carve(s, ball(q, [0.155 * W, 0.03, 0.5], 0.1), 0.1); // eye sockets
    s = melt(s, stick(q, [0, 0.05, 0.385], [0, -0.115 * look.nose.length, 0.385 + 0.07 * look.nose.out], 0.022, 0.044 * N), 0.055);
    return melt(s, ball(q, [0.042 * N, -0.125 * look.nose.length, 0.415], 0.03 * N), 0.035);
  }
  const head = new T.Group();
  const headGeometry = sculpt(headShape, [0, 0, 0], 128, 96);
  head.add(mesh(headGeometry, skin));

  for (const s of [-1, 1]) {
    const ear = mesh(sculpt((p) => {
      let e = egg(p, [0, 0.01, -0.005], [0.034, 0.105, 0.07]);
      e = melt(e, ball(p, [0.004, -0.085, 0.018], 0.026), 0.04);
      e = carve(e, egg(p, [0.045, 0.02, 0.004], [0.032, 0.066, 0.04]), 0.025);
      return melt(e, stick(p, [0.012, 0, 0.05], [0.014, -0.03, 0.045], 0.013), 0.02);
    }, [0, 0, 0], 48, 40), skin);
    ear.scale.set(s * look.ears.size, look.ears.size, look.ears.size);
    ear.position.set(s * 0.4 * W, -0.05, -0.01);
    ear.rotation.set(-0.12, s * mix(-0.15, -0.85, look.ears.out), s * -0.08);
    head.add(ear);
  }

  // --- hair: a cap under many flat locks that follow the skull
  function growHair() {
    const { top, color, length, volume, sides, part, front: reaches } = look.hair, up = 0.45 * (1 - reaches);
    if (top === "none") return;
    const random = randomFrom(7), about = (a) => (random() - 0.5) * a;
    const points = [], normals = [], colours = [], index = [];
    const ALONG = 14, ROUND = 8;
    const curls = top === "curls" ? 1 : 0;

    /** Directions from the middle of the head, each with its height above the skin; [x, y, z] once `loose`. */
    function onSkull([x, y, z, height, loose]) {
      if (loose) return V(x, y, z);
      const l = Math.hypot(x, y, z), d = [x / l, y / l, z / l], r = reach(headShape, [0, 0, 0], d, 1.2) + height;
      return V(d[0] * r, d[1] * r, d[2] * r);
    }
    function lock(steps, width, thick, shade) {
      const curve = new T.CatmullRomCurve3(steps.map(onSkull)), first = points.length / 3, c = tone(color, shade), turn = random() * TAU;
      for (let i = 0; i <= ALONG; i++) {
        const t = i / ALONG, at = curve.getPoint(t), along = curve.getTangent(t), out = at.clone().normalize();
        const side = V().crossVectors(along, out).normalize();
        out.crossVectors(side, along).normalize();
        if (curls) {
          at.addScaledVector(side, 0.035 * Math.sin(turn + t * 11)).addScaledVector(out, 0.03 * Math.cos(turn + t * 11));
        }
        const taper = t > 0.6 ? 1 - ((t - 0.6) / 0.4) ** 2 * 0.75 : 1;
        const fat = Math.sin(Math.PI * Math.min(1, 0.18 + t * 0.82)) ** 0.55 * taper;
        for (let k = 0; k < ROUND; k++) {
          const x = Math.cos((k / ROUND) * TAU), y = Math.sin((k / ROUND) * TAU), tip = 1 + 0.35 * t * t;
          points.push(...at.clone().addScaledVector(side, x * width * fat).addScaledVector(out, y * thick * fat).toArray());
          normals.push(...side.clone().multiplyScalar(x / width).addScaledVector(out, y / thick).normalize().toArray());
          colours.push(c.r * tip, c.g * tip, c.b * tip);
          if (!i) continue;
          const a = first + (i - 1) * ROUND + k, b = first + (i - 1) * ROUND + ((k + 1) % ROUND);
          index.push(a, a + ROUND, b, b, a + ROUND, b + ROUND);
        }
      }
    }
    const width = (w) => (w + random() * 0.022) * (curls ? 0.8 : 1), shade = () => about(0.5) - 0.02;
    // The back and the sides, from the crown down. Past the ears they hang free.
    for (let layer = 0; layer < 3; layer++) for (let i = 0; i < 34; i++) {
      const a = Math.PI * (-0.08 + 1.16 * (i + random() * 0.7) / 34), x = Math.cos(a), z = -Math.sin(a), side = Math.abs(x);
      const low = mix(-0.85, -0.02, side ** 3) + layer * 0.2 + about(0.12), rise = 0.03 * volume, h = (0.03 + 0.022 * layer) * mix(volume, sides, side), sway = about(0.22);
      const steps = [[x * 0.3 - 0.05, 1, -0.3 + z * 0.15, h + rise], [x * 0.8, 0.8, z * 0.75 - 0.02, h + rise], [x + sway * 0.4, 0.38, z + 0.04, h + 0.02 * mix(1, sides, side)]];
      if (length > 0.05) {
        const end = mix(-0.3, -1.05, length) + layer * 0.1 + about(0.1);
        const out = (r) => [x * r * W, 0, z * r - 0.06];
        steps.push([out(0.5)[0], -0.05, out(0.5)[2], 0, true], [out(0.5)[0] + about(0.05), mix(-0.05, end, 0.6), out(0.47)[2], 0, true], [out(0.44)[0] + about(0.08), end, out(0.42)[2], 0, true]);
      } else steps.push([x + sway * -z, low, z + 0.06 + sway * x, 0.008]);
      lock(steps, width(0.052), 0.024, shade());
    }
    // The temples, in front of the ears.
    for (const s of [-1, 1]) for (let i = 0; i < 8; i++) {
      const z = 0.12 + i * 0.07, y = 0.06 + i * 0.018 + about(0.06);
      lock([[s * 0.6, 0.85, z * 0.8, 0.06 * sides], [s * 0.95, 0.5, z + 0.04, 0.045 * sides], [s, y, z + 0.08, 0.01]], 0.05, 0.02, shade());
    }
    const onTop = {
      // From the part to both sides, with loose locks on the forehead, longer on one side.
      parted() {
        for (let layer = 0; layer < 3; layer++) for (const s of [-1, 1]) for (let i = 0; i < 18; i++) {
          const t = (i + random() * 0.5) / 18, front = 1 - t, z = 0.7 - t * 1.1, h = (0.035 + 0.026 * layer) * volume;
          const endY = mix(s > 0 ? 0.36 : 0.44, 0.2, t) + up * front + layer * 0.07 + about(0.16), endX = s * mix(0.62, 1.02, Math.min(1, t * 1.7)) + about(0.12);
          lock([[part + s * 0.02, 1, z * 0.7, h + 0.035], [part + s * 0.24, 1, z * 0.8 + 0.1, h + 0.075], [s * (0.52 + 0.22 * t) + about(0.08), 0.78, z + 0.2 * front, h + 0.05],
            [endX, endY, z * 0.85 + 0.34 * front + about(0.2), 0.02]], width(0.05), 0.024, shade());
        }
        for (const [x, low] of [[0.1, 0.4], [0.2, 0.3], [0.29, 0.34], [0.36, 0.23], [0.46, 0.26], [0.55, 0.14], [0.64, 0.1], [-0.3, 0.46], [-0.42, 0.38], [-0.52, 0.27], [-0.6, 0.18]]) {
          const s = Math.sign(x), y = Math.min(0.74, low + up * (1 - Math.abs(x) * 0.8));
          lock([[part + s * 0.03, 1, 0.5, 0.08 * volume], [mix(part, x, 0.4), 0.9, 0.72, 0.105 * volume], [x * 0.86 + about(0.03), 0.62, 0.95, 0.075], [x * 1.04, mix(0.62, y, 0.6), 1, 0.045], [x + 0.04 * s, y, 1, 0.014]],
            0.047, 0.02, about(0.4) + 0.1);
        }
      },
      // Straight down over the forehead.
      fringe() {
        for (let layer = 0; layer < 3; layer++) for (let i = 0; i < 26; i++) {
          const a = (i / 25 - 0.5) * 2, h = (0.04 + 0.025 * layer) * volume;
          lock([[a * 0.25, 1, -0.2, h + 0.03], [a * 0.6, 1, 0.45, h + 0.06], [a * 0.85, 0.7, 0.9, h + 0.045], [a + about(0.06), 0.26 + up + layer * 0.08 + 0.08 * a * a + about(0.07), 1, 0.02]], width(0.055), 0.024, shade());
        }
      },
      // Up from the forehead and back.
      swept() {
        for (let layer = 0; layer < 3; layer++) for (let i = 0; i < 24; i++) {
          const a = (i / 23 - 0.5) * 2, h = (0.05 + 0.035 * layer) * volume, lean = about(0.12) + part;
          lock([[a * 0.62, 0.52 + layer * 0.05 - 0.1 * a * a, 0.95, 0.012], [a * 0.62 + lean * 0.3, 0.8, 0.85, h + 0.09 * volume], [a * 0.6 + lean, 1, 0.3, h + 0.08 * volume], [a * 0.55 + lean, 0.9, -0.5, 0.03]], width(0.055), 0.026, shade());
        }
      },
      // Short curls all over.
      curls() {
        for (let i = 0; i < 150; i++) {
          const y = mix(0.38, 1, random()), a = random() * TAU, r = Math.sqrt(1 - y * y), x = r * Math.cos(a), z = r * Math.sin(a) * 1.1;
          const h = 0.07 * volume, d = 0.28;
          lock([[x, y, z, h * 0.3], [x + about(d), y + about(d), z + about(d), h * 1.4], [x + about(d), y - 0.05 + about(d), z + about(d), h * 1.5], [x + about(d), y - 0.1, z + about(d), h * 0.7]], 0.05, 0.034, shade());
        }
      },
    };
    onTop[top]();

    const g = new T.SphereGeometry(1, 3, 2), Attribute = g.attributes.position.constructor; // the bundle has no plain geometry
    g.deleteAttribute("uv");
    for (const [name, list] of [["position", points], ["normal", normals], ["color", colours]]) g.setAttribute(name, new Attribute(new Float32Array(list), 3));
    g.setIndex(index);
    const locks = mesh(g, new T.MeshStandardMaterial({ vertexColors: true, roughness: 1, ...sided }));
    locks.frustumCulled = false;
    // The cap dives under the skin at the hairline, so its edge is as smooth as the two surfaces are.
    const cap = sculpt((p) => {
      const x = Math.abs(p[0]), low = p[2] > 0.02 ? mix(0.02, 0.33 - 0.06 * look.hair.front, smooth(0.4, 0.27, x)) : mix(0.02, -0.3, smooth(0.02, -0.2, p[2]));
      return headShape(p) - mix(-0.02, 0.022, smooth(low - 0.03, low + 0.03, p[1]));
    }, [0, 0, 0], 160, 110);
    head.add(locks, mesh(cap, matte(tone(color, -0.25))));
  }
  growHair();

  if (look.glasses.shape !== "none") {
    const frame = new T.MeshStandardMaterial({ color: look.glasses.color, roughness: 0.4 }), r = 0.098, z = 0.42;
    const wire = (list, closed) => mesh(new T.TubeGeometry(new T.CatmullRomCurve3(list.map((q) => V(...q)), closed), closed ? 60 : 20, 0.0085, 8, closed), frame);
    const square = look.glasses.shape === "square" ? 0.5 : 1;
    for (const s of [-1, 1]) {
      const x = s * look.eyes.apart * 1.03;
      head.add(wire(Array.from({ length: 24 }, (_, i) => {
        const c = Math.cos((i / 24) * TAU), d = Math.sin((i / 24) * TAU);
        const dx = Math.sign(c) * Math.abs(c) ** square * r, dy = Math.sign(d) * Math.abs(d) ** square * r * 0.86;
        return [x + dx, look.eyes.y - 0.008 + dy, z - 0.28 * Math.max(0, Math.abs(x + dx) - 0.12)];
      }), true));
      head.add(wire([[x + s * r, look.eyes.y + 0.02, z - 0.04], [s * 0.4 * W, look.eyes.y + 0.02, 0.24], [s * 0.43 * W, 0.01, 0]], false));
    }
    head.add(wire([[-0.062, look.eyes.y + 0.01, z], [0, look.eyes.y + 0.024, z + 0.02], [0.062, look.eyes.y + 0.01, z]], false));
  }

  // --- the face: drawn as a picture, then laid on the front of the head
  const FACE = 0.9, FACE_Y = -0.06, PX = 1024; // the picture's width in head units, its middle, and its pixels
  const paper = Object.assign(document.createElement("canvas"), { width: PX, height: PX });
  const pen = paper.getContext("2d");
  const picture = new T.CanvasTexture(paper);
  picture.colorSpace = T.SRGBColorSpace;
  picture.anisotropy = 8;
  {
    const g = headGeometry.clone(), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) g.attributes.uv.setXY(i, p.getX(i) / FACE + 0.5, (p.getY(i) - FACE_Y) / FACE + 0.5);
    keepOnly(g, (i) => p.getZ(i) > 0 && Math.abs(p.getX(i)) < 0.44 && Math.abs(p.getY(i) - FACE_Y) < 0.44);
    const face = new T.Mesh(g, new T.MeshStandardMaterial({ map: picture, transparent: true, roughness: 0.5, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
    face.receiveShadow = true;
    head.add(face);
  }
  const ink = { crease: css(tone(look.skin, -0.38)), fold: css(tone(look.skin, -0.2)), shadow: css(tone(look.skin, -0.45)), dark: css(tone(look.skin, -0.5)), line: css(tone(look.skin, -0.12)) };
  const stroke = (width, colour) => { pen.lineWidth = width; pen.strokeStyle = colour; pen.stroke(); };
  /** A line through steps: 2 numbers go straight there, 4 and 6 in a curve. */
  function path(...steps) {
    pen.beginPath();
    pen.moveTo(...steps[0]);
    for (const s of steps.slice(1)) pen[{ 2: "lineTo", 4: "quadraticCurveTo", 6: "bezierCurveTo" }[s.length]](...s);
  }
  function smudge(x, y, r, colour, alpha, flat = 1) {
    pen.save();
    pen.translate(x, y);
    pen.scale(1, flat);
    const g = pen.createRadialGradient(0, 0, 0, 0, 0, r);
    g.addColorStop(0, colour + alpha);
    g.addColorStop(1, `${colour}00`);
    pen.fillStyle = g;
    pen.fillRect(-r, -r, 2 * r, 2 * r);
    pen.restore();
  }
  const dot = (x, y, r, colour) => { pen.beginPath(); pen.arc(x, y, r, 0, 7); pen.fillStyle = colour; pen.fill(); };

  function drawEye(s, { blink, gaze, smile }) {
    const E = look.eyes, w = 0.078 * E.size, up = 0.043 * E.size * E.open * (1 - blink) + 0.001, low = 0.021 * E.size * (1 - blink * 0.6) * (1 - 0.17 * smile), r = 0.036 * E.size;
    const lid = [[-w, -0.006], [-w * 0.55, up * 1.35, w * 0.45, up * 1.4, w, 0.006]];
    pen.save();
    pen.translate(s * E.apart, E.y);
    pen.scale(s, 1);
    pen.rotate(E.tilt);
    path(...lid, [w * 0.55, -low * 1.2, -w * 0.5, -low * 1.35, -w, -0.006]);
    pen.closePath();
    pen.fillStyle = "#fbf6f0";
    pen.fill();
    pen.save();
    pen.clip();
    const x = gaze[0] * 0.03 * s, y = gaze[1] * 0.018 + 0.006;
    dot(x, y, r, css(tone(E.color, -0.35)));
    dot(x, y, r * 0.86, E.color);
    dot(x, y, r * 0.5, "#120b08");
    dot(x - s * 0.011, y + 0.013, r * 0.24, "#ffffff");
    path(...lid); stroke(0.022, "rgba(60,25,15,.35)"); // the lid's shadow on the eye
    pen.restore();
    path(...lid); stroke(0.0125, "#1c100c");
    path([w * 0.8, up * 0.35], [w * 1.1, up * 0.42 + 0.003]); stroke(0.009, "#1c100c");
    path([-w * 0.8, -low * 0.75], [0, -low * 1.5, w * 0.9, -low * 0.3]); stroke(0.005, ink.fold);
    path([-w * 0.75, up * 0.9 + 0.012], [w * 0.1, up * 1.25 + 0.03, w * 1.05, up * 0.5 + 0.02]); stroke(0.006, ink.crease);
    path([-w * 0.6, -low - 0.022], [0, -low - 0.036, w * 0.7, -low - 0.018]); stroke(0.004, ink.fold);
    pen.restore();
  }
  function drawBrow(s, lift) {
    const B = look.brows, w = 0.108 * B.length, h = 0.0165 * B.thick, a = B.arch;
    pen.save();
    pen.translate(s * (look.eyes.apart + 0.004), B.y + lift * 0.03);
    pen.scale(s, 1);
    pen.rotate(B.tilt);
    path([-w * 0.92, -h * 0.9], [-w * 0.95, h * 0.8, -w * 0.4, h * 1.1 + a, w * 0.25, h + a], [w * 0.75, h * 0.8 + a * 0.6, w, -h * 0.6],
      [w * 0.6, -h * 0.1 + a * 0.4, w * 0.2, -h * 0.8 + a * 0.7], [-w * 0.4, -h * 1.2 + a * 0.4, -w * 0.92, -h * 0.9]);
    pen.closePath();
    pen.fillStyle = B.color;
    pen.fill();
    stroke(0.004, B.color);
    pen.restore();
  }
  function drawMouth({ open, round, smile, teeth }) {
    const M = look.mouth, w = 0.112 * M.width * (1 + 0.14 * smile * (1 - open) - 0.3 * round * open + 0.08 * teeth), curl = 0.03 * smile;
    const show = Math.max(open, teeth * 0.42), drop = 0.012 + show * 0.105, dip = 0.001 + show * 0.0025, bite = 0.022 * Math.min(1, show * 2);
    const upper = [[-w, curl], [-w * 0.6, -dip, -w * 0.25, -0.004, 0, -0.006], [w * 0.25, -0.004, w * 0.6, -dip, w, curl]];
    pen.save();
    pen.translate(0, M.y);
    if (show > 0.04) {
      const inside = () => { path(...upper, [w * 0.72, -drop * 1.15, w * 0.3, -drop * 1.28, 0, -drop * 1.28], [-w * 0.3, -drop * 1.28, -w * 0.72, -drop * 1.15, -w, curl]); pen.closePath(); };
      inside(); stroke(0.034, M.color);
      inside(); pen.fillStyle = "#4a1518"; pen.fill();
      pen.save();
      pen.clip();
      pen.beginPath(); pen.ellipse(0, -drop * 1.3, w * 0.55, drop * 0.5, 0, 0, 7); pen.fillStyle = "#c4565a"; pen.fill();
      path(...upper, [w, -0.018 - bite], [0, -0.034 - bite * 1.36, -w, -0.018 - bite]); pen.closePath(); pen.fillStyle = "#fffdf8"; pen.fill();
      pen.restore();
    } else {
      path([-w * 0.8, curl * 0.6], [0, -0.045, w * 0.8, curl * 0.6]); stroke(0.024, M.color);
      path([-w * 0.7, 0.012], [-0.02, 0.022, 0, 0.012], [0.02, 0.022, w * 0.7, 0.012]); stroke(0.014, M.color);
      path([-w, curl], [-w * 0.5, -0.012, w * 0.5, -0.012, w, curl]); stroke(0.008, "#6b2a22");
    }
    for (const s of [-1, 1]) {
      path([s * (w + 0.012), curl + 0.022], [s * (w + 0.024), curl, s * (w + 0.013), curl - 0.02]); stroke(0.005, ink.fold);
      path([s * 0.078, 0.108], [s * (w + 0.01), 0.09, s * (w + 0.035), 0.035]); stroke(0.005, ink.line);
    }
    pen.restore();
  }
  function drawBeard() {
    const { style, color } = look.beard;
    if (style === "none") return;
    const alpha = style === "full" ? "f0" : "4c", y = look.mouth.y;
    for (const s of [-1, 1]) {
      for (let i = 0; i <= 14; i++) smudge(s * mix(0, 0.38, i / 14), mix(y - 0.13, y + 0.17, (i / 14) ** 2), 0.085, color, alpha);
      for (let i = 0; i <= 6; i++) smudge(s * (i / 6) * 0.12, y + 0.062 - (i / 6) ** 2 * 0.05, 0.038, color, alpha);
    }
  }
  function drawFace(face) {
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, PX, PX);
    pen.setTransform(PX / FACE, 0, 0, -PX / FACE, PX / 2, PX * (0.5 + FACE_Y / FACE));
    pen.lineCap = pen.lineJoin = "round";
    const under = -0.125 * look.nose.length;
    drawBeard();
    for (const s of [-1, 1]) {
      smudge(s * 0.2, -0.12, 0.13, "#e0563c", "2e"); // cheeks
      smudge(s * look.eyes.apart, look.eyes.y + 0.01, 0.12, ink.shadow, "3c", 0.7);
      smudge(s * 0.05, under, 0.05, ink.dark, "30");
      smudge(s * 0.028 * N, under - 0.028, 0.02, "#5a2a1a", "b0", 0.6); // nostrils
    }
    smudge(0, look.mouth.y - 0.09, 0.1, ink.shadow, "38", 0.35);
    for (const s of [-1, 1]) { drawEye(s, face); drawBrow(s, face.lift); }
    drawMouth(face);
    picture.needsUpdate = true;
  }

    return { group: head, pose: drawFace };
  }

  /** The body this file builds; the pit of the neck is the origin. */
  function buildBody() {
    const person = new T.Group(), torso = new T.Group(), neck = new T.Group();
    person.add(torso);
    torso.add(neck);
    const face = anime ? animeHead(look) : real || sculptHead(), head = new T.Group();
    neck.position.set(0, 0.02, -0.02);
    neck.add(head);
    if (real) { // a realistic head brings its own neck, which stands in the collar
      const place = new T.Group(), scale = 0.045;
      place.scale.setScalar(scale);
      place.position.set(0, 13.2 * scale, -0.06);
      place.add(real.group);
      torso.add(place);
    } else {
      head.add(face.group);
      head.position.set(0, anime ? -0.03 : 0.62, anime ? 0.06 : 0.05);
      head.scale.setScalar(HEAD);
    }
    const top = look.top, cloth = matte(top.color, sided), trim = matte(tone(top.color, anime ? 0.35 : 0.12), sided);
    const SHOULDER = (anime ? 0.52 : 0.6) * look.body.shoulders, NECK = look.body.neck;
    const neckShape = (p) => (real ? stick(p, [0, 0.5, -0.1], [0, -0.12, -0.1], 0.19, 0.19) : stick(p, [0, 0.5, 0], [0, -0.12, -0.03], 0.165 * NECK, 0.185 * NECK));
    function trunk(p) {
      const q = [Math.hypot(p[0], 0.05), p[1], p[2]], wide = (anime ? 0.88 : 1) * look.body.shoulders; // both halves, without a crease between them
      let s = stick(q, [0.12, -0.13, -0.03], [SHOULDER - 0.05, -0.25, -0.03], 0.13, 0.15);
      s = melt(s, egg(q, [0, -0.1, -0.1], [0.24, 0.13, 0.14]), 0.12); // up to the nape
      s = melt(s, egg(q, [0.12, -0.62, 0], [0.4 * wide, 0.52, 0.25]), 0.2);
      return melt(s, stick(q, [0.13 * wide, -1.1, 0], [0.13 * wide, -3, 0], 0.27, 0.28), 0.3);
    }
    const front = (shape, x, y) => reach(shape, [x, y, -0.05], [0, 0, 1], 1) - 0.05;
    torso.add(mesh(sculpt(trunk, [0, -0.9, 0], 128, 128), cloth));
    if (!real) torso.add(mesh(sculpt((p) => melt(neckShape(p), egg(p, [0, -0.2, 0.03], [0.3, 0.1, 0.1]), 0.2), [0, 0.1, 0], 48, 40), skin));

    const collared = top.kind === "shirt";
    torso.add(sheet(Array.from({ length: 17 }, (_, i) => { // skin in the open collar, or in the round neckline
      const t = i / 16, y = mix(0.04, collared ? -0.4 : -0.17, t), half = collared ? 0.17 * (1 - t) ** 0.8 : Math.min(0.14 + 0.2 * t, 0.2 * Math.sqrt(1 - t * t));
      return Array.from({ length: 13 }, (_, k) => { const x = half * (k / 6 - 1); return [x, y, front((p) => Math.min(trunk(p), neckShape(p)), x, y) + (real ? 0.005 : 0.012)]; });
    }), anime ? toon(look.skin, sided) : new T.MeshStandardMaterial({ color: look.skin, roughness: 0.55, ...sided })));
    if (collared) {
      for (const s of [-1, 1]) { // stands round the neck, folds over and ends in a point on the chest
        const rows = [[], [], [], []];
        for (let i = 0; i <= 16; i++) {
          const t = i / 16, a = Math.PI * (1 - t * 0.86), r = real ? 0.262 : 0.2 * NECK, x = s * Math.sin(a), z = Math.cos(a), ahead = 0.07 * smooth(0.4, 1, t);
          const y = mix(0.13, -0.05, smooth(0.35, 1, t)), fall = mix(0.1, 0.23, smooth(0.45, 1, t)), out = mix(0.05, 0.075, t);
          rows[0].push([x * r * mix(0.86, 0.96, t), y - 0.13 * (1 - t), z * r * mix(0.86, 1, t) + ahead - 0.02]);
          rows[1].push([x * r * 1.02, y, z * r + ahead - 0.02]);
          rows[2].push([x * (r + out * 0.55), y - fall * 0.4, z * (r + out * 0.6) + ahead]);
          rows[3].push([x * (r + out * 1.25) + s * 0.07 * smooth(0.6, 1, t), y - fall, z * (r + out) + ahead + 0.01]);
        }
        torso.add(sheet(rows, trim));
      }
      const down = Array.from({ length: 24 }, (_, i) => -0.36 - i * 0.09);
      torso.add(sheet([-0.035, 0.035].map((x) => down.map((y) => [x, y, front(trunk, 0, y) + 0.008])), trim));
      for (let y = -0.45; y > -2.4; y -= 0.26) {
        const button = mesh(new T.SphereGeometry(0.016, 12, 8), matte(tone(top.color, 0.9)));
        button.scale.z = 0.4;
        button.position.set(0, y, front(trunk, 0, y) + 0.013);
        torso.add(button);
      }
    }

    // --- arms: every bone hangs along -y from its joint; a palm faces +z
    const UPPER = 0.54, LOWER = 0.5;
    const bone = (from, to, length, material) => mesh(sculpt((p) => stick(p, [0, 0, 0], [0, -length, 0], from, to), [0, -length / 2, 0], 28, 28), material);
    function finger(length, r, x, spread) {
      const knuckle = new T.Group(), joint = new T.Group();
      knuckle.position.set(x, -0.15, 0);
      knuckle.rotation.z = spread;
      joint.position.y = -length * 0.52;
      knuckle.add(bone(r, r * 0.95, length * 0.52, skin), joint);
      joint.add(bone(r * 0.95, r * 0.8, length * 0.48, skin));
      return { knuckle, joint };
    }
    function makeArm(s) { // s: -1 is the person's right, on the viewer's left, next to the figure
      const shoulder = new T.Group(), elbow = new T.Group(), wrist = new T.Group(), long = top.sleeves === "long";
      shoulder.position.set(s * SHOULDER, -0.27, -0.03);
      elbow.position.y = -UPPER;
      wrist.position.y = -LOWER;
      shoulder.add(bone(0.142, 0.116, UPPER, cloth), elbow);
      elbow.add(long ? bone(0.114, 0.07, LOWER, cloth) : bone(0.09, 0.06, LOWER, skin), wrist);
      const cuff = mesh(new T.CylinderGeometry(long ? 0.078 : 0.126, long ? 0.082 : 0.122, 0.09, 28, 1, !long), trim);
      cuff.position.y = long ? -LOWER + 0.04 : -UPPER + 0.03;
      (long ? elbow : shoulder).add(cuff);
      wrist.add(mesh(sculpt((p) => melt(stick(p, [0, 0, 0], [0, -0.06, 0], 0.052), egg(p, [0, -0.1, 0], [0.078, 0.085, 0.04]), 0.04), [0, -0.08, 0], 32, 28), skin));
      const fingers = [[-0.054, 0.15, 0.021], [-0.018, 0.165, 0.022], [0.018, 0.155, 0.021], [0.05, 0.125, 0.018]].map(([x, length, r], i) => finger(length, r, x * -s, (i - 1.4) * 0.05 * s));
      const thumb = finger(0.13, 0.024, 0.062 * s, 0.75 * s);
      thumb.knuckle.position.y = -0.055;
      wrist.add(...fingers.map((f) => f.knuckle), thumb.knuckle);
      torso.add(shoulder);
      return { s, shoulder, elbow, wrist, fingers, thumb, from: shoulder.position, bones: [UPPER, LOWER] };
    }
    const right = makeArm(-1), left = makeArm(1);
    if (anime) for (const part of torso.children) if (part !== neck) inked(part, 0.008);
    return { person, torso, neck, head, face, right, left };
  }
  const { person, torso, neck, head, face, right, left } = made ?? buildBody();

  /** Turns a bone so it hangs along `along`, its +z as near to `facing` as that allows; both in the torso's space. */
  function hang(joint, along, facing) {
    const y = along.clone().normalize().negate(), x = V().crossVectors(y, facing).normalize(), z = V().crossVectors(x, y);
    const turned = new T.Quaternion().setFromRotationMatrix(new T.Matrix4().makeBasis(x, y, z));
    const parent = new T.Quaternion();
    for (let o = joint.parent; o !== torso; o = o.parent) parent.premultiply(o.quaternion);
    joint.quaternion.copy(parent.invert().multiply(turned));
    if (joint.userData.hanging) joint.quaternion.multiply(joint.userData.hanging);
  }
  /** Bends the arm so the wrist is at `at`, the elbow falling down and outwards. */
  function bend(arm, { at, along, facing, point, curl }) {
    const { from, bones: [UPPER, LOWER] } = arm, to = at.clone().sub(from), far = clamp(to.length(), 0.3 * (UPPER + LOWER), UPPER + LOWER - 0.01);
    to.normalize();
    const cos = clamp((UPPER ** 2 + far ** 2 - LOWER ** 2) / (2 * UPPER * far), -1, 1);
    const pole = V(arm.s * 0.75, -1, -0.25), out = pole.addScaledVector(to, -pole.dot(to)).normalize();
    const upper = to.clone().multiplyScalar(cos).addScaledVector(out, Math.sqrt(1 - cos * cos));
    const elbow = from.clone().addScaledVector(upper, UPPER), wrist = from.clone().addScaledVector(to, far);
    hang(arm.shoulder, upper, V(0, 0, 1));
    hang(arm.elbow, wrist.sub(elbow), V(0, 0, 1));
    hang(arm.wrist, along, facing);
    arm.fingers.forEach((f, i) => {
      const closed = i === 0 ? mix(curl, 0.02, point) : mix(curl, 1, point);
      f.knuckle.rotation.x = -1.5 * closed;
      f.joint.rotation.x = -1.7 * closed;
    });
    arm.thumb.knuckle.rotation.x = -0.9 * mix(curl, 0.9, point);
    arm.thumb.joint.rotation.x = -0.7 * point;
  }

  // --- its place on the page
  const REACH = made ? 1.5 : 1; // how much larger than its box the canvas is, up and to the left, see .reaching
  const TALL = 3.2 * REACH, topEdge = () => (made?.top ?? (anime ? 1.66 : 1.38)) + 3.2 * (REACH - 1); // the height the canvas shows, in the person's units, and where its upper edge is
  const STANDS = 0.27 / REACH; // where the person stands in the canvas, from its right edge: the rest is room for the arm
  const box = Object.assign(document.createElement("div"), { className: made ? "demo-character reaching" : "demo-character" });
  const canvas = document.createElement("canvas");
  box.setAttribute("aria-hidden", "true"); // the voice and the captions say it all
  box.dataset.demoOverlay = ""; // for stage-check.js: it stands in the subtitle band on purpose
  box.append(canvas);
  document.body.append(box);
  let renderer;
  try {
    renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  } catch (_) {
    box.remove(); // no WebGL here, so there is no figure to present either
    return;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(20, 1, 1, 40);
  const sky = new T.HemisphereLight("#ffffff", "#e6c4a8", 1.7);
  scene.add(person, sky);
  const sun = new T.DirectionalLight("#fff1e0", 2.3), rim = new T.DirectionalLight("#dfe8ff", 1.6);
  sun.position.set(...(anime ? [-1.5, 2.2, 5] : [-2.2, 3, 3.6])); // a drawn face is lit from nearer the viewer
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow, { bias: -0.0015, normalBias: anime ? 0.05 : 0.01, radius: 5 });
  Object.assign(sun.shadow.camera, { left: -2.2, right: 2.2, top: 2, bottom: -3 });
  rim.position.set(2.5, 2, -3);
  scene.add(sun, rim);
  if (real) {
    reflectRoom(renderer, scene);
    sky.intensity = 0.25; // the room lights it instead
  }

  function measure() {
    const r = canvas.getBoundingClientRect();
    if (!r.width || !r.height) return;
    renderer.setSize(r.width, r.height, false);
    camera.aspect = r.width / r.height;
    camera.updateProjectionMatrix();
    const across = TALL * camera.aspect, hair = made ? made.wide : anime ? HEAD * face.right + 0.06 : 0; // long hair stays on the page
    const x = Math.max((STANDS - 0.5) * across, hair - across / 2);
    camera.position.set(x, topEdge() - TALL / 2, TALL / 2 / Math.tan((10 * Math.PI) / 180));
    camera.lookAt(x, camera.position.y, 0);
  }

  // --- what it does
  const HOLD_S = 2.6; // how long it keeps pointing at a part nobody mentions again
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let speaking = false, loud = 0, aim = null, target = null, frame = 0, last = null, clock = 0;

  // Everything that moves is one number or vector here, chasing where it should be; the pose is drawn from these.
  /** A place for the wrist, given for the built body, where another body's arm has it. */
  const reachOf = (arm, x, y, z) => (made ? V(x - arm.s * 0.52, y + 0.27, z + 0.03).multiplyScalar(arm.long).add(arm.from) : V(x, y, z));
  const rest = ({ s, ...arm }) => ({ at: reachOf({ s, ...arm }, s * 0.7, -1.29, 0.1), along: V(s * -0.05, -1, 0.12), facing: V(-s, 0, 0.35), point: 0, curl: 0.28 });
  const now = { sway: 0, mouth: 0, round: 0, teeth: 1, lift: 0, turn: -0.12, yaw: 0, pitch: 0, roll: 0, gaze: [0, 0], right: rest(right), left: rest(left) };
  const wave = (rate, phase = 0) => Math.sin(clock * rate + phase);

  /** Where the target is seen from the shoulder, in the person's units; x to the viewer's right, y up. */
  function towards(element) {
    const r = element.getBoundingClientRect(), c = canvas.getBoundingClientRect(), unit = c.height / TALL;
    const x = (r.left + r.width / 2 - c.left) / unit + camera.position.x - (TALL * camera.aspect) / 2;
    const y = topEdge() - (r.top + r.height / 2 - c.top) / unit;
    return V(x, y, 0).sub(right.from);
  }

  /** The element a move is about: the one its words name, else the first on show. */
  function find({ part, state, target: words = "" }) {
    const all = [...document.querySelectorAll(part ? `[data-part="${CSS.escape(part)}"]` : `[data-go="${CSS.escape(state)}"]`)].filter((e) => e.getClientRects().length);
    const named = (e) => { const name = (e.getAttribute("aria-label") ?? e.textContent).trim().toLowerCase(); return words.toLowerCase().includes(name) ? name.length : 0; };
    const step = (e) => (e.closest(".steps") ? 1 : 0); // the row of step numbers leads everywhere, so it is the last guess
    return all.sort((a, b) => named(b) - named(a) || step(a) - step(b))[0] ?? null;
  }
  function follow() {
    if (aim && performance.now() / 1000 - aim.since > HOLD_S) aim = null;
    const on = aim && target && target.isConnected && target.getClientRects().length ? target : aim && find(aim.move);
    if (on === target) return;
    target?.classList.remove("aimed");
    on?.classList.add("aimed");
    target = on || null;
  }

  function wanted() {
    const w = { sway: speaking ? 1 : 0, mouth: loud, round: speaking ? 0.5 + 0.5 * wave(7.3) : 0, teeth: speaking ? 0 : 1, lift: 0, turn: -0.12, yaw: 0, pitch: 0, roll: 0, gaze: [0, 0], right: rest(right), left: rest(left) };
    if (!speaking) return w;
    w.lift = smooth(0.55, 1, loud);
    w.yaw = 0.07 * wave(0.9);
    w.pitch = 0.05 * wave(1.7, 1) + 0.05 * loud;
    w.roll = 0.04 * wave(0.7, 2);
    if (target) {
      const to = towards(target), d = to.clone().normalize(), flat = Math.hypot(d.x, d.y);
      w.turn = -0.3;
      w.yaw = clamp(d.x * 0.62, -0.62, 0.3);
      w.pitch = clamp(-d.y * 0.4, -0.38, 0.2);
      w.gaze = [clamp(d.x * 1.1, -1, 1), clamp(d.y * 0.9, -1, 1)];
      d.set(d.x / flat, d.y / flat, 0.22).normalize();
      w.right = { at: right.from.clone().addScaledVector(d, made ? right.long : 0.93).add(V(0, 0, 0.12)), along: d, facing: V(0, -0.5, -1), point: 1, curl: 0.2 };
    }
    // Between parts it talks with its hands: now one, now the other, now neither.
    const talk = (arm, phase) => {
      const up = smooth(0.15, 0.6, wave(0.8, phase)), s = arm.s, r = rest(arm), beat = 0.09 * wave(4.1, phase) * (0.4 + loud);
      return { at: r.at.lerp(reachOf(arm, s * 0.5, -0.88 + beat, 0.52), up), along: r.along.lerp(V(-s * 0.45, 0.35 + beat, 0.75), up), facing: r.facing.lerp(V(-s * 0.35, 0.9, 0.2), up), point: 0, curl: mix(0.28, 0.12, up) };
    };
    w.left = talk(left, 3.6);
    if (!target) w.right = talk(right, 0.4);
    return w;
  }

  /** Moves `from` a share of the way to `to`; returns the largest step still to go. */
  function chase(from, to, shares) {
    let gap = 0;
    for (const key of Object.keys(to)) {
      const share = shares[key] ?? shares.rest;
      if (to[key].isVector3) {
        gap = Math.max(gap, from[key].distanceTo(to[key]));
        from[key].lerp(to[key], share);
      } else if (typeof to[key] === "object") gap = Math.max(gap, chase(from[key], to[key], shares));
      else {
        gap = Math.max(gap, Math.abs(to[key] - from[key]));
        from[key] = mix(from[key], to[key], share);
      }
    }
    return gap;
  }

  function blinkNow() {
    const every = 3.7, turn = Math.floor(clock / every), at = turn * every + 1.2 + 1.6 * Math.abs(Math.sin(turn * 12.9));
    return speaking ? 1 - clamp(Math.abs(clock - at) / 0.09, 0, 1) : 0;
  }

  function draw({ stiff = false } = {}) {
    if (made && !right.shoulder) return; // still loading
    const back = stiff ? 0 : now.turn * 0.5; // the body turns to the figure, the face stays with the viewer
    person.rotation.y = now.turn;
    torso.rotation.set(0.012 * now.sway * wave(1.9), 0, 0);
    neck.rotation.set(now.pitch * 0.4, now.yaw * 0.4 - back, now.roll * 0.4);
    head.rotation.set(now.pitch * 0.6, now.yaw * 0.6 - back, now.roll * 0.6);
    real?.turn(now.pitch, now.yaw - 2 * back, now.roll);
    bend(right, now.right);
    bend(left, now.left);
    face.pose({ open: now.mouth, round: now.round, smile: mix(0.75, 1, now.teeth), teeth: now.teeth, blink: blinkNow(), lift: now.lift, gaze: now.gaze });
    made?.settle();
    renderer.render(scene, camera);
  }

  function tick(time) {
    frame = 0;
    const dt = last === null ? 0 : Math.min((time - last) / 1000, 0.1);
    last = time;
    clock = time / 1000;
    follow();
    const share = (rate) => 1 - Math.exp(-dt * rate);
    // A shut mouth is shut at once: a lip still closing in a pause looks like a word nobody hears.
    const gap = chase(now, wanted(), { mouth: loud > now.mouth ? share(38) : share(26), gaze: share(16), teeth: share(5), rest: share(8.5) });
    draw();
    if (speaking || aim || gap > 0.004) wake();
    else last = null;
  }
  const wake = () => { frame ||= requestAnimationFrame(tick); };

  document.addEventListener("tour:speaking", ({ detail }) => {
    if (still.matches) return;
    speaking = detail;
    if (!detail) { loud = 0; aim = null; }
    wake();
  });
  document.addEventListener("tour:voice", ({ detail }) => { if (speaking) loud = detail; });
  document.addEventListener("tour:aim", ({ detail }) => {
    target?.classList.remove("aimed");
    target = null;
    aim = detail && !still.matches ? { move: detail, since: performance.now() / 1000 } : null; // it may come just before the voice
    follow();
    if (aim) wake();
  });

  const ready = Promise.resolve(made?.ready.then(() => {
    Object.assign(now, { right: rest(right), left: rest(left) });
    [sun.intensity, sky.intensity, rim.intensity] = [2.2, 0.7, 0.3]; // these files are drawn with light and shade of their own
    measure();
  }) ?? face.ready).then(() => draw());

  /** Its picture as a data URL, turned by degrees: how setup compares it with photos. */
  window.__character = {
    ready,
    portrait(turn, whole = false) {
      Object.assign(now, { turn: (turn * Math.PI) / 180, teeth: 1 });
      const look = V(0, whole ? (anime ? -0.05 : -0.25) : real ? 0.66 : anime ? 0.84 : 0.62, 0);
      if (made) look.y = made.top - 3.2 + made.tall / 2; // its head can be of any size, so all that a page shows of it
      camera.position.set(0, look.y, made ? 3.1 * Math.max(made.tall, 2) : whole ? (anime ? 10.2 : 9.6) : anime ? 5.6 : 4.7);
      camera.lookAt(look);
      draw({ stiff: true });
      return canvas.toDataURL();
    },
  };

  new ResizeObserver(() => { measure(); draw(); }).observe(canvas);
  canvas.addEventListener("webglcontextrestored", draw);
  measure();
  draw();
})();
