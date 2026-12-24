# 3D stage page

A stage page whose figure is a 3D scene (ADR-0016). Every rule in `stage-page.md` still holds;
this adds how to build the figure. Start from `${CLAUDE_PLUGIN_ROOT}/assets/stage-page-3d.html`.

## When 3D earns its place

Use it when the subject has depth, order or position: layers on top of each other, parts that
come apart, a route through a place, a before standing next to an after. The viewer should learn
something from the camera moving.

Keep the flat page (`assets/stage-page.html`) for numbers to compare, text to read, a diff or a
flow of boxes. Perspective makes bars harder to compare, and tilted text harder to read.

## Files

| Path | What |
|------|------|
| `demos/<slug>/page/src/index.html` | The source you write, from the skeleton |
| `demos/<slug>/page/src/*` | Its pictures. Shared code (`three.min.js`, `stage-3d.js`, `stage-3d.css`) is found in the plugin; don't copy it. |
| `demos/<slug>/page/index.html` | The folded page: what is checked, recorded and shared. Never edit it. |

Fold after every change. Chrome refuses 3D pictures from a neighbouring file, so the source page
does not work on its own:

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/stage_page.py demos/<slug>
```

## Writing the scene

The header of `assets/stage-3d.js` is the reference for `stage3d({...})`. The page gives it:

- **parts**: each built once around its own origin. `kit` has `picture`, `board`, `pane`, `blocks`,
  `sign` and `group`, and `kit.THREE` for the rest. three.js is a subset; `tools/bundle-three.sh`
  lists what is in it.
- **pin**: the button on a part. It is what the recording clicks and what a snapshot names, so
  name it as the narration does. Its dot is the target and its name sits beside it.
- **states**: for each hash, where the camera is (`eye`, `look`), where parts stand (`place`), which
  ones it is about (`lit`) and which pins are on show, each with the state it leads to. A pin
  with its own `text` ("Take it apart") is a step; one with the part's name can be asked about
  in a tour.

What works on screen:

- Move the camera **and** the parts. A camera alone turns the scene into a slide change.
- What is in front of the subject goes (`fade: 0`); what is behind it stays as a hint.
- Real things on the parts: a screenshot, a waveform from the audio, bars from measured data.
  A 3D box with a word on it is still a label, not an exhibit.
- Text that must be read goes in the panel. A `sign` is a few words, facing the camera.
- Only the pins this state needs. Pins on parts that stand behind each other collide.
- Stand things on the `floor`: the shadow is what makes them objects.

## Checking it

The stage check also catches what 3D gets wrong: a scene that never stops drawing (`settles`) and a
pin behind the panel, another pin or the window's edge (`reachable`). Look at each state yourself
at the recording size and at 390×844; a tour is often opened on a phone.
