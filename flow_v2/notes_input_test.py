"""
Does the note need the translation step? Same note model (qwen3:14b), same strict prompt; only the INPUT changes.

  exp2  clean text, 12 script samples, reference = notes_script_sampleN.txt (the original note)
        T = Tamil script (mixed with English words), M = MADLAD-400 English of it, E = hand-written English (control)
  exp1  real ASR text of the 11 recordings of the new pipeline
        T = the pipeline text as is (already generated: final_pipeline/<id>/note.md), E = MADLAD English of that same text

  python flow_v2/notes_input_test.py exp2          (main environment, Ollama running)
  python flow_v2/notes_input_test.py translate     (main environment; unloads the LLM from the GPU first)
  python flow_v2/notes_input_test.py exp1
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from pipeline.notes import NOTE_PROMPT_STRICT

MODEL = "qwen3:14b"
OUT = HERE / "output" / "notes_input_test"
SENT = "It is mostly Tamil, with English medical words and some Hindi, and it contains mistakes."
SENT_EN = "It is in English (translated from the speech) and may contain mistakes, including mistranslations."
assert SENT in NOTE_PROMPT_STRICT


def ollama(prompt):
    r = requests.post("http://localhost:11434/api/chat", timeout=1800, json={
        "model": MODEL, "stream": False, "think": False, "keep_alive": "30m",
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1500},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def note(transcript, english):
    p = NOTE_PROMPT_STRICT.replace(SENT, SENT_EN) if english else NOTE_PROMPT_STRICT
    return ollama(p + transcript[:24000])


def unload():
    requests.post("http://localhost:11434/api/generate", json={"model": MODEL, "keep_alive": 0}, timeout=120)


def exp2():
    times = {}
    for k in range(1, 13):
        d = ROOT / "script_testing" / f"sample{k}"
        tam = (d / f"tamil_script_sample{k}.txt").read_text(encoding="utf-8").replace("டாக்டர்:", "Doctor:").replace("பேஷன்ட்:", "Patient:")
        inputs = {"T": (tam, False), "M": ((d / f"madlad_english_sample{k}.txt").read_text(encoding="utf-8"), True),
                  "E": ((d / f"english_script_sample{k}.txt").read_text(encoding="utf-8"), True)}
        o = OUT / "exp2" / f"sample{k}"
        o.mkdir(parents=True, exist_ok=True)
        for tag, (txt, en) in inputs.items():
            t = time.perf_counter()
            (o / f"{tag}.md").write_text(note(txt, en), encoding="utf-8")
            times[f"sample{k}_{tag}"] = round(time.perf_counter() - t, 1)
        print("exp2 sample", k, {t: times[f"sample{k}_{t}"] for t in "TME"}, flush=True)
    (OUT / "exp2_times.json").write_text(json.dumps(times, indent=1), encoding="utf-8")


def translate():
    unload()
    import scribe_core as sc
    cfg = sc.Config()
    sc.free()
    for d in sorted((HERE / "output" / "final_pipeline").iterdir()):
        if not (d / "b.json").exists():
            continue
        b = json.loads((d / "b.json").read_text(encoding="utf-8"))
        segs = [s for s in b["segments"] if (s.get("text") or "").strip() and not str(s["text"]).startswith("[ASR")]
        t = time.perf_counter()
        sc.normalize_code_mix(segs, cfg)
        sc.translate_to_english(segs, cfg)
        dt = time.perf_counter() - t
        lines = [f"[{int(s['start'] // 60):02d}:{int(s['start'] % 60):02d}] {s['role']}: {s.get('english') or s['text']}"
                 for s in sorted(segs, key=lambda x: x["start"])]
        (d / "english_transcript.txt").write_text("\n".join(lines), encoding="utf-8")
        print("translated", d.name, round(dt, 1), "s", flush=True)
    sc.free()


def exp1():
    times = {}
    for d in sorted((HERE / "output" / "final_pipeline").iterdir()):
        if not (d / "english_transcript.txt").exists():
            continue
        o = OUT / "exp1" / d.name
        o.mkdir(parents=True, exist_ok=True)
        t = time.perf_counter()
        (o / "E.md").write_text(note((d / "english_transcript.txt").read_text(encoding="utf-8"), True), encoding="utf-8")
        times[d.name] = round(time.perf_counter() - t, 1)
        print("exp1", d.name, times[d.name], flush=True)
    (OUT / "exp1_times.json").write_text(json.dumps(times, indent=1), encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"exp2": exp2, "translate": translate, "exp1": exp1}[sys.argv[1]]()
    print("done", sys.argv[1])
