# Shorts

One **exclusive** Short for each news story of the episode and one for the repository. It is not a cut of the episode: its own script, which delivers the whole story on its own, in `shorts.min_seconds`–`shorts.max_seconds` (61–90 s by default; TikTok only pays videos over 1 minute). The length counts the narration plus what runs after the last word (the loop tail, at least 0.5 s, or the 2.6 s end card): `nr produce` stops a narration that does not reach `shorts.min_seconds` with it, and `nr validate` checks the rendered video.

## Create and produce

```
nr short-init --episode episodes/<date>/episode.json --slug news-1 --stories s-news
(write title, caption, source_ids, cover and script_turns in shorts/news-1/short.json)
nr produce episodes/<date>/shorts/news-1/short.json
nr cover episodes/<date>/shorts/news-1/short.json
nr description episodes/<date>/shorts/news-1/short.json
nr validate episodes/<date>/shorts/news-1/short.json --release
```
Slugs: `news-1`, `news-2`, ..., `github`. Do not synthesize Shorts while the episode renders.

## Script

1. **First word:** a number that is a *result* of what happened ("Thirty-five out of three hundred twenty-two...") or a contrast. A number that only counts categories ("3 levels") does not hold attention.
2. What happened: who, what, when, the main figure.
3. Proof, before and after, how it works.
4. The 2 caveats that change the decision.
5. One concrete action and, if true, a reason to save it.
6. An ending that talks to the opening (the video loops well).

The same verified facts as the episode. The same natural-speech and voice checks. Never name a specific platform (the same Short goes to YouTube, TikTok and Reels). The Short loops: no end card; `brand.follow_line` shows over the last sentence and the last shot returns to the opening, so write a last sentence that hands back to the first (`shorts.end_card: true` restores the logo card).

In the repository Short, show `github.com/<owner>/<name>` in a `terminal` scene for at least 3 s and say the link is in the description.

## The first second

The scroll decision takes about 2 s, often with the sound off. The first frame is the feed preview, so it stays legible (the headline and the object are on screen at full opacity), and it moves from frame 1: the first scene starts large (the object fills at least 60% of the width) and settles in 0.9 s while a short riser plays. No fade from black, no logo: the logo is the small one in the corner (and the end card, with `shorts.end_card`). `nr validate` fails a Short whose first scene is `brand`, whose first frame has no headline or no object, whose first text shares no keyword with the title, or whose first motion comes after 0.3 s ([scenes.md](scenes.md) §The cold open).

## In the feed

The Short is composed for the phone ([scenes.md](scenes.md) §The Short in the feed): everything stays inside the platforms' safe areas, the object area fills the safe width, row kinds stack, official photos and clips fill the frame. A progress cue (a bar, or step segments with `progress_cue.steps`) is off by default and measured as an experiment (`short-progress-cue`), as is the loop ending (`short-loop-vs-end-card`).

## Captions and the mute test

Captions are part of the edit (`kinetic.captions`): groups of 1–4 words sized by the speech rate (2 in fast passages, up to 4 in slow ones), never a number split from its unit ("20 mil", "R$ 8,90", "1.3 million dollars"), never a group ending on a little word ("a", "the"). The active word pops (scale 1.12 and colour); numbers, negations (the locale's `type.negations`), names and the turn's key term (the highlighted words of its scene titles, or the turn's `key` field) take the accent colour and make the group heavier. The turn's `emotion` sets the style: `surprised` a larger pop, `suspense` words arrive one at a time, `calm` no pop. The caption box sits on the lower safe line, inside the safe areas of YouTube Shorts, TikTok and Reels (`master.SAFE_AREAS`; the edit check measures the rendered frames against them, code `safe_area`). The episode uses the same captions when `video.burn_captions_episode` is true. Word timings come from Whisper; `voice.aligner: whisperx` uses WhisperX's forced alignment when it is installed (optional, BSD-2), after `audio.compare_timings` shows it is tighter for the language.

**Mute test.** A large share of views start muted. `nr validate --release` fails a Short (code `mute_test`) whose on-screen text in the first 3 s (titles, stamp, object text and captions, from `screen_text` in the scene report) shares no word with its title: the hook has to be readable without the voice.

## Variety

Format, first scene and sequence of types change between the day's Shorts and from the day before (mass-produced look reads as repetitive content to the platforms). Each Short gets its own shot list (`video/shots.json`): its sizes change at least every 2 shots and it shows at least 3 visual modes ([scenes.md](scenes.md) §The shot list). At least `video.min_scene_types_short` types per Short. The scene report records each Short's first shot (`opening_shot`: its kind and arrangement, and the sounds of its first second); `nr validate` fails a Short whose first shot or opening sound repeats another Short of the same edition.

The app's local Shorts (`shorts_local.write_script`) hold the writer to the Short: a line cut mid-word, or one whose longer words are mostly not in the story and its sources (checked only when most lines share the sources' language), is dropped; the script stops at 1.25× the words the length allows (about 2.3 words a second), and the closing line with `shorts.cta` stays. Fewer than 3 lines left stops that Short with a message to write it again.

## Cover

`cover` in `short.json`: `lines` (up to 3 big words) and `icon`. `nr cover` makes the 1080x1920 cover used on TikTok and as the YouTube thumbnail. The cover is the first frame people see, muted: its words share a word with the title (`nr validate`), and `nr cover` refuses a cover that is not legible at 10 % size or has text under the platforms' buttons, caption or top bar.

## Test

Can someone who only saw the Short tell the story to another person?
