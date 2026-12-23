---
description: Walk the owner through rendered videos and record approve, reject or edit
---
List every video with status `rendered` (content/videos/*/script.json). For each, show: title, series, format, length, the offer it points to (and whether that offer has a URL yet), the full narration, sources, `ai_realistic`, check warnings (say every "claim not fully confirmed" line in plain words), and the paths to final.mp4, preview.jpg and thumbnails/thumb_1-3.jpg so the owner can watch it and pick a thumbnail (save the pick as `thumbnail.chosen` in script.json).

Before asking, give your own honest 3-line critique: the weakest moment, whether the first 3 seconds would stop a scroll, and one thing to fix.

Ask the owner (one question per video): Approve / Reject / Edit. Only the owner decides.
- Approve: `python -c "from pipeline.common import set_status; set_status('<slug>','approved')"`.
- Reject: set status `rejected` and save their reason in `review_notes` in script.json. Offer to add a lesson to lessons.md if the reason is general.
- Edit: apply the changes, re-run produce (or just render) for that video, and ask again.

Never approve on the owner's behalf. $ARGUMENTS
