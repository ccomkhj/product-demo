# Stage page

A stage page is a report rebuilt for recording: one screen, a few states, and every state
reached by a click on the thing it explains. A page written for reading records badly
(ADR-0014): nothing moves but the cursor, the text is small, and subtitles land on content.

This is the guide for every stage page, whatever its figure. How to build a flat or a 3D figure is in
that figure's own module, `skills/report-2d` or `skills/report-3d`; the report skill says which to open.
The shipped skeletons already follow every rule here, and `${CLAUDE_PLUGIN_ROOT}/assets/stage-check.js`
checks the rules marked ✓ in the recording browser (see "Checking the page"). Each rule exists because
of how the recorder works; when a rule and a design idea disagree, the rule wins.

## Storyboard first

Write the storyboard before any HTML: an ordered list of scenes, each with

- **claim**: the one sentence the viewer should keep;
- **exhibit**: the real thing on screen that proves the claim: a diff hunk, an output, a
  measured number, a quoted line, or a figure of how the parts connect. A box that restates the
  claim is a label, not an exhibit;
- **reveal**: the click that brings the exhibit up, on the subject itself;
- **state**: the URL hash the scene ends in.

Four to seven scenes. A report with more to say gets several stage pages, one per section,
not a longer one. Every claim and number comes from the source report; carry over its
caveats ("not verified", "per issue") and never fill a gap with a plausible detail.

## Files

| Path | What |
|------|------|
| `demos/<slug>/page/src/index.html` | The source you write, from the module's skeleton |
| `demos/<slug>/page/src/*` | Its pictures. Shared code (`stage.js`, `stage.css` and what the skeleton names) is found in the plugin; don't copy it. |
| `demos/<slug>/page/index.html` | The folded page: what is checked, recorded and shared. Never read or edit it. |

Fold after every change:

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/stage_page.py demos/<slug>
```

`assets/stage.js` gives every page its states, steps, panels, arrow keys and what a tour needs, from
attributes explained in the comment at its top; the comment at the top of `assets/stage.css` lists the
classes for words and numbers. A page that names a state it lacks fails on loading, so
look at the console first when nothing shows.

## Rules

| ✓ | Rule | Why |
|---|------|-----|
| ✓ `one-screen` | The page never scrolls: `100vh`, `overflow: hidden`. | A scroll is the only motion a reading page offers, and it moves content under the subtitles. |
| | One document. A state change sets `location.hash` and nothing else; no links to other pages. | The overlay lives in the document. A real navigation removes it and swallows the ripple. |
| ✓ `states` | `<body data-states="step=0 step=1 …">` lists every hash a scene starts from or ends in, and loading the page at that hash shows that state. | Each scene's `url` names its start state, and the check visits each one. |
| | A reveal is a click on its subject: the arrow, the box, the row. A Next button is only for a human presenter. | The ripple lands on the clicked element, so the viewer's eye is already where the change happens. |
| | No hover-only content, no drag, no native tooltips. | The demo spec has no such actions (`demo-spec.md`), so the recording can never show them. |
| ✓ `named-targets` | Every clickable element has a name (`aria-label` or its text), unique among the visible ones. Give SVG groups `role="button"` and `tabindex="0"`. | Targets are resolved from words against the page snapshot; an unnamed or duplicate one is ambiguous. |
| ✓ `target-size` | A click target is at least 28 px on its short side at the recording size, with its label beside it, not under its centre. | The ripple's core is 24 px and sits on the target's centre for 0.9 s. |
| ✓ `reachable` | The centre of every click target is inside the window with nothing on top of it. | The recording clicks the centre, so a covered target clicks whatever covers it. |
| ✓ `readable` | The name on a target is whole and clear of every other target's name. | The narration says the name and the viewer looks for it. |
| ✓ `settles` | The page answers a click at once and all motion is over within 1.5 s. No endless animation: no spinners, pulses, marching lines or canvas that keeps drawing. | Compose drops still frames to remove the agent's pauses. A page that never stops moving keeps every pause, and the next action plays late. |
| ✓ `band` | Nothing sits in the bottom 20% of the window. | Burned-in subtitles and the presenter bubble cover it (the subtitle band). |
| | Size text in `rem`: `stage.css` ties it to the window's shorter side. | The recording window is rarely as tall as asked (1920×1080 often comes back 836 px tall), and compose scales the take up. |
| | Pin the theme (`data-theme="light"` or dark), and keep red for the ripple alone. | A system-theme page records differently per machine; a red highlight reads as a click. |
| | Same page every load: no `localStorage`, no network, no clock, no randomness. One self-contained file. | A scene must start from the state its `url` names, on any take. |

## Making the click read

The click is the cause and the page change is its effect, so stage the answer outward from the
click: the clicked part lights first, then what it leads to, then the side panel. Keep what answers
the click inside the ripple's 0.9 s; 1.5 s is the limit for the last of the motion. Dim what the
step is not about instead of hiding it, so the viewer keeps their place.

One state, one claim. The exhibit gets the most space. A side panel holds the claim, what in
the exhibit proves it and at most one plain-words analogy; if it needs more, it is two states.

## Checking the page

In the recording browser, at the recording size (`mcp-recipes.md`, "Recording start and
stop", steps 1 to 3):

```
cp ${CLAUDE_PLUGIN_ROOT}/assets/stage-check.js demos/<slug>/stage-check.js
evaluate_script({ pageId, sourcePath: "<abs path>/demos/<slug>/stage-check.js", format: "script" })
evaluate_script({ pageId, function: "() => __stageCheck()" })
```

The first call returns `"stage check installed"` (it reads the copy for the same reason as the
overlay, `mcp-recipes.md`). The second returns
`{ ok, viewport, states, problems }`; each problem has its `rule`, a `detail` naming the
element, and the `states` it was seen in. Fix the page and run it again until `ok` is true.
A window resize changes the result, so run it at the size the take will use. A `settles` that a second
run does not repeat was a busy machine, not the page.

The check cannot see the unmarked rules or whether the page is any good. After it passes,
take a screenshot of each state and look: the figure fills its space, the lit parts are the
ones the claim is about, and nothing overlaps. Look at one state at 390×844 too; a tour is often
opened on a phone.

## From states to scenes

One scene per state change, in storyboard order:

- `url`: the page at the hash the scene **starts** from. The first scene starts at the
  overview; each later one starts where the previous scene ended, so nothing loads between
  scenes.
- First action: the `click` on the reveal, with an `at` phrase where the narration first
  names it. Name the target as the snapshot does ("the 2 who is this? arrow button").
- Then `point` at what the narration mentions next. One click per narration beat; a click
  that explains nothing is noise, and post-processing can give each one a sound.
- `expected_outcomes`: a `visible_text` that only the scene's end state shows.

While recording, a reveal's click result says `Page navigated to … within the same
document`. The overlay survives that, so re-injecting is harmless but not needed. Resolve a
side-panel target from a snapshot taken after the click that filled the panel: the panel's
elements are new each time.
