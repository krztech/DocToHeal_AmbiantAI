"""
WER of the flow-v2 ASR output against the read-aloud scripts, with the SAME methods as the existing flow's numbers
(flow_timing_test/score_script_wer.py and score_script_wer_tamil_only.py), printed next to them.

  python flow_v2/score_v2_wer.py <sample1 output dir> <sample2 output dir>     (dirs written by run_flow_v2.py)

Views: strict / lexicon / fold (records4_test/tamil_std.py).  Scopes: "all" = every word; "tamil" = English and Hindi removed from both
sides (script side: tokens without Tamil letters; ASR side: tokens aligned to those, `alignment`, or recognised by code_mix, `lexicon`).
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import jiwer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "records4_test"))
import code_mix
import tamil_std as ts

TAMIL = re.compile(r"[஀-௿]")
LABEL = re.compile(r"^\s*(டாக்டர்|பேஷன்ட்)\s*:\s*", re.M)
GLOSSARY = str(ROOT / "glossary" / "tamil_symptoms.csv")


def clean(t):
    t = unicodedata.normalize("NFC", t or "").lower()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t).split())


VIEWS = {"strict": clean, "lexicon": lambda t: clean(ts.standardise(t)),
         "fold": lambda t: ts.fold_text(clean(ts.standardise(t)))}
tamil = lambda toks: [w for w in toks if TAMIL.search(w)]


def alignment_filter(ref_all, hyp_all):
    o = jiwer.process_words(" ".join(ref_all), " ".join(hyp_all))
    drop = set()
    for ch in o.alignments[0]:
        if ch.type in ("substitute", "equal"):
            for k in range(ch.ref_end_idx - ch.ref_start_idx):
                if not TAMIL.search(ref_all[ch.ref_start_idx + k]):
                    drop.add(ch.hyp_start_idx + k)
    return tamil(ref_all), [w for i, w in enumerate(hyp_all) if i not in drop]


def counts(ref, hyp):
    o = jiwer.process_words(ref, hyp)
    return {"e": o.substitutions + o.deletions + o.insertions, "n": len(ref.split()), "hits": o.hits,
            "sub": o.substitutions, "del": o.deletions, "ins": o.insertions, "hyp_words": len(hyp.split())}


def score_sample(name, out_dir):
    script = LABEL.sub("", (ROOT / "script_testing" / name / f"tamil_script_{name}.txt").read_text(encoding="utf-8"))
    segs = json.loads((Path(out_dir) / "segments.json").read_text(encoding="utf-8"))
    hyp_raw = " ".join(s["text"] for s in sorted(segs, key=lambda s: s["start"]) if s.get("text") and not s["text"].startswith("[ASR error"))
    lex = code_mix.lexicon(GLOSSARY)
    hyp_lex = code_mix.recover(hyp_raw, lex)[0]
    rows = {}
    for v, fn in VIEWS.items():
        ref_all, hyp_all = fn(script).split(), fn(hyp_raw).split()
        rows[f"all|{v}"] = counts(" ".join(ref_all), " ".join(hyp_all))
        r1, h1 = alignment_filter(ref_all, hyp_all)
        rows[f"tamil-alignment|{v}"] = counts(" ".join(r1), " ".join(h1))
        rows[f"tamil-lexicon|{v}"] = counts(" ".join(tamil(ref_all)), " ".join(tamil(fn(hyp_lex).split())))
    return rows


def pct(rows_list, key):
    e = sum(r[key]["e"] for r in rows_list)
    n = sum(r[key]["n"] for r in rows_list)
    return round(100 * e / n, 1)


if __name__ == "__main__":
    dirs = dict(zip(("sample1", "sample2"), sys.argv[1:3]))
    new = {n: score_sample(n, d) for n, d in dirs.items()}
    old_all = json.loads((HERE.parent / "flow_timing_test/results/wer_script_22oct.json").read_text(encoding="utf-8"))
    old_ta = json.loads((HERE.parent / "flow_timing_test/results/wer_script_tamil_only_22oct.json").read_text(encoding="utf-8"))
    print(f"{'scope|method|view':28s} {'old s1':>7} {'new s1':>7} {'old s2':>7} {'new s2':>7} {'old pooled':>11} {'new pooled':>11}")
    out = {"new": new}
    for key in new["sample1"]:
        scope, *rest = key.split("|")
        view = rest[-1]
        if scope == "all":
            o = {n: old_all["per_sample"][n][f"original_text|all|{view}"]["wer_pct"] for n in new}
            op = old_all["pooled_wer_pct"][f"original_text|all|{view}"]
        else:
            m = scope.split("-")[1]
            o = {n: old_ta["per_sample"][n][f"{m}|{view}"]["wer_pct"] for n in new}
            op = old_ta["pooled"][f"{m}|{view}"]["wer_pct"]
        nw = {n: round(100 * new[n][key]["e"] / new[n][key]["n"], 1) for n in new}
        print(f"{key:28s} {o['sample1']:7.1f} {nw['sample1']:7.1f} {o['sample2']:7.1f} {nw['sample2']:7.1f} {op:11.1f} {pct(list(new.values()), key):11.1f}")
    k = "tamil-alignment|strict"
    print("\nnew flow, tamil-alignment strict: ref words / ASR words / correct / sub / del / ins")
    for n in new:
        r = new[n][k]
        print(f"  {n}: {r['n']} / {r['hyp_words']} / {r['hits']} / {r['sub']} / {r['del']} / {r['ins']}")
    (HERE / "output").mkdir(exist_ok=True)
    (HERE / "output" / "wer_v2_vs_existing.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
