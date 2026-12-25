---
name: report-3d
description: Report walkthrough video with a 3D figure; the 3D module of /product-demo:report.
argument-hint: "<report file or what to explain> [for <audience>]"
disable-model-invocation: true
---

# 3D stage page

Step 2 of `${CLAUDE_PLUGIN_ROOT}/skills/report/SKILL.md`, for a 3D figure (ADR-0016). **Started directly by
the user?** The figure is chosen: follow that skill from its step 1 and come back here at step 2.

Copy `${CLAUDE_PLUGIN_ROOT}/assets/stage-3d.html` to `demos/<slug>/page/src/index.html`, replace the parts,
states and panels, and fold it ("Files" in `stage-page.md`). Chrome refuses 3D pictures from a
neighbouring file, so the source page does not work on its own.

The comment at the top of `assets/stage-3d.js` is the whole interface. Print it; the 400 lines below it
are not needed:

```
sed '/\*\//q' ${CLAUDE_PLUGIN_ROOT}/assets/stage-3d.js
```

## Writing the scene

- **parts**: each built once around its own origin, with `kit`. About 16 read well; more leave each less time to move.
- **pin**: the button on a part. It is what the recording clicks and what a snapshot names, so
  name it as the narration does. Its dot is the target and its name sits beside it.
- **states**: for each hash, where the camera is (`eye`, `look`), where parts stand (`place`), which
  ones it is about (`lit`) and which pins are on show, each with the state it leads to. A pin
  given a `text` there ("Take it apart") is a step; one with the part's name can be asked about
  in a tour.

What works on screen:

- Move the camera **and** the parts. A camera alone turns the scene into a slide change.
- What is in front of the subject goes (`fade: 0`), the one exception to dimming instead of hiding; what is
  behind it stays as a hint.
- Real things on the parts: a screenshot, a waveform from the audio, bars from measured data.
  A 3D box with a word on it is still a label, not an exhibit.
- Lengths to compare stand side by side at the same distance and carry their number. Perspective
  shortens whatever is further away.
- Things that must line up, such as a word and the moment it is spoken, stand at the same depth.
- Text that must be read goes in the panel. A `sign` is a few words, and skews with the part it is on.
- The scene has the window right of the panel, down to the subtitle band. Look at each state for parts
  that reach under the words; the check only sees pins.
- Only the pins this state needs. Layers pulled apart straight towards the camera hide each other and
  their names: look from the side, or shift each one a little.
- Stand things on the `floor`: the shadow is what makes them objects.

## The character

Folding adds a 3D person at the right who presents the page: they talk, look at the viewer and point (ADR-0021).
`stage_page.py` prints `character on`, or nothing when the user switched it off; `--no-character` leaves it out of this page.
Nothing on the page has to be written for it. What it needs is in the spec:

- Every `click` and `point` has an `at`, and a `state` or `part`. The arm goes to the pin on show with that part or that state;
  its name lights up when the voice says it.
- When several pins lead to the same state, `target` decides: name the pin as it is written on the page ("the Voice pin").
- Point at what the voice names. Between two moves the character talks with its hands, so don't add moves to keep it busy.

The scene steps back to leave it room. When a figure then looks small, move the `eye` nearer and check again.
A page made before the character can fail `readable` or `presenter` once it is folded again, because its pins stand closer together:
spread the parts or turn the camera in the states the check names, or fold it with `--no-character`.

## Checking it

The stage check also catches what 3D gets wrong: a scene that never stops drawing (`settles`),
a pin behind the panel or another pin (`reachable`), one under the character (`presenter`) and pin names that collide, are
covered or leave the window (`readable`).
It does not notice a pin whose part is off camera: the pin stays at the edge, so look for one there.
