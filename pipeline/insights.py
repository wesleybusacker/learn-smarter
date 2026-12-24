"""Weekly learning: turns the week's numbers into a table, a retention map and honest verdicts.

Usage: python -m pipeline.insights <YYYY-MM-DD>     # reads data/stats/<date>/, writes report.md there

Files Claude saves in data/stats/<date>/ first (see .claude/commands/weekly.md for the reads):
  analytics.json        YouTube Analytics answer, one row per video (columnHeaders + rows)
  retention_<slug>.json YouTube Analytics answer by elapsedVideoTimeRatio, one file per long video
  sales.json            Gumroad sales: [{"campaign": "<slug>", "price_cents": 0}, ...], owner's own test orders left out
  studio.json           read in Studio: {"<slug>": {"ctr": 4.2, "impressions": 900, "stayed": 61}}  (optional)

A copy of every number goes into data/stats/history.json, so videos can be compared over time.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from statistics import median

from .common import DATA_DIR, all_specs

# Below these a number is noise. They are rules of thumb we chose, not YouTube's.
MIN_VIEWS = {"long": 100, "short": 500}
MIN_IMPRESSIONS = 1000
MIN_PEERS = 4            # videos of the same format before "better than our usual" means anything


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def table(answer: dict) -> list[dict]:
    """Rows as dicts, from the API answer or anything that wraps it."""
    while isinstance(answer, dict) and "columnHeaders" not in answer:
        inner = answer.get("body") or answer.get("results")
        if inner is None:
            return []
        answer = inner[0] if isinstance(inner, list) else inner
    names = [c["name"] for c in answer["columnHeaders"]]
    return [dict(zip(names, r)) for r in answer.get("rows", [])]


def drops(spec: dict, rows: list[dict], top: int = 3) -> list[str]:
    """The steepest falls in the retention curve, with the words being spoken there."""
    rows = sorted(rows, key=lambda r: r["elapsedVideoTimeRatio"])
    total = float(spec.get("final_seconds") or 0)
    if len(rows) < 10 or not total:
        return []
    falls = []
    for a, b in zip(rows, rows[1:]):
        t = b["elapsedVideoTimeRatio"] * total
        if t > total - 15:      # everyone leaves at the end
            break
        falls.append((a["audienceWatchRatio"] - b["audienceWatchRatio"], t))
    out = []
    for fall, t in sorted(falls, reverse=True)[:top]:
        seg = max((s for s in spec["segments"] if s.get("start", 0) <= t), key=lambda s: s["start"], default=None)
        words = seg["text"][:90] if seg else ""
        out.append(f"{int(t // 60)}:{int(t % 60):02d}, lost {fall * 100:.0f} points: \"{words}\"")
    return out


def held(rows: list[dict], total: float, at: float) -> float | None:
    """Share of views still watching `at` seconds in."""
    near = [r for r in rows if r["elapsedVideoTimeRatio"] * total >= at]
    return round(100 * min(near, key=lambda r: r["elapsedVideoTimeRatio"])["audienceWatchRatio"], 1) if near else None


def main(day: str) -> None:
    folder = DATA_DIR / "stats" / day
    if not (folder / "analytics.json").exists():
        raise SystemExit(f"Save the YouTube answer as {folder / 'analytics.json'} first (see /weekly).")
    specs = {s["youtube_id"]: s for s in all_specs() if s.get("youtube_id")}
    studio, sales = load(folder / "studio.json", {}), load(folder / "sales.json", [])
    history_path = DATA_DIR / "stats" / "history.json"
    history = [h for h in load(history_path, []) if h["week"] != day]

    rows = []
    for r in table(load(folder / "analytics.json", {})):
        spec = specs.get(r["video"])
        if not spec:
            print(f"(skipped {r['video']}: not one of ours in content/videos)")
            continue
        slug, fmt = spec["slug"], spec.get("format", "short")
        age = None
        if spec.get("publish_at"):
            age = (date.fromisoformat(day) - datetime.fromisoformat(spec["publish_at"].replace("Z", "+00:00")).date()).days
        mine = [s for s in sales if s.get("campaign") == slug]
        row = {"week": day, "slug": slug, "format": fmt, "age_days": age, "views": r.get("views", 0),
               "avg_pct": round(r.get("averageViewPercentage", 0), 1), "minutes": r.get("estimatedMinutesWatched", 0),
               "subs": r.get("subscribersGained", 0), "signups": sum(s["price_cents"] == 0 for s in mine),
               "sales": sum(s["price_cents"] > 0 for s in mine), **studio.get(slug, {})}
        row["enough"] = row["views"] >= MIN_VIEWS[fmt]
        curve = table(load(folder / f"retention_{slug}.json", {}))
        if curve:
            row["at_30s"] = held(curve, float(spec.get("final_seconds") or 0), 30)
            row["drops"] = drops(spec, curve) if row["enough"] else []
        rows.append(row)

    # A public video YouTube returns nothing for is still listed, so none is skipped in the review.
    seen = {r["slug"] for r in rows}
    unseen = [s["slug"] for s in specs.values() if s["slug"] not in seen and (s.get("publish_at") or "9")[:10] <= day]

    lines = [f"# Channel numbers, {day}", ""]
    for fmt, name in (("long", "Long videos"), ("short", "Shorts")):
        group = sorted((r for r in rows if r["format"] == fmt), key=lambda r: -r["views"])
        if not group:
            continue
        lines += [f"## {name}", "", "| Video | Age | Views | Watched | Clicks | Sign-ups | Sales | Enough data? |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        peers = [r["avg_pct"] for r in group if r["enough"]]
        for r in group:
            verdict = f"no, under {MIN_VIEWS[fmt]} views" if not r["enough"] else "yes"
            if r["enough"] and len(peers) >= MIN_PEERS:
                gap = r["avg_pct"] - median(peers)
                verdict = f"yes, {abs(gap):.0f} points {'above' if gap >= 0 else 'below'} our usual"
            ctr = f"{r['ctr']}%" if "ctr" in r else "-"
            if "ctr" in r and r.get("impressions", 0) < MIN_IMPRESSIONS:
                ctr += " (too few to judge)"
            age = "-" if r["age_days"] is None else f"{r['age_days']}d"
            lines.append(f"| {r['slug']} | {age} | {r['views']} | {r['avg_pct']}% | {ctr} | "
                         f"{r['signups']} | {r['sales']} | {verdict} |")
        lines.append("")
        for r in group:
            if r.get("drops"):
                lines += [f"**{r['slug']}**: {r['at_30s']}% still watching at 30 seconds. Biggest drops:"]
                lines += [f"- {d}" for d in r["drops"]] + [""]
    ready = [r for r in rows if r["enough"]]
    lines.append(f"{len(ready)} of {len(rows)} videos have enough views to learn from."
                 + ("" if ready else " Draw no conclusions this week."))
    if unseen:
        lines += ["", "Public, but no numbers from YouTube yet: " + ", ".join(unseen) + "."]
    ahead = [s for s in all_specs() if (s.get("publish_at") or "9")[:10] > day
             and s.get("status") not in ("published", "rejected") and not s["slug"].startswith(("test-", "sample-"))]
    if ahead:
        lines += ["", "## Made ahead, not public yet: apply this week's lessons here too", ""]
        for s in sorted(ahead, key=lambda s: s.get("publish_at") or "9"):
            can = ("title, thumbnail, description, pinned comment" if s.get("status") in ("rendered", "approved", "scheduled")
                   else "everything, the script included")
            lines.append(f"- {s['slug']} ({(s.get('publish_at') or 'no date')[:10]}, {s.get('status')}): can still change {can}")
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    history_path.write_text(json.dumps(history + rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
