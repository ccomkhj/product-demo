// Run with: node --test tests/overlay/*.test.mjs
// The stage check must pass the skeleton it ships with and name each rule a page breaks.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { asset, chromePath, foldedSkeleton, startBrowser } from "./harness.mjs";

const CHECK = asset("stage-check.js");
const SKELETON = foldedSkeleton("stage-2d.html");

const page = (body, attrs = 'data-states="a"') =>
  `<!doctype html><html><body ${attrs} style="margin:0;height:100vh;overflow:hidden;font:16px sans-serif">${body}</body></html>`;

const BROKEN = {
  "/skeleton": SKELETON,
  "/no-states": page("<p>Text</p>", ""),
  "/scrolls": `<!doctype html><html><body data-states="a" style="margin:0"><div style="height:3000px">Tall</div></body></html>`,
  "/band": page(`<p style="position:absolute;bottom:10px">Under the subtitles</p>`),
  "/endless": page(`<style>@keyframes spin { to { transform: rotate(1turn); } }</style>
    <div style="width:40px;height:40px;animation:spin 1s linear infinite">Spinner</div>`),
  "/canvas-loop": page(`<canvas width="80" height="80"></canvas>
    <script>const draw = () => requestAnimationFrame(draw); draw();</script>`),
  "/covered": page(`<button style="width:80px;height:40px">Under</button>
    <div style="position:absolute;inset:0 auto auto 0;width:200px;height:100px;background:#fff">On top</div>`),
  "/clipped": page(`<div style="width:100px;height:60px;overflow:hidden"><button style="margin-top:80px;width:80px;height:40px">Clipped</button></div>`),
  "/dead": page(`<button style="width:80px;height:40px;pointer-events:none">Dead</button>`),
  "/cut-name": page(`<button style="position:absolute;right:4px;top:80px;width:40px;height:40px"><span style="position:absolute;left:0;white-space:nowrap">A name too long to fit</span></button>`),
  "/names-collide": page(`<button style="position:absolute;left:40px;top:80px;width:40px;height:40px"><span style="position:absolute;left:40px;white-space:nowrap">The cursor</span></button>
    <button style="position:absolute;left:120px;top:84px;width:40px;height:40px"><span>Page</span></button>`),
  "/on-a-card": page(`<div role="button" aria-label="Card" style="position:absolute;left:40px;top:80px;width:400px;height:200px"></div>
    <button style="position:absolute;left:80px;top:120px;width:120px;height:40px"><span>Details</span></button>`),
  "/name-covered": page(`<button style="position:absolute;left:40px;top:80px;width:40px;height:40px"><span style="position:absolute;left:40px;white-space:nowrap">The cursor</span></button>
    <button aria-label="Page" style="position:absolute;left:100px;top:80px;width:40px;height:40px"></button>`),
  "/own-presenter": page(`<div class="presenter"><button style="width:80px;height:40px">Slides</button></div>`),
  "/spills": page(`<div style="width:120px;height:40px;background:#fff"><p style="margin:0">Far more words than this card has room for</p></div>`),
  "/folded": page(`<div style="width:300px;height:40px;background:#fff;overflow:hidden"><p style="margin:0;height:40px">In view</p><p>Folded away</p></div>`),
  "/targets": page(`<button style="width:12px;height:12px;padding:0;border:0"></button>
    <button style="width:80px;height:40px">Next</button><button style="width:80px;height:40px">Next</button>`),
};

describe("stage check", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: BROKEN });
    tab = browser.page;
  });
  after(() => browser?.close());

  async function check(path) {
    await tab.goto(path);
    assert.equal(await tab.eval(CHECK), "stage check installed");
    return tab.eval("__stageCheck()");
  }
  const rules = (result) => [...new Set(result.problems.map((p) => p.rule))].sort();

  test("the skeleton passes in every state it lists and ends where it started", async () => {
    const result = await check("/skeleton#step=1");

    assert.deepEqual(result.problems, []);
    assert.equal(result.ok, true);
    assert.deepEqual(result.states, ["step=0", "step=1", "step=2", "part=store"]);
    assert.equal(await tab.eval("location.hash"), "#step=1");
  });

  test("a page that lists no states is refused", async () => {
    assert.deepEqual(rules(await check("/no-states")), ["states"]);
  });

  test("a page taller than the window breaks one-screen", async () => {
    assert.ok(rules(await check("/scrolls")).includes("one-screen"));
  });

  test("content in the bottom fifth breaks the band rule, named with its position", async () => {
    const result = await check("/band");

    assert.deepEqual(rules(result), ["band"]);
    assert.match(result.problems[0].detail, /Under the subtitles/);
  });

  test("an endless animation breaks settles", async () => {
    const result = await check("/endless");

    assert.deepEqual(rules(result), ["settles"]);
    assert.match(result.problems[0].detail, /endless animation/);
  });

  test("a canvas that never stops drawing breaks settles", async () => {
    const result = await check("/canvas-loop");

    assert.deepEqual(rules(result), ["settles"]);
    assert.match(result.problems[0].detail, /still draws/);
  });

  test("a button on a clickable card is fine, a target over another one's name is not", async () => {
    const covered = await check("/name-covered");

    assert.deepEqual((await check("/on-a-card")).problems.filter((p) => p.rule === "readable"), []);
    assert.deepEqual(covered.problems.map((p) => p.detail), ['<button> "Page" covers the name on <button> "The cursor"']);
  });

  test("a page may call something of its own a presenter", async () => {
    assert.deepEqual((await check("/own-presenter")).problems, []);
  });

  test("text that runs out of its card breaks fits, text folded away on purpose does not", async () => {
    const result = await check("/spills");

    assert.deepEqual(rules(result), ["fits"]);
    assert.match(result.problems[0].detail, /Far more words/);
    assert.deepEqual(rules(await check("/folded")), []);
  });

  test("every state is offered for a picture twice, on its way and at rest", async () => {
    await tab.goto("/skeleton#step=0");
    await tab.eval(CHECK);
    const seen = await tab.eval("{ const s = []; __stageCheck((state, moving) => s.push([state, moving])).then(() => s) }");

    assert.deepEqual(seen.slice(0, 4), [["step=0", true], ["step=0", false], ["step=1", true], ["step=1", false]]);
  });

  test("a click target under something else is reported with what covers it", async () => {
    const result = await check("/covered");

    assert.deepEqual(rules(result), ["reachable"]);
    assert.match(result.problems[0].detail, /"Under" is covered by .*"On top"/);
  });

  test("a click target that is cut off or takes no clicks is reported", async () => {
    for (const path of ["/clipped", "/dead"]) assert.deepEqual(rules(await check(path)), ["reachable"], path);
  });

  test("unnamed, duplicate and tiny click targets are each reported", async () => {
    const result = await check("/targets");

    assert.deepEqual(rules(result), ["named-targets", "target-size"]);
    assert.ok(result.problems.some((p) => /has no name/.test(p.detail)));
    assert.ok(result.problems.some((p) => /2 clickable elements are named "Next"/.test(p.detail)));
  });

  test("a target whose name leaves the window or runs into another name breaks readable", async () => {
    const cut = await check("/cut-name");
    assert.ok(cut.problems.some((p) => p.rule === "readable" && /cut off/.test(p.detail)), JSON.stringify(cut.problems));

    const collide = await check("/names-collide");
    assert.ok(collide.problems.some((p) => p.rule === "readable" && /overlap/.test(p.detail)), JSON.stringify(collide.problems));
  });
});
