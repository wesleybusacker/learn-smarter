---
description: Research, script and produce a video (default the top idea, long format)
---
Make a video. Arguments: $ARGUMENTS (e.g. "long", "short", or a specific idea). Default: the top unchecked idea in content/ideas.md.

Read config/channel.yaml, config/products.yaml, lessons.md and docs/process-lessons.md first.
Before producing, check every number against its source (one experiment per comparison), and make
sure this video's opening shape and closing line differ from the last two videos'.

1. **Research.** Use WebSearch/WebFetch to find 2-5 credible sources (studies, reviews, university pages). Note the exact findings you'll use and how strong the evidence is. If the idea can't be verified, tell the owner and pick the next one.
2. **Hook and title.** Write 5 hook options and 5 title options, each with a one-line reason. Ask the owner to pick or rewrite (one question). Also ask if they have a personal example or opinion to include. Add a `thumbnail` block (one big, high-contrast scene with a single subject, plus 3 text options of 2-4 words that tease the story without repeating the title); the pipeline makes all 3 versions.
3. **Script.** For cinematic videos (`"footage_source": "ai"`, the channel default), read docs/cinematic-playbook.md first and follow it: story shape, `world`, `cast` with `[name]` tokens, shot-type prefixes, graphics for numbers, `stock:` for timeless atmosphere, `music` cues, and the retention rules in section 8 (open loop in the first 30 seconds, a re-hook every 60-90 seconds, best beat held for the second half). Then run `python -m pipeline.preflight <slug>` and fix every serious shot note before producing. Write content/videos/<slug>/script.json following CLAUDE.md (format, writing rules, offer placement, several `visual` searches per segment so shots change every 2-3 seconds). Mark segments where a screen recording or diagram made by the owner would beat stock footage (`"visual_note": "..."`).
4. **Check.** Run `python -m pipeline.check <slug>` and fix every FAIL by rewriting, never by gaming the check. Re-run until PASS.
5. **Produce.** Run `python -m pipeline.produce <slug>`. If a segment finds no footage, change its visuals to simpler concrete nouns and rerun `python -m pipeline.footage <slug>` then `python -m pipeline.render <slug>`.
6. **Look.** Read REVIEW.md (voice clarity and any image still flagged after the automatic remakes), then preview.jpg and the frames in build/frames/, and check: captions readable and not covering anything important, footage relevant and sharp. Fix and re-render if not.
7. Tick the idea in content/ideas.md.

Finish with: slug, title, length, path to final.mp4, any warnings, and which segments would most improve with the owner's own visuals. Remind the owner to watch it and run /review. Do not upload.
