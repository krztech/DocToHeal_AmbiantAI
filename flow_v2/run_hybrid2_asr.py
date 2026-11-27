"""
Hybrid ASR: the OLD flow's segments and Tamil text, with every turn the old flow's language ID called English re-transcribed by
Indic-Transcribe Flex (forced English, mixed-script mode) instead of Whisper large-v3.

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\run_hybrid_asr.py       -> flow_v2/output/hybrid2/<id>/segments.json

Old segments: records2_test/out/<id>.json variant A (9 records_3 recordings) and the stored result_snapshot.json of samples 1 and 2.
Only the text of English-labelled turns changes; segmentation, speaker labels and all Tamil text stay as the old flow produced them.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import torch  # noqa: F401  (before onnxruntime)
from pipeline import audio as A
from pipeline.transcribe import Flex

SR = A.SR
JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}


def old_segments(k):
    if k in JOB:
        snap = json.loads((ROOT / "test_recordings" / JOB[k] / "result_snapshot.json").read_text(encoding="utf-8"))["segments"]
        return [{"start": s["start"], "end": s["end"], "spk": s["speaker"], "role": s["role"], "lang": s["language"], "text": s.get("original_text") or ""}
                for s in snap]
    segs = json.loads((ROOT / "records2_test" / "out" / f"{k}.json").read_text(encoding="utf-8"))["segments"]["A"]
    return [{"start": s["start"], "end": s["end"], "spk": s["spk"], "role": s["role"], "lang": s["lang"], "text": s.get("text") or ""} for s in segs]


recs = [(d.name[:8], d / "audio.webm") for d in sorted((ROOT / "records3_test" / "data").iterdir()) if (d / "original_audio_script.txt").exists()]
recs += [(n, ROOT / "test_recordings" / job / "audio.webm") for n, job in JOB.items()]
flex = Flex(HERE / "models" / "flex", HERE / "models" / "flex_repo" / "indic-transcribe-flex-fp16.tar", "fp16", "CUDAExecutionProvider",
            "mixed", ("ta", "en"), 28.0, 512)
print("provider:", flex.provider, flush=True)
summary = {}
for k, p in recs:
    audio = A.load_audio(p)
    segs = old_segments(k)
    probe = [dict(s) for s in segs]                  # copies: Flex decides ta / en for every old segment
    t = time.perf_counter()
    flex.transcribe(audio, probe)
    dt = time.perf_counter() - t
    en = []
    for s, p in zip(segs, probe):
        if p["lang"] == "en" and not p["text"].startswith("[ASR"):
            s["old_text"], s["old_lang"] = s["text"], s["lang"]
            s["text"], s["lang"] = p["text"], "en"
            en.append(s)
    out = HERE / "output" / "hybrid2" / k
    out.mkdir(parents=True, exist_ok=True)
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    secs = sum(s["end"] - s["start"] for s in en)
    summary[k] = {"english_turns": len(en), "english_s": round(secs, 1), "flex_s": round(dt, 2), "audio_s": round(len(audio) / SR, 1)}
    print(k, summary[k], flush=True)
(HERE / "output" / "hybrid2" / "timings.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
print("done")
