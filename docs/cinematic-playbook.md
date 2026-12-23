# Cinematic playbook: how to write a script that comes out right first time

Read this before writing any script with `"footage_source": "ai"`. The pipeline does the heavy lifting
(cast portraits, prompt building, image checks, music, parallax), but it can only be as good as the
script. Free limits are tight (about 60 AI images and about 10 top-quality voice takes a day), so every
prompt has to land on the first try.

## 1. Story shape (documentary storytelling, not a lecture)

1. **Cold open in a scene (0:00-0:30).** Drop the viewer into a specific moment: a place, a person, a
   problem. No greeting, no "in this video". End the opening on a question the video will answer.
2. **Stakes.** Why it mattered then, and why it matters to the viewer now.
3. **The turn.** The surprising discovery, experiment or decision. Slow down here.
4. **The method.** What the viewer can do with it, in clear steps (graphics for numbers and steps).
5. **Payoff and next step.** Answer the opening question, give one action, point to the next video.

Short sentences. One idea per segment. Every claim sourced (see CLAUDE.md).

## 2. World and cast (consistency)

- `"world"`: one line that fixes the ERA and LOOK for every image, plus what must never appear:
  materials, light, clothing, and the "no ..." list. Never describe a scene, people doing things, or
  props: whatever the world names gets painted into every shot (Dec 2026: "guests recline on couches"
  put living guests in the rubble after the collapse; "MRI scanner" put a scanner in the library).
  Rooms, crowds and objects belong in each shot's own note.
  Good: `"Ancient Greece, about 500 BC: marble and limestone architecture, bronze oil lamps, people in
  plain wool tunics and robes with sandals; no chairs, glasses, candles in candlesticks or modern objects"`.
- When the story changes era or place, set `"world"` on that segment; it holds until changed again.
- `"cast"`: every person who appears in more than one shot, including unnamed ones ("the student").
  One line each: age, build, face, hair, the clothes they always wear, one distinctive detail.
  Use `[name]` in visual notes. The pipeline makes one reference portrait per cast member and sends it
  with every shot they are in, so their face and clothes stay the same.
- Never write "the same man as before": add him to the cast instead.

## 3. Writing visual notes (image prompts)

Format: `"<shot>: <what the camera sees>"`. Shots: `extreme-wide`, `wide`, `medium`, `close-up`,
`detail`, `aerial`, `low-angle`, `over-shoulder`, `silhouette`.

- Describe a photograph, not an idea: subject + action + place + light. "close-up: [simonides] with
  his eyes closed, dust drifting past, warm low sun on his face" beats "Simonides remembers".
- **Art direction: show less face, more world.** AI looks most fake on faces, crowds and hands doing
  things, and most real on objects, places, light and silhouettes. Per video aim for at most about a
  third of shots with a visible face, and never a crowd of faces closer than a wide shot. Tell the story
  with details (a hand on a wax tablet, a cup tipping, dust in a beam of light), places (an empty hall,
  a doorway at night), silhouettes and backs, over-shoulder shots, and the one character in close-up
  only at the big emotional beats. Every face shot should earn its place.
- One main subject per image. Crowds only in wide or aerial shots, small and out of focus.
- Name the light every time (dawn, torchlight, cold blue night, golden hour). It carries the mood.
- No words in the picture: no signs, screens with text, books open to readable pages, labels.
  Put words in an `on_screen` label or a graphic instead.
- Abstract ideas become concrete symbols: memory = a glowing path through a familiar house;
  forgetting = footprints fading in sand.
- Facts and numbers are drawn graphics (`{"graphic": "number", ...}`), not AI images. They are free,
  exact and readable.
- Real places, objects and old artworks can come from Wikimedia Commons (free licences only; credited
  automatically): `"commons: Temple of Poseidon Sounion"`, `"commons: ancient Greek symposium fresco"`,
  add " video" at the end for film. Wikimedia sometimes rate-limits cloud servers; a miss is skipped
  and logged, so keep these to a few key shots.
- Generic atmosphere can be a real video clip: `"stock: candle flame dark"`, `"stock: ocean waves
  sunrise"`. Keep stock to things that have no era (fire, water, sky, dust, hands writing).
- Every real clip must look like it belongs in the same film. AI checks each candidate's frame against
  the shot and the film's look (cinematic, moody, warm light) and rejects screens, text, modern people
  in a historical story, and bright corporate or home-video clips; a shot with no fitting clip becomes
  an AI image. When in doubt, use an AI image: a consistent look beats "real" footage that feels random.

## 4. Rhythm and budget

- About one new image every 4-6 seconds of narration; the camera moves on each (3D parallax), and
  shots dissolve into each other.
- Vary the framing like an editor: establish (wide) -> people (medium) -> emotion (close-up) -> detail.
  Never two of the same shot type in a row.
- Mix for a 10-minute video: about 100 shots = roughly 70 AI images (animated into real motion on
  Kaggle's free GPUs, see `pipeline/animate.py`) + 15 real clips or photos (Pixabay `stock:`, Wikimedia
  `commons:`) + 15 graphics. Use real footage only where it clearly fits the line and the look:
  landscapes, ruins, nature, fire, water, hands at work.
  If the script needs more AI images than the day's free limit, the footage step stops cleanly and
  continues the next day where it left off.

## 5. Music

One track per video, set once with `"music"` on the script, picked to fit the whole story:
`suspense` (mysteries, danger, unsolved questions), `epic-ancient` (history and grandeur),
`inspiring` (methods, progress, discovery). Switch only when the story truly changes tone for a
long stretch (for example a dark first half and a hopeful method section), at most once per video,
by putting `"music"` on the segment where it turns. Music sits softly under the voice; it should be
felt, not noticed. Make a new track with `python -m pipeline.music "<mood>" <name>`.

## Voice

The narrator is calm and natural, like telling a true story to one person: relaxed, conversational,
steady pace, never theatrical. Tension comes from the writing (short sentences, a question held
back), not from acting. Don't add dramatic punctuation ("...", "!") to push the voice.

## 6. Before producing

- Run `python -m pipeline.preflight <slug>` (produce runs it too): a free AI review of every new shot
  note that flags wrong-era objects, vague notes, text inside images, recurring people without a
  `[name]`, and busy shots, with a suggested rewrite. Fix the serious ones before any image is made.

- Every cast member has a description and appears as `[name]`.
- `world` is set, with the "never show" list.
- No two neighbouring shots share a shot type.
- Numbers and steps are graphics.
- Then run `python -m pipeline.produce <slug>` and read `REVIEW.md`: it lists the voice clarity and
  any image the automatic check still flags after two remakes. Fix only those.

## 7. Titles and hooks (from 2026 title and retention data)

- Titles 30-50 characters, main search keyword in the first 40% ("How to Remember Anything...").
  Curiosity, warning ("Stop...") and age ("2,500-Year-Old") frames beat plain how-to titles.
  No ALL CAPS in titles; a short bracket is fine. Sources: AIR Media-Tech study of 18,080 channels,
  vidIQ study of 4M+ videos (both 2026, correlational).
- The opening must match the title and thumbnail, start mid-scene, and state the payoff within
  15 seconds ("The trick he used that night can help you remember almost anything."). Most drop-off
  happens in the first 30 seconds (vidIQ retention guide).
- Thumbnail text: 2-4 words that add to the title, never repeat it.

## 8. Keep them watching (retention)

The click is earned by the title and thumbnail; the watch time is earned minute by minute.

- **Open loop in the first 30 seconds.** Raise one question the video answers only near the end
  ("How did he name every body?"). Pay it off; never leave it hanging.
- **Re-hook every 60-90 seconds.** At each chapter change, one line that pulls forward: a question,
  a "but here's the problem", a surprising number, or a promise of what comes next ("The second part
  is the one most people skip."). Write these as their own short segments.
- **Hold the best for later.** Put the most surprising study or story beat in the second half, and
  tease it early ("The brain scans told a stranger story. We'll get there.").
- **Concrete over abstract.** Names, places, numbers and one person to follow beat general claims.
- **Change something every 2-3 seconds on screen** (new shot, graphic or camera move) and vary
  the shot types; a long still on a long sentence is where people leave.
- **Vary the shape between videos.** Don't open the same way twice in a row: rotate a story cold
  open, the viewer's own moment ("You understood it while reading..."), a startling number, or a
  question. Vary the closing line too. Same template with topics swapped reads as mass-produced.
- **No dead air at the end.** Close fast: the payoff, the one action, the next video. No recap of
  everything just said.
- **Shorts:** the first line must make sense with the sound off as on-screen text, and the loop
  point (last line into first) should feel natural.
