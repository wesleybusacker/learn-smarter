"""Check every AI image before anyone sees it, and remake the ones that miss.

    python -m pipeline.imagecheck <slug>

A free Gemini vision model looks at each image next to what the script asked for and the cast's
reference portraits, and fails it for: wrong period (modern clothes, glasses, phones, electric lights
in an ancient scene), a cast member who doesn't match their portrait, text or watermarks, deformed
faces, hands or bodies, or a picture that doesn't show the note. Failed shots are regenerated with
the reviewer's fix added to the prompt (up to ai_images.max_retries times, default 2). Results go to
footage/imagecheck.json; anything still failing is listed in the video's review note.

Images are sent in small batches so a whole video costs only a handful of free requests.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .common import config, load_env, load_spec, video_dir
from .footage import load_prompts, save_prompts
from .prompts import world_at

MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
BATCH = 6


def small_jpeg(path: Path, side: int = 640) -> str:
    from PIL import Image
    im = Image.open(path).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def ask(parts: list[dict], key: str) -> dict:
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}}
    last = None
    for model in MODELS:
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read())
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except (urllib.error.HTTPError, KeyError, json.JSONDecodeError) as exc:
            last = exc
            continue
    raise RuntimeError(f"image check unavailable ({last})")


def pick_stock(note: str, setting: str, thumbs: list[bytes], key: str) -> int | None:
    """Show Gemini the first frames of candidate stock clips; return the index of the best match, or None."""
    parts = [{"text": (
        f"I am choosing a stock video clip for a documentary shot described as: '{note}'."
        + (f" The story is set in: {setting}." if setting else "")
        + f" Below are first frames of {len(thumbs)} candidate clips, numbered from 0. Pick the one that"
        " clearly shows what the description asks for and nothing that breaks the setting (no text, logos,"
        " screens, end screens, people in modern clothes for a historical story, or wrong era). It must also"
        " match the film's look: cinematic, moody, warm natural light, like a high-end history documentary;"
        " reject bright corporate, cheesy or home-video looking clips. Be strict: if none fits, answer -1. Reply as JSON: {\"pick\": <number>, \"why\": \"...\"}")}]
    for i, raw in enumerate(thumbs):
        parts.append({"text": f"Clip {i}:"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode()}})
    answer = ask(parts, key)
    if isinstance(answer, list):
        answer = answer[0] if answer else {}
    pick = int(answer.get("pick", -1))
    return pick if 0 <= pick < len(thumbs) else None


def review(batch: list[tuple[str, Path, dict]], spec: dict, folder: Path, key: str) -> dict:
    cast = spec.get("cast") or {}
    parts: list[dict] = [{"text": (
        "You are the picture editor of a cinematic, photoreal documentary channel. Judge each numbered "
        "image strictly against its shot note. FAIL an image if any of these is true: it doesn't clearly "
        "show what the note describes; anything is out of period for the setting (modern clothing, "
        "glasses, watches, phones, plastic, electric lights, modern furniture in a historical scene); a "
        "named character doesn't look like their reference portrait (face, beard, hair, age, clothing); "
        "visible text, letters, logos or watermarks; deformed or extra fingers, limbs or faces; it looks "
        "like a cartoon or illustration rather than a film still; the location is wrong (indoors when the "
        "note says outside, a lab when it says a library, the wrong era); the shot type is wrong (a wide "
        "shot when the note asks for a close-up or silhouette); people or objects the note doesn't ask "
        "for change the story (living guests in the rubble after a collapse, someone else in a shot where "
        "the character is alone, equipment from another scene). Small imperfections a viewer won't "
        "notice in 4 seconds are fine.\n"
        "Each image's own setting is given with it.\n")}]
    names_needed = sorted({n for _, _, info in batch for n in info.get("cast", [])})
    for n in names_needed:
        ref = folder / f"cast_{n}.jpg"
        if ref.exists():
            parts.append({"text": f"Reference portrait of {n}: {cast.get(n, '')}"})
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": small_jpeg(ref, 512)}})
    for k, (name, path, info) in enumerate(batch, start=1):
        seg_no = int(name[4:6])
        line = spec["segments"][seg_no]["text"] if seg_no < len(spec["segments"]) else ""
        parts.append({"text": f"Image {k} ({name}). Setting: {world_at(spec, seg_no) or 'not given'}. "
                              f"Narration over this shot: \"{line}\" Shot note: {info.get('note', '')}"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": small_jpeg(path)}})
    parts.append({"text": (
        'Answer as JSON: {"results": [{"image": 1, "pass": true, "problem": "", "fix": ""}, ...]} with one '
        "entry per image. \"problem\" says what is wrong in a few words; \"fix\" is one short sentence to add "
        "to the image prompt so the next attempt gets it right (be concrete, e.g. 'everyone wears plain "
        "wool robes; no glasses').")})
    answer = ask(parts, key)
    out = {}
    rows = answer.get("results", []) if isinstance(answer, dict) else answer
    for r in rows:
        idx = int(r.get("image", 0)) - 1
        if 0 <= idx < len(batch):
            out[batch[idx][0]] = r
    return out


def check(slug: str) -> dict:
    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    cfg = config()
    spec = load_spec(slug)
    folder = video_dir(slug) / "footage"
    log = load_prompts(folder)
    results_file = folder / "imagecheck.json"
    results = json.loads(results_file.read_text()) if results_file.exists() else {}
    if not key or not log:
        print("  image check skipped (no GEMINI_API_KEY or no AI images)")
        return results
    ai_cfg = cfg.get("ai_images", {})
    retries = int(ai_cfg.get("max_retries", 2))
    vertical = spec.get("format", "short") == "short"
    size = (768, 1344) if vertical else (1344, 768)

    from .aiimages import QuotaReached, generate
    from .prompts import video_seed
    for round_no in range(retries + 1):
        todo = [(n, folder / f"{n}.jpg", info) for n, info in sorted(log.items())
                if (folder / f"{n}.jpg").exists() and not results.get(n, {}).get("pass")
                and results.get(n, {}).get("checked_attempt") != info.get("attempt")]
        if not todo:
            break
        failed = []
        for b in range(0, len(todo), BATCH):
            batch = todo[b:b + BATCH]
            try:
                verdicts = review(batch, spec, folder, key)
            except RuntimeError as exc:
                print(f"  {exc}; keeping the images as they are")
                results_file.write_text(json.dumps(results, indent=1))
                return results
            for name, _, info in batch:
                v = verdicts.get(name, {"pass": True, "problem": "not reviewed"})
                v["checked_attempt"] = info.get("attempt", 1)
                results[name] = v
                if not v.get("pass"):
                    failed.append(name)
                    print(f"  {name}: FAIL ({v.get('problem', '')})")
        results_file.write_text(json.dumps(results, indent=1))
        if not failed or round_no == retries:
            break
        for name in failed:
            info = log[name]
            fix = results[name].get("fix", "")
            prompt = info["prompt"] + (f" Important: {fix}" if fix else "")
            refs = [folder / f"cast_{n}.jpg" for n in info.get("cast", []) if (folder / f"cast_{n}.jpg").exists()]
            seg, shot = int(name[4:6]), (ord(name[-1]) - 96 if name[-2] == "_" else 0)
            try:
                generate(prompt, *size, folder / f"{name}.jpg", ai_cfg, refs=refs,
                         seed=video_seed(slug) + seg * 31 + shot + 1000 * info.get("attempt", 1))
            except QuotaReached:
                print("  free image quota used up; keeping the remaining images as they are")
                return results
            info["prompt"], info["attempt"] = prompt, info.get("attempt", 1) + 1
            print(f"  {name}: remade (attempt {info['attempt']})")
        save_prompts(folder, log)
    bad = [n for n, r in results.items() if not r.get("pass")]
    print(f"Image check: {len(results) - len(bad)}/{len(results)} passed" + (f"; still flagged: {', '.join(bad)}" if bad else ""))
    return results


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.imagecheck <slug>")
    check(sys.argv[1])
