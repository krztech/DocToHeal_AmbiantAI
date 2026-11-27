"""
Old ASR (records2_test/out, variant A = IndicConformer + Whisper large-v3 for English) against new ASR (flow_v2/output/records3),
both scored against original_audio_script.txt (what the speakers were given to read). Run with the MAIN environment (needs jiwer).

  ../.venv/Scripts/python.exe flow_v2/score_records3.py [new output folder]
"""
import json
import re
import sys
from pathlib import Path

import jiwer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import score_v2_wer as S

NEW = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "output" / "records3"
DATA = ROOT / "records3_test" / "data"
OLD = ROOT / "records2_test" / "out"
LABEL = re.compile(r"^\s*(Doctor|Patient|Companion|Nurse|Third party[^:\n]{0,4}|டாக்டர்|பேஷன்ட்)\s*:\s*", re.M | re.I)
lex = S.code_mix.lexicon(S.GLOSSARY)
LATIN = re.compile(r"[A-Za-z]")


def texts(segs):
    segs = sorted(segs, key=lambda s: s["start"])
    return " ".join(str(s.get("text") or "") for s in segs if str(s.get("text") or "").strip() and not str(s["text"]).startswith("[ASR error"))


def loops(text, n=4, reps=3):
    """Longest run of one n-word phrase repeated back to back (a decoder stuck in a loop)."""
    w = text.split()
    worst = 0
    for i in range(len(w) - n):
        g, r, j = w[i:i + n], 1, i + n
        while j + n <= len(w) and w[j:j + n] == g:
            r += 1
            j += n
        worst = max(worst, r)
    return worst


def view_counts(ref, hyp, fn, tamil_only):
    if tamil_only:
        ref = S.code_mix.recover(ref, lex)[0]
        hyp = S.code_mix.recover(hyp, lex)[0]
    r, h = fn(ref).split(), fn(hyp).split()
    if tamil_only:
        r, h = S.tamil(r), S.tamil(h)
    return S.counts(" ".join(r), " ".join(h))


rows, tam = {}, {}
for d in sorted(DATA.iterdir()):
    if not (d / "original_audio_script.txt").exists():
        continue
    k = d.name[:8]
    script = LABEL.sub("", (d / "original_audio_script.txt").read_text(encoding="utf-8"))
    old = json.loads((OLD / f"{k}.json").read_text(encoding="utf-8"))
    old_t = texts(old["segments"]["A"])
    new_segs = json.loads((NEW / k / "segments.json").read_text(encoding="utf-8"))
    new_t = texts(new_segs)
    tamil_dominant = sum(len(re.findall(r"[஀-௿]", script)) > len(re.findall(r"[A-Za-z]", script)) * 0.5 for _ in [0])
    row = {"tamil_dominant": bool(tamil_dominant), "ref_words": len(script.split()),
           "old_words": len(old_t.split()), "new_words": len(new_t.split()),
           "new_loop_max": loops(new_t), "old_loop_max": loops(old_t),
           "new_empty_or_failed": sum(1 for s in new_segs if not (s.get("text") or "").strip() or str(s.get("text")).startswith("[ASR")),
           "new_segments": len(new_segs), "old_segments": len(old["segments"]["A"])}
    for name, t in (("old", old_t), ("new", new_t)):
        for v, fn in S.VIEWS.items():
            c = view_counts(script, t, fn, False)
            row[f"{name}|all|{v}"] = c
            if tamil_dominant:
                row[f"{name}|tamil-sym|{v}"] = view_counts(script, t, fn, True)
    rows[k] = row


def pooled(keys, flow, scope, v):
    e = n = h = 0
    for k in keys:
        c = rows[k][f"{flow}|{scope}|{v}"]
        e += c["e"]; n += c["n"]; h += c["hits"]
    return round(100 * e / n, 1), round(100 * h / n, 1)


tam_keys = [k for k, r in rows.items() if r["tamil_dominant"]]
eng_keys = [k for k, r in rows.items() if not r["tamil_dominant"]]
print(f"Tamil-dominant: {tam_keys}\nEnglish-dominant: {eng_keys}\n")
print("per recording WER % (strict):  all-words old -> new   |  Tamil-only symmetric old -> new")
for k, r in rows.items():
    a = f"{100 * r['old|all|strict']['e'] / r['old|all|strict']['n']:5.1f} -> {100 * r['new|all|strict']['e'] / r['new|all|strict']['n']:5.1f}"
    b = (f"{100 * r['old|tamil-sym|strict']['e'] / r['old|tamil-sym|strict']['n']:5.1f} -> {100 * r['new|tamil-sym|strict']['e'] / r['new|tamil-sym|strict']['n']:5.1f}"
         if r["tamil_dominant"] else "  (English recording)")
    print(f"{k}  {'TA' if r['tamil_dominant'] else 'EN'}  {a}   |  {b}")
print("\npooled WER % (matched words %):")
print(f"{'group|scope|view':34s} {'old':>14} {'new':>14}")
for grp, keys, scope in (("Tamil-dominant", tam_keys, "tamil-sym"), ("Tamil-dominant", tam_keys, "all"), ("English-dominant", eng_keys, "all"),
                         ("All nine", list(rows), "all")):
    for v in S.VIEWS:
        o, n = pooled(keys, "old", scope, v), pooled(keys, "new", scope, v)
        print(f"{grp + '|' + scope + '|' + v:34s} {o[0]:7.1f} ({o[1]:4.1f}) {n[0]:7.1f} ({n[1]:4.1f})")
print("\ncleanliness: words ref/old/new, longest repeat loop old/new, new empty-or-failed segments")
for k, r in rows.items():
    print(f"{k}  {r['ref_words']:5d} {r['old_words']:5d} {r['new_words']:5d}   loop {r['old_loop_max']}/{r['new_loop_max']}   empty/failed {r['new_empty_or_failed']} of {r['new_segments']}")
(HERE / "output" / f"{NEW.name}_wer.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
