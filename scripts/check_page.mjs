// Check a stage page and picture every state, without the recording browser.
//
// Usage:
//   node scripts/check_page.mjs demos/<slug> [WIDTHxHEIGHT]
//
// Opens demos/<slug>/page/index.html (fold it first with stage_page.py) at 1440x810, a window of the
// recording's shape, and runs assets/stage-check.js. Writes to demos/<slug>/states/:
//   <state>.png    each state
//   sheet-1.png …  the states, six to a sheet, to look at first
//   moving.png     each state 0.3 s after its change, where things can cross or cover each other
//   phone.png      each state on a phone, where a tour is often opened
// With a demos/<slug>/demo.json, also checks that the state a scene ends on shows its expected text.
// Exits 1 when a rule is broken, an expected text is missing or the page throws.
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { pathToFileURL } from "node:url";
import { chromePath, launch } from "./headless.mjs";

const PHONE = [390, 844];
const PHONE_SETTLE_MS = 1500;
const PER_SHEET = 6;

function fail(message) {
  console.error(`check_page: error: ${message}`);
  process.exit(1);
}

const [demoDir, size = "1440x810"] = process.argv.slice(2);
if (!demoDir || !/^\d+x\d+$/.test(size)) fail("usage: check_page.mjs demos/<slug> [WIDTHxHEIGHT]");
const file = resolve(demoDir, "page", "index.html");
if (!existsSync(file)) fail(`no ${file}; fold the page first (stage_page.py)`);
if (!chromePath) fail("Chrome not found; set CHROME_PATH");

const [width, height] = size.split("x").map(Number);
const url = pathToFileURL(file).href;
const folder = join(demoDir, "states");
mkdirSync(folder, { recursive: true });

async function withBrowser(work) {
  const browser = await launch({ width, height });
  try {
    return await work(browser);
  } finally {
    await browser.close();
  }
}

const checked = withBrowser(async ({ cdp, page }) => {
  const thrown = new Set();
  const moving = [];
  const still = [];
  const texts = {};
  cdp.listeners.push(async (msg) => {
    if (msg.method === "Runtime.exceptionThrown") {
      const { exception, text } = msg.params.exceptionDetails;
      thrown.add((exception?.description ?? text).split("\n")[0]);
    }
    if (msg.method === "Runtime.bindingCalled") {
      const [state, onTheWay] = JSON.parse(msg.params.payload);
      const data = await page.picture();
      if (onTheWay) moving.push([state, data]);
      else {
        still.push([state, data]);
        texts[state] = await page.eval("document.body.innerText");
        page.save(join(folder, `${state}.png`), data);
      }
      await page.eval("__pictureTaken()");
    }
  });
  await page.resize(width, height);
  await cdp.send("Runtime.addBinding", { name: "__takePicture" });
  await page.goto(url);
  await page.eval(readFileSync(new URL("../assets/stage-check.js", import.meta.url), "utf8"));
  const { states, problems } = await page.eval(`__stageCheck((...shot) =>
    new Promise((done) => { window.__pictureTaken = done; __takePicture(JSON.stringify(shot)); }))`);
  return { states, problems, thrown, moving, still, texts };
});

const onPhone = withBrowser(async ({ page }) => {
  await page.resize(...PHONE);
  await page.goto(url);
  const pictures = [];
  for (const state of await page.eval('(document.body.dataset.states ?? "").split(/\\s+/).filter(Boolean)')) {
    await page.eval(`{ location.hash = ${JSON.stringify(state)}; }`);
    await sleep(PHONE_SETTLE_MS);
    pictures.push([state, await page.picture()]);
  }
  return pictures;
});

const [{ states, problems, thrown, moving, still, texts }, phone] = await Promise.all([checked, onPhone]);

// A wrong expected text would otherwise stop a take that is fine.
function missingOutcomes() {
  const spec = join(demoDir, "demo.json");
  if (!existsSync(spec)) return [];
  const oneLine = (text) => text.replace(/\s+/g, " ");
  const missing = [];
  let state = states[0];
  for (const { id, actions = [], expected_outcomes = [] } of JSON.parse(readFileSync(spec, "utf8")).scenes) {
    state = actions.findLast((action) => action.state)?.state ?? state;
    for (const { type, text } of expected_outcomes) {
      if (type === "visible_text" && !oneLine(texts[state] ?? "").includes(oneLine(text))) {
        missing.push(`scene "${id}" expects "${text}"\t${state}`);
      }
    }
  }
  return missing;
}
const missing = missingOutcomes();

const sheets = await withBrowser(async ({ page }) => {
  async function sheet(name, pictures, columns, tileWidth) {
    const tiles = pictures.map(([state, data]) => `<figure>${state}<img src="data:image/png;base64,${data}"></figure>`);
    const html = `<body style="margin:0;background:#d00;display:grid;gap:8px;grid-template-columns:repeat(${columns},${tileWidth}px)">
      <style>figure{margin:0;background:#fff;font:16px sans-serif}img{display:block;width:100%}</style>${tiles.join("")}</body>`;
    await page.resize(columns * (tileWidth + 8) - 8, 100);
    await page.eval(`document.open(), document.write(${JSON.stringify(html)}), document.close(),
      Promise.all([...document.images].map((i) => i.decode()))`);
    await page.resize(columns * (tileWidth + 8) - 8, await page.eval("document.body.scrollHeight"));
    page.save(join(folder, name), await page.picture());
    return name;
  }
  const written = [];
  for (let i = 0; i < still.length; i += PER_SHEET) {
    written.push(await sheet(`sheet-${i / PER_SHEET + 1}.png`, still.slice(i, i + PER_SHEET), 2, 1000));
  }
  if (moving.length) written.push(await sheet("moving.png", moving, 4, 500), await sheet("phone.png", phone, 6, 330));
  return written;
});

for (const message of thrown) console.log(`throws\t${message}`);
for (const { rule, detail, states: seen } of problems) console.log(`${rule}\t${detail}\t${seen.join(" ")}`);
for (const line of missing) console.log(`outcome\t${line}`);
const broken = problems.length + thrown.size + missing.length;
console.log(`page\t${broken ? `${broken} PROBLEMS` : "ok"}\t${states.length} states at ${size}`);
for (const name of sheets) console.log(`look\t${join(folder, name)}`);
process.exit(broken ? 1 : 0);
