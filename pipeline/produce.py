"""Run the whole build for one script: check -> voice (retake if unclear) -> align -> footage -> image check (remake misses)
-> render -> check -> REVIEW.md.

Usage: python -m pipeline.produce <slug> [--test-tone] [--force]
--test-tone swaps the voice for a quiet beep, to test the pipeline without a voice engine.
--force goes on even if the prompt check (pipeline.preflight) finds serious problems in shot notes.
"""
from __future__ import annotations

import sys

import shutil

from . import align, check, footage, render, tts
from .common import config, load_spec, video_dir


def voice_ok(slug: str) -> bool:
    """A take where the transcriber misses more than 8% of the script's words is mumbled or skipped."""
    ratio = load_spec(slug).get("voice_match")
    return ratio is None or ratio >= 0.92


def review_note(slug: str) -> None:
    """footage/../REVIEW.md: what passed, and anything the owner should look at before approving."""
    import json
    folder = video_dir(slug)
    spec = load_spec(slug)
    checks_file = folder / "footage" / "imagecheck.json"
    checks = json.loads(checks_file.read_text()) if checks_file.exists() else {}
    flagged = {n: r for n, r in checks.items() if not r.get("pass")}
    lines = [f"# Review note: {spec.get('title', slug)}", ""]
    ratio = spec.get("voice_match")
    lines.append(f"- Voice: {round(ratio * 100) if ratio else '?'}% of words heard clearly" +
                 ("" if voice_ok(slug) else "  <- listen to this one"))
    lines.append(f"- Images: {len(checks) - len(flagged)}/{len(checks)} passed the automatic check")
    for n, r in sorted(flagged.items()):
        lines.append(f"  - {n}: {r.get('problem', '')}")
    lines.append(f"- Length: {sum(float(s.get('duration', 0)) for s in spec['segments']):.0f}s")
    (folder / "REVIEW.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def produce(slug: str, test_tone: bool = False, force: bool = False) -> int:
    print(f"== {slug}")
    print("1/5 checking script")
    if check.check(slug):
        print("Fix the script before producing.")
        return 1
    if (load_spec(slug).get("footage_source") == "ai") and not force:
        from . import preflight
        print("   checking every new AI shot note before spending the free image quota")
        if any(x.get("severity") == "serious" for x in preflight.review(slug)):
            print("Fix the shot notes above (footage/preflight.json), or rerun with --force.")
            return 1
    print("2/5 voice")
    tts.voice(slug, test_tone)
    print("3/5 word timings")
    if test_tone:
        print("  skipped for the test tone (estimated timings)")
    else:
        align.align(slug)
        if not voice_ok(slug) and config()["voice"].get("engine") == "gemini":
            print("  the take sounds unclear in places: recording one new take")
            shutil.rmtree(video_dir(slug) / "audio" / "gemini_cache", ignore_errors=True)
            tts.voice(slug)
            align.align(slug)
    print("4/5 footage")
    footage.fetch(slug)
    from . import imagecheck
    print("   checking the AI images")
    imagecheck.check(slug)
    import os
    if config().get("animation", {}).get("enabled") and (os.environ.get("KAGGLE_KEY") or os.environ.get("KAGGLE_API_TOKEN")):
        from . import animate
        print("   animating the stills on Kaggle's free GPUs")
        try:
            animate.animate(slug)
        except (SystemExit, RuntimeError) as exc:
            print(f"  animation skipped ({exc}); stills keep their 3D camera move")
    if load_spec(slug).get("thumbnail"):
        from . import thumbnail
        print("   thumbnails (3 text options for the owner)")
        try:
            thumbnail.make(slug)
        except Exception as exc:  # never block the video on its thumbnail
            print(f"  thumbnail skipped ({exc})")
    print("5/5 render")
    render.render(slug)
    result = check.check(slug)
    review_note(slug)
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.produce <slug> [--test-tone]")
    sys.exit(produce(sys.argv[1], "--test-tone" in sys.argv, "--force" in sys.argv))
