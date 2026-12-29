// Run with: node --test tests/overlay/*.test.mjs
// The 3D character on the shipped 3D skeleton: it never spoils a page, and it shows what the voice names.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { asset, boxCharacter, chromePath, DRAWN_LOOK, FITTED_LOOK, foldedSkeleton, NEUTRAL_LOOK, startBrowser } from "./harness.mjs";

const PAGE = foldedSkeleton("stage-3d.html", NEUTRAL_LOOK);
const fitted = (change = {}) => foldedSkeleton("stage-3d.html", { ...FITTED_LOOK, ...change });
const { hair, beard, glasses } = FITTED_LOOK;
const changes = { // two at a time: each page takes seconds to load without a graphics card
  "long-glasses": { hair: { ...hair, length: 0.7 }, glasses: { ...glasses, shape: "round" } },
  "curls-beard": { hair: { ...hair, top: "curls" }, beard: { ...beard, style: "full" } },
  bald: { hair: { ...hair, top: "none" } },
};
const VARIANTS = Object.fromEntries(Object.entries(changes).map(([name, change]) => [`/${name}`, fitted(change)]));
const NO_WEBGL = PAGE.replace("<head>", "<head><script>HTMLCanvasElement.prototype.getContext = () => null;</script>");

describe("3D character", { skip: !chromePath && "Chrome not found" }, () => {
  let browser;
  let tab;

  before(async () => {
    browser = await startBrowser({ pages: { "/3d": PAGE, "/anime": foldedSkeleton("stage-3d.html", DRAWN_LOOK), "/real": fitted(), "/ready-made": foldedSkeleton("stage-3d.html", boxCharacter()), "/shut-ah": foldedSkeleton("stage-3d.html", boxCharacter({ ahOpens: false })), "/wide": foldedSkeleton("stage-3d.html", boxCharacter({ girth: 6, neck: false })), "/long-arms": foldedSkeleton("stage-3d.html", boxCharacter({ reach: 3 })), ...VARIANTS, "/alone": foldedSkeleton("stage-3d.html"), "/flat": NO_WEBGL } });
    tab = browser.page;
  });
  after(() => browser?.close());

  const drawn = () => tab.eval("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))"); // pins take their place with the first frame
  const open = async (path) => { await tab.goto("/"); await tab.goto(path); await tab.eval("window.__character?.ready"); await drawn(); };
  const say = (what, detail) => tab.eval(`document.dispatchEvent(new CustomEvent("tour:${what}", { detail: ${JSON.stringify(detail)} }))`);
  const lit = () => tab.eval('[...document.querySelectorAll(".aimed")].map((e) => e.getAttribute("aria-label"))');
  const framesAsked = () => tab.eval(`new Promise((done) => { let n = 0; const raf = window.requestAnimationFrame;
    window.requestAnimationFrame = (f) => (n++, raf(f)); setTimeout(() => { window.requestAnimationFrame = raf; done(n); }, 400); })`);
  const atRest = async () => { // takes seconds without a graphics card, as in CI
    for (let i = 0; i < 40; i++) if (!(await framesAsked())) return true;
    return false;
  };
  /** The share of pixels that differ between two pictures of the page, where the character stands. */
  const apart = (one, other) => tab.eval(`(async () => {
    const { left, top } = document.querySelector(".demo-character").getBoundingClientRect(), w = Math.floor(innerWidth - left), h = Math.floor(innerHeight - top);
    const pixels = await Promise.all(${JSON.stringify([one, other])}.map(async (data) => {
      const image = new Image(), c = new OffscreenCanvas(w, h).getContext("2d");
      image.src = "data:image/png;base64," + data;
      await image.decode();
      c.drawImage(image, -left, -top);
      return c.getImageData(0, 0, w, h).data;
    }));
    let n = 0;
    for (let i = 0; i < pixels[0].length; i += 4) if ([0, 1, 2].some((k) => Math.abs(pixels[0][i + k] - pixels[1][i + k]) > 40)) n++;
    return n / (w * h);
  })()`);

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
    const room = await tab.eval('document.querySelector(".demo-character").getBoundingClientRect().left');

    assert.ok(Math.max(...beside) < room, `${beside} left of ${room}`);
    assert.ok(Math.max(...beside) < Math.max(...alone), `${beside} against ${alone}`);
    assert.ok(Math.min(...beside) > Math.min(...alone) - 20, `${beside} against ${alone}`);
  });

  test("what it points at is lit, found by the words of the script before the step numbers", async () => {
    await open("/3d#step=0");
    await say("speaking", true);
    await say("aim", { state: "step=1", target: "the Decider pin" });
    await drawn();
    assert.deepEqual(await lit(), ["Decider"]);

    // The view changes in the same moment, and the pin now leads elsewhere.
    await tab.eval(`document.dispatchEvent(new CustomEvent("tour:aim", { detail: { state: "step=2", target: "the Store pin" } }));
      document.querySelector('[aria-label="Store"]').dataset.go = "step=0"`);
    await drawn();
    assert.deepEqual(await lit(), ["Store"]);

    await say("aim", { part: "store", target: "" });
    await drawn();
    assert.deepEqual(await lit(), ["Store"]);

    await say("speaking", false);
    await drawn();
    assert.deepEqual(await lit(), []);
  });

  test("a part named just before the voice starts is pointed at too", async () => {
    await open("/3d#step=0");
    await say("aim", { part: "store" });
    await say("speaking", true);
    await drawn();

    assert.deepEqual(await lit(), ["Store"]);
  });

  test("the button that resets the view stands beside it", async () => {
    await open("/3d#step=0");
    const [button, person] = await tab.eval(`document.querySelector(".reset-view").hidden = false;
      [document.querySelector(".reset-view").getBoundingClientRect().right, document.querySelector(".demo-character").getBoundingClientRect().left]`);

    assert.ok(button < person, `${button} left of ${person}`);
  });

  test("on an upright page it stands in the subtitle band, and a tour's listening bar takes its place", async () => {
    const { width, height } = await tab.eval("({ width: innerWidth, height: innerHeight })");
    const person = () => tab.eval('(({ width, top }) => ({ width, top: top / innerHeight }))(document.querySelector(".demo-character").getBoundingClientRect())');
    try {
      await open("/3d#step=0");
      await tab.resize(540, 960);
      await drawn();
      const upright = await person();
      assert.ok(upright.width > 60 && upright.top > 0.75, JSON.stringify(upright));

      await tab.eval(`document.head.insertAdjacentHTML("beforeend", ${JSON.stringify(`<style>${asset("tour-player.css")}</style>`)}); document.body.insertAdjacentHTML("beforeend", "<div class=tour></div>")`);
      await say("speaking", true);
      await say("aim", { part: "store" });
      await drawn();
      assert.equal((await person()).width, 0);

      await tab.resize(width, height); // the phone is turned: its pose must have stayed a pose
      await say("speaking", false);
      await atRest();
      await tab.eval('document.querySelector(".tour").remove()');
      const turned = await tab.picture();
      await open("/3d#step=0");
      const off = await apart(turned, await tab.picture());
      assert.ok(off < 0.01, `${off} of it is not where it should be`);
    } finally {
      await tab.resize(width, height);
    }
  });

  for (const [who, path, share = 0.02] of [["it", "/3d"], ["one with a drawn head", "/anime"], ["one with a realistic head", "/real"], ["a ready-made one", "/ready-made", 0.008]]) test(`${who} moves while the voice speaks and is still when it stops`, async () => {
    await open(`${path}#step=0`);
    const before = await tab.picture();
    await say("speaking", true);
    let moved = 0;
    for (let i = 0; i < 40 && moved < share; i++) {
      await framesAsked();
      moved = await apart(before, await tab.picture());
    }
    assert.ok(moved >= share, `${moved} of it moved`);

    await say("speaking", false);
    assert.ok(await atRest());
    const after = await apart(before, await tab.picture());
    assert.ok(after < 0.005, `${after} away from where it started`);
  });

  test("a portrait or a fitted head takes the place of the sculpted one, the fitted one with any hair, beard and glasses", async () => {
    const pictures = [];
    for (const path of ["/3d", "/anime", "/real", ...Object.keys(VARIANTS)]) {
      await open(path);
      pictures.push(await tab.eval("__character.portrait(0)"));
    }

    assert.equal(new Set(pictures).size, pictures.length, "two of them look the same");
  });

  test("a portrait's eyes and mouth change with the voice, and nothing round them does", async () => {
    await open("/anime#step=0");
    const { eyes, mouth } = DRAWN_LOOK.head.drawn;
    const moved = await tab.eval(`(async () => {
      const box = document.createElement("canvas"), pen = box.getContext("2d", { willReadFrequently: true });
      const head = animeHead(JSON.parse(document.getElementById("character").textContent)), T = THREE;
      await head.ready;
      const canvas = Object.assign(document.createElement("canvas"), { width: 300, height: 300 }), renderer = new T.WebGLRenderer({ canvas, alpha: true });
      const scene = new T.Scene(), camera = new T.PerspectiveCamera(1, 1, 1, 200);
      camera.position.set(0, 0.5, 70);
      scene.add(head.group);
      box.width = box.height = 300;
      const seen = (pose) => {
        head.pose({ open: 0, round: 0, smile: 1, teeth: 1, blink: 0, lift: 0, gaze: [0, 0], ...pose });
        renderer.render(scene, camera);
        pen.clearRect(0, 0, 300, 300);
        pen.drawImage(canvas, 0, 0);
        return pen.getImageData(0, 0, 300, 300).data;
      };
      const still = seen({});
      return [{ blink: 1 }, { gaze: [1, 0] }, { teeth: 0 }, { teeth: 0, open: 0.8 }, { teeth: 0, open: 0.8, round: 1 }].map((pose) => {
        const now = seen(pose), rows = [];
        for (let i = 0; i < now.length; i += 4) if ([0, 1, 2].some((k) => Math.abs(now[i + k] - still[i + k]) > 60)) rows.push(Math.floor(i / 1200));
        return [rows.length, Math.min(...rows), Math.max(...rows)];
      });
    })()`);
    const [blink, gaze, ...mouths] = moved;
    // The head is 1 high and the camera sees 1.22 of it, so a share of the picture is 246 rows from the chin up.
    const row = (share) => 150 + (0.5 - DRAWN_LOOK.head.drawn.chin[1] + share) * 246;

    for (const [count, top, bottom] of [blink, gaze]) assert.ok(count > 15 && top > row(eyes[0][1]) - 45 && bottom < row(mouth[1]), JSON.stringify(moved));
    for (const [count, top, bottom] of mouths) assert.ok(count > 30 && top > row(mouth[1]) - 8 && bottom < row(mouth[1] + mouth[3]) + 8, JSON.stringify(moved));
  });

  test("a ready-made one whose file has an \"ah\" that is as good as shut still opens its mouth", async () => {
    await open("/shut-ah#step=0");
    await tab.eval('presenting.face.pose({ open: 1, round: 0, smile: 0, teeth: 0, blink: 0, lift: 0, gaze: [0, 0] })');
    const wide = await tab.eval("(() => { let most = 0; presenting.settle(); presenting.torso.traverse((o) => { most = Math.max(most, o.morphTargetInfluences?.[0] ?? 0); }); return most; })()");
    assert.ok(wide > 0.5, `the mouth is open by ${wide}`);
  });

  test("a ready-made one stands on the page with its arms down, opens the mouth and points", async () => {
    await open("/ready-made#step=0");
    const wrist = () => tab.eval(`(() => {
      const made = window.presenting, at = (o) => made.torso.worldToLocal(o.getWorldPosition(new VRMKit.THREE.Vector3()));
      const { x, y } = at(made.right.wrist), from = at(made.right.shoulder);
      return [x - from.x, y - from.y].map((v) => v / made.right.long);
    })()`);
    const [across, down] = await wrist();
    assert.ok(Math.abs(across) < 0.4 && down < -0.8, `the wrist hangs at ${across}, ${down}`);

    await tab.eval('presenting.face.pose({ open: 1, round: 0, smile: 0, teeth: 0, blink: 0, lift: 0, gaze: [0, 0] })');
    const mouth = await tab.eval("(() => { let most = 0; presenting.settle(); presenting.torso.traverse((o) => { most = Math.max(most, ...(o.morphTargetInfluences ?? [])); }); return most; })()");
    assert.ok(mouth > 0.5, `the mouth is open by ${mouth}`);

    await open("/ready-made#step=0");
    await say("speaking", true);
    await say("aim", { part: "store" });
    let [left, up] = [0, 0];
    for (let i = 0; i < 20 && up < 0.6; i++) {
      await framesAsked();
      [left, up] = await wrist();
    }
    assert.ok(left < 0 && up >= 0.6, `the wrist is at ${left}, ${up}, and the Store is above and to the left`);
    const [seen, cut] = await tab.eval(`new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => {
      const c = document.querySelector(".demo-character canvas"), pen = document.createElement("canvas").getContext("2d");
      const { width: w, height: h } = Object.assign(pen.canvas, { width: c.width, height: c.height });
      pen.drawImage(c, 0, 0);
      const any = (...area) => pen.getImageData(...area).data.some((v) => v);
      done([any(0, 0, w, h), any(0, 0, w, 1) || any(0, 0, 1, h)]);
    })))`);
    assert.deepEqual({ seen, cut }, { seen: true, cut: false }, "the hand is cut off at the canvas's edge");
    await say("speaking", false);
  });

  for (const [path, what] of [["/wide", "a wide ready-made one without a neck"], ["/long-arms", "a ready-made one with arms longer than its body"]])
    test(`${what} stays in the place kept clear for it, hands and all`, async () => {
      const { width, height } = await tab.eval("({ width: innerWidth, height: innerHeight })");
      try {
        await tab.resize(1280, 720);
        await open(path + "#step=0");
        const [past, below] = await tab.eval(`(() => {
          __character.portrait(0); // the body is measured where its joints are, not by its pixels
          const { torso, right, left, wide, top } = presenting, T = VRMKit.THREE, box = new T.Box3().setFromObject(torso, true);
          const canvas = document.querySelector(".demo-character canvas").getBoundingClientRect(), unit = canvas.height / 4.8;
          const room = document.querySelector(".demo-character").getBoundingClientRect().width / unit;
          const hand = Math.min(...[right, left].map((a) => a.wrist.getWorldPosition(new T.Vector3()).y));
          return [wide - box.min.x - room, top - 3.2 - hand];
        })()`);
        assert.ok(past < 0.05, `it stands ${past} past its place`);
        assert.ok(below < 0, `a hand is ${below} below the page`);
      } finally {
        await tab.resize(width, height);
      }
    });

  test("without WebGL it leaves, and the page still tells its story", async () => {
    await open("/flat#step=1");

    assert.equal(await tab.eval('document.querySelector(".demo-character")'), null);
    assert.equal(await tab.eval("document.querySelector('#words h2').textContent"), "First claim");
  });
});
