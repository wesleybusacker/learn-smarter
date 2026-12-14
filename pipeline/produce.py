"""Run the whole build for one script: check -> voice -> align -> footage -> render -> check.

Usage: python -m pipeline.produce <slug> [--test-tone]
--test-tone swaps the voice for a quiet beep, to test the pipeline without a voice engine.
"""
from __future__ import annotations

import sys

from . import align, check, footage, render, tts


def produce(slug: str, test_tone: bool = False) -> int:
    print(f"== {slug}")
    print("1/5 checking script")
    if check.check(slug):
        print("Fix the script before producing.")
        return 1
    print("2/5 voice")
    tts.voice(slug, test_tone)
    print("3/5 word timings")
    if test_tone:
        print("  skipped for the test tone (estimated timings)")
    else:
        align.align(slug)
    print("4/5 footage")
    footage.fetch(slug)
    print("5/5 render")
    render.render(slug)
    return check.check(slug)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.produce <slug> [--test-tone]")
    sys.exit(produce(sys.argv[1], "--test-tone" in sys.argv))
