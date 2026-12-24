# 0019: The page marks its own beats

Status: accepted (2026-12-24).

## Context

Every scene start, end and beat was a `mark.py` call from the shell, between the browser calls: about
30 of them in a normal demo. In three real report sessions the agent gave that up
and wrote its own page script to collect the times, a different one each time. In the one
that recorded the same six scenes both ways, the take went from 73 s to 39 s. One of the scripts saved a
file its own parser then misread.

## Decision

The overlay marks: `__demo.start`, `__demo.beat` and `__demo.end`. The page's clock is the one the sync
flash already uses (ADR-0004). The marks stay in the tab's `sessionStorage`, so they survive a page load
on the same site, and `mark.py add` moves them into the timeline once the take is over.

Marks this fast cut into effects that a shell call's delay used to let finish, and compose holds the last
frame before a cut until the voice catches up: a half-drawn ripple stayed on screen for seconds. So
`beat` and `end` wait for the last click's ripple, and `beat` clears the keycaps of the action before it.

## Consequences

- A click followed by another phrase within about 1.7 s makes that action late; compose prints it.
- Marks are kept per site. They are saved before a step that leaves it.
- `mark.py start`, `beat` and `end` remain for pages that block storage, and `rec_start` stays there.
