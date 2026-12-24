---
name: report-2d
description: Report walkthrough video with a flat (2D) figure; the 2D module of /product-demo:report.
argument-hint: "<report file or what to explain> [for <audience>]"
disable-model-invocation: true
---

# 2D stage page

Step 2 of `${CLAUDE_PLUGIN_ROOT}/skills/report/SKILL.md`, for a flat figure. **Started directly by the
user?** The figure is chosen: follow that skill from its step 1 and come back here at step 2.

The page is HTML and CSS. Copy `${CLAUDE_PLUGIN_ROOT}/assets/stage-2d.html` to
`demos/<slug>/page/src/index.html`, replace the figure and the panels, and fold it ("Files" in
`stage-page.md`). There is no script to write: the attributes at the top of
`${CLAUDE_PLUGIN_ROOT}/assets/stage.js` do the states, and `[data-state="step=2"]` in CSS does the rest.

## Pick the layout from the exhibit

| Exhibit | Layout |
|---|---|
| A flow, a set of parts | The skeleton: words left, figure right |
| Something as long as time or as wide as code: a timeline, a waveform, a diff | `<body class="wide">`: words above, figure across the window |
| Both of these | `wide` for the whole page; a layout that changes between states loses the viewer |
| A different real thing per scene (a PR, a list of findings) | `<body class="indexed">`: the subjects stay in view at the left; one block per scene, shown with `data-in` |

## What makes a flat figure work

- **Draw data, not boxes.** An inline SVG whose `viewBox` is in the data's own units (seconds, rows)
  is exact without arithmetic: a bar from 51.0 to 51.6 is `x="51.0" width="0.6"`. Compute the shapes
  from the real files with a short script and paste them in; never estimate one. Put the text in HTML
  over it: a stretched `viewBox` stretches letters.
- **One scale for everything that is compared.** Two lengths on two scales are a lie the viewer can't see.
- **Move the thing, don't swap it.** A state changes a part's place, size or cut, and a transition of
  0.5 to 0.9 s shows what became of it: the raw strip closes its gaps and *is* the finished one. A part
  that vanishes while a similar one appears has to be explained in words.
- **Move with `transform`, `opacity` and `clip-path`** where you can; they stay smooth in a recording.
  With `container-type: size` on the figure, distances in `cqw` and `cqh` fit every window.
- **Numbers sit on what they measure**, at 1.3rem or larger; the one the claim is about at 2rem or more.
- **Colour names a part**, the same one in the figure, its label and the panel. Only the five part
  colours in `assets/stage.css`. What the scene is not about is dimmed with `data-on`, never recoloured.
  `.dim` is see-through: parts that overlap need an opaque backing of their own.
- **The reveal is the part itself** (a `<button>`, or a `<g role="button" tabindex="0">` with something
  solid at its centre). A row of "Next" buttons is a slide deck.
  A part that leads somewhere else later is two buttons in one place, each shown with `data-in`.
