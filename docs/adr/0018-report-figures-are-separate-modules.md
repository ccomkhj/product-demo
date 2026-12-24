# 0018: Each kind of report figure is its own module

Status: accepted (2026-12-24)

## Context

With 3D (ADR-0016) one skill described two ways to build a page. A flat report read 3D guidance to decide
against it, a 3D one read the whole engine as its reference, and the two skeletons had drifted: tours,
asked for on every report, only worked on the 3D one.

We built the same report twice, once per figure, with a fresh agent each time:

| | 2D | 3D |
|---|---|---|
| Tokens, tool calls | 167,000, 41 | 165,000, 41 |
| Blind readers who answered every factual question right | 3 of 3 | 3 of 3 |
| Files of the other figure opened | none | none |

## Decision

- **`report` is the entry.** It owns the report, storyboard, approval, checks and hand-over to `run`. It
  chooses the figure from what the claims are about, and asks when the subject has real depth but a flat
  drawing would prove the same. The blind readers are why it asks: there, neither figure is clearer.
- **`report-2d` and `report-3d` are modules.** Each holds only how to build its figure, and is read in step 2.
  They have `disable-model-invocation: true`, so they cost a session nothing until chosen, and a user can
  still start one directly to skip the choice.
- **What both share lives once**: rules in `references/stage-page.md`, behaviour in `assets/stage.js`, look
  in `assets/stage.css`. The tests run the tour on both skeletons, so they can't drift apart again.

## Consequences

The split saves little text by itself: a module is under 3 KB. What saves context is that each file is read
when its step needs it, the 3D interface is a 2 KB comment instead of a 20 KB file, and the folded pages
and `three.min.js` are never opened.

A third kind of figure is one more module, one row in the choice and one skeleton.
