"""
New-approach pipeline, part A (flow_v2 environment): load audio -> diarization (Nemotron 3) -> Flex on every turn (routing pass).
Writes output/final_pipeline/<id>/a.json with the segments and the seconds spent in each step. Models are loaded and warmed up first,
so the per-recording times are warm-job times; load and warm-up are reported separately.

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\pipe_a.py
"""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import torch
from pipeline import audio as A, diarize as D
from pipeline.transcribe import Flex

JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
recs = [(d.name[:8], d / "audio.webm") for d in sorted((ROOT / "records3_test/data").iterdir()) if (d / "original_audio_script.txt").exists()]
recs += [(n, ROOT / "test_recordings" / j / "audio.webm") for n, j in JOB.items()]
OUT = HERE / "output" / "final_pipeline"


def sync():
    torch.cuda.synchronize()


loads = {}
t = time.perf_counter()
diar = D.Diarizer("nvidia/Nemotron-3-Diarization")
loads["diarization model load"] = round(time.perf_counter() - t, 2)
t = time.perf_counter()
flex = Flex(HERE / "models/flex", HERE / "models/flex_repo/indic-transcribe-flex-fp16.tar", "fp16", "CUDAExecutionProvider", "mixed", ("ta",), 28.0, 512)
loads["flex model load"] = round(time.perf_counter() - t, 2)
print("Flex provider:", flex.provider, flush=True)

# warm-up on the first recording (CUDA kernels, caches); not timed as part of any recording
t = time.perf_counter()
a0 = A.load_audio(recs[0][1])
w = D.clean(diar.raw(a0))[:6]
flex.transcribe(a0, w)
loads["warm-up (diarization + 6 Flex turns)"] = round(time.perf_counter() - t, 2)

for name, path in recs:
    sync()
    t0 = time.perf_counter()
    audio = A.load_audio(path)
    t1 = time.perf_counter()
    segs = D.clean(diar.raw(audio))
    sync()
    t2 = time.perf_counter()
    flex.transcribe(audio, segs)
    sync()
    t3 = time.perf_counter()
    for s in segs:
        words = (s.get("text") or "").split()
        s["flex_text"] = s.pop("text", "")
        s["latin_frac"] = round(sum(bool(re.search("[A-Za-z]", x)) for x in words) / len(words), 3) if words else 0.0
        s.pop("lang", None)
    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    rec = {"name": name, "audio_path": str(path), "audio_s": round(len(audio) / A.SR, 2),
           "speech_s": round(sum(s["end"] - s["start"] for s in segs), 2), "segments": segs,
           "timings_s": {"load audio (flow_v2 process)": round(t1 - t0, 3), "diarization (Nemotron 3)": round(t2 - t1, 3),
                         "Flex pass on every turn": round(t3 - t2, 3)}}
    (d / "a.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(name, rec["audio_s"], rec["timings_s"], flush=True)
(OUT / "a_loads.json").write_text(json.dumps(loads, indent=1), encoding="utf-8")
print("done", loads)
