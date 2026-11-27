"""N3: strict clinical prompt (flow_v2/pipeline/notes.py NOTE_PROMPT_STRICT) with qwen3:14b on the new flow's ASR text, 11 recordings.
Output: output/notes/<id>/n3_strict_prompt.md and n3_flags.json. Run with the main environment."""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from pipeline.notes import write_note_strict
JOB = ("sample1", "sample2")
recs = [(d.name[:8], HERE / "output/records3" / d.name[:8]) for d in sorted((ROOT / "records3_test/data").iterdir())
        if (d / "original_audio_script.txt").exists()] + [(n, HERE / "output" / n) for n in JOB]
times = {}
for k, d in recs:
    t = time.perf_counter()
    r = write_note_strict((d / "transcript.txt").read_text(encoding="utf-8"), "qwen3:14b")
    out = HERE / "output/notes" / k
    (out / "n3_strict_prompt.md").write_text(r["note"], encoding="utf-8")
    (out / "n3_flags.json").write_text(json.dumps(r["flags"], ensure_ascii=False, indent=1), encoding="utf-8")
    times[k] = round(time.perf_counter() - t, 1)
    print(k, times[k], "s; unsupported-number lines:", len(r["flags"]["unsupported_number_lines"]), "invented dose:", r["flags"]["invented_dose"], flush=True)
print("done")
