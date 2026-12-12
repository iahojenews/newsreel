# Research

## Window

The coverage day is a civil day in the channel's time zone: from 00:00 inclusive to 00:00 of the next day, exclusive. It is not "the last 24 hours". Convert international times before deciding (10:30 Sunday in Seoul is Saturday evening in New York).

- **Published yesterday does not prove it happened yesterday.** Today's article can prove yesterday's fact; yesterday's official announcement can be the fact itself.
- A date without a time: `event_date` + evidence; do not invent a time. Ambiguous time-zone boundary: confirm or exclude.
- An updated or republished article does not make the fact new. A report "revealed today" may be old: without the issuer's publication date, leave it out.
- Daily aggregators and newsletters summarize the day before and get dates wrong: check each item against the primary announcement.
- Search summaries err both ways (asserting and denying). Read the primary page before including or excluding.

## Where to look

Official announcements and blogs, documentation, release notes, repositories (releases, tags, dated commits), papers (first version vs revision), official records and independent coverage. In the delivery language and in English. Do not limit the selection to a fixed list of companies.

**Configured sources** (`sources` in `config/channel.json`, edited in `newsreel serve` or by hand): when the list has enabled entries, check them first, higher `weight` first, and only the `beats` they cover when given; disabled entries are skipped. They are where to start, not a limit: keep looking elsewhere for the day's facts. An empty list changes nothing.

Weekends have few announcements: look for facts with their own timestamp (commit and tag dates, a post ID — on X, `(id >> 22) + 1288834974657` gives the instant in ms —, public mailing-list emails, RSS `pubDate`). Sites with anti-bot walls stay out; do not get around them.

**Trending repository:** capture `https://github.com/trending?since=daily` early the next day, pick a project related to the channel's topic, check license, creation date, last push and README warnings through the public API. Say "trending on GitHub, N stars in a day"; only call it a launch with a dated release.

**Rumors** enter only through the dated facts around them (who published, who answered, what changed). Say "nobody has shown it publicly", never "it did not happen", and do not explain motives nobody published.

## Recording

Each source in `sources`: `id`, `title` (the page's real title), `publisher`, canonical `url`, `kind` (`primary`/`independent`/`context`), `type` (`article`, `paper`, `repo`, `release`, `announcement`, `docs`, `video`, `dataset`, `social`, `filing`, `other`), `published_at` (or `null` plus `undated_reason` when the page has no date, e.g. a repository), `accessed_at`, optionally `screen_label` (short on-screen credit) and `description_label` (short label in the description).

Each story in `stories`: `id`, `kind` (`news`, `repo`, `paper`, `tool`, `context`, `explainer`), `title`, `summary`, `selection_reason`, `included`, `important`, `source_ids`, a stable `event_key` (e.g. `company:product:launch`, `github:owner/name:trending`), `event_date`, `date_status: verified`, `date_evidence {source_id, explanation}`. Context (`kind: context`) explains background and points to `anchor_story_ids`; it is never presented as news.

## References

References are data, not decoration (`newsreel/references.py`):
- **No reference, no fact.** Every turn that tells a story cites at least one source in `source_ids`. A fact you cannot point to does not go into the script.
- **An invented reference is an error.** `nr references <episode.json>` opens every source the edition uses and confirms the page answers and that its title matches `title` (writes `script/references.json`). `title_mismatch` or `unreachable`: fix the URL or the title, or drop the fact. `unverifiable` (paywall, bot wall): open it in the browser and record `reference_check: {"status": "manual", "by": "<who>", "note": "<what was seen>"}` in the source.
- `nr validate --release` fails without the report for the current sources, with a reference that did not pass, with a used source without `type` or date (`published_at` or `undated_reason`), or with a story turn without `source_ids`.
- The references go out with the edition: listed in the description and the podcast article (with their date) and exported to `deliverables/<stem>-references.json` by `nr description`.

Record useful exclusions (`included: false` + reason): duplicate, outside the window, uncertain date, low relevance. That avoids redoing the research.

Comparative, controversial or extraordinary claims need independent confirmation or explicit attribution ("according to the company"). A vendor's benchmark is not a general conclusion.

## History

`nr history episodes/<date>/episode.json` compares `event_key` and URLs with every completed edition. A repeat is allowed only as a follow-up: `follow_up` with `previous_story_refs`, `new_facts` (a new fact from the coverage day, with a source) and `why_material`. Also read the titles in the history (`data/editorial-history.json`): the same news under another headline is not caught by the key.
