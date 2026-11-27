"""
Time the Current flow's note step. run_local.py does not log it, so this repeats ONLY the note call (same function and inputs as
run_local.py: english transcript from the saved segments -> draft_note_checked with the same model) and records the seconds.
The saved notes that were scored are not touched; the timing goes to New_Script_Testing/results/note_timing_old.json.

  ..\\.venv\\Scripts\\python.exe time_old_notes.py [--surrounding nc_mic] [--model Qwen2.5:7b]
Run it when nothing else uses the GPU / Ollama, and after one warm-up call (the first call includes loading the model).
"""
import argparse
import json
import time
from pathlib import Path

from scribe_core import aside_text, draft_note_checked, english_text, note_source, ollama_ready

RESULTS = Path(__file__).resolve().parent.parent / "New_Script_Testing" / "results"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--surrounding", default="nc_mic")
    ap.add_argument("--model", default="Qwen2.5:7b")
    a = ap.parse_args()
    ollama_ready(a.model)
    out = {}
    dirs = sorted((RESULTS / "old" / a.surrounding).glob("sample_*"), key=lambda p: int(p.name.split("_")[1]))
    first = json.loads((dirs[0] / "segments.json").read_text(encoding="utf-8"))
    draft_note_checked("Doctor: hello\nPatient: hello doctor, I have a headache for three days." * 3, a.model)       # warm-up, not recorded
    for d in dirs:
        segs = json.loads((d / "segments.json").read_text(encoding="utf-8"))
        en = english_text(segs)
        t = time.perf_counter()
        res = draft_note_checked(en, a.model, asides=bool(aside_text(segs)), source=note_source(segs))
        dt = time.perf_counter() - t
        out[d.name] = dict(seconds=round(dt, 2), status=res["status"], note_words=len((res["note"] or "").split()), input_chars=len(en))
        print(d.name, out[d.name], flush=True)
    (RESULTS / "note_timing_old.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
