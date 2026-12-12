# File formats

The code is the reference: `newsreel/manifest.py` (`init_edition`, `init_short`, `validate`). Summary:

## episode.json
- `run_date`, `coverage_date`, `edition_kind` (daily | weekly | explainer | special), `timezone`, `language` (delivery language), `window_start`/`window_end` (in the channel's time zone).
- `sources[]`: `id`, `url`, `publisher`, `title`, `published_at`, `accessed_at`, `screen_label`, optional `description_label`, `short_url`/`short_target`, `kind` (`primary` | `independent` | `context`), `type` (reference type), `undated_reason`, `reference_check` (manual check of a page that cannot be read automatically).
- `stories[]`: `id`, `kind` (news | repo | paper | tool | explainer | context), `event_key`, `event_date`, `date_status`, `date_evidence`, `source_ids`, `selection_reason`.
- `script_turns[]`: `id`, `story_ids`, `text` (caption), `voice_text`, `emotion`, `pause_after_ms`, `source_ids`, `scenes[]` (`type`, `at`/`on`/`beats` = spoken words, the type's fields). TTS writes `start` and `duration`.
- `youtube`: `title`, `title_variants[3]`, `pinned_comment`, `end_screen.video_id`, `tags`; after upload `video_id`, `url`, `scheduled_for`, `published_via`, `ab_test`.
- `thumbnail`, `thumbnail_variants[3]` (each with `hypothesis`), `thumbnail_published` (`mode` single | ab_test, `variants`, `files`, `sha256`, `hypotheses`, `set_at`, `via`, `winner`; written by `nr thumb-published` or the API upload), `outputs` (video, thumbnail, captions, description, qa, sources), `shorts[]`, `distribution_pending[]`, `substack` and `podcast.check` after publishing.

## short.json
The same `script_turns` format, plus `title`, `caption`, `cover`, `parent` ("../../episode.json"), `language`, `tiktok` (`caption`, `hashtags`; after posting `publish_id` or `url`, `scheduled_for`).

## script/dossier.json
One entry per news story (9 dimensions) and per repository (8), checked by `nr check-depth` ([script.md](script.md) §Depth). A dimension that could not be researched is `{"not_found": "what was searched and where"}`.

## Reports written by the checks
`script/references.json`, `script/natural-speech.json`, `script/voice-text.json`, `script/depth.json`, `audio/voice-check.json`, `video/scene-report.json`, `video/master.json`, `video/thumbnail-variants.json`.
