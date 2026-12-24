"""Pre-publish checks: policy, quality and the channel's rules.

Usage: python -m pipeline.check <slug>
Exit code 1 if a blocking problem (FAIL) is found. Warnings (WARN) are printed but don't block.
"""
from __future__ import annotations

import re
import sys

from .claims import claim_problems, open_points
from .common import all_specs, config, fmt_settings, golive_notes, load_spec, products, visuals

REQUIRED = ["title", "description", "segments", "format", "series"]

# Advice or claims the channel never makes (rule 3 and 4 in CLAUDE.md).
BLOCKED_PATTERNS = {
    r"\b(adderall|ritalin|modafinil|nootropics?|study drugs?)\b": "drugs or nootropics are off-limits",
    r"\b(supplements?|dosage|milligrams?|mg)\b": "supplements and doses are off-limits",
    r"\byou (have|might have|probably have) (adhd|dyslexia|anxiety|depression)\b": "never diagnose viewers",
    r"\b(cures?|cured|treatment for|treats? (adhd|anxiety|depression|insomnia|dyslexia))\b": "no treatment claims",
    r"\bguaranteed?\b": "no guarantees",
    r"\b(double|triple) your (grades?|marks|memory|iq)\b": "no result promises",
    r"\byou should (buy|invest|sell)\b": "no financial advice",
    r"\b(cheat|cheating|plagiari[sz]e)\b": "no help with cheating",
}
SENSITIVE_WORDS = r"\b(adhd|dyslexia|anxiety|depression|autism|insomnia)\b"


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z']{4,}", text.lower()))


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def full_text(spec: dict) -> str:
    return " ".join(s.get("text", "") for s in spec.get("segments", []))


def check(slug: str) -> int:
    cfg = config()
    spec = load_spec(slug)
    catalogue = products()
    errors, warnings = [], []
    fmt = spec.get("format", "short")

    for key in REQUIRED:
        if not spec.get(key):
            errors.append(f"missing '{key}'")
    if fmt not in ("short", "long"):
        errors.append("format must be 'short' or 'long'")

    title = spec.get("title", "")
    if len(title) > 100:
        errors.append(f"title is {len(title)} characters (max 100)")
    elif len(title) > 60:
        warnings.append(f"title is {len(title)} characters; under 60 shows in full on most screens")
    if title.isupper() and len(title) > 12:
        warnings.append("title is all caps")

    if not spec.get("sources"):
        errors.append("no sources: every claim needs a credible source URL")
    elif any(not str(s.get("url", "")).startswith("http") for s in spec["sources"]):
        errors.append("a source has no URL")

    # The offer: long videos must point to one; Shorts point to their parent video instead.
    offer = spec.get("offer")
    if fmt == "long":
        if not offer:
            errors.append("long video has no 'offer' (an id from config/products.yaml)")
        elif offer not in catalogue:
            errors.append(f"offer '{offer}' is not in config/products.yaml")
        elif not catalogue[offer].get("url"):
            warnings.append(f"offer '{offer}' has no URL yet: fill it in config/products.yaml before publishing")
    if fmt == "short" and not spec.get("parent"):
        warnings.append("short has no 'parent' long video: Shorts work best as trailers for a long video")
    if offer and fmt == "long":
        mentioned = re.search(r"\b(free|download|link|description|template|planner|guide|checklist)\b",
                              full_text(spec), re.I)
        if not mentioned:
            warnings.append("the script never mentions the offer: say once, naturally, what it is and where the link is")

    text = full_text(spec)
    n_words = len(text.split())
    settings = fmt_settings(spec, cfg)
    wps = settings.get("words_per_second", 2.5)
    secs = spec.get("final_seconds") or spec.get("narration_seconds") or n_words / wps
    if fmt == "short":
        lo, hi = settings["target_seconds"]
        if secs > settings.get("max_seconds", 180):
            errors.append(f"short runs {secs:.0f}s; YouTube's Shorts limit is {settings.get('max_seconds', 180)}s")
        elif secs > hi:
            warnings.append(f"short runs {secs:.0f}s; {lo}-{hi}s usually keeps more viewers")
        elif secs < lo - 10:
            warnings.append(f"short runs only {secs:.0f}s (target {lo}-{hi}s)")
    else:
        lo, hi = settings["target_minutes"]
        if secs < lo * 60 * 0.75:
            warnings.append(f"long video runs {secs / 60:.1f} min; target {lo}-{hi} min")
        chapters = [s for s in spec.get("segments", []) if s.get("chapter")]
        if 0 < len(chapters) < 3:
            warnings.append("YouTube needs at least 3 chapters for them to show; add more or remove them")
        elif not chapters:
            warnings.append("no chapters: mark 3+ segments with \"chapter\": \"Title\" for long videos")

    first = spec["segments"][0]["text"] if spec.get("segments") else ""
    if len(first.split()) > 16:
        warnings.append("hook (first segment) is over 16 words; the first seconds decide who stays")

    for pat, why in BLOCKED_PATTERNS.items():
        m = re.search(pat, text, re.I)
        if m:
            errors.append(f"'{m.group(0)}': {why} (see CLAUDE.md rule 3)")
    if re.search(SENSITIVE_WORDS, text, re.I):
        warnings.append("mentions a health condition: keep it educational, never diagnose or advise")

    if spec.get("ai_realistic") is None:
        warnings.append("set 'ai_realistic' true/false so the upload discloses realistic AI visuals correctly")

    # Every factual line is matched to what its source says. Videos already on YouTube are left alone.
    if spec.get("segments"):
        problems = claim_problems(slug, spec)
        (warnings if spec.get("youtube_id") else errors).extend(problems)
        warnings.extend(f"claim not fully confirmed, {p}" for p in open_points(slug))

    # The first 15 seconds need a new shot every 2-3 seconds (video 1 held one for about 7).
    for seg in spec.get("segments", []):
        if seg.get("start") is None or seg["start"] >= 15:
            continue
        held = seg.get("duration", 0) / max(1, len(visuals(seg)))
        if held > 4:
            warnings.append(f"opening: a shot at {seg['start']:.0f}s holds about {held:.0f}s; add a visual to that segment")

    # What we need on launch day has to exist before launch day.
    if spec.get("status") in ("rendered", "approved") and not golive_notes(slug).get("pinned_comment"):
        errors.append("no 'pinned_comment' in golive.json: write it now so it can go up the minute the video is public")
    if spec.get("status") != "published" and "learned_from" not in spec and not spec.get("youtube_id"):
        errors.append("no 'learned_from': name the lesson or experiment from data/stats/next-brief.md this video applies, or 'no data yet'")

    # Repetition guard: compare with the 30 most recent other videos of the same format.
    mine = words(text)
    others = [s for s in all_specs() if s.get("slug") != slug and s.get("slug") != spec.get("parent")]
    for other in others[-30:]:
        if other.get("format", "short") != fmt:
            continue
        sim = jaccard(mine, words(full_text(other)))
        if sim > 0.45:
            errors.append(f"script is {sim:.0%} similar to '{other.get('slug')}': too repetitive")
        elif sim > 0.30:
            warnings.append(f"script overlaps {sim:.0%} with '{other.get('slug')}'")
        if other.get("title", "").strip().lower() == title.strip().lower():
            errors.append(f"same title as '{other.get('slug')}'")
    hooks = [o["segments"][0]["text"].split()[:4] for o in others[-5:] if o.get("segments")]
    if spec.get("segments") and len(hooks) >= 3 and all(h == first.split()[:4] for h in hooks):
        warnings.append("same opening words as the last videos: vary the hook")

    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"FAIL  {e}")
    if not errors:
        print(f"PASS  {slug} ({n_words} words, about {secs:.0f}s)")
    return 1 if errors else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.check <slug>")
    sys.exit(check(sys.argv[1]))
