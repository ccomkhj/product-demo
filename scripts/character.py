#!/usr/bin/env python3
"""The look of the 3D character that presents a 3D page: check it, picture it beside photos, save it.

Usage:
    uv run python scripts/character.py fields
    uv run python scripts/character.py draw PHOTO... [--traits TEXT] [--wears TEXT] [--out FOLDER]
    uv run python scripts/character.py animate DRAWING [--out LOOK.json]
    uv run python scripts/character.py fit PHOTO [--out LOOK.json]
    uv run python scripts/character.py choices
    uv run python scripts/character.py pick NUMBER|FILE.vrm
    uv run python scripts/character.py preview LOOK.json|FILE.vrm [--photo FILE[@TURN]]... [--out SHEET.png]
    uv run python scripts/character.py save LOOK.json
    uv run python scripts/character.py show

A look is a JSON object of groups, such as {"hair": {"top": "parted"}}; ``fields`` prints every
field with its default and what it takes, and a look needs only those that differ. ``draw`` makes
anime portraits of the person in the photos to choose from, and ``animate`` writes a look whose head
is the chosen one, able to talk and blink (portrait.py). ``fit`` measures the face in a front photo
and writes a look with a realistic head of the same proportions (face_fit.py). Without either the
character is a cartoon. ``choices`` lists the ready-made characters by number and the picture and film
that show them (ready_made.py), and ``pick`` makes one of them the character, or one from the user's
own .vrm file. A saved look stays saved: ``save`` brings it back. ``preview`` draws the character at
each photo's angle: TURN is how far the head is turned, in degrees, from -180 to 180, positive when
the nose points to the right of the photo (0 when left out). Photos are only read; nothing but the look is saved. ``show`` prints the
saved look, to change it.
Whether 3D pages have the character is the ``character`` default (own_voice.py --save-defaults).
How to read a look from photos is in references/character.md.

Stdlib only; ``preview`` needs Node and Chrome, ``draw`` and ``animate`` need uv, and ``fit`` all three.
"""

import argparse
import base64
import html
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

import proc
import ready_made
from voice_config import read_registry, registry_path

SCRIPTS = Path(__file__).resolve().parent
COLOUR = "colour"
# These need more than the stdlib: each runs in its own environment and reads its own arguments.
WORKERS = {"draw": "portrait.py", "animate": "portrait.py", "fit": "face_fit.py"}
TILE_PX = 460
HEAD_FILE = "head.json"
READY_MADE_FILE = "ready-made.vrm"
HEAD_VERSION = 3  # of what face_fit.py and portrait.py write and assets/head*.js read


class LookError(ValueError):
    """Raised when a look names something the character doesn't have, or can't be drawn."""


class Field(NamedTuple):
    default: object
    takes: object  # COLOUR, a tuple of names, or a (low, high) pair of numbers
    means: str


# The one list of what can be set. assets/character.js draws exactly these and has no defaults.
FIELDS = {
    "skin": Field(
        "#d9a47f", COLOUR, "the lit side of the forehead or cheek, not a highlight or a shadow"
    ),
    "ears": {
        "size": Field(1.0, (0.6, 1.5), "1 reaches from the eyes to under the nose"),
        "out": Field(0.5, (0.0, 1.0), "0 flat to the head, 1 standing out"),
    },
    "face": {
        "width": Field(1.0, (0.85, 1.15), "of the head"),
        "length": Field(1.0, (0.85, 1.2), "from the eyes to the chin"),
        "jaw": Field(1.0, (0.7, 1.25), "0.7 pointed, 1.25 square"),
        "cheeks": Field(1.0, (0.7, 1.3), "0.7 hollow, 1.3 full"),
        "chin": Field(1.0, (0.4, 1.5), "how far forward; needs a side photo"),
    },
    "nose": {
        "width": Field(1.0, (0.7, 1.4), "at the nostrils"),
        "length": Field(1.0, (0.8, 1.25), "1 ends halfway between eyes and chin"),
        "out": Field(1.0, (0.5, 1.6), "how far it stands out; needs a side photo"),
    },
    "eyes": {
        "color": Field("#5b3a24", COLOUR, "iris"),
        "size": Field(1.0, (0.8, 1.25), "1: another eye fits between the two"),
        "open": Field(0.85, (0.45, 1.2), "0.5 narrow, 1 round"),
        "apart": Field(0.158, (0.135, 0.18), "from the middle of the face"),
        "tilt": Field(0.03, (-0.2, 0.2), "above 0 the outer corners are higher"),
        "y": Field(0.03, (0.0, 0.06), "higher is further up"),
    },
    "brows": {
        "color": Field("#3a2a20", COLOUR, ""),
        "thick": Field(1.0, (0.4, 1.8), ""),
        "length": Field(1.0, (0.7, 1.2), ""),
        "tilt": Field(0.0, (-0.25, 0.25), "above 0 the outer ends are higher"),
        "arch": Field(0.015, (0.0, 0.05), "0 straight"),
        "y": Field(0.115, (0.08, 0.16), "higher is further up, away from the eyes"),
    },
    "mouth": {
        "color": Field("#c4736a", COLOUR, "lips"),
        "width": Field(1.0, (0.75, 1.3), "1: the smile ends under the irises"),
        "y": Field(-0.262, (-0.31, -0.22), "higher is further up, towards the nose"),
    },
    "hair": {
        "top": Field(
            "fringe",
            ("parted", "fringe", "swept", "curls", "none"),
            "parted: falls to both sides; fringe: straight over the forehead; swept: up and back",
        ),
        "color": Field("#3b2a20", COLOUR, "in even light"),
        "length": Field(0.0, (0.0, 1.0), "at the sides and back: 0 ears free, 0.3 chin, 1 chest"),
        "volume": Field(1.0, (0.5, 1.8), "on top"),
        "sides": Field(1.0, (0.3, 1.8), "how far it stands off the head above the ears"),
        "front": Field(
            0.8, (0.0, 1.2), "how far it falls: 0 most of the forehead free, 1 to the brows"
        ),
        "part": Field(
            0.0,
            (-0.45, 0.45),
            "where it parts or leans: below 0 left, above 0 right, as you look at the photo",
        ),
    },
    "beard": {
        "style": Field("none", ("none", "stubble", "full"), ""),
        "color": Field("#3b2a20", COLOUR, ""),
    },
    "glasses": {
        "shape": Field("none", ("none", "round", "square"), ""),
        "color": Field("#1d1d20", COLOUR, ""),
    },
    "body": {
        "head": Field(1.0, (0.8, 1.2), "size of the head, on the same shoulders"),
        "shoulders": Field(1.0, (0.8, 1.2), "width"),
        "neck": Field(1.0, (0.75, 1.2), "width"),
    },
    "top": {
        "kind": Field("tee", ("shirt", "tee"), "shirt: open collar and buttons"),
        "color": Field("#3f5b7c", COLOUR, ""),
        "sleeves": Field("long", ("long", "short"), ""),
    },
}


def complete(look, fields=FIELDS, where=""):
    """The look with every field set, so a typo fails here and not as a missing nose."""
    if fields is FIELDS and isinstance(look, dict):
        for name, read in (("head", _head), ("model", _model)):
            if name in look:
                rest = {key: value for key, value in look.items() if key != name}
                return {**complete(rest), name: read(look[name])}
    if not isinstance(look, dict):
        raise LookError(f"{where or 'a look'} must be a JSON object")
    if unknown := set(look) - set(fields):
        name = f"{where}.{min(unknown)}" if where else min(unknown)
        raise LookError(f"unknown field {name} (there are: {', '.join(fields)})")
    result = {}
    for name, field in fields.items():
        path = f"{where}.{name}" if where else name
        if isinstance(field, dict):
            result[name] = complete(look.get(name, {}), field, path)
        else:
            result[name] = _checked(look.get(name, field.default), field, path)
    return result


def _checked(value, field, path):
    if field.takes == COLOUR:
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise LookError(f"{path} must be a #rrggbb colour, got {value!r}")
    elif isinstance(field.takes[0], str):
        if value not in field.takes:
            raise LookError(f"{path} must be one of {', '.join(field.takes)}, got {value!r}")
    else:
        low, high = field.takes
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not number or not low <= value <= high:
            raise LookError(f"{path} must be a number from {low} to {high}, got {value!r}")
    return value


def _head(value):
    """A head is a file beside the look: too long to read, and nothing in it is set by hand."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, (str, Path)):
        raise LookError(
            "head must be the path of a file that `character.py animate` or `fit` wrote"
        )
    try:
        head = json.loads(Path(value).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LookError(f"head {value}: {exc}") from exc
    if not isinstance(head, dict) or head.get("version") != HEAD_VERSION:
        raise LookError(f"head {value} is not one this version draws; make it again")
    return head


def _model(value):
    """A ready-made character is a file beside the look, which a page carries as text."""
    try:
        data = Path(value).read_bytes()
    except OSError as exc:
        raise LookError(f"model {value}: {exc}") from exc
    _check_vrm(data, value)
    return base64.b64encode(data).decode()


def _check_vrm(data, name):
    """So a file with a chair in it fails here and not as an empty place on the page, and a shared page calls nobody."""
    try:
        model = _gltf(data)
        character = {"VRM", "VRMC_vrm"} & set(model["extensionsUsed"])
        parts = [part for kind in ("buffers", "images") for part in model.get(kind, [])]
        outside = [
            part["uri"] for part in parts if not part.get("uri", "data:").startswith("data:")
        ]
    except (struct.error, ValueError, KeyError, TypeError, AttributeError):
        character = None
    if not character:
        raise LookError(f"model {name} is not a VRM character")
    if outside:
        raise LookError(f"model {name} loads {outside[0]}; everything must be inside the file")


def _gltf(data):
    """Strict about the pieces: the page's loader reads a cut-off file, or a second description, differently."""
    magic, _, size = struct.unpack_from("<4s2I", data)
    kinds, texts, at = [], [], 12
    while at < size:
        length, kind = struct.unpack_from("<I4s", data, at)
        kinds.append(kind)
        texts.append(data[at + 8 : at + 8 + length])
        at += 8 + length
    if magic != b"glTF" or not at == size == len(data) or kinds.count(b"JSON") != 1:
        raise ValueError("not one whole binary glTF")
    return json.loads(texts[kinds.index(b"JSON")])


def merged(before, look):
    """A new head must not undo what was set by hand, such as the clothes."""
    result = {**before, "head": HEAD_FILE}
    for name, value in look.items():
        result[name] = {**before.get(name, {}), **value} if isinstance(value, dict) else value
    return result


def saved(registry):
    """The saved look; its head lies beside the registry, wherever that is."""
    look = dict(registry.get("character", {}))
    if "head" in look:
        look["head"] = str(registry_path().parent / look["head"])
    return look


def presenter():
    """The complete look a 3D page shows, or None when the user switched the character off."""
    registry = read_registry()
    if not registry.get("defaults", {}).get("character", True):
        return None
    if file := registry.get("ready_made"):
        return complete({"model": registry_path().parent / file})
    return complete(saved(registry))


def carried(name, data):
    """JSON a page's scripts can read, whatever is in it."""
    inert = data.replace("</", "<\\/")
    return f'<script type="application/json" id="{name}">{inert}</script>'


def markup(look):
    """How a page carries its look; assets/character.js reads it from there."""
    from stage_page import ASSETS, script_text

    if "model" in look:
        seen = {name: value for name, value in look.items() if name != "model"}
        code = [(ASSETS / name).read_text("utf-8") for name in ("vrm.min.js", "character-ready.js")]
        parts = [f"<script>\n{script_text(part)}\n</script>" for part in code]
        carry = [carried("character", json.dumps(seen)), carried("character-model", look["model"])]
        return "\n".join([*carry, *parts])
    if "head" not in look:
        return carried("character", json.dumps(look))
    anime, mesh = "drawn" in look["head"], (ASSETS / "head-mesh.json").read_text("utf-8").strip()
    drawing = (ASSETS / ("head-anime.js" if anime else "head.js")).read_text(encoding="utf-8")
    parts = [] if anime else [carried("head-mesh", mesh)]
    parts += [f"<script>\n{script_text(drawing)}\n</script>"]
    return "\n".join([carried("character", json.dumps(look)), *parts])


def presents(page_html):
    """A page with a presenter, this one or the doodle, is filmed; any other is recorded."""
    return any(
        f'<script type="application/json" id="{name}">' in page_html
        for name in ("character", "doodle")
    )


def save(look):
    """Saving a look also switches the character on: nobody makes one to keep it hidden."""
    if "model" in look:
        raise LookError("a ready-made character is not a look; use `character.py pick`")
    head = complete(look).get("head")
    keep("character", {**look, "head": HEAD_FILE} if head else look, HEAD_FILE, head)


def pick(choice):
    """A number of the catalogue or a file. The saved look stays, so nobody loses a portrait by trying this."""
    file = Path(choice).expanduser()
    data = file.read_bytes() if _is_vrm(file) else ready_made.download(choice)
    _check_vrm(data, choice)
    _keep("character", {"ready_made": READY_MADE_FILE}, READY_MADE_FILE, data)
    return registry_path().parent / READY_MADE_FILE


def keep(name, look, file, points):
    """A presenter's look goes into the registry; what is too long to read, into a file beside it."""
    text = json.dumps(points, separators=(",", ":")) + "\n" if points else None
    _keep(name, {name: look}, file, text and text.encode())


def _keep(switch, entry, file, content):
    """Exactly one of a look and a ready-made character presents in 3D, so the one that comes switches the other off."""
    from own_voice import write_registry

    directory = registry_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    data = read_registry()
    if switch == "character":
        data.pop("ready_made", None)
    data |= {**entry, "defaults": {**data.get("defaults", {}), switch: True}}
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        if content:  # whole or not at all: a full disk must not cost the user the one they have
            pending = Path(temporary) / file
            pending.write_bytes(content)
            pending.replace(directory / file)
        write_registry(data, temporary)


def photo_argument(text):
    """FILE or FILE@TURN."""
    path, at, turn = text.rpartition("@")
    if not at or not re.fullmatch(r"-?\d+(\.\d+)?", turn):
        path, turn = text, "0"
    if not Path(path).expanduser().is_file():
        raise argparse.ArgumentTypeError(f"no photo {path}")
    if abs(float(turn)) > 180:
        raise argparse.ArgumentTypeError(f"{text}: the turn must be from -180 to 180 degrees")
    return Path(path).expanduser().resolve(), float(turn)


def preview(look, photos, out):
    """One picture to judge the likeness from: each photo beside the character at the same angle."""
    from stage_page import data_uri

    tiles = []
    for path, turn in photos or [(None, 0), (None, 35), (None, 90)]:
        if path:
            tiles.append(f'<img src="{html.escape(data_uri(path))}">')
        tiles.append(f'<img data-turn="{turn}">')
    if photos:
        tiles.append('<img data-body="1">')
    return sheet(
        f"""<style>
          .demo-character {{ position: fixed; left: -3000px; top: 0; }}
          .demo-character canvas {{ width: 800px; height: 800px; }}
        </style>{"".join(tiles)}{markup(complete(look))}""",
        ("three.min.js", "presenter.js", "character.js"),
        """return Promise.resolve(__character.ready).then(() => {
          for (const img of document.querySelectorAll("[data-turn], [data-body]"))
            img.src = __character.portrait(+img.dataset.turn || 0, Boolean(img.dataset.body));
        });""",
        len(tiles),
        out,
    )


def sheet(body, scripts, fill, tiles, out):
    """A picture of square tiles; ``fill`` is the script that draws the presenter into its own."""
    from stage_page import ASSETS, script_text

    loaded = "".join(
        f"<script>\n{script_text((ASSETS / name).read_text(encoding='utf-8'))}\n</script>\n"
        for name in scripts
    )
    page = f"""<!doctype html><meta charset="utf-8"><style>
      body {{ margin: 0; background: #f3f0e9; display: flex; flex-wrap: wrap; }}
      img {{ display: block; width: {TILE_PX}px; height: {TILE_PX}px; object-fit: cover; }}
    </style>{body}{loaded}<script>window.ready = (() => {{ {fill} }})();</script>"""
    columns = min(4, tiles)
    rows = -(-tiles // columns)
    with tempfile.TemporaryDirectory(prefix="presenter-") as work:
        source = Path(work) / "sheet.html"
        source.write_text(page, encoding="utf-8")
        size = f"{columns * TILE_PX}x{rows * TILE_PX}"
        proc.run(
            ["node", str(SCRIPTS / "picture.mjs"), str(source), str(out), size], error=LookError
        )
    return out


def field_lines(fields=FIELDS, where=""):
    for name, field in fields.items():
        if isinstance(field, dict):
            yield from field_lines(field, f"{name}.")
            continue
        if field.takes == COLOUR:
            takes = "#rrggbb"
        elif isinstance(field.takes[0], str):
            takes = " | ".join(field.takes)
        else:
            takes = f"{field.takes[0]} to {field.takes[1]}"
        yield f"{where}{name}\t{field.default}\t{takes}\t{field.means}".rstrip()


def _is_vrm(path):
    return path.suffix.lower() == ".vrm"


def _read(path):
    from demo_spec import read_json_object

    if _is_vrm(path):
        return {"model": path}
    look = read_json_object(path, "look", LookError)
    if isinstance(look.get("head"), str):
        look["head"] = str(Path(path).resolve().parent / look["head"])
    return look


def main(argv=None):
    given = sys.argv[1:] if argv is None else argv
    if given and given[0] in WORKERS:
        worker = ["uv", "run", "--script", str(SCRIPTS / WORKERS[given[0]])]
        return subprocess.run([*worker, *given[given[0] == "fit" :]]).returncode
    parser = argparse.ArgumentParser(prog="character", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fields", help="print every field of a look")
    commands.add_parser("draw", help="draw anime portraits of a person to choose from")
    commands.add_parser("animate", help="make the chosen portrait the character's head")
    commands.add_parser("fit", help="measure a face: a realistic head from a front photo")
    commands.add_parser("choices", help="list the ready-made characters and what shows them")
    take = commands.add_parser("pick", help="make a ready-made character present")
    take.add_argument("choice", help="a number that `choices` lists, or a .vrm file")
    show = commands.add_parser("preview", help="picture a look, beside photos if there are any")
    show.add_argument("look", type=Path)
    show.add_argument("--photo", type=photo_argument, action="append", metavar="FILE[@TURN]")
    show.add_argument("--out", type=Path, help="default: next to the look, as .png")
    commands.add_parser("save", help="save a look and switch the character on").add_argument(
        "look", type=Path
    )
    commands.add_parser("show", help="print the saved look")
    args = parser.parse_args(given)
    try:
        if args.command == "fields":
            print("field\tdefault\ttakes\tmeans")
            print("\n".join(field_lines()))
        elif args.command == "choices":
            print("\n".join(ready_made.choice_lines()))
            print(f"picture\t{ready_made.PICTURE}\nfilm\t{ready_made.FILM}")
        elif args.command == "pick":
            print(f"picked\t{pick(args.choice)}")
        elif args.command == "preview":
            out = args.out or args.look.with_suffix(".png")
            print(f"look\t{preview(_read(args.look), args.photo, out)}")
        elif args.command == "save":
            save(_read(args.look))
            print(f"saved\t{registry_path()}")
        else:
            print(json.dumps(saved(read_registry()), indent=2))
    except (LookError, ValueError, OSError) as exc:
        print(f"character: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
