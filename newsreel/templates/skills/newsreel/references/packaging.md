# Packaging: title, thumbnail and A/B test

Set these before the script: the script exists to pay off the promise.

## Title (`youtube.title` and `youtube.title_variants`)

- Within `editorial.title_chars` (30–50 characters by default), without a channel-name suffix.
- A searched term or a recognizable name at the start. One promise, true, that the video keeps in the first seconds.
- 3 variants with different angles (e.g. an action in the present, a result number, a consequence for the viewer), all true.
- **Built as a question, a duel or a number** (`title_pattern`: "Por que...?", "Adobe x designers", "7 ferramentas..."); `nr package` records each option's `pattern` and lists an option that is none of them.
- **Proven in the first 5 seconds** (#205): every title option shares a word with what the first 5 s say or show (the turns that start before 5 s and their on-screen text; `checks.promise_problems`, run by `nr validate`). A title the cold open does not pay off is bait: reword it with the opening's own words, or drop it. `nr package` records `proven` per option. `editorial.title_proof` decides how they count: `auto` (default) follows who approves (`checks.gate`): when the channel publishes without a person (`schedule.approve_before_publishing: false`) a problem is listed and the edition goes on; otherwise it stops and waits for a person, who fixes the edition or accepts it for this edition ("Accept and go on" in the app, or `nr make --resume <episode.json> --accept-checks`, which records `review.accepted_checks`; the edition's Shorts inherit it); `warn` always lists them under `warnings` of `nr validate` and `nr package` (an unproven title, a cover without the title's hook and a title that is not a question, a duel or a number); `block` makes them errors.

## Thumbnail (`thumbnail` and `thumbnail_variants`)

What the style follows (CTR v2, the market's practice for YouTube, TikTok, Reels and Facebook):

- **One recognizable subject, big.** The official photo of the story when the script uses one (from the company's own newsroom, press release or page, with its credit; never a news outlet's picture), otherwise the concrete object as a large icon. No small boxed symbol, no generic sparkles or shields.
- **1 to `editorial.thumbnail_max_words` huge words** that add to the title (never repeat it) and are concrete: a name, a number, a change the viewer feels ("PHOTOSHOP SEM IA", "LIMITE DE 2H"). Never abstract words a stranger cannot picture ("decisões reais", "sem hype"). One word goes in a coloured box: mark it `*like this*` in `lines`.
- **The channel's own identity**: the colours and fonts of `brand` in `config/channel.json`. A, B and C rotate `brand_dark` (the channel's background, with its radial light and glows), `brand_primary` (its main colour as the background) and `brand_accent` (its accent); words take whichever of its ink or background reads best, the boxed word its highlight. Fixed palettes (`punch_yellow`, `electric_blue`, `alert_red`, `neon_dark`, ...) exist only for a spec that names one. The words carry an outline.
- **Readable on a phone**: `nr thumbs` refuses a thumbnail whose words would be under about 10 px tall on the 168x94 preview (120 px at 1080), more than 2 lines, or contrast under 4.5, and records the measure as `legibility` in `video/thumbnail-variants.json`.
- **Only words from the story**: every word of 5+ letters on a thumbnail or cover must be in the story's own text (titles, summaries, script). Words a model invents ("NO CARTOL", "DIRETAS") are refused: the thumbnail takes the title's first words instead, the Short's cover asks the model once more and then wraps the title. An icon that does not exist is replaced by the first icon of the scenes.
- **The name says who**: thumbnail A and every Short cover carry the subject's name (a capitalized name of the headline, like PHOTOSHOP or INSTAGRAM), added in front without pushing out the number or the hook (it does not count toward the word limit), never an abbreviation ("PS"). A thumbnail still too long for a phone loses its longest other word.
- **All three pairs sell the same story**, the episode's main one (the first listed): three different stories make the test meaningless.
- **A, B and C test different images, not three wordings**: each has its own concept and palette. Which three depends on `editorial.thumbnail_set`:
  - `hook` (default, #205): the three come from the cold open. **A `paradox`**: two words in tension, both said or shown in the first seconds (`"PROVADA|ILEGÍVEL"`), one per line with the turn in the box, beside the one hero object (the official photo when there is one). **B `number`**: one true number the edition states, big, with its object beside it. **C `evidence`**: the official photo the opening shows, big, with the region that proves the promise ringed (the scene's or the story photo's `region` `"x,y,w,h"` in fractions of the image, else the faces the vision pack found; without one the photo is shown whole, never a guessed spot) and 1 to 3 words.
  - `classic`: A is always the subject (with its name); B and C are `number`, `versus` (two sides, `"LEFT|RIGHT"`) or `question` (the viewer's own doubt).
  A concept without its proof falls back to the subject: paradox words the opening does not say, a number the edition never writes (it is never made up), no official photo with its credit.
- **Legible at 10 % size, measured**: after drawing, `nr thumbs` scales each thumbnail to 192x108 (a thumbnail in a phone's feed) and looks for its words on the pixels with the edit check's text measurement (#179): the tallest words at least 7 px, every line that tall with contrast 4.5:1 or more. A variant that fails is refused; the result is `legibility_10` in `video/thumbnail-variants.json`.
- **Official media only** (#194): a photo or face on a thumbnail must be one of the edition's official media with its credit (a story's `photo` from the company's own page, or a photo the script shows with `credit`), or the channel's own image under `brand/`. Anything else is refused.
- **Type**: the brand's display and body fonts (`art.type_system()`); the kinetic type (#187) plugs in there, so thumbnails and on-screen titles share one type.
- Bottom-right corner free (YouTube puts the duration there). No channel logo on the 16:9 thumbnail.

Fields: `thumbnail` has `lines` (1–2 lines), `support` (optional tiny line), `icon` and `archetype`. `thumbnail_variants`: 3 items (`id` A, B, C); A inherits `thumbnail`, B and C override `lines`, `icon`, `support`, `accent` or `archetype`, and each has its own `hypothesis`. Pair *i* (title *i* + thumbnail *i*) tells the same promise. `nr package` fills all of this from the writer's `concept`, `thumb_words`, `highlight`, `number` and `versus`.

The `archetype` spec (#80) comes from the closed taxonomy in `newsreel/archetypes.py`: `subject_hero`, `official_photo_hero` (`photo_file`, `credit`), `big_number_hero` (`number`), `versus_split` (`versus`), `question_hook`, `paradox_hero` (`paradox`), `evidence_frame` (`photo_file`, `credit`, optional `region`), and the older `control_generic`, `no_face_control`, `cited_company_logo` #76, `face_emotion` #77, `brand_name_text` #79, plus `layout`, `colour` and `composition`. The normalized spec, with `concept` (the thumbnail-bandit arm it feeds), is recorded in `video/thumbnail-variants.json` and in `thumbnail_published`, so metrics aggregate by archetype. A cited company's official logo is off by default: it needs `experiments.third_party_logo_opt_in: true` in `config/channel.json` and an existing official `logo_file`, otherwise generation refuses (trademark risk); `brand_name_text` is the lower-risk alternative. A face needs a consented/licensed `face_file` and a named `emotion`.

`nr thumbs <episode.json>` writes `deliverables/<stem>-thumb-A/B/C.png` (1920x1080), the `-mobile.png` previews (168x94) and the record `video/thumbnail-variants.json`. Look at the previews.

What shipped is measured, not taste: `thumbnail_published` pairs each variant with its title, the title's pattern and the thumbnail's concept (`titles`, `patterns`, `concepts`), and `nr retention --all` groups click-through and 30 s retention by them ([metrics.md](metrics.md) §Retention by shot).

## Short, Reels and TikTok cover (`cover`)

`cover`: `lines` (the `*word*` box works here too), `icon` and optional `colour`. When a Short has no `cover` words, the packaging model writes 2 to 4 of them (the hook, never the whole title) with `packaging.cover_plan()`, in the app's Shorts run and in `nr cover`; without a model the title is wrapped in whole words, never cut inside one. Without an icon the cover takes the first icon of the Short's scenes. `nr cover` draws it at 1080x1920 in the same style, with the words and the object between y=300 and y=1440: inside the 3:4 crop the Instagram profile grid shows and away from the buttons, caption and top bar of TikTok, Reels and Shorts. The cover is the Short's first frame in the feed and is read muted: its words share a word with the title (`checks.cover_problems`, run by `nr validate`), and `nr cover` measures the drawn cover (legible at 10 %, no text under the platforms' masks, the edit check's Short safe areas) and refuses one that fails.

## A/B test on YouTube

One test per episode, **Title and thumbnail** mode, 3 paired options (step by step in [publish-youtube.md](publish-youtube.md)). YouTube picks by share of watch time. **Changing the title or thumbnail during the test ends it.** If the combined mode does not show up, use "Thumbnail only" and record it. Log the result per pair in [metrics.md](metrics.md) when the test ends.

## Pinned comment

`youtube.pinned_comment`: the same question the script asks at the end, open and easy to answer.
