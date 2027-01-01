# product-demo

**Ship the release. Skip the screen recording.**

Type one sentence in [Claude Code](https://claude.com/claude-code), approve the script, and get a
**narrated, subtitled demo video** of your web app, clicked through in a real browser. Free and open source.

[![CI](https://github.com/ccomkhj/product-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/ccomkhj/product-demo/actions/workflows/ci.yml)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757)](https://claude.com/claude-code)
[![License](https://img.shields.io/github/license/ccomkhj/product-demo)](LICENSE)

[![A finished demo video comes apart in 3D into its page, cursor, presenter, subtitles and voice. When one sentence changes, only the voice and the subtitles are made again.](docs/media/report-3d.webp)](docs/media/report-3d.mp4?raw=true)

**Nobody recorded this.** The plugin made it, about itself. It has a voice too:
[download it with sound](docs/media/report-3d.mp4?raw=true) (1:04).

## Install

In Claude Code:

```
/plugin marketplace add ccomkhj/product-demo
/plugin install product-demo@product-demo
/product-demo:setup
```

Setup installs what is missing (it asks first), then asks about your voice, photo and subtitles. Then:

```
/product-demo:run We shipped CSV export on the Reports page. Show a customer how to export last month's report.
```

You get `<slug>.mp4`, `<slug>.srt` and `transcript.md`.

## How it works

[![One sentence becomes a voice. An agent clicks through the real site, the waiting is cut, and every action is placed on the word that names it.](docs/media/report-2d.webp)](docs/media/report-2d.mp4?raw=true)

The plugin made this one as well: [download it with sound](docs/media/report-2d.mp4?raw=true) (1:01).

1. **Ask:** it asks for anything missing, such as a page or an address, and writes a script.
2. **Approve:** you read the script and say yes. Nothing is recorded before that.
3. **Record:** it makes the voice, then clicks through your product in Chrome.
4. **Edit:** it cuts the waiting and places every action on the word that names it.

Change a sentence later and only the voice and the subtitles are made again. On the
[31-second demo of this repository](docs/sample/repo-tour.mp4?raw=true) that took 25 seconds, without
opening the browser.

## Show your app, or explain an idea

| | You type | You get |
|---|---|---|
| **Your app** | `/product-demo:run <what to show>` | Your real product, clicked through and explained |
| **An idea** | `/product-demo:report <file or topic>` | A report, a design or a pull request, rebuilt as one interactive page and recorded |

The two videos above explain an idea: one in 3D, one in 2D. `report` picks the figure from what your report
claims, and asks you when both would work. Or decide yourself:

| | [2D](docs/media/report-2d.mp4?raw=true) | [3D](docs/media/report-3d.mp4?raw=true) |
|---|---|---|
| **Shows best** | How much, how long, in which order; a diff, a log, a table | What lies in front of or inside what; how a thing comes apart; a place |
| **Try it on** | A benchmark, an incident, a pull request | A device, a stack of real layers, a floor plan |
| **You type** | `/product-demo:report-2d benchmark.md` | `/product-demo:report-3d how our camera module is built` |

A 3D report is presented by a **3D character** who talks and points at each part, and a 2D report by a **doodle**, a pen drawing of
you that does the same. `/product-demo:setup` lets you pick the character from [one of 30](assets/ready-made/choices.jpg), makes
either from one photo on your own computer, or switches them off.

With the video comes a **tour**: the same page as one HTML file that talks. Your viewer can stop it, click a
part to hear about it, and answer a question before the voice does.

## Questions people ask first

- **Whose voice is it?** A free one that runs on your computer
  ([Kokoro](https://huggingface.co/hexgrad/Kokoro-82M)), or a clone of yours, made on your Apple Silicon
  Mac from a short sample. The videos above use the author's cloned voice and a still photo.
- **Do I need an API key?** No. OpenAI and ElevenLabs voices are optional. Claude Code needs its usual plan.
- **Does it work on localhost, or behind a login?** Yes, it uses Chrome on your computer. You sign in by
  hand; it never asks for your password.
- **What do I need?** Claude Code, Chrome, Node, `ffmpeg` and `uv`. `/product-demo:setup` checks them.
- **Which computers?** It is made and tested on macOS. On Linux everything but the video steps is
  tested. Windows is untested.
- **Is my video uploaded anywhere?** No. It stays in `demos/<slug>/` until you share it.

## More

- **Explain something yourself**, like in Loom: `/product-demo:postprocessing csv-export` opens the demo in your
  browser. Press Record where it needs a word from you and talk; the demo waits. Your camera, voice and
  subtitles are in the video, and nothing leaves your computer.
  ([guide](docs/postprocessing.md#the-studio-add-your-camera-and-voice))
- **Edit a finished video** in plain words: speed, trims, blur a secret, zoom into a detail, title card,
  logo, music, translated subtitles, chapters, GIF, a size limit for Slack. The original stays untouched.
  ([guide](docs/postprocessing.md))

  ```
  /product-demo:postprocessing csv-export: make it 1.25x and add our logo logo.png top-right
  ```

- **Share it on Loom** with `/product-demo:loom csv-export` (uploading a file needs a Loom Business plan).
  Optional: connect Loom, and the upload needs no browser. Your Loom workspace must be linked to an Atlassian site.
  Run this in a terminal, restart Claude Code, then sign in with `/mcp`:

  ```
  claude mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v2/mcp
  ```

- **Change your settings** with `/product-demo:setup change my voice`.
- **Go deeper:** voices, presenter, checks and internals are in the [guide](docs/guide.md).
- **Found a bug, or want to help?** See [CONTRIBUTING](CONTRIBUTING.md).

If it saves you an evening, a star helps the next person find it.

## For your agent

Give Claude this page's link and say "set this up for me". Agent, the flow is:

1. **Install:** `claude plugin marketplace add ccomkhj/product-demo`, then
   `claude plugin install product-demo@product-demo`. Ask the user to restart Claude Code.
2. **Set up:** follow [`skills/setup/SKILL.md`](skills/setup/SKILL.md) (`/product-demo:setup`).
3. **Make a demo:** follow [`skills/run/SKILL.md`](skills/run/SKILL.md) (`/product-demo:run <what to show>`).
4. **Explain a report:** follow [`skills/report/SKILL.md`](skills/report/SKILL.md) (`/product-demo:report`).
5. **Edit a finished video:** follow [`skills/postprocessing/SKILL.md`](skills/postprocessing/SKILL.md)
   (`/product-demo:postprocessing`).
6. **Share it on Loom:** follow [`skills/loom/SKILL.md`](skills/loom/SKILL.md) (`/product-demo:loom`).
7. **Update:** `claude plugin marketplace update product-demo`, then
   `claude plugin update product-demo@product-demo`. Ask the user to restart Claude Code.

## License

[Apache-2.0](LICENSE). Use, change, republish and sell it; keep the [`NOTICE`](NOTICE) file.
