"""Turn a script's short visual notes into image prompts that come out right the first time.

The script stays short and readable; this module adds everything an image model needs:

- shot type   "close-up: [simonides] closes his eyes" -> camera framing and lens
- the cast    [simonides] -> the character's fixed description from the script's "cast", and his
              reference portrait is sent with the request so the face and clothes stay the same
- the world   the script's "world" (era, place, materials, what must NOT appear) on every image
- the style   the channel's fixed look from config ai_images.style

Script fields (see CLAUDE.md):
  "world": "Ancient Greece, about 500 BC: marble and limestone, oil lamps, wool robes, sandals"
  "cast": {"simonides": "a 60-year-old Greek poet, long grey beard, weathered face, cream wool robe"}
  "visual": ["wide: a banquet hall at night, [simonides] walks toward the open door", ...]
  a segment's own "world" changes the setting from there on (e.g. "Present day: a university lab")
"""
from __future__ import annotations

import hashlib
import json
import re

SHOTS = {
    "extreme-wide": "Extreme wide establishing shot, 18mm lens, the setting dominates and people are small",
    "wide": "Wide shot, 24mm lens, whole scene visible",
    "medium": "Medium shot, 35mm lens, people from the waist up",
    "close-up": "Close-up shot, 85mm lens, face fills the frame, shallow depth of field",
    "detail": "Extreme close-up detail shot, macro lens, one object fills the frame",
    "aerial": "High aerial view looking down on the scene",
    "low-angle": "Low-angle shot looking up, dramatic and monumental",
    "over-shoulder": "Over-the-shoulder shot, 50mm lens",
    "silhouette": "Silhouette against strong backlight, dramatic rim light",
}
TOKEN = re.compile(r"\[([a-z0-9_-]+)\]", re.I)


def split_shot(query: str) -> tuple[str, str]:
    """'close-up: a face' -> ('close-up', 'a face'). No known prefix -> ('', query)."""
    head, sep, rest = query.partition(":")
    key = head.strip().lower().replace(" ", "-")
    if sep and key in SHOTS:
        return key, rest.strip()
    return "", query.strip()


def cast_in(query: str, spec: dict) -> list[str]:
    cast = {k.lower(): v for k, v in (spec.get("cast") or {}).items()}
    seen = []
    for name in TOKEN.findall(query):
        if name.lower() in cast and name.lower() not in seen:
            seen.append(name.lower())
    return seen


def nice(name: str) -> str:
    return name.replace("_", " ").replace("-", " ").title()


def world_at(spec: dict, seg_index: int) -> str:
    """The setting in force at a segment: the script's "world", changed by any earlier segment's "world"
    (e.g. the story jumps from ancient Greece to a modern lab) until another segment changes it again."""
    world = spec.get("world", "")
    for seg in spec["segments"][:seg_index + 1]:
        if seg.get("world"):
            world = seg["world"]
    return world


NEG = re.compile(r"[,;]?\s*\b(no|without)\s+[^,.;]*", re.I)


def positive_only(text: str) -> str:
    """For models with no negative prompt (Z-Image): naming a thing, even after "no", tends to draw it
    (Dec 2026: "no other people, no candles" gave guests and candlesticks). Keep only what should appear."""
    text = re.sub(r";\s*(no|without)\b[^.]*", "", text, flags=re.I)  # "; no chairs, glasses or candles"
    text = NEG.sub("", text)
    text = re.sub(r"\balone\b", "the only person in the scene, completely alone", text)
    return re.sub(r"\s+([,.;])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()


def build(query: str, spec: dict, cfg: dict, with_refs: bool, seg_index: int = 0,
          positive: bool = False) -> tuple[str, list[str]]:
    """The full prompt for one shot, and the cast names whose reference portraits go with it.
    positive=True: for models that ignore negatives, drop every "no ..." and name only what is in the shot."""
    shot, text = split_shot(query)
    cast = {k.lower(): v for k, v in (spec.get("cast") or {}).items()}
    names = cast_in(text, spec)[:4]
    ref_no = {n: i + 1 for i, n in enumerate(names)} if with_refs else {}

    def sub(m: re.Match) -> str:
        n = m.group(1).lower()
        if n not in cast:
            return m.group(1)
        if n in ref_no:
            return f"{nice(n)} (the person in reference image {ref_no[n]}: {cast[n]})"
        return f"{nice(n)} ({cast[n]})"

    body = TOKEN.sub(sub, text)
    parts = []
    if shot:
        prefix = SHOTS[shot]
        if positive:  # "people are small" adds people to empty landscapes
            prefix = prefix.replace(" and people are small", "")
        parts.append(prefix + ".")
    parts.append((positive_only(body) if positive else body).rstrip(".") + ".")
    if ref_no:
        parts.append("Keep each referenced person's face, hair, age and clothing exactly as in their reference image, "
                     "but give them the new pose, action and expression described here; ignore the reference's "
                     "background and pose.")
    world = world_at(spec, seg_index)
    if world and positive:
        # Era and building materials only: listing people and props puts them in every shot.
        # Era and look, minus "no ..." clauses; the people item only when the shot has people in it
        # (listing it in empty shots adds people; dropping it in crowd shots gave a modern dinner party).
        era, _, look = positive_only(world).partition(":")
        # Judge "people in the shot" on the note without cast names/descriptions ("a modern university
        # student" in a description put a classroom of students behind him in every shot, Dec 2026).
        bare = TOKEN.sub("", text)
        has_people = "alone" not in body and re.search(r"\b(people|guests?|men|man|woman|women|crowd|figures?|servant|"
                                              r"students|teacher|orator|speaker|families|guards?|candidates|group|messengers?|boy|girl|friends?|slaves?)\b",
                                              bare, re.I)
        # Any item that brings people ("men in togas", "people in robes") only when the shot has people.
        items = [x.strip() for x in look.split(",") if x.strip() and (
            has_people or not re.search(r"\b(people|men|women|man|woman|students?|guests?|crowds?|families)\b", x, re.I))]
        world = ", ".join([era.strip()] + items)
        if names and not has_people and "alone" not in body:
            body_extra = (" The only person in the scene." if len(names) == 1
                          else f" Only these {len(names)} people in the scene, nobody else.".replace(" 2 ", " two "))
            parts[-1] = parts[-1].rstrip(".") + "." + body_extra
    if world:
        parts.append(f"Setting and period: {world}.")
    style = cfg.get("ai_images", {}).get("style", "")
    if style:
        parts.append(positive_only(style) if positive else style)
    return " ".join(parts), names


def portrait_prompt(name: str, spec: dict, cfg: dict) -> str:
    desc = (spec.get("cast") or {}).get(name) or {k.lower(): v for k, v in spec.get("cast", {}).items()}[name]
    first = next((i for i, seg in enumerate(spec["segments"]) if f"[{name}]" in json.dumps(seg.get("visual", "")).lower()), 0)
    world = world_at(spec, first)
    era = f" Clothing and look of this period: {world.split(':')[0]}." if world else ""
    # The reference must hold the person ONLY: any room, furniture or other people in it get copied into
    # every shot of that person (Dec 2026: banquet guests appeared in every Simonides shot).
    return (f"Character reference photo of {desc}.{era} Head and upper body, facing the camera, neutral "
            f"expression, alone in an empty seamless plain grey photo studio: no other people, no furniture, "
            f"no columns, no lamps, no room, no props. Soft even light, sharp detail on face and clothing, "
            f"photorealistic. No text.")


def video_seed(slug: str) -> int:
    """One seed per video keeps its images in the same family of looks."""
    return int(hashlib.sha256(slug.encode()).hexdigest()[:8], 16) % 2_000_000_000
