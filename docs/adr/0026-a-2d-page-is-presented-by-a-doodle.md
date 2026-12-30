# 0026: A 2D page is presented by a doodle of the user

Status: accepted (2026-12-30). Extends ADR-0021 to 2D pages, where it replaces the bubble of ADR-0006.

## Context

ADR-0021 left 2D pages with a round photo that glows. About twenty ways to give them a moving presenter were tried on one
photo: sprites, cut-out puppets, image models, 3D heads drawn flat. A pen drawing was the one its owner wanted to be, once it
looked like them.

## Decision

**It is measured, not generated.** `scripts/doodle_fit.py` finds the face, hair, ears, beard and glasses in one photo and writes them as
points and lines; `assets/doodle.js` draws those. What is unusual about the face goes a third further than it does.

| | Measured | An image model (ADR-0023) |
|---|---|---|
| Takes | Seconds | Minutes, and a 5 GB download |
| Runs on | Any computer | 16 GB of memory |
| Adds to a page | 0.06 MB | 0.06 MB |
| Glasses, beard, clothes | Changed in a file | Drawn again |

**It is a second presenter behind the same words.** It hears what the 3D character hears (`assets/presenter.js`), so tours, films and specs
needed nothing new. Nobody times a gesture: it points at the part the voice names, changes its hands when a phrase begins, and
opens its mouth as far as the voice is loud.

**There is none until the user makes one.** The 3D character starts as a neutral person; an average doodle would be a stranger
in every report. Without a doodle a 2D page is recorded with the photo bubble, as before.

**It is drawn 15 times a second**, on a grid of the page's clock, and which gesture comes follows from the moment alone. So browsers
that film parts of one video agree on every frame.

## Consequences

- A 2D page with a doodle is filmed, so its spec needs `state` and `part`, and actions such as scrolling or typing are refused.
- The figure is narrower by the doodle's place, 17 % of the window. `--no-character` gives it back.
- The lips follow loudness, not sounds, as the 3D character's do.
- A photo's colours are only roughly the person's, and the kind of clothes is not recognised; setup asks.
