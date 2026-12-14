---
description: Upload approved videos as private and schedule them
---
For each video with status `approved` (oldest first), run `python -m pipeline.upload <slug>` (add `--at "YYYY-MM-DD HH:MM"` if the owner gave a time). $ARGUMENTS

Report for each: title, YouTube link, scheduled local time. Then give the owner the manual steps the API can't do:
- Long video: pin a comment with the offer link (the text is printed by the upload step), add end screens, and check the chapters.
- Short: set "Related video" to its parent long video in YouTube Studio.
If the upload output says YouTube kept the video private without a schedule, tell the owner to schedule it in YouTube Studio and point them to the README section on API verification. Never upload a video that is not `approved`.
