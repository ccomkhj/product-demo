# Product demo

Turns an interview into a narrated, subtitled screen recording of a web app, recorded live
by an agent and edited to fit its voice.

## Language

### Spec

**Demo spec**:
The `demo.json` holding a demo's purpose, settings and ordered scenes.
_Avoid_: config, script file

**Scene**:
One page-sized part of a demo with its own narration and actions.
_Avoid_: step, slide, segment

**Device**:
How a scene is recorded and framed: desktop (default) or phone. A scene's own `device`
wins over the demo's.
_Avoid_: mode, platform, form factor

**Action**:
One browser interaction in a scene: click, double-click, key, type, scroll, back or
upload (putting files into the page's file input).

**At phrase**:
Words in a scene's narration that an action starts on.
_Avoid_: cue, trigger

**Purpose**:
Feature announcement, customer tutorial, sales walkthrough or custom; picks the template.

**Prerequisites / Expected outcomes**:
Observable entry and success states checked before and after a scene.

**Stage page**:
A report rebuilt for recording: one screen, a few states held in the URL hash, each reached
by a click on the thing it explains. Lives at `demos/<slug>/page/index.html`; its rules are
in `references/stage-page.md`.
_Avoid_: slide, deck, interactive report

**Storyboard**:
The ordered scenes of a stage page, written before it: each a claim, its exhibit, the
reveal and the state it ends in.
_Avoid_: outline, script (that is the narration)

**Exhibit**:
The real thing on a stage page that proves a scene's claim: a diff hunk, an output, a measured
number, a quoted line, or a figure of how parts connect.
_Avoid_: evidence, illustration

**Reveal**:
The click on a stage page that brings a scene's exhibit up, made on its subject.
_Avoid_: next button, step trigger

**Stage check**:
The in-browser check (`assets/stage-check.js`) of the stage-page rules a browser can
measure, run at the recording size before a take.

**Figure**:
What a stage page shows next to its words, flat (2D) or in 3D. The report skill chooses which from the
storyboard's claims.
_Avoid_: diagram, 3D mode, game

**Figure module**:
The skill that builds one kind of figure, `skills/report-2d` or `skills/report-3d`. The report skill opens the
one it needs; everything both share is in `references/stage-page.md` and `assets/stage.js`.
_Avoid_: report type, template

**Part**:
A named thing in a figure that can be lit, pointed at and asked about.
_Avoid_: object, layer (unless the subject has layers)

**Pin**:
The button on a part of a 3D figure: what a click hits and a snapshot names.
_Avoid_: marker, hotspot

**Character**:
The 3D presenter of a 3D stage page, a person or not: talks, looks at the viewer and points at the pin the voice names.
Drawn by `assets/character.js`, on or off in the defaults.
_Avoid_: avatar, 3D avatar, mascot

**Doodle**:
The pen drawing of the user who presents a 2D stage page and does there what the character does on a 3D one. Measured from a
photo (`scripts/doodle_fit.py`), drawn by `assets/doodle.js`, on or off in the defaults.
_Avoid_: avatar, 2D character, cartoon (that is the character without a head)

**Look**:
The JSON the character or the doodle is built from. The character's has colours, shapes, hairstyle, and a head if one was made; the
doodle's has colours, beard, glasses, clothes and the measured face. Made from a photo of the user and kept in the registry; the
fields are in `scripts/character.py` and `scripts/doodle.py`.
_Avoid_: model, 3D scan, profile

**Portrait**:
The character's head as an anime drawing that an image model made of the user's photo (`scripts/portrait.py`), with patches for
shut eyes and a talking mouth (`assets/head-anime.js`).
_Avoid_: avatar, sprite, filter

**Fitted head**:
The character's head with the user's proportions, realistic: a face model bent until it matches a photo (`scripts/face_fit.py`,
`assets/head.js`). With neither this nor a portrait the character is a **cartoon**.
_Avoid_: scan, photo texture, face swap

**Ready-made character**:
A character that comes as a 3D file, one of the 30 in `assets/ready-made/` or the user's own, instead of being built from a
look. Picked, not made; the look stays saved beside it.
_Avoid_: avatar, mascot, VRM (that is the file format)

**Tour**:
A stage page with its narration and a player inside, as one HTML file (`<slug>-tour.html`), made by
`scripts/tour.py` for a viewer to listen to and interrupt.
_Avoid_: interactive video, player (that is the bar)

**Aside**:
What a tour says about one part when the viewer clicks it, outside the scenes.

**Script approval**:
The user's sign-off on the scene titles and narration before any audio or recording.

### Recording

**Take**:
One recording attempt: one video file plus its marks in the timeline, from a `rec_start`
to the next. A full take records every scene into `raw.mp4` and discards the takes before it.

**Re-take**:
A take that records only some scenes again, into its own file, after a full take
(`rec_start --retake FILE`). Compose cuts each scene from the newest take that marks it
(ADR-0024).
_Avoid_: scene retry, patch, partial take

**Timeline**:
The marks (`rec_start`, scene start and end, beats) linking a demo's takes to the spec.

**Beat**:
A mark right before an action that has an at phrase. The page makes it (ADR-0019).

**Sync flash**:
The magenta flash that lines the timeline up with video time.

**Overlay**:
The injected layer that draws the cursor, ripples, keycaps and badges.
_Avoid_: HUD, annotations

**Readiness**:
Local preflight plus browser checks before recording, recorded in `readiness.md`.

### Edit and voice

**Compose**:
Cutting each scene from its take, dropping frozen frames, fitting it to its narration and
burning in subtitles.

**Film**:
Drawing a page the character or the doodle presents frame by frame against its narration, inside compose. Such a page has no take.
_Avoid_: render, record

**Phone frame**:
The generic rounded device outline compose draws around a phone scene's page, centred on
the `phone.background` backdrop above the subtitle band, and where a phone scene's page
goes in it (crop, size, refusals). No brand's device art. Owned by `scripts/phone_frame.py`.
_Avoid_: mockup, bezel (for the whole frame), device skin

**Fit**:
How compose matches a scene to its narration: hold, speed-up or pad.

**Edit map**:
The `<slug>.editmap.json` compose writes next to the video: total length, each scene's
start and end, its device (missing: desktop), its actions, with the start of those compose
knows, and whether the subtitles are burned in (missing: burned). Post-processing's only
link to the demo's structure; owned by `scripts/edit_map.py`.

**Click sound**:
The short sound post-processing plays when each click, double-click, field click (type) and upload
lands: one cursor glide after its start in the edit map, or at once in a film, which has no cursor.

**Post recipe**:
The `post.json` in a demo folder: one optional key per post-processing operation (trim,
speed, exports, ...), times against the source video or a scene.
_Avoid_: edit config, post config

**Studio**:
The page post-processing opens in the user's browser to add camera clips and finish the video
(`scripts/studio.py`).
_Avoid_: editor, recorder (that is for an own voice), Loom (that is the upload)

**Camera clip**:
The user's own explanation in a finished demo: their camera, voice and subtitles at one moment
(recipe key `camera`, ADR-0025).
_Avoid_: take, insert, talking head

**Camera hold**:
The stretch of the output in which the demo's picture stands still for a camera clip.
_Avoid_: pause (that is the narrator's), freeze, hold alone (that is a fit)

**Post plan**:
What post-processing builds from the post recipe, the source's length, cues and edit map:
the time map, retimed cues, warnings and the steps in their fixed order.

**Time map**:
Source time to output time: the kept ranges after trim and cuts, then the speed, then the holds
of camera clips, then a title card's offset.

**Subtitle band**:
The bottom 20% of the frame, where burned-in subtitles sit. A callout there warns only
when the edit map says the subtitles are burned in (missing: burned).

**Registry**:
The per-user `~/.config/product-demo/config.json` (under `$XDG_CONFIG_HOME` when set)
holding the own voices, `own_photo` and the defaults; an old `.voices/` one is copied there once.
ai-tutor reads it live too and keeps its lesson-only settings under `plugins.ai-tutor`.
_Avoid_: profile config

**Own voice**:
A recording the user registered under a name and in one language, cloned by the qwen3
backend. A user can have several; a spec selects one with `voice.profile`.
_Avoid_: custom voice

**Voice selection**:
How `own_voice.py --status` settles the voice from the saved default, the usable own voices
and the narration's language, or returns choices for the user.
_Avoid_: voice detection

**Presenter**:
On 2D pages and web apps, the round photo bubble in a corner whose halo glows with the voice (spec field `avatar`).
_Avoid_: avatar (outside the field), talking head

**Defaults**:
Saved settings written by the setup skill.
_Avoid_: preferences, profile settings
