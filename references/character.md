# Make the 3D character look like someone

A 3D page is presented by a person (ADR-0021). What they look like is a **look**: a short JSON file with colours,
clothes and a hairstyle, and, when it is made from a photo, a **fitted head** (ADR-0022). This is how to get from the
user's photos to a character their colleagues recognise. `character.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/character.py`.

| | Anime (the default, steps 1 to 4) | Realistic (the same steps, `"style": "real"`) | Cartoon ([below](#without-a-fitted-head)) |
|---|---|---|---|
| Looks | A cute caricature: big head and eyes, ink lines, what is typical of the person pushed further | The person's own proportions, real eyes and teeth, single hairs | A friendly drawing |
| Needs | One to four photos from the front, `uv`, Node, Chrome | The same | Any photos, or none |
| Takes | About a minute, longer the first time | The same | Two to five rounds of describing and comparing |
| Adds to a page | 30 kB | 1.4 MB | Nothing |

Anime and realistic share one fit, so changing `style` in `look.json` and previewing again is enough to try the other.

## 1. The photos

Ask for one good photo, and two or three more if they have them: a smile narrows the eyes and a selfie widens the nose, and
several photos even that out. What makes a good one, most important first:

- **From the front**, with both cheeks about equally visible. A head turned by more than 20 degrees is refused.
- **One face**, large enough: under 120 pixels tall it is refused. A cropped profile picture is usually fine.
- **Even light.** Daylight from a window is best. Coloured lamps are mostly taken out, hard shadows are not.
- **Forehead, brows and jaw uncovered**: no cap, no hand, no thick beard if there is another photo. Take glasses off
  when possible, they are added again in step 3.
- A smile is fine. It is measured as an expression, and the character smiles the same way.

Say this to the user before they choose:

- The photos are measured on this computer and sent to no service by the plugin. You, Claude, see it when you compare in step 3.
- The plugin saves shapes and colours, not the photo. No pixel of it goes into a page, but a page does carry a
  recognisable face. They should share it only where they would share a photo.
- Only photos of the user, or of someone who agreed to it.

## 2. Fit

In a temporary folder:

```
character.py fit front.jpg more.jpg another.jpg --out look.json
```

The best photo comes first: colours, hair and the realistic head are taken from it. The others only correct the features a
caricature pushes. When one of them is refused, leave it out or crop it.

The first run downloads the tools (they take about 700 MB on disk) and two detector models (20 MB). It then prints one line per photo and round:

```
front.jpg	round 0	points 2.6 px off	jaw 4.5 px off
front.jpg	round 5	points 1.3 px off	jaw 1.9 px off
```

It writes `look.json` and `head.json`; keep them together. `points` is how far 478 places of the face lie from the photo, in a
picture 600 pixels wide. **Under 2 is normal.** When
it ends higher, something probably covers the face: look closely in step 3. A low number alone proves nothing, so always compare.

| It says | Do |
|---------|----|
| `no face found`, `more than one face found` | Crop the photo to the one person, with the hair and some room around it. A person far away is not found either. |
| `the face is … px tall` | Use a larger photo; enlarging this one adds nothing |
| `the head is turned by … degrees` | Another photo, from the front |
| `too little of the face shows` | Another photo, without a mask or a hand |
| `libEGL.so.1` or `libGLESv2.so.2` is missing (Linux) | `sudo apt-get install -y libegl1 libgles2` |
| `drawing the head failed` | Usually Chrome or Node is missing; the end of the message says which |

## 3. Compare and correct

A front photo doesn't settle everything. Look at the photo and add to `look.json` what is missing; `character.py fields` lists
every field.

| Look at | Field |
|---------|-------|
| What they wear | `top.kind`, `top.color`, `top.sleeves` |
| Glasses | `glasses.shape`, `glasses.color` |
| Beard, stubble | `beard.style`, `beard.color`. The fit doesn't see one. |
| Hair that is long, curly or combed back | `hair.length` (0.3 chin, 1 chest), `hair.top` `curls` or `swept` |
| Hair too flat or too full | `hair.volume` for the top, `hair.sides` above the ears |
| Skin, lips or eyes too red or too dark | `skin`, `mouth.color`, `eyes.color`. Change them in small steps. |
| Brows too thin or too heavy | `brows.thick`, `brows.color` |
| Clothes so dark that no line shows (anime) | `top.color` one step lighter |

The other fields of face, eyes, nose, mouth and ears, and `body.neck`, only shape the cartoon: a fitted head has its own. Never edit
`head.json` by hand.

```json
{
  "head": "head.json",
  "skin": "#daa58d",
  "hair": {"color": "#5a4135", "top": "parted"},
  "top": {"kind": "shirt", "color": "#2a2a2f"}
}
```

Then compare:

```
character.py preview look.json --photo front.jpg --photo half.jpg@35 --photo side.jpg@90
```

The number is how far the head is turned, positive when the nose points to the right of the photo; without one it is a front
photo. Give `front.jpg@35` as well when there is no other photo, to see the character from an angle. It writes
`look.png` over the last one: each photo beside the character at that angle, then the whole person. Look at it and ask of each
pair: what would a friend notice first? It is nearly always hair, then clothes and glasses, then skin tone. Change that, not
everything, and preview again. One to three rounds are normal. Running `fit` again with a better photo keeps the
clothes, glasses and beard.

Then show the user the picture (`open` on macOS, `xdg-open` on Linux) and ask one AskUserQuestion: Save it · Change something
(what, via Other) · Try another photo · Realistic instead. When they name something no field covers, say so instead of claiming it
changed. When the caricature is not to
their taste, offer `"style": "real"`, and the other way round. Don't call it a likeness score or promise a copy: it is a drawn
character with their proportions.

## 4. Save

```
character.py save look.json
```

It is saved with the user's other settings, the head beside them, and used on every 3D page folded from then on.
`character.py show > look.json` gets it back for a change. An older page gets it when it is folded again.

## Without a fitted head

A look without `head` is a cartoon. Make one when the user prefers it, when there is no photo from the front, or when a page has to
stay small. Write `look.json` with only what differs from the defaults, in the order in which people are recognised: hair (shape,
where it parts, how much forehead shows), face shape, brows, glasses and beard, skin and hair colour, then the rest.

```json
{"skin": "#d9a47f", "hair": {"top": "swept", "part": 0.3}, "glasses": {"shape": "round"}}
```

Read every photo. When they differ (another haircut, glasses on and off), ask which one is right. Read colours where the light is
even: shadows and coloured lamps are not the person's colours. When you can't tell, take a middle tone and judge it in the preview.
Photos from the side settle what a front photo can't: nose and chin in profile, hair above the ear and at the nape. Exaggerate a
little what is typical; an average face resembles nobody. Then compare and save as in steps 3 and 4.

## What made the anime head look like the person

For whoever changes `assets/head-anime.js`. Ten rounds against four photos of one person showed what matters:

1. **Push what is unusual, measured.** `traits` in `head.json` says how far each feature is from the average face's; 1 is as far as
   two of three people get. A cute face without this could be anyone.
2. **Several photos.** Of one person's four photos, single ones put the nose anywhere from narrow to wide. The middle value was right.
3. **The outline first, then hair, eyes, brows.** Jaw corners and ears that stand out did more than any detail inside the face.
4. **Keep the shape of the eyes when they grow.** Larger irises are cute; rounder lids make another person.
5. **Few solid locks with pointed ends**, each on the skull, and a fringe that ends where the photo's does.
6. **Two tones and one ink line.** Light that comes nearly from the viewer keeps the shadow off the features.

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
