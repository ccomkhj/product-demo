/*
 * Stage check for /product-demo:report. Inject as a classic script in the recording browser, at
 * the recording size, then call __stageCheck(). It visits every state the page lists in
 * <body data-states="..."> and reports what would spoil a recording. The rules, and why each
 * exists, are in references/stage-page.md.
 *
 *   __stageCheck() -> { ok, viewport: [w, h], states: [...], problems: [{ rule, detail, states: [...] }] }
 */
(() => {
  const BAND = 0.2; // the subtitle band (GLOSSARY.md): the bottom share of the frame subtitles cover
  const MIN_TARGET_PX = 28; // the click ripple's core is 24 px; a smaller target disappears under it
  const SETTLE_MS = 1500; // a click's answer must be over before the next action could start
  const WATCH_MS = 250; // how long a settled page is watched for frames it still draws
  const CLICKABLE = "button, a[href], [role=button], [role=tab], [role=link]";

  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && +s.opacity > 0;
  };
  const inOverlay = (el) => el.closest("[data-demo-overlay]") !== null;
  const nameOf = (el) => (el.getAttribute("aria-label") || el.textContent || "").replace(/\s+/g, " ").trim();
  const describe = (el) => `<${el.tagName.toLowerCase()}> "${nameOf(el).slice(0, 50)}"`;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // A canvas moves without any animation the page could be asked about, but it has to ask for frames.
  let frames = 0;
  const nextFrame = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = (callback) => { frames += 1; return nextFrame(callback); };

  function ownTextElements() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const found = new Set();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (node.textContent.trim() && node.parentElement) found.add(node.parentElement);
    }
    return [...found, ...document.querySelectorAll("img, canvas, video")];
  }

  // A problem seen in several states is reported once, with the states it was seen in.
  async function checkState(state, problems) {
    const add = (rule, detail) => {
      const seen = problems.find((p) => p.rule === rule && p.detail === detail);
      if (seen) seen.states.push(state);
      else problems.push({ rule, detail, states: [state] });
    };
    const root = document.documentElement;
    if (root.scrollHeight > innerHeight + 1 || root.scrollWidth > innerWidth + 1) {
      add("one-screen", `the page is ${root.scrollWidth}x${root.scrollHeight}, the window ${innerWidth}x${innerHeight}`);
    }

    const limit = innerHeight * (1 - BAND);
    const low = ownTextElements().filter((el) => !inOverlay(el) && visible(el) && el.getBoundingClientRect().bottom > limit + 1);
    if (low.length) {
      const worst = low.reduce((a, b) => (a.getBoundingClientRect().bottom > b.getBoundingClientRect().bottom ? a : b));
      add("band", `${low.length} element(s) reach below ${Math.round(limit)} px, lowest ${describe(worst)} at ${Math.round(worst.getBoundingClientRect().bottom)} px`);
    }

    for (const a of document.getAnimations()) {
      const target = a.effect && a.effect.target;
      if (!target || inOverlay(target)) continue;
      if (a.effect.getComputedTiming().iterations === Infinity) add("settles", `endless animation on ${describe(target)}`);
      else if (a.playState === "running") add("settles", `still moving ${SETTLE_MS} ms after the state change: ${describe(target)}`);
    }

    frames = 0;
    await sleep(WATCH_MS);
    if (frames > 1) add("settles", `a script still draws ${SETTLE_MS} ms after the state change`);

    const names = new Map();
    for (const el of document.querySelectorAll(CLICKABLE)) {
      if (inOverlay(el) || !visible(el)) continue;
      const name = nameOf(el);
      if (!name) add("named-targets", `a clickable <${el.tagName.toLowerCase()}> has no name`);
      else names.set(name, (names.get(name) ?? 0) + 1);
      const r = el.getBoundingClientRect();
      if (Math.min(r.width, r.height) < MIN_TARGET_PX) {
        add("target-size", `${describe(el)} is ${Math.round(r.width)}x${Math.round(r.height)} px, under ${MIN_TARGET_PX}`);
      }
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!hit) add("reachable", `${describe(el)} has its centre outside the window`);
      else if (!el.contains(hit) && !hit.contains(el)) add("reachable", `${describe(el)} is covered by ${describe(hit)}`);
    }
    for (const [name, n] of names) if (n > 1) add("named-targets", `${n} clickable elements are named "${name.slice(0, 50)}"`);
  }

  window.__stageCheck = async () => {
    const states = (document.body.dataset.states ?? "").split(/\s+/).filter(Boolean);
    const problems = [];
    if (!states.length) problems.push({ rule: "states", detail: "<body> has no data-states list", states: [] });
    const home = location.hash;
    for (const state of states) {
      location.hash = state;
      await sleep(SETTLE_MS);
      await checkState(state, problems);
    }
    location.hash = home;
    return { ok: problems.length === 0, viewport: [innerWidth, innerHeight], states, problems };
  };
  return "stage check installed";
})();
