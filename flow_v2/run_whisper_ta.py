"""
vasista22/whisper-tamil-large-v2 on the SAME segments the new flow produced (Nemotron 3 diarization), so the only thing that
changes against the new flow is the speech recogniser. Output has the same layout as flow_v2/output/<set>/<id>/segments.json.

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\run_whisper_ta.py

Tamil is forced (the model is a Tamil fine-tune), greedy decoding, fp16 on the GPU, segments longer than 28 s are cut in equal parts.
Models stay loaded between recordings; the time reported per recording is warm (the first recording is run once untimed).
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from pipeline import audio as A

SR = A.SR
MODEL = HERE / "models" / "whisper_ta"
JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
BATCH, MAX_CHUNK = 8, 28.0


def recordings():
    for d in sorted((ROOT / "records3_test" / "data").iterdir()):
        if (d / "original_audio_script.txt").exists():
            yield d.name[:8], d / "audio.webm", HERE / "output" / "records3" / d.name[:8], HERE / "output" / "whisper_ta" / d.name[:8]
    for n, job in JOB.items():
        yield n, ROOT / "test_recordings" / job / "audio.webm", HERE / "output" / n, HERE / "output" / "whisper_ta" / n


def main():
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    t = time.perf_counter()
    proc = WhisperProcessor.from_pretrained(str(MODEL))
    model = WhisperForConditionalGeneration.from_pretrained(str(MODEL), torch_dtype=torch.float16).to("cuda").eval()
    # the fine-tune ships an old generation config that cannot take language=...; use its base model's current one
    from transformers import GenerationConfig
    model.generation_config = GenerationConfig.from_pretrained("openai/whisper-large-v2")
    load_s = time.perf_counter() - t
    print(f"model loaded in {load_s:.1f}s, {sum(p.numel() for p in model.parameters()) / 1e9:.2f}B params", flush=True)

    def transcribe(clips):
        out = []
        for i in range(0, len(clips), BATCH):
            feats = proc([c for c in clips[i:i + BATCH]], sampling_rate=SR, return_tensors="pt").input_features.to("cuda", torch.float16)
            with torch.inference_mode():
                ids = model.generate(feats, language="ta", task="transcribe", num_beams=1, do_sample=False, max_new_tokens=220)
            out += [x.strip() for x in proc.batch_decode(ids, skip_special_tokens=True)]
        return out

    def run(audio, segs):
        pieces, owner = [], []
        for si, s in enumerate(segs):
            clip = audio[int(s["start"] * SR):int(s["end"] * SR)].astype(np.float32)
            if len(clip) < SR // 4:
                clip = np.pad(clip, (0, SR // 4 - len(clip)))
            for p in np.array_split(clip, max(1, int(np.ceil(len(clip) / (MAX_CHUNK * SR))))):
                pieces.append(p)
                owner.append(si)
        # longest first inside a batch keeps padding small; the order of the segments in the output is unchanged
        order = sorted(range(len(pieces)), key=lambda i: -len(pieces[i]))
        texts = [""] * len(pieces)
        for idx, txt in zip(order, transcribe([pieces[i] for i in order])):
            texts[idx] = txt
        res = [dict(s) for s in segs]
        for s in res:
            s["text"], s["lang"] = "", "ta"
        for o, txt in zip(owner, texts):
            res[o]["text"] = (res[o]["text"] + " " + txt).strip()
        return res

    first = True
    summary = {}
    for name, audio_p, seg_dir, out_dir in recordings():
        segs = json.loads((seg_dir / "segments.json").read_text(encoding="utf-8"))
        audio = A.load_audio(audio_p)
        if first:                                           # untimed warm-up on this recording (CUDA kernels, caches)
            run(audio, segs[:6])
            first = False
        torch.cuda.synchronize()
        t = time.perf_counter()
        res = run(audio, segs)
        torch.cuda.synchronize()
        dt = time.perf_counter() - t
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "segments.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        summary[name] = {"audio_s": round(len(audio) / SR, 1), "asr_s": round(dt, 2), "rtf": round(dt / (len(audio) / SR), 3), "segments": len(res)}
        print(name, summary[name], flush=True)
    (HERE / "output" / "whisper_ta" / "timings.json").write_text(json.dumps({"model_load_s": round(load_s, 1), "recordings": summary}, indent=1), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
