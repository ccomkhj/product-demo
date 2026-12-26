"""The ready-made characters a user picks by number."""

import hashlib

import pytest

import character
import ready_made
from fake_vrm import glb

FILE = glb(extensionsUsed=["VRM"])


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    asked = []
    monkeypatch.setattr(ready_made, "fetch", lambda url: asked.append(url) or FILE)
    return asked


def test_there_are_30_to_choose_from_and_something_to_look_at():
    entries = ready_made.catalogue()

    assert len(entries) == len({e["name"] for e in entries}) == len({e["sha256"] for e in entries})
    assert len(entries) == 30
    assert ready_made.PICTURE.is_file() and ready_made.FILM.is_file()


def test_the_list_says_the_number_to_pick_and_what_shows_them(capsys):
    assert character.main(["choices"]) == 0

    out = capsys.readouterr().out
    assert "28\tavocado\t" in out
    assert f"picture\t{ready_made.PICTURE}" in out and f"film\t{ready_made.FILM}" in out


def test_picking_a_number_makes_that_one_the_character(monkeypatch, offline):
    entry = {"name": "bee", "url": "https://bee", "sha256": hashlib.sha256(FILE).hexdigest()}
    monkeypatch.setattr(ready_made, "catalogue", lambda: [{"name": "ram", "url": "x"}, entry])

    assert character.main(["pick", "2"]) == 0
    assert offline == ["https://bee"]
    kept = character.registry_path().parent / character.READY_MADE_FILE
    assert kept.read_bytes() == FILE


def test_another_file_than_the_one_that_was_checked_is_refused(capsys):
    assert character.main(["pick", "28"]) == 1
    assert "no longer the avocado" in capsys.readouterr().err
    assert not character.registry_path().exists()


@pytest.mark.parametrize("wrong", ["0", "31", "avocado", "-1"])
def test_a_number_nobody_has_is_refused_before_any_download(wrong, capsys, offline):
    assert character.main(["pick", "--", wrong]) == 1
    assert "pick a number from 1 to 30" in capsys.readouterr().err
    assert offline == []
