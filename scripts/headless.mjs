// A headless Chrome to look at pages with, so checks need neither the recording browser nor an npm install.
// Talks the DevTools protocol over Node's built-in WebSocket (Node 22 or newer).
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Chromium.app/Contents/MacOS/Chromium",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
].filter(Boolean);

export const chromePath = CHROME_CANDIDATES.find((p) => existsSync(p));

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = [];
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      } else if (msg.method) {
        for (const l of this.listeners) l(msg);
      }
    });
  }
  send(method, params = {}) {
    const id = this.nextId++;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }
  once(method) {
    return new Promise((resolve) => {
      const l = (msg) => {
        if (msg.method === method) {
          this.listeners = this.listeners.filter((x) => x !== l);
          resolve(msg.params);
        }
      };
      this.listeners.push(l);
    });
  }
}

export async function launch({ width = 1280, height = 800, args = [] } = {}) {
  const profile = mkdtempSync(join(tmpdir(), "product-demo-chrome-"));
  const proc = spawn(
    chromePath,
    [
      "--headless=new",
      "--remote-debugging-port=0",
      `--user-data-dir=${profile}`,
      "--no-first-run",
      "--no-default-browser-check",
      `--window-size=${width},${height}`,
      // CI has no graphics card, and a tour's sound starts from a scripted click.
      "--enable-unsafe-swiftshader",
      "--autoplay-policy=no-user-gesture-required",
      ...args,
      "about:blank",
    ],
    { stdio: "ignore" },
  );

  let ws;
  async function close() {
    ws?.close();
    proc.kill("SIGKILL");
    await sleep(200);
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); // Chrome's helpers write until they die
  }

  // A cold Chrome on a CI runner can take over 10 s to open its DevTools port.
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 300 && !existsSync(portFile); i++) await sleep(100);
  try {
    const port = readFileSync(portFile, "utf8").split("\n")[0];
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
    await new Promise((r, j) => {
      ws.addEventListener("open", r, { once: true });
      ws.addEventListener("error", j, { once: true });
    });
    const cdp = new Cdp(ws);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    // Chrome takes "reduce motion" from the computer; a check would then miss what moves, and a film would stand still.
    await cdp.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
    return { cdp, close, page: pageOf(cdp) };
  } catch (err) {
    // Leave nothing running, or node waits on Chrome instead of exiting.
    await close();
    throw err;
  }
}

const pageOf = (cdp) => ({
  async goto(url) {
    const loaded = cdp.once("Page.loadEventFired");
    await cdp.send("Page.navigate", { url });
    await loaded;
  },
  async eval(expression) {
    const r = await cdp.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) {
      throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    }
    return r.result.value;
  },
  // The page's size itself, not the window's: a headless window loses some of its height to a hidden toolbar.
  resize: (width, height) =>
    cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false }),
  picture: async () => (await cdp.send("Page.captureScreenshot", { format: "png" })).data,
  save: (path, picture) => writeFileSync(path, Buffer.from(picture, "base64")),
});
