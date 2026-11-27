"""
Silero VAD: tighten diarization segments to the speech inside them.

Diarization turns can carry leading/trailing silence, a fan, or a cough. ASR models invent words on such audio.
For every segment this finds the speech inside it, trims the segment to that (with padding), and drops it only if
no speech is found at all. It never merges or moves segments, so speaker labels and the doctor match are unchanged.
Runs on CPU. If silero-vad is not installed, segments are left as they are.
"""
import numpy as np

SR = 16000
_MODEL = {}


def _model():
    if "m" not in _MODEL:
        from silero_vad import load_silero_vad
        _MODEL["m"] = load_silero_vad(onnx=False)
    return _MODEL["m"]


def trim_segments(audio, segs, pad=0.20, threshold=0.35, min_speech_ms=150):
    """-> (kept segments, number dropped). Mutates start/end of kept segments. Returns the input if VAD is unavailable."""
    try:
        import torch
        from silero_vad import get_speech_timestamps
        model = _model()
    except Exception as e:                                   # not installed / model failed: do nothing
        print(f"[vad] skipped ({e.__class__.__name__})", flush=True)
        return segs, 0
    kept, dropped = [], 0
    for s in segs:
        a, b = int(s["start"] * SR), int(s["end"] * SR)
        chunk = audio[a:b]
        peak = float(np.abs(chunk).max()) if len(chunk) else 0.0
        if peak > 0:                                         # soft voices: judge a levelled copy
            chunk = chunk * min(0.5 / peak, 30.0)
        try:
            ts = get_speech_timestamps(torch.from_numpy(chunk.astype(np.float32)), model, sampling_rate=SR,
                                       threshold=threshold, min_speech_duration_ms=min_speech_ms)
        except Exception:
            kept.append(s)
            continue
        if not ts:
            dropped += 1
            continue
        start, end = s["start"], s["end"]
        s["start"] = max(start, start + ts[0]["start"] / SR - pad)
        s["end"] = min(end, start + ts[-1]["end"] / SR + pad)
        kept.append(s)
    return kept, dropped
