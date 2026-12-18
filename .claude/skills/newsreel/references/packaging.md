# Packaging: title, thumbnail and A/B test

Set these before the script: the script exists to pay off the promise.

## Title (`youtube.title` and `youtube.title_variants`)

- Within `editorial.title_chars` (30–50 characters by default), without a channel-name suffix.
- A searched term or a recognizable name at the start. One promise, true, that the video keeps in the first seconds.
- 3 variants with different angles (e.g. an action in the present, a result number, a consequence for the viewer), all true.

## Thumbnail (`thumbnail` and `thumbnail_variants`)

What the style follows (CTR v2, the market's practice for YouTube, TikTok, Reels and Facebook):

- **One recognizable subject, big.** The official photo of the story when the script uses one (from the company's own newsroom, press release or page, with its credit; never a news outlet's picture), otherwise the concrete object as a large icon. No small boxed symbol, no generic sparkles or shields.
- **1 to `editorial.thumbnail_max_words` huge words** that add to the title (never repeat it) and are concrete: a name, a number, a change the viewer feels ("PHOTOSHOP SEM IA", "LIMITE DE 2H"). Never abstract words a stranger cannot picture ("decisões reais", "sem hype"). One word goes in a coloured box: mark it `*like this*` in `lines`.
- **The channel's own identity**: the colours and fonts of `brand` in `config/channel.json`. A, B and C rotate `brand_dark` (the channel's background, with its radial light and glows), `brand_primary` (its main colour as the background) and `brand_accent` (its accent); words take whichever of its ink or background reads best, the boxed word its highlight. Fixed palettes (`punch_yellow`, `electric_blue`, `alert_red`, `neon_dark`, ...) exist only for a spec that names one. The words carry an outline.
- **Readable on a phone**: `nr thumbs` refuses a thumbnail whose words would be under about 10 px tall on the 168x94 preview (120 px at 1080), more than 2 lines, or contrast under 4.5, and records the measure as `legibility` in `video/thumbnail-variants.json`.
- **Only words from the story**: every word of 5+ letters on a thumbnail or cover must be in the story's own text (titles, summaries, script). Words a model invents ("NO CARTOL", "DIRETAS") are refused: the thumbnail takes the title's first words instead, the Short's cover asks the model once more and then wraps the title. An icon that does not exist is replaced by the first icon of the scenes.
- **The name says who**: thumbnail A and every Short cover carry the subject's name (a capitalized name of the headline, like PHOTOSHOP or INSTAGRAM), added in front without pushing out the number or the hook (it does not count toward the word limit), never an abbreviation ("PS"). A thumbnail still too long for a phone loses its longest other word.
- **All three pairs sell the same story**, the episode's main one (the first listed): three different stories make the test meaningless.
- **A, B and C test different images, not three wordings**: each has its own concept and palette. A is always the subject; B and C are `number` (one true number, the result), `versus` (two sides, `"LEFT|RIGHT"`) or `question` (the viewer's own doubt). A concept without its data falls back to the subject; a number is never made up.
- Bottom-right corner free (YouTube puts the duration there). No channel logo on the 16:9 thumbnail.

Fields: `thumbnail` has `lines` (1–2 lines), `support` (optional tiny line), `icon` and `archetype`. `thumbnail_variants`: 3 items (`id` A, B, C); A inherits `thumbnail`, B and C override `lines`, `icon`, `support`, `accent` or `archetype`, and each has its own `hypothesis`. Pair *i* (title *i* + thumbnail *i*) tells the same promise. `nr package` fills all of this from the writer's `concept`, `thumb_words`, `highlight`, `number` and `versus`.

The `archetype` spec (#80) comes from the closed taxonomy in `newsreel/archetypes.py`: `subject_hero`, `official_photo_hero` (`photo_file`, `credit`), `big_number_hero` (`number`), `versus_split` (`versus`), `question_hook`, and the older `control_generic`, `no_face_control`, `cited_company_logo` #76, `face_emotion` #77, `brand_name_text` #79, plus `layout`, `colour` and `composition`. The normalized spec, with `concept` (the thumbnail-bandit arm it feeds), is recorded in `video/thumbnail-variants.json` and in `thumbnail_published`, so metrics aggregate by archetype. A cited company's official logo is off by default: it needs `experiments.third_party_logo_opt_in: true` in `config/channel.json` and an existing official `logo_file`, otherwise generation refuses (trademark risk); `brand_name_text` is the lower-risk alternative. A face needs a consented/licensed `face_file` and a named `emotion`.

`nr thumbs <episode.json>` writes `deliverables/<stem>-thumb-A/B/C.png` (1920x1080), the `-mobile.png` previews (168x94) and the record `video/thumbnail-variants.json`. Look at the previews.

## Short, Reels and TikTok cover (`cover`)

`cover`: `lines` (the `*word*` box works here too), `icon` and optional `colour`. When a Short has no `cover` words, the packaging model writes 2 to 4 of them (the hook, never the whole title) with `packaging.cover_plan()`, in the app's Shorts run and in `nr cover`; without a model the title is wrapped in whole words, never cut inside one. Without an icon the cover takes the first icon of the Short's scenes. `nr cover` draws it at 1080x1920 in the same style, with the words and the object between y=300 and y=1440: inside the 3:4 crop the Instagram profile grid shows and away from the buttons, caption and top bar of TikTok, Reels and Shorts.

## A/B test on YouTube

One test per episode, **Title and thumbnail** mode, 3 paired options (step by step in [publish-youtube.md](publish-youtube.md)). YouTube picks by share of watch time. **Changing the title or thumbnail during the test ends it.** If the combined mode does not show up, use "Thumbnail only" and record it. Log the result per pair in [metrics.md](metrics.md) when the test ends.

## Pinned comment

`youtube.pinned_comment`: the same question the script asks at the end, open and easy to answer.
