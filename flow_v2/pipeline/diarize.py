"""Stage 3: who speaks when, with NVIDIA Nemotron 3 Diarization through the transformers library (no NeMo needed)."""
import time

import numpy as np

from . import timing


class Diarizer:
    def __init__(self, repo, device="cuda"):
        import torch
        from transformers import AutoModelForAudioFrameClassification, AutoProcessor
        self.torch = torch
        self.device = device if torch.cuda.is_available() else "cpu"
        t = time.perf_counter()
        self.processor = AutoProcessor.from_pretrained(repo)
        self.model = AutoModelForAudioFrameClassification.from_pretrained(repo).to(self.device).eval()
        self.load_s = time.perf_counter() - t

    def raw(self, audio):
        """-> list of {"start", "end", "spk"} straight from the model, sorted by start; overlapping speech is kept."""
        sr = self.processor.feature_extractor.sampling_rate
        inputs = self.processor(audio, sampling_rate=sr).to(self.model.device, dtype=self.model.dtype)
        with self.torch.inference_mode():
            logits = self.model(**inputs).logits                 # (1, frames, 8), one frame every 10 ms
        out = self.processor.extract_speaker_dict(logits, inputs.attention_mask)[0]
        segs = []
        for s in out:
            spk = s["Speaker"]
            if isinstance(spk, str):
                digits = "".join(c for c in spk if c.isdigit())
                spk = int(digits) if digits else spk
            segs.append({"start": float(s["Start"]), "end": float(s["End"]), "spk": spk})
        return sorted(segs, key=lambda x: x["start"])

    def release(self):
        del self.model
        if self.torch.cuda.is_available():
            self.torch.cuda.empty_cache()


def clean(segs, min_segment_s=0.25, merge_gap_s=0.5):
    """Same speaker with a short gap -> one turn; very short pieces dropped. Segments of different speakers may overlap."""
    out = []
    for s in sorted(segs, key=lambda x: x["start"]):
        prev = next((o for o in reversed(out) if o["spk"] == s["spk"]), None)
        if prev and s["start"] - prev["end"] <= merge_gap_s:
            prev["end"] = max(prev["end"], s["end"])
        else:
            out.append(dict(s))
    return [s for s in out if s["end"] - s["start"] >= min_segment_s]
