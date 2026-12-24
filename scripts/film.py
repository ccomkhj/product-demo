"""Film a 3D page whose character presents it, frame by frame, against the finished narration (stdlib).

A recording runs in real time, so a mouth could never be kept on the voice. Here the page's clock
is ours (assets/film.js): each frame of the video is drawn for its own moment, however long that
takes, and every action happens on its word. Nothing is clicked by an agent, so there is no take to
repeat; compose.py films such a page by itself.

Several browsers draw a part of the video each. Needs Node, Chrome and ffmpeg.
"""

import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from avatar import X264, mouth_levels, read_wav
from edit_plan import FPS
from stage_page import ASSETS, script_text
from tour import check_views, plan_scenes

SCRIPTS = Path(__file__).resolve().parent
MOST_BROWSERS = 4  # each keeps a core and the graphics card busy
FEWEST_FRAMES = 60  # a browser for less than this takes longer to start than to draw


class FilmError(RuntimeError):
    """Raised when the page can't be filmed."""


def check_actions(spec):
    """A film has no cursor or keyboard, so an action it can't show must stop it, not go missing."""
    for scene in spec["scenes"]:
        for action in scene.get("actions", []):
            shown = action["type"] in ("click", "point") and "at" in action
            if action["type"] != "wait" and not (shown and ("state" in action or "part" in action)):
                what = action.get("target") or action.get("key") or ""
                raise FilmError(
                    f"scene '{scene['id']}': a film can't show the action {action['type']} {what!r}; "
                    "it shows a click or point with an 'at' and a 'state' or 'part'"
                )


def direct(page, spec, plan, audio):
    """The page with its clock and its directions inside."""
    check_actions(spec)
    starts = {scene.id: scene.offset_s for scene in plan.scenes}
    seconds = {scene.id: scene.audio_s for scene in plan.scenes}
    scenes = plan_scenes(spec, starts, seconds)
    check_views({"scenes": scenes, "asides": {}}, page)
    directions = {"fps": FPS, "scenes": scenes, "voice": mouth_levels(*read_wav(audio), FPS)}
    data = json.dumps(directions, ensure_ascii=False).replace("</", "<\\/")
    director = script_text((ASSETS / "film.js").read_text(encoding="utf-8"))
    head, opened, body = page.partition("<head>")
    if not opened:
        raise FilmError("the page needs a <head>")
    return (
        f'{head}{opened}<script type="application/json" id="film-data">{data}</script>\n'
        f"<script>\n{director}\n</script>\n{body}"
    )


def shares(frames, browsers=None):
    """[(first frame, frame after the last)], one share for each browser."""
    browsers = browsers or min(MOST_BROWSERS, max(1, (os.cpu_count() or 2) // 2))
    count = max(1, min(browsers, frames // FEWEST_FRAMES))
    cuts = [round(frames * index / count) for index in range(count + 1)]
    return list(zip(cuts, cuts[1:]))


def film(page, spec, plan, audio, viewport, work_dir):
    """Draw every frame of ``plan``; return the silent clips in order and the character's width in
    pixels, which subtitles keep clear of."""
    source = Path(work_dir) / "film.html"
    source.write_text(direct(page, spec, plan, audio), encoding="utf-8")
    parts = shares(sum(scene.frames for scene in plan.scenes))
    clips = [Path(work_dir) / f"film-{index}.mp4" for index in range(len(parts))]
    with ThreadPoolExecutor(len(parts)) as pool:
        widths = list(
            pool.map(lambda part, clip: _shoot(source, part, viewport, clip), parts, clips)
        )
    return clips, widths[0]


def _shoot(source, part, viewport, clip):
    size = f"{viewport[0]}x{viewport[1]}"
    camera = ["node", str(SCRIPTS / "film.mjs"), str(source), size, *map(str, part)]
    encoder = [
        "ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS),
        "-c:v", "mjpeg", "-i", "-", "-vf", "scale=out_range=tv,format=yuv420p",
        "-an", "-r", str(FPS), *X264, str(clip),
    ]  # fmt: skip
    with tempfile.TemporaryFile("w+") as said, tempfile.TemporaryFile("w+") as complained:
        try:
            shooting = subprocess.Popen(camera, stdout=subprocess.PIPE, stderr=said)
            encoding = subprocess.Popen(encoder, stdin=shooting.stdout, stderr=complained)
        except FileNotFoundError as exc:
            raise FilmError(f"{exc.filename} not found on PATH") from exc
        shooting.stdout.close()  # so the camera hears it when the encoder dies
        encoded, shot = encoding.wait(), shooting.wait()
        for handle in (said, complained):
            handle.seek(0)
        words, reason = said.read().strip(), complained.read().strip()
        # When one of the two fails, the other fails after it, so the message carries both.
        if encoded or shot:
            raise FilmError(f"the page could not be filmed: {words}\n{reason}".strip())
    return int(words.splitlines()[-1])
