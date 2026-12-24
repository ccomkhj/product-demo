// Run with: node --test tests/overlay/*.test.mjs
// The 3D skeleton must pass the stage check as shipped, and its pins must be what a take clicks.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { asset, chromePath, foldedSkeleton, startBrowser } from "./harness.mjs";

const SKELETON = foldedSkeleton("stage-3d.html");
const NO_WEBGL = SKELETON.replace("<head>", "<head><script>HTMLCanvasElement.prototype.getContext = () => null;</script>");

// The same page, with a part that has no pin of its own.
const UNPINNED = NO_WEBGL.replace(/^ +sender: \{ text: .*\n/m, "").replaceAll('sender: "step=0", ', "");

// The same page with thirty more parts that all move, listed before the store, which crosses the scene.
const CROWDED = SKELETON.replace("    return {\n      sender: card(", `    return {
      ...Object.fromEntries(Array.from({ length: 30 }, (_, i) => ["extra" + i, kit.board(.1, .1)])),
      sender: card(`)
  .replace('place: { ...place, sender: { ...place.sender, fade: 0 } }, lit: ["decider", "store"]', 'place: { ...place, store: { at: [-3, FLOOR, 0] } }, lit: ["store"]');

describe("3D stage page", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: { "/3d": SKELETON, "/flat": NO_WEBGL, "/unpinned": UNPINNED, "/crowded": CROWDED } });
    tab = browser.page;
  });
  after(() => browser?.close());

  // The same page with another hash is not a load, so leave it first.
  const open = async (path) => { await tab.goto("/"); await tab.goto(path); };
  const settle = () => tab.eval("new Promise((r) => setTimeout(r, 1400))");
  const centre = (name) =>
    tab.eval(`(() => { const r = document.querySelector('[aria-label="${name}"]').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);

  test("the skeleton passes the stage check in every state", async () => {
    await open("/3d#step=0");
    await tab.eval(asset("stage-check.js"));
    const result = await tab.eval("__stageCheck()");

    assert.deepEqual(result.problems, []);
    assert.deepEqual(result.states, ["step=0", "step=1", "step=2", "part=store"]);
  });

  test("clicking a pin goes to its state, and the pin follows its part there", async () => {
    await open("/3d#step=0");
    await settle();
    const before = await centre("Store");
    await tab.click(before.x, before.y);
    await settle();

    assert.equal(await tab.eval("location.hash"), "#step=2");
    assert.notDeepEqual(await centre("Store"), before);
    assert.equal(await tab.eval("document.querySelector('#words h2').textContent"), "Second claim");
  });

  test("clicking the part itself does what its pin does", async () => {
    await open("/3d#step=0");
    await settle();
    const pin = await centre("Decider");
    await tab.click(pin.x + 30, pin.y + 75);
    await settle();

    assert.equal(await tab.eval("location.hash"), "#step=1");
  });

  test("a state that names an unknown part fails at once", async () => {
    await open("/3d");
    const message = await tab.eval(`(() => { try {
      stage3d({ canvas: document.createElement("canvas"), pins: document.createElement("div"),
        parts: () => ({}), states: { a: { eye: [0, 0, 5], look: [0, 0, 0], lit: ["ghost"] } } });
    } catch (e) { return e.message; } })()`);

    assert.match(message, /state "a" names an unknown part "ghost"/);
  });

  test("a pin that leads to an unknown state fails at once", async () => {
    await open("/3d");
    const message = await tab.eval(`(() => { try {
      stage3d({ parts: (kit) => ({ box: kit.board(1, 1) }), pin: { box: { text: "Box" } },
        states: { a: { eye: [0, 0, 5], look: [0, 0, 0], pins: { box: "b" } } } });
    } catch (e) { return e.message; } })()`);

    assert.match(message, /state "a" leads to no state "b"/);
  });

  test("on a page with many parts each one still travels instead of jumping", async () => {
    await open("/crowded#step=0");
    await settle();
    const xs = await tab.eval(`new Promise((done) => {
      const pin = document.querySelector('[aria-label="Store"]'), xs = [], start = performance.now();
      const look = () => {
        xs.push(pin.getBoundingClientRect().left);
        performance.now() - start < 1400 ? requestAnimationFrame(look) : done(xs);
      };
      location.hash = "step=2";
      look();
    })`);

    const way = Math.abs(xs.at(-1) - xs[0]);
    const jump = Math.max(...xs.slice(1).map((x, i) => Math.abs(x - xs[i])));
    assert.ok(way > 100, `the store moves ${way} px`);
    assert.ok(jump < way * 0.4, `it jumps ${jump} of ${way} px between two frames`);
  });

  test("without WebGL the pins still lead through the story", async () => {
    await open("/flat#step=0");
    const pin = await centre("Decider");
    await tab.click(pin.x, pin.y);
    await settle();

    assert.equal(await tab.eval("document.querySelector('#words h2').textContent"), "First claim");
  });

  test("without WebGL a part that has no pin takes nothing from the story", async () => {
    assert.notEqual(UNPINNED, NO_WEBGL);
    await open("/unpinned#step=1");

    assert.equal(await tab.eval("document.querySelector('#words h2').textContent"), "First claim");
    assert.equal(await tab.eval("document.querySelectorAll('.pin:not([hidden])').length"), 2);
  });
});
