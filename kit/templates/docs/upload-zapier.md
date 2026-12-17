# Uploading without the owner (Zapier route)

Why: a homemade YouTube API app is locked to private uploads until Google audits it. Zapier's YouTube
app is already approved. The owner connects THIS channel's YouTube account to Zapier once (setup step 7).
If the Zapier account is shared with another channel, every upload must name this channel's connection.

Only upload videos the owner approved (status `approved`). Uploads are private and scheduled.

1. In script.json set `publish_at` in UTC.
2. `python -m pipeline.stage <slug>` puts final.mp4 into the owner's PRIVATE Kaggle dataset
   (`KAGGLE_UPLOAD_DATASET`) and prints a 3-day signed link plus title, description and tags.
3. Zapier YouTube `upload_video`: title, description, video = the signed link, privacy_status `private`,
   publish_at, tags, category_id (from channel.yaml), made_for_kids false, default_language.
4. If `ai_realistic`: Zapier YouTube `_zap_raw_request` PUT https://www.googleapis.com/youtube/v3/videos
   ?part=status with the full status body (privacyStatus, publishAt, selfDeclaredMadeForKids, license,
   embeddable, publicStatsViewable) plus `containsSyntheticMedia: true`. Leaving a field out resets it.
5. Zapier `add_video_to_playlist` with the playlist IDs recorded here once the playlists exist:
   - TODO: playlist name `PL...`
6. Record `youtube_id` and status `scheduled` in script.json; commit.

Needs the channel's one-time verification (Studio only): custom thumbnails, clickable description links,
a Short's "Related video". Zapier `upload_video_thumbnail` works once the channel is verified.

Limits learned on the first channel: Zapier throttles after about 5 uploads in one day, so spread them
(at most about 4 a day). Zapier MCP calls cost 1 task each from 5 Jan 2027 (free plan: 100 a month,
shared by every channel on the same Zapier account). About 3 calls per video: skip playlists for
Shorts if tasks run short.
