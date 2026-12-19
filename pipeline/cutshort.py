"""Cut a Short from a finished long video, reusing its recorded narration and its approved pictures.

    python -m pipeline.cutshort <short-slug>

The Short's script.json (format "short", "parent": the long slug) lists which parent segments to use:
    "cut": [{"seg": 26, "from_word": 2}, {"seg": 27}, ...]
from_word skips the first words of a segment ("Then in 2017..." -> "In 2017..."); to_word stops early.
This writes the Short's segments (text, visuals, on-screen labels), audio/narration.wav (sliced from the
parent's narration, so it costs no voice credits) and copies the parent's pictures and clips under the
Short's own shot names. Then run align and render as usual.
"""
from __future__ import annotations

import json
import shutil
import sys

import wave

import numpy as np

from .common import load_spec, save_spec, video_dir
from .tts import read_wav, write_wav

GAP = 0.3  # seconds of silence between two cut pieces


def silences(audio: np.ndarray, rate: int, t0: float, t1: float, win: float = 0.02,
             level: float = 0.008, min_len: float = 0.08) -> list[tuple[float, float]]:
    """Quiet stretches (start, end in seconds) between t0 and t1, at least min_len long."""
    out, run = [], None
    n = int(win * rate)
    t = max(0.0, t0)
    while t < min(t1, len(audio) / rate):
        x = audio[int(t * rate):int(t * rate) + n]
        if len(x) and float(np.sqrt(np.mean(x ** 2))) < level:
            run = run or t
        else:
            if run is not None and t - run >= min_len:
                out.append((run, t))
            run = None
        t += win
    if run is not None and t - run >= min_len:
        out.append((run, t))
    return out


def cut(slug: str) -> None:
    spec = load_spec(slug)
    parent_slug = spec["parent"]
    parent = load_spec(parent_slug)
    pdir, sdir = video_dir(parent_slug), video_dir(slug)
    words = json.loads((pdir / "audio" / "words.json").read_text())
    audio = read_wav(pdir / "audio" / "narration.wav")
    with wave.open(str(pdir / "audio" / "narration.wav"), "rb") as wf:
        rate = wf.getframerate()
    pieces, segments = [], []
    (sdir / "footage" / "stills").mkdir(parents=True, exist_ok=True)
    (sdir / "audio").mkdir(exist_ok=True)
    for k, c in enumerate(spec["cut"]):
        i = c["seg"]
        seg_words = [w for w in words if w["seg"] == i]
        lo = c.get("from_word", 0)
        hi = c.get("to_word", len(seg_words))
        chosen = seg_words[lo:hi]
        if not chosen:
            raise SystemExit(f"segment {i} has no words in that range")
        # Cut in the pauses around the piece, not on the measured word edges: speech-to-text ends words
        # early, and a tight cut clipped the last word of sentences (owner, Dec 2026).
        # Word edges can also be glued together ("groups." ending where "One" starts), so the cut goes into
        # the real silence found in the audio itself.
        k0, k1 = words.index(chosen[0]), words.index(chosen[-1])
        prev_start = words[k0 - 1]["s"] if k0 > 0 else 0.0
        next_end = words[k1 + 1]["e"] if k1 + 1 < len(words) else len(audio) / rate
        # The longest pause near each edge is the sentence break (a short gap can sit inside "Step two").
        quiet = silences(audio, rate, chosen[-1]["e"] - 0.3, next_end)
        q = max(quiet, key=lambda r: r[1] - r[0]) if quiet else None
        b = q[0] + min(0.25, (q[1] - q[0]) / 2) if q else chosen[-1]["e"] + 0.15
        quiet = silences(audio, rate, prev_start, chosen[0]["s"] + 0.3)
        q = max(quiet, key=lambda r: r[1] - r[0]) if quiet else None
        a = q[1] - min(0.15, (q[1] - q[0]) / 2) if q else max(0.0, chosen[0]["s"] - 0.05)
        pieces.append(audio[int(a * rate):int(b * rate)])
        src = parent["segments"][i]
        text = " ".join(src["text"].split()[lo:hi]) if (lo or hi < len(seg_words)) else src["text"]
        if lo:
            text = text[0].upper() + text[1:]
        seg = {"text": c.get("text", text), "visual": src.get("visual", [])}
        if c.get("on_screen") or src.get("on_screen"):
            seg["on_screen"] = c.get("on_screen", src.get("on_screen"))
        segments.append(seg)
        for f in (pdir / "footage").glob(f"seg_{i:02d}*"):
            if f.suffix.lower() in (".jpg", ".png", ".mp4"):
                shutil.copy(f, sdir / "footage" / f.name.replace(f"seg_{i:02d}", f"seg_{k:02d}", 1))
        for f in (pdir / "footage" / "stills").glob(f"seg_{i:02d}*.jpg"):
            shutil.copy(f, sdir / "footage" / "stills" / f.name.replace(f"seg_{i:02d}", f"seg_{k:02d}", 1))
    gap = np.zeros(int(GAP * rate), dtype=pieces[0].dtype)
    out = pieces[0]
    for p in pieces[1:]:
        out = np.concatenate([out, gap, p])
    write_wav(sdir / "audio" / "narration.wav", out, rate)
    spec["segments"] = segments
    save_spec(slug, spec)
    print(f"Cut {len(segments)} segments, {len(out) / rate:.1f}s, from {parent_slug} -> {sdir}")


if __name__ == "__main__":
    cut(sys.argv[1])
