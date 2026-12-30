# Verifying a composed demo

Recipes for step 7 of `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`. Run them from the directory holding `demos/`.

## Compose output

`compose.py` prints one tab-separated line per scene, each followed by one line per `at`
action in it, then the totals:

```
<id>  <hold|speedup|pad>  <speed>x  video <s>s  audio <s>s  scene <s>s  [phone]  [from <FILE>]
at  <id>  <n>  <s>s  "<phrase>"  [late <s>s]
sync  flash at <s>s in the raw video
sync  flash at <s>s in <FILE>
total  <s>s  <video path>
subtitles  <n> cues  <.srt path>  <burned in (subtitles|overlay)|not burned in>
transcript  <transcript.md path>
character  filmed
```

- `video`: the scene's length after frozen frames are dropped and the holds before its
  `at` phrases are added.
- `scene`: its length in the final video, a whole number of frames at 30 fps. A padded
  scene is longer than its `audio`.
- `at`: the scene's `n`th action with an `at` phrase, and when it starts in the final video
  (the scene's offset plus its place after the holds and the scene's speed). The phrase
  sits where it falls inside its sentence, so this is often seconds after its cue starts.
  `late` means an earlier segment ran past the phrase and pushed the action back by that
  much, usually because its phrase follows a click's within about 1.7 s (the glide and the ripple).
  Under 0.5 s nobody notices; above that, move the phrase later.
- `from <FILE>`: the scene was cut from that re-take's recording. A scene without it comes
  from the full take, `raw.mp4`. After a re-take, check that exactly the scenes you
  recorded again carry it, with the file you just recorded.
- `sync`: one line per take a scene is cut from whose `rec_start` has a `sync_ms`; where
  compose found that take's flash. The full take's line says `the raw video`, a re-take's
  names its file.
- A scene's `offset` (where it starts in `<slug>.mp4`) is the sum of the earlier scenes'
  `scene` values.

## Length and frames

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/check_video.py demos/<slug>
```

It checks the video's length against the plan (`length ok`, or exit 1), then writes one sheet per
scene to `demos/<slug>/frames/<scene-id>.png` and prints which action each row shows. The four
columns are the action under way (0.3 s in), its click, the click's answer, and the last frame
before the next action.

Look at every sheet with Read. In each row:

- the page is the scene's page, and the subtitle is legible;
- column 1: the action has begun and is not already over: the cursor glides to or rests on the target, the
  scroll moves, the text appears. An action that is already over had its beat marked too late;
- column 2: a click shows its ripple. Keys show their keycap and Back its badge there or in column 1;
- column 4: nothing is stuck on screen, such as half a ripple or a pop-up that isn't the app's.

A phone scene's sheet looks different: the page sits inside the phone frame, centred on
the backdrop colour, clear of the subtitle band, and shows the app's phone layout (not its
desktop layout squeezed narrow). There is no arrow cursor anywhere. Taps show a grey
fingertip with the ripple, and a `point` shows a fingertip hovering on its target. An
arrow cursor, or the desktop layout, in a phone scene means the switch or the
`__demo.device('phone')` call after injection was missed.

**A page the 3D character or the doodle presents** is filmed, so its sheet differs. There is no cursor and no ripple. In each row:

- column 1: the arm is up and points towards the part the voice names, and that part is lit: a pin's name is filled with its colour, a flat part has a ring;
- the presenter covers no name, no lit part and no subtitle;
- column 4: the arm is down again, or already on its way to the next part.

Then look at one pause between two scenes: the mouth is shut while nothing is said.

## Frames: dense tile around one moment

A sheet can miss a short effect, and it has no row for a later action without an `at`. Before calling a
ripple missing, tile every frame of that second, cropped around the target (`x`, `y` in output-video pixels):

```
mkdir -p demos/<slug>/frames
ffmpeg -v error -y -ss <time> -t 1 -i demos/<slug>/<slug>.mp4 \
  -vf "crop=480:270:<x-240>:<y-135>,tile=6x5:padding=4:color=red" -frames:v 1 \
  demos/<slug>/frames/<scene-id>-dense.png
```

A link click with no ripple at all means the hold-the-navigation step of the click recipe
was skipped.

## Joins around a re-taken scene

Compose cuts straight from one take to another, with no blending, so a re-taken scene can
jump where it meets its neighbours. For each scene with a `from <FILE>` column, look at
both joins: the 0.5 s before its `offset` to 0.5 s after it, and the same around the next
scene's `offset`.

```
ffmpeg -v error -y -ss <offset - 0.5> -t 1 -i demos/<slug>/<slug>.mp4 \
  -vf "fps=8,scale=960:-1,tile=4x2:padding=12:color=red" -frames:v 1 \
  demos/<slug>/frames/<scene-id>-join.png
```

The page, its scroll position and the window size must carry across the cut as they do
between two scenes of one take. A jump means the re-take started from the wrong entry
state or ended on the wrong picture: re-take the scene again, or record a full take.

## Scene readiness and outcomes

Before delivering a new take, read `demos/<slug>/readiness.md`: all declared prerequisites
and expected outcomes must have passed for this take. After a re-take, each scene's must
have passed in the take it is cut from, and the re-take's entry and exit rows too. Deferred, ambiguous, timed-out, or
failed checks prevent delivery. No checks declared means “not declared,” not proof of an
outcome. Existing demos without these optional fields remain compatible with the original
visual checks. Do not deliver an old `<slug>.mp4` as the result of a failed retry.

Compare final measured duration with `target_duration_s` if present, and report the actual
duration. The pre-recording narration check is an editorial warning, not a guarantee about
final video length.
