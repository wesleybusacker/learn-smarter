"""Performance per video: views and retention from YouTube, sign-ups and sales from data/sales.csv.

Usage: python -m pipeline.stats
Writes data/stats/stats_<date>.csv and prints a summary per series and per offer.

data/sales.csv is filled in by the owner each week from their store and email tool
(columns: slug, signups, sales, revenue_usd). The per-video tracking tag on every offer link
(utm_campaign=<slug>) shows which video sent each sign-up or sale.
Retention numbers come from the YouTube Analytics API and lag 2-3 days. Click-through rate and
the Shorts "stayed to watch" rate are not in the API: read them in YouTube Studio.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, timedelta

from .common import DATA_DIR, all_specs
from .youtube import analytics_client, channel_client

SALES = DATA_DIR / "sales.csv"


def load_sales() -> dict[str, dict]:
    if not SALES.exists():
        return {}
    out = {}
    with SALES.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            slug = (row.get("slug") or "").strip()
            if not slug:
                continue
            cur = out.setdefault(slug, {"signups": 0, "sales": 0, "revenue_usd": 0.0})
            for k, cast in (("signups", int), ("sales", int), ("revenue_usd", float)):
                try:
                    cur[k] += cast(row.get(k) or 0)
                except ValueError:
                    pass
    return out


def main() -> None:
    specs = {s["youtube_id"]: s for s in all_specs() if s.get("youtube_id")}
    if not specs:
        print("No uploaded videos yet.")
        return
    yt = channel_client()
    ids = list(specs)
    stats = {}
    for i in range(0, len(ids), 50):
        res = yt.videos().list(part="statistics,snippet", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            st = v["statistics"]
            stats[v["id"]] = {"views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                              "comments": int(st.get("commentCount", 0)), "published": v["snippet"]["publishedAt"][:10]}

    retention = {}
    try:
        ya = analytics_client()
        for i in range(0, len(ids), 200):
            batch = ids[i:i + 200]
            res = ya.reports().query(ids="channel==MINE", startDate=(date.today() - timedelta(days=365)).isoformat(),
                                     endDate=date.today().isoformat(), dimensions="video",
                                     metrics="averageViewPercentage,averageViewDuration,estimatedMinutesWatched,subscribersGained",
                                     filters="video==" + ",".join(batch), maxResults=200).execute()
            for row in res.get("rows", []):
                retention[row[0]] = {"avg_view_pct": round(row[1], 1), "avg_view_s": round(row[2], 1),
                                     "watch_hours": round(row[3] / 60, 1), "subs_gained": int(row[4])}
    except Exception as exc:
        print(f"(Analytics unavailable: {exc})")

    sales = load_sales()
    rows = []
    for vid, spec in specs.items():
        st = stats.get(vid, {})
        sl = sales.get(spec["slug"], {})
        views = st.get("views", 0)
        r = {"slug": spec["slug"], "format": spec.get("format", "short"), "series": spec.get("series", ""),
             "offer": spec.get("offer", ""), "title": spec.get("title", ""), **st, **retention.get(vid, {}),
             "signups": sl.get("signups", 0), "sales": sl.get("sales", 0), "revenue_usd": sl.get("revenue_usd", 0.0),
             "signups_per_1k": round(1000 * sl.get("signups", 0) / views, 2) if views else 0,
             "hook": spec["segments"][0]["text"][:80] if spec.get("segments") else "", "url": f"https://youtu.be/{vid}"}
        rows.append(r)
    rows.sort(key=lambda r: r.get("views", 0), reverse=True)
    out = DATA_DIR / "stats" / f"stats_{date.today()}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    print(f"{len(rows)} videos -> {out}\n")
    for label, key in (("series", "series"), ("offer", "offer")):
        groups = defaultdict(list)
        for r in rows:
            groups[f"{r[key]} ({r['format']})"].append(r)
        print(f"{label:<34}{'videos':>7}{'avg views':>11}{'avg % viewed':>14}{'sign-ups':>10}{'sales':>7}")
        for name, items in groups.items():
            avg_v = sum(i.get("views", 0) for i in items) / len(items)
            pct = [i["avg_view_pct"] for i in items if "avg_view_pct" in i]
            print(f"{name[:33]:<34}{len(items):>7}{avg_v:>11,.0f}{(sum(pct) / len(pct) if pct else 0):>13.1f}%"
                  f"{sum(i['signups'] for i in items):>10}{sum(i['sales'] for i in items):>7}")
        print()
    long_hours = sum(r.get("watch_hours", 0) for r in rows if r["format"] == "long")
    print(f"Long-form watch hours (last 365 days, uploaded videos): {long_hours:,.0f} of 8,000 for the Partner Program\n")
    print("Top 5 by views:")
    for r in rows[:5]:
        print(f"  {r.get('views', 0):>8,}  {r.get('avg_view_pct', '-')}%  {r['signups']} sign-ups  {r['title'][:60]}")


if __name__ == "__main__":
    main()
