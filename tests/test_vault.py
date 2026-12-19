import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from newsreel import tiktok_api, vault

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


class Vault(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.home = Path(self.t.name)
        paths = {n: self.home / f'{n}.json' for n in vault.STORES}
        self.p = mock.patch.object(vault, 'path_of', lambda n: paths[n]); self.p.start()
        self.env = mock.patch.dict(os.environ, {}, clear=False); self.env.start()
        for k in ('NEWSREEL_TIKTOK_TOKEN', 'NEWSREEL_TIKTOK_CLIENT_KEY', 'NEWSREEL_TIKTOK_CLIENT_SECRET'):
            os.environ.pop(k, None)

    def tearDown(self):
        self.p.stop(); self.env.stop(); self.t.cleanup()

    def test_env_wins(self):
        os.environ['NEWSREEL_TIKTOK_TOKEN'] = 'act.from-env'
        self.assertEqual(vault.load('tiktok'), ({'access_token': 'act.from-env'}, 'env NEWSREEL_TIKTOK_TOKEN'))

    def test_save_is_owner_only_and_not_in_repo(self):
        where = vault.save('tiktok', {'access_token': 'a'})
        if os.name != 'nt':
            self.assertEqual(os.stat(where).st_mode & 0o777, 0o600)
        with mock.patch.object(vault, 'path_of', lambda n: vault.ROOT / 'oops.json'):
            with self.assertRaises(SystemExit):
                vault.save('tiktok', {'access_token': 'a'})

    def test_alert_seven_days_before_refresh_token_expires(self):
        vault.save('tiktok', {'access_token': 'a', 'refresh_token': 'r', 'expires_at': (NOW - timedelta(hours=1)).isoformat(),
                              'refresh_expires_at': (NOW + timedelta(days=5)).isoformat()})
        s = vault.status(NOW)
        self.assertFalse(s['ok'])
        self.assertTrue(any('refresh_token expires in 5.0 days' in a for a in s['alerts']))
        vault.save('tiktok', {'access_token': 'a', 'refresh_token': 'r', 'expires_at': (NOW - timedelta(hours=1)).isoformat(),
                              'refresh_expires_at': (NOW + timedelta(days=200)).isoformat()})
        self.assertTrue(vault.status(NOW)['ok'])  # the expired access token renews itself

    def test_tiktok_refresh_and_auto_renew(self):
        vault.save('tiktok', {'access_token': 'old', 'refresh_token': 'r1', 'expires_at': (NOW + timedelta(minutes=5)).isoformat()})
        vault.save('tiktok_app', {'client_key': 'k', 'client_secret': 's'})
        sent = {}

        def post(url, body):
            sent['body'] = body.decode()
            return {'access_token': 'new', 'refresh_token': 'r2', 'expires_in': 86400, 'refresh_expires_in': 31536000, 'scope': 'video.list'}
        with mock.patch.object(vault, '_post', post):
            self.assertEqual(tiktok_api.token(now=NOW), 'new')
        self.assertIn('grant_type=refresh_token', sent['body']); self.assertIn('refresh_token=r1', sent['body'])
        saved, _ = vault.load('tiktok')
        self.assertEqual(saved['refresh_token'], 'r2'); self.assertTrue(saved['refresh_expires_at'].startswith('2027-12-12'))

    def test_refresh_refused(self):
        vault.save('tiktok', {'access_token': 'old', 'refresh_token': 'r1'})
        vault.save('tiktok_app', {'client_key': 'k', 'client_secret': 's'})
        with mock.patch.object(vault, '_post', lambda u, b: {'error': 'invalid_grant'}):
            with self.assertRaises(SystemExit):
                vault.tiktok_refresh(now=NOW)


class Scan(unittest.TestCase):
    def test_finds_tokens_and_allows_examples(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / 'bad.json').write_text(json.dumps({'refresh_token': '1//' + '0abcdefghijklmnopqrstuvwxyz0123456789ABCD'}))
            (root / 'doc.md').write_text("Authorization: Bearer act.example12345Example12345Example\n{\"access_token\": \"...\"}\n")
            r = vault.scan(root, ['bad.json', 'doc.md'])
            self.assertFalse(r['ok'])
            self.assertEqual({h['file'] for h in r['hits']}, {'bad.json'})

    def test_repository_is_clean(self):
        self.assertTrue(vault.scan()['ok'], vault.scan()['hits'])


if __name__ == '__main__':
    unittest.main()


def test_token_files_are_private_from_the_moment_they_exist(tmp_path, monkeypatch):
    import os
    import stat

    import pytest

    from newsreel import vault
    if os.name == 'nt':
        pytest.skip('POSIX modes')
    folder = tmp_path / 'home'; folder.mkdir(mode=0o755); os.chmod(folder, 0o755)
    seen = []
    real = os.replace

    def watch(a, b):  # the moment before the file takes its name: already 0600
        seen.append(stat.S_IMODE(os.stat(a).st_mode)); return real(a, b)
    old = os.umask(0o022)
    try:
        monkeypatch.setattr(vault.os, 'replace', watch)
        vault.write_private(folder / 'x-token.json', '{"a": 1}')
    finally:
        os.umask(old)
    assert seen == [0o600] and stat.S_IMODE((folder / 'x-token.json').stat().st_mode) == 0o600
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700  # an existing folder is closed too
    vault.write_private(folder / 'x-token.json', '{"a": 2}')  # a later save replaces it the same way
    assert (folder / 'x-token.json').read_text() == '{"a": 2}'
