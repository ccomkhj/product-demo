// Run with: node --test tests/overlay/*.test.mjs
// What a listener can do with a tour: play it, interrupt it, answer it and move around in it.
import assert from "node:assert/strict";
import { after, before, beforeEach, describe, test } from "node:test";
import { asset, chromePath, foldedSkeleton, startBrowser } from "./harness.mjs";

function silence(seconds, rate = 8000) {
  const size = Math.round(seconds * rate), b = Buffer.alloc(44 + size, 128);
  b.write("RIFF", 0); b.writeUInt32LE(36 + size, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16);
  b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate, 28);
  b.writeUInt16LE(1, 32); b.writeUInt16LE(8, 34); b.write("data", 36); b.writeUInt32LE(size, 40);
  return b.toString("base64");
}

// Two scenes of a second each and one aside, on a page that only shows its hash.
const TOUR = {
  title: "Fixture", fps: 30, voice: "0".repeat(12) + "z".repeat(12),
  scenes: [
    { id: "one", title: "One", start: 0, end: 1, state: "a", cues: [{ start: 0, text: "First." }],
      moves: [{ t: 0.4, aim: 0, state: "b", target: "Step b" }, { t: 0.7, aim: 0.2, part: "box", target: "the box" }] },
    { id: "two", title: "Two", start: 1.2, end: 2.2, state: "b", cues: [{ start: 1.2, text: "Second." }],
      moves: [{ t: 1.8, aim: 1.7, state: "c" }],
      ask: { t: 1.7, question: "Which one?", answer: ["box"], miss: "Not that one." } },
  ],
  asides: {
    box: { start: 2.4, end: 3, state: "a", cues: [{ start: 2.4, text: "About the box." }] },
    ball: { start: 2.4, end: 3, state: "a", cues: [{ start: 2.4, text: "About the ball." }] },
  },
};
const pageOf = (tour) => `<!doctype html><html><head><style>${asset("tour-player.css")}</style></head>
  <body data-states="a b c" style="margin:0"><button data-part="box">Box</button><button data-part="ball">Ball</button>
  <button data-go="c">Step c</button>
  <script>window.aims = []; window.voices = [];
    document.addEventListener("tour:aim", (e) => aims.push(e.detail)); document.addEventListener("tour:voice", (e) => voices.push(e.detail));
    window.heard = []; for (const t of ["tour:part", "tour:speaking"]) document.addEventListener(t, (e) => heard.push([t, e.detail]));
    document.querySelector("[data-go]").onclick = () => { location.hash = "c"; };</script>
  <script type="application/json" id="tour-data">${JSON.stringify(tour)}</script>
  <script type="text/plain" id="tour-audio">${silence(3.4)}</script><script>${asset("tour-player.js")}</script></body></html>`;

// A question on the very first words, which also name a part.
const EARLY = { ...TOUR, scenes: [{ ...TOUR.scenes[0], moves: [{ t: 0, aim: 0, part: "box" }], ask: { t: 0, question: "Which one?", answer: ["box"], miss: "No." } }, TOUR.scenes[1]] };

// The same player on each shipped skeleton: what a tour needs of a page must not hold for one figure only.
// The second scene is long, so a slow machine still clicks before the tour is over.
const SHIPPED = {
  title: "Shipped", fps: 30, voice: "",
  scenes: [
    { id: "one", title: "One", start: 0, end: 1, state: "step=0", cues: [{ start: 0, text: "First." }], moves: [{ t: 0.3, aim: 0, state: "step=1" }] },
    { id: "two", title: "Two", start: 1.2, end: 5.2, state: "step=1", cues: [{ start: 1.2, text: "Second." }], moves: [{ t: 1.9, aim: 1.8, state: "step=2" }],
      ask: { t: 1.8, question: "Which one?", answer: ["store"], miss: "Not that one." } },
  ],
  asides: { store: { start: 5.4, end: 6, state: "part=store", cues: [{ start: 5.4, text: "About the store." }] } },
};
const onSkeleton = (name) => foldedSkeleton(name).replace("</body>", () => `<style>${asset("tour-player.css")}</style>
  <script type="application/json" id="tour-data">${JSON.stringify(SHIPPED)}</script>
  <script type="text/plain" id="tour-audio">${silence(6.4)}</script><script>${asset("tour-player.js")}</script></body>`);

describe("tour player", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: { "/tour": pageOf(TOUR), "/early": pageOf(EARLY), "/2d": onSkeleton("stage-2d.html"), "/3d": onSkeleton("stage-3d.html") } });
    tab = browser.page;
  });
  after(() => browser?.close());
  beforeEach(() => tab.goto("/tour"));

  const state = () => tab.eval(`({ mode: document.querySelector(".tour").dataset.mode, hash: location.hash,
    says: document.querySelector(".tour-caption").textContent })`);
  // Waits in the page, so a slow CI runner delays the test instead of failing it.
  const until = (condition) => tab.eval(`new Promise((done, fail) => { const t0 = Date.now(); const look = () => {
    const mode = document.querySelector(".tour").dataset.mode, says = document.querySelector(".tour-caption").textContent, hash = location.hash;
    if (${condition}) done(true); else if (Date.now() - t0 > 8000) fail(new Error("never: ${condition.replaceAll('"', "'")}, at " + mode + " " + hash + " " + says));
    else setTimeout(look, 10); }; look(); })`);
  const press = (text) => tab.eval(`[...document.querySelectorAll("button")].find((b) => (b.ariaLabel || b.textContent).includes(${JSON.stringify(text)})).click()`);

  test("waits for the viewer, then moves the page with the voice and names its parts", async () => {
    assert.equal((await state()).mode, "idle");
    await press("Play the tour");
    await until('hash === "#a" && says === "First."');
    await until('hash === "#b"');
    await until('says === "Second."');

    const heard = await tab.eval("heard");
    assert.deepEqual(heard.slice(0, 2), [["tour:speaking", true], ["tour:part", "box"]]);
  });

  test("tells the page how loud the voice is and what it is about to name", async () => {
    await press("Play the tour");
    await until('mode === "ask"');

    const voices = await tab.eval("voices");
    assert.equal(Math.min(...voices), 0);
    assert.equal(Math.max(...voices), 1);
    const aims = (await tab.eval("aims")).filter(Boolean);
    assert.deepEqual(aims.map((m) => m.part ?? m.state), ["b", "box"]); // not yet what the question asks for
    assert.equal(aims[1].target, "the box");
  });

  test("a question stops the voice until the right part is clicked", async () => {
    await press("Go to: Two");
    await until('mode === "ask"');
    assert.equal((await state()).says, "Which one?");
    await press("Ball");
    assert.deepEqual(await state(), { mode: "ask", hash: "#b", says: "Not that one." });
    await press("Box");
    await until('hash === "#c"');
    await until('mode === "done"');
  });

  test("a viewer who doesn't want to guess can be shown", async () => {
    await press("Go to: Two");
    await until('mode === "ask"');
    await press("Show me");
    await until('mode === "done" && hash === "#c"');
  });

  test("clicking a part interrupts with its aside, and the tour goes on where it was", async () => {
    await press("Go to: Two");
    await until('says === "Second."');
    await press("Ball");
    await until('mode === "aside" && hash === "#a" && says === "About the ball."');
    await until('mode === "idle"');
    await press("Back to the tour");
    await until('mode === "tour" && hash === "#b" && says === "Second."');
  });

  test("a button under the viewer's finger stays the same button while the voice speaks", async () => {
    await press("Go to: Two");
    await until('says === "Second."');
    await press("Ball");
    // A real click is a press and a release on one element; a button replaced in between gets neither.
    const kept = await tab.eval(`new Promise((done) => { const look = () => {
      const b = document.querySelector(".tour-actions button");
      if (document.querySelector(".tour").dataset.mode !== "aside" || !b) return setTimeout(look, 10);
      let frames = 5;
      const wait = () => (frames-- ? requestAnimationFrame(wait) : done(b.isConnected));
      wait();
    }; look(); })`);
    assert.equal(kept, true);
  });

  test("a question on the opening words is asked once, and names its part when the voice goes on", async () => {
    await tab.goto("/early");
    await press("Play the tour");
    await until('mode === "ask"');
    await press("Show me");
    await until('mode === "tour" && says === "First."');
    assert.ok((await tab.eval("heard")).some(([type, part]) => type === "tour:part" && part === "box"));
    await until('says === "Second."');
  });

  test("a step on the page takes the voice along while the tour plays, and only the view before it", async () => {
    await press("Step c");
    assert.deepEqual([(await state()).mode, (await state()).hash], ["idle", "#c"]);
    await press("Play the tour");
    await until('says === "First."');
    await press("Step c");
    await until('says === "Second."');
  });

  for (const path of ["/2d", "/3d"]) {
    test(`the shipped ${path.slice(1)} skeleton can be asked about, answered and stepped through`, async () => {
      const part = (name) => tab.eval(`document.querySelector('[data-part="${name}"]').click()`);
      await tab.goto(path);
      assert.equal((await state()).says.startsWith("Drag"), path === "/3d", "only a 3D figure can be turned");
      await part("store");
      await until('mode === "aside" && hash === "#part=store" && says === "About the store."');
      await press("Go to: Two");
      await until('mode === "ask"');
      await part("sender");
      assert.equal((await state()).says, "Not that one.");
      await part("store");
      await until('hash === "#step=2"');
      await tab.eval(`document.querySelector('.steps [data-go="step=0"]').click()`);
      await until('says === "First."');
    });
  }

  for (const path of ["/2d", "/3d"]) {
    test(`a part nobody wrote an aside for takes the voice to its step on the ${path.slice(1)} skeleton`, async () => {
      await tab.goto(path);
      await press("Go to: Two");
      const says = await tab.eval(`new Promise((done) => { const caption = document.querySelector(".tour-caption"); const look = () => {
        if (caption.textContent !== "Second.") return setTimeout(look, 10);
        document.querySelector('[data-part="sender"]').click();
        setTimeout(() => done(caption.textContent), 200);
      }; look(); })`);
      assert.equal(says, "First.");
    });
  }

  test("space pauses and arrows change chapter", async () => {
    await press("Play the tour");
    await until('says === "First."');
    await tab.key(" ", { code: "Space", keyCode: 32, text: " " });
    await tab.eval("new Promise((r) => setTimeout(r, 60))");
    assert.deepEqual((await tab.eval("heard")).at(-1), ["tour:speaking", false]);
    await tab.key("ArrowRight", { keyCode: 39 });
    await until('says === "Second."');
  });
});
