# Podcast: file, feed and distribution check

The podcast is the full episode, delivered through Substack's RSS feed ([substack.md](substack.md) explains why). This page covers what newsreel generates and how to check the result.

## What is generated

| File | Command | Notes |
|---|---|---|
| `deliverables/<stem>.mp4` | `nr produce` / `nr render` | the same file as YouTube; Substack serves it as the feed's enclosure. Audio mastered to -14 LUFS, true peak ≤ -1 dBTP, which suits podcast apps |
| `deliverables/<stem>-article.html` | `nr article` | the post body: lead, one section per story with its sources, "all sources" list, AI notice |
| `deliverables/<stem>-article.json` | `nr article` | title, subtitle, file, `publish_at`, `season`, `episode`, `episode_type`, word and source counts, `problems` |
| `deliverables/<stem>-podcast-cover.png` | `nr cover --podcast` | 1500x1500, with the "S<year> · EP <day>" tag in the delivery language |

Want audio-only? Extract it from the MP4: `ffmpeg -i <stem>.mp4 -vn -c:a aac -b:a 128k <stem>.m4a`. Video podcasts are supported by Apple Podcasts and Spotify; some apps play only the audio track.

## Numbering

Season = the publication year, episode = the day of the year of publication (December 7 = 341 in a non-leap year). It is unique, sortable and needs no counter. Specials use type Bonus so they don't collide with the daily episode of the same day.

## Distribution check

```bash
newsreel podcast-check episodes/2026-12-07/episode.json
```

| Platform | How it is checked |
|---|---|
| RSS feed (`platforms.substack.rss_url`) | the item with the episode's title exists, has an audio/video enclosure, a `pubDate`, and matching `itunes:season` / `itunes:episode` |
| Apple Podcasts (`platforms.directories.apple_podcasts.id`) | Apple's public lookup API lists an episode with that title |
| Spotify, Amazon Music | no public lookup: listed as manual checks with the show's URL |

The result is written to `podcast.check` in the manifest and printed as JSON; the command exits non-zero if the feed or Apple fails. Run it the morning after publishing (step 0 of the routine). Not in the feed one hour after a scheduled time is usually just the app's refresh delay; still missing the next day is worth investigating (scheduled post not published, enclosure missing, title changed).
