"""The voice environment uses the NVIDIA card when there is one: PyPI's torch for Windows is CPU only (~13x slower)."""
from newsreel import onboard


def _calls(monkeypatch, nvidia, torch):
    ran = []
    monkeypatch.setattr(onboard, 'has_nvidia', lambda gpus=None: nvidia)
    onboard.install_voice(run=lambda cmd, **k: ran.append([str(c) for c in cmd]), torch_of=lambda py: torch)
    return ran


def test_nvidia_gets_the_cuda_build_of_the_same_torch(monkeypatch):
    ran = _calls(monkeypatch, True, ('2.15.0+cpu', '2.15.0+cpu', False))
    cuda = [c for c in ran if onboard.CUDA_INDEX in c]
    assert len(cuda) == 1 and 'torch==2.15.0' in cuda[0] and 'torchaudio==2.15.0' in cuda[0] and '--force-reinstall' in cuda[0]
    assert ran.index(cuda[0]) > next(i for i, c in enumerate(ran) if 'requirements-tts.txt' in ' '.join(c))  # after voxcpm chose torch


def test_no_card_or_cuda_already_working_installs_nothing_more(monkeypatch):
    for nvidia, torch in ((False, ('2.15.0+cpu', '2.15.0+cpu', False)), (True, ('2.15.0+cu128', '2.15.0+cu128', True))):
        assert not [c for c in _calls(monkeypatch, nvidia, torch) if onboard.CUDA_INDEX in c]


def test_nvidia_smi_is_read_as_an_nvidia_card():
    assert onboard.has_nvidia([{'vendor': 'nvidia', 'name': 'RTX 4050'}]) and not onboard.has_nvidia([{'vendor': 'apple'}])
