"""
Speaker attribution check for diarization (pyannote in the old flow, Nemotron 3 in the new one), with no timestamps needed:
each ASR segment is matched to the script line it contains most of, which tells who SHOULD have been speaking. Then:
  purity       share of matched speech time whose diarization speaker is the majority speaker of its script role
               (speaker labels may be named anything; each diarized speaker is credited with the script role it mostly carries)
  role correct share of matched speech time whose final label (Doctor/Patient) equals the script's role
  speakers     how many speakers were found (the scripts have 2)
A segment counts as matched only if >=40% of its words (>=3 words) are found in one script line. Approximate: it measures
who-said-what through the text, not boundaries.
"""
import json, re, sys, glob, unicodedata
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "records4_test"))
import code_mix, tamil_std
lex = code_mix.lexicon(str(ROOT / "glossary" / "tamil_symptoms.csv"))
LINE = re.compile(r"^\s*(Doctor|Patient|டாக்டர்|பேஷன்ட்)\s*:\s*(.*)$", re.I)
ROLE = {"doctor": "Doctor", "டாக்டர்": "Doctor", "patient": "Patient", "பேஷன்ட்": "Patient"}

def toks(t):
    t = code_mix.recover(unicodedata.normalize("NFC", t).lower(), lex)[0]
    t = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t)
    return [tamil_std.fold(w) if re.search(r"[\u0B80-\u0BFF]", w) else w for w in t.split()]

def script_lines(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").splitlines():
        m = LINE.match(l)
        if m and m.group(2).strip():
            out.append((ROLE[m.group(1).lower()], set(toks(m.group(2)))))
    return out

def attribute(segs, lines):
    """-> list of (spk, label, true_role, duration) for matched segments, and total speech seconds"""
    rows, total = [], 0.0
    for s in segs:
        txt, d = str(s.get("text") or ""), max(0.0, s["end"] - s["start"])
        if not txt.strip() or txt.startswith("[ASR"):
            continue
        total += d
        w = toks(txt)
        if len(w) < 3:
            continue
        best = max(lines, key=lambda L: sum(x in L[1] for x in w) / len(w))
        if sum(x in best[1] for x in w) / len(w) >= 0.4:
            rows.append((str(s["spk"]), s.get("role"), best[0], d))
    return rows, total

def metrics(rows, total):
    cnt = defaultdict(lambda: defaultdict(float))
    for spk, lab, role, d in rows:
        cnt[spk][role] += d
    matched = sum(d for *_, d in rows)
    pure = sum(max(v.values()) for v in cnt.values())
    right = sum(d for _, lab, role, d in rows if lab == role)
    return {"matched_pct": round(100 * matched / total, 1) if total else None,
            "purity_pct": round(100 * pure / matched, 1) if matched else None,
            "role_correct_pct": round(100 * right / matched, 1) if matched else None,
            "speakers": len(cnt)}

def load_old_records(k):
    return json.load(open(ROOT / "records2_test/out" / f"{k}.json", encoding="utf-8"))["segments"]["A"]

JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
items = []
for d in sorted((ROOT / "records3_test/data").iterdir()):
    k = d.name[:8]
    if (d / "original_audio_script.txt").exists():
        items.append((k, d / "original_audio_script.txt", load_old_records(k), HERE / "output/records3" / k / "segments.json"))
for n, job in JOB.items():
    snap = json.load(open(ROOT / "test_recordings" / job / "result_snapshot.json", encoding="utf-8"))["segments"]
    old = [{"start": s["start"], "end": s["end"], "spk": s["speaker"], "role": s["role"], "text": s.get("original_text")} for s in snap]
    items.append((n, ROOT / "script_testing" / n / f"tamil_script_{n}.txt", old, HERE / "output" / n / "segments.json"))

res = {}; agg = {"old": [0, 0, 0, 0], "new": [0, 0, 0, 0]}
print(f"{'recording':9s} | {'speakers old/new':>16s} | {'matched% old/new':>16s} | {'purity% old/new':>16s} | {'role correct% old/new':>22s}")
for k, sp, old, newp in items:
    lines = script_lines(sp)
    new = json.load(open(newp, encoding="utf-8"))
    r = {}
    for tag, segs in (("old", old), ("new", new)):
        rows, total = attribute(segs, lines)
        r[tag] = metrics(rows, total)
        m = sum(d for *_, d in rows)
        agg[tag][0] += total; agg[tag][1] += m
        agg[tag][2] += r[tag]["purity_pct"] * m / 100 if m else 0
        agg[tag][3] += r[tag]["role_correct_pct"] * m / 100 if m else 0
    res[k] = r
    o, n = r["old"], r["new"]
    print(f"{k:9s} | {o['speakers']:>7d} /{n['speakers']:>7d} | {o['matched_pct']:>7} /{n['matched_pct']:>7} | {o['purity_pct']:>7} /{n['purity_pct']:>7} | {o['role_correct_pct']:>10} /{n['role_correct_pct']:>9}")
for tag in ("old", "new"):
    t, m, p, rc = agg[tag]
    print(f"POOLED {tag}: matched {100*m/t:.1f}%  purity {100*p/m:.1f}%  role correct {100*rc/m:.1f}%")
(HERE / "output" / "diar_attribution.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
