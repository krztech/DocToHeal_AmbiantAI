"""
Which old-flow turns should be re-transcribed by Flex? Rule R(t): replace a turn's text by Flex's text when the old language label is English
OR at least t of its words are English written in Tamil letters (code_mix.recover finds them). Scored with the same OIWER lattice as oiwer_score.py.
Needs output/flexall/ (run_flex_all_old_segments.py). Run with the OIWER environment.
"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = (HERE / "oiwer_score.py").read_text(encoding="utf-8").split("def load_json")[0]
exec(compile(src, "oiwer_functions", "exec"))                        # build_lattice, score, hyp_text, LABEL, norm, code_mix ...

def ratio(text):
    toks = text.split()
    if not toks:
        return 0.0
    repl = code_mix.recover(text, LEX)[1]
    return min(1.0, sum(len(r["heard"].split()) for r in repl) / len(toks))

recs = [(d.name[:8], d / "original_audio_script.txt") for d in sorted((ROOT / "records3_test" / "data").iterdir()) if (d / "original_audio_script.txt").exists()]
recs += [(n, ROOT / "script_testing" / n / f"tamil_script_{n}.txt") for n in ("sample1", "sample2")]
RULES = {"old (no change)": None, "Flex on turns labelled English": ("en", 9), "label=en OR >=30% English-in-Tamil-letters": ("en", .3),
         "label=en OR >=50%": ("en", .5), "label=en OR >=70%": ("en", .7), "Flex on EVERY old turn": ("all", 0),
         "label=en OR Flex text >=50% Latin words": ("latin", .5), "label=en OR Flex text >=70% Latin words": ("latin", .7)}
tab = {k: {} for k, _ in recs}
changed = {r: 0 for r in RULES}
for k, sp in recs:
    groups, _ = build_lattice(LABEL.sub("", sp.read_text(encoding="utf-8")))
    segs = json.loads((HERE / "output/flexall" / k / "segments.json").read_text(encoding="utf-8"))
    for name, rule in RULES.items():
        out = []
        for s in segs:
            use = False
            if rule:
                if rule[0] == "latin":
                    w = str(s["flex_text"]).split()
                    use = s["lang"] == "en" or (bool(w) and sum(bool(re.search("[A-Za-z]", x)) for x in w) / len(w) >= rule[1])
                else:
                    use = rule[0] == "all" or s["lang"] == "en" or ratio(s["text"]) >= rule[1]
            if use and not str(s["flex_text"]).startswith("[ASR"):
                out.append({"start": s["start"], "text": s["flex_text"]}); changed[name] += 1
            else:
                out.append({"start": s["start"], "text": s["text"]})
        tab[k][name] = score(hyp_text(out), groups)
eng = {"3b13b56f", "ebdeb90a", "fb83fc69"}
G = {"3 English": [k for k, _ in recs if k in eng], "6 Tamil records_3": [k for k, _ in recs if k not in eng and not k.startswith("sample")],
     "samples": ["sample1", "sample2"], "all 11": [k for k, _ in recs]}
def pool(keys, rule):
    e = sum(tab[k][rule]["oiwer"] / 100 * tab[k][rule]["ref_words"] for k in keys); n = sum(tab[k][rule]["ref_words"] for k in keys); return e / n * 100
print(f"{'rule':46s} " + " ".join(f"{g:>17s}" for g in G) + "  turns replaced")
for name in RULES:
    print(f"{name:46s} " + " ".join(f"{pool(v, name):17.1f}" for v in G.values()) + f"  {changed[name]:5d}")
print("\nper recording OIWER: old | label=en OR >=30% | Flex on every turn")
for k, _ in recs:
    print(f"{k:9s} {tab[k]['old (no change)']['oiwer']:6.1f} | {tab[k]['label=en OR >=30% English-in-Tamil-letters']['oiwer']:6.1f} | {tab[k]['Flex on EVERY old turn']['oiwer']:6.1f}")
json.dump(tab, open(HERE / "output" / "routing_eval.json", "w"), indent=1)
