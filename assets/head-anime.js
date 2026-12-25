/*
 * The presenter's head as an anime caricature of the person it was fitted to: big head, flat shading, ink lines,
 * painted eyes and solid locks of hair. scripts/face_fit.py says how far each feature is from the average face's
 * (`traits`, 1 is as far as two of three people get), and here each is pushed further.
 *
 *   animeHead(look)      { group, pose }, as buildHead in head.js, in the same centimetres
 *   toon(colour, more, shine)   the flat material everything of this character is made of
 *   inked(root, width)   draws an ink line round everything in a group
 */
function toon(color, more = {}, shine = 0) {
  const T = THREE, m = new T.MeshStandardMaterial({ color, roughness: 1, ...more });
  m.onBeforeCompile = (s) => { // two tones with one edge between them, instead of light that falls off
    const plain = "reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );", lights = T.ShaderChunk.lights_physical_pars_fragment;
    if (!lights.includes(plain)) throw new Error("this three.js lights surfaces in another way: see toon() in head-anime.js");
    s.fragmentShader = s.fragmentShader
      .replace("#include <lights_physical_pars_fragment>", lights.replace(plain, "reflectedLight.directDiffuse += smoothstep( 0.03, 0.1, dotNL ) * directLight.color;"))
      .replace("#include <opaque_fragment>", `float lit = smoothstep( 1.5, 1.9, dot( reflectedLight.directDiffuse, vec3( 0.3333 ) ) );
        outgoingLight = diffuseColor.rgb * mix( vec3( 0.66, 0.5, 0.52 ), vec3( 1.0 ), lit );
        outgoingLight *= 1.0 + ${shine.toFixed(2)} * lit * smoothstep( 0.9, 0.94, dot( normal, normalize( vec3( -0.35, 0.75, 0.6 ) ) ) );
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `toon ${shine}`;
  return m;
}
function inked(root, width, color = "#2a1a1c") {
  const T = THREE, ink = new T.MeshBasicMaterial({ color, side: 1 }); // only its inside is seen, so it stands out as a line
  ink.onBeforeCompile = (s) => { s.vertexShader = s.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>\n transformed += normalize( normal ) * ${width.toFixed(4)};`)
    .replace("#include <project_vertex>", "#include <project_vertex>\n gl_Position.z += 0.0006 * gl_Position.w;"); }; // a little behind, or fingers that touch are full of specks
  ink.customProgramCacheKey = () => `ink ${width}`; // or every width is drawn as the first one
  const meshes = [];
  root.traverse((o) => { if (o.isMesh && !o.userData.plain) meshes.push(o); });
  for (const m of meshes) m.add(Object.assign(new T.Mesh(m.geometry, ink), { frustumCulled: false, userData: { plain: true } }));
}

function animeHead(look) {
  const T = THREE, { outline, traits, stand, fringe, parting } = look.head;
  const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z);
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v)), mix = (a, b, k) => a + (b - a) * k;
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const from = (list, t) => { const x = clamp(t, 0, 1) * (list.length - 1), i = Math.min(Math.floor(x), list.length - 2); return mix(list[i], list[i + 1], x - i); };
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647, about = (a) => (random() - 0.5) * a;
  const shade = (hex, by) => { const c = new T.Color(hex), h = {}; c.getHSL(h); return `#${c.setHSL(h.h, h.s, clamp(h.l * by, 0, 1)).getHexString()}`; };
  /** A size, pushed by how unusual the person's is. */
  const push = (size, trait, by) => size * (1 + by * clamp(traits[trait], -3, 3));
  const group = new T.Group(), M = V(0, 3, 0.5), SKIN = shade(look.skin, 1.1);

  // --- the head: the person's own outline, rounder and with a shorter chin
  const UP = outline.length, ROUND = outline[0].length;
  function skull(d) {
    const a = ((Math.atan2(d.x, d.z) / Math.PI + 1) / 2) * ROUND, e = (Math.asin(clamp(d.y, -1, 1)) / Math.PI + 0.5) * (UP - 1);
    const i = Math.floor(a), j = Math.min(Math.floor(e), UP - 2), r = (x, y) => (outline[y][(x + ROUND) % ROUND] + outline[y][(2 * ROUND - x) % ROUND]) / 2; // both halves alike
    const own = mix(mix(mix(r(i, j), r(i + 1, j), a - i), mix(r(i, j + 1), r(i + 1, j + 1), a - i), e - j), 9.6, 0.35);
    const n = clamp(2.1 + 0.45 * traits.jaw, 1.9, 3), box = (v, size) => Math.abs(v / size) ** n; // the jaw: squarer the broader it is
    return mix(own, (box(d.x, 7.4) + box(d.y, push(10.6, "face", 0.02)) + box(d.z, d.z > 0 ? 9.6 : 8)) ** (-1 / n), smooth(0.15, -0.35, d.y));
  }
  function surface(d, off = 0) {
    const p = M.clone().addScaledVector(d, skull(d) + off);
    p.x *= 1.04 * mix(1, 0.76, smooth(-3, -8, p.y));
    return p;
  }
  const PAPER = 20, MIDDLE = 1; // what the painted face covers, in centimetres
  const g = new T.SphereGeometry(1, 96, 72);
  for (let i = 0; i < g.attributes.position.count; i++) {
    const d = V().fromBufferAttribute(g.attributes.position, i), p = surface(d);
    p.z += Math.max(0, d.z) * 0.4 * push(1, "noseOut", 0.12) * Math.exp(-(((p.x / 0.7) ** 2) + ((p.y + 0.7) / 0.8) ** 2));
    g.attributes.position.setXYZ(i, ...p);
    g.attributes.uv.setXY(i, 0.5 + (d.z > 0 ? p.x / PAPER : Math.sign(d.x) / 2), (p.y - MIDDLE) / PAPER + 0.5); // the back takes the paper's empty edge
  }
  g.computeVertexNormals();
  const PX = 1024, paper = Object.assign(document.createElement("canvas"), { width: PX, height: PX }), pen = paper.getContext("2d"), picture = new T.CanvasTexture(paper);
  picture.colorSpace = T.SRGBColorSpace;
  picture.anisotropy = 8;
  const solid = (geometry, material) => { const m = new T.Mesh(geometry, material); m.castShadow = m.receiveShadow = true; group.add(m); return m; };
  solid(g, toon("#ffffff", { map: picture }));

  const earSize = push(1.08, "ears", 0.14), EAR = `#${new T.Color(SKIN).lerp(new T.Color("#e8604c"), 0.22).getHexString()}`;
  const LONG = look.hair.top !== "none" && look.hair.length > 0.12; // hair that hangs over the ears
  if (!LONG) for (const s of [-1, 1]) {
    const ear = new T.SphereGeometry(1, 28, 20), e = ear.attributes.position;
    for (let i = 0; i < e.count; i++) e.setXYZ(i, e.getX(i) * 0.75, e.getY(i) * 2.1 * earSize, e.getZ(i) * 1.35 * earSize);
    ear.computeVertexNormals();
    const at = surface(V(s, -0.2, -0.05).normalize()), m = solid(ear, toon(EAR));
    m.position.set(at.x + s * 0.75 * earSize, 0.6, at.z);
    m.rotation.set(0, s * -0.85 * earSize, s * -0.2);
    const fold = solid(new T.SphereGeometry(1, 20, 14), toon(shade(EAR, 0.86)));
    fold.scale.set(0.3, 1.35 * earSize, 0.8 * earSize);
    fold.position.copy(m.position).add(V(s * 0.42, 0.1, 0.55));
    fold.rotation.copy(m.rotation);
    fold.userData.plain = true;
  }

  // --- the face, painted
  const EYE = { x: push(3.7, "eyeGap", 0.045), y: 0.5, w: push(2.3, "eyeWidth", 0.03), h: push(1.8, "eyeHeight", 0.12) };
  const LINE = "#2b1a1a", IRIS = look.eyes.color;
  const path = (...points) => { pen.beginPath(); points.forEach((p, i) => (i === 0 ? pen.moveTo(...p) : p.length === 2 ? pen.lineTo(...p) : p.length === 4 ? pen.quadraticCurveTo(...p) : pen.bezierCurveTo(...p))); };
  const stroke = (width, color) => { pen.lineWidth = width; pen.strokeStyle = color; pen.stroke(); };
  const fill = (color) => { pen.fillStyle = color; pen.fill(); };
  function drawEye(s, { blink, gaze, smile }) {
    const { w } = EYE, h = EYE.h * (1 - blink), low = -EYE.h * 0.7 * mix(1, 0.5, smile) * (1 - blink), tilt = 0.06 * traits.eyeTilt;
    pen.save();
    pen.translate(s * EYE.x, EYE.y);
    pen.scale(s, 1); // x now runs outwards
    pen.rotate(tilt);
    if (blink > 0.75) { path([-w, 0.1], [0, -0.9, w, 0.05]); stroke(0.34, LINE); pen.restore(); return; }
    const top = [[-w, -0.25], [-w * 0.65, h * 1.05, w * 0.45, h * 1.1, w, -0.1]], bottom = [w * 0.8, low * 1.05, -w * 0.55, low * 1.15, -w, -0.25];
    path(...top, bottom); fill("#fffdfa");
    pen.save();
    pen.clip();
    const x = gaze[0] * 0.55 * s - 0.08, y = gaze[1] * 0.4 + 0.12, rx = 1.28, ry = 1.55;
    const deep = pen.createLinearGradient(0, y + ry, 0, y - ry);
    deep.addColorStop(0, shade(IRIS, 0.35)); deep.addColorStop(0.5, shade(IRIS, 0.8)); deep.addColorStop(1, shade(IRIS, 2.1));
    pen.beginPath(); pen.ellipse(x, y, rx, ry, 0, 0, 7); fill(deep); stroke(0.1, shade(IRIS, 0.3));
    pen.beginPath(); pen.ellipse(x, y + 0.1, 0.5, 0.68, 0, 0, 7); fill("#140b0b");
    path(...top, [w, h * 0.55], [0, h * 0.75, -w, h * 0.1]); pen.closePath(); fill("rgba(60,30,40,.28)"); // the lid's shadow
    pen.beginPath(); pen.ellipse(x - 0.42 * s, y + 0.55, 0.36, 0.42, 0, 0, 7); fill("#fff");
    pen.beginPath(); pen.ellipse(x + 0.42 * s, y - 0.62, 0.17, 0.2, 0, 0, 7); fill("rgba(255,255,255,.9)");
    pen.restore();
    path(...top, [w + 0.38, -0.12], [w * 0.55, h * 1.42, -w * 0.6, h * 1.12, -w - 0.08, -0.32]); pen.closePath(); fill(LINE); // lashes, thickest outside
    path([w * 0.85, -0.25], [w * 0.55, low * 0.98, 0, low * 0.98]); stroke(0.09, "#7d4a42");
    path([-w * 0.75, h * 0.95], [0, h * 1.5, w * 0.85, h * 0.85]); stroke(0.08, "#b3765f");
    pen.restore();
  }
  function drawBrow(s, lift) {
    const thick = 0.4 * look.brows.thick, w = 2.15 * look.brows.length, slope = 0.02 + 0.075 * traits.browTilt, y = push(3.05, "browHeight", 0.03) + lift * 0.45;
    pen.save();
    pen.translate(s * (EYE.x - 0.05), y);
    pen.scale(s, 1);
    path([-w, -thick * 0.9 - slope * w * 0.4], [-w * 0.95, thick * 1.1, -w * 0.5, thick * 1.1 - slope * w * 0.3], [w * 0.45, thick * 1.05, w, slope * w * 1.2], [w * 0.35, -thick * 0.25, -w * 0.4, -thick * 0.9], [-w * 0.8, -thick * 1.1, -w, -thick * 0.9 - slope * w * 0.4]);
    pen.closePath(); fill(look.brows.color);
    pen.restore();
  }
  function drawBeard() {
    const { style, color } = look.beard;
    if (style === "none") return;
    path([-9.5, 0.2], [-7.6, -0.6], [-6.4, -2.6, -4.6, -3.1, -3.3, -2.5], [-1.6, -1.7, 0, -2.3], [1.6, -1.7, 3.3, -2.5], [4.6, -3.1, 6.4, -2.6, 7.6, -0.6], [9.5, 0.2], [9.5, -9], [-9.5, -9]);
    pen.closePath();
    pen.globalAlpha = style === "full" ? 1 : 0.25;
    fill(color);
    pen.globalAlpha = 1;
  }
  function drawMouth({ open, round, teeth }) {
    const w = push(2.4, "mouthWidth", 0.06) * mix(0.72, 1, teeth) * (1 - 0.35 * round * open), show = Math.max(open, teeth * 0.56), y = -3.5;
    pen.save();
    pen.translate(0, y);
    if (show < 0.06) { path([-w * 0.8, 0.12], [0, -0.35, w * 0.8, 0.12]); stroke(0.17, LINE); pen.restore(); return; }
    const deep = 0.25 + 1.75 * show, lips = () => { path([-w, 0.32], [0, -0.12, w, 0.32], [w * 0.8, -deep * 0.85, w * 0.3, -deep, 0, -deep], [-w * 0.3, -deep, -w * 0.8, -deep * 0.85, -w, 0.32]); pen.closePath(); };
    lips(); fill("#7a2630");
    pen.save(); pen.clip();
    pen.beginPath(); pen.ellipse(0, -deep, w * 0.55, deep * 0.42, 0, 0, 7); fill("#e8837f");
    path([-w, 0.4], [w, 0.4], [w, -0.12], [0, -0.42 - 0.95 * teeth * (1 - open), -w, -0.12]); pen.closePath(); fill("#fffdf8"); // the upper teeth
    pen.restore();
    lips(); stroke(0.14, LINE);
    path([-w * 0.3, -deep - 0.42], [0, -deep - 0.56, w * 0.3, -deep - 0.42]); stroke(0.1, shade(look.skin, 0.7)); // under the lower lip
    for (const s of [-1, 1]) { path([s * (w - 0.02), 0.52], [s * (w + 0.22), 0.36, s * (w + 0.12), 0.1]); stroke(0.13, LINE); }
    pen.restore();
  }
  function pose({ open = 0, round = 0, teeth = 1, blink = 0, lift = 0, gaze = [0, 0] } = {}) {
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.fillStyle = SKIN;
    pen.fillRect(0, 0, PX, PX);
    pen.setTransform(PX / PAPER, 0, 0, -PX / PAPER, PX / 2, PX * (0.5 + MIDDLE / PAPER));
    pen.lineCap = pen.lineJoin = "round";
    for (const s of [-1, 1]) {
      const c = pen.createRadialGradient(s * 5, -1.9, 0, s * 5, -1.9, 1.9);
      c.addColorStop(0, "rgba(240,110,95,.42)"); c.addColorStop(1, "rgba(240,110,95,0)");
      pen.fillStyle = c; pen.fillRect(s * 5 - 2, -4, 4, 4);
      drawEye(s, { blink, gaze, smile: teeth });
      drawBrow(s, lift);
    }
    const nose = push(0.72, "noseWidth", 0.1);
    path([-nose, -1.05], [-nose * 0.9, -1.45, -nose * 0.45, -1.35], [0, -1.75, nose * 0.45, -1.35], [nose * 0.9, -1.45, nose, -1.05]); stroke(0.12, shade(look.skin, 0.66));
    pen.beginPath(); pen.ellipse(-0.15, -0.45, 0.3, 0.2, 0, 0, 7); fill("rgba(255,255,255,.35)");
    drawBeard();
    drawMouth({ open, round, teeth });
    picture.needsUpdate = true;
  }

  // --- hair: a cap on the skull, and locks that lie on it and end in a point
  /** The place on the front of the head at that x and y. */
  function front(x, y) {
    const p = V(x, y, 9);
    for (let i = 0; i < 60; i++) { const q = surface(p.clone().sub(M).normalize()); p.x += x - q.x; p.y += y - q.y; }
    return p;
  }
  /** The place that many degrees round from the front, at that height. */
  function around(deg, y) {
    const a = (deg * Math.PI) / 180, d = V(Math.sin(a), (y - 3) / 9, Math.cos(a));
    let p = V();
    for (let i = 0; i < 6; i++) { p = surface(d.clone().normalize()); d.y += (y - p.y) / 9; }
    return p;
  }
  function growHair() {
    const { top, volume, sides, length, color } = look.hair, points = [], triangles = [];
    const degrees = (p) => (Math.abs(Math.atan2(p.x, p.z)) * 180) / Math.PI; // 0 in front, 90 at the ear
    const lift = (d) => 1.15 * from(stand, Math.atan2(Math.max(d.y, 0), d.x) / Math.PI) * mix(sides, volume, smooth(0.2, 0.8, d.y));
    const hairline = (a) => (a < 72 ? mix(9.2, 2.6, smooth(45, 72, a)) : mix(2.6, -1.5, smooth(100, 120, a)));
    const low = mix(-1, -14, length); // how far down long hair hangs

    /** One solid lock from a to b over the skull; where it hangs it goes on straight down. */
    function lock(a, b, { wide = 1.7, off = 0.5, bow = 0, kick = 0, hangs = false }) {
      const STEPS = 14, RIM = 8, start = a.clone().sub(M).normalize(), end = b.clone().sub(M).normalize(), angle = start.angleTo(end), over = V().crossVectors(start, end).normalize();
      const line = Array.from({ length: STEPS + 1 }, (_, i) => {
        const t = i / STEPS, d = start.clone().applyAxisAngle(over, angle * t).addScaledVector(over, bow * Math.sin(Math.PI * t)).normalize();
        return surface(d, lift(d) * mix(0.75, 1, Math.sin(Math.PI * t)) + off * (1 - 0.6 * t) + kick * t * t);
      });
      if (hangs) for (let i = 1, p = line.at(-1), falls = p.y - low + about(2); i <= 6; i++) line.push(p.clone().add(V(p.x * 0.05 * Math.sin((i / 6) * Math.PI), (-falls * i) / 6, 0)));
      const first = points.length / 3, last = line.length - 1;
      line.forEach((p, i) => {
        const t = i / last, way = line[Math.min(i + 1, last)].clone().sub(line[Math.max(i - 1, 0)]).normalize(), out = p.clone().sub(M).normalize(), side = V().crossVectors(way, out).normalize(), up = V().crossVectors(side, way);
        const w = wide * Math.min(1, 0.45 + t * 2.2) * (1 - t ** (hangs ? 5 : 2.3)) + 0.015;
        for (let k = 0; k < RIM; k++) { const r = (k / RIM) * 2 * Math.PI; points.push(...p.clone().addScaledVector(side, Math.cos(r) * w).addScaledVector(up, Math.sin(r) * w * 0.42)); }
        if (i) for (let k = 0; k < RIM; k++) { const q = first + (i - 1) * RIM + k, n = first + (i - 1) * RIM + ((k + 1) % RIM); triangles.push(q, q + RIM, n, n, q + RIM, n + RIM); }
      });
    }
    function curl(at, r) {
      const g = new T.SphereGeometry(r, 14, 10), first = points.length / 3, p = g.attributes.position;
      for (let i = 0; i < p.count; i++) points.push(p.getX(i) + at.x, p.getY(i) + at.y, p.getZ(i) + at.z);
      triangles.push(...Array.from(g.index.array, (i) => i + first));
    }

    const cap = new T.SphereGeometry(1, 220, 140);
    for (let i = 0; i < cap.attributes.position.count; i++) {
      const d = V().fromBufferAttribute(cap.attributes.position, i), p = surface(d), k = smooth(-0.4, 0.5, p.y - hairline(degrees(d)));
      cap.attributes.position.setXYZ(i, ...surface(d, mix(-0.6, lift(d) * 0.8, k)));
    }
    cap.computeVertexNormals();

    if (top === "curls") {
      for (let i = 0; i < 420; i++) { // evenly over the head: every point a golden angle on from the last
        const y = 1 - (2 * (i + 0.5)) / 420, a = i * 2.39996, r = Math.sqrt(1 - y * y), d = V(Math.sin(a) * r, y, Math.cos(a) * r), p = surface(d);
        if (p.y > hairline(degrees(d)) - 0.3) curl(surface(d, lift(d) + about(0.6)), 1.05 + about(0.4));
      }
    }
    const straight = top !== "curls", split = parting * 1.1 + look.hair.part * 7;
    for (let deg = 80; deg <= 180; deg += 14) for (const s of deg > 175 ? [1] : [-1, 1]) {
      const y = deg < 92 ? 3.2 : mix(3.5, -1.8, smooth(92, 125, deg)) + about(1);
      if (straight || LONG) lock(V(s * 1.2, 14, -1.5), around(s * (deg + about(4)), LONG ? 0 : y), { wide: LONG ? 2.4 : 1.9, off: LONG ? 0.9 : 0.15, hangs: LONG });
      if (straight) lock(V(s * 0.8, 14, -1), around(s * (deg + 7), 5 + about(1.5)), { wide: 1.7, off: 0.5 });
    }
    if (straight) {
      for (const s of [-1, 1]) for (const [deg, y] of [[33, 7.2], [41, 6.4], [49, 5.8], [55, 4.9], [62, 4.2], [69, 3.2], [77, 2.4], [86, 2.6]]) {
        if (top !== "swept") lock(V(split + s * 1.5, 13.6, 1), around(s * deg, y + about(0.8)), { wide: 2.1, off: 0.35 });
        else if (deg > 45) lock(around(s * (deg - 6), y + 3), around(s * (deg + 38), y + 2 + about(1)), { wide: 1.9, off: 0.3 }); // combed back
      }
      for (const s of [-1, 1]) lock(V(s * 1.5, 14, 0), around(s * 70, 1.8), { wide: 1.5, off: 0.1 }); // the sideburns
      for (const x of [-6, -4.7, -3.3, -1.9, 0.6, 2.1, 3.5, 4.8, 6, -0.7]) {
        const s = x < split ? -1 : 1, height = from(fringe, (x + 7) / 14), end = mix(height, 4.5, 0.45) - 0.7 + about(1.6);
        if (top === "swept") lock(front(x * 0.85, 9.3 - Math.abs(x) * 0.25), M.clone().add(V(x * 0.75 + look.hair.part * 9, 9, -6)), { wide: 1.9, off: 0.6 + random() * 0.6, bow: about(0.2) });
        else if (top === "fringe") lock(V(x * 0.4, 13.6, 2), front(x, end), { wide: 1.8, off: 0.7 + random() * 0.6 });
        else if (height < 11.5) // else the forehead shows here
          lock(around(s * 3.6, 12).lerp(V(split + s * 0.4, 13, 3.5), 0.6), front(x + s * 0.35, end), { wide: 1.6 + random() * 0.6, off: 0.6 + random() * 0.9, bow: s * -0.2 });
      }
      for (let i = 0; i < 9; i++) { const a = (i / 9) * 2 * Math.PI + 0.3; lock(V(split * 0.5, 14, -0.5), M.clone().add(V(Math.sin(a) * 6.5, 7.5, Math.cos(a) * 5.5 - 0.5)), { wide: 1.4, off: 0.7, kick: 0.9 + random() * 0.8, bow: about(0.4) }); } // tousled on top
    }
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.BufferAttribute(new Float32Array(points), 3));
    g.setIndex(triangles);
    g.computeVertexNormals();
    const material = toon(color, { side: T.DoubleSide }, 0.7);
    solid(cap, material);
    solid(g, material);
  }
  if (look.hair.top !== "none") growHair();

  if (look.glasses.shape !== "none") {
    const frame = toon(look.glasses.color), square = look.glasses.shape === "square" ? 0.5 : 1, bent = (v) => Math.sign(v) * Math.abs(v) ** square;
    const wire = (points, closed) => { solid(new T.TubeGeometry(new T.CatmullRomCurve3(points, closed), closed ? 72 : 24, 0.2, 8, closed), frame).userData.plain = true; };
    const w = EYE.w + 0.55, z = front(EYE.x, EYE.y).z + 0.9, y = EYE.y + 0.1;
    for (const s of [-1, 1]) {
      wire(Array.from({ length: 32 }, (_, i) => { const a = (i / 32) * 2 * Math.PI, x = bent(Math.cos(a)) * w; return V(s * (EYE.x + x), y + bent(Math.sin(a)) * w * 0.86, z - 0.13 * Math.max(0, x + 0.6) ** 2); }), true);
      wire([V(s * (EYE.x + w), y + 0.4, z - 1.3), V(s * 8.1, y + 0.6, 4), V(s * 8.4, y + 0.4, 0)], false);
    }
    wire([V(EYE.x - w, y + 0.3, z), V(0, y + 0.6, z + 0.4), V(w - EYE.x, y + 0.3, z)], false);
  }

  inked(group, 0.13);
  pose();
  return { group, pose };
}
