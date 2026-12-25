// Usage: node scripts/picture.mjs PAGE.html OUT.png WIDTHxHEIGHT
// Pictures one page in a headless Chrome of that size once its `ready` promise is kept, and fails when the page throws.
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromePath, launch } from "./headless.mjs";

const [source, out, size] = process.argv.slice(2);
const [width, height] = (size ?? "").split("x").map(Number);
if (!out || !width || !height) {
  console.error("usage: picture.mjs PAGE.html OUT.png WIDTHxHEIGHT");
  process.exit(1);
}
if (!chromePath) {
  console.error("Chrome not found; set CHROME_PATH");
  process.exit(1);
}
const { cdp, page, close } = await launch({ width, height });
let thrown = null;
cdp.listeners.push(({ method, params }) => {
  if (method === "Runtime.exceptionThrown") thrown ??= params.exceptionDetails.exception?.description ?? params.exceptionDetails.text;
});
try {
  await page.resize(width, height);
  await page.goto(pathToFileURL(resolve(source)).href);
  await page.eval("Promise.resolve(window.ready).then(() => Promise.all([...document.images].map((i) => i.decode())))");
  if (!thrown) page.save(out, await page.picture());
} finally {
  await close();
}
if (thrown) {
  console.error(thrown);
  process.exit(1);
}
