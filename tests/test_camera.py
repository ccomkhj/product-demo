import shutil
import subprocess

import pytest

import camera
from subtitles import Cue

needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg/ffprobe"
)


def recording(path, sound, seconds=5, picture=True):
    """A browser-like upload: VP8/Opus in WebM. ``sound``: an ffmpeg audio source."""
    video = ["-f", "lavfi", "-i", f"testsrc2=s=320x180:r=24:d={seconds}"] if picture else []
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *video, "-f", "lavfi", "-i", sound, "-t", str(seconds),
         *(["-c:v", "libvpx", "-deadline", "realtime"] if picture else []),
         "-c:a", "libopus", str(path)],
        check=True,
    )  # fmt: skip
    return path


TALK = "sine=f=300:r=48000,volume='if(between(t,1.5,3.5),0.2,0)':eval=frame"


@needs_ffmpeg
def test_a_recording_loses_the_silence_around_the_words_and_gets_the_demos_loudness(tmp_path):
    out = tmp_path / "camera" / "a.mp4"

    start, end = camera.import_recording(recording(tmp_path / "up.webm", TALK), out, -20.0)

    assert start == pytest.approx(1.5 - camera.LEAD_S, abs=0.1)
    assert end == pytest.approx(3.5 + camera.TAIL_S, abs=0.1)
    seconds, picture = camera.probe(out)
    assert seconds == pytest.approx(5, abs=0.1) and picture
    assert camera.loudness(out) == pytest.approx(-20, abs=1)


@needs_ffmpeg
def test_a_recording_without_a_picture_is_voice_only(tmp_path):
    out = tmp_path / "a.mp4"
    camera.import_recording(recording(tmp_path / "up.webm", TALK, picture=False), out, -20.0)

    assert camera.probe(out)[1] is False


@needs_ffmpeg
def test_a_silent_recording_is_refused_and_leaves_nothing_behind(tmp_path):
    out = tmp_path / "camera" / "a.mp4"
    with pytest.raises(camera.CameraError, match="heard nothing"):
        camera.import_recording(
            recording(tmp_path / "up.webm", "anullsrc=r=48000:cl=mono"), out, -20.0
        )

    assert list(out.parent.glob("*")) == []


def test_a_silence_that_lasts_to_the_end_has_no_end_in_the_log():
    log = "silence_start: 0\nsilence_end: 1.2 | silence_duration: 1.2\nsilence_start: 4.5\n"

    assert camera.silences(log, 6.0) == [(0.0, 1.2), (4.5, 6.0)]


def test_cues_follow_the_words_and_stay_up_over_short_gaps():
    words = [(" Hello", 0.5, 0.9), (" there.", 0.9, 1.4), (" This", 1.8, 2.0), (" works.", 2.0, 2.6),
             (" Bye.", 6.0, 6.4)]  # fmt: skip

    assert camera.cues_from_words(words, 6.5) == [
        Cue(0.5, 1.8, "Hello there."),
        Cue(1.8, 2.6 + camera.HOLD_S, "This works."),
        Cue(6.0, 6.5, "Bye."),
    ]


def test_words_without_spaces_still_become_cues():
    words = [("안녕", 0.0, 0.4), ("하세요.", 0.4, 1.0), (" 반갑습니다.", 1.2, 2.0)]

    assert [cue.text for cue in camera.cues_from_words(words, 2.0)] == [
        "안녕하세요.",
        "반갑습니다.",
    ]


CUES = [Cue(1.0, 2.0, "One."), Cue(2.0, 4.0, "Too.")]


def test_a_corrected_line_keeps_its_time():
    assert camera.rewrite(CUES, "One.\nTwo.", (0, 9)) == [CUES[0], Cue(2.0, 4.0, "Two.")]


def test_new_lines_share_the_speech_by_length():
    assert camera.rewrite(CUES, "aa\nbb\ncc", (0, 9)) == [
        Cue(1.0, 2.0, "aa"),
        Cue(2.0, 3.0, "bb"),
        Cue(3.0, 4.0, "cc"),
    ]


def test_typed_words_are_split_into_sentences_over_the_whole_clip():
    cues = camera.rewrite([], "First one. Second one.", (1.0, 5.0))

    assert [cue.text for cue in cues] == ["First one.", "Second one."]
    assert (cues[0].start_s, cues[-1].end_s) == (1.0, 5.0)


@needs_ffmpeg
def test_lips_and_voice_stay_together_when_the_picture_starts_late(tmp_path):
    """The picture starts 0.4 s after the sound; both change at 1.5 s of the recording."""
    late, out = tmp_path / "late.mkv", tmp_path / "a.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-itsoffset", "0.4", "-f", "lavfi", "-i",
         "color=c=black:s=64x64:r=30:d=3,drawbox=c=white:t=fill:enable='gte(t,1.1)'",
         "-f", "lavfi", "-i", TALK, "-t", "3.4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "pcm_s16le", str(late)],
        check=True,
    )  # fmt: skip

    camera.import_recording(late, out, -20.0)

    frames = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(out), "-vf", "scale=1:1,format=gray", "-fps_mode", "passthrough", "-f", "rawvideo",
         "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    lit = next(index for index, level in enumerate(frames) if level > 128) / 30
    heard = camera.silences(camera.measure(out, "silencedetect=noise=-38dB:d=0.3"), 3.4)[0][1]
    assert lit == pytest.approx(1.5, abs=0.05)
    assert heard == pytest.approx(1.5, abs=0.05)
