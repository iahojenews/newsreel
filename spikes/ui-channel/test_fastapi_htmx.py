import importlib.util
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

spec = importlib.util.spec_from_file_location('spike', Path(__file__).with_name('fastapi_htmx.py'))
spike = importlib.util.module_from_spec(spec); spec.loader.exec_module(spike)


class Spike(unittest.TestCase):
    def test_form_and_invalid_save(self):
        c = TestClient(spike.app)
        self.assertIn('name="handle"', c.get('/').text)
        r = c.post('/channel', data={'name': 'x', 'handle': 'nope', 'language': 'pt-BR', 'timezone': 'America/Sao_Paulo'})
        self.assertIn('channel.handle', r.text)
