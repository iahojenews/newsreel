# Roadmap

Ideas, not promises. Each item is (or will be) a GitHub issue; the ones marked **good first issue** need no knowledge of the whole pipeline.

## Next

Nothing queued here right now — see the open [issues](https://github.com/iahojenews/newsreel/issues) for what is next.

## Done

- **Local-first content platform positioning** (#97): README and docs sell the platform (subject, theme, frequency; posts, videos, podcasts on your machine), with IA Hoje as the example channel.
- **Long-form video pipeline** (#96): chaptered outline, retention structure and long-form thumbnails for `content.type: long-form` ([long-form.md](long-form.md)).
- **Thumbnail bandit + off-policy evaluation** (#90, #91): Thompson Sampling over archetypes with an exploration floor and weekly updates; IPS/Doubly Robust gate before promoting a policy ([bandit.md](bandit.md)).
- **Third-party scheduler adapter** (#72): Buffer/Metricool as opt-in MVP/fallback, cost recorded per channel ([scheduler-decision.md](scheduler-decision.md)).
- **Local-first audit** (#98): `newsreel local-first-check` measures which steps still assume a paid AI licence; `llm.mode: local` closes the writing gap ([local-first.md](local-first.md)).

- **More delivery languages.** Spanish (`es`) ships now; see the [languages guide](../.claude/skills/newsreel/references/languages.md).
- **`newsreel locales --check`.** Fails when a locale is missing a key that `en.json` has, and runs in CI.
- **Audio-only podcast file.** `newsreel podcast-audio <episode>` writes `<stem>.m4a` (AAC 128k, same loudness) for hosts that want audio only.
- **More podcast directories in `podcast-check`.** Podcast Index is checked when `platforms.directories.podcast_index.feed_id` is set.
- **Docker image on GHCR**, built and pushed by CI on each tag (`ghcr.io/iahojenews/newsreel`).
- **PyPI**: the steps in [pypi.md](pypi.md) are done (engine setup command, project template, trusted publishing); what is left is the one-time setup on PyPI and the first tag.

## Later

- More scene types for the engine (map, timeline, code diff).
- A publisher for another podcast host with a public API, as an alternative to Substack.
- Retention data from the YouTube Analytics API feeding `nr report`, so the browser is not needed for metrics.
- A lighter voice model option for machines with less than 16 GB of RAM.

## Not planned

- Paid generation APIs as the default.
- A third-party scheduler as the default publishing path (it is an opt-in fallback, #72).
- Automating logins, passwords, CAPTCHAs or two-step verification.
- Cloning voices without the owner's written consent.
