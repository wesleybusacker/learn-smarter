---
description: Weekly review of views, retention, clicks, sign-ups and sales, and what the next videos should do differently
---
Everything is read for the owner; ask them for nothing. Use `execute_zapier_read_action` (`_zap_raw_request`, tool `youtube_make_api_get_request`, connection_id 024a995a-5958-8157-b11a-efa787c1ee68). Data lags 2-3 days, so end the period 3 days ago. $ARGUMENTS

1. **Read.** Save each answer in data/stats/<today>/, copied exactly:
   - `analytics.json`: https://youtubeanalytics.googleapis.com/v2/reports with ids=channel==MINE, startDate=2026-12-23, endDate, dimensions=video, metrics=views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,comments,shares, sort=-views, maxResults=50
   - `retention_<slug>.json`, only for long videos with 100+ views: same address, dimensions=elapsedVideoTimeRatio, metrics=audienceWatchRatio,relativeRetentionPerformance, filters=video==<id>
   - `sales.json`: Gumroad list_sales since launch as [{"campaign": utm_campaign, "price_cents": n}]. Leave out orders by the owner and family, and never save an email address.
   - `studio.json` if Chrome is reachable (Studio > Analytics, new channel): impressions and click-through rate per video, and "stayed to watch" for Shorts. The API doesn't have these.
   - Comments: one commentThreads read for the channel. Note questions viewers ask more than once.
   - `traffic.json`: the analytics address again, dimensions=insightTrafficSourceType, metrics=views,estimatedMinutesWatched. Once YouTube search shows up there, also read the search terms (dimensions=insightTrafficSourceDetail, filters=insightTrafficSourceType==YT_SEARCH, sort=-views, maxResults=25).
   - `channel.json`: channels.list with mine=true, part=snippet,statistics,brandingSettings,contentDetails (subscribers, description, keywords, channel trailer), plus the playlists.
2. **Compute.** `python -m pipeline.insights <today>`. It says which videos have enough views to judge, and which words were being spoken where viewers left.
3. **Explain.** For each big drop, look at that segment: the line, the shots, how long they held. Compare videos of the same format and similar age only. A video marked "no" in the last column proves nothing, good or bad. Say "too early" instead of guessing; one video is an example, not a pattern.
4. **Last experiment.** In lessons.md, compare the prediction with the result.
5. **Channel page.** Look at it as a new viewer would: does the banner and description say who it's for, is the trailer the best long video so far, is every video in the right playlist, do the links work? Change one thing at a time and note the date, so its effect can be seen. Playlists and broken links: fix them. Name, banner, description or trailer: propose it to the owner.
6. **Keep the stream full.** Count the videos approved or in production against the next two weeks of Sunday and Tuesday slots, and the ideas in stock. Fewer than 4 good ideas left: run the trends search and add ideas, starting from what viewers search for and ask. Say so if a slot is at risk.
7. **Write `data/stats/next-brief.md`** (replace it; under 200 words). The next scripts are written from it: what to repeat, what to change and where, this week's ONE experiment with a prediction, the next 3 topics in order with the reason, and which of these rest on data and which are guesses.
8. **Lessons.** Propose a lesson for lessons.md only when at least 3 judged videos point the same way or viewers keep saying it, with the numbers. The owner decides on a card. A change of direction, offer or product is also the owner's.
9. **Process.** List anything that slipped this week, and the slowest or most repeated step in production. Each slip gets a check that fails by itself, and a line in docs/process-lessons.md.
10. Commit, push, and tell the owner in under 120 words: the one thing learned, what the next video will do about it, and progress towards 8,000 watch hours.
