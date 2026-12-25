"""The studio's server, and its page in a headless Chrome with a fake camera and microphone."""

import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import camera
import studio
from test_camera import TALK, recording
from test_postprocess_cli import make_demo, needs_rsvg

pytestmark = [
    pytest.mark.skipif(
        not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg/ffprobe"
    ),
    needs_rsvg,
]
WORDS = [(" Look", 1.5, 2.0), (" here.", 2.0, 3.5)]


@pytest.fixture
def opened(tmp_path, monkeypatch):
    """(demo folder, page address, server) of a running studio that hears WORDS in every clip."""
    monkeypatch.setattr(camera, "transcribe", lambda clip: WORDS)
    monkeypatch.setattr(studio, "PORT", 0)
    demo = make_demo(tmp_path, {"watermark": {"text": "kept"}})
    editing = studio.Studio(demo)
    server, url = studio.studio_server(editing)
    server.studio = editing
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield demo, url, server
    server.shutdown()
    server.server_close()
    editing.writer.shutdown()


def post(url, route, body, origin=None):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    request = urllib.request.Request(url + route, data, method="POST")
    request.add_header("Origin", origin or "/".join(url.split("/")[:3]))
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def refused(call):
    with pytest.raises(urllib.error.HTTPError) as error:
        call()
    return error.value.code, error.value.read().decode()


def recipe_of(demo):
    return json.loads((demo / "post.json").read_text())


def add(demo, url, at=2.5, **more):
    upload = recording(demo.parent / "up.webm", TALK).read_bytes()
    query = "&".join(f"{k}={v}" for k, v in {"at": at, "corner": "top-left", **more}.items())
    return post(url, f"record?{query}", upload)


def written(server):
    for pending in server.studio.writing.values():
        pending.result(timeout=10)
    return server.studio.state()


def test_a_recording_becomes_a_clip_with_subtitles_and_keeps_the_rest_of_the_recipe(opened):
    demo, url, server = opened

    add(demo, url)
    [clip] = written(server)["clips"]

    recipe = recipe_of(demo)
    [entry] = recipe["camera"]
    assert recipe["watermark"] == {"text": "kept"}
    assert entry["at"] == {"scene": "two", "offset_s": 0.5}  # so a re-composed demo keeps it
    assert (demo / entry["file"]).is_file()
    assert clip["at_s"] == 2.5 and clip["corner"] == "top-left" and clip["picture"]
    assert [cue[2] for cue in clip["cues"]] == ["Look here."]


def test_redo_replaces_delete_can_be_undone_and_no_recording_is_ever_erased(opened):
    demo, url, server = opened
    first = add(demo, url)["clips"][0]["id"]
    second = add(demo, url, replaces=first)["clips"]
    assert len(second) == 1 and second[0]["id"] != first
    written(server)

    assert post(url, "remove", {"id": second[0]["id"]})["clips"] == []
    assert "camera" not in recipe_of(demo)
    assert [c["id"] for c in post(url, "restore", {"id": second[0]["id"]})["clips"]] == [
        second[0]["id"]
    ]
    assert len(list((demo / "camera").glob("*.mp4"))) == 2


def test_corrected_words_and_a_new_place_are_saved(opened):
    demo, url, server = opened
    add(demo, url)
    [clip] = written(server)["clips"]

    state = post(url, "clip", {"id": clip["id"], "text": "Look there.", "at_s": 4.0})

    assert [cue[2] for cue in state["clips"][0]["cues"]] == ["Look there."]
    assert state["clips"][0]["at_s"] == 4.0


def test_a_clip_at_the_very_end_does_not_lock_the_studio(opened, monkeypatch):
    demo, url, server = opened
    for scenes in (server.studio.edit_map, None):  # placed by scene, and by seconds
        monkeypatch.setattr(server.studio, "edit_map", scenes)
        monkeypatch.setattr(server.studio, "seconds", 5.999667)

        place = server.studio._time(5.999667)

        assert (place["offset_s"] if scenes else place - 2.0) == pytest.approx(3.999)


def test_finish_works_before_the_first_edit(opened):
    demo, _, server = opened
    (demo / "post.json").unlink()

    server.studio._finish()

    assert server.studio.render["state"] == "done"


def test_quick_edits_go_into_the_recipe_and_out_again(opened):
    demo, url, _ = opened

    post(url, "edit", {"speed": 1.25, "title": "Hi", "closing": "", "progress_bar": True})
    assert recipe_of(demo) == {
        "watermark": {"text": "kept"},
        "speed": 1.25,
        "progress_bar": {},
        "cards": {"title": {"title": "Hi"}, "closing": {}},
    }
    post(url, "edit", {"speed": 1, "title": None, "closing": None, "progress_bar": False})
    assert recipe_of(demo) == {"watermark": {"text": "kept"}}


def test_a_silent_recording_says_so_and_changes_nothing(opened):
    demo, url, _ = opened
    upload = recording(demo.parent / "up.webm", "anullsrc=r=48000:cl=mono").read_bytes()

    code, body = refused(lambda: post(url, "record?at=1&corner=top-left", upload))

    assert code == 400 and "heard nothing" in body
    assert "camera" not in recipe_of(demo)


def test_only_the_page_itself_may_look_or_change_anything(opened):
    demo, url, _ = opened
    root = "/".join(url.split("/")[:3])

    assert refused(lambda: urllib.request.urlopen(f"{root}/wrong/state"))[0] == 404
    assert refused(lambda: post(url, "edit", {"speed": 2}, origin="http://evil.example"))[0] == 403
    assert "speed" not in recipe_of(demo)


def test_the_video_can_be_read_from_any_place(opened):
    demo, url, _ = opened
    data = (demo / "smoke.mp4").read_bytes()

    for asked, expected in (
        ("bytes=100-199", data[100:200]),
        ("bytes=100-", data[100:]),
        ("bytes=-50", data[-50:]),
    ):
        request = urllib.request.Request(url + "video", headers={"Range": asked})
        with urllib.request.urlopen(request) as response:
            assert response.status == 206 and response.read() == expected


def test_the_studio_ends_when_the_page_is_gone_but_never_during_a_render(opened, monkeypatch):
    _, _, server = opened
    monkeypatch.setattr(studio, "GONE_S", 0)
    server.seen = 1.0
    server.studio.render = {"state": "running"}
    waiting = threading.Thread(target=studio.wait_for_user, args=(server, server.studio))
    waiting.start()
    waiting.join(0.8)
    assert waiting.is_alive()

    server.studio.render = {"state": "done"}
    waiting.join(5)
    assert not waiting.is_alive()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node on PATH")
def test_record_preview_and_finish_in_a_browser(opened):
    demo, url, server = opened
    script = Path(__file__).parent / "overlay" / "studio-flow.mjs"

    result = subprocess.run(["node", script, url], capture_output=True, text=True, timeout=120)

    if "no Chrome" in result.stdout:
        pytest.skip("needs Chrome")
    assert result.returncode == 0, result.stdout + result.stderr
    [entry] = recipe_of(demo)["camera"]
    assert entry["corner"] == "top-right"
    assert "Look here." in (demo / "smoke-post.srt").read_text()
    assert server.done
