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

## Local mode (`nr make`)

With `llm.mode: local`, `nr make [--topic "..."]` (and "Start production" in `newsreel serve`) makes the next edition on this computer and never publishes (`newsreel/make.py`):
1. Research: the enabled `sources` (RSS, or a site whose feed is discovered) plus news-search RSS queries the local model writes from `channel.promise` (or the topic); with no sources configured, feeds suggested by the model are kept only if they answer as feeds (`data/research-feeds.json`). Only items published inside the window (a topic edition: the last 7 days); sponsored pages are skipped; near-duplicates are merged (local embeddings when an embedding model is installed in Ollama, else word overlap). The local model ranks the stories and scores each one's `fit` to the channel's subject (`channel.promise`, 0 to 10); a story under 7 only touches the subject (a watch or an app-store rule on an AI channel) and is left out even when a configured source brought it (`make.pick`, `make.ON_BEAT`); when fewer than two stay, the closest complete the edition and the research warns about it. The pages are read with trafilatura (text in `research/<source>.txt`, excerpt in the source) and the dossier is written from the excerpts only.
2. Script: `nr draft` through the local model, used as `script_turns` (one text for caption and voice) with automatic scenes (`make.auto_scenes`). Long sentences are split at a comma or conjunction (`make.split_long`) and the local model rewrites only the turns that still fail (`make.revise`, up to 3 rounds). The speech check's hard failures and every voice-text error block the voice; its soft review notes are left for the owner's review. The draft is asked for the length the owner chose (`content.pipeline.minutes`, set in Channel or the welcome flow: about 140 words a minute, `content.target_words`; one story per minute and a half) and asked again once or twice when it comes out under 80% of it (`make.lengthen`). Accents are put back before the voice, because the engine reads a word as written: the spellings the sources use, the Portuguese -ção/-ções endings, then the local model, from whose answer only respelled words are taken (accents, small typos in long words; never another word or a number word, `make.respell`). A Portuguese script with a word still ending in a bare -cao/-coes/-sao/-soes stops before the voice. The on-screen text is written by the local model per turn (`make.scene_text`: a headline of a few words and up to three cards with names, numbers and facts); an answer is kept only when its words come from the turn, its story or its sources (a headline may add one word of its own, never a number), it fits the headline's lines and does not end on a dangling word; refused turns are asked again with the reason, and the last resort is the turn's first clause when it fits whole. The turn's own names and numbers complete the cards; of two cards where one holds the other ("Apple" and "Apple Store") only the shorter stays (`make.distinct`). Each card's icon follows what it says (`make.topic_icon`): a name said in the turn gets its brand logo when Simple Icons has it, a price gets money and a percent its sign, other cards a subject icon from their words (a law, a phone, a store), and a card with nothing known a neutral sparkle, never a random icon. Cards side by side shrink to stay inside the frame (`scenes.row`, 50 px from each edge). Before the scenes, each story gets an official photo when there is one (`photos.find`): the company's own announcement page (newsroom, press release, product page), found among the links of the outlet's article that point to the company's site, else by a web search kept to that site; its share image (og:image) is saved in `images/` and the story's first turn shows it full screen with "Image: <company>". The site must be the company's own (its name, or with a press word around it as in aboutamazon.com; pocketoption.com is not Pocket), the page must speak of the story (its title and address share a word with the story when the article linked it, two when a search found it), and a site-wide share card (a logo, a "social preview", the home page's image) is left out. Never the outlet's own photo; no official page, no photo. In the episode the scenes change place (object right, left, or centered under the headline; `scenes.FRAMES`), never the same way twice in a row, and a new story opens with a full-frame transition. Before the voice loads, every model Ollama holds in memory is unloaded (`llm.unload_local`): an 8 GB language model beside the voice made it crash for lack of memory. The opening and the sign-off are brand scenes (the logo says the channel's name).
3. Voice, voice check, captions, scenes and render, as `nr produce`, without the repository segment. After the captions, `make.pace` re-picks each scene's action words from the measured speech (an action at least every 2.4 s, one word per item), and a local rewrite is refused when it brings in a word the original did not have (`make.faithful`).

Progress is in `data/production.json` (stage, step, edition). A local edition is a draft for the owner to review: before publishing, check the facts and the references (`nr references`) like any other edition.

