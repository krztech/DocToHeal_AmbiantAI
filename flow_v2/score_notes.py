"""
How much of the consultation does each note capture? Facts are taken from the READ-ALOUD SCRIPT (the ground truth of what was said):
  drugs    drug names that code_mix.py knows, found in the script          (recall: is the drug in the note?)
  terms    medical terms code_mix.py knows (symptoms, tests, conditions)    (recall)
  numbers  numbers of 2+ digits or decimals/vitals in the script (doses, BP, temperature, age, duration) (recall)
  invented numbers in the note that are in NO part of the script           (count: dose/vital/age errors or made-up values)
Script words in Tamil letters are first turned back into Latin English with code_mix.recover(). Time stamps like 00:12 are ignored in notes.
Notes compared: "previous" = the old flow's own note (live-job note for samples 1 and 2, note_A for records_3), N1 = pasted meeting prompt,
N2 = clinical prompt, both written by qwen3:14b from the new flow's ASR text.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import code_mix

LEX = code_mix.lexicon(str(ROOT / "glossary" / "tamil_symptoms.csv"))
LABEL = re.compile(r"^\s*(Doctor|Patient|Companion|டாக்டர்|பேஷன்ட்)\s*:\s*", re.M | re.I)
NUM = re.compile(r"\d+(?:\.\d+)?")
JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}


def prep(text):
    t = code_mix.recover(unicodedata.normalize("NFC", text).lower(), LEX)[0]
    return code_mix.numerize(t, guard=False)


def has(word, text):
    return re.search(r"(?<![a-z])" + re.escape(word.lower()) + r"(?![a-z])", text) is not None


def numbers(text):
    text = re.sub(r"\d{1,2}:\d{2}", " ", text)
    return {n for n in NUM.findall(text) if len(n.replace(".", "")) >= 2 or "." in n}


def facts(script):
    s = prep(LABEL.sub("", script))
    drugs = {d.lower() for d in code_mix.DRUGS if has(d, s)}
    terms = {t.lower() for t in code_mix.TERMS if has(t, s)} - drugs
    return {"drugs": drugs, "terms": terms, "numbers": numbers(s), "text": s}


def score(note, f):
    n = note.lower()
    out = {}
    for k in ("drugs", "terms"):
        out[k] = (sum(1 for x in f[k] if has(x, n)), len(f[k]))
    nn = numbers(n)
    out["numbers"] = (sum(1 for x in f["numbers"] if x in nn), len(f["numbers"]))
    allscript = set(NUM.findall(re.sub(r"\d{1,2}:\d{2}", " ", f["text"])))
    out["invented"] = sum(1 for x in nn if x not in allscript)
    out["words"] = len(note.split())
    out["unclear"] = n.count("[unclear]")
    return out


def previous_note(k):
    if k in JOB:
        return json.loads((ROOT / "test_recordings" / JOB[k] / "notes.json").read_text(encoding="utf-8")).get("draft_note") or ""
    n = json.loads((ROOT / "records2_test" / "out" / f"{k}.json").read_text(encoding="utf-8"))["note_A"]
    return n["text"] if isinstance(n, dict) else str(n)


recs = []
for d in sorted((ROOT / "records3_test" / "data").iterdir()):
    if (d / "original_audio_script.txt").exists():
        recs.append((d.name[:8], d / "original_audio_script.txt"))
recs += [(n, ROOT / "script_testing" / n / f"tamil_script_{n}.txt") for n in JOB]
SYS = ("previous", "N1 meeting prompt", "N2 clinical prompt", "N3 strict prompt")
res, tot = {}, {s: {"drugs": [0, 0], "terms": [0, 0], "numbers": [0, 0], "invented": 0, "words": 0, "unclear": 0} for s in SYS}
print(f"{'recording':9s} {'facts d/t/n':>11s} | " + " | ".join(f"{s:^22s}" for s in SYS))
print(f"{'':9s} {'':>11s} | " + " | ".join(f"{'drug term num inv':^22s}" for _ in SYS))
for k, sp in recs:
    f = facts(sp.read_text(encoding="utf-8"))
    notes = {"previous": previous_note(k),
             "N1 meeting prompt": (HERE / "output/notes" / k / "n1_meeting_prompt.md").read_text(encoding="utf-8"),
             "N2 clinical prompt": (HERE / "output/notes" / k / "n2_clinical_prompt.md").read_text(encoding="utf-8"),
             "N3 strict prompt": (HERE / "output/notes" / k / "n3_strict_prompt.md").read_text(encoding="utf-8")}
    res[k] = {s: score(notes[s], f) for s in SYS}
    cells = []
    for s in SYS:
        r = res[k][s]
        cells.append(f"{r['drugs'][0]:>2d}/{r['drugs'][1]:<2d} {r['terms'][0]:>2d}/{r['terms'][1]:<2d} {r['numbers'][0]:>2d}/{r['numbers'][1]:<2d} {r['invented']:>2d}")
        for key in ("drugs", "terms", "numbers"):
            tot[s][key][0] += r[key][0]; tot[s][key][1] += r[key][1]
        tot[s]["invented"] += r["invented"]; tot[s]["words"] += r["words"]; tot[s]["unclear"] += r["unclear"]
    print(f"{k:9s} {len(f['drugs'])}/{len(f['terms'])}/{len(f['numbers']):>3d}      | " + " | ".join(f"{c:^22s}" for c in cells))
print("\nPOOLED (facts found / facts in script, % ; invented numbers total)")
for s in SYS:
    t = tot[s]
    pct = lambda a: f"{100 * a[0] / a[1]:.0f}% ({a[0]}/{a[1]})" if a[1] else "n/a"
    print(f"{s:20s} drugs {pct(t['drugs']):>12s}  terms {pct(t['terms']):>12s}  numbers {pct(t['numbers']):>12s}  invented {t['invented']:>3d}  words {t['words']:>5d}  [unclear] {t['unclear']}")
(HERE / "output" / "notes" / "score.json").write_text(json.dumps({"per_recording": res, "pooled": tot}, indent=1), encoding="utf-8")
