# Process lessons

What we've learned about *making* the videos. lessons.md is for what the audience tells us (numbers);
this file is for production: what broke, what fixed it, and the rule that stops it happening again.
Read it before /make. Add a line every time something goes wrong or a fix works. Newest first per section.

## Launch day, 23 Dec 2026: what slipped and what now stops it
Every item had been "checked" by reading it over. The fix each time is something that fails by itself.
- Two of three long videos had no $19 link after being reported ready. The check looked at what was there, not at
  what should be. Now: `pipeline.golive` compares YouTube with script.json and products.yaml.
- "Read it just once" (video 2 and a Short): the source was listed and the scores right, but nobody compared that
  phrase with the study's method. Now: `claims.json`, one entry per factual line, or `pipeline.check` fails.
  When a line is wrong, search every Short cut from it.
- Automatic captions were wrong in video 1's first line, and were reported as "should be accurate" unseen.
  Now: `pipeline.captions` before launch, and golive fails without them.
- Pinned comments came 13 minutes late, and a "publish now" waited over 5: the thread was rendering.
  Now: the text is written before launch (`golive.json`), and launch steps belong to a thread that doesn't render.
- Two replies went out as the old channel: Zapier's default was still the old account and the direct tools ignore
  connection_id. Now: the default is the new channel. When an account changes, change the default the same day.
- "Shorts don't need thumbnails": said from memory. Now: rule 9 in CLAUDE.md.
- The owner got an old launch date because the change was agreed in one thread only. Now: dates are read from
  YouTube or script.json, and a changed date is passed to the coordinator in the same turn.
- Status checks every 15 to 60 seconds added to Kaggle's block. Now: animate.py asks every 10 minutes and
  stage.py every minute, 5 times at most; both stop at the first 429.
- The Monday review was paused on 19 Dec with everything else and nobody switched it back on. Rule: when pausing
  something, schedule or write down what turns it back on.
- `main` was nine days behind the working branch, so new threads read old rules. Rule: merge finished process
  changes into `main` the same week.

## Research and fact-checking
- 2026-12-14: Video 2 mixed numbers from two experiments in one study (Roediger & Karpicke 2006:
  5-minute numbers from Exp 1, 1-week numbers from Exp 2). Rule: when a paper has several experiments,
  take every number for a comparison from ONE experiment, and check it against the paper's own results,
  not a summary.
- 2026-12-14: Hooks and story lines carried unsourced specifics ("twenty guests", "more than most
  people read in a lifetime"). Rule: every number and comparison in the script, the hook included,
  must trace to a listed source. Dramatic phrasing is fine; invented specifics are not.
- 2026-12-14: Soft evolutionary "it had to, to survive" claims creep in as filler. Cut them unless a source says so.

## Script and structure
- 2026-12-14: All three launch scripts shared one shape (story, studies, steps, example, planner,
  honest notes, back to story, "Tonight..."). That is the "same template, topic swapped" pattern YouTube
  calls inauthentic. Rule: consecutive videos vary the opening shape (story cold open / the viewer's own
  moment / a startling number / a question) and the closing line. See playbook section 8.
- 2026-12-14: Remove lines that repeat a point the previous segment just made; repetition is where
  viewers leave.
- Chosen hooks stay under 16 words (check warns).

## Images
- 2026-12-15: Scene bleed. The cast reference portraits were made with the "world" text, which described a
  banquet full of guests, so every shot of that person copied the banquet (guests alive after the collapse,
  Simonides in an MRI lab, the scientist in a tunic). The modern world text named an MRI scanner, so it
  appeared in every modern shot. The picture check passed them. Fixes: portraits on an empty studio
  backdrop with era clothing only; world = era and look only, never scenes or props (playbook); the picture
  check now gets the narration and fails wrong location, wrong shot type and story-breaking extra people.
  Rule: after the first 10 images of a new video, look at a contact sheet before making the rest.
- 2026-12-15: Images were refused all morning although the dashboard showed 0 used today: on Dec 14 we went
  47% over the 10,000 free neurons (about 120 images at about 120 neurons each), and the overage blocked the
  next day too. Rule: the pipeline now stops itself at 70 images per rolling 24 hours (data/image_ledger.json).
  While images are blocked, run the animation, which needs no image quota.
- 2026-12-14: Preflight caught 27 serious prompt problems across 3 scripts (wrong era, readable text,
  vague subject) before any image was made. Always run preflight before images; it is free, images are not.
- Cloudflare free allowance: 10,000 neurons a day, about 80 images; our cap is 70 (error 4006 when spent).

## Voice
- Owner picked voice 27: Charon on gemini-3.1-flash-tts-preview with the documentary style line. No speed
  change (target_wpm 0) and no fallback voices, so every video sounds identical.
- Voice segments one after another, not in parallel, or the free tier rate-limits.

## Motion (Kaggle, LTX-Video)
- 2026-12-15: An automatic clip check (Gemini on the start, middle and end frames) now rejects warped or
  turned-around clips; on the 5 test clips it matched the owner's verdict exactly. Never judge a clip without frames.
- 2026-12-14: LTX ran out of memory on a 16 GB T4 at 768x448, 5 s. Fix in the kernel: VAE tiling,
  slicing and framewise decoding, 704x416, 4 s clips, cache cleared between jobs.
- About 9.5 minutes of GPU per 4-second clip; 30 free GPU hours a week. Animate about 10 key shots
  per video (openings, reveals, big actions); the rest get the depth camera move.
- Batch (API-pushed) runs can sit queued for hours; a live session in the browser editor got a GPU in
  about a minute. Stop the session when done to save hours, and cancel stale queued runs.
- 2026-12-14: A walking man turned around toward the camera and looked wrong (owner feedback).
  Rule: motion prompts keep people facing and moving the way the still shows; prefer small motions
  (breath, glance, gesture, cloth, fire, birds) over walking. Turning around is in the negative prompt.
- Motion prompts over 128 tokens were cut off; the kernel now allows 256.
- Downloading Kaggle output needs www.kaggleusercontent.com allowed in the environment.

## Free image route (Dec 15)
- Z-Image-Turbo on Kaggle's free T4 x2: load with device_map="balanced" (transformer on GPU 0, text encoder
  and VAE on GPU 1); 1280x720 runs out of memory, 1024x576 works at about 145 s an image. No daily cap.
- Z-Image has no negative prompt: "no other people, no candles" drew guests and candlesticks. Prompts for it
  go through `positive_only` (build(..., positive=True)): drop every "no ...", world = era and materials only.
- Gemini image models have 0 free API quota; Nano Banana is paid (about $0.04 an image).
- Wikimedia Commons refuses this cloud server (429) and changed its thumbnail sizes: fetch Commons art
  inside the Kaggle kernel with the API's iiurlwidth thumbnail, free licences only, credits saved.
- Standing rule (owner, Dec 15): if a Kaggle batch run sits QUEUED for more than about 10 minutes, don't wait:
  run the same notebook in a live session from the owner's Kaggle tab in Chrome (Run All), which gets a GPU
  within a minute, then save the outputs from there.
- Gemini TTS free tier is only 10 requests a day per model (resets midnight Pacific = 10 AM SAST). Never
  test or debug against it on a production day. A whole 8-minute script in one request returns no audio,
  and parts of about 300 words often stop with a false finishReason SAFETY. tts.py now reads parts of
  about 150 words (halves of 300), caches every part, and splits further only on a SAFETY stop: about
  9 requests for a 1,250-word script. Only part 1 of video 1 got voiced on Dec 15; the rest waits a day.
- First full Z-Image pass (video 1, 89 shots, 3.5 h): 74 good. Misses were era props drifting modern (wine
  glass, ballpoint pen, glass lamp, chairs) once negatives were removed, garbled card faces, and silhouettes
  rendered as lit portraits. Fix in the shot note, positively: name the period object ("a painted clay kylix",
  "a pointed bronze stylus"), say "a black silhouette ... bright light directly behind", show card backs.
- Video 2 first pass (Dec 15): the modern half came out as ~30 near-identical shots of the same student
  at a desk, in a classroom full of other students. Causes: shot notes leaned on [student] close-ups, and
  the "people in shot" test matched words inside the cast description ("university student") and "hand".
  Fixes: that test now ignores cast descriptions and hands; cast-only shots get "the only person in the
  scene"; and the modern shots were rewritten as details, places, backs and over-shoulders. Rule: in a
  teaching section, at most a third of shots show the character's face; vary place (desk, bedroom,
  kitchen table, library, walk) and scale (detail, medium, wide).
- Dec 16, video 3 pictures: a world line that lists people ("men in togas") put onlookers behind every Roman cast shot,
  and two-person shots were told "the only person in the scene". Rule: world items naming people/students/guests are
  kept only when the shot note itself has people; two named cast get "only these two people". Don't let a note word
  like "carved figures" or "teacher's chair" count as people. Apply text replacements once (a double replace corrupted
  the world line). A metaphor shot (forest path) must still fit the segment's world, or set a world for that segment.
- Dec 16, video 1 review: animated shots "jumping and glitching". Cause: a 4 s animated clip was cut into
  several shots in its segment and each shot restarted the clip at another offset, so it jumped back.
  Rule (render.py): an animated still plays once per segment, slowed up to 1.8x, then holds its last frame;
  if the segment is longer than that, the clip is followed by the still with a camera move. Check: count
  how often each .mp4 is used in plan_shots; every animated still should appear once.
- Dec 16, Shorts cut from a long narration: cutting on speech-to-text word edges clipped the last word of
  sentences (Whisper ends words early). Word edges can also be glued together. Rule (cutshort.py): cut in the longest real silence in the audio
  near each edge. Check: transcribe each Short's narration with faster-whisper and compare to the script.
- 2026-12-17: YouTube uploads go through Zapier (approved app, no private lock) with files served from a private Kaggle dataset via 3-day signed links. A Short's Related video and thumbnails still need channel verification. See docs/upload-zapier.md.
- 2026-12-17: Zapier throttled a 6th upload in one day ('throttled without retry'), twice, 15 min apart. Spread uploads: no more than about 4 a day; retry the next morning.
- 2026-12-18: the AI thumbnail scene for video 3 came out modern (shirt, pen, desk lamp) despite the Roman world. Check the scene before sending; an approved still from footage/ with the subject shifted to one side works well.
- 2026-12-18: in a vertical Short, the 3D parallax move warped a close-up face at the end of the shot (fine in the wide long video). Look at the last second of each face close-up in Shorts; switch it off per shot with "no_parallax": ["seg_03_b"] in script.json.
- 23 Dec: Kaggle's API answered 429 TooManyRequests for over a day. An unauthenticated call from this cloud server also got 429, while the same call from Wesley's home browser worked, so the limit is on the cloud server's shared internet address, not his account or key. Rules: keep Kaggle API calls few (no tight status loops); never retry a 429 in a loop; when Kaggle API is blocked, have Wesley drag final files into Studio and do the rest through Zapier.
- 24 Dec: `learned_from` was only a warning, so a script could skip the weekly brief. It is now a FAIL ("no data yet" is a valid
  answer), and the weekly report lists every video made ahead, so lessons reach the buffer and not only new scripts.
