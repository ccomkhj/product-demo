import subprocess
import sys
from pathlib import Path

import pytest

import check_video
from edit_map import from_dict
from test_compose_cli import needs_ffmpeg, probe
from test_postprocess_cli import make_demo

CHECK = Path(check_video.__file__)


def scene(actions, start_s=10.0, end_s=20.0):
    data = {"id": "s", "title": "S", "start_s": start_s, "end_s": end_s, "actions": actions}
    return from_dict({"total_s": end_s, "scenes": [data]}).scenes[0]


def test_each_timed_action_is_seen_under_way_clicked_answered_and_at_rest():
    actions = [
        {"index": 0, "type": "click", "start_s": 11.0, "at": "open it"},
        {"index": 1, "type": "wait"},
        {"index": 2, "type": "point", "start_s": 15.0, "at": "the total"},
    ]

    first, second = check_video.rows(scene(actions))

    assert first[0] == 'click at 11.0s "open it"'
    assert first[1] == pytest.approx([1.3, 1.8, 2.3, 5 - 1 / 30])
    assert second[1][-1] == pytest.approx(10 - 1 / 30)


def test_no_frame_of_an_action_comes_from_the_next_one():
    actions = [
        {"index": 0, "type": "click", "start_s": 11.0, "at": "a"},
        {"index": 1, "type": "key", "start_s": 11.5, "at": "b"},
    ]

    [(_, times), _] = check_video.rows(scene(actions))

    assert max(times) < 1.5


def test_a_scene_without_timed_actions_is_sampled_evenly():
    rows = check_video.rows(scene([]))

    assert [time for _, times in rows for time in times] == pytest.approx(
        [10 * i / 8 for i in range(8)]
    )


def run_check(*args):
    return subprocess.run([sys.executable, CHECK, *map(str, args)], capture_output=True, text=True)


@needs_ffmpeg
def test_it_writes_one_sheet_per_scene_and_confirms_the_length(tmp_path):
    demo = make_demo(tmp_path, {})

    result = run_check(demo)

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("length\tok\t6.0")
    assert sorted(p.name for p in (demo / "frames").iterdir()) == ["one.png", "two.png"]
    size = probe(demo / "frames" / "two.png")["streams"][0]
    # Four columns of 640 px and two rows of 480 px, with 8 px between them.
    assert (size["width"], size["height"]) == (4 * 640 + 3 * 8, 2 * 480 + 8)


@needs_ffmpeg
def test_a_video_that_is_not_as_long_as_planned_fails(tmp_path):
    demo = make_demo(tmp_path, {})
    plan = demo / "smoke.editmap.json"
    plan.write_text(plan.read_text().replace('"total_s": 6.0', '"total_s": 6.5'))

    result = run_check(demo)

    assert result.returncode == 1
    assert "length\tWRONG" in result.stdout


def test_without_a_composed_video_it_asks_for_compose(tmp_path):
    result = run_check(tmp_path)

    assert result.returncode == 1
    assert "run compose.py first" in result.stderr
    assert "Traceback" not in result.stderr
