---
name: report
description: Narrated walkthrough video of a report, finding or design, by rebuilding it as an interactive one-screen stage page, flat (2D) or in 3D, and recording that; also shareable as an interactive narrated page viewers can listen to and click. Use when the user wants to present, explain or share a report, an analysis, an architecture or a pull request as a video, or says a recorded report was hard to follow.
argument-hint: "<report file or what to explain> [for <audience>] [in 2D | in 3D]"
---

# Report walkthrough

Turns a report into a **stage page** and then into a narrated video. A page written for
reading makes a poor recording: the only motion is a cursor over a wall of text. So the
report is rebuilt as one screen with a few states, each reached by a click on the thing it
explains, and `/product-demo:run` records that.

The plugin root is `${CLAUDE_PLUGIN_ROOT}`. This skill owns the storyboard, the choice of figure, the
checks and the draft spec. How to build the figure belongs to one of two modules, opened in step 2.
Voice, recording, compose and verify belong to `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`; don't
restate or shortcut its steps.

**Read each file when its step says so, not before**, and never the module you did not choose, a folded
`page/index.html` or `*-tour.html` (over a megabyte in 3D), or `assets/three.min.js`.

## 1. Report, storyboard and figure

Find the source: a file the user names (HTML, Markdown, a PR or issue), or findings from
this conversation. Read all of it. Ask only for what is missing: who will watch, and what
they should know afterwards.

Pick a short slug. If `demos/<slug>/` exists, ask whether to replace it or use a new slug,
as in step 1 of the run skill.

Unless the source is already a written report, write `demos/<slug>/report.md` from it: the
answer first, then each claim with the proof it rests on. For a pull request or any other code
change, follow `${CLAUDE_PLUGIN_ROOT}/references/pr-report.md`; it also orders the scenes and
lays out the page.

Read `${CLAUDE_PLUGIN_ROOT}/references/stage-page.md`, then write the storyboard it
describes into `report.md`: four to seven scenes, each a claim, its exhibit, the click that reveals it and
the state it ends in. When the report explains one thing (a flow, a comparison, a timeline),
one figure carries it and the scenes walk that figure; otherwise each scene gives its own
exhibit the stage. A long report gets the section the audience needs most; say which sections
you left out.

**Choose the figure** from the storyboard's claims, not from the topic:

| Most claims are about | Figure |
|---|---|
| How much, how long, in which order; words to read (a diff, a log, a table); who calls whom | 2D |
| What lies in front of, on or inside what; how a thing comes apart and fits together; a place | 3D |
| Both: the subject has real depth, and a flat drawing would prove the same claims | Ask |

The user's own word ("in 3D", `/product-demo:report-2d`) wins over the table. Layers that are only a way
of speaking (a software stack, a funnel) have no depth to show: 2D.

Show the report, the storyboard (each scene's claim, exhibit and reveal, plus the sections left out)
and the figure with its reason, and get the user's approval before building anything. A wrong claim costs
one line here; after step 2 it costs the page, its check and the script. On **Ask**, let the same question
offer both: what the viewer would see move in each, and that both prove the claims equally well (ADR-0018), so it is
a matter of taste. A 3D tour is about 1 MB larger.

## 2. Build the stage page

Read one module and follow it:

- 2D: `${CLAUDE_PLUGIN_ROOT}/skills/report-2d/SKILL.md`
- 3D: `${CLAUDE_PLUGIN_ROOT}/skills/report-3d/SKILL.md`

Done when the page shows every storyboard state from its URL hash alone.

## 3. Check it where it will be recorded

Follow "Checking the page" in `stage-page.md`: open the page in the Chrome DevTools MCP
browser at the recording size, run the stage check until it returns `ok: true`, then
screenshot each state to `demos/<slug>/states/<state>.png` and look at it. A check that passes says
the page can be recorded; the cold read in step 5 says whether it explains anything.

## 4. Draft the spec

Write `demos/<slug>/demo.json` following "From states to scenes" in `stage-page.md` and
`${CLAUDE_PLUGIN_ROOT}/references/demo-spec.md`, with `purpose: "custom"`. Narration follows
the run skill's step 2 rules, except the dry line: a report's narration is plain throughout. It
says what the page cannot: why the claim matters, what would go wrong otherwise.

Add the tour fields ("Tour" in `demo-spec.md`): a `state` on every click, a `part` where the voice names
one, an aside for each part a viewer would ask about, and at most one `ask`, where the answer
surprises. They cost the video nothing. Skip them if the user only wants the video.

## 5. Cold read

Start a fresh sub-agent and give it only the screenshots of step 3 and the narration, in scene
order: no report, storyboard or source. Ask it:

- What changed, or what is the finding?
- For each scene, what on screen proves the claim?
- What should the viewer do next?
- Where did you have to guess?

Compare its answers with the storyboard. Fix the page or the narration for each wrong answer,
missing proof and guess, rerun step 3 if the page changed, and repeat with a new sub-agent.
Done when a cold reader answers the first three as the storyboard does. After three rounds, show
the user what is still unclear.

## 6. Hand over to run

Continue with `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md` from its step 2, with this spec as
the draft: resolve **Settings**, show the scenes, the narration and the cold read's result, and
get the script approval.
Then its steps 3 to 7 unchanged. The script approval covers how the video says it; what it
argues was approved in step 1, so a claim that changes here goes back there.

## 7. Tour

After the video, unless the user declined it, make the page itself shareable:

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/tour.py demos/<slug>
```

It writes `demos/<slug>/<slug>-tour.html` from the same page, spec and audio, and prints when each view
changes. Open it in the browser, press play, click one part and answer the `ask`, then
`close_page`. Hand it over next to the video and say what each is for: the video to post or send,
the tour to open in a meeting or explore alone (ADR-0017).

When the user asks to change the page after a take, fix the page, rerun steps 3 and 5, and
record again: a new page state is new visuals, so a compose-only re-run does not apply.
