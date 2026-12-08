import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from newsreel import youtube_api as y
from newsreel.util import cfg

DEMO = Path(__file__).resolve().parents[1] / 'examples' / 'demo'


class Pedido(unittest.TestCase):
    def test_categoria(self):
        self.assertEqual(y.category_id('Ciência e tecnologia'), '28')
        self.assertEqual(y.category_id('27'), '27')

    def test_episodio_agendado(self):
        zone = ZoneInfo(cfg('channel.timezone'))
        r = y.build_request(DEMO / 'episode.json', 'schedule', now=datetime(2000, 1, 1, tzinfo=zone))
        st = r['body']['status']
        self.assertEqual(st['privacyStatus'], 'private')
        self.assertIn('publishAt', st)
        self.assertTrue(st['containsSyntheticMedia'])
        self.assertFalse(r['short'])
        self.assertEqual(r['notify'], bool(cfg('platforms.youtube.notify_episode')))

    def test_horario_passado_publica_na_hora(self):
        zone = ZoneInfo(cfg('channel.timezone'))
        r = y.build_request(DEMO / 'episode.json', 'schedule', now=datetime(2999, 1, 1, tzinfo=zone))
        self.assertEqual(r['body']['status']['privacyStatus'], 'public')
        self.assertIsNone(r['scheduled_for'])

    def test_short_sem_notificacao_e_sem_miniatura(self):
        r = y.build_request(DEMO / 'shorts' / 'demo' / 'short.json', 'private')
        self.assertTrue(r['short'])
        self.assertIsNone(r['thumbnail'])
        self.assertEqual(r['body']['status']['privacyStatus'], 'private')
        self.assertEqual(r['notify'], bool(cfg('platforms.youtube.notify_shorts')))


if __name__ == '__main__':
    unittest.main()
