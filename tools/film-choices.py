"""Rebuilds assets/ready-made/choices.jpg and choices.mp4: every ready-made character talking and pointing, with its number.

Run it only after a change of characters.json, or of how a ready-made character moves:
    uv run python tools/film-choices.py FOLDER_FOR_DOWNLOADS
Needs Node, Chrome, ffmpeg and rsvg-convert. The voice is a made-up hum and the film is silent.
"""

import html
import math
import struct
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import character  # noqa: E402
import film  # noqa: E402
import ready_made  # noqa: E402
import stage_page  # noqa: E402
from edit_plan import FPS, film_plan  # noqa: E402

SECONDS, RATE = 4.5, 48000
SPEECH = "one two three four look at this part over there now"
SPEC = {
    "scenes": [
        {
            "id": "talk",
            "url": "file:///index.html#step=0",
            "narration": SPEECH,
            "actions": [
                {"type": "point", "target": "the Store pin", "at": "look", "part": "store"}
            ],
        }
    ]
}
SIZE = (1280, 720)
CROP = "374:427:906:293"  # where the character stands
TILE, COLUMNS = (280, 320), 6
STILL_S = 0.67  # everybody has an open mouth and both hands in view
# Larger than on a page, because each gets only a small tile.
ALONE = """<style>.stage3d, .panel { opacity: 0 !important; }
.demo-character { width: 17vw; height: 57vh; }</style>"""


def run(*command):
    subprocess.run([str(part) for part in command], check=True)


def hum(path):
    """Loud and quiet about four times a second, like syllables, with a pause in the middle."""
    samples = []
    for i in range(int(SECONDS * RATE)):
        t = i / RATE
        loud = 0 if 1.7 < t < 1.95 else max(0.0, math.sin(2 * math.pi * 2.1 * t + 0.4)) ** 0.6
        samples.append(int(12000 * loud * math.sin(2 * math.pi * 160 * t)))
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def numbers(entries, path):
    width, height = TILE
    marks = []
    for i, entry in enumerate(entries):
        x, y = i % COLUMNS * width, i // COLUMNS * height
        marks.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="none" stroke="#ccc"/>'
            f'<rect x="{x + 8}" y="{y + 8}" width="{52 + 8.4 * len(entry["name"]):.0f}" height="34" '
            f'rx="17" fill="#1b1b1f"/>'
            f'<text x="{x + 20}" y="{y + 32}" font-size="20" font-weight="700" fill="#fff">{i + 1}'
            f'<tspan x="{x + 48}" font-size="16" font-weight="400">{html.escape(entry["name"])}</tspan></text>'
        )
    size = f'width="{COLUMNS * width}" height="{-(-len(entries) // COLUMNS) * height}"'
    source = path.with_suffix(".svg")
    source.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} font-family="Helvetica, Arial, sans-serif">'
        f"{''.join(marks)}</svg>"
    )
    run("rsvg-convert", source, "-o", path)


def main(downloads):
    entries = ready_made.catalogue()
    downloads.mkdir(parents=True, exist_ok=True)
    skeleton = (stage_page.ASSETS / "stage-3d.html").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="choices-") as folder:
        work = Path(folder)
        hum(work / "hum.wav")
        plan = film_plan(SPEC, {"talk": SECONDS})
        frames = sum(scene.frames for scene in plan.scenes)

        def shoot(number):
            file = downloads / f"{entries[number - 1]['sha256']}.vrm"
            if not file.exists():
                file.write_bytes(ready_made.download(str(number)))
            page = stage_page.inline(
                skeleton, stage_page.ASSETS, look=character.complete({"model": file})
            ).replace("</head>", f"{ALONE}</head>", 1)
            source, clip = work / f"{number}.html", work / f"{number}.mp4"
            source.write_text(film.direct(page, SPEC, plan, work / "hum.wav"), encoding="utf-8")
            film._shoot(source, (0, frames), SIZE, clip)
            return clip

        with ThreadPoolExecutor(4) as pool:
            clips = list(pool.map(shoot, range(1, len(entries) + 1)))
        numbers(entries, work / "numbers.png")
        width, height = TILE
        inputs = [part for clip in clips for part in ("-i", clip)]
        tiles = "".join(
            f"[{i}:v]crop={CROP},scale={width}:{height}[t{i}];" for i in range(len(clips))
        )
        places = "|".join(
            f"{i % COLUMNS * width}_{i // COLUMNS * height}" for i in range(len(clips))
        )
        joined = "".join(f"[t{i}]" for i in range(len(clips)))
        graph = (
            f"{tiles}{joined}xstack=inputs={len(clips)}:layout={places}[all];"
            f"[all][{len(clips)}:v]overlay,format=yuv420p[out]"
        )
        run(
            "ffmpeg", "-v", "error", "-y", *inputs, "-i", work / "numbers.png", "-filter_complex", graph,
            "-map", "[out]", "-r", FPS, "-c:v", "libx264", "-preset", "slow", "-crf", "27",
            "-movflags", "+faststart", ready_made.FILM,
        )  # fmt: skip
        run(
            "ffmpeg", "-v", "error", "-y", "-ss", STILL_S, "-i", ready_made.FILM,
            "-frames:v", "1", "-q:v", "4", ready_made.PICTURE,
        )  # fmt: skip


if __name__ == "__main__":
    main(Path(sys.argv[1]))
