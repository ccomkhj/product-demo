# 0022: The character's head is fitted to a photo

Status: superseded by ADR-0028 (2026-12-30), accepted 2026-12-25. Extends ADR-0021, whose sculpted head stays for looks without a photo.
Extended by ADR-0023: the anime portrait is offered first, and this head to those who prefer it.

## Context

ADR-0021 builds the character from about forty values that Claude reads from photos. The result was a friendly cartoon that hardly
resembled the person: a face is recognised by proportions of a millimetre, and nobody reads those off a photo by eye.

## Decision

**A face model is bent until it matches one front photo.** `scripts/face_fit.py` uses USC ICT-FaceKit (MIT), which knows how faces
differ and how they move, and MediaPipe's face detector (Apache-2.0). It draws the head, looks at the drawing with the
same detector as at the photo, and corrects, five times. `assets/head.js` draws the result with real eyeballs, teeth and single hairs.

| | Fitted face model | More fields for the cartoon | Photo as the skin | A generated 3D mesh |
|---|---|---|---|---|
| Resembles the user | Yes | Hardly | Yes, from the front only | Yes |
| Can talk and blink | Yes, the model's own moves | Yes | Yes | Not without work by hand |
| Photo stays private | Yes | Yes | No: it is inside every shared page | Leaves the computer |

**No pixel of the photo is kept.** The skin gets a coarse grid of 32 by 32 tones with the photo's light divided out, the rest is painted.
This keeps ADR-0021's promise that a shared page shares the character, not a photo.

**The fitter is a separate script with its own environment**, as Kokoro is (ADR-0005), so the plugin itself still needs no packages.

## Consequences

- The plugin grows by 4.8 MB: `head-mesh.json` goes into a page, `face-model.npz` is only read by the fitter. `tools/build-face-model.py`
  makes both from the original.
- `head.json` lies beside the settings and has a version. When what it holds changes, users fit again.
- Beards, glasses, hair length and curls are not measured. Claude adds them to the look by eye.
- One front photo doesn't show the profile. Nose and chin from the side are the model's best guess, and the
  collar gapes at the nape. A page never turns the character that far.
- A page grows by 1.4 MB.
- A page with a fitted head carries a recognisable face. The guide tells users so before they choose.
