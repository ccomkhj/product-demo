// The overlay tests' browser: headless Chrome plus fixture pages from a local HTTP server.
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { launch } from "../../scripts/headless.mjs";

export { chromePath } from "../../scripts/headless.mjs";

export const OVERLAY_SOURCE = readFileSync(
  new URL("../../assets/overlay.js", import.meta.url),
  "utf8",
);

export const asset = (name) => readFileSync(new URL(`../../assets/${name}`, import.meta.url), "utf8");

// A shipped skeleton as scripts/stage_page.py folds it, without needing Python here; test_stage_page.py covers the script.
// With a look, a figure gets its presenter: the 3D character on a 3D one, the doodle on a flat one.
export const foldedSkeleton = (name, look = null) => {
  const [figure, presenter] = name === "stage-3d.html" ? ["stage-3d.js", character] : ["stage.js", doodle];
  return asset(name)
    .replace(/<!--.*?-->/gs, "")
    .replace(/<link rel="stylesheet" href="([^"]+)">/g, (_, css) => `<style>${asset(css)}</style>`)
    .replace(/<script src="([^"]+)"><\/script>/g, (_, js) =>
      (look && js === figure ? presenter(look) : "") + `<script>${asset(js)}</script>`);
};

const doodle = (look) => `<script type="application/json" id="doodle">${JSON.stringify(look)}</script>`
  + ["presenter.js", "doodle.js"].map((js) => `<script>${asset(js)}</script>`).join("");
const character = (look) => `<script type="application/json" id="character">${JSON.stringify(look)}</script>`
  + (look.head?.places ? `<script type="application/json" id="head-mesh">${asset("head-mesh.json")}</script>` : "")
  + (look.head ? `<script>${asset(look.head.drawn ? "head-anime.js" : "head.js")}</script>` : "")
  + ["presenter.js", "character.js"].map((js) => `<script>${asset(js)}</script>`).join("");

const fixture = (name) => JSON.parse(readFileSync(new URL(`../fixtures/${name}`, import.meta.url), "utf8"));
/** The face model's average, so nobody's: tests/fixtures/average-head.json. */
export const FITTED_LOOK = { ...fixture("neutral-look.json"), head: fixture("average-head.json") };
/** A portrait of a person who doesn't exist. */
export const DRAWN_LOOK = { ...fixture("neutral-look.json"), head: fixture("drawn-head.json") };
/** The doodle of a person who doesn't exist, measured by scripts/doodle_fit.py. */
export const DOODLE_LOOK = fixture("doodle-look.json");
export const NEUTRAL_LOOK = fixture("neutral-look.json");

const PAGES = {
  "/": `<!doctype html><html><body style="margin:0;font:16px sans-serif">
    <h1>Fixture</h1>
    <a id="next" href="/second" style="display:inline-block;padding:20px">Go to second</a>
    <button id="btn" style="position:absolute;left:300px;top:200px;width:120px;height:40px">Button</button>
    <div style="height:3000px"></div>
  </body></html>`,
  "/second": `<!doctype html><html><body><h1 id="second">Second page</h1></body></html>`,
};

// `pages` adds fixture pages (path -> HTML) to the built-in ones.
export async function startBrowser({ pages = {} } = {}) {
  const served = { ...PAGES, ...pages };
  const server = createServer((req, res) => {
    const body = served[req.url];
    res.writeHead(body ? 200 : 404, { "content-type": "text/html" });
    res.end(body ?? "not found");
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const origin = `http://127.0.0.1:${server.address().port}`;

  let browser;
  try {
    browser = await launch();
  } catch (err) {
    server.close();
    throw err;
  }
  const { cdp } = browser;

  const page = {
    ...browser.page,
    origin,
    goto: (path) => browser.page.goto(origin + path),
    inject() {
      return this.eval(OVERLAY_SOURCE);
    },
    // Stretch the page's timers so slow CDP round trips (CI runners) cannot outlast
    // short-lived overlay state; their order, and so what the test checks, is unchanged.
    slowTimers(factor = 10) {
      return this.eval(`{ const st = setTimeout;
        window.setTimeout = (f, ms = 0, ...a) => st(f, ms * ${factor}, ...a); }`);
    },
    async click(x, y, clickCount = 1) {
      for (let n = 1; n <= clickCount; n++) {
        const base = { x, y, button: "left", clickCount: n };
        await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", ...base });
        await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", ...base });
      }
    },
    async key(key, { code = key, keyCode = 0, modifiers = 0, text } = {}) {
      const base = { key, code, windowsVirtualKeyCode: keyCode, modifiers };
      await cdp.send("Input.dispatchKeyEvent", { type: text ? "keyDown" : "rawKeyDown", text, ...base });
      await cdp.send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
    },
    loaded() {
      return cdp.once("Page.loadEventFired");
    },
  };

  async function close() {
    server.close();
    await browser.close();
  }
  return { page, close };
}
