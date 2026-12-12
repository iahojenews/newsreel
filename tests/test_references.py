import json
import shutil
import tempfile
import unittest
from pathlib import Path

from newsreel import references as refs
from newsreel import thumbnails

ROOT = Path(__file__).resolve().parents[1]
OPENUI = ROOT / 'examples' / 'openui'


def page(title):
    return f'<html><head><title>{title} · GitHub</title></head><body>{title}</body></html>'


class References(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.ep = Path(self.t.name) / 'ed'
        shutil.copytree(OPENUI, self.ep, ignore=shutil.ignore_patterns('*.mp4', '*.wav', 'deliverables', 'video'))
        self.m = self.ep / 'episode.json'

    def tearDown(self):
        self.t.cleanup()

    def fake(self, mapping):
        def get(url):
            return mapping.get(url, (404, url, ''))
        return get

    def test_examples_have_structured_references(self):
        d = json.loads(self.m.read_text())
        self.assertEqual(refs.field_problems(d), [])
        self.assertTrue(all(r['type'] for r in refs.export(d)))

    def test_all_verified(self):
        d = json.loads(self.m.read_text())
        ok = {s['url']: (200, s['url'], page(s['title'])) for s in d['sources']}
        r = refs.check(self.m, get=self.fake(ok))
        self.assertTrue(r['ok'], r)
        self.assertEqual(refs.release_problems(d, self.ep), [])

    def test_invented_or_changed_reference_fails(self):
        d = json.loads(self.m.read_text())
        ok = {s['url']: (200, s['url'], page(s['title'])) for s in d['sources']}
        ok['https://www.openui.com/playground'] = (200, 'x', page('Something else entirely'))
        ok['https://github.com/thesysdev/openui'] = (404, 'x', '')
        r = refs.check(self.m, get=self.fake(ok))
        st = {x['id']: x['status'] for x in r['references']}
        self.assertFalse(r['ok'])
        self.assertEqual(st['openui-site'], 'title_mismatch'); self.assertEqual(st['gh-repo'], 'unreachable')
        self.assertTrue(refs.release_problems(d, self.ep))

    def test_paywall_needs_a_person(self):
        d = json.loads(self.m.read_text())
        ok = {s['url']: (200, s['url'], page(s['title'])) for s in d['sources']}
        ok['https://www.openui.com/playground'] = (403, 'x', '')
        self.assertEqual({x['id']: x['status'] for x in refs.check(self.m, get=self.fake(ok))['references']}['openui-site'], 'unverifiable')
        for s in d['sources']:
            if s['id'] == 'openui-site': s['reference_check'] = {'status': 'manual', 'by': 'owner', 'note': 'opened in the browser, title matches'}
        self.m.write_text(json.dumps(d))
        self.assertTrue(refs.check(self.m, get=self.fake(ok))['ok'])

    def test_stale_report(self):
        d = json.loads(self.m.read_text())
        refs.check(self.m, get=self.fake({s['url']: (200, s['url'], page(s['title'])) for s in d['sources']}))
        d['sources'][0]['url'] = 'https://example.com/other'
        self.assertIn('other sources', refs.release_problems(d, self.ep)[0])

    def test_rules(self):
        d = json.loads(self.m.read_text())
        d['sources'][0].pop('type'); d['sources'][1].pop('undated_reason')
        turns = [{'id': 't1', 'story_ids': ['x'], 'source_ids': [], 'text': 'A fact'}]
        probs = refs.field_problems(d, turns)
        self.assertEqual(len(probs), 3)


class Thumbnails(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.ep = Path(self.t.name) / 'ed'
        (self.ep / 'video').mkdir(parents=True); (self.ep / 'deliverables').mkdir()
        import hashlib
        rows = []
        for v in 'ABC':
            f = self.ep / 'deliverables' / f't-{v}.png'; f.write_bytes(v.encode() * 10)
            rows.append({'id': v, 'file': f'deliverables/t-{v}.png', 'sha256': hashlib.sha256(f.read_bytes()).hexdigest(), 'words': 2, 'hypothesis': f'h{v}'})
        (self.ep / 'video' / 'thumbnail-variants.json').write_text(json.dumps({'variants': rows}))
        self.m = self.ep / 'episode.json'; self.m.write_text(json.dumps({'format': 'episode', 'youtube': {'video_id': 'abc'}}))

    def tearDown(self):
        self.t.cleanup()

    def test_ab_then_winner(self):
        r = thumbnails.record(self.m, ['A', 'B', 'C'])
        self.assertEqual(r['mode'], 'ab_test'); self.assertIsNone(r['winner']); self.assertEqual(r['hypotheses']['B'], 'hB')
        r = thumbnails.record(self.m, winner='B')
        self.assertEqual(json.loads(self.m.read_text())['thumbnail_published']['winner'], 'B')
        with self.assertRaises(SystemExit):
            thumbnails.record(self.m, winner='Z')

    def test_single_and_changed_file(self):
        self.assertEqual(thumbnails.record(self.m, ['A'])['winner'], 'A')
        (self.ep / 'deliverables' / 't-B.png').write_bytes(b'edited')
        with self.assertRaises(SystemExit):
            thumbnails.record(self.m, ['B'])
        self.assertEqual(thumbnails.by_hash(self.ep, self.ep / 'deliverables' / 't-C.png'), 'C')


if __name__ == '__main__':
    unittest.main()
