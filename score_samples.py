"""
Score the flow outputs written by run_samples.py against the scripts the audio was made from.

  ..\\.venv\\Scripts\\python.exe score_samples.py [--surrounding nc_mic] [--flows old new]

Per sample and flow (results/<flow>/<surrounding>/sample_<n>/ -> scores.json), then one report with both flows side by side:
  Diarization  (a) the attribution check noted in the deck (flow_v2/diar_attribution.py): purity, role-correct, speakers found
               (b) DER / JER with pyannote.metrics against the exact turn times of the synthetic audio (no collar, and 0.25 s collar)
  WER / CER    Tamil transcript vs the script, speaker labels ignored; same views as flow_v2/score_v2_wer.py (strict, fold, Tamil-only)
  English      (old flow only; the new flow writes no translation) BLEU, chrF, TER, ROUGE-1/2/L against english_script_<n>.txt, labels ignored
  Notes        note vs soap_<n>.txt: ROUGE-1/2/L, chrF, embedding cosine (bge-small), and fact recall (drugs, terms, numbers) + invented numbers
Targets quoted in the report are the Commit values of flow_v2/TARGETS_ACHIEVABLE.md.
The scripts are read aloud by TTS in a quiet / noise-cancelled room: expect better numbers than real clinics.
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "flow_v2"))
sys.path.insert(0, str(HERE / "records4_test"))
import jiwer                                  # noqa: E402
import sacrebleu                              # noqa: E402
import score_v2_wer as W                      # noqa: E402  (same WER views as the existing numbers)


def load_functions(path):
    """Import the definitions of an older analysis script without running its report (it has no __main__ guard):
    the source is cut at its first top-level `for` / `print(`."""
    import types
    src = Path(path).read_text(encoding="utf-8")
    m = re.search(r"^(for |print\()", src, re.M)
    mod = types.ModuleType(Path(path).stem)
    mod.__file__ = str(path)
    exec(compile(src[:m.start()] if m else src, str(path), "exec"), mod.__dict__)
    return mod


SN = load_functions(HERE / "flow_v2" / "score_notes.py")          # fact recall (drugs, terms, numbers, invented numbers)
DA = load_functions(HERE / "flow_v2" / "diar_attribution.py")     # attribution: purity, role-correct, speakers

SCRIPTS = ROOT / "New_Script_Testing" / "New_Script_Testing"
AUDIO = ROOT / "New_Script_Testing" / "audio"
RESULTS = ROOT / "New_Script_Testing" / "results"
TARGET = dict(wer=39.0, der=12.0, jer=20.0, rouge1=0.42, rouge2=0.18, rougeL=0.38)     # Commit values, TARGETS_ACHIEVABLE.md


# ------------------------------------------------------------------ references
def reference(n, surrounding):
    audio = AUDIO / f"sample_{n}"
    man = json.loads(next(audio.glob("manifest.json")).read_text(encoding="utf-8"))
    run = next(r for r in man["runs"] if r["profile"] == surrounding)
    return run["turns"], man["voices"]


def role_key(t):
    return "companion" if t["speaker"].startswith("companion") else {"nurse_line": "nurse"}.get(t["speaker"], t["speaker"])


def hyp_segments(d):
    segs = json.loads((d / "segments.json").read_text(encoding="utf-8"))
    return [s for s in segs if (s.get("text") or "").strip() and not str(s["text"]).startswith("[ASR")]


# ------------------------------------------------------------------ helpers
def ngrams(toks, n):
    return Counter(tuple(toks[i:i + n]) for i in range(len(toks) - n + 1))


def lcs(a, b):
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[j]))
        prev = cur
    return prev[-1]


def f1(p, r):
    return 2 * p * r / (p + r) if p + r else 0.0


def rouge(ref, hyp):
    tok = lambda s: re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", s.lower())
    r, h = tok(ref), tok(hyp)
    out = {}
    for n, name in ((1, "rouge1"), (2, "rouge2")):
        rn, hn = ngrams(r, n), ngrams(h, n)
        ov = sum((rn & hn).values())
        out[name] = f1(ov / max(1, sum(hn.values())), ov / max(1, sum(rn.values())))
    l = lcs(r, h)
    out["rougeL"] = f1(l / max(1, len(h)), l / max(1, len(r)))
    return out


_EMB = []


def embed_cos(a, b):
    if not _EMB:
        from sentence_transformers import SentenceTransformer
        _EMB.append(SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu"))
    va, vb = _EMB[0].encode([a, b], normalize_embeddings=True)
    return float(va @ vb)


# ------------------------------------------------------------------ metrics
def score_wer(turns, segs):
    ref = " ".join(t["text"] for t in turns)
    hyp_raw = " ".join(s["text"] for s in sorted(segs, key=lambda s: s["start"]))
    lex = W.code_mix.lexicon(W.GLOSSARY)
    hyp_lex = W.code_mix.recover(hyp_raw, lex)[0]
    rows = {}
    for v, fn in W.VIEWS.items():
        ra, ha = fn(ref).split(), fn(hyp_raw).split()
        rows[f"all|{v}"] = W.counts(" ".join(ra), " ".join(ha))
        r1, h1 = W.alignment_filter(ra, ha)
        rows[f"tamil-alignment|{v}"] = W.counts(" ".join(r1), " ".join(h1))
    cer = jiwer.cer(W.clean(ref), W.clean(hyp_raw))
    return {k: dict(v, wer=round(100 * v["e"] / max(1, v["n"]), 1)) for k, v in rows.items()} | {"cer": round(100 * cer, 1)}


def score_diar(turns, segs, n):
    from pyannote.core import Annotation, Segment
    from pyannote.metrics.diarization import DiarizationErrorRate, JaccardErrorRate
    lines = [(("Companion" if t["speaker"].startswith("companion") else {"doctor": "Doctor", "patient": "Patient",
                                                                         "nurse_line": "Nurse"}[t["speaker"]]),
              set(DA.toks(t["text"]))) for t in turns]
    norm = [dict(s, role=str(s.get("role") or "").split()[0] if s.get("role") else "") for s in segs]
    rows, total = DA.attribute(norm, lines)
    rows = [r for r in rows if r[2] != "Nurse"] + [(a, "Nurse", "Nurse", d) for a, _, r, d in rows if r == "Nurse"]
    att = DA.metrics(rows, total)
    ref, hyp = Annotation(), Annotation()
    for t in turns:
        ref[Segment(t["start"], t["end"])] = t["speaker"]
    for s in segs:
        hyp[Segment(s["start"], s["end"])] = str(s["spk"])
    out = dict(att, true_speakers=len({t["speaker"] for t in turns}), found_speakers=len({str(s["spk"]) for s in segs}))
    for name, collar in (("der", 0.0), ("der_collar", 0.25)):
        out[name] = round(100 * DiarizationErrorRate(collar=collar, skip_overlap=False)(ref, hyp), 1)
    out["jer"] = round(100 * JaccardErrorRate(collar=0.0, skip_overlap=False)(ref, hyp), 1)
    return out


def strip_en_hyp(text):
    lines = []
    for l in text.splitlines():
        l = re.sub(r"^\s*\[\d+:\d+\]\s*[^:]{1,25}:\s*", "", l)
        l = re.sub(r"\s*\[glossary:[^\]]*\]", "", l)
        if l.strip():
            lines.append(l.strip())
    return " ".join(lines)


def score_english(n, d):
    p = d / "transcript_english.txt"
    if not p.exists():
        return None
    ref = " ".join(re.sub(r"^\s*[^:]{1,25}:\s*", "", l).strip() for l in
                   (SCRIPTS / f"sample_{n}" / f"english_script_{n}.txt").read_text(encoding="utf-8").splitlines() if l.strip())
    hyp = strip_en_hyp(p.read_text(encoding="utf-8"))
    out = dict(bleu=round(sacrebleu.sentence_bleu(hyp, [ref]).score, 1), chrf=round(sacrebleu.sentence_chrf(hyp, [ref]).score, 1),
               ter=round(sacrebleu.sentence_ter(hyp, [ref]).score, 1))
    out.update({k: round(v, 3) for k, v in rouge(ref, hyp).items()})
    return out


def read_note(d):
    for name in ("draft_note.md", "note.md"):
        p = d / name
        if p.exists():
            t = p.read_text(encoding="utf-8")
            return re.sub(r"^# DRAFT note[^\n]*\n", "", t).strip()
    return None


def score_note(n, d):
    note = read_note(d)
    if not note:
        return None
    if "note was withheld" in note or "draft note was withheld" in note:      # the safety check blocked it: counted, not scored
        return dict(withheld=True)
    soap_raw = (SCRIPTS / f"sample_{n}" / f"soap_{n}.txt").read_text(encoding="utf-8")
    soap = "\n".join(l for l in soap_raw.splitlines() if not l.startswith(("Expected SOAP", "Patient:")))
    eng = (SCRIPTS / f"sample_{n}" / f"english_script_{n}.txt").read_text(encoding="utf-8")
    plain = re.sub(r"[*#`]", "", note)
    out = {k: round(v, 3) for k, v in rouge(soap, plain).items()}
    out["chrf"] = round(sacrebleu.sentence_chrf(plain, [soap]).score, 1)
    out["emb_cos"] = round(embed_cos(plain[:2500], soap[:2500]), 3)
    f = SN.facts(soap)
    s = SN.score(plain, f)
    out["recall"] = {k: s[k] for k in ("drugs", "terms", "numbers")}
    out["invented_numbers"] = SN.score(plain, SN.facts(soap + "\n" + eng))["invented"]
    out["note_words"] = len(plain.split())
    return out


# ------------------------------------------------------------------ driver
def score_flow(flow, surrounding, samples):
    res = {}
    for n in samples:
        d = RESULTS / flow / surrounding / f"sample_{n}"
        if not (d / "segments.json").exists():
            continue
        turns, voices = reference(n, surrounding)
        segs = hyp_segments(d)
        r = dict(wer=score_wer(turns, segs), diar=score_diar(turns, segs, n), english=score_english(n, d) if flow == "old" else None,
                 note=score_note(n, d), voices=voices)
        (d / "scores.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        res[n] = r
        print(f"  {flow} sample {n}: WER {r['wer']['all|strict']['wer']} / fold {r['wer']['all|fold']['wer']}  "
              f"DER {r['diar']['der']}  role-correct {r['diar']['role_correct_pct']}", flush=True)
    return res


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def pooled_wer(res, key):
    e = sum(r["wer"][key]["e"] for r in res.values())
    n = sum(r["wer"][key]["n"] for r in res.values())
    return round(100 * e / max(1, n), 1)


LABEL = {"old": "Current flow (pyannote, IndicConformer + Whisper)",
         "new": "Proposed flow, hybrid (Nemotron 3, Flex, IndicConformer on Tamil turns)",
         "flex_ta": "Flex alone, Tamil forced (the Flex pass inside the hybrid)",
         "flex_only_v1": "Proposed flow, first version (Flex alone, language auto-detected)"}


# ------------------------------------------------------------------ speed and note-generation time
def old_stage_times(d):
    """[time] lines of the Current flow's console log -> {step: seconds}. Its note step is not logged (see note_timing_old.json)."""
    p = d / "run.log"
    out = {}
    if p.exists():
        for m in re.finditer(r"^\[time\] ([^:\n]+): ([\d.]+)s", p.read_text(encoding="utf-8", errors="replace"), re.M):
            out[m.group(1).strip()] = float(m.group(2))
    return out


def timing_summary(flow, surrounding, samples):
    """Means over the samples of one flow: pipeline seconds, real-time factor, wall time incl. model loads, note time and Ollama stats."""
    rows, wall = [], {}
    for f in sorted(RESULTS.glob(f"run_{flow}_*.json")):                      # run_samples.py logs: seconds per job incl. model loads
        for j in json.loads(f.read_text(encoding="utf-8")):
            if j["surrounding"] == surrounding and j["exit"] == 0:
                wall[j["sample"]] = j["seconds"]
    for n in samples:
        d = RESULTS / flow / surrounding / f"sample_{n}"
        audio_s = None
        man = AUDIO / f"sample_{n}" / "manifest.json"
        if man.exists():
            audio_s = next(r["seconds"] for r in json.loads(man.read_text(encoding="utf-8"))["runs"] if r["profile"] == surrounding)
        row = dict(sample=n, audio_s=audio_s, wall_s=wall.get(n))
        t = d / "timings.json"
        if t.exists():
            j = json.loads(t.read_text(encoding="utf-8"))
            st = j.get("stages_s", {})
            row.update(pipeline_s=j.get("flow_total_s"), rtf=j.get("real_time_factor"), note_s=st.get("note (Ollama, wall)") or st.get("note (Ollama)"),
                       **{k: v for k, v in (j.get("note_stats") or {}).items() if k in ("prompt_tokens", "output_tokens", "tokens_per_s", "generate_s", "prompt_eval_s", "model_load_s")},
                       stages=st)
        elif (d / "run.log").exists():
            st = old_stage_times(d)
            row.update(pipeline_s=round(sum(v for k, v in st.items() if k != "audio length"), 1), stages=st)
            row["rtf"] = round(row["pipeline_s"] / audio_s, 3) if audio_s else None
        if row.get("pipeline_s") is not None:
            rows.append(row)
    return rows


def old_note_times():
    p = RESULTS / "note_timing_old.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def avg(rows, k):
    return mean([r.get(k) for r in rows])


def flow_summary(res):
    """Ordered {metric: text} for the side-by-side table."""
    notes = [r["note"] for r in res.values() if r["note"] and not r["note"].get("withheld")]
    withheld = sum(1 for r in res.values() if r["note"] and r["note"].get("withheld"))
    eng = [r["english"] for r in res.values() if r["english"]]
    d = {"WER strict, pooled (%)": pooled_wer(res, "all|strict"), "WER spelling-folded, pooled (%)": pooled_wer(res, "all|fold"),
         "WER Tamil words only, folded (%)": pooled_wer(res, "tamil-alignment|fold"),
         "CER mean (%)": mean([r["wer"]["cer"] for r in res.values()]),
         "DER no collar, mean (%)": mean([r["diar"]["der"] for r in res.values()]),
         "DER 0.25 s collar, mean (%)": mean([r["diar"]["der_collar"] for r in res.values()]),
         "JER mean (%)": mean([r["diar"]["jer"] for r in res.values()]),
         "Speaker purity mean (%)": mean([r["diar"]["purity_pct"] for r in res.values()]),
         "Doctor/Patient label correct mean (%)": mean([r["diar"]["role_correct_pct"] for r in res.values()]),
         "Speaker count right": f"{sum(r['diar']['found_speakers'] == r['diar']['true_speakers'] for r in res.values())} / {len(res)}"}
    if eng:
        d.update({"English BLEU mean": mean([e["bleu"] for e in eng]), "English chrF mean": mean([e["chrf"] for e in eng]),
                  "English TER mean (lower is better)": mean([e["ter"] for e in eng]),
                  "English ROUGE-1 / 2 / L": f"{mean([e['rouge1'] for e in eng])} / {mean([e['rouge2'] for e in eng])} / {mean([e['rougeL'] for e in eng])}"})
    if notes or withheld:
        rec = {k: (sum(n["recall"][k][0] for n in notes), sum(n["recall"][k][1] for n in notes)) for k in ("drugs", "terms", "numbers")} if notes else {}
        d.update({"Notes written / withheld": f"{len(notes)} / {withheld}",
                  "Note vs SOAP ROUGE-1": mean([n["rouge1"] for n in notes]), "Note vs SOAP ROUGE-2": mean([n["rouge2"] for n in notes]),
                  "Note vs SOAP ROUGE-L": mean([n["rougeL"] for n in notes]), "Note vs SOAP chrF": mean([n["chrf"] for n in notes]),
                  "Note vs SOAP embedding cosine": mean([n["emb_cos"] for n in notes]),
                  "SOAP drugs found in note (%)": round(100 * rec["drugs"][0] / max(1, rec["drugs"][1]), 1),
                  "SOAP terms found in note (%)": round(100 * rec["terms"][0] / max(1, rec["terms"][1]), 1),
                  "SOAP numbers found in note (%)": round(100 * rec["numbers"][0] / max(1, rec["numbers"][1]), 1),
                  "Numbers in note not in SOAP or script (total)": sum(n["invented_numbers"] for n in notes)})
    return d


TARGET_TEXT = {"WER strict, pooled (%)": "<= 39", "WER spelling-folded, pooled (%)": "<= 39", "CER mean (%)": "<= 23", "DER no collar, mean (%)": "<= 12",
               "JER mean (%)": "<= 20", "Doctor/Patient label correct mean (%)": ">= 90", "Note vs SOAP ROUGE-1": ">= 0.42",
               "Note vs SOAP ROUGE-2": ">= 0.18", "Note vs SOAP ROUGE-L": ">= 0.38", "Numbers in note not in SOAP or script (total)": "0"}


def report(all_res, surrounding, samples, tag=""):
    flows = [f for f, r in all_res.items() if r]
    S = {f: flow_summary(all_res[f]) for f in flows}
    L = [f"# Sample scoring, surrounding `{surrounding}`", "",
         "Audio: synthetic voices (cloned from consented test recordings), read from the 27 scripts, quiet / noise-cancelled room: real clinics will be worse.",
         "WER pooled = all errors / all reference words, speaker labels ignored. Targets are the Commit values of `flow_v2/TARGETS_ACHIEVABLE.md`.", "",
         "## Side by side", "", "| Metric | " + " | ".join(f"{f}" for f in flows) + " | Commit target |", "|---|" + "---|" * (len(flows) + 1)]
    for m in dict.fromkeys(k for f in flows for k in S[f]):
        L.append(f"| {m} | " + " | ".join(str(S[f].get(m, "")) for f in flows) + f" | {TARGET_TEXT.get(m, '')} |")
    L += ["", "Flow names: " + "; ".join(f"`{f}` = {LABEL.get(f, f)}" for f in flows), ""]

    L += ["## Speed and note generation", "",
          "Pipeline seconds exclude model loading for the Proposed flow (loaded once per run, reported apart) but the Current flow's steps include the first-use model load of each separate run; wall time includes all loads for both.", ""]
    old_notes = old_note_times()
    hdr = "| Flow | Audio min (mean) | Pipeline s | Real-time factor | Wall s incl. loads | Note s (mean) | Note tokens in / out | Note tokens/s | Note model load s |"
    L += [hdr, "|---|---|---|---|---|---|---|---|---|"]
    stage_rows = {}
    for f in flows:
        if f == "flex_ta":
            continue
        rows = timing_summary(f, surrounding, samples)
        stage_rows[f] = rows
        if not rows:
            continue
        note_s = avg(rows, "note_s")
        extra = ""
        if f == "old" and old_notes:
            note_s = mean([v["seconds"] for v in old_notes.values()])
            extra = " (re-timed)"
        L.append(f"| {f} | {round((avg(rows, 'audio_s') or 0) / 60, 2)} | {avg(rows, 'pipeline_s')} | {avg(rows, 'rtf')} | {avg(rows, 'wall_s')} | {note_s}{extra} | "
                 f"{avg(rows, 'prompt_tokens')} / {avg(rows, 'output_tokens')} | {avg(rows, 'tokens_per_s')} | {avg(rows, 'model_load_s')} |")
    L += ["", "Mean seconds per step:", ""]
    for f, rows in stage_rows.items():
        names = list(dict.fromkeys(k for r in rows for k in r.get("stages", {})))
        L.append(f"- **{f}**: " + ", ".join(f"{k.strip()} {mean([r['stages'].get(k) for r in rows if k in r.get('stages', {})])}" for k in names))
    L.append("")

    for flow in flows:
        res = all_res[flow]
        L += [f"## {flow}: per sample ({len(res)} samples)", "",
              "| Sample | WER strict | WER fold | CER | DER | JER | role OK % | speakers (found/true) | note ROUGE-1 | invented # |", "|---|---|---|---|---|---|---|---|---|---|"]
        for n in sorted(res):
            r = res[n]
            nt = r["note"] or {}
            L.append(f"| {n} | {r['wer']['all|strict']['wer']} | {r['wer']['all|fold']['wer']} | {r['wer']['cer']} | {r['diar']['der']} | {r['diar']['jer']} | "
                     f"{r['diar']['role_correct_pct']} | {r['diar']['found_speakers']}/{r['diar']['true_speakers']} | "
                     f"{'withheld' if nt.get('withheld') else nt.get('rouge1', '')} | {nt.get('invented_numbers', '')} |")
        L.append("")
    out = RESULTS / f"SCORES_{surrounding}{tag}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    (RESULTS / f"scores_{surrounding}{tag}.json").write_text(json.dumps({f: {str(k): v for k, v in r.items()} for f, r in all_res.items()},
                                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("report:", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--surrounding", default="nc_mic")
    ap.add_argument("--flows", nargs="+", default=["old", "new", "flex_ta", "flex_only_v1"])
    ap.add_argument("--samples", type=int, nargs="+", default=list(range(1, 28)))
    ap.add_argument("--tag", default="", help="suffix for the report names, e.g. _s28, so an earlier report is not overwritten")
    a = ap.parse_args()
    all_res = {f: score_flow(f, a.surrounding, a.samples) for f in a.flows}
    report(all_res, a.surrounding, a.samples, a.tag)


if __name__ == "__main__":
    main()
