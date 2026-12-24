/*
 * The 3D figure of a stage page. A page lists its parts and where they stand in each state;
 * this file moves them, keeps a clickable pin on each and draws only while something moves.
 * How to write such a page is in skills/report-3d/SKILL.md. This comment is the whole interface.
 *
 *   stage3d({                before stage.js, which then shows the first state
 *     parts: (kit) => ({ name: Object3D }),
 *     pin: { name: { text, at: [x, y, z], hue } },        at: where the pin points, in the part's own space
 *     states: { "step=1": { eye, look, place, lit, pins } },
 *     floor: -1.4,           optional height of a ground that catches the shadows
 *     canvas, pins, clear,   default to #stage, #pins laid over it, and .panel, which the scene is centred beside
 *   });
 *
 * A state: eye and look are [x, y, z]. place: { name: { at, turn, size, fade, glass } }, over
 * { at: [0, 0, 0], turn: [0, 0, 0], size: 1, fade: 1, glass: 1 }; glass 0 hides a pane but not what is on it,
 * for panes stacked into one picture. size is the part's whole scale. lit: the parts it is about (missing: all);
 * the others dim to 0.14, a ghost, unless place gives them a fade: 0.7 keeps a picture recognisable.
 * pins: { name: "step=2" } or { name: { go: "step=2", text: "Put it back", at: [x, y, z] } }, the pins on show and
 * the state each leads to.
 *
 * kit, for building parts; sizes are in the scene's own units, colours are "#hex" or a page token such as "--teal":
 *   picture("#img-id" or a canvas, w, h, { radius })   an image of the page, in its true colours
 *   board(w, h, { depth, radius, color })              a solid rounded board, front face at z = 0
 *   pane(w, h, { color, radius, edge, tint })          a see-through sheet with a coloured edge; tint 0 to 1
 *   blocks([{ x, y, z, w, h, d }], { color })          boxes from data, centred on x, y, z; one draw call
 *   sign(text, { size, color, weight, align })         a few words, facing the part's front
 *   group(...children), colour(c), texture(source), THREE (the subset listed in tools/bundle-three.sh)
 */
(() => {
  const MOVE_MS = 1150; // stage-check.js wants a page still 1.5 s after a click
  const STAGGER_MS = 35;
  const SPREAD_MS = 400; // all the staggering together: with thirty parts, each would otherwise have no time left to move
  const REST = { at: [0, 0, 0], turn: [0, 0, 0], size: 1, fade: 1, glass: 1 };
  const DIM = 0.14;
  const LENS = 32; // degrees; long enough that parallel layers still look parallel
  const NARROWEST = 1.25; // below this shape (a phone) the camera steps back so the sides stay in view
  const PIN_LIFT_PX = 30;

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  // Leaves at once, so the click visibly causes it, and lands softly.
  const ease = (t) => 1 - (1 - t ** 1.5) ** 3;
  const mix = (a, b, k) => a + (b - a) * k;
  const mixAll = (a, b, k) => a.map((v, i) => mix(v, b[i], k));
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

  function makeKit(redraw) {
    const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    const colour = (c) => new THREE.Color(c.startsWith("--") ? css(c) : c);

    function outline(w, h, r, into = new THREE.Shape()) {
      const x = w / 2, y = h / 2;
      r = Math.min(r, x, y);
      into.moveTo(-x + r, -y);
      into.lineTo(x - r, -y).quadraticCurveTo(x, -y, x, -y + r);
      into.lineTo(x, y - r).quadraticCurveTo(x, y, x - r, y);
      into.lineTo(-x + r, y).quadraticCurveTo(-x, y, -x, y - r);
      into.lineTo(-x, -y + r).quadraticCurveTo(-x, -y, -x + r, -y);
      return into;
    }
    const mesh = (geometry, material) => new THREE.Mesh(geometry, material);

    /** An <img> or <canvas> of the page as a texture; the page is one file, so it is never fetched. */
    function texture(source) {
      const image = typeof source === "string" ? document.querySelector(source) : source;
      if (!image) throw new Error(`stage3d: no image ${source}`);
      const t = new THREE.CanvasTexture(image);
      // Pictures inside the page still decode on their own time, often after the first draw.
      image.decode?.().then(() => { t.needsUpdate = true; redraw(); });
      t.colorSpace = THREE.SRGBColorSpace;
      t.anisotropy = 8;
      return t;
    }
    /** A picture on a rounded card, in its true colours. */
    function picture(source, w, h, { radius = 0.08 } = {}) {
      const g = new THREE.ShapeGeometry(outline(w, h, radius), 8);
      const p = g.attributes.position, uv = g.attributes.uv;
      for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5);
      return mesh(g, new THREE.MeshBasicMaterial({ map: texture(source), transparent: true, side: THREE.DoubleSide }));
    }
    /** A solid rounded board, front face at z = 0. */
    function board(w, h, { depth = 0.06, radius = 0.08, color = "#ffffff" } = {}) {
      const g = new THREE.ExtrudeGeometry(outline(w, h, radius), { depth, bevelEnabled: false, curveSegments: 8 });
      g.translate(0, 0, -depth - 0.002);
      return mesh(g, new THREE.MeshStandardMaterial({ color: colour(color), roughness: 0.75 }));
    }
    /** A see-through pane with a coloured edge, for a layer that is mostly empty. */
    function pane(w, h, { color = "#ffffff", radius = 0.08, edge = 0.025, tint = 0.1 } = {}) {
      const rim = outline(w, h, radius);
      rim.holes.push(outline(w - 2 * edge, h - 2 * edge, radius - edge / 2, new THREE.Path()));
      const flat = (opacity) => new THREE.MeshBasicMaterial({ color: colour(color), transparent: true, opacity, side: THREE.DoubleSide, depthWrite: false });
      const edgeMesh = mesh(new THREE.ShapeGeometry(rim, 8), flat(0.95));
      edgeMesh.position.z = 0.002;
      const glass = group(mesh(new THREE.ShapeGeometry(outline(w, h, radius), 8), flat(tint)), edgeMesh);
      glass.traverse((m) => { m.userData.pane = true; });
      return glass;
    }
    /** Blocks along x: [{ x, w, h, d, y }]; one draw call however many there are. */
    function blocks(list, { color = "--accent" } = {}) {
      const m = new THREE.InstancedMesh(
        new THREE.BoxGeometry(1, 1, 1),
        new THREE.MeshStandardMaterial({ color: colour(color), roughness: 0.55 }),
        list.length,
      );
      list.forEach(({ x, y = 0, z = 0, w, h, d }, i) => {
        m.setMatrixAt(i, new THREE.Matrix4().makeScale(w, h, d).setPosition(x, y, z));
      });
      m.computeBoundingSphere();
      return m;
    }
    /** A line of text standing in the scene, `size` tall. */
    function sign(text, { size = 0.2, color = "--text", weight = 650, align = "center" } = {}) {
      const px = 96, c = document.createElement("canvas"), x = c.getContext("2d");
      const font = `${weight} ${px}px system-ui, -apple-system, "Segoe UI", sans-serif`;
      x.font = font;
      c.width = Math.ceil(x.measureText(text).width) + 8;
      c.height = Math.ceil(px * 1.3);
      x.font = font;
      x.fillStyle = `#${colour(color).getHexString()}`;
      x.textBaseline = "middle";
      x.fillText(text, 4, c.height / 2);
      const h = size * 1.3, w = (h * c.width) / c.height;
      const m = mesh(
        new THREE.PlaneGeometry(w, h),
        new THREE.MeshBasicMaterial({ map: texture(c), transparent: true, side: THREE.DoubleSide, depthWrite: false }),
      );
      m.position.x = { left: w / 2, center: 0, right: -w / 2 }[align];
      return group(m);
    }
    function group(...children) {
      const g = new THREE.Group();
      g.add(...children);
      return g;
    }
    return { THREE, colour, texture, picture, board, pane, blocks, sign, group };
  }

  window.stage3d = function stage3d({
    parts, pin = {}, states, floor,
    canvas = document.getElementById("stage"), pins = document.getElementById("pins"), clear = document.querySelector(".panel"),
  }) {
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    } catch (_) {
      renderer = null; // no WebGL here: the pins become a plain row of buttons and the panel still tells the story
      document.documentElement.classList.add("no-3d");
    }

    let pose = null; // what is on screen now
    let frame = 0;
    const wake = () => { frame ||= requestAnimationFrame(tick); };
    const kit = makeKit(() => pose && wake());
    const things = renderer ? parts(kit) : Object.fromEntries(Object.keys(pin).map((n) => [n, null]));
    const names = Object.keys(things);
    const pinsOf = (state) => Object.fromEntries(
      Object.entries(states[state].pins ?? {}).map(([n, p]) => [n, typeof p === "string" ? { go: p } : p]),
    );
    for (const [key, s] of Object.entries(states)) {
      for (const n of [...Object.keys(s.place ?? {}), ...(s.lit ?? []), ...Object.keys(s.pins ?? {})]) {
        // Without WebGL the parts are never built, so only those with a pin are known.
        if (renderer && !(n in things)) throw new Error(`stage3d: state "${key}" names an unknown part "${n}"`);
      }
      for (const { go: next } of Object.values(pinsOf(key))) {
        if (!(next in states)) throw new Error(`stage3d: a pin in state "${key}" leads to no state "${next}"`);
      }
    }

    // --- pins: real buttons, so a snapshot can name them, a tab key can reach them, a click can hit them
    const buttons = {};
    let current = null;
    let shown = {}; // the current state's pins
    for (const name of Object.keys(pin)) {
      const b = document.createElement("button");
      b.className = "pin";
      if (pin[name].hue) b.style.setProperty("--hue", pin[name].hue);
      b.append(document.createElement("span"));
      pins.append(b);
      buttons[name] = b;
    }
    const reset = document.createElement("button");
    reset.className = "reset-view";
    reset.textContent = "Reset view";
    reset.hidden = true;
    reset.addEventListener("click", () => show(current));
    pins.append(reset);

    function dressPins(state) {
      shown = pinsOf(state);
      for (const [name, b] of Object.entries(buttons)) {
        const p = shown[name];
        b.hidden = p === undefined;
        const text = p?.text ?? pin[name].text;
        b.firstChild.textContent = text;
        b.setAttribute("aria-label", text);
        // A pin that says something else ("Take it apart") is a step, not a part to ask about.
        if (p?.text) delete b.dataset.part;
        else b.dataset.part = name;
        if (p) b.dataset.go = p.go; // stage.js follows it, and in a tour so does the voice
        b.classList.toggle("dim", Boolean(states[state].lit) && !states[state].lit.includes(name));
      }
    }
    document.addEventListener("stage:state", ({ detail }) => show(detail));
    if (!renderer) return { show };

    // --- scene
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(LENS, 1, 0.1, 200);
    scene.add(new THREE.HemisphereLight("#ffffff", "#d8d2c6", 2.1));
    const sun = new THREE.DirectionalLight("#fffaf0", 1.9);
    sun.position.set(-4, 10, -5); // from behind, so shadows fall towards the viewer and ground the parts
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.radius = 7;
    sun.shadow.bias = -0.0004;
    Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 1, far: 34 });
    scene.add(sun);
    if (floor !== undefined) {
      const ground = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.ShadowMaterial({ color: "#3b2f1a", opacity: 0.2 }));
      ground.rotation.x = -Math.PI / 2;
      ground.position.y = floor;
      ground.receiveShadow = true;
      scene.add(ground);
    }

    for (const name of names) {
      const o = things[name];
      o.traverse((m) => {
        m.userData.part = name;
        if (!m.material) return;
        m.userData.opacity = m.material.opacity;
        m.userData.glass = m.material.transparent;
        m.userData.shades = !m.userData.pane;
      });
      scene.add(o);
    }

    function setFade(o, fade, glass) {
      o.visible = fade > 0.01;
      o.traverse((m) => {
        if (!m.material) return;
        const seeThrough = m.userData.glass || fade < 0.999;
        if (m.material.transparent !== seeThrough) {
          m.material.transparent = seeThrough;
          m.material.needsUpdate = true;
        }
        m.material.opacity = m.userData.opacity * fade * (m.userData.pane ? glass : 1);
        m.castShadow = m.userData.shades && fade > 0.5; // a hint of a part has no weight
        if (m.userData.pane) m.visible = glass > 0.01;
      });
    }

    // --- poses: where the camera and every part are, as plain numbers that can be mixed
    const toOrbit = (eye, look) => {
      const s = new THREE.Spherical().setFromVector3(new THREE.Vector3(...eye).sub(new THREE.Vector3(...look)));
      return [s.radius, s.phi, s.theta];
    };
    function poseOf(state) {
      const s = states[state];
      const placed = {};
      for (const name of names) {
        const p = { ...REST, ...s.place?.[name] };
        if (s.lit && !s.lit.includes(name) && s.place?.[name]?.fade === undefined) p.fade = DIM;
        placed[name] = p;
      }
      return { orbit: toOrbit(s.eye, s.look), look: s.look, placed };
    }
    const travels = (a, b) => names.filter((name) => JSON.stringify(a.placed[name]) !== JSON.stringify(b.placed[name]));
    function between(a, b, ms, movers) {
      const stagger = Math.min(STAGGER_MS, SPREAD_MS / Math.max(movers.length, 1));
      const at = (delay) => ease(clamp((ms - delay) / (MOVE_MS - stagger * movers.length), 0, 1));
      const cam = ease(clamp(ms / MOVE_MS, 0, 1));
      const placed = {};
      names.forEach((name) => {
        const k = at(Math.max(movers.indexOf(name), 0) * stagger), p = a.placed[name], q = b.placed[name];
        placed[name] = { at: mixAll(p.at, q.at, k), turn: mixAll(p.turn, q.turn, k), size: mix(p.size, q.size, k), fade: mix(p.fade, q.fade, k), glass: mix(p.glass, q.glass, k) };
      });
      return { orbit: mixAll(a.orbit, b.orbit, cam), look: mixAll(a.look, b.look, cam), placed };
    }

    let move = null; // { from, to, start } while travelling
    let turned = [0, 0]; // the viewer's own drag, on top of the pose: [phi, theta]
    let drifting = null; // the start time of the slow sway a narrated tour adds
    const pulses = new Map(); // part -> start time

    const PULSE_MS = 700;
    function tick(now) {
      frame = 0;
      if (move) {
        const ms = now - move.start;
        pose = between(move.from, move.to, ms, move.movers);
        if (ms >= MOVE_MS) { pose = move.to; move = null; }
      }
      for (const [name, start] of pulses) if (now - start > PULSE_MS) pulses.delete(name);
      draw(now);
      if (move || pulses.size || drifting !== null) wake();
    }

    let view = { w: 1, h: 1, far: 1 };
    function measure() {
      const r = canvas.getBoundingClientRect();
      if (!r.width || !r.height) return;
      renderer.setSize(r.width, r.height, false);
      // Centre the scene in what the covering panel leaves free, beside it or above it.
      let dx = 0, dy = 0, w = r.width, h = r.height;
      const c = clear?.getBoundingClientRect();
      if (c && c.width && c.width < r.width * 0.7) {
        const left = c.left + c.width / 2 < r.left + r.width / 2;
        const taken = left ? c.right - r.left : r.right - c.left;
        w -= taken;
        dx = (left ? -taken : taken) / 2;
      } else if (c && c.height && c.top < r.bottom) {
        const taken = r.bottom - c.top;
        h -= taken;
        dy = taken / 2;
      }
      const person = document.querySelector(".demo-character")?.getBoundingClientRect(); // character.js
      let back = 1; // a scene keeps its place beside the words, with the character or without
      if (person?.width && person.top < r.bottom) {
        const taken = r.right - person.left;
        back = w / (w - taken);
        dx += taken / 2;
      }
      camera.aspect = r.width / r.height;
      camera.setViewOffset(r.width, r.height, dx, dy, r.width, r.height);
      view = { w: r.width, h: r.height, far: Math.max(1, (NARROWEST * h) / w) * (r.height / h) * back };
    }

    const swayAt = (now) => (drifting === null ? 0 : Math.sin((now - drifting) / 2600) * 0.06);

    function draw(now = performance.now()) {
      const [radius, phi, theta] = pose.orbit;
      camera.position
        .setFromSphericalCoords(radius * view.far, clamp(phi + turned[0], 0.15, 1.62), theta + turned[1] + swayAt(now))
        .add(new THREE.Vector3(...pose.look));
      camera.lookAt(...pose.look);
      for (const name of names) {
        const o = things[name], p = pose.placed[name];
        const beat = pulses.has(name) ? Math.sin(Math.PI * clamp((now - pulses.get(name)) / PULSE_MS, 0, 1)) : 0;
        o.position.set(...p.at);
        o.rotation.set(...p.turn);
        o.scale.setScalar(p.size * (1 + 0.05 * beat));
        setFade(o, p.fade, p.glass);
      }
      scene.updateMatrixWorld();
      renderer.render(scene, camera);
      placePins();
    }

    function placePins() {
      const v = new THREE.Vector3();
      for (const [name, b] of Object.entries(buttons)) {
        if (b.hidden) continue;
        v.set(...(shown[name].at ?? pin[name].at ?? [0, 0, 0]));
        things[name].localToWorld(v).project(camera);
        const x = clamp(((v.x + 1) / 2) * view.w, 18, view.w - 18);
        const y = clamp(((1 - v.y) / 2) * view.h - PIN_LIFT_PX, 18, view.h - 18);
        b.style.zIndex = Math.round(x); // names run to the right, so the next dot must lie over them
        b.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`;
      }
    }

    function show(state) {
      if (!states[state]) throw new Error(`stage3d: no state "${state}"`);
      if (!renderer) return dressPins(state);
      const first = pose === null;
      current = state;
      dressPins(state);
      const to = poseOf(state);
      if (first || still.matches) {
        pose = to;
        move = null;
        turned = [0, 0];
      } else {
        const from = { ...pose, orbit: [pose.orbit[0], pose.orbit[1] + turned[0], pose.orbit[2] + turned[1]] };
        turned = [0, 0];
        // The short way round, wherever the viewer had turned it.
        const spin = to.orbit[2] - from.orbit[2];
        from.orbit[2] += Math.round(spin / (2 * Math.PI)) * 2 * Math.PI;
        move = { from, to, movers: travels(from, to), start: performance.now() };
      }
      reset.hidden = true;
      wake();
    }

    // --- the viewer's hand: drag to look around, click a part as well as its pin
    const ray = new THREE.Raycaster();
    function partAt(e) {
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), camera);
      const solid = names.filter((n) => things[n].visible && buttons[n] && !buttons[n].hidden).map((n) => things[n]);
      return ray.intersectObjects(solid, true)[0]?.object.userData.part;
    }
    let grab = null;
    canvas.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      grab = { x: e.clientX, y: e.clientY, turned, far: 0 };
      canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!grab) {
        if (e.pointerType === "mouse" && !move) canvas.style.cursor = partAt(e) ? "pointer" : "grab";
        return;
      }
      const dx = e.clientX - grab.x, dy = e.clientY - grab.y;
      grab.far = Math.max(grab.far, Math.hypot(dx, dy));
      if (grab.far < 5) return;
      canvas.style.cursor = "grabbing";
      turned = [clamp(grab.turned[0] - dy * 0.005, -1.2, 1.2), grab.turned[1] - dx * 0.006];
      reset.hidden = false;
      wake();
    });
    const release = (e) => {
      const clicked = grab && grab.far < 5 && e.type === "pointerup" ? partAt(e) : null;
      grab = null;
      canvas.style.cursor = "grab";
      if (clicked) buttons[clicked].click();
    };
    canvas.addEventListener("pointerup", release);
    canvas.addEventListener("pointercancel", release);

    new ResizeObserver(() => { measure(); if (pose) draw(); }).observe(canvas);
    canvas.addEventListener("webglcontextrestored", () => pose && draw());
    measure();

    /** Nods a part when the voice names it. */
    document.addEventListener("tour:part", ({ detail: name }) => {
      if (!things[name] || still.matches) return;
      pulses.set(name, performance.now());
      wake();
    });
    /** A slow sway while a tour speaks. A recording never turns it on: it would never be still. */
    document.addEventListener("tour:speaking", ({ detail: on }) => {
      if (still.matches || on === (drifting !== null)) return;
      if (!on) turned = [turned[0], turned[1] + swayAt(performance.now())]; // a pause keeps the angle
      drifting = on ? performance.now() : null;
      wake();
    });

    return { show };
  };
})();
