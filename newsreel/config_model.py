"""The channel configuration as a validated model, and the only safe way to change config/channel.json.

- `validate(data)` checks the merged configuration (defaults from config/channel.example.json plus the
  user's file) and returns readable errors (`section.field: message`).
- `save(patch)` merges a change into the user's file, validates the result and, only if it is valid,
  writes **only the user delta** (what differs from the defaults) atomically, after a timestamped backup.
  Invalid input leaves the file on disk untouched.
- `restore(name=None)` puts a backup back (the newest by default), after backing up the current file.

Sections the model does not describe are kept as they are (`extra="allow"`), so older and newer files
keep working. Needs pydantic (the `ui` extra): the pipeline itself still reads the plain dict through
util.cfg(). See docs/configuration.md.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator, model_validator

from . import util

HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')
WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
KEEP_BACKUPS = 30


class Section(BaseModel):
    model_config = ConfigDict(extra='allow', validate_assignment=True)


class Channel(Section):
    name: str = Field(min_length=1, max_length=100)
    handle: str = Field('', pattern=r'^(@[\w.\-]{1,60})?$')  # kept in step with `handles` (YouTube's, else the first)
    promise: str = ''
    language: str = Field(pattern=r'^[a-z]{2}(-[A-Z]{2})?$')
    timezone: str
    audience: str = ''
    # One public handle per network (they often differ); `handle` stays the one shown on screen.
    handles: dict[str, str] = Field(default_factory=dict)

    @field_validator('handles')
    @classmethod
    def _handles(cls, v):
        for net, h in v.items():
            if not re.fullmatch(r'[a-z]{1,20}', net) or not re.fullmatch(r'@[\w.\-]{1,60}', h):
                raise ValueError(f'handles.{net}: use @name (letters, digits, . _ -)')
        return v

    @field_validator('timezone')
    @classmethod
    def _tz(cls, v):
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f'unknown time zone {v!r} (use an IANA name such as America/Sao_Paulo)') from e
        return v


class Schedule(Section):
    produce_at: str
    publish_episode_at: str
    publish_shorts_at: list[str] = []
    weekly_edition_day: Literal[WEEKDAYS] = 'sunday'  # type: ignore[valid-type]
    # Which days get an episode, and how production is timed (the welcome screen writes these):
    # before = hours_before the publishing time (produce_at follows it); fixed = produce_at as set;
    # batch = batch_ahead episodes made ahead of time, each waiting in the approval queue.
    days: list[Literal[WEEKDAYS]] = list(WEEKDAYS)  # type: ignore[valid-type]
    produce_mode: Literal['before', 'fixed', 'batch'] = 'fixed'
    hours_before: int = Field(4, ge=1, le=23)
    batch_ahead: int = Field(3, ge=1, le=14)
    approve_before_publishing: bool = True
    # The operating system makes the episode at produce_at and sends the publishing queue, with the app closed
    # (newsreel/autorun.py). Off: production starts only from Home or a task the owner set up by hand.
    auto_produce: bool = False

    @field_validator('days')
    @classmethod
    def _days(cls, v):
        if not v:
            raise ValueError('choose at least one day for the episode')
        return [d for d in WEEKDAYS if d in v]

    @model_validator(mode='after')
    def _produce_before(self):
        if self.produce_mode == 'before':  # keep produce_at true to the rule, for anything that reads only it
            h, m = map(int, self.publish_episode_at.split(':'))
            t = (h * 60 + m - self.hours_before * 60) % (24 * 60)
            object.__setattr__(self, 'produce_at', f'{t // 60:02d}:{t % 60:02d}')
        return self

    @field_validator('produce_at', 'publish_episode_at')
    @classmethod
    def _time(cls, v):
        if not HHMM.match(str(v)):
            raise ValueError(f'{v!r} is not a time in HH:MM (00:00 to 23:59)')
        return v

    @field_validator('publish_shorts_at')
    @classmethod
    def _times(cls, v):
        bad = [t for t in v if not HHMM.match(str(t))]
        if bad:
            raise ValueError(f'not times in HH:MM: {bad}')
        if len(set(v)) != len(v):
            raise ValueError('the same time appears twice')
        return sorted(v)


class Colors(Section):
    @model_validator(mode='after')
    def _hex(self):
        bad = {k: v for k, v in (self.model_extra or {}).items() if not (isinstance(v, str) and HEX.match(v))}
        if bad:
            raise ValueError(f'colors must be #RRGGBB: {bad}')
        return self


class Fonts(Section):
    display: str = Field(min_length=1)
    body: str = Field(min_length=1)


class Brand(Section):
    logo: str = ''
    colors: Colors
    fonts: Fonts
    look: Literal['standard', 'minimal'] = 'standard'  # minimal: near-black field, hairlines, a small top label (scenes.MINIMAL_CSS)


class Voice(Section):
    engine: str = 'voxcpm'
    speed: float = Field(1.0, ge=0.5, le=2.0)
    cfg: float = Field(2.0, ge=0.0, le=10.0)
    steps: int = Field(20, ge=1, le=200)
    pause_ms: int = Field(110, ge=0, le=2000)
    default_voice: Literal['male', 'female'] = 'male'  # the voice that comes with Newsreel, when no one recorded theirs
    aligner: Literal['whisper', 'whisperx'] = 'whisper'  # word timings of the captions; whisperx is optional (audio.whisperx_words)


PROVIDER = Literal['claude-code', 'codex-cli', 'anthropic-api', 'openai-compatible']


class LocalLlm(Section):
    """A model on this machine or network (Ollama, llama.cpp, LM Studio...) for the hybrid draft or the judge."""
    provider: PROVIDER = 'openai-compatible'
    base_url: Optional[HttpUrl] = None
    model: Optional[str] = None
    digest: Optional[str] = Field(default=None, pattern=r'^(sha256:)?[0-9a-f]{12,64}$')


class JudgeLlm(Section):
    provider: Optional[PROVIDER] = None
    model: Optional[str] = None


class StageLlm(Section):
    provider: Optional[PROVIDER] = None
    cloud: Optional[Literal['openai', 'gemini', 'openrouter', 'groq', 'deepseek', 'mistral']] = None
    model: Optional[str] = None
    base_url: Optional[HttpUrl] = None

    @model_validator(mode='after')
    def _one(self):
        if self.cloud and self.provider not in (None, 'openai-compatible'):
            raise ValueError('a stage runs on a cloud model or on a provider, not both')
        if self.provider == 'codex-cli' and self.base_url:
            raise ValueError('Codex runs with its own login; it takes no base_url')
        return self


class Llm(Section):
    """Which model writes the scripts (Phase 3, #55). Empty model = whatever the agent running the routine uses."""
    provider: PROVIDER = 'claude-code'
    model: Optional[str] = None
    effort: Optional[Literal['low', 'medium', 'high', 'xhigh', 'max']] = None
    mode: Literal['claude', 'hybrid', 'local'] = 'claude'
    local: LocalLlm = LocalLlm()
    judge: JudgeLlm = JudgeLlm()
    # Who does each production stage (research, script, factcheck, packaging, shorts): {"provider": ..., "model": ...}
    # or {"cloud": "openai" | "gemini" | ..., "model": ...}. A stage left out uses the writer above (newsreel/llm.py).
    stages: dict[str, StageLlm] = {}

    @field_validator('stages')
    @classmethod
    def _stages(cls, v):
        from .llm import STAGES
        bad = sorted(set(v) - {k for k, _l in STAGES})
        if bad:
            raise ValueError(f'unknown production stages: {bad}')
        return v

    @model_validator(mode='after')
    def _hybrid_needs_local(self):
        if self.mode in ('hybrid', 'local') and not self.local.model:
            raise ValueError(f'mode "{self.mode}" needs llm.local.model (e.g. "qwen3:8b")')
        return self


class Source(Section):
    """A news source the research step reads (#48)."""
    name: str = Field(min_length=1, max_length=80)
    url: HttpUrl
    kind: Literal['site', 'rss', 'newsletter', 'social', 'repository', 'other'] = 'site'
    enabled: bool = True
    weight: float = Field(1.0, ge=0.0, le=5.0)
    beats: list[str] = []
    keywords: list[str] = []  # when set, only items that mention one of these words are read (for busy general feeds)


class Experiments(Section):
    """Experiment gates (#76): a third-party logo on a thumbnail is off unless
    the owner explicitly opts in, accepting the trademark risk."""
    third_party_logo_opt_in: bool = False


class Paths(Section):
    episodes: str = 'episodes'
    data: str = 'data'


class Content(Section):
    """What the channel makes (#92; chosen by the setup wizard's channel template, #94)."""
    type: Literal['news-episode', 'long-form', 'podcast', 'explainer', 'tutorial', 'ranking', 'story', 'review', 'curiosities',
                  'text-post'] = 'news-episode'
    template: Optional[str] = None
    pipeline: dict = {}

    @field_validator('pipeline')
    @classmethod
    def _pipeline(cls, v):
        from .content import TYPES
        known = set().union(*(t.keys() for t in TYPES.values()))
        bad = sorted(set(v) - known)
        if bad:
            raise ValueError(f'unknown pipeline keys {bad}; known: {sorted(known)}')
        m = v.get('minutes')
        if m is not None and not (isinstance(m, list) and len(m) == 2 and all(isinstance(x, (int, float)) and x >= 0 for x in m) and m[0] <= m[1]):
            raise ValueError('pipeline.minutes must be [min, max] in minutes')
        return v


class Distribution(Section):
    """Settings shared by the social publishers (newsreel/social/, #73 #74)."""
    ai_generated: bool = True
    utm_medium: str = 'social'
    public_video_base: str = Field('', pattern=r'^(https://\S+)?$')


SOCIAL = ('threads', 'instagram', 'facebook', 'bluesky', 'x', 'linkedin')


class Learning(Section):
    """Learning from the channel's past posts (newsreel/channel_import.py, newsreel/learn.py)."""
    import_on_connect: bool = True   # import an account's past posts as soon as it is connected
    include_x: bool = False          # X bills every post read under pay-per-use
    history_scopes: Optional[bool] = None  # read scopes of oauth.HISTORY_SCOPES: None = only with the project's apps, True = always, False = never


class Config(Section):
    environment: Literal['production', 'staging'] = 'production'
    content: Content = Content()
    channel: Channel
    schedule: Schedule
    brand: Brand
    voice: Voice = Voice()
    llm: Llm = Llm()
    sources: list[Source] = []
    paths: Paths = Paths()
    experiments: Experiments = Experiments()
    distribution: Distribution = Distribution()
    learning: Learning = Learning()
    platforms: dict = {}

    @field_validator('platforms')
    @classmethod
    def _slots(cls, v):
        bad = [f'{p}.slots: {x!r} is not HH:MM' for p in ('tiktok', *SOCIAL) for x in ((v.get(p) or {}).get('slots') or []) if not HHMM.match(str(x))]
        bad += [f'{p}.publish_via must be "api"' for p in SOCIAL if (v.get(p) or {}).get('publish_via', 'api') != 'api']
        if bad:
            raise ValueError('; '.join(bad))
        return v

    @field_validator('sources')
    @classmethod
    def _unique(cls, v):
        names = [s.name.casefold() for s in v]; urls = [str(s.url).rstrip('/') for s in v]
        dup = {n for n in names if names.count(n) > 1} | {u for u in urls if urls.count(u) > 1}
        if dup:
            raise ValueError(f'repeated sources: {sorted(dup)}')
        return v


# ------------------------------------------------------------------ helpers
def defaults() -> dict:
    return util.read(util.EXAMPLE)


def user() -> dict:
    return util.read(util.CONFIG) if util.CONFIG.exists() else {}


def merged(user_data: dict | None = None) -> dict:
    return util._merge(defaults(), user() if user_data is None else user_data)


def errors(exc: ValidationError) -> list[str]:
    return [f'{".".join(str(p) for p in e["loc"]) or "config"}: {e["msg"]}' for e in exc.errors()]


def validate(data: dict | None = None) -> list[str]:
    """Readable errors of the merged configuration (empty list = valid)."""
    try:
        Config.model_validate(merged() if data is None else data)
        return []
    except ValidationError as e:
        return errors(e)


def delta(full, base):
    """What `full` has that `base` does not have, recursively. Lists and scalars are compared whole."""
    if isinstance(full, dict) and isinstance(base, dict):
        out = {}
        for k, v in full.items():
            if k not in base:
                out[k] = copy.deepcopy(v)
            else:
                d = delta(v, base[k])
                if d is not _SAME:
                    out[k] = d
        return out if out else _SAME
    return _SAME if full == base else copy.deepcopy(full)


_SAME = object()


def user_delta(full: dict) -> dict:
    d = delta(full, defaults())
    return {} if d is _SAME else d


def backups_dir() -> Path:
    return util.CONFIG.parent / 'backups'


def _atomic_write(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.channel-', suffix='.json', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n'); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def backup() -> Path | None:
    if not util.CONFIG.exists():
        return None
    d = backups_dir(); d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    f = d / f'channel-{stamp}.json'
    f.write_bytes(util.CONFIG.read_bytes())
    for old in sorted(d.glob('channel-*.json'))[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)
    return f


def backups() -> list[str]:
    d = backups_dir()
    return sorted((f.name for f in d.glob('channel-*.json')), reverse=True) if d.exists() else []


def save(patch: dict, replace: tuple[str, ...] = ()) -> dict:
    """Merge `patch` into the user's configuration, validate, write the delta. `replace` lists top-level
    sections the patch replaces whole (for lists of objects such as `sources`)."""
    current = user()
    new_user = util._merge(current, {k: v for k, v in patch.items() if k not in replace})
    for k in replace:
        if k in patch:
            new_user[k] = copy.deepcopy(patch[k])
    full = merged(new_user)
    problems = validate(full)
    if problems:
        return {'ok': False, 'saved': False, 'errors': problems}
    out = user_delta(full)
    for k in replace:  # an empty list the user chose must survive even if the default is also empty
        if k in patch and k not in out and k in current:
            out[k] = copy.deepcopy(patch[k])
    if out == current:
        return {'ok': True, 'saved': False, 'note': 'nothing changed'}
    b = backup()
    _atomic_write(util.CONFIG, out)
    util.reload_config()
    return {'ok': True, 'saved': True, 'backup': b.name if b else None, 'file': str(util.CONFIG)}


def restore(name: str | None = None) -> dict:
    names = backups()
    if not names:
        raise SystemExit('No backup of config/channel.json yet.')
    name = name or names[0]
    if name not in names:
        raise SystemExit(f'No backup named {name}')
    data = util.read(backups_dir() / name)
    problems = validate(merged(data))
    if problems:
        return {'ok': False, 'restored': False, 'errors': problems}
    b = backup()
    _atomic_write(util.CONFIG, data)
    util.reload_config()
    return {'ok': True, 'restored': name, 'backup_of_current': b.name if b else None}


def check() -> dict:
    problems = validate()
    return {'ok': not problems, 'errors': problems, 'file': str(util.CONFIG), 'exists': util.CONFIG.exists()}
