# Roadmap

Ideas, not promises. Each item is (or will be) a GitHub issue; the ones marked **good first issue** need no knowledge of the whole pipeline.

## Next

Nothing queued here right now — see the open [issues](https://github.com/iahojenews/newsreel/issues) for what is next.

## Done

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
- Automating logins, passwords, CAPTCHAs or two-step verification.
- Cloning voices without the owner's written consent.
