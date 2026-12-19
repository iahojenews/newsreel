"""Official photos and videos are downloaded whole or not at all (#201)."""
import io
import random
import struct
import zlib

import pytest

from newsreel import make, photos


class Resp(io.BytesIO):
    def __init__(self, body, length=None):
        super().__init__(body)
        self.headers = {'Content-Length': str(len(body) if length is None else length)}

    def __enter__(self):
        return self


def serve(monkeypatch, body, length=None):
    monkeypatch.setattr(make, '_open', lambda url, timeout: Resp(body, length))


def png(w=800, h=450):
    rnd = random.Random(2)
    raw = b''.join(b'\x00' + rnd.randbytes(w * 3) for _ in range(h))
    def ch(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b'')


def test_a_file_over_3_mb_arrives_whole(monkeypatch):
    body = b'v' * 5_000_000
    serve(monkeypatch, body)
    assert make.fetch('https://x/video.mp4', photos.MAX_VIDEO) == body


def test_a_download_over_its_limit_is_refused(monkeypatch):
    serve(monkeypatch, b'v' * 2000, length=0)  # no usable Content-Length: the stream itself is counted
    with pytest.raises(make.Incomplete):
        make.fetch('https://x/big.jpg', 1000)
    serve(monkeypatch, b'v' * 10)
    monkeypatch.setattr(make, '_open', lambda url, timeout: Resp(b'v' * 10, length=5000))
    with pytest.raises(make.Incomplete):  # announced over the limit: not even read
        make.fetch('https://x/big.jpg', 1000)


def test_a_download_shorter_than_its_length_is_refused(monkeypatch, tmp_path):
    serve(monkeypatch, b'v' * 100, length=500)
    with pytest.raises(make.Incomplete):
        make.fetch('https://x/cut.jpg', 1000)
    dest = tmp_path / 'clip'
    with pytest.raises(make.Incomplete):
        make.download('https://x/cut.mp4', dest, 1000)
    assert not dest.exists()  # no half file left behind


def test_a_video_is_streamed_to_disk(monkeypatch, tmp_path):
    serve(monkeypatch, b'v' * 3_500_000)
    dest = tmp_path / 'clip'
    assert make.download('https://x/v.mp4', dest, photos.MAX_VIDEO) == 3_500_000 and dest.stat().st_size == 3_500_000


def test_pages_are_not_cut_at_3_mb(monkeypatch):
    serve(monkeypatch, b'<p>' + b'a' * 4_000_000 + b'</p>')
    assert make._get('https://x/page').endswith(b'</p>')


def test_a_cut_photo_is_not_used():
    whole = png()
    assert photos.complete(whole) and photos.usable(whole) == (800, 450)
    cut = whole[: len(whole) // 2]
    assert photos.size(cut) == (800, 450)  # the header alone looks fine
    assert not photos.complete(cut) and photos.usable(cut) is None
    assert not photos.complete(b'\xff\xd8\xff\xe0' + b'x' * 1000)  # a JPEG without its end marker


def test_find_leaves_out_a_photo_that_does_not_arrive_whole(tmp_path):
    from newsreel import util
    pages = {'https://techcrunch.com/a': b'<a href="https://www.aboutamazon.com/news/devices/echo-time">x</a>',
             'https://www.aboutamazon.com/news/devices/echo-time': b'<meta property="og:image" content="https://m.media-amazon.com/echo.png">'}
    unit = tmp_path / 'episode.json'
    util.write(unit, {'sources': [{'id': 's1', 'url': 'https://techcrunch.com/a', 'excerpt': ''}],
                      'stories': [{'id': 'st1', 'title': 'Amazon lança o relógio Echo Time', 'source_ids': ['s1']}]})

    def fetch(url, limit):
        raise make.Incomplete(f'{url}: only part arrived')
    assert photos.find(unit, get=lambda u: pages[u], fetch=fetch) == 0
    assert util.read(unit)['stories'][0].get('photo') is None
