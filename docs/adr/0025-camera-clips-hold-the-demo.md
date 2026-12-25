# 0025: Camera clips are recorded in a local page and hold the demo while they play

Status: accepted (2026-12-25)

## Context

A finished demo sometimes needs a word from a person: why a feature exists, what to watch out
for. The user wants to add their camera and voice in the middle of it, with subtitles, as easily
as with Loom. The agent works in a terminal and can't reach a camera.

## Decision

- **The studio** (`scripts/studio.py`, `studio.html`) is a page served from this computer to the
  user's own browser: play, Record, talk, Stop, Finish. It is what post-processing opens when the
  user names no edit.
- Everything it does ends up in the post recipe (`camera` and the existing keys). There is no
  second format and no second renderer: Finish runs `postprocess.py`'s code.
- **The demo waits while the user talks.** The picture holds its last frame and the narrator is
  silent. Talking over the running demo would put two voices and two subtitles on top of each
  other, and the narrator's subtitles are burned into the picture.
- A hold belongs to the frame before it. So whatever covers that frame (a redaction, a callout, a
  zoom) stays through the hold, and whatever starts at that moment starts after it.
- The hold and the voice are inserted right after the speed step, so the page's own steps see one
  video and the user's voice is never sped up. The bubble and the spoken subtitles are drawn after
  the zoom, because they belong to the video, not to the page.
- In the corner of the presenter's photo the camera takes exactly the photo's place.
- The words come from the Whisper model that already checks the narration, on this Mac.
  Elsewhere the user types them into the same field. Whisper gets no hint: given the demo's
  narration to learn its names, it put a narrated sentence into a clip that only said "ah". The
  agent corrects misheard names afterwards.

## Rejected

- **Local Note Taker** as the recogniser. It is very accurate, but its command line gives text
  without word times, and only people who installed that app would have it.
- **Recording inside the Chrome of the DevTools MCP.** It has its own profile, where the user has
  allowed nothing, and it closes with the session.
- **A native recorder with ffmpeg.** No preview, no picture to talk about, and macOS asks for the
  camera on behalf of the terminal.

## Consequences

- The port is fixed (47615), because the browser remembers a camera permission per address and
  port. A second studio at the same time gets another port and is asked again.
- A recording can't be made again, so Delete and Redo only change the recipe. Unused files stay in
  `demos/<slug>/camera/` until someone deletes them.
- The narrator's burned-in subtitle on the held frame is blurred and the spoken one is drawn over
  it. A demo composed with `--no-burn-subs` needs no blur and gets no burned-in words either.
- The studio plays the original video, so cuts, callouts and zooms show only after Finish.
