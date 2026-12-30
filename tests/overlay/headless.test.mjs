// Run with: node --test tests/overlay/*.test.mjs
// An unattended run must end when its Chrome sticks or dies, and say where, instead of waiting for someone to notice.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { chromePath, launch } from "../../scripts/headless.mjs";

const HELPER = new URL("../../scripts/headless.mjs", import.meta.url).href;
const SILENCE_MS = 5000; // set after the launch, since a cold Chrome on a CI runner can need longer than this to start

/** Only the browsers this test started: the computer's owner may have a Chrome of their own open. */
const chromes = () => pgrep("-P", String(process.pid));

const pgrep = (...by) => spawnSync("pgrep", by, { encoding: "utf8" }).stdout.split("\n").filter(Boolean).map(Number);

const run = (script) => spawnSync("node", ["--input-type=module", "-e", script], { encoding: "utf8" }).stdout;

/** How a step ended; a step that never ends must fail the test, not hang it. */
async function end(step, withinMs) {
  const timer = new AbortController();
  try {
    return await Promise.race([
      step.then((value) => ({ value }), (error) => ({ error: error.message })),
      sleep(withinMs, { error: "STILL WAITING" }, { signal: timer.signal }),
    ]);
  } finally {
    timer.abort();
  }
}

describe("a headless Chrome", { skip: !chromePath && "Chrome not found" }, () => {
  test("that stops answering ends every wait, and names the step it stuck on", async () => {
    const { cdp, page, close } = await launch();
    cdp.silenceMs = SILENCE_MS;
    try {
      process.kill(chromes()[0], "SIGSTOP");
      const ends = await Promise.all(
        [page.goto("data:text/html,stuck"), page.eval("1 + 1"), cdp.once("Page.loadEventFired")].map((s) => end(s, 3 * SILENCE_MS)),
      );

      for (const { error } of ends) assert.match(error, /no answer.*Page\.navigate data:text\/html,stuck/);
      assert.match((await end(page.eval("2 + 2"), 1000)).error, /no answer.*2 \+ 2/, "a later step fails at once");
    } finally {
      await close();
    }
  });

  test("that dies ends the wait at once", async () => {
    const { page, close } = await launch();
    try {
      const waiting = end(page.eval("new Promise(() => {})"), 5000);
      process.kill(chromes()[0], "SIGKILL");

      assert.match((await waiting).error, /Runtime\.evaluate new Promise/);
    } finally {
      await close();
    }
  });

  test("with a page busy for longer than Chrome may be silent still gives the answer", async () => {
    const { cdp, page, close } = await launch();
    cdp.silenceMs = SILENCE_MS;
    try {
      const busy = `{ const end = Date.now() + ${2 * SILENCE_MS}; while (Date.now() < end); "done"; }`;

      assert.deepEqual(await end(page.eval(busy), 4 * SILENCE_MS), { value: "done" });
    } finally {
      await close();
    }
  });

  test("goes to another state of the page it is on, which loads nothing", async () => {
    const { page, close } = await launch();
    try {
      for (const state of ["step=0", "step=1", "step=1"]) {
        assert.deepEqual(await end(page.goto(`data:text/html,tour#${state}`), 5000), { value: undefined });
        assert.equal(await page.eval("location.hash"), `#${state}`);
      }
    } finally {
      await close();
    }
  });

  test("has only the page to look at open, since a new tab beside it calls Google", async () => {
    const { cdp, page, close } = await launch();
    try {
      await page.goto("data:text/html,ours");
      const { targetInfos } = await cdp.send("Target.getTargets");

      assert.deepEqual(targetInfos.filter((t) => t.type === "page").map((t) => t.url), ["data:text/html,ours"]);
    } finally {
      await close();
    }
  });

  test("does not outlive a script that ends without closing it", async () => {
    const script = `import { launch } from ${JSON.stringify(HELPER)};
      import { spawnSync } from "node:child_process";
      await launch();
      process.stdout.write(spawnSync("pgrep", ["-P", String(process.pid)]).stdout);
      throw new Error("a check failed");`;
    const pid = Number(run(script).split("\n")[0]);

    assert.ok(pid > 0);
    await sleep(2000); // a killed Chrome needs a moment to be gone
    assert.throws(() => process.kill(pid, "SIGKILL"), { code: "ESRCH" });
  });
});

describe("a Chrome that never gets as far as a page", () => {
  /** Launches a stand-in for Chrome, since the real one sticks too rarely to wait for. */
  async function launchFake(name, source) {
    const folder = mkdtempSync(join(tmpdir(), "fake-chrome-"));
    const before = process.env.CHROME_PATH;
    process.env.CHROME_PATH = join(folder, "chrome");
    try {
      writeFileSync(process.env.CHROME_PATH, source, { mode: 0o755 });
      const helper = await import(`${HELPER}?${name}`); // it looks for Chrome when it is loaded
      const { error } = await end(helper.launch({ silenceMs: 1000 }), 8000);
      return { error, left: pgrep("-f", folder) };
    } finally {
      spawnSync("pkill", ["-KILL", "-f", folder]);
      if (before === undefined) delete process.env.CHROME_PATH;
      else process.env.CHROME_PATH = before;
      rmSync(folder, { recursive: true, force: true });
    }
  }

  const SILENT = `
      const profile = process.argv.find((a) => a.startsWith("--user-data-dir=")).split("=")[1];
      const server = require("node:net").createServer(() => {});
      server.listen(0, "127.0.0.1", () => require("node:fs").writeFileSync(profile + "/DevToolsActivePort", server.address().port + "\\n"));`;

  test("because it takes the connection and says nothing ends the launch", async () => {
    const { error, left } = await launchFake("silent", `#!/usr/bin/env node${SILENT}`);

    assert.match(error, /no answer.*first page/);
    assert.deepEqual(left, []);
  });

  test("because it stuck while forking a helper leaves no copy of itself", async () => {
    const { error, left } = await launchFake("forked", `#!/bin/sh
      ( while :; do sleep 1; done ) &
      exec node -e '${SILENT}' -- "$@"`);

    assert.match(error, /no answer.*first page/);
    assert.deepEqual(left, []);
  });

  test("because it exits ends the launch at once", async () => {
    const { error, left } = await launchFake("exits", "#!/bin/sh\nexit 3\n");

    assert.match(error, /exited.*3/);
    assert.deepEqual(left, []);
  });
});
