# Choose who presents 3D reports

A 3D page is presented by a character (ADR-0021): a ready-made one, or a cartoon person built from a **look**, a short JSON file
with colours, clothes and a hairstyle. `character.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/character.py`.

| | Ready-made, offer this | Cartoon ([below](#a-cartoon)) |
|---|---|---|
| Looks | An animated character in full 3D: an animal, a robot, a creature or a thing (ADR-0027). It resembles nobody | A friendly figure, hardly like the person |
| Needs | Nothing | Any photos, or none |
| Takes | A minute | Two to five rounds of describing and comparing |
| Adds to a page | 3 to 13 MB | Nothing |

Someone who wants to be recognised gets the doodle, on 2D pages (`doodle.md`).

## A ready-made character

The user picks one of 30 by its number. `character.py choices` lists them and prints two files that show them all, talking and
pointing: `choices.mp4`, and `choices.jpg` for a closer look.

1. Open both files for the user (`open` on macOS, `xdg-open` on Linux).
2. Suggest three that suit what they present and for whom, each with a reason in a few words. A robot suits a technical topic, a friendly
   face nearly everything. The mouths of 4, 9, 12, 24, 28 and 29 hardly open or are small, so talking hardly shows. 30 has small print and a QR code on it.
3. Ask one AskUserQuestion, "Which character should present?", with your three as options and the best first. Any other number comes via Other.
4. `character.py pick 28` downloads that one and saves it. Then picture it with `character.py preview <the file it printed> --out character.png`
   and show that.

When none is right, `character.py pick mine.vrm` takes a file of their own, for instance from VRoid Studio. A page contains
that file, so its licence must allow sharing it; ask before you use one. The 30 are CC0.

A saved look stays saved: `character.py show > look.json` and `character.py save look.json` bring it back.

## A cartoon

Make one when the user prefers it or when a page has to stay small. Use only photos of the user, or of someone who agreed to it, and
tell them that you, Claude, look at the photos to describe the face.

Write `look.json` with only what differs from the defaults (`character.py fields` lists them), in the order in which people are
recognised: hair (shape, where it parts, how much forehead shows), face shape, brows, glasses and beard, skin and hair colour, then the rest.

```json
{"skin": "#d9a47f", "hair": {"top": "swept", "part": 0.3}, "glasses": {"shape": "round"}}
```

Read every photo. When they differ (another haircut, glasses on and off), ask which one is right. Read colours where the light is
even: shadows and coloured lamps are not the person's colours. When you can't tell, take a middle tone and judge it in the preview.
Photos from the side settle what a front photo can't: nose and chin in profile, hair above the ear and at the nape. Exaggerate a
little what is typical; an average face resembles nobody. Then compare, change what a friend would
notice first, and save:

```
character.py preview look.json --photo front.jpg --photo side.jpg@90
character.py save look.json
```

`@90` is how far the head is turned in that photo, positive when its nose points to the right.
