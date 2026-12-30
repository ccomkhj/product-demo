# Stage page

A stage page is a report rebuilt for recording: one screen, a few states, and every state
reached by a click on the thing it explains. A page written for reading records badly
(ADR-0014): nothing moves but the cursor, the text is small, and subtitles land on content.

This is the guide for every stage page, whatever its figure. How to build a flat or a 3D figure is in
that figure's own module, `skills/report-2d` or `skills/report-3d`; the report skill says which to open.
The shipped skeletons already follow every rule here, and `${CLAUDE_PLUGIN_ROOT}/assets/stage-check.js`
checks the rules marked ✓ (see "Checking the page"). Each rule exists because
of how the recorder works; when a rule and a design idea disagree, the rule wins.

## Storyboard first

Write the storyboard before any HTML: an ordered list of scenes, each with

- **claim**: the one sentence the viewer should keep;
- **exhibit**: the real thing on screen that proves the claim: a diff hunk, an output, a
  measured number, a quoted line, or a figure of how the parts connect. A box that restates the
  claim is a label, not an exhibit;
- **reveal**: the click that brings the exhibit up, on the subject itself;
- **state**: the URL hash the scene ends in.

Four to seven scenes, 250 spoken words at most (90 s). A report with more to say gets several stage
pages, one per section, not a longer one.

**To get shorter, drop a claim, never what speaks against one you keep**: a test it did not win, a case it does not
cover, a step still open. The last scene says these in a sentence or two, and what the viewer has to do. Three real
videos cut to half their length all lost them, and a cold reader can't tell you: it sees only what is left.

**The picture changes at least every 15 s**, about 40 spoken words; aim for 25. Moving the cursor doesn't
count. A scene that needs more words gets more reveals: a list appears item by item, each on a click where the
voice names it, instead of all at once with the cursor walking down it. `preflight.py` prints the longest
stretch from the word count, and from the audio once there is some.
 Every claim and number comes from the source report; carry over its
caveats ("not verified", "per issue") and never fill a gap with a plausible detail. A report ages: check what it
says about code against the code as it is now, and drop what you cannot confirm.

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
| ✓ `target-size` | A click target is at least 28 px on its short side at the recording size, with its label beside it. A larger one, such as a button with its name inside, is fine. | The ripple's core is 24 px and sits on the target's centre for 0.9 s. |
| ✓ `reachable` | The centre of every click target is inside the window with nothing on top of it. | The recording clicks the centre, so a covered target clicks whatever covers it. |
| ✓ `readable` | The name on a target is whole and clear of every other target and its name. | The narration says the name and the viewer looks for it. |
| ✓ `presenter` | No click target stands under the 3D character or the doodle. | It would point at something nobody can see. |
| ✓ `fits` | Text stays inside its card. | Cut or spilled text is the first thing a viewer sees. |
| ✓ `settles` | The page answers a click at once and all motion is over within 1.5 s. No endless animation: no spinners, pulses, marching lines or canvas that keeps drawing. | Compose drops still frames to remove the agent's pauses. A page that never stops moving keeps every pause, and the next action plays late. |
| ✓ `band` | Nothing sits in the bottom 20% of the window. | Burned-in subtitles and the presenter bubble cover it (the subtitle band). The 3D character and the doodle may stand there: subtitles keep clear of the body, though they can cover part of a pointing arm. |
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

**Pick the example that shows what is at stake**, not the simplest one: a rule about money figures, not one about tone,
or the change looks like polish.

**Voice and picture say the same thing at the same moment.** First-time viewers of three reports lost the thread
wherever they did not:

- One name per thing, the same in both: not "lost revenue" in the voice and "Past sales" on the lit box.
- A number the viewer has to follow is said aloud: "400 are on the way" before "half of them arrive".
- On screen is what the scene talks about, in the overview too. What comes later arrives when it is named.
- A picture of how things were says "Before".
- The first use of a name the viewer may not know (a tool, a system) says in a few words what it is.

## Checking the page

```
node ${CLAUDE_PLUGIN_ROOT}/scripts/check_page.mjs demos/<slug>
```

It opens the folded page in a headless Chrome of the recording's shape, checks every state, prints one line per
problem (the rule, the element, the states it was seen in; with a `demo.json`, also an expected text the scene's last
state does not show) and saves a picture of each state to
`demos/<slug>/states/`, together with the sheets it lists under `look`. Fix the page, fold it and run it again until it says `page ok`. A `settles` that a second
run does not repeat was a busy machine, not the page.

The check cannot see the unmarked rules or whether the page is any good. After it passes,
look at every sheet, and open a state's own picture where something is small:

- `sheet-1.png` …: the figure fills its space, the lit parts are the ones the claim is about, all text is legible
  on its background, and nothing overlaps.
- `moving.png`, 0.3 s after each change: things travel. Nothing jumps, or crosses words on its way.
- `phone.png`: a tour is often opened on a phone. It must be usable there, not perfect.

## From states to scenes

One scene per claim, in storyboard order:

- `url`: `file://<abs path>/demos/<slug>/page/index.html#step=0`, with the hash the scene **starts** from. The first scene starts at the
  overview; each later one starts where the previous scene ended, so nothing loads between
  scenes.
- First action: the `click` on the reveal, with an `at` phrase where the narration first
  names it. Name the target as the snapshot does ("the 2 who is this? arrow button").
- Then a `click` for each further reveal, and a `point` for what is already on screen. A click
  that explains nothing is noise, and post-processing can give each one a sound.
- `expected_outcomes`: a `visible_text` that only the scene's end state shows, from a panel's paragraph; the step
  buttons carry every heading in every state.

While recording, a reveal's click result says `Page navigated to … within the same
document`. The overlay survives that, so re-injecting is harmless but not needed.
