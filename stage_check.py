"""
Stage-by-stage expected vs actual report for one consultation.

  python stage_check.py --expect scenarios/example.json --result test_recordings/<id>/result_snapshot.json
  python stage_check.py --expect scenarios/example.json --job <job_id>        (reads api_data/<job_id>/job.json)
  python stage_check.py --expect X.json --result R.json --note note.txt --out metrics/stage_report

--result  any JSON with "segments" (result_snapshot.json, a replay file, or the API result). It may also hold
          draft_note, draft_note_status, warnings, timings, voice_match; missing parts are reported as SKIP.
--expect  the scenario: the ground truth (what was really said) and the pass thresholds. Format:
  {"name": "...", "verified": true,                      # false = reference is not human-checked: text stages are not scored
   "segments": [{"start":0,"end":6,"role":"Patient","text":"<original>","english":"<correct English>"}],
   "expect": {"speakers": 2, "doctor_present": true, "min_role_accuracy": 0.9, "min_lang_accuracy": 0.9,
              "max_wer_original": 0.35, "max_wer_english": 0.45,
              "drugs": [{"name":"paracetamol","dose":"500mg"}], "flags": [],
              "note_status": "ok", "note_must": ["regex"], "note_must_not": ["regex"]}}
For a script (not audio) build "segments" from the script's turns, run the audio through the API, then use this tool.
Every stage gets a row: PASS, FAIL, INFO (shown, no pass mark defined) or SKIP (nothing to compare against).
"""
import argparse
import json
import re
import sys
from pathlib import Path

from eval_recordings import base_role, drug_found, error_rates, norm, numbers, role_scores

STAGES = ["1 Audio load", "2 Diarization", "3 Doctor/role labelling", "4 Silero VAD", "5 Language ID",
          "6 ASR (original text)", "7 Code-mix + drug check", "8 Translation to English", "9 Draft note",
          "10 Note safety / review flags"]
HEADINGS = ["chief complaint", "history", "examination", "assessment", "plan", "medicine"]


def lang_of(text):
    t = text or ""
    tamil = sum("஀" <= c <= "௿" for c in t)
    return "ta" if tamil and tamil >= 0.2 * max(1, sum(c.isalpha() for c in t)) else "en"


def otext(s):
    return s.get("original_text") if s.get("original_text") is not None else (s.get("text") or "")


def etext(s):
    return s.get("english_text") if s.get("english_text") is not None else (s.get("english") or "")


def inside(hyp, ref):
    """hyp segments whose midpoint falls inside the reference segment."""
    return [h for h in hyp if ref["start"] <= (h["start"] + h["end"]) / 2 < ref["end"]]


def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", required=True)
    ap.add_argument("--result")
    ap.add_argument("--job")
    ap.add_argument("--note", help="file with the generated note (default: draft_note in the result, or note_final.txt)")
    ap.add_argument("--out", help="write <out>.md and <out>.json")
    a = ap.parse_args()

    sc = json.loads(Path(a.expect).read_text(encoding="utf-8"))
    ex, ref, verified = sc.get("expect", {}), sc.get("segments", []), bool(sc.get("verified"))
    if a.job:
        rp = Path("api_data") / a.job / "job.json"
        res = json.loads(rp.read_text(encoding="utf-8"))
        res = res.get("result") or res
    elif a.result:
        rp = Path(a.result)
        res = json.loads(rp.read_text(encoding="utf-8"))
    else:
        sys.exit("give --result or --job")
    hyp = [s for s in res.get("segments", []) if otext(s).strip()]
    allhyp = res.get("segments", [])
    note = res.get("draft_note")
    if a.note:
        note = Path(a.note).read_text(encoding="utf-8")
    elif note is None and (rp.parent / "note_final.txt").exists():
        note = (rp.parent / "note_final.txt").read_text(encoding="utf-8")
    warnings, rows = res.get("warnings") or [], []

    def add(stage, expected, actual, status, why=""):
        rows.append({"stage": stage, "expected": expected, "actual": actual, "status": status, "why": why})

    unver = "reference not human-verified (it may be the system's own output): not scored"

    # 1 audio load
    dur = max([s["end"] for s in allhyp] + [0])
    add(STAGES[0], "audio decoded, speech found", f"{len(allhyp)} segments, last ends at {dur:.0f}s",
        "PASS" if allhyp else "FAIL")

    # 2 diarization
    spk = {s.get("speaker") for s in allhyp if s.get("speaker") is not None}
    want = ex.get("speakers")
    if want is None:
        add(STAGES[1], "no expectation set", f"{len(spk)} speakers", "INFO")
    else:
        add(STAGES[1], f"{want} speakers", f"{len(spk)} speakers {sorted(map(str, spk))}",
            "PASS" if len(spk) == want else "FAIL", "" if len(spk) == want else "merged or split speakers")

    # 3 roles
    if not ref or not verified:
        add(STAGES[2], "roles match the reference", ", ".join(sorted({str(s.get('role')) for s in allhyp})), "SKIP", unver)
    else:
        rs = role_scores(ref, allhyp)
        acc = rs["ok"] / rs["tot"] if rs["tot"] else None
        need = ex.get("min_role_accuracy", 0.9)
        vm = res.get("voice_match") or {}
        extra = f"; voice score doctor={vm.get('score')}" if vm else ""
        add(STAGES[2], f"role accuracy >= {pct(need)}", f"{pct(acc)} of speech time right{extra}",
            "PASS" if acc is not None and acc >= need else "FAIL",
            f"{rs['extra']} grid steps with speech the reference lacks" if rs["extra"] else "")

    # 4 VAD
    vad = [w for w in warnings if "silence" in w.lower() or "no speech" in w.lower() or "vad" in w.lower()]
    empty = sum(1 for s in allhyp if not otext(s).strip())
    add(STAGES[3], "no speech lost, no text on silence", f"{empty} segments with empty text; {len(vad)} VAD warning(s)",
        "INFO", "; ".join(vad)[:200])

    # 5 language ID
    if not ref or not verified:
        add(STAGES[4], "language per turn matches", ", ".join(sorted({str(s.get('language')) for s in allhyp})), "SKIP", unver)
    else:
        ok = tot = 0
        bad = []
        for r in ref:
            if not r.get("text", "").strip():
                continue
            want_l = lang_of(r["text"])
            for h in inside(hyp, r):
                tot += 1
                if h.get("language") == want_l:
                    ok += 1
                else:
                    bad.append(f"{h['start']:.0f}s want {want_l} got {h.get('language')}")
        acc, need = (ok / tot if tot else None), ex.get("min_lang_accuracy", 0.9)
        add(STAGES[4], f"language correct on >= {pct(need)} of turns", f"{pct(acc)} ({ok}/{tot})",
            "PASS" if acc is not None and acc >= need else "FAIL", "; ".join(bad[:6]))

    # 6 ASR
    if not ref or not verified:
        add(STAGES[5], f"WER <= {ex.get('max_wer_original', 0.35)}", "", "SKIP", unver)
    else:
        refs, hyps = [], []
        for r in ref:
            if r.get("text", "").strip():
                refs.append(r["text"])
                hyps.append(" ".join(otext(h) for h in inside(hyp, r)))
        er = error_rates(refs, hyps)
        need = ex.get("max_wer_original", 0.35)
        w = er and er.get("wer")
        add(STAGES[5], f"WER <= {need}", "n/a" if w is None else f"WER {w}, CER {er.get('cer')} on {er['n_ref_words']} words",
            "PASS" if w is not None and w <= need else "FAIL",
            "" if er is None else f"subs {er['subs']}, dels {er['dels']}, ins {er['ins']}")

    # 7 code-mix + drug check
    drugs, flags_want = ex.get("drugs"), ex.get("flags")
    en_all = " ".join(etext(h) for h in allhyp)
    orig_all = " ".join(otext(h) for h in allhyp)
    got_flags = sorted({str(f.get("word") if isinstance(f, dict) else f) for h in allhyp for f in (h.get("drug_flags") or [])})
    if not drugs and not flags_want:
        add(STAGES[6], "no drugs listed in scenario", f"flags: {got_flags or 'none'}", "INFO")
    else:
        miss = []
        for d in drugs or []:
            n_ok, d_ok = drug_found(d, en_all + " " + orig_all)
            if not (n_ok and d_ok):
                miss.append(f"{d['name']} {d.get('dose', '')}".strip() + ("" if n_ok else " (name lost)" if not d_ok else " (dose lost)"))
        fl_bad = [] if flags_want is None else sorted(set(got_flags) ^ set(flags_want))
        add(STAGES[6], f"drugs kept: {[d['name'] for d in drugs or []]}; flags {flags_want}",
            f"missing: {miss or 'none'}; flags: {got_flags or 'none'}", "PASS" if not miss and not fl_bad else "FAIL",
            f"flag mismatch {fl_bad}" if fl_bad else "")

    # 8 translation
    if not ref or not verified:
        add(STAGES[7], f"English WER <= {ex.get('max_wer_english', 0.45)}", "", "SKIP", unver)
    else:
        refs, hyps, lost = [], [], []
        for r in ref:
            if r.get("english", "").strip():
                refs.append(r["english"])
                t = " ".join(etext(h) for h in inside(hyp, r))
                hyps.append(t)
                missing_nums = set(numbers(r["english"])) - set(numbers(t))
                if missing_nums:
                    lost.append(f"{r['start']:.0f}s numbers {sorted(missing_nums)}")
        er = error_rates(refs, hyps)
        need = ex.get("max_wer_english", 0.45)
        w = er and er.get("wer")
        neg = sum(1 for h in allhyp if h.get("negation_review"))
        add(STAGES[7], f"English WER <= {need}, numbers kept",
            "n/a" if w is None else f"WER {w} on {er['n_ref_words']} words; {len(lost)} turn(s) lost a number; {neg} negation review(s)",
            "PASS" if w is not None and w <= need and not lost else "FAIL", "; ".join(lost[:5]))

    # 9 note
    status = res.get("draft_note_status")
    if note is None:
        add(STAGES[8], "a note is drafted", f"no note (status {status})", "SKIP", "no note in result; pass --note")
    else:
        miss_h = [h for h in HEADINGS if h not in note.lower()]
        must = [p for p in ex.get("note_must", []) if not re.search(p, note, re.I)]
        trap = [p for p in ex.get("note_must_not", []) if re.search(p, note, re.I)]
        want_st = ex.get("note_status")
        bad_st = bool(want_st and status and status != want_st)
        add(STAGES[8], f"six headings; must {ex.get('note_must', [])}; must-not {ex.get('note_must_not', [])}",
            f"status {status}; missing headings {miss_h or 'none'}; missing facts {must or 'none'}; invented {trap or 'none'}",
            "PASS" if not (miss_h or must or trap or bad_st) else "FAIL")

    # 10 note safety / review flags
    if note is None:
        add(STAGES[9], "no invented doses", "", "SKIP", "no note")
    else:
        base = en_all + " " + " ".join(r.get("english", "") for r in ref)
        body = re.sub(r"(?m)^\s*(?:[-*]\s*)?\d+[.)]\s+", "", note)        # list numbering is not a dose
        invented = sorted(set(numbers(body)) - set(numbers(base)))
        flags = res.get("note_flags") or []
        add(STAGES[9], "every number in the note is in the transcript",
            f"numbers not in transcript: {invented or 'none'}; note_flags {len(flags)}; status {status}",
            "PASS" if not invented else "FAIL", "; ".join(warnings)[:200])

    # speed
    tm = res.get("timings")
    if tm:
        add("Timings", "no limit set", ", ".join(f"{k} {v}s" for k, v in tm.items()), "INFO")

    icon = {"PASS": "PASS", "FAIL": "**FAIL**", "INFO": "info", "SKIP": "skip"}
    md = [f"# Stage report: {sc.get('name', Path(a.expect).stem)}", "",
          f"Reference verified by a person: **{'yes' if verified else 'NO - text, role and language stages are not scored'}**", "",
          "| Stage | Expected | Actual | Result | Notes |", "|---|---|---|---|---|"]
    for r in rows:
        md.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in
                                    (r["stage"], r["expected"], r["actual"], icon[r["status"]], r["why"])) + " |")
    first = next((r["stage"] for r in rows if r["status"] == "FAIL"), None)
    md += ["", f"First failing stage: **{first}**" if first else "No failing stage."]
    out = "\n".join(md)
    print(out)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out + ".md").write_text(out, encoding="utf-8")
        Path(a.out + ".json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(1 if first else 0)


if __name__ == "__main__":
    main()
