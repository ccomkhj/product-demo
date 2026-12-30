# 0028: The character has no head made from a photo

Status: accepted (2026-12-30). Supersedes ADR-0022, ADR-0023 and ADR-0025.

## Context

The 3D character could get the user's face in two ways: a face model bent to a photo, or an anime portrait by an image model.
Neither satisfied the first user, who picked a ready-made character instead (ADR-0027). The doodle (ADR-0026) then gave them a
presenter who does look like them, on 2D pages.

## Decision

**Both ways are removed.** A 3D page is presented by a ready-made character or by the cartoon built from a look. Who wants to be
recognised uses the doodle.

| | Remove them | Keep them, frozen |
|---|---|---|
| To maintain | Nothing | Two fitters, two drawings, a face model, tests |
| The plugin | 4.8 MB smaller | As it is |
| Heads that users saved | No longer drawn | Work until something they need changes |

**A saved head is refused, not replaced.** A cartoon in its place would put a stranger into someone's report. The error says how to
choose another character. The file stays where it is, and a ready-made character goes on as before.

**What the doodle used of the fitter is `scripts/face_detector.py`.** It finds a face in a photo and draws nothing.

## Consequences

- No 3D character resembles its user. If that is missed, the last commit with both is the parent of the one that adds this file.
- A page never needs an image model, and nothing here needs one.
