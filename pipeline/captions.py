"""Exact captions (SRT) from the script and the measured timing of each segment.

Usage: python -m pipeline.captions <slug>          # writes captions/<slug>.srt and prints the path
       python -m pipeline.captions <slug> --out X  # writes to X

YouTube's automatic captions got words wrong on launch day, so every video gets these before it goes
public. Upload steps are in docs/go-live.md. Uses audio/words.json when it exists; otherwise the
segment timings in script.json, sharing each segment's time by sentence length.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .common import ROOT, load_spec, video_dir

MAX_CHARS = 76       # two lines of 38
LINE = 40


def cues_for(text: str) -> list[str]:
    """Sentences, with long ones split at a comma or a space."""
    out = []
    # A sentence ends at . ? or ! before a space, but not after "St." or "Dr."
    for sentence in re.split(r"(?<!\bSt\.)(?<!\bDr\.)(?<!\bMr\.)(?<=[.?!])\s+", text.strip()):
        rest = sentence.strip()
        while len(rest) > MAX_CHARS:
            window = rest[:MAX_CHARS]
            cut = window.rfind(", ") + 1
            if cut < 25:
                half = min(MAX_CHARS, len(rest) // 2 + 8)   # near the middle, so no word is left alone
                cut = rest[:half].rfind(" ")
            out.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if rest:
            out.append(rest)
    return out


def stamp(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def two_lines(text: str) -> str:
    if len(text) <= LINE:
        return text
    spaces = [m.start() for m in re.finditer(" ", text)]
    mid = min(spaces, key=lambda i: abs(i - len(text) / 2))
    return text[:mid] + "\n" + text[mid + 1:]


def build(slug: str) -> str:
    spec = load_spec(slug)
    words_path = video_dir(slug) / "audio" / "words.json"
    words = json.loads(words_path.read_text(encoding="utf-8")) if words_path.exists() else []
    blocks = []
    for i, seg in enumerate(spec["segments"]):
        if "start" not in seg:
            raise SystemExit(f"segment {i} has no timing: voice the video first")
        cues = cues_for(seg["text"])
        start, end = float(seg["start"]), float(seg["start"]) + float(seg["duration"])
        mine = [w for w in words if w["seg"] == i]
        if len(mine) == len(seg["text"].split()):
            k = 0
            for cue in cues:
                n = len(cue.split())
                blocks.append([mine[k]["s"], mine[k + n - 1]["e"], cue])
                k += n
        else:
            speech = max(0.3, end - start - 0.3)   # a short pause closes each segment
            total, t = sum(len(c) + 6 for c in cues), start
            for cue in cues:
                d = speech * (len(cue) + 6) / total
                blocks.append([t, t + d, cue])
                t += d
    for a, b in zip(blocks, blocks[1:]):
        a[1] = min(max(a[1], a[0] + 0.8), b[0])   # one-word lines stay long enough to read
    return "\n".join(f"{n}\n{stamp(a)} --> {stamp(b)}\n{two_lines(c)}\n" for n, (a, b, c) in enumerate(blocks, 1))


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    out = Path(args[args.index("--out") + 1]) if "--out" in args else ROOT / "captions" / f"{args[0]}.srt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(args[0]), encoding="utf-8")
    print(out)
