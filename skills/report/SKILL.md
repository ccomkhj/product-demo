---
name: report
description: Narrated walkthrough video of a report, finding or design, by rebuilding it as an interactive one-screen stage page and recording that. Use when the user wants to present, explain or share a report, an analysis, an architecture or a pull request as a video, or says a recorded report was hard to follow.
argument-hint: "<report file or what to explain> [for <audience>]"
---

# Report walkthrough

Turns a report into a **stage page** and then into a narrated video. A page written for
reading makes a poor recording: the only motion is a cursor over a wall of text. So the
report is rebuilt as one screen with a few states, each reached by a click on the thing it
explains, and `/product-demo:run` records that.

The plugin root is `${CLAUDE_PLUGIN_ROOT}`. This skill owns the storyboard, the page and the
draft spec. Voice, recording, compose and verify belong to
`${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`; don't restate or shortcut its steps.

## 1. Source and storyboard

Find the source: a file the user names (HTML, Markdown, a PR or issue), or findings from
this conversation. Read all of it. Ask only for what is missing: who will watch, and what
they should know afterwards.

Read `${CLAUDE_PLUGIN_ROOT}/references/stage-page.md`, then write the storyboard it
describes: four to seven scenes, each a claim, its evidence, the click that reveals it and
the state it ends in. Pick the one figure that carries the report (a flow, a comparison, a
table with drill-down, a timeline) and let the scenes walk it. A long report gets the
section the audience needs most; say which sections you left out.

Pick a short slug. If `demos/<slug>/` exists, ask whether to replace it or use a new slug,
as in step 1 of the run skill.

Show the storyboard (each scene's claim, evidence and reveal, plus the sections left out)
and get the user's approval before building anything. A wrong claim costs one line here; after
step 2 it costs the page, its check and the script.

## 2. Build the stage page

Copy `${CLAUDE_PLUGIN_ROOT}/assets/stage-page.html` to `demos/<slug>/page/index.html` and
replace its figure, steps and panels with the storyboard's. Keep its layout, text sizing and
hash handling unless a rule in `stage-page.md` is better served another way.

Done when the page shows every storyboard state from its URL hash alone.

## 3. Check it where it will be recorded

Follow "Checking the page" in `stage-page.md`: open the page in the Chrome DevTools MCP
browser at the recording size, run the stage check until it returns `ok: true`, then
screenshot each state and look at it. A check that passes says the page can be recorded,
not that it explains anything: compare each state with its claim.

## 4. Draft the spec

Write `demos/<slug>/demo.json` following "From states to scenes" in `stage-page.md` and
`${CLAUDE_PLUGIN_ROOT}/references/demo-spec.md`, with `purpose: "custom"`. Narration follows
the run skill's step 2 rules. It says what the page cannot: why the claim matters, what
would go wrong otherwise. Don't read the panel aloud.

## 5. Hand over to run

Continue with `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md` from its step 2, with this spec as
the draft: resolve **Settings**, show the scenes and narration, and get the script approval.
Then its steps 3 to 7 unchanged. The script approval covers how the video says it; what it
argues was approved in step 1, so a claim that changes here goes back there.

When the user asks to change the page after a take, fix the page, rerun step 3, and record
again: a new page state is new visuals, so a compose-only re-run does not apply.
