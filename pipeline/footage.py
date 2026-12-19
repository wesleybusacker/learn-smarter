"""Fetch free stock footage from Pixabay: one clip per `visual` search of each segment.

Usage: python -m pipeline.footage <slug>
Needs PIXABAY_API_KEY in .env (free: log in at pixabay.com, then open https://pixabay.com/api/docs/).

Your own files always win: drop mp4/mov/png/jpg files into content/videos/<slug>/footage/ named
seg_03.mp4 (first shot of segment 3), seg_03_b.png (second shot), and so on. Screen recordings and
simple diagrams usually beat stock footage for this channel. Existing files are never overwritten.

Picking rules: for Shorts, vertical clips first, then 4K landscape clips (sharp enough to crop),
then anything else (rendered with a blurred background instead of a blurry crop). Clips already
used in earlier videos are avoided, so the channel doesn't keep showing the same shots.
"""
from __future__ import annotations

import json
import os
import string
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .common import DATA_DIR, config, load_env, load_spec, save_spec, video_dir, visuals

API = "https://pixabay.com/api/videos/"
MEDIA_EXT = (".mp4", ".mov", ".webm", ".m4v", ".png", ".jpg", ".jpeg")
USED_FILE = DATA_DIR / "used_footage.json"
HEADERS = {"User-Agent": "learn-smarter-pipeline/1.0"}  # Pixabay refuses Python's default user agent


def get(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
        return r.read()


def shot_name(i: int, j: int) -> str:
    return f"seg_{i:02d}" if j == 0 else f"seg_{i:02d}_{string.ascii_lowercase[j]}"


def shot_files(folder, i: int) -> list:
    """All footage files for segment i, in shot order (seg_03.*, seg_03_b.*, seg_03_c.* ...)."""
    if not folder.exists():
        return []
    files = [p for p in folder.glob(f"seg_{i:02d}*") if p.suffix.lower() in MEDIA_EXT]
    good = []
    for p in files:
        rest = p.stem[len(f"seg_{i:02d}"):]
        if rest == "" or (len(rest) == 2 and rest[0] == "_" and rest[1] in string.ascii_lowercase):
            good.append(p)
    return sorted(good, key=lambda p: (p.stem != f"seg_{i:02d}", p.stem))


COMMONS = "https://commons.wikimedia.org/w/api.php"
FREE_LICENCES = ("public domain", "pd", "cc0", "cc by", "cc-by")  # no NC (non-commercial) or ND (no edits)


def commons_fetch(query: str, out_stem: Path, vertical: bool) -> str | None:
    """Best free-licensed match on Wikimedia Commons: a video if the query asks for one ("... video"),
    else a large photo or painting in the right orientation. Returns the credit line, or None."""
    want_video = query.lower().endswith(" video")
    q = (query[:-6] if want_video else query) + (" filetype:video" if want_video else " filetype:bitmap")
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
              "gsrsearch": q, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
              "iiextmetadatafilter": "LicenseShortName|Artist|ObjectName"}
    data = json.loads(commons_get(COMMONS + "?" + urllib.parse.urlencode(params)))
    best, best_score = None, -1.0
    for page in data.get("query", {}).get("pages", {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        low = lic.lower()
        if not any(low.startswith(f) for f in FREE_LICENCES) or "nc" in low.split("-") or "-nd" in low or " nd" in low:
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        mime = ii.get("mime", "")
        if want_video != mime.startswith("video/") or not (mime.startswith("video/") or mime in ("image/jpeg", "image/png")):
            continue
        if max(w, h) < 1400 or (h > w) != vertical:
            continue
        score = min(w * h, 12_000_000) - page.get("index", 0) * 400_000  # big, and high in the search ranking
        if score > best_score:
            best, best_score = (page, ii, lic, meta), score
    if not best:
        return None
    page, ii, lic, meta = best
    w, h = ii.get("width", 0), ii.get("height", 0)
    if ii["mime"].startswith("video/"):
        raw = commons_get(ii["url"], timeout=300)
        (out_stem.with_suffix(".webm" if "webm" in ii["mime"] else ".mp4")).write_bytes(raw)
    else:
        import io
        from PIL import Image
        # Wikimedia asks tools to fetch standard thumbnail sizes, not originals.
        name = ii["url"].rsplit("/", 1)[1]
        thumb = ii["url"].replace("/commons/", "/commons/thumb/", 1) + f"/1920px-{name}" if max(w, h) > 1920 else ii["url"]
        raw = commons_get(thumb, timeout=300)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((2688, 2688))
        im.save(out_stem.with_suffix(".jpg"), quality=92)
    artist = re_strip(meta.get("Artist", {}).get("value", "unknown"))
    return f"{page['title'].removeprefix('File:')} by {artist} ({lic}), Wikimedia Commons"


def commons_get(url: str, timeout: int = 60) -> bytes:
    """Wikimedia limits busy clients: identify politely, go slowly, and back off when told to."""
    import time
    req = urllib.request.Request(url, headers={"User-Agent": "VideoPipeline/1.0 (educational video tool; low volume)"})
    for wait in (0, 5, 20):
        time.sleep(wait or 1)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429:
                raise
    raise RuntimeError("Wikimedia is rate-limiting this connection; try again later")


def re_strip(html: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", html).strip()[:80] or "unknown"


def load_prompts(folder: Path) -> dict:
    f = folder / "prompts.json"
    return json.loads(f.read_text()) if f.exists() else {}


def save_prompts(folder: Path, data: dict) -> None:
    (folder / "prompts.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))


def make_cast(spec: dict, cfg: dict, folder: Path, ai_cfg: dict) -> tuple[dict, bool]:
    """One reference portrait per character (footage/cast_<name>.jpg), made once and reused for every shot."""
    from .aiimages import QuotaReached, generate
    from .prompts import portrait_prompt, video_seed
    refs = {}
    for k, name in enumerate(n.lower() for n in spec["cast"]):
        out = folder / f"cast_{name}.jpg"
        if not out.exists():
            try:
                generate(portrait_prompt(name, spec, cfg), 768, 1024, out, ai_cfg, seed=video_seed(name) + k)
                print(f"  cast: reference portrait for {name}")
            except QuotaReached as exc:
                print(f"  today's free image quota is used up; run this step again tomorrow ({exc})")
                return refs, True
            except Exception as exc:
                print(f"  cast: portrait for {name} failed ({exc})")
                continue
        refs[name] = out
    return refs, False


def load_used() -> set[int]:
    try:
        return set(json.loads(USED_FILE.read_text()))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_used(used: set[int]) -> None:
    USED_FILE.parent.mkdir(parents=True, exist_ok=True)
    USED_FILE.write_text(json.dumps(sorted(used)))


def best_rendition(hit: dict) -> dict:
    options = [v for v in hit.get("videos", {}).values() if v.get("url") and v.get("width")]
    options = [v for v in options if v["width"] <= 3840 and v["height"] <= 3840] or options
    return max(options, key=lambda v: v["width"] * v["height"]) if options else {}


def search(query: str, key: str, vertical: bool, min_h: int, avoid: set[int],
           note: str = "", setting: str = "") -> tuple[dict, dict] | None:
    params = {"key": key, "q": query[:100], "per_page": 50, "safesearch": "true"}  # relevance order
    hits = json.loads(get(API + "?" + urllib.parse.urlencode(params), timeout=30)).get("hits", [])
    ranked = []
    for order, h in enumerate(hits):
        if "ai-generated" in h.get("tags", "").lower().replace(" ", "-"):
            continue  # keep stock real, so videos don't need the AI disclosure
        v = best_rendition(h)
        if not v:
            continue
        w, ht = v["width"], v["height"]
        if vertical:
            fits = 2 if (ht > w and ht >= min_h) else 1 if w >= 3840 else 0
        else:
            fits = 2 if (w >= ht and w >= 1920) else 1 if w >= ht else 0
        score = (h["id"] not in avoid, fits, min(h.get("duration", 0), 15) >= 4)
        ranked.append((score, -order, h, v))
    ranked.sort(key=lambda r: (r[0], r[1]), reverse=True)
    top = [(h, v) for _, _, h, v in ranked[:8]]
    if not top:
        return None
    gkey = os.environ.get("GEMINI_API_KEY")
    if not gkey or not note:
        return top[0]
    # Keyword search is loose ("hallway" can return a foggy valley): let Gemini look at the clips first
    thumbs, kept = [], []
    for h, v in top:
        url = v.get("thumbnail") or next((r.get("thumbnail") for r in h["videos"].values() if r.get("thumbnail")), None)
        if not url:
            continue
        try:
            thumbs.append(get(url, timeout=30))
            kept.append((h, v))
        except Exception:
            continue
    if not thumbs:
        return top[0]
    from .imagecheck import pick_stock
    try:
        pick = pick_stock(note, setting, thumbs, gkey)
    except Exception as exc:
        print(f"    (clip check unavailable: {exc}; using the top result)")
        return top[0]
    return kept[pick] if pick is not None else None


def fetch(slug: str) -> None:
    load_env()
    cfg = config()
    key = os.environ.get("PIXABAY_API_KEY")
    spec = load_spec(slug)
    folder = video_dir(slug) / "footage"
    folder.mkdir(parents=True, exist_ok=True)
    vertical = spec.get("format", "short") == "short"
    min_h = int(cfg.get("footage", {}).get("min_height_short", 1080))
    used_before = load_used()
    used_now: set[int] = set()
    credits = list(spec.get("footage_credits", []))
    warned = False
    source = spec.get("footage_source") or cfg.get("footage", {}).get("source", "stock")
    ai_cfg = cfg.get("ai_images", {})
    ai_size = (768, 1344) if vertical else (1344, 768)
    ai_stopped = False
    use_refs = "flux-2" in ai_cfg.get("model", "")
    cast_refs: dict[str, Path] = {}
    prompts_log = load_prompts(folder)
    if source == "ai" and spec.get("cast") and use_refs:
        cast_refs, ai_stopped = make_cast(spec, cfg, folder, ai_cfg)

    for i, seg in enumerate(spec["segments"]):
        for j, query in enumerate(visuals(seg)[:26]):
            if isinstance(query, dict):  # a drawn graphic: nothing to download
                continue
            name = shot_name(i, j)
            logged = prompts_log.get(name, {}).get("note")
            if logged is not None and logged != query:  # the script changed this shot: make it again
                for ext in MEDIA_EXT:
                    (folder / f"{name}{ext}").unlink(missing_ok=True)
                prompts_log.pop(name, None)
            if any((folder / f"{name}{ext}").exists() for ext in MEDIA_EXT):
                continue
            note = query
            if isinstance(query, str) and query.lower().startswith("commons:"):
                # A real photo, artwork or film from Wikimedia Commons (public domain or free licence)
                try:
                    credit = commons_fetch(query.split(":", 1)[1].strip(), folder / name, vertical)
                except Exception as exc:
                    credit = None
                    print(f"  {name}: Wikimedia search failed ({exc})")
                if credit:
                    if credit not in credits:
                        credits.append(credit)
                    prompts_log[name] = {"note": note}
                    save_prompts(folder, prompts_log)
                    print(f"  {name}: Wikimedia Commons -> {credit[:70]}")
                else:
                    print(f"  {name}: nothing suitable on Wikimedia Commons for '{query}'")
                continue
            stock_here = isinstance(query, str) and query.lower().startswith("stock:")
            if stock_here:  # "stock: candle flame" asks for a real Pixabay video clip, even in AI mode
                query = query.split(":", 1)[1].strip()
            if source == "ai" and not stock_here:
                if ai_stopped:
                    continue
                from .aiimages import QuotaReached, generate
                from .prompts import build, video_seed
                prompt, names = build(query, spec, cfg, with_refs=use_refs, seg_index=i)
                refs = [cast_refs[n] for n in names if n in cast_refs]
                try:
                    generate(prompt, *ai_size, folder / f"{name}.jpg", ai_cfg, refs=refs,
                             seed=video_seed(slug) + i * 31 + j)
                    prompts_log[name] = {"note": query, "prompt": prompt, "cast": names, "attempt": 1}
                    save_prompts(folder, prompts_log)
                    print(f"  {name}: AI image '{query[:60]}'" + (f" (+{len(refs)} cast ref)" if refs else ""))
                except QuotaReached as exc:
                    print(f"  today's free image quota is used up; run this step again tomorrow ({exc})")
                    ai_stopped = True
                except Exception as exc:
                    print(f"  {name}: image failed ({exc})")
                continue
            if not key:
                if not warned:
                    print("  no PIXABAY_API_KEY in .env: shots without your own files get a plain background")
                    warned = True
                continue
            try:
                from .prompts import world_at
                found = search(query, key, vertical, min_h, used_before | used_now,
                               note=query, setting=world_at(spec, i) or "")
            except Exception as exc:  # network or API problem: keep going
                print(f"  {name}: search failed ({exc})")
                continue
            if not found and source == "ai" and not ai_stopped:
                # No real clip fits: make the shot as an AI image instead, so the video has no gap
                from .aiimages import generate
                from .prompts import build, video_seed
                prompt, names = build(query, spec, cfg, with_refs=use_refs, seg_index=i)
                try:
                    generate(prompt, *ai_size, folder / f"{name}.jpg", ai_cfg,
                             refs=[cast_refs[n] for n in names if n in cast_refs], seed=video_seed(slug) + i * 31 + j)
                    prompts_log[name] = {"note": note, "prompt": prompt, "cast": names, "attempt": 1}
                    save_prompts(folder, prompts_log)
                    print(f"  {name}: no real clip matched '{query}', made an AI image instead")
                except Exception as exc:
                    print(f"  {name}: no clip matched and the AI image failed ({exc})")
                continue
            if not found:
                print(f"  {name}: no clip matched '{query}' (try other concrete nouns, or drop 'stock:' for an AI image)")
                continue
            hit, rendition = found
            used_now.add(hit["id"])
            (folder / f"{name}.mp4").write_bytes(get(rendition["url"], timeout=300))
            credit = f"Pixabay #{hit['id']} by {hit.get('user', 'unknown')}"
            if credit not in credits:
                credits.append(credit)
            prompts_log[name] = {"note": note}
            save_prompts(folder, prompts_log)
            print(f"  {name}: '{query}' -> {rendition['width']}x{rendition['height']}")

    save_used(used_before | used_now)
    spec["footage_credits"] = credits
    save_spec(slug, spec)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python -m pipeline.footage <slug>")
    fetch(sys.argv[1])
