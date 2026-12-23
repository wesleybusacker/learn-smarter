---
description: Propose video ideas, each matched to an offer
---
Read config/channel.yaml, config/products.yaml, lessons.md, data/stats/next-brief.md, the newest data/trends/summary_*.md, content/ideas.md and the titles of everything in content/videos/. $ARGUMENTS

Propose 10 ideas spread across the series. For each give: working title (under 60 characters), series, format (long or short), the viewer's problem in one line, the payoff, one credible source to verify it, a visual plan (stock searches, screen recordings or diagrams the owner could make), and the offer:
- an existing product id from config/products.yaml, or
- a NEW product idea for the owner's product factory: name, what's inside, free or paid, suggested price, and why a viewer of this video would want it.

Reject anything in `forbidden_topics`, anything that is advice rather than education, or anything too close to an existing video. Ask the owner which to keep; add the kept ones to content/ideas.md. If the owner approves a new product idea, add it to config/products.yaml with `url: ""` and remind them to fill in the URL once it exists.
