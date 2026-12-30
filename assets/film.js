/*
 * Plays a stage page for scripts/film.mjs, one video frame at a time. scripts/film.py puts it first in the page's
 * head, with the directions (#film-data), so the page's own scripts only ever see this clock: a frame that takes a
 * second to draw is still 1/30 s after the last. It says what a tour says (tour-player.js), and shows the views it shows.
 *
 *   await __film.open(frame)    everything ready to draw this frame
 *   await __film.draw(frame)    the page as it is at that moment of the video
 */
(() => {
  const BEFORE_MS = 5000; // the first view has settled long before the video starts
  const RUN_UP_S = 8; // a browser that starts in the middle plays this much first: a gesture is held for 3.4 s, then settles
  const realTimeout = window.setTimeout.bind(window);
  const sleep = (ms) => new Promise((r) => realTimeout(r, ms));

  let now = 0, id = 1, frames = new Map(), timers = new Map();
  performance.now = () => now;
  const epoch = 1.8e12;
  Date.now = () => epoch + now;
  window.requestAnimationFrame = (f) => (frames.set(id, f), id++);
  window.cancelAnimationFrame = (n) => frames.delete(n);
  window.setTimeout = (f, ms = 0, ...a) => (timers.set(id, { at: now + ms, run: () => f(...a) }), id++);
  window.clearTimeout = (n) => timers.delete(n);

  const born = new WeakMap();
  function moveStyles() { // CSS runs on the browser's clock, so each animation is held and set by hand
    for (const a of document.getAnimations()) {
      if (!born.has(a)) { born.set(a, now); a.pause(); }
      const t = now - born.get(a);
      if (t >= a.effect.getComputedTiming().endTime) a.finish();
      else a.currentTime = t;
    }
  }
  async function moveTo(ms, act = () => {}) {
    now = ms;
    act();
    for (;;) {
      const due = [...timers].filter(([, t]) => t.at <= now).sort(([, a], [, b]) => a.at - b.at)[0];
      if (!due) break;
      timers.delete(due[0]);
      due[1].run();
    }
    const run = [...frames.values()];
    frames.clear();
    for (const f of run) f(now);
    await sleep(0);
    moveStyles();
  }

  let film, view = null, last = -1;
  const say = (what, detail) => document.dispatchEvent(new CustomEvent(`tour:${what}`, { detail }));
  function direct(frame) {
    const t = frame / film.fps + 1e-6;
    const scene = film.scenes.findLast((s) => t >= s.start) ?? film.scenes[0];
    const moves = film.scenes.flatMap((s) => s.moves);
    for (const m of moves) if (last < m.aim && t >= m.aim) say("aim", m); // before the view changes, as in a tour
    const state = scene.moves.findLast((m) => m.state && t >= m.t)?.state ?? scene.state;
    if (state !== view) {
      view = state;
      history.replaceState(null, "", `#${state}`);
      dispatchEvent(new HashChangeEvent("hashchange"));
    }
    for (const m of moves) if (m.part && last < m.t && t >= m.t) say("part", m.part);
    say("voice", parseInt(film.voice[frame] ?? "0", 36) / 35);
    last = t;
  }
  const draw = (frame) => moveTo(BEFORE_MS + (1000 * frame) / film.fps, () => direct(frame));

  window.__film = {
    draw,
    async open(frame) {
      film = JSON.parse(document.getElementById("film-data").textContent);
      await Promise.all([...document.images].map((i) => i.decode().catch(() => {})));
      await window.__character?.ready;
      await sleep(50); // whoever waited for a picture has it now
      const from = Math.max(0, Math.round(frame - RUN_UP_S * film.fps));
      await moveTo(0, () => { view = film.scenes[0].state; history.replaceState(null, "", `#${view}`); dispatchEvent(new HashChangeEvent("hashchange")); });
      await moveTo(BEFORE_MS / 2);
      await moveTo(BEFORE_MS, () => say("speaking", true));
      last = from / film.fps - 1 / film.fps;
      for (let f = from; f < frame; f++) await draw(f);
      return Math.ceil(document.querySelector(".demo-character").getBoundingClientRect().width);
    },
  };
})();
