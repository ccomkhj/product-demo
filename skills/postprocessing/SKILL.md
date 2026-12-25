---
name: postprocessing
description: Edit a finished product-demo video (add your camera and voice like Loom, speed, trims, redact or zoom a region, cards, watermark, music, subtitles, GIF and more) without touching the original.
argument-hint: "[demo slug] [what to change]"
---

# Post-processing

Turns `demos/<slug>/<slug>.mp4` (made by `/product-demo:run`) into `<slug>-post.mp4` and
`<slug>-post.srt`, driven by a **post recipe**, `demos/<slug>/post.json`. The originals
(`<slug>.mp4`, `<slug>.srt`, `transcript.md`, `<slug>.editmap.json`) are never modified, so
the user can always start over.

The plugin root is `${CLAUDE_PLUGIN_ROOT}`: scripts and references live there. In the
reference files, the plugin-root variable (`CLAUDE_PLUGIN_ROOT`) stands for this same
directory. Run the script through `uv` exactly as written below (it needs Python 3.11+ and
`ffmpeg`; `rsvg-convert` from librsvg for drawn text: cards, callouts, a text watermark and
the contact sheet).

## 1. Find the demo and its recipe

Find the demo folder from the request: `demos/<slug>/` under the current working directory,
holding `<slug>.mp4`. With no slug given, list the demos that have one: use the only one,
otherwise ask which (newest first). If `post.json` exists, read it and **edit it**: change
only what the user asked for and keep every other key, so a re-run reproduces the rest
exactly. Otherwise start from `{}`.

### No edit asked for, or "add my camera": open the studio

When the user names no edit, or wants to add themselves (camera, voice, an explanation in the
middle), open the studio. Ask nothing first. Run it in the background (`run_in_background`)
with `timeout: 7200000`, because it ends only when the user is done and a background command is
otherwise stopped after 10 minutes:

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/studio.py demos/<slug>
```

Say in one or two lines: "The studio is open in your browser. Play the demo, press Record where
you want to explain something, talk, press Stop, then Finish. Cuts, blur, zoom, music,
translations or a GIF: just tell me here." If no page opened, give them the `Studio: <url>` line.
Then wait for the script to end; don't poll it and don't edit `post.json` while it runs.

It writes the recipe and renders by itself, so skip steps 2 and 3. Its last line says how it ended:

- `studio  finished  <n> camera clips`: the lines above it are the run output of step 3. Go to
  step 4.
- `studio  not rendered  <n> camera clips`: the page was closed before Finish. The clips are saved
  in the recipe. With at least one, ask whether to make the video now (step 3) or leave it.
- No such line, because the time limit stopped it: run the same command again and tell the user to
  use the new page. Saved clips are still there; a recording in progress is not.

Each clip's words are in `demos/<slug>/camera/<id>.srt` (clip seconds). Read them after it ends
and fix a product name that was misheard, then re-run step 3; change nothing else in what the
user said. Never delete anything in `camera/`: a recording can't be made again.

### Asked what it can do: show the options

When the user asks what post-processing can do, show
this menu, with the demo's current recipe (if any) summarised above it in one line, then
let them answer in plain words ("2 and 5, closing card with our URL") and continue at step 2:

| Group | # | Edit | Say |
|---|---|---|---|
| You | 0 | Your camera and voice | "let me explain the export step myself" |
| Timing | 1 | Speed | "1.25x" |
| | 2 | Trim / cut | "cut the first 2 s" |
| Branding | 3 | Title card | "add a title card" |
| | 4 | Closing card | "end with our URL" |
| | 5 | Watermark | "logo.png top-right" |
| | 6 | Progress bar | "thin bar at the bottom" |
| Overlays | 7 | Callouts | "arrow at Export when I say export" |
| | 8 | Redact | "blur the email in the settings scene" |
| | 9 | Zoom | "zoom into the chart when I say revenue" |
| Sound | 10 | Music | "music.mp3 under the voice" |
| | 11 | Click sounds | |
| Subtitles | 12 | Translations | "Korean and German" |
| | 13 | Chapters | "for YouTube" |
| Exports | 14 | Under N MB | "under 10 MB for Slack" |
| | 15 | GIF | "of the export scene" |
| | 16 | Poster | |
| | 17 | Contact sheet | |

Show it as written, not as a question with fixed choices: one answer can pick several.

## 2. Write the recipe

Translate the request into recipe keys; the user never writes JSON. The keys, their fields
and limits are in `${CLAUDE_PLUGIN_ROOT}/references/post-recipe.md`. Times are always against
the original video (source seconds) or a scene anchor, never against the edited output, so
adding a cut or a speed never moves other times. Prefer scene anchors
(`{"scene": "<id>", "at": "<at phrase>", "offset_s": -0.5}`) when the user talks about a
scene or an action; the scene ids and `at` phrases are in `<slug>.editmap.json`. To find
source seconds for "the slow page load", make a contact sheet of the source (step 4).

### Translations: write the .srt files yourself

For "add Korean and German subtitles", add `"translations": ["ko", "de"]` and, before
running, write one `demos/<slug>/<slug>.<lang>.srt` per language yourself (no external
service), next to `<slug>.srt`:

- Read `<slug>.srt` and copy it block by block: same cue numbers, same
  `00:00:01,000 --> 00:00:03,500` lines, byte for byte. Translate only the text lines.
  Never merge, split, add or drop a cue, even when the target language reads better that
  way; the run fails on a changed count or timing.
- Leave product names, UI labels (button, menu and field names as shown on screen; the
  viewer has to find them in the picture), URLs, code, keys and numbers as written, unless
  the user says otherwise.
- Keep each cue about as long as the original (two short lines at most) so it can be read
  in its time.
- Write UTF-8. If the file already exists from an earlier run and `<slug>.srt` is
  unchanged, keep it rather than re-translating.

If the source has burned-in subtitles (the run warns), the translated tracks show on top
of them: say so once and suggest re-composing with `--no-burn-subs` first.
Callout positions are source-video pixels. Pick them from a contact sheet of the source
(step 4): find the moment, then convert sheet coordinates (each frame is scaled down to at
most 480 px wide) by the video's width / the frame's width, or Read one full-size frame
(`ffmpeg -v error -ss <t> -i demos/<slug>/<slug>.mp4 -frames:v 1 <scratch>/frame.png`).
Keep callouts out of the bottom 20% (burned-in subtitles) and away from the presenter
bubble; the run warns when they overlap. Redact and zoom boxes (`[x, y, w, h]`) are
source-video pixels too, picked the same way. A redaction hides pixels only: if the secret
is also spoken or in the subtitles, tell the user it is still there.

Music: never download or generate it. Ask the user for an audio file they have the rights
to, and put its name (next to the recipe) in `music.file`.

## 3. Run

```
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/postprocess.py demos/<slug>/post.json
```

It validates the whole recipe before any ffmpeg work, then prints one tab-separated line per
operation applied, then the totals:

```
trim  removed <s>s in <n> ranges  kept <s>s
speed  <x>x
watermark  text "<text>" | image <file>  <corner>
camera  <n>  <start>s-<end>s, ...
redact  <n>  <style> <start>s-<end>s | <style> whole video, ...
callouts  <n>  <type> <start>s-<end>s, ...
zoom  <n>  <factor>x <start>s-<end>s, ...
camera_bubble  <n> bubbles  <n> cues burned in
progress_bar  <edge> <n>px  <start>s-<end>s
cards  [title <s>s]  [closing <s>s]
subtitle_tracks  original, <lang>, ...
chapters  <n> chapters  <YouTube list path>
click_sounds  <n> clicks  [<n> unplaceable]
music  <file>  level <l>  duck <r>:1  fade out <s>s
size_cap  <cap> MB  <mp4 path>
gif  <start>s-<end>s  <width>px <fps>fps  <gif path>
poster  <time>s  <png path>
contact_sheet  <n> frames  <png path>
total  <s>s  <video path>
subtitles  <n> cues  <.srt path>
```

Warnings go to stderr (`postprocess: warning: ...`): a camera clip without subtitles, without a
translation (write `camera/<id>.<lang>.srt`), or inside a cut (it plays at the cut's edge), a cut that splits a subtitle cue (a cut
mid-sentence; offer to move it to a cue boundary), a callout over the subtitle band or the
presenter bubble (offer to move it; the band only counts when the subtitles are burned in), a
redaction entirely inside a cut (dropped; nothing to hide there), a zoom while burned-in
subtitles show or over the presenter bubble (offer to move or shorten it), a click that gets no sound (list them to the user
with the reason), a missing edit map, translations over burned-in subtitles, chapters
YouTube would ignore (fewer than 3, or one under 10 s; mention it, the mp4 chapters still
work), or a GIF over 10 MB. A `postprocess: error: ...` from the recipe or input checks
comes before any output; one from a later step (ffmpeg, a size cap it cannot meet) can
leave the earlier steps' `<slug>-post*` files. Either way, fix it and re-run, which
overwrites them. A demo without
`<slug>.editmap.json` cannot use scene anchors; tell the user to re-run compose
(`/product-demo:run`, re-compose the demo) to get one.

## 4. Verify, then hand over

- Length: `ffprobe -v error -show_entries format=duration -of csv=p=0 demos/<slug>/<slug>-post.mp4`
  must match the `total` line to within 1/30 s.
- Frames: add `"exports": {"contact_sheet": {}}` (or keep it) and Read
  `<slug>-post-contact.png`; each frame is labelled with its output time. Check the moments
  that changed: the frames either side of each cut, that nothing important was cut, and that each watermark, callout (inside its window) and progress bar shows where expected.
  For each redaction, check a frame just inside each edge of its window: the box must be
  hidden, nothing readable in it. For each zoom, a frame mid-window shows the box.
- Camera clips: a frame inside each clip's span shows the user in the bubble, the demo's held
  picture behind them and their words as the subtitle, not the narrator's.
- Cards: the frames inside the title card (0 to its `seconds`) and the closing card (its
  last `seconds`) show the card's text, logo and colours, readable and not cut off. If the
  sheet has no frame inside a card, make a per-moment contact sheet at the card moments
  (`${CLAUDE_PLUGIN_ROOT}/references/verify.md`) on `<slug>-post.mp4`.
  For a closer look at one moment, use the per-moment contact sheet recipe in
  `${CLAUDE_PLUGIN_ROOT}/references/verify.md` on `<slug>-post.mp4`.
- For a contact sheet of the source (to pick cut times), run with a recipe holding only
  `exports.contact_sheet`: with no other operation its frame times are source times.
- Subtitle tracks and chapters: `ffprobe -v error -show_entries stream=codec_type:stream_tags=language -show_chapters demos/<slug>/<slug>-post.mp4`
  lists one subtitle track per language and the chapters; each `<slug>-post.<lang>.srt`
  has as many cues as `<slug>-post.srt`, unless a camera clip's translation has more or fewer.
- Exports: each printed export file exists; the size-capped mp4 is under its cap
  (`ls -l`), the GIF and poster open (Read the poster).

Hand over `<slug>-post.mp4` and `<slug>-post.srt` (plus each `<slug>-post.<lang>.srt` and
`<slug>-post-chapters.txt` for the YouTube description) with the printed lines' summary and any
warnings. Burned-in subtitles move with the picture: they are cut and sped up with it and
cannot be removed or restyled here; mention this once when it matters.
