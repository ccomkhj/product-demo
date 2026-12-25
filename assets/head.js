/*
 * The presenter's head when it was fitted to a photo: a measured face with real eyes, teeth and grown hair.
 * character.js uses it instead of its sculpted head when the look has one. It holds no picture of anyone:
 * scripts/face_fit.py turns the photo into shapes and tones, and everything seen here is drawn from those.
 *
 *   buildHead(look, mesh)   look.head as face_fit.py writes it, mesh is assets/head-mesh.json
 *     .group                centimetres, the face towards +z, its middle between the ears
 *     .pose(face)           what character.js wants of a face: { open, round, teeth, blink, lift, gaze }
 *     .turn(x, y, z)        turns the head on its neck; the shoulders stay
 */
function buildHead(look, mesh) {
  const T = THREE, face = look.head;
  const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);
  const bytes = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer;
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v)), mix = (a, b, k) => a + (b - a) * k;
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  let seed = 11;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647, about = (a) => (random() - 0.5) * a; // the same on every load
  const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const ink = (c, by = 1, a = 1) => `rgba(${c.map((v) => Math.round(clamp(v * by, 0, 255)))},${a})`;
  const SKIN = hex(look.skin), HAIR = hex(look.hair.color), BROW = hex(look.brows.color), LIPS = hex(look.mouth.color), IRIS = hex(look.eyes.color);
  const group = new T.Group();

  // --- the surface: where each place rests, and the moves that are added to it
  const n = mesh.count, twin = new Uint16Array(bytes(mesh.twin)), all = n + twin.length;
  const rest = Float32Array.from(new Int16Array(bytes(face.places)), (v) => v * face.unit);
  const NECK = 6, NAPE = 3.6, SPINE = -0.8; // how far a neck may reach to the front and sides, and to the back, from its middle
  for (let v = 0; v < n; v++) { // the shoulders are drawn in to the neck, so they stay under any collar
    const x = rest[v * 3], z = rest[v * 3 + 2] - SPINE, wide = Math.hypot(x, z), by = mix(1, Math.min(1, mix(NECK, NAPE, smooth(0.2, 0.95, -z / wide)) / wide), smooth(-8.5, -11.5, rest[v * 3 + 1]));
    rest[v * 3] = x * by;
    rest[v * 3 + 2] = SPINE + z * by;
  }
  const at = (v) => V(rest[v * 3], rest[v * 3 + 1], rest[v * 3 + 2]);
  const home = (v) => (v < n ? v : twin[v - n]);
  const index = Object.fromEntries(Object.entries(mesh.index).map(([k, s]) => [k, new Uint16Array(bytes(s))]));
  { // the upper lashes only: at this size the lower ones read as dirt
    const list = index.lashes, kept = [];
    for (let i = 0; i < list.length; i += 3) {
      const [a, b, c] = [0, 1, 2].map((k) => at(home(list[i + k])));
      if ((a.y + b.y + c.y) / 3 > face.eyes[a.x > 0 ? 0 : 1][1]) kept.push(...list.slice(i, i + 3));
    }
    index.lashes = new Uint16Array(kept);
  }
  const moves = Object.fromEntries(Object.entries(mesh.moves).map(([k, m]) => [k, { at: new Uint16Array(bytes(m.at)), by: Float32Array.from(new Int8Array(bytes(m.by)), (v) => v * m.k) }]));
  const position = new T.BufferAttribute(new Float32Array(all * 3), 3), normal = new T.BufferAttribute(new Float32Array(all * 3), 3);
  const uv = new T.BufferAttribute(Float32Array.from(new Uint16Array(bytes(mesh.uv)), (v) => (v / 65535) * 8), 2);
  const tint = new T.BufferAttribute(new Float32Array(all * 3).fill(1), 3); // the scalp is darker under hair

  const inside = new Set([...index.teeth, ...index.gums]);
  for (const v of inside) if (v < n) rest[v * 3 + 2] -= 0.35 + 0.07 * rest[v * 3] ** 2; // or they come through the lips
  for (const v of inside) {
    tint.array.fill(mix(1, 0.12, smooth(0.8, 2.4, Math.abs(at(home(v)).x))), v * 3, v * 3 + 3); // it is dark behind the corners of a mouth
  }

  const PIVOT = V(0, -5.5, 1.5), turned = new T.Quaternion();
  const throat = []; // [place, how much of the head's turn it leaves out]
  for (let v = 0; v < n; v++) { const still = smooth(-8.5, -16, rest[v * 3 + 1]); if (still) throat.push([v, still]); }

  function shape(weights) {
    const p = position.array, q = normal.array;
    p.set(rest);
    q.fill(0);
    for (const [name, w] of Object.entries(weights)) {
      if (!w) continue;
      const { at: places, by } = moves[name];
      for (let i = 0; i < places.length; i++) for (let j = 0; j < 3; j++) p[places[i] * 3 + j] += by[i * 3 + j] * w;
    }
    const back = turned.clone().invert(), a = V(), b = V();
    for (const [v, still] of throat) {
      a.fromArray(p, v * 3);
      b.copy(a).sub(PIVOT).applyQuaternion(back).add(PIVOT);
      a.lerp(b, still).toArray(p, v * 3);
    }
    for (const list of Object.values(index)) for (let i = 0; i < list.length; i += 3) {
      const a = home(list[i]) * 3, b = home(list[i + 1]) * 3, c = home(list[i + 2]) * 3;
      const ux = p[b] - p[a], uy = p[b + 1] - p[a + 1], uz = p[b + 2] - p[a + 2], vx = p[c] - p[a], vy = p[c + 1] - p[a + 1], vz = p[c + 2] - p[a + 2];
      const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx;
      for (const v of [a, b, c]) { q[v] += x; q[v + 1] += y; q[v + 2] += z; }
    }
    for (let v = 0; v < n * 3; v += 3) { const l = Math.hypot(q[v], q[v + 1], q[v + 2]) || 1; q[v] /= l; q[v + 1] /= l; q[v + 2] /= l; }
    twin.forEach((o, i) => { for (let j = 0; j < 3; j++) { p[(n + i) * 3 + j] = p[o * 3 + j]; q[(n + i) * 3 + j] = q[o * 3 + j]; } });
    position.needsUpdate = normal.needsUpdate = true;
  }
  function part(name, material, shadow = true) {
    const g = new T.BufferGeometry();
    for (const [key, value] of Object.entries({ position, normal, uv, color: tint })) g.setAttribute(key, value);
    g.setIndex(new T.BufferAttribute(index[name], 1));
    const m = new T.Mesh(g, material);
    m.castShadow = shadow;
    m.receiveShadow = true;
    m.frustumCulled = false;
    group.add(m);
  }

  // --- pictures laid on the surface
  function paper(size, draw, colour = true) {
    const c = Object.assign(document.createElement("canvas"), { width: size, height: size });
    draw(c.getContext("2d"), size);
    const t = new T.CanvasTexture(c);
    if (colour) t.colorSpace = T.SRGBColorSpace;
    t.anisotropy = 8;
    t.wrapS = t.wrapT = T.RepeatWrapping;
    return t;
  }
  // Places on a face by the numbers the face detector gives them (MediaPipe's 478 points).
  const LIPS_OUT = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146], LIPS_IN = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95];
  const LIDS = [[33, 246, 161, 160, 159, 158, 157, 173, 133], [263, 466, 388, 387, 386, 385, 384, 398, 362]];
  const CREASES = [[130, 247, 30, 29, 27, 28, 56, 190, 243], [359, 467, 260, 259, 257, 258, 286, 414, 463]];
  const UNDER = [[33, 7, 163, 144, 145, 153, 154, 155, 133], [263, 249, 390, 373, 374, 380, 381, 382, 362]];
  const BROWS = [[[46, 53, 52, 65, 55], [70, 63, 105, 66, 107]], [[276, 283, 282, 295, 285], [300, 293, 334, 296, 336]]]; // from the outer end in
  const BEARD = [132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 434, 426, 391, 164, 165, 206, 214];
  const NOSTRILS = [[0.456, 0.557], [0.544, 0.557]]; // the model's own, the same for everyone
  const along = (line, t) => { const x = clamp(t, 0, 0.9999) * (line.length - 1), i = Math.floor(x); return line[i].map((v, k) => mix(v, line[i + 1][k], x - i)); };

  const skinPicture = paper(2048, (g, S) => {
    const u = S / 2048, spot = (i) => [face.spots[i][0] * S, (1 - face.spots[i][1]) * S], line = (list) => list.map(spot);
    const blurred = (px, draw) => { g.save(); g.filter = `blur(${px * u}px)`; draw(); g.restore(); };
    function curve(points, closed = false) {
      const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], last = points.length - 1;
      g.beginPath();
      if (closed) { g.moveTo(...mid(points[last], points[0])); points.forEach((p, i) => g.quadraticCurveTo(...p, ...mid(p, points[(i + 1) % points.length]))); g.closePath(); return; }
      g.moveTo(...points[0]);
      for (let i = 1; i < last; i++) g.quadraticCurveTo(...points[i], ...mid(points[i], points[i + 1]));
      g.lineTo(...points[last]);
    }
    const stroke = (width, colour) => { g.lineWidth = width * u; g.strokeStyle = colour; g.stroke(); };
    const fill = (colour) => { g.fillStyle = colour; g.fill(); };
    function glow(i, r, colour, a) {
      const [x, y] = spot(i), q = g.createRadialGradient(x, y, 0, x, y, r * S);
      q.addColorStop(0, ink(colour, 1, a)); q.addColorStop(1, ink(colour, 1, 0));
      g.fillStyle = q; g.fillRect(x - r * S, y - r * S, 2 * r * S, 2 * r * S);
    }
    g.lineCap = g.lineJoin = "round";

    // the measured tone of each region, then mottling, which is what makes a colour look like skin
    const tones = new Uint8Array(bytes(face.tones)), across = Math.sqrt(tones.length / 3);
    const small = Object.assign(document.createElement("canvas"), { width: across, height: across }), s = small.getContext("2d"), data = s.createImageData(across, across);
    for (let i = 0; i < across * across; i++) data.data.set([0, 1, 2].map((k) => (SKIN[k] * tones[i * 3 + k]) / 128).concat(255), i * 4);
    s.putImageData(data, 0, 0);
    g.imageSmoothingQuality = "high";
    g.drawImage(small, 0, 0, S, S);
    for (let i = 0; i < 9000; i++) { g.beginPath(); g.arc(random() * S, random() * S, (2 + random() * 9) * u, 0, 7); fill(random() < 0.5 ? "rgba(150,60,40,.018)" : "rgba(255,225,190,.018)"); }
    for (const i of [50, 280, 4]) glow(i, 0.075, [205, 70, 55], 0.12);
    for (const i of [230, 450]) glow(i, 0.045, [120, 70, 75], 0.14);
    for (const [x, y] of NOSTRILS) blurred(6, () => { g.beginPath(); g.ellipse(x * S, (1 - y) * S, 0.017 * S, 0.011 * S, 0, 0, 7); fill("rgba(60,24,20,.8)"); });

    if (look.beard.style !== "none") {
      const full = look.beard.style === "full", hairs = hex(look.beard.color);
      blurred(22, () => { curve(line(BEARD), true); fill(ink(hairs, 0.8, full ? 0.5 : 0.16)); });
      g.save(); curve(line(BEARD), true); g.clip();
      const xs = line(BEARD).map((p) => p[0]), ys = line(BEARD).map((p) => p[1]), [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      for (let i = 0; i < (full ? 16000 : 6000); i++) {
        const x = mix(x0, x1, random()), y = mix(y0, y1, random()), l = (full ? 16 : 4) * u;
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + about(l), y + l * (0.6 + random())); stroke(1.2 + random(), ink(hairs, 0.6 + random() * 0.6, full ? 0.6 : 0.4));
      }
      g.restore();
    }
    blurred(5, () => { curve(line(LIPS_OUT), true); fill(ink(LIPS, 1, 0.75)); });
    blurred(4, () => { curve(line(LIPS_IN), true); fill(ink(LIPS, 0.6, 0.85)); });
    for (const side of [0, 1]) {
      const lid = line(LIDS[side]), crease = line(CREASES[side]);
      blurred(7, () => { curve(crease.map((c, i) => [mix(lid[i][0], c[0], 0.55), mix(lid[i][1], c[1], 0.55)])); stroke(9, ink(SKIN, 0.42, 0.5)); });
      blurred(2.5, () => { curve(lid); stroke(11, "rgba(20,11,10,.97)"); curve(line(UNDER[side])); stroke(5, ink(SKIN, 0.5, 0.55)); });
      const [low, high] = BROWS[side].map(line), way = side ? 1 : -1, thick = look.brows.thick;
      blurred(9, () => { curve(low.map((c, i) => [(c[0] + high[i][0]) / 2, (c[1] + high[i][1]) / 2])); stroke(24 * thick, ink(BROW, 0.9, 0.42)); }); // the skin seen through the hairs
      for (let i = 0; i < 1300; i++) {
        const t = random(), k = 0.5 + (mix(random(), 0.5, 0.2) - 0.5) * thick, a = along(low, t), b = along(high, t), x = mix(a[0], b[0], k), y = mix(a[1], b[1], k);
        if (random() > Math.min(1, t * 5 + 0.25) * (t > 0.8 ? ((1 - t) / 0.2) * 0.75 + 0.25 : 1)) continue; // thinner towards both ends
        const l = (20 + random() * 14) * u, up = mix(0.12, 1, t ** 3) + (k < 0.5 ? 0.25 : -0.25) + about(0.3);
        g.beginPath(); g.moveTo(x, y);
        g.quadraticCurveTo(x + way * l * 0.5 * Math.cos(up), y - l * 0.6 * Math.sin(up), x + way * l * Math.cos(up), y - l * Math.sin(up * 0.7));
        stroke(1 + random(), ink(BROW, 0.7 + random() * 0.6, 0.32));
      }
    }
  });
  const pores = paper(1024, (g, S) => {
    g.fillStyle = "#808080"; g.fillRect(0, 0, S, S);
    for (let i = 0; i < 60000; i++) { g.fillStyle = random() < 0.6 ? "rgba(40,40,40,.22)" : "rgba(215,215,215,.18)"; g.beginPath(); g.arc(random() * S, random() * S, 0.5 + random() * 1.1, 0, 7); g.fill(); }
  }, false);

  /** Light goes a little way into skin and comes out redder, so the edges of its shadows are soft and warm. */
  function skin(more) {
    const m = new T.MeshStandardMaterial({ roughness: 0.58, vertexColors: true, ...more });
    m.onBeforeCompile = (shader) => {
      const plain = "reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );", lights = T.ShaderChunk.lights_physical_pars_fragment;
      if (!lights.includes(plain)) throw new Error("this three.js lights skin in another way: see skin() in head.js");
      shader.fragmentShader = shader.fragmentShader.replace("#include <lights_physical_pars_fragment>", lights.replace(plain, `
        vec3 deep = vec3( 0.3, 0.13, 0.09 );
        vec3 soft = clamp( ( vec3( dot( geometryNormal, directLight.direction ) ) + deep ) / ( 1.0 + deep ), 0.0, 1.0 );
        reflectedLight.directDiffuse += soft * directLight.color * diffuseBRDF * ( 1.0 - F );`));
    };
    return m;
  }
  part("face", skin({ map: skinPicture, bumpMap: pores, bumpScale: 0.6 }));
  part("back", skin({ color: look.skin }));
  part("teeth", new T.MeshStandardMaterial({ color: "#f6eee2", vertexColors: true, roughness: 0.35, emissive: "#120f0c" }), false);
  part("gums", new T.MeshStandardMaterial({ color: "#a8524e", vertexColors: true, roughness: 0.45, emissive: "#160807" }), false);
  part("lashes", new T.MeshBasicMaterial({ color: "#150d0b", side: T.DoubleSide, transparent: true, alphaTest: 0.25, alphaMap: paper(512, (g, S) => {
    g.fillStyle = "#000"; g.fillRect(0, 0, S, S); g.strokeStyle = "#fff"; g.lineCap = "round"; g.lineWidth = 2.2;
    for (let i = 0; i < 46; i++) { const x = ((i + random()) / 46) * S; g.beginPath(); g.moveTo(x, S); g.lineTo(x + about(14), S * (0.45 + random() * 0.25)); g.stroke(); }
  }, false) }), false);

  // --- eyes: a ball with a painted front, under a clear wet cap that catches the light
  const eyePicture = paper(1024, (g, S) => { // seen from the front; the middle is the pupil
    const c = S / 2, R = 0.3, disc = (r, f) => { g.beginPath(); g.arc(c, c, r * S, 0, 7); g.fillStyle = f; g.fill(); };
    const white = g.createRadialGradient(c, c, 0, c, c, c);
    white.addColorStop(0, "#f2ebe6"); white.addColorStop(0.66, "#eadfd9"); white.addColorStop(1, "#cc9c90");
    g.fillStyle = white; g.fillRect(0, 0, S, S);
    g.filter = "blur(7px)"; disc(R, ink(IRIS, 0.32));
    g.filter = "blur(2px)"; disc(R * 0.92, ink(IRIS, 1.25)); g.filter = "none";
    for (let i = 0; i < 420; i++) {
      const a = random() * 7, b = a + about(0.06), r0 = R * (0.38 + random() * 0.15) * S, r1 = R * (0.6 + random() * 0.32) * S;
      g.beginPath(); g.moveTo(c + Math.cos(a) * r0, c + Math.sin(a) * r0); g.lineTo(c + Math.cos(b) * r1, c + Math.sin(b) * r1);
      g.lineWidth = 1.6; g.strokeStyle = ink(IRIS, 1 + random() * 1.8, 0.4); g.stroke();
    }
    g.filter = "blur(3px)"; disc(R * 0.42, "#070404");
  });
  const balls = face.eyes.map(([x, y, z, r]) => {
    const ball = new T.Group(), g = new T.SphereGeometry(r, 48, 32), p = g.attributes.position;
    for (let k = 0; k < p.count; k++) g.attributes.uv.setXY(k, p.getX(k) / r / 2 + 0.5, p.getY(k) / r / 2 + 0.5);
    const white = new T.MeshStandardMaterial({ map: eyePicture, roughness: 0.2, envMapIntensity: 0.3 });
    white.onBeforeCompile = (s) => { // the lids shade the ball towards its upper edge, wherever it looks
      s.vertexShader = s.vertexShader.replace("void main() {", "varying vec3 vAt; void main() { vAt = normalize( mat3( modelMatrix ) * position );");
      s.fragmentShader = s.fragmentShader.replace("void main() {", "varying vec3 vAt; void main() {").replace("#include <map_fragment>",
        "#include <map_fragment>\n diffuseColor.rgb *= mix( 1.0, 0.4, smoothstep( 0.0, 0.35, vAt.y ) );");
    };
    const wet = new T.Mesh(new T.SphereGeometry(r * 0.56, 32, 20), new T.MeshStandardMaterial({ color: "#000", roughness: 0.08, envMapIntensity: 0.5, transparent: true, blending: T.AdditiveBlending, depthWrite: false }));
    wet.position.z = r * 0.5;
    const eye = new T.Mesh(g, white);
    eye.receiveShadow = true;
    ball.add(eye, wet);
    ball.position.set(x, y, z);
    group.add(ball);
    return ball;
  });

  if (look.glasses.shape !== "none") {
    const frame = new T.MeshStandardMaterial({ color: look.glasses.color, roughness: 0.35 }), square = look.glasses.shape === "square" ? 0.5 : 1;
    const wire = (points, closed) => group.add(new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(points, closed), closed ? 72 : 24, 0.17, 8, closed), frame));
    const [left, right] = face.eyes.map(([x, y, z, r]) => V(x, y - 0.2, z + r + 1.3));
    for (const c of [left, right]) {
      const s = Math.sign(c.x);
      wire(Array.from({ length: 28 }, (_, i) => {
        const a = (i / 28) * 2 * Math.PI, bent = (v) => Math.sign(v) * Math.abs(v) ** square, x = bent(Math.cos(a)) * 2.45;
        return V(c.x + x, c.y + bent(Math.sin(a)) * 2.05, c.z - 0.09 * Math.max(0, x * s + 1) ** 2);
      }), true);
      wire([V(c.x + s * 2.45, c.y + 0.5, c.z - 1), V(s * 7.2, c.y + 0.5, 4), V(s * 7.7, c.y, -1)], false);
    }
    wire([V(right.x + 2.4, left.y + 0.3, left.z), V(0, left.y + 0.65, left.z + 0.5), V(left.x - 2.4, left.y + 0.3, left.z)], false);
  }

  /** Strands grown on the skull until they fill the outline and end at the fringe the photo has. */
  function growHair() {
    const { top, volume, sides, length, part } = look.hair;
    if (top === "none") return;
    const LOCKS = 620, EACH = 10, STEPS = 10, WIDE = 0.11, MIDDLE = V(0, 5.5, 0.5), curls = top === "curls" ? 1 : 0, mess = 1 + 1.2 * curls, back = top === "swept" ? -1 : 1;
    const from = (list, t) => { const x = clamp(t, 0, 1) * (list.length - 1), i = Math.min(Math.floor(x), list.length - 2); return mix(list[i], list[i + 1], x - i); };
    const degrees = (p) => (Math.abs(Math.atan2(p.x, p.z)) * 180) / Math.PI; // 0 in front, 90 at the ear
    const ear = (p) => Math.abs(p.x) > 7.4 && p.y < 5 && p.z < 2.5;

    // The skull as one distance for every direction, without the ears.
    const ROUND = 72, UP = 40, far = new Float32Array(ROUND * UP), places = [...new Set([...index.face, ...index.back])].filter((v) => v < n);
    const cell = (d) => [((Math.atan2(d.x, d.z) / Math.PI + 1) / 2) * ROUND, (Math.asin(clamp(d.y, -1, 1)) / Math.PI + 0.5) * (UP - 1)];
    for (const v of places) {
      const q = at(v);
      if (Math.abs(q.x) > 7.1 && q.y < 6.8 && q.z < 3.5) continue;
      const r = q.sub(MIDDLE).length(), [a, e] = cell(q.divideScalar(r)), k = Math.round(e) * ROUND + (Math.round(a) % ROUND);
      far[k] = Math.max(r, far[k]);
    }
    for (let pass = 0; pass < 9; pass++) { // fills the gaps, then evens it out
      const old = far.slice();
      for (let e = 0; e < UP; e++) for (let a = 0; a < ROUND; a++) {
        const near = [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]].map(([i, j]) => old[clamp(e + j, 0, UP - 1) * ROUND + ((a + i + ROUND) % ROUND)]).filter(Boolean);
        if (near.length && (!old[e * ROUND + a] || pass > 6)) far[e * ROUND + a] = near.reduce((x, y) => x + y) / near.length;
      }
    }
    function skull(d) {
      const [a, e] = cell(d), i = Math.floor(a), j = Math.min(Math.floor(e), UP - 2), r = (x, y) => far[y * ROUND + ((x + ROUND) % ROUND)];
      return mix(mix(r(i, j), r(i + 1, j), a - i), mix(r(i, j + 1), r(i + 1, j + 1), a - i), e - j);
    }
    /** How far hair stands off the skull there: as measured round the outline, less in front, at the nape and beside the face. */
    function stands(d) {
      const beside = 1 - 0.75 * smooth(0.12, -0.12, d.y) * smooth(-0.4, 0.2, d.z);
      return 0.72 * beside * from(face.stand, Math.atan2(Math.max(d.y, 0), d.x) / Math.PI) * mix(sides, volume, smooth(0.2, 0.8, d.y)) * mix(1, 0.62, smooth(0.35, 0.95, d.z)) * mix(0.35, 1, smooth(-0.35, 0.35, d.y));
    }
    const measured = (x) => from(face.fringe, (x + 7) / 14);
    const fringe = (x) => mix(measured(x), Math.min(measured(x), measured(-x)), smooth(4, 5.5, Math.abs(x))); // beside the face the photo often shows one side only
    const hairline = Math.min(10.6, Math.max(...face.fringe.slice(8, 21)) - 0.4);
    /** The lowest height at which hair grows. */
    function grows(p) {
      const a = degrees(p);
      if (a < 38) return hairline - 1.2 * smooth(12, 38, a);
      if (a < 58) return mix(hairline - 1.2, 5.6, smooth(38, 58, a));
      if (a < 80) return mix(5.6, 1.8, smooth(58, 66, a)); // the sideburn
      if (a < 100) return mix(1.8, 5, smooth(80, 86, a)); // round the ear
      return mix(5, -3.2, smooth(100, 122, a));
    }
    const SIDEBURN = face.eyes[0][1] - 1.2;
    /** The height at which a lock ends. */
    function ends(p) {
      const a = degrees(p);
      if (a < 56) return fringe(p.x);
      const short = a < 80 ? mix(fringe(7), SIDEBURN, smooth(56, 66, a)) : a < 104 ? mix(SIDEBURN, 5, smooth(78, 86, a)) : mix(5, -3.6, smooth(104, 128, a));
      return mix(short, mix(2, -20, length), smooth(0, 0.12, length));
    }
    for (let v = 0; v < all; v++) {
      const p = at(home(v));
      if (inside.has(v) || ear(p) || p.y < -5) continue;
      const k = smooth(0, 2.4, p.y - grows(p)) * 0.9;
      for (let j = 0; j < 3; j++) tint.array[v * 3 + j] = mix(1, ((0.3 * HAIR[j]) / SKIN[j]) ** 2.2, k);
    }

    const splits = part * 7 + face.parting;
    function flow(p, over) {
      const side = p.x - splits + over, high = smooth(0.2, 0.8, p.clone().sub(MIDDLE).normalize().y), front = smooth(-5, 2, p.z);
      return V(Math.sign(side) * smooth(0, 1.6, Math.abs(side)) * mix(0.1, 0.75, high), -1, back * mix(-0.35, 1, front) * mix(0.1, 1, high));
    }
    function lock(root, layer) {
      const points = [], wave = random() * 7, sway = about(0.7 * mess), end = about(1.3) + layer * 0.8, puff = 1 + about(0.7 * mess), over = about(1.6 * mess), STEP = 0.55;
      let p = root.clone();
      for (let s = 0; s < 40; s += STEP) {
        const up = p.clone().sub(MIDDLE).normalize();
        if (length > 0.12 && p.y < 3 && degrees(p) > 60) points.push(p.clone()); // past the ears long hair hangs free
        else {
          const h = stands(up) * mix(0.3, 1, smooth(0, 2.2, s)) * mix(0.3, 1, layer) * puff + 0.12 * mess * Math.sin(wave * 3 + s * 1.7);
          points.push(MIDDLE.clone().addScaledVector(up, skull(up) + h + 0.1));
        }
        const here = points.at(-1);
        if (here.y < ends(here) + end && here.y < grows(here) + 1.5 && (s > 1.2 || here.z > 3.5 || here.y < 5)) break;
        const f = flow(here, over).add(V(sway * 0.6 + 0.3 * mess * Math.sin(wave + s * 1.1), 0, sway * 0.6));
        if (length > 0.12 && here.y < 3) f.set(about(0.1), -1, 0);
        else f.addScaledVector(up, -f.dot(up));
        p = here.clone().addScaledVector(f.normalize(), STEP);
      }
      return points;
    }

    const scalp = places.map(at).filter((p) => p.y > grows(p) && !ear(p)), roots = []; // an even distance apart: the mesh is far denser in front
    for (let i = 0; i < 9000 && roots.length < LOCKS; i++) {
      const p = scalp[Math.floor(random() * scalp.length)], gap = 0.95 * (1 - i / 14000);
      if (roots.every((q) => q.distanceTo(p) > gap)) roots.push(p);
    }
    const points = [], normals = [], colours = [], alongs = [], triangles = [], base = HAIR.map((c) => (c / 255) ** 2.2 * 0.55);
    for (const root of roots) for (const layer of [0.25 + random() * 0.3, 0.7 + random() * 0.3]) {
      const path = lock(root, layer);
      if (path.length < 7) continue; // too short to lie down, it would stand up like a tuft
      const curve = new T.CatmullRomCurve3(path), shade = 0.7 + random() * 0.5, thick = 0.5 + random() * 0.25, twist = random() * 7;
      const line = Array.from({ length: STEPS + 1 }, (_, i) => {
        const here = curve.getPoint(i / STEPS), way = curve.getTangent(i / STEPS), out = here.clone().sub(MIDDLE).normalize(), side = V().crossVectors(way, out).normalize();
        if (curls) here.addScaledVector(side, 0.45 * Math.sin(twist + i * 1.3)).addScaledVector(out, 0.4 * Math.cos(twist + i * 1.3) + 0.3);
        return { here, way, out, side };
      });
      for (let k = 0; k < EACH; k++) {
        const a = random() * 7, r = Math.sqrt(random()) * thick, x = Math.cos(a) * r, y = Math.sin(a) * r * 0.6, long = 1 - random() * 0.18, stray = random() < 0.03 ? 0.35 : 0.08;
        const bx = about(stray), by = Math.abs(about(stray)), tone = shade * (0.55 + random() ** 2 * 1.1), first = points.length / 3;
        for (let i = 0; i <= STEPS; i++) {
          const t = (i / STEPS) * long, j = Math.min(Math.floor(t * STEPS), STEPS - 1), { here, way, out, side } = line[j], close = mix(1, 0.35, t * t);
          const q = here.clone().lerp(line[j + 1].here, t * STEPS - j).addScaledVector(side, x * close + bx * t * t * 2).addScaledVector(out, y * close + by * t * t * 2);
          const w = (WIDE / 2) * (t < 0.7 ? 1 : 1 - ((t / long - 0.7) / 0.3) * 0.75);
          const light = tone * mix(mix(0.5, 0.85, layer), 1, smooth(0, 0.4, t)) * mix(0.55, 1, layer) * (1 + 0.35 * t); // darker inside than at the tips
          for (const s of [-1, 1]) {
            points.push(...q.clone().addScaledVector(side, w * s).toArray());
            normals.push(...out.clone().addScaledVector(side, s * 0.5 + x * 0.9).normalize().toArray());
            alongs.push(...way.toArray());
            colours.push(...base.map((c) => c * light));
          }
          if (i) { const b = first + (i - 1) * 2; triangles.push(b, b + 1, b + 2, b + 1, b + 3, b + 2); }
        }
      }
    }
    const g = new T.BufferGeometry();
    for (const [name, list] of Object.entries({ position: points, normal: normals, color: colours, along: alongs })) g.setAttribute(name, new T.BufferAttribute(new Float32Array(list), 3));
    g.setIndex(new T.BufferAttribute(new Uint32Array(triangles), 1));
    const material = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.75, side: T.DoubleSide });
    material.onBeforeCompile = (s) => { // light glances off a strand along its length, which gives hair its bands of shine
      s.vertexShader = s.vertexShader.replace("void main() {", "attribute vec3 along; varying vec3 vAlong; void main() { vAlong = normalMatrix * along;");
      s.fragmentShader = s.fragmentShader.replace("void main() {", "varying vec3 vAlong; void main() {").replace("#include <normal_fragment_begin>", T.ShaderChunk.normal_fragment_begin.replace("gl_FrontFacing ? 1.0 : - 1.0", "1.0")) // a strand is round: neither side is its back
        .replace("#include <lights_fragment_end>", `#include <lights_fragment_end>
        #if NUM_DIR_LIGHTS > 0
          vec3 sun = directionalLights[ 0 ].direction;
          float across = dot( normalize( normalize( vAlong ) + 0.12 * normal ), normalize( sun + normalize( vViewPosition ) ) );
          float shine = pow( sqrt( max( 0.0, 1.0 - across * across ) ), 110.0 ) * saturate( dot( normal, sun ) + 0.2 );
          vec3 pale = mix( diffuseColor.rgb, vec3( dot( diffuseColor.rgb, vec3( 0.33 ) ) ), 0.45 );
          reflectedLight.directSpecular += directionalLights[ 0 ].color * shine * ( 0.01 + pale * 1.2 );
        #endif`);
    };
    const hair = new T.Mesh(g, material);
    hair.castShadow = hair.receiveShadow = true;
    hair.frustumCulled = false;
    group.add(hair);
  }
  growHair();

  const own = face.self; // how much of each move the photo has; `teeth` 1 is the smile in it
  function pose({ open = 0, round = 0, teeth = 1, blink = 0, lift = 0, gaze = [0, 0] } = {}) {
    const wide = smooth(0.4, 1, teeth), smile = mix(0.5, 1, wide) * mix(1, 0.8, open); // a full smile parts the lips, and a silent mouth is shut
    shape({
      jawOpen: own.jawOpen * wide - 0.045 * (1 - wide) * (1 - smooth(0, 0.25, open)) + open * 0.42, smile: own.smile * smile, upper: own.upper * wide, lower: own.lower * wide + open * 0.2,
      funnel: round * open * 0.5, pucker: round * open * 0.25, blink: mix(own.blink, 1, blink), squint: own.squint * mix(0.7, 1, teeth), cheeks: own.cheeks * smile,
      browUp: own.browUp * teeth + lift * 0.22, browDown: own.browDown * (1 - lift),
    });
    balls.forEach((ball, i) => { const [yaw, pitch] = face.eyes[i].slice(4); ball.rotation.set(pitch * teeth - gaze[1] * 0.25, yaw * teeth + gaze[0] * 0.4, 0); }); // away from the smile it looks straight at the viewer
  }
  function turn(x, y, z) {
    turned.setFromEuler(new T.Euler(x + face.lean, y, z)); // the model's own middle looks up a little
    group.quaternion.copy(turned);
    group.position.copy(PIVOT).sub(PIVOT.clone().applyQuaternion(turned));
  }
  turn(0, 0, 0);
  pose();
  return { group, pose, turn };
}

/** A room for skin, eyes and hair to reflect: a bright window, a cool one opposite, warm walls and a dark floor. */
function reflectRoom(renderer, scene) {
  const T = THREE, room = new T.Scene();
  for (const [at, size, colour, light] of [
    [[0, 0, 0], [20, 20, 20], "#8d8480", 0.55], [[-6, 4, 7], [5, 5, 0.2], "#fff8ee", 9], [[7, 3, 5], [0.2, 6, 4], "#dfe9ff", 3.5],
    [[0, -9, 0], [18, 0.2, 18], "#5a4638", 0.4], [[0, 9.5, 2], [10, 0.2, 6], "#ffffff", 2.2],
  ]) {
    const wall = new T.Mesh(new T.BoxGeometry(...size), new T.MeshBasicMaterial({ color: new T.Color(colour).multiplyScalar(light), side: T.DoubleSide }));
    wall.position.set(...at);
    room.add(wall);
  }
  scene.environment = new T.PMREMGenerator(renderer).fromScene(room, 0.03).texture;
  scene.environmentIntensity = 0.55;
}
