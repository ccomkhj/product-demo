// The recording page tells the user whether it hears them. Run by tests/test_own_voice.py with the
// address of a running recorder. Chrome's fake microphone beeps; a silent one stands in for a muted mic.
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";
import { chromePath, launch } from "../../scripts/headless.mjs";

if (!chromePath) {
  console.log("no Chrome");
  process.exit(0);
}
const { page, close } = await launch({
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
});
const says = (words) => `status.textContent.includes(${JSON.stringify(words)})`;
const until = async (what) => {
  for (let i = 0; i < 100; i++) {
    if (await page.eval(what)) return;
    await sleep(100);
  }
  throw new Error(`never happened: ${what} (page says: ${await page.eval("status.textContent")})`);
};
const tallest = `(() => {
  const { data, width, height } = wave.getContext('2d').getImageData(0, 0, wave.width, wave.height);
  let rows = 0;
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) if (data[(y * width + x) * 4 + 3]) { rows++; break; }
  return rows / height;
})()`;

try {
  await page.goto(process.argv[2]);
  await page.eval("record.click()");
  await until(says("I can hear you"));
  assert.equal(await page.eval("state.textContent"), "Recording");
  assert.ok((await page.eval(tallest)) > 0.2, "the voice moves the wave");
  await sleep(1200);
  await page.eval("stop.click()");
  await until("/^Recorded \\d+ second/.test(state.textContent)");
  assert.ok((await page.eval(tallest)) > 0.2, "the finished recording is drawn");
  assert.equal(await page.eval("save.disabled"), false);

  await page.eval(`navigator.mediaDevices.getUserMedia = async () => {
    const muted = new AudioContext(), tone = muted.createOscillator(), volume = muted.createGain();
    const out = muted.createMediaStreamDestination();
    volume.gain.value = 0.0001; tone.connect(volume).connect(out); tone.start();
    return out.stream;
  }; record.click()`);
  await until(says("I can't hear anything"));
  assert.ok((await page.eval(tallest)) < 0.1, "silence stays flat");
  await page.eval("stop.click()");
  await until(says("almost silent"));

  await page.goto(process.argv[2]);
  await page.eval(`navigator.mediaDevices.getUserMedia = async () => {
    const stereo = new AudioContext(), tone = stereo.createOscillator(), sides = stereo.createChannelMerger(2);
    const out = stereo.createMediaStreamDestination();
    tone.connect(sides, 0, 1); sides.connect(out); tone.start();
    return out.stream;
  }; record.click()`);
  await until(says("I can hear you"));
  await sleep(1200);
  await page.eval("stop.click()");
  await until("/^Recorded \\d+ second/.test(state.textContent)");
  assert.ok(await page.eval(says("Listen to the preview")), "a voice on the right channel only is not silence");
  assert.ok((await page.eval(tallest)) > 0.2, "and it is drawn");

  await page.goto(process.argv[2]);
  await page.eval("AudioContext.prototype.createMediaStreamSource = () => { throw new Error('no wave'); }; record.click()");
  await until(says("the wave can't be shown"));
  await sleep(1200);
  await page.eval("stop.click()");
  await until("/^Recorded \\d+ second/.test(state.textContent)");
  console.log("recorder flow ok");
} finally {
  await close();
}
