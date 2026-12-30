"""A page the 3D character or the doodle presents becomes a video without a recording."""

import json
import math
import os
import shutil
import subprocess
import wave
from array import array
from pathlib import Path

import pytest

import compose
import film
import proc
from avatar import mouth_levels
from demo_spec import validate_spec
from doodle import save
from edit_plan import PlanError, film_plan
from stage_page import ASSETS, build
from tour import LEAD_S
from tts import SAMPLE_RATE

URL = "file:///page/index.html"
SCRIPTS = Path(film.__file__).parent


def chrome_missing():
    """headless.mjs knows where Chrome may be, so ask it."""
    if shutil.which("node") is None:
        return True
    find = "import(process.argv[1]).then((m) => process.exit(m.chromePath ? 0 : 1))"
    return bool(subprocess.run(["node", "-e", find, str(SCRIPTS / "headless.mjs")]).returncode)


needs_chrome = pytest.mark.skipif(chrome_missing(), reason="needs node and Chrome")
needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg/ffprobe"
)
SECONDS = {"one": 2.01, "two": 1.0}


def spec(**changes):
    return validate_spec(
        {
            "title": "Filmed",
            "viewport": {"width": 480, "height": 270},
            "scenes": [
                {
                    "id": "one",
                    "url": f"{URL}#step=0",
                    "narration": "Look here. Now open it.",
                    "actions": [
                        {"type": "point", "target": "the Store pin", "at": "here", "part": "store"},
                        {
                            "type": "click",
                            "target": "the Decider pin",
                            "at": "open it",
                            "state": "step=1",
                        },
                    ],
                },
                {"id": "two", "url": f"{URL}#step=1", "narration": "That was it."},
            ],
            **changes,
        }
    )


def test_a_filmed_scene_lasts_as_long_as_its_voice_and_acts_on_its_words():
    plan = film_plan(spec(), SECONDS)

    assert [scene.frames for scene in plan.scenes] == [60, 30]
    assert plan.scenes[1].offset_s == 2
    here, open_it = plan.actions
    # "Look here." is 10 of the 22 spoken characters, "Now " 4 more.
    assert here.start_s == pytest.approx(2.01 * 5 / 22, abs=1 / 60)
    assert open_it.start_s == pytest.approx(2.01 * 14 / 22, abs=1 / 60)
    assert not here.late_s and not open_it.late_s


def test_a_film_asks_nothing_so_the_arm_need_not_wait_for_the_answer(tmp_path):
    asked = spec()
    asked["scenes"][0]["ask"] = {"at": "open it", "question": "Which?", "answer": ["decider"]}
    page = (
        '<head></head><body data-states="step=0 step=1">'
        '<i data-part="store"></i><i data-part="decider"></i>'
    )
    silence = tmp_path / "silence.wav"
    with wave.open(str(silence), "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        wav.writeframes(bytes(SAMPLE_RATE))

    plan = film_plan(asked, SECONDS)
    html = film.direct(page, asked, plan, silence)

    data = json.loads(html.split('id="film-data">')[1].split("</script>")[0])
    click = data["scenes"][0]["moves"][1]
    assert click["aim"] == pytest.approx(click["t"] - LEAD_S, abs=0.001)


@pytest.mark.parametrize(
    "action",
    [
        {"type": "key", "key": "ArrowRight", "at": "here"},
        {"type": "point", "target": "the Store pin", "at": "here"},
        {"type": "point", "target": "the Store pin", "part": "store"},
        {"type": "scroll", "by": 200, "at": "here", "part": "store"},
    ],
)
def test_an_action_a_film_cannot_show_is_refused(action):
    unseen = spec()
    unseen["scenes"][0]["actions"] = [action]

    with pytest.raises(
        film.FilmError, match=f"'one': a film can't show the action {action['type']}"
    ):
        film.check_actions(validate_spec(unseen))


def test_a_wait_has_nothing_to_show_so_a_film_takes_it():
    waiting = spec()
    waiting["scenes"][0]["actions"].append({"type": "wait", "ms": 500})

    film.check_actions(validate_spec(waiting))


def test_a_phone_scene_cannot_be_filmed():
    with pytest.raises(PlanError, match="'one': a page with the 3D character or the doodle has no"):
        film_plan(spec(device="phone"), SECONDS)


@pytest.mark.parametrize("frames", [1, 59, 200, 1917])
def test_the_browsers_share_every_frame_once(frames):
    parts = film.shares(frames, browsers=4)

    assert [f for start, end in parts for f in range(start, end)] == list(range(frames))


def test_the_mouth_is_shut_while_the_voice_is_silent():
    speech = [round(9000 * math.sin(i / 9)) for i in range(4800)]
    breath = [v // 60 for v in speech]

    levels = mouth_levels(array("h", speech + breath + [0] * 4800), 48000, 30)

    assert len(levels) == 9
    assert all(level > "9" for level in levels[:3])
    assert levels[3:] == "000000"


def test_silence_has_no_mouth_to_open():
    assert mouth_levels(array("h", [0] * 3200), 48000, 30) == "00"


DOODLE = Path(__file__).parent / "fixtures" / "doodle-look.json"


@pytest.fixture(params=["stage-3d.html"])
def demo(tmp_path, monkeypatch, request):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    save(json.loads(DOODLE.read_text()))
    folder = tmp_path / "filmed"
    (folder / "page" / "src").mkdir(parents=True)
    (folder / "audio").mkdir()
    shutil.copy(ASSETS / request.param, folder / "page" / "src" / "index.html")
    build(folder, presented=True)
    avatar = {"image": "no-such.png", "corner": "bottom-left"}
    (folder / "demo.json").write_text(json.dumps(spec(avatar=avatar)))
    (folder / "audio" / "durations.json").write_text(json.dumps(SECONDS))
    for name, seconds in SECONDS.items():
        tone = array(
            "h", (round(8000 * math.sin(i / 20)) for i in range(int(seconds * SAMPLE_RATE)))
        )
        with wave.open(str(folder / "audio" / f"{name}.wav"), "wb") as wav:
            wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
            wav.writeframes(tone.tobytes())
    return folder


@needs_chrome
@pytest.mark.parametrize("demo", ["stage-2d.html"], indirect=True)
def test_a_browser_that_joins_late_draws_what_the_others_do(demo, tmp_path):
    told = spec()
    one = {**told["scenes"][0], "actions": told["scenes"][0]["actions"][:1]}
    told["scenes"] = [{**one, "id": f"again-{i}"} for i in range(6)]
    plan = film_plan(told, {s["id"]: 2.5 for s in told["scenes"]})
    voice = tmp_path / "voice.wav"
    with wave.open(str(voice), "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        loud = (3000 + 9000 * abs(math.sin(i / 9000)) for i in range(15 * SAMPLE_RATE))
        wav.writeframes(
            array("h", (round(a * math.sin(i / 20)) for i, a in enumerate(loud))).tobytes()
        )
    page = tmp_path / "film.html"
    html = (demo / "page" / "index.html").read_text()
    page.write_text(film.direct(html, told, plan, voice))

    def frames(start, end=400):
        shot = ["node", str(SCRIPTS / "film.mjs"), str(page), "480x270", str(start), str(end)]
        return subprocess.run(shot, capture_output=True, check=True).stdout

    alone, joined = frames(200), frames(396)
    assert alone.endswith(joined)


@needs_chrome
@needs_ffmpeg
@pytest.mark.parametrize("demo", ["stage-2d.html", "stage-3d.html"], indirect=True)
def test_compose_films_the_page_without_a_recording(demo, capsys):
    assert compose.main([str(demo / "demo.json"), "--no-burn-subs"]) == 0, capsys.readouterr().err

    out = capsys.readouterr().out
    assert "character\tfilmed, in place of the photo bubble" in out
    video = demo / "filmed.mp4"
    counted = proc.run(
        proc.ffprobe_cmd(
            video, "stream=nb_read_packets,width,height", "v", "csv=p=0", ["-count_packets"]
        ),
        error=RuntimeError,
    )
    assert counted.strip().rstrip(",") == "480,270,90"
    edit_map = json.loads((demo / "filmed.editmap.json").read_text())
    assert [scene["start_s"] for scene in edit_map["scenes"]] == [0, 2]
    assert (demo / "filmed.srt").is_file() and (demo / "transcript.md").is_file()


@needs_chrome
@needs_ffmpeg
def test_a_page_that_throws_is_not_filmed(demo, tmp_path):
    page = (
        (demo / "page" / "index.html").read_text().replace("stage3d({", "stage3d({ floor: nope,", 1)
    )
    page = page.replace("<script>\nconst FLOOR", "<script>\nnope();\nconst FLOOR")
    source = tmp_path / "broken.html"
    plan = film_plan(spec(), SECONDS)
    source.write_text(film.direct(page, spec(), plan, demo / "audio" / "one.wav"))

    with pytest.raises(film.FilmError, match="nope is not defined"):
        film._shoot(source, (0, 2), (480, 270), tmp_path / "clip.mp4")


@needs_chrome
def test_no_browser_is_left_behind_when_the_encoder_dies(tmp_path):
    page = tmp_path / "page.html"
    page.write_text("<script>window.__film = { open: () => 0, draw: () => {} };</script>")
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    camera = subprocess.Popen(
        ["node", str(film.SCRIPTS / "film.mjs"), str(page), "320x180", "0", "500"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "TMPDIR": str(profiles)},
    )
    camera.stdout.read(1)
    camera.stdout.close()

    assert camera.wait(timeout=60) == 1
    assert list(profiles.glob("product-demo-chrome-*")) == []
