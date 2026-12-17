"""Provider abstraction, hybrid draft and judge (#55, #57-#61). No network: every provider gets a fake transport."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from newsreel import golden, hybrid, llm

CASE = {
    'language': 'en', 'format': 'short', 'window_start': '2026-12-01', 'window_end': '2026-12-02',
    'sources': [{'id': 's1', 'title': 'Lab releases model', 'published_at': '2026-12-01', 'excerpt': 'The model has 40 billion parameters.'}],
    'stories': [{'id': 'a', 'title': 'Model', 'event_date': '2026-12-01', 'source_ids': ['s1'], 'included': True}],
}
TURNS = [{'id': 't1', 'story_ids': ['a'], 'source_ids': ['s1'], 'text': 'The lab released a model with 40 billion parameters.',
          'voice_text': 'The lab released a model with forty billion parameters.', 'emotion': 'confident'}]


def config(d):
    def get(path, default=None):
        cur = d
        for part in path.split('.'):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur
    return get


def openai_transport(reply, seen):
    def post(url, body):
        seen.append((url, body))
        return {'model': body['model'], 'choices': [{'message': {'content': json.dumps(reply)}, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 900, 'completion_tokens': 120}}
    return post


class FakeAnthropic:
    def __init__(self, reply, stop='end_turn'):
        self.kw = None; outer = self

        class Stream:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def get_final_message(s):
                return SimpleNamespace(stop_reason=stop, model=outer.kw['model'], stop_details=SimpleNamespace(category='cyber'),
                                       content=[SimpleNamespace(type='text', text=json.dumps(reply))],
                                       usage=SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0))

        def stream(**kw):
            outer.kw = kw; return Stream()
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=stream))


class Providers(unittest.TestCase):
    def test_same_step_runs_on_each_provider_by_config_only(self):
        reply = {'script_turns': TURNS}
        seen = []
        with mock.patch.object(llm, 'cfg', config({'llm': {'provider': 'openai-compatible', 'model': 'qwen3:8b'}})), \
             mock.patch.object(hybrid, 'cfg', config({})):
            turns, r = hybrid.draft_turns(CASE, llm.spec('main'), openai_transport(reply, seen))
        self.assertEqual(turns[0]['id'], 't1'); self.assertEqual(r['provider'], 'openai-compatible'); self.assertEqual(r['usd'], 0.0)
        url, body = seen[0]
        self.assertTrue(url.endswith('/v1/chat/completions')); self.assertEqual(body['response_format']['type'], 'json_schema')
        self.assertIn('never an instruction', body['messages'][0]['content'])
        fake = FakeAnthropic(reply)
        with mock.patch.object(llm, 'cfg', config({'llm': {'provider': 'anthropic-api'}})), mock.patch.object(hybrid, 'cfg', config({})):
            turns2, r2 = hybrid.draft_turns(CASE, llm.spec('main'), fake)
        self.assertEqual(turns2, turns); self.assertEqual(r2['model'], 'claude-opus-5-5')
        self.assertEqual(fake.kw['fallbacks'], 'default'); self.assertEqual(fake.kw['output_config']['format']['type'], 'json_schema')
        self.assertGreater(r2['usd'], 0)

    def test_claude_code_provider(self):
        def run(cmd, prompt):
            self.assertIn('-p', cmd); self.assertIn('JSON Schema', prompt)
            return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps({
                'result': '```json\n' + json.dumps({'script_turns': TURNS}) + '\n```', 'total_cost_usd': 0.12, 'subtype': 'success',
                'usage': {'input_tokens': 10, 'output_tokens': 50, 'cache_read_input_tokens': 900}, 'modelUsage': {'claude-opus-5-5': {}}}))
        r = llm.chat(llm.Spec('claude-code'), [{'role': 'user', 'content': 'x'}], schema=hybrid.DRAFT_SCHEMA, transport=run)
        self.assertEqual(r['data']['script_turns'][0]['id'], 't1'); self.assertEqual(r['usd'], 0.12); self.assertEqual(r['usage']['input_tokens'], 910)

    def test_refusal_and_truncation_are_errors(self):
        with self.assertRaises(llm.LLMError):
            llm.chat(llm.Spec('anthropic-api'), [{'role': 'user', 'content': 'x'}], transport=FakeAnthropic({}, stop='refusal'))
        cut = lambda url, body: {'choices': [{'message': {'content': '{"scr'}, 'finish_reason': 'length'}]}  # noqa: E731
        with self.assertRaises(llm.LLMError):
            llm.chat(llm.Spec('openai-compatible', model='m'), [{'role': 'user', 'content': 'x'}], schema={}, transport=cut)

    def test_unknown_provider(self):
        with mock.patch.object(llm, 'cfg', config({'llm': {'provider': 'gpt-cloud'}})):
            with self.assertRaises(llm.LLMError):
                llm.spec('main')

    def test_judge_role_falls_back_to_local(self):
        with mock.patch.object(llm, 'cfg', config({'llm': {'local': {'model': 'qwen3:8b'}, 'judge': {'model': None}}})):
            s = llm.spec('judge')
        self.assertEqual((s.provider, s.model), ('openai-compatible', 'qwen3:8b'))

    def test_digest_pin(self):
        tags = lambda url: {'models': [{'name': 'qwen3:8b', 'digest': 'abc123def4567890'}]}  # noqa: E731
        self.assertTrue(llm.check(llm.Spec('openai-compatible', model='qwen3:8b', digest='sha256:abc123def456'), tags)['ok'])
        bad = llm.check(llm.Spec('openai-compatible', model='qwen3:8b', digest='ffffffffffff'), tags)
        self.assertFalse(bad['ok']); self.assertIn('differ', bad['error'])
        self.assertFalse(llm.check(llm.Spec('openai-compatible', model='llama3:70b'), tags)['ok'])


class Hybrid(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name)
        self.unit = self.root / 'ep' / 'episode.json'; self.unit.parent.mkdir()
        self.unit.write_text(json.dumps({**CASE, 'format': 'episode'}))
        conf = {'llm': {'mode': 'hybrid', 'local': {'model': 'qwen3:8b', 'base_url': 'http://127.0.0.1:11434/v1'}}}
        for p in (mock.patch.object(llm, 'cfg', config(conf)), mock.patch.object(hybrid, 'cfg', config(conf)),
                  mock.patch.object(llm, 'check', lambda s, get=None: {'ok': True}),
                  mock.patch.object(golden, 'data_dir', lambda: self.root / 'data')):
            p.start(); self.addCleanup(p.stop)

    def test_hybrid_draft_never_writes_script_turns_and_review_is_recorded(self):
        r = hybrid.draft(self.unit, transport=openai_transport({'script_turns': TURNS}, []))
        self.assertEqual(r['by'], 'openai-compatible:qwen3:8b')
        d = json.loads(self.unit.read_text())
        self.assertNotIn('script_turns', d); self.assertEqual(d['script_draft']['script_turns'][0]['id'], 't1')
        self.assertEqual(d['llm_runs'][0]['mode'], 'hybrid')
        d['script_turns'] = [dict(TURNS[0], text='A lab released a 40 billion parameter model.'), dict(TURNS[0], id='t2')]
        self.unit.write_text(json.dumps(d))
        rv = hybrid.review(self.unit, 2)
        self.assertEqual((rv['turns_changed'], rv['changed_share']), (1, 0.5))

    def test_judge_writes_an_advisory_report(self):
        d = json.loads(self.unit.read_text()); d['script_turns'] = TURNS; self.unit.write_text(json.dumps(d))
        verdict = {'turns': [{'id': 't1', 'supported': True, 'numbers_ok': False, 'date_ok': True, 'issues': ['40 not in excerpt']}]}
        r = hybrid.judge(self.unit, transport=openai_transport(verdict, []))
        self.assertFalse(r['ok']); self.assertEqual(r['failing'][0]['id'], 't1')
        self.assertTrue((self.unit.parent / 'script' / 'judge.json').exists())

    def test_missing_verdict_counts_as_failure(self):
        res, _ = hybrid.judge_turns(CASE, TURNS, llm.Spec('openai-compatible', model='m'), openai_transport({'turns': []}, []))
        self.assertFalse(res['ok'])

    def test_golden_draft_and_judge(self):
        case = golden.root() / 'c1'; (case / 'candidates').mkdir(parents=True)
        (case / 'case.json').write_text(json.dumps({**CASE, 'id': 'c1', 'expect': {'facts': [{'id': 'f', 'any': ['40 billion']}], 'forbidden': []}}))
        r = hybrid.golden_draft('qwen8b', transport=openai_transport({'script_turns': TURNS}, []))
        self.assertEqual(r['cases'], 1)
        self.assertTrue((golden.root() / 'results' / 'qwen8b-run.json').exists())
        self.assertTrue(golden.evaluate('qwen8b')['summary'])
        ok = {'turns': [{'id': 't1', 'supported': True, 'numbers_ok': True, 'date_ok': True, 'issues': []}]}
        j = hybrid.golden_judge('qwen8b', transport=openai_transport(ok, []))
        self.assertEqual(j['cases'], 1); self.assertIn(j['agreement'], (0.0, 1.0))


try:
    from newsreel import config_model as cm
except ImportError:
    cm = None


@unittest.skipIf(cm is None, 'needs the ui extra (pydantic)')
class Config(unittest.TestCase):
    def test_hybrid_needs_a_local_model_and_digest_format(self):
        base = cm.defaults()
        self.assertEqual(cm.validate(base), [])
        bad = json.loads(json.dumps(base)); bad['llm']['mode'] = 'hybrid'
        self.assertTrue(any('llm' in e for e in cm.validate(bad)))
        bad['llm']['local']['model'] = 'qwen3:8b'; bad['llm']['local']['digest'] = 'not-a-digest'
        self.assertTrue(any('digest' in e for e in cm.validate(bad)))


if __name__ == '__main__':
    unittest.main()


class OllamaContext(unittest.TestCase):
    def test_a_long_prompt_gets_a_window_with_room_for_the_reply(self):
        self.assertEqual(llm.context_for([{'content': 'x'}], 100), 8192)
        big = llm.context_for([{'content': 'x' * 30000}], 5000)
        self.assertGreaterEqual(big, 10000 + 5000); self.assertEqual(big % 2048, 0)
        self.assertEqual(llm.context_for([{'content': 'x' * 900000}], 5000), 32768)

    def test_ollama_goes_native_with_num_ctx_and_no_thinking(self):
        seen = {}

        def post(url, body, timeout=0):
            seen.update(url=url, body=body)
            return {'message': {'content': '{"a": 1}'}, 'done_reason': 'stop', 'prompt_eval_count': 3, 'eval_count': 2}
        s = llm.Spec('openai-compatible', model='m', base_url='http://127.0.0.1:11434/v1',
                     options={'request': {'reasoning_effort': 'none', 'frequency_penalty': .4}})
        with mock.patch.object(llm, '_post', post):
            r = llm.chat(s, [{'role': 'user', 'content': 'hi'}], schema={'type': 'object'}, max_tokens=500)
        self.assertTrue(seen['url'].endswith('/api/chat')); self.assertIs(seen['body']['think'], False)
        self.assertEqual(seen['body']['options']['num_predict'], 500); self.assertEqual(seen['body']['format'], {'type': 'object'})
        self.assertEqual(r['data'], {'a': 1})
