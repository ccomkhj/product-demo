// Run with: node --test tests/overlay/*.test.mjs
// The 3D character on the shipped 3D skeleton: it never spoils a page, and it shows what the voice names.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { asset, chromePath, foldedSkeleton, NEUTRAL_LOOK, startBrowser } from "./harness.mjs";

const PAGE = foldedSkeleton("stage-3d.html", NEUTRAL_LOOK);
const NO_WEBGL = PAGE.replace("<head>", "<head><script>HTMLCanvasElement.prototype.getContext = () => null;</script>");

describe("3D character", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: { "/3d": PAGE, "/alone": foldedSkeleton("stage-3d.html"), "/flat": NO_WEBGL } });
    tab = browser.page;
  });
  after(() => browser?.close());

  const drawn = () => tab.eval("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))"); // pins take their place with the first frame
  const open = async (path) => { await tab.goto("/"); await tab.goto(path); await drawn(); };
  const say = (what, detail) => tab.eval(`document.dispatchEvent(new CustomEvent("tour:${what}", { detail: ${JSON.stringify(detail)} }))`);
  const sleep = (ms) => tab.eval(`new Promise((r) => setTimeout(r, ${ms}))`);
  const lit = () => tab.eval('[...document.querySelectorAll(".aimed")].map((e) => e.getAttribute("aria-label"))');
  const framesAsked = () => tab.eval(`new Promise((done) => { let n = 0; const raf = window.requestAnimationFrame;
    window.requestAnimationFrame = (f) => (n++, raf(f)); setTimeout(() => { window.requestAnimationFrame = raf; done(n); }, 400); })`);

  test("the skeleton passes the stage check with the character on it", async () => {
    await open("/3d#step=0");
    await tab.eval(asset("stage-check.js"));

    assert.deepEqual((await tab.eval("__stageCheck()")).problems, []);
  });

  test("a target under the character is reported", async () => {
    await open("/3d#step=0");
    await tab.eval(asset("stage-check.js"));
    await tab.eval('document.body.insertAdjacentHTML("beforeend", "<button style=\\"position:fixed;right:5vw;top:60vh;width:40px;height:40px\\">Under</button>")');

    assert.ok((await tab.eval("__stageCheck()")).problems.some(({ rule }) => rule === "presenter"));
  });

  test("the scene makes room for it, and keeps its place beside the words", async () => {
    const pins = () => tab.eval('[...document.querySelectorAll(".pin")].filter((p) => !p.hidden).map((p) => p.getBoundingClientRect().left)');
    await open("/alone#step=0");
    const alone = await pins();
    await open("/3d#step=0");
    const beside = await pins();
    const room = await tab.eval('document.querySelector(".presenter").getBoundingClientRect().left');

    assert.ok(Math.max(...beside) < room, `${beside} left of ${room}`);
    assert.ok(Math.max(...beside) < Math.max(...alone), `${beside} against ${alone}`);
    assert.ok(Math.min(...beside) > Math.min(...alone) - 20, `${beside} against ${alone}`);
  });

  test("what it points at is lit, found by the words of the script before the step numbers", async () => {
    await open("/3d#step=0");
    await say("speaking", true);
    await say("aim", { state: "step=1", target: "the Decider pin" });
    await sleep(200);
    assert.deepEqual(await lit(), ["Decider"]);

    // The view changes in the same moment, and the pin now leads elsewhere.
    await tab.eval(`document.dispatchEvent(new CustomEvent("tour:aim", { detail: { state: "step=2", target: "the Store pin" } }));
      document.querySelector('[aria-label="Store"]').dataset.go = "step=0"`);
    await sleep(200);
    assert.deepEqual(await lit(), ["Store"]);

    await say("aim", { part: "store", target: "" });
    await sleep(200);
    assert.deepEqual(await lit(), ["Store"]);

    await say("speaking", false);
    await sleep(200);
    assert.deepEqual(await lit(), []);
  });

  test("a part named just before the voice starts is pointed at too", async () => {
    await open("/3d#step=0");
    await say("aim", { part: "store" });
    await say("speaking", true);
    await sleep(200);

    assert.deepEqual(await lit(), ["Store"]);
  });

  test("the button that resets the view stands beside it", async () => {
    await open("/3d#step=0");
    const [button, person] = await tab.eval(`document.querySelector(".reset-view").hidden = false;
      [document.querySelector(".reset-view").getBoundingClientRect().right, document.querySelector(".presenter").getBoundingClientRect().left]`);

    assert.ok(button < person, `${button} left of ${person}`);
  });

  test("on an upright page it stands in the subtitle band, and a tour's listening bar takes its place", async () => {
    const { width, height } = await tab.eval("({ width: innerWidth, height: innerHeight })");
    const person = () => tab.eval('(({ width, top }) => ({ width, top: top / innerHeight }))(document.querySelector(".presenter").getBoundingClientRect())');
    const picture = () => tab.eval('document.querySelector(".presenter canvas").toDataURL()');
    try {
      await open("/3d#step=0");
      await tab.resize(540, 960);
      await sleep(200);
      const upright = await person();
      assert.ok(upright.width > 60 && upright.top > 0.75, JSON.stringify(upright));

      await tab.eval(`document.head.insertAdjacentHTML("beforeend", ${JSON.stringify(`<style>${asset("tour-player.css")}</style>`)}); document.body.insertAdjacentHTML("beforeend", "<div class=tour></div>")`);
      await say("speaking", true);
      await say("aim", { part: "store" });
      await sleep(300);
      assert.equal((await person()).width, 0);

      await tab.resize(width, height); // the phone is turned: its pose must have stayed a pose
      await say("speaking", false);
      await sleep(1500);
      const turned = await picture();
      await tab.eval('document.querySelector(".tour").remove()');
      await tab.goto("/");
      await tab.goto("/3d#step=0");
      await sleep(300);
      assert.equal(turned.length > 0.9 * (await picture()).length, true);
    } finally {
      await tab.resize(width, height);
    }
  });

  test("it moves while the voice speaks and is still when it stops", async () => {
    await open("/3d#step=0");
    await say("speaking", true);
    assert.ok((await framesAsked()) > 3);

    await say("speaking", false);
    let asked;
    for (let i = 0; i < 40 && (asked = await framesAsked()); i++); // seconds without a graphics card, as in CI
    assert.equal(asked, 0);
  });

  test("without WebGL it leaves, and the page still tells its story", async () => {
    await open("/flat#step=1");

    assert.equal(await tab.eval('document.querySelector(".presenter")'), null);
    assert.equal(await tab.eval("document.querySelector('#words h2').textContent"), "First claim");
  });
});
