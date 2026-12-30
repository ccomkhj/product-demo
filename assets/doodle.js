/*
 * The doodle: the 2D presenter of a stage page, a person drawn with a pen who talks, looks at the viewer and points at
 * what the voice names. It draws a look (scripts/doodle.py): a face measured in a photo as points and lines
 * (doodle_fit.py), and the hair, beard, glasses and clothes that were chosen. scripts/stage_page.py puts it and its
 * look (#doodle) on every flat page once the user has made one.
 *
 * What it listens to, and how it finds what the voice names, is in presenter.js, which comes before it.
 * It is drawn 15 times a second, by hand as it were: every line wobbles in its own way, always the same one, and is
 * drawn anew now and then. No clock or chance is in it but the page's, so a film can be made in pieces.
 *
 *   __doodle.portrait(look)    a square picture of any look, as a data URL: how setup shows what there is to choose
 */
(() => {
  const TAU = 2 * Math.PI, DEG = Math.PI / 180;
  const clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
  const mix = (a, b, k) => a + (b - a) * k;
  const smooth = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
  const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const mean = (points) => points[0].map((_, k) => points.reduce((sum, p) => sum + p[k], 0) / points.length);

  // --- colours
  const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const blend = (a, b, k) => `#${rgb(a).map((v, i) => Math.round(clamp(mix(v, rgb(b)[i], k), 0, 255)).toString(16).padStart(2, "0")).join("")}`;
  const light = (hex) => { const [r, g, b] = rgb(hex); return 0.3 * r + 0.59 * g + 0.11 * b; };
  const INK = "#20212b", PAPER = "#f7f2e9", WHITE = "#fffdf8";

  /** What was chosen, and the shades of it that the drawing needs. */
  function colours({ skin, hair, beard, glasses, top }) {
    const deep = clamp((225 - light(skin)) / 130); // how dark the skin is, from a tint of the paper to its own colour
    const dark = light(top.color) < 120, lined = far(rgb(top.color), rgb(top.inner)) > 28;
    const strands = (c) => (light(c) > 85
      ? { base: c, high: blend(c, "#ebe9e4", 0.6), low: blend(c, "#0d0a0a", 0.45) }
      : { base: c, high: blend(c, "#c79f80", 0.38), low: blend(c, "#0d0a0a", 0.5) });
    return {
      skin,
      shade: deep > 0.1 ? blend(skin, "#5a2410", 0.16 + 0.1 * deep) : "#f5c7a8",
      crease: deep > 0.1 ? blend(skin, "#3a1408", 0.3 + 0.15 * deep) : "#dfaf94",
      blush: deep > 0.35 ? "#e0563c66" : "#ff7a5970",
      hair: strands(hair.color), beard: strands(beard.color), glasses: glasses.color,
      top: top.color, inner: top.inner,
      trim: top.kind === "hoodie" && lined ? top.inner : dark ? blend(top.color, "#b9c2d6", 0.36) : blend(top.color, "#3a3f55", 0.16),
      seam: dark ? blend(top.color, "#d9deea", 0.5) : blend(top.color, "#20212b", 0.45),
    };
  }

  // --- lines: lists of points [x, y] or [x, y, z]
  const shapes = new Map();
  /** The points along an SVG path of absolute M, L, C and Z. */
  function shape(d, step = 6) {
    if (shapes.has(d)) return shapes.get(d);
    const out = [];
    let at = [0, 0], first = at;
    for (const [, kind, rest] of d.matchAll(/([MLCZ])([^MLCZ]*)/g)) {
      const n = (rest.match(/-?[\d.]+(?:e-?\d+)?/g) ?? []).map(Number);
      if (kind === "M") { out.push(at = first = n); continue; }
      const size = kind === "C" ? 6 : 2;
      for (let i = 0; i < Math.max(1, n.length); i += size) {
        const end = kind === "Z" ? first : n.slice(i + size - 2, i + size), from = at;
        const [a, b] = kind === "C" ? [n.slice(i, i + 2), n.slice(i + 2, i + 4)] : [1 / 3, 2 / 3].map((k) => [mix(from[0], end[0], k), mix(from[1], end[1], k)]);
        const count = Math.max(2, Math.ceil((far(from, a) + far(a, b) + far(b, end)) / step));
        for (let j = 1; j <= count; j++) {
          const t = j / count, u = 1 - t;
          out.push([0, 1].map((k) => u ** 3 * from[k] + 3 * u * u * t * a[k] + 3 * u * t * t * b[k] + t ** 3 * end[k]));
        }
        at = end;
      }
    }
    if (shapes.size > 400) shapes.clear(); // a talking mouth never has quite the same one
    shapes.set(d, out);
    return out;
  }
  const line = (a, b, bow = 0) => {
    const long = far(a, b) || 1, n = Math.max(3, Math.ceil(long / 7));
    return Array.from({ length: n + 1 }, (_, i) => {
      const t = i / n, out = bow * 4 * t * (1 - t);
      return [mix(a[0], b[0], t) - ((b[1] - a[1]) / long) * out, mix(a[1], b[1], t) + ((b[0] - a[0]) / long) * out];
    });
  };
  const oval = (x, y, rx, ry) => {
    const n = Math.max(10, Math.ceil((rx + ry) * 0.57));
    return Array.from({ length: n + 1 }, (_, i) => { const a = -2 + (i / n) * 1.06 * TAU, g = 1 + 0.05 * (i / n - 0.5); return [x + rx * g * Math.cos(a), y + ry * g * Math.sin(a)]; });
  };
  /** A round curve through a few points. */
  function curve(p, step = 6) {
    const out = [];
    for (let i = 0; i < p.length - 1; i++) {
      const a = p[Math.max(0, i - 1)], b = p[i], c = p[i + 1], d = p[Math.min(p.length - 1, i + 2)], n = Math.max(1, Math.ceil(far(b, c) / step));
      for (let j = 0; j < n; j++) {
        const t = j / n;
        out.push(b.map((v, k) => 0.5 * (2 * v + (c[k] - a[k]) * t + (2 * a[k] - 5 * v + 4 * c[k] - d[k]) * t * t + (3 * v - a[k] - 3 * c[k] + d[k]) * t ** 3)));
      }
    }
    return [...out, p.at(-1)];
  }
  function even(p, rounds) {
    for (let r = 0; r < rounds; r++) p = p.map((a, i) => (i && i < p.length - 1 ? a.map((v, k) => (p[i - 1][k] + 2 * v + p[i + 1][k]) / 4) : a));
    return p;
  }
  /** The part of an outline above a height, closed along it. */
  const above = (p, y) => p.flatMap((q, i) => {
    const n = p[(i + 1) % p.length], a = q[1] <= y, b = n[1] <= y, t = (y - q[1]) / (n[1] - q[1] || 1), cut = q.map((v, k) => mix(v, n[k], t));
    return a && b ? [n] : a ? [cut] : b ? [cut, n] : [];
  });
  function lengths(p) {
    const out = [0];
    for (let i = 1; i < p.length; i++) out.push(out[i - 1] + far(p[i], p[i - 1]));
    return out;
  }
  const area = (p) => { const path = new Path2D(); p.forEach((q, i) => (i ? path.lineTo(q[0], q[1]) : path.moveTo(q[0], q[1]))); path.closePath(); return path; };

  // --- the pen
  const seeds = new Map();
  const seed = (id) => {
    if (!seeds.has(id)) { let h = 2166136261; for (const c of id) h = Math.imul(h ^ c.charCodeAt(0), 16777619); seeds.set(id, ((h >>> 0) % 9973) / 7); }
    return seeds.get(id);
  };
  /** From -1 to 1, changing gently along x and altogether with the seed. */
  function noise(x, from) {
    const i = Math.floor(x), salt = Math.imul(Math.round(from * 97), 0x9e3779b1);
    const at = (n) => { let h = Math.imul(n ^ salt, 0x85ebca6b); h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35); return ((h ^ (h >>> 16)) >>> 0) / 2 ** 31 - 1; };
    return 0.8 * mix(at(i), at(i + 1), smooth(x - i));
  }

  class Pen {
    constructor(ctx) { Object.assign(this, { ctx, boil: 0, waves: new Map(), fills: new Map() }); }

    /** A hand never draws quite the line it means. Most of the error stays; a little changes with `boil`. */
    wobble(p, id, much = 1) {
      const from = seed(id), along = lengths(p), long = along.at(-1) || 1, now = from * 3 + this.boil * 1.7;
      if (!this.waves.has(id)) this.waves.set(id, long / 95);
      const waves = this.waves.get(id);
      return p.map((q, i) => { const u = (along[i] / long) * waves; return [0, 40].map((k, j) => q[j] + much * (1.9 * noise(u, from + k) + 0.75 * noise(u * 1.3, now + k))); });
    }

    fill(p, color, alpha = 1) {
      this.ctx.globalAlpha = alpha;
      this.ctx.fillStyle = color;
      this.ctx.fill(area(p));
      this.ctx.globalAlpha = 1;
    }

    /** Colour laid under a line, with an edge that wobbles too. */
    paint(p, id, color, alpha = 1) { if (p.length > 2) this.fill(this.wobble(p, `${id}#`, 1.3), color, alpha); }

    /** A stroke that swells and tapers. `again` is a second, lighter pass that misses the first. */
    ink(p, id, { w = 9, color = INK, much = 1, taper = [22, 30], press = (u) => 0.46 + 0.2 * Math.sin(u * Math.PI), live = 0.3, again = 0, alpha = 1 } = {}) {
      if (p.length < 2 || alpha <= 0) return;
      const q = this.wobble(p, id, much), along = lengths(q), long = along.at(-1), from = seed(id);
      if (long < 1) return;
      const short = Math.min(1, (long * (long < 45 ? 0.3 : 0.55)) / (taper[0] + taper[1] + 1));
      const left = [], right = [];
      let turn = [1, 0];
      q.forEach((a, i) => {
        const before = q[Math.max(0, i - 1)], after = q[Math.min(q.length - 1, i + 1)], d = far(before, after);
        if (d > 0.01) turn = [(after[0] - before[0]) / d, (after[1] - before[1]) / d];
        const force = clamp(press(along[i] / long) + live * noise(along[i] / 85, from + 9), 0.08, 1);
        const into = clamp(along[i] / (taper[0] * short || 1)), outOf = clamp((long - along[i]) / (taper[1] * short || 1));
        const r = Math.max(0.3, w * 0.86 * (0.09 + 0.82 * force) * Math.min(Math.sqrt(into) * 0.85 + 0.15 * into, Math.sqrt(outOf)));
        left.push([a[0] - turn[1] * r, a[1] + turn[0] * r]);
        right.push([a[0] + turn[1] * r, a[1] - turn[0] * r]);
      });
      this.fill([...left, ...right.reverse()], color, alpha);
      if (again) { const k = Math.floor(p.length * 0.12); this.ink(p.slice(k, p.length - k * 2), `${id}~`, { w: w * 0.5, color, much: much * again, taper: [50, 70], live: 0.35 }); }
    }

    /** Colouring in with a broad felt tip: separate passes, ragged ends, slivers of paper between them. `place` puts
     *  the shape on the page; `fixed` says that it never changes before that. */
    hatch(p, id, color, { angle, gap, w = 1.12, ragged = 9, place = (q) => q, alpha = 1, fixed = false }) {
      const passes = this.fills.get(id) ?? rows(p, gap, angle), from = seed(id);
      if (fixed) this.fills.set(id, passes);
      passes.forEach((ends, i) => {
        const [a, b] = i % 2 ? [ends[1], ends[0]] : ends, long = far(a, b);
        if (long < gap * 0.8) return; // in a corner a dab this broad would stick out
        if (!fixed) this.waves.set(id + i, 1); // which passes a moving sleeve has first differs from browser to browser
        const [e0, e1] = [0, 7].map((k) => (ragged * noise(i * 2.3, from + k)) / long), at = (k) => [mix(a[0], b[0], k), mix(a[1], b[1], k)];
        this.ink(line(at(e0), at(1 - e1), 3 * noise(i, from + 3)).map(place), id + i, { w: (gap * w) / 0.86, color, much: 0.9, taper: [4, 9], live: 0.22, press: () => 0.74, alpha });
      });
    }
  }
  /** Parallel lines across a shape. */
  function rows(p, gap, angle) {
    const c = Math.cos(angle * DEG), s = Math.sin(angle * DEG), q = p.map(([x, y]) => [x * c - y * s, x * s + y * c]), out = [];
    const ys = q.map(([, y]) => y), back = (x, y) => [x * c + y * s, y * c - x * s];
    for (let y = Math.min(...ys) + gap / 2; y < Math.max(...ys); y += gap) {
      const xs = q.flatMap((a, i) => { const b = q[(i + 1) % q.length]; return a[1] <= y !== b[1] <= y ? [mix(a[0], b[0], (y - a[1]) / (b[1] - a[1]))] : []; }).sort((a, b) => a - b);
      for (let i = 0; i + 1 < xs.length; i += 2) out.push([back(xs[i], y), back(xs[i + 1], y)]);
    }
    return out;
  }

  // --- the head, whose chin is at y = 178; sides are -1, the left one as you look at it, and 1
  function headOf(look, ink) {
    const { face } = look, jaw = even(curve(face.jaw), 6), side = (i) => (i ? 1 : -1);
    const eyes = face.eyes.map(({ up, low }) => {
      const middle = mean([...up, ...low]), big = (p) => curve(p.map((q) => [middle[0] + (q[0] - middle[0]) * 1.24, middle[1] + (q[1] - middle[1]) * 1.5, q[2]]), 5);
      return { middle, up: big(up), low: big(low), w: Math.abs(up[0][0] - up.at(-1)[0]) * 1.24 };
    });
    const brows = face.brows.map((b) => ({ line: curve(b.line), w: clamp(b.thick * 0.95, 9, 19) }));
    const tip = face.nose.base[3], nose = face.nose.base.map((q) => [tip[0] + (q[0] - tip[0]) * 0.86, q[1], q[2]]), bridge = face.nose.bridge;
    const [corner, , other] = face.mouth, lips = { x: (corner[0] + other[0]) / 2, y: (corner[1] + other[1]) / 2, z: face.mouth[1][2], w: clamp((other[0] - corner[0]) / 98, 0.84, 1.12) };
    const hair = face.hair && combed(face.hair), long = hair && Math.max(...hair.outer.map((q) => q[1])) > 30; // long hair falls behind face and shoulders
    const SHOULDER = 165; // there the hair in front of the clothes ends
    const style = look.beard.style, whiskers = { lip: style !== "none", chin: style === "goatee" || style === "full", jaw: style === "full" };
    const rims = look.glasses.shape === "none" ? null : rimsOf(look.glasses.shape);
    const rimW = look.glasses.shape === "own" ? clamp(face.glasses.thick * 1.15, 6, 14) : 9;
    const ears = face.ears.map((e, i) => {
      if (!e) return null;
      const s = side(i), { x: b, top, foot, out: w } = e, h = foot - top;
      return {
        x: s * (b + w * 0.6), y: top,
        edge: `M ${s * (b - 4)} ${top + 6} C ${s * (b + w * 0.5)} ${top - 12} ${s * (b + w * 1.12)} ${top + 2} ${s * (b + w)} ${top + h * 0.38} C ${s * (b + w * 0.92)} ${top + h * 0.72} ${s * (b + w * 0.62)} ${foot + 8} ${s * (b - 8)} ${foot - 2}`,
        inside: `M ${s * (b + w * 0.72)} ${top + h * 0.2} C ${s * (b + w * 0.3)} ${top + h * 0.1} ${s * (b + w * 0.25)} ${top + h * 0.4} ${s * (b + w * 0.42)} ${top + h * 0.62}`,
      };
    });

    /** Hair as lines on the skull: strands, and tips that hang over the forehead the way the hair really falls. */
    function combed({ outer, inner, strokes }) {
      const lift = (p) => p.map((q) => [q[0], q[1], 118 * Math.sqrt(clamp(1 - (q[0] / 172) ** 2 - ((q[1] + 60) / 200) ** 2))]);
      const near = (q) => Math.min(...inner.map((a) => far(a, q))), tips = [];
      const strands = strokes.filter((s) => s.d.length > 2).map(({ d, light: shines }) => {
        const p = d.at(-1)[1] < d[0][1] ? d.slice().reverse() : d, end = p.at(-1), before = p.at(-3), l = far(end, before) || 1;
        const u = [(end[0] - before[0]) / l, (end[1] - before[1]) / l], gap = near(end), on = (k) => [end[0] + u[0] * k, end[1] + u[1] * k];
        if (gap < 24 && u[1] > 0.35 && Math.abs(end[0]) < 135) tips.push([p[p.length >> 1], end, on(gap + 7), on(gap + 17)]);
        return { p: lift(curve(p)), shines };
      });
      const middle = (inner[0][0] + inner.at(-1)[0]) / 2;
      let run = 0, turn = 0;
      inner.forEach((q, i) => {
        if (!i || Math.abs(q[0]) > 118) return;
        run += far(q, inner[i - 1]);
        if (run < 19) return;
        run = 0;
        turn++;
        let best = { gap: Infinity, u: [0, 1] };
        for (const s of strands) s.p.forEach((p, j) => { const gap = far(p, q); if (j > 1 && gap < best.gap) best = { gap, u: [p[0] - s.p[j - 2][0], p[1] - s.p[j - 2][1]] }; });
        const l = Math.hypot(...best.u) || 1, x = best.u[0] / l, y = best.u[1] / l + 0.75, m = Math.hypot(x, y), reach = [15, 27, 19, 23][turn % 4];
        const on = (k, aside = 0) => [q[0] + (x / m) * k + aside, q[1] + (y / m) * k];
        if (y / m >= 0.2) tips.push([on(-16), q, on(reach * 0.55), on(reach, q[0] < middle ? -3 : 3)]);
      });
      return { outer: lift(outer), inner: lift(inner), strands, tips: tips.map((t) => curve(lift(t))), top: Math.min(...inner.map((q) => q[1])) };
    }

    /** The frame from the photo, or one of two that suit any face: as far apart as the eyes are. */
    function rimsOf(kind) {
      return eyes.map(({ middle: [x, y, z] }, i) => {
        const s = side(i), half = Math.min(Math.abs(x) - 13, 58), flat = kind === "round" ? 0.96 : 0.76, corner = kind === "round" ? 1 : 0.42;
        const bent = (v) => Math.sign(v) * Math.abs(v) ** corner;
        const p = kind === "own" ? face.glasses.rims[i] : Array.from({ length: 48 }, (_, k) => {
          const a = (k / 48) * TAU, out = kind === "round" ? 0 : 3 * Math.cos(a);
          return [x + s * (half * bent(Math.cos(a)) + 2), y + 6 + half * flat * bent(Math.sin(a)) - out];
        });
        return p.map((q) => [q[0], q[1], z + 20 - 0.1 * Math.abs(q[0] - x)]);
      });
    }

    /** Drawn before the neck, so that long hair lies behind the shoulders. */
    function behind(pen, at, st) {
      if (!long) return;
      const tail = [hair.outer.at(-1), hair.outer[0]].filter((q) => q[1] > 120).map((q) => [q[0] * 0.82, q[1] + 90]);
      const p = [...hair.outer, ...tail].map((q) => at([q[0] * Math.cos(st.yaw * 0.27), q[1]]));
      pen.paint(p, "back", ink.hair.base);
      pen.ink(p, "back-edge", { w: 10, again: 1.6 });
      hair.strands.forEach(({ p: q, shines }, i) => strand(pen, q.map(at), `back${i}`, shines));
    }
    const strand = (pen, p, id, shines) => pen.ink(p, id, { w: shines ? 7 : 5, color: shines ? ink.hair.high : ink.hair.low, taper: [40, 50], much: 0.7 });

    function draw(pen, at, st) { // `at` places a point of the flat drawing on the page
      const { ctx } = pen, turn = st.yaw * 0.27, nod = Math.sin(st.pitch * 0.17), sin = Math.sin(turn), cos = Math.cos(turn), smile = st.smile;
      const put = ([x, y, z = 0]) => at([x * cos + z * sin, y + z * nod]), edge = ([x, y, z = 0]) => put([x, y, z * 0.45]);
      const [mouthW, open, curl, teeth, tongue] = st.mouth;
      const drop = open * 0.16, chin = jaw.map(([x, y, z]) => [x, y + drop * smooth((y - lips.y + 30) / 90), z]);

      ears.forEach((e, i) => {
        if (!e) return;
        const flat = (d) => shape(d).map((q) => put([...q, -20])), p = flat(e.edge);
        pen.paint(p, `ear${i}`, ink.skin);
        pen.ink(p, `ear-edge${i}`, { w: 8.5 });
        pen.ink(flat(e.inside), `ear-in${i}`, { w: 5, color: ink.crease });
      });

      // skin, with a shade that follows the jaw and so models this face
      const skull = even(curve([chin.at(-1), [118, -150, 0], [0, -190, 0], [-118, -150, 0], chin[0]]), 3), whole = [...chin, ...skull].map(edge);
      if (hair) {
        const brow = long ? above(hair.inner, -20).map((q) => [clamp(q[0], -120, 120), q[1], q[2]]) : hair.inner;
        for (const place of [edge, put]) pen.paint(brow.map(place), "forehead", ink.skin);
      }
      ctx.save();
      pen.paint(whole, "face", ink.skin);
      ctx.clip(area(whole));
      const cheek = face.jaw.slice(11).reverse();
      const shade = [...cheek.map((q) => [q[0] + 12, q[1] + 12]), ...cheek.slice().reverse().map((q, i, all) => { const u = i / (all.length - 1); return [q[0] - mix(10, 40, Math.sin(u * 2.6)), q[1] - mix(24, 0, u)]; })];
      pen.hatch(shade, "shade", ink.shade, { angle: -50, gap: 14, w: 1.02, ragged: 12, alpha: 0.8, place: edge, fixed: true });
      ctx.restore();
      eyes.forEach(({ middle: e }, i) => { // blushing: one zigzag on each cheek
        const z = Array.from({ length: 7 }, (_, j) => [e[0] + side(i) * 16 - 17 + j * 5.8, e[1] + 57 + (j % 2 ? -7 : 7) - smile * 5]);
        pen.ink(z.flatMap((q, j) => (j ? line(z[j - 1], q).slice(1) : [q])).map((q) => put([...q, e[2]])), `blush${i}`, { w: 5.5, color: ink.blush, taper: [5, 5], much: 0.6 });
      });

      const halfMouth = mouthW * lips.w, under = lips.y + open * 1.25 + (curl + smile * 6) * 0.6;
      const whisk = (id, count, long, root) => {
        for (let i = 0; i < count; i++) {
          const [x, y, lean, z = 50] = root(i);
          pen.ink([0, 0.5, 1].map((k) => put([x + Math.sin(lean) * long * k, y + Math.cos(lean) * long * k, z])), id + i, { w: 4.6, color: i % 3 === 1 ? ink.beard.high : ink.beard.low, much: 0.5, taper: [8, 14] });
        }
      };
      // a full beard lies on the jaw and gives it a new outline
      const grown = whiskers.jaw ? chin.map((q, i) => {
        const u = i / (chin.length - 1), mid = Math.sin(u * Math.PI), g = 13 * smooth(Math.min(u, 1 - u) * 5) * (1 + 0.5 * mid);
        return [q[0] + Math.sign(q[0]) * g * 0.55 * (1 - mid ** 6), q[1] + g * mid ** 2, q[2]];
      }) : chin;
      if (whiskers.jaw) {
        const l = grown[0], r = grown.at(-1), w = halfMouth + 30;
        const edgeOn = (q, s) => [[q[0], q[1] + 26, 0], [q[0] - s * 17, mix(q[1], lips.y, 0.42), 14], [q[0] - s * 27, mix(q[1], lips.y, 0.74), 26], [lips.x + s * w, lips.y - 12, 52]];
        const top = curve([...edgeOn(r, 1), [lips.x, lips.y - 10, 70], ...edgeOn(l, -1).reverse()]).map(put);
        pen.paint([...grown.filter((q) => q[1] > l[1] + 22).map(edge), ...top], "beard", ink.beard.base);
        pen.ink(top, "beard-top", { w: 8, color: ink.beard.base, much: 1.2 });
        whisk("whisker", 26, 21, (i) => { const q = grown[Math.floor(((i + 0.5) / 26) * grown.length)], k = i % 2 ? 0.93 : 0.8; return [q[0] * k, mix(lips.y, q[1], k) - 14, q[0] / 260, q[2] * 0.5]; });
      }
      pen.ink(grown.map(edge), "face-edge", { w: 10.5, again: 1.3, press: (u) => 0.4 + 0.34 * Math.sin(u * Math.PI) });

      eyes.forEach((e, i) => drawEye(e, i));
      drawNose();
      if (whiskers.lip) drawWhiskers();
      drawMouth();
      if (hair) drawHair();
      brows.forEach((b, i) => {
        const s = side(i), up = -st.brow * 8 - (i ? st.browR * 6 : 0) + 1;
        const p = b.line.map((q) => put([q[0], q[1] + up - 1.5 * smooth(1 - Math.abs(q[0] - eyes[i].middle[0] + s * 34) / 34), q[2]]));
        pen.ink(p, `brow${i}`, { w: b.w * 1.12, color: ink.hair.low, much: 0.5, taper: [20, 9], press: (u) => 0.5 + 0.26 * u, live: 0.15 });
      });
      if (rims) drawGlasses();

      /** Measured lids: the upper one closes along its own path onto the lower one. */
      function drawEye(e, i) {
        const s = side(i), openness = st.eye * (1 - st.happy), id = `eye${i}`;
        if (openness <= 0.3) {
          const a = e.up[0], b = e.up.at(-1), up = mix(-3, 11, st.happy);
          const lid = Array.from({ length: 13 }, (_, j) => { const u = j / 12; return put([mix(a[0] + s * 3, b[0], u), mix(a[1], b[1], u) + 5 - up * Math.sin(u * Math.PI) * 1.25, e.middle[2]]); });
          return pen.ink(lid, `${id}shut`, { w: 9.5, much: 0.35, taper: [12, 14] });
        }
        const below = (u) => { const q = u * (e.low.length - 1), j = Math.min(e.low.length - 2, Math.floor(q)); return mix(e.low[j][1], e.low[j + 1][1], q - j); };
        const upper = e.up.map((q, j) => { const u = j / (e.up.length - 1); return [q[0], mix(below(u) + 1, q[1] - st.wide * 3.5 * Math.sin(u * Math.PI), openness), q[2]]; });
        const white = [...upper, ...e.low.slice().reverse()].map(put), r = e.w * 0.245;
        const [cx, cy] = put([e.middle[0] + st.look[0] * e.w * 0.13, e.middle[1] - 1.5 + st.look[1] * 4, e.middle[2]]);
        const dot = (x, y, size, color) => { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(cx + x * SIZE, cy + y * SIZE, size * SIZE, 0, TAU); ctx.fill(); };
        ctx.save();
        ctx.clip(area(white));
        pen.fill(white, WHITE);
        dot(0, 0, r, "#3a2620");
        dot(0, 0, r * 0.62, "#17141a");
        dot(r * 0.36, -r * 0.3, r * 0.3, WHITE);
        ctx.restore();
        const out = e.up[0], lid = [[out[0] + s * 7, mix(out[1] + 3, out[1], openness) + 2, out[2]], ...upper].map(put);
        pen.ink(lid, `${id}lid`, { w: 9.5, much: 0.35, taper: [10, 12], press: (u) => 0.62 - 0.2 * u, live: 0.12 });
        pen.ink(e.low.slice(2, -4).map(put), `${id}low`, { w: 3.6, much: 0.3, taper: [10, 14], color: ink.crease });
      }

      /** One side of the bridge, the wings, and the line below the tip. */
      function drawNose() {
        const b = bridge, n = nose, x = b[0][0];
        const shade = curve([[x + 6, b[0][1] - 10, b[0][2]], [x + 9, b[1][1], b[1][2] + 12], [n[0][0] + 11, n[0][1] - 24, n[0][2] + 14], [n[0][0] + 6, n[0][1] - 2, n[0][2]], [n[1][0] + 7, n[1][1] - 4, n[1][2]], [n[2][0] + 5, n[2][1] - 30, n[2][2] + 12], [x + 17, b[1][1] - 6, b[1][2] + 22], [x + 6, b[0][1] - 10, b[0][2]]]);
        pen.paint(shade.map(put), "nose-shade", ink.shade, 0.75);
        const wing = (q, foot, s) => curve([[q[0] + s, q[1] - 9, q[2] + 6], [q[0] - s * 3, q[1] - 5, q[2]], [q[0] + s, q[1] + 4, q[2]], [mix(q[0], foot[0], 0.62), foot[1] + 1, foot[2]]], 4).map(put);
        pen.ink(wing(n[0], n[1], 1), "wing0", { w: 5.6, much: 0.3, taper: [12, 8] });
        pen.ink(wing(n[6], n[5], -1), "wing1", { w: 5.6, much: 0.3, taper: [12, 8] });
        pen.ink(curve([n[2], [n[3][0], n[3][1] + 3, n[3][2]], n[4]], 4).map(put), "nose-tip", { w: 6.4, much: 0.3, taper: [10, 10] });
      }

      /** Moustache and chin sit around the lips and move with them. */
      function drawWhiskers() {
        const { x: c, y, z } = lips, noseY = nose[3][1], m = halfMouth, foot = face.jaw[11][1] + drop;
        const both = (half) => [...half.map(([dx, dy, dz = 0]) => [c - dx, dy, z - dz]), ...half.slice().reverse().map(([dx, dy, dz = 0]) => [c + dx, dy, z - dz])];
        const ring = (p) => curve([...p, p[0]]).map(put);
        if (whiskers.chin && !whiskers.jaw) {
          const w = m + 13, p = ring(both([[w, y - 8, 40], [w + 1, under + 6, 40], [w * 0.72, mix(under, foot, 0.72), 30], [20, foot + 7, 22]]));
          pen.paint(p, "goatee", ink.beard.base);
          pen.ink(p, "goatee-edge", { w: 6, color: ink.beard.base, much: 1.3 });
          whisk("chin-hair", 13, 17, (i) => { const u = i / 12 - 0.5; return [c + u * w * 1.45, mix(under + 16, foot - 8, i % 2 ? 0.75 : 0.3), u * 0.9, z - 24]; });
        }
        if (whiskers.chin) {
          const bare = curve([[-m - 5, y - 6], [-m * 0.78, under + 13], [-15, under + 19], [0, under + 12], [15, under + 19], [m * 0.78, under + 13], [m + 5, y - 6], [0, y - 12], [-m - 5, y - 6]].map(([dx, dy]) => [c + dx, dy, z - 10]));
          pen.paint(bare.map(put), "bare-lips", ink.skin);
        }
        const w = m + 12, h = y - noseY, lift = curl + smile * 6, end = y + (whiskers.chin ? 4 : -4);
        const top = [[w, end, 38], [w * 0.84, noseY + h * 0.42, 26], [w * 0.4, noseY + h * 0.1, 6]], foot2 = [[w * 0.5, y - 5 + lift * 0.22, 12]];
        const p = curve([...top.map(([dx, dy, dz]) => [c - dx, dy, z - dz]), [c, noseY + h * 0.2, z], ...top.slice().reverse().map(([dx, dy, dz]) => [c + dx, dy, z - dz]), ...foot2.map(([dx, dy, dz]) => [c + dx, dy, z - dz]), [c, y - 6 + lift * 0.32, z], ...foot2.map(([dx, dy, dz]) => [c - dx, dy, z - dz]), [c - w, end, z - 38]]).map(put);
        pen.paint(p, "moustache", ink.beard.base);
        pen.ink(p, "moustache-edge", { w: 5.5, color: ink.beard.base, much: 0.9 });
        whisk("lip-hair", 9, 12, (i) => { const u = (i + 0.5) / 9 - 0.5; return [c + u * w * 1.4, noseY + h * (0.38 + Math.abs(u) * 0.4), u * 2, z - 12]; });
      }

      function drawMouth() {
        const c = lips.x, up = curl + smile * 6, y = lips.y - up * 0.12, w = halfMouth * (1 + smile * 0.08);
        const onLips = (d) => shape(d).map((q) => put([...q, lips.z - 34 * ((q[0] - c) / 50) ** 2]));
        const floor = y + open * 1.25 + up * 0.75;
        if (open < 6) pen.ink(onLips(`M ${c - w} ${y - 2} C ${c - w * 0.5} ${y + up * 1.35} ${c + w * 0.5} ${y + up * 1.35} ${c + w} ${y - 2}`), "mouth", { w: 8.5, much: 0.4, taper: [14, 14] });
        else {
          const side1 = y + open * 1.02 + up * 0.6;
          const p = onLips(`M ${c - w} ${y} C ${c - w * 0.5} ${y + up * 0.75} ${c + w * 0.5} ${y + up * 0.75} ${c + w} ${y} C ${c + w * 0.92} ${side1} ${c + w * 0.4} ${floor} ${c} ${floor} C ${c - w * 0.4} ${floor} ${c - w * 0.92} ${side1} ${c - w} ${y}`), inside = pen.wobble(p, "mouth-in", 0.4);
          ctx.save();
          ctx.clip(area(inside));
          pen.fill(inside, "#5b2430");
          if (tongue > 0.1) pen.fill(oval(c, floor + 5, w * 0.62, open * 0.42 + 4).map((q) => put([...q, lips.z])), "#ff8f78");
          if (teeth > 0.2) {
            const h = Math.min(17, open * 0.62 + 3) * Math.min(1, teeth * 1.2), g = y + up * 0.56 + h, e = w * 0.93;
            pen.fill(onLips(`M ${c - e} ${y - 14} L ${c + e} ${y - 14} L ${c + e * 0.97} ${y + h * 0.5} C ${c + w * 0.5} ${g} ${c - w * 0.5} ${g} ${c - e * 0.97} ${y + h * 0.5} Z`), WHITE);
          }
          ctx.restore();
          pen.ink(p, "mouth-edge", { w: 7.5, much: 0.35, taper: [8, 8] });
        }
        const lip = floor + 13;
        pen.ink(onLips(`M ${c - w * 0.36} ${lip - 2} C ${c - w * 0.15} ${lip + 3} ${c + w * 0.15} ${lip + 3} ${c + w * 0.36} ${lip - 2}`), "lip", { w: 4.6, much: 0.3, color: ink.crease, taper: [12, 12] });
        if (whiskers.lip) return;
        for (const s of [-1, 1]) {
          const n = nose[s < 0 ? 0 : 6], p = curve([[n[0] + s * 13, n[1] + 14, n[2]], [c + s * (w + 9), mix(n[1], y, 0.62), lips.z - 36], [c + s * (w + 12), y - 3, lips.z - 42]]);
          pen.ink(p.map(put), `smile${s}`, { w: 4.8, much: 0.3, color: ink.crease, taper: [16, 18], alpha: clamp(smile * 0.6) });
        }
      }

      /** The skull's outline stays; the fringe hangs over the forehead and trails the head. */
      function drawHair() {
        const front = (p) => (long ? p.filter((q) => q[1] <= SHOULDER) : p);
        const hang = (q) => {
          const loose = smooth((q[1] - hair.top - 6) / 70) * (1 - smooth((Math.abs(q[0]) - 95) / 40)) * smooth(q[2] / 60);
          return put([q[0] + st.fringe * loose, q[1], q[2]]);
        };
        const outer = front(hair.outer).map(hang), inner = front(hair.inner).map(hang);
        pen.paint([...outer, ...inner.slice().reverse()], "hair", ink.hair.base);
        pen.ink(inner, "hairline", { w: 7, much: 0.7, color: ink.hair.base, taper: [8, 8] });
        pen.ink(outer, "hair-edge", { w: 10, again: 1.6 });
        for (const [i, t] of hair.tips.entries()) if (!long || t.at(-1)[1] < 0) pen.ink(t.map(hang), `tip${i}`, { w: 11, color: ink.hair.base, much: 0.6, taper: [3, 24] });
        for (const [i, { p, shines }] of hair.strands.entries()) if (front(p).length > 2) strand(pen, front(p).map(hang), `strand${i}`, shines);
      }

      function drawGlasses() {
        const o = { color: ink.glasses, much: 0.35, live: 0.12, press: () => 0.72, taper: [1, 1] };
        rims.forEach((rim, i) => {
          const s = side(i), [x, y] = eyes[i].middle, half = Math.max(...rim.map((q) => (q[0] - x) * s)), depth = rim[0][2];
          const hinge = rim.filter((q) => (q[0] - x) * s > 0).reduce((a, b) => (Math.abs(b[1] - y + 9) < Math.abs(a[1] - y + 9) ? b : a)), e = ears[i], p = rim.map(put);
          pen.fill(p, WHITE, 0.08);
          pen.ink(line(put(hinge), put([e ? e.x * 0.93 : s * 138, (e ? e.y : hinge[1]) + 4, -8])), `temple${i}`, { ...o, w: rimW * 0.95, taper: [2, 10], press: undefined });
          pen.ink([...p, ...p.slice(0, 3)], `rim${i}`, { ...o, w: rimW });
          for (const [dx, l] of [[0, 15], [9, 9]]) pen.ink(line([x + half * 0.42 + dx, y - 12], [x + half * 0.42 + dx - l * 0.5, y - 12 + l]).map((q) => put([...q, depth])), `glint${i}${dx}`, { w: 4, color: WHITE, much: 0.2, taper: [4, 4], alpha: 0.75 });
        });
        const inner = rims.map((rim, i) => { // where the bridge leaves each rim: at its inside, above the eye
          const s = -side(i), top = Math.min(...rim.map((q) => q[1]));
          return rim.filter((q) => q[1] < mix(top, eyes[i].middle[1] + 7, 0.85)).reduce((a, b) => (b[0] * s > a[0] * s ? b : a));
        }), [a, b] = inner;
        pen.ink(curve([a, [(a[0] + b[0]) / 2, Math.min(a[1], b[1]) - 6, a[2] + 26], b]).map(put), "bridge", { ...o, w: rimW * 0.95 });
      }
    }
    return { behind, draw };
  }

  // --- the body
  const SIZE = 1.14; // of head and torso, in the units the arms and the pen use
  const FOOT = 420; // the torso leans about this point, below the picture
  const SHOULDER = [140, 68];
  // Hands. facing: 1 shows the palm, -1 the back. Fingers: [angle, length, folded], little one last. Thumb: [angle, length, over the palm]
  const HANDS = {
    relax: { facing: -1, fingers: [[-5, 44, 0], [0, 48, 0], [5, 45, 0], [10, 37, 0]], thumb: [-24, 38, 0] },
    open: { facing: 1, fingers: [[-13, 66, 0], [-3, 73, 0], [8, 68, 0], [22, 54, 0]], thumb: [-58, 52, 0] },
    flat: { facing: 1, fingers: [[-2, 66, 0], [1, 71, 0], [4, 66, 0], [9, 53, 0]], thumb: [-46, 46, 0] },
    chest: { facing: -1, fingers: [[-3, 64, 0], [1, 70, 0], [5, 65, 0], [11, 52, 0]], thumb: [-40, 46, 0] },
    one: { facing: 1, fingers: [[-3, 76, 0], [2, 24, 1], [4, 24, 1], [7, 21, 1]], thumb: [38, 46, 1] },
  };
  const LONG_SLEEVES = new Set(["shirt", "hoodie", "blazer", "turtleneck"]);

  /** Draws a look: the returned function draws one pose. */
  function doodle(look, ctx) {
    const ink = colours(look), pen = new Pen(ctx), head = headOf(look, ink), kind = look.top.kind, sleeved = LONG_SLEEVES.has(kind);

    function finger(x, y, angle, long, r0, r1, bend = 0) {
      const axis = (u) => { const b = (angle + bend * u) * DEG; return [x + Math.sin(b) * long * u, y - Math.cos(b) * long * u, b]; };
      const edge = (s) => Array.from({ length: 6 }, (_, i) => { const [px, py, b] = axis(i / 5), r = mix(r0, r1, i / 5) * s; return [px + Math.cos(b) * r, py + Math.sin(b) * r]; });
      const [ex, ey, b] = axis(1), tip = Array.from({ length: 7 }, (_, i) => { const q = b + Math.PI + ((i + 1) / 8) * Math.PI; return [ex + Math.cos(q) * r1, ey + Math.sin(q) * r1]; });
      return [...edge(-1), ...tip, ...edge(1).reverse()];
    }

    function hand(id, wrist, rot, side, pose) {
      const flip = side * Math.sign(pose.facing || 1) * Math.max(0.75, Math.abs(pose.facing)) * 1.2, c = Math.cos(rot), s = Math.sin(rot);
      const at = ([x, y]) => [wrist[0] + x * flip * c - y * 1.2 * s, wrist[1] + x * flip * s + y * 1.2 * c];
      const xs = [-22, -7, 8.5, 23], ys = [-60, -65, -63, -55], folded = pose.fingers.map(([, , f]) => f > 0.5), over = pose.thumb[2] > 0.5;
      const palm = shape("M -19 12 C -25 -8 -33 -28 -32 -50 C -31 -66 -20 -72 -4 -73 C 14 -74 29 -68 32 -54 C 34 -34 25 -10 19 12");
      const thumb = finger(-22, -24, pose.thumb[0], pose.thumb[1], 11, 8.8, over ? 14 : 18);
      const parts = [palm, ...pose.fingers.flatMap(([a, l], i) => (folded[i] ? [] : [finger(xs[i], ys[i], a, l, 9.6, i === 3 ? 7.6 : 8.8, 3)])), ...(over ? [] : [thumb])];
      // All the outlines first and all the skin over them: what is left is the outline of the whole.
      const placed = parts.map((p) => even(curve(p), 1).map(at));
      placed.forEach((p, i) => pen.ink(p, `${id}${i}`, { w: 13, much: 0.45, taper: [1, 1], live: 0.2, press: () => 0.56 }));
      placed.forEach((p) => pen.fill(p, ink.skin));
      const on = (p, name, w) => { const q = p.map(at); pen.fill(q, ink.skin); pen.ink(q, id + name, { w, much: 0.3, taper: [8, 8] }); };
      folded.forEach((is, i) => { if (is) { const x = xs[i], y = ys[i]; on(shape(`M ${x - 8.5} ${y + 2} C ${x - 10} ${y - 10} ${x + 10} ${y - 10} ${x + 8.5} ${y + 2} L ${x + 7.5} ${y + 24} C ${x + 7} ${y + 34} ${x - 7} ${y + 34} ${x - 7.5} ${y + 24} Z`, 4), `fold${i}`, 5.5); } });
      if (over) on(thumb, "thumb", 6.5);
      if (!folded.some(Boolean) && pose.facing > 0.5) pen.ink(shape("M -14 -30 C -6 -38 6 -40 16 -38").map(at), `${id}palm`, { w: 4, much: 0.3, color: ink.crease });
    }

    /** From shoulder to wrist; the elbow swings from outward to underneath as the hand rises. */
    function arm(id, from, to, side, rot, pose) {
      const long = far(to, from) || 1, stretch = Math.max(1, long / 323), upper = 168 * stretch, lower = 160 * stretch, STEPS = 22;
      const a = Math.atan2(to[1] - from[1], to[0] - from[0]), bend = Math.acos(clamp((upper ** 2 + long ** 2 - lower ** 2) / (2 * upper * long), -1, 1));
      const raised = Math.atan2(side * (to[0] - from[0]), to[1] - from[1]) / DEG, out = -side * upper * Math.sin(bend) * (1 - 2 * smooth((raised - 30) / 60)), on = upper * Math.cos(bend);
      const elbow = [from[0] + on * Math.cos(a) - out * Math.sin(a), from[1] + on * Math.sin(a) + out * Math.cos(a)];
      const between = (p, q, k) => [mix(p[0], q[0], k), mix(p[1], q[1], k)];
      const middle = Array.from({ length: STEPS + 1 }, (_, i) => {
        const t = i / STEPS;
        if (t < 0.3) return between(from, elbow, t / 0.5);
        if (t > 0.7) return between(elbow, to, (t - 0.5) / 0.5);
        const k = (t - 0.3) / 0.4;
        return between(between(between(from, elbow, 0.6), elbow, k), between(elbow, between(elbow, to, 0.4), k), k);
      });
      const across = (i) => { const p = middle[Math.max(0, i - 1)], q = middle[Math.min(STEPS, i + 1)], l = far(p, q) || 1; return [-(q[1] - p[1]) / l, (q[0] - p[0]) / l]; };
      const beside = (i, w) => { const n = across(i); return [middle[i][0] + n[0] * w, middle[i][1] + n[1] * w]; };
      const edge = (s, first, last, w0, w1) => Array.from({ length: last - first + 1 }, (_, i) => beside(first + i, s * mix(w0, w1, i / (last - first))));

      const bare = [1, -1].map((s) => edge(s, 6, STEPS, 26, 19));
      pen.fill([...bare[0], ...bare[1].slice().reverse()], ink.skin);
      bare.forEach((p, i) => pen.ink(p, `${id}arm${i}`, { w: 8, taper: [6, 6] }));
      hand(`${id}hand`, to, Math.atan2(middle[STEPS][0] - middle[STEPS - 3][0], middle[STEPS - 3][1] - middle[STEPS][1]) + rot * DEG, side, pose);

      const last = sleeved ? 21 : 8, wide = [36, sleeved ? 25 : 42], cloth = [1, -1].map((s) => edge(s, 0, last, ...wide));
      const sleeve = [...cloth[0].slice().reverse(), ...line(cloth[0][0], cloth[1][0], 30), ...cloth[1]];
      pen.fill(sleeve, PAPER);
      pen.hatch(sleeve, `${id}sleeve`, ink.top, { angle: Math.atan2(elbow[1] - from[1], elbow[0] - from[0]) / DEG + 55, gap: 19, ragged: 5 });
      // A bent elbow would tie a knot in the inner line, so what lies inside the sleeve is left out.
      const clear = (p) => (sleeved ? p.filter((q) => middle.every((m, i) => i > last || far(q, m) > mix(...wide, i / last) * 0.86)) : p);
      const [outer, inner] = side < 0 ? cloth : cloth.slice().reverse();
      pen.ink(clear(outer), `${id}out`, { w: 8.5, taper: [40, 6] });
      pen.ink(clear(inner).slice(1), `${id}in`, { w: 8.5, taper: [30, 6] });
      const cuff = sleeved ? [20, 27] : [8, 45];
      pen.ink(line(beside(cuff[0], cuff[1]), beside(cuff[0], -cuff[1]), 6 * side), `${id}cuff`, { w: 8, taper: [8, 8] });
    }

    /** What closes the top at the neck, which is what tells one kind from another. */
    function neckline(at) {
      const p = (d) => shape(d).map(at), sides = (draw) => [-1, 1].forEach(draw);
      const band = (d, id, w = 7) => { pen.paint(p(d), id, ink.trim); pen.ink(p(d), `${id}-edge`, { w }); };
      const skin = (d) => pen.paint(p(d), "throat", ink.skin);
      const buttons = (x, size, ys) => ys.forEach((y) => pen.ink(oval(x, y, size, size).map(at), `button${y}`, { w: 5, color: ink.seam, much: 0.3 }));
      if (kind === "tee") {
        pen.paint(p("M -70 34 L 70 34 L 40 118 L -40 118 Z"), "yoke", ink.top);
        skin("M -62 0 C -52 46 -24 62 0 62 C 24 62 52 46 62 0 Z");
        band("M -64 2 C -56 48 -26 64 0 64 C 26 64 56 48 64 2 L 77 9 C 68 62 32 79 0 79 C -32 79 -68 62 -77 9 Z", "neck-band");
      } else if (kind === "turtleneck") {
        pen.paint(p("M -78 14 L 78 14 L 44 118 L -44 118 Z"), "yoke", ink.top);
        band("M -68 -44 C -34 -28 34 -28 68 -44 C 74 -20 76 6 84 22 C 40 44 -40 44 -84 22 C -76 6 -74 -20 -68 -44 Z", "roll", 8);
        pen.ink(p("M -71 -8 C -34 10 34 10 71 -8"), "roll-fold", { w: 5, color: ink.seam });
      } else if (kind === "hoodie") {
        skin("M -62 0 C -48 44 -20 62 0 66 C 20 62 48 44 62 0 Z");
        sides((s) => band(`M ${s * 72} -46 C ${s * 110} -30 ${s * 118} 10 ${s * 104} 40 C ${s * 78} 78 ${s * 36} 92 ${s * -6} 100 C ${s * -2} 84 ${s * 6} 72 ${s * 14} 64 C ${s * 44} 48 ${s * 62} 14 ${s * 72} -46 Z`, `hood${s}`, 8));
        sides((s) => {
          pen.ink(p(`M ${s * 26} 86 C ${s * 30} 116 ${s * 24} 142 ${s * 28} 172`), `cord${s}`, { w: 6.5, color: WHITE, taper: [4, 2] });
          pen.ink(p(`M ${s * 22} 88 C ${s * 26} 116 ${s * 20} 142 ${s * 24} 174`), `cord-edge${s}`, { w: 3 });
        });
      } else if (kind === "blazer") {
        pen.paint(p("M -60 0 L -30 120 L 0 236 L 30 120 L 60 0 Z"), "blouse", ink.inner);
        skin("M -58 -4 L 0 84 L 58 -4 Z");
        pen.ink(p("M -56 0 L 0 84 L 56 0"), "blouse-edge", { w: 6 });
        sides((s) => band(`M ${s * 58} -10 L ${s * 96} 28 L ${s * 88} 84 L ${s * 112} 98 L ${s * 2} 240 C ${s * 22} 150 ${s * 44} 70 ${s * 58} -10 Z`, `lapel${s}`, 7.5));
        pen.ink(p("M 0 240 L 2 366"), "front", { w: 6 });
        buttons(15, 6, [278, 330]);
      } else { // a polo or a shirt: an open collar and buttons, all the way down on a shirt
        const shirt = kind === "shirt";
        pen.ink(p(`M 5 96 C 9 130 8 170 6 214${shirt ? " L 4 366" : ""}`), "front", { w: 4.5, color: ink.seam });
        buttons(17, 4.5, shirt ? [126, 186, 246, 306] : [126, 176]);
        [[-1, "M -56 -8 C -76 6 -82 26 -84 46 L -36 92 C -24 84 -8 84 4 92 C -22 66 -42 34 -56 -8 Z"], [1, "M 56 -8 C 76 6 82 26 84 46 L 42 92 C 28 84 14 84 4 92 C 24 66 44 34 56 -8 Z"]].forEach(([s, d]) => {
          pen.paint(p(d), `collar${s}`, "#fffaf2");
          pen.hatch(shape(d), `collar-tone${s}`, ink.trim, { angle: s * 50, gap: 13, w: 0.8, ragged: 4, place: at, fixed: true });
          pen.ink(p(d), `collar-edge${s}`, { w: 8 });
        });
      }
    }

    return (st, boil = 0) => {
      pen.boil = boil;
      const lean = st.lean * DEG, roll = st.roll * DEG, tall = 1 + st.squash * 0.04, up = st.shrug * 14;
      const body = ([x, y]) => {
        const h = (y - FOOT) * (1 + st.breath * 0.008);
        return [(x * Math.cos(lean) - h * Math.sin(lean) + st.sway) * SIZE, (x * Math.sin(lean) + h * Math.cos(lean) + FOOT) * SIZE];
      };
      const onHead = ([x, y]) => { // the head rolls about the chin
        const px = (x / Math.sqrt(tall)) * 0.98, py = (y - 178) * tall * 0.98;
        return body([st.sway * 0.1 + px * Math.cos(roll) - py * Math.sin(roll), -16 - st.nod * 7 + px * Math.sin(roll) + py * Math.cos(roll)]);
      };
      const p = (d) => shape(d).map(body);

      head.behind(pen, onHead, st);
      pen.paint(p("M -66 -90 C -62 -30 -62 0 -74 22 L 0 96 L 74 22 C 62 0 62 -30 66 -90 Z"), "neck", ink.skin);
      pen.paint(p("M -66 -80 C -56 -20 30 12 66 -14 L 66 -80 Z"), "neck-shade", ink.shade);
      for (const s of [-1, 1]) pen.ink(p(`M ${s * 64} -70 C ${s * 61} -30 ${s * 61} -10 ${s * 66} 8`), `neck${s}`);
      const shoulder = (s) => `C ${s * 90} ${22 - up} ${s * 122} ${28 - up} ${s * 148} ${42 - up} C ${s * 168} ${54 - up} ${s * 172} 90 ${s * 167} 130 C ${s * 158} 210 ${s * 152} 280 ${s * 158} 372`;
      const [l, r] = [-1, 1].map((s) => p(`M ${s * 58} 8 ${shoulder(s)}`));
      pen.fill([...l, ...r.slice().reverse(), body([4, 92])], PAPER);
      const chest = [[-52, 14], [-144, 46], [-164, 84], [-160, 130], [-144, 250], [-140, 330], [-60, 366], [40, 340], [146, 372], [146, 250], [162, 130], [165, 84], [146, 46], [56, 14], [4, 92]];
      pen.hatch(chest, "torso", ink.top, { angle: -38, gap: 20, fixed: true, place: ([x, y]) => body([x + 3, y + 3 - up * smooth(1 - y / 200)]) });
      [l, r].forEach((edge, i) => pen.ink(edge, `torso${i}`, { w: 9, again: 1.6, taper: [14, 90] }));
      neckline(body);
      head.draw(pen, onHead, st);
      for (const [id, s] of [["left", -1], ["right", 1]]) arm(id, body([s * SHOULDER[0], SHOULDER[1] - up]), st[id].at, s, st[id].rot, st[id].hand);
    };
  }

  // --- what it does
  const REST = { left: { at: [-186, 392], rot: 0, hand: HANDS.relax }, right: { at: [186, 392], rot: 0, hand: HANDS.relax } }; // hanging, out of the picture
  // What it does with its hands between parts. The room is on the figure's side, so the other hand stays before the chest.
  const ON_CHEST = { at: [16, 214], rot: 6, hand: HANDS.chest };
  const TALK = [
    { left: { at: [-262, 118], rot: -6, hand: HANDS.open }, roll: -3 },
    { left: { at: [-246, 34], rot: 16, hand: HANDS.open }, roll: 3 },
    { left: { at: [-268, 44], rot: 4, hand: HANDS.one }, roll: -4 },
    { left: { at: [-6, 206], rot: -8, hand: HANDS.chest }, roll: 3 },
    { left: { at: [-292, 76], rot: 6, hand: HANDS.flat }, roll: 2 },
    { right: ON_CHEST, roll: -3 },
    { left: { at: [-268, 96], rot: -4, hand: HANDS.open }, right: ON_CHEST, shrug: 0.5 },
  ];
  const SHUT = [50, 0, 17, 0, 0], CLOSED = [44, 0, 10, 0, 0]; // half its width, how far it opens, how it curls, teeth, tongue
  const still = () => ({ yaw: 0, pitch: 0, roll: -1, lean: 0, squash: 0, shrug: 0, nod: 0, brow: 0.3, browR: 0, wide: 0, smile: 0.6, look: [0, 0], left: structuredClone(REST.left), right: structuredClone(REST.right) }); // two copies: together they would share one hand
  const pose = (more = {}) => ({ sway: 0, breath: 0, eye: 1, happy: 0, fringe: 0, mouth: SHUT, ...still(), ...more });

  window.__doodle = {
    portrait(look) {
      const canvas = Object.assign(document.createElement("canvas"), { width: 800, height: 800 }), ctx = canvas.getContext("2d");
      ctx.setTransform(0.94, 0, 0, 0.94, 400, 500);
      doodle(look, ctx)(pose());
      return canvas.toDataURL();
    },
  };

  const own = document.getElementById("doodle");
  if (!own || document.getElementById("looks")) return; // a sheet to choose from has no presenter
  const box = document.createElement("div"), canvas = document.createElement("canvas"), ctx = canvas.getContext("2d");
  box.className = "demo-character";
  box.dataset.demoOverlay = ""; // for stage-check.js: it stands in the subtitle band on purpose
  box.append(canvas);
  document.body.append(box);

  const PER_S = 15, WIDE = 510, MIDDLE = 258, LOW = 372; // drawings a second; the box in the drawing's units, and where in it the person stands
  const heard = presenter(() => wake()), paintPose = doodle(JSON.parse(own.textContent), ctx);
  const now = pose(), speed = new Map();
  let unit = 1, origin = [0, 0], frame = 0, last = null, clock = 0, drawing = -1, silent = 0, spoke = null, energy = 0, trail = { at: 0, speed: 0 };

  function measure() {
    const c = canvas.getBoundingClientRect(), b = box.getBoundingClientRect(), dense = Math.min(devicePixelRatio, 2);
    if (!c.width || !c.height) return;
    canvas.width = Math.round(c.width * dense);
    canvas.height = Math.round(c.height * dense);
    unit = Math.min(b.width / WIDE, b.height / 860);
    origin = [b.right - c.left - (WIDE - MIDDLE) * unit, c.height - LOW * unit];
    ctx.setTransform(unit * dense, 0, 0, unit * dense, origin[0] * dense, origin[1] * dense);
  }
  function draw() {
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    paintPose(now, Math.floor(drawing / 3) % 4);
  }

  /** Where the target is seen from a point of the drawing. */
  function towards(element, [x, y]) {
    const r = element.getBoundingClientRect(), c = canvas.getBoundingClientRect();
    return [(r.left + r.width / 2 - c.left - origin[0]) / unit - x, (r.top + r.height / 2 - c.top - origin[1]) / unit - y];
  }
  const wave = (rate, phase = 0) => Math.sin(clock * rate + phase);

  /** The words decide when the hands change: at each new phrase, and now and then in a long one. Which gesture it is
   *  follows from the moment alone, so two browsers that film one video agree on it. */
  function gesture() {
    const HELD_S = 3.4, since = spoke === null ? Infinity : clock - spoke;
    if (energy < 0.08) return {};
    const moment = since < HELD_S ? Math.round(spoke * PER_S) : Math.floor(clock / HELD_S) + 7;
    return TALK[Math.floor((noise(moment, 5) / 0.8 + 1) * 500) % TALK.length];
  }

  function wanted() {
    const { speaking, loud, target } = heard, w = still();
    if (!speaking) return w;
    const beat = Math.max(0, loud - 0.35);
    Object.assign(w, { roll: 2.4 * wave(0.7, 2), lean: 1.2 * wave(0.45), yaw: 0.22 * wave(0.9), pitch: 0.12 * wave(1.3, 1), nod: loud * 0.4, brow: 0.1 + beat, wide: beat * 0.6, smile: 0.45 + 0.3 * wave(0.31, 1), squash: 0.3 * beat });
    if (target) {
      const from = [-SHOULDER[0] * SIZE, SHOULDER[1] * SIZE], [x, y] = towards(target, from), d = Math.hypot(x, y) || 1, u = [Math.min(x / d, -0.25), y / d];
      const l = Math.hypot(...u), reach = clamp(d - 100, 190, 322), glance = towards(target, [0, 0]), g = Math.hypot(...glance) || 1;
      Object.assign(w, { yaw: -0.8, pitch: clamp((glance[1] / g) * 0.9, -0.7, 0.6), roll: -2.5, lean: -2.2, look: [clamp((glance[0] / g) * 1.2, -1, 1), clamp((glance[1] / g) * 1.1, -1, 1)], brow: 0.6 + beat, smile: 0.7 });
      w.left = { at: [from[0] + (u[0] / l) * reach, from[1] + (u[1] / l) * reach], rot: 0, hand: HANDS.one };
      return w;
    }
    const { left, right, roll = 0, shrug = 0 } = gesture(), bounce = (h, phase) => (h ? { ...h, at: [h.at[0] + 5 * wave(1.6, phase), h.at[1] + 9 * wave(4.1, phase) * (0.3 + loud) - 16 * beat] } : null);
    w.left = bounce(left, 3.6) ?? w.left;
    w.right = bounce(right, 0.4) ?? w.right;
    w.roll += roll;
    w.shrug = shrug;
    return w;
  }

  /** Moves `from` towards `to` like something with weight: it swings a little past and settles. Returns how much is still to go. */
  function settle(from, to, dt, path = "") {
    const STIFF = { look: 22, at: 11, brow: 13, nod: 16 }, LOOSE = { look: 1, at: 0.72, hand: 0.9 };
    let gap = 0;
    for (const key of Object.keys(to)) {
      const name = `${path}.${key}`;
      if (typeof to[key] === "object") { gap = Math.max(gap, settle(from[key], to[key], dt, name)); continue; }
      const [stiff, loose] = [STIFF, LOOSE].map((t) => Object.entries(t).find(([k]) => name.split(".").includes(k))?.[1]);
      const f = stiff ?? 10, away = to[key] - from[key], v = (speed.get(name) ?? 0) + (f * f * away - 2 * (loose ?? 0.8) * f * (speed.get(name) ?? 0)) * dt;
      speed.set(name, v);
      from[key] += v * dt;
      gap = Math.max(gap, Math.abs(away), Math.abs(v) / f);
    }
    return gap;
  }

  function eyelids() {
    const every = 3.7, turn = Math.floor(clock / every), at = turn * every + 1.2 + 1.6 * Math.abs(Math.sin(turn * 12.9)), n = Math.round((clock - at) * PER_S);
    return heard.speaking ? { "-1": 0.5, 0: 0, 1: 0, 2: 0.6 }[n] ?? 1 : 1;
  }
  /** The lips follow how loud the voice is; between wide and round they waver, as no one hears which word it is. */
  function lips() {
    const { speaking, loud } = heard, round = smooth(0.5 + 0.8 * wave(7.3)), v = Math.min(1, loud * 1.15);
    if (!speaking) return SHUT;
    if (loud < 0.05) return CLOSED;
    return [mix(49, 29, round), 9 + mix(44, 28, round) * v, mix(12, 3, round), mix(1, 0.4, round), v];
  }

  function tick(time) {
    frame = 0;
    const dt = last === null ? 0 : Math.min((time - last) / 1000, 0.1);
    last = time;
    clock = time / 1000;
    heard.follow();
    if (heard.loud > 0.12) { if (silent > 0.22 || spoke === null) spoke = clock; silent = 0; } else silent += dt;
    if (!heard.speaking) spoke = null;
    energy = mix(energy, heard.loud, 1 - Math.exp(-dt * 2.2));
    const to = wanted(), STEP = 1 / 240;
    let gap = 0;
    for (let left = dt; left > 1e-6; left -= STEP) gap = settle(now, to, Math.min(left, STEP));
    const hangs = -(now.yaw * 34 + now.roll * 4 + now.lean * 8), push = -hangs - trail.at; // the fringe trails the head on a spring
    trail = { at: trail.at + push * (1 - Math.exp(-dt * 9)), speed: 0 };
    now.fringe = clamp(-push * 0.35, -15, 15);
    now.sway = heard.speaking ? 5 * wave(1.15) : now.sway * Math.exp(-dt * 5);
    now.breath = heard.speaking ? wave(1.9) : now.breath * Math.exp(-dt * 5);
    const busy = heard.speaking || heard.aim || gap > 0.05 || Math.abs(now.sway) > 0.05, turn = Math.floor(clock * PER_S + 1e-3);
    if (turn !== drawing || !busy) {
      const mouth = lips();
      now.mouth = now.mouth.map((v, i) => (busy ? mix(v, mouth[i], mouth[1] ? 0.75 : 0.92) : mouth[i]));
      now.eye = eyelids();
      drawing = turn;
      draw();
    }
    if (busy) wake();
    else last = null;
  }
  const wake = () => { frame ||= requestAnimationFrame(tick); };

  // A line keeps the number of waves it is first drawn with. So every browser first draws all of them, in one order, or two
  // that film parts of one video would disagree about an open mouth.
  const ONCE = [{}, { eye: 0, mouth: [40, 40, 5, 1, 1] }, ...TALK, { left: { ...REST.left, hand: HANDS.one } }];

  new ResizeObserver(() => { measure(); draw(); }).observe(canvas);
  measure();
  for (const more of ONCE) paintPose(pose(more));
  draw();
})();
