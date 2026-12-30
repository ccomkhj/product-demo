#!/usr/bin/env python3
"""Print the installed tools and saved settings as one Markdown table for the setup skill to show."""

import platform
import re
import shutil
from pathlib import Path
from typing import NamedTuple

import doodle
from character import LookError, presenter
from compose import ComposeError, burn_method
from demo_spec import DEFAULT_VIEWPORT
from own_voice import status
from preflight import probe
from tts import KOKORO_DEFAULT_VOICE

READY, MISSING, OPEN = "✓", "✗", "–"
SERVICES = {"openai": "OpenAI", "elevenlabs": "ElevenLabs", "say": "macOS"}


class Row(NamedTuple):
    mark: str
    item: str
    now: str


def node_supported(version):
    """So an old Node is reported here, not as the browser's CONNECTION_CLOSED."""
    match = re.match(r"v(\d+)\.(\d+)", version)
    if not match:
        return False
    major, minor = int(match[1]), int(match[2])
    return major >= 23 or (major, minor) >= (22, 12) or (major == 20 and minor >= 19)


def node_version():
    try:
        return probe(["node", "--version"]).strip()
    except ComposeError:
        return None


def chrome_installed():
    """So a Safari or Firefox user learns it here, not when the first recording can't open."""
    if platform.system() == "Darwin":
        folders = (Path("/Applications"), Path.home() / "Applications")
        return any((folder / "Google Chrome.app").exists() for folder in folders)
    return any(map(shutil.which, ("google-chrome", "google-chrome-stable", "chrome")))


def tool_rows():
    missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
    node = node_version()
    renderer = burn_method(probe=probe)
    return [
        Row(MISSING, "Video tool", f"{' and '.join(missing)} missing")
        if missing
        else Row(READY, "Video tool", "ffmpeg installed"),
        Row(READY, "Browser tool", f"Node {node}")
        if node and node_supported(node)
        else Row(MISSING, "Browser tool", f"Node {node} is too old" if node else "Node missing"),
        Row(READY, "Google Chrome", "installed")
        if chrome_installed()
        else Row(MISSING, "Google Chrome", "missing"),
        Row(READY, "Subtitle tool", "installed")
        if renderer
        else Row(MISSING, "Subtitle tool", "librsvg missing"),
    ]


def voice_row(state):
    voice = state["voice"]
    if voice is None and state["choices"]:
        return Row(OPEN, "Voice", f"asked per demo: {', '.join(state['choices'])}")
    if voice is None and state["defaults"].get("voice"):
        return Row(MISSING, "Voice", "saved, but can't be used right now")
    if voice is None:
        return Row(OPEN, "Voice", "not chosen yet")
    backend = voice.get("backend")
    if backend == "qwen3":
        now = f"your own voice ({voice.get('profile', 'a recording')})"
    elif backend == "kokoro":
        now = f"free voice ({voice.get('voice', KOKORO_DEFAULT_VOICE)})"
    else:
        now = f"{SERVICES.get(backend, backend)} voice ({voice.get('voice', 'default')})"
    speed = voice.get("speed", 1)
    return Row(READY, "Voice", now if speed == 1 else f"{now}, speed {speed}")


def recording_rows(state):
    return [
        Row(READY, f"Recording: {voice['name']}", voice["language"])
        if voice["ready"]
        else Row(MISSING, f"Recording: {voice['name']}", voice["reason"])
        for voice in state["voices"]
    ]


def presenter_row(state):
    avatar = state["defaults"].get("avatar", {"profile": "own_photo"} if state["photo"] else False)
    if not avatar:
        return Row(READY, "Presenter photo", "none")
    if avatar.get("profile") and not state["photo"]:
        return Row(MISSING, "Presenter photo", "the saved photo is missing")
    return Row(READY, "Presenter photo", f"on, {avatar.get('corner', 'corner chosen per demo')}")


def character_row(state):
    if not state["defaults"].get("character", True):
        return Row(READY, "3D character", "off")
    if not state["look"]:
        return Row(READY, "3D character", "on, a neutral person")
    try:
        look = presenter()
    except LookError:
        return Row(MISSING, "3D character", "the saved look can't be used")
    if "model" in look:
        return Row(READY, "3D character", "on, a ready-made one")
    head = look.get("head")
    style = "a cartoon" if not head else "an anime portrait" if "drawn" in head else "realistic"
    return Row(READY, "3D character", f"on, your own look: {style}")


def doodle_row(state):
    if not state["doodle"]:
        return Row(READY, "2D doodle", "none yet")
    if not state["defaults"].get("doodle", True):
        return Row(READY, "2D doodle", "off")
    try:
        doodle.presenter()
    except LookError:
        return Row(MISSING, "2D doodle", "the saved doodle can't be used")
    return Row(READY, "2D doodle", "on, drawn from your photo")


def settings_rows(state):
    defaults = state["defaults"]
    viewport = defaults.get("viewport", DEFAULT_VIEWPORT)
    subtitles = "always visible" if defaults.get("burn_subs", True) else "separate file"
    return [
        *([Row(MISSING, "Saved settings", state["reason"])] if "reason" in state else []),
        voice_row(state),
        *recording_rows(state),
        presenter_row(state),
        character_row(state),
        doodle_row(state),
        Row(READY, "Subtitles", subtitles),
        Row(
            READY,
            "Video",
            f"{viewport['width']}×{viewport['height']}, {defaults.get('device', 'desktop')}",
        ),
    ]


def main():
    tools = tool_rows()
    print("|  | Item | Now |\n|--|------|-----|")
    for row in [*tools, *settings_rows(status())]:
        print(f"| {row.mark} | {row.item} | {row.now} |")
    return 1 if any(row.mark == MISSING for row in tools) else 0


if __name__ == "__main__":
    raise SystemExit(main())
