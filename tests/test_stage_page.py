import base64

import pytest

import character
import stage_page
from fake_vrm import ready_made_file
from stage_page import PageError, build, inline


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "demos" / "tour" / "page" / "src"
    folder.mkdir(parents=True)
    return folder


def test_page_carries_its_scripts_styles_and_images(source):
    (source / "own.js").write_text("const own = 1;")
    (source / "own.css").write_text("p { color: red }")
    (source / "dot.png").write_bytes(b"png")
    (source / "index.html").write_text(
        '<link rel="stylesheet" href="own.css"><img id="i" src="dot.png" alt="">'
        '<script src="own.js"></script>'
    )

    page = build(source.parent.parent).read_text()

    assert "<style>\np { color: red }\n</style>" in page
    assert f'src="data:image/png;base64,{base64.b64encode(b"png").decode()}"' in page
    assert "<script>\nconst own = 1;\n</script>" in page


def test_shared_code_comes_from_the_plugin_unless_the_page_has_its_own(
    source, tmp_path, monkeypatch
):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "shared.js").write_text("shared")
    (assets / "both.js").write_text("from assets")
    (source / "both.js").write_text("from page")
    monkeypatch.setattr(stage_page, "ASSETS", assets)

    page = inline('<script src="shared.js"></script><script src="both.js"></script>', source)

    assert "shared" in page and "from page" in page and "from assets" not in page


def test_a_script_that_mentions_a_closing_tag_does_not_end_early(source):
    (source / "a.js").write_text('const s = "</script>";')

    page = inline('<script src="a.js"></script>', source)

    assert page.count("</script>") == 1
    assert r"<\/script>" in page


def test_an_example_in_a_comment_is_left_alone(source):
    html = '<!-- like <img src="missing.png"> --><p>Text</p>'

    assert inline(html, source) == html


@pytest.mark.parametrize(
    ("html", "message"),
    [
        ('<img src="missing.png">', "no missing.png"),
        ('<script src="https://cdn.example/x.js"></script>', "on the network"),
        ('<img src="//cdn.example/x.png">', "on the network"),
        ('<video src="clip.mp4"></video>', "cannot fold in 'clip.mp4'"),
        ('<script type="module" src="a.js"></script>', "cannot fold in 'a.js'"),
        ("<video src='clip.mp4'></video>", "cannot fold in 'clip.mp4'"),
    ],
)
def test_what_cannot_travel_with_the_page_is_refused(source, html, message):
    with pytest.raises(PageError, match=message):
        inline(html, source)


@pytest.mark.parametrize(
    "markup",
    [
        "<img alt='' src='dot.png'>",
        '<svg><image x="1" href="dot.png"/></svg>',
        "<style>p { background: url(dot.png) }</style>",
        "<style>p { background: url('dot.png') }</style>",
        '<p style="background:url(dot.png)">Text</p>',
        '<link rel="stylesheet" href="own.css">',
    ],
)
def test_a_picture_travels_however_it_is_written(source, markup):
    (source / "dot.png").write_bytes(b"png")
    (source / "own.css").write_text('p { background: url("dot.png") }')

    page = inline(markup, source)

    assert "data:image/png;base64,cG5n" in page
    assert "dot.png" not in page


def test_an_svg_reference_and_an_inlined_picture_are_not_files(source):
    html = '<rect fill="url(#fade)"/><p style="background:url(data:image/png;base64,cG5n)">Text</p>'

    assert inline(html, source) == html


@pytest.mark.parametrize(
    ("skeleton", "has_3d"), [("stage-2d.html", False), ("stage-3d.html", True)]
)
def test_each_shipped_skeleton_folds_into_one_file(source, skeleton, has_3d):
    (source / "index.html").write_text((stage_page.ASSETS / skeleton).read_text())

    assert stage_page.main([str(source.parent.parent)]) == 0
    page = (source.parent / "index.html").read_text()
    assert 'src="' not in page.replace('src="x.png"', "")
    assert "stage:state" in page
    assert ("three.js" in page) == has_3d


def test_a_missing_source_is_one_clear_line(tmp_path, capsys):
    assert stage_page.main([str(tmp_path)]) == 1
    assert "error: no page source" in capsys.readouterr().err


def test_a_page_shows_the_look_it_is_given_and_not_the_saved_one(tmp_path):
    look = character.complete({"model": ready_made_file(tmp_path)})
    html = (stage_page.ASSETS / "stage-3d.html").read_text(encoding="utf-8")

    page = inline(html, stage_page.ASSETS, look=look)

    assert look["model"] in page
