// Run with: node --test tests/overlay/*.test.mjs
// The page check must picture every state it checks, and fail on a page a take would be wasted on.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromePath, foldedSkeleton } from "./harness.mjs";

const SCRIPT = fileURLToPath(new URL("../../scripts/check_page.mjs", import.meta.url));

function check(html, spec) {
  const demo = mkdtempSync(join(tmpdir(), "check-page-"));
  try {
    if (html) {
      mkdirSync(join(demo, "page"));
      writeFileSync(join(demo, "page", "index.html"), html);
    }
    if (spec) writeFileSync(join(demo, "demo.json"), JSON.stringify(spec));
    const { status, stdout, stderr } = spawnSync("node", [SCRIPT, demo], { encoding: "utf8" });
    return { status, stdout, stderr, pictures: html ? readdirSync(join(demo, "states")).sort() : [] };
  } finally {
    rmSync(demo, { recursive: true, force: true });
  }
}

describe("check_page", { skip: !chromePath && "Chrome not found" }, () => {
  test("a good page passes, with a picture of every state and one of a phone", () => {
    const { status, stdout, pictures } = check(foldedSkeleton("stage-2d.html"));

    assert.equal(status, 0, stdout);
    assert.match(stdout, /page\tok\t4 states/);
    assert.deepEqual(pictures, ["moving.png", "part=store.png", "phone.png", "sheet-1.png", "step=0.png", "step=1.png", "step=2.png"]);
  });

  test("a page that breaks a rule or throws fails, and says how", () => {
    const { status, stdout } = check(`<!doctype html><body data-states="a" style="margin:0;height:100vh;overflow:hidden">
      <p style="position:absolute;bottom:10px">Under the subtitles</p><script>nope()</script></body>`);

    assert.equal(status, 1);
    assert.match(stdout, /^band\t.*Under the subtitles/m);
    assert.match(stdout, /^throws\t.*nope is not defined/m);
  });

  test("a scene that expects text its last state does not show fails before the take", () => {
    const scene = (id, state, text) => ({ id, actions: [{ type: "click", state }, { type: "point" }], expected_outcomes: [{ type: "visible_text", text }] });
    const { status, stdout } = check(foldedSkeleton("stage-2d.html"), { scenes: [
      scene("shown", "step=1", "First claim"),
      scene("moved-on", "step=2", "First claim"),
    ] });

    assert.equal(status, 1, stdout);
    assert.deepEqual(stdout.split("\n").filter((line) => line.startsWith("outcome")), ['outcome\tscene "moved-on" expects "First claim"\tstep=2']);
  });

  test("without a folded page it says to fold one", () => {
    const { status, stderr } = check(null);

    assert.equal(status, 1);
    assert.match(stderr, /fold the page first/);
  });
});
