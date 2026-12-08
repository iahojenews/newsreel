# Why Substack, and how an episode reaches the podcast apps

## In one paragraph

Substack is the **central place where each episode is published as a podcast**. One Substack post carries the episode file and the full written article. From that post, Substack builds the publication's **podcast RSS feed**. Apple Podcasts, Spotify, Amazon Music and the other podcast apps don't receive uploads from us: they **read that feed** and list each new episode on their own. So publishing once on Substack puts the episode on the website, in subscribers' inboxes and in every podcast app.

## The flow

```
 newsreel                    Substack                      RSS feed                    podcast apps
 ─────────                   ────────                      ────────                    ────────────
 episode MP4        ───►     one post, scheduled at  ───►  new <item> with the   ───►  Apple Podcasts
 article (nr article)        the same time as YouTube      file as <enclosure>,        Spotify
 square cover                + episode metadata            season, episode, cover      Amazon Music
 (nr cover --podcast)        (season, episode, type)                                   Pocket Casts, Deezer...
                                                                                            │
                                                     nr podcast-check  ◄───────────────────┘
                                                     (in the feed? listed on Apple? manual checks for the rest)
```

1. **newsreel prepares** the same MP4 that goes to YouTube, the article with every source (`nr article`) and a square 1500x1500 cover (`nr cover --podcast`), with season = year and episode = day of the year.
2. **Substack publishes** one post with the file, the article and the episode metadata, scheduled for the same time as YouTube. The agent does this in your signed-in browser: Substack has no public API for creating posts. newsreel never logs in or stores a password.
3. **The RSS feed** gets a new item with the file as its enclosure, the date, season, episode and cover.
4. **The apps** fetch the feed on their own schedule — usually minutes, sometimes a few hours.
5. **`nr podcast-check`** confirms it the next morning: the item is in the feed with a file, a date and the right numbers; Apple's public lookup lists it; and Spotify and Amazon Music, which have no public lookup, are listed as manual checks with your show's link.

Only the full episode goes to Substack — never the Shorts.

## One-time setup (by you, per show)

1. Create the Substack publication and enable its **podcast** section.
2. Copy the publication's podcast RSS feed URL into `platforms.substack.rss_url`.
3. Submit that feed once to each directory:
   - **Apple Podcasts:** Apple Podcasts Connect → New show → "Add a show with an RSS feed".
   - **Spotify:** Spotify for Creators → "Find an existing podcast" → paste the RSS URL (Spotify emails a code to the feed's address to verify ownership).
   - **Amazon Music:** Amazon Music for Podcasters → add your podcast's RSS feed.
   - Others (Pocket Casts, Deezer, Podcast Index) work the same way.
4. When each one approves the show, put its page in `platforms.directories` (`apple_podcasts.id` and `url`, `spotify.url`, `amazon_music.url`). The Apple ID is the number in the show's Apple Podcasts URL (`.../id1234567890`).

From then on, nothing is submitted again: every new Substack post flows to all of them.

## Checklist for each episode

- [ ] `nr article` passes (every story has a section, every section has a source, ≥ 600 words, no shortened links).
- [ ] `nr cover --podcast` made the square cover.
- [ ] The post's title is the YouTube title; the subtitle is at most 200 characters.
- [ ] Episode metadata: season = year, episode = day of the year, type Full (Bonus for specials), artwork = the square cover.
- [ ] Audio in the RSS feed: on. "Clips for Shorts": off. Any "Upload to YouTube" integration: not used (it would duplicate the video).
- [ ] Scheduled for the same time as YouTube, read back on screen before confirming.
- [ ] `substack` recorded in the manifest (`post_id`, `edit_url`, `scheduled_for`).
- [ ] Next morning: `nr podcast-check` passes for the feed and Apple; Spotify and Amazon Music checked by hand.

## If you don't use Substack

Any host that publishes a podcast RSS feed works the same way (Buzzsprout, Transistor, Spotify for Creators hosting, your own feed). Point `platforms.substack.rss_url` at that feed and `nr podcast-check` works unchanged; `deliverables/<stem>-article.json` has the fields a host's API would need.
