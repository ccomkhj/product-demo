# Contributing

Bug reports and pull requests are welcome.

## Report a bug

[Open an issue](https://github.com/ccomkhj/product-demo/issues/new) with what you typed, what you expected
and what you got. The most useful files are `demos/<slug>/demo.json`, `timeline.jsonl` and what
`compose.py` printed. Read them before you attach them: a demo can show private pages and names.

## Try a change

You need `uv`, Node 22 or newer, Chrome, and `ffmpeg` with `librsvg` for the video tests (`brew install ffmpeg
librsvg`). A test whose tool is missing is skipped, so look at what pytest says it skipped.

```
git clone https://github.com/ccomkhj/product-demo && cd product-demo
uv run pytest -ra
uv run ruff check . && uv run ruff format --check .
claude --plugin-dir .
```

The last line starts Claude Code with your copy of the plugin. The scripts use only Python's standard
library, so there is nothing else to install.

## Before you open a pull request

- **A change to what the video shows** (overlay, compose, a recipe): record a short demo with it and look at every
  sheet `scripts/check_video.py` writes. Tests don't see a ripple that is stuck on screen.
- **A change to scene checks, sign-in or phone scenes**: walk through [`tests/manual-acceptance.md`](tests/manual-acceptance.md).
- **A change to how reports are written** (`skills/report*/SKILL.md`, `references/stage-page.md`,
  `references/pr-report.md`): make one report from the same source, such as a merged pull request, once with `main` and once
  with your change, up to the cold read. Check that the new one still says what speaks against its claims. Tests don't
  read a script.
- **A design decision** gets a short record in [`docs/adr/`](docs/adr/).
- **Words** have one meaning here: [`GLOSSARY.md`](GLOSSARY.md). The [guide](docs/guide.md#layout) says what each file is for.
- Coding rules are in [`AGENTS.md`](AGENTS.md), for people and agents alike.
