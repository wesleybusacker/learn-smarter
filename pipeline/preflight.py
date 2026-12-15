"""Check every AI shot's visual note BEFORE any image is made, so the free daily images are not wasted.

A free Gemini text model reads each note with the script's world and cast and flags notes an image
model is likely to get wrong:
- wrong era: objects, clothes or places that don't fit the setting in force at that shot
- vague or abstract: feelings or ideas instead of things a camera can see ("the weight of memory")
- text in the picture: readable words, numbers, labels or signs (image models garble them; use a graphic)
- unknown people: a recurring person described in words instead of a [cast] name
- too much: several actions or many people doing different things in one still
- boring: a static, flat or generic shot where a stronger, more cinematic version exists

Only shots still to be made are checked (existing images are kept). Writes footage/preflight.json.

    python -m pipeline.preflight <slug>         # report; exit code 1 if any shot has a serious issue
"""
from __future__ import annotations

import json
import os
import sys

from .common import config, load_env, load_spec, video_dir, visuals
from .footage import MEDIA_EXT, load_prompts, shot_name
from .imagecheck import ask
from .prompts import world_at

BATCH = 20


def pending_shots(slug: str) -> list[dict]:
    spec = load_spec(slug)
    folder = video_dir(slug) / "footage"
    log = load_prompts(folder) if folder.exists() else {}
    out = []
    for i, seg in enumerate(spec["segments"]):
        for j, query in enumerate(visuals(seg)[:26]):
            if not isinstance(query, str) or query.lower().startswith(("stock:", "commons:")):
                continue
            name = shot_name(i, j)
            same = log.get(name, {}).get("note") == query
            if same and any((folder / f"{name}{ext}").exists() for ext in MEDIA_EXT):
                continue
            out.append({"shot": name, "note": query, "world": world_at(spec, i), "narration": seg.get("text", "")})
    return out


PROMPT = """You review shot notes for an AI image model before any image is made. The images form a
cinematic history documentary (warm natural light, moody, realistic). Each note becomes ONE still image.
Recurring people are written as [name] and their look is fixed by this cast list:
{cast}

For each shot below, find problems an image model would get wrong. Problem types:
- "era": something that does not belong in the shot's setting (check clothing, furniture, lighting, objects)
- "vague": abstract or emotional wording a camera cannot show; say what concrete thing to show instead
- "text": asks for readable words, numbers, labels, signs or diagrams inside the image
- "person": a person who clearly recurs (named or "the student") written without a [cast] name, or a [name] not in the cast
- "busy": more than one main action, or several people doing different specific things
- "dull": a flat, generic or static shot when a more striking, cinematic framing would tell the moment better
- "faces": a close or medium shot of several people's faces, or a crowd that is not a small, distant part of a wide shot, or a face shot where an object, place, hand, back or silhouette would tell the moment as well (AI faces and crowds look fake)
Severity: "serious" if the image would likely be wrong or off-topic; "minor" if it would be fine but weaker.
Only report real problems; most good notes have none. For each problem give a rewritten note that keeps the
same shot-type prefix (e.g. "close-up:") and [names], fixes the problem, and stays under 30 words.

Shots (JSON):
{shots}

Answer JSON: {{"issues": [{{"shot": "seg_03_b", "type": "era", "severity": "serious",
"why": "one short sentence", "rewrite": "close-up: ..."}}]}}"""


def review(slug: str) -> list[dict]:
    load_env()
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("  no GEMINI_API_KEY: prompt check skipped")
        return []
    spec = load_spec(slug)
    shots = pending_shots(slug)
    if not shots:
        print("  no new AI shots to check")
        return []
    cast = "\n".join(f"- [{k}]: {v}" for k, v in (spec.get("cast") or {}).items()) or "(no cast)"
    issues = []
    for k in range(0, len(shots), BATCH):
        batch = shots[k:k + BATCH]
        try:
            ans = ask([{"text": PROMPT.format(cast=cast, shots=json.dumps(batch, indent=1))}], key)
            found = ans.get("issues", []) if isinstance(ans, dict) else ans
            issues += [x for x in found if isinstance(x, dict) and x.get("shot")]
        except RuntimeError as exc:
            print(f"  prompt check unavailable ({exc}); continuing without it")
            return []
    folder = video_dir(slug) / "footage"
    folder.mkdir(parents=True, exist_ok=True)
    notes = {s["shot"]: s["note"] for s in shots}
    for x in issues:
        x["note"] = notes.get(x["shot"], "")
    (folder / "preflight.json").write_text(json.dumps({"checked": len(shots), "issues": issues}, indent=1))
    serious = [x for x in issues if x.get("severity") == "serious"]
    print(f"  checked {len(shots)} AI shots: {len(serious)} serious, {len(issues) - len(serious)} minor")
    for x in issues:
        print(f"  {x['shot']} [{x.get('severity')}/{x.get('type')}] {x.get('why', '')}\n"
              f"      now: {x['note']}\n      try: {x.get('rewrite', '')}")
    return issues


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    issues = review(sys.argv[1])
    sys.exit(1 if any(x.get("severity") == "serious" for x in issues) else 0)


if __name__ == "__main__":
    main()
