# 0016: 3D stage pages use three.js, not a game engine

Status: accepted (2026-12-24). Extends ADR-0014.

## Context

Some subjects have depth: layers, parts that come apart, a route through a place. A flat stage page
can only list them. The first idea was Godot, a game engine that exports to the web.

## Decision

A stage page may have a 3D figure, drawn by `assets/stage-3d.js` on a bundled subset of three.js.
The page declares parts and states; the module moves them. Each part carries a real HTML button,
so targets, ripples, keyboard use and the stage check work as on a flat page.

| | three.js | Godot web export |
|---|---|---|
| What the recorder sees | Buttons with names | One canvas; every target would need a mirrored button |
| What is shared | One HTML file; the library adds 0.6 MB | Several files that need a web server |
| Plugin users install | Nothing | Godot and its web export templates |
| Renderer | WebGL 2 | WebGL 2, Compatibility renderer only |

Recording was tested before anything was built: a full-window scene with shadows, 1486×836 on an
M4, reached 31 frames per second in the screencast with no gap over 35 ms while moving.

## Consequences

3D is a choice per report, for subjects that have depth. A demo of something already made in Godot is
a different job; `run` can record it like any web page once it has buttons to click.

The library is vendored, so a new version is a deliberate step: `tools/bundle-three.sh`.
Without WebGL the pins become a row of buttons, and the panel still tells the story.
