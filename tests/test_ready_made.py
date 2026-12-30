"""The ready-made characters a user picks by number."""

import hashlib
import http.client
import io
import urllib.request

import pytest

import character
import ready_made
from fake_vrm import glb

FILE = glb(extensionsUsed=["VRM"])
fetch = ready_made.fetch  # before a test replaces it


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


class Answer(io.BytesIO):
    def __init__(self, data, status=200, missing=0):
        super().__init__(data)
        self.status, self.missing = status, missing

    def read(self):
        if self.missing:
            raise http.client.IncompleteRead(super().read(), self.missing)
        return super().read()


def test_a_download_that_breaks_off_is_continued_from_the_mirror(monkeypatch):
    answers = [Answer(b"abc", missing=5), Answer(b"de", 206, missing=3), Answer(b"fgh", 206)]
    asked = []
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda request, timeout: asked.append(request) or answers.pop(0)
    )

    assert fetch("https://arweave.net/bee") == b"abcdefgh"
    assert asked[0] == "https://arweave.net/bee"
    assert [(r.full_url, r.get_header("Range")) for r in asked[1:]] == [
        ("https://ar-io.dev/bee", "bytes=3-"),
        ("https://ar-io.dev/bee", "bytes=5-"),
    ]


def test_a_server_that_starts_again_does_not_spoil_the_file(monkeypatch):
    answers = [Answer(b"abc", missing=5), Answer(b"abcdefgh")]
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: answers.pop(0))

    assert fetch("https://arweave.net/bee") == b"abcdefgh"


@pytest.mark.parametrize("answer", [lambda: Answer(b"abc", 206, 5), lambda: 1 / 0])
def test_a_download_that_never_ends_well_says_so(monkeypatch, answer):
    def urlopen(request, timeout):
        try:
            return answer()
        except ZeroDivisionError:
            raise http.client.RemoteDisconnected("gone") from None

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(ready_made.ReadyMadeError, match="could not download"):
        fetch("https://arweave.net/bee")
