"""Claims ledger: every factual line in a script, next to what its source says.

Usage: python -m pipeline.claims <slug>     # lists the lines that still need checking

Why: video 2 went live saying a group read a passage "just once". The source was listed and the
scores were right, but nobody had compared that one phrase with the study's method. So each factual
line now needs its own entry in content/videos/<slug>/claims.json:

  [{"seg": 25, "claim": "one group read it about 14 times, the other had one study session",
    "source": "https://...", "source_says": "14.2 readings vs 3.4 readings, one session",
    "checked": "2026-12-23"}]

"source_says" is what the page itself says, opened and read again AFTER the script was written.
A Short is covered by its long video's ledger where the words are the same.
A line the finder flags that states no fact (an instruction, an example) gets {"seg": 3, "no_claim": "why"}.
Add "open": "..." when the source only partly supports the wording; the owner sees it at /review.
"""
from __future__ import annotations

import json
import re
import sys

from .common import load_spec, video_dir

NUMBER = (r"\d|\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|"
          r"seventy|eighty|ninety|hundreds?|thousands?|millions?|half|twice|percent|century|centuries)\b")
STUDY = (r"\b(stud(y|ies) (found|show|used|in)|science|scientists?|research(ers)?|experiments?|psychologists?|review|"
         r"brains?|participants|group|remembered|recalled|published|university|proved|evidence|historians?|"
         r"better than|barely|helped|did best|scored)\b")
# Small words that quietly change a fact: this is how "just once" got through.
ABSOLUTE = r"\b(just|only|once|every|everyone|never|always|nobody|no one|first|most|best|worst|weakest|all of|none|exactly)\b"
FACT = re.compile("|".join((NUMBER, STUDY, ABSOLUTE)), re.I)
# Instructions to the viewer aren't facts, unless they also talk about research.
INSTRUCTION = re.compile(r"^(step \w+\.|let's|tonight,|here's how|so here are|pick |draw |then put|no camera)", re.I)


def factual(text: str) -> bool:
    if INSTRUCTION.search(text.strip()):
        return bool(re.search(STUDY, text, re.I))
    return bool(FACT.search(text))


FIELDS = ("claim", "source", "source_says", "checked")


def ledger(slug: str) -> list[dict]:
    path = video_dir(slug) / "claims.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def covered(slug: str) -> set[int]:
    return {c["seg"] for c in ledger(slug)
            if c.get("no_claim") or all(str(c.get(k, "")).strip() for k in FIELDS)}


def uncovered(slug: str, spec: dict) -> list[int]:
    done = covered(slug)
    same_as_parent = set()
    if spec.get("parent") and (video_dir(spec["parent"]) / "script.json").exists():
        parent = load_spec(spec["parent"])
        checked = covered(spec["parent"])
        safe = [seg["text"] for i, seg in enumerate(parent["segments"])
                if i in checked or not factual(seg["text"])]
        same_as_parent = {i for i, seg in enumerate(spec["segments"]) if any(seg["text"] in t for t in safe)}
    return [i for i, seg in enumerate(spec["segments"])
            if factual(seg.get("text", "")) and i not in done and i not in same_as_parent]


def claim_problems(slug: str, spec: dict) -> list[str]:
    missing = uncovered(slug, spec)
    out = []
    if missing:
        out.append(f"{len(missing)} factual lines not checked against their source (segments "
                   f"{', '.join(map(str, missing[:12]))}{'...' if len(missing) > 12 else ''}): "
                   f"run `python -m pipeline.claims {slug}`")
    for c in ledger(slug):
        if not c.get("no_claim") and not str(c.get("source", "")).startswith("http"):
            out.append(f"claims.json segment {c.get('seg')}: source is not a link")
    return out


def open_points(slug: str) -> list[str]:
    return [f"segment {c['seg']}: {c['open']}" for c in ledger(slug) if c.get("open")]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    spec_ = load_spec(sys.argv[1])
    todo = uncovered(sys.argv[1], spec_)
    for n in todo:
        print(f"{n:>3}  {spec_['segments'][n]['text']}")
    print(f"{len(todo)} lines to check" if todo else "Every factual line is checked")
    sys.exit(1 if todo else 0)
