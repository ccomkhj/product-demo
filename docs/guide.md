# product-demo guide

Details behind the [README](../README.md).

## Install

The repository is a Claude Code plugin and its own marketplace. In Claude Code:

```
/plugin marketplace add ccomkhj/product-demo
/plugin install product-demo@product-demo
```

Then run `/product-demo:setup`. It checks the tools below and offers to install the missing ones.
To do it by hand, add the browser MCP server:

```
claude mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest
```

The chrome-devtools MCP server needs the Node version in `chrome-devtools-mcp`'s `engines`
(`npm view chrome-devtools-mcp engines`, currently `^20.19 || ^22.12 || >=23`); older Node
fails with `CONNECTION_CLOSED`.

To work on a local clone, add the clone as the marketplace instead:
`/plugin marketplace add /path/to/product-demo`.

The manifest has no fixed version, so every commit is an update. To get it, run
`/plugin marketplace update product-demo`, or uninstall and install the plugin again.

**Breaking change:** the skill used to be `/product-demo`; it is now `/product-demo:run`
(settings: `/product-demo:setup`). The skills.sh install and the
`~/.claude/skills/product-demo` clone are no longer supported; remove them and install the plugin.

Needs Python 3.11+ (run the scripts with `uv run python`; stock macOS `python3` is 3.9),
`ffmpeg`, Google Chrome and [`uv`](https://docs.astral.sh/uv/). uv runs the free Kokoro voice, which
downloads once (~340 MB). With your own Python 3.11+ but no uv, narration falls back to
macOS `say`.

Demos are written to `demos/<slug>/` in the project you run it from.

## Use it

```
/product-demo:run We shipped CSV export on the Reports page. Show a customer how to export last month's report.
```

1. **It asks only what's missing**: the audience, viewer outcome, pages, and whether you need to sign in. Voice, presenter, video size and subtitles come from your saved settings, with no questions.
2. **You approve the script** before anything is recorded.
3. **It checks recording readiness**: local tools, browser access and scene conditions, then checks measured narration against your duration target.
4. **You get `<slug>.mp4`, `<slug>.srt` and `transcript.md`** in `demos/<slug>/`, ready for the release notes. `compose.py --out <path>.mp4` writes the video and `.srt` elsewhere.

More ways to start:

```text
/product-demo:setup
/product-demo:run Make a 30-second feature announcement for CSV export on https://app.example.com/reports. Use the presenter avatar me.png.
/product-demo:run Show how to invite a teammate from Settings, in German, in my own voice.
/product-demo:run Re-compose demos/csv-export without burned-in subtitles.
```

### Post-processing

```text
/product-demo:postprocessing
/product-demo:postprocessing csv-export: let me explain the export step on camera
/product-demo:postprocessing csv-export: make it 1.25x and cut the first two seconds
/product-demo:postprocessing csv-export: add a title card and a closing card with our URL
/product-demo:postprocessing csv-export: add logo.png as a watermark and a progress bar
/product-demo:postprocessing csv-export: Korean subtitles and chapters for YouTube
/product-demo:postprocessing csv-export: a GIF of the export scene and a version under 10 MB
```

Run it alone to open the studio, a page where you add your camera and voice like in Loom. Edits a composed demo without touching
`<slug>.mp4`, `<slug>.srt` or `transcript.md`. The agent
writes the edits as a post recipe, `demos/<slug>/post.json`, runs `scripts/postprocess.py` and
hands over `<slug>-post.mp4` and `<slug>-post.srt`. Change one value later and re-run: the rest
comes out the same. Every operation, with examples: [post-processing](postprocessing.md).

### Explain a report

```text
/product-demo:report docs/auth-design.md for engineers who have not read the PR
/product-demo:report-2d benchmark.md
/product-demo:report-3d how our request pipeline is layered, for new hires
```

A report becomes one interactive page, and the video shows that page: it is recorded, or drawn frame by frame when the [3D character](#3d-character) or your [doodle](#2d-doodle) presents it. `report` picks a flat (2D)
or a 3D figure from what the report claims, and asks when both would work. Use `report-2d` or `report-3d` to
decide yourself. With the video you get a **tour**, `<slug>-tour.html`: the same page with its narration inside,
which a viewer can stop, look around in, and click to hear about a part.

### Share on Loom

```text
/product-demo:loom
/product-demo:loom csv-export
```

Uploads `<slug>-post.mp4` when there is one, else `<slug>.mp4`, to your Loom library and hands
back the share link. It uses Loom's website in the recording browser, so you sign in to Loom
there once. Uploading a file needs a Loom Business plan or higher.

### Set up

```
/product-demo:setup
/product-demo:setup change my voice
```

Shows your tools and settings in one table, asks about voice, presenter (photo, 3D character and 2D doodle), subtitles and
video format, and lets you hear a voice before you keep it. The answers become the defaults for
later `/product-demo:run` runs. `/product-demo:run --configure` opens the same setup. The defaults stay in the
per-user `~/.config/product-demo/config.json` (under `$XDG_CONFIG_HOME` when set), so they survive plugin updates.

### Purposes

```text
/product-demo:run Make a 30-second feature announcement for CSV export on our Reports page.
/product-demo:run Make a customer tutorial showing how to export last month's report.
/product-demo:run Make a sales walkthrough of reporting for a finance team.
```

Suggested targets are 30, 90, and 120 seconds respectively. Your structure and duration
always take precedence. Custom walkthroughs remain supported. The skill asks for missing
URLs and context, then uses the selected [writing template](../references/templates/) to
draft the script; it does not invent product behavior or sales claims.

## Preflight and readiness

Run local checks separately from a clone of this repository:

```bash
uv run python scripts/preflight.py /path/to/demos/export/demo.json
uv run python scripts/preflight.py /path/to/demos/export/demo.json --json
uv run python scripts/preflight.py /path/to/demos/export/demo.json --durations /path/to/demos/export/audio/durations.json
```

Use `--backend` to override voice selection and `--burn-subs` / `--no-burn-subs` to choose
subtitle policy, passing the same choices to TTS/compose. Exit 0 means no **local** blockers,
1 means blockers, and 2 means a usage error. Warnings can remain on success. Preflight does
not contact voice services, download models, or verify browser access/login.

Optional scene `prerequisites` and `expected_outcomes` describe visible text or targets.
The agent checks them in the recording browser, stops on a failed condition, and records
brief evidence in `demos/<slug>/readiness.md`. These browser checks are agent instructions,
not a standalone Python browser runner. Narration more than 10% over a target produces a
warning; the final video may be longer because of padding. See the
[spec](../references/demo-spec.md) and [readiness workflow](../references/readiness.md).

## Voices

Set the voice in the demo spec, for example `"voice": { "backend": "kokoro", "voice": "am_michael" }`.
The default is `af_heart`. Other options are `af_bella`, `bf_emma`, `bm_george` and
[more](../references/demo-spec.md). To use paid voices instead, set `OPENAI_API_KEY` or
`ELEVENLABS_API_KEY`.

### Your own voice, locally

On an Apple Silicon Mac, select `"backend": "qwen3"` in the demo's `voice` configuration
and provide `reference_audio` plus its exact `reference_text`. The default model is
Qwen3-TTS 0.6B Base, run locally through MLX Audio with one model load per demo.
Model and language are configurable; see [the configuration example](../references/demo-spec.md#local-voice-cloning).
Initial setup downloads dependencies and weights; cached generation works offline.
Kokoro remains the default when no explicit backend or API key is configured.

Record one voice per language you make demos in, once each:

```bash
uv run python scripts/own_voice.py --name english
uv run python scripts/own_voice.py --name german --language German
uv run python scripts/own_voice.py --preview german
```

A local browser page lets you record and save each one. Later demos use the voice recorded in
their language without asking. They ask only when several voices fit equally well. All
options are in the [spec reference](../references/demo-spec.md#local-voice-cloning).
The recordings and registry stay in `~/.config/product-demo/` (under `$XDG_CONFIG_HOME` when set); an old `.voices/` registry (from a skill install in `~/.claude/skills/product-demo/` or `~/.agents/skills/product-demo/`, or a plugin checkout) is copied there once.

## Presenter bubble

Add `"avatar": { "image": "me.png" }` to the demo spec to get a round photo in the
bottom-left corner, like a Loom camera bubble. Its halo glows while the voice speaks. There
is no lip-sync and no extra download. You can also set `"corner"` (for example
`"bottom-right"`) and `"size"` (the photo's diameter as a share of the video height,
default `0.2`). To reuse one photo in every demo, save it once with
`uv run python scripts/own_voice.py --photo me.png` and write `"avatar": { "profile": "own_photo" }`.
See [`references/demo-spec.md`](../references/demo-spec.md).

## 3D character

A 3D report is presented by a 3D person instead of the bubble. They talk with the voice, look at the viewer and
point at each part as it is named, in the video and in the tour. App demos keep the bubble.

- **Pick one of 30.** `/product-demo:setup pick a 3D character`. Animals, robots, creatures and things, shown in
  [one picture](../assets/ready-made/choices.jpg) and a short film; Claude suggests three, you say the number. Your own `.vrm` character works too.
- **Or have yourself drawn.** `/product-demo:setup turn my photo into a 3D character`. Give one or two photos from the front. An
  image model on your computer draws you as a friendly anime character that makes a little more of what is typical of your face, four times; you pick the one that is you, and it learns to
  talk, blink and turn. The photo never leaves your computer and is never put into a page. The model is a 5 GB download and wants
  a computer with 16 GB of memory. What makes a good photo, and what to do when none looks like you:
  [`references/character.md`](../references/character.md).
- **Prefer it realistic, or a cartoon?** Say so in setup. Both also work on smaller computers.
- **Switch them off** in `/product-demo:setup` or with `/product-demo:run --configure`.
- Without photos you get a neutral person.

Such a page is not recorded. Compose draws the video frame by frame, so the lips are on the voice.

## 2D doodle

A 2D report can be presented by a pen drawing of you. It talks with the voice, looks at the viewer, moves its hands, and points at
each part as it is named, in the video and in the tour.

- **Make it.** `/product-demo:setup draw my doodle`. One photo from the front is enough. Your face is measured on your computer in
  a few seconds; the photo is never uploaded and never put into a page.
- **Dress it.** Setup shows you every choice of glasses, beard and clothes, and you pick. Change them later without the photo.
- **Switch it off** in `/product-demo:setup`. Without a doodle a 2D report keeps the photo bubble.

Details: [`references/doodle.md`](../references/doodle.md).

## How it works

- **Narration first.** The voice is generated before recording, so each scene's length is
  known in advance.
- **Record, then edit.** The raw recording is mostly frozen frames between agent steps.
  Compose drops them and keeps only the motion.
- **Actions on cue.** An action can name an `at` phrase from the narration. Compose holds
  the screen until the voice reaches that phrase.
- **Exact alignment.** A magenta flash at the start of the recording lines the timeline up
  with the video.
- **Re-takes.** A scene that went wrong can be recorded again on its own, into its own
  file. Compose cuts each scene from the newest take that marks it, so the rest of the
  recording is kept ([ADR-0024](adr/0024-a-re-take-replaces-scenes-of-the-full-take.md)).
- **Fitting.** If a scene's motion is short, compose holds the last frame. If it runs long,
  compose speeds it up (up to 1.5×), then pads the audio.

Design decisions are in [`docs/adr/`](adr/). If your ffmpeg lacks libass, subtitles
are burned in with `rsvg-convert` (`brew install librsvg`).

## Layout

| Path | What it is |
|------|------------|
| `.claude-plugin/` | Plugin and marketplace manifests (no fixed version: each commit is an update) |
| `skills/run/SKILL.md` | The `run` skill: interview, approval, narration, recording, compose and verify |
| `skills/setup/SKILL.md` | The `setup` skill: tool check, status table, settings interview |
| `skills/postprocessing/SKILL.md` | The `postprocessing` skill: post recipe, run, verify |
| `skills/loom/SKILL.md` | The `loom` skill: upload a finished video to Loom, hand back the link |
| `skills/report/SKILL.md` | The `report` skill: report, storyboard and choice of figure, draft spec, cold read, then `run` |
| `skills/report-2d/SKILL.md` | Its 2D module: how to build a flat figure. Opened only for a 2D report |
| `skills/report-3d/SKILL.md` | Its 3D module: how to build a 3D figure. Opened only for a 3D report |
| `references/pr-report.md` | What a pull request's report shows, in which order |
| `references/stage-page.md` | What makes any report page recordable, and why |
| `assets/stage.js`, `stage.css` | What every stage page shares: states, steps, panels, type |
| `assets/stage-2d.html`, `stage-3d.html` | The two skeletons a stage page starts from |
| `assets/stage-3d.js`, `stage-3d.css` | The 3D figure: parts, pins and camera moves |
| `assets/character.js` | The 3D character: builds the person from their look, moves lips, eyes and arms |
| `assets/doodle.js` | The doodle: draws the person from their look, moves lips, eyes and hands |
| `assets/presenter.js` | What both hear from a tour or a film, and how they find the part the voice names |
| `scripts/portrait.py`, `assets/head-anime.js` | Draws the user as an anime portrait with a local image model, and makes the drawing talk |
| `scripts/likeness.py` | Finds what is unusual about a face, exaggerates it in the photo and corrects the drawing |
| `assets/head.js`, `head-mesh.json` | The same head drawn realistically, for a look with `"style": "real"` |
| `scripts/face_fit.py`, `assets/face-model.npz` | Measures a face in a photo and fits the head to it |
| `scripts/ready_made.py`, `assets/ready-made/` | The 30 ready-made characters: the list, and the picture and film that show them (`tools/film-choices.py`) |
| `assets/character-ready.js`, `vrm.min.js` | What makes a ready-made character talk and point |
| `scripts/character.py` | The character's look: its fields, making one from a photo, a preview beside photos, saving it |
| `scripts/doodle.py`, `doodle_fit.py` | The doodle's look: measuring a photo, the choices, a preview, saving it |
| `references/doodle.md` | How to make and dress the doodle, step by step |
| `references/character.md` | How to make the character look like someone, step by step |
| `scripts/film.py`, `film.mjs`, `assets/film.js` | Draws a page with the character or the doodle frame by frame, for `compose.py` |
| `scripts/picture.mjs` | Pictures one page, for the look's preview |
| `assets/three.min.js` | The subset of three.js it draws with, rebuilt by `tools/bundle-three.sh` |
| `scripts/stage_page.py` | Folds a page source, its pictures and shared code into one file |
| `scripts/check_page.mjs` | Checks a stage page and pictures each state, in a headless Chrome (`headless.mjs`) |
| `scripts/tour.py` | Makes the tour: page, narration and player in one HTML file |
| `assets/tour-player.js`, `tour-player.css` | The tour's player |
| `assets/stage-check.js` | Checks a stage page in the recording browser before a take |
| `references/` | Demo spec format, browser recording recipes and verification recipes |
| `references/templates/` | Announcement, tutorial and sales script guidance |
| `scripts/setup_status.py` | The status table of tools and saved settings |
| `scripts/preflight.py` | Local readiness, measured narration length, and stretches where the picture stands still |
| `scripts/tts.py` | Narration audio (Kokoro, `say`, OpenAI or ElevenLabs) |
| `scripts/kokoro_tts.py` | Local Kokoro synthesis, run by `tts.py` through `uv run` |
| `scripts/check_audio.py` | Transcribes `qwen3` narration with local whisper to catch leaked or misspoken words |
| `scripts/mark.py` | Writes the timeline: the recording's start, and the marks the page made |
| `scripts/compose.py` | Cuts, syncs and fits the recording; writes the video, subtitles and transcript |
| `scripts/check_video.py` | Checks the video's length and pulls the frames that show every action, one sheet per scene |
| `scripts/post_plan.py` | Post plan: validates the post recipe, time map, retimed cues, steps (no ffmpeg) |
| `scripts/postprocess.py` | Runs the post plan: writes `<slug>-post.mp4`, `.srt` and exports |
| `scripts/studio.py`, `studio.html` | The studio: records camera clips in the user's browser and finishes the video |
| `scripts/camera.py` | Camera clips: loudness, silence, subtitles from the spoken words |
| `scripts/whisper_stt.py` | Writes down a clip with word times, run by `camera.py` through `uv run` |
| `scripts/local_page.py` | What the studio and the voice recorder share: serving a page to this computer only |
| `scripts/avatar.py` | The presenter bubble: a round photo whose halo glows with the voice |
| `assets/overlay.js` | The visible cursor, click ripples, keycaps, badges, sync flash and scene marks |
| `docs/sample/` | A 31-second demo of this repository (spec, video, subtitles), also the reference end-to-end test |
| `docs/media/` | The README's two report videos and the silent loops cut from them |
| `tests/` | `uv run pytest` (the overlay tests need node and Chrome) |
