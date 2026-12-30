import base64
import html
import io
import json
import math
import re
import shutil
import struct
import subprocess
import threading
import urllib.error
import urllib.request
import wave
from pathlib import Path

import pytest

import own_voice
import tts
import voice_config
from tts import choose_backend

# Registering a voice converts the recording with ffmpeg.
pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg/ffprobe"
)


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path / "product-demo" / "config.json"


def recording(seconds=4, silent=False, pause=0.5):
    """Speech-like tone for ``seconds``, ending in ``pause`` seconds of silence."""
    buffer = io.BytesIO()
    speech = int((seconds - pause) * 24000)
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        wav.writeframes(
            b"".join(
                struct.pack("<h", 0 if silent or i >= speech else int(4000 * math.sin(i / 10)))
                for i in range(int(seconds * 24000))
            )
        )
    return {"audio": base64.b64encode(buffer.getvalue()).decode(), "transcript": "My exact words."}


def resolved(name):
    return voice_config.resolve_voice_config({"profile": name}, "qwen3", Path("/tmp"))


def never_record(monkeypatch):
    monkeypatch.setattr(
        own_voice, "recorder_server", lambda *_: pytest.fail("must not start the recorder")
    )


def test_register_and_reuse_without_prompt(registry, monkeypatch):
    assert not own_voice.status()["ready"]
    own_voice.register(recording())
    assert own_voice.status()["ready"]
    before = registry.read_bytes()
    never_record(monkeypatch)
    monkeypatch.setattr(
        own_voice.webbrowser, "open", lambda _: pytest.fail("must not open browser")
    )
    assert own_voice.main([]) == 0
    assert registry.read_bytes() == before
    config = voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))
    assert Path(config["reference_audio"]).parent == registry.parent
    assert config["reference_text"] == "My exact words."
    with pytest.raises(ValueError, match="already registered"):
        own_voice.register(recording())
    assert registry.read_bytes() == before


def test_replace_records_over_a_registered_voice(registry, monkeypatch):
    own_voice.register(recording())
    first = voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))[
        "reference_audio"
    ]

    class Server:
        saved = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def handle_request(self):
            own_voice.register({**recording(), "transcript": "New words."}, replace=replace)
            self.saved = True

    def fake_server(_name, _language, _text, flag):
        nonlocal replace
        replace = flag
        return Server(), "http://127.0.0.1:1/token"

    replace = None
    monkeypatch.setattr(own_voice, "recorder_server", fake_server)
    assert own_voice.main(["--replace", "--no-open"]) == 0
    config = voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))
    assert replace is True and config["reference_text"] == "New words."
    assert config["reference_audio"] != first and not Path(first).exists()


def test_profile_selects_local_backend_before_api_keys():
    spec = {"voice": {"profile": "own_voice"}}
    assert choose_backend(None, spec, {"OPENAI_API_KEY": "secret"}) == "qwen3"
    assert choose_backend("kokoro", spec, {}) == "kokoro"


def test_missing_and_broken_registration(registry):
    with pytest.raises(ValueError, match="needs setup"):
        voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))
    registry.parent.mkdir()
    registry.write_text(
        json.dumps({"own_voice": {"reference_audio": "gone.wav", "reference_text": "Hello"}})
    )
    assert not own_voice.status()["ready"]
    own_voice.register(recording())
    assert own_voice.status()["ready"]


@pytest.mark.parametrize(
    "payload",
    [
        recording(1),
        recording(4, True),
        recording(4, pause=0),
        {"audio": "bad!", "transcript": "Hello"},
        {"audio": "AAAA", "transcript": ""},
    ],
)
def test_invalid_recordings_are_not_registered(registry, payload):
    with pytest.raises(ValueError):
        own_voice.register(payload)
    assert not registry.exists()


def test_status_does_not_start_recording(registry, monkeypatch):
    never_record(monkeypatch)
    assert own_voice.main(["--status"]) == 1


def test_recorder_page_disables_voice_processing(registry):
    server, url = own_voice.recorder_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(url) as response:
            html = response.read().decode()
        audio_options = re.search(r"getUserMedia\(\{\s*audio:\s*(.*?)\}\)", html, re.S)
        assert audio_options is not None
        for constraint in ("echoCancellation", "noiseSuppression", "autoGainControl"):
            assert re.search(rf"\b{constraint}\s*:\s*false\b", audio_options[1]), constraint
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node on PATH")
def test_recorder_page_shows_whether_it_hears_the_user(registry):
    server, url = own_voice.recorder_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    script = Path(__file__).parent / "overlay" / "recorder-flow.mjs"
    try:
        result = subprocess.run(["node", script, url], capture_output=True, text=True, timeout=60)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    if "no Chrome" in result.stdout:
        pytest.skip("needs Chrome")
    assert result.returncode == 0, result.stdout + result.stderr


def test_recorder_page_and_save_require_same_origin(registry):
    server, url = own_voice.recorder_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(url) as response:
            html = response.read().decode()
        assert "getUserMedia" in html and "__TOKEN__" not in html
        request = urllib.request.Request(
            url + "/save",
            data=json.dumps(recording()).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request)
        assert exc.value.code == 403
        request.add_header("Origin", f"http://127.0.0.1:{server.server_port}")
        with urllib.request.urlopen(request) as response:
            assert json.load(response)["ready"]
        assert server.saved and own_voice.status()["ready"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_profile_cannot_mix_new_audio_with_old_transcript(registry):
    with pytest.raises(ValueError, match="together"):
        voice_config.resolve_voice_config(
            {"profile": "own_voice", "reference_audio": "new.wav"}, "qwen3", Path("/tmp")
        )


def test_saved_profile_cannot_carry_pronunciations(registry):
    own_voice.register(recording())
    saved = json.loads(registry.read_text())
    saved["voices"]["own_voice"]["pronounce"] = {"OOS": "out-of-stock"}
    registry.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="pronounce belongs in the demo spec"):
        voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))


PHOTO = Path(__file__).resolve().parent.parent / "assets" / "avatars" / "huijo.png"


def test_photo_is_saved_beside_the_registry_and_replaced(registry):
    assert not own_voice.status()["photo"]
    own_voice.register(recording())
    first = own_voice.register_photo(PHOTO)
    assert own_voice.status()["photo"]
    assert voice_config.saved_photo() == first.resolve()
    assert first.parent == registry.parent and first.read_bytes() == PHOTO.read_bytes()
    second = own_voice.register_photo(PHOTO)
    assert voice_config.saved_photo() == second.resolve() and not first.exists()
    config = voice_config.resolve_voice_config({"profile": "own_voice"}, "qwen3", Path("/tmp"))
    assert config["reference_text"] == "My exact words."


def test_photo_without_a_voice_and_a_non_image_is_rejected(registry, tmp_path):
    assert own_voice.main(["--photo", str(PHOTO)]) == 0
    assert own_voice.status()["photo"] and not own_voice.status()["ready"]
    text = tmp_path / "notes.txt"
    text.write_text("not a photo")
    with pytest.raises((ValueError, subprocess.SubprocessError)):
        own_voice.register_photo(text)
    assert voice_config.saved_photo().suffix == ".png"


def test_missing_photo_needs_setup(registry):
    with pytest.raises(ValueError, match="own_photo needs setup"):
        voice_config.saved_photo()


def test_defaults_are_saved_merged_and_reported(registry, capsys):
    assert own_voice.status()["defaults"] == {}
    own_voice.register(recording())
    before = json.loads(registry.read_text())["voices"]
    assert (
        own_voice.main(
            [
                "--save-defaults",
                json.dumps(
                    {
                        "voice": {"backend": "kokoro", "voice": "am_michael", "speed": 1.1},
                        "avatar": False,
                    }
                ),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["defaults"]["avatar"] is False
    own_voice.save_defaults({"burn_subs": False, "viewport": {"width": 1280, "height": 720}})
    own_voice.save_defaults({"device": "phone"})
    assert own_voice.status()["defaults"] == {
        "voice": {"backend": "kokoro", "voice": "am_michael", "speed": 1.1},
        "avatar": False,
        "burn_subs": False,
        "viewport": {"width": 1280, "height": 720},
        "device": "phone",
    }
    assert json.loads(registry.read_text())["voices"] == before


@pytest.mark.parametrize(
    "settings",
    [
        {"colour": "red"},
        {"burn_subs": "yes"},
        {"voice": {"backend": "robot"}},
        {"voice": {"speed": 3}},
        {
            "voice": {
                "backend": "qwen3",
                "profile": "own_voice",
                "pronounce": {"OOS": "out of stock"},
            }
        },
        {"avatar": {"profile": "own_photo", "corner": "middle"}},
        {"viewport": {"width": 0, "height": 720}},
        {"device": "tablet"},
        [],
    ],
)
def test_invalid_defaults_are_not_saved(registry, settings):
    with pytest.raises(ValueError):
        own_voice.save_defaults(settings)
    assert not registry.exists()
    assert own_voice.main(["--save-defaults", json.dumps(settings)]) == 1


def test_voices_coexist_and_replacing_one_leaves_the_others(registry):
    own_voice.register(recording(), "english")
    own_voice.register(recording(), "german", "german")
    english, german = resolved("english"), resolved("german")
    assert (english["language"], german["language"]) == ("english", "german")

    own_voice.register({**recording(), "transcript": "Neu."}, "german", "German", replace=True)
    assert resolved("english") == english and Path(english["reference_audio"]).exists()
    assert resolved("german")["reference_text"] == "Neu."
    assert not Path(german["reference_audio"]).exists()


def old_registry(registry):
    """What a version without voice names wrote."""
    own_voice.register(recording())
    data = json.loads(registry.read_text())
    registry.write_text(json.dumps({"own_voice": data["voices"]["own_voice"], "defaults": {}}))
    return resolved("own_voice")


def test_next_registration_moves_the_old_entry_and_keeps_its_audio(registry):
    before = old_registry(registry)
    assert own_voice.status()["ready"]
    own_voice.register(recording(), "german", "German")
    data = json.loads(registry.read_text())
    assert "own_voice" not in data and set(data["voices"]) == {"own_voice", "german"}
    assert resolved("own_voice") == before and Path(before["reference_audio"]).exists()


def test_replacing_the_old_entry_deletes_only_its_audio(registry):
    before = old_registry(registry)
    own_voice.register(recording(), replace=True)
    data = json.loads(registry.read_text())
    assert "own_voice" not in data and own_voice.status()["ready"]
    assert not Path(before["reference_audio"]).exists()


@pytest.mark.parametrize("name", ["", "../evil", "a/b", "/abs", ".hidden", "-x", "My Voice", "a\n"])
def test_invalid_voice_names_are_rejected_everywhere(registry, monkeypatch, capsys, name):
    with pytest.raises(ValueError, match="voice name"):
        own_voice.register(recording(), name)
    with pytest.raises(ValueError, match="voice name"):
        own_voice.preview(name)
    with pytest.raises(SystemExit):
        own_voice.main(["--no-open", f"--name={name}"])
    assert "voice name" in capsys.readouterr().err
    assert not registry.exists()


def test_status_lists_voices_and_picks_one_for_the_language(registry, capsys):
    own_voice.register(recording(), "english")
    own_voice.register(recording(), "german", "German")
    own_voice.save_defaults({"voice": {"backend": "qwen3", "profile": "english", "speed": 1.1}})
    data = json.loads(registry.read_text())
    data["voices"]["lost"] = {"reference_audio": "gone.wav", "reference_text": "Hi."}
    registry.write_text(json.dumps(data))

    assert own_voice.main(["--status", "--language", "german"]) == 0
    result = json.loads(capsys.readouterr().out)
    reason = result["voices"][2].pop("reason")
    assert "gone.wav" in reason and isinstance(result.pop("can_clone"), bool)
    assert result == {
        "ready": True,
        "voice": {"backend": "qwen3", "profile": "german", "speed": 1.1, "language": "German"},
        "choices": [],
        "voices": [
            {"name": "english", "language": "English", "ready": True},
            {"name": "german", "language": "German", "ready": True},
            {"name": "lost", "language": "English", "ready": False},
        ],
        "photo": False,
        "look": False,
        "doodle": False,
        "defaults": data["defaults"],
    }

    own_voice.register(recording(), "german2", "German")
    result = own_voice.status("German")
    assert result["voice"] is None and result["choices"] == ["german", "german2"]


@pytest.mark.parametrize("machine, expected", [("arm64", True), ("x86_64", False)])
def test_status_says_whether_this_machine_can_clone(registry, monkeypatch, machine, expected):
    monkeypatch.setattr(voice_config.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(voice_config.platform, "machine", lambda: machine)
    assert own_voice.status()["can_clone"] is expected


def test_damaged_registry_is_reported_before_anyone_records(registry, monkeypatch, capsys):
    registry.parent.mkdir()
    registry.write_text("[]")
    never_record(monkeypatch)
    assert own_voice.main([]) == 1
    assert "JSON object" in json.loads(capsys.readouterr().out)["reason"]


def page(*args):
    server, url = own_voice.recorder_server(*args)
    threading.Thread(target=server.handle_request, daemon=True).start()
    with server, urllib.request.urlopen(url) as response:
        return response.read().decode()


def test_german_page_shows_the_voice_and_a_german_passage(registry):
    text = page("german", "German")
    assert "<strong>german</strong>" in text and "<strong>German</strong>" in text
    passage = re.search(r'<textarea id="transcript" lang="de">(.*?)</textarea>', text, re.S)[1]
    assert "Ich führe Sie" in passage and "können" in passage


def test_own_passage_is_escaped(registry):
    passage = "</textarea><script>alert('x')</script> __TOKEN__ & co"
    text = page("french", "French", passage)
    shown = re.search(r'<textarea id="transcript" lang="fr">(.*?)</textarea>', text, re.S)[1]
    assert html.unescape(shown) == passage


@pytest.mark.parametrize(
    "args, message", [(["--language", "Korean"], "--text"), (["--language", "Dutch"], "Dutch")]
)
def test_recorder_needs_a_passage_it_can_show(registry, monkeypatch, capsys, args, message):
    monkeypatch.setattr(own_voice.webbrowser, "open", lambda _: pytest.fail("must not open"))
    with pytest.raises(SystemExit):
        own_voice.main(["--name", "other", *args])
    captured = capsys.readouterr()
    assert message in captured.err and captured.out == ""


@pytest.fixture
def spoken(monkeypatch):
    """A synthesiser that writes a tone; returns what it was asked to say."""
    asked = []

    def synthesize(scenes, config, directory, _env, _transport):
        for scene in scenes:
            asked.append((scene["narration"], config["reference_text"], config["language"]))
            raw = directory / "raw.wav"
            raw.write_bytes(base64.b64decode(recording()["audio"]))
            yield scene["id"], raw

    monkeypatch.setitem(tts.BACKENDS, "qwen3", tts.Backend(synthesize))
    return asked


def test_preview_speaks_the_voices_own_language(registry, spoken, capsys):
    own_voice.register(recording(), "german", "German")
    assert own_voice.main(["--preview", "german"]) == 0
    path = Path(json.loads(capsys.readouterr().out)["preview"])
    assert path == registry.parent / "preview-german.wav" and tts.measure_seconds(path) > 0
    [(text, reference, language)] = spoken
    assert "nächsten" in text and (reference, language) == ("My exact words.", "german")
    assert not (registry.parent / "durations.json").exists()

    assert own_voice.main(["--preview", "german", "--text", "Guten Tag."]) == 0
    assert spoken[1][0] == "Guten Tag."


def test_preview_explains_what_is_missing(registry, spoken, capsys):
    own_voice.register(recording(), "french", "French")
    assert own_voice.main(["--preview", "french"]) == 1
    assert "--text" in json.loads(capsys.readouterr().out)["reason"]
    assert own_voice.main(["--preview", "freddy"]) == 1
    assert "registered: french" in json.loads(capsys.readouterr().out)["reason"]
    assert spoken == []


def test_free_voice_can_be_heard_before_anything_is_saved(registry, monkeypatch, capsys):
    asked = []

    def synthesize(scenes, config, directory, _env, _transport):
        asked.append((config["voice"], config["speed"]))
        raw = directory / "raw.wav"
        raw.write_bytes(base64.b64decode(recording()["audio"]))
        yield scenes[0]["id"], raw

    monkeypatch.setitem(tts.BACKENDS, "kokoro", tts.Backend(synthesize))
    assert own_voice.main(["--preview", "bf_emma", "--backend", "kokoro", "--speed", "0.9"]) == 0
    assert Path(json.loads(capsys.readouterr().out)["preview"]).is_file()
    assert asked == [("bf_emma", 0.9)] and not registry.exists()


def test_recorder_stays_closed_until_a_recording_can_be_saved(registry, monkeypatch, capsys):
    never_record(monkeypatch)
    monkeypatch.setattr(own_voice.shutil, "which", lambda _name: None)
    with pytest.raises(SystemExit):
        own_voice.main(["--name", "english"])
    assert "install ffmpeg and ffprobe first" in capsys.readouterr().err
