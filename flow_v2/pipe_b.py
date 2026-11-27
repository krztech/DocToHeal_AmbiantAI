"""
New-approach pipeline, part B (main environment): speaker identification (SpeechBrain voice print) -> roles -> routing ->
IndicConformer on the Tamil turns -> note (qwen3:14b, strict prompt) -> guard. Reads output/final_pipeline/<id>/a.json.

  .venv\\Scripts\\python.exe flow_v2\\pipe_b.py            (run from the scribe folder)

Routing rule (from eval_routing.py): a turn is English when Flex's text has at least 70% Latin-letter words; those turns keep Flex's text,
every other turn is transcribed by IndicConformer (Tamil). Doctor print: the doctor_ref stored in each recording's meta.json.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import numpy as np
import torch

import scribe_core as sc
import speakers
import voiceprint
from pipeline.notes import write_note_strict, guard

SR = sc.SR
THRESH = 0.7
MODEL = "qwen3:14b"
OUT = HERE / "output" / "final_pipeline"
JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
META = {d.name[:8]: d / "meta.json" for d in (ROOT / "records3_test/data").iterdir() if d.is_dir()}
META.update({n: ROOT / "test_recordings" / j / "meta.json" for n, j in JOB.items()})
store = voiceprint.Store(os.environ.get("VOICE_DIR", "voice_data"))
cfg = sc.Config()


def ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


names = sorted(p.name for p in OUT.iterdir() if p.is_dir() and (p / "a.json").exists())
loads = {}

# one-time loads and warm-ups, not part of any recording's time
first = json.loads((OUT / names[0] / "a.json").read_text(encoding="utf-8"))
audio0 = sc.load_audio(first["audio_path"])
t = time.perf_counter()
voiceprint.speaker_embedding(audio0[: 5 * SR])
loads["voiceprint model load + first embedding"] = round(time.perf_counter() - t, 2)
t = time.perf_counter()
seg0 = [dict(first["segments"][0], lang="ta")]
sc.run_indic(audio0, seg0, [0], cfg)
loads["IndicConformer load + first turn"] = round(time.perf_counter() - t, 2)
t = time.perf_counter()
write_note_strict("[00:01] Doctor (ta): hello\n[00:03] Patient (ta): hello doctor", MODEL)
loads["qwen3:14b load + first call"] = round(time.perf_counter() - t, 2)
print("loads", loads, flush=True)

for name in names:
    a = json.loads((OUT / name / "a.json").read_text(encoding="utf-8"))
    segs = a["segments"]
    T = {}
    sync(); t = time.perf_counter()
    audio = sc.load_audio(a["audio_path"])
    T["load audio (main process, duplicate)"] = time.perf_counter() - t

    # ---- speaker identification (voice print) and roles, same logic as scribe_core.transcribe
    t = time.perf_counter()
    meta = json.loads(META[name].read_text(encoding="utf-8")) if META[name].exists() else {}
    ref = (meta.get("options") or {}).get("doctor_ref")
    pr = store.get(ref) if ref else None
    doctor, match = "first", None
    if pr is not None:
        match = voiceprint.match_speakers(audio, segs, pr["embedding"], cfg.voice_threshold, cfg.hf_token)
        if match["speaker"] is None and match["score"] is not None and match["score"] < cfg.voice_not_doctor_below:
            doctor = "none"
        if match["speaker"] is not None:
            for s in segs:
                if s["spk"] in match.get("same", []):
                    s["spk"] = match["speaker"]
            doctor = str(speakers._order(segs).index(match["speaker"]))
    T["speaker identification (voice print)"] = time.perf_counter() - t
    t = time.perf_counter()
    sc.label_speakers(segs, doctor, cfg.interruptions)
    T["role assignment"] = time.perf_counter() - t

    # ---- routing and Tamil ASR
    t = time.perf_counter()
    eng = [s["latin_frac"] >= THRESH and bool(s["flex_text"].strip()) for s in segs]
    for s, e in zip(segs, eng):
        s["lang"] = "en" if e else "ta"
        s["text"] = s["flex_text"] if e else ""
    T["routing decision"] = time.perf_counter() - t
    idxs = [i for i, e in enumerate(eng) if not e]
    sync(); t = time.perf_counter()
    sc.run_indic(audio, segs, idxs, cfg)
    sync()
    T["IndicConformer on Tamil turns"] = time.perf_counter() - t
    tamil_speech = sum(segs[i]["end"] - segs[i]["start"] for i in idxs)

    # ---- transcript, note, guard
    lines = [f"[{ts(s['start'])}] {s['role']} ({s['lang']}): {s['text']}" for s in sorted(segs, key=lambda x: x["start"])
             if (s.get("text") or "").strip() and not str(s["text"]).startswith("[ASR")]
    transcript = "\n".join(lines)
    t = time.perf_counter()
    res = write_note_strict(transcript, MODEL)
    T["note (qwen3:14b, strict prompt)"] = time.perf_counter() - t
    t = time.perf_counter()
    flags = guard(res["note"], transcript)
    T["guard check"] = time.perf_counter() - t

    a["timings_main_s"] = {k: round(v, 3) for k, v in T.items()}
    a["tamil_speech_s"] = round(tamil_speech, 2)
    a["english_turns"] = int(sum(eng))
    a["turns"] = len(segs)
    a["voice_match"] = None if match is None else {"speaker": str(match["speaker"]), "score": match["score"]}
    a["doctor_rule"] = doctor
    a["flags"] = {"unsupported_number_lines": len(flags["unsupported_number_lines"]), "invented_dose": flags["invented_dose"]}
    (OUT / name / "transcript.txt").write_text(transcript, encoding="utf-8")
    (OUT / name / "note.md").write_text(res["note"], encoding="utf-8")
    (OUT / name / "b.json").write_text(json.dumps(a, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(name, a["audio_s"], a["timings_main_s"], flush=True)
(OUT / "b_loads.json").write_text(json.dumps(loads, indent=1), encoding="utf-8")
print("done")
