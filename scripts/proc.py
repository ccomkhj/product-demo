"""Run an external tool (ffmpeg, ffprobe, say, rsvg-convert) for the CLIs (stdlib only)."""

import subprocess

STDERR_LINES = 5  # how much of a failing tool's stderr goes into the error message


def ffprobe_cmd(path, entries, stream=None, output="json", options=()):
    """ffprobe arguments printing ``entries`` (``-show_entries``) of ``path`` as ``output``
    (``-of``). stream: only the first stream of that kind ("v", "a"). options: more flags."""
    select = ["-select_streams", f"{stream}:0"] if stream else []
    return [
        "ffprobe", "-v", "error", *select, *options,
        "-show_entries", entries, "-of", output, str(path),
    ]  # fmt: skip


def run(cmd, *, error, cwd=None):
    """Run ``cmd`` and return its stdout.

    Raises ``error`` (the calling CLI's exception class) when the tool is not on
    PATH or exits non-zero, with the exit code and the end of its stderr.
    """
    return _run(cmd, error, cwd).stdout


def run_logged(cmd, *, error):
    """ffmpeg's analysis filters report on stderr, which ``run`` keeps for failures only."""
    return _run(cmd, error).stderr


def _run(cmd, error, cwd=None):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    except FileNotFoundError as exc:
        raise error(f"{cmd[0]} not found on PATH") from exc
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-STDERR_LINES:])
        raise error(f"{cmd[0]} failed (exit {result.returncode}): {tail}")
    return result
