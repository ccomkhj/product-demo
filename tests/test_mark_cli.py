import json
import subprocess
import sys
import time
from pathlib import Path

MARK = Path(__file__).resolve().parent.parent / "scripts" / "mark.py"


def run_mark(*args):
    return subprocess.run(
        [sys.executable, str(MARK), *map(str, args)], capture_output=True, text=True
    )


def read_events(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_mark_appends_wall_clock_events_for_a_recording(tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    before = int(time.time() * 1000)

    for args in (
        ["rec_start"],
        ["start", "home"],
        ["beat", "home"],
        ["end", "home"],
        ["start", "more"],
    ):
        result = run_mark(timeline, *args)
        assert result.returncode == 0, result.stderr

    after = int(time.time() * 1000)
    events = read_events(timeline)
    assert [(e.get("scene"), e["event"]) for e in events] == [
        (None, "rec_start"),
        ("home", "start"),
        ("home", "beat"),
        ("home", "end"),
        ("more", "start"),
    ]
    stamps = [e["t_ms"] for e in events]
    assert all(isinstance(t, int) for t in stamps)
    assert stamps == sorted(stamps)
    assert before <= stamps[0] and stamps[-1] <= after


def test_rec_start_appends_and_keeps_the_earlier_recording(tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    run_mark(timeline, "rec_start")
    run_mark(timeline, "start", "home")

    result = run_mark(timeline, "rec_start")

    assert result.returncode == 0, result.stderr
    assert [e["event"] for e in read_events(timeline)] == ["rec_start", "start", "rec_start"]


def test_scene_event_needs_a_scene_id(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "start")

    assert result.returncode != 0
    assert "scene id" in result.stderr
    assert "Traceback" not in result.stderr
    assert not (tmp_path / "timeline.jsonl").exists()


def test_rec_start_records_the_sync_flash_time(tmp_path):
    timeline = tmp_path / "timeline.jsonl"

    result = run_mark(timeline, "rec_start", "--sync-ms", "1760900000123")

    assert result.returncode == 0, result.stderr
    (event,) = read_events(timeline)
    assert (event["event"], event["sync_ms"]) == ("rec_start", 1760900000123)


def test_sync_ms_is_only_for_rec_start(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "start", "home", "--sync-ms", "5")

    assert result.returncode != 0
    assert "--sync-ms goes with rec_start only" in result.stderr
    assert not (tmp_path / "timeline.jsonl").exists()


def test_phone_scene_start_records_window_page_and_dpr(tmp_path):
    timeline = tmp_path / "timeline.jsonl"

    result = run_mark(
        timeline, "start", "pick", "--window", "500x836", "--page", "390x836", "--dpr", "2"
    )

    assert result.returncode == 0, result.stderr
    (event,) = read_events(timeline)
    assert (event["window"], event["page"], event["dpr"]) == ([500, 836], [390, 836], 2)


def test_phone_geometry_goes_with_start_only(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "end", "pick", "--window", "500x836")

    assert result.returncode != 0
    assert "--window, --page and --dpr go with start only" in result.stderr
    assert not (tmp_path / "timeline.jsonl").exists()


def test_phone_size_must_be_width_x_height(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "start", "pick", "--page", "390")

    assert result.returncode != 0
    assert "WxH" in result.stderr
    assert "Traceback" not in result.stderr


def page_marks(path, marks):
    """What evaluate_script saves when it returns __demo.marks()."""
    path.write_text(json.dumps([{"scene": s, "event": e, "t_ms": t} for s, e, t in marks]))
    return path


def test_add_appends_the_marks_the_page_made(tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    run_mark(timeline, "rec_start", "--sync-ms", "1000")
    marks = page_marks(tmp_path / "m.json", [("a", "start", 1100), ("a", "end", 1200)])

    result = run_mark(timeline, "add", marks)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "added 2 marks: a\n"
    assert [(e["event"], e["t_ms"]) for e in read_events(timeline)[1:]] == [
        ("start", 1100),
        ("end", 1200),
    ]


def test_add_leaves_out_marks_of_an_earlier_take(tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    run_mark(timeline, "rec_start", "--sync-ms", "1000")
    run_mark(timeline, "rec_start", "--sync-ms", "5000")
    marks = page_marks(tmp_path / "m.json", [("a", "start", 1100), ("b", "start", 5100)])

    result = run_mark(timeline, "add", marks)

    assert "left out 1 marks of an earlier take" in result.stdout
    assert [e.get("scene") for e in read_events(timeline)] == [None, None, "b"]


def test_add_refuses_what_marks_did_not_return_and_writes_nothing(tmp_path):
    timeline = tmp_path / "timeline.jsonl"
    run_mark(timeline, "rec_start", "--sync-ms", "1000")
    before = timeline.read_text()
    bad = tmp_path / "m.json"

    for content in ("[]", "null", "not json", '[{"scene": "a", "event": "begin", "t_ms": 1}]'):
        bad.write_text(content)
        result = run_mark(timeline, "add", bad)
        assert result.returncode == 1, content
        assert "Traceback" not in result.stderr, content
    assert timeline.read_text() == before


def test_add_needs_a_recording_start(tmp_path):
    marks = page_marks(tmp_path / "m.json", [("a", "start", 1100)])
    timeline = tmp_path / "timeline.jsonl"
    timeline.write_text("")

    result = run_mark(timeline, "add", marks)

    assert result.returncode == 1
    assert "no rec_start" in result.stderr


def test_rec_start_records_the_file_of_a_retake(tmp_path):
    timeline = tmp_path / "timeline.jsonl"

    result = run_mark(timeline, "rec_start", "--sync-ms", "5", "--retake", "retake-1.mp4")

    assert result.returncode == 0, result.stderr
    (event,) = read_events(timeline)
    assert (event["event"], event["sync_ms"], event["retake"]) == ("rec_start", 5, "retake-1.mp4")


def test_a_full_take_has_no_retake_field(tmp_path):
    timeline = tmp_path / "timeline.jsonl"

    run_mark(timeline, "rec_start")

    assert "retake" not in read_events(timeline)[0]


def test_retake_is_only_for_rec_start(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "start", "home", "--retake", "retake-1.mp4")

    assert result.returncode != 0
    assert "--retake goes with rec_start only" in result.stderr
    assert not (tmp_path / "timeline.jsonl").exists()


def test_retake_needs_a_file_name(tmp_path):
    result = run_mark(tmp_path / "timeline.jsonl", "rec_start", "--retake", "")

    assert result.returncode != 0
    assert "--retake needs a file name" in result.stderr
    assert not (tmp_path / "timeline.jsonl").exists()
