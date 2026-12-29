# Make the 3D character look like someone

A 3D page is presented by a person (ADR-0021). What they look like is a **look**: a short JSON file with colours,
clothes and a hairstyle, and, when it is made from a photo, a **head** beside it. A character can also come ready-made. This is how to pick one, and how to
get from the user's photos to a character their colleagues recognise. `character.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/character.py`.

| | Ready-made ([below](#a-ready-made-character)), offer this | Anime portrait | Realistic ([below](#a-realistic-head)) | Cartoon ([below](#without-a-head)) |
|---|---|---|---|---|
| Looks | An animated character in full 3D: an animal, a robot, a creature or a thing (ADR-0026). It resembles nobody | A cute, friendly drawing of the person, by an image model on this computer (ADR-0023). Flat when it turns | The person's proportions, real eyes and teeth, single hairs (ADR-0022) | A friendly figure, hardly like the person |
| Needs | Nothing | One or two photos, `uv`, 5 GB of disk. Memory: 16 GB, of which 11 GB free where there is no Apple chip | One photo, `uv`, Node, Chrome | Any photos, or none |
| Takes | A minute | A few minutes on Apple silicon, about 15 on a computer with four slow cores, and the download the first time | About a minute | Two to five rounds of describing and comparing |
| Adds to a page | 3 to 13 MB | 60 kB | 1.4 MB | Nothing |

## 1. The photos

Ask for one good photo, and a second one if they have it: another photo gives another drawing to choose from. What makes a
good one, most important first:

- **From the front**, with both cheeks about equally visible, and all the hair in the picture. A head turned by more than 20 degrees
  is refused.
- **One face**, large enough: under 120 pixels tall it is refused. A cropped profile picture is usually fine.
- **Dressed and combed as they want to look**: glasses, beard, hairstyle and clothes are drawn as they are in the photo.
- **Even light**, or the skin comes out in the colour of the lamp.

Say this to the user before they choose:

- The photos are read on this computer and sent to no service by the plugin. The model is downloaded; the photos are not uploaded.
  You, Claude, see them when you describe the face in step 2.
- The plugin saves the drawing, not the photo. No pixel of the photo goes into a page, but a page does carry a drawing of a
  recognisable face. They should share it only where they would share a photo.
- Only photos of the user, or of someone who agreed to it.
- The first time it downloads a 4 to 5 GB model. Ask before you start it.

## 2. Draw

Look at the photo and write down what a caricaturist would pick, in six to ten short phrases: the person and their age, face shape,
jaw and chin, cheekbones, eyes, brows, smile, ears, hair (colour, length, texture, where it parts, how it falls), skin tone, then
beard, glasses, freckles. Without the age the model adds years. Be plain and specific, "narrow almond-shaped eyes that smile", not
"beautiful eyes": general praise makes a general face. When the user says what is typical of them, use their words first. Then, in a temporary folder:

```
character.py draw front.jpg second.jpg --wears "black collared shirt" \
  --traits "a young man in his twenties; a lean, squared face with strong jaw corners and a broad flat chin; high prominent cheekbones; narrow almond-shaped eyes that smile; straight dark eyebrows; ears that stand out; warm light tan skin; short, tousled dark brown hair with choppy strands, parted off-centre"
```

It writes `portrait/portrait-1.png` to `portrait-4.png` and `portrait/choices.png`, the photo beside all four. Each is a mild
caricature: what is unusual about the face is measured and made stronger in the photo, and the drawing is bent back to it when the
model rounds it off (ADR-0025). Run it in the background and tell the user what they are waiting for.

Show them `choices.png` (`open` on macOS, `xdg-open` on Linux) and ask one AskUserQuestion: Which one is you? 1 · 2 · 3 · 4, and via
Other what is wrong with all of them. Let them choose; you can't see it as well as they do. When none is right:

| They say | Do |
|----------|----|
| It isn't me | Their own words for what is missing, first in `--traits`; then a photo with a more even light or a plainer pose |
| Nearly, but the hair, the eyes, … | That trait earlier and more exactly, and `--seed 20` for other drawings |
| Too young, too thin, too pale | Say the opposite as a trait: "a man of 50", "full cheeks", "dark brown skin" |
| Too serious, not cute enough | "a cute, cheerful young man", "soft round eyes"; the shape of the face stays |
| Funnier, more of a cartoon | `--funny 0.6`: a bigger grin, bigger eyes and ears, a smaller nose. 1 is the most |
| My jaw is more angular | `--angular 1`: straight sides, clear corners, a flat chin. 0.5 for half of it |
| Tidier hair | "short, smooth hair, neatly combed" in `--traits`, without "tousled" or "choppy" |
| The head is too large | Nothing here: `body.head` in step 3 |

Two rounds are normal. After three, offer the realistic head.

## 3. Make it talk

```
character.py animate portrait/portrait-2.png --out look.json
```

The model draws the same face with the neck and clothes in green, to cut the head off, then with shut eyes, a shut mouth, "ah" and
"oh". It prints how much else changed in each, tries again when that is too much, and writes `look.json` and `head.json`; keep them
together. Skin and clothes in `look.json` have the drawing's colours. Correct them there if they are wrong, and add what the body
wears:

```json
{
  "head": "head.json",
  "skin": "#fdd4ab",
  "top": {"kind": "shirt", "color": "#2a2a2f", "sleeves": "long"}
}
```

Those fields, `body.head` (its size, 0.9 for a smaller one) and `body.shoulders` are all that a look with a head takes from the list that `character.py fields` prints. Then look at it:

```
character.py preview look.json --photo front.jpg --photo front.jpg@20
```

`look.png` shows the photo beside the character, from the front and turned by 20 degrees, then the whole person. Check: no scrap of
paper round the hair, no missing ear, the neck in the colour of the face. The head is a relief, so it can't be seen from the side.

| It says | Do |
|---------|----|
| `the head can't be told from the body` | Another `--seed`, or another of the four drawings |
| `the model would not draw …` | The same |
| It is killed, or the computer slows down | Too little memory: close other programs, or offer the realistic head |

Any drawing of one face from the front on a plain background works here, also one that somebody else drew for the user.

## 4. Save

```
character.py save look.json
```

It is saved with the user's other settings, the head beside them, and used on every 3D page folded from then on.
`character.py show > look.json` gets it back for a change. An older page gets it when it is folded again.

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

## A realistic head

For users who prefer it, or whose computer can't run the image model. It is measured, not drawn:

```
character.py fit front.jpg --out look.json
```

The first run downloads the tools (about 700 MB on disk) and two detector models (20 MB). It prints one line per round, and
`points` is how far 478 places of the face lie from the photo, in a picture 600 pixels wide. **Under 2 is normal.** When it ends higher,
something probably covers the face.

| It says | Do |
|---------|----|
| `no face found`, `more than one face found` | Crop the photo to the one person, with the hair and some room around it. A person far away is not found either. |
| `the face is … px tall` | Use a larger photo; enlarging this one adds nothing |
| `the head is turned by … degrees` | Another photo, from the front |
| `too little of the face shows` | Another photo, without a mask or a hand |
| `libEGL.so.1` or `libGLESv2.so.2` is missing (Linux) | `sudo apt-get install -y libegl1 libgles2` |
| `drawing the head failed` | Usually Chrome or Node is missing; the end of the message says which |

A photo doesn't settle everything. Add what is missing to `look.json`; `character.py fields` lists every field: clothes in
`top`, `glasses`, `beard`, `hair.length`, `hair.top` for curls or hair combed back, `hair.volume` and `hair.sides`, and `skin` in small
steps. The other fields of face, eyes, nose, mouth and ears only shape the cartoon. Never edit `head.json` by hand.

Compare with `preview` as above; a photo from the side is `side.jpg@90`, positive when the nose points to the right of the photo. Ask of
each pair: what would a friend notice first? It is nearly always hair, then clothes and glasses, then skin tone. Change that, not
everything. Fitting a better photo keeps what you set by hand. Don't call it a likeness score or promise a copy.

## Without a head

A look without `head` is a cartoon. Make one when the user prefers it, when there is no photo from the front, or when a page has to
stay small. Write `look.json` with only what differs from the defaults, in the order in which people are recognised: hair (shape,
where it parts, how much forehead shows), face shape, brows, glasses and beard, skin and hair colour, then the rest.

```json
{"skin": "#d9a47f", "hair": {"top": "swept", "part": 0.3}, "glasses": {"shape": "round"}}
```

Read every photo. When they differ (another haircut, glasses on and off), ask which one is right. Read colours where the light is
even: shadows and coloured lamps are not the person's colours. When you can't tell, take a middle tone and judge it in the preview.
Photos from the side settle what a front photo can't: nose and chin in profile, hair above the ear and at the nape. Exaggerate a
little what is typical; an average face resembles nobody. Then compare with `preview` and save.

## What made the portrait look like the person

For whoever changes `scripts/likeness.py`, `scripts/portrait.py` or `assets/head-anime.js`. About 35 drawings of one person, and some of three invented people,
showed what matters:

1. **Give the model the proportions, not only words.** It keeps the proportions of the picture it gets, roughly. "Chibi" in the words
   or a shorter face in the photo gave a cute child who was somebody else.
2. **Exaggerate the shape, not the size.** Bring the average face to the person's width and length before you compare. Otherwise a face
   that is a little wide becomes a chubby one.
3. **Look at the drawing again.** The model rounds a jaw off whatever the words say. Find its line in the drawing and bend it back.
   Look for one unbroken line: ray by ray, a cheek's shadow passes for a jaw. And see that the cut at the neck leaves that line.
   The more of a cartoon it is, the less of that: a real jaw on a funny face is a block.
4. **Bones are shadows.** One tone of shadow gave cheekbones; lines gave wrinkles, and pastel with blush gave nothing.
5. **Name the traits in the prompt**, and the age. Without them the skin came out pale and the open smile closed.
6. **Take the room away first**, or it is drawn as well.
7. **Several seeds, and the person chooses.** Two seeds of one prompt can be two people.
8. **Change one thing at a time** in a drawing and tell it to keep the rest. It then moves hardly a line, so a patch fits without a seam.
9. **The mouth's patch keeps off the line round the jaw**, or that line is stretched with the lips.
10. **Let the model mark the neck and clothes in green.** Segmenters made for photos see nothing in a drawing.

## What made it look real

For whoever changes `assets/head.js` or `scripts/face_fit.py`. Thirty rounds against one photo showed what matters:

1. **Fit by looking in the mirror.** Draw the head, run the same detector on the drawing and the photo, correct, repeat. Matching
   the model's own landmarks once was 4.7 px off; this is 1.3.
2. **Hold back.** Without a strong pull to the average, the points match better and the person looks worse.
3. **Keep both sides of the face tied** in expression, or the brows and the smile go lopsided.
4. **Eyelids first.** They count the most; a millimetre there is another person.
5. **Divide the photo's light out of the skin**, or its shadows are painted on and then lit again.
6. **Hair needs strands and the measured outline.** Any solid shape looks like a helmet.
7. **It is dark behind the corners of a mouth.** Teeth that shine there look like fangs.
8. **Compare from the photo's own camera**, one picture beside the other and one over the other. From another angle or
   in another light you correct things that were right.
9. **Try other people**, light and dark skin, light eyes, long and no hair. Half of the last mistakes were invisible on the first face.
