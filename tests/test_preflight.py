import json
import subprocess

import pytest

import preflight


@pytest.fixture
def local(tmp_path, monkeypatch):
    spec = tmp_path / "demo.json"
    spec.write_text(
        json.dumps(
            {
                "voice": {"backend": "say"},
                "scenes": [
                    {"id": "export", "url": "http://localhost", "narration": "Export a report."}
                ],
            }
        )
    )
    monkeypatch.setattr(preflight.shutil, "which", lambda name, **kw: "/bin/" + name)

    def run(argv, **kwargs):
        assert kwargs["timeout"] == 10
        assert argv[1:] in (["-version"], ["--version"], ["-v", "?"], ["-hide_banner", "-filters"])
        outputs = {"say": "Samantha  en_US  Voice", "node": "v22.12.0"}
        output = outputs.get(argv[0], " ... subtitles V->V subtitles")
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

    monkeypatch.setattr(preflight.subprocess, "run", run)
    monkeypatch.setattr(preflight.os, "environ", {"PATH": "/bin"})
    return spec


def check(report, name):
    return next(item for item in report["checks"] if item["id"] == name)


def test_ready_is_explicitly_local(local):
    report = preflight.run_checks(local)
    assert report["ready"] and report["scope"] == "local"
    assert report["selected_backend"] == "say"
    assert check(report, "browser")["status"] == "warning"
    assert list(local.parent.iterdir()) == [local]


@pytest.mark.parametrize("binary", ["ffmpeg", "ffprobe", "say"])
def test_missing_required_binary(local, monkeypatch, binary):
    monkeypatch.setattr(
        preflight.shutil, "which", lambda name, **kw: None if name == binary else "/bin/" + name
    )
    report = preflight.run_checks(local)
    assert not report["ready"]
    assert check(report, binary)["remedy"]


@pytest.mark.parametrize("failure", ["timeout", "exit", "permission"])
def test_broken_executable(local, monkeypatch, failure):
    def run(argv, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, 10)
        if failure == "permission":
            raise PermissionError("not executable")
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="private data")

    monkeypatch.setattr(preflight.subprocess, "run", run)
    report = preflight.run_checks(local)
    assert check(report, "ffmpeg")["status"] == "fail"
    assert "private data" not in json.dumps(report)


@pytest.mark.parametrize(
    "version,status",
    [("v20.19.0", "pass"), ("v22.12.1", "pass"), ("v24.0.0", "pass"), ("v22.11.0", "warning"),
     ("v21.7.3", "warning"), ("v18.20.4", "warning")],
)  # fmt: skip
def test_node_must_run_the_browser_mcp(local, monkeypatch, version, status):
    def run(argv, **kwargs):
        output = version if argv[0] == "node" else "Samantha  en_US  Voice"
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")

    monkeypatch.setattr(preflight.subprocess, "run", run)
    node = check(preflight.run_checks(local), "node")
    assert node["status"] == status
    assert status == "pass" or "Node 20.19+ or 22.12+" in node["remedy"]


def test_missing_node_warns(local, monkeypatch):
    monkeypatch.setattr(
        preflight.shutil, "which", lambda name, **kw: None if name == "node" else "/bin/" + name
    )
    report = preflight.run_checks(local)
    assert report["ready"] and check(report, "node")["status"] == "warning"


def test_unwritable_output(local, monkeypatch):
    def denied(**kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(preflight.tempfile, "TemporaryFile", denied)
    assert check(preflight.run_checks(local), "output")["status"] == "fail"


@pytest.mark.parametrize("policy,status", [(None, "warning"), (True, "fail"), (False, "pass")])
def test_subtitle_policy(local, monkeypatch, policy, status):
    monkeypatch.setattr(preflight, "burn_method", lambda **kw: None)
    assert check(preflight.run_checks(local, burn_subs=policy), "subtitles")["status"] == status


@pytest.mark.parametrize(
    "backend,key", [("openai", "OPENAI_API_KEY"), ("elevenlabs", "ELEVENLABS_API_KEY")]
)
def test_paid_credentials(local, monkeypatch, backend, key):
    monkeypatch.setitem(preflight.os.environ, key, "   ")
    assert not preflight.run_checks(local, backend=backend)["ready"]
    monkeypatch.setitem(preflight.os.environ, key, "SECRET-SENTINEL")
    report = preflight.run_checks(local, backend=backend)
    assert report["ready"] and report["selected_backend"] == backend
    assert "SECRET-SENTINEL" not in json.dumps(report)


def test_backend_precedence(local, monkeypatch):
    monkeypatch.setitem(preflight.os.environ, "OPENAI_API_KEY", "SECRET")
    assert preflight.run_checks(local)["selected_backend"] == "say"
    assert preflight.run_checks(local, backend="openai")["selected_backend"] == "openai"
    spec = json.loads(local.read_text())
    del spec["voice"]
    local.write_text(json.dumps(spec))
    assert preflight.run_checks(local)["selected_backend"] == "openai"


def test_kokoro_only_probes_uv(local):
    report = preflight.run_checks(local, backend="kokoro")
    assert report["ready"]
    assert "download" in check(report, "kokoro")["message"]


def test_say_voice(local):
    spec = json.loads(local.read_text())
    spec["voice"]["voice"] = "Missing"
    local.write_text(json.dumps(spec))
    assert check(preflight.run_checks(local), "voice")["status"] == "fail"


@pytest.mark.parametrize(
    "seconds,status", [(30, "pass"), (33, "pass"), (33.01, "warning"), (45, "warning")]
)
def test_duration_target(local, seconds, status):
    spec = json.loads(local.read_text())
    spec["target_duration_s"] = 30
    spec["scenes"][0]["narration"] = " ".join(["word"] * 100)
    local.write_text(json.dumps(spec))
    durations = local.parent / "durations.json"
    durations.write_text(json.dumps({"export": seconds, "unrelated": "ignored"}))
    report = preflight.run_checks(local, durations=durations)
    assert report["ready"]
    assert check(report, "duration")["status"] == status
    assert "narration" in check(report, "duration")["message"]


@pytest.mark.parametrize("value", [None, True, False, 0, -1, "30", float("nan"), float("inf")])
def test_invalid_duration(local, value):
    durations = local.parent / "durations.json"
    durations.write_text(json.dumps({"export": value}))
    assert not preflight.run_checks(local, durations=durations)["ready"]


@pytest.mark.parametrize("content", ["{}", "[]", "{broken"])
def test_bad_duration_file(local, content):
    durations = local.parent / "durations.json"
    durations.write_text(content)
    assert check(preflight.run_checks(local, durations=durations), "duration")["status"] == "fail"


def test_missing_duration_file(local):
    assert not preflight.run_checks(local, durations=local.parent / "missing")["ready"]


def test_duration_without_target(local):
    durations = local.parent / "durations.json"
    durations.write_text('{"export": 45}')
    result = check(preflight.run_checks(local, durations=durations), "duration")
    assert result["status"] == "pass" and "45" in result["message"]
    assert "no target" in result["message"]


@pytest.mark.parametrize(
    "seconds,status", [(1.2, "pass"), (6, "pass"), (6.01, "fail"), (655, "fail")]
)
def test_pace_flags_runaway_scene_without_target(local, seconds, status):
    durations = local.parent / "durations.json"
    durations.write_text(json.dumps({"export": seconds}))
    report = preflight.run_checks(local, durations=durations)
    result = check(report, "pace")
    assert result["status"] == status and report["ready"] == (status == "pass")
    if status == "fail":
        assert "export" in result["message"] and "3 words" in result["message"]
        assert "resynthesize" in result["remedy"]


def test_an_aside_is_paced_like_a_scene_but_adds_nothing_to_the_length(local):
    spec = json.loads(local.read_text())
    aside = {"id": "about-export", "part": "export", "state": "step=1", "narration": "The export."}
    local.write_text(json.dumps(spec | {"asides": [aside]}))
    durations = local.parent / "durations.json"

    durations.write_text(json.dumps({"export": 2.0, "about-export": 1.0}))
    report = preflight.run_checks(local, durations=durations)
    assert "duration: 2s " in check(report, "duration")["message"]

    durations.write_text(json.dumps({"export": 2.0, "about-export": 60}))
    result = check(preflight.run_checks(local, durations=durations), "pace")
    assert result["status"] == "fail" and "about-export" in result["message"]


def stills(*scenes):
    """The stills check for [(url, seconds, narration, actions)]."""
    spec = [
        {"id": f"s{i}", "url": u, "narration": n, "actions": a}
        for i, (u, _, n, a) in enumerate(scenes)
    ]
    return preflight._stills(spec, [seconds for _, seconds, _, _ in scenes])


def test_a_long_stretch_without_a_picture_change_is_named():
    words = "Open it now. " + "Then listen for a very long time to one picture. " * 4
    result = stills(
        ("p#a", 30, words, [{"type": "click", "at": "Open it"}, {"type": "point", "at": "listen"}])
    )

    assert result.status == "warning"
    assert '30s in s0 after "Open it"' in result.message


def test_a_click_a_scroll_or_another_page_starts_a_new_picture():
    click = {"type": "click", "at": "second half"}
    halves = "The first half is this. The second half is that."

    result = stills(("p#a", 24, halves, [click]), ("q", 14, "Another page.", []))

    assert result.status == "pass"
    assert "14s in s1 after it opens" in result.message


def test_the_next_scene_on_the_same_page_is_not_a_new_picture():
    result = stills(("p#a", 9, "One.", []), ("p#b", 9, "Two.", []))

    assert result.status == "warning"
    assert "18s in s0 after it opens" in result.message
