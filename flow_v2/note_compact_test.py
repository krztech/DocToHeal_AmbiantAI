"""Does a more compact strict prompt cut note time without losing facts? qwen3:14b, same 4 frozen-flow transcripts as note_speed_test.py.
V0 = current strict prompt; V1 = never copy Tamil script, unclear items as time stamp + a few English words, at most 3;
V2 = V1 + short bullets, no repetition between sections."""
import json, os, sys, time
from pathlib import Path
import requests
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
os.chdir(ROOT); sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
from pipeline.notes import NOTE_PROMPT_STRICT as V0
src = (HERE / "score_input_test.py").read_text(encoding="utf-8").split("# ------------------------------------------------------------------ exp2")[0]
src = src.replace("HERE = Path(__file__).resolve().parent", f"HERE = Path(r'{HERE}')")
exec(compile(src, "score_helpers", "exec"))
OLD5 = '5. If part of the transcript is unintelligible or nonsense, do not guess what it meant and do not put it in the note; list it in a few words under "Unclear in transcript".'
NEW5 = ('5. If part of the transcript is unintelligible or nonsense, do not guess what it meant and do not put it in the note. List at most 3 such places under '
        '"Unclear in transcript", each as its time stamp [mm:ss] plus a few English words. NEVER copy Tamil script anywhere in the note: write everything in English.')
assert OLD5 in V0
V1 = V0.replace(OLD5, NEW5)
V2 = V1.replace("7. Do not mention these rules.", "7. Be concise: short bullet points, no sentence longer than 15 words, and do not repeat the same fact in two sections. Do not mention these rules.")
assert V2 != V1
P = {"V0 current": V0, "V1 no Tamil, <=3 unclear": V1, "V2 V1 + concise bullets": V2}
RECS = ["051542a1", "98fcb368", "sample1", "sample2"]
FP = HERE / "output" / "final_pipeline"
def script_of(k):
    return read(ROOT / "script_testing" / k / f"tamil_script_{k}.txt") if k.startswith("sample") else read(next((ROOT / "records3_test" / "data").glob(k + "*")) / "original_audio_script.txt")
requests.post("http://localhost:11434/api/generate", json={"model": "qwen3:14b", "prompt": "hi", "stream": False, "keep_alive": "10m", "options": {"num_predict": 1}}, timeout=600)
res = {}
for name, prompt in P.items():
    for k in RECS:
        tr = (FP / k / "transcript.txt").read_text(encoding="utf-8")
        r = requests.post("http://localhost:11434/api/chat", timeout=1800, json={"model": "qwen3:14b", "stream": False, "think": False, "keep_alive": "10m",
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1500}, "messages": [{"role": "user", "content": prompt + tr}]}).json()
        note = r["message"]["content"].strip()
        f = facts(script_of(k)); sn = script_numbers(script_of(k))
        s = fact_scores(note, f, sn)
        s.update(wall_s=round((r.get("total_duration", 0) - r.get("load_duration", 0)) / 1e9, 1), out_tokens=r.get("eval_count"), words=len(note.split()),
                 tamil_chars=len(re.findall(r"[\u0B80-\u0BFF]", note)))
        res[f"{name}|{k}"] = s
        (HERE / "output" / "note_speed_test" / f"compact_{name[:2]}_{k}.md").write_text(note, encoding="utf-8")
        print(name, k, s, flush=True)
json.dump(res, open(HERE / "output" / "note_speed_test" / "compact_results.json", "w"), indent=1, default=float)
print("\nvariant                         time s  out tokens  words  Tamil chars | num rec  drug rec  term rec  invented  (mean of 4)")
for name in P:
    g = lambda m: mean([res[f"{name}|{k}"][m] for k in RECS])
    print(f"{name:30s} {sum(res[f'{name}|{k}']['wall_s'] for k in RECS):7.1f} {sum(res[f'{name}|{k}']['out_tokens'] for k in RECS):10d} {sum(res[f'{name}|{k}']['words'] for k in RECS):6d} {sum(res[f'{name}|{k}']['tamil_chars'] for k in RECS):11d} | "
          f"{g('num_recall'):7.2f} {g('drug_recall'):9.2f} {g('term_recall'):9.2f} {sum(res[f'{name}|{k}']['invented'] for k in RECS):9d}")
