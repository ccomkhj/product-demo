import json
import re
import shutil
import wave

import pytest

import tour
from demo_spec import SpecError, validate_spec
from tour import GAP_S, TourError, check_views, plan

URL = "file:///page/index.html"
PAGE = (
    '<!doctype html><html><head></head><body data-states="step=0 step=1 part=box">'
    '<button data-part="box">Box</button></body></html>'
)


def spec(**changes):
    base = {
        "title": "Two scenes",
        "scenes": [
            {
                "id": "one",
                "title": "One",
                "url": f"{URL}#step=0",
                "narration": "Look here. Now open it.",
                "actions": [
                    {"type": "point", "target": "the box", "at": "here", "part": "box"},
                    {"type": "click", "target": "the box", "at": "open it", "state": "step=1"},
                ],
            },
            {
                "id": "two",
                "url": f"{URL}#step=1",
                "narration": "Which one? Only this.",
                "ask": {"at": "Only this", "question": "Click it.", "answer": ["box"]},
            },
        ],
        "asides": [{"id": "about", "part": "box", "state": "part=box", "narration": "A box."}],
    }
    return validate_spec({**base, **changes})


SECONDS = {"one": 4.0, "two": 2.0, "about": 1.0}


def test_scenes_then_asides_lie_end_to_end_with_a_breath_between():
    planned = plan(spec(), SECONDS)

    assert [(s["start"], s["end"]) for s in planned["scenes"]] == [
        (0, 4),
        (4 + GAP_S, 6 + GAP_S),
    ]
    assert planned["asides"]["box"]["start"] == pytest.approx(6 + 2 * GAP_S)
    assert planned["scenes"][1]["title"] == "two"


def test_the_page_moves_when_the_voice_reaches_the_phrase():
    point, click = plan(spec(), SECONDS)["scenes"][0]["moves"]

    # "Look here." is 10 of the 22 spoken characters, "Now " 4 more.
    assert (point["t"], point["part"]) == (pytest.approx(4 * 5 / 22, abs=0.001), "box")
    assert (click["t"], click["state"]) == (pytest.approx(4 * 14 / 22, abs=0.001), "step=1")


def test_the_character_aims_ahead_of_the_word_and_knows_the_words_for_it():
    point, click = plan(spec(), SECONDS)["scenes"][0]["moves"]

    assert point["aim"] == pytest.approx(point["t"] - tour.LEAD_S, abs=0.001)
    assert (point["target"], click["target"]) == ("the box", "the box")


def test_the_character_does_not_give_an_answer_away():
    asked = spec()
    asked["scenes"][1]["actions"] = [
        {"type": "point", "target": "the box", "at": "Only this", "part": "box"}
    ]

    scene = plan(asked, SECONDS)["scenes"][1]

    assert scene["moves"][0]["aim"] == scene["ask"]["t"]


def test_a_question_waits_right_before_its_phrase():
    ask = plan(spec(), SECONDS)["scenes"][1]["ask"]

    assert ask["t"] == pytest.approx(4 + GAP_S + 2 * 10 / 20, abs=0.001)
    assert (ask["question"], ask["answer"]) == ("Click it.", ["box"])
    assert ask["miss"] == tour.DEFAULT_MISS


def test_a_scene_must_start_where_the_last_one_ended():
    broken = spec()
    broken["scenes"][1]["url"] = f"{URL}#step=0"

    with pytest.raises(TourError, match="'two' starts at #step=0, .* ends at #step=1"):
        plan(broken, SECONDS)


def test_a_click_that_does_not_say_where_it_leads_is_refused():
    broken = spec()
    del broken["scenes"][0]["actions"][1]["state"]

    with pytest.raises(TourError, match="needs a 'state'"):
        plan(broken, SECONDS)


def test_a_click_no_phrase_names_is_refused():
    broken = spec()
    del broken["scenes"][0]["actions"][1]["at"]

    with pytest.raises(TourError, match="needs an 'at'"):
        plan(broken, SECONDS)


def test_a_url_without_a_hash_is_refused():
    broken = spec()
    broken["scenes"][0]["url"] = URL

    with pytest.raises(TourError, match="needs the page's hash"):
        plan(broken, SECONDS)


@pytest.mark.parametrize(
    ("page", "message"),
    [
        (PAGE.replace("step=1 ", ""), "scene 'one': the page has no state #step=1"),
        (PAGE.replace(" part=box", ""), "aside on 'box': the page has no state #part=box"),
        (PAGE.replace("step=1 part=box", "step=1 part=boxes").replace("box<", "<"), "no state"),
    ],
)
def test_views_the_page_lacks_are_named(page, message):
    with pytest.raises(TourError, match=re.escape(message)):
        check_views(plan(spec(), SECONDS), page)


def test_a_question_about_a_part_the_page_lacks_is_refused():
    asked = spec()
    asked["scenes"][1]["ask"]["answer"] = ["ghost"]

    with pytest.raises(TourError, match="scene 'two': the page has no part 'ghost'"):
        check_views(plan(asked, SECONDS), PAGE)


def test_a_3d_page_names_its_parts_in_its_pins():
    page = PAGE.replace('<button data-part="box">Box</button>', "pin: { box: { text: 'Box' } }")

    check_views(plan(spec(), SECONDS), page)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"asides": {}}, "asides must be a list"),
        ({"asides": [{"id": "x", "part": "box", "state": "s"}]}, "aside 1: narration"),
        (
            {"asides": [{"id": "one", "part": "box", "state": "s", "narration": "Hi."}]},
            "id 'one' is already used",
        ),
        (
            {
                "asides": [
                    {"id": "x", "part": "box", "state": "s", "narration": "Hi."},
                    {"id": "y", "part": "box", "state": "s", "narration": "Hi again."},
                ]
            },
            "aside 2: part 'box' already has one",
        ),
    ],
)
def test_malformed_asides_are_refused(changes, message):
    with pytest.raises(SpecError, match=message):
        spec(**changes)


@pytest.mark.parametrize(
    ("ask", "message"),
    [
        ("Which?", "ask must be"),
        ({"question": "Which?", "at": "Which one", "answer": []}, "ask.answer"),
        ({"question": "Which?", "at": "not said", "answer": ["box"]}, "ask 'at' phrase"),
        ({"question": "Which?", "answer": ["box"]}, "ask 'at' must be a phrase"),
    ],
)
def test_a_question_nobody_could_answer_is_refused(ask, message):
    scenes = spec()["scenes"]
    scenes[1]["ask"] = ask

    with pytest.raises(SpecError, match=re.escape(message)):
        spec(scenes=scenes)


@pytest.fixture
def demo(tmp_path):
    folder = tmp_path / "two-scenes"
    (folder / "page").mkdir(parents=True)
    (folder / "audio").mkdir()
    (folder / "page" / "index.html").write_text(PAGE)
    (folder / "demo.json").write_text(json.dumps(spec()))
    for name, seconds in SECONDS.items():
        with wave.open(str(folder / "audio" / f"{name}.wav"), "wb") as wav:
            wav.setparams((1, 2, tour.SAMPLE_RATE, 0, "NONE", ""))
            wav.writeframes(bytes(2 * int(seconds * tour.SAMPLE_RATE)))
    return folder


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_the_tour_is_the_page_plus_everything_it_needs(demo, capsys):
    assert tour.main([str(demo)]) == 0

    html = (demo / "two-scenes-tour.html").read_text()
    assert html.startswith(PAGE[: PAGE.index("</head>")])
    data = json.loads(re.search(r'id="tour-data">(.*?)</script>', html)[1])
    voice = data.pop("voice")
    assert data.pop("fps") * (7 + 3 * GAP_S) == pytest.approx(len(voice), abs=1)
    assert data == json.loads(json.dumps(plan(spec(), SECONDS)))
    assert re.search(r'id="tour-audio">[A-Za-z0-9+/=]{100,}</script>', html)
    assert (demo / "page" / "index.html").read_text() == PAGE
    assert "one\t0.0-4.0s" in capsys.readouterr().out


def test_missing_narration_says_what_to_run(demo, capsys):
    (demo / "audio" / "two.wav").unlink()

    assert tour.main([str(demo)]) == 1
    assert "run tts.py first" in capsys.readouterr().err
