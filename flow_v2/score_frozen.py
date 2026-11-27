"""OIWER and WER of the FROZEN flow's own transcripts (output/final_pipeline/<id>/b.json) against the old flow, per recording.
Same lattice and scorer as oiwer_score.py. Run with the OIWER environment."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = (HERE / "oiwer_score.py").read_text(encoding="utf-8").split("def load_json")[0]
exec(compile(src, "oiwer_functions", "exec"))
old_all = json.loads((HERE / "output" / "oiwer.json").read_text(encoding="utf-8"))
JOB = {"sample1", "sample2"}
rows = {}
for k, r in old_all.items():
    b = json.loads((HERE / "output/final_pipeline" / k / "b.json").read_text(encoding="utf-8"))
    segs = [{"start": s["start"], "text": s.get("text")} for s in b["segments"]]
    if k in JOB:
        sp = ROOT / "script_testing" / k / f"tamil_script_{k}.txt"
    else:
        sp = next((ROOT / "records3_test" / "data").glob(k + "*")) / "original_audio_script.txt"
    groups, _ = build_lattice(LABEL.sub("", sp.read_text(encoding="utf-8")))
    rows[k] = score(hyp_text(segs), groups)
eng = {"3b13b56f", "ebdeb90a", "fb83fc69"}
print(f"{'recording':9s} | OIWER old  frozen   diff | WER old frozen diff")
for k, f in rows.items():
    o = old_all[k]["old"]
    print(f"{k:9s} | {o['oiwer']:8.1f} {f['oiwer']:7.1f} {f['oiwer'] - o['oiwer']:+6.1f} | {o['wer']:7.1f} {f['wer']:6.1f} {f['wer'] - o['wer']:+5.1f}")
def pool(keys, get, m):
    e = sum(get(k)[m] / 100 * get(k)["ref_words"] for k in keys); n = sum(get(k)["ref_words"] for k in keys); return e / n * 100
G = {"3 English": [k for k in rows if k in eng], "6 Tamil records_3": [k for k in rows if k not in eng and k not in JOB], "samples 1+2": sorted(JOB), "all 11": list(rows)}
print()
for g, keys in G.items():
    print(f"{g:20s} OIWER old {pool(keys, lambda k: old_all[k]['old'], 'oiwer'):5.1f} -> frozen {pool(keys, rows.__getitem__, 'oiwer'):5.1f}   |  WER old {pool(keys, lambda k: old_all[k]['old'], 'wer'):5.1f} -> frozen {pool(keys, rows.__getitem__, 'wer'):5.1f}")
worse = [k for k in rows if rows[k]["oiwer"] > old_all[k]["old"]["oiwer"]]
print("\nrecordings where the frozen flow is WORSE than the old flow on OIWER:", worse or "none")
json.dump(rows, open(HERE / "output" / "frozen_vs_old.json", "w"), indent=1)
