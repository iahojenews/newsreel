# Contrato dos arquivos

O código é a referência: `newsreel/manifest.py` (`init_edition`, `init_short`, `validate`). Resumo:

## episode.json
- `run_date`, `coverage_date`, `edition_kind` (diario | semana | explica | especial), `window` (início/fim no fuso do canal).
- `sources[]`: `id`, `url`, `publisher`, `title`, `published_at`, `screen_label`, opcional `short_url`/`short_target`, `role` (`primary` | `context`).
- `stories[]`: `id`, `kind` (news | repo | explainer | context), `event_key`, `event_date`, `date_evidence`, `source_ids`.
- `script_turns[]`: `id`, `story_id`, `text` (legenda), `voice_text`, `emotion`, `pause_after_ms`, `source_ids`, `scenes[]` (`type`, `at` = palavra falada, campos do tipo). O TTS grava `start` e `duration`.
- `youtube`: `title`, `title_variants[3]`, `hypotheses[3]`, `pinned_comment`, `end_screen.video_id`; depois do envio `video_id`, `url`, `scheduled_for`, `ab_test`.
- `thumbnail`, `thumbnail_variants[3]`, `outputs` (video, thumbnail, captions, description), `shorts[]`, `distribution_pending[]`.

## short.json
Mesmo formato de `script_turns`, mais `title`, `caption`, `cover`, `parent` ("../../episode.json").

## script/dossier.json
Uma entrada por notícia (9 dimensões) e por repositório (8), conferida por `nr check-depth`.
