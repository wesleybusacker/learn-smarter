---
description: Find what's working for small channels in the niche and what viewers ask about
---
Research what's working now for the channel in config/channel.yaml. Read lessons.md first. $ARGUMENTS

1. Run `python -m pipeline.trends_youtube` (long videos) and `python -m pipeline.trends_youtube --shorts`. Read the CSVs: which topics, hooks, title shapes and lengths are outliers for channels under `trends.max_channel_subscribers` (high `outlier_x` and views per day)?
2. Use WebSearch for the questions learners are asking right now: exam seasons coming up in the next 6-8 weeks (US, UK, Commonwealth, university finals), new learning-science studies from the last few months, popular "how do I..." questions on forums. Read posts as topic signals only; never quote or read them out.
3. Write `data/trends/summary_<today>.md`: the top 10 patterns, each with 2-3 example links, why it works (hook type, curiosity gap, visual, structure), and which of our offers it could lead to.
4. Append 10-15 ideas to `content/ideas.md` in its format. Skip anything already there or already made. Never copy a video: take the pattern, make our own premise.

End with a 5-line summary for the owner and ask which 3 ideas they find most exciting (their pick feeds /make).
