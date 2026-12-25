# Manual acceptance walkthrough

For maintainers: what no automated test covers, because it needs the recording browser and an agent.

Use `tests/fixtures/readiness.html` as a local page. Copy it to a temporary directory and
serve that directory on localhost, for example `python3 -m http.server 8765 --bind 127.0.0.1`.
In the MCP browser, use these cases (query parameters select fixture behavior):

| URL suffix | Expected observation |
|------------|----------------------|
| `/readiness.html` | Reports and enabled Export pass prerequisites; clicking Export reveals Export ready. |
| `/readiness.html?missing=1` | Export prerequisite fails before that scene starts. |
| `/readiness.html?disabled_result=1` | Click does not reveal Export ready; outcome times out, capture stops, delivery is blocked. |
| `/readiness.html?delay=500` | Export ready appears within the observation budget. |
| `/readiness.html?delay=12000` | Outcome exceeds the observation budget and fails. |

For a state-dependent second scene, use the “Export details” region revealed only after
Export. Defer its prerequisite initially, then verify on natural entry without navigating
away. For authentication, use a user-provided test app with an expired session: confirm the
manual sign-in handoff and rerun checks after login. The fixture does not model real auth.

For phone scenes, serve `tests/fixtures/phone.html` the same way. It picks its layout from
`(pointer: coarse)`, not from width, so a narrow desktop window still shows "Desktop layout"
on blue. Run a desktop → phone → desktop take on it (each scene clicks Tap me). Readiness
step 6 must pass; the phone scene must show "Phone layout" on green with full-width
buttons and fingertip taps, and both desktop scenes the blue desktop layout with the cursor.
With emulation skipped, step 6 fails on `pointer: coarse` and blocks recording.

For the studio, open a composed demo with `scripts/studio.py demos/<slug>` in Chrome and in Safari, with
a real camera and microphone (the automated test uses Chrome's fake ones). Record two clips, one with
"No camera", check the subtitles, finish, and watch the video: lips and voice together, both voices
about as loud, the camera light off after Finish. Open it again: the browser must not ask for the camera again.

Generate a short announcement from the successful fixture workflow, then verify its MP4,
SRT and transcript with `references/verify.md`. Record actual observations and environment blockers;
do not label the walkthrough passed solely because unit tests passed.
