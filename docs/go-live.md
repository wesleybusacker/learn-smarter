# Go-live: how a video gets from "approved" to "finished"

On 23 Dec 2026 videos were called ready and weren't: two had no $19 link, none had exact captions, the
pinned comments came after the videos, and one fact was wrong. Each had been checked by eye. So:
**"ready", "live" and "done" are words for the owner only after `pipeline.golive` prints PASS.**

## Who does what
- The thread that makes a video never does its launch steps. A render keeps a thread busy for up to an
  hour and everything else waits behind it (a "publish now" sat for over 5 minutes on launch day).
- "Learn from mistakes and video performance" owns go-live, changes to anything live or scheduled, and
  the Monday review. "Reply to YouTube comments" owns viewer replies.
- Publish dates are only ever read from YouTube or script.json, never from memory or an older message.
  Whoever changes a date tells the coordinator in the same turn.

## Which account
Zapier's default YouTube connection is now the new channel (UCz9Ahuyfn3Vfoe791i4SbiQ, connection
`024a995a-5958-8157-b11a-efa787c1ee68`). Still pass that connection_id, and only through
`execute_zapier_read_action` / `execute_zapier_write_action`: the direct `youtube_*` tools ignore it and use
the default. After any post, read the channel id in the answer before posting anything else.
In Chrome, "Browser 2" is the new channel and "Browser 1" the old one: check the channel first.

## Before the publish time (the day it's uploaded, at the latest the day before)
1. `python -m pipeline.check <slug>` has no FAIL, claims included. Show the owner every "not fully confirmed" line.
2. Write the pinned comment into `content/videos/<slug>/golive.json` as `pinned_comment`.
   Long video: a question that invites an answer, plus a pointer to the free planner in the description.
   Short: a question and no link (links in Shorts comments can't be clicked).
3. Captions: `python -m pipeline.captions <slug>`, then upload. Works while the video is private.
   `_zap_raw_request`, tool `youtube_make_api_mutating_request`, POST
   `https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet`,
   header `Content-Type: multipart/related; boundary=cap`, body:
   `--cap\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{"snippet":{"videoId":"ID","language":"en","name":"English","isDraft":false}}\r\n--cap\r\nContent-Type: application/octet-stream\r\n\r\n<the .srt>\r\n--cap--`
   Make them from the audio of the file that was uploaded. A re-voiced video needs new captions.
4. In Studio, look at the AI label and (long) the end screen. The end screen leads to the video the
   narration teases, or "best for viewer" until that one is public. Write what you saw, with the date, in golive.json.
5. `python -m pipeline.golive --query <slug>` prints the read to make. Save the answer, run
   `python -m pipeline.golive <slug> readback.json`. Fix every FAIL. Only then is it ready.

## At the publish time (be awake a minute after it, not half an hour)
1. Post the prepared comment (commentThreads insert), check the author is the new channel, pin it in Chrome.
2. Short: set Related video to its long video. YouTube only offers public ones, so a launch-day Short is
   linked between 17:00 and 18:00. Long: change the end screen of the video that teased this one.
3. Add `pinned` (and `related_video`) to golive.json, then run the read-back again with `--live`.
4. The owner's laptop is often off at launch time. That's normal: don't ask them to turn it on and don't report it.
   Post the comment on time from the cloud and write `"todo_chrome": ["pin <comment id>", ...]` in golive.json.
   The catch-up task (7:40 AM and 9:40 PM) does those steps when Chrome is on, records the proof, removes
   the todo and runs `--live`. Only then is the video finished.
   Needs Chrome: pinning, Related video, end screens, the AI label check, thumbnail tests. Everything else works from the cloud.
   Do every Chrome step that can be done early as soon as Chrome is on. Related video only takes a public or
   unlisted video, so a Short that goes out on the same day as its long video waits for the catch-up.

## If something is wrong after it's live
Descriptions, captions, comments, thumbnails and end screens can be fixed in place. Words in the video
can't: add a `Correction:` line with the time to the description, fix every Short cut from that line,
and add the cause to `docs/process-lessons.md`.

## Zapier's allowance
The trial ends 14 Jan 2027, then 100 calls a month, shared with comment replies. One videos.list call can
hold every video, so read in batches. A launch costs about 4 calls (read, captions, comment, read).
