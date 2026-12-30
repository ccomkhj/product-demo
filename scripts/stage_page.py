#!/usr/bin/env python3
"""Fold a stage page's source into the one file that is recorded and shared.

Usage:
    uv run python scripts/stage_page.py demos/<slug> [--no-character]

Reads demos/<slug>/page/src/index.html and writes demos/<slug>/page/index.html with every
script, stylesheet and image inside it. A name in the source is looked up next to it, then in
the plugin's assets/, so a page refers to shared code instead of copying it.

A page with a 3D figure also gets the 3D character that presents it (character.py), and any other
page the user's doodle, if they made one (doodle.py), unless they switched it off in setup;
``--no-character`` leaves either out of this page only.

Stdlib only.
"""

import argparse
import base64
import mimetypes
import re
import sys
from pathlib import Path

import character
import demo_paths
import doodle

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FIGURE_3D = "stage-3d.js"
# The script each presenter comes with, and what makes it: a 3D page loads both, and gets the first.
PRESENTERS = {FIGURE_3D: (character, "character.js"), "stage.js": (doodle, "doodle.js")}

_COMMENT = re.compile(r"(<!--.*?-->)", re.DOTALL)
_SCRIPT = re.compile(r"""<script\s+src=["']([^"']+)["']\s*>\s*</script>""")
_STYLE = re.compile(r"""<link\s+rel=["']stylesheet["']\s+href=["']([^"']+)["']\s*/?>""")
_IMAGE = re.compile(r"""(<(?:img\b[^>]*?\ssrc|image\b[^>]*?\shref)=["'])([^"']+)(["'])""")
_CSS_URL = re.compile(r"""(\burl\(\s*["']?)(?!data:|#)([^"')]+?)(["']?\s*\))""")
_REFERENCE = re.compile(
    r"""<(?:script|link|img|image|audio|video|source|iframe)\b[^>]*?\s(?:src|href)="""
    r"""["']?(?!data:|#)([^"'\s>]+)"""
)


class PageError(RuntimeError):
    """Raised when a page can't be made self-contained."""


def inline(html, folder, presented=False, look=None):
    """A page opened from disk may not read its neighbours, so it has to carry them.

    With ``presented`` a figure also brings its presenter, so no page can forget it; a ``look`` is shown
    in place of the saved one."""
    figure = FIGURE_3D if FIGURE_3D in _SCRIPT.findall(html) else "stage.js"
    maker, drawing = PRESENTERS[figure]
    if presented and look is None:
        look = maker.presenter()

    def script(match):
        tag = f"<script>\n{script_text(_read(match[1], folder))}\n</script>"
        if match[1] != figure or look is None:
            return tag
        parts = [script_text(_read(name, folder)) for name in ("presenter.js", drawing)]
        return "\n".join(
            [maker.markup(look), *(f"<script>\n{part}\n</script>" for part in parts), tag]
        )

    def style(match):
        return f"<style>\n{_CSS_URL.sub(picture, _read(match[1], folder))}\n</style>"

    def picture(match):
        if match[2].startswith("data:"):
            return match[0]
        return match[1] + data_uri(_find(match[2], folder)) + match[3]

    def fold(markup):
        markup = _CSS_URL.sub(picture, _IMAGE.sub(picture, markup))
        leftover = _REFERENCE.search(_SCRIPT.sub("", _STYLE.sub("", markup)))
        if leftover:
            raise PageError(
                f"cannot fold in {leftover[1]!r}: only <script src>, stylesheets and <img src>"
            )
        return _SCRIPT.sub(script, _STYLE.sub(style, markup))

    # An example tag in a comment is not a reference.
    pieces = _COMMENT.split(html)
    return "".join(piece if piece.startswith("<!--") else fold(piece) for piece in pieces)


def script_text(source):
    """An inline script ends at the first closing tag, even one inside a string."""
    return re.sub(r"</(script)", r"<\\/\1", source, flags=re.IGNORECASE)


def data_uri(path):
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def _find(name, folder):
    if re.match(r"[a-z]+:|//", name):
        raise PageError(f"{name} is on the network; save it next to the page")
    for place in (folder, ASSETS):
        if (place / name).is_file():
            return place / name
    raise PageError(f"no {name} in {folder} or the plugin's assets/")


def _read(name, folder):
    return _find(name, folder).read_text(encoding="utf-8")


def build(demo_dir, presented=False):
    source = demo_paths.page_source(demo_dir)
    if not source.is_file():
        raise PageError(f"no page source {source}")
    page = demo_paths.page(demo_dir)
    html = inline(source.read_text(encoding="utf-8"), source.parent, presented)
    page.write_text(html, encoding="utf-8")
    return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("demo_dir", type=Path, help="the demo folder, demos/<slug>")
    parser.add_argument(
        "--no-character", action="store_true", help="leave the presenter out of this page"
    )
    args = parser.parse_args(argv)
    try:
        page = build(args.demo_dir, not args.no_character)
    except (PageError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"page\t{page}\t{page.stat().st_size / 1e6:.1f} MB")
    if character.presents(page.read_text(encoding="utf-8")):
        print("character\ton")
    return 0


if __name__ == "__main__":
    sys.exit(main())
