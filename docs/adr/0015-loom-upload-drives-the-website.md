# 0015: The Loom upload drives Loom's website

Status: superseded by ADR-0029 (2027-01-01), accepted 2026-12-22. The website stays as the fallback.

## Context

A finished demo is a local `.mp4`. Sharing it means sending a file. Users asked for a Loom
link instead. Loom publishes SDKs to record and to embed, but no API to upload a file.

## Decision

`/product-demo:loom` uploads through loom.com in the Chrome DevTools MCP browser, which the
plugin already needs for recording. The skill is instructions only: no script, no token, no
new dependency. The user signs in to Loom in that browser once. The skill waits for that
sign-in and carries on, so the user never has to come back and say they are done.

We rejected an unofficial upload endpoint: it needs a session cookie handed to a script and
breaks without notice.

## Consequences

The skill finds Loom's buttons by label from a page snapshot, so a Loom redesign can need a
wording change in the skill. Uploading a file needs a Loom Business plan; the skill stops with
that message on other plans.
