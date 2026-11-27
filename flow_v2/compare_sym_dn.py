"""Symmetric Tamil-only WER: English loanwords are restored to Latin letters by code_mix.recover() on BOTH the script and the ASR text,
then every non-Tamil token is dropped from both sides. Same treatment for old flow (stored snapshot text) and new flow (flow_v2 output)."""
import json, sys
from pathlib import Path
import jiwer
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_v2_wer as S
ROOT = S.ROOT
JOBS = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
lex = S.code_mix.lexicon(S.GLOSSARY)

def hyp_old(job):
    segs = json.loads((ROOT / "test_recordings" / job / "result_snapshot.json").read_text(encoding="utf-8"))["segments"]
    return " ".join(s["original_text"] for s in segs if (s.get("original_text") or "").strip())

def hyp_new(d):
    segs = json.loads((Path(d) / "segments.json").read_text(encoding="utf-8"))
    return " ".join(s["text"] for s in sorted(segs, key=lambda s: s["start"]) if s.get("text") and not s["text"].startswith("[ASR error"))

res = {}
for flow in ("old", "new"):
    for v, fn in S.VIEWS.items():
        e = n = h = 0
        per = {}
        for name, job in JOBS.items():
            script = S.LABEL.sub("", (ROOT / "script_testing" / name / f"tamil_script_{name}.txt").read_text(encoding="utf-8"))
            hyp = hyp_old(job) if flow == "old" else hyp_new(f"output/dn_{name}")
            ref_t = " ".join(S.tamil(fn(S.code_mix.recover(script, lex)[0]).split()))
            hyp_t = " ".join(S.tamil(fn(S.code_mix.recover(hyp, lex)[0]).split()))
            c = S.counts(ref_t, hyp_t)
            per[name] = round(100 * c["e"] / c["n"], 1); e += c["e"]; n += c["n"]; h += c["hits"]
        res[f"{flow}|{v}"] = {"s1": per["sample1"], "s2": per["sample2"], "pooled": round(100 * e / n, 1), "match_pct": round(100 * h / n, 1)}
print(f"{'symmetric tamil-only':22s} {'s1':>6} {'s2':>6} {'pooled':>7} {'matched%':>9}")
for k, r in res.items():
    print(f"{k:22s} {r['s1']:6.1f} {r['s2']:6.1f} {r['pooled']:7.1f} {r['match_pct']:9.1f}")
Path("output/wer_symmetric_dn.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
