"""The doodle: what its look may hold, where it is kept and which pages get it."""

import json
import shutil
from pathlib import Path

import pytest

import doodle
import own_voice
from character import LookError, presents
from doodle import complete, markup, presenter, save
from stage_page import ASSETS, main

LOOK = Path(__file__).parent / "fixtures" / "doodle-look.json"


@pytest.fixture(autouse=True)
def registry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    return tmp_path / "config" / "product-demo"


@pytest.fixture
def look():
    return json.loads(LOOK.read_text())


@pytest.fixture
def fold(tmp_path, capsys):
    def folded(skeleton, *flags):
        source = tmp_path / "demo" / "page" / "src"
        source.mkdir(parents=True, exist_ok=True)
        shutil.copy(ASSETS / skeleton, source / "index.html")
        assert main([str(tmp_path / "demo"), *flags]) == 0, capsys.readouterr().err
        return (source.parent / "index.html").read_text()

    return folded


def test_the_browser_tests_draw_a_complete_look(look):
    assert complete(look) == look


def test_a_doodle_needs_only_its_face(look):
    whole = complete({"face": look["face"], "top": {"kind": "hoodie"}})

    assert whole["top"]["kind"] == "hoodie"
    assert whole["glasses"]["shape"] == "none"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"hat": {}}, "unknown field hat"),
        ({"beard": {"style": "stubble"}}, "beard.style must be one of none, moustache"),
        ({"skin": "brown"}, "skin must be a #rrggbb colour"),
        ({"face": "missing.json"}, "face missing.json"),
        ({"face": 3}, "face 3"),
    ],
)
def test_a_look_that_cannot_be_drawn_is_refused(look, change, message):
    with pytest.raises(LookError, match=message):
        complete({**look, **change})


def test_a_look_without_a_face_says_how_to_get_one():
    with pytest.raises(LookError, match="doodle.py fit PHOTO"):
        complete({"skin": "#112233"})


def test_glasses_nobody_wore_cannot_be_the_ones_from_the_photo(look):
    del look["face"]["glasses"]

    with pytest.raises(LookError, match="use round or square"):
        complete(look)


def test_a_face_of_another_version_is_refused(tmp_path):
    (tmp_path / "old.json").write_text('{"version": 0}')

    with pytest.raises(LookError, match="run `doodle.py fit` again"):
        complete({"face": tmp_path / "old.json"})


def test_flat_pages_have_no_doodle_until_one_is_saved(look):
    assert presenter() is None

    save(look)

    assert presenter() == look


def test_switched_off_it_stays_out_and_is_kept(look):
    save(look)

    own_voice.save_defaults({"doodle": False})
    assert presenter() is None

    own_voice.save_defaults({"doodle": True})
    assert presenter() == look


def test_saving_keeps_the_other_settings_and_the_face_in_a_file_of_its_own(registry, look):
    own_voice.save_defaults({"burn_subs": False, "doodle": False})

    save(look)

    saved = json.loads((registry / "config.json").read_text())
    assert saved["defaults"] == {"burn_subs": False, "doodle": True}
    assert saved["doodle"]["face"] == doodle.FACE_FILE
    assert json.loads((registry / doodle.FACE_FILE).read_text()) == look["face"]


def test_the_shown_look_can_be_changed_and_saved_from_anywhere(tmp_path, capsys, look):
    save(look)
    assert doodle.main(["show"]) == 0
    shown = json.loads(capsys.readouterr().out)
    shown["top"]["kind"] = "blazer"
    (tmp_path / "again.json").write_text(json.dumps(shown))

    assert doodle.main(["save", str(tmp_path / "again.json")]) == 0

    assert presenter()["top"]["kind"] == "blazer"
    assert presenter()["face"] == look["face"]


def test_a_flat_page_gets_the_doodle_and_a_3d_page_the_character(fold, look):
    save(look)

    flat, deep = fold("stage-2d.html"), fold("stage-3d.html")

    assert markup(look) in flat and 'id="character"' not in flat
    assert 'id="character"' in deep and 'id="doodle"' not in deep
    assert presents(flat) and presents(deep)


def test_a_flat_page_is_recorded_as_ever_without_a_doodle(fold, look):
    assert not presents(fold("stage-2d.html"))

    save(look)

    assert not presents(fold("stage-2d.html", "--no-character"))


def test_what_there_is_to_choose_leaves_out_glasses_nobody_wore(look):
    assert [name for name, _ in doodle.variants(look, "glasses.shape")] == [
        "none",
        "own",
        "round",
        "square",
    ]
    del look["face"]["glasses"]
    look["glasses"]["shape"] = "none"

    names = [name for name, _ in doodle.variants(look, "glasses.shape")]

    assert names == ["none", "round", "square"]


@pytest.mark.parametrize("field", ["skin", "top.color", "hat.kind", "top"])
def test_only_kinds_can_be_tried(look, field):
    with pytest.raises(LookError, match="--try takes beard.style, glasses.shape or top.kind"):
        doodle.variants(look, field)


def test_the_photo_is_read_in_an_environment_of_its_own(monkeypatch):
    ran = []
    monkeypatch.setattr(
        doodle.subprocess,
        "run",
        lambda command: ran.append(command) or type("R", (), {"returncode": 0}),
    )

    assert doodle.main(["fit", "me.jpg", "--out", "me.json"]) == 0

    assert ran[0][:3] == ["uv", "run", "--script"]
    assert ran[0][3].endswith("doodle_fit.py")
    assert ran[0][4:] == ["me.jpg", "--out", "me.json"]
