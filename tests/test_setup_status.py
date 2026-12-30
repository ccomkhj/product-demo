"""The status table tells a user which tools are missing and what is saved."""

import json
from pathlib import Path

import pytest

import character
import doodle
import own_voice
import setup_status
from character import HEAD_FILE, HEAD_VERSION
from fake_vrm import ready_made_file


@pytest.fixture
def table(tmp_path, monkeypatch, capsys):
    """Print the table for saved ``defaults`` on a machine with the given tools."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    def show(
        defaults=None, tools=("ffmpeg", "ffprobe"), node="v24.1.0", renderer=True, chrome=True
    ):
        folder = tmp_path / "product-demo"
        folder.mkdir(exist_ok=True)
        (folder / "config.json").write_text(json.dumps({"defaults": defaults or {}}))
        which = setup_status.shutil.which
        monkeypatch.setattr(
            setup_status.shutil,
            "which",
            lambda name: name if name in tools else None if name[:2] == "ff" else which(name),
        )
        monkeypatch.setattr(setup_status, "chrome_installed", lambda: chrome)
        monkeypatch.setattr(setup_status, "node_version", lambda: node)
        monkeypatch.setattr(setup_status, "burn_method", lambda probe: renderer or None)
        return setup_status.main(), capsys.readouterr().out

    return show


def test_new_user_sees_the_built_in_settings(table):
    code, out = table()
    assert code == 0
    assert "| – | Voice | not chosen yet |" in out
    assert "| ✓ | Subtitles | always visible |" in out
    assert "| ✓ | Video | 1920×1080, desktop |" in out


def test_missing_tools_are_named_and_fail(table):
    code, out = table(tools=("ffmpeg",), node=None, renderer=False, chrome=False)
    assert code == 1
    assert "ffprobe missing" in out and "Node missing" in out and "librsvg missing" in out
    assert "| ✗ | Google Chrome | missing |" in out


def test_saved_settings_are_shown(table):
    _, out = table(
        {
            "voice": {"backend": "kokoro", "voice": "bf_emma", "speed": 0.9},
            "avatar": False,
            "burn_subs": False,
            "viewport": {"width": 1080, "height": 1920},
            "device": "phone",
        }
    )
    assert "free voice (bf_emma), speed 0.9" in out
    assert "| ✓ | Presenter photo | none |" in out
    assert "separate file" in out and "1080×1920, phone" in out


def test_photo_corner_is_shown_only_when_saved(table, monkeypatch):
    monkeypatch.setattr(setup_status, "status", lambda: {**own_voice.status(), "photo": True})
    assert "on, corner chosen per demo" in table({"avatar": {"profile": "own_photo"}})[1]
    assert "on, top-right" in table({"avatar": {"profile": "own_photo", "corner": "top-right"}})[1]


def test_unusable_saved_voice_does_not_look_unset(table):
    _, out = table({"voice": {"backend": "qwen3", "profile": "german"}})
    assert "| ✗ | Voice | saved, but can't be used right now |" in out


def test_lost_photo_is_reported(table):
    assert "the saved photo is missing" in table({"avatar": {"profile": "own_photo"}})[1]


@pytest.mark.parametrize(
    "version, supported",
    [
        ("v18.20.0", False),
        ("v20.18.3", False),
        ("v20.19.0", True),
        ("v21.7.0", False),
        ("v22.11.0", False),
        ("v22.12.0", True),
        ("v23.0.0", True),
    ],
)
def test_node_support_matches_the_browser_tool(version, supported):
    assert setup_status.node_supported(version) is supported


@pytest.mark.parametrize(
    ("look", "head", "on", "row"),
    [
        ({}, None, True, ("✓", "on, a neutral person")),
        ({"skin": "#112233"}, None, True, ("✓", "on, your own look: a cartoon")),
        ({}, {"drawn": {}}, True, ("✓", "on, your own look: an anime portrait")),
        ({}, {"mesh": {}}, True, ("✓", "on, your own look: realistic")),
        ({}, {"drawn": {}, "version": 0}, True, ("✗", "the saved look can't be used")),
        ({"skin": "#112233"}, None, False, ("✓", "off")),
    ],
)
def test_the_table_says_who_presents_a_3d_page(tmp_path, monkeypatch, look, head, on, row):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    folder = tmp_path / "product-demo"
    folder.mkdir()
    if head:
        look = {**look, "head": HEAD_FILE}
        (folder / HEAD_FILE).write_text(json.dumps({"version": HEAD_VERSION, **head}))
    (folder / "config.json").write_text(
        json.dumps({"character": look, "defaults": {"character": on}})
    )

    mark, now = row
    assert (mark, "3D character", now) in setup_status.settings_rows(own_voice.status())


@pytest.mark.parametrize(
    ("saved", "change", "row"),
    [
        (False, {}, ("✓", "none yet")),
        (True, {}, ("✓", "on, drawn from your photo")),
        (True, {"doodle": False}, ("✓", "off")),
        (True, {"face": 0}, ("✗", "the saved doodle can't be used")),
    ],
)
def test_the_table_says_who_presents_a_flat_page(tmp_path, monkeypatch, saved, change, row):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    if saved:
        look = Path(__file__).parent / "fixtures" / "doodle-look.json"
        doodle.save(json.loads(look.read_text()))
    if "doodle" in change:
        own_voice.save_defaults(change)
    if "face" in change:
        (tmp_path / "product-demo" / doodle.FACE_FILE).write_text("{}")

    mark, now = row
    assert (mark, "2D doodle", now) in setup_status.settings_rows(own_voice.status())


def test_the_table_tells_a_ready_made_character_from_a_look(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    character.pick(str(ready_made_file(tmp_path)))

    row = ("✓", "3D character", "on, a ready-made one")
    assert row in setup_status.settings_rows(own_voice.status())
