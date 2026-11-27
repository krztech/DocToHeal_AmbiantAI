"""Stage 2 (optional): DeepFilterNet noise suppression.

DeepFilterNet works at 48 kHz, so the 16 kHz audio is resampled up, enhanced and brought back to 16 kHz.
If the package is missing or fails, the audio is returned unchanged and the reason is reported (never a failed job).
Denoising can remove soft consonants that ASR needs; keep it off unless a test on your own audio shows it helps.
"""
import numpy as np

from .audio import SR, resample

_STATE = {}


def denoise(audio):
    """-> (audio, note). note is None when denoising ran, else why it was skipped."""
    try:
        import torch
        from df.enhance import enhance, init_df
    except Exception as e:
        return audio, f"DeepFilterNet not available ({e.__class__.__name__}); audio left as it was"
    try:
        if "m" not in _STATE:
            _STATE["m"], _STATE["df"], _ = init_df()
        sr_df = _STATE["df"].sr()
        x = torch.from_numpy(resample(audio, SR, sr_df))[None, :]
        y = enhance(_STATE["m"], _STATE["df"], x)[0].cpu().numpy()
        return resample(y, sr_df, SR).astype(np.float32)[:len(audio)], None
    except Exception as e:
        return audio, f"DeepFilterNet failed ({e.__class__.__name__}: {str(e)[:120]}); audio left as it was"
