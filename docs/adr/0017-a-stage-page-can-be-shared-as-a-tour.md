# 0017: A stage page can be shared as a narrated tour

Status: accepted (2026-12-24). Takes up an option ADR-0014 left open.

## Context

A video is passive: the viewer can't stop it to ask about a part, or look at it from another side.
ADR-0014 rejected a page that plays its own tour because it needed a new player and a file harder
to share than an mp4. The stage page, its narration and the timing of every phrase now exist anyway.

## Decision

`scripts/tour.py` puts the narration and a small player into a copy of the stage page: one HTML file.
The voice moves the page. The viewer can pause, change chapter, click a part to hear about it, and
answer a question before the voice does.

- The tour is made **from** the video's spec, page and audio, never instead of the video. One script
  serves both, so they can't say different things.
- Phrase times come from `narration.py`, like the video's subtitles and actions (ADR-0002).
- The player only knows a page by its hashes, `data-go` and `data-part`, so it works on flat pages too.
- The recorded page never contains the player. Its bar uses the band the video keeps for subtitles.

## Consequences

`demo.json` gains fields only a tour reads: an action's `state` and `part`, a scene's `ask`, and
`asides`. `tts.py` speaks the asides too, so a tour costs extra narration but no extra recording.

The file holds the voice. Sharing it shares a recording of that voice, as the video does.
Some mail systems block HTML attachments; the mp4 stays the safe thing to send.
