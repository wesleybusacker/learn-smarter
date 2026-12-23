---
description: Upload approved videos as private, schedule them, and prove they're ready
---
Read docs/go-live.md and docs/upload-zapier.md first. For each video with status `approved` (oldest first): upload it private through the Zapier route, or have the owner drag the file into Studio when that route is blocked, and schedule it for the slot in script.json's `publish_at` (or the time the owner gave). $ARGUMENTS

Then do everything under "Before the publish time" in docs/go-live.md and run `python -m pipeline.golive <slug> readback.json`.

Report one line per video: title, link, local publish time, and PASS, or exactly what is still missing and who has to do it. Never write "ready" without a PASS. Never upload a video that isn't `approved`.
