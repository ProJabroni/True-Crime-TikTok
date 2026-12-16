# True Crime TikTok

Every day this repo makes a narrated true-crime video of over a minute from a Wikipedia
article and sends it to TikTok through Buffer. Everything runs on GitHub's free machines
and free services. No server, no credit card.

**How it works:** picks an unused, well-documented case from Wikipedia → writes a factual
script (Google Gemini, or Cloudflare as a backup) → makes one simple, minimalist comic-style picture per scene
(Cloudflare Workers AI) → narrates it (Google's Gemini voices, free tier) → adds captions and
slow zoom/pan motion (ffmpeg) → puts the video on GitHub Pages → queues it in Buffer, which
posts it to TikTok.

## Setup (all doable on a phone)

### 1. Free keys
- **Cloudflare** (pictures, required): sign up at dash.cloudflare.com. Then
  *My Profile → API Tokens → Create Token → "Workers AI" template → Continue → Create Token*
  and copy the token. Your **Account ID** is on the dashboard home page (account menu → Copy account ID).
- **Gemini** (script writer, recommended): aistudio.google.com → *Get API key → Create API key*.
- **Buffer** (posting): connect your TikTok account in Buffer, then create a key at
  publish.buffer.com/settings/api. In Buffer, make sure TikTok posts publish automatically
  (not as reminders), and set your posting times in the queue.

### 2. Add them to this repo
*Settings → Secrets and variables → Actions → New repository secret*, one at a time:

| Name | Value |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare account ID |
| `CLOUDFLARE_API_TOKEN` | Cloudflare token |
| `GEMINI_API_KEY` | Gemini key |
| `BUFFER_API_KEY` | Buffer key |

### 3. Turn on GitHub Pages
*Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `gh-pages`, `/ (root)` → Save.*

### 4. Test
*Actions → Daily true crime video → Run workflow*. Switch **Post to TikTok** off for a
first test. When it finishes (about 10 minutes), open the run and download **video** at the
bottom to watch it.

After that it runs by itself every day. GitHub's timer is often hours late, so it tries four
times a day; a try makes a video only when none is booked yet, and books it in Buffer for an
exact time: the next free 7pm New York (`post_hour_new_york`), one a day, never within 20 hours
of the last post (TikTok blocks posts that go out close together as spam).

**Who the stories are about** (`female_lead_share`): about 70% of cases are picked so a woman is at the
centre of the story (victim, suspect or investigator), judged from the article; the writer is told to
tell it through her. Mass shootings and attacks are skipped. Every single video has a clear beginning,
middle and end, and the opening question is about what the video answers, without giving it away.

**Which pictures show people**: almost every picture is a place or an object with nobody in it. One
picture shows the main character, while the narrator describes them, and if police come into the story
there can be one zoomed-out shot with small, distant officers. Nobody ever looks at the camera. Gemini's
look at each picture counts the people and checks where they face, and remakes it if it's wrong.

**Pictures** stay in the simple comic style: the style leads the picture prompt, and Gemini's look at
each picture also checks it isn't photo-like; if it is, it's remade.

**7pm tap-to-post** (`buffer_scheduling`): TikTok blocks many videos that apps post for you ("spam_risk"),
so each video is booked in Buffer as a reminder: at 7pm the Buffer app pings your phone; tap it, TikTok opens
with the video and caption, and you post it. Needs the Buffer app on your phone with notifications on.
`"automatic"` goes back to posting for you. To move already-booked or blocked posts to reminders, list
their Buffer post ids, in posting order, in `rebook-posts.txt` and commit.

**7pm Bark alert** (`bark_alert.py`): the free Bark iPhone app rings at 7pm New York (for 30 seconds,
even in Focus mode) when the night's video is ready. It's only the alarm: you post from the Buffer
notification or the Buffer app. At 8pm it rings again if Buffer says the post still isn't out. Setup: install Bark, copy the
key from the URL it shows (`https://api.day.app/YOURKEY/...`), save it as the `BARK_KEY` secret, then
edit `bark-test.txt` for a test push. Settings: `bark_level`, `bark_sound`, `bark_ring`.

**Remove booked posts**: list their Buffer post ids in `remove-posts.txt` and commit; their 7pm slots
are filled again by the next runs.

**Two-part cases** (`two_part_cases`): a long case (`two_part_min_chars`) is told as Part 1 and
Part 2 on two nights. Part 1 stops at the turning point and ends "Part two is tomorrow night.
Follow so you don't miss it."; the next run makes Part 2 from the saved script
(`state/pending-part2.json`), with the same people and setting. After a two-parter comes a
single case. If Part 1 never reached TikTok, its Part 2 is dropped.

**Make a real video right now** (it posts straight away): edit `post-now.txt`
(pencil icon, change anything, Commit). **Make a test video** (Buffer draft only): edit `test-run.txt`.

**When the free online services run out**, the video is still made: pictures come from a
comic-style generator (DreamShaper + LCM, CreativeML OpenRAIL-M) and narration from the Kokoro voice
model (Apache 2.0), both running on GitHub's machine. Slower and a bit simpler, but no daily limit.

## Changing things
Edit `config.json` (pencil icon on GitHub):
- `category_groups`: Wikipedia categories to pick cases from, by region (each region equally likely).
  Only murder cases in the United States or Europe are used (`murder_cases_only`, `us_and_europe_only`)
- `gemini_voice`: narrator voice. Good serious male voices: `Charon`, `Algenib` (gravelly), `Orus`,
  `Iapetus`, `Gacrux`; female: `Kore`, `Schedar`, `Achernar`. `gemini_voice_style` sets the delivery
- `scenes_min` / `scenes_max` and `words_min` / `words_max`: video length. 115–135 words in 6–8 scenes
  ≈ 65–75 seconds (short enough that people watch to the end, which is what TikTok rewards)
- `hook_on_screen`: shows the opening question in big letters in the middle of the screen while the
  narrator says it (`false` brings back the small title card, `show_title_card`)
- `extra_hashtags`: added to every post first (#truecrime #truecrimetok #coldcase), then 2–3 picked for
  the case, up to `max_hashtags`. Every caption ends with a question to get comments; if the writer
  forgets, one from `caption_questions` is added
- `cloudflare_voice`: narrator voice, e.g. `zeus`, `orion`, `arcas`, `apollo` (male) or `luna`, `athena`, `hera` (female)
- `buffer_mode`: `customScheduled` (the next free 7pm, the default), `addToQueue` (Buffer's queue) or `shareNow`
- `image_style`: the art style. Default is color comic book; for manga, copy the text of
  `image_style_manga_example` into `image_style`
- `sfx`: comic sound-effect words on screen (off: `false`)
- `text_retries`: pictures are checked for lettering and remade up to this many times
- `music` / `music_volume`: low, ominous background music, made fresh for every video by
  `music.py` (original, so nothing to license); it dips automatically while the narrator speaks

The script writer defines the key people in each story once (look, age, era clothing) and
every picture reuses that description, so the same characters appear throughout. It also records
where and when the case happened, and every picture is drawn in that country and era (local
architecture, transport, police uniforms, courtrooms; horse-drawn carriages before about 1900),
with at most one person per picture. Every picture is checked for lettering by OCR and by Gemini's
vision (which also spots garbled letters); it is remade up to 3 times and anything left is painted out.

Editing `check-buffer.txt` also writes `state/analytics.md`: views, likes, watch time and more for
every posted video, straight from Buffer.

**If a video was made but not posted** (for example, Buffer's API key expired: Buffer keys last 30 days
unless you pick a longer time when you make one): make a new key at publish.buffer.com/settings/api
(choose 1 year), paste it into the `BUFFER_API_KEY` secret, then edit `post-latest.txt` (change any
character and commit). That sends the latest video to Buffer without making a new one.

`state/history.json` lists every video made; `state/used.json` stops cases repeating.

## Please keep in mind
These are real people. The script writer is told to stick to the article's facts, use
"alleged" for anyone not convicted, and avoid gore, but AI can still get things wrong.
Check your Buffer queue now and then, and delete anything that looks off. TikTok requires
AI-generated content to be labeled; the workflow asks Buffer to set that label.
Wikipedia text is CC BY-SA, so every caption credits the article.
