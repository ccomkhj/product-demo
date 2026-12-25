# Post recipe

`demos/<slug>/post.json`, read by `${CLAUDE_PLUGIN_ROOT}/scripts/postprocess.py`. One
optional key per operation; an absent key means the operation is off. Unknown keys and
out-of-range values fail before any encoding. Whatever order the keys are written in, the
operations run in this fixed order: trim and cuts, speed, camera clips, redact, callouts, zoom, camera
bubble, watermark / progress bar, cards, subtitle tracks and chapters, click sounds and music,
exports.

```json
{
  "trim": {"start": 1.2, "end": {"scene": "outro", "offset_s": 3}, "cuts": [{"from": 14.0, "to": 17.5}]},
  "speed": 1.25,
  "exports": {"contact_sheet": {"columns": 4, "interval_s": 2}}
}
```

## Times

Every time is in the **source** video (`<slug>.mp4`), never the output, either:

- seconds, e.g. `14.0`, or
- a scene anchor: `{"scene": "<id>", "at": "<at phrase>", "offset_s": <s>}`. `at` (one of
  the scene's `at` actions) and `offset_s` (may be negative) are optional; without `at` it
  is the scene's start. Ids and phrases are in `<slug>.editmap.json`; anchors need it.

A time before 0, past the end of the source, or (for operations after trim) inside a cut
is an error; only a `camera` clip moves to the cut's edge instead. Colours are hex, `"#rrggbb"` or `"#rgb"`.

## `source`

File name of the composed video, next to the recipe. Default `<slug>.mp4`, the folder's
name being the slug. Its `.srt` and `.editmap.json` are read from next to it.

## `trim`

- `start`: cut everything before this time.
- `end`: cut everything after this time.
- `cuts`: list of `{"from": t, "to": t}` middle ranges to remove; overlapping ranges merge.

Times snap to whole frames (1/30 s). Each cut gets a short audio fade on both sides.
Subtitle cues inside a cut are dropped; cues across a cut boundary are clipped, with a
warning.

## `speed`

One factor for the whole video, `0.5` to `2`. Video is retimed by timestamps, audio by a
tempo change that keeps the pitch; subtitles are retimed with it.

## `camera`

A list of the user's own clips, each at one moment of the demo. The demo holds its picture while a
clip plays, then goes on. The studio (`scripts/studio.py`) records them and writes this key.

```json
{"camera": [{"file": "camera/3f2a9c01.mp4", "at": {"scene": "export", "offset_s": 2.4}, "from": 0.3, "to": 9.8, "corner": "bottom-left"}]}
```

- `file` (required): the recording, relative to the recipe. Its subtitles are read from next to it
  (`3f2a9c01.srt`, in seconds of the clip); without them the clip plays and the run warns. With
  `translations`, `3f2a9c01.<lang>.srt` is used in that track, else the spoken words, with a warning.
- `at` (required): a recipe time. Inside a cut the clip plays at the cut's edge, with a warning.
  Clips at the same moment play in the order of the list.
- `from`, `to`: the part of the clip to use, in seconds of the clip. Default: all of it.
- `corner`: as for `watermark`; default the presenter photo's corner, else `bottom-left`.
- `size`: the face's diameter as a share of the video's height, `0.1` to `0.6`, default `0.28`. In
  the corner of the presenter's photo it is ignored: the camera takes the photo's place.

The clip keeps its own speed whatever `speed` says. The held picture is the last frame before `at`
(at 0, the first frame), with everything that covers it: a redaction, callout or zoom that reaches
`at` stays until the clip ends. What starts at `at` starts after the clip. A narrator's subtitle
across `at` shows before and after the clip. The spoken words are added to `<slug>-post.srt` and,
when the narrator's subtitles are burned in, drawn into the picture in the same style, over the
narrator's, which is blurred out of the held picture. A recording without a picture is voice only.
Needs `rsvg-convert` for burned-in words.

## `redact`

A list of boxes to hide, each for a window: an email address, an API key, a customer name.

```json
{"redact": [{"box": [120, 80, 300, 40], "start": {"scene": "settings"}, "end": 14.0, "style": "solid"}]}
```

- `box` (required): `[x, y, w, h]`, whole pixels of the source video from the top-left,
  positive size, inside the frame.
- `start`, `end`: recipe times, both optional: without `start` it holds from the
  beginning, without `end` to the end. `end` must be after `start`.
- `style`: `blur` (default) or `solid`. `color`: a hex colour for `solid` only, default
  `#000000`.

It fails closed on the picture, never on the edit. Full strength for the whole window, no
fade, its edges snapped outward to whole frames (one frame more on each side at a speed
other than 1). The blur reads only the box, so nothing outside it changes, and leaves no
detail of 4 px; for large text `solid` is the certain choice, as a blur can leave big
letters guessable. A window partly inside a cut covers what is left of it; one entirely
inside a cut is dropped with a warning. It runs before every later step, so callouts, zoom
and every export are made from the hidden picture.

It hides pixels only: the narration audio, `<slug>-post.srt` and the subtitle tracks are
not changed. Burned-in subtitles are pixels, so a box over them hides them.

## `callouts`

A list of arrows and text labels, each shown in its own window and faded in and out
(0.25 s). Positions are pixels of the source video (`[x, y]`, from the top-left).

- `{"type": "arrow", "from": [x, y], "to": [x, y], "start": t, "end": t}`: the head is at `to`.
- `{"type": "text", "text": "Click Export", "position": [x, y], "start": t, "end": t}`:
  a dark box whose top-left corner is at `position`. Keep the text short (one line).
- `color`: optional, a hex colour (default `#ff3b30`): the arrow, or the box's border.

`start` and `end` are recipe times (scene anchors stay put across cuts and speed). A
window edge inside a cut is an error. Warns when a callout reaches into the burned-in
subtitle band (the bottom 20%) while a cue is showing (only when the subtitles are burned
in: the edit map's `subtitles_burned`, missing counts as burned), or covers the presenter
bubble (from `demo.json`'s `avatar`). Needs `rsvg-convert`.

## `zoom`

A list of windows that zoom into a rectangle of the page and back out.

```json
{"zoom": [{"box": [960, 120, 640, 360], "start": {"scene": "export", "at": "click Export"}, "end": 21.0}]}
```

- `box` (required): as for `redact`, and at least a quarter of the frame's width and of its
  height (at most 4x). The view is the smallest rectangle with the frame's shape that holds
  the box, centred on it and shifted to stay inside the frame. The output keeps the
  source's size.
- `start`, `end` (required): recipe times. The picture eases from the full frame into the
  view over 0.4 s from `start`, holds, and eases back to the full frame at `end`. The ease
  and the minimum window (1 s) are output seconds, so at speed 2 a window needs 2 s of
  source. Windows may touch but not overlap. A window edge inside a cut is an error.

What belongs to the page zooms with it: redactions and callouts (their positions stay
source pixels). What belongs to the video does not: the watermark and the progress bar keep
their place and size, and cards are untouched. Warns when a cue of burned-in subtitles
shows during a window (the zoom crops or enlarges it; re-compose with `--no-burn-subs`), or
when the view overlaps the presenter bubble.

## `watermark`

A logo image or a short text, in a corner for the whole video.

- `image`: a PNG next to the recipe, or `text`: a short string (one of the two).
- `corner`: `top-right` (default), `top-left`, `bottom-left`, `bottom-right`. The default
  keeps clear of the overlay's keycaps (bottom-right), its Back badge (top-left) and the
  presenter bubble (`bottom-left` by default; with the bubble at `top-right`, the default
  is `bottom-left`).
- `size`: the image's height or the text's font size, as a share of the video's height,
  `0.02` to `0.3`, default `0.06`.
- `opacity`: `0.1` to `1`, default `0.8`.

A `text` watermark needs `rsvg-convert`; an `image` one does not.

## `progress_bar`

A thin bar along an edge that fills from left to right over the demo. It covers only the
demo: overlays are drawn before the cards are added, so cards have no bar.

- `edge`: `bottom` (default) or `top`.
- `color`: a hex colour, default `#4da3ff`.
- `thickness`: pixels, `1` to `40`, default `6`.

## `cards`

A title card before the demo and/or a closing card after it, each a still with silence
(music, if any, plays under it). Each card fades in and out, and the demo fades where it
meets a card. `"cards": {"title": {}, "closing": {}}` is enough: text defaults come from
`demo.json` in the demo folder. Needs `rsvg-convert`.

- `title`: `title` (default: the demo's title, else the slug), `subtitle`, `logo` (image
  file in the demo folder, drawn above the title).
- `closing`: `text` (call to action, no default), `url` (default: the last scene's `url`).
- Both: `seconds` 1 to 10 (default 3), `background` (default `"#111111"`), `color` (text,
  default `"#ffffff"`), hex colours.

The title card's length shifts everything after it: subtitles, and every recipe time
(still given in source seconds) lands that much later in the output. The progress bar
covers only the demo, not the cards.

## `translations`

List of language codes, e.g. `["ko", "de"]`: two-letter ISO 639-1 codes or three-letter
ISO 639-2/T (`"kor"`). For each, `<slug>.<lang>.srt` must exist next to the source before
the run (the agent writes it, see the skill): the same cues as `<slug>.srt`, same count and
same timings, only the text translated. A missing file or a changed cue count or timing
fails before any encoding.

Each translation is retimed like the original (trim, cuts, speed, cards) and written as
`<slug>-post.<lang>.srt`. The mp4 gets selectable text tracks: the original (language
`und`) then each translation, tagged with its ISO 639-2 code. Without `translations` the
mp4 has no text track, only `<slug>-post.srt`.

Warns when the source has burned-in subtitles (the edit map's `subtitles_burned`; an edit
map without it counts as burned in): viewers would see two subtitles at once. Re-compose
with `--no-burn-subs` for clean tracks.

## `chapters`

`true`: one chapter per scene, named after its title (`<slug>.editmap.json`; without it
the run fails with "re-run compose"). A scene cut entirely gets none. With a title card the
first chapter is "Intro" (the card) and the first scene starts after it; the closing card
belongs to the last chapter. Written as mp4 chapter metadata and as
`<slug>-post-chapters.txt`, the `m:ss Title` list to paste into a YouTube description.

Warns when YouTube would ignore them: the first not at 0:00, fewer than 3, or one shorter
than 10 s.

Subtitle tracks and chapters are muxed into the finished video (stream copy, no
re-encode), after click sounds and music, so no audio step drops them.

## `click_sounds`

A short click one cursor glide (600 ms; none in a film) after the start of each click, double-click,
field click (`type`) and `upload` tap whose start is in `<slug>.editmap.json`: each scene's first action and
every `at` action. Times go through the trim, cuts and speed. Needs the edit map.

- `level`: 0 to 1, default 0.5.
- `file`: a custom sound next to the recipe; default the bundled
  `${CLAUDE_PLUGIN_ROOT}/assets/click.wav`.

Clicks it cannot place get no sound and a warning each (`no click sound for scene '<id>'
action <n> ...`): a start inside a cut, or a start compose does not know. Giving that
action an `at` phrase and re-composing gives it a sound.

## `music`

Background music under the whole video, cards included: looped when shorter, faded out at
the end, ducked by sidechain compression while the narration speaks. Never download music:
ask the user for a file they have the rights to.

- `file` (required): an audio file next to the recipe; a URL is rejected.
- `level`: 0 to 1, default 0.2.
- `duck`: compression ratio under the narration, 1 (no ducking) to 20, default 8.
- `fade_out_s`: fade at the end, default 2.

## `exports`

Extra files made from the finished `<slug>-post.mp4`, each named `<slug>-post…`.

### `size_cap_mb`

`<slug>-post-<cap>mb.mp4`, e.g. `"size_cap_mb": 10` for Slack or email: a two-pass encode
at the bitrate that fits the cap (95% of it, audio 64 kb/s). The resolution stays unless
the bitrate would drop below a readable floor (0.015 bits per pixel per frame); then it
steps down through 1080, 720, 540 and 360 px high. Below the floor at 360 px the run fails
with the smallest reachable size: cut the video shorter or raise the cap. It keeps every
subtitle track and the chapters.

### `gif`

`<slug>-post-gif.gif`, looping, with a palette generated from the clip so UI colours do
not band.

- `from`, `to`: the source range (times as above), default the whole video. Cut parts
  are left out.
- `width`: 16 to 1920 px, default 640. `fps`: 1 to 30, default 10.

Over 10 MB warns: shorten the range or lower the width or fps.

### `poster`

`<slug>-post-poster.png`, one full-size frame.

- `time`: the frame's time, default the middle of the first scene that is left after the
  trim and any title card.

### `contact_sheet`

`<slug>-post-contact.png`: a grid of frames, each labelled with its time in the output.
Needs `rsvg-convert`.

- `columns`: 1 to 8, default 4.
- `interval_s`: seconds between frames, default the length / 12 (12 frames). At most 60
  frames.
