# Setting up a new channel from the kit

For Claude. Work through these steps in order with the owner. Steps marked **owner** need them
(accounts, picks, products); do everything else yourself and ask for picks on decision cards, one
question at a time, with a recommendation. Tick each step here as it's done and commit.

The production machine (pipeline, playbook, process lessons) is already proven. Don't rebuild it.
What's new is the niche, the look, the voice and the offers.

## 1. Pick the niche and the theme
- [ ] Research 3 niche/theme options. For each: who watches, what they search for (5-8 real search
  phrases), 3-5 small channels (under 200k subscribers) with recent outlier videos, what a free lead
  magnet and a paid product could be, and how well it can be shown with AI stills, stock clips and
  drawn graphics. Prefer evergreen topics with a story angle and a teachable takeaway.
- [ ] Rule out: advice niches (medical, financial, legal), anything aimed at children, anything that
  can only be shown with other people's footage, and "list of facts" formats that look mass-produced.
- [ ] Give each option 10 video ideas. **Owner** picks one. Write the ideas into `content/ideas.md`.

## 2. Write the channel bible
- [ ] Fill the `channel` section of `config/channel.yaml` (name ideas go to the owner as 5 options),
  plus `trends.youtube_keywords`, `upload.default_tags`, `upload.category_id`, `description.footer`.
- [ ] Replace the `<<...>>` placeholders in `CLAUDE.md`. Adapt rules 2 and 3 to the niche: which
  sources count, which topics need a professional and get skipped.
- [ ] Adapt the banned-word patterns at the top of `pipeline/check.py` to the niche's risky topics.
- [ ] Adapt `docs/cinematic-playbook.md` sections 1 (story shape), 2 (`world` examples) and 5 (music
  moods) to the niche. Keep the rules; change the examples.

## 3. Set the look (once, for the whole channel)
- [ ] Write `ai_images.style` in channel.yaml: one line for lighting, colour grade, lens and film look.
- [ ] Make a 10-picture test sheet from 3 sample shot notes and show the **owner**. Adjust until they like it.
- [ ] Channel name, handle, description and avatar and banner prompts in `docs/channel-description.md`
  and `docs/brand-image-prompts.md`. Make the avatar and banner pictures.

## 4. Pick the narrator voice
- [ ] Make 8-16 short samples of the same 30-second paragraph (free Gemini voices with different style
  lines, plus a few ElevenLabs if the owner will pay). Publish one page with play buttons.
- [ ] **Owner** picks by number. Pick a voice that differs from the owner's other channels, so the
  channels don't sound alike. Set `voice.gemini_voice`, `gemini_style` and `target_wpm`; no fallback
  models (another model changes the voice).

## 5. Make the music
- [ ] Choose 3 moods that fit the niche and make them: `python -m pipeline.music "<mood prompt>" <name>`.
  Update the mood names in the playbook's music section.

## 6. Accounts and keys (**owner**, about 30 minutes)
Use a separate Google account for this channel; it keeps the YouTube channel, Kaggle, Gemini and
Cloudflare allowances separate from the other channels.
- [ ] Google account, then a YouTube channel on it. Verify the channel by phone in YouTube Studio
  (unlocks custom thumbnails, clickable links and a Short's Related video).
- [ ] Kaggle (sign in with that Google account): verify phone, then Settings > API > Create New Token.
- [ ] Gemini API key (aistudio.google.com > Get API key).
- [ ] Cloudflare (free): account ID and a Workers AI API token.
- [ ] Pixabay (free): API key.
- [ ] Add the keys as environment variables in Project settings > environment (names in `.env.example`),
  never in chat. Allow these hosts in the environment's network settings: pixabay.com, cdn.pixabay.com,
  kaggle.com, www.kaggle.com, api.kaggle.com, www.kaggleusercontent.com, api.cloudflare.com,
  commons.wikimedia.org, upload.wikimedia.org, huggingface.co, cdn-lfs.huggingface.co,
  cas-bridge.xethub.hf.co, cas-server.xethub.hf.co, us.aws.cdn.hf.co, api.elevenlabs.io (if used).
- [ ] Zapier: connect this channel's YouTube account (a second Zapier account if the free 100 tasks a
  month are already used by another channel). Test with one private upload of a short clip.

## 7. Products (**owner** makes them)
- [ ] Owner makes the free lead magnet and the paid product. Record them in `config/products.yaml`
  with their URLs (Gumroad or similar), and connect the email tool.

## 8. Test, then the first three videos
- [ ] One 60-second test video end to end. Owner gives feedback on voice, look and music.
  Change the process (config, playbook, code), not just this video.
- [ ] Make the first 3 long videos back to back with `/make`, without hand-fixing. Fix the process from
  what went wrong across all three and log each fix in `docs/process-lessons.md`.
- [ ] Owner approves with `/review`; upload through `docs/upload-zapier.md`; cut 3 Shorts per video
  with `pipeline/cutshort.py` and schedule them.

## 9. Weekly rhythm (scheduled tasks)
- [ ] Ask the owner, then create two scheduled tasks in this project, in the owner's time zone:
  - **Weekly channel review** (Monday morning): stats per video and Short through Zapier YouTube
    reports, comments, sales and sign-ups; one experiment; proposed lessons; rank the next 3 topics.
    Short report; changes of direction or new products go on a decision card.
  - **Weekly production** (Tuesday morning): make the long video for Saturday a week out; topic pick
    from the owner early, one approval by Thursday; voice when the free voice quota resets; upload
    after approval; 3 Shorts on alternate days.
- [ ] Stagger the times against the owner's other channels so free quotas don't collide.
