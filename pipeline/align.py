"""Measure when every word of the script is spoken, so captions and cuts follow the voice.

Usage: python -m pipeline.align <slug>

With faster-whisper installed (pip install faster-whisper) the narration is transcribed with word
timestamps on your computer and matched to the script word by word: captions land exactly. Without
it, timings are estimated from each segment's length, and captions may drift a little.

Writes audio/words.json and, for a recorded voice, each segment's start and duration in script.json.
"""
from __future__ import annotations

import json
import re
import sys
from difflib import SequenceMatcher

from .common import config, load_spec, media_duration, save_spec, video_dir


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def script_words(spec: dict) -> list[tuple[int, str]]:
    return [(i, w) for i, seg in enumerate(spec["segments"]) for w in seg["text"].split()]


def transcribe(path, model_name: str) -> list[tuple[str, float, float]] | None:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    print(f"  transcribing with faster-whisper ({model_name}); the first run downloads the model")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    # Decode with FFmpeg ourselves (16 kHz mono floats): avoids audio-library version clashes.
    import subprocess

    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    segments, _ = model.transcribe(audio, word_timestamps=True, language="en", vad_filter=False)
    out = []
    for s in segments:
        for w in s.words or []:
            out.append((w.word.strip(), float(w.start), float(w.end)))
    return out


def match(words: list[tuple[int, str]], heard: list[tuple[str, float, float]], total: float) -> list[dict]:
    """Give each script word a start/end, using the transcript where words match and interpolating the rest."""
    a = [norm(w) for _, w in words]
    b = [norm(w) for w, _, _ in heard]
    starts: list[float | None] = [None] * len(words)
    ends: list[float | None] = [None] * len(words)
    for blk in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            starts[blk.a + k] = heard[blk.b + k][1]
            ends[blk.a + k] = heard[blk.b + k][2]
    matched = sum(s is not None for s in starts)
    match.last_ratio = matched / max(len(words), 1)
    # Interpolate unmatched runs between known neighbours, weighted by word length.
    i = 0
    while i < len(words):
        if starts[i] is not None:
            i += 1
            continue
        j = i
        while j < len(words) and starts[j] is None:
            j += 1
        left = ends[i - 1] if i > 0 else 0.0
        right = starts[j] if j < len(words) else total
        weights = [max(1, len(w)) for _, w in words[i:j]]
        span = max(0.0, right - left)
        t = left
        for k, wt in zip(range(i, j), weights):
            starts[k] = t
            t += span * wt / sum(weights)
            ends[k] = t
        i = j
    print(f"  matched {matched}/{len(words)} words to the recording")
    return [{"seg": s, "w": w, "s": round(starts[k], 3), "e": round(max(ends[k], starts[k] + 0.05), 3)}
            for k, (s, w) in enumerate(words)]


def estimate(spec: dict, pause: float) -> list[dict]:
    """No transcript: spread each segment's words over its speaking time by word length."""
    out = []
    for i, seg in enumerate(spec["segments"]):
        ws = seg["text"].split()
        start, speech = float(seg["start"]), max(0.3, float(seg["duration"]) - pause)
        weights = [max(1, len(w)) + 2 for w in ws]
        t = start
        for w, wt in zip(ws, weights):
            d = speech * wt / sum(weights)
            out.append({"seg": i, "w": w, "s": round(t, 3), "e": round(t + d, 3)})
            t += d
    return out


def align(slug: str) -> None:
    cfg = config()
    spec = load_spec(slug)
    folder = video_dir(slug)
    narration = folder / "audio" / "narration.wav"
    if not narration.exists():
        raise SystemExit("No narration yet. Run the voice step first.")
    total = media_duration(narration)
    pause = float(cfg["voice"].get("pause_between_segments", 0.25))
    recorded = cfg["voice"].get("engine") in ("recorded", "gemini")  # one take: measure boundaries
    words = script_words(spec)
    if spec.get("word_timing") == "voice" and (folder / "audio" / "words.json").exists():
        print("  word timings already measured by the voice engine (ElevenLabs): nothing to do")
        return

    heard = None
    if cfg.get("alignment", {}).get("enabled", True):
        heard = transcribe(narration, cfg.get("alignment", {}).get("whisper_model", "base.en"))
        if heard is None:
            print("  faster-whisper not installed: estimating word timings (pip install faster-whisper for exact captions)")

    if heard:
        timed = match(words, heard, total)
        spec["word_timing"] = "measured"
        spec["voice_match"] = round(match.last_ratio, 3)
    elif recorded:
        # Spread the whole recording over the script: rough, but keeps the pipeline usable.
        weights = [max(1, len(w)) + 2 for _, w in words]
        t, timed = 0.0, []
        for (s, w), wt in zip(words, weights):
            d = total * wt / sum(weights)
            timed.append({"seg": s, "w": w, "s": round(t, 3), "e": round(t + d, 3)})
            t += d
        spec["word_timing"] = "estimated"
    else:
        timed = estimate(spec, pause)
        spec["word_timing"] = "estimated"

    if recorded:  # segment boundaries come from the recording
        firsts = {}
        for w in timed:
            firsts.setdefault(w["seg"], w["s"])
        starts = [0.0] + [firsts[i] for i in range(1, len(spec["segments"]))]
        for i, seg in enumerate(spec["segments"]):
            end = starts[i + 1] if i + 1 < len(starts) else total
            seg["start"] = round(starts[i], 3)
            seg["duration"] = round(max(0.3, end - starts[i]), 3)
        spec["narration_seconds"] = round(total, 2)

    (folder / "audio" / "words.json").write_text(json.dumps(timed, indent=1), encoding="utf-8")
    save_spec(slug, spec)
    print(f"Word timings ({spec['word_timing']}) -> {folder / 'audio' / 'words.json'}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.align <slug>")
    align(sys.argv[1])
