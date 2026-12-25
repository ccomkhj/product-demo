# /// script
# requires-python = ">=3.11"
# dependencies = ["mlx-whisper==0.4.3"]
# ///
"""Write down what a camera clip says, word by word with times, on this Mac; called by camera.py.

    uv run --script scripts/whisper_stt.py --audio CLIP --out WORDS.json

A separate script so that the callers stay stdlib only. The model (1.6 GB, MIT) is downloaded
once into the Hugging Face cache; the recording never leaves the computer. It gets no prompt: with the
demo's narration as one, it wrote a narrated sentence for a clip that only said "ah".
"""

import argparse
import json
import sys
from pathlib import Path

from voice_config import WHISPER_MODEL, WHISPER_REVISION, check_platform, pinned_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="JSON list of [word, start, end]")
    args = parser.parse_args()
    try:
        check_platform("whisper")
        import mlx_whisper

        result = mlx_whisper.transcribe(
            str(args.audio),
            path_or_hf_repo=pinned_snapshot(WHISPER_MODEL, WHISPER_REVISION),
            word_timestamps=True,
            condition_on_previous_text=False,
        )
    except Exception as exc:
        print(f"whisper: {exc}", file=sys.stderr)
        return 1
    words = [
        [word["word"], round(float(word["start"]), 3), round(float(word["end"]), 3)]
        for segment in result["segments"]
        for word in segment["words"]
    ]
    args.out.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
