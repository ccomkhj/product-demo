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
const character = (look) => typeof look === "string" ? readyMade(look) : `<script type="application/json" id="character">${JSON.stringify(look)}</script>`
  + (look.head?.places ? `<script type="application/json" id="head-mesh">${asset("head-mesh.json")}</script>` : "")
  + (look.head ? `<script>${asset(look.head.drawn ? "head-anime.js" : "head.js")}</script>` : "")
  + ["presenter.js", "character.js"].map((js) => `<script>${asset(js)}</script>`).join("");

const readyMade = (file) => `<script type="application/json" id="character">${JSON.stringify(NEUTRAL_LOOK)}</script>`
  + `<script type="application/json" id="character-model">${file}</script>`
  + `<script>${asset("vrm.min.js")}</script><script>${asset("character-ready.js")}</script>`
  + "<script>{ const make = readyMade; readyMade = (file) => (window.presenting = make(file)); }</script>" // so a test can look at its joints
  + ["presenter.js", "character.js"].map((js) => `<script>${asset(js)}</script>`).join("");

/** A ready-made character made of boxes with its arms spread, as base64. Its girth and the length of its arms are 1 for a usual one. */
export function boxCharacter({ ahOpens = true, neck = true, girth = 1, reach = 1 } = {}) {
  const box = [];
  for (const [a, b, c] of [[0, 1, 2], [1, 2, 0], [2, 0, 1]]) for (const s of [-1, 1]) for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) {
    const p = [0, 0, 0];
    [p[a], p[b], p[c]] = [s * 0.05, u * s * 0.05, v * 0.05];
    box.push(p);
  }
  const open = box.map(([, y]) => [0, y < 0 ? -0.06 : 0, 0]);
  const nodes = [], add = (name, parent, translation, scale) => {
    const joint = nodes.push({ name, translation, children: [] }) - 1;
    if (parent !== null) nodes[parent].children.push(joint);
    if (scale) nodes[joint].children.push(nodes.push({ mesh: name === "head" ? 1 : 0, scale }) - 1);
    return joint;
  };
  const bones = {}, bone = (name, parent, translation, scale) => (bones[name] = add(name, bones[parent] ?? null, translation, scale));
  bone("hips", null, [0, 1, 0], [3, 2, 2]);
  bone("spine", "hips", [0, 0.2, 0], [3 * girth, 4, 2]);
  bone("neck", "spine", [0, 0.3, 0]);
  bone("head", "neck", [0, 0.1, 0], [2, 2.4, 2]);
  for (const [side, s] of [["left", 1], ["right", -1]]) {
    bone(`${side}Eye`, "head", [s * 0.04, 0.03, 0.1], [0.3, 0.3, 0.3]);
    bone(`${side}UpperArm`, "spine", [s * 0.2, 0.25, 0], [1, 0.8, 0.8]);
    bone(`${side}LowerArm`, `${side}UpperArm`, [s * 0.28 * reach, 0, 0], [1, 0.7, 0.7]);
    bone(`${side}Hand`, `${side}LowerArm`, [s * 0.26 * reach, 0, 0], [1, 0.4, 0.8]);
    bone(`${side}UpperLeg`, "hips", [s * 0.1, -0.1, 0], [1, 4, 1]);
    bone(`${side}LowerLeg`, `${side}UpperLeg`, [0, -0.45, 0], [1, 4, 1]);
    bone(`${side}Foot`, `${side}LowerLeg`, [0, -0.42, 0], [1, 0.5, 2]);
  }
  if (!neck) delete bones.neck;
  const shut = open.map((v) => v.map((n) => n / 10));
  const bytes = Buffer.from(new Float32Array([...box, ...open, ...shut].flat()).buffer), size = bytes.length / 3;
  const part = { attributes: { POSITION: 0 } };
  const expression = (index) => ({ morphTargetBinds: [{ node: nodes.findIndex((n) => n.mesh === 1), index, weight: 1 }] });
  const model = {
    asset: { version: "2.0" }, scene: 0, scenes: [{ nodes: [0] }], nodes: nodes.map(({ children, ...n }) => (children?.length ? { ...n, children } : n)),
    meshes: [{ primitives: [part] }, { primitives: [{ ...part, targets: [{ POSITION: 1 }, { POSITION: 2 }] }] }],
    accessors: [0, 1, 2].map((i) => ({ bufferView: i, componentType: 5126, count: box.length, type: "VEC3", min: [-0.05, i ? -0.06 : -0.05, -0.05], max: [0.05, 0.05, 0.05] })),
    bufferViews: [0, 1, 2].map((i) => ({ buffer: 0, byteOffset: i * size, byteLength: size })), buffers: [{ byteLength: bytes.length }],
    extensionsUsed: ["VRMC_vrm"], extensions: { VRMC_vrm: { specVersion: "1.0", meta: { name: "Box", authors: ["nobody"], licenseUrl: "https://vrm.dev/licenses/1.0/" },
      humanoid: { humanBones: Object.fromEntries(Object.entries(bones).map(([name, node]) => [name, { node }])) }, expressions: { preset: { aa: expression(ahOpens ? 0 : 1), oh: expression(0) } } } },
  };
  const chunk = (kind, data, pad) => {
    const full = Buffer.concat([data, Buffer.alloc(-data.length & 3, pad)]), head = Buffer.alloc(8);
    head.writeUInt32LE(full.length);
    head.write(kind, 4, "latin1");
    return Buffer.concat([head, full]);
  };
  const body = Buffer.concat([chunk("JSON", Buffer.from(JSON.stringify(model)), " "), chunk("BIN\0", bytes, 0)]), start = Buffer.alloc(12);
  start.write("glTF");
  start.writeUInt32LE(2, 4);
  start.writeUInt32LE(12 + body.length, 8);
  return Buffer.concat([start, body]).toString("base64");
}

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
