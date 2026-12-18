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
    assert vt[:2] == ['-c:v', 'h264_videotoolbox'] and vt[vt.index('-b:v') + 1] == '12M'  # twice libx264's: it undershoots
    assert vt[vt.index('-maxrate') + 1] == '18M'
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
    scenes._render(tmp_path, final, tmp_path / 'v.mp4', 'render.log', measure=lambda p: 7e6)
    scenes._render(tmp_path, ['--quality', 'draft'], tmp_path / 'v.mp4', 'render.log')  # the draft got slower and bigger
    monkeypatch.setattr(hardware, 'apple_silicon', lambda *a: False)
    scenes._render(tmp_path, final, tmp_path / 'v.mp4', 'render.log')
    assert '--gpu' in seen[0] and '--gpu' not in seen[1] and '--gpu' not in seen[2]
    assert seen[0][seen[0].index('--video-bitrate') + 1] == '12M' and seen[0][seen[0].index('--max-bitrate') + 1] == '18M'
    assert seen[2][seen[2].index('--video-bitrate') + 1] == '6M'


def test_a_gpu_render_under_the_libx264_bitrate_is_made_again_with_libx264(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(scenes, 'cfg', lambda k, d=None: d)
    monkeypatch.setattr(scenes, 'render_workers', lambda p: 4)
    monkeypatch.setattr(scenes, 'hf', lambda project, args, log: seen.append(args))
    monkeypatch.setattr(hardware, 'apple_silicon', lambda *a: True)
    final = ['--quality', 'delivery', '--video-bitrate', '6M', '--max-bitrate', '9M']
    scenes._render(tmp_path, final, tmp_path / 'v.mp4', 'render.log', measure=lambda p: 2.6e6)  # 39 MB where libx264 gave 91
    assert len(seen) == 2 and '--gpu' in seen[0] and '--gpu' not in seen[1]
    assert seen[1][seen[1].index('--video-bitrate') + 1] == '6M'


def test_rates_scale_in_ffmpeg_notation():
    assert hardware.scale_rate('6M', 2) == '12M' and hardware.scale_rate('8M', 3) == '24M' and hardware.scale_rate('500k', 1.5) == '750k'
    assert hardware.rate_bps('6M') == 6e6 and hardware.rate_bps('750k') == 750e3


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


class _Torch:
    def __init__(self):
        self.mps = SimpleNamespace(empty_cache=lambda: None)

    def manual_seed(self, s):
        pass

    def inference_mode(self):
        import contextlib
        return contextlib.nullcontext()


class _Model:
    def __init__(self, dev, fail):
        self.dev, self.fail = dev, fail

    def generate(self, **kw):
        if self.fail:
            raise RuntimeError(self.fail)
        return [0.1, 0.2]


def _voice(fails):
    """fails: device -> error raised by generate there ('load' in the message fails the load instead)."""
    loads = []

    def load(dev):
        loads.append(dev)
        if 'load' in (fails.get(dev) or ''):
            raise RuntimeError(fails[dev])
        return _Model(dev, fails.get(dev))
    return tts.Voice(_Torch(), load, device='mps'), loads


@pytest.mark.parametrize('where', ['generate', 'load'])
def test_a_failing_apple_gpu_moves_the_voice_to_the_processor_and_keeps_it_there(where):
    v, loads = _voice({'mps': f'invalid low watermark ratio 1.4 ({where})'})
    assert list(v.say({}, 1)) == pytest.approx([0.1, 0.2]) and v.device == 'cpu'
    v.say({}, 2)
    assert loads == ['mps', 'cpu']  # the later turns stay on the processor, no second try on the GPU


def test_a_failure_on_the_processor_is_raised():
    v, _ = _voice({'mps': 'MPS backend out of memory', 'cpu': 'shape mismatch'})
    with pytest.raises(RuntimeError, match='shape mismatch'):
        v.say({}, 1)
    v, _ = _voice({'cpu': 'shape mismatch'})
    v.device = 'cpu'
    with pytest.raises(RuntimeError, match='shape mismatch'):
        v.say({}, 1)


@pytest.mark.parametrize('ram,want', [(16, 'cpu'), (24, 'cpu'), (32, 'mps'), (64, 'mps')])
def test_apple_gpu_for_the_voice_from_32_gb(ram, want):
    assert hardware.accelerator([{'vendor': 'apple'}], ram * hardware.GB, 'Darwin', 'arm64') == want
