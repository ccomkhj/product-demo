/*
 * What every stage page shares, flat or 3D. The URL hash is the only state, so a scene, a link, a click and
 * a tour all lead to the same view. Load it last; the page is then written in markup alone:
 *
 *   <body data-states="step=0 step=1 part=x">   every state; the body also gets data-state="<the current one>" for CSS
 *   <nav class="steps"></nav>                   filled with a button per step=, named after its panel's heading
 *   <div id="words"></div>                      shows the state's <template data-panel="step=0">; each state needs one
 *   data-go="step=1"      a click leads there: the reveal, on the thing it explains
 *   data-part="x"         a part a tour's viewer can ask about, and the voice can point out
 *   data-on="step=1 ..."  the states an element is what the claim is about: it gets .on, the others .dim
 *   data-in="step=1 ..."  the states an element is there at all: elsewhere it gets .out
 *
 * It announces each state as "stage:state" on the document, for a figure drawn by a script (stage-3d.js).
 */
(() => {
  const STATES = (document.body.dataset.states ?? "").split(/\s+/).filter(Boolean);
  const STEPS = STATES.filter((s) => s.startsWith("step="));
  const all = (selector) => [...document.querySelectorAll(selector)];
  const listed = (value) => value.split(/\s+/).filter(Boolean);

  // A page that names a state it doesn't have would show its first one instead, in the middle of a take.
  const panels = Object.fromEntries(all("template[data-panel]").map((t) => [t.dataset.panel, t.content]));
  for (const s of STATES) if (!panels[s]) throw new Error(`stage: no <template data-panel="${s}">`);
  for (const key of ["go", "on", "in"]) {
    for (const el of all(`[data-${key}]`)) {
      const unknown = listed(el.dataset[key]).find((s) => !STATES.includes(s));
      if (unknown) throw new Error(`stage: data-${key}="${el.dataset[key]}" names no state in data-states: ${unknown}`);
    }
  }

  const steps = document.querySelector(".steps");
  steps?.setAttribute("aria-label", "Steps");
  steps?.append(...STEPS.map((state, i) => {
    const b = document.createElement("button");
    b.dataset.go = state;
    b.textContent = i + 1;
    b.setAttribute("aria-label", `Step ${i + 1}: ${panels[state].querySelector("h2")?.textContent.trim() ?? state}`);
    return b;
  }));

  const current = () => {
    const asked = decodeURIComponent(location.hash.slice(1));
    return STATES.includes(asked) ? asked : STATES[0];
  };
  function show() {
    const state = current();
    document.body.dataset.state = state;
    for (const b of all(".steps button")) b.setAttribute("aria-pressed", String(b.dataset.go === state));
    const parts = all("[data-on]"), on = (el) => listed(el.dataset.on).includes(state);
    const some = parts.some(on); // a state about nothing in particular, such as an overview, dims nothing
    for (const el of parts) {
      el.classList.toggle("on", on(el));
      el.classList.toggle("dim", some && !on(el));
    }
    for (const el of all("[data-in]")) el.classList.toggle("out", !listed(el.dataset.in).includes(state));
    document.getElementById("words").replaceChildren(panels[state].cloneNode(true));
    document.dispatchEvent(new CustomEvent("stage:state", { detail: state }));
  }

  addEventListener("hashchange", show);
  document.addEventListener("click", (e) => {
    const go = e.target.closest?.("[data-go]")?.dataset.go;
    if (go) location.hash = go;
  });
  addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches?.("[role=button]")) return e.target.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (by) location.hash = STEPS[Math.min(STEPS.length - 1, Math.max(0, STEPS.indexOf(current()) + by))];
  });
  show();
})();
