// Run with: node --test tests/overlay/*.test.mjs
// The stage check must pass the skeleton it ships with and name each rule a page breaks.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, describe, test } from "node:test";
import { chromePath, startBrowser } from "./harness.mjs";

const asset = (name) => readFileSync(new URL(`../../assets/${name}`, import.meta.url), "utf8");
const CHECK = asset("stage-check.js");
const SKELETON = asset("stage-page.html");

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
    assert.deepEqual(result.states, ["step=0", "step=1", "step=2"]);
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

  test("a click target under something else is reported with what covers it", async () => {
    const result = await check("/covered");

    assert.deepEqual(rules(result), ["reachable"]);
    assert.match(result.problems[0].detail, /"Under" is covered by .*"On top"/);
  });

  test("unnamed, duplicate and tiny click targets are each reported", async () => {
    const result = await check("/targets");

    assert.deepEqual(rules(result), ["named-targets", "target-size"]);
    assert.ok(result.problems.some((p) => /has no name/.test(p.detail)));
    assert.ok(result.problems.some((p) => /2 clickable elements are named "Next"/.test(p.detail)));
  });
});
