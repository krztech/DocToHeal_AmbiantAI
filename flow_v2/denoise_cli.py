"""
DeepFilterNet in its own environment (flow_v2/.venv_df, CPU torch 2.1 + numpy 1.x), so it cannot disturb the main flow_v2 environment.

  flow_v2\\.venv_df\\Scripts\\python.exe flow_v2\\denoise_cli.py <audio in> <wav out>

ffmpeg converts any input to 48 kHz mono (DeepFilterNet's native rate); the cleaned 48 kHz WAV is written. The flow then loads
that WAV like any other file and resamples it to 16 kHz.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import soundfile as sf
import torch
from df.enhance import enhance, init_df

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
env = Path(__file__).resolve().parents[1] / ".env"
ffmpeg = os.environ.get("FFMPEG_PATH") or next(
    (l.split("=", 1)[1].strip() for l in env.read_text(encoding="utf-8").splitlines() if l.startswith("FFMPEG_PATH=")), "ffmpeg")
t0 = time.perf_counter()
model, state, _ = init_df()
t_load = time.perf_counter() - t0
fd, tmp = tempfile.mkstemp(suffix=".wav")
os.close(fd)
try:
    subprocess.run([ffmpeg, "-y", "-i", str(src), "-ar", str(state.sr()), "-ac", "1", tmp], check=True, capture_output=True)
    wav, sr = sf.read(tmp, dtype="float32")
finally:
    os.remove(tmp)
t1 = time.perf_counter()
out = enhance(model, state, torch.from_numpy(wav)[None, :])
t_run = time.perf_counter() - t1
dst.parent.mkdir(parents=True, exist_ok=True)
sf.write(str(dst), out[0].numpy(), sr)
print(f"denoised {len(wav) / sr:.1f}s of audio in {t_run:.1f}s (model load {t_load:.1f}s) -> {dst}")
