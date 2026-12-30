#!/usr/bin/env python3
"""The doodle that presents a 2D page: a drawing of the user that talks. Make it, dress it, save it.

Usage:
    uv run python scripts/doodle.py fields
    uv run python scripts/doodle.py fit PHOTO [--out DOODLE.json]
    uv run python scripts/doodle.py preview DOODLE.json [--photo FILE] [--try FIELD] [--out PNG]
    uv run python scripts/doodle.py save DOODLE.json
    uv run python scripts/doodle.py show

``fit`` measures the face in a front photo (doodle_fit.py) and writes a look: what can be changed by
hand, such as {"glasses": {"shape": "round"}}, and the name of a file beside it with the face as
points and lines. ``fields`` prints everything that can be set, and what is left out keeps its
default. ``preview`` draws the doodle, beside the photo with ``--photo``; ``--try glasses.shape``
draws it once with each kind of glasses, to choose from. The photo is only read; what is saved is
the look and the drawing's points. ``show`` prints the saved look, to change it.
Whether 2D pages have the doodle is the ``doodle`` default (own_voice.py --save-defaults).

Stdlib only; ``fit`` needs uv, and ``preview`` Node and Chrome.
"""

import argparse
import copy
import html
import json
import subprocess
import sys
from pathlib import Path

import character
from character import COLOUR, SCRIPTS, Field, LookError, field_lines
from voice_config import read_registry, registry_path

FACE_FILE = "doodle-face.json"
FACE_VERSION = 1  # of what doodle_fit.py writes and assets/doodle.js reads

# The one list of what can be set. assets/doodle.js draws exactly these and has no defaults.
FIELDS = {
    "skin": Field("#f8ebdb", COLOUR, "a tint of the paper for light skin, its own colour for dark"),
    "hair": {"color": Field("#33241f", COLOUR, "")},
    "beard": {
        "style": Field("none", ("none", "moustache", "goatee", "full"), ""),
        "color": Field("#33241f", COLOUR, ""),
    },
    "glasses": {
        "shape": Field(
            "none", ("none", "own", "round", "square"), "own: the frame that was seen in the photo"
        ),
        "color": Field("#25232b", COLOUR, ""),
    },
    "top": {
        "kind": Field("tee", ("tee", "polo", "shirt", "hoodie", "blazer", "turtleneck"), ""),
        "color": Field("#4a5166", COLOUR, ""),
        "inner": Field(
            "#f4f1ea", COLOUR, "what a blazer shows at the neck, or a hood of another colour"
        ),
    },
}


def complete(look):
    """The look with every field set and its face read, so a typo fails here and not on the page."""
    if not isinstance(look, dict) or "face" not in look:
        raise LookError("a doodle needs the face that `doodle.py fit PHOTO` measures")
    rest = {name: value for name, value in look.items() if name != "face"}
    whole = {**character.complete(rest, FIELDS), "face": _face(look["face"])}
    if whole["glasses"]["shape"] == "own" and "glasses" not in whole["face"]:
        raise LookError(
            "glasses.shape can't be own: there are none in the photo; use round or square"
        )
    return whole


def _face(value):
    """A face is a file beside the look: too long to read, and nothing in it is set by hand."""
    if isinstance(value, dict):
        return value
    try:
        face = json.loads(Path(value).read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError) as exc:
        raise LookError(f"face {value}: {exc}") from exc
    if not isinstance(face, dict) or face.get("version") != FACE_VERSION:
        raise LookError(f"face {value} is not one this version draws; run `doodle.py fit` again")
    return face


def presenter():
    """The complete look a 2D page shows, or None when there is no doodle or it is switched off."""
    registry = read_registry()
    if "doodle" not in registry or not registry.get("defaults", {}).get("doodle", True):
        return None
    return complete(saved(registry))


def saved(registry):
    """The saved look; its face lies beside the registry, wherever that is."""
    look = registry.get("doodle", {})
    return {**look, "face": str(registry_path().parent / look["face"])} if "face" in look else look


def save(look):
    """Saving a doodle also switches it on: nobody makes one to keep it hidden."""
    face = complete(look)["face"]
    character.keep("doodle", {**look, "face": FACE_FILE}, FACE_FILE, face)


def markup(look):
    """How a page carries its look; assets/doodle.js reads it from there."""
    return character.carried("doodle", json.dumps(look, separators=(",", ":")))


def variants(look, field):
    """[(name, look)], one for each thing a field takes: choosing is easier from pictures."""
    group, _, name = field.partition(".")
    known = FIELDS.get(group)
    choice = known.get(name) if isinstance(known, dict) else None
    if choice is None or not isinstance(choice.takes, tuple):
        raise LookError(f"--try takes beard.style, glasses.shape or top.kind, got {field}")
    looks = []
    for value in choice.takes:
        other = copy.deepcopy(look)
        other.setdefault(group, {})[name] = value
        if value != "own" or "glasses" in _face(look["face"]):
            looks.append((value, complete(other)))
    return looks


def preview(look, photo, field, out):
    """One picture to judge the likeness from, or to choose from."""
    from stage_page import data_uri

    looks = variants(look, field) if field else [("", complete(look))]
    tiles = [f'<figure><img src="{html.escape(data_uri(photo))}"></figure>'] if photo else []
    tiles += [
        f"<figure><img data-doodle><figcaption>{name}</figcaption></figure>" for name, _ in looks
    ]
    return character.sheet(
        f"""<style>figure {{ margin: 0; position: relative; }}
          figcaption {{ position: absolute; left: 16px; top: 12px; font: 600 24px system-ui; }}
        </style>{"".join(tiles)}{markup(looks[0][1])}
        {character.carried("looks", json.dumps([one for _, one in looks]))}""",
        ("presenter.js", "doodle.js"),
        """const looks = JSON.parse(document.getElementById("looks").textContent);
        for (const [i, img] of document.querySelectorAll("[data-doodle]").entries())
          img.src = __doodle.portrait(looks[i]);""",
        len(tiles),
        out,
    )


def _read(path):
    from demo_spec import read_json_object

    look = read_json_object(path, "look", LookError)
    if isinstance(look.get("face"), str):
        look["face"] = str(Path(path).resolve().parent / look["face"])
    return look


def main(argv=None):
    given = sys.argv[1:] if argv is None else argv
    if given and given[0] == "fit":
        worker = ["uv", "run", "--script", str(SCRIPTS / "doodle_fit.py")]
        return subprocess.run([*worker, *given[1:]]).returncode
    parser = argparse.ArgumentParser(prog="doodle", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fields", help="print every field of a look")
    commands.add_parser("fit", help="measure the face in a front photo")
    show = commands.add_parser("preview", help="picture a look, beside the photo or in variants")
    show.add_argument("look", type=Path)
    show.add_argument("--photo", type=Path)
    show.add_argument("--try", dest="field", metavar="FIELD", help="such as glasses.shape")
    show.add_argument("--out", type=Path, help="default: next to the look, as .png")
    commands.add_parser("save", help="save a look and switch the doodle on").add_argument(
        "look", type=Path
    )
    commands.add_parser("show", help="print the saved look")
    args = parser.parse_args(given)
    try:
        if args.command == "fields":
            print("field\tdefault\ttakes\tmeans")
            print("\n".join(field_lines(FIELDS)))
        elif args.command == "preview":
            out = args.out or args.look.with_suffix(".png")
            print(f"look\t{preview(_read(args.look), args.photo, args.field, out)}")
        elif args.command == "save":
            save(_read(args.look))
            print(f"saved\t{registry_path()}")
        else:
            print(json.dumps(saved(read_registry()), indent=2))
    except (LookError, ValueError, OSError) as exc:
        print(f"doodle: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
