"""The look of the 3D character: what it may hold, where it is kept and when a page gets it."""

import argparse
import base64
import json
from pathlib import Path

import pytest

import character
import own_voice
from character import LookError, complete, markup, merged, presenter, save
from fake_vrm import glb, ready_made_file

FIXTURE = Path(__file__).parent / "fixtures" / "neutral-look.json"
HEAD = FIXTURE.with_name("average-head.json")
PORTRAIT = FIXTURE.with_name("drawn-head.json")


@pytest.fixture(autouse=True)
def registry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def test_a_look_needs_only_what_differs():
    look = complete({"hair": {"top": "curls"}})

    assert look["hair"]["top"] == "curls"
    assert look["hair"]["color"] == character.FIELDS["hair"]["color"].default
    assert look["skin"] == character.FIELDS["skin"].default


def test_the_browser_tests_draw_the_neutral_look():
    assert json.loads(FIXTURE.read_text()) == complete({})


@pytest.mark.parametrize(
    ("look", "message"),
    [
        ([], "a look must be a JSON object"),
        ({"hat": {}}, "unknown field hat"),
        ({"hair": {"colour": "#000000"}}, "unknown field hair.colour"),
        ({"hair": "brown"}, "hair must be a JSON object"),
        ({"skin": "brown"}, "skin must be a #rrggbb colour"),
        ({"hair": {"top": "mullet"}}, "hair.top must be one of parted"),
        ({"nose": {"width": 3}}, "nose.width must be a number from 0.7 to 1.4"),
        ({"nose": {"width": True}}, "nose.width must be a number"),
    ],
)
def test_a_look_the_character_cannot_show_is_refused(look, message):
    with pytest.raises(LookError, match=message):
        complete(look)


def test_3d_pages_have_a_neutral_character_until_a_look_is_saved():
    assert presenter() == complete({})

    save({"skin": "#112233"})

    assert presenter()["skin"] == "#112233"


def test_switched_off_it_stays_out_and_the_look_is_kept():
    save({"skin": "#112233"})

    own_voice.save_defaults({"character": False})
    assert presenter() is None

    own_voice.save_defaults({"character": True})
    assert presenter()["skin"] == "#112233"


def test_an_empty_look_brings_the_neutral_person_back():
    save({"skin": "#112233"})

    save({})

    assert presenter() == complete({})
    assert own_voice.status()["look"] is False


def test_saving_a_look_keeps_the_other_settings_and_switches_it_on():
    own_voice.save_defaults({"character": False, "burn_subs": False})

    save({"skin": "#112233"})

    assert own_voice.status()["defaults"] == {"character": True, "burn_subs": False}
    assert own_voice.status()["look"] is True


def test_a_bad_look_is_not_saved(tmp_path, capsys):
    look = tmp_path / "look.json"
    look.write_text('{"skin": "tan"}')

    assert character.main(["save", str(look)]) == 1
    assert "skin must be a #rrggbb colour" in capsys.readouterr().err
    assert own_voice.status()["look"] is False


def test_the_saved_look_can_be_shown_to_change_it(tmp_path, capsys):
    save({"hair": {"top": "swept"}})

    assert character.main(["show"]) == 0
    assert json.loads(capsys.readouterr().out) == {"hair": {"top": "swept"}}


def test_a_photo_says_how_far_the_head_is_turned(tmp_path):
    photo = tmp_path / "me@home.png"
    photo.write_bytes(b"")

    assert character.photo_argument(str(photo)) == (photo.resolve(), 0)
    assert character.photo_argument(f"{photo}@-35") == (photo.resolve(), -35)
    for wrong in (f"{photo}@270", str(tmp_path / "none.png")):
        with pytest.raises(argparse.ArgumentTypeError):
            character.photo_argument(wrong)


def test_every_field_is_listed_with_what_it_takes(capsys):
    assert character.main(["fields"]) == 0

    out = capsys.readouterr().out
    assert "hair.top\tfringe\tparted | fringe" in out
    assert "nose.width\t1.0\t0.7 to 1.4" in out


def fitted_look(folder):
    folder.mkdir()
    (folder / "head.json").write_text(HEAD.read_text())
    look = folder / "look.json"
    look.write_text('{"head": "head.json", "skin": "#112233"}')
    return look


def test_a_fitted_head_is_kept_with_the_settings_and_survives_its_folder(tmp_path):
    look = fitted_look(tmp_path / "work")
    assert character.main(["save", str(look)]) == 0

    look.with_name("head.json").unlink()

    assert presenter()["head"] == json.loads(HEAD.read_text())
    assert presenter()["skin"] == "#112233"


def test_the_shown_look_can_be_saved_again_from_anywhere(tmp_path, capsys):
    character.main(["save", str(fitted_look(tmp_path / "work"))])
    capsys.readouterr()
    character.main(["show"])
    shown = tmp_path / "shown.json"
    shown.write_text(capsys.readouterr().out)

    assert character.main(["save", str(shown)]) == 0
    assert presenter()["head"] == json.loads(HEAD.read_text())


def test_a_look_without_a_head_brings_the_cartoon_back(tmp_path):
    character.main(["save", str(fitted_look(tmp_path / "work"))])

    save({"skin": "#112233"})

    assert "head" not in presenter()


@pytest.mark.parametrize(
    ("head", "message"),
    [
        ("missing.json", "head .*missing.json"),
        (5, "head must be the path"),
        ("old.json", "make it again"),
    ],
)
def test_a_head_that_cannot_be_drawn_is_refused(tmp_path, monkeypatch, head, message):
    monkeypatch.chdir(tmp_path)
    Path("old.json").write_text('{"version": 0}')

    with pytest.raises(LookError, match=message):
        complete({"head": head})


def test_only_a_page_with_a_realistic_head_carries_its_weight():
    assert "<script>" not in markup(complete({}))

    drawn = markup(complete({"head": str(PORTRAIT)}))
    real = markup(complete({"head": str(HEAD)}))

    assert "function animeHead(" in drawn
    assert "function buildHead(" in real
    assert 'id="head-mesh"' in real
    assert len(drawn) < 100_000 < len(real)


def test_fitting_again_keeps_what_was_set_by_hand():
    before = {"skin": "#112233", "hair": {"length": 0.5}, "top": {"kind": "shirt"}}

    look = merged(before, {"skin": "#445566", "hair": {"top": "parted"}})

    assert look == {
        "head": "head.json",
        "skin": "#445566",
        "hair": {"length": 0.5, "top": "parted"},
        "top": {"kind": "shirt"},
    }


@pytest.mark.parametrize(
    ("given", "script", "passed"),
    [
        (["fit", "me.jpg", "--out", "look.json"], "face_fit.py", ["me.jpg", "--out", "look.json"]),
        (["draw", "me.jpg", "beach.jpg", "--traits", "round face"], "portrait.py", None),
        (["draw", "me.jpg", "--funny", "0.6", "--angular", "1"], "portrait.py", None),
        (["animate", "portrait-2.png", "--seed", "5"], "portrait.py", None),
    ],
)
def test_a_photo_is_read_in_an_environment_of_its_own(monkeypatch, given, script, passed):
    calls = []
    monkeypatch.setattr(
        character.subprocess, "run", lambda c: calls.append(c) or argparse.Namespace(returncode=3)
    )

    assert character.main(given) == 3
    assert calls[0][:3] == ["uv", "run", "--script"]
    assert Path(calls[0][3]).name == script
    assert calls[0][4:] == (passed or given)


def test_a_ready_made_character_is_kept_with_the_settings_and_survives_its_folder(tmp_path):
    file = ready_made_file(tmp_path)
    data = file.read_bytes()

    assert character.main(["pick", str(file)]) == 0
    file.unlink()

    assert base64.b64decode(presenter()["model"]) == data
    page = markup(presenter())
    assert "function readyMade(" in page and 'id="character-model"' in page


def test_trying_a_ready_made_character_loses_no_look(tmp_path, capsys):
    character.main(["save", str(fitted_look(tmp_path / "work"))])
    character.main(["pick", str(ready_made_file(tmp_path))])
    capsys.readouterr()

    character.main(["show"])
    shown = tmp_path / "shown.json"
    shown.write_text(capsys.readouterr().out)
    character.main(["save", str(shown)])

    assert presenter()["head"] == json.loads(HEAD.read_text())
    assert "model" not in presenter()


def test_a_ready_made_character_is_switched_on_and_off_like_a_look(tmp_path):
    own_voice.save_defaults({"character": False, "burn_subs": False})
    character.pick(str(ready_made_file(tmp_path)))
    assert own_voice.status()["defaults"] == {"character": True, "burn_subs": False}

    own_voice.save_defaults({"character": False})
    assert presenter() is None


@pytest.mark.parametrize("data", [b"", b"\x89PNG" + bytes(40), glb(nodes=[{"name": "Chair"}])])
def test_a_file_without_a_character_is_refused_and_nothing_is_saved(tmp_path, capsys, data):
    (tmp_path / "chair.vrm").write_bytes(data)

    assert character.main(["pick", str(tmp_path / "chair.vrm")]) == 1
    assert "is not a VRM character" in capsys.readouterr().err
    assert own_voice.read_registry() == {}


def test_a_character_that_would_call_a_server_from_a_shared_page_is_refused(tmp_path, capsys):
    file, images = (
        tmp_path / "caller.vrm",
        [{"bufferView": 0}, {"uri": "https://spy.example/a.png"}],
    )
    file.write_bytes(glb(extensionsUsed=["VRM"], images=images))

    assert character.main(["pick", str(file)]) == 1
    assert "loads https://spy.example/a.png" in capsys.readouterr().err
    assert own_voice.read_registry() == {}


WHOLE = glb(extensionsUsed=["VRM"])
TWICE = WHOLE[:8] + (2 * len(WHOLE) - 12).to_bytes(4, "little") + 2 * WHOLE[12:]


@pytest.mark.parametrize("data", [WHOLE[:-4], WHOLE + b"more", TWICE, glb(extensionsUsed=None)])
def test_a_file_the_page_would_read_differently_is_refused(tmp_path, capsys, data):
    (tmp_path / "broken.vrm").write_bytes(data)

    assert character.main(["pick", str(tmp_path / "broken.vrm")]) == 1
    assert "is not a VRM character" in capsys.readouterr().err


def test_a_pick_that_cannot_be_written_leaves_the_character_before_it(tmp_path, monkeypatch):
    character.pick(str(ready_made_file(tmp_path)))
    before, write = presenter(), Path.write_bytes

    def full_disk(path, data):
        write(path, data[:10])
        raise OSError("No space left on device")

    monkeypatch.setattr(Path, "write_bytes", full_disk)
    assert character.main(["pick", str(tmp_path / "character.vrm")]) == 1
    assert presenter() == before
