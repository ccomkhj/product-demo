import hashlib
import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import pytest

from edit_map import from_dict
from edit_map import write as write_edit_map
from test_compose_cli import ffmpeg, needs_ffmpeg, probe

POSTPROCESS = Path(__file__).resolve().parent.parent / "scripts" / "postprocess.py"

needs_rsvg = pytest.mark.skipif(shutil.which("rsvg-convert") is None, reason="needs rsvg-convert")

SOURCE_S = 6.0
SRT = """1
00:00:00,000 --> 00:00:02,000
First scene.

2
00:00:02,000 --> 00:00:04,000
Second scene starts.

3
00:00:04,000 --> 00:00:06,000
The end.
"""
EDIT_MAP = from_dict(
    {
        "total_s": SOURCE_S,
        "scenes": [
            {
                "id": "one",
                "title": "One",
                "start_s": 0.0,
                "end_s": 2.0,
                "actions": [{"index": 0, "type": "point", "start_s": 0.0}],
            },
            {
                "id": "two",
                "title": "Two",
                "start_s": 2.0,
                "end_s": 6.0,
                "actions": [
                    {"index": 0, "type": "click", "start_s": 2.0},
                    {"index": 1, "type": "click", "start_s": 4.0, "at": "end"},
                ],
            },
        ],
    }
)


# Quadrants of a 320x240 picture: top-left red, top-right green, bottom-right blue,
# bottom-left a 4 px checkerboard (detail a blur must remove).
QUADRANTS = (
    f"color=c=black:s=320x240:r=30:d={SOURCE_S},format=yuv444p,"
    "geq=lum='255*mod(floor(X/4)+floor(Y/4)\\,2)':cb=128:cr=128,"
    "drawbox=x=0:y=0:w=160:h=120:color=0xff0000:t=fill,"
    "drawbox=x=160:y=0:w=160:h=120:color=0x00ff00:t=fill,"
    "drawbox=x=160:y=120:w=160:h=120:color=0x0000ff:t=fill"
)
RED, GREEN, BLUE, MAGENTA, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 255), (255,) * 3


def make_demo(tmp_path, recipe, edit_map=True, picture=None):
    """A composed demo folder (slug = folder name): a 6 s source, its .srt, edit map, recipe.

    picture: a lavfi source for the video, default a moving test pattern."""
    demo = tmp_path / "smoke"
    demo.mkdir(parents=True)
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        picture or f"testsrc2=size=320x240:rate=30:duration={SOURCE_S}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=48000:duration={SOURCE_S}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ac",
        "1",
        demo / "smoke.mp4",
    )
    (demo / "smoke.srt").write_text(SRT)
    (demo / "transcript.md").write_text("# Smoke\n")
    if edit_map:
        write_edit_map(EDIT_MAP, demo / "smoke.mp4")
    (demo / "post.json").write_text(json.dumps(recipe))
    return demo


def run_post(*args, env=None):
    return subprocess.run(
        [sys.executable, str(POSTPROCESS), *map(str, args)], capture_output=True, text=True, env=env
    )


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def printed_total(stdout):
    line = next(line for line in stdout.splitlines() if line.startswith("total\t"))
    return float(line.split("\t")[1].rstrip("s"))


@needs_ffmpeg
def test_trim_and_speed_write_the_post_video_and_retimed_subtitles(tmp_path):
    # cut 1.0-3.0 (splits cues 1 and 2), anchored to scene two's start; then 2x
    demo = make_demo(
        tmp_path,
        {"speed": 2.0, "trim": {"cuts": [{"from": 1.0, "to": {"scene": "two", "offset_s": 1.0}}]}},
    )
    originals = {
        name: digest(demo / name)
        for name in ("smoke.mp4", "smoke.srt", "transcript.md", "smoke.editmap.json")
    }

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[:2] == ["trim\tremoved 2.000s in 1 ranges\tkept 4.000s", "speed\t2.00x"]
    assert printed_total(result.stdout) == pytest.approx(2.0)
    info = probe(demo / "smoke-post.mp4")
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}
    assert float(info["format"]["duration"]) == pytest.approx(2.0, abs=1 / 30 + 0.03)
    assert (
        (demo / "smoke-post.srt").read_text()
        == """1
00:00:00,000 --> 00:00:00,500
First scene.

2
00:00:00,500 --> 00:00:01,000
Second scene starts.

3
00:00:01,000 --> 00:00:02,000
The end.
"""
    )
    assert "splits cue 1" in result.stderr and "splits cue 2" in result.stderr
    assert {name: digest(demo / name) for name in originals} == originals


@needs_ffmpeg
def test_a_re_run_with_an_unchanged_recipe_gives_the_same_video(tmp_path):
    demo = make_demo(tmp_path, {"trim": {"start": 0.5}, "speed": 1.5})

    first = run_post(demo / "post.json")
    before = digest(demo / "smoke-post.mp4")
    second = run_post(demo / "post.json")

    assert first.returncode == 0 and second.returncode == 0, first.stderr + second.stderr
    assert digest(demo / "smoke-post.mp4") == before


@needs_ffmpeg
def test_an_invalid_recipe_fails_before_any_output(tmp_path):
    demo = make_demo(tmp_path, {"speed": 3})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "speed must be a number from 0.5 to 2" in result.stderr
    assert "Traceback" not in result.stderr
    assert not (demo / "smoke-post.mp4").exists()


@needs_ffmpeg
def test_without_an_edit_map_it_asks_to_re_run_compose(tmp_path):
    plain = make_demo(tmp_path / "a", {"trim": {"start": 1.0}}, edit_map=False)
    anchored = make_demo(tmp_path / "b", {"trim": {"start": {"scene": "two"}}}, edit_map=False)

    ok, failed = run_post(plain / "post.json"), run_post(anchored / "post.json")

    assert ok.returncode == 0, ok.stderr
    assert "re-run compose" in ok.stderr
    assert failed.returncode == 1
    assert "re-run compose" in failed.stderr


@needs_ffmpeg
def test_a_malformed_edit_map_is_an_error_not_a_traceback(tmp_path):
    demo = make_demo(tmp_path, {"trim": {"start": {"scene": "two"}}})
    (demo / "smoke.editmap.json").write_text('{"total_s": 6.0, "scenes": [{"id": "one"}]}')

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert result.stderr.startswith("postprocess: error: edit map ")
    assert "Traceback" not in result.stderr


@needs_ffmpeg
@needs_rsvg
def test_contact_sheet_export_is_written_with_its_frames(tmp_path):
    demo = make_demo(tmp_path, {"exports": {"contact_sheet": {"columns": 3, "interval_s": 1}}})

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    sheet = demo / "smoke-post-contact.png"
    assert f"contact_sheet\t6 frames\t{sheet}" in result.stdout
    [stream] = probe(sheet)["streams"]
    # 3 columns x 2 rows of 320 px frames
    assert stream["width"] > 3 * 320 and stream["height"] > 2 * 240
    assert printed_total(result.stdout) == pytest.approx(SOURCE_S)


@needs_ffmpeg
def test_size_cap_gif_and_poster_exports_are_written_within_their_limits(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "speed": 2.0,
            "exports": {
                "size_cap_mb": 0.2,
                "gif": {"from": 2.0, "to": 6.0, "width": 160, "fps": 10},
                "poster": {"time": {"scene": "two", "at": "end"}},
            },
        },
    )

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    capped, gif, poster = (
        demo / f"smoke-post-{name}" for name in ("0.2mb.mp4", "gif.gif", "poster.png")
    )
    assert f"size_cap\t0.2 MB\t{capped}" in result.stdout
    assert f"gif\t1.000s-3.000s\t160px 10fps\t{gif}" in result.stdout
    assert f"poster\t2.000s\t{poster}" in result.stdout
    assert 0 < capped.stat().st_size <= 200_000
    info = probe(capped)
    assert float(info["format"]["duration"]) == pytest.approx(3.0, abs=0.1)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}
    [stream] = probe(gif)["streams"]
    assert (stream["codec_name"], stream["width"], stream["height"]) == ("gif", 160, 120)
    assert float(probe(gif)["format"]["duration"]) == pytest.approx(2.0, abs=0.15)
    [stream] = probe(poster)["streams"]
    assert (stream["width"], stream["height"]) == (320, 240)


@needs_ffmpeg
def test_an_unreachable_size_cap_fails_with_the_smallest_reachable_size(tmp_path):
    demo = make_demo(tmp_path, {"exports": {"size_cap_mb": 0.01}})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "smallest reachable size is 0.08 MB" in result.stderr
    assert "Traceback" not in result.stderr
    assert not list(demo.glob("smoke-post-*mb.mp4"))


@needs_ffmpeg
@needs_rsvg
def test_title_and_closing_cards_lengthen_the_video_and_shift_the_subtitles(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "speed": 2.0,
            "cards": {
                "title": {"seconds": 2, "subtitle": "A smoke test", "logo": "logo.png"},
                "closing": {"background": "#ffffff", "color": "#000000"},
            },
        },
    )
    (demo / "demo.json").write_text(
        json.dumps(
            {
                "title": "Smoke",
                "scenes": [
                    {"id": "one", "url": "https://example.com/one"},
                    {"id": "two", "url": "https://example.com/two"},
                ],
            }
        )
    )
    ffmpeg("-f", "lavfi", "-i", "color=c=red:s=64x32", "-frames:v", "1", demo / "logo.png")

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "cards\ttitle 2.000s\tclosing 3.000s" in result.stdout.splitlines()
    # 2 s title + 6 s at 2x + 3 s closing
    assert printed_total(result.stdout) == pytest.approx(8.0)
    info = probe(demo / "smoke-post.mp4")
    assert float(info["format"]["duration"]) == pytest.approx(8.0, abs=1 / 30 + 0.05)
    assert (
        (demo / "smoke-post.srt")
        .read_text()
        .startswith("1\n00:00:02,000 --> 00:00:03,000\nFirst scene.\n")
    )


def chapters_of(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [
        (c["tags"]["title"], float(c["start_time"]), float(c["end_time"]))
        for c in json.loads(out)["chapters"]
    ]


@needs_ffmpeg
def test_translations_and_chapters_are_muxed_as_tagged_tracks_and_mp4_chapters(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "translations": ["ko", "de"],
            "chapters": True,
            "click_sounds": {},
            "speed": 2.0,
            "exports": {"gif": {}, "size_cap_mb": 1},
        },
    )
    for lang in ("ko", "de"):
        (demo / f"smoke.{lang}.srt").write_text(SRT.replace("scene", f"scene [{lang}]"))

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    youtube = demo / "smoke-post-chapters.txt"
    assert "subtitle_tracks\toriginal, ko, de" in lines
    assert f"chapters\t2 chapters\t{youtube}" in lines
    streams = probe(demo / "smoke-post.mp4")["streams"]
    subs = [s for s in streams if s["codec_type"] == "subtitle"]
    assert [(s["codec_name"], s["tags"]["language"]) for s in subs] == [
        ("mov_text", "und"),
        ("mov_text", "kor"),
        ("mov_text", "deu"),
    ]
    assert chapters_of(demo / "smoke-post.mp4") == [("One", 0.0, 1.0), ("Two", 1.0, 3.0)]
    assert youtube.read_text() == "0:00 One\n0:01 Two\n"
    assert (demo / "smoke-post.ko.srt").read_text() == (
        "1\n00:00:00,000 --> 00:00:01,000\nFirst scene [ko].\n\n"
        "2\n00:00:01,000 --> 00:00:02,000\nSecond scene [ko] starts.\n\n"
        "3\n00:00:02,000 --> 00:00:03,000\nThe end.\n"
    )
    assert "Second scene [de] starts." in (demo / "smoke-post.de.srt").read_text()
    assert "burned-in subtitles" in result.stderr
    assert "YouTube needs at least 3 chapters" in result.stderr
    assert (demo / "smoke-post-gif.gif").is_file()
    capped = demo / "smoke-post-1mb.mp4"
    capped_subs = [s for s in probe(capped)["streams"] if s["codec_type"] == "subtitle"]
    assert [s["tags"]["language"] for s in capped_subs] == ["und", "kor", "deu"]
    assert chapters_of(capped) == chapters_of(demo / "smoke-post.mp4")


@needs_ffmpeg
def test_a_missing_translation_fails_before_any_output(tmp_path):
    demo = make_demo(tmp_path, {"translations": ["ko"]})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "smoke.ko.srt" in result.stderr and "write it" in result.stderr
    assert not (demo / "smoke-post.mp4").exists()


@needs_ffmpeg
def test_a_missing_card_logo_fails_before_any_output(tmp_path):
    demo = make_demo(tmp_path, {"cards": {"title": {"title": "Smoke", "logo": "nope.png"}}})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "logo not found" in result.stderr
    assert not (demo / "smoke-post.mp4").exists()


# --- click sounds and music (#20) ------------------------------------------------------


def volume_db(path):
    """(mean, max) volume of a file's audio, in dB."""
    err = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    return tuple(
        float(err.split(f"{key}: ")[1].split(" dB")[0]) for key in ("mean_volume", "max_volume")
    )


def add_song(demo):
    """A 1 s stereo song.wav (shorter than the video, so it loops) in the demo folder."""
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=880:sample_rate=44100:duration=1",
        "-ac",
        "2",
        demo / "song.wav",
    )


@needs_ffmpeg
def test_click_sounds_and_looped_music_are_mixed_into_the_audio(tmp_path):
    # the click at 2.6 s is cut; the one at 4.6 s plays; the 1 s song loops under all 5 s
    demo = make_demo(
        tmp_path,
        {
            "trim": {"cuts": [{"from": 2.5, "to": 3.5}]},
            "click_sounds": {},
            "music": {"file": "song.wav", "level": 0.8},
        },
    )
    add_song(demo)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "click_sounds\t1 clicks\t1 unplaceable" in result.stdout
    assert "music\tsong.wav\tlevel 0.80\tduck 8:1\tfade out 2.00s" in result.stdout
    assert (
        "no click sound for scene 'two' action 0 (click at 2.600s): inside a cut" in result.stderr
    )
    info = probe(demo / "smoke-post.mp4")
    [audio] = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert float(audio["duration"]) == pytest.approx(5.0, abs=0.05)
    # the click peaks well above the narration, which is not made quieter
    source_mean, source_max = volume_db(demo / "smoke.mp4")
    post_mean, post_max = volume_db(demo / "smoke-post.mp4")
    assert post_max > source_max + 3 and post_mean > source_mean - 0.5


@needs_ffmpeg
def test_music_is_ducked_under_the_narration(tmp_path):
    def mean_db(duck):
        demo = make_demo(
            tmp_path / str(duck), {"music": {"file": "song.wav", "level": 0.8, "duck": duck}}
        )
        add_song(demo)
        result = run_post(demo / "post.json")
        assert result.returncode == 0, result.stderr
        return volume_db(demo / "smoke-post.mp4")[0]

    # the source's narration (a tone) never stops, so ducked music stays quiet throughout
    assert mean_db(1) > mean_db(20) + 1


@needs_ffmpeg
def test_a_missing_music_file_fails_before_any_output(tmp_path):
    demo = make_demo(tmp_path, {"music": {"file": "missing.mp3"}})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "music file not found" in result.stderr and "missing.mp3" in result.stderr
    assert not (demo / "smoke-post.mp4").exists()


@needs_ffmpeg
def test_a_missing_click_sound_file_fails_without_mentioning_music(tmp_path):
    demo = make_demo(tmp_path, {"click_sounds": {"file": "missing.wav"}})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "click_sounds file not found" in result.stderr and "music" not in result.stderr


@needs_ffmpeg
@needs_rsvg
def test_music_plays_under_the_title_and_closing_cards(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "cards": {"title": {"title": "Smoke", "seconds": 2}, "closing": {"text": "Bye"}},
            "music": {"file": "song.wav", "level": 0.8, "fade_out_s": 0.5},
        },
    )
    add_song(demo)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    # 2 s title + 6 s demo + 3 s closing, the music under all of it
    assert printed_total(result.stdout) == pytest.approx(11.0)
    info = probe(demo / "smoke-post.mp4")
    [audio] = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert float(audio["duration"]) == pytest.approx(11.0, abs=0.05)
    assert (audio["sample_rate"], audio["channels"]) == ("48000", 2)
    # the cards' audio is silent, so only the music can be heard in them
    title = demo / "title.wav"
    ffmpeg("-i", demo / "smoke-post.mp4", "-t", "1.5", "-vn", title)
    assert volume_db(title)[0] > -40


def pixel(video, at_s, x, y):
    """(r, g, b) of one pixel of ``video``'s frame at ``at_s``."""
    return tuple(
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(at_s),
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-vf",
                f"crop=2:2:{x}:{y}",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout[:3]
    )


@needs_ffmpeg
def test_progress_bar_fills_along_its_edge(tmp_path):
    demo = make_demo(tmp_path, {"progress_bar": {"color": "#ff0000", "thickness": 10}})

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "progress_bar\tbottom 10px\t0.000s-6.000s" in result.stdout
    r, g, b = pixel(demo / "smoke-post.mp4", 3.0, 40, 235)
    assert r > 200 and g < 60 and b < 60
    assert pixel(demo / "smoke-post.mp4", 3.0, 300, 235) != pytest.approx((r, g, b), abs=60)
    assert float(probe(demo / "smoke-post.mp4")["format"]["duration"]) == pytest.approx(
        SOURCE_S, abs=0.05
    )


@needs_ffmpeg
def test_image_watermark_sits_in_its_corner_without_rsvg(tmp_path):
    demo = make_demo(tmp_path, {"watermark": {"image": "logo.png", "size": 0.2, "opacity": 1}})
    ffmpeg("-f", "lavfi", "-i", "color=c=white:s=40x40", "-frames:v", "1", demo / "logo.png")

    result = run_post(demo / "post.json", env={"PATH": _path_without_rsvg(tmp_path)})

    assert result.returncode == 0, result.stderr
    assert "watermark\timage logo.png\ttop-right" in result.stdout
    assert min(pixel(demo / "smoke-post.mp4", 1.0, 290, 30)) > 220


@needs_ffmpeg
@needs_rsvg
def test_text_callout_shows_only_inside_its_window(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "watermark": {"text": "acme"},
            "callouts": [
                {
                    "type": "text",
                    "text": "Here",
                    "position": [20, 20],
                    "start": {"scene": "two"},
                    "end": 4.0,
                },
                {"type": "arrow", "from": [200, 200], "to": [150, 120], "start": 1.0, "end": 5.0},
            ],
        },
    )

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "callouts\t2\ttext 2.000s-4.000s, arrow 1.000s-5.000s" in result.stdout
    streams = probe(demo / "smoke-post.mp4")["streams"]
    assert [float(s["duration"]) for s in streams] == pytest.approx([SOURCE_S] * 2, abs=0.05)
    assert max(pixel(demo / "smoke-post.mp4", 3.0, 24, 24)) < 60
    assert pixel(demo / "smoke-post.mp4", 1.0, 24, 24) == pytest.approx(
        pixel(demo / "smoke.mp4", 1.0, 24, 24), abs=40
    )


@needs_ffmpeg
def test_text_overlays_without_rsvg_fail_with_the_install_hint(tmp_path):
    demo = make_demo(tmp_path, {"watermark": {"text": "acme"}})

    result = run_post(demo / "post.json", env={"PATH": _path_without_rsvg(tmp_path)})

    assert result.returncode == 1
    assert "rsvg-convert" in result.stderr and "brew install librsvg" in result.stderr
    assert not (demo / "smoke-post.mp4").exists()


def _path_without_rsvg(tmp_path):
    """A PATH holding only ffmpeg and ffprobe."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("ffmpeg", "ffprobe"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    return str(bin_dir)


# --- redact and zoom -------------------------------------------------------------------


def is_colour(rgb, colour, tol=70):
    return all(abs(a - b) <= tol for a, b in zip(rgb, colour))


def contrast(video, at_s, x, y, w, h):
    """Spread of brightness over a rectangle: high on the checkerboard, near zero once blurred."""
    gray = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(at_s), "-i", str(video), "-frames:v", "1",
         "-vf", f"crop={w}:{h}:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True,
        check=True,
    ).stdout  # fmt: skip
    return statistics.pstdev(gray)


@needs_ffmpeg
def test_redact_fills_a_box_in_its_window_and_blurs_another_for_the_whole_video(tmp_path):
    solid = {"box": [20, 20, 60, 40], "style": "solid", "color": "#f0f", "start": 1, "end": 2}
    blur = {"box": [20, 140, 100, 80]}
    demo = make_demo(tmp_path, {"redact": [solid, blur]}, picture=QUADRANTS)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "redact\t2\tsolid 1.000s-2.000s, blur whole video" in result.stdout
    out = demo / "smoke-post.mp4"
    assert is_colour(pixel(out, 1.5, 50, 40), MAGENTA)
    assert is_colour(pixel(out, 1.5, 120, 40), RED)
    assert is_colour(pixel(out, 0.5, 50, 40), RED) and is_colour(pixel(out, 2.5, 50, 40), RED)
    assert contrast(demo / "smoke.mp4", 3.0, 30, 150, 80, 60) > 60
    for at_s in (0.2, 3.0, 5.7):
        assert contrast(out, at_s, 30, 150, 80, 60) < 12
        assert contrast(out, at_s, 128, 130, 30, 100) > 60
    info = probe(out)
    assert float(info["format"]["duration"]) == pytest.approx(SOURCE_S, abs=0.05)
    assert {s["codec_type"] for s in info["streams"]} == {"video", "audio"}


@needs_ffmpeg
def test_zoom_fills_the_frame_with_the_box_and_leaves_the_watermark_in_place(tmp_path):
    demo = make_demo(
        tmp_path,
        {
            "watermark": {"image": "logo.png", "size": 0.2, "opacity": 1},
            "zoom": [{"box": [160, 120, 160, 120], "start": 2, "end": 4}],
        },
        picture=QUADRANTS,
    )
    ffmpeg("-f", "lavfi", "-i", "color=c=white:s=40x40", "-frames:v", "1", demo / "logo.png")

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    assert "zoom\t1\t2.0x 2.000s-4.000s" in result.stdout
    out = demo / "smoke-post.mp4"
    corners = [(10, 10), (300, 230), (10, 230), (160, 120)]
    assert all(is_colour(pixel(out, 3.0, x, y), BLUE) for x, y in corners)
    for at_s in (1.0, 3.0):
        assert is_colour(pixel(out, at_s, 290, 30), WHITE)
    for at_s in (1.6, 4.4):
        assert is_colour(pixel(out, at_s, 50, 40), RED)
    assert float(probe(out)["format"]["duration"]) == pytest.approx(SOURCE_S, abs=0.05)


@needs_ffmpeg
def test_trim_keeps_exactly_the_planned_frames_so_a_redaction_never_starts_late(tmp_path):
    # frame n of the source is n + 1 white columns wide
    counter = f"color=c=black:s=320x240:r=30:d={SOURCE_S},format=gray,geq=lum='255*lt(X,N+1)'"
    cuts = [{"from": 32 / 30, "to": 62 / 30}, {"from": 94 / 30, "to": 101 / 30}]
    demo = make_demo(tmp_path, {"trim": {"start": 2 / 30, "cuts": cuts}}, picture=counter)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    rows = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(demo / "smoke-post.mp4"), "-vf", "scale=320:1:flags=area",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True,
        check=True,
    ).stdout  # fmt: skip
    shown = [sum(b > 128 for b in rows[i : i + 320]) - 1 for i in range(0, len(rows), 320)]
    assert shown == [*range(2, 32), *range(62, 94), *range(101, 180)]


# --- camera clips ---------------------------------------------------------------------------


def add_clip(demo, seconds=2.0, cues="1\n00:00:00,500 --> 00:00:01,500\nHello.\n"):
    """A magenta camera picture with an 880 Hz voice (the demo's is 440 Hz)."""
    clip = demo / "camera" / "c.mp4"
    clip.parent.mkdir()
    ffmpeg(
        "-f", "lavfi", "-i", f"color=c=0xff00ff:s=320x180:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=880:sample_rate=48000:duration={seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", clip,
    )  # fmt: skip
    clip.with_suffix(".srt").write_text(cues)


def tone(video, start, hertz):
    """Loudness (dB) of one frequency for half a second from ``start``."""
    log = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-ss", str(start), "-t", "0.5", "-i", str(video),
         "-af", f"bandpass=f={hertz}:width_type=h:w=40,volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    return float(next(w for w in log.split("mean_volume: ")[1].split()))


@needs_ffmpeg
@needs_rsvg
@pytest.mark.parametrize("speed", [1, 1.25])
def test_the_demo_waits_while_the_camera_clip_plays(tmp_path, speed):
    demo = make_demo(
        tmp_path,
        {"speed": speed, "camera": [{"file": "camera/c.mp4", "at": 3.0, "corner": "top-right"}]},
        picture=QUADRANTS,
    )
    add_clip(demo)
    before = digest(demo / "camera" / "c.mp4")

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    out, held_s = demo / "smoke-post.mp4", 3.0 / speed
    assert printed_total(result.stdout) == pytest.approx(SOURCE_S / speed + 2.0, abs=1e-3)
    for stream in probe(out)["streams"]:
        assert float(stream["duration"]) == pytest.approx(SOURCE_S / speed + 2.0, abs=0.05)
    assert "Hello." in (demo / "smoke-post.srt").read_text()
    face = (285, 32)  # inside the top-right bubble, over the green quadrant
    assert is_colour(pixel(out, held_s - 0.2, *face), GREEN)
    assert is_colour(pixel(out, held_s + 1.0, *face), MAGENTA)
    assert is_colour(pixel(out, held_s + 2.2, *face), GREEN)
    assert tone(out, held_s + 0.7, 880) > tone(out, held_s + 0.7, 440) + 20
    assert tone(out, held_s + 2.2, 440) > tone(out, held_s + 2.2, 880) + 20
    assert digest(demo / "camera" / "c.mp4") == before


@needs_ffmpeg
@needs_rsvg
@pytest.mark.parametrize("at", [0, SOURCE_S])
def test_a_camera_clip_can_open_or_close_the_demo(tmp_path, at):
    demo = make_demo(tmp_path, {"camera": [{"file": "camera/c.mp4", "at": at}]})
    add_clip(demo)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    for stream in probe(demo / "smoke-post.mp4")["streams"]:
        assert float(stream["duration"]) == pytest.approx(SOURCE_S + 2.0, abs=0.05)
    assert tone(demo / "smoke-post.mp4", at + 0.7, 880) > -40


@needs_ffmpeg
@needs_rsvg
@pytest.mark.parametrize(
    ("secret", "redact", "at"),
    [
        ("between(n,60,112)", (2.0, 3.766), 3.8),  # ends one frame before the clip
        ("between(n,159,175)", (5.32, 5.9), 5.32),  # starts inside the held frame
    ],
)
def test_a_redacted_secret_never_shows_while_the_user_talks(tmp_path, secret, redact, at):
    demo = make_demo(
        tmp_path,
        {
            "redact": [{"box": [40, 40, 80, 40], "start": redact[0], "end": redact[1], "style": "solid"}],
            "camera": [{"file": "camera/c.mp4", "at": at, "corner": "top-right"}],
        },
        picture=f"color=c=black:s=320x240:r=30:d={SOURCE_S},"
        f"drawbox=x=40:y=40:w=80:h=40:color=white:t=fill:enable='{secret}'",
    )  # fmt: skip
    add_clip(demo)

    result = run_post(demo / "post.json")

    assert result.returncode == 0, result.stderr
    frames = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", demo / "smoke-post.mp4", "-vf",
         "crop=60:20:50:50,scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    assert len(frames) == round((SOURCE_S + 2.0) * 30)
    assert max(frames) < 100


@needs_ffmpeg
def test_a_missing_camera_file_fails_before_any_output(tmp_path):
    demo = make_demo(tmp_path, {"camera": [{"file": "camera/c.mp4", "at": 3.0}]})

    result = run_post(demo / "post.json")

    assert result.returncode == 1
    assert "camera[0] file not found" in result.stderr
    assert not (demo / "smoke-post.mp4").exists()
