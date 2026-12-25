"""Stamp a scene marker into a demo timeline (stdlib only).

Usage:
    uv run python scripts/mark.py TIMELINE rec_start [--sync-ms MS] [--retake FILE]
    uv run python scripts/mark.py TIMELINE start SCENE_ID [--window WxH --page WxH --dpr N]
    uv run python scripts/mark.py TIMELINE beat SCENE_ID
    uv run python scripts/mark.py TIMELINE end SCENE_ID
    uv run python scripts/mark.py TIMELINE add MARKS_FILE

Each call appends one JSON line ``{"scene": ..., "event": ..., "t_ms": ...}``
with the current wall-clock time in milliseconds. ``rec_start`` marks the moment
the screencast started. ``--sync-ms`` records the wall-clock time that
``__demo.sync()`` returned: compose finds that flash in the recording and lines
the timeline up on it, which is exact however long the call took to arrive.
A phone scene's ``start`` also records the window and emulated page sizes (CSS
pixels) and the device pixel ratio, so compose can crop the page out of the take.
``beat`` marks the moment just before an action that has
an ``at`` phrase, so compose can start that part of the scene on its phrase.

A ``rec_start`` without ``--retake`` starts a full take, recorded into raw.mp4: compose
ignores everything before the last one, so earlier takes can stay in the file. With
``--retake FILE`` it starts a re-take, recorded into FILE (relative to the timeline's
folder): compose cuts the scenes marked after it from FILE and every other scene from
the newest earlier take that marks it. FILE need not exist yet, because the mark is
stamped while the recording runs.

``add`` appends the marks the page made itself (``__demo.start``, ``beat`` and ``end``), from a
file holding what ``__demo.marks()`` returned. Marks older than the last ``rec_start`` belong to
an earlier take and are left out.
"""

import argparse
import json
import sys
import time
from pathlib import Path

SCENE_EVENTS = ("start", "beat", "end")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mark", description=__doc__.splitlines()[0])
    parser.add_argument("timeline", type=Path, help="timeline.jsonl to append to")
    parser.add_argument("event", choices=("rec_start", *SCENE_EVENTS, "add"))
    parser.add_argument(
        "scene", nargs="?", help="scene id (start/beat/end), or the marks file (add)"
    )
    parser.add_argument(
        "--sync-ms", type=int, metavar="MS", help="rec_start only: the value __demo.sync() returned"
    )
    parser.add_argument(
        "--retake", metavar="FILE", help="rec_start only: the file this re-take is recorded into"
    )
    phone_sizes = parser.add_argument_group("phone scene start (ADR-0011)")
    phone_sizes.add_argument(
        "--window", type=_size, metavar="WxH", help="innerWidth x innerHeight before emulate"
    )
    phone_sizes.add_argument(
        "--page", type=_size, metavar="WxH", help="innerWidth x innerHeight after emulate"
    )
    phone_sizes.add_argument(
        "--dpr", type=float, metavar="N", help="devicePixelRatio read before emulate"
    )
    args = parser.parse_args(argv)
    phone = {k: v for k in ("window", "page", "dpr") if (v := getattr(args, k)) is not None}
    if phone and args.event != "start":
        parser.error("--window, --page and --dpr go with start only")
    if args.sync_ms is not None and args.event != "rec_start":
        parser.error("--sync-ms goes with rec_start only")
    if args.retake is not None and args.event != "rec_start":
        parser.error("--retake goes with rec_start only")

    if args.event == "add":
        if not args.scene:
            parser.error("'add' needs the file holding what __demo.marks() returned")
        return _add(args.timeline, Path(args.scene))
    if args.event == "rec_start":
        if args.scene:
            parser.error("rec_start takes no scene id")
        record = {"event": "rec_start", "t_ms": _now_ms()}
        if args.sync_ms is not None:
            record["sync_ms"] = args.sync_ms
        if args.retake is not None:
            if not args.retake:
                parser.error("--retake needs a file name")
            record["retake"] = args.retake
    else:
        if not args.scene:
            parser.error(f"'{args.event}' needs a scene id")
        record = {"scene": args.scene, "event": args.event, "t_ms": _now_ms(), **phone}

    if not _append(args.timeline, [record]):
        return 1
    print(json.dumps(record))
    return 0


def _append(timeline, records):
    try:
        timeline.parent.mkdir(parents=True, exist_ok=True)
        with timeline.open("a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(record) + "\n" for record in records)
    except OSError as exc:
        print(f"mark: error: cannot write {timeline}: {exc.strerror}", file=sys.stderr)
        return False
    return True


def _add(timeline, marks_file):
    """The page marks its own actions on time; compose reads only the timeline."""
    try:
        take_ms = _take_start_ms(timeline)
        marks = json.loads(marks_file.read_text(encoding="utf-8"))
        if not (isinstance(marks, list) and marks and all(map(_is_mark, marks))):
            raise ValueError("expected the list __demo.marks() returns, with at least one mark")
    except (OSError, ValueError) as exc:
        print(f"mark: error: cannot add {marks_file}: {exc}", file=sys.stderr)
        return 1
    fresh = [mark for mark in marks if mark["t_ms"] >= take_ms]
    if not _append(timeline, fresh):
        return 1
    print(f"added {len(fresh)} marks: {', '.join(dict.fromkeys(m['scene'] for m in fresh))}")
    if len(fresh) < len(marks):
        print(f"left out {len(marks) - len(fresh)} marks of an earlier take")
    return 0


def _take_start_ms(timeline):
    starts = [
        event
        for line in timeline.read_text(encoding="utf-8").splitlines()
        if line.strip() and (event := json.loads(line)).get("event") == "rec_start"
    ]
    if not starts:
        raise ValueError(f"{timeline} has no rec_start; mark it right after the sync flash")
    return starts[-1].get("sync_ms") or starts[-1]["t_ms"]


def _is_mark(mark):
    return (
        isinstance(mark, dict)
        and isinstance(mark.get("scene"), str)
        and mark.get("event") in SCENE_EVENTS
        and isinstance(mark.get("t_ms"), int)
    )


def _size(text):
    """Lets the recipe pass a size the way the page reports it, as one WxH token."""
    try:
        width, height = (int(n) for n in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected WxH, such as 390x844, got {text!r}") from None
    return [width, height]


def _now_ms():
    return int(time.time() * 1000)


if __name__ == "__main__":
    sys.exit(main())
