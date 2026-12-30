# /// script
# requires-python = ">=3.11"
# dependencies = ["mlx-audio==0.6.1"]
# ///
"""Blind listening test: one scene in your cloned voice, made four ways, to pick by ear.

Usage:
    uv run --script scripts/voice_test.py [--voice NAME] [--text SCENE] [--takes N] [--out DIR]

Asks for one new recording in a talking tone, then opens a page with versions A to D. The
recording stays in the test folder: the saved voices are only read. A second run reuses it;
delete the folder to record again.
"""

import argparse
import html
import json
import os
import random
import subprocess
import sys
import webbrowser
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

from qwen3_tts import load_local_model, write_audio
from voice_config import DEFAULT_VOICE, check_platform, read_registry, resolve_voice_config

# The model's own default; mlx-audio 0.6.1 raises it to 1.5 when it clones with a transcript.
PENALTY = 1.05
TOKENS_PER_SECOND = 12.5
TRIES = 3
LOUDNESS = 0.06  # one RMS level for all, because the louder of two voices seems the better one


class Passage(NamedTuple):
    """What to say in a talking tone when recording, and the scene every version speaks."""

    talk: str
    scene: str


PASSAGES = {
    "english": Passage(
        "So, the funny thing is, I didn't even plan to build this. I was just tired of recording "
        "the same video again and again, you know? And then I thought, wait, why am I doing this "
        "by hand? So I tried something, and honestly, it worked way better than I expected.",
        "Every release needs a demo video. Somebody records it, usually late, usually in eleven "
        "takes. This repository does it instead. Open the skills folder, and look inside.",
    ),
    "german": Passage(
        "Also, das Lustige ist, ich wollte das eigentlich gar nicht bauen. Ich hatte einfach keine "
        "Lust mehr, immer wieder dasselbe Video aufzunehmen, weißt du? Und dann dachte ich, "
        "Moment, warum mache ich das von Hand? Und ehrlich gesagt lief es viel besser als gedacht.",
        "Jedes Release braucht ein Demovideo. Irgendwer nimmt es auf, meistens spät, meistens in "
        "elf Anläufen. Dieses Repository erledigt das. Öffne den Ordner und schau hinein.",
    ),
}


class Version(NamedTuple):
    """One way to clone: which recording, whether its transcript is used, and the penalty."""

    label: str
    recording: str
    transcript: bool = True
    penalty: float | None = None


VERSIONS = (
    Version("With the transcript", "saved"),
    Version("With the transcript, lower penalty", "saved", penalty=PENALTY),
    Version("With the transcript, lower penalty, talking-tone recording", "talk", penalty=PENALTY),
    Version("How it works today: no transcript", "saved", transcript=False),
)


def record_talk(out, language, passage):
    """So the test recording gets the recorder's checks without entering the real registry."""
    config_home = (out / "recording").resolve()
    folder = config_home / "product-demo"
    folder.mkdir(parents=True, exist_ok=True)  # an existing folder is never filled from .voices
    print(
        "Say the passage on the page as you would tell it to a colleague, not as an announcer. "
        "Whatever the page says, this recording is only for this test.",
        flush=True,
    )
    recorder = Path(__file__).with_name("own_voice.py")
    command = [sys.executable, str(recorder), "--name", "talk", "--language", language]
    env = {**os.environ, "XDG_CONFIG_HOME": str(config_home)}
    if subprocess.run([*command, "--text", passage], env=env).returncode:
        raise ValueError("the recording was not saved")
    saved = json.loads((folder / "config.json").read_text())["voices"]["talk"]
    return {**saved, "reference_audio": str(folder / saved["reference_audio"])}


def length_limit(text):
    """In seconds, about twice a slow reading: a lower penalty can make the model never stop."""
    return len(text) / 7 + 3


def speak(model, version, text, reference, language, load_audio):
    limit = int(length_limit(text) * TOKENS_PER_SECOND)
    if version.penalty is None:
        transcript = {"ref_text": reference["reference_text"]} if version.transcript else {}
        return model.generate(
            text=text,
            ref_audio=reference["reference_audio"],
            lang_code=language,
            max_tokens=limit,
            **transcript,
        )
    # generate() can't go below 1.5; the method it calls takes any penalty.
    return model._generate_icl(
        text=text,
        ref_audio=load_audio(reference["reference_audio"], sample_rate=model.sample_rate),
        ref_text=reference["reference_text"],
        language=language,
        max_tokens=limit,
        repetition_penalty=version.penalty,
    )


def write_take(results, path):
    """Returns the seconds written, so the caller can tell a take that never stopped."""
    import numpy as np

    results = list(results)
    if not results:
        raise ValueError("model returned no audio")
    samples = np.concatenate([np.asarray(r.audio).reshape(-1) for r in results])
    rate = results[0].sample_rate
    level = float(np.sqrt(np.mean(samples**2))) if samples.size else 0
    write_audio([SimpleNamespace(audio=samples * LOUDNESS / (level or 1), sample_rate=rate)], path)
    return samples.size / rate


def make_takes(model, order, text, references, language, takes, out, load_audio, seed):
    """Versions share each take's seed; returns how often each version ran on and was redone."""
    redone = {letter: 0 for letter in order}
    for number, (letter, version) in enumerate(order.items()):
        for take in range(1, takes + 1):
            print(f"making take {number * takes + take} of {len(order) * takes}", flush=True)
            for attempt in range(TRIES):
                seed(take + 100 * attempt)
                reference = references[version.recording]
                results = speak(model, version, text, reference, language, load_audio)
                # One second of slack: the decoder may trim the end of a take cut off at the limit.
                if write_take(results, out / f"{letter}{take}.wav") < length_limit(text) - 1:
                    break
                redone[letter] += 1
    return redone


def page(order, redone, text, takes):
    players = "".join(
        f'<h2>{letter}</h2><label><input type="radio" name="pick" value="{letter}"> '
        "Sounds most like me talking</label>"
        + "".join(
            f'<audio controls src="{letter}{take}.wav"></audio>' for take in range(1, takes + 1)
        )
        for letter in order
    )
    key = {
        letter: version.label + (f" (ran on {redone[letter]}x)" if redone[letter] else "")
        for letter, version in order.items()
    }
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Which one sounds like you?</title>
<style>
body {{font: 18px/1.6 system-ui; max-width: 680px; margin: 60px auto; padding: 0 24px; color: #172536; background: #f5f7fa}}
audio {{display: block; width: 100%; margin: 8px 0}} h2 {{margin: 32px 0 0}}
button {{font: inherit; padding: 10px 20px; margin: 32px 0 8px}}
</style>
<h1>Which one sounds like you?</h1>
<p>Each letter is one way to make your voice, with {takes} take(s) of the same scene. Judge the
letter, not a single take. They are equally loud, at normal speed.</p>
<p><em>{html.escape(text)}</em></p>
{players}
<h2>Or</h2><label><input type="radio" name="pick" value=""> None of them, or I can't tell</label><br>
<button id="reveal" disabled>Show what they are</button>
<ul id="key"></ul>
<script>
const key = {json.dumps(key)};
const reveal = document.querySelector('#reveal'), picks = [...document.querySelectorAll('input')];
picks.forEach(pick => pick.onchange = () => {{ reveal.disabled = false; }});
reveal.onclick = () => {{
  const picked = picks.find(pick => pick.checked).value;
  picks.forEach(pick => {{ pick.disabled = true; }});
  document.querySelector('#key').replaceChildren(...Object.entries(key).map(([letter, label]) => {{
    const item = document.createElement('li');
    item.textContent = `${{letter}}: ${{label}}${{letter === picked ? ' (your pick)' : ''}}`;
    return item;
  }}));
}};
</script>
</html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--voice", help="a saved voice (default: the one your demos use)")
    parser.add_argument("--text", help="the scene to speak, instead of the built-in one")
    parser.add_argument("--takes", type=int, default=2, help="per version (default: %(default)s)")
    parser.add_argument("--out", type=Path, default=Path("demos/voice-test"))
    args = parser.parse_args(argv)
    if args.takes < 1:
        parser.error("--takes must be at least 1")
    try:
        check_platform("voice_test")
        default = read_registry().get("defaults", {}).get("voice") or {}
        name = args.voice or default.get("profile") or DEFAULT_VOICE
        saved = resolve_voice_config({"profile": name}, "qwen3", Path.cwd())
        language = saved["language"]
        if language not in PASSAGES:
            raise ValueError(f"only {' and '.join(PASSAGES)} voices can be tested, not {language}")
        text = " ".join((args.text or PASSAGES[language].scene).split())
        talk = record_talk(args.out, language, PASSAGES[language].talk)

        import mlx.core as mx
        from mlx_audio.utils import load_audio

        order = dict(zip("ABCD", random.sample(VERSIONS, len(VERSIONS))))
        model = load_local_model(saved["model"])
        references = {"saved": saved, "talk": talk}
        redone = make_takes(
            model,
            order,
            text,
            references,
            language,
            args.takes,
            args.out,
            load_audio,
            mx.random.seed,
        )
        target = args.out / "index.html"
        target.write_text(page(order, redone, text, args.takes))
    except KeyboardInterrupt:
        return 1
    except Exception as exc:
        print(f"voice_test: {exc}", file=sys.stderr)
        return 1
    print(f"Listen and pick: {target.resolve()}")
    webbrowser.open(target.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
