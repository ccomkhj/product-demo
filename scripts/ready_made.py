"""The ready-made characters to choose from, by number (stdlib).

They are 30 of the 100Avatars by Polygonal Mind, CC0: animals, robots, creatures and things that talk. The files
stay where they are until somebody picks one, so the plugin stays small. Used through character.py.
"""

import hashlib
import http.client
import json
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "ready-made"
PICTURE = (
    FOLDER / "choices.jpg"
)  # both are filmed by tools/film-choices.py, with the numbers on them
FILM = FOLDER / "choices.mp4"
TRIES = 8
MIRROR = ("//arweave.net/", "//ar-io.dev/")  # the same archive


class ReadyMadeError(ValueError):
    """Raised when a character can't be had."""


def catalogue():
    """In the order of their numbers, which start at 1."""
    return json.loads((FOLDER / "characters.json").read_text(encoding="utf-8"))


def choice_lines():
    for number, entry in enumerate(catalogue(), 1):
        yield f"{number}\t{entry['name']}\t{entry['mb']} MB"


def fetch(url):
    """On a slow line arweave.net hangs up on a large file and can't continue it; its mirror can."""
    data, request = b"", url
    for _ in range(TRIES):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                if response.status != http.client.PARTIAL_CONTENT:
                    data = b""
                return data + response.read()
        except http.client.IncompleteRead as exc:
            data += exc.partial
            rest = {"Range": f"bytes={len(data)}-"}
            request = urllib.request.Request(url.replace(*MIRROR), headers=rest)
        except (OSError, http.client.HTTPException) as exc:
            raise ReadyMadeError(f"could not download {url}: {exc}") from exc
    raise ReadyMadeError(f"could not download {url}: it broke off {TRIES} times; try again")


def download(number):
    """The file, checked: a page carries it, so it must be the one whose licence was read."""
    entries = catalogue()
    if not number.isdecimal() or not 1 <= int(number) <= len(entries):
        raise ReadyMadeError(f"pick a number from 1 to {len(entries)} or a .vrm file, not {number}")
    entry = entries[int(number) - 1]
    data = fetch(entry["url"])
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ReadyMadeError(f"{entry['url']} is no longer the {entry['name']}; nothing was saved")
    return data
