# product-demo

[![CI](https://github.com/ccomkhj/product-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/ccomkhj/product-demo/actions/workflows/ci.yml)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https://raw.githubusercontent.com/ccomkhj/product-demo/main/pyproject.toml)](pyproject.toml)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)](https://claude.com/claude-code)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License](https://img.shields.io/github/license/ccomkhj/product-demo)](LICENSE)

**Ship the release. Skip the screen recording.**

## What is this?

A [Claude Code](https://claude.com/claude-code) plugin. You describe what you shipped in one
sentence; it gives you back a **narrated, subtitled demo video** of your web app.

https://github.com/user-attachments/assets/2c0ee19e-20e3-4949-8748-e35e23421094

*This 61 s video came from one line:*

```
/product-demo:run record a sample video for https://www.korea.net -> https://www.korea.net/AboutKorea/OverviewofKorea (explain only 3 stories about Korea) -> https://www.korea.net/Events/Festivals (2 Festival worth trying if you visit Korea). Use the presenter avatar assets/avatars/huijo.png.
```

## How it works

1. **Ask:** it asks for anything missing (pages, URLs) and writes a script.
2. **Approve:** you read the script and say yes.
3. **Record:** it drives a real Chrome browser, voices the script for free with local
   [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), and lands every click on the word
   that names it. Want your own voice instead? On an Apple Silicon Mac, the first run offers to
   record a short sample once and clones it locally.
4. **Edit:** it cuts the dead time and burns in the subtitles.

## Install

In Claude Code:

```
/plugin marketplace add ccomkhj/product-demo
/plugin install product-demo@product-demo
```

Then let Claude set up the rest:

```
/product-demo:setup
```

It installs what is missing (it asks first), then asks about your voice, photo, subtitles and
video format. To install the tools yourself, see the [guide](docs/guide.md#install).

Update later by asking Claude to "update product-demo" ([how](#for-your-agent)).

## Use it

```
/product-demo:run We shipped CSV export on the Reports page. Show a customer how to export last month's report.
```

You get three files in `demos/<slug>/`:

| File | What |
|------|------|
| `<slug>.mp4` | The video |
| `<slug>.srt` | The subtitles |
| `transcript.md` | The script |

## What else you can do

- **Post-process a finished video** with `/product-demo:postprocessing`. Ask in plain words:
  speed up, trim, title card, logo watermark, music, translated subtitles, chapters, GIF,
  size cap for Slack. The original stays untouched. ([guide](docs/postprocessing.md))

  ```
  /product-demo:postprocessing csv-export: make it 1.25x and add our logo logo.png top-right
  ```

- **Explain a report as a video** with `/product-demo:report`. It rebuilds the report as a
  one-screen interactive page, where each step is a click on the thing it explains, and
  records that instead of scrolling through a document.

  ```
  /product-demo:report docs/auth-design.md for engineers who have not read the PR
  ```

  Ask for **3D** when the subject has depth (layers, parts, a place). With the video you also get a
  **tour**: the same page as one HTML file that plays the narration, and lets the viewer stop,
  look around, click a part to hear about it and answer a question.

- **Share it on Loom** with `/product-demo:loom`. It uploads the video to your Loom library
  and gives you the link (uploading a file needs a Loom Business plan).

  ```
  /product-demo:loom csv-export
  ```

- **See or change your settings** with `/product-demo:setup`, or say what you want:
  `/product-demo:setup change my voice`.
- **Go deeper:** voices, presenter bubble, preflight checks and internals are in the
  [guide](docs/guide.md).

## For your agent

Give Claude this page's link and say "set this up for me". Agent, the flow is:

1. **Install:** `claude plugin marketplace add ccomkhj/product-demo`, then
   `claude plugin install product-demo@product-demo`. Ask the user to restart Claude Code.
2. **Set up:** follow [`skills/setup/SKILL.md`](skills/setup/SKILL.md) (`/product-demo:setup`).
3. **Make a demo:** follow [`skills/run/SKILL.md`](skills/run/SKILL.md) (`/product-demo:run <what to show>`).
4. **Edit a finished video:** follow [`skills/postprocessing/SKILL.md`](skills/postprocessing/SKILL.md)
   (`/product-demo:postprocessing`).
5. **Share it on Loom:** follow [`skills/loom/SKILL.md`](skills/loom/SKILL.md) (`/product-demo:loom`).
6. **Update:** `claude plugin marketplace update product-demo`, then
   `claude plugin update product-demo@product-demo`. Ask the user to restart Claude Code.

## License

[Apache-2.0](LICENSE). Use, change, republish and sell it; keep the [`NOTICE`](NOTICE) file.
