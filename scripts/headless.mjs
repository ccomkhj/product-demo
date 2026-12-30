// A headless Chrome to look at pages with, so checks need neither the recording browser nor an npm install.
// Talks the DevTools protocol over Node's built-in WebSocket (Node 22 or newer).
import { spawn, spawnSync } from "node:child_process";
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

// Each launch asks macOS for an App Nap assertion, and once in a while the browser deadlocks in that call. This setting
// spares it, but only as a property list, which Chrome also takes for the one start page it allows: a new tab.
const START = process.platform === "darwin" ? ["-NSAppSleepDisabled", "<true/>"] : ["about:blank"];

const SILENCE_MS = 30_000;
const PING_MS = 1000;

class Cdp {
  constructor(silenceMs) {
    this.silenceMs = silenceMs;
    this.nextId = 1;
    this.pending = new Map(); // every wait on Chrome, oldest first
    this.listeners = [];
    this.unanswered = 0;
    // Counted in pings, not read off a clock: after a computer's sleep Chrome gets the time to answer.
    this.pinging = setInterval(() => this.ping(), PING_MS);
  }
  connect(url) {
    return this.wait("the DevTools socket", ({ resolve }) => {
      this.ws = new WebSocket(url);
      this.ws.addEventListener("open", resolve, { once: true });
      this.ws.addEventListener("close", () => this.end("Chrome closed the connection"));
      this.ws.addEventListener("message", (ev) => {
        this.unanswered = 0;
        const msg = JSON.parse(ev.data);
        if (msg.id) {
          const step = this.pending.get(msg.id);
          msg.error ? step?.reject(new Error(msg.error.message)) : step?.resolve(msg.result);
        } else if (msg.method) {
          for (const l of this.listeners) l(msg);
        }
      });
    });
  }
  // The browser itself answers this, also while a page is busy, so a slow page is not taken for a stuck Chrome.
  ping() {
    if (!this.pending.size) this.unanswered = 0;
    else if (this.unanswered++ * PING_MS >= this.silenceMs) this.end(`Chrome gave no answer for ${this.silenceMs / 1000} s`);
    else if (this.ws?.readyState === WebSocket.OPEN) this.ws.send('{"id":0,"method":"Browser.getVersion"}');
  }
  end(why) {
    if (this.ended) return;
    this.ended = why;
    clearInterval(this.pinging);
    const [oldest] = this.pending.values();
    for (const { reject } of this.pending.values()) reject(this.lost(oldest.name));
  }
  lost(name) {
    return new Error(`${this.ended}, waiting for ${name.replace(/\s+/g, " ").trim().slice(0, 200)}`);
  }
  // Every wait goes through here, or a Chrome that sticks or dies would leave it waiting forever.
  wait(name, start) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      if (this.ended) return reject(this.lost(name));
      const settle = (how) => (value) => this.pending.delete(id) && how(value);
      const step = { id, name, resolve: settle(resolve), reject: settle(reject) };
      this.pending.set(id, step);
      start(step);
    });
  }
  send(method, params = {}) {
    return this.wait(`${method} ${params.url ?? params.expression ?? ""}`, ({ id }) =>
      this.ws.send(JSON.stringify({ id, method, params })));
  }
  once(method, of = "") {
    return this.wait(`${method} ${of}`, ({ resolve }) => {
      const l = (msg) => {
        if (msg.method === method) {
          this.listeners = this.listeners.filter((x) => x !== l);
          resolve(msg.params);
        }
      };
      this.listeners.push(l);
    });
  }
  close() {
    this.pending.clear(); // nobody waits for these any more, and a rejection nobody catches would end node
    this.end("Chrome was closed");
    this.ws?.close();
  }
}

export async function launch({ width = 1280, height = 800, args = [], silenceMs = SILENCE_MS } = {}) {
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
      ...START,
    ],
    { stdio: "ignore" },
  );
  const cdp = new Cdp(silenceMs);
  proc.once("exit", (code, signal) => cdp.end(`Chrome exited (${signal ?? code})`));
  // A script that fails elsewhere ends without close(), and a stuck Chrome would stay for days.
  // One that stuck while forking a helper leaves a copy, which only the profile in its command line tells from other Chromes.
  const kill = () => {
    proc.kill("SIGKILL");
    spawnSync("pkill", ["-KILL", "-f", profile]);
  };
  process.once("exit", kill);

  async function close() {
    cdp.close();
    kill();
    process.removeListener("exit", kill);
    await sleep(200);
    rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); // Chrome's helpers write until they die
  }

  // A cold Chrome on a CI runner can take over 10 s to open its DevTools port.
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 300 && !existsSync(portFile) && !cdp.ended; i++) await sleep(100);
  if (!existsSync(portFile)) cdp.end("Chrome opened no DevTools port");
  try {
    // A page of our own: the new tab is not blank, and its load event could pass for the first goto's.
    const { id, webSocketDebuggerUrl } = await cdp.wait("the first page", ({ resolve, reject }) => {
      const port = readFileSync(portFile, "utf8").split("\n")[0];
      fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" }).then((r) => r.json()).then(resolve, reject);
    });
    await cdp.connect(webSocketDebuggerUrl);
    // The start page would run on beside ours, and a new tab calls Google. Chrome answers a close before the page is gone.
    const others = async () => (await cdp.send("Target.getTargets")).targetInfos.filter((t) => t.type === "page" && t.targetId !== id);
    for (const { targetId } of await others()) await cdp.send("Target.closeTarget", { targetId });
    for (let i = 0; i < 100 && (await others()).length; i++) await sleep(20);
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
    // Only a new document has a loader and a load event; another #state of the same page has neither.
    const { loaderId } = await cdp.send("Page.navigate", { url });
    if (loaderId) await cdp.once("Page.loadEventFired", url);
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
