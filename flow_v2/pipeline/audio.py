"""Stage 1: audio file -> 16 kHz mono float32."""
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000
ROOT = Path(__file__).resolve().parents[2]          # scribe/


def _ffmpeg():
    """FFMPEG_PATH from the environment, else from the existing .env (read only), else `ffmpeg` on PATH."""
    if os.environ.get("FFMPEG_PATH"):
        return os.environ["FFMPEG_PATH"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("FFMPEG_PATH="):
                return line.split("=", 1)[1].strip()
    return "ffmpeg"


def resample(x, sr_from, sr_to):
    if sr_from == sr_to:
        return x
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(int(sr_from), int(sr_to))
    return resample_poly(x, int(sr_to) // g, int(sr_from) // g).astype(np.float32)


def load_audio(path, max_minutes=90, normalize=False):
    """WAV/FLAC/OGG/MP3 load directly; webm/m4a/mp4 go through ffmpeg. Raises ValueError with the fix on a bad file."""
    path = Path(path)
    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception:
        fd, tmp = tempfile.mkstemp(suffix=".wav", prefix="flow_v2_")
        os.close(fd)
        try:
            subprocess.run([_ffmpeg(), "-y", "-i", str(path), "-ar", str(SR), "-ac", "1", tmp],
                           check=True, capture_output=True)
            data, sr = sf.read(tmp, dtype="float32", always_2d=True)
        except FileNotFoundError:
            raise ValueError("This audio format needs ffmpeg and it was not found. Install it or set FFMPEG_PATH.")
        except subprocess.CalledProcessError:
            raise ValueError(f"ffmpeg could not decode {path.name}; the file may be empty or damaged.")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    if len(data) / sr > max_minutes * 60:
        raise ValueError(f"The recording is {len(data) / sr / 60:.0f} minutes; the limit is {max_minutes}.")
    audio = resample(data.mean(axis=1), sr, SR)
    if audio.size == 0:
        raise ValueError("The recording contains no audio.")
    return level(audio) if normalize else audio


def level(audio, target_rms=0.08, max_gain_db=30.0, floor=1e-4):
    """Same rule as scribe_core.normalize_level: gain from the voiced frames, capped, peak kept below clipping."""
    frame = SR // 50
    n = len(audio) // frame
    if n == 0:
        return audio
    rms = np.sqrt((audio[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    loud = rms[rms > max(floor, rms.max() * 0.1)]
    if loud.size == 0:
        return audio
    gain = min(target_rms / float(np.median(loud)), 10 ** (max_gain_db / 20))
    if gain <= 1.0:
        return audio
    out = audio * gain
    peak = np.abs(out).max()
    return (out * (0.97 / peak) if peak > 0.97 else out).astype(np.float32)
