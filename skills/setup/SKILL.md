---
name: setup
description: Set up product-demo on this computer. Checks and installs the tools it needs, shows the current settings, and interviews the user about voice, presenter (photo, 3D character and 2D doodle), subtitles and video format. Use when the user wants to set up or configure product-demo, see its settings, change a saved one (voice, photo, 3D character, doodle, subtitles, size), turn photos into a 3D character or a doodle, or when a product-demo command is missing.
argument-hint: "[what to change]"
---

# Set up product-demo

The user may never have opened a terminal. **Plain words**: say what each choice means for
their video, run every command yourself, and translate each error into what happens next.
Names such as `qwen3`, `af_heart` or `burn_subs` stay in the commands.

The plugin root is `${CLAUDE_PLUGIN_ROOT}`. `own_voice.py` below is short for
`uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/own_voice.py`.

## 1. Check the tools

Run `command -v uv` first, because every script here needs it. When it is missing, install it
as described below. Then print the **status table**:

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_status.py
```

Also check that you have the chrome-devtools MCP tools, which record the browser. When you don't,
run `claude mcp list`. If chrome-devtools is listed there, or Node is too old, follow Browser entry check 1 in
`${CLAUDE_PLUGIN_ROOT}/references/readiness.md` instead of the table below.

When something is missing, name it with its purpose and ask one AskUserQuestion: Install it for
me (Recommended) · I'll do it myself. Install only what is missing:

| Missing | Purpose | With Homebrew |
|---------|---------|---------------|
| `uv` | runs the plugin and the free voice | `brew install uv` |
| Video tool | cuts the video and saves recordings | `brew install ffmpeg` |
| Browser tool | lets Claude record the browser | `brew install node` |
| Google Chrome | the browser that gets recorded | `brew install --cask google-chrome` |
| Subtitle tool | draws subtitles into the video | `brew install librsvg` |
| chrome-devtools tools | lets Claude record the browser | `claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@latest` (needs no Homebrew) |

Without Homebrew, use the tool's official installer for this system. A command that asks for a
password is the user's to run: give them the exact line to paste into their Terminal app and
wait. Then print the table again. A recording marked ✗ only because `ffprobe` is missing is
intact and works after the install.

Done when the script exits 0 and the chrome-devtools tools are present or added. When the user
installs the rest themselves, go on without them, except for `uv`: stop until it is installed.

## 2. Show the status

Command output is folded away in the terminal, so paste the status table into your reply.
When the 3D character is `a cartoon`, add that it can now be one of 30 ready-made characters or an anime portrait drawn from their photo: a cartoon may
be older than that choice. When the 2D doodle is `none yet`, add that 2D reports can be presented by a drawing of them, made from one photo.
When the user only asked to see the settings, stop here.

## 3. Interview

Choose the topics:

- The request names what to change ("change my voice"): that topic only.
- Nothing is saved yet (`defaults` in `own_voice.py --status` is `{}`): all four topics.
- Otherwise: ask one multiSelect AskUserQuestion, "What do you want to change?", with the four
  topics as options.

Ask the chosen topics in one AskUserQuestion call. Put the current value first, with "(current)"
in its label.

| Topic | Options |
|-------|---------|
| Voice | My own voice (you read a short text once; it stays on this computer; only with `can_clone: true`) · A free ready-made voice · OpenAI or ElevenLabs (paid; only when `OPENAI_API_KEY` or `ELEVENLABS_API_KEY` is set) |
| Presenter | No photo · My saved photo (only with `photo: true`) · A new photo (path via Other) |
| Subtitles | Always visible in the video · In a separate file, so viewers can switch them on |
| Video format | Widescreen, 1920×1080 · Smaller widescreen, 1280×720 · Vertical, 1080×1920 · Show my app on a phone |

When only the free voice is possible, leave the Voice question out and ask which free voice.

Then ask the follow-ups that apply, again in one call:

| Follow-up | When | Options |
|-----------|------|---------|
| Languages to record (multiSelect) | own voice | English · German · Keep what I have (only with `ready: true`); any other via Other |
| Which free voice | free voice | Warm woman, American (`af_heart`) · Man, American (`am_michael`) · Woman, British (`bf_emma`) · Man, British (`bm_george`) |
| Which paid voice | OpenAI or ElevenLabs | OpenAI `alloy` · OpenAI `nova` · ElevenLabs (voice ID via Other) |
| 3D character, who presents 3D reports in place of the photo | Presenter | One of 30 animated characters (I show them, you pick) · A drawing of me, made from a photo from the front (path via Other) · A neutral person · Nobody |
| 2D doodle, a drawing of you who presents 2D reports in place of the photo | Presenter | Draw me from my saved photo (only with `photo: true`) · Draw me from another photo, from the front (path via Other) · Keep my doodle, change its glasses, beard or clothes (only with `doodle: true`) · No doodle |
| Photo corner | a photo | Wherever it covers the least · Bottom left · Bottom right · Top right |

When a language already has a voice, say so in its label ("German (already recorded)"): picking it
records that voice again.

## 4. Let them hear it

A voice is chosen by ear. The first preview downloads the voice model, so say that it takes a
while. Play the file that `--preview` prints with `afplay` (macOS) or `xdg-open` (Linux).

- **Own voice**, for each language, one after the other: run the **Recorder** in
  `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`, with the existing name and `--replace` when that
  language already has a voice. Then `own_voice.py --preview <name>`, with `--text` for a
  language other than English or German.
- **Free voice**: `own_voice.py --preview <voice> --backend kokoro`.

After each preview ask one AskUserQuestion: Keep it · Try again (record again, or another voice).

When more than one own voice is `ready`, ask which is the default. It speaks only when no
voice was recorded in the demo's language.

Then ask the speed once: Normal · Slower (`speed` 0.9) · Faster (1.1). One speed is saved for all
own voices. Play a changed speed with `--preview <name> --speed <speed>` before you save it. A
paid voice has no preview.

Save a new photo with `own_voice.py --photo <path>`.

## 5. Make the 3D character

For "One of 30 animated characters", follow "A ready-made character" in `${CLAUDE_PLUGIN_ROOT}/references/character.md`: show all 30,
suggest three, let the user pick by number.

For "A drawing of me", follow the same file from its step 1. The saved presenter photo counts as a front
photo; use it unless the user names a better one. An image model on this computer draws them as an anime character and the user picks
one of four; tell them about the 5 GB download first. Offer the realistic head when they prefer it or have less than 16 GB of memory, and
the cartoon only when both fail or they ask for it. It saves the look itself.

For "A neutral person" when the status table says `on, your own look` or `on, a ready-made one`: tell the user this replaces that look, then save
an empty one, `{}` in a temporary `look.json`, with `character.py save look.json` (short for the same command as in `character.md`).

## 6. Make the 2D doodle

Follow `${CLAUDE_PLUGIN_ROOT}/references/doodle.md`: it measures the photo in seconds, you set the kind of clothes from what you see, and the
user picks glasses, beard and clothes from pictures. For a change to a saved doodle, start with `doodle.py show` at its step 4. It
saves the doodle itself. When the user makes a 3D character too, one photo from the front does for both.

## 7. Save and confirm

```bash
own_voice.py --save-defaults '<json>'
```

`<json>` holds only the topics the user answered, written as spec fields. A field is replaced
whole, so repeat the parts of it that stay the same:

```json
{
  "voice": {"backend": "qwen3", "profile": "german", "speed": 1.1},
  "avatar": {"profile": "own_photo", "corner": "top-right"},
  "viewport": {"width": 1920, "height": 1080},
  "device": "desktop",
  "burn_subs": true,
  "character": true,
  "doodle": true
}
```

A free voice is `{"backend": "kokoro", "voice": "am_michael"}`. No photo is `"avatar": false`.
"Nobody" is `"character": false`, which keeps a saved look for later; a neutral person is `true` without a saved look or ready-made character (step 5).
"No doodle" is `"doodle": false`, which keeps a saved one for later.
Add `size` (0.05 to 0.5, normally 0.2) to `avatar` only when the user wants a smaller or larger photo.
Leave out `corner` for "Wherever it covers the least". "Show my app on a phone" is
`"device": "phone"`; every other format is `"device": "desktop"`. An own voice needs no
`language`, because each demo sets its own.

Run the status table again and paste it. Done when it shows every answer.

## 8. Continue

When you added the chrome-devtools tools or changed Node, stop here: tell the user to restart Claude
Code, and give them the exact `/product-demo:run` line to paste afterward.

When the run skill sent you here, return to where you left it. When the request also describes a
demo, continue at step 1 of `${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md`. Otherwise tell the user how to start one:
`/product-demo:run` followed by what they want to show, in their own words.
