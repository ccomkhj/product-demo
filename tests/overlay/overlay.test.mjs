// Run with: node --test tests/overlay/*.test.mjs
// Drives a real headless Chrome over CDP; skipped when no Chrome is installed.
import assert from "node:assert/strict";
import { after, before, beforeEach, describe, test } from "node:test";
import { chromePath, startBrowser } from "./harness.mjs";

// Overlay elements live in the shadow root of the single [data-demo-overlay] host.
const texts = (sel) =>
  `[...document.querySelector("[data-demo-overlay]").shadowRoot.querySelectorAll(${JSON.stringify(sel)})].map((e) => e.textContent)`;

// CDP modifier bit flags.
const META = 4;
const SHIFT = 8;

const count = (sel) =>
  sel === "[data-demo-overlay]"
    ? `document.querySelectorAll("[data-demo-overlay]").length`
    : `(document.querySelector("[data-demo-overlay]")?.shadowRoot?.querySelectorAll(${JSON.stringify(sel)}).length ?? 0)`;

describe("overlay", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let page;

  before(async () => {
    browser = await startBrowser();
    page = browser.page;
  });
  after(() => browser?.close());
  beforeEach(() => page.goto("/"));

  test("injecting twice leaves one cursor, one root and one set of listeners", async () => {
    await page.inject();
    await page.inject();

    assert.equal(await page.eval(count("[data-demo-overlay]")), 1);
    assert.equal(await page.eval(count('[data-demo="cursor"]')), 1);

    await page.click(360, 220);
    assert.equal(await page.eval(count('[data-demo="ripple"]')), 1);

    await page.key("a", { code: "KeyA", keyCode: 65, text: "a" });
    assert.equal(await page.eval(count('[data-demo="keycap"]')), 1);
  });

  test("key presses show readable keycaps with modifiers", async () => {
    await page.inject();
    await page.key("Meta", { code: "MetaLeft", keyCode: 91, modifiers: META });
    await page.key("k", { code: "KeyK", keyCode: 75, modifiers: META });
    await page.key(" ", { code: "Space", keyCode: 32, text: " " });
    await page.key("Enter", { code: "Enter", keyCode: 13, text: "\r" });
    await page.key("ArrowLeft", { code: "ArrowLeft", keyCode: 37 });
    await page.key("Tab", { code: "Tab", keyCode: 9, modifiers: SHIFT });

    assert.deepEqual(await page.eval(texts('[data-demo="keycap"]')), ["⌘ K", "Space", "Enter", "←", "⇧ Tab"]);
  });

  test("typed text is coalesced into one keycap", async () => {
    await page.slowTimers();
    await page.inject();
    for (const ch of "hi there") {
      await page.key(ch, { text: ch });
    }
    assert.deepEqual(await page.eval(texts('[data-demo="keycap"]')), ["hi there"]);
  });

  test("a click presses the cursor and draws a ripple wide enough to see in a 1080p video", async () => {
    await page.slowTimers();
    await page.inject();
    await page.click(360, 220);
    const pressed = await page.eval(`document.querySelector("[data-demo-overlay]").shadowRoot
      .querySelector('[data-demo="cursor"]').classList.contains("pressed")`);
    assert.equal(pressed, true);

    const later = await page.eval(`new Promise((r) => setTimeout(() => {
      const root = document.querySelector("[data-demo-overlay]").shadowRoot;
      const wave = root.querySelector('[data-demo="wave"]').getBoundingClientRect();
      r({ width: wave.width, pressed: root.querySelector('[data-demo="cursor"]').classList.contains("pressed") });
    }, 450))`);
    assert.ok(later.width > 36, `wave is ${later.width}px wide half-way through`);
    assert.equal(later.pressed, false);
  });

  test("double-click draws a double ring that a single click does not", async () => {
    await page.inject();
    await page.click(360, 220);
    assert.equal(await page.eval(count('[data-demo="double-ring"]')), 0);
    await page.click(360, 220, 2);
    assert.equal(await page.eval(count('[data-demo="double-ring"]')), 1);
  });

  test("point glides the cursor tip to the element centre in about 600 ms", async () => {
    await page.inject();
    const result = await page.eval(`(async () => {
      const t0 = performance.now();
      await __demo.point(document.querySelector("#btn"));
      const elapsed = performance.now() - t0;
      const c = document.querySelector("[data-demo-overlay]").shadowRoot
        .querySelector('[data-demo="cursor"]').getBoundingClientRect();
      return { elapsed, tipX: c.left + 4, tipY: c.top + 2 };
    })()`);
    // #btn is 120x40 at (300, 200): centre (360, 220).
    assert.ok(Math.abs(result.tipX - 360) < 1, `tipX ${result.tipX}`);
    assert.ok(Math.abs(result.tipY - 220) < 1, `tipY ${result.tipY}`);
    assert.ok(result.elapsed > 450 && result.elapsed < 1200, `elapsed ${result.elapsed}`);
  });

  test("point rests on the words of a wide paragraph, but on the box's centre of anything clickable", async () => {
    await page.inject();
    const x = await page.eval(`(async () => {
      document.body.insertAdjacentHTML("afterbegin",
        '<p id="price" style="width:900px;margin:0">£10.00</p><button id="wide" style="width:900px;text-align:left">Buy</button>');
      const at = () => new DOMMatrix(getComputedStyle(document.querySelector("[data-demo-overlay]").shadowRoot.querySelector(".cursor")).transform).e;
      await __demo.point("#price");
      const price = at();
      await __demo.point("#wide");
      return [price, at()];
    })()`);
    assert.ok(x[0] < 100, `the price is at the left, the cursor at ${x[0]}`);
    assert.ok(Math.abs(x[1] - 450) < 10, `a click lands at 450, the cursor at ${x[1]}`);
  });

  test("badge and caption show their text", async () => {
    await page.inject();
    await page.eval(`__demo.badge("◀ Back")`);
    await page.eval(`__demo.caption("Step 1: sign in")`);
    assert.deepEqual(await page.eval(texts('[data-demo="badge"]')), ["◀ Back"]);
    assert.deepEqual(await page.eval(texts('[data-demo="caption"]')), ["Step 1: sign in"]);
    await page.eval(`__demo.caption("")`);
    assert.equal(await page.eval(count('[data-demo="caption"]')), 0);
  });

  test("upload names one file, or counts several by kind, in a badge", async () => {
    await page.inject();
    const cases = [
      [["/demo/clips/beach.mp4"], "📎 beach.mp4"],
      [["a.mp4", "b.MOV", "c.webm"], "📎 3 videos"],
      [["a.jpg", "b.png"], "📎 2 images"],
      [["a.mp4", "b.jpg"], "📎 2 files"],
      [["data.csv", "notes"], "📎 2 files"],
    ];
    for (const [files, label] of cases) {
      await page.eval(`__demo.upload(${JSON.stringify(files)})`);
      assert.deepEqual(await page.eval(texts('[data-demo="badge"]')), [label]);
    }
  });

  test("the upload badge keeps changing, so mpdecimate keeps it like other badges", async () => {
    await page.inject();
    await page.eval(`__demo.upload(["a.mp4", "b.mp4"])`);
    const timer = await page.eval(`getComputedStyle(document.querySelector("[data-demo-overlay]")
      .shadowRoot.querySelector('[data-demo="badge"]'), "::after").animationName`);
    assert.equal(timer, "timer");
  });

  test("sync flashes the whole viewport magenta and resolves to when it was painted", async () => {
    await page.inject();
    const before = await page.eval(`Date.now()`);
    const pending = page.eval(`__demo.sync().then((t) => ({ t, gone: !document.querySelector("[data-demo-overlay]").shadowRoot.querySelector('[data-demo="sync"]') }))`);
    const during = await page.eval(`(() => {
      const f = document.querySelector("[data-demo-overlay]").shadowRoot.querySelector('[data-demo="sync"]');
      const r = f.getBoundingClientRect();
      // client size, not inner size: a classic (non-overlay) scrollbar is not part of the layer
      const { clientWidth: w, clientHeight: h } = document.documentElement;
      return { color: getComputedStyle(f).backgroundColor, full: r.width === w && r.height === h };
    })()`);
    const result = await pending;
    assert.deepEqual(during, { color: "rgb(255, 0, 255)", full: true });
    assert.ok(result.t >= before && result.t < before + 1000, `painted at ${result.t}, asked at ${before}`);
    assert.equal(result.gone, true);
  });

  test("scene marks are timed in order, survive a page load and start afresh with a new take", async () => {
    await page.inject();
    await page.eval(`(async () => {
      await __demo.start("home", { dpr: 2 });
      await __demo.beat("home", "#btn");
    })()`);
    await page.goto("/second");
    await page.inject();
    await page.eval(`__demo.end("home")`);

    const marks = await page.eval("__demo.marks()");
    assert.deepEqual(marks.map((m) => [m.scene, m.event]), [["home", "start"], ["home", "beat"], ["home", "end"]]);
    assert.equal(marks[0].dpr, 2);
    assert.ok(marks[2].t_ms - marks[1].t_ms >= 600, "the beat comes before the glide, not after it");

    await page.eval("__demo.sync(10)");
    assert.deepEqual(await page.eval("__demo.marks()"), []);
  });

  test("a beat for an element that is not there fails without leaving a mark", async () => {
    await page.inject();
    await page.eval("__demo.sync(10)");

    await assert.rejects(page.eval(`__demo.beat("home", "#nope")`), /element not found/);
    assert.deepEqual(await page.eval("__demo.marks()"), []);
  });

  // Compose holds the last frame before a mark while the voice catches up, so whatever is there stays on screen.
  test("a beat and an end wait until the last click's ripple is gone", async () => {
    await page.inject();
    for (const next of ['__demo.beat("home")', '__demo.end("home")']) {
      await page.click(360, 220);
      const opacity = await page.eval(`(async () => {
        await ${next};
        const waves = document.querySelector("[data-demo-overlay]").shadowRoot.querySelectorAll(".ripple i");
        return Math.max(0, ...[...waves].map((i) => +getComputedStyle(i).opacity));
      })()`);
      assert.ok(opacity < 1 / 255, `${next}: ${opacity}`); // less than a screen can show
    }
  });

  test("play records a whole take: each button is clicked once at rest, with its marks and a ripple", async () => {
    await page.inject();
    await page.eval("__demo.sync(10)");
    const [ended, log] = await page.eval(`(async () => {
      document.body.insertAdjacentHTML("beforeend", '<div id="words">Before</div><button id="late" style="visibility:hidden">Save it</button>');
      const log = [], button = document.querySelector("#btn"), late = document.querySelector("#late");
      button.addEventListener("click", () => { log.push("button"); late.style.visibility = "visible"; });
      late.addEventListener("click", () => { log.push(!!document.querySelector("[data-demo-overlay]").shadowRoot.querySelector(".ripple")); words.textContent = "Saved"; });
      return [await __demo.play([["one", { point: "Go to second" }, "button"], ["two", "save"]]), log];
    })()`);

    assert.deepEqual(log, ["button", true]);
    assert.deepEqual(ended.map((e) => [e.scene, e.words]), [["one", "Before"], ["two", "Saved"]]);
    const marks = await page.eval("__demo.marks()");
    assert.deepEqual(marks.map((m) => `${m.scene} ${m.event}`), ["one start", "one beat", "one beat", "one end", "two start", "two beat", "two end"]);
  });

  test("play stops at a button it cannot tell, naming the scene and what is there", async () => {
    await page.inject();
    await assert.rejects(page.eval(`__demo.play([["intro", "Nope"]])`), /scene "intro": no buttons named "Nope"; there are .*"button"/);
    await page.eval(`document.querySelector("#btn").insertAdjacentHTML("afterend", "<button>Button two</button><button>Button three</button>")`);
    await assert.rejects(page.eval(`__demo.play([["intro", "button t"]])`), /2 buttons named "button t"/);
  });

  test("a beat clears the keycaps of the action before it, so they never pile up", async () => {
    await page.slowTimers(3);
    await page.inject();
    await page.key("a", { code: "KeyA", keyCode: 65, text: "a" });
    await page.eval(`__demo.beat("home")`);
    await page.key("Enter", { code: "Enter", keyCode: 13, text: "\r" });

    assert.deepEqual(await page.eval(texts('[data-demo="keycap"]')), ["Enter"]);
  });

  test("keycaps and captions stay above the bottom fifth, where subtitles are burned in", async () => {
    await page.slowTimers();
    await page.inject();
    await page.key("Enter", { code: "Enter", keyCode: 13, text: "\r" });
    await page.eval(`__demo.caption("Step 1")`);
    await page.eval(`new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))`);

    const lowest = await page.eval(`Math.max(...[".keys", ".caption"].map((s) =>
      document.querySelector("[data-demo-overlay]").shadowRoot.querySelector(s).getBoundingClientRect().bottom)) / innerHeight`);
    assert.ok(lowest <= 0.8 + 0.02, `reaches ${lowest} of the height`);
  });

  test("overlay never intercepts the pointer: a real link click still navigates", async () => {
    await page.inject();
    await page.eval(`__demo.caption("covering caption")`);
    // Hit-testing at the link must find the link, not the overlay.
    const hit = await page.eval(`(() => {
      const r = document.querySelector("#next").getBoundingClientRect();
      return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).id;
    })()`);
    assert.equal(hit, "next");

    const rect = await page.eval(`(() => {
      const r = document.querySelector("#next").getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })()`);
    const loaded = page.loaded();
    await page.click(rect.x, rect.y);
    await loaded;
    assert.equal(await page.eval(`location.pathname`), "/second");
  });

  test("phone: a tap draws a fingertip and ripple where it lands, and no arrow cursor", async () => {
    await page.slowTimers();
    await page.inject();
    await page.eval(`__demo.device("phone")`);
    await page.click(360, 220);
    const drawn = await page.eval(`(() => {
      const root = document.querySelector("[data-demo-overlay]").shadowRoot;
      const centre = (sel) => { const r = root.querySelector(sel).getBoundingClientRect();
        return [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2)]; };
      return { finger: centre('[data-demo="finger"]'), ripple: centre('[data-demo="core"]'),
        cursor: getComputedStyle(root.querySelector('[data-demo="cursor"]')).display };
    })()`);
    assert.deepEqual(drawn, { finger: [360, 220], ripple: [360, 220], cursor: "none" });
  });

  test("phone: point hovers a changing fingertip on the target for as long as a glide", async () => {
    await page.inject();
    await page.eval(`__demo.device("phone")`);
    const result = await page.eval(`(async () => {
      const root = document.querySelector("[data-demo-overlay]").shadowRoot;
      const cursorBefore = root.querySelector('[data-demo="cursor"]').style.transform;
      const t0 = performance.now();
      const done = __demo.point("#btn");
      await new Promise((r) => setTimeout(r, 200));
      const f = root.querySelector('[data-demo="finger"]').getBoundingClientRect();
      const animation = getComputedStyle(root.querySelector('[data-demo="finger"]')).animationName;
      await done;
      return { elapsed: performance.now() - t0, centre: [Math.round(f.left + f.width / 2), Math.round(f.top + f.height / 2)],
        animation, cursorMoved: root.querySelector('[data-demo="cursor"]').style.transform !== cursorBefore };
    })()`);
    assert.deepEqual(result.centre, [360, 220]);
    assert.equal(result.animation, "hover");
    assert.equal(result.cursorMoved, false);
    assert.ok(result.elapsed > 450 && result.elapsed < 1200, `elapsed ${result.elapsed}`);
  });

  test("the device changes on a page that already has the overlay, and back to desktop draws as before", async () => {
    await page.slowTimers();
    await page.inject();
    await page.eval(`__demo.device("phone")`);
    assert.equal(await page.inject(), "overlay already present");
    await page.click(360, 220);
    assert.equal(await page.eval(count('[data-demo="finger"]')), 1);

    await page.eval(`__demo.device("desktop")`);
    await page.click(360, 220);
    const after = await page.eval(`(() => {
      const c = document.querySelector("[data-demo-overlay]").shadowRoot.querySelector('[data-demo="cursor"]');
      return { display: getComputedStyle(c).display, pressed: c.classList.contains("pressed") };
    })()`);
    assert.equal(await page.eval(count('[data-demo="finger"]')), 1);
    assert.equal(await page.eval(count('[data-demo="ripple"]')), 2);
    assert.deepEqual(after, { display: "block", pressed: true });
  });

  test("tap draws a click's ripple on an element without clicking it, as a fingertip on a phone", async () => {
    await page.slowTimers();
    await page.inject();
    await page.eval(`document.querySelector("#btn").onmousedown = () => { window.pressed = true; }`);
    await page.eval(`__demo.tap("#btn")`);
    assert.equal(await page.eval(count('[data-demo="ripple"]')), 1);
    assert.equal(await page.eval(count('[data-demo="finger"]')), 0);
    await page.eval(`__demo.device("phone")`);
    await page.eval(`__demo.tap(document.querySelector("#btn"))`);
    assert.equal(await page.eval(count('[data-demo="ripple"]')), 2);
    assert.equal(await page.eval(count('[data-demo="finger"]')), 1);
    assert.equal(await page.eval(`window.pressed ?? false`), false);
  });

  test("re-injecting after navigation takes the device it is given", async () => {
    await page.inject();
    await page.eval(`__demo.device("phone")`);
    await page.goto("/second");
    await page.inject();
    await page.eval(`__demo.device("phone")`);
    const display = await page.eval(`getComputedStyle(document.querySelector("[data-demo-overlay]").shadowRoot
      .querySelector('[data-demo="cursor"]')).display`);
    assert.equal(display, "none");
    await assert.rejects(page.eval(`__demo.device("tablet")`), /unknown device/);
  });

  test("re-injecting after navigation installs the overlay on the new page", async () => {
    await page.inject();
    await page.goto("/second");
    assert.equal(await page.eval(`typeof window.__demo`), "undefined");
    assert.equal(await page.inject(), "overlay installed");
    assert.equal(await page.inject(), "overlay already present");
    assert.equal(await page.eval(count('[data-demo="cursor"]')), 1);
  });
});
