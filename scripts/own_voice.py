#!/usr/bin/env python3
"""Reuse a registered voice, or serve a local microphone recorder for it; --status reports what
is saved, --preview speaks a sample, --photo saves own_photo, --save-defaults saves the settings
chosen in the setup skill."""

import argparse
import base64
import binascii
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import NamedTuple

from demo_spec import SpecError, validate_spec
from proc import ffprobe_cmd
from tts import BACKENDS, TtsError, generate
from voice_config import (
    DEFAULT_LANGUAGE,
    DEFAULT_VOICE,
    LANGUAGES,
    QWEN_MODEL,
    check_platform,
    check_voice_name,
    probe_reference,
    read_registry,
    registry_path,
    resolve_voice_config,
    saved_photo,
    saved_voices,
    select_voice,
    spoken_language,
)


class Sample(NamedTuple):
    """What to read aloud when recording (10-20 s), and what the clone says in a preview."""

    passage: str
    preview: str


SAMPLES = {
    "English": Sample(
        "Hello, this is my voice. I will use it to guide you through a short product "
        "demonstration. We will look at the main features together, one step at a time, "
        "and explain how they work in everyday use.",
        "Hello, this is how I will sound in your next product demo.",
    ),
    "German": Sample(
        "Hallo, das ist meine Stimme. Ich führe Sie damit durch eine kurze Produktvorführung. "
        "Wir schauen uns gemeinsam die wichtigsten Funktionen an, Schritt für Schritt, und ich "
        "erkläre, wie sie Ihnen im Alltag helfen können.",
        "Hallo, so werde ich in Ihrer nächsten Produktvorführung klingen.",
    ),
}
MAX_UPLOAD = 16 * 1024 * 1024
SPEC_FIELDS = ("voice", "avatar", "viewport", "device")
SWITCHES = ("burn_subs", "character")
DEFAULT_FIELDS = SPEC_FIELDS + SWITCHES


def run(command):
    return subprocess.run(command, capture_output=True, text=True, check=True, timeout=30).stdout


def sample(language, kind, text=None):
    """So an own ``--text`` always wins, and a language without a built-in sample asks for one."""
    if text and text.strip():
        return text.strip()
    if language not in SAMPLES:
        raise ValueError(f"no built-in {kind} in {language}; pass one with --text")
    return getattr(SAMPLES[language], kind)


def voice_problem(name):
    """So status, the recorder and saving agree on which voices need no new recording."""
    try:
        config = resolve_voice_config({"profile": name}, "qwen3", Path.cwd())
        probe_reference(config["reference_audio"], run)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return str(exc)
    return None


def voice_status(name, saved):
    """So a broken voice is listed with its reason instead of hiding the working ones."""
    language = saved.get("language", DEFAULT_LANGUAGE) if isinstance(saved, dict) else None
    problem = voice_problem(name)
    entry = {"name": name, "language": language, "ready": problem is None}
    return {**entry, "reason": problem} if problem else entry


def can_clone():
    """So nobody is offered a recording that this machine can't turn into speech."""
    try:
        check_platform()
    except ValueError:
        return False
    return True


def status(language=None):
    """So one call settles every saved setting, with the voice for ``language`` already picked."""
    try:
        saved_photo()
        photo = True
    except ValueError:
        photo = False
    try:
        registry = read_registry()
        voices = [voice_status(name, saved) for name, saved in saved_voices(registry).items()]
        problem = {}
    except (ValueError, OSError) as exc:
        registry, voices, problem = {}, [], {"reason": str(exc)}
    defaults = registry.get("defaults", {})
    usable = {voice["name"]: voice["language"] for voice in voices if voice["ready"]}
    voice, choices = select_voice(defaults.get("voice"), usable, language)
    return {
        "ready": bool(usable),
        "voice": voice,
        "choices": choices,
        "voices": voices,
        "can_clone": can_clone(),
        "photo": photo,
        "look": bool(registry.get("character")),
        "defaults": defaults,
        **problem,
    }


def write_registry(data, temporary):
    pending = Path(temporary) / "config.json"
    pending.write_text(json.dumps(data, indent=2) + "\n")
    pending.replace(registry_path())


def remove_replaced(name):
    """Delete a recording or photo the registry no longer points at, but only inside the registry folder."""
    directory = registry_path().parent
    if name and (directory / name).resolve().parent == directory.resolve():
        (directory / name).unlink(missing_ok=True)


def register_photo(source):
    """Copy a decodable image beside the registry as own_photo, replacing an earlier one."""
    source = Path(source).expanduser()
    output = run(ffprobe_cmd(source, "stream=width,height", "v"))
    streams = json.loads(output).get("streams") or [{}]
    if not streams[0].get("width") or not streams[0].get("height"):
        raise ValueError(f"{source} is not an image")
    directory = registry_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    data = read_registry()
    previous = (
        data.get("own_photo", {}).get("image") if isinstance(data.get("own_photo"), dict) else None
    )
    name = f"own_photo-{uuid.uuid4().hex}{source.suffix.lower()}"
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        shutil.copyfile(source, directory / name)
        data["own_photo"] = {"image": name}
        write_registry(data, temporary)
    remove_replaced(previous)
    return directory / name


def save_defaults(settings):
    """Merge ``settings`` into the saved defaults after checking them as a demo spec would.

    ``avatar: false`` means no presenter even when own_photo exists; ``burn_subs`` is compose's
    subtitle policy, ``character`` whether 3D pages have theirs (character.py). Pronunciations belong to a product's demo, not to every demo."""
    if not isinstance(settings, dict) or set(settings) - set(DEFAULT_FIELDS):
        raise ValueError(f"defaults must be a JSON object with only {', '.join(DEFAULT_FIELDS)}")
    for switch in SWITCHES:
        if switch in settings and not isinstance(settings[switch], bool):
            raise ValueError(f"{switch} must be true or false")
    voice = settings.get("voice") or {}
    if "pronounce" in voice:
        raise ValueError("voice.pronounce belongs in the demo spec, not the defaults")
    if voice.get("backend", "qwen3") not in BACKENDS:
        raise ValueError(f"voice.backend must be one of {', '.join(BACKENDS)}")
    spec = {key: settings[key] for key in SPEC_FIELDS if key in settings}
    if spec.get("avatar") is False:
        del spec["avatar"]
    try:
        validate_spec({**spec, "scenes": [{"id": "x", "url": "x", "narration": "x"}]})
    except SpecError as exc:
        raise ValueError(str(exc)) from exc
    directory = registry_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    data = read_registry()
    data["defaults"] = {**data.get("defaults", {}), **settings}
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        write_registry(data, temporary)


def register(payload, name=DEFAULT_VOICE, language=DEFAULT_LANGUAGE, replace=False):
    """Validate audio before atomically registering it. Replace a usable voice only on request."""
    check_voice_name(name)
    language = spoken_language(language)
    if not replace and voice_problem(name) is None:
        raise ValueError(f"{name} is already registered; the existing recording was kept")
    if not isinstance(payload, dict):
        raise ValueError("Expected a recording and transcript")
    transcript = payload.get("transcript")
    if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 5000:
        raise ValueError("Enter the exact words you spoke (up to 5000 characters)")
    try:
        audio = base64.b64decode(payload.get("audio", ""), validate=True)
    except (ValueError, TypeError, binascii.Error) as exc:
        raise ValueError("Invalid audio upload") from exc
    if not audio or len(audio) > MAX_UPLOAD:
        raise ValueError("Empty or oversized recording")
    directory = registry_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        source = Path(temporary) / "recording"
        target = Path(temporary) / "reference.wav"
        source.write_bytes(audio)
        # No remote inputs or playlists: only decode the uploaded local recording.
        run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file,pipe",
                "-i",
                str(source),
                "-t",
                "31",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "pcm_s16le",
                str(target),
            ]
        )
        import array
        import math
        import wave

        with wave.open(str(target)) as wav:
            duration = wav.getnframes() / wav.getframerate()
            samples = array.array("h", wav.readframes(wav.getnframes()))
        if not 3 <= duration <= 30:
            raise ValueError("Record between 3 and 30 seconds, then try again")
        rms = math.sqrt(sum(value * value for value in samples) / len(samples))
        if rms < 30:
            raise ValueError("The recording is too quiet. Check your microphone and try again")
        # A clip cut off mid-word makes qwen3 speak the missing words at the start of every scene.
        tail = samples[-int(0.3 * 24000) :]
        if math.sqrt(sum(value * value for value in tail) / len(tail)) > 0.25 * rms:
            raise ValueError(
                "The recording ends mid-speech. Pause a moment after your last word, then press Stop"
            )
        data = read_registry()
        voices = saved_voices(data)
        old = voices.get(name)
        previous = old.get("reference_audio") if isinstance(old, dict) else None
        audio_name = f"{name}-{uuid.uuid4().hex}.wav"
        target.replace(directory / audio_name)
        voices[name] = {
            "backend": "qwen3",
            "model": QWEN_MODEL,
            "reference_audio": audio_name,
            "reference_text": transcript.strip(),
            "language": language,
        }
        data.pop(DEFAULT_VOICE, None)  # saved_voices already carried the old entry over
        data["voices"] = voices
        write_registry(data, temporary)
    remove_replaced(previous)


def preview(name, text=None, backend="qwen3", speed=1):
    """So the user judges a voice by ear before it narrates a demo; returns the WAV's path."""
    check_voice_name(name)
    if backend == "qwen3":
        voice = {"backend": backend, "profile": name, "speed": speed}
        language = resolve_voice_config(voice, backend, Path.cwd())["language"].capitalize()
    else:
        voice = {"backend": backend, "voice": name, "speed": speed}
        language = DEFAULT_LANGUAGE
    scene = {"id": f"preview-{name}", "narration": sample(language, "preview", text)}
    directory = registry_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        generate({"voice": voice, "scenes": [scene]}, backend, Path(temporary), os.environ)
        spoken = f"{scene['id']}.wav"
        return (Path(temporary) / spoken).replace(directory / spoken)


def recorder_page(token, name, language, passage):
    """Escapes every value in one pass, so a passage can't inject markup or another placeholder."""
    values = {
        "TOKEN": token,
        "NAME": name,
        "LANGUAGE": language,
        "LANG": LANGUAGES[language.lower()],
        "PASSAGE": passage,
    }
    page = Path(__file__).with_name("own_voice.html").read_text()
    return re.sub(r"__([A-Z]+)__", lambda match: html.escape(values[match[1]]), page)


def recorder_server(name=DEFAULT_VOICE, language=DEFAULT_LANGUAGE, text=None, replace=False):
    check_voice_name(name)
    language = spoken_language(language)
    token = secrets.token_urlsafe(32)
    page = recorder_page(token, name, language, sample(language, "passage", text))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, code, body, mime="application/json"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; media-src blob:; connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def discard_body(self):
            # Closing with the body unread makes macOS reset the connection before the
            # client reads the response.
            length = self.headers.get("Content-Length", "0")
            if length.isdigit() and 0 < int(length) <= MAX_UPLOAD:
                self.connection.settimeout(15)
                self.rfile.read(int(length))

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.valid_host() or self.path != f"/{token}":
                self.respond(404, "{}")
                return
            self.respond(200, page, "text/html; charset=utf-8")

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if (
                not self.valid_host()
                or self.path != f"/{token}/save"
                or self.headers.get("Origin") != origin
            ):
                self.discard_body()
                self.respond(403, json.dumps({"error": "Invalid recording request"}))
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_UPLOAD:
                    raise ValueError("Empty or oversized recording")
                self.connection.settimeout(15)
                register(json.loads(self.rfile.read(length)), name, language, replace)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                self.respond(400, json.dumps({"error": str(exc)}))
                return
            self.respond(200, json.dumps({"ready": True, "name": name}))
            self.server.saved = True

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 1
    server.saved = False
    return server, f"http://127.0.0.1:{server.server_port}/{token}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--status", action="store_true", help="check registration without recording"
    )
    parser.add_argument(
        "--name", default=DEFAULT_VOICE, help="the voice to record (default: %(default)s)"
    )
    parser.add_argument(
        "--language",
        help=f"what the recording is spoken in (default: {DEFAULT_LANGUAGE}); "
        "with --status, the narration's language, to pick its voice",
    )
    parser.add_argument(
        "--text", help="the passage to read, or the sentence to preview, instead of the built-in"
    )
    parser.add_argument(
        "--replace", action="store_true", help="record this voice again over the registered one"
    )
    parser.add_argument(
        "--preview", metavar="NAME", help="speak a short sample with this voice and print its path"
    )
    parser.add_argument(
        "--backend",
        choices=("qwen3", "kokoro"),
        default="qwen3",
        help="with --preview: qwen3 for a recorded voice (default), kokoro for a free one",
    )
    parser.add_argument(
        "--speed", type=float, default=1, help="with --preview: 0.5 to 2 (default: %(default)s)"
    )
    parser.add_argument(
        "--no-open", action="store_true", help="print the recorder URL without opening it"
    )
    parser.add_argument(
        "--photo", metavar="PATH", help="save this photo as own_photo, the presenter bubble"
    )
    parser.add_argument(
        "--save-defaults",
        metavar="JSON",
        help=f"merge these settings ({', '.join(DEFAULT_FIELDS)}) into the saved defaults",
    )
    args = parser.parse_args(argv)
    try:
        language = spoken_language(args.language) if args.language else None
    except ValueError as exc:
        parser.error(str(exc))
    if args.preview:
        try:
            path = preview(args.preview, args.text, args.backend, args.speed)
        except (ValueError, OSError, TtsError) as exc:
            print(json.dumps({"preview": None, "reason": str(exc)}), flush=True)
            return 1
        print(json.dumps({"preview": str(path)}), flush=True)
        return 0
    if args.save_defaults:
        try:
            save_defaults(json.loads(args.save_defaults))
        except (ValueError, OSError) as exc:
            print(json.dumps({"defaults": False, "reason": str(exc)}), flush=True)
            return 1
        print(json.dumps(status()), flush=True)
        return 0
    if args.photo:
        try:
            register_photo(args.photo)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print(json.dumps({"photo": False, "reason": str(exc)}), flush=True)
            return 1
        print(json.dumps(status()), flush=True)
        return 0
    result = status(language)
    if args.status or "reason" in result:
        print(json.dumps(result), flush=True)
        return 0 if result["ready"] else 1
    if not args.replace and any(v["ready"] and v["name"] == args.name for v in result["voices"]):
        print(json.dumps(result), flush=True)
        return 0
    missing = [tool for tool in ("ffmpeg", "ffprobe") if not shutil.which(tool)]
    if missing:
        parser.error(f"install {' and '.join(missing)} first; a recording can't be saved without")
    try:
        server, url = recorder_server(
            args.name, language or DEFAULT_LANGUAGE, args.text, args.replace
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result), flush=True)
    print(f"Record your voice: {url}", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        with server:
            while not server.saved:
                server.handle_request()
    except KeyboardInterrupt:
        return 1
    print(json.dumps({"ready": True, "name": args.name}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
