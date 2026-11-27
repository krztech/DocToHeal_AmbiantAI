"""
OIWER (Orthographically-Informed WER, AI4Bharat) for the old flow, the new flow and the new flow + DeepFilterNet.

  flow_v2\\.venv_oiwer\\Scripts\\python.exe flow_v2\\oiwer_score.py

Scoring uses the official `vimarsha` package (compute_oiwer). OIWER needs, for every reference word, the list of spellings that
count as correct (a "lattice"). The published lattices are built with an LLM plus human reviewers; none exists for our scripts,
so the lattice here is built by RULES from the REFERENCE SCRIPT ONLY (no ASR output is ever used, so no system can credit itself):

  loanword      an English word the project lexicon (code_mix.py) knows, in Tamil letters OR Latin letters, accepts all its known
                spellings in both scripts: ["செஸ்ட் பெயின்", "chest pain"]
  colloquial    a spoken Tamil form and its standard form from the closed list in records4_test/tamil_std.py (both directions)
  ஃ             a word written with ஃ also accepts the form without it (ஃபீவர் / பீவர்)

Everything else must match exactly. Not covered: spoken-number words vs digits (e.g. நூத்தி ஒண்ணு vs 101), and ordinary Tamil spelling
variants outside the three rules, so these scores are a CAUTIOUS (high) OIWER: an unreviewed lattice cannot include variants a
human reviewer would accept. The same normalisation (lower-case, punctuation removed, Indic normaliser) is used for plain WER,
printed alongside, so the gain from the lattice is visible.
Scores are per recording (all of its text joined in time order), not per utterance.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "records4_test"))
import code_mix
import tamil_std
from vimarsha import compute_oiwer
from vimarsha.normalization import normalize_text

LANG = "tamil"
LABEL = re.compile(r"^\s*(Doctor|Patient|Companion|Nurse|Third party[^:\n]{0,4}|டாக்டர்|பேஷன்ட்)\s*:\s*", re.M | re.I)
LEX = code_mix.lexicon(str(ROOT / "glossary" / "tamil_symptoms.csv"))


def norm(text):
    return normalize_text(unicodedata.normalize("NFC", text).lower(), LANG)


# English phrase -> every known spelling of it (Tamil letters), and Tamil-letter key -> English phrase
EN2FORMS = {}
for table in (code_mix.NUMBERS, code_mix.ACRONYMS, code_mix.ALIASES):
    for phrase, forms in table.items():
        EN2FORMS.setdefault(phrase.lower(), set()).update(norm(f) for f in forms)
STD2COLL = {}
for coll, std in tamil_std.COLLOQUIAL.items():
    STD2COLL.setdefault(norm(std), set()).add(norm(coll))


def build_lattice(script):
    toks = norm(script).split()
    groups, i, stats = [], 0, {"loanword": 0, "colloquial": 0, "plain": 0}
    while i < len(toks):
        hit = None
        for n in (4, 3, 2, 1):
            span = toks[i:i + n]
            if len(span) < n:
                continue
            text = " ".join(span)
            en = LEX.alias.get(code_mix._norm_key(text))             # Tamil-letter spelling of a known English word
            if en is None and text in EN2FORMS:                      # the English word itself, in Latin letters
                en = text
            if en is not None:
                hit = (n, text, en.lower())
                break
        if hit:
            n, text, en = hit
            variants = {text, norm(en)} | EN2FORMS.get(en, set())
            groups.append([text] + sorted(v for v in variants if v and v != text))      # the script's own spelling stays first
            stats["loanword"] += 1
            i += n
            continue
        w = toks[i]
        variants = {w}
        if w in tamil_std.COLLOQUIAL:
            variants.add(norm(tamil_std.COLLOQUIAL[w]))
        variants |= STD2COLL.get(w, set())
        if "ஃ" in w:
            variants.add(w.replace("ஃ", ""))
        stats["colloquial" if len(variants) > 1 else "plain"] += 1
        groups.append([w] + sorted(variants - {w}))
        i += 1
    return groups, stats


def hyp_text(segs):
    segs = sorted(segs, key=lambda s: s["start"])
    return " ".join(str(s.get("text") or "") for s in segs if str(s.get("text") or "").strip() and not str(s["text"]).startswith("[ASR error"))


def score(hyp, groups):
    o = compute_oiwer(unicodedata.normalize("NFC", hyp).lower(), groups, LANG)
    flat = [[g[0]] for g in groups]                                   # the script's own spelling only = ordinary WER
    w = compute_oiwer(unicodedata.normalize("NFC", hyp).lower(), flat, LANG)
    return {"oiwer": round(o.score, 1), "wer": round(w.score, 1), "ref_words": o.reference_words,
            "ins": o.insertions, "del": o.deletions, "sub": o.substitutions}


def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
items = []                                                             # (name, kind, script path, old segs, new dir, dfn dir)
for d in sorted((ROOT / "records3_test" / "data").iterdir()):
    k = d.name[:8]
    if (d / "original_audio_script.txt").exists():
        old = load_json(ROOT / "records2_test" / "out" / f"{k}.json")["segments"]["A"]
        items.append((k, "records_3", d / "original_audio_script.txt", old, HERE / "output" / "records3" / k, HERE / "output" / "dn_records3" / k))
for n, job in JOB.items():
    old = load_json(ROOT / "test_recordings" / job / "result_snapshot.json")["segments"]
    old = [{"start": s["start"], "text": s.get("original_text")} for s in old]
    items.append((n, "sample", ROOT / "script_testing" / n / f"tamil_script_{n}.txt", old, HERE / "output" / n, HERE / "output" / f"dn_{n}"))

rows = {}
for name, kind, script_p, old, new_d, dn_d in items:
    script = LABEL.sub("", script_p.read_text(encoding="utf-8"))
    groups, stats = build_lattice(script)
    r = {"kind": kind, "lattice_words": len(groups), "lattice_stats": stats,
         "variant_groups": sum(1 for g in groups if len(g) > 1)}
    wta = HERE / "output" / "whisper_ta" / new_d.name / "segments.json"
    hyb = HERE / "output" / "hybrid3" / new_d.name / "segments.json"
    for tag, segs in (("old", old), ("new", load_json(new_d / "segments.json")), ("dfn", load_json(dn_d / "segments.json")),
                      ("wta", load_json(wta) if wta.exists() else None), ("hyb3", load_json(hyb) if hyb.exists() else None)):
        if segs is not None:
            r[tag] = score(hyp_text(segs), groups)
    rows[name] = r

(HERE / "output" / "oiwer.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
g = lambda r, t, m: f"{r[t][m]:7.1f}" if t in r else "    n/a"
print(f"{'recording':9s} {'set':9s} {'words':>5s} | OIWER: {'old':>7s} {'new':>7s} {'whisper-ta':>10s} | WER: {'old':>7s} {'new':>7s} {'whisper-ta':>10s}")
for k, r in rows.items():
    print(f"{k:9s} {r['kind']:9s} {r['lattice_words']:5d} | {'':6s} {g(r,'old','oiwer')} {g(r,'new','oiwer')} {g(r,'wta','oiwer'):>10s} | {'':5s} {g(r,'old','wer')} {g(r,'new','wer')} {g(r,'wta','wer'):>10s}")


def pooled(keys, tag, m):
    keys = [k for k in keys if tag in rows[k]]
    if not keys:
        return None
    e = sum(rows[k][tag][m] / 100 * rows[k][tag]["ref_words"] for k in keys)
    n = sum(rows[k][tag]["ref_words"] for k in keys)
    return round(100 * e / n, 1)


print()
for label, keys in (("records_3 (9)", [k for k, r in rows.items() if r["kind"] == "records_3"]),
                    ("samples 1+2", [k for k, r in rows.items() if r["kind"] == "sample"]), ("all 11", list(rows))):
    print(f"{label:14s} OIWER old/new/whisper-ta {pooled(keys,'old','oiwer')}/{pooled(keys,'new','oiwer')}/{pooled(keys,'wta','oiwer')}   "
          f"WER old/new/whisper-ta {pooled(keys,'old','wer')}/{pooled(keys,'new','wer')}/{pooled(keys,'wta','wer')}")
