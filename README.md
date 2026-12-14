# Learn Smarter: YouTube channel workshop

A Claude Code project for a YouTube channel about science-backed studying, memory and productivity.
Claude researches and fact-checks, drafts scripts (you pick the hooks and titles), voices them,
finds footage, renders captioned videos and schedules uploads. You stay the creator: nothing goes
public until you approve it, and every long video points to one of your own products.

How it earns: each long video teaches one method and links to a free download (which collects an
email) or a paid product from your product factory. Shorts are trailers for the long videos. Ad
money comes later, once the channel joins the YouTube Partner Program (from 1 Feb 2027: 8,000
watch hours in 12 months or 20M Shorts views in 90 days for new channels).

## 1. Install on your laptop (one time, about 30 minutes)

You need Python 3.10+, FFmpeg, Git and Claude Code.

**Windows** (in PowerShell)
```
winget install Python.Python.3.12
winget install Gyan.FFmpeg
winget install Git.Git
```
**Mac**
```
brew install python ffmpeg git
```

Then, in this folder:
```
python -m venv .venv
# Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # Mac/Linux: cp .env.example .env
```

Test it (no keys needed): `python -m pipeline.produce sample-why-you-forget`.
The first run downloads the voice model (~310 MB) and the word-timing model (~150 MB). Then open
`content/videos/sample-why-you-forget/final.mp4`. Without a Pixabay key the shots are plain
backgrounds; that's expected.

**Back it up on GitHub (recommended):** create a *private* repository on github.com and push this
folder to it. Your keys, logins and video files are excluded by `.gitignore`. This gives you history,
backups, and lets you use Claude Code in the cloud for research and scripting later.

## 2. Keys and logins

**Pixabay (free footage):** sign up at pixabay.com, open https://pixabay.com/api/docs/ while logged in,
and copy the key into `.env` as `PIXABAY_API_KEY`.

**YouTube API (research and uploads):**
1. Go to https://console.cloud.google.com and create a project (e.g. "learn-smarter").
2. APIs & Services > Library: enable **YouTube Data API v3** and **YouTube Analytics API**.
3. Credentials > Create credentials > **API key**. Put it in `.env` as `YOUTUBE_API_KEY` (research only).
4. OAuth consent screen (Google Auth Platform): External, and add your channel's Google account as a **test user**.
5. Credentials > Create credentials > **OAuth client ID** > Desktop app. Download the JSON and save it
   in this folder as `client_secret.json`.
6. The first upload opens a browser to log in with the channel's account; `token.json` is saved.

**The 7-day login:** while the Google app is in "Testing" mode, Google expires the saved login after
7 days, so about once a week an upload will open the browser to log in again (the code handles this).
To stop that, fill in the app's Branding page, then press **Publish app** ("In production") on the
Audience page. A personal app usually doesn't need Google's verification: you'll see an "unverified
app" warning when you log in, which you can click through because it's your own app. If Google
won't let you publish, the weekly login is the fallback.

**Upload privacy note:** Google locks uploads from unverified API projects to private. Our uploads
are private-and-scheduled anyway. After your first upload, check YouTube Studio: if the video shows a
scheduled time, you're set. If it's stuck private, schedule it in Studio by hand (2 clicks) or submit
the free API compliance audit ([Quota and Compliance Audits](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits)).

Quota: uploads and searches each have their own bucket of 100 calls a day; everything else shares 10,000 units.

**Clickable links:** in YouTube Studio > Settings > Channel > Feature eligibility, turn on the
"advanced features" (a one-off phone check). Links in long-form descriptions and comments need it.

## 3. Voice: three options

Set `voice.engine` in `config/channel.yaml`:

| Engine | Cost | Notes |
| --- | --- | --- |
| `kokoro` | Free | Runs on your laptop. Decent; try voices `af_heart`, `bm_george`, `bf_emma`. |
| `elevenlabs` | From about $6 a month | Much more natural. Put `ELEVENLABS_API_KEY` in `.env` and a voice id in the config. Paid plans include a commercial licence. |
| `recorded` | A USB microphone | Your own voice: best for trust and for selling. Record the whole script into `content/videos/<slug>/audio/narration.wav` (or .m4a/.mp3); the pipeline measures the timing. |

Captions are timed to the actual voice word by word (faster-whisper, free, runs on your laptop).

## 4. Your products

List your offers in `config/products.yaml`: a free download (collects emails) and paid products,
each with its URL once it exists. Every long video names one offer; its link goes in the first line
of the description with a tracking tag (`utm_campaign=<video>`) so your store and email tool show
which video sent each sign-up or sale. Each week, copy those numbers into `data/sales.csv`.

Selling from South Africa: Stripe isn't available to South African businesses, so use a store that
handles payments for you. Gumroad pays out to South African bank accounts in rand. Lemon Squeezy is
closing (31 March 2027); avoid it.

## 5. Working with Claude (from this folder)

```
claude
```
| When | Command | You do |
| --- | --- | --- |
| Weekly | `/trends`, then `/ideas` | Pick the ideas that excite you; approve new product ideas for your factory |
| Weekly | `/make` (one long video) | Choose the hook and title, add a personal example, watch the result |
| Weekly | `/shorts` | Pick 2-3 Shorts cut from the long video |
| Each video | `/review` | Watch it; approve, reject or ask for edits |
| Each video | `/publish` | Pin the offer comment and set Shorts' related video in Studio |
| Weekly | `/weekly` | Fill in `data/sales.csv`, read 2 numbers from Studio, choose next week's experiment |

Want better visuals? Drop your own files into a video's `footage/` folder as `seg_03.mp4`,
`seg_03_b.png` and so on (screen recordings of your planner, simple diagrams, your desk). They
replace the stock footage for that shot. Optional: put music in `assets/music/` (YouTube Studio >
Audio Library is free) and short whoosh sounds in `assets/sfx/`.

Suggested pace for the first 3 months: one long video a week plus 3 Shorts cut from it. Quality and
learning per video matter far more than volume.

## 6. Claude Code in the cloud (later)

Start on your laptop. Once the workflow is steady, the cloud is good for `/trends`, `/ideas` and
script drafts (open the GitHub repo in Claude Code on the web). Rendering and uploading stay on the
laptop for now: the YouTube login needs a browser, Pixabay is blocked by the cloud's default network
settings until you allow it, and video files aren't stored in GitHub.

## Rules that keep the channel safe

See `CLAUDE.md`. In short: every video distinct and sourced, education not advice (no diagnosing,
no medication or supplements), honest offers, no other people's content, disclose realistic AI,
and you approve every upload.

## Folder map

```
CLAUDE.md               Claude's instructions and the channel rules
lessons.md              what you've learned works; Claude reads it before every script
config/channel.yaml     the channel bible: niche, series, cadence, voice, captions, footage
config/products.yaml    your offers (free downloads and paid products)
.claude/commands/       /trends /ideas /make /shorts /review /publish /weekly
pipeline/               Python steps (tts, align, footage, render, check, upload, stats, trends)
content/ideas.md        idea backlog
content/videos/<slug>/  one folder per video: script.json, audio, footage, final.mp4
data/sales.csv          sign-ups and sales per video (you fill this in weekly)
data/                   trend and stats exports
assets/                 fonts (Montserrat, OFL licence), music, sound effects
```
