# 0024: A re-take replaces scenes of the full take

Status: accepted (2026-12-19)

## Context

A take was one recording of every scene: `raw.mp4` plus the marks after the last
`rec_start`. One wrong click in scene 7 of 9 meant recording all nine again. That is slow,
it risks a new mistake in a scene that was fine, and sometimes it cannot be repeated
cleanly because earlier scenes change state in the product.

## Decision

- A demo folder holds a sequence of takes. Each `rec_start` in the timeline starts one,
  and each take has its own video file.
- A `rec_start` without `retake` is a **full take**, as before: its file is `raw.mp4` (or
  `--raw`), and everything before it in the timeline is ignored.
- A `rec_start` with `"retake": "FILE"` is a **re-take**. Its marks are recorded in FILE,
  named relative to the timeline's folder (a subfolder or an absolute path also works).
- Counting from the last full take, the newest take that marks a scene owns it, and
  compose cuts the scene from that take. A take with any mark for a scene (a start, a
  beat or an end) owns it.
- Compose fails closed. If the owner's marks for a scene are incomplete or wrong, compose
  stops and names the scene. It never falls back to an older recording of it. A file that
  a scene is cut from must exist, must not be the full take's file or another used take's
  file, and must show a sync flash when its `rec_start` has a `sync_ms`.
- Each take lines up on its own sync flash (ADR-0004), and each scene is placed in the
  viewport from its own take's pixel size (for a phone scene, with its own start mark's
  window, page and dpr, ADR-0011).
- A take that no scene is cut from is never opened. A re-take that marks nothing is
  ignored. A timeline may start with a re-take.
- `tts.py --scenes ID,ID` synthesises only the named scenes, so new wording for a re-taken
  scene leaves the other scenes' audio untouched.

## Why this shape

- **Takes stay whole files plus marks.** The alternative was to splice the re-taken scene
  into `raw.mp4` at record time. That re-encodes the full take on every fix, and a bad
  splice destroys a recording that `git` cannot restore (`demos/` is ignored). With whole
  files, going back is deleting lines from the timeline.
- **One timeline, not one per take.** The order of the `rec_start` lines already says
  which take is newest, and a full take already discards what came before it. A re-take is
  the same rule applied per scene.
- **The newest mark owns the scene, complete or not.** If ownership needed a complete
  scene, a re-take that failed half-way would silently compose the old, known-bad
  recording. A failed full take is discarded by the next `rec_start` without any
  clean-up, and a failed re-take is discarded the same way, by re-taking the scene again.

## Consequences

- A fix costs one scene's recording, and a new scene can be inserted without recording
  the others again.
- Compose cuts straight from one take to another. Nothing blends the join or detects a
  jump, so the recipe must restore the scene's entry state and end on the picture the next
  scene starts with, and verification must look at both joins. When that state cannot be
  reached again, only a full take will do.
- Compose does not notice that a kept scene no longer matches an edited spec.
- The edit map does not record takes. Post-processing works in final-video time and needs
  no source file.
- Superseded files stay in the folder until someone deletes them. There is no command to
  list or remove takes; deleting lines from the timeline by hand is enough.
- Compose scans one more file for a flash per re-take it cuts from.
