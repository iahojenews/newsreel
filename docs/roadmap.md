# Roadmap

Ideas, not promises. Each item is (or will be) a GitHub issue; the ones marked **good first issue** need no knowledge of the whole pipeline.

## Next

- **More delivery languages.** Spanish first (`newsreel/locales/es.json`), then others the voice model speaks. **good first issue** for anyone fluent: copy `en.json`, translate the word lists and labels, add a test. See the [languages guide](../.claude/skills/newsreel/references/languages.md).
- **`newsreel locales --check`.** Fail when a locale is missing a key that `en.json` has, and run it in CI. **good first issue.**
- **Audio-only podcast file.** `newsreel podcast-audio <episode>` writing `<stem>.m4a` (AAC 128 kbps, same loudness) for hosts that want audio only. **good first issue.**
- **More podcast directories in `podcast-check`.** Podcast Index has a public API (free key) that also covers apps without their own lookup. **good first issue.**
- **Docker image on GHCR**, built and pushed by CI on each tag.
- **PyPI**: the steps in [pypi.md](pypi.md) (engine setup command, project template, trusted publishing).

## Later

- More scene types for the engine (map, timeline, code diff).
- A publisher for another podcast host with a public API, as an alternative to Substack.
- Retention data from the YouTube Analytics API feeding `nr report`, so the browser is not needed for metrics.
- A lighter voice model option for machines with less than 16 GB of RAM.

## Not planned

- Paid generation APIs as the default.
- Automating logins, passwords, CAPTCHAs or two-step verification.
- Cloning voices without the owner's written consent.
