# Make the doodle that presents 2D reports

A 2D page is presented by a pen drawing of the user (ADR-0026). It is measured from one photo in a few seconds, needs no
image model, and can be dressed afterwards. `doodle.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/doodle.py`.

## 1. The photo

One photo from the front with one face in it, at least 120 pixels tall, with all the hair in the picture and even light. The saved
presenter photo counts; use it unless the user names a better one. Tell them before they choose:

- The photo is read on this computer and sent to no service by the plugin. You, Claude, see it when you compare in step 3.
- No pixel of it goes into a page, but a page does carry a drawing of a recognisable face, so they should share it only where they
  would share a photo.
- Only photos of the user, or of someone who agreed to it.

## 2. Measure

In a temporary folder:

```
doodle.py fit me.jpg --out doodle.json
```

The first run downloads the tools (about 650 MB on disk) and two detector models (20 MB). It writes `doodle.json` and, beside it,
`doodle-face.json` with the face as points and lines; keep them together and never edit the second one. It prints the beard and
the glasses it saw.

| It says | Do |
|---------|----|
| `no face found`, `more than one face found` | Crop the photo to the one person, with the hair and some room around it |
| `the face is too small` | Use a larger photo; enlarging this one adds nothing |
| `the head is turned by … degrees` | Another photo, from the front |
| A library such as `libGL.so.1` or `libEGL.so.1` is missing (Linux) | `sudo apt-get install -y libgl1 libglib2.0-0 libegl1 libgles2` |

## 3. Look and correct

A photo has the colours of the clothes but not their name, so look at it and set `top.kind`. Then compare:

```
doodle.py preview doodle.json --photo me.jpg
```

`doodle.json` holds everything that can be set, and `doodle.py fields` lists what each field takes:

```json
{
  "skin": "#f7e5d5",
  "hair": {"color": "#3c2b24"},
  "beard": {"style": "none"},
  "glasses": {"shape": "round", "color": "#25232b"},
  "top": {"kind": "polo", "color": "#373c4a", "inner": "#5b575c"},
  "face": "doodle-face.json"
}
```

Correct a beard or glasses that are wrong, and a skin or hair colour that is clearly off, in small steps: light brown skin tends to come out
too pale, and red hair too brown. A beard that is set by hand needs a `color`; take the hair's. Leave the drawing itself alone: it is a
caricature, and what is unusual about the face is a little stronger on purpose.

## 4. Let them choose

Show the preview (`open` on macOS, `xdg-open` on Linux) and ask one AskUserQuestion: That's me, keep it (Recommended) ·
Other glasses · Another beard · Other clothes. For the last three, draw every choice on one sheet and show it, then ask which:

```
doodle.py preview doodle.json --try glasses.shape --out glasses.png
doodle.py preview doodle.json --try beard.style --out beard.png
doodle.py preview doodle.json --try top.kind --out clothes.png
```

`own` is the frame from the photo, there only when the photo has glasses. A colour they name goes into the group's `color`. When they
say it isn't them, take another photo: another one measures better than any correction. Don't promise a portrait.

## 5. Save

```
doodle.py save doodle.json
```

It is kept with the user's other settings and switched on, and every 2D page folded from then on has it.
`doodle.py show > doodle.json` gets it back for a change, without the photo. An older page gets it when it is folded again.
