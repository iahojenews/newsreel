# Several channels on one machine

One installation runs any number of channels. Each has its own configuration, episodes, data, publishing queue, topic queue, platform accounts and schedule; the code, the video engine, the fonts and the models are shared.

| | Default channel | Another channel `<name>` |
|---|---|---|
| Configuration | `config/channel.json` | `channels/<name>/channel.json` |
| Episodes and data | `episodes/`, `data/` | `channels/<name>/episodes/`, `channels/<name>/data/` |
| Tokens | `~/.newsreel/` | `~/.newsreel/channels/<name>/` |
| Commands | `newsreel <command>` | `newsreel --channel <name> <command>` or `NEWSREEL_CHANNEL=<name>` |

An existing single-channel installation is the default channel and keeps working as it is (IA Hoje is channel 1).

## A new channel

```bash
newsreel channel-new tech                 # creates channels/tech/
newsreel --channel tech serve --open      # the setup wizard, for this channel only
newsreel channels                         # every channel on this machine
```

The wizard writes `channels/tech/channel.json`, and the interface shows the channel's name next to the environment. Everything started from that interface (renders, checks, installs) runs on the same channel.

## Schedules

Each channel has its own scheduled task with its own time (`schedule.produce_at` of that channel). The task's commands carry `--channel <name>` (or the task sets `NEWSREEL_CHANNEL`). Because the publishing queue and its lock live in the channel's `data/`, two channels publishing at the same minute do not block or mix each other's jobs.

## Platforms and topics

- Platforms and their times are per channel: `platforms.<name>.enabled` and `slots` ([distribution.md](distribution.md)).
- Topics: `newsreel --channel tech topic-add "..."`, or the **Topics** page of the interface ([topics](#topic-queue) below).
- What the channel makes: `content.type` and `content.pipeline` (`newsreel content-type`).

## Topic queue

The owner lines up subjects for the channel: `topic-add` (with `--on YYYY-MM-DD` for a day and `--at N` for a position), `topics`, `topic-move <id> <position>`, `topic-schedule <id> [day]`, `topic-done <id> [--edition ...] [--skip]`, `topic-remove`. The daily routine asks `topic-next`: the earliest topic scheduled for today or before, else the first without a day; with nothing queued, the edition follows `editorial.beats`. The queue is `data/topics.json` of the channel.

`channels/` is ignored by Git, like the default channel's data.
