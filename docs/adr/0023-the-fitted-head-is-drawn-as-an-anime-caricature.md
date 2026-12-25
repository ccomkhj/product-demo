# 0023: The fitted head is drawn as an anime caricature

Status: accepted (2026-12-25). Extends ADR-0022, whose realistic head stays as `"style": "real"`.

## Context

The realistic head of ADR-0022 has the user's proportions, but close to a photo every small error looks wrong. The user asked for
less realism: something cute, in anime style, that still has what is typical of them.

## Decision

**The same measurement, another drawing.** `scripts/face_fit.py` now also writes `traits`, how far each feature is from the average
face's, and `outline`, the head's own shape a little overdone. `assets/head-anime.js` draws a big head from them and pushes each
trait further: a wide-set pair of eyes gets wider, a broad jaw broader. Flat two-tone shading, ink lines, painted eyes and mouth, solid
locks of hair.

**It is the default for a fitted head.** `style` in the look changes it without measuring again.

| | Caricature from measurements | Realistic head only | A picture model redraws the photo |
|---|---|---|---|
| Typical features | Pushed, by how unusual they are | As they are | By chance |
| Can talk, blink and turn | Yes | Yes | No |
| Photo stays private | Yes | Yes | Leaves the computer |
| Adds to a page | 30 kB | 1.4 MB | An image for every pose |

**`fit` takes several photos.** A smile or a lens bends the traits of one photo, so the middle value of all is used.

## Consequences

- The version in `head.json` is 2. A head from before is refused with the advice to run `fit` again.
- The drawing uses thirteen traits. Moles, scars and dimples are not among them.
- The profile is drawn like everyone's: front photos say little about it.
- The hair is one of five kinds with the photo's fringe and parting, not a copy of the haircut.
