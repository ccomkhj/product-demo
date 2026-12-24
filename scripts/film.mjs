// Usage: node scripts/film.mjs PAGE.html WIDTHxHEIGHT FROM TO
// Draws the frames FROM up to TO of a page that film.py directed, and writes them to stdout as JPEGs, end to end.
// The last line on stderr is the width of the character's box, or what went wrong.
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromePath, launch } from "./headless.mjs";

const QUALITY = 95;

if (!chromePath) {
  console.error("Chrome not found; set CHROME_PATH");
  process.exit(1);
}
const [source, size, from, to] = process.argv.slice(2);
const [width, height] = size.split("x").map(Number);
const { cdp, page, close } = await launch({ width, height });
let failure = null;
cdp.listeners.push(({ method, params }) => {
  if (method === "Runtime.exceptionThrown") failure ??= params.exceptionDetails.exception?.description ?? params.exceptionDetails.text;
});
process.stdout.on("error", () => {}); // each write reports it too; unheard, it would end us before Chrome is closed
const write = (bytes) => new Promise((done, fail) => process.stdout.write(bytes, (error) => (error ? fail(error) : done())));
let room;
try {
  await page.resize(width, height);
  // The computer's own setting would freeze the character in everybody's video.
  await cdp.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
  await page.goto(pathToFileURL(resolve(source)).href);
  room = await page.eval(`__film.open(${from})`);
  for (let frame = +from; frame < +to && !failure; frame++) {
    await page.eval(`__film.draw(${frame})`);
    const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: QUALITY, optimizeForSpeed: true });
    await write(Buffer.from(data, "base64"));
  }
} catch (error) {
  failure ??= error.message;
} finally {
  await close();
}
console.error(failure ?? room);
process.exit(failure ? 1 : 0);
