# The 3D character's look

A 3D page is presented by a small stylised person (ADR-0021). It is built from a **look**: a short JSON file
with colours, shapes and a hairstyle. This is how to read a look from photos of the user, so the character
resembles them. `character.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/character.py`.

## 1. Photos

One photo from the front is enough. Each further angle settles what a front photo can't show:

| Photo | Settles |
|-------|---------|
| Front, relaxed or smiling | face, eyes, brows, mouth, hair on the forehead, top |
| Half turned | cheeks, jaw, how the hair falls at the side |
| From the side | nose and chin in profile, hair above the ear and at the nape |

Say this to the user before they choose:

- You, Claude, look at the photos to describe them. The plugin saves none of them, and only the look goes into a page.
- The result is a cartoon that resembles them, not a copy of their face.
- Only photos of the user, or of someone who agreed to it.

Read every photo. When they differ (another haircut, glasses on and off), ask which one is right.

## 2. First look

Print the fields, then write `look.json` in a temporary folder with only what differs from the defaults. `hair.top` is the
field `top` in the group `hair`:

```
character.py fields
```

```json
{"skin": "#d9a47f", "hair": {"top": "swept", "part": 0.3}, "glasses": {"shape": "round"}}
```

Take what people recognise first, in this order: hair (shape, where it parts, how much forehead shows), face shape,
brows, glasses and beard, skin and hair colour, then the rest. Read colours where the light is even: a photo's
shadows and coloured lamps are not the person's colours. When you can't tell, take a middle tone and judge it in the preview. `top` is what they wear in the photo.

## 3. Compare and correct

```
character.py preview look.json --photo front.jpg --photo half.jpg@35 --photo side.jpg@90
```

The number is how far the head is turned, positive when the nose points to the right of the photo; without one it is a front
photo. It writes `look.png` over the last one,
each photo beside the character at that angle, then the whole person. Look at it and ask of each pair: what would a
friend notice first? Change that, not everything, and preview again. Exaggerate a little what is typical; an average
face resembles nobody. Two to five rounds are normal. Stop when the next change would no longer be noticed.

Then show the user the picture (`open` on macOS, `xdg-open` on Linux) and ask one AskUserQuestion: Save it · Change something
(what, via Other). When they name something no field covers, say so instead of claiming it changed.

## 4. Save

```
character.py save look.json
```

It is saved with the user's other settings and used on every 3D page folded from then on. `character.py show > look.json`
gets it back for a change.
