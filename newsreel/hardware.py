"""What this machine has (OS, CPU, RAM, GPU/VRAM, disk) and which local LLM fits each task.

Used by the setup wizard's LLM step: the person sees the machine, the best model that fits for each task
(script, judge, summary) with alternatives, and chooses what to install. Nothing is installed here.
Detection uses only the standard library and the GPU vendor's own tool when present (nvidia-smi); any
part it cannot read is reported as unknown instead of guessed.
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import subprocess
from importlib import resources
from pathlib import Path

from .util import ROOT

GB = 1024 ** 3


def _run(cmd, timeout=5):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout if p.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def ram_bytes():
    sysname = platform.system()
    try:
        if sysname == 'Linux':
            for line in Path('/proc/meminfo').read_text(encoding='ascii').splitlines():
                if line.startswith('MemTotal:'):
                    return int(line.split()[1]) * 1024
        if sysname == 'Darwin':
            return int(_run(['sysctl', '-n', 'hw.memsize']).strip() or 0) or None
        if sysname == 'Windows':
            class MS(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong), ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            m = MS(); m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
            return int(m.ullTotalPhys)
    except (OSError, ValueError, AttributeError):
        pass
    return None


def gpus(run=_run):
    """[{name, vram_bytes, vendor}] from nvidia-smi; Apple silicon reports unified memory."""
    out = []
    smi = run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'])
    for line in smi.splitlines():
        if ',' in line:
            name, mem = line.rsplit(',', 1)
            try:
                out.append({'vendor': 'nvidia', 'name': name.strip(), 'vram_bytes': int(float(mem.strip())) * 1024 * 1024})
            except ValueError:
                pass
    if not out and platform.system() == 'Darwin' and platform.machine() == 'arm64':
        out.append({'vendor': 'apple', 'name': 'Apple silicon (unified memory)', 'vram_bytes': None, 'unified': True})
    return out


# Where the local models (voice, captions) run best on this machine, and the PyTorch build that gets there.
TORCH_INDEX = {'cuda': 'https://download.pytorch.org/whl/cu126',     # NVIDIA, drivers from 560 on; the longest run of torch builds
               'rocm': 'https://download.pytorch.org/whl/rocm6.4',   # AMD on Linux (PyTorch has no ROCm build for Windows)
               'mps': None, 'cpu': None}                             # PyPI's build: Apple's GPU on a Mac, else the processor
# The voice (VoxCPM2) runs in float32 on Apple's GPU (half precision glitches its audio there, voxcpm's own note).
# Measured on an M1 Pro with 16 GB and the language model out of memory: it swapped, ~90 s a step against 3-25 s on
# the processor. 32 GB stays the floor.
MPS_MIN_RAM = 32 * GB


def accelerator(g=None, ram=None, system=None, machine=None, run=_run) -> str:
    """cuda, rocm, mps or cpu: the best place this machine has for the local voice and captions."""
    g = gpus(run) if g is None else g
    system = system or platform.system(); machine = (machine or platform.machine()).lower()
    if any(x.get('vendor') == 'nvidia' for x in g):
        return 'cuda'
    if system == 'Linux' and (shutil.which('rocm-smi') or Path('/opt/rocm').exists()):
        return 'rocm'
    if apple_silicon(system, machine):
        ram = ram_bytes() if ram is None else ram
        return 'mps' if (ram or 0) >= MPS_MIN_RAM else 'cpu'
    return 'cpu'


def torch_device(torch, accel=None) -> str:
    """The device to load a local model on, from what PyTorch can use now. NEWSREEL_TTS_DEVICE overrides it."""
    forced = os.environ.get('NEWSREEL_TTS_DEVICE')
    if forced:
        return forced
    if torch.cuda.is_available():  # NVIDIA, and AMD through ROCm
        return 'cuda'
    mps = getattr(getattr(torch, 'backends', None), 'mps', None)
    if mps is not None and mps.is_available() and (accel or accelerator()) == 'mps':
        return 'mps'
    return 'cpu'


def apple_silicon(system=None, machine=None) -> bool:
    return (system or platform.system()) == 'Darwin' and (machine or platform.machine()).lower() == 'arm64'


def _encodes(ffmpeg, encoder, run=subprocess.run) -> bool:
    """Does this ffmpeg encode with `encoder` here? One real frame, not just the build's list: a listed hardware
    encoder can still refuse to start."""
    try:
        r = run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=size=320x240:rate=1:duration=1',
                 '-frames:v', '1', '-an', '-c:v', encoder, '-b:v', '1M', '-f', 'null', '-'], capture_output=True, timeout=20)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


_HW = {}


def gpu_encode(setting=None, system=None, machine=None) -> bool:
    """Encode the video on the graphics chip? video.gpu_encode in the config decides when set (true or false).
    Left out: yes on Apple silicon, whose VideoToolbox encoder takes the H.264 off the processor, else no."""
    if setting is not None:
        return bool(setting)
    return apple_silicon(system, machine)


# VideoToolbox's average-bitrate mode spends far less than asked on motion graphics: a final render asked for 6 Mb/s
# came out at 39 MB where libx264 at the same 6 Mb/s gave 91 MB (about 2.6 Mb/s). It is also a less efficient encoder
# than libx264 at the same bitrate. So it is asked for twice libx264's rate, and the render measures what it got
# (scenes.render falls back to libx264 below VT_FLOOR of libx264's rate). docs/configuration.md explains the choice.
VT_BOOST = 2
VT_FLOOR = 0.9


def scale_rate(rate: str, k: float) -> str:
    """'6M' scaled by k, in ffmpeg's notation: scale_rate('6M', 2) == '12M'."""
    unit = rate[-1] if rate[-1] in 'kKmM' else ''
    value = float(rate[:-1] if unit else rate) * k
    return f'{value:g}{unit}'


def rate_bps(rate: str) -> float:
    """'6M' -> 6000000.0"""
    mult = {'k': 1e3, 'K': 1e3, 'm': 1e6, 'M': 1e6}.get(rate[-1], 1)
    return float(rate[:-1] if mult != 1 else rate) * mult


def h264_args(ffmpeg, bitrate, setting=None, system=None, machine=None, probe=_encodes) -> list[str]:
    """ffmpeg's H.264 encoder arguments at libx264's `bitrate`: VideoToolbox when gpu_encode() and this ffmpeg can
    use it (asked for VT_BOOST times the rate, which it undershoots), else libx264."""
    if gpu_encode(setting, system, machine):
        key = (ffmpeg, 'h264_videotoolbox')
        if key not in _HW:
            _HW[key] = probe(ffmpeg, 'h264_videotoolbox')
        if _HW[key]:
            return ['-c:v', 'h264_videotoolbox', '-b:v', scale_rate(bitrate, VT_BOOST),
                    '-maxrate', scale_rate(bitrate, VT_BOOST * 1.5), '-bufsize', scale_rate(bitrate, VT_BOOST * 3),
                    '-allow_sw', '1']
    return ['-c:v', 'libx264', '-b:v', bitrate]


def detect(run=_run):
    g = gpus(run)
    ram = ram_bytes()
    disk = shutil.disk_usage(ROOT)
    vram = max((x['vram_bytes'] or 0 for x in g), default=0) or None
    if any(x.get('unified') for x in g) and ram:
        vram = int(ram * 0.65)  # what macOS lets the GPU use by default, roughly
    return {'os': f'{platform.system()} {platform.release()}', 'arch': platform.machine(), 'cpu': platform.processor() or platform.machine(),
            'cores': os.cpu_count(), 'ram_bytes': ram, 'gpus': g, 'vram_bytes': vram, 'disk_free_bytes': disk.free,
            'accelerator': accelerator(g, ram),
            'ollama': _ollama_installed(), 'ollama_running': _ollama_running(), 'installed_models': installed_models()}


def _ollama_installed():
    from . import onboard
    return bool(onboard.ollama_exe())


def _ollama_running():
    if not _ollama_installed():
        return False
    from . import onboard
    return onboard.ollama_running()


def installed_models():
    """Tags already downloaded in Ollama, or [] when its server is not running."""
    if not _ollama_installed():
        return []
    import urllib.request
    from . import onboard
    try:
        with urllib.request.urlopen(f'{onboard.ollama_base()}/api/tags', timeout=2) as r:
            return sorted(m['name'] for m in json.loads(r.read()).get('models', []))
    except Exception:  # noqa: BLE001 - a stopped server simply means nothing to list
        return []


def catalog():
    return json.loads(resources.files('newsreel').joinpath('catalog', 'llm.json').read_text(encoding='utf-8'))


def need_gb(m, context_gb=1.0):
    """Memory to run a model fully on the GPU: weights plus runtime and a modest context."""
    return round(m['size_gb'] * 1.15 + context_gb, 1)


def fit(m, hw):
    vram = (hw.get('vram_bytes') or 0) / GB
    ram = (hw.get('ram_bytes') or 0) / GB
    disk = (hw.get('disk_free_bytes') or 0) / GB
    if disk and m['size_gb'] + 2 > disk:
        return 'no_disk'
    if vram and need_gb(m) <= vram:
        return 'gpu'
    if vram and m['size_gb'] <= vram * 1.25 and ram and need_gb(m) <= vram + ram * 0.5:
        return 'partial'  # most layers on the GPU, the rest in RAM: works, somewhat slower
    if ram and need_gb(m) <= ram * 0.6:
        return 'cpu'  # runs, slowly, from RAM (or split between GPU and RAM)
    return 'too_big'


def recommend(hw: dict | None = None, cat: dict | None = None):
    """For each task: the best model that fits on the GPU (else in RAM), with alternatives and the ones that don't fit."""
    hw = hw or detect(); cat = cat or catalog()
    penalty = {'gpu': 0, 'partial': 0.5, 'cpu': 2}  # quality first, speed as a tie-breaker
    installed = set(hw.get('installed_models') or [])
    rows = [{**m, 'need_gb': need_gb(m), 'fit': fit(m, hw), 'installed': m['tag'] in installed} for m in cat['models']]
    out = {}
    rank = penalty
    for task in cat['tasks']:
        ok = sorted((r for r in rows if r['fit'] in rank), key=lambda r: (penalty[r['fit']] - r['scores'].get(task, 0), r['size_gb']))
        out[task] = {'about': cat['tasks'][task], 'best': ok[0] if ok else None, 'alternatives': ok[1:4],
                     'too_big': [r['tag'] for r in rows if r['fit'] not in rank][:4]}
    return {'hardware': hw, 'tasks': out, 'models': sorted(rows, key=lambda r: r['size_gb']), 'hosted': [
        {'provider': 'claude-code', 'about': 'Claude through Claude Code (your Claude plan); nothing to download'},
        {'provider': 'anthropic-api', 'about': 'Claude through the API (pay per use; key in the environment or `ant auth login`)'}],
        'checked': cat['checked'], 'note': cat['note'],
        'voice_note': 'The voice model (VoxCPM2) also uses the GPU; the routine runs LLM and voice one after the other.'}


# The visual pack (#194, newsreel/catalog/vision.json): the basic models (faces, cutout, depth, shots) are small and run
# on the processor; SAM 2, which follows an object through a clip, only where a graphics card or Apple's GPU carries it.
SAM2_MIN_VRAM = 6 * GB


def vision_tier(hw: dict) -> str:
    """low-disk (the visual pack is skipped), basic, or capable (SAM 2 too)."""
    from .vision import VISION_MIN_FREE_GB
    disk = hw.get('disk_free_bytes')
    if disk is not None and disk < VISION_MIN_FREE_GB * GB:
        return 'low-disk'
    accel = hw.get('accelerator') or 'cpu'
    if accel in ('cuda', 'rocm') and (hw.get('vram_bytes') or 0) >= SAM2_MIN_VRAM:
        return 'capable'
    if accel == 'mps':  # already gated by MPS_MIN_RAM
        return 'capable'
    return 'basic'
