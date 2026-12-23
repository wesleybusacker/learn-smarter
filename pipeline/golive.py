"""Go-live gate: compares what YouTube really has with what script.json says it should have.

Usage:
  python -m pipeline.golive --query <slug> [<slug> ...]       # the exact read to make through Zapier
  python -m pipeline.golive <slug> readback.json              # before launch: may we say "ready"?
  python -m pipeline.golive <slug> readback.json --live       # after it goes public: is it finished?

readback.json is the videos.list answer (whole answer, its "body", or one item), copied exactly.
Nobody tells the owner a video is ready, or done, until this prints PASS for it. Steps YouTube's API
can't show need proof in content/videos/<slug>/golive.json, written when you saw it, e.g.
  {"pinned_comment": "text to post", "ai_label": "23 Dec, Studio: altered content = Yes",
   "end_screen": "23 Dec, Studio: video 2 + subscribe", "related_video": "...", "pinned": "comment id, seen pinned"}
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .common import config, golive_notes, load_spec, offer_link, products

FIELDS = ("items(id,snippet(title,description,tags,channelId,categoryId),status(privacyStatus,publishAt,selfDeclaredMadeForKids,"
          "uploadStatus),contentDetails(duration,caption,hasCustomThumbnail))")


def query(slugs: list[str]) -> str:
    ids = [load_spec(s).get("youtube_id") for s in slugs]
    if None in ids:
        raise SystemExit(f"no youtube_id yet for {slugs[ids.index(None)]}")
    return json.dumps({"url": "https://www.googleapis.com/youtube/v3/videos", "method": "GET", "fail_on_errors": "false",
                       "querystring": {"part": "snippet,status,contentDetails", "id": ",".join(ids), "fields": FIELDS}}, indent=1)


def find_item(data, vid: str) -> dict:
    if isinstance(data, dict):
        if data.get("id") == vid:
            return data
        data = list(data.values())
    if isinstance(data, list):
        for x in data:
            hit = find_item(x, vid) if isinstance(x, (dict, list)) else {}
            if hit:
                return hit
    return {}


def seconds(iso: str) -> int:
    h, m, s = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso).groups()
    return int(h or 0) * 3600 + int(m or 0) * 60 + int(s or 0)


def when(text: str) -> datetime:
    d = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def problems(spec: dict, item: dict, notes: dict, live: bool) -> list[str]:
    cfg, bad = config(), []
    sn, st, cd = item["snippet"], item["status"], item["contentDetails"]
    desc, long = sn.get("description", ""), spec.get("format") == "long"

    channel = re.search(r"/channel/(UC[\w-]+)", cfg["description"]["footer"]).group(1)
    if sn.get("channelId") != channel:
        bad.append(f"wrong channel: {sn.get('channelId')}")
    if sn.get("title") != spec["title"]:
        bad.append(f"title on YouTube is '{sn.get('title')}'")
    if {t.lower() for t in sn.get("tags", [])} != {t.lower() for t in spec.get("tags", [])}:
        bad.append("tags differ from script.json")
    if st.get("uploadStatus") != "processed":
        bad.append(f"upload status is {st.get('uploadStatus')}")
    if st.get("selfDeclaredMadeForKids") is not False:
        bad.append("not set to 'not made for kids'")
    if not cd.get("hasCustomThumbnail"):
        bad.append("no custom thumbnail (Shorts need one too)")
    if str(cd.get("caption")).lower() != "true":
        bad.append("no exact captions uploaded (python -m pipeline.captions)")
    want, got = float(spec.get("final_seconds") or 0), seconds(cd["duration"])
    if want and abs(got - want) > 1.6:
        bad.append(f"length is {got}s but the approved file is {want:.0f}s: wrong or old file?")

    if long:
        for pid in (spec.get("offer"), spec.get("offer_2", "exam-revision-system")):
            p = products().get(pid or "")
            if not p or not p.get("url"):
                bad.append(f"offer '{pid}' has no link in products.yaml")
            elif offer_link(p, spec["slug"]) not in desc:
                bad.append(f"description is missing the link to {p['name']} with this video's own tracking tag")
        for c in spec.get("chapters", []):
            if f"{c['time']} {c['title']}" not in desc:
                bad.append(f"chapter missing: {c['time']} {c['title']}")
    for s in spec.get("sources", []):
        if s["url"] not in desc:
            bad.append(f"source missing from description: {s['url']}")
    if spec.get("description", "").strip() not in desc:
        bad.append("the description's own text differs from script.json")
    if channel not in desc:
        bad.append("subscribe link missing")
    if spec.get("ai_realistic") and "AI-generated" not in desc:
        bad.append("AI note missing from description")

    now = datetime.now(timezone.utc)
    if live:
        if st.get("privacyStatus") != "public":
            bad.append(f"should be public but is {st.get('privacyStatus')}")
    else:
        if st.get("privacyStatus") != "private":
            bad.append(f"should still be private but is {st.get('privacyStatus')}")
        if not st.get("publishAt") or not spec.get("publish_at"):
            bad.append("no publish time set")
        elif when(st["publishAt"]) != when(spec["publish_at"]):
            bad.append(f"publish time is {st['publishAt']} but script.json says {spec['publish_at']}")
        elif when(st["publishAt"]) < now:
            bad.append("publish time has passed")

    proof = ["pinned_comment"]
    if spec.get("ai_realistic"):
        proof.append("ai_label")
    if long:
        proof.append("end_screen")
    if live:
        proof.append("pinned")
        if not long:
            proof.append("related_video")   # YouTube only lists public long videos
    bad += [f"no proof of '{k}' in golive.json" for k in proof if not str(notes.get(k, "")).strip()]
    return bad


def main(args: list[str]) -> int:
    if args and args[0] == "--query":
        print(query(args[1:]))
        return 0
    if len(args) < 2:
        raise SystemExit(__doc__)
    slug, live = args[0], "--live" in args
    spec = load_spec(slug)
    item = find_item(json.loads(Path(args[1]).read_text(encoding="utf-8")), spec.get("youtube_id") or "")
    if not item:
        print(f"FAIL  {slug}: not in the read-back")
        return 1
    bad = problems(spec, item, golive_notes(slug), live)
    for b in bad:
        print(f"FAIL  {b}")
    if not bad:
        print(f"PASS  {slug}: {'live and finished' if live else 'ready'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
