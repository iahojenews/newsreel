# Podcast: file, feed and distribution check

The podcast is the full episode, delivered through Substack's RSS feed ([substack.md](substack.md) explains why). This page covers what newsreel generates and how to check the result.

## What is generated

| File | Command | Notes |
|---|---|---|
| `deliverables/<stem>.mp4` | `nr produce` / `nr render` | the same file as YouTube; Substack serves it as the feed's enclosure. Audio mastered to -14 LUFS, true peak ≤ -1 dBTP, which suits podcast apps |
| `deliverables/<stem>.m4a` | `newsreel podcast-audio <episode>` | audio-only file: the mastered MP4 audio as AAC 128k, copied, not renormalized; recorded in `outputs.podcast_audio` |
| `deliverables/<stem>-article.html` | `nr article` | the post body: lead, one section per story with its sources, "all sources" list, AI notice |
| `deliverables/<stem>-article.json` | `nr article` | title, subtitle, file, `publish_at`, `season`, `episode`, `episode_type`, word and source counts, `problems` |
| `deliverables/<stem>-podcast-cover.png` | `nr cover --podcast` | 1500x1500, with the `S<year> · EP <day>` tag in the delivery language |

Audio-only file: run `newsreel podcast-audio episodes/2026-12-07/episode.json` (or any episode manifest); it writes `deliverables/<stem>.m4a` from the episode's MP4 and records it in `outputs.podcast_audio`. The audio is the mastered MP4 audio as AAC 128k, copied, not renormalized. Video podcasts are supported by Apple Podcasts and Spotify; some apps play only the audio track. By hand, the same extraction is `ffmpeg -i <stem>.mp4 -vn -c:a aac -b:a 128k <stem>.m4a`.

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
| Podcast Index (`platforms.directories.podcast_index.feed_id`) | optional: the public Podcast Index API lists an episode with that title, when `PODCAST_INDEX_API_KEY` is set (`PODCAST_INDEX_API_SECRET` adds the request hash) |
| Spotify, Amazon Music | no public lookup: listed as manual checks with the show's URL |

The result is written to `podcast.check` in the manifest and printed as JSON; the command exits non-zero if the feed, Apple, or a configured Podcast Index lookup fails. Run it the morning after publishing (step 0 of the routine). Not in the feed one hour after a scheduled time is usually just the app's refresh delay; still missing the next day is worth investigating (scheduled post not published, enclosure missing, title changed). The Podcast Index lookup is optional: it runs only when `platforms.directories.podcast_index.feed_id` is set, and it needs `PODCAST_INDEX_API_KEY` (with `PODCAST_INDEX_API_SECRET` for the request hash); the keys live in the environment, never in the repo.
