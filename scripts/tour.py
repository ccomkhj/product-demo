#!/usr/bin/env python3
"""Turn a stage page and its narration into one HTML file a viewer can listen to and interrupt.

Usage:
    uv run python scripts/tour.py demos/<slug> [--out FILE]

Reads demos/<slug>/demo.json, page/index.html and audio/<id>.wav (tts.py), and writes
demos/<slug>/<slug>-tour.html: the page with its voice, subtitles, chapters, questions and
asides inside. It opens from disk, so it can be mailed or put on any web server.

Stdlib only; needs ffmpeg on PATH.
"""

import argparse
import base64
import json
import math
import re
import sys
import tempfile
import wave
from pathlib import Path

import demo_paths
import proc
from avatar import mouth_levels, read_wav
from demo_spec import SpecError, load_spec, spoken_parts
from narration import Narration
from stage_page import ASSETS, script_text
from tts import SAMPLE_RATE

LEAD_S = 0.55  # the character's arm needs this long, so it points when the word is said
VOICE_FPS = 30  # how often a page hears how loud the voice is
GAP_S = 0.45  # a breath between scenes, which run on without one in the voice files
DEFAULT_MISS = "Not that one. Try another."


class TourError(RuntimeError):
    """Raised when a page, spec and narration don't make a tour."""


def plan(spec, seconds):
    """When everything happens, in seconds of the joined narration: scenes in order, then asides.

    ``seconds`` maps each scene and aside id to its audio length. A scene starts from the view
    in its ``url`` and moves to a click's ``state`` when the voice reaches the click's ``at``.
    """
    starts, clock = {}, 0.0
    for part in spoken_parts(spec):
        starts[part["id"]] = clock
        clock += seconds[part["id"]] + GAP_S

    scenes = plan_scenes(spec, starts, seconds)
    for scene in scenes:
        # An arm that is already on its way would give the answer away. (A film asks nothing.)
        asked = scene.get("ask", {}).get("t", math.inf)
        for move in scene["moves"]:
            if move["t"] >= asked:
                move["aim"] = max(move["aim"], asked)
    asides = {}
    for aside in spec.get("asides", []):
        start, length = starts[aside["id"]], seconds[aside["id"]]
        asides[aside["part"]] = {
            "start": round(start, 3),
            "end": round(start + length, 3),
            "state": aside["state"],
            "cues": _cues(aside, start, length),
        }
    return {"title": spec.get("title", ""), "scenes": scenes, "asides": asides}


def plan_scenes(spec, starts, seconds):
    """What the page does in each scene; a tour and a film differ only in where the scenes start."""
    scenes, view = [], None
    for scene in spec["scenes"]:
        start, length = starts[scene["id"]], seconds[scene["id"]]
        state = _hash(scene)
        if view is not None and state != view:
            raise TourError(
                f"scene '{scene['id']}' starts at #{state}, but the scene before it ends at #{view}"
            )
        moves = _moves(scene, start, length)
        view = next((move["state"] for move in reversed(moves) if "state" in move), state)
        planned = {
            "id": scene["id"],
            "title": scene.get("title") or scene["id"],
            "start": round(start, 3),
            "end": round(start + length, 3),
            "state": state,
            "moves": moves,
            "cues": _cues(scene, start, length),
        }
        if "ask" in scene:
            ask = scene["ask"]
            planned["ask"] = {
                "t": _when(scene, [ask["at"]], start, length)[0],
                "question": ask["question"],
                "answer": ask["answer"],
                "miss": ask.get("miss", DEFAULT_MISS),
            }
        scenes.append(planned)
    return scenes


def _hash(scene):
    state = scene["url"].partition("#")[2]
    if not state:
        raise TourError(f"scene '{scene['id']}': its url needs the page's hash, such as #step=0")
    return state


def _when(scene, phrases, start, length):
    shares = Narration(scene["narration"]).phrase_shares(phrases)
    return [round(start + length * share, 3) for share in shares]


def _cues(part, start, length):
    return [
        {"start": round(start + length * begin, 3), "text": text}
        for begin, _, text in Narration(part["narration"]).cue_shares()
    ]


def _moves(scene, start, length):
    """The scene's actions as the page can replay them: views to show and parts to point out."""
    actions = scene.get("actions", [])
    for action in actions:
        if action["type"] == "click" and "at" not in action:
            raise TourError(
                f"scene '{scene['id']}': the click on {action.get('target')!r} needs an 'at', "
                "the phrase it happens on"
            )
    anchored = [action for action in actions if "at" in action]
    times = _when(scene, [action["at"] for action in anchored], start, length)
    moves = []
    for action, when in zip(anchored, times):
        if action["type"] == "click" and not action.get("state"):
            raise TourError(
                f"scene '{scene['id']}': the click on {action.get('target')!r} needs a 'state', "
                "the hash it leads to"
            )
        aim = round(max(start, when - LEAD_S), 3)
        words = action.get("target", "")
        moves += [
            {"t": when, "aim": aim, key: action[key], "target": words}
            for key in ("state", "part")
            if key in action
        ]
    return moves


def check_views(tour, page):
    """A view the page lacks would silently show its first one; a part it lacks can't be clicked."""

    def check_part(part, where):
        # data-part in the markup of a flat page, or a key of stage3d's `pin` on a 3D one.
        name = re.escape(part)
        if not re.search(rf"""data-part=["']{name}["']|\b{name}["']?\s*:\s*\{{""", page):
            raise TourError(f"{where}: the page has no part '{part}'")

    listed = re.search(r'<body[^>]*\sdata-states="([^"]*)"', page)
    known = set(listed[1].split()) if listed else set()
    for scene in tour["scenes"]:
        for state in [scene["state"], *(m["state"] for m in scene["moves"] if "state" in m)]:
            if state not in known:
                raise TourError(f"scene '{scene['id']}': the page has no state #{state}")
        for part in [
            *(m["part"] for m in scene["moves"] if "part" in m),
            *scene.get("ask", {}).get("answer", []),
        ]:
            check_part(part, f"scene '{scene['id']}'")
    for part, aside in tour["asides"].items():
        if aside["state"] not in known:
            raise TourError(f"aside on '{part}': the page has no state #{aside['state']}")
        check_part(part, f"aside on '{part}'")


def join_audio(ids, audio_dir, out):
    """Write the parts end to end with a gap after each; return each one's length in seconds,
    and how far a mouth opens on each frame of the whole."""
    seconds = {}
    with tempfile.TemporaryDirectory(prefix="tour-") as tmp:
        joined = Path(tmp) / "joined.wav"
        with wave.open(str(joined), "wb") as target:
            target.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for part in ids:
                path = Path(audio_dir) / f"{part}.wav"
                try:
                    with wave.open(str(path), "rb") as source:
                        if source.getparams()[:3] != (1, 2, SAMPLE_RATE):
                            raise TourError(f"{path} is not from tts.py; run it again")
                        frames = source.getnframes()
                        target.writeframes(source.readframes(frames))
                except (OSError, EOFError, wave.Error) as exc:
                    raise TourError(f"cannot read {path}: {exc}; run tts.py first") from exc
                seconds[part] = frames / SAMPLE_RATE
                target.writeframes(bytes(2 * round(GAP_S * SAMPLE_RATE)))
        proc.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(joined), "-c:a", "aac", "-b:a", "80k"]
            + ["-movflags", "+faststart", str(out)],
            error=TourError,
        )
        voice = mouth_levels(*read_wav(joined), VOICE_FPS)
    return seconds, voice


def assemble(page, tour, audio):
    """The page with the player at its end; the page itself is left as it was recorded."""
    head, body = page.rfind("</head>"), page.rfind("</body>")
    if head < 0 or body < 0:
        raise TourError("the page needs a closing </head> and </body>")
    style = f"<style>\n{(ASSETS / 'tour-player.css').read_text(encoding='utf-8')}\n</style>\n"
    data = json.dumps(tour, ensure_ascii=False).replace("</", "<\\/")
    player = script_text((ASSETS / "tour-player.js").read_text(encoding="utf-8"))
    return (
        page[:head]
        + style
        + page[head:body]
        + f'<script type="application/json" id="tour-data">{data}</script>\n'
        + f'<script type="text/plain" id="tour-audio">{base64.b64encode(audio).decode()}</script>\n'
        + f"<script>\n{player}\n</script>\n"
        + page[body:]
    )


def build(demo_dir, out=None):
    spec = load_spec(demo_paths.spec(demo_dir))
    source = demo_paths.page(demo_dir)
    try:
        page = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise TourError(f"cannot read the stage page {source}: {exc.strerror}") from exc
    ids = [part["id"] for part in spoken_parts(spec)]
    with tempfile.TemporaryDirectory(prefix="tour-") as tmp:
        sound = Path(tmp) / "tour.m4a"
        seconds, voice = join_audio(ids, demo_paths.audio_dir(demo_dir), sound)
        tour = {**plan(spec, seconds), "fps": VOICE_FPS, "voice": voice}
        check_views(tour, page)
        html = assemble(page, tour, sound.read_bytes())
    out = out or demo_paths.tour(demo_dir)
    out.write_text(html, encoding="utf-8")
    return out, tour


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("demo_dir", type=Path, help="the demo folder, demos/<slug>")
    parser.add_argument("--out", type=Path, help="default: demos/<slug>/<slug>-tour.html")
    args = parser.parse_args(argv)
    try:
        out, tour = build(args.demo_dir, args.out)
    except (TourError, SpecError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for scene in tour["scenes"]:
        moves = ", ".join(f"{m.get('state') or m['part']} {m['t']:.1f}s" for m in scene["moves"])
        print(f"{scene['id']}\t{scene['start']:.1f}-{scene['end']:.1f}s\t{moves}")
    print(f"tour\t{out}\t{out.stat().st_size / 1e6:.1f} MB\t{len(tour['asides'])} asides")
    return 0


if __name__ == "__main__":
    sys.exit(main())
