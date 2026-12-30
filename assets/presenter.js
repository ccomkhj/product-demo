/*
 * What the presenters of a stage page have in common, the 3D character (character.js) and the doodle (doodle.js):
 * they know nothing of the figure, and listen on the document to what a tour (tour-player.js) and a film (film.js) say:
 *   tour:speaking  true or false   it moves only while the voice speaks: a page at rest must be still
 *   tour:voice     0 to 1          how loud the voice is now, which opens the mouth
 *   tour:aim       a move or null  what the voice is about to name: { part } or { state }, and the spec's words for it
 *                                  in { target }. The arm goes to the [data-part] or [data-go] on show and follows it;
 *                                  that element has .aimed meanwhile
 * and they give the page .demo-character, the box they stand in, so a figure can keep clear of it.
 *
 *   const heard = presenter(wake)    { speaking, loud, aim, target }; wake() is called when there is something to do
 *   heard.follow()                   once a frame: the target may have gone, or have been held long enough
 */
window.presenter = (wake) => {
  const HOLD_S = 2.6; // how long it keeps pointing at a part nobody mentions again
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const heard = { speaking: false, loud: 0, aim: null, target: null, follow };

  /** The element a move is about: the one its words name, else the first on show. */
  function find({ part, state, target: words = "" }) {
    const all = [...document.querySelectorAll(part ? `[data-part="${CSS.escape(part)}"]` : `[data-go="${CSS.escape(state)}"]`)].filter((e) => e.getClientRects().length);
    const named = (e) => { const name = (e.getAttribute("aria-label") ?? e.textContent).trim().toLowerCase(); return words.toLowerCase().includes(name) ? name.length : 0; };
    const step = (e) => (e.closest(".steps") ? 1 : 0); // the row of step numbers leads everywhere, so it is the last guess
    return all.sort((a, b) => named(b) - named(a) || step(a) - step(b))[0] ?? null;
  }
  function follow() {
    const { target } = heard;
    if (heard.aim && performance.now() / 1000 - heard.aim.since > HOLD_S) heard.aim = null;
    const on = heard.aim && target && target.isConnected && target.getClientRects().length ? target : heard.aim && find(heard.aim.move);
    if (on === target) return;
    target?.classList.remove("aimed");
    on?.classList.add("aimed");
    heard.target = on || null;
  }

  document.addEventListener("tour:speaking", ({ detail }) => {
    if (still.matches) return;
    heard.speaking = detail;
    if (!detail) { heard.loud = 0; heard.aim = null; }
    wake();
  });
  document.addEventListener("tour:voice", ({ detail }) => { if (heard.speaking) heard.loud = detail; });
  document.addEventListener("tour:aim", ({ detail }) => {
    heard.target?.classList.remove("aimed");
    heard.target = null;
    heard.aim = detail && !still.matches ? { move: detail, since: performance.now() / 1000 } : null; // it may come just before the voice
    follow();
    if (heard.aim) wake();
  });
  return heard;
};
