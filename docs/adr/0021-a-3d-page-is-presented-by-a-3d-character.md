# 0021: A 3D page is presented by a 3D character, and filmed instead of recorded

Status: accepted (2026-12-24). Extends ADR-0016 and ADR-0017. On 3D pages it replaces the bubble of ADR-0006.

## Context

A prototype (#64) showed a character that talks and points at the parts of a 3D figure. Whether it makes an
explanation clearer is an open question: the viewer check (#65) has no answers yet.

## Decision

**Every 3D page has the character, for branding.** A person with the user's looks makes the videos recognisable.
Clarity is not claimed. If #65 finds that the character distracts, this decision is up for review. 2D stays as it
is. The user can switch the character off in setup, or leave it out of one page.

**It is built from a look, not loaded as a model.** `assets/character.js` sculpts the person from about forty values
(`scripts/character.py`).

| | Built from a look | A VRM model, as in the prototype |
|---|---|---|
| Resembles the user | Yes, read from one or more photos | Only after work in a 3D editor |
| Adds to a page | 0.05 MB | 18 MB for the model we tried |
| Licence to check | None | One per model |

**It is no part of the figure.** It has its own canvas and only hears what a tour announces, so a tour and a video share
it. Folding `stage-3d.js` brings it along, so no page can forget it.

**Such a page is filmed.** `compose.py` draws every frame for its own moment, on a clock we control, from the page, the
spec and the finished narration.

| | Filmed | Recorded |
|---|---|---|
| Lips on the voice | On the frame | Not possible: the take has no sound and is cut afterwards |
| Actions on their word | Within half a frame | Late when the one before runs long |
| Needs | Chrome and Node | The recording browser and an agent |

## Consequences

- A look lives in the user's settings. A folded page contains it, so sharing a page shares the character, not a photo.
- The scene steps back to make room, so a page keeps its place beside the words with the character or without.
- In an upright video it stands small in the subtitle band. In a tour on an upright phone it is hidden, because the
  listening bar needs that band.
- A filmed page shows no cursor and no ripple. The arm and the lit name show what is meant.
