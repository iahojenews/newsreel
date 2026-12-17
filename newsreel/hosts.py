"""One host or several (#12 of the 16/12 plan).

`host` (name, role, tone) and `voice` (reference recording, speed) describe the channel's main host. A channel that
wants a conversation adds the others in `hosts` and turns on `presentation.mode: "conversation"`:

    "hosts": [{"id": "leticia", "name": "Letícia", "role": "co-host", "tone": "curious",
               "reference_wav": "brand/voice/leticia.wav", "speed": 1.15}],
    "presentation": {"mode": "conversation"}

The script then gives each turn a `speaker` (a host id; the main host is "host"), and the voice of each turn comes from
that host's reference recording and speed. Without a conversation, every turn is the main host, as before.
"""
from __future__ import annotations

from .util import cfg

MAIN = 'host'


def all_hosts() -> list[dict]:
    main = {'id': MAIN, 'name': cfg('host.name') or 'Host', 'role': cfg('host.role') or 'host', 'tone': cfg('host.tone') or '',
            'reference_wav': cfg('voice.reference_wav') or '', 'prompt_wav': cfg('voice.prompt_wav') or '',
            'prompt_text': cfg('voice.prompt_text') or '', 'speed': float(cfg('voice.speed') or 1.0)}
    out = [main]
    for h in cfg('hosts') or []:
        if h.get('id') and h['id'] != MAIN and h.get('name'):
            out.append({'role': 'co-host', 'tone': '', 'reference_wav': '', 'prompt_wav': '', 'prompt_text': '', 'speed': 1.0, **h})
    return out


def conversation() -> bool:
    return (cfg('presentation.mode') or 'solo') == 'conversation' and len(all_hosts()) > 1


def voice_for(speaker: str | None) -> dict:
    hs = {h['id']: h for h in all_hosts()}
    return hs.get(speaker or MAIN) or hs[MAIN]


def brief() -> str:
    """What the writer is told about the hosts of a conversation."""
    hs = all_hosts()
    lines = '\n'.join(f"- {h['id']}: {h['name']}, {h['role']}" + (f", {h['tone']}" if h.get('tone') else '') for h in hs)
    return ('\n\nThis episode is a conversation between these hosts (use the id in "speaker" on every turn):\n' + lines +
            f'\nThe main host ({hs[0]["name"]}) opens and closes. Alternate naturally: the co-hosts ask what the audience would ask, '
            'add context and push back when something is unclear; nobody reads a list. Every fact still comes from the sources.')


def schema(base: dict) -> dict:
    """The draft schema with `speaker` required on every turn (one of the host ids)."""
    import copy
    s = copy.deepcopy(base)
    turn = s['properties']['script_turns']['items']
    turn['properties']['speaker'] = {'type': 'string', 'enum': [h['id'] for h in all_hosts()]}
    turn['required'] = [*turn['required'], 'speaker']
    return s
