// Run with: node --test tests/overlay/*.test.mjs
// What a listener can do with a tour: play it, interrupt it, answer it and move around in it.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, beforeEach, describe, test } from "node:test";
import { chromePath, startBrowser } from "./harness.mjs";

const asset = (name) => readFileSync(new URL(`../../assets/${name}`, import.meta.url), "utf8");

function silence(seconds, rate = 8000) {
  const size = Math.round(seconds * rate), b = Buffer.alloc(44 + size, 128);
  b.write("RIFF", 0); b.writeUInt32LE(36 + size, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16);
  b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(rate, 24); b.writeUInt32LE(rate, 28);
  b.writeUInt16LE(1, 32); b.writeUInt16LE(8, 34); b.write("data", 36); b.writeUInt32LE(size, 40);
  return b.toString("base64");
}

// Two scenes of a second each and one aside, on a page that only shows its hash.
const TOUR = {
  title: "Fixture",
  scenes: [
    { id: "one", title: "One", start: 0, end: 1, state: "a", cues: [{ start: 0, text: "First." }],
      moves: [{ t: 0.4, state: "b" }, { t: 0.7, part: "box" }] },
    { id: "two", title: "Two", start: 1.2, end: 2.2, state: "b", cues: [{ start: 1.2, text: "Second." }],
      moves: [{ t: 1.8, state: "c" }],
      ask: { t: 1.7, question: "Which one?", answer: ["box"], miss: "Not that one." } },
  ],
  asides: {
    box: { start: 2.4, end: 3, state: "a", cues: [{ start: 2.4, text: "About the box." }] },
    ball: { start: 2.4, end: 3, state: "a", cues: [{ start: 2.4, text: "About the ball." }] },
  },
};
const PAGE = `<!doctype html><html><head><style>${asset("tour-player.css")}</style></head>
  <body data-states="a b c" style="margin:0"><button data-part="box">Box</button><button data-part="ball">Ball</button>
  <button data-go="c">Step c</button>
  <script>window.heard = []; for (const t of ["tour:part", "tour:speaking"]) document.addEventListener(t, (e) => heard.push([t, e.detail]));
    document.querySelector("[data-go]").onclick = () => { location.hash = "c"; };</script>
  <script type="application/json" id="tour-data">${JSON.stringify(TOUR)}</script>
  <script type="text/plain" id="tour-audio">${silence(3.4)}</script><script>${asset("tour-player.js")}</script></body></html>`;

describe("tour player", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: { "/tour": PAGE } });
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

  test("a step on the page takes the voice along while the tour plays, and only the view before it", async () => {
    await press("Step c");
    assert.deepEqual([(await state()).mode, (await state()).hash], ["idle", "#c"]);
    await press("Play the tour");
    await until('says === "First."');
    await press("Step c");
    await until('says === "Second."');
  });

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
