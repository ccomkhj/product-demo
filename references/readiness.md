# Recording readiness

Readiness has three separate parts: local tools, the live browser entry state, and the
result of each recorded scene. The Python command covers only the first part. Browser
checks are agent instructions using the existing Chrome MCP tools, not Python automation.

## Local checks

After script approval and before TTS:

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/preflight.py demos/<slug>/demo.json
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/preflight.py demos/<slug>/demo.json --json
```

Use `--backend say|kokoro|openai|elevenlabs|qwen3` when overriding the spec, and carry that choice
to TTS. Use `--burn-subs` or `--no-burn-subs` when explicitly selecting a subtitle policy,
and carry it to compose. Defaults match the existing scripts.

The command checks the spec, ffmpeg/ffprobe, writable output directory, chosen voice
backend configuration, and subtitle renderer. Probes time out after 10 seconds. It never
installs dependencies, synthesizes speech, downloads models, or contacts voice services.
A configured API key does not prove remote validity or available credit. Kokoro dependency,
model and voice availability are ultimately verified by synthesis. Missing subtitle support
warns by default (SRT remains available), blocks explicit `--burn-subs`, and does not block
`--no-burn-subs`.

Exit codes: **0** no local blockers (warnings may remain), **1** blockers, **2** CLI usage
error. JSON contains `schema_version`, `scope: "local"`, `ready`, `selected_backend`, and
`checks` with `id`, `status`, `message`, and `remedy`. Local `ready` never certifies a browser.

After TTS, run again with the same options and measured durations:

```bash
uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/preflight.py demos/<slug>/demo.json --durations demos/<slug>/audio/durations.json
```

Every current scene needs a positive finite duration; extra scene entries are ignored.
A scene longer than 1 s per narration word plus 3 s fails `pace` (normal speech is about
0.3–0.5 s per word): resynthesize with the same wording rather than shortening it.
Narration exceeding `target_duration_s` by more than 10% warns without blocking. No target
means report the measurement without inventing one. The final video can be longer because
compose pads scenes. Propose a shorter script when needed; get approval for changed wording
and regenerate TTS. Do not silently cut text or accelerate speech.

## Browser entry checks

1. Discover the Chrome MCP tools in `mcp-recipes.md`. Confirm navigation, snapshots, input,
   evaluation, resizing, and screencast start/stop are available. Tool availability is not
   proof that recording will succeed. Missing tools block the browser workflow.
   If the chrome-devtools tools are missing or failed to connect (e.g. `CONNECTION_CLOSED`),
   compare `node --version` with `npm view chrome-devtools-mcp engines`; upgrade Node, make
   it the default (`nvm alias default …`), and restart Claude Code.
2. Open the demo's own tab (`mcp-recipes.md`, "Recording start and stop", step 1); never
   navigate a tab the user had open. Check independently accessible
   scene entry pages with navigation and fresh snapshots. Do not submit forms or rehearse
   actions that change state. A browser error page, login redirect, or ambiguous page does
   not count as successful access.
3. For `login: true`, verify the existing session using the page's intended content and
   declared prerequisites. If signed out, ask for manual login, wait for confirmation,
   then verify again. Never collect credentials or record the login process.
   A signed-in window also runs the user's extensions. A password manager covers login, key and
   secret fields with its own pop-ups, and one of those spoils a take. After focusing such a field, take a
   screenshot. When something that isn't the app shows, ask the user to pause that extension for
   the site, rather than removing its elements during the take.
4. Defer scene checks that depend on an earlier action or transient state. Mark them
   **deferred**, not passed. Check them when the scene is reached naturally during the take.
   If dependencies are unclear, resolve the starting-state question before recording.
5. Use the resize and actual `innerWidth`/`innerHeight` recipe in `mcp-recipes.md`. Preserve
   the requested aspect ratio and restore the first scene's entry state before capture.
   If inspection altered history needed by a Back action, reestablish that entry history
   before starting; do not assume inspecting later pages was harmless.
6. If any scene is a phone scene, run the phone switch from `mcp-recipes.md` (Phone scenes)
   once on the first phone scene's page, then check both:
   - `evaluate_script({ pageId, function: "() => [innerWidth, innerHeight]" })` gives the
     phone width and `H` (the smaller of the phone height and the window height `resize_page`
     got). Anything else, such as the desktop width, means emulation didn't apply.
   - `evaluate_script({ pageId, function: "() => matchMedia('(pointer: coarse)').matches" })`
     is `true`. With `false`, the app renders its desktop layout.
   Take a screenshot and confirm the page shows its phone layout. Record the size got
   (and the window size, if it differs) and the coarse result. A mismatch blocks recording:
   don't start the screencast. Then switch back to desktop and check `[innerWidth,
   innerHeight]` is the desktop size again, before restoring the first scene's entry state.

## Scene conditions

Scene `prerequisites` run immediately before the start marker, and `expected_outcomes`
run after the last action but before the end marker. Missing/empty lists mean “not
declared”; they do not certify a business result. Check every declared condition.

- **`visible_text`**: confirm its text is actually visible on the current page. Use a fresh
  snapshot and, if visibility is uncertain, inspect a screenshot or element visibility.
  A string in hidden DOM content does not pass. For delayed content use `wait_for` followed
  by fresh evidence.
- **`visible_target`**: resolve the natural-language target from a fresh snapshot. Confirm
  visibility, uniqueness and any stated enabled/disabled state. Never reuse an old UID.
  An ambiguous match is unresolved, not passed.

Use a **10-second total observation budget per condition**, including retries. Tool-call
latency can add overhead; do not reset the budget on each snapshot. A missing condition
at the deadline is failed. Do not click or type to make a prerequisite pass. Record
intermediate states as separate scenes when they need their own outcomes.

If a condition fails or remains unresolved during recording, stop the screencast, retain
raw video/timeline and brief evidence, and report the scene and condition. Do not mark that
scene complete, compose the take, or deliver an old final video as its output. If stopping
fails, report that capture may still be active and retry stop in the same session. After
correction, record again: a re-take of the failed scenes when
`${CLAUDE_PLUGIN_ROOT}/skills/run/SKILL.md` (Re-running) says one will do, a full re-record
otherwise. Before a full re-record, keep the failed recording
(`mv demos/<slug>/raw.mp4 demos/<slug>/failed-<n>.mp4`), because the next full take overwrites it.
Before a re-take, leave `raw.mp4` where it is: the kept scenes are cut from it. Recheck
prerequisites for the new take.

A re-take needs its own evidence, for the scenes it records and for nothing else:

- Each re-taken scene's `prerequisites` and `expected_outcomes`, checked again in the
  re-take. A pass from an earlier take does not carry over.
- **Entry:** before the start mark, the page shows what the scene started on in the take
  it replaces (for a new scene, what the scene before it ends on).
- **Exit:** before the end mark, the page shows what the next scene starts on.

Scenes the re-take does not mark keep the evidence of the take they are cut from.

## Per-demo evidence

Write `demos/<slug>/readiness.md` for each run, identifying the take by its `rec_start`
marker once recording begins. A re-take appends its own `Run:` block under the earlier
ones, with `re-take: <rec_start t_ms>, <FILE>`, the scenes it records, their condition
rows and an `<scene>.entry` and `<scene>.exit` row each; it never edits an earlier
block. Refresh results rather than trusting an old report. Record
short observations, not credentials, cookies, full snapshots, or customer data.

```markdown
# Readiness — <demo slug>

Run: <timestamp>; take: <rec_start t_ms, or not started>
Local checks: <ready/blocked, selected backend, warnings and remedies>
Narration: <measured seconds, target if any, accepted overrun if applicable>
Browser: <selected page, entry access, auth evidence, actual viewport>
Phone: <none, or asked 390x844, got page 390x836 (window 500x836), pointer: coarse true>

| Condition | Status | Evidence |
|-----------|--------|----------|
| export.prerequisites.1 | pass | Reports heading visible |
| export.prerequisites.2 | pass | One visible enabled Export button |
| export.expected_outcomes.1 | deferred | Evaluate after action |

Capture: <not started/active/stopped/stop failed>
Delivery: <blocked until all declared checks pass / ready for visual verification>
```

Statuses are `pass`, `fail`, `unresolved`, `deferred`, or `not declared`. Convert deferred
conditions to actual results when reached. Delivery is ready only when every scene's
conditions passed in the take compose cuts it from. Readiness complements the frame, duration and
sync checks in `verify.md`; it does not replace them.
