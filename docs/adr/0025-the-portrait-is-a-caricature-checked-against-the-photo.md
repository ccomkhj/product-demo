# 0025: The portrait is a caricature, checked against the photo

Status: superseded by ADR-0028 (2026-12-30), accepted 2026-12-25. Replaces how ADR-0023 bends the photo; the rest of it stays.

## Context

The portraits of ADR-0023 were cute, but the first user did not feel they were them: their squared jaw and their cheekbones were gone.
Three causes, none of them a limit of the image model:

- We bent the photo to childlike proportions. A lean face became 9% shorter for its width, so it looked chubby.
- The model rounded the jaw off, and nothing looked at the drawing again.
- We asked for pastel shading and blush, which leave a drawing no way to show a cheekbone.

## Decision

**What is unusual is measured with the size taken out, and only that is exaggerated** (`scripts/likeness.py`). An average face is
brought to the person's width and length first, so a lean face stays lean. The line of the jaw from ear to ear is measured on its own:
the first user's jaw corners lie about 10 px outside an average jaw in a picture 600 px wide, and the face model smooths that away.

**The drawing is checked and corrected.** The jaw's line and the eyes, brows, nose and mouth are found in the drawing, and it is
bent until they are where the exaggerated photo has them. ADR-0022 fits its head by the same look in the mirror.

**The cut keeps the jaw's line.** Cutting the head off its neck took the line between them along, so the character had no contour where
the likeness needs it most. `portrait.py` draws it again.

**Shadow draws the bones.** The prompt asks for one tone of shadow under the cheekbones, along the jaw and beside the nose. Asked for
lines, the model drew wrinkles.

**Funnier and more angular are settings, not words** (`--funny`, `--angular`, both 0 to 1 and off by default). Asked for a funny
drawing, the model hardly changed the face, so `--funny` bends the photo first: a bigger grin, bigger eyes and ears, a smaller nose.
Then the drawing is corrected less. `--angular` bends the finished drawing's jaw to straight sides and a flat chin, because making the
jaw wider only made it larger. A flat chin looks longer than a round one, so it ends a little higher.

| | Exaggerate, then correct | Only a better prompt | Only a stronger bend | Train the model on the user |
|---|---|---|---|---|
| Jaw | The user's | Still tapers | Rounded off again | Probably the user's |
| Needs | Seconds more | Nothing | Nothing | Many photos, a graphics card, an hour |

## Consequences

- The portraits look more adult and less like a mascot. Whoever wants it cuter says so in `--traits`.
- `MORE_JAW` and `MORE_FEATURES` set how far the caricature goes. A drawn line shows a jaw much more strongly than a photo does, so the jaw gets less.
- A jaw under a beard or long hair can't be seen, so it stays as the model drew it.
- Portraits that were saved before stay as they are until the user draws again.
