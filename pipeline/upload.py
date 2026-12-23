"""Upload an APPROVED video as private and schedule it to go public.

Usage:
  python -m pipeline.upload <slug>                            # next free slot from the cadence in config
  python -m pipeline.upload <slug> --at "2027-01-09 18:00"    # local time (config timezone)
  python -m pipeline.upload <slug> --private                  # upload private, no schedule

Only videos whose status is 'approved' are uploaded: the owner approves with /review.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .common import all_specs, config, load_spec, offer_link, products, save_spec, video_dir

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def offer_line(spec: dict, field: str = "offer") -> str:
    p = products().get(spec.get(field) or "")
    if not p or not p.get("url"):
        return ""
    if p.get("kind") == "free":
        return f"Free {p['name']}: {offer_link(p, spec['slug'])}"
    price = f" (${p['price_usd']})" if p.get("price_usd") else ""
    return f"{p['name']}{price}, the full system: {offer_link(p, spec['slug'])}"


def build_description(spec: dict, cfg: dict) -> str:
    parts = []
    line = offer_line(spec)
    if line and spec.get("format") == "long":
        # paid follow-up on the line under the free offer; every long video carries it unless it names another
        second = offer_line({"offer_2": "exam-revision-system", **spec}, "offer_2")
        parts.append(line + ("\n" + second if second else ""))  # first lines: they show above "...more"
    parts.append(spec.get("description", "").strip())
    if spec.get("chapters"):
        parts.append("\n".join(f"{c['time']} {c['title']}" for c in spec["chapters"]))
    sources = spec.get("sources", [])
    if sources:
        parts.append("Research and sources:\n" + "\n".join(f"- {s.get('title', '')} {s.get('url', '')}".strip() for s in sources))
    if spec.get("affiliate_links"):
        parts.append("\n".join(spec["affiliate_links"]) + "\n" + cfg["description"]["affiliate_note"])
    credits = spec.get("footage_credits")
    if isinstance(credits, dict) and spec.get("cut"):  # a Short credits only the parent's pictures it shows
        used = {f"seg_{c['seg']:02d}" for c in spec["cut"]}
        credits = {k: v for k, v in credits.items() if k[:6] in used}
    if isinstance(credits, dict) and credits:  # Wikimedia Commons pictures: name, author and licence each
        parts.append("Historical images:\n" + "\n".join(f"- {c}" for c in dict.fromkeys(credits.values())))
    elif credits:
        parts.append("Footage: Pixabay (" + "; ".join(credits) + ")")
    if spec.get("footage_source") == "ai" or spec.get("ai_realistic"):
        parts.append("Scenes of the past are AI-generated illustrations, not real photographs.")
    parts.append(cfg["description"]["footer"].strip())
    if spec.get("format", "short") == "short":
        parts.append("#shorts")
    return "\n\n".join(p for p in parts if p)[:4900]


def next_slot(spec: dict, cfg: dict) -> datetime:
    cad = cfg["cadence"]
    tz = ZoneInfo(cad["timezone"])
    hh, mm = map(int, cad["publish_time_local"].split(":"))
    fmt = spec.get("format", "short")
    days = [cad.get("long_publish_day", "saturday")] if fmt == "long" else cad.get("shorts_days", DAYS)
    allowed = {DAYS.index(d.lower()) for d in days}
    taken = set()
    for s in all_specs():
        if s.get("publish_at") and s.get("format", "short") == fmt and s.get("slug") != spec.get("slug"):
            taken.add(datetime.fromisoformat(s["publish_at"]).astimezone(tz).date())
    day = datetime.now(tz).date() + timedelta(days=1)
    if fmt == "short" and spec.get("parent"):  # a trailer goes out after its long video
        parent = next((s for s in all_specs() if s.get("slug") == spec["parent"]), None)
        if parent and parent.get("publish_at"):
            day = max(day, datetime.fromisoformat(parent["publish_at"]).astimezone(tz).date() + timedelta(days=1))
    while day.weekday() not in allowed or day in taken:
        day += timedelta(days=1)
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)


def upload(slug: str, at: str | None = None, private_only: bool = False) -> None:
    from googleapiclient.http import MediaFileUpload

    from .youtube import channel_client

    cfg = config()
    spec = load_spec(slug)
    spec.setdefault("slug", slug)
    if spec.get("status") != "approved":
        raise SystemExit(f"'{slug}' is '{spec.get('status')}'. Only approved videos are uploaded (run /review).")
    final = video_dir(slug) / "final.mp4"
    if not final.exists():
        raise SystemExit("final.mp4 missing: render first.")
    if spec.get("format") == "long" and not offer_line(spec):
        raise SystemExit(f"The offer '{spec.get('offer')}' has no URL in config/products.yaml. "
                         "Add the link to your free download or product first: it's how this video earns.")

    status = {
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": bool(cfg["upload"]["made_for_kids"]),
        "containsSyntheticMedia": bool(spec.get("ai_realistic", False)),
    }
    publish_at = None
    if not private_only:
        tz = ZoneInfo(cfg["cadence"]["timezone"])
        when = datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=tz) if at else next_slot(spec, cfg)
        publish_at = when.astimezone(timezone.utc)
        status["publishAt"] = publish_at.strftime("%Y-%m-%dT%H:%M:%SZ")

    lang = cfg["channel"]["language"]
    body = {
        "snippet": {
            "title": spec["title"][:100],
            "description": build_description(spec, cfg),
            "tags": list(dict.fromkeys((spec.get("tags") or []) + cfg["upload"]["default_tags"])),
            "categoryId": cfg["upload"]["category_id"],
            "defaultLanguage": lang,
            "defaultAudioLanguage": lang,
        },
        "status": status,
    }
    yt = channel_client()
    request = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(final), chunksize=8 * 1024 * 1024, resumable=True))
    response = None
    while response is None:
        progress, response = request.next_chunk()
        if progress:
            print(f"  uploaded {int(progress.progress() * 100)}%")

    spec["youtube_id"] = response["id"]
    pick = spec.get("thumbnail", {}).get("chosen")  # the owner's pick at /review, e.g. 2
    thumb = video_dir(slug) / "thumbnails" / f"thumb_{pick}.jpg" if pick else None
    if thumb and thumb.exists():
        try:
            yt.thumbnails().set(videoId=response["id"], media_body=MediaFileUpload(str(thumb))).execute()
            print(f"  thumbnail {pick} set")
        except Exception as exc:  # custom thumbnails need a phone-verified channel
            print(f"  thumbnail not set ({exc}); upload {thumb} in YouTube Studio")
    spec["status"] = "scheduled" if publish_at else "uploaded-private"
    spec["publish_at"] = publish_at.isoformat() if publish_at else None
    save_spec(slug, spec)
    tzname = cfg["cadence"]["timezone"]
    print(f"Uploaded https://youtu.be/{response['id']}"
          + (f", goes public {publish_at.astimezone(ZoneInfo(tzname)):%a %d %b %H:%M}" if publish_at else " (private)"))
    returned = response.get("status", {})
    if publish_at and returned.get("privacyStatus") == "private" and "publishAt" not in returned:
        print("NOTE: YouTube kept this private without a schedule. Your API project may need verification; "
              "schedule it in YouTube Studio for now (see README).")

    print("\nManual steps in YouTube Studio (the API can't do these):")
    if spec.get("format") == "long":
        print(f"- Pin this comment: {offer_line(spec)}")
        print("- Add end screens pointing to your best related video")
    else:
        parent = spec.get("parent")
        print(f"- Set 'Related video' to the long video{f' ({parent})' if parent else ''}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    at = args[args.index("--at") + 1] if "--at" in args else None
    upload(args[0], at=at, private_only="--private" in args)
