# Third-party scheduler as MVP/fallback: Buffer / Metricool (D-11, #72)

**Decision: keep Newsreel's own publishers as the default; ship an opt-in adapter for a
third-party scheduler as an MVP/fallback.** The adapter is `newsreel/scheduler.py`, off by
default, dry-run by default, and it creates no account and stores no credential.

## Why consider one at all

Newsreel publishes through each platform's official API with a developer app that belongs to the
channel ([distribution.md](distribution.md)). That is free within quota and keeps the AI label,
the UTM link and the result record under Newsreel's control — but it costs engineering and
waiting: app creation and review per platform, token expiry per platform, and a new publisher to
write and maintain for every network. A scheduler (Buffer, Metricool and similar) sells exactly
that away: connect the accounts once in their UI, hand them a post and a time, they publish.

That trade is worth it in two situations: **MVP** — a new channel that wants every network on day
one before any app is approved — and **fallback** — a platform app is rejected, a token flow
breaks, or a network has no usable API and the alternative is posting by hand.

## Cost vs engineering

Prices are **to confirm at contracting**: both providers change plans, per-channel pricing and
limits, and this document deliberately records no current price. What is stable is the *shape* of
the cost, which is what the decision turns on:

| | Own publishers (default) | Third-party scheduler (adapter) |
|---|---|---|
| Money | no per-channel fee; X bills per API use, the rest are free within quota | a recurring subscription, typically priced **per connected channel** — confirm the current plan, channel count and billing period when contracting |
| Engineering | one publisher per platform, maintained against API changes; app review and token refresh per platform | one adapter; the provider absorbs API changes and app reviews |
| AI-generated label | set per platform field by Newsreel (#73) | **verify before relying on it**: whether the scheduler forwards an AI label to each platform's own field is the provider's behaviour, and it can differ per network |
| Links, UTM, metadata | composed and checked by Newsreel (#74) | text is handed over as-is; per-platform limits and link handling are the provider's |
| Result record | post id and URL written to the unit's manifest; the queue never posts twice | the scheduler's id is returned; reconciling "did it really post?" is a manual check in their UI |
| Metrics | read back through the platform APIs into the measurement windows | the provider's analytics, in their definitions — not the channel's windows |
| Lock-in | none: tokens and data stay on this machine | queue, history and account connections live in the provider; leaving means reconnecting every channel |
| Failure mode | a platform API error, visible in the queue | a disconnected channel inside the provider, visible only if someone looks |

The per-channel shape matters most: a scheduler's bill grows with every network added, while the
own-API path costs the same at two networks and at eight. The adapter therefore records cost
**per channel** (`newsreel scheduler-cost`, `scheduler-cost-report`, in
`data/scheduler-costs.jsonl`), so the 30-day keep-or-drop decision in
[distribution.md](distribution.md#measuring-and-deciding-74) uses the real invoice and the real
post count — cost per post per channel — instead of a pricing page remembered from signup day.

## How the adapter works

```json
"distribution": {"scheduler": {"enabled": false, "provider": "buffer", "dry_run": true,
                               "channels": {"threads": "<scheduler channel id>"}}}
```

```
newsreel scheduler-plan <short.json> --platform threads --at 2026-12-20T12:00:00-03:00   # dry run: shows the exact request
newsreel scheduler-plan <short.json> --platform threads --at ... --send                  # really queue it
newsreel scheduler-cost --provider buffer --channel threads --month 2026-12               # price still to confirm
newsreel scheduler-cost --provider buffer --channel threads --month 2026-12 --amount 12 --posts 30
newsreel scheduler-cost-report
```

Guarantees, the same as every publisher: off unless `distribution.scheduler.enabled` is true,
dry run unless `--send` and config both agree, staging never sends, the token comes from
`NEWSREEL_BUFFER_TOKEN` / `NEWSREEL_METRICOOL_TOKEN` in the environment and is never written to
disk or a manifest, and tests run against a fake transport. The endpoint is the provider's
documented create-post call with a configurable base URL (`distribution.scheduler.base_url`),
because both providers version their APIs — confirm the current endpoint, the channel-id format
and the AI-label behaviour against the provider's docs when contracting, and record the outcome
in the issue.

Buffer's fields (#203): the video goes in `media[video]` and a picture in `media[photo]` (with
`media[thumbnail]`); `media[link]` is only a link card. Buffer treats a post as either a media post
or a link card, so a post with both keeps the video and carries the link at the end of its text.
Buffer's current API is GraphQL (`api.buffer.com`, `createPost` with `assets` uploaded through
`uploads.buffer.com`; attaching media by URL is deprecated). The adapter still speaks the older
REST call: move it to `createPost` before relying on Buffer, and check the dry run's request
against Buffer's docs on the day you contract.

## Recommendation

Start with the own publishers. Turn the scheduler on only for the networks where app approval or
maintenance is the blocker, record its cost per channel from the first month, and re-decide after
30 days with numbers: if a channel's cost per post buys fewer clicks to the episode than the time
it saves, drop it and write the publisher instead.
