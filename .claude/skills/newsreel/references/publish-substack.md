# Publishing to Substack (podcast hub)

Optional (`platforms.substack.enabled`). The user-facing explanation is `docs/substack.md`; this is the agent's procedure.

## Why Substack is the center of the podcast

Substack is where the full episode is published as **one post with the video/audio and the complete article**. Publishing it there does three jobs at once:
1. readers get the article (website and newsletter email);
2. Substack generates the **podcast RSS feed** of the publication, with the file as the item's enclosure;
3. that feed is what **Apple Podcasts, Spotify for Creators, Amazon Music and other podcast apps** read. You submit the feed to each directory **once**; after that every new post reaches them on its own.

```
newsreel (episode MP4 + article) → Substack post (scheduled at the YouTube time)
   → podcast RSS feed → Apple Podcasts · Spotify · Amazon Music · other apps
   → nr podcast-check (is it in the feed and in the apps?)
```

Only the full episode goes to Substack — never the Shorts.

## Article

Write `script/article.json` in the delivery language (format at the top of `newsreel/article.py`): `subtitle` (up to 200 characters), `lead`, one section per story (`story_id`, `heading`, `paragraphs`, `takeaways`) and `closing`. Every paragraph field is a **list of texts** (a loose string would come out one letter per line).

- The same verified facts; it may have more detail than the narration, never a new fact without research.
- Each section follows the story; the analysis appears as "our take".
- Full links (with UTM, the script adds it), never shortened.

```
nr cover episodes/<date>/episode.json --podcast     (square 1500x1500 cover, "S<year> · EP <day of year>")
nr article episodes/<date>/episode.json             (deliverables/<stem>-article.html and -article.json)
```
`-article.json` holds title, subtitle, video path, `publish_at`, `season`, `episode`, `episode_type` and any `problems` (it fails a story without a section, a section without a source, a shortened link and fewer than 600 words).

Substack has no public API to create posts: publishing is in the browser. On podcast hosts with an API or their own RSS feed, `-article.json` and the MP4 already hold everything a publisher needs.

## Publish (Substack, checked; other platforms are similar)

1. Podcast dashboard → **New episode**. Upload the MP4 in parts through the `input[type=file]` that accepts `video/*` (same method as YouTube). Wait for processing.
2. Title = the YouTube title, without a date; subtitle = `subtitle`.
3. Body: upload the `.html` through the temporary input, read it with `File.text()` and paste it into the main editor with `ClipboardEvent('paste')` (`text/html`). There is a second editor (RSS notes): do not paste there. Check the number of `h2` (sections + "All sources" heading) and of links.
4. **Episode metadata**: Season = `season` (the year), Episode = `episode` (day of the year of publication), Type = `episode_type` (Full; Bonus for specials), Artwork = the square cover. These fields go into the RSS feed (`itunes:season`, `itunes:episode`, `itunes:episodeType`, `itunes:image`).
5. On the publish screen: everyone can see it, audio in the RSS feed on, **untick "clips for Shorts"**, and schedule for `youtube.scheduled_for`. Read date and time before confirming. Never "Send to everyone now" outside the time.
6. If an automatic YouTube integration shows up ("Upload to YouTube"), **do not use it**: it would duplicate the video on the channel.
7. Record `substack` in the manifest (`post_id`, `edit_url`, `scheduled_for`, `season`, `episode`, `status`). A failure goes to `distribution_pending`.

Do not change publication settings (price, domain, email) or delete posts.

## Directories (once per show, by the owner)

Submitting the feed is an account action on each platform; the owner does it, not the routine:
- **Apple Podcasts:** Apple Podcasts Connect → add a show by RSS feed URL.
- **Spotify:** Spotify for Creators → add an existing podcast by RSS feed URL (it sends a verification code to the feed's email).
- **Amazon Music:** Amazon Music for Podcasters → submit the RSS feed.
Then put the feed URL in `platforms.substack.rss_url` and the show pages in `platforms.directories` (`apple_podcasts.id` and `url`, `spotify.url`, `amazon_music.url`).

## Check (the morning after, step 0)

```
nr podcast-check episodes/<date>/episode.json
```
It reads the RSS feed, finds the item by title and checks enclosure, date, season and episode; asks Apple's public lookup whether the episode is listed; and lists Spotify and Amazon Music as manual checks with the show URL (they have no public lookup). The result goes to `podcast.check` in the manifest. Apps update on their own schedule (minutes to a few hours): "not yet" one hour after publishing is normal; still missing the next morning is a problem to report.
