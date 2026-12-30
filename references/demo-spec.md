# Demo spec (`demos/<slug>/demo.json`)

The demo spec is the single source of truth for a demo: `tts.py` reads it to make the
narration, the agent follows it while recording, and `compose.py` reads it to cut and fit
the video. `scripts/demo_spec.py` validates it (both CLIs run that validation first), so a
malformed spec fails before any audio or recording is made.

## Top level

| Field | Required | Meaning |
|-------|----------|---------|
| `title` | no | Demo title. Heads `transcript.md`. |
| `product` | no | Product name, for writing the narration. |
| `audience` | no | Who the video is for, for pitching the narration. |
| `purpose` | no | `feature-announcement`, `customer-tutorial`, `sales-walkthrough`, or `custom`. Omitted means custom behavior. |
| `outcome` | no | Non-empty description of what the viewer should understand or accomplish. |
| `target_duration_s` | no | Finite positive number (not a boolean). Editorial target, not a rendering limit. No automatic default for existing specs. |
| `viewport` | no | `{ "width", "height" }` of the **output video**. Default `1920×1080`. |
| `voice` | no | `{ "backend", "voice" }`. `backend` is `say`, `kokoro`, `openai`, `elevenlabs` or `qwen3` (see local cloning below); leave it out to auto-detect (`ELEVENLABS_API_KEY`, then `OPENAI_API_KEY`, then `kokoro` if `uv` is on PATH, then `say`). `voice` is a `say -v` name, a Kokoro voice (default `af_heart`; others include `af_bella`, `am_michael`, `bf_emma` and `bm_george`), an OpenAI voice name, or an ElevenLabs voice **ID**. Optional `speed` (0.5 to 2, default 1) changes the narration tempo for any backend, keeping pitch. Optional `pronounce` respells misread words for the voice only (see pronunciation below). |
| `avatar` | no | `{ "image" or "profile", "corner", "size" }`: a presenter bubble, a round photo whose halo glows while the voice speaks (no lip-sync). `image` is a photo path, relative to the demo folder or absolute; any shape works, as it is cropped to a centred circle. `"profile": "own_photo"` uses the photo saved with `own_voice.py --photo` instead (see local voice cloning). `corner` is `bottom-left` (default), `bottom-right`, `top-left` or `top-right`. `size` is the photo's diameter as a share of the video height, from `0.05` to `0.5` (default `0.2`). Subtitles wrap clear of a bottom-corner bubble. Pick the corner the scenes' actions don't use, because the bubble covers the page there. Not drawn on a page the 3D character presents. |
| `device` | no | `desktop` (default) or `phone`: how every scene is recorded and framed, unless a scene sets its own (see phone scenes below). |
| `phone` | no | `{ "width", "height", "background" }` for phone scenes. `width` and `height` are the phone page in CSS pixels, positive whole numbers (default `390` × `844`). `background` is the backdrop colour around the phone frame, `#rrggbb` (default `#202124`, a neutral dark grey). Missing fields get their defaults. |
| `scenes` | yes | Non-empty, ordered list of scenes. The video follows this order. |

## Phone scenes

A scene with `device: "phone"` (its own, or the top-level one) is recorded in a phone-sized,
touch-enabled page, so the app renders its real mobile layout (see `mcp-recipes.md`).
Compose crops the phone page out of the take and draws it in a generic rounded phone frame,
centred on the `phone.background` colour at the output `viewport` size. The frame is as
large as fits above the phone scenes' deepest subtitle, so subtitles never cover the
screen; in a 9:16 viewport it fills most of the height. Keep phone-scene sentences short:
one too long to leave the phone a third of the height fails compose with a hint. Desktop scenes compose as before, so one video can
go laptop → phone → laptop without changing size. The presenter bubble and subtitles are
drawn over phone scenes as over any other.

A phone scene's start marker must carry the window and page sizes the recipe read (the
sizes given to `__demo.start`); compose fails with a hint without
them. A phone scene whose page is desktop-shaped (wider than 1.5 × the phone's shape) also
fails, instead of being squashed into the frame: re-record it emulated at the phone size.

## Pronunciation

When a backend misreads a term the narration must keep spelled as written (a brand name,
an acronym), add `voice.pronounce`: whole words, case-sensitive, mapped to what the voice
should say. It works with every backend and belongs to the demo, not to a saved voice
profile.

```json
"voice": { "backend": "kokoro", "pronounce": { "OOS": "O-O-S" } }
```

Set it before the first synthesis for a name written in capitals (`"ACME": "Acme"`) and for a status code
(`"403": "four oh three"`): a cloned voice said one such name differently in every scene, and slurred the code.

Only the synthesised text changes: subtitles, the transcript and `at` phrases keep the
written spelling. Each word is replaced once ("OOS" inside "BOOST" is left alone, and a
replacement is never replaced again); where keys overlap, the longest wins.

Known limit: cue and `at` timing is a share of the *written* scene text (ADR-0002), so an
expansion makes every later cue and action in that scene early by about extra characters ÷
scene characters × audio length (9 / 300 × 20 s ≈ 0.6 s). Prefer respellings of similar
length (`{"OOS": "O-O-S"}`); for a long expansion, rewrite the narration instead.

## Local voice cloning

Reusable personal voices are recorded once each, typically one per language:

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/own_voice.py --name german --language German
```

It exits immediately when that voice is usable (`--replace` records it again and leaves the
others alone). Otherwise it opens a local Record / Stop / Preview / Save page. Read the
displayed passage (`--text` sets your own; required except for English and German), correct the
transcript if needed, and save. The recording is validated and converted to WAV. No recording
starts until you click Record and allow microphone access. `--no-open` prints the local URL
instead of opening it. Without `--name` the voice is called `own_voice`.

`~/.config/product-demo/config.json` (under `$XDG_CONFIG_HOME` when set) registers the voices under
`voices`; recordings live beside it, so they survive plugin updates. An old `.voices/` registry (from a skill install in `~/.claude/skills/product-demo/` or `~/.agents/skills/product-demo/`, or a plugin checkout) is copied there once.

| Command | What it does |
|---------|--------------|
| `--status [--language LANGUAGE]` | Prints the voices, the saved defaults and, for a narration in that language, the `voice` block to use or the `choices` to pick from. Never opens the recorder. |
| `--preview NAME [--text TEXT]` | Speaks a short sentence with the voice and prints the path of the WAV. |

How `--status` picks is defined by `select_voice` in `${CLAUDE_PLUGIN_ROOT}/scripts/voice_config.py`; the
reasons are in `${CLAUDE_PLUGIN_ROOT}/docs/adr/0012-named-own-voices-picked-by-language.md`.

Use `"voice": {"backend": "qwen3", "profile": "german"}` in any demo to reuse a voice without
another recording. A `profile` also selects Qwen when backend is omitted; an explicit CLI or
spec backend still wins. The voice's saved language applies unless the spec sets `language`. An
unknown or broken profile fails and names the registered voices or the problem, rather than
silently selecting another voice. Profile paths resolve relative to that `config.json`; per-demo
overrides resolve relative to the demo spec. Model and language overrides are allowed. To supply a
different reference in a demo, omit the profile and supply both reference fields explicitly.

`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/own_voice.py --photo me.png` saves a presenter photo beside the voices as
`own_photo`, replacing any earlier one; `--status` reports it as `photo: true`. Use
`"avatar": {"profile": "own_photo"}` in any demo to draw it. A missing photo fails compose
with a setup hint rather than leaving the bubble out.


Select `qwen3` explicitly to clone your voice on native Apple Silicon macOS:

```json
{
"voice": {
  "backend": "qwen3",
  "model": "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16",
  "reference_audio": "voice/reference.wav",
  "reference_text": "The exact words spoken in this recording.",
  "language": "English"
}
}
```

The model defaults to the 0.6B Base identifier above; `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16`
is also accepted (about 4.5 GB, not better at English speaker similarity per its model
card). Language defaults to English.
Record roughly 10–20 seconds of clean speech and supply its exact transcript. The narration is
spoken from the audio alone, which sounds less generated; `scripts/voice_test.py` uses the
transcript to compare other ways of cloning by ear.
Reference paths are relative to `demo.json` (absolute paths also work). Keep recordings
inside the ignored `demos/` directory. `model` also accepts a local snapshot directory
of a 0.6B or 1.7B Base model, resolved relative to the spec. Other model IDs and preset
`voice.voice` values are rejected for this backend. Supported languages are English,
Chinese, Japanese, Korean, German, French, Russian, Portuguese, Spanish, Italian, and auto.

Install uv and ffmpeg first. Initial synthesis installs MLX Audio and downloads the pinned
weights into the standard uv and Hugging Face caches. Warm runs prefer the cached snapshot;
`HF_HUB_OFFLINE=1` prevents model downloads. An incomplete cache fails locally. No voice
recording is uploaded and no paid voice API is called. Use native arm64 Python, not Rosetta.
Preflight checks configuration and audio but does not download or load the model.
Listen to a short generated scene before rendering a full demo; resemblance is subjective.

CLI `--backend` overrides the spec; explicit Qwen selection overrides API keys and never
falls back to a remote service. Without explicit selection, auto-detection stays unchanged.

## Scene

| Field | Required | Meaning |
|-------|----------|---------|
| `id` | yes | Unique slug. Names the audio file (`audio/<id>.wav`) and the timeline markers. |
| `title` | no | Shown as the scene heading in `transcript.md` (falls back to `id`). |
| `url` | yes | The page the scene starts on. Navigate there before marking the scene start, unless the browser is already on it (e.g. the previous scene's click led here). |
| `device` | no | `desktop` or `phone`; wins over the top-level `device` (see phone scenes). |
| `login` | no | `true` if the page needs a signed-in session. The user signs in by hand in the MCP browser before recording; the profile persists. |
| `actions` | no | Ordered list of actions (below). An empty list is a scene that just shows the page. |
| `prerequisites` | no | List of visible conditions to check immediately before the scene start marker. |
| `expected_outcomes` | no | List of visible conditions to check after the actions, before the scene end marker. |
| `narration` | yes | What the voice says, in plain sentences. Its spoken length sets the scene's length in the final video, and each sentence becomes one subtitle cue (over about 60 characters it takes two lines). |

## Purpose and readiness

Templates in `templates/` guide script writing: announcement (30 s), tutorial (90 s),
and sales walkthrough (120 s). The agent copies a suggested target only when the user
has not supplied one; explicit user duration/structure takes precedence. Custom demos
require no template or duration target. Approval still covers the actual narration.

Each scene condition is an object with `type: "visible_text"` and a non-empty `text`, or
`type: "visible_target"` and a non-empty natural-language `target`. Empty condition lists
are allowed. Unknown types and missing/empty payloads are rejected. These checks run in
the agent's browser workflow, not in the local preflight command. Ambiguous targets do
not pass; resolve against a fresh snapshot and verify visibility and any stated enabled
state. UIDs are never persisted. See `readiness.md` for bounded waits and failure handling.
Intermediate outcomes should be represented as separate scenes. Loaded pages alone do
not prove a valid login; the existing `login` hint still applies.

After narration, `preflight.py --durations <audio/durations.json>` warns when measured
narration exceeds the target by more than 10%. Composition may make the final video
longer. The target never changes fitting or truncates speech.

## Actions

Every action has a `type`. Targets are natural-language descriptions of an element, never
selectors or uids: resolve them against a fresh `take_snapshot` at record time. How to
perform each one is in `mcp-recipes.md`.

Any action may also have `at`: a phrase copied from the scene's narration (any case). Leave about five
words between a click's phrase and the next one: the glide and the ripple take 1.7 s. The
action then starts when the voice reaches that phrase, and the screen holds still until
it does; without `at`, an action follows the previous one straight away. Give an `at` to
every action the narration talks about, so the cursor arrives as the words do. Phrases
must appear in the narration in the same order as their actions.

| `type` | Fields | Effect on screen |
|--------|--------|------------------|
| `point` | `target` | Cursor glides to the element. |
| `click` | `target` | Cursor glides there, then a ripple as it clicks. |
| `dblclick` | `target` | Cursor glides there, then a double ring. |
| `key` | `key` (Playwright name: `Enter`, `Space`, `Meta+K`) | Keycap badge (`Space`, `⌘ K`). |
| `type` | `target`, `text`, optional `submit` (a key such as `Enter`) | Clicks the field, then one keycap with the typed text. |
| `scroll` | `target` to scroll to, or `by` (pixels, negative is up) | Smooth scroll. |
| `back` | none | `◀ Back` badge, then the previous page. |
| `wait` | `ms`, or `text` to wait for | Nothing; holds the page. |
| `upload` | `target` (the visible control a user would tap, e.g. "the Add videos button"), `files` (non-empty list of paths, relative to the demo folder or absolute) | A tap on the control, then a badge naming what was added: the file name for one file, a count and kind for several (`📎 3 videos`). The page gets the real files; the native file picker is never shown. Local preflight fails if a file is missing. |

## Tour

Fields that make a stage page's narration interactive (ADR-0017). `tour.py` turns them into the page;
`tts.py`, `check_audio.py` and `preflight.py` also cover the asides. A recorded video ignores them. A film (a page the 3D character
or the doodle presents) follows `state` and `part`: it shows only `click` and `point` actions that have an `at` and one of the two, and compose refuses others.

| Field | Where | Meaning |
|-------|-------|---------|
| `state` | a `click` action with `at` | The hash the click leads to, such as `step=2`. Every such click needs one, and the next scene's `url` must start there. |
| `part` | any action with `at` | The page part (`data-part`) to light up as the voice names it. The 3D character or the doodle points at it. |
| `ask` | a scene | `{ "at", "question", "answer", "miss" }`: right before the phrase `at`, the voice stops and the viewer clicks the parts listed in `answer`. `miss` is the reply to a wrong part. Ask what the next words answer, and make the state on screen not give it away. |
| `asides` | top level | List of `{ "id", "part", "state", "narration" }`: what a viewer hears on clicking a part, and the view it is heard in. One per part. Ids are unique among scenes and asides, because each names an audio file. |

An aside is two to four sentences that make sense at any moment of the tour: start with what the
part is, then the one thing worth knowing.

## Worked example

Three scenes on public pages: a pointer on example.com, a link click and Back, then a Space
press on a page long enough to scroll. The `at` phrases start the later actions as the
voice mentions them.

```json
{
  "title": "A tour of the example domains",
  "product": "example.com",
  "audience": "developers new to reserved domains",
  "purpose": "customer-tutorial",
  "outcome": "Understand where to find information about reserved example domains",
  "target_duration_s": 90,
  "viewport": { "width": 1920, "height": 1080 },
  "voice": { "backend": "kokoro", "voice": "af_heart" },
  "scenes": [
    {
      "id": "home",
      "title": "The example domain",
      "url": "https://example.com",
      "prerequisites": [{ "type": "visible_text", "text": "Example Domain" }],
      "expected_outcomes": [],
      "actions": [
        { "type": "point", "target": "the paragraph explaining what the domain is for" }
      ],
      "narration": "This is example dot com. It exists only so documentation has a safe address to point at."
    },
    {
      "id": "learn-more",
      "title": "Learn more, then back",
      "url": "https://example.com",
      "actions": [
        { "type": "click", "target": "the Learn more link" },
        { "type": "point", "target": "the Example Domains page heading", "at": "who reserves" },
        { "type": "back", "at": "head back" }
      ],
      "narration": "The Learn more link explains who reserves these names. Then we head back to where we started."
    },
    {
      "id": "reserved",
      "title": "Reserved domains",
      "url": "https://www.iana.org/domains/reserved",
      "prerequisites": [{ "type": "visible_target", "target": "the IANA-managed Reserved Domains heading" }],
      "actions": [
        { "type": "point", "target": "the IANA-managed Reserved Domains heading" },
        { "type": "key", "key": "Space", "at": "Pressing space" },
        { "type": "wait", "ms": 1000 }
      ],
      "narration": "IANA keeps the full list of reserved names. Pressing space scrolls down to the rest of it."
    }
  ]
}
```

## Phone worked example

A QR code hand-off: the laptop shows a QR code, the phone picks the files, the laptop shows
the result. Only the middle scene sets `device`; the others default to desktop. The sample
clips live in the demo folder next to `demo.json`.

```json
{
  "title": "From laptop to phone and back",
  "product": "Stitchday",
  "audience": "people who film on their phone and edit on a laptop",
  "purpose": "feature-announcement",
  "outcome": "Know that clips picked on the phone show up on the laptop",
  "scenes": [
    {
      "id": "qr",
      "title": "Scan to start",
      "url": "https://stitchday.example/new",
      "actions": [
        { "type": "point", "target": "the QR code", "at": "scan this code" }
      ],
      "narration": "Start a project on your laptop, then scan this code with your phone. No cables, no emailing yourself."
    },
    {
      "id": "pick",
      "title": "Pick clips on the phone",
      "device": "phone",
      "url": "https://stitchday.example/join/demo",
      "actions": [
        {
          "type": "upload",
          "target": "the Add videos button",
          "files": ["clips/beach.mp4", "clips/dinner.mp4", "clips/sunset.mp4"],
          "at": "pick your clips"
        }
      ],
      "narration": "On the phone, pick your clips straight from the camera roll, where they were going to sit forever anyway."
    },
    {
      "id": "result",
      "title": "Back on the laptop",
      "url": "https://stitchday.example/project/demo",
      "actions": [
        { "type": "point", "target": "the three new clips in the timeline", "at": "already here" }
      ],
      "narration": "Back on the laptop, they're already here, in order, ready to cut."
    }
  ]
}
```
