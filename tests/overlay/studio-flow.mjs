// One visit to the studio, the way a user makes it: drag the camera, record, watch it in place, finish.
// Run by tests/test_studio.py with the address of a running studio. Chrome's fake camera shows a
// timer and its fake microphone beeps.
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";
import { chromePath, launch } from "../../scripts/headless.mjs";

if (!chromePath) {
  console.log("no Chrome");
  process.exit(0);
}
const { page, cdp, close } = await launch({
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
});
const thrown = [];
cdp.listeners.push((m) => m.method === "Runtime.exceptionThrown" && thrown.push(m.params.exceptionDetails.exception?.description));
const until = async (what, seconds = 30) => {
  for (let i = 0; i < seconds * 10; i++) {
    if (await page.eval(what)) return;
    await sleep(100);
  }
  throw new Error(`never happened: ${what} (page says: ${await page.eval("$('say').textContent")})`);
};
const mouse = (type, x, y) => cdp.send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: 1, clickCount: 1 });
const middle = (id) => page.eval(`(r => [r.x + r.width / 2, r.y + r.height / 2])($('${id}').getBoundingClientRect())`);
const click = async (id) => {
  await page.eval(`$('${id}').scrollIntoView({ block: "center" })`);
  const at = await middle(id);
  await mouse("mousePressed", ...at);
  await mouse("mouseReleased", ...at);
};

try {
  await page.goto(process.argv[2]);
  await until("state && !$('record').disabled && !me.hidden && demo.readyState >= 2");

  const [x, y] = await middle("me");
  const stage = await page.eval("(r => [r.right, r.top])($('stage').getBoundingClientRect())");
  await mouse("mousePressed", x, y);
  await mouse("mouseMoved", stage[0] - 60, stage[1] + 60);
  await mouse("mouseReleased", stage[0] - 60, stage[1] + 60);
  assert.equal(await page.eval("corner"), "top-right");

  await page.eval("seek(3)");
  await click("record");
  await until("mode === 'recording'");
  assert.equal(await page.eval("demo.paused"), true);
  await sleep(2500);
  await click("record");
  await until("mode === 'idle' && state.clips.length === 1 && state.clips[0].cues.length");
  assert.equal(await page.eval("document.querySelector('.card textarea').value"), "Look here.");

  // a take that could not be saved is only given up when the user says so
  await page.eval("window.asked = 0; window.confirm = () => { asked++; return false; }; unsaved = { chunks: [] }; void record()");
  assert.deepEqual(await page.eval("[asked, mode, !!unsaved, $('say').querySelector('button').textContent]"), [1, "idle", true, "Save again"]);
  await page.eval("unsaved = null; say('')");

  await page.eval("seek(2.5)");
  await click("play");
  await until("playing && !clip.paused && demo.paused");
  await until("!playing && !demo.paused && demo.currentTime > 3");

  await click("finish");
  await until("state.render.state === 'done'", 60);
  await until("!$('result').hidden && $('result').duration > 7");
  assert.equal(await page.eval("stream"), null, "the camera is off once the video is made");
  await click("done");
  await until("closed");
  assert.deepEqual(thrown, []);
} finally {
  await close();
}
