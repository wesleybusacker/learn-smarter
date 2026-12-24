---
description: Cut 2-3 Shorts scripts from a finished long video
---
Source video: $ARGUMENTS (a slug; default the newest long video with status rendered, approved or scheduled).

Read its script.json, lessons.md, data/stats/next-brief.md (write what you applied as `learned_from`) and CLAUDE.md's Shorts rules. Propose 3 Shorts, each built around one moment of the long video (a surprising finding, one technique, one myth). For each: 3 hook options, the full narration (30-60 seconds), and why it would make a viewer want the full video. Ask the owner which to make.

For each chosen Short write content/videos/<short-slug>/script.json with `"format": "short"`, `"series": "60-Second Method"` (or the matching series), `"parent": "<long slug>"`, the same sources it relies on, and an ending that says something new (no repeated fact or statistic) before pointing to the full video. Aim for 45-55 seconds. Words changed from the long video need their own claims.json entry. Then check and produce it like /make (steps 4-8), with a 9:16 thumbnail. Remind the owner that after publishing they set the Short's "Related video" to the long video in YouTube Studio (the API can't set it).
