"""Apple silicon: Whisper through MLX on the Mac's GPU, H.264 on VideoToolbox, the voice on Apple's GPU from 16 GB."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from newsreel import audio, hardware, scenes, tts


def test_gpu_encode_is_on_with_apple_silicon_only_unless_the_config_says():
    assert hardware.gpu_encode(None, 'Darwin', 'arm64')
    assert not hardware.gpu_encode(None, 'Darwin', 'x86_64')
    assert not hardware.gpu_encode(None, 'Windows', 'AMD64')
    assert not hardware.gpu_encode(False, 'Darwin', 'arm64')
    assert hardware.gpu_encode(True, 'Windows', 'AMD64')


def test_h264_uses_videotoolbox_only_when_it_starts(monkeypatch):
    monkeypatch.setattr(hardware, '_HW', {})
    vt = hardware.h264_args('ffmpeg', '6M', None, 'Darwin', 'arm64', probe=lambda f, e: True)
    assert vt[:2] == ['-c:v', 'h264_videotoolbox'] and '6M' in vt
    monkeypatch.setattr(hardware, '_HW', {})
    assert hardware.h264_args('ffmpeg', '6M', None, 'Darwin', 'arm64', probe=lambda f, e: False) == ['-c:v', 'libx264', '-b:v', '6M']
    assert hardware.h264_args('ffmpeg', '8M', None, 'Windows', 'AMD64', probe=lambda f, e: 1 / 0) == ['-c:v', 'libx264', '-b:v', '8M']


def test_the_render_asks_hyperframes_for_the_gpu_encoder_on_apple_silicon(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(scenes, 'cfg', lambda k, d=None: d)
    monkeypatch.setattr(scenes, 'render_workers', lambda p: 4)
    monkeypatch.setattr(scenes, 'hf', lambda project, args, log: seen.append(args))
    monkeypatch.setattr(hardware, 'apple_silicon', lambda *a: True)
    final = ['--quality', 'delivery', '--video-bitrate', '6M', '--max-bitrate', '9M']
    scenes._render(tmp_path, final, tmp_path / 'v.mp4', 'render.log')
    scenes._render(tmp_path, ['--quality', 'draft'], tmp_path / 'v.mp4', 'render.log')  # the draft got slower and bigger
    monkeypatch.setattr(hardware, 'apple_silicon', lambda *a: False)
    scenes._render(tmp_path, final, tmp_path / 'v.mp4', 'render.log')
    assert '--gpu' in seen[0] and '--gpu' not in seen[1] and '--gpu' not in seen[2]


def test_whisper_runs_on_mlx_on_apple_silicon_and_installs_it_once(monkeypatch):
    monkeypatch.delenv('NEWSREEL_WHISPER', raising=False)
    assert audio.whisper_engine('Darwin', 'arm64', have=lambda n: True) == 'mlx'
    assert audio.whisper_engine('Windows', 'AMD64', have=lambda n: True) == 'openai'
    assert audio.whisper_engine('Darwin', 'arm64', have=lambda n: False, install=lambda: True) == 'mlx'
    assert audio.whisper_engine('Darwin', 'arm64', have=lambda n: False, install=lambda: False) == 'openai'
    monkeypatch.setenv('NEWSREEL_WHISPER', 'openai')
    assert audio.whisper_engine('Darwin', 'arm64', have=lambda n: True) == 'openai'


def test_a_failed_mlx_install_is_not_tried_again(monkeypatch, tmp_path):
    monkeypatch.setattr(audio, 'MODELS', tmp_path)
    runs = []

    def run(cmd, **k):
        runs.append(cmd); return SimpleNamespace(returncode=1, stderr='no wheel', stdout='')
    assert not audio._install_mlx(run) and not audio._install_mlx(run)
    assert len(runs) == 1 and audio.MLX_WHISPER in runs[0]


def test_the_mlx_pin_matches_the_requirements():
    req = (Path(audio.__file__).parents[1] / 'install' / 'requirements.txt').read_text(encoding='utf-8')
    assert audio.MLX_WHISPER in req


def test_the_mlx_model_downloads_once_and_takes_openai_whisper_arguments(monkeypatch, tmp_path):
    monkeypatch.setattr(audio, 'MODELS', tmp_path)
    got = []

    def download(repo, local_dir):
        got.append(repo); Path(local_dir).mkdir(parents=True); (Path(local_dir) / 'config.json').write_text('{}')
    m = audio._mlx_model('small', download)
    audio._mlx_model('small', download)
    assert got == ['mlx-community/whisper-small-mlx'] and isinstance(m, audio.MlxWhisper)
    calls = []
    import sys
    monkeypatch.setitem(sys.modules, 'mlx_whisper', SimpleNamespace(transcribe=lambda a, **k: calls.append((a, k)) or {'text': 'oi'}))
    assert m.transcribe(tmp_path / 'a.wav', language='pt', fp16=False)['text'] == 'oi'
    assert 'fp16' not in calls[0][1] and calls[0][1]['language'] == 'pt' and calls[0][1]['path_or_hf_repo'].endswith('small')


def test_the_voice_leaves_no_mps_memory_setting_that_breaks_torch():
    # PYTORCH_MPS_HIGH_WATERMARK_RATIO=1.0 alone made torch refuse MPS ("invalid low watermark ratio 1.4")
    assert 'WATERMARK' not in Path(tts.__file__).read_text(encoding='utf-8')


@pytest.mark.parametrize('ram,want', [(16, 'cpu'), (24, 'cpu'), (32, 'mps'), (64, 'mps')])
def test_apple_gpu_for_the_voice_from_32_gb(ram, want):
    assert hardware.accelerator([{'vendor': 'apple'}], ram * hardware.GB, 'Darwin', 'arm64') == want
