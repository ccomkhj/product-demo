# 0013: Setup is its own skill

Status: accepted (2026-12-22). Amends ADR-0009 and ADR-0012.

## Context

Configure mode was a flag on the `run` skill. A user who isn't technical doesn't find a flag, and
the mode assumed that `uv` and `ffmpeg` were installed. Without them, the first command failed, or
a finished voice recording could not be saved.

## Decision

`/product-demo:setup` checks the tools, offers to install the missing ones, shows one status table
and interviews the user. `/product-demo:run --configure` opens the same skill, so the
instructions exist once.

A demo with no usable voice offers setup once, on every machine. Before, only a machine that
could clone a voice was asked. Declining saves the free voice, so the question doesn't return.

`scripts/setup_status.py` prints the table, so the agent doesn't compose it from JSON.

We rejected a settings web page. It would be a second way to change the same values, and it
could not start on a computer without `uv`. The recording page stays, because the microphone
needs a browser.

## Consequences

Setup asks nothing about purpose or length. The `run` interview already does. The plugin has one
more skill description in every session's context.
