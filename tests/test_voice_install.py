"""The local voice runs where this machine runs it best: CUDA on NVIDIA, ROCm on AMD under Linux, Apple's GPU on a
Mac with room for it, else the processor. PyPI's torch for Windows is CPU only, about 13x slower on an RTX 4050."""
from types import SimpleNamespace

from newsreel import hardware, onboard

GB = hardware.GB


def _calls(accel, torch):
    ran = []
    onboard.install_voice(run=lambda cmd, **k: ran.append([str(c) for c in cmd]), torch_of=lambda py: torch, accel=accel)
    return ran


def test_nvidia_gets_the_cuda_build_of_the_same_torch_after_voxcpm_chose_it():
    ran = _calls('cuda', ('2.15.0+cpu', '2.15.0+cpu', 'cpu'))
    fix = [c for c in ran if hardware.TORCH_INDEX['cuda'] in c]
    assert len(fix) == 1 and {'torch', 'torchaudio', '--force-reinstall', '--no-deps'} <= set(fix[0])
    assert not [a for a in fix[0] if a.startswith('torch==')]  # PyPI's newest is often not built for CUDA yet
    assert ran.index(fix[0]) > next(i for i, c in enumerate(ran) if 'requirements-tts.txt' in ' '.join(c))


def test_amd_on_linux_gets_rocm_and_the_rest_keeps_pypi():
    assert [c for c in _calls('rocm', ('2.15.0', '2.15.0', 'cpu')) if hardware.TORCH_INDEX['rocm'] in c]
    for accel, torch in (('cpu', ('2.15.0+cpu', '2.15.0+cpu', 'cpu')), ('mps', ('2.15.0', '2.15.0', 'cpu')),
                         ('cuda', ('2.15.0+cu128', '2.15.0+cu128', 'cuda'))):
        assert not [c for c in _calls(accel, torch) if '--index-url' in c]


def test_the_machine_picks_its_accelerator():
    nv = [{'vendor': 'nvidia', 'name': 'RTX 4050'}]
    assert hardware.accelerator(nv, 16 * GB, 'Windows', 'AMD64') == 'cuda'
    assert hardware.accelerator([], 16 * GB, 'Windows', 'AMD64') == 'cpu'
    assert hardware.accelerator([{'vendor': 'apple'}], 64 * GB, 'Darwin', 'arm64') == 'mps'
    assert hardware.accelerator([{'vendor': 'apple'}], 16 * GB, 'Darwin', 'arm64') == 'mps'  # the LLM leaves memory first
    assert hardware.accelerator([{'vendor': 'apple'}], 8 * GB, 'Darwin', 'arm64') == 'cpu'


def test_the_device_follows_what_torch_can_use(monkeypatch):
    monkeypatch.delenv('NEWSREEL_TTS_DEVICE', raising=False)

    def torch(cuda, mps):
        return SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: cuda),
                               backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: mps)))
    assert hardware.torch_device(torch(True, False)) == 'cuda'
    assert hardware.torch_device(torch(False, True), 'mps') == 'mps'
    assert hardware.torch_device(torch(False, True), 'cpu') == 'cpu'
    monkeypatch.setenv('NEWSREEL_TTS_DEVICE', 'cpu')
    assert hardware.torch_device(torch(True, False)) == 'cpu'
