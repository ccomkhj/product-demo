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

Write `demos/<slug>/report.md` from it, also when the source is itself a report: the
answer first, then each claim you will use with the proof it rests on, then what speaks against them (a lost
test, a gap, an open step). For a pull request or any other code
change, follow `${CLAUDE_PLUGIN_ROOT}/references/pr-report.md`; it also orders the scenes and
lays out the page.

Read `${CLAUDE_PLUGIN_ROOT}/references/stage-page.md`, then write the storyboard it
describes into `report.md`: four to seven scenes, each a claim, its exhibit, the click that reveals it and
the state it ends in. When the report explains one thing (a flow, a comparison, a timeline),
one figure carries it and the scenes walk that figure; otherwise each scene gives its own
exhibit the stage. A long report gets the section the audience needs most; say which sections
you left out. No picture stands still for more than 15 s ("Storyboard first").

**Choose the figure** from the storyboard's claims, not from the topic:

| Most claims are about | Figure |
|---|---|
| How much, how long, in which order; words to read (a diff, a log, a table); who calls whom | 2D |
| What lies in front of, on or inside what; how a thing comes apart and fits together; a place | 3D |
| Both: the subject has real depth, and a flat drawing would prove the same claims | Ask |

The user's own word ("in 3D", `/product-demo:report-2d`) wins over the table. Layers that are only a way
of speaking (a software stack, a funnel) have no depth to show: 2D.

Show the report, the storyboard (each scene's claim, exhibit and reveal, plus the sections left out, and any point
against it that no scene says)
and the figure with its reason, and get the user's approval before building anything. A wrong claim costs
one line here; after step 2 it costs the page, its check and the script. On **Ask**, let the same question
offer both: what the viewer would see move in each, and that both prove the claims equally well (ADR-0018), so it is
a matter of taste. A 3D tour is about 1 MB larger.

## 2. Build the stage page

Read one module and follow it:

- 2D: `${CLAUDE_PLUGIN_ROOT}/skills/report-2d/SKILL.md`
- 3D: `${CLAUDE_PLUGIN_ROOT}/skills/report-3d/SKILL.md`

Done when the page shows every storyboard state from its URL hash alone.

## 3. Check it

Follow "Checking the page" in `stage-page.md`: run `check_page.mjs` until it says `page ok`, then look at
the picture it took of each state. A check that passes says
the page can be recorded; the cold read in step 5 says whether it explains anything.

## 4. Draft the spec

Write `demos/<slug>/demo.json` following "From states to scenes" in `stage-page.md` and
`${CLAUDE_PLUGIN_ROOT}/references/demo-spec.md`, with `purpose: "custom"`. Narration follows
the rules in the run skill's step 2 (only its narration paragraph; the browser stays closed), except the dry line:
a report's narration is plain throughout. It
says what the page cannot: why the claim matters, what would go wrong otherwise.

Resolve **Settings** (run skill) for the voice, presenter and viewport. Add the tour fields ("Tour" in `demo-spec.md`; their parts are
`data-part` on the page): a `state` on every click, a `part` where the voice names
one, an aside of about 25 words for each part a viewer would ask about (six at
most: they are voiced too, and can take longer to make than the video), and at most one `ask`, where the answer
surprises. A recorded video leaves them out: skip them if the user only wants the video. A page the 3D character
or the doodle presents (`stage_page.py` printed `character on`) always needs `state` and `part`, because the film is made from them; there, skip only the asides and the `ask`.

Run `preflight.py demos/<slug>/demo.json` (run skill, step 3) and settle its `stills` warning now: a new
reveal is a new page state, so it goes back to step 2.

## 5. Cold read

Do this before any voice is made: it takes a minute, and most readers change the script. Start a fresh sub-agent in the
viewer's role and give it only the numbered sheets (`sheet-1.png` …) that the last `check_page.mjs` run listed under
`look`, and the narration, scene by scene with the states it moves through: no report, storyboard or source. An older
sheet in `states/` may show a state the page has lost. Ask it:

- What changed, or what is the finding?
- For each scene, what on screen proves the claim?
- What should the viewer do or remember afterwards?
- Where did you have to guess, reread, or not know a word?
- Which picture is cluttered, or shows something other than what the voice is saying?
- From memory, two or three questions a viewer must be able to answer. Write them from the storyboard.

Compare its answers with the storyboard. Fix the page or the narration for each wrong answer,
missing proof and guess, rerun step 3 if the page changed, and repeat with a new sub-agent.
Done when a cold reader answers the first three and the memory questions as the storyboard does. After three rounds, show
the user what is still unclear.

Then check this yourself, since the cold reader has no report: every number a claim states, in digits or in words ("every ten
seconds"), on the sheets and in the narration, against `report.md`. Leave out dates, the PR's own number and a chart's
scale. A number `report.md` lacks is added there with its proof and shown at the script approval, or comes off (rerun step 3 if
the page changed).

## 6. Hand over to run

Continue with `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md` from its step 2, with this spec as
the draft. Open the numbered sheets that the last `check_page.mjs` run listed (`open` on macOS, `xdg-open` on Linux), so
the user sees the pages before they are voiced and recorded. Then show the scenes, the narration, the cold read's result and any number added to `report.md` in step 5, and
get the script approval, as one question. A page they want changed goes back to step 2.
Then its steps 3 to 7, with the take in one call (`references/mcp-recipes.md`, "A stage page is recorded in one call"). A page the 3D character or the doodle presents has no take: step 6 films it. The script approval covers how the video says it; what it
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
record again (or compose again, when a character or doodle presents it): a new page state is new visuals, so a compose-only re-run does not apply.
