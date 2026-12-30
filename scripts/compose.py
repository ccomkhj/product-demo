"""Compose a fitted, narrated demo video from a raw screencast (stdlib + ffmpeg).

Usage:
    uv run python scripts/compose.py demos/<slug>/demo.json [--raw RAW] [--timeline TIMELINE]
        [--audio-dir DIR] [--durations DURATIONS] [--out FINAL] [--no-burn-subs]

Defaults are relative to the demo spec's folder: raw.mp4, timeline.jsonl,
audio/ (with <scene-id>.wav), audio/durations.json and <slug>.mp4, where <slug>
is the folder's name. RAW is the full take's recording; a re-take's recording is
the file its ``rec_start`` names, relative to the timeline's folder.

Next to FINAL it also writes FINAL's name with .srt (one cue per narration
sentence), FINAL's name with .editmap.json (see edit_map.py) and transcript.md
(scene titles + narration). The subtitles are also
drawn into the video, with libass when ffmpeg has the `subtitles` filter,
otherwise as cue images rendered by rsvg-convert and overlaid; --no-burn-subs
leaves them out, and --burn-subs fails instead of warning when neither is there.
A spec with an ``avatar`` also gets the presenter bubble drawn in its corner (see
avatar.py), and subtitles at the same edge keep clear of it. Phone scenes are cropped to
their recorded page and drawn in the phone frame on the backdrop (see phone_frame.py).

Each scene is cut from the recording of the newest take that marks it (the full
take, or a re-take after it) into segments at its beat markers,
their frozen frames are dropped with mpdecimate, each segment is held back until
the narration reaches its action's `at` phrase, and the scene is fitted to its
narration (see edit_plan). The scenes are joined in spec order and muxed with
the narration as 30 fps H.264 + AAC. The output names the file of every scene
that is cut from a re-take, and each used take's sync flash.
A page with the 3D character or the doodle (character.py, doodle.py) is not recorded: compose films
it (film.py) from the page, the spec and the narration, so it needs no RAW or TIMELINE, and that
presenter stands where the bubble would. --raw composes a recording of it instead.
Every ffmpeg command is built as an argument list by a ``*_cmd`` function and
run separately by ``run``; ``Recordings`` hands the edit plan each take's
``RawVideo``, which is how the plan measures a recording.
"""

import argparse
import math
import shutil
import sys
import tempfile
import textwrap
from enum import StrEnum
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import demo_paths
import edit_map
import film
import phone_frame
import proc
from avatar import Avatar, burn_avatar, even, geometry
from character import presents
from demo_spec import SpecError, load_spec, read_json_object
from edit_plan import FPS, PlanError, build_plan, film_plan, load_timeline
from subtitles import srt_text
from tour import TourError
from tts import SAMPLE_RATE
from voice_config import saved_photo

SAME_SHAPE = 0.005  # an aspect ratio this close to the viewport's is meant to be the viewport's
# ffmpeg 9.1 never finishes some mono recordings at 176k and up
AAC = ["-c:a", "aac", "-b:a", "128k"]
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]


class ComposeError(RuntimeError):
    """Raised when an input is missing or an ffmpeg step fails."""


class BurnMethod(StrEnum):
    """How --burn-subs draws the subtitles (see docs/adr/0001-burn-subs-rsvg-fallback.md)."""

    SUBTITLES = "subtitles"  # ffmpeg's libass `subtitles` filter
    OVERLAY = "overlay"  # cue images rendered by rsvg-convert, overlaid by ffmpeg


# --- command builders (pure: arguments in, argument list out) ---------------------------


def decimate_cmd(raw, trim_start, trim_end, out):
    """Cut [trim_start, trim_end) from the raw video at 30 fps and drop frozen frames."""
    chain = (
        f"trim=start={trim_start:.3f}:end={trim_end:.3f},setpts=PTS-STARTPTS,"
        f"fps={FPS},mpdecimate,setpts=N/FRAME_RATE/TB"
    )
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(raw),
        "-vf",
        chain,
        "-an",
        "-r",
        str(FPS),
        *X264,
        str(out),
    ]


def flash_stats_cmd(raw):
    """Per-frame luma/chroma stats of a tiny copy of every raw frame, printed with pts_time."""
    return [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(raw),
        "-fps_mode",
        "passthrough",
        "-vf",
        "scale=64:36,signalstats,metadata=print:file=-",
        "-an",
        "-f",
        "null",
        "-",
    ]


def count_frames_cmd(path):
    return proc.ffprobe_cmd(path, "stream=nb_read_packets", "v", "csv=p=0", ["-count_packets"])


def sync_cmd(parts, out):
    """Join a scene's decimated segments, each led by ``lead_frames`` copies of its first frame.

    ``parts`` is [(path, lead_frames)], in order.
    """
    args = ["ffmpeg", "-v", "error", "-y"]
    for path, _ in parts:
        args += ["-i", str(path)]
    chain = [
        f"[{index}:v]tpad=start_mode=clone:start={lead}[s{index}]"
        for index, (_, lead) in enumerate(parts)
    ]
    joined = "".join(f"[s{index}]" for index in range(len(parts)))
    chain.append(f"{joined}concat=n={len(parts)}:v=1:a=0[out]")
    return args + [
        "-filter_complex",
        ";".join(chain),
        "-map",
        "[out]",
        "-an",
        "-r",
        str(FPS),
        *X264,
        str(out),
    ]


def viewport_filters(viewport):
    """A desktop take may not match the viewport, so letterbox rather than stretch.

    A window has whole pixels, so a take meant to match can be a hair off (1492x838 for 16:9);
    that one is stretched, because letterboxing it leaves a thin black line along an edge.
    """
    width, height = _frame(viewport)
    matches = f"lt(abs(iw*{height}/ih/{width}-1),{SAME_SHAPE})"
    return [
        f"scale=w='if({matches},{width},min({width},trunc({height}*iw/ih/2)*2))'"
        f":h='if({matches},{height},min({height},trunc({width}*ih/iw/2)*2))'",
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
    ]


def fit_cmd(src, scene_fit, frames, placement, out):
    """Apply a fit to a decimated segment, place it with ``placement``, emit exactly ``frames``."""
    filters = []
    if scene_fit.speed != 1.0:
        filters.append(f"setpts=PTS/{scene_fit.speed:.6f}")
    filters += [
        f"fps={FPS}",
        *placement,
        "setsar=1",
        # Always clone the last frame a little past the target, then cut at
        # exactly ``frames``: covers the hold and any rounding short-fall.
        f"tpad=stop_mode=clone:stop_duration={scene_fit.hold_s + 1:.3f}",
    ]
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(src),
        "-vf",
        ",".join(filters),
        "-an",
        "-frames:v",
        str(frames),
        "-r",
        str(FPS),
        *X264,
        str(out),
    ]


def concat_video_cmd(list_file, out):
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-c",
        "copy",
        str(out),
    ]


def concat_audio_cmd(wavs_and_lengths, out):
    """Pad (apad) or trim each narration WAV to its scene length and join them."""
    args = ["ffmpeg", "-v", "error", "-y"]
    for wav, _ in wavs_and_lengths:
        args += ["-i", str(wav)]
    parts = []
    for index, (_, seconds) in enumerate(wavs_and_lengths):
        parts.append(
            f"[{index}:a]aresample={SAMPLE_RATE},aformat=channel_layouts=mono,"
            f"apad=whole_dur={seconds:.6f},atrim=end={seconds:.6f},"
            f"asetpts=PTS-STARTPTS[a{index}]"
        )
    joined = "".join(f"[a{i}]" for i in range(len(wavs_and_lengths)))
    parts.append(f"{joined}concat=n={len(wavs_and_lengths)}:v=0:a=1[out]")
    return args + [
        "-filter_complex",
        ";".join(parts),
        "-map",
        "[out]",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]


# ffmpeg renders an .srt on a 384 x 288 libass canvas; the style below is in its units.
LIBASS_WIDTH, LIBASS_HEIGHT, LIBASS_MARGIN = 384, 288, 10
LIBASS_FONT, LIBASS_MARGIN_V = 18, 18
OVERLAY_BOTTOM = 0.04  # of the height: the gap under an overlaid cue
# Cues sit on a dark band this opaque: page text under a cue would otherwise show through.
BACKING_OPACITY = 0.65
LIBASS_BOX = 6  # the band's padding around the text (Outline under BorderStyle=3)


def subtitles_burn_cmd(video, srt_name, out, side_margin=LIBASS_MARGIN):
    """Burn an .srt with libass (the ``subtitles`` filter); run with cwd = the srt's folder.

    ``side_margin`` is the left and right margin in libass units, the same on both sides
    so the lines stay centred.
    """
    style = (
        f"FontName=Helvetica,FontSize={LIBASS_FONT},PrimaryColour=&H00FFFFFF,"
        f"OutlineColour=&H{round((1 - BACKING_OPACITY) * 255):02X}000000,BorderStyle=3,"
        f"Outline={LIBASS_BOX},Shadow=0,MarginV={LIBASS_MARGIN_V},"
        f"MarginL={side_margin},MarginR={side_margin}"
    )
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(video),
        "-vf",
        f"subtitles=filename={srt_name}:force_style='{style}'",
        "-an",
        "-r",
        str(FPS),
        *X264,
        str(out),
    ]


def overlay_burn_cmd(video, overlays, out):
    """Burn pre-rendered cue images: ``overlays`` is [(png, start_s, end_s, y)], one per cue."""
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(video)]
    for png, *_ in overlays:
        args += ["-i", str(png)]
    chain, last = [], "0:v"
    for index, (_, start, end, y) in enumerate(overlays, start=1):
        chain.append(
            f"[{last}][{index}:v]overlay=x=0:y={y}:"
            # not between(): it includes the end, and the next cue starts in that very frame
            f"enable='gte(t,{start:.3f})*lt(t,{end:.3f})'[v{index}]"
        )
        last = f"v{index}"
    return args + [
        "-filter_complex",
        ";".join(chain),
        "-map",
        f"[{last}]",
        "-an",
        "-r",
        str(FPS),
        *X264,
        str(out),
    ]


def svg_to_png_cmd(svg, png):
    return ["rsvg-convert", "-o", str(png), str(svg)]


def mux_cmd(video, audio, out):
    return [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(video),
        "-i",
        str(audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        *AAC,
        "-movflags",
        "+faststart",
        str(out),
    ]


# --- sync flash (pure) ----------------------------------------------------------------

# __demo.sync() fills the viewport with #ff00ff: Y 106, U 202, V 222. Every pixel of a
# flash frame is close to that; no ordinary page frame has chroma this high throughout.
FLASH_MIN_U, FLASH_MIN_V = 170, 190


def first_flash_s(stats):
    """The pts_time of the first all-magenta frame in ``flash_stats_cmd`` output, or None."""
    pts, values = None, {}
    for line in [*stats.splitlines(), "frame:end"]:
        if line.startswith("frame:"):
            if (
                pts is not None
                and values.get("UMIN", 0) >= FLASH_MIN_U
                and values.get("VMIN", 0) >= FLASH_MIN_V
            ):
                return pts
            fields = dict(part.split(":", 1) for part in line.split() if ":" in part)
            pts = float(fields["pts_time"]) if "pts_time" in fields else None
            values = {}
        elif line.startswith("lavfi.signalstats."):
            key, _, value = line[len("lavfi.signalstats.") :].partition("=")
            values[key] = float(value)
    return None


# --- text outputs (pure) -------------------------------------------------------------


def transcript_text(title, plan):
    """Render the narration as Markdown: the demo title, then each scene's title and narration."""
    lines = [f"# {title}", ""]
    for scene in plan.scenes:
        label = " (phone)" if scene.device == "phone" else ""
        lines += [f"## {scene.title}{label}", "", scene.narration.strip(), ""]
    return "\n".join(lines)


def cue_svg(text, width, height, reserve=0):
    """Render one cue as a transparent ``width``-wide SVG strip of centred text on a dark band.

    Lines wrap so that their band keeps ``reserve`` pixels clear at both sides. Returns (svg, strip_height).
    Used to burn subtitles when ffmpeg lacks libass.
    """
    font = max(14, round(height * 0.045))
    line_h = round(font * 1.3)
    per_line = max(10, int(min(width * 0.85, width - 2 * reserve - font) / (font * 0.55)))
    lines = textwrap.wrap(text, per_line) or [""]
    strip_h = line_h * len(lines) + font
    tspans = "".join(
        f'<tspan x="{width / 2:.0f}" y="{font // 2 + line_h * (i + 1) - (line_h - font)}">'
        f"{xml_escape(line)}</tspan>"
        for i, line in enumerate(lines)
    )
    band_w = min(width, max(len(line) for line in lines) * font * 0.55 + font)
    band = (
        f'<rect x="{(width - band_w) / 2:.0f}" y="0" width="{band_w:.0f}" height="{strip_h}" '
        f'rx="{font // 4}" fill="black" fill-opacity="{BACKING_OPACITY}"/>'
    )
    # The outline is its own text layer under the fill: rsvg-convert ignores paint-order,
    # and a stroke drawn over the fill eats into the letters.
    text_attrs = (
        f'font-family="Helvetica, Arial, sans-serif" font-size="{font}" '
        f'font-weight="600" text-anchor="middle"'
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{strip_h}">{band}'
        f'<text {text_attrs} fill="black" stroke="black" stroke-width="{max(2, font // 6)}" '
        f'stroke-linejoin="round">{tspans}</text>'
        f'<text {text_attrs} fill="white">{tspans}</text></svg>'
    )
    return svg, strip_h


def action_line(action):
    """One ``at`` action's line of compose output: where it starts, and how late if it is."""
    late = f"\tlate {action.late_s:.3f}s" if action.late_s else ""
    return f'at\t{action.scene_id}\t{action.index}\t{action.start_s:.3f}s\t"{action.phrase}"{late}'


# --- runner ---------------------------------------------------------------------------


def run(cmd, cwd=None):
    """Run one command; raise ComposeError with ffmpeg's message if it fails."""
    return proc.run(cmd, cwd=cwd, error=ComposeError)


def burn_method(*, probe=None):
    """How subtitles can be burned in here: a BurnMethod, or None if neither tool is present."""
    try:
        filters = (probe or run)(["ffmpeg", "-hide_banner", "-filters"])
    except ComposeError:
        filters = ""
    if any(line.split()[1:2] == ["subtitles"] for line in filters.splitlines()):
        return BurnMethod.SUBTITLES
    if shutil.which("rsvg-convert"):
        return BurnMethod.OVERLAY
    return None


def burn_subtitles(video, cues, viewport, method, out, work_dir, reserve=0):
    """Burn ``cues`` into ``video`` with libass, or as pre-rendered images overlaid by ffmpeg.

    The lines keep ``reserve`` pixels clear at both sides (where a bubble sits).
    """
    width, height = _frame(viewport)
    if method is BurnMethod.SUBTITLES:
        (work_dir / "subs.srt").write_text(srt_text(cues), encoding="utf-8")
        margin = _libass_side_margin(reserve, width)
        run(
            subtitles_burn_cmd(Path(video).resolve(), "subs.srt", Path(out).resolve(), margin),
            cwd=work_dir,
        )
        return
    overlays = []
    for index, cue in enumerate(cues):
        svg, strip_h = cue_svg(cue.text, width, height, reserve)
        svg_path, png = work_dir / f"cue-{index:03d}.svg", work_dir / f"cue-{index:03d}.png"
        svg_path.write_text(svg, encoding="utf-8")
        run(svg_to_png_cmd(svg_path, png))
        y = max(0, height - strip_h - round(height * OVERLAY_BOTTOM))
        overlays.append((png, cue.start_s, cue.end_s, y))
    if not overlays:
        shutil.copyfile(video, out)
        return
    run(overlay_burn_cmd(video, overlays, out))


class RawVideo:
    """One take's screencast as ``build_plan`` measures it, with ffmpeg.

    Each window it is asked about is decimated into ``work_dir`` once and kept there
    (``decimated``) for the rest of the pipeline. It only checks that the file
    exists when first asked, so a bad timeline is reported before a missing video.
    """

    def __init__(self, path, work_dir):
        self.path, self._work_dir = Path(path), Path(work_dir)
        self._decimated = {}

    def flash_s(self):
        self._check()
        return first_flash_s(run(flash_stats_cmd(self.path)))

    def frames(self, trim_start, trim_end):
        self._check()
        out = self._work_dir / f"decimated-{len(self._decimated):03d}.mp4"
        run(decimate_cmd(self.path, trim_start, trim_end, out))
        self._decimated[(trim_start, trim_end)] = out
        return int(run(count_frames_cmd(out)).strip() or 0)

    def decimated(self, trim_start, trim_end):
        """The decimated file of a window that ``frames`` measured."""
        return self._decimated[(trim_start, trim_end)]

    def size(self):
        """Phone crops are in take pixels, which only the file itself knows."""
        self._check()
        out = run(proc.ffprobe_cmd(self.path, "stream=width,height", "v", "csv=p=0"))
        width, height = out.strip().split(",")[:2]
        return int(width), int(height)

    def _check(self):
        if not self.path.is_file():
            raise ComposeError(f"raw recording not found: {self.path}")


class Recordings(dict):
    """Each take's RawVideo by its file (None: the full take), made when first asked for.

    Keeping one RawVideo per file on disk is what lets ``build_plan`` tell that two
    takes were recorded into the same file.
    """

    def __init__(self, raw, retake_dir, work_dir):
        super().__init__()
        self._raw, self._retake_dir, self._work_dir = raw, retake_dir, Path(work_dir)
        self._by_path = {}

    def __missing__(self, file):
        path = Path(self._raw) if file is None else demo_paths.resolve(self._retake_dir, file)
        video = self._by_path.get(path.resolve())
        if video is None:
            # a folder per recording, so their decimated files can't collide
            work_dir = self._work_dir / f"take-{len(self._by_path)}"
            work_dir.mkdir()
            video = self._by_path[path.resolve()] = RawVideo(path, work_dir)
        self[file] = video
        return video


def phone_layouts(plan, spec, reserve, videos):
    """Only a phone scene needs its take's size, so a desktop-only demo never probes it."""
    phones = [scene for scene in plan.scenes if scene.device == "phone"]
    band = subtitle_band(
        [cue.text for cue in plan.cues if cue.scene_id in {scene.id for scene in phones}],
        spec["viewport"],
        reserve,
    )
    sizes = {scene.take: videos[scene.take.file].size() for scene in phones}
    layouts = {}
    for scene in phones:
        layouts |= phone_frame.layouts(
            {scene.id: scene.phone_page},
            sizes[scene.take],
            spec["phone"],
            _frame(spec["viewport"]),
            band,
        )
    return layouts


def subtitle_band(texts, viewport, reserve=0):
    """Phone frames sit above the deepest cue either burn method may draw, so none covers a screen."""
    width, height = _frame(viewport)
    return max(
        (max(_libass_band(text, width, height, reserve), _overlay_band(text, width, height, reserve))
         for text in texts),
        default=0,
    )  # fmt: skip


def burned_cue_box(text, width, height, reserve=0):
    """(x, y, w, h) holding a burned-in cue whichever way it was burned, so it can be covered."""
    font = round(height * 0.045)
    top = subtitle_band([text], {"width": width, "height": height}, reserve)
    bottom = round(height * OVERLAY_BOTTOM) // 2
    lines = textwrap.wrap(
        text, max(10, int(min(width * 0.85, width - 2 * reserve) / (font * 0.55)))
    )
    w = even(min(width - 2 * reserve, (max(map(len, lines), default=0) * 0.62 + 2) * font))
    h = even(min(height, top + font // 2) - bottom)
    return even((width - w) // 2), even(height - bottom - h), w, h


def _libass_band(text, width, height, reserve):
    """libass wraps on its own, so assume wide glyphs (0.6 em) and tall lines (1.25 em)."""
    scale = height / LIBASS_HEIGHT
    side = _libass_side_margin(reserve, width) * width / LIBASS_WIDTH
    per_line = max(1, int((width - 2 * side) / (LIBASS_FONT * scale * 0.6)))
    lines = len(textwrap.wrap(text, per_line)) or 1
    return math.ceil((LIBASS_MARGIN_V + LIBASS_BOX + lines * LIBASS_FONT * 1.25) * scale)


def _overlay_band(text, width, height, reserve):
    return cue_svg(text, width, height, reserve)[1] + round(height * OVERLAY_BOTTOM)


def _libass_side_margin(reserve, width):
    return max(LIBASS_MARGIN, math.ceil(reserve * LIBASS_WIDTH / width) + LIBASS_BOX)


def compose(spec, timeline, durations, videos, audio_dir, out, work_dir, method=None, avatar=None):
    """Plan the edit against the takes' recordings and run the ffmpeg pipeline; return the plan.

    With a BurnMethod ``method`` the plan's subtitle cues are drawn into the video; with
    an Avatar ``avatar`` its bubble is drawn in its corner, glowing with the narration.
    """
    audio_dir, work_dir = Path(audio_dir), Path(work_dir)
    plan = build_plan(spec, timeline, durations, videos)
    audio_parts = narration_parts(plan, audio_dir)
    reserve = geometry(avatar, *_frame(spec["viewport"])).reserve if avatar else 0
    layouts = phone_layouts(plan, spec, reserve, videos)

    clips = []
    for index, scene in enumerate(plan.scenes):
        video = videos[scene.take.file]
        parts = [
            (video.decimated(segment.trim_start, segment.trim_end), segment.lead_frames)
            for segment in scene.segments
            if segment.frames
        ]
        if len(parts) == 1 and parts[0][1] == 0:
            synced = parts[0][0]
        else:
            synced = work_dir / f"{index:03d}-synced.mp4"
            run(sync_cmd(parts, synced))
        fitted = work_dir / f"{index:03d}-fitted.mp4"
        if scene.id in layouts:
            layout = layouts[scene.id]
            screen = work_dir / f"{index:03d}-screen.mp4"
            run(fit_cmd(synced, scene.fit, scene.frames, layout.screen_filters(), screen))
            phone_frame.draw(screen, layout, scene.frames, FPS, X264, fitted, work_dir, run)
        else:
            placement = viewport_filters(spec["viewport"])
            run(fit_cmd(synced, scene.fit, scene.frames, placement, fitted))
        clips.append(fitted)
    audio = work_dir / "audio.wav"
    run(concat_audio_cmd(audio_parts, audio))
    finish(plan, clips, audio, spec["viewport"], out, work_dir, method, reserve, avatar)
    return plan


def compose_film(spec, page, durations, audio_dir, out, work_dir, method=None):
    """The same video for a page someone on it presents, which is filmed instead of recorded."""
    work_dir = Path(work_dir)
    plan = film_plan(spec, durations)
    audio = work_dir / "audio.wav"
    run(concat_audio_cmd(narration_parts(plan, audio_dir), audio))
    clips, reserve = film.film(page, spec, plan, audio, _frame(spec["viewport"]), work_dir)
    finish(plan, clips, audio, spec["viewport"], out, work_dir, method, reserve)
    return plan


def narration_parts(plan, audio_dir):
    """[(WAV, scene length)] in plan order, checked before anything slow starts."""
    parts = [(Path(audio_dir) / f"{scene.id}.wav", scene.scene_s) for scene in plan.scenes]
    for wav, _ in parts:
        if not wav.is_file():
            raise ComposeError(f"narration audio for scene '{wav.stem}' not found: {wav}")
    return parts


def finish(plan, clips, audio, viewport, out, work_dir, method, reserve, avatar=None):
    """Join the clips and add what every video gets, however its pictures were made."""
    list_file, video = work_dir / "scenes.txt", work_dir / "video.mp4"
    list_file.write_text("".join(f"file '{clip.as_posix()}'\n" for clip in clips))
    run(concat_video_cmd(list_file, video))
    if method is not None:
        burned = work_dir / "burned.mp4"
        burn_subtitles(video, plan.cues, viewport, method, burned, work_dir, reserve)
        video = burned
    if avatar is not None:
        bubbled = work_dir / "bubbled.mp4"
        burn_avatar(video, audio, avatar, viewport, FPS, bubbled, work_dir, run)
        video = bubbled
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    run(mux_cmd(video, audio, out))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="compose", description=__doc__.splitlines()[0])
    parser.add_argument("spec", type=Path, help="demos/<slug>/demo.json")
    parser.add_argument("--raw", type=Path, help="raw screencast (default: <demo>/raw.mp4)")
    parser.add_argument("--timeline", type=Path, help="default: <demo>/timeline.jsonl")
    parser.add_argument("--audio-dir", type=Path, help="default: <demo>/audio")
    parser.add_argument("--durations", type=Path, help="default: <audio-dir>/durations.json")
    parser.add_argument(
        "--out", type=Path, help="default: <demo>/<slug>.mp4, named after the demo folder"
    )
    parser.add_argument(
        "--burn-subs",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="draw the subtitles into the video (default: when a burn method "
        "is available; the .srt is always written)",
    )
    args = parser.parse_args(argv)

    demo_dir = args.spec.parent
    audio_dir = args.audio_dir or demo_paths.audio_dir(demo_dir)
    out = args.out or demo_paths.video(demo_dir)
    srt_path, transcript_path = demo_paths.srt(out), out.parent / "transcript.md"
    try:
        spec = load_spec(args.spec)
        page = None if args.raw else presented_page(demo_dir)
        timeline_path = args.timeline or demo_paths.timeline(demo_dir)
        timeline = None if page else load_timeline(timeline_path)
        durations = read_json_object(
            args.durations or demo_paths.durations(audio_dir),
            "durations",
            ComposeError,
            hint="; run tts.py first",
            shape="a JSON object of scene id -> seconds",
        )
        raw = args.raw or demo_paths.raw(demo_dir)
        avatar = None if page else spec_avatar(spec, demo_dir)
        method = burn_method() if args.burn_subs is not False else None
        if method is None and args.burn_subs:
            raise ComposeError(
                "--burn-subs needs an ffmpeg with libass (the `subtitles` filter) "
                "or rsvg-convert (`brew install librsvg`); drop the flag to get "
                "the subtitles only as a separate .srt"
            )
        if method is None and args.burn_subs is None:
            print(
                "compose: warning: neither libass nor rsvg-convert is available, so the "
                "subtitles are only in the .srt (`brew install librsvg` to burn them in)",
                file=sys.stderr,
            )
        with tempfile.TemporaryDirectory(prefix="compose-") as work_dir:
            if page:
                plan = compose_film(spec, page, durations, audio_dir, out, work_dir, method)
            else:
                plan = compose(
                    spec,
                    timeline,
                    durations,
                    Recordings(raw, timeline_path.parent, work_dir),
                    audio_dir,
                    out,
                    work_dir,
                    method=method,
                    avatar=avatar,
                )
        srt_path.write_text(srt_text(plan.cues), encoding="utf-8")
        glide_s = 0 if page else edit_map.GLIDE_S
        edit_map.write(edit_map.build(spec, plan, method is not None, glide_s), out)
        transcript_path.write_text(
            transcript_text(spec.get("title") or demo_dir.name, plan), encoding="utf-8"
        )
    except (
        SpecError,
        PlanError,
        TourError,
        film.FilmError,
        phone_frame.PhoneFrameError,
        ComposeError,
    ) as exc:
        print(f"compose: error: {exc}", file=sys.stderr)
        return 1

    actions = {}
    for action in plan.actions:
        actions.setdefault(action.scene_id, []).append(action)
    for scene in plan.scenes:
        print(
            f"{scene.id}\t{scene.fit.strategy}\t{scene.fit.speed:.2f}x\t"
            f"video {scene.video_s:.3f}s\taudio {scene.audio_s:.3f}s\tscene {scene.scene_s:.3f}s"
            + ("\tphone" if scene.device == "phone" else "")
            + (f"\tfrom {scene.take.file}" if scene.take.file is not None else "")
        )
        for action in actions.get(scene.id, ()):
            print(action_line(action))
    for take in plan.takes:
        if take.flash_s is not None:
            print(f"sync\tflash at {take.flash_s:.3f}s in {take.recording}")
    print(f"total\t{plan.total_s:.3f}s\t{out}")
    print(
        f"subtitles\t{len(plan.cues)} cues\t{srt_path}\t"
        f"{f'burned in ({method})' if method else 'not burned in'}"
    )
    print(f"transcript\t{transcript_path}")
    if page:
        bubble = ", in place of the photo bubble" if "avatar" in spec else ""
        print(f"character\tfilmed{bubble}")
    if avatar:
        print(f"avatar\t{avatar.corner}\t{avatar.image}")
    return 0


def presented_page(demo_dir):
    """The demo's stage page when the 3D character or the doodle presents it, else None."""
    page = demo_paths.page(demo_dir)
    text = page.read_text(encoding="utf-8") if page.is_file() else ""
    return text if presents(text) else None


def spec_avatar(spec, demo_dir):
    """The spec's ``avatar`` as an Avatar, its image relative to the demo folder or the saved
    own_photo; None without one."""
    if "avatar" not in spec:
        return None
    fields = spec["avatar"]
    if "profile" in fields:
        try:
            return Avatar(saved_photo(), fields["corner"], fields["size"])
        except ValueError as exc:
            raise ComposeError(str(exc)) from exc
    image = demo_paths.resolve(demo_dir, fields["image"])
    if not image.is_file():
        raise ComposeError(f"avatar image not found: {image}")
    return Avatar(image, fields["corner"], fields["size"])


def _frame(viewport):
    return even(viewport["width"]), even(viewport["height"])


if __name__ == "__main__":
    sys.exit(main())
