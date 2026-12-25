/*
 * Stage check for /product-demo:report. Inject as a classic script in the recording browser, at
 * the recording size, then call __stageCheck(). It visits every state the page lists in
 * <body data-states="..."> and reports what would spoil a recording. The rules, and why each
 * exists, are in references/stage-page.md.
 *
 *   __stageCheck(each) -> { ok, viewport: [w, h], states: [...], problems: [{ rule, detail, states: [...] }] }
 *   each(state, moving), optional, is awaited twice per state: on the way there and once it is checked.
 *   scripts/check_page.mjs takes its pictures there.
 */
(() => {
  const BAND = 0.2; // the subtitle band (GLOSSARY.md): the bottom share of the frame subtitles cover
  const MIN_TARGET_PX = 28; // the click ripple's core is 24 px; a smaller target disappears under it
  const SETTLE_MS = 1500; // a click's answer must be over before the next action could start
  const ON_THE_WAY_MS = 300; // when things that cross or cover each other in passing do so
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
  // What a viewer reads on a target; it can stand outside the target's own box, as a pin's name does.
  const labelsOf = (el) => [...el.querySelectorAll("*")].filter((n) => visible(n) && [...n.childNodes].some((c) => c.nodeType === 3 && c.data.trim())).map((n) => n.getBoundingClientRect());
  const collide = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 4 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 4;
  // Boxes also meet where a button stands on a clickable card, so ask what a viewer sees where they do.
  const onTop = (a, b) => document.elementFromPoint((Math.max(a.left, b.left) + Math.min(a.right, b.right)) / 2, (Math.max(a.top, b.top) + Math.min(a.bottom, b.bottom)) / 2)?.closest(CLICKABLE);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // The card a text sits in, unless something on the way there was placed freely and may hang out of it on purpose.
  function cardOf(el) {
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (n !== el && (s.backgroundColor !== "rgba(0, 0, 0, 0)" || parseFloat(s.borderTopWidth) > 0 || s.overflowY === "hidden")) return n;
      if (s.position === "absolute" || s.position === "fixed" || n instanceof SVGElement) return null;
    }
    return null;
  }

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

    for (const el of ownTextElements()) {
      const card = !inOverlay(el) && visible(el) && cardOf(el);
      if (!card || !visible(card)) continue;
      const text = el.getBoundingClientRect(), box = card.getBoundingClientRect();
      const foldedAway = getComputedStyle(card).overflowY === "hidden" && text.top >= box.bottom - 3;
      if (!foldedAway && (text.bottom > box.bottom + 3 || text.right > box.right + 3)) add("fits", `"${nameOf(el).slice(0, 50)}" runs out of its box`);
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

    const names = new Map(), labels = [], targets = [];
    const presenter = document.querySelector(".demo-character")?.getBoundingClientRect();
    for (const el of document.querySelectorAll(CLICKABLE)) {
      if (inOverlay(el) || !visible(el)) continue;
      const name = nameOf(el);
      if (!name) add("named-targets", `a clickable <${el.tagName.toLowerCase()}> has no name`);
      else names.set(name, (names.get(name) ?? 0) + 1);
      const r = el.getBoundingClientRect();
      targets.push({ el, box: r });
      if (presenter?.width && [r, ...labelsOf(el)].some((box) => collide(presenter, box))) add("presenter", `${describe(el)} is under the 3D character`);
      if (Math.min(r.width, r.height) < MIN_TARGET_PX) {
        add("target-size", `${describe(el)} is ${Math.round(r.width)}x${Math.round(r.height)} px, under ${MIN_TARGET_PX}`);
      }
      for (const box of labelsOf(el)) {
        if (box.left < -1 || box.top < -1 || box.right > innerWidth + 1) add("readable", `the name on ${describe(el)} is cut off by the window's edge`);
        const other = labels.find((l) => l.el !== el && collide(l.box, box));
        if (other) add("readable", `the names on ${describe(other.el)} and ${describe(el)} overlap`);
        labels.push({ el, box });
      }
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (!hit) add("reachable", `${describe(el)} has its centre outside the window`);
      else if (!el.contains(hit)) add("reachable", `${describe(el)} ${hit.contains(el) ? "is cut off, hollow or takes no clicks at its centre" : `is covered by ${describe(hit)}`}`);
    }
    for (const { el, box } of labels) {
      const over = targets.find((t) => t.el !== el && collide(t.box, box) && onTop(t.box, box) === t.el);
      if (over) add("readable", `${describe(over.el)} covers the name on ${describe(el)}`);
    }
    for (const [name, n] of names) if (n > 1) add("named-targets", `${n} clickable elements are named "${name.slice(0, 50)}"`);
  }

  window.__stageCheck = async (each = () => {}) => {
    const states = (document.body.dataset.states ?? "").split(/\s+/).filter(Boolean);
    const problems = [];
    if (!states.length) problems.push({ rule: "states", detail: "<body> has no data-states list", states: [] });
    const home = location.hash;
    for (const state of states) {
      location.hash = state;
      await sleep(ON_THE_WAY_MS);
      await each(state, true);
      await sleep(SETTLE_MS - ON_THE_WAY_MS);
      await checkState(state, problems);
      await each(state, false);
    }
    location.hash = home;
    return { ok: problems.length === 0, viewport: [innerWidth, innerHeight], states, problems };
  };
  return "stage check installed";
})();
