# Configure mode (`/product-demo:run --configure`)

Asks every setting with AskUserQuestion, records the voices chosen, and saves the
answers as the defaults that default mode reads (see **Settings** in `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`).

## 1. Current state

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/own_voice.py --status
```

Mark the current value of each setting (from `defaults`, else the **Settings** fallback)
by putting its option first with "(current)" in the label.

## 2. Ask

At most four questions per AskUserQuestion call. Ask a follow-up only when its condition
holds. "Other" is always available for a free answer (a path, a voice ID, a size).

**Call 1**

| Question | Options |
|----------|---------|
| Voice | My own voice (local clone; only with `can_clone: true`) · Kokoro (free, local) · OpenAI or ElevenLabs (API key) · macOS `say` |
| Subtitles | Burned into the video · Separate `.srt` only |
| Purpose (only when the request describes a demo) | Feature announcement · Customer tutorial · Sales walkthrough · Custom |
| Length (only when the request describes a demo) | Template suggestion · 30 s · 60 s · 120 s |

**Call 2**

| Question | When | Options |
|----------|------|---------|
| Languages to record (multiSelect) | own voice | English · German · Keep what I have (only with `ready: true`); any other language via Other |
| Kokoro voice | Kokoro | `af_heart` · `am_michael` · `bf_emma` · `bm_george` |
| API voice | OpenAI or ElevenLabs | OpenAI `alloy` · OpenAI `nova` · ElevenLabs (voice ID via Other) |
| Speed | always | Normal (1.0) · Slower (0.9) · Faster (1.1) |
| Presenter | always | My saved photo (only with `photo: true`) · A new photo (path via Other) · None |
| Video size | when Call 2 has room, else Call 3 | 1920×1080 · 1280×720 · 1080×1920 (vertical) |
| Device | when Call 2 has room, else Call 3 | Desktop · Phone (every scene recorded as a phone) |

Name the voice behind a language that already has one in its label ("German (recorded as
`german`)"): picking it records that voice again.

**Call 3** (presenter chosen, or a question left over from Call 2)

| Question | When | Options |
|----------|------|---------|
| Corner | presenter chosen | Auto (the corner the actions don't use) · Bottom-left · Bottom-right · Top-right |
| Size | presenter chosen | Default (0.2) · Small (0.15) · Large (0.3) |

## 3. Act

- Own voice: for each language picked, one after the other:
  1. Run the **Recorder** in `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`, with
     the existing name and `--replace` when that language already has a voice.
  2. Run `own_voice.py --preview <name>` (with `--text` for a language without a built-in
     sentence) and play the file it prints with `afplay`. The first preview downloads the model.
  3. Ask one AskUserQuestion: Keep · Record again. On "Record again", repeat with `--replace`.
- More than one voice is `ready` in `--status`: ask which is the default, with the names as
  options. The default speaks only when no other voice was recorded in the demo's language.
- A new photo: `own_voice.py --photo <path>`.

## 4. Save

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/own_voice.py --save-defaults '<json>'
```

`<json>` holds `voice`, `avatar`, `viewport`, `device` and `burn_subs`, written as spec fields:

```json
{
  "voice": {"backend": "qwen3", "profile": "german", "speed": 1.1},
  "avatar": {"profile": "own_photo", "corner": "top-right", "size": 0.15},
  "viewport": {"width": 1920, "height": 1080},
  "device": "desktop",
  "burn_subs": true
}
```

An own voice needs no `language`: each demo sets its own. Kokoro is `{"backend": "kokoro", "voice": "am_michael"}`; no presenter is `"avatar": false`;
leave out `corner` for Auto. Purpose and length belong to this demo only: they go into its
spec, never into the defaults. Done when the command prints the status with the new
`defaults`.

## 5. Continue

When the request describes a demo, continue at step 1 of `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md` with these answers
(the interview then asks only for missing pages). Otherwise report the saved settings and
stop.
