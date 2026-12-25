"""Where a demo's files live in its folder, ``demos/<slug>/`` (stdlib only).

The folder's name is the slug. The CLIs take these as defaults; flags may override them.
"""

from pathlib import Path


def slug(demo_dir):
    return Path(demo_dir).resolve().name


def spec(demo_dir):
    return Path(demo_dir) / "demo.json"


def resolve(base, path):
    """Spec and voice-profile file paths live with their folder unless absolute."""
    return Path(base) / Path(path).expanduser()


def page_source(demo_dir):
    return Path(demo_dir) / "page" / "src" / "index.html"


def page(demo_dir):
    """The self-contained stage page: what is recorded, and what a tour is built from."""
    return Path(demo_dir) / "page" / "index.html"


def tour(demo_dir):
    """The page with its narration inside, to share next to the video."""
    return Path(demo_dir) / f"{slug(demo_dir)}-tour.html"


def raw(demo_dir):
    return Path(demo_dir) / "raw.mp4"


def timeline(demo_dir):
    return Path(demo_dir) / "timeline.jsonl"


def audio_dir(demo_dir):
    return Path(demo_dir) / "audio"


def durations(audio_dir):
    return Path(audio_dir) / "durations.json"


def video(demo_dir):
    """The composed video, <slug>.mp4."""
    return Path(demo_dir) / f"{slug(demo_dir)}.mp4"


def frames(demo_dir):
    """Where check_video.py writes its sheets."""
    return Path(demo_dir) / "frames"


def post_prefix(demo_dir):
    """Post-processing's outputs start with this: <slug>-post.mp4, <slug>-post.srt, ..."""
    return Path(demo_dir) / f"{slug(demo_dir)}-post"


def recipe(demo_dir):
    return Path(demo_dir) / "post.json"


def camera_clip(demo_dir, clip_id):
    """A camera clip from the studio; its subtitles are next to it (``srt``)."""
    return Path(demo_dir) / "camera" / f"{clip_id}.mp4"


def srt(video, language=None):
    """The subtitles next to ``video``; with a language, its translation (<name>.<lang>.srt)."""
    return Path(video).with_suffix(f".{language}.srt" if language else ".srt")


def edit_map(video):
    return Path(video).with_suffix(".editmap.json")
