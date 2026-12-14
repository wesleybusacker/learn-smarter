"""Find outlier videos in the niche from SMALL channels: far more views than their size predicts.

Usage: python -m pipeline.trends_youtube [--shorts] [--keywords "a,b,c"]
Default scans long videos (4-20 and 20+ minutes); --shorts scans videos up to 3 minutes.
Writes data/trends/youtube_<date>[_shorts].csv and prints the top 25.
Quota: each keyword uses 1-2 search calls (search has its own bucket of 100 calls a day).
"""
from __future__ import annotations

import csv
import re
import sys
from datetime import datetime, timedelta, timezone

from .common import DATA_DIR, config
from .youtube import public_client


def iso_age_days(published: str) -> float:
    t = datetime.fromisoformat(published.replace("Z", "+00:00"))
    return max(0.5, (datetime.now(timezone.utc) - t).total_seconds() / 86400)


def iso_seconds(duration: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def scan(keywords: list[str], shorts: bool = False) -> list[dict]:
    cfg = config()["trends"]
    yt = public_client()
    after = (datetime.now(timezone.utc) - timedelta(days=int(cfg["lookback_days"]))).strftime("%Y-%m-%dT%H:%M:%SZ")
    durations = ["short"] if shorts else ["medium", "long"]
    ids, found_by = [], {}
    for kw in keywords:
        for dur in durations:
            res = yt.search().list(part="id", q=kw, type="video", order="viewCount", publishedAfter=after,
                                   videoDuration=dur, maxResults=50, relevanceLanguage="en").execute()
            for item in res.get("items", []):
                vid = item["id"]["videoId"]
                if vid not in found_by:
                    ids.append(vid)
                    found_by[vid] = kw
    videos, channel_ids = [], set()
    for batch in chunks(ids, 50):
        res = yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(batch)).execute()
        for v in res.get("items", []):
            secs = iso_seconds(v.get("contentDetails", {}).get("duration", ""))
            if shorts and secs > 180:
                continue
            v["_secs"] = secs
            videos.append(v)
            channel_ids.add(v["snippet"]["channelId"])
    subs = {}
    for batch in chunks(list(channel_ids), 50):
        res = yt.channels().list(part="statistics", id=",".join(batch)).execute()
        for c in res.get("items", []):
            subs[c["id"]] = int(c["statistics"].get("subscriberCount", 0) or 0)

    cap = int(cfg.get("max_channel_subscribers", 200000))
    rows = []
    for v in videos:
        st, sn = v.get("statistics", {}), v["snippet"]
        s = subs.get(sn["channelId"], 0)
        if s > cap:
            continue
        views = int(st.get("viewCount", 0) or 0)
        age = iso_age_days(sn["publishedAt"])
        rows.append({
            "title": sn["title"], "channel": sn["channelTitle"], "subscribers": s, "views": views,
            "views_per_day": round(views / age), "outlier_x": round(views / max(s, 1000), 1),
            "minutes": round(v["_secs"] / 60, 1), "likes": int(st.get("likeCount", 0) or 0),
            "comments": int(st.get("commentCount", 0) or 0), "age_days": round(age, 1),
            "keyword": found_by.get(v["id"], ""), "url": f"https://youtube.com/watch?v={v['id']}",
        })
    rows.sort(key=lambda r: (r["outlier_x"], r["views_per_day"]), reverse=True)
    return rows


def main(argv: list[str]) -> None:
    cfg = config()["trends"]
    keywords = cfg["youtube_keywords"]
    if "--keywords" in argv:
        keywords = [k.strip() for k in argv[argv.index("--keywords") + 1].split(",") if k.strip()]
    shorts = "--shorts" in argv
    rows = scan(keywords, shorts)
    out = DATA_DIR / "trends" / f"youtube_{datetime.now():%Y-%m-%d}{'_shorts' if shorts else ''}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(rows)} videos from channels under {cfg.get('max_channel_subscribers', 200000):,} subscribers -> {out}")
    for r in rows[:25]:
        print(f"{r['outlier_x']:>7}x  {r['views_per_day']:>8,}/day  {r['subscribers']:>8,} subs  {r['minutes']:>5}m  {r['title'][:60]}")


if __name__ == "__main__":
    main(sys.argv[1:])
