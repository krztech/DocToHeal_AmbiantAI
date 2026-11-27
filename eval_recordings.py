"""
Accuracy of the system on the recordings kept in test_recordings/ (see API.md "Test recordings").

Needs GROUND TRUTH: for each recording a person listens, corrects reference.draft.json and saves it as reference.json
(set "verified": true). Without it accuracy cannot be measured; the run-time metrics log only has proxies.

  python eval_recordings.py                    score what the live system produced (result_snapshot.json)
  python eval_recordings.py --rerun            run the pipeline again on the audio with the CURRENT settings
                                               (use it to compare SOUTH_ASR, OLLAMA_MODEL, thresholds ... on the same audio)
  python eval_recordings.py --dir other_folder --label "jivi vs ai4bharat"

reference.json
  {"verified": true,
   "segments": [{"start": 0.0, "end": 6.2, "role": "Patient", "text": "<what was really said, original script>",
                 "english": "<correct English>"}, ...],
   "drugs": [{"name": "Pantocid", "dose": "40mg"}],        # drugs really mentioned (optional)
   "expected_flags": ["Pantacid"]}                          # words the drug check SHOULD flag (optional; [] = none)

Metrics (pooled over all recordings, plus one row per recording)
  WER, CER            on the original-language text and on the English text. word_precision = H/(H+S+I),
                      word_recall = H/(H+S+D). accuracy = 1 - WER (floored at 0).
  role_accuracy       share of speech time (0.1 s grid) whose Doctor/Patient/Companion/Third-party label is right;
                      doctor_precision / doctor_recall / doctor_f1 for the Doctor label alone.
  number precision/recall   digits in the English text (dose safety: 560 instead of 650 hurts precision).
  drug_recall         reference drugs found (name and dose) in the output text.
  flag precision/recall     the formulary guard's flags vs expected_flags; false_alarms = flags that should not exist.
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import envfile

envfile.load()

GRID = 0.1


def norm(t):
    t = unicodedata.normalize("NFC", str(t or "")).lower().replace("‌", "").replace("‍", "")
    t = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in t)
    return re.sub(r"\s+", " ", t).strip()


def base_role(r):
    r = (r or "").lower()
    for k in ("doctor", "patient", "companion", "third party"):
        if r.startswith(k):
            return k
    return r or None


def error_rates(refs, hyps):
    """Pooled WER/CER over (ref, hyp) text pairs. Pairs with an empty reference are skipped."""
    import jiwer
    allp = [(norm(r), norm(h)) for r, h in zip(refs, hyps)]
    both = [p for p in allp if p[0] and p[1]]
    # jiwer cannot score an empty side, so those pairs are counted by hand instead of with a dummy word:
    # an empty output deletes every reference word; text where the reference is empty is all insertions.
    h = s = dl = ins = cd = ci = cs = ch = 0                     # words: hits subs dels ins; chars: dels ins subs hits
    if both:
        w, c = (jiwer.process_words([p[0] for p in both], [p[1] for p in both]),
                jiwer.process_characters([p[0] for p in both], [p[1] for p in both]))
        h, s, dl, ins = w.hits, w.substitutions, w.deletions, w.insertions
        cd, ci, cs, ch = c.deletions, c.insertions, c.substitutions, c.hits
    for r, hy in allp:
        if r and not hy:
            dl += len(r.split()); cd += len(r)
        elif hy and not r:
            ins += len(hy.split()); ci += len(hy)
    n_ref = h + s + dl
    n_chr = ch + cs + cd
    if not n_ref:
        return None if not ins else {"n_ref_words": 0, "wer": None, "cer": None, "accuracy": None, "word_precision": 0.0,
                                     "word_recall": None, "subs": 0, "dels": 0, "ins": ins}
    wer, cer = (s + dl + ins) / n_ref, ((cs + cd + ci) / n_chr if n_chr else None)
    d = lambda a, b: round(a / b, 4) if b else None
    return {"n_ref_words": n_ref, "wer": round(wer, 4), "cer": None if cer is None else round(cer, 4),
            "accuracy": round(max(0.0, 1 - wer), 4),
            "word_precision": d(h, h + s + ins), "word_recall": d(h, n_ref), "subs": s, "dels": dl, "ins": ins}


def joined(segs, key, role=None):
    return " ".join(s.get(key) or "" for s in sorted(segs, key=lambda x: x["start"])
                    if role is None or base_role(s.get("role")) == role)


def role_scores(ref, hyp):
    """Time-grid comparison of who-spoke labels. Returns counts so recordings can be pooled."""
    end = max([s["end"] for s in ref] + [s["end"] for s in hyp] + [0])
    ok = tot = tp = fp = fn = extra = 0
    t = 0.0
    while t < end:
        r = next((base_role(s["role"]) for s in ref if s["start"] <= t < s["end"]), None)
        h = next((base_role(s.get("role")) for s in hyp if s["start"] <= t < s["end"]), None)
        if r:
            tot += 1
            ok += r == h
            tp += r == "doctor" and h == "doctor"
            fp += r != "doctor" and h == "doctor"
            fn += r == "doctor" and h != "doctor"
        elif h:                       # the system found speech where the reference has none: that is an error too
            tot += 1
            extra += 1
            fp += h == "doctor"
        t += GRID
    return {"ok": ok, "tot": tot, "tp": tp, "fp": fp, "fn": fn, "extra": extra}


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    # F1 is 0 (not "no value") when something was expected or output and nothing was right
    f = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {"precision": None if p is None else round(p, 4), "recall": None if r is None else round(r, 4),
            "f1": None if f is None else round(f, 4)}


def numbers(text):
    return Counter(re.findall(r"\d+(?:\.\d+)?", text or ""))


def drug_found(d, text):
    t = norm(text)
    name = norm(d["name"] if isinstance(d, dict) else str(d).split()[0])
    dose = re.sub(r"\s+", "", (d.get("dose") or "") if isinstance(d, dict) else "").lower()
    num = re.match(r"\d+(?:\.\d+)?", dose.replace(",", ""))
    unit = dose[num.end():] if num else ""
    # the dose must be the WHOLE number (50 is not found in 500 or 1500) and, if a unit was given, followed by it
    dose_ok = (not dose) or bool(num and re.search(
        rf"(?<![\d.]){re.escape(num.group(0))}(?![\d]|\.\d)\s*{re.escape(unit)}" if unit else
        rf"(?<![\d.]){re.escape(num.group(0))}(?![\d]|\.\d)", t.replace(",", "")))
    return bool(re.search(rf"\b{re.escape(name)}\b", t)), dose_ok


def hypothesis(d, meta, rerun):
    """-> (segments, seconds_taken or None). Each segment: start, end, role, original_text, english_text, drug_flags."""
    if not rerun:
        snap = json.loads((d / "result_snapshot.json").read_text(encoding="utf-8"))
        return snap["segments"], None
    import time

    import scribe_core as sc
    import voiceprint
    o = meta["options"]
    cfg = sc.Config(shortlist=tuple(o["languages"]), engine=o["engine"], translate=o["translate"],
                    num_speakers=o.get("speakers") or None, doctor=o.get("doctor", "first"),
                    post_edit=o.get("post_edit", False))      # every option the job was run with, not a subset
    cfg.ollama_model = sc._env("OLLAMA_MODEL", cfg.ollama_model)
    if o.get("doctor_ref"):
        p = voiceprint.Store(Path(sc.os.environ.get("VOICE_DIR", "voice_data"))).get(o["doctor_ref"])
        cfg.doctor_voice = p["embedding"] if p else None
    t = time.perf_counter()
    segs, _ = sc.transcribe(str(d / meta["audio_file"]), cfg)
    took = time.perf_counter() - t
    return [{"start": s["start"], "end": s["end"], "role": s.get("role"), "original_text": s.get("text", ""),
             "english_text": s.get("english") or s.get("text", ""), "drug_flags": s.get("drug_flags") or []}
            for s in segs if s.get("text")], took


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="test_recordings")
    ap.add_argument("--rerun", action="store_true")
    ap.add_argument("--label", default="")
    ap.add_argument("--out", default="metrics")
    a = ap.parse_args()
    rows, pool = [], {"o_ref": [], "o_hyp": [], "e_ref": [], "e_hyp": [], "role": Counter(), "num": Counter(),
                      "drug": Counter(), "flag": Counter(), "role_words": {"doctor": ([], []), "patient": ([], [])}}
    skipped = []
    for d in sorted(p for p in Path(a.dir).iterdir() if p.is_dir()):
        rf = d / "reference.json"
        if not rf.exists():
            skipped.append((d.name, "no reference.json (only reference.draft.json)"))
            continue
        ref = json.loads(rf.read_text(encoding="utf-8"))
        if not ref.get("verified"):
            skipped.append((d.name, 'reference.json is not marked "verified": true'))
            continue
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        try:
            hyp, took = hypothesis(d, meta, a.rerun)
        except Exception as e:
            skipped.append((d.name, f"could not get output: {e.__class__.__name__}: {e}"))
            continue
        rs = ref["segments"]
        row = {"recording": d.name}
        row["original"] = error_rates([joined(rs, "text")], [joined(hyp, "original_text")])
        row["english"] = error_rates([joined(rs, "english")], [joined(hyp, "english_text")])
        pool["o_ref"].append(joined(rs, "text")); pool["o_hyp"].append(joined(hyp, "original_text"))
        pool["e_ref"].append(joined(rs, "english")); pool["e_hyp"].append(joined(hyp, "english_text"))
        for role in ("doctor", "patient"):
            pool["role_words"][role][0].append(joined(rs, "text", role)); pool["role_words"][role][1].append(joined(hyp, "original_text", role))
        rc = role_scores(rs, hyp)
        pool["role"].update(rc)
        row["role_accuracy"] = round(rc["ok"] / rc["tot"], 4) if rc["tot"] else None
        row["doctor"] = prf(rc["tp"], rc["fp"], rc["fn"])
        rn, hn = numbers(joined(rs, "english")), numbers(joined(hyp, "english_text"))
        tp = sum((rn & hn).values())
        pool["num"].update({"tp": tp, "fp": sum(hn.values()) - tp, "fn": sum(rn.values()) - tp})
        row["numbers"] = prf(tp, sum(hn.values()) - tp, sum(rn.values()) - tp)
        alltext = joined(hyp, "original_text") + " " + joined(hyp, "english_text")
        found = [drug_found(x, alltext) for x in ref.get("drugs", [])]
        pool["drug"].update({"n": len(found), "name": sum(f[0] for f in found), "name_and_dose": sum(f[0] and f[1] for f in found)})
        row["drugs"] = {"n": len(found), "name_found": sum(f[0] for f in found), "name_and_dose_found": sum(f[0] and f[1] for f in found)}
        flagged = {norm(f["heard"]) for s in hyp for f in (s.get("drug_flags") or [])}
        expect = {norm(x) for x in ref.get("expected_flags", [])}
        pool["flag"].update({"tp": len(flagged & expect), "fp": len(flagged - expect), "fn": len(expect - flagged)})
        row["flags"] = {**prf(len(flagged & expect), len(flagged - expect), len(expect - flagged)),
                        "false_alarms": len(flagged - expect)}
        row["audio_s"] = meta.get("audio_s")
        row["job_options"] = meta.get("options")                 # what the live job was run with
        row["source"] = "rerun with the CURRENT settings (config above)" if a.rerun else "the live system's own output"
        if took:
            row["rerun_seconds"] = round(took, 1)
        rows.append(row)

    summary = {"recordings": len(rows), "skipped": skipped}
    if rows:
        summary.update(
            original=error_rates(pool["o_ref"], pool["o_hyp"]), english=error_rates(pool["e_ref"], pool["e_hyp"]),
            per_role_original={r: error_rates(*pool["role_words"][r]) for r in ("doctor", "patient")},
            role_accuracy=round(pool["role"]["ok"] / pool["role"]["tot"], 4) if pool["role"]["tot"] else None,
            doctor_label=prf(pool["role"]["tp"], pool["role"]["fp"], pool["role"]["fn"]),
            numbers=prf(pool["num"]["tp"], pool["num"]["fp"], pool["num"]["fn"]),
            drugs={"reference_drugs": pool["drug"]["n"], "name_recall": round(pool["drug"]["name"] / pool["drug"]["n"], 4) if pool["drug"]["n"] else None,
                   "name_and_dose_recall": round(pool["drug"]["name_and_dose"] / pool["drug"]["n"], 4) if pool["drug"]["n"] else None},
            drug_flags={**prf(pool["flag"]["tp"], pool["flag"]["fp"], pool["flag"]["fn"]), "false_alarms": pool["flag"]["fp"]})
    cfg_env = {k: envfile.get(k, None) for k in ("SOUTH_ASR", "LID_MODEL", "OLLAMA_MODEL", "DIAR_CLUSTER_THRESHOLD",
                                                  "DIAR_MERGE_SIM", "VOICE_MATCH_THRESHOLD", "VAD_TRIM", "TRANSLATE_BEAMS",
                                                  "LID_EN_MIN_CONF", "LID_MIN_SECONDS", "DIAR_MIN_SPEAKERS",
                                                  "ASR_DROPOUT_GUARD", "INDICTRANS_REPO", "WHISPER_EN_MODEL")}
    if not a.rerun:
        cfg_env = {"NOTE": "live output: these are TODAY'S .env values, not necessarily the ones the job ran with",
                   **cfg_env}
    report = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "label": a.label,
              "mode": "rerun" if a.rerun else "live_output", "config": cfg_env, "summary": summary, "recordings": rows}
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    (out / "accuracy_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(out / "accuracy.jsonl", "a", encoding="utf-8") as fh:        # history, to compare settings over time
        fh.write(json.dumps({k: report[k] for k in ("ts", "label", "mode", "config")} | {"summary": summary}, ensure_ascii=False) + "\n")
    pc = lambda x: "-" if x is None else f"{x * 100:.1f}%"
    md = [f"# Accuracy on test recordings ({report['ts']}) {a.label}", f"mode: {report['mode']}   config: {cfg_env}",
          f"recordings scored: {len(rows)}   skipped: {len(skipped)}", ""]
    if rows:
        for name, k in (("Original language", "original"), ("English", "english")):
            s = summary[k]
            if s:
                md.append(f"- **{name}**: WER {pc(s['wer'])}, CER {pc(s['cer'])}, accuracy {pc(s['accuracy'])}, "
                          f"word precision {pc(s['word_precision'])}, word recall {pc(s['word_recall'])} ({s['n_ref_words']} reference words)")
        md += [f"- **Role accuracy** {pc(summary['role_accuracy'])}; Doctor label precision {pc(summary['doctor_label']['precision'])}, "
               f"recall {pc(summary['doctor_label']['recall'])}, F1 {pc(summary['doctor_label']['f1'])}",
               f"- **Numbers** (doses) precision {pc(summary['numbers']['precision'])}, recall {pc(summary['numbers']['recall'])}",
               f"- **Drugs** name recall {pc(summary['drugs']['name_recall'])}, name+dose recall {pc(summary['drugs']['name_and_dose_recall'])} of {summary['drugs']['reference_drugs']}",
               f"- **Drug flags** precision {pc(summary['drug_flags']['precision'])}, recall {pc(summary['drug_flags']['recall'])}, false alarms {summary['drug_flags']['false_alarms']}", "",
               "| recording | WER orig | CER orig | WER en | role acc | doctor F1 |", "|---|---|---|---|---|---|"]
        for r in rows:
            md.append(f"| {r['recording'][:8]} | {pc((r['original'] or {}).get('wer'))} | {pc((r['original'] or {}).get('cer'))} | "
                      f"{pc((r['english'] or {}).get('wer'))} | {pc(r['role_accuracy'])} | {pc(r['doctor']['f1'])} |")
    for n, why in skipped:
        md.append(f"- skipped {n[:8]}: {why}")
    (out / "accuracy_report.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    sys.exit(main())
