# 0020: A report video keeps its picture moving, and is read cold before it is voiced

Status: accepted (2026-12-24)

## Context

Three real reports, recorded with this plugin and then made again from the same material:

| | Before | After |
|---|---|---|
| Length | 131 s, 178 s, 166 s | 97 s, 93 s, 98 s |
| Words | 354, 494, 456 | 250, 250, 245 |
| Longest time the picture stands still | 13 s, 33 s, 28 s | 8 s, 8 s, 8 s |

The long ones were not slow to speak (all six run at 150 to 170 words a minute). They told more than they
showed: a picture stood while the voice went through three more facts.

A viewer who saw only the pictures and the narration found what the author could not: a number the
argument needed but nobody said, a path drawn through a door that should have stopped it, a list whose
entries all carried the same label. Each fix changed the script, and one narration takes minutes to voice.

## Decision

- **At most 15 seconds without a new picture, and 250 words in all.** `preflight.py` estimates the first from
  the script, before a word is voiced, and measures it once there is audio. It warns; it does not stop.
- **The cold read comes before the voice.** It can't find what was left out, so what speaks against a claim is
  written into the report first and said in the last scene. The first short versions were too rosy: they had lost it.
- **`check_page.mjs` opens the page in its own headless Chrome.** One command pictures every state, so the
  recording browser stays free, and the reader gets the same sheets the author looked at.
- **A stage page is recorded in one call** (`__demo.play`), so a page that changes after a take costs seconds
  to record again. This made it cheap to act on what the first recording showed.

## Consequences

- `__demo.play` clicks with the page's own events. It is for pages we wrote; an app is still clicked for real,
  because its reaction to real input is what the demo is about.
- The limits are for a report. An app demo has motion of its own, so there the warning is a hint.
- A report with more to say than 250 words is two videos, or a video and the page as a tour (ADR-0017).
