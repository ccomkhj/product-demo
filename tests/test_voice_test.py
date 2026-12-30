import json
import subprocess
from types import SimpleNamespace

import pytest

import voice_test
from voice_config import registry_path
from voice_test import VERSIONS, length_limit, make_takes, page, record_talk, speak

REFERENCES = {
    name: {"reference_audio": f"{name}.wav", "reference_text": f"{name} words"}
    for name in ("saved", "talk")
}


class FakeModel:
    sample_rate = 24000

    def __init__(self):
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(("generate", kwargs))
        return []

    def _generate_icl(self, **kwargs):
        self.calls.append(("icl", kwargs))
        return []


def test_versions_differ_only_in_what_they_test():
    model = FakeModel()
    for version in VERSIONS:
        reference = REFERENCES[version.recording]
        speak(model, version, "Hello.", reference, "english", lambda path, sample_rate: path)
    today, lower, talk, bare = model.calls
    assert today[0] == "generate" and today[1]["ref_text"] == "saved words"
    assert "repetition_penalty" not in today[1]
    assert lower[0] == "icl" and lower[1]["repetition_penalty"] == 1.05
    assert lower[1]["ref_audio"] == "saved.wav"
    assert talk[1] == {**lower[1], "ref_audio": "talk.wav", "ref_text": "talk words"}
    assert bare[0] == "generate" and "ref_text" not in bare[1]


def test_a_take_that_never_stops_is_redone_with_another_seed(tmp_path, monkeypatch):
    text = "Hello there."
    lengths = iter([length_limit(text), 1.0, 1.0])
    monkeypatch.setattr(voice_test, "write_take", lambda results, path: next(lengths))
    seeds = []
    order = {"A": VERSIONS[1]}
    redone = make_takes(
        FakeModel(),
        order,
        text,
        REFERENCES,
        "english",
        2,
        tmp_path,
        lambda *a, **k: a,
        seeds.append,
    )
    assert redone == {"A": 1}
    assert seeds == [1, 101, 2]


def test_takes_are_equally_loud(tmp_path):
    np = pytest.importorskip("numpy")
    import wave

    for name, level in (("quiet", 0.01), ("loud", 0.5)):
        chunk = SimpleNamespace(audio=np.full(2400, level), sample_rate=24000)
        assert voice_test.write_take([chunk, chunk], tmp_path / name) == pytest.approx(0.2)
    frames = [wave.open(str(tmp_path / n)).readframes(4800) for n in ("quiet", "loud")]
    assert frames[0] == frames[1]


def test_recording_stays_out_of_the_registry(tmp_path, monkeypatch):
    def recorder(command, env):
        folder = tmp_path / "recording" / "product-demo"
        assert env["XDG_CONFIG_HOME"] == str(tmp_path / "recording")
        voices = {"talk": {"reference_audio": "talk-1.wav", "reference_text": "hi"}}
        (folder / "config.json").write_text(json.dumps({"voices": voices}))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(voice_test.subprocess, "run", recorder)
    talk = record_talk(tmp_path, "english", "So, the funny thing is")
    assert talk["reference_audio"] == str(tmp_path / "recording/product-demo/talk-1.wav")
    assert not registry_path().exists()


def test_page_names_no_version_before_the_pick():
    order = dict(zip("ABCD", VERSIONS))
    before, script = page(order, dict.fromkeys(order, 0), "<b>Hi</b>", 2).split("<script>")
    assert "&lt;b&gt;Hi" in before
    assert before.count("<audio") == 8
    assert not any(version.label in before for version in VERSIONS)
    assert all(version.label in script for version in VERSIONS)
