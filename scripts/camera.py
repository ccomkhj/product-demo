"""Camera clips: what the user says to the camera in the studio, made ready for the post recipe.

A clip is ``<demo>/camera/<id>.mp4`` with its subtitles next to it (``<id>.srt``, in clip
seconds). Stdlib + ffmpeg; the words come from whisper_stt.py, which uv runs on its own.
"""

import json
import re
import tempfile
from pathlib import Path

import proc
from compose import AAC
from edit_plan import FPS
from narration import Narration
from subtitles import Cue

LEAD_S, TAIL_S = 0.25, 0.4  # what stays of the silence before the first and after the last word
SILENCE_DB, CLIP_SILENCE_DB = -40, -38
PAUSE_S = 0.2  # the shortest silence that counts as a pause of the narrator
GAP_S = 1.0  # a subtitle stays up over a shorter gap than this
HOLD_S = 0.3  # and this long after the last word
MIN_LOUDNESS, MAX_LOUDNESS = -26.0, -14.0  # LUFS a clip is brought to, whatever the demo's is


class CameraError(ValueError):
    """Raised when a recording can't be used; the message is shown to the user as it is."""


def run(cmd, timeout_s=None):
    return proc.run(cmd, error=CameraError, timeout_s=timeout_s)


def measure(path, audio_filter):
    """What an ffmpeg analysis filter logs about the sound of ``path``."""
    return proc.run_logged(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
         "-af", audio_filter, "-f", "null", "-"],
        error=CameraError,
    )  # fmt: skip


def loudness(path):
    """Integrated loudness in LUFS, so the user is as loud as the narrator."""
    values = re.findall(r"^\s+I:\s+(-?[\d.]+|-?inf|nan) LUFS", measure(path, "ebur128"), re.M)
    return float(values[-1]) if values else float("-inf")


def silences(log, total_s):
    """[(start, end)] from silencedetect's log; one that lasts to the end has no end line."""
    starts = [max(0.0, float(v)) for v in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(v) for v in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, [*ends, total_s][: len(starts)]))


def pauses(path, total_s):
    """The middles of the narrator's pauses, where a clip interrupts nobody."""
    log = measure(path, f"silencedetect=noise={SILENCE_DB}dB:d={PAUSE_S}")
    return [round((start + end) / 2, 3) for start, end in silences(log, total_s)]


def speech_span(path, total_s):
    """(from, to): the clip without the silence before the first and after the last word."""
    quiet = silences(measure(path, f"silencedetect=noise={CLIP_SILENCE_DB}dB:d=0.3"), total_s)
    start, end = 0.0, total_s
    if quiet and quiet[0][0] < 0.05:
        start = quiet[0][1]
    if quiet and quiet[-1][1] > total_s - 0.05:
        end = quiet[-1][0]
    if end <= start:
        raise CameraError(
            "I heard nothing in this recording. Check the microphone, then try again."
        )
    return round(max(0.0, start - LEAD_S), 3), round(min(total_s, end + TAIL_S), 3)


def probe(path):
    """(seconds, whether it has a picture) of a recording."""
    info = json.loads(run(proc.ffprobe_cmd(path, "stream=codec_type:format=duration")))
    kinds = {stream["codec_type"] for stream in info.get("streams", [])}
    if "audio" not in kinds:
        raise CameraError("The recording has no sound. Check the microphone, then try again.")
    return float(info["format"].get("duration") or 0), "video" in kinds


def import_cmd(source, out, gain_db, picture):
    """A browser's recording has no length, an uneven frame rate and a picture that may start after
    the sound; this one can be cut exactly, with lips and voice together."""
    video = (
        ["-map", "0:v:0", "-vf", f"fps={FPS}:start_time=0,scale='trunc(iw/2)*2':'trunc(ih/2)*2',setsar=1",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
        if picture
        else []
    )  # fmt: skip
    return [
        "ffmpeg", "-v", "error", "-y", "-nostdin", "-protocol_whitelist", "file,pipe",
        "-i", str(source), *video, "-map", "0:a:0",
        "-af", f"aresample=async=1:first_pts=0,highpass=f=80,volume={gain_db:.2f}dB,alimiter=limit=0.9:level=0",
        "-ar", "48000", *AAC, "-movflags", "+faststart", str(out),
    ]  # fmt: skip


def import_limit_s(source):
    """A stuck ffmpeg must not leave the page on "Saving…"; even a slow computer beats this."""
    return 120 + source.stat().st_size / 100_000


def import_recording(source, out, target_lufs):
    """Turn the browser's upload into the clip ``out``; return its (from, to)."""
    _, picture = probe(source)
    heard = loudness(source)
    if heard < -60:
        raise CameraError(
            "I heard nothing in this recording. Check the microphone, then try again."
        )
    gain = min(max(target_lufs, MIN_LOUDNESS), MAX_LOUDNESS) - heard
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        ready = Path(work) / out.name
        run(import_cmd(source, ready, min(gain, 30), picture), import_limit_s(source))
        seconds, _ = probe(ready)
        span = speech_span(ready, seconds)
        ready.replace(out)
    return span


# --- subtitles ------------------------------------------------------------------------


def transcribe(clip):
    """[(word, start, end)] of what ``clip`` says; CameraError where Whisper can't run."""
    script = Path(__file__).with_name("whisper_stt.py")
    with tempfile.TemporaryDirectory(prefix="camera-") as work:
        out = Path(work) / "words.json"
        run(["uv", "run", "--quiet", "--script", str(script), "--audio", str(clip),
             "--out", str(out),])  # fmt: skip
        return [tuple(word) for word in json.loads(out.read_text(encoding="utf-8"))]


def cues_from_words(words, end_s):
    """Subtitle cues cut like the narrator's, each timed by the words in it."""
    text = " ".join("".join(word for word, _, _ in words).split())
    owners = [index for index, (word, _, _) in enumerate(words) for c in word if not c.isspace()]
    cues, at = [], 0
    for _, _, piece in Narration(text).cue_shares():
        size = sum(not c.isspace() for c in piece)
        first, last = owners[at], owners[at + size - 1]
        cues.append(Cue(words[first][1], words[last][2], piece))
        at += size
    return _steady(cues, end_s)


def _steady(cues, end_s):
    """Subtitles that blink off between two sentences are harder to read than ones that stay."""
    steady = []
    for cue, following in zip(cues, [*cues[1:], None]):
        if following and following.start_s - cue.end_s < GAP_S:
            end = following.start_s
        else:
            end = min(cue.end_s + HOLD_S, following.start_s if following else end_s)
        steady.append(Cue(cue.start_s, max(end, cue.start_s), cue.text))
    return steady


def rewrite(cues, text, span):
    """The user's own wording, one cue a line. As many lines as before keep their times;
    otherwise the lines share the speech by length."""
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    if len(lines) == len(cues):
        return [Cue(cue.start_s, cue.end_s, line) for cue, line in zip(cues, lines)]
    if len(lines) == 1:
        lines = [piece for _, _, piece in Narration(lines[0]).cue_shares()]
    start, end = (cues[0].start_s, cues[-1].end_s) if cues else span
    total, done, shared = sum(map(len, lines)), 0, []
    for line in lines:
        begin, done = done, done + len(line)
        shared.append(
            Cue(start + (end - start) * begin / total, start + (end - start) * done / total, line)
        )
    return shared
