"""Pull the frames that show whether a composed demo is right (stdlib + ffmpeg).

Usage:
    uv run python scripts/check_video.py demos/<slug> [--video VIDEO]

Checks VIDEO's length (default <slug>.mp4) against the edit map compose wrote beside it, then
writes one sheet per scene to demos/<slug>/frames/<scene-id>.png and prints what each row shows.
A row is one action: under way, its click, the click's answer, and the last frame before the
next action. A scene without a timed action gets evenly spaced frames instead.
Exits 1 when the length is off. Whether the frames are right is for whoever looks at them.
"""

import argparse
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import demo_paths
import edit_map
import proc
from edit_plan import FPS

COLUMNS = 4
UNDER_WAY_S = 0.3
CLICK_S = edit_map.GLIDE_S + 0.2  # the ripple is widest and still opaque
ANSWER_S = edit_map.GLIDE_S + 0.7
TILE_WIDTH = 640  # subtitles stay legible, and a sheet of six rows stays within one image
MAX_ROWS = 6
STILL_ROWS = 2
WORKERS = 4


class CheckError(RuntimeError):
    """Raised when there is nothing to check or an ffmpeg step fails."""


def rows(scene):
    """[(label, [seconds from the scene's start])]: the moments that prove each timed action."""
    length = scene.end_s - scene.start_s
    last = length - 1 / FPS
    timed = [action for action in scene.actions if action.start_s is not None]
    if not timed:
        count = COLUMNS * STILL_ROWS
        times = [length * i / count for i in range(count)]
        return [("still", times[i : i + COLUMNS]) for i in range(0, count, COLUMNS)]
    starts = [action.start_s - scene.start_s for action in timed]
    ends = [min(start - 1 / FPS, last) for start in starts[1:]] + [last]
    return [
        (
            f"{action.type} at {action.start_s:.1f}s" + (f' "{action.at}"' if action.at else ""),
            [min(start + after, end) for after in (UNDER_WAY_S, CLICK_S, ANSWER_S)] + [end],
        )
        for action, start, end in zip(timed, starts, ends)
    ]


def frames_cmd(video, scene, numbers, out_pattern):
    """The scene's frames with these ``numbers`` (rising, no repeats), one file each."""
    wanted = "+".join(f"eq(n\\,{number})" for number in numbers)
    return [
        "ffmpeg", "-nostdin", "-v", "error", "-y",
        "-ss", f"{scene.start_s:.3f}", "-t", f"{scene.end_s - scene.start_s:.3f}", "-i", str(video),
        "-an", "-vf", f"select='{wanted}',scale={TILE_WIDTH}:-2", "-fps_mode", "passthrough",
        str(out_pattern),
    ]  # fmt: skip


def sheet_cmd(in_pattern, row_count, out):
    # The red gaps matter: a scroll's frames line up across a bare seam and look like one torn frame.
    return [
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(in_pattern),
        "-vf", f"tile={COLUMNS}x{row_count}:padding=8:color=red", "-frames:v", "1", str(out),
    ]  # fmt: skip


def write_sheets(video, scene, folder):
    """Returns [(path, row labels)]; more than one sheet when a scene has many actions."""
    scene_rows = rows(scene)
    numbers = [[round(max(t, 0) * FPS) for t in times] for _, times in scene_rows]
    unique = sorted({number for row in numbers for number in row})
    sheets = []
    with tempfile.TemporaryDirectory(prefix="check-") as work:
        work = Path(work)
        proc.run(frames_cmd(video, scene, unique, work / "%04d.png"), error=CheckError)
        got = sorted(work.glob("*.png"))
        if not got:
            raise CheckError(f"no frames in scene '{scene.id}' of {video}")
        # The last frame can round to one past the end; the frame before it shows the same.
        picture = {number: got[min(i, len(got) - 1)] for i, number in enumerate(unique)}
        for part, first in enumerate(range(0, len(numbers), MAX_ROWS), start=1):
            chunk = numbers[first : first + MAX_ROWS]
            tiles = work / f"sheet-{part}"
            tiles.mkdir()
            for i, number in enumerate(number for row in chunk for number in row):
                shutil.copy(picture[number], tiles / f"{i:04d}.png")
            out = folder / (f"{scene.id}.png" if part == 1 else f"{scene.id}-{part}.png")
            proc.run(sheet_cmd(tiles / "%04d.png", len(chunk), out), error=CheckError)
            sheets.append((out, [label for label, _ in scene_rows[first : first + MAX_ROWS]]))
    return sheets


def check(demo_dir, video):
    """Returns (length matches, report lines)."""
    plan = edit_map.read(video) if video.is_file() else None
    if plan is None:
        raise CheckError(f"no {video} with its edit map; run compose.py first")
    length_s = float(
        proc.run(proc.ffprobe_cmd(video, "format=duration", output="csv=p=0"), error=CheckError)
    )
    length_ok = abs(length_s - plan.total_s) <= 1 / FPS + 0.001
    lines = [
        f"length\t{'ok' if length_ok else 'WRONG'}\t{length_s:.3f}s\tplanned {plan.total_s:.3f}s"
    ]
    folder = demo_paths.frames(demo_dir)
    folder.mkdir(exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as pool:
        for sheets in pool.map(lambda scene: write_sheets(video, scene, folder), plan.scenes):
            for path, labels in sheets:
                lines.append(f"sheet\t{path}")
                lines += [f"  row {i}\t{label}" for i, label in enumerate(labels, start=1)]
    return length_ok, lines


def main(argv=None):
    parser = argparse.ArgumentParser(prog="check_video", description=__doc__.splitlines()[0])
    parser.add_argument("demo_dir", type=Path, help="the demo folder, demos/<slug>")
    parser.add_argument("--video", type=Path, help="default: <demo>/<slug>.mp4")
    args = parser.parse_args(argv)
    try:
        ok, lines = check(args.demo_dir, args.video or demo_paths.video(args.demo_dir))
    except (CheckError, edit_map.EditMapError) as exc:
        print(f"check_video: error: {exc}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
