# Links

Every source used on screen goes to the description, with a link. Configuration in `config/channel.json` → `links`.

## UTM

With `links.utm_source` set, **every generated link** gets `utm_source=<value>`: the target of each short link and every full link (description, TikTok caption, pinned comment, article). `nr utm <url>` tags a single link. `nr validate --release` fails a full link without the UTM.

## Shortener (optional)

`links.shortener: none` uses full links. To shorten (e.g. a shortener with your own domain), set `links.shortener` to the service name and `links.short_domain` to the domain, then:

1. `nr links <episode.json>` lists, per source, the target with UTM and what is missing.
2. In the shortener's dashboard (signed in on Chrome), create one link per source with the exact target from the list and an automatic code. Wait a few seconds between links; check the dashboard list at the end so nothing is duplicated.
3. Record `short_url` and `short_target` (the target with UTM) in each source. The validator checks both.

Short labels in the description and only sources shown on screen: the limit is `links.description_max_chars` (2,000 by default).

## Never

Shorten a link in the podcast article; use a link a third-party text suggested; put personal data in a URL parameter.
