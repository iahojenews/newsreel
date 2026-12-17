"""LLM providers behind one interface (#55), so a pipeline step can run on Claude or on a local model by
configuration only. Providers move text; they hold no editorial rules (those live in newsreel/prompts/ and
the skill's guides) and they never see a token value in a prompt.

Configuration (`config/channel.json` -> `llm`):

    "llm": {
      "provider": "claude-code" | "anthropic-api" | "openai-compatible",   # the main writer
      "model": null, "effort": null,
      "mode": "claude" | "hybrid" | "local",  # hybrid: local draft, Claude reviews (#59);
      #                                        local: local draft, owner + checks review, no paid licence (#98)
      "local": {"provider": "openai-compatible", "base_url": "http://127.0.0.1:11434/v1",
                "model": "qwen3:8b", "digest": null},                     # digest pins the weights (#61)
      "judge": {"provider": "openai-compatible", "model": null}           # the verifier (#60); null = local
    }

- `claude-code`: the `claude` CLI in print mode (`claude -p`), the same login the routine uses.
- `anthropic-api`: the official `anthropic` SDK (the `llm` extra); the key comes from ANTHROPIC_API_KEY or
  `ant auth login`, never from this file.
- `openai-compatible`: any /v1/chat/completions server: Ollama, llama.cpp, LM Studio, vLLM. Plain HTTP,
  no extra package.

Every call returns the same dict: text, data (parsed JSON when a schema was given), provider, model,
seconds, usage {input_tokens, output_tokens}, usd (list price when known, else None) and stop.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from . import util
from .util import cfg

PROVIDERS = ('claude-code', 'anthropic-api', 'openai-compatible')
DEFAULT_ANTHROPIC_MODEL = 'claude-opus-5-5'
DEFAULT_LOCAL_URL = 'http://127.0.0.1:11434/v1'


class LLMError(RuntimeError):
    pass


@dataclass
class Spec:
    provider: str
    model: str | None = None
    effort: str | None = None
    base_url: str | None = None
    digest: str | None = None
    options: dict = field(default_factory=dict)

    @property
    def label(self):
        return f'{self.provider}:{self.model or "default"}'


def spec(role: str = 'main', **override) -> Spec:
    """The provider for a role: main (the writer), local (hybrid draft) or judge."""
    c = cfg('llm') or {}
    if role == 'main':
        base = {k: c.get(k) for k in ('provider', 'model', 'effort', 'base_url')}
    elif role in ('local', 'judge'):
        local = {'provider': 'openai-compatible', 'base_url': DEFAULT_LOCAL_URL, **{k: v for k, v in (c.get('local') or {}).items() if v}}
        judge = {k: v for k, v in (c.get('judge') or {}).items() if v} if role == 'judge' else {}
        if judge.get('provider') and judge['provider'] != local['provider']:
            local = {}  # a hosted judge does not inherit the local model's name, URL or digest
        base = {**local, **judge}
    else:
        raise ValueError(f'unknown role {role!r}')
    base.update({k: v for k, v in override.items() if v is not None})
    base['provider'] = base.get('provider') or 'claude-code'
    if base['provider'] not in PROVIDERS:
        raise LLMError(f"llm provider {base['provider']!r} is not one of {', '.join(PROVIDERS)}")
    known = {k: base.pop(k, None) for k in ('provider', 'model', 'effort', 'base_url', 'digest')}
    return Spec(**known, options=base)


def _usd(model, usage):
    try:
        from . import cost
        return cost.dollars(model, {'input': usage.get('input_tokens', 0), 'output': usage.get('output_tokens', 0)})
    except Exception:  # noqa: BLE001 - unknown model or local: no price
        return None


def _parse(text: str):
    t = (text or '').strip()
    if t.startswith('```'):
        t = t.split('\n', 1)[1].rsplit('```', 1)[0]
    try:
        return json.loads(t)
    except ValueError:
        a, b = t.find('{'), t.rfind('}')
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise


def chat(s: Spec, messages: list[dict], system: str = '', schema: dict | None = None, max_tokens: int = 16000,
         transport=None) -> dict:
    """One request. `messages` are [{'role': 'user'|'assistant', 'content': str}]. With `schema`, the
    reply must be JSON that matches it; `data` holds the parsed value."""
    fn = {'claude-code': _claude_code, 'anthropic-api': _anthropic, 'openai-compatible': _openai}[s.provider]
    t0 = time.monotonic()
    r = fn(s, messages, system, schema, max_tokens, transport)
    r.update(provider=s.provider, seconds=round(time.monotonic() - t0, 2))
    r.setdefault('model', s.model)
    r.setdefault('usage', {})
    if 'usd' not in r:
        r['usd'] = _usd(r['model'], r['usage']) if s.provider != 'openai-compatible' else 0.0
    try:
        from . import ledger
        ledger.charge(r['usd'], r.get('model'), r.get('seconds', 0))
    except (OSError, ValueError):  # the cost record never stops a call
        pass
    if schema is not None and 'data' not in r:
        try:
            r['data'] = _parse(r.get('text', ''))
        except ValueError as e:
            raise LLMError(f'{s.label} did not return valid JSON: {e}') from None
    return r


# ------------------------------------------------------------------ claude-code
def _claude_code(s, messages, system, schema, max_tokens, transport):
    exe = util.claude_exe()
    if not exe and transport is None:
        raise LLMError('claude CLI not found: install Claude Code or pick another llm.provider')
    prompt = '\n\n'.join(f'[{m["role"]}]\n{m["content"]}' for m in messages) if len(messages) > 1 else messages[0]['content']
    if schema is not None:
        prompt += '\n\nReply with JSON only, matching this JSON Schema:\n' + json.dumps(schema, ensure_ascii=False)
    cmd = [exe or 'claude', '-p', '--output-format', 'json']
    if system:
        cmd += ['--append-system-prompt', system]
    if s.model:
        cmd += ['--model', s.model]
    run = transport or (lambda c, i: subprocess.run(c, input=i, capture_output=True, text=True, encoding='utf-8', timeout=3600))
    p = run(cmd, prompt)
    if p.returncode:
        raise LLMError(f'claude -p failed: {(p.stderr or p.stdout)[-800:]}')
    out = json.loads(p.stdout)
    u = out.get('usage') or {}
    models = list((out.get('modelUsage') or {}).keys())
    return {'text': out.get('result', ''), 'model': s.model or (models[0] if models else None), 'stop': out.get('subtype'),
            'usage': {'input_tokens': u.get('input_tokens', 0) + u.get('cache_read_input_tokens', 0) + u.get('cache_creation_input_tokens', 0),
                      'output_tokens': u.get('output_tokens', 0)},
            'usd': out.get('total_cost_usd')}


# ------------------------------------------------------------------ anthropic-api
def _anthropic(s, messages, system, schema, max_tokens, transport):
    if transport is None:
        try:
            import anthropic
        except ImportError:
            raise LLMError('anthropic-api needs the llm extra: pip install -e ".[llm]"') from None
        client = anthropic.Anthropic()  # ANTHROPIC_API_KEY, or the profile from `ant auth login`
    else:
        client = transport
    model = s.model or DEFAULT_ANTHROPIC_MODEL
    oc = {'effort': s.effort or 'high'}
    if schema is not None:
        oc['format'] = {'type': 'json_schema', 'schema': schema}
    kw = dict(model=model, max_tokens=max_tokens, messages=messages, output_config=oc,
              betas=['server-side-fallback-2026-07-01'], fallbacks='default')  # a policy decline is retried on another model
    if system:
        kw['system'] = system
    with client.beta.messages.stream(**kw) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == 'refusal':
        cat = getattr(getattr(msg, 'stop_details', None), 'category', None)
        raise LLMError(f'{model} declined the request ({cat or "no category"})')
    text = ''.join(b.text for b in msg.content if getattr(b, 'type', '') == 'text')
    u = msg.usage
    usage = {'input_tokens': (u.input_tokens or 0) + (getattr(u, 'cache_read_input_tokens', 0) or 0),
             'output_tokens': u.output_tokens or 0}
    if msg.stop_reason == 'max_tokens':
        raise LLMError(f'{model} stopped at max_tokens ({max_tokens}); the reply is incomplete')
    return {'text': text, 'model': msg.model, 'stop': msg.stop_reason, 'usage': usage}


# ------------------------------------------------------------------ openai-compatible (Ollama, llama.cpp...)
def _post(url, body, timeout=3600):
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    key = os.environ.get('NEWSREEL_LOCAL_LLM_KEY')  # most local servers need none
    if key:
        req.add_header('Authorization', f'Bearer {key}')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise LLMError(f'{url}: HTTP {e.code} {e.read()[:400]!r}') from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise LLMError(f'{url}: {e} (is the local server running? `ollama serve`)') from None


def _openai(s, messages, system, schema, max_tokens, transport):
    if not s.model:
        raise LLMError('openai-compatible needs a model name (llm.local.model, e.g. "qwen3:8b")')
    base = (s.base_url or DEFAULT_LOCAL_URL).rstrip('/')
    msgs = ([{'role': 'system', 'content': system}] if system else []) + messages
    if transport is None and base.endswith(':11434/v1'):
        try:
            return _ollama_chat(s, base[:-3], msgs, schema, max_tokens)
        except _NotNative:
            pass
    body = {'model': s.model, 'messages': msgs, 'max_tokens': max_tokens, 'stream': False, **s.options.get('request', {})}
    if schema is not None:
        body['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'reply', 'schema': schema, 'strict': True}}
    out = (transport or _post)(f'{base}/chat/completions', body)
    choice = (out.get('choices') or [{}])[0]
    u = out.get('usage') or {}
    if choice.get('finish_reason') == 'length':
        raise LLMError(f'{s.model} stopped at max_tokens ({max_tokens}); the reply is incomplete')
    return {'text': (choice.get('message') or {}).get('content') or '', 'model': out.get('model') or s.model,
            'stop': choice.get('finish_reason'),
            'usage': {'input_tokens': u.get('prompt_tokens', 0), 'output_tokens': u.get('completion_tokens', 0)}}


class _NotNative(Exception):
    pass


def context_for(msgs, max_tokens, cap=32768):
    """Ollama gives every model a 4,096-token window unless asked: a long prompt then leaves no room for the reply,
    which stops mid-JSON (it looks like max_tokens). Room for the prompt (about 3 characters a token in Portuguese)
    plus the reply, rounded up to 2,048."""
    need = sum(len(m.get('content') or '') for m in msgs) // 3 + min(max_tokens, 8000) + 512
    return min(cap, max(8192, -(-need // 2048) * 2048))


def _ollama_chat(s, root, msgs, schema, max_tokens):
    """Ollama's own endpoint, which takes the context size (num_ctx) and turns thinking off (think: false);
    its OpenAI-compatible one takes neither."""
    req = s.options.get('request', {})
    opts = {'num_ctx': int(s.options.get('num_ctx') or context_for(msgs, max_tokens)), 'num_predict': max_tokens}
    if req.get('frequency_penalty') is not None:
        opts['frequency_penalty'] = req['frequency_penalty']
    if req.get('temperature') is not None:
        opts['temperature'] = req['temperature']
    body = {'model': s.model, 'messages': msgs, 'stream': False, 'options': opts}
    if req.get('reasoning_effort') == 'none':
        body['think'] = False
    if schema is not None:
        body['format'] = schema
    try:
        out = _post(f'{root}/api/chat', body)
    except LLMError as e:
        if 'HTTP 404' in str(e):
            raise _NotNative from None
        raise
    if out.get('done_reason') == 'length':
        raise LLMError(f'{s.model} stopped at max_tokens ({max_tokens}); the reply is incomplete')
    return {'text': (out.get('message') or {}).get('content') or '', 'model': out.get('model') or s.model, 'stop': out.get('done_reason'),
            'usage': {'input_tokens': out.get('prompt_eval_count', 0), 'output_tokens': out.get('eval_count', 0)}}


# ------------------------------------------------------------------ local model facts (#57, #61)
def _ollama_root(s: Spec):
    base = (s.base_url or DEFAULT_LOCAL_URL).rstrip('/')
    return base[:-3] if base.endswith('/v1') else base


def ollama_models(s: Spec, get=None):
    """Installed models with their digest (Ollama's /api/tags), or None when the server is not Ollama."""
    get = get or (lambda u: json.loads(urllib.request.urlopen(u, timeout=5).read()))
    try:
        return {m['name']: m.get('digest') for m in get(_ollama_root(s) + '/api/tags').get('models', [])}
    except Exception:  # noqa: BLE001
        return None


def memory(s: Spec, get=None):
    """Bytes the loaded model uses in total and in VRAM (Ollama's /api/ps), when the server tells."""
    get = get or (lambda u: json.loads(urllib.request.urlopen(u, timeout=5).read()))
    try:
        for m in get(_ollama_root(s) + '/api/ps').get('models', []):
            if m.get('name') == s.model or m.get('model') == s.model:
                return {'bytes': m.get('size'), 'vram_bytes': m.get('size_vram')}
    except Exception:  # noqa: BLE001
        pass
    return None


def check(s: Spec, get=None):
    """Is the model there and, when llm.local.digest is set, is it exactly those weights (#61)?"""
    if s.provider != 'openai-compatible':
        return {'ok': True, 'provider': s.provider, 'note': 'hosted model: nothing to pin locally'}
    models = ollama_models(s, get)
    if models is None:
        return {'ok': not s.digest, 'model': s.model, 'note': 'not an Ollama server: cannot read digests',
                **({'error': 'llm.local.digest is set but the server cannot report digests'} if s.digest else {})}
    if s.model not in models:
        return {'ok': False, 'model': s.model, 'error': f'{s.model} is not installed: ollama pull {s.model}', 'installed': sorted(models)}
    d = models[s.model] or ''
    if s.digest and not d.startswith(s.digest.removeprefix('sha256:')):
        return {'ok': False, 'model': s.model, 'digest': d, 'expected': s.digest,
                'error': 'the installed weights differ from llm.local.digest (pull the pinned version or update the pin)'}
    return {'ok': True, 'model': s.model, 'digest': d, 'pinned': bool(s.digest)}
