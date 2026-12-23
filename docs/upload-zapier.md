# Uploading without the owner (Zapier route)

Why: a homemade YouTube API app is locked to private uploads until Google audits it. Zapier's YouTube app
is already approved, and the owner connected it on 17 Dec 2026 (Learn Like the Ancients channel).

Only upload videos the owner approved (status `approved`). Uploads are private and scheduled.

1. In script.json set `publish_at` in UTC (6 PM SAST = 16:00Z).
2. `python -m pipeline.stage <slug>` puts final.mp4 into the owner's PRIVATE Kaggle dataset `ll-uploads`
   and prints a 3-day signed link plus title, description and tags.
3. Zapier YouTube `upload_video`: title, description, video = the signed link, privacy_status `private`,
   publish_at, tags, category_id `27` (Education), made_for_kids false, default_language `en`.
   `publish_at` works on this channel (tested 17 Dec).
4. If `ai_realistic`: Zapier YouTube `_zap_raw_request` PUT https://www.googleapis.com/youtube/v3/videos
   ?part=status with the full status body (privacyStatus, publishAt, selfDeclaredMadeForKids, license,
   embeddable, publicStatsViewable) plus `containsSyntheticMedia: true`. Leaving a field out resets it.
5. Zapier `add_video_to_playlist`: Memory Techniques `PLX7AYABm5I2E`, How to Study `PLdDOuoBLzW_w`,
   Great Minds `PLOXR71xKt8ow`. (Old channel, now unused: PLBDcsYbI1Y3A, PLZqnzsHcQPDA, PLCWJgToyQk7o.)
6. Then follow docs/go-live.md, captions and `pipeline.golive` included. Record `youtube_id` and status `scheduled` in script.json; commit.

Needs the channel's one-time verification (Studio only): custom thumbnails, clickable description links,
a Short's "Related video". Zapier `upload_video_thumbnail` works once the channel is verified.

Cost: Zapier MCP calls are free until 5 Jan 2027, then 1 task each (free plan: 100 a month).
A Short a day plus a weekly video is about 3 calls per video, so keep it lean: skip playlists for Shorts if tasks run short.

Throttling (17-18 Dec 2026): after 5 successful uploads on 17 Dec, every further `upload_video` call returned
"This action has been throttled without retry", including the next morning with a fresh link and changed text.
Status updates (`_zap_raw_request`) still worked. If it persists, the owner uploads that file in Studio and we
fill in the details there; check again before relying on Zapier for a week's batch.


## Channel move (22 Dec 2026)
The live channel is now UCz9Ahuyfn3Vfoe791i4SbiQ (phone verified). Pass Zapier connection_id `024a995a-5958-8157-b11a-efa787c1ee68` on EVERY YouTube call; the old channel is 027ff314... / UC7InLMPgRepUGlY8dBFa0iA (videos left private, nothing deleted). It was still Zapier's default on 23 Dec, and the direct `youtube_*` tools ignore connection_id, so two replies went out under the old name. The default is now the new channel; post only through `execute_zapier_write_action` and check the channel id in the answer. Phone verification gives thumbnails; clickable links and a Short's related video need advanced features.
