# Packaging: title, thumbnail and A/B test

Set these before the script: the script exists to pay off the promise.

## Title (`youtube.title` and `youtube.title_variants`)

- Within `editorial.title_chars` (30–50 characters by default), without a channel-name suffix.
- A searched term or a recognizable name at the start. One promise, true, that the video keeps in the first seconds.
- 3 variants with different angles (e.g. an action in the present, a result number, a consequence for the viewer), all true.

## Thumbnail (`thumbnail` and `thumbnail_variants`)

- Up to `editorial.thumbnail_max_words` words that **complete** the title (do not repeat it), one big object (icon), no logo, bottom-right corner free.
- `thumbnail`: `lines` (1–3 lines; the last one in the highlight color), `support` (optional small line), `icon`.
- `thumbnail_variants`: 3 items (`id` A, B, C). A is the control (inherits `thumbnail`); B and C override `lines`, `icon`, `support` or `accent`. Each has its own `hypothesis`, and pair *i* (title *i* + thumbnail *i*) tells the same promise.
- `nr thumbs <episode.json>` writes `deliverables/<stem>-thumb-A/B/C.png` (1920x1080), the `-mobile.png` previews (168x94) and the record `video/thumbnail-variants.json`. Look at the previews: they must be readable on a phone.

## A/B test on YouTube

One test per episode, **Title and thumbnail** mode, 3 paired options (step by step in [publish-youtube.md](publish-youtube.md)). YouTube picks by share of watch time. **Changing the title or thumbnail during the test ends it.** If the combined mode does not show up, use "Thumbnail only" and record it. Log the result per pair in [metrics.md](metrics.md) when the test ends.

## Pinned comment

`youtube.pinned_comment`: the same question the script asks at the end, open and easy to answer.
