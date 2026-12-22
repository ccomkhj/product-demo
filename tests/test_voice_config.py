import json
from pathlib import Path

import pytest

import voice_config

PHOTO = Path(__file__).resolve().parent.parent / "assets" / "avatars" / "huijo.png"
# Read at import, before the autouse fixture swaps in temporary folders.
SHIPPED_LEGACY_DIRS = voice_config.LEGACY_DIRS


def save_photo(directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "me.png").write_bytes(PHOTO.read_bytes())
    (directory / "config.json").write_text(json.dumps({"own_photo": {"image": "me.png"}}))


def test_registry_lives_under_xdg_config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    save_photo(tmp_path / "xdg" / "product-demo")
    assert voice_config.saved_photo() == (tmp_path / "xdg" / "product-demo" / "me.png").resolve()


def test_registry_falls_back_to_dot_config_in_home(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    save_photo(tmp_path / ".config" / "product-demo")
    assert (
        voice_config.saved_photo() == (tmp_path / ".config" / "product-demo" / "me.png").resolve()
    )


def test_old_registry_is_copied_once_and_kept(isolated_config):
    old = voice_config.LEGACY_DIRS[-1]
    save_photo(old)
    new = isolated_config / "config" / "product-demo"
    assert voice_config.saved_photo() == (new / "me.png").resolve()
    assert (old / "config.json").is_file() and (old / "me.png").is_file()

    (old / "config.json").write_text(json.dumps({"own_photo": {"image": "gone.png"}}))
    assert voice_config.saved_photo() == (new / "me.png").resolve()


def test_registry_of_an_old_skill_install_is_copied(tmp_path, monkeypatch, isolated_config):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(voice_config, "LEGACY_DIRS", SHIPPED_LEGACY_DIRS)
    save_photo(tmp_path / ".claude" / "skills" / "product-demo" / ".voices")
    new = isolated_config / "config" / "product-demo"
    assert voice_config.saved_photo() == (new / "me.png").resolve()


def test_first_old_registry_with_a_config_wins(isolated_config):
    empty, first, second = voice_config.LEGACY_DIRS
    empty.mkdir(parents=True)
    for old in (first, second):
        save_photo(old)
        (old / "from.txt").write_text(old.parent.name)
    new = isolated_config / "config" / "product-demo"
    assert voice_config.saved_photo() == (new / "me.png").resolve()
    assert (new / "from.txt").read_text() == first.parent.name


def test_no_old_registry_means_nothing_is_set_up(isolated_config):
    with pytest.raises(ValueError, match="own_photo needs setup"):
        voice_config.saved_photo()
    assert not (isolated_config / "config" / "product-demo").exists()


def write_voices(root, registry):
    directory = root / "config" / "product-demo"
    directory.mkdir(parents=True)
    for name in ("old.wav", "german.wav"):
        (directory / name).write_bytes(b"audio")
    (directory / "config.json").write_text(json.dumps(registry))
    return directory


def resolve(voice, tmp_path):
    return voice_config.resolve_voice_config(voice, "qwen3", tmp_path)


OLD = {"reference_audio": "old.wav", "reference_text": "Hello."}
GERMAN = {"reference_audio": "german.wav", "reference_text": "Hallo.", "language": "German"}


def test_voice_saved_before_voices_had_names_still_resolves(isolated_config, tmp_path):
    directory = write_voices(isolated_config, {"own_voice": OLD, "voices": {"german": GERMAN}})
    config = resolve({"profile": "own_voice"}, tmp_path)
    assert config["reference_audio"] == str((directory / "old.wav").resolve())
    assert resolve({"profile": "german"}, tmp_path)["reference_text"] == "Hallo."


def test_saved_language_applies_unless_the_spec_overrides_it(isolated_config, tmp_path):
    write_voices(isolated_config, {"voices": {"german": GERMAN}})
    assert resolve({"profile": "german"}, tmp_path)["language"] == "german"
    assert resolve({"profile": "german", "language": "French"}, tmp_path)["language"] == "french"


@pytest.mark.parametrize("name", ["freddy", "../german", "German"])
def test_unknown_voice_name_lists_the_registered_ones(isolated_config, tmp_path, name):
    write_voices(isolated_config, {"own_voice": OLD, "voices": {"german": GERMAN}})
    with pytest.raises(ValueError, match="registered: own_voice, german"):
        resolve({"profile": name}, tmp_path)


def clone(name, language=None, **fields):
    voice = {"backend": "qwen3", "profile": name, **fields}
    return {**voice, "language": language} if language else voice


KOKORO = {"backend": "kokoro", "voice": "am_michael", "speed": 1.1}
OWN_RECORDING = {"backend": "qwen3", "reference_audio": "/a.wav", "reference_text": "Hi."}
EN, DE, DE2 = {"en": "English"}, {"de": "German"}, {"de2": "German"}


@pytest.mark.parametrize(
    "default, usable, language, voice, choices",
    [
        # 1. A default that needs no registered voice stands.
        (KOKORO, {**EN, **DE}, "German", KOKORO, []),
        (KOKORO, {}, None, KOKORO, []),
        ({"backend": "say", "profile": "en"}, EN, "English", {"backend": "say", "profile": "en"}, []),
        (OWN_RECORDING, EN, "English", OWN_RECORDING, []),
        # 2. Voices recorded in the demo's language.
        (clone("de2"), {**EN, **DE, **DE2}, "German", clone("de2", "German"), []),
        (clone("en", "English"), {**EN, **DE}, "German", clone("de", "German"), []),
        (clone("en", speed=1.1, model="m"), {**EN, **DE}, "German",
         clone("de", "German", speed=1.1, model="m"), []),
        (None, {**EN, **DE}, "german", clone("de", "german"), []),
        (None, {"de": "german"}, "GERMAN", clone("de", "GERMAN"), []),
        (clone("en"), {**EN, **DE, **DE2}, "German", None, ["de", "de2"]),
        # 3. None in that language: one sample can speak another.
        (clone("de", "German"), {**EN, **DE}, "Korean", clone("de", "Korean"), []),
        (clone("gone"), EN, "Korean", clone("en", "Korean"), []),
        (None, EN, "Korean", clone("en", "Korean"), []),
        (None, {**EN, **DE}, "Korean", None, ["en", "de"]),
        # 4. No language given.
        (clone("de", speed=0.9), {**EN, **DE}, None, clone("de", speed=0.9), []),
        ({"profile": "en"}, EN, None, clone("en"), []),
        (clone("gone", "German"), EN, None, clone("en", "English"), []),
        (None, EN, None, clone("en", "English"), []),
        (clone("gone"), {**EN, **DE}, None, None, ["en", "de"]),
        # 5. Nothing usable.
        (None, {}, "German", None, []),
        (clone("gone"), {}, None, None, []),
    ],
)  # fmt: skip
def test_voice_selection(default, usable, language, voice, choices):
    assert voice_config.select_voice(default, usable, language) == (voice, choices)
