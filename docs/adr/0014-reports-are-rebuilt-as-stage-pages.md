# Reports are rebuilt as stage pages before recording

A report page written for reading was recorded as it stood: eight scenes of scrolling and
pointing over a 580-line document. The result ran 131 s with no clicks, text too small to
read at video size, and subtitles over the tables. Rebuilding the same content as one screen
with six states, each reached by a click on the arrow it explains, gave a 99 s video with
six clicks and a clear subtitle band. So `/product-demo:report` rebuilds a report as a
**stage page** and hands a draft spec to `/product-demo:run`, instead of teaching `run` to
record long documents better.

## Considered options

- Recording the reading page with more `point` and `scroll` actions: the page still has
  nothing to reveal, so the cursor stays the only motion.
- Building reports inside `run`: every product demo would carry the page rules, and `run`'s
  rule against inventing pages would need an exception.
- A page that plays its own narrated tour, with no video: a new player to build and keep
  working, and a file that is harder to share than an mp4. Still open if video proves too
  passive.

## Consequences

The recorder's limits become page rules (`references/stage-page.md`), and the ones a
browser can measure are checked by `assets/stage-check.js` before a take. A stage page is a
second artifact next to the report it came from; the report stays the place to read the
full detail.
