"""Local LLM research harness (#57 PoC, #58 locales, #63 decision). Synthetic cases, fake transports:
no network, no model download, no credentials."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import golden, llm_research

CASE = {
    'language': 'en', 'format': 'short', 'window_start': '2026-12-01', 'window_end': '2026-12-02',
    'sources': [{'id': 's1', 'title': 'Lab releases model', 'published_at': '2026-12-01',
                 'excerpt': 'The model has 40 billion parameters.'}],
    'stories': [{'id': 'a', 'title': 'Model', 'event_date': '2026-12-01', 'source_ids': ['s1'], 'included': True}],
    'expect': {'facts': [{'id': 'size', 'any': ['40 billion parameters']}], 'forbidden': [], 'excluded_story_ids': []},
}
GOOD = [{'id': 't1', 'story_ids': ['a'], 'source_ids': ['s1'], 'emotion': 'confident', 'pause_after_ms': 100,
         'text': 'The lab released a model with 40 billion parameters.',
         'voice_text': 'The lab released a model with forty billion parameters.'}]
BAD = [dict(GOOD[0], text='The lab released a model with 70 billion parameters.',
            voice_text='The lab released a model with seventy billion parameters.')]


def transport(turns, prompt_tokens=900, completion_tokens=120):
    def post(url, body):
        return {'model': body['model'], 'choices': [{'message': {'content': json.dumps({'script_turns': turns})},
                'finish_reason': 'stop'}], 'usage': {'prompt_tokens': prompt_tokens, 'completion_tokens': completion_tokens}}
    return post


class ResearchBase(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name)
        p = mock.patch.object(golden, 'data_dir', lambda: self.root / 'data')
        p.start(); self.addCleanup(p.stop)

    def make_case(self, cid='c1', language='en', **over):
        d = golden.root() / cid; (d / 'candidates').mkdir(parents=True)
        case = {**CASE, 'id': cid, 'language': language, **over}
        (d / 'case.json').write_text(json.dumps(case))
        return case

    def make_candidate(self, cid, label, turns, language='en'):
        f = golden.root() / cid / 'candidates' / f'{label}.json'
        f.write_text(json.dumps({'label': label, 'language': language, 'script_turns': turns}))


class CandidatePlan(ResearchBase):
    def test_target_machine_fit(self):
        plan = llm_research.candidate_plan(['qwen3:8b', 'qwen3:14b', 'qwen3:4b', 'someone/custom:7b'])
        fit = {c['model']: c['fit'] for c in plan['candidates']}
        self.assertIn(fit['qwen3:14b'], ('cpu', 'too_big'))  # 14B does not fit 6 GB VRAM (RAM only)
        self.assertIn(fit['qwen3:8b'], ('gpu', 'partial'))     # 8B fits, tightly
        self.assertEqual(fit['qwen3:4b'], 'gpu')
        self.assertEqual(fit['someone/custom:7b'], 'unknown')  # size never guessed
        self.assertEqual(plan['vram_gb'], 6.0)

    def test_default_shortlist_is_two_or_three_fitting_candidates(self):
        plan = llm_research.candidate_plan()
        self.assertTrue(2 <= len(plan['candidates']) <= 3)
        self.assertTrue(all(c['fit'] in ('gpu', 'partial') for c in plan['candidates']))

    def test_duplicates_and_blanks_dropped(self):
        plan = llm_research.candidate_plan(['qwen3:8b', ' qwen3:8b ', ''])
        self.assertEqual([c['model'] for c in plan['candidates']], ['qwen3:8b'])


class Poc(ResearchBase):
    def test_poc_compares_candidates_and_writes_report(self):
        self.make_case('c1'); self.make_case('c2')
        r = llm_research.poc(['qwen3:8b', 'qwen3:4b', 'qwen3:14b'],
                             transport={'qwen3:8b': transport(GOOD), 'qwen3:4b': transport(BAD, completion_tokens=60)},
                             memory_fn=lambda spec: {'bytes': 6_000_000_000, 'vram_bytes': 5_000_000_000})
        by = {c['model']: c for c in r['candidates']}
        self.assertEqual(by['qwen3:14b']['status'], 'skipped')  # too big: reported, never run
        self.assertIn('RAM', by['qwen3:14b']['reason'])
        good, bad = by['qwen3:8b']['summary'], by['qwen3:4b']['summary']
        self.assertEqual((good['drafted'], good['golden_passed'], good['golden_pass_rate']), (2, 2, 1.0))
        self.assertEqual((bad['golden_passed'], bad['ungrounded_numbers']), (0, 2))
        self.assertEqual(good['output_tokens'], 240); self.assertEqual(good['usd'], 0.0)
        self.assertTrue(good['output_tokens_per_second'] is None or good['output_tokens_per_second'] > 0)  # fake is instant
        self.assertEqual(good['vram_max_bytes'], 5_000_000_000)
        # candidate scripts feed the existing harness, and the report files exist
        self.assertTrue((golden.root() / 'c1' / 'candidates' / 'poc-qwen3-8b.json').exists())
        self.assertEqual(golden.evaluate('poc-qwen3-8b')['summary']['passed'], 2)
        md = Path(r['files'][1]).read_text()
        self.assertIn('qwen3:14b', md); self.assertIn('skipped', md)
        self.assertTrue(json.loads(Path(r['files'][0]).read_text())['candidates'])

    def test_poc_records_a_failing_candidate_without_stopping(self):
        self.make_case('c1')
        def boom(url, body):
            raise llm_research.llm.LLMError('server is down (synthetic)')
        r = llm_research.poc(['qwen3:8b', 'qwen3:4b'], transport={'qwen3:8b': boom, 'qwen3:4b': transport(GOOD)})
        by = {c['model']: c for c in r['candidates']}
        self.assertEqual(by['qwen3:8b']['status'], 'failed')
        self.assertIn('synthetic', by['qwen3:8b']['cases']['c1']['error'])
        self.assertEqual(by['qwen3:4b']['status'], 'ran')

    def test_poc_preflight_skips_a_model_that_is_not_installed(self):
        self.make_case('c1')
        r = llm_research.poc(['qwen3:8b'], check_fn=lambda spec: {'ok': False, 'error': 'qwen3:8b is not installed: ollama pull qwen3:8b'})
        self.assertEqual(r['candidates'][0]['status'], 'skipped')
        self.assertIn('ollama pull', r['candidates'][0]['reason'])

    def test_poc_needs_a_golden_set(self):
        with self.assertRaises(SystemExit):
            llm_research.poc(['qwen3:8b'], transport={'*': transport(GOOD)})


LOCALE_TURNS = {
    'pt-BR': ('O laboratório lançou um modelo com 40 bilhões de parâmetros.',
              'O laboratório lançou um modelo com 40 bilhões de parâmetros.',
              'Entretanto, o modelo ainda erra.'),
    'en': ('The lab released a model with 40 billion parameters.',
           'The lab released a model with 40 billion parameters.',
           'Furthermore, the model still makes mistakes.'),
    'es': ('El laboratorio lanzó un modelo con 40 mil millones de parámetros.',
           'El laboratorio lanzó un modelo con 40 mil millones de parámetros.',
           'Sin embargo, el modelo todavía comete errores.'),
}


class LocaleReport(ResearchBase):
    def make_locale_case(self, locale):
        text, voice, written = LOCALE_TURNS[locale]
        cid = 'case-' + locale.lower()
        self.make_case(cid, language=locale,
                       expect={'facts': [{'id': 'size', 'any': [text.split(' com ')[-1].split(' with ')[-1].split(' con ')[-1].rstrip('.')]},
                                         {'id': 'size2', 'any': ['40']}], 'forbidden': [], 'excluded_story_ids': []})
        good = [dict(GOOD[0], text=text, voice_text=voice)]
        bad = good + [dict(GOOD[0], id='t2', text=written, voice_text=written)]
        self.make_candidate(cid, 'good-model', good, language=locale)
        self.make_candidate(cid, 'written-model', bad, language=locale)
        return cid

    def test_report_breaks_quality_down_by_locale(self):
        for locale in ('pt-BR', 'en', 'es'):
            self.make_locale_case(locale)
        r = llm_research.locale_report(['good-model', 'written-model'])
        by = {lab['label']: lab for lab in r['labels']}
        for locale in ('pt-BR', 'en', 'es'):
            good = by['good-model']['by_locale'][locale]
            self.assertEqual((good['cases'], good['checks_ok'], good['speech_fail']), (1, 1, 0), locale)
            bad = by['written-model']['by_locale'][locale]
            # the written connective breaks that locale's speech rules, in every locale
            self.assertEqual((bad['speech_ok'], bad['checks_ok']), (0, 0), locale)
            self.assertGreaterEqual(bad['speech_fail'], 1, locale)
        self.assertEqual(by['good-model']['missing_locales'], [])
        md = Path(r['files'][1]).read_text()
        for locale in ('pt-BR', 'en', 'es'):
            self.assertIn(locale, md)

    def test_missing_locale_is_unmeasured_not_a_pass(self):
        self.make_locale_case('en')
        r = llm_research.locale_report(['good-model', 'no-such-label'])
        lab, missing = r['labels']
        self.assertEqual(lab['missing_locales'], ['pt-BR', 'es'])
        self.assertIn('error', missing)
        self.assertIn('pending measurement (no case)', Path(r['files'][1]).read_text())

    def test_voice_number_change_fails_voice_check_per_locale(self):
        cid = self.make_locale_case('pt-BR')
        wrong = [dict(GOOD[0], text=LOCALE_TURNS['pt-BR'][0],
                      voice_text='O laboratório lançou um modelo com 70 bilhões de parâmetros.')]
        self.make_candidate(cid, 'voice-model', wrong, language='pt-BR')
        r = llm_research.locale_report(['voice-model'])
        agg = r['labels'][0]['by_locale']['pt-BR']
        self.assertEqual((agg['voice_ok'], agg['voice_error_turns'], agg['checks_ok']), (0, 1, 0))


def eval_file(root, label, passed=4, cases=4, forbidden=0, ungrounded=0, style=None):
    d = root / 'data' / 'golden' / 'results'; d.mkdir(parents=True, exist_ok=True)
    doc = {'label': label, 'summary': {'cases': cases, 'passed': passed, 'fact_recall_mean': 1.0,
           'forbidden_hits': forbidden, 'ungrounded_numbers': ungrounded, 'date_errors': 0,
           'source_errors': 0, 'checks_passed': cases}}
    if style is not None:
        doc['style'] = [{'label': label, 'pairs': 10, 'candidate_win_rate': style}]
    (d / f'{label}.json').write_text(json.dumps(doc))


def locale_file(root, labels):
    d = root / 'data' / 'golden' / 'results'; d.mkdir(parents=True, exist_ok=True)
    (d / 'locale-report.json').write_text(json.dumps({'labels': [
        {'label': lab, 'missing_locales': [], 'by_locale': {loc: {'cases': 2, 'checks_ok': 2}
                                                            for loc in ('pt-BR', 'en', 'es')}} for lab in labels]}))


def editions(root, n=5, hybrid=True):
    for i in range(n):
        d = root / 'episodes' / f'2026-12-{i + 1:02d}'; (d / 'cost').mkdir(parents=True)
        runs = [{'step': 'draft', 'mode': 'hybrid', 'provider': 'openai-compatible', 'model': 'qwen3:8b',
                 'seconds': 60, 'usd': 0.0}]
        if hybrid:
            runs.append({'step': 'review', 'iterations': 2, 'changed_share': 0.25})
        (d / 'episode.json').write_text(json.dumps({'llm_runs': runs}))
        (d / 'cost' / 'usage.json').write_text(json.dumps(
            {'edition': d.name, 'total': {'usd': 1.5, 'wall_seconds': 3600}}))


class Decision(ResearchBase):
    def test_nothing_measured_is_pending_not_invented(self):
        r = llm_research.decision({'claude': 'claude-x', 'local': 'poc-qwen3-8b'},
                                  episodes_root=self.root / 'episodes', out=self.root / 'adr.md')
        self.assertIn('stay on Claude', r['recommendation'])
        self.assertEqual(r['paths']['local']['status'], 'pending')
        self.assertIsNone(r['metrics']['local']['pass_rate'])
        md = Path(r['files'][0]).read_text()
        self.assertIn('pending measurement', md); self.assertIn('ADR-002', md)

    def test_path_passing_every_gate_is_eligible(self):
        eval_file(self.root, 'claude-x', passed=3)
        eval_file(self.root, 'poc-qwen3-8b', passed=4, style=0.7)
        locale_file(self.root, ['poc-qwen3-8b']); editions(self.root)
        r = llm_research.decision({'claude': 'claude-x', 'local': 'poc-qwen3-8b'},
                                  episodes_root=self.root / 'episodes', write_report=False)
        self.assertEqual(r['paths']['local']['status'], 'eligible')
        self.assertIn('eligible', r['recommendation'])
        self.assertEqual(r['metrics']['local']['pass_rate'], 1.0)
        self.assertEqual(r['episodes']['cost_usd_median'], 1.5)
        self.assertEqual(r['episodes']['review_changed_share_median'], 0.25)

    def test_forbidden_hit_rejects_the_path(self):
        eval_file(self.root, 'claude-x', passed=3)
        eval_file(self.root, 'poc-qwen3-8b', passed=4, forbidden=1, style=0.9)
        locale_file(self.root, ['poc-qwen3-8b']); editions(self.root)
        r = llm_research.decision({'claude': 'claude-x', 'local': 'poc-qwen3-8b'},
                                  episodes_root=self.root / 'episodes', write_report=False)
        self.assertEqual(r['paths']['local']['status'], 'rejected')
        self.assertIn('stay on Claude', r['recommendation'])

    def test_lower_pass_rate_and_style_loss_fail(self):
        eval_file(self.root, 'claude-x', passed=4)
        eval_file(self.root, 'poc-qwen3-8b', passed=2, style=0.3)
        r = llm_research.decision({'claude': 'claude-x', 'local': 'poc-qwen3-8b'},
                                  episodes_root=self.root / 'episodes', write_report=False)
        gates = {g['gate']: g['status'] for g in r['paths']['local']['gates']}
        self.assertEqual(gates['golden_pass_rate_not_lower'], 'fail')
        self.assertEqual(gates['blind_style'], 'fail')
        self.assertEqual(gates['cost_baseline'], 'pending')  # no editions measured yet


if __name__ == '__main__':
    unittest.main()
