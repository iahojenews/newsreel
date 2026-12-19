# File formats

The code is the reference: `newsreel/manifest.py` (`init_edition`, `init_short`, `validate`). Summary:

## episode.json
- `run_date`, `coverage_date`, `edition_kind` (daily | weekly | explainer | special), `timezone`, `language` (delivery language), `window_start`/`window_end` (in the channel's time zone).
- `sources[]`: `id`, `url`, `publisher`, `title`, `published_at`, `accessed_at`, `screen_label`, optional `description_label`, `short_url`/`short_target`, `kind` (`primary` | `independent` | `context`), `type` (reference type), `undated_reason`, `reference_check` (manual check of a page that cannot be read automatically).
- `stories[]`: `id`, `kind` (news | repo | paper | tool | explainer | context), `event_key`, `event_date`, `date_status`, `date_evidence`, `source_ids`, `selection_reason`.
- `script_draft` (hybrid mode): `by`, `at`, `script_turns`, `checks`; a model's draft that Claude reviews into `script_turns`. `llm_runs[]`: each LLM call outside Claude Code (`step`, `provider`, `model`, `seconds`, tokens, `usd`) and each review (`iterations`, `changed_share`); `cost-report` adds them. `script/judge.json`: the judge's verdict per turn (advisory).
- `script_turns[]`: `id`, `story_ids`, `text` (caption), `voice_text`, `emotion`, `pause_after_ms`, `source_ids`, `scenes[]` (`type`, `at`/`on`/`beats` = spoken words, the type's fields), optional `part` (`hook`, `stakes`, `loop`, `identification`: which part of the opening the turn is; `rehook`, `payoff`: the edit plan's re-hook card and payoff section). TTS writes `start` and `duration`.
- `youtube`: `title`, `title_variants[3]`, `pinned_comment`, `end_screen.video_id`, `tags`; after upload `video_id`, `url`, `scheduled_for`, `published_via`, `ab_test`.
- `thumbnail`, `thumbnail_variants[3]` (each with `hypothesis`), `title_options[3]` (`id`, `title`, `hypothesis`, `pattern` question | duel | number | statement, `concept` of the paired thumbnail, `proven` in the first 5 s), `thumbnail_published` (`mode` single | ab_test, `variants`, `files`, `sha256`, `hypotheses`, `archetypes`, `titles`, `patterns`, `concepts`, `title`, `set_at`, `via`, `winner`; written by `nr thumb-published` or the API upload), `outputs` (video, thumbnail, captions, description, qa, sources), `shorts[]`, `distribution_pending[]`, `substack` and `podcast.check` after publishing.

## short.json
The same `script_turns` format, plus `title`, `caption`, `cover`, `parent` ("../../episode.json"), `language`, `tiktok` (`caption`, `hashtags`; after posting `publish_id` or `url`, `scheduled_for`), optional `ai_generated` (the AI label, default `distribution.ai_generated`), and one object per social platform (`threads`, `instagram`, `facebook`, `bluesky`, `x`, `linkedin`): optional `text` written by hand; after posting `post_id`, `url`, `text`, `ai_generated`, `published_at` (X adds `reply_id` and `write_calls`).

## script/dossier.json
One entry per news story (9 dimensions) and per repository (8), checked by `nr check-depth` ([script.md](script.md) §Depth). A dimension that could not be researched is `{"not_found": "what was searched and where"}`.

## video/shots.json
The shot list (`make.direct()`, `newsreel/director.py`; the build follows it, [scenes.md](scenes.md) §The shot list). `version`, `format`, `script` (hash of the turns' text: a changed script asks for a new list), `timed` (true when planned on the measured voice), `planned` (hash of the shots as planned: a list that no longer matches it was edited by a person and is kept), `subjects` and `shots`:
- `subjects.<story id>`: `id`, `story`, `kind` (`media`, `repo`, `company`, `product`, `number`), `name`, `icon`, `label`, optional `value` (key number), `repo`, `image`/`video`/`credit` (official media), `keywords` (what counts as naming it on screen).
- `shots[]`, in time order: `id` (`<turn>.<n>`), `turn`, `from_word` (the spoken words where it starts; null = the turn's start), `to_word` (its last word inside the turn, informative), `story`, `subject` (the subject's id when the shot shows it, else null), `size` (`wide`, `medium`, `close`, `insert`, `full-type`, `evidence`, `media`), `kind` (the scene kind used as the view), `mode` (`object`, `type`, `media`, `chart`, `hero`), `camera` (`static`, `push-in`), `transition` (`cut`, `wipe` at a story change in the episode, `inset`, `reframe`), `beat` (`establish`, `show`, `detail`, `conclude`), `start`/`end` (seconds, planned; informative), and either `scene` (the scene's own fields: `title`, `items`, `on`, ...) or `"reframe": true` (the same scene goes on, cut to `size`).

## Reports written by the checks
`script/references.json`, `script/natural-speech.json`, `script/voice-text.json`, `script/depth.json`, `audio/voice-check.json`, `video/scene-report.json` (`first_motion`: seconds to the first move on screen; `opening`: the scenes of the first 30 s; `shots`: each realized shot with `t`, `kind`, `size`, `story`, `shot`; `shot_stats`: `shots`, `median`, `median_opening` (first 15 s) and `median_body` shot length; `directed`: built from a shot list), `video/project/sound-log.json` (every sound and its cause, [scenes.md](scenes.md) §Sound), `video/mix-check.json`, `video/master.json`, `video/thumbnail-variants.json`.

## Master (the delivered MP4) and metadata per platform
One file per unit goes to every platform (`newsreel/master.py`, `CONTRACT` and `PLATFORMS`):
- **Short**: 1080x1920, H.264 + AAC, at most **300 MB**, `moov` before `mdat` (fast start), captions burned into the image.
- **Episode**: 1920x1080, H.264 + AAC, fast start; captions as the `.srt` sidecar (burned only with `video.burn_captions_episode`).

`nr validate --release` fails on a file without fast start (`faststart`) or a Short over 300 MB (`master_size`). `nr master-check <unit>` measures duration, size, bitrate, fps, codecs and atom order and lists which platforms the file fits (YouTube, YouTube Shorts ≤ 3 min, TikTok ≤ 10 min, Substack); `nr master-check --all` measures every edition into `data/master-measurements.csv` (median and range of duration and size), which is where limits should be chosen from. Platform limits change: confirm them in the platforms' docs.

`nr metadata <unit>` writes `<stem>-metadata.json` next to the video: `schema_version`, `format` and `platforms.<name>` with `title`/`caption`, `description`, `tags`, `language`, `category`, `privacy`, `notify`, `cover`, `captions`, `burned_captions`, `ai_generated` (always true) and `publication_date`, and fails on a platform limit (YouTube title 100 characters, description 5,000 bytes, tags 500 characters, no `<` `>`; TikTok caption 2,200 characters).
- `video/edit-plan.json` (`nr edit-plan`, newsreel/rhythm.py): `sections[]` (`name`, `start`, `end`, `density`, `change_seconds`, `max_gap`, `story`), `beats[]` (`type`: burst, hold, reveal, interrupt, rehook, progress; `t`; `d`, `cuts`, `every`, `word`, `text`, `n`/`of` by type), `shots[]` with a shot list, `retention`, `script` (digest of the turns' text) and `planned` (an edited plan is kept while `script` matches). `video/rhythm-report.json` is `nr check-rhythm`'s result.
