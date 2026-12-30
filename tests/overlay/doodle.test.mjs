// Run with: node --test tests/overlay/*.test.mjs
// The doodle on the shipped 2D skeleton: it never spoils a page, and it shows what the voice names.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { asset, chromePath, DOODLE_LOOK, foldedSkeleton, startBrowser } from "./harness.mjs";

const PAGE = foldedSkeleton("stage-2d.html", DOODLE_LOOK);
const ALONE = foldedSkeleton("stage-2d.html");
const layout = (page, name) => page.replace("<body ", `<body class="${name}" `);
const LAYOUTS = { "/2d": [PAGE, ALONE], ...Object.fromEntries(["wide", "indexed"].map((name) => [`/${name}`, [layout(PAGE, name), layout(ALONE, name)]])) };

describe("doodle", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: Object.fromEntries(Object.entries(LAYOUTS).flatMap(([path, [page, alone]]) => [[path, page], [`${path}-alone`, alone]])) });
    tab = browser.page;
  });
  after(() => browser?.close());

  const open = async (path) => { await tab.goto("/"); await tab.goto(path); };
  const drawn = (ms = 200) => tab.eval(`new Promise((r) => setTimeout(r, ${ms}))`);
  const say = (what, detail) => tab.eval(`document.dispatchEvent(new CustomEvent("tour:${what}", { detail: ${JSON.stringify(detail)} }))`);
  const picture = () => tab.eval('document.querySelector(".demo-character canvas").toDataURL()');
  /** Where on the canvas something was drawn, as shares of its size. */
  const reach = () => tab.eval(`(() => {
    const c = document.querySelector(".demo-character canvas"), { data } = c.getContext("2d").getImageData(0, 0, c.width, c.height);
    let left = c.width, right = 0, top = c.height;
    for (let i = 3; i < data.length; i += 4) if (data[i] > 100) { const x = (i >> 2) % c.width; left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, Math.floor((i >> 2) / c.width)); }
    return { left: left / c.width, right: right / c.width, top: top / c.height };
  })()`);

  for (const path of Object.keys(LAYOUTS)) {
    test(`it breaks no rule of the stage check on ${path}`, async () => {
      const rules = async (page) => {
        await open(`${page}#step=0`);
        await tab.eval(asset("stage-check.js"));
        return [...new Set((await tab.eval("__stageCheck()")).problems.map(({ rule }) => rule))];
      };
      const before = await rules(`${path}-alone`);

      assert.deepEqual((await rules(path)).filter((rule) => !before.includes(rule)), []);
    });

    test(`the figure keeps clear of it on ${path}`, async () => {
      await open(`${path}#step=0`);
      const [figure, person] = await tab.eval('[document.querySelector(".figure").getBoundingClientRect().right, document.querySelector(".demo-character").getBoundingClientRect().left]');

      assert.ok(figure < person, `${figure} left of ${person}`);
    });
  }

  test("without it the figure has the whole width", async () => {
    await open("/2d-alone#step=0");

    assert.ok(await tab.eval('document.querySelector(".figure").getBoundingClientRect().right > innerWidth * 0.95'));
  });

  test("the whole person is on the page, hair and all", async () => {
    await open("/2d#step=0");
    const { left, right, top } = await reach();

    assert.ok(left > 0.5, `${left} inside the box, the canvas's right half`);
    assert.ok(right < 1 && top > 0, `${right}, ${top}`);
  });

  test("it is the same drawing on every load", async () => {
    await open("/2d#step=0");
    const first = await picture();
    await open("/2d#step=0");

    assert.equal(await picture(), first);
  });

  test("it moves while the voice speaks and is still again afterwards", async () => {
    await open("/2d#step=0");
    const quiet = await picture();
    await say("speaking", true);
    await say("voice", 0.9);
    await drawn();
    const talking = await picture();
    await drawn();
    assert.notEqual(talking, quiet);
    assert.notEqual(await picture(), talking);

    await say("speaking", false);
    await drawn(2500);
    const after = await picture();
    await drawn(400);
    assert.equal(await picture(), after);
  });

  test("it reaches out to the part the voice names, which is lit meanwhile", async () => {
    const lit = () => tab.eval('[...document.querySelectorAll(".aimed")].map((e) => e.dataset.part)');
    await open("/2d#step=0");
    await say("speaking", true);
    await say("aim", { state: "step=1", target: "the Decider box" });
    await drawn(900);
    assert.deepEqual(await lit(), ["decider"]);
    const { left } = await reach();
    assert.ok(left < 0.45, `the arm leaves the box: ${left}`);

    await say("speaking", false);
    await drawn();
    assert.deepEqual(await lit(), []);
  });

  test("who prefers reduced motion sees it stand still", async () => {
    await open("/2d#step=0");
    await tab.eval('window.matchMedia = () => ({ matches: true })'); // too late for this page's presenter, so load its scripts again
    await tab.eval('document.querySelector(".demo-character").remove()');
    await tab.eval(`{ ${asset("presenter.js")} }`);
    await tab.eval(`{ ${asset("doodle.js")} }`);
    const before = await tab.eval('document.querySelector(".demo-character:last-of-type canvas").toDataURL()');
    await say("speaking", true);
    await say("voice", 0.9);
    await drawn();

    assert.equal(await tab.eval('document.querySelector(".demo-character:last-of-type canvas").toDataURL()'), before);
  });

  test("every choice of glasses, beard and clothes can be drawn, and looks different", async () => {
    await open("/2d#step=0");
    const { beard, glasses, top } = DOODLE_LOOK;
    const looks = [
      ...["none", "own", "round", "square"].map((shape) => ({ glasses: { ...glasses, shape } })),
      ...["none", "moustache", "full"].map((style) => ({ beard: { ...beard, style } })),
      ...["tee", "polo", "hoodie", "blazer", "turtleneck"].map((kind) => ({ top: { ...top, kind } })),
      { face: { ...DOODLE_LOOK.face, hair: null, ears: [null, null] } },
    ].map((change) => ({ ...DOODLE_LOOK, ...change }));
    const pictures = await tab.eval(`${JSON.stringify(looks)}.map((look) => __doodle.portrait(look))`);

    assert.equal(new Set(pictures).size, looks.length);
  });
});
