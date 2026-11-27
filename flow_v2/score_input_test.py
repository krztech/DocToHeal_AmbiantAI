"""
Score the notes of notes_input_test.py against the ORIGINAL note (script_testing/sampleN/notes_script_sampleN.txt).

  python flow_v2/score_input_test.py            (main environment)

Per note:  ROUGE-1 / ROUGE-2 / ROUGE-L F1 (own implementation: lower-case, letters and digits, no stemming), chrF (sacrebleu),
number recall (numbers of 2+ digits or decimals in the original note found in the generated note), drug recall and medical-term recall
(code_mix.DRUGS / TERMS found in the original note), and 'invented' = numbers in the generated note that appear nowhere in the script.
Exp1 notes have no original note except samples 1 and 2; for all 11 recordings the facts are taken from the read-aloud script instead.
"""
import json
import re
import statistics as st
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import code_mix
from sacrebleu.metrics import CHRF

LEX = code_mix.lexicon(str(ROOT / "glossary" / "tamil_symptoms.csv"))
OUT = HERE / "output" / "notes_input_test"
JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
NUM = re.compile(r"\d+(?:\.\d+)?")
chrf = CHRF()


def toks(t):
    return re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", t).lower())


def ngrams(w, n):
    from collections import Counter
    return Counter(tuple(w[i:i + n]) for i in range(len(w) - n + 1))


def rouge_n(ref, hyp, n):
    r, h = ngrams(toks(ref), n), ngrams(toks(hyp), n)
    ov = sum((r & h).values())
    p, rc = ov / max(1, sum(h.values())), ov / max(1, sum(r.values()))
    return 2 * p * rc / (p + rc) if p + rc else 0.0


def rouge_l(ref, hyp):
    a, b = toks(ref), toks(hyp)
    if not a or not b:
        return 0.0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if x == y else max(prev[j], cur[-1]))
        prev = cur
    l = prev[-1]
    p, rc = l / len(b), l / len(a)
    return 2 * p * rc / (p + rc) if p + rc else 0.0


def prep(text):
    t = code_mix.recover(unicodedata.normalize("NFC", text).lower(), LEX)[0]
    return code_mix.numerize(t, guard=False)


def has(word, text):
    return re.search(r"(?<![a-z])" + re.escape(word.lower()) + r"(?![a-z])", text) is not None


def numbers(text):
    text = re.sub(r"\d{1,2}:\d{2}", " ", text)
    return {n for n in NUM.findall(text) if len(n.replace(".", "")) >= 2 or "." in n}


def facts(text):
    s = prep(text)
    drugs = {d.lower() for d in code_mix.DRUGS if has(d, s)}
    return {"drugs": drugs, "terms": {t.lower() for t in code_mix.TERMS if has(t, s)} - drugs, "numbers": numbers(s), "text": s}


def fact_scores(note, f, script_nums):
    n = note.lower()
    rec = lambda items, fn: (sum(1 for x in items if fn(x)) / len(items)) if items else None
    nn = numbers(n)
    return {"num_recall": rec(f["numbers"], lambda x: x in nn), "drug_recall": rec(f["drugs"], lambda x: has(x, n)),
            "term_recall": rec(f["terms"], lambda x: has(x, n)), "invented": sum(1 for x in nn if x not in script_nums)}


def ref_scores(ref, hyp):
    return {"rouge1": rouge_n(ref, hyp, 1), "rouge2": rouge_n(ref, hyp, 2), "rougeL": rouge_l(ref, hyp), "chrf": chrf.sentence_score(hyp, [ref]).score / 100}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return st.mean(xs) if xs else float("nan")


def read(p):
    return Path(p).read_text(encoding="utf-8")


def script_numbers(text):
    return set(NUM.findall(re.sub(r"\d{1,2}:\d{2}", " ", prep(text))))


# ------------------------------------------------------------------ exp2: clean text, 7 samples, original note
res2 = {}
for k in range(1, 8):
    d = ROOT / "script_testing" / f"sample{k}"
    ref = read(d / f"notes_script_sample{k}.txt")
    script = read(d / f"tamil_script_sample{k}.txt")
    f = facts(ref)
    sn = script_numbers(script) | script_numbers(read(d / f"english_script_sample{k}.txt"))
    res2[k] = {}
    for tag in "TME":
        note = read(OUT / "exp2" / f"sample{k}" / f"{tag}.md")
        res2[k][tag] = {**ref_scores(ref, note), **fact_scores(note, f, sn), "words": len(note.split())}
print("EXPERIMENT 2: clean text, 7 samples, scored against the original note (mean over samples)")
print(f"{'input':28s} {'ROUGE-1':>8} {'ROUGE-2':>8} {'ROUGE-L':>8} {'chrF':>6} {'num rec':>8} {'drug rec':>9} {'term rec':>9} {'invented':>9} {'words':>6}")
names = {"T": "Tamil script direct", "M": "MADLAD English", "E": "hand-written English (control)"}
for tag in "TME":
    g = lambda m: mean([res2[k][tag][m] for k in res2])
    print(f"{names[tag]:28s} {g('rouge1'):8.3f} {g('rouge2'):8.3f} {g('rougeL'):8.3f} {g('chrf'):6.3f} {g('num_recall'):8.2f} {g('drug_recall'):9.2f} {g('term_recall'):9.2f} "
          f"{sum(res2[k][tag]['invented'] for k in res2):9d} {g('words'):6.0f}")
wins = {m: sum(1 for k in res2 if res2[k]['T'][m] > res2[k]['M'][m]) for m in ("rouge1", "rouge2", "rougeL", "chrf", "num_recall", "term_recall")}
print("samples (of 7) where Tamil-direct beats MADLAD English on:", wins)

# ------------------------------------------------------------------ exp1: real ASR text of the 11 recordings
res1 = {}
fp = OUT.parent / "final_pipeline"
recs = sorted(p.name for p in fp.iterdir() if p.is_dir() and (p / "b.json").exists() and (OUT / "exp1" / p.name / "E.md").exists())
for k in recs:
    sp = ROOT / "script_testing" / k / f"tamil_script_{k}.txt"
    if k.startswith("sample"):
        script = read(sp)
    else:
        script = read(next((ROOT / "records3_test" / "data").glob(f"{k}*")) / "original_audio_script.txt")
    f = facts(script)
    sn = script_numbers(script)
    if k in JOB:
        prev = json.loads(read(ROOT / "test_recordings" / JOB[k] / "notes.json")).get("draft_note") or ""
    else:
        n = json.loads(read(ROOT / "records2_test" / "out" / f"{k}.json"))["note_A"]
        prev = n["text"] if isinstance(n, dict) else str(n)
    notes = {"previous": prev, "T": read(fp / k / "note.md"), "E": read(OUT / "exp1" / k / "E.md")}
    res1[k] = {tag: fact_scores(txt, f, sn) for tag, txt in notes.items()}
    if k in JOB:
        ref = read(ROOT / "script_testing" / k / f"notes_script_{k}.txt")
        for tag, txt in notes.items():
            res1[k][tag].update(ref_scores(ref, txt))
print("\nEXPERIMENT 1: real ASR text, 11 recordings; facts from the script (macro mean), then samples 1+2 against the original note")
lab = {"previous": "previous flow (Qwen2.5:7b, translated)", "T": "current: Tamil text direct", "E": "qwen3 strict on MADLAD English"}
print(f"{'note':40s} {'num rec':>8} {'drug rec':>9} {'term rec':>9} {'invented':>9} | {'ROUGE-1':>8} {'ROUGE-2':>8} {'ROUGE-L':>8} {'chrF':>6}  (samples 1+2)")
for tag in ("previous", "T", "E"):
    g = lambda m, keys=res1: mean([res1[k][tag].get(m) for k in keys])
    s2 = [k for k in res1 if k in JOB]
    print(f"{lab[tag]:40s} {g('num_recall'):8.2f} {g('drug_recall'):9.2f} {g('term_recall'):9.2f} {sum(res1[k][tag]['invented'] for k in res1):9d} | "
          f"{mean([res1[k][tag]['rouge1'] for k in s2]):8.3f} {mean([res1[k][tag]['rouge2'] for k in s2]):8.3f} {mean([res1[k][tag]['rougeL'] for k in s2]):8.3f} {mean([res1[k][tag]['chrf'] for k in s2]):6.3f}")
json.dump({"exp2": res2, "exp1": res1}, open(OUT / "scores.json", "w"), indent=1, default=float)
