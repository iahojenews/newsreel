# Publishing to Threads, Instagram, Facebook, Bluesky, X and LinkedIn

Only through the official APIs (`newsreel/social/`), only for platforms the channel turned on (`platforms.<name>.enabled`), and only when the owner asked or authorized it in the routine's configuration (SKILL.md rule 6). Never open these sites in the browser to post, never type a password. Full guide: docs/distribution.md.

## In the daily routine

1. After the Short passes `nr validate <short.json> --release`, run the dry run for each enabled platform and read it: `nr publish-social <platform> <short.json>`. Check the text (language of the channel, no invented claim), the link (episode or source, with `utm_source=<platform>`) and `ai_generated: true`.
2. If the owner authorized publishing: `nr queue-plan <short.json>` (each platform at its own slot), then `nr queue-run` when due. Or, for one platform now: `nr publish-social <platform> <short.json> --send`.
3. Read the result. `warning` on X means the post is up but the link reply is missing: reply by hand with the line given.
4. Report each `url` in the run report. A failure does not stop the routine: follow docs/distribution-runbook.md and say what is pending.

## Never

- Post a unit twice (the publisher refuses; if in doubt, `nr queue-resolve`).
- Turn `ai_generated` off without the owner's decision.
- Put the link in the X post itself; it goes in the reply.
- Publish from staging (`nr env` says `staging`): only dry runs work there.
