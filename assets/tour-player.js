/*
 * Turns a stage page into a tour a viewer can listen to and interrupt. scripts/tour.py puts this file,
 * the narration and its timing into a copy of the page; the recorded page never has it.
 *
 * It needs three things of the page: a view for each URL hash, data-go="<hash>" on what leads to
 * a step, and data-part="<name>" on what can be asked about. It announces "tour:part" (a part the
 * voice names), "tour:speaking" (true or false), "tour:voice" (its loudness, 0 to 1) and "tour:aim" (the move
 * the voice is about to make, or null) on the document, for a page that wants to react.
 */
(() => {
  const tour = JSON.parse(document.getElementById("tour-data").textContent);
  const { scenes, asides } = tour;
  const total = scenes.at(-1).end;
  const SPEEDS = [1, 1.25, 1.5];
  const RIGHT_MS = 1100; // long enough to read "Right" before the voice goes on

  const bytes = Uint8Array.from(atob(document.getElementById("tour-audio").textContent.trim()), (c) => c.charCodeAt(0));
  const audio = new Audio(URL.createObjectURL(new Blob([bytes], { type: "audio/mp4" })));
  audio.preload = "auto";

  // idle: nothing heard yet. tour, aside: speaking or paused. ask: waiting for the viewer. done: heard it all.
  let mode = "idle";
  let at = 0; // where the tour is, kept while an aside plays
  let last = 0; // the audio time of the previous tick, to notice what was passed
  let view = null; // the hash the tour last set, so it leaves the viewer's own choices alone
  let aside = null;
  let asking = null;
  const answered = new Set();

  // --- the bar, in the band the video keeps for its subtitles
  const el = (tag, cls, props = {}, ...children) => {
    const e = Object.assign(document.createElement(tag), props);
    if (cls) e.className = cls;
    e.append(...children);
    return e;
  };
  const clock = (s) => `${Math.floor(Math.round(s) / 60)}:${String(Math.round(s) % 60).padStart(2, "0")}`;
  const caption = el("p", "tour-caption", { ariaLive: "polite" });
  const actions = el("div", "tour-actions");
  const toggle = el("button", "tour-toggle", { type: "button", onclick: () => playOrPause() });
  const fills = scenes.map(() => el("i"));
  const chapters = el("div", "tour-chapters", {}, ...scenes.map((s, i) => {
    const b = el("button", "", { type: "button", title: s.title, ariaLabel: `Go to: ${s.title}`, onclick: () => jump(i) }, el("span", "", {}, fills[i]));
    b.style.flexGrow = s.end - s.start;
    return b;
  }));
  const time = el("span", "tour-time");
  const speed = el("button", "tour-speed", { type: "button", textContent: "1×", ariaLabel: "Speed 1×" });
  speed.onclick = () => {
    audio.playbackRate = SPEEDS[(SPEEDS.indexOf(audio.playbackRate) + 1) % SPEEDS.length];
    speed.textContent = `${audio.playbackRate}×`;
    speed.ariaLabel = `Speed ${audio.playbackRate}×`;
  };
  const full = el("button", "tour-full", { type: "button", textContent: "⛶", ariaLabel: "Full screen" });
  full.hidden = !document.fullscreenEnabled;
  full.onclick = () => (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
  const bar = el("div", "tour-bar", {}, toggle, chapters, time, speed, full);
  const band = el("section", "tour", { ariaLabel: "Narrated tour" }, el("div", "tour-say", {}, caption, actions), bar);
  document.body.append(band);

  const action = (text, onclick, main = false) => el("button", main ? "tour-main" : "tour-link", { type: "button", textContent: text, onclick });

  function paint() {
    const speaking = !audio.paused;
    band.dataset.mode = mode;
    toggle.textContent = speaking ? "❚❚" : "▶";
    toggle.ariaLabel = speaking ? "Pause" : "Play";
    scenes.forEach((s, i) => { fills[i].style.width = `${100 * Math.min(1, Math.max(0, (at - s.start) / (s.end - s.start)))}%`; });
    time.textContent = `${clock(at)} / ${clock(total)}`;
  }

  function say(text, ...buttons) {
    if (caption.textContent !== text) caption.textContent = text;
    // The voice calls this on every frame; a button replaced between press and release never gets the click.
    if (actions.textContent !== buttons.map((b) => b.textContent).join("")) actions.replaceChildren(...buttons);
  }

  const cueAt = (cues, t) => cues.findLast((c) => t >= c.start)?.text ?? "";
  function invite() {
    if (mode === "done") return say("That was the tour. Open any step and click a part to hear more.", action("Play it again", () => start(0), true));
    if (at > 0) return say("Look around as long as you like.", action("Back to the tour", () => start(at), true));
    say(`${document.querySelector(".stage3d canvas") ? "Drag to look around, or click" : "Click"} a part to hear about it.`, action(`▶  Play the tour (${clock(total)})`, () => start(0), true));
  }

  // --- the page
  function go(state) {
    view = state;
    history.replaceState(null, "", `#${state}`); // a tour must not fill the back button
    dispatchEvent(new HashChangeEvent("hashchange"));
  }
  const partButtons = (name) => document.querySelectorAll(`[data-part="${CSS.escape(name)}"]`);
  const announce = (what, detail) => document.dispatchEvent(new CustomEvent(`tour:${what}`, { detail }));
  const loudAt = (t) => parseInt(tour.voice[Math.floor(t * tour.fps)] ?? "0", 36) / 35;
  function name(part) {
    announce("part", part);
    for (const b of partButtons(part)) {
      b.classList.add("spoken");
      setTimeout(() => b.classList.remove("spoken"), 1600);
    }
  }

  // --- playing
  async function speak(from) {
    audio.currentTime = from;
    last = from - 0.001; // so a part named on the very first word is still ahead
    try {
      await audio.play();
    } catch (error) {
      if (error.name !== "AbortError") say(`This browser would not play the sound (${error.message}).`, action("Try again", () => speak(from), true));
    }
  }
  function start(from, afresh = mode === "done" || from === 0) {
    if (afresh) answered.clear();
    mode = "tour";
    aside = asking = null;
    view = null;
    announce("aim", null);
    at = from;
    clearPicks();
    say("");
    speak(from);
  }
  const jump = (i) => start(scenes[i].start);
  function playOrPause() {
    if (!audio.paused) return audio.pause();
    if (mode === "ask") return showMe();
    if (mode === "aside") return void audio.play();
    start(mode === "done" ? 0 : at);
  }

  function hear(part) {
    aside = asides[part];
    mode = "aside";
    go(aside.state);
    name(part);
    announce("aim", { part });
    say("");
    speak(aside.start);
  }

  function tick() {
    if (audio.paused) return;
    const t = audio.currentTime;
    announce("voice", loudAt(t));
    if (mode === "aside") {
      if (t >= aside.end) {
        mode = at >= total ? "done" : "idle";
        audio.pause();
        invite();
      } else say(cueAt(aside.cues, t), ...(at > 0 ? [action("Back to the tour", () => start(at))] : []));
    } else if (mode === "tour") {
      const scene = scenes.findLast((s) => t >= s.start) ?? scenes[0];
      at = Math.min(t, total);
      if (scene.ask && !answered.has(scene.id) && last <= scene.ask.t && t >= scene.ask.t) return ask(scene);
      // Before the view changes: afterwards the thing it is about may lead elsewhere.
      for (const m of scene.moves) if (last < m.aim && t >= m.aim) announce("aim", m);
      const state = scene.moves.findLast((m) => m.state && t >= m.t)?.state ?? scene.state;
      if (state !== view) go(state);
      for (const m of scene.moves) if (m.part && last < m.t && t >= m.t) name(m.part);
      say(cueAt(scene.cues, t));
      if (t >= total) {
        mode = "done";
        audio.pause();
        invite();
      }
    }
    last = t;
    paint();
  }
  // Frames for smooth moves while visible; timeupdate still comes when the tab is in the background.
  const frames = () => { tick(); if (!audio.paused) requestAnimationFrame(frames); };
  audio.addEventListener("timeupdate", tick);
  for (const type of ["play", "pause"]) {
    audio.addEventListener(type, () => {
      announce("speaking", !audio.paused);
      paint();
      if (!audio.paused) requestAnimationFrame(frames);
    });
  }

  // --- a question the viewer answers by clicking parts
  function clearPicks() {
    document.querySelectorAll("[data-part].picked").forEach((b) => b.classList.remove("picked"));
  }
  function ask(scene) {
    asking = { ...scene.ask, scene, left: new Set(scene.ask.answer) };
    mode = "ask";
    at = scene.ask.t;
    audio.pause();
    say(asking.question, action("Show me", showMe));
    paint();
  }
  function showMe() {
    if (!asking) return;
    answered.add(asking.scene.id);
    start(asking.t, false);
  }
  function pick(part, button) {
    if (!asking.answer.includes(part)) return say(asking.miss, action("Show me", showMe));
    button.classList.add("picked");
    announce("part", part);
    asking.left.delete(part);
    if (asking.left.size) return say(`Right. ${asking.left.size} more.`, action("Show me", showMe));
    say("Right.");
    const mine = asking;
    setTimeout(() => { if (asking === mine) showMe(); }, RIGHT_MS);
  }

  // --- the viewer interrupts: before the page's own handlers, which only know how to change the view
  document.addEventListener("click", (e) => {
    if (band.contains(e.target)) return;
    const part = e.target.closest?.("[data-part]");
    if (part && (mode === "ask" || asides[part.dataset.part])) {
      e.preventDefault();
      e.stopPropagation();
      if (mode === "ask") pick(part.dataset.part, part);
      else hear(part.dataset.part);
      return;
    }
    const step = e.target.closest?.("[data-go]")?.dataset.go;
    if (!step || mode === "idle" || mode === "done") return;
    const i = scenes.findIndex((s) => s.state === step || s.moves.some((m) => m.state === step));
    const lands = scenes.findIndex((s) => s.moves.some((m) => m.state === step));
    if (i < 0) return;
    e.preventDefault();
    e.stopPropagation();
    jump(lands < 0 ? i : lands);
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const onButton = e.target.closest?.("button");
    if (e.key === " " && !onButton) {
      e.preventDefault();
      playOrPause();
    } else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && mode !== "idle") {
      e.preventDefault();
      e.stopPropagation(); // the page would step its view; here the voice steps with it
      const now = scenes.findLastIndex((s) => at >= s.start);
      // Like a music player: back restarts the chapter, and goes one further when it only just began.
      const next = e.key === "ArrowRight" ? now + 1 : at - scenes[now].start > 2 ? now : now - 1;
      if (next < scenes.length) jump(Math.max(0, next));
    }
  }, true);

  invite();
  paint();
})();
