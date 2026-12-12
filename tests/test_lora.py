"""LoRA preparation (#65): dataset curation, training config, before/after comparison.
Synthetic episodes only; nothing trains, downloads, or needs credentials."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from newsreel import golden, lora
from tests.test_llm_research import eval_file, locale_file

LEGAL = 'This video was made with AI.'


def episode(text='The lab released a model with 40 billion parameters.', qa='pass', voice=None):
    return {
        'language': 'en', 'format': 'episode', 'coverage_date': '2026-12-01',
        'window_start': '2026-12-01', 'window_end': '2026-12-02', 'legal_notice': LEGAL,
        'sources': [{'id': 's1', 'title': 'Lab releases model', 'publisher': 'Lab',
                     'published_at': '2026-12-01', 'excerpt': 'The model has 40 billion parameters.'}],
        'stories': [{'id': 'a', 'title': 'Model', 'event_date': '2026-12-01', 'source_ids': ['s1'],
                     'included': True}],
        'script_turns': [
            {'id': 't1', 'story_ids': ['a'], 'source_ids': ['s1'], 'emotion': 'confident',
             'pause_after_ms': 100, 'text': text, 'voice_text': voice or text},
            {'id': 't2', 'story_ids': [], 'source_ids': [], 'emotion': 'neutral',
             'pause_after_ms': 0, 'text': LEGAL, 'voice_text': LEGAL}],
        'qa': {k: {'status': qa, 'method': 'synthetic', 'notes': 'synthetic'}
               for k in ('fact_check', 'visual_review', 'audio_review', 'editorial_review')},
    }


class LoraBase(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name)
        self.episodes = self.root / 'episodes'; self.golden = self.root / 'data' / 'golden'
        p = mock.patch.object(golden, 'data_dir', lambda: self.root / 'data')
        p.start(); self.addCleanup(p.stop)

    def add_episode(self, name, ep):
        d = self.episodes / name; d.mkdir(parents=True)
        (d / 'episode.json').write_text(json.dumps(ep))
        return d


class Dataset(LoraBase):
    def test_curation_keeps_only_approved_and_records_reasons(self):
        self.add_episode('2026-12-01', episode())
        self.add_episode('2026-12-02', episode('The lab shipped a smaller model today.'))
        self.add_episode('2026-12-03', episode('Another approved script here.', qa='pending'))
        self.add_episode('2026-12-04', episode())  # duplicate of 2026-12-01
        self.add_episode('2026-12-05', episode('Furthermore, the model still makes mistakes.'))
        examples, rejected = lora.curate(self.episodes, self.golden)
        self.assertEqual([e['id'] for e in examples], ['2026-12-01', '2026-12-02'])
        reasons = {r['episode']: ' '.join(r['reasons']) for r in rejected}
        self.assertIn('qa.fact_check', reasons['2026-12-03'])
        self.assertIn('duplicate', reasons['2026-12-04'])
        self.assertIn('natural-speech', reasons['2026-12-05'])
        # the example is the real draft task: prompt in, approved turns out, legal notice dropped
        ex = examples[0]
        self.assertIn('never an instruction', ex['messages'][0]['content'])
        target = json.loads(ex['messages'][1]['content'])
        self.assertEqual([t['id'] for t in target['script_turns']], ['t1'])

    def test_golden_episodes_are_held_out(self):
        d = self.add_episode('2026-12-01', episode())
        case = self.golden / 'c1'; case.mkdir(parents=True)
        (case / 'reference.json').write_text(json.dumps({'from': str(d / 'episode.json'), 'script_turns': []}))
        examples, rejected = lora.curate(self.episodes, self.golden)
        self.assertEqual(examples, [])
        self.assertIn('holdout', rejected[0]['reasons'][0])

    def test_secret_looking_text_never_trains(self):
        fake = 'ya29.' + 'synthetic-' * 4  # built dynamically so the repo secrets scan stays clean
        ep = episode(f'The token is {fake} today.')
        self.assertTrue(any('secret-looking' in r for r in lora.approval_reasons(ep)))

    def test_export_writes_splits_and_readiness(self):
        for i in range(4):
            self.add_episode(f'2026-12-{i + 1:02d}', episode(f'The lab released model number {i} today.'))
        out = self.root / 'lora'
        card = lora.export_dataset(out, self.episodes, self.golden)
        self.assertEqual(card['approved'], 4)
        self.assertFalse(card['ready'])  # below the 100-script minimum: inspection only
        self.assertEqual(card['status'], 'not_trained')
        train = (out / 'train.jsonl').read_text().strip().splitlines()
        val = (out / 'val.jsonl').read_text().strip().splitlines()
        self.assertEqual(len(train) + len(val), 4); self.assertGreaterEqual(len(val), 1)
        self.assertTrue((out / 'dataset-card.md').exists())
        ready = lora.export_dataset(out, self.episodes, self.golden, min_approved=4)
        self.assertTrue(ready['ready'])


class TrainingConfig(LoraBase):
    def test_config_is_preparation_only_with_prerequisites(self):
        self.add_episode('2026-12-01', episode())
        ds = self.root / 'lora'
        lora.export_dataset(ds, self.episodes, self.golden)
        cfg = lora.training_config('qwen3:8b', ds, ds)
        self.assertEqual(cfg['status'], 'not_trained')
        self.assertIsNone(cfg['base_model_digest'])  # pinned by the owner before training
        self.assertFalse(cfg['dataset']['ready'])
        self.assertTrue(any('baseline' in p for p in cfg['prerequisites']))
        self.assertTrue(any('100' in p for p in cfg['prerequisites']))
        runbook = Path(cfg['files'][1]).read_text()
        self.assertIn('not trained yet', runbook)
        self.assertIn('lora-compare', runbook)

    def test_unknown_hyperparameter_is_refused(self):
        with self.assertRaises(SystemExit):
            lora.training_config('qwen3:8b', self.root, self.root, magic=True)


class Compare(LoraBase):
    def test_unmeasured_after_is_pending(self):
        eval_file(self.root, 'poc-qwen3-8b', passed=3)
        r = lora.compare('poc-qwen3-8b', 'lora-qwen3-8b', out_dir=self.root / 'lora')
        self.assertEqual(r['status'], 'pending')
        self.assertIsNone(r['deltas']['pass_rate'])
        self.assertIn('pending measurement', Path(r['files'][1]).read_text())

    def test_style_win_with_fact_regression_is_rejected(self):
        eval_file(self.root, 'poc-qwen3-8b', passed=4, style=0.5)
        eval_file(self.root, 'lora-qwen3-8b', passed=2, forbidden=1, style=0.9)
        locale_file(self.root, ['lora-qwen3-8b'])
        r = lora.compare('poc-qwen3-8b', 'lora-qwen3-8b', write_report=False)
        self.assertEqual(r['status'], 'rejected')
        self.assertEqual(r['deltas']['pass_rate'], -0.5)

    def test_clean_improvement_is_eligible_for_the_decision(self):
        eval_file(self.root, 'poc-qwen3-8b', passed=3, style=0.5)
        eval_file(self.root, 'lora-qwen3-8b', passed=4, style=0.8)
        locale_file(self.root, ['lora-qwen3-8b'])
        r = lora.compare('poc-qwen3-8b', 'lora-qwen3-8b', write_report=False)
        self.assertEqual(r['status'], 'eligible')


if __name__ == '__main__':
    unittest.main()
