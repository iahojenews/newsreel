import os
import unittest
from pathlib import Path
from unittest import mock

from newsreel import env, tiktok_api, youtube_api
from newsreel.util import ROOT

DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'demo'


class Environment(unittest.TestCase):
    def test_default_is_production(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(env, 'cfg', return_value=None):
            os.environ.pop('NEWSREEL_ENV', None)
            self.assertEqual(env.current(), 'production')
            self.assertIsNone(env.publish_blocked('YouTube', dry_run=False))

    def test_unknown_environment_fails(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'qa'}):
            with self.assertRaises(SystemExit):
                env.current()

    def test_staging_home_and_token_paths(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'staging'}):
            os.environ.pop('NEWSREEL_HOME', None)
            self.assertEqual(env.home(), Path.home() / '.newsreel-staging')
            self.assertEqual(env.expand('~/.newsreel/youtube-token.json'), Path.home() / '.newsreel-staging' / 'youtube-token.json')
            self.assertEqual(env.expand('/opt/tok.json'), Path('/opt/tok.json'))

    def test_production_paths_unchanged(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'production'}):
            os.environ.pop('NEWSREEL_HOME', None)
            self.assertEqual(env.expand('~/.newsreel/youtube-token.json'), Path.home() / '.newsreel' / 'youtube-token.json')

    def test_staging_data_must_stay_inside_the_checkout(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'staging'}):
            self.assertEqual(env.isolation_problems(), [])
            with mock.patch.object(env, 'episodes_dir', return_value=Path('/somewhere/else/episodes')):
                probs = env.isolation_problems()
                self.assertEqual(len(probs), 1)
                self.assertIn('paths.episodes', probs[0])
                self.assertFalse(env.describe()['isolated'])
            self.assertTrue(str(env.describe()['root']) == str(ROOT))


class StagingNeverPublishes(unittest.TestCase):
    def test_youtube_real_upload_is_refused(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'staging'}), \
                mock.patch.object(youtube_api, 'client', side_effect=AssertionError('must not reach the API')):
            r = youtube_api.publish(DEMO / 'episode.json', 'private', dry_run=False)
        self.assertFalse(r['ok']); self.assertEqual(r['stage'], 'environment')

    def test_tiktok_send_is_refused(self):
        def send(*a, **k):
            raise AssertionError('must not reach the API')
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'staging'}):
            r = tiktok_api.publish(DEMO / 'shorts' / 'demo' / 'short.json', dry_run=False, send=send)
        self.assertFalse(r['ok']); self.assertEqual(r['stage'], 'environment')

    def test_dry_run_still_allowed(self):
        with mock.patch.dict(os.environ, {'NEWSREEL_ENV': 'staging'}):
            self.assertIsNone(env.publish_blocked('YouTube', dry_run=True))


if __name__ == '__main__':
    unittest.main()
