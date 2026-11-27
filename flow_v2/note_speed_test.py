"""
Where does the note time go, and can a faster model keep the quality?
Same strict prompt and the same frozen-flow transcripts; only the model changes. Ollama reports its own timers:
load, prompt processing (prompt_eval) and generation (eval), plus token counts.

  python flow_v2/note_speed_test.py          (main environment, Ollama running)

Quality = the fact check of score_input_test.py: numbers / drugs / medical terms of the read-aloud script found in the note, and numbers in the note
that are not in the script. Output: output/note_speed_test/results.json and one note per model and recording.
"""
import json
import os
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

src = (HERE / "score_input_test.py").read_text(encoding="utf-8").split("# ------------------------------------------------------------------ exp2")[0]
src = src.replace("HERE = Path(__file__).resolve().parent", f"HERE = Path(r'{HERE}')")
exec(compile(src, "score_helpers", "exec"))                      # facts, fact_scores, script_numbers, read

MODELS = sys.argv[1].split(",") if len(sys.argv) > 1 else ["qwen3:14b", "Qwen2.5:7b", "llama3.1:8b", "llama3.2:3b"]
RECS = ["051542a1", "98fcb368", "sample1", "sample2"]
FP = HERE / "output" / "final_pipeline"
OUTD = HERE / "output" / "note_speed_test"
OUTD.mkdir(parents=True, exist_ok=True)


def script_of(k):
    if k.startswith("sample"):
        return read(ROOT / "script_testing" / k / f"tamil_script_{k}.txt")
    return read(next((ROOT / "records3_test" / "data").glob(k + "*")) / "original_audio_script.txt")


def call(model, transcript):
    extra = {"think": False} if model.lower().startswith("qwen3") else {}
    t = time.perf_counter()
    r = requests.post("http://localhost:11434/api/chat", timeout=1800, json={
        **extra, "model": model, "stream": False, "keep_alive": "10m",
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1500},
        "messages": [{"role": "user", "content": NOTE_PROMPT_STRICT + transcript}]})
    r.raise_for_status()
    j = r.json()
    wall = time.perf_counter() - t
    ns = lambda k: j.get(k, 0) / 1e9
    return j["message"]["content"].strip(), {
        "wall_s": round(wall, 1), "load_s": round(ns("load_duration"), 1), "prompt_tokens": j.get("prompt_eval_count"),
        "prompt_s": round(ns("prompt_eval_duration"), 1), "output_tokens": j.get("eval_count"), "generate_s": round(ns("eval_duration"), 1),
        "tokens_per_s": round(j.get("eval_count", 0) / max(ns("eval_duration"), 1e-9), 1)}


results = {}
for model in MODELS:
    requests.post("http://localhost:11434/api/generate", json={"model": model, "prompt": "hi", "stream": False, "keep_alive": "10m",
                                                               "options": {"num_predict": 1}}, timeout=600)   # load, not timed
    for k in RECS:
        tr = (FP / k / "transcript.txt").read_text(encoding="utf-8")
        note, st_ = call(model, tr)
        f = facts(script_of(k))
        sn = script_numbers(script_of(k))
        st_.update(fact_scores(note, f, sn))
        st_["words"] = len(note.split())
        results[f"{model}|{k}"] = st_
        (OUTD / f"{model.replace(':', '_')}_{k}.md").write_text(note, encoding="utf-8")
        print(model, k, st_, flush=True)
    requests.post("http://localhost:11434/api/generate", json={"model": model, "keep_alive": 0}, timeout=120)
json.dump(results, open(OUTD / "results.json", "w"), indent=1, default=float)
print("done")
