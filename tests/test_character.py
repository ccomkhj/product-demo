"""The look of the 3D character: what it may hold, where it is kept and when a page gets it."""

import argparse
import json
from pathlib import Path

import pytest

import character
import own_voice
from character import LookError, complete, presenter, save

FIXTURE = Path(__file__).parent / "fixtures" / "neutral-look.json"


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
