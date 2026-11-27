"""
Phase 6 — end-to-end run and scorecard: one audio file in -> note out, per consultation.

Runs the real flow (`flow_v2/run_flow_v2.py`, hybrid ASR) against the fine-tuned NeMo checkpoint,
which is served by `scribe/ft/asr_service.py` because the shipped pipeline's IndicConformer is
onnxruntime and cannot load a .nemo.

  # 1. start the ASR service once (holds the model warm)
  scribe\\ft\\.venv_nemo\\Scripts\\python.exe scribe\\ft\\asr_service.py --model scribe\\ft\\checkpoints\\v4_e2_lr1e5\\model.nemo --port 8077

  # 2. run the consultations
  .venv\\Scripts\\python.exe scribe\\flow_v2\\e2e_run.py --stage run --limit 5 --surrounding realistic

  # 3. score transcript + note against the references
  .venv\\Scripts\\python.exe scribe\\flow_v2\\e2e_run.py --stage score

  # A/B a translator without overwriting the previous run:
  #   set TRANSLATOR_REPO=ai4bharat/indictrans2-indic-en-dist-200M
  #   ... e2e_run.py --stage run --tag it2_200m
  #   ... e2e_run.py --stage score --tag it2_200m

Every run gets its own folder under New_Script_Testing/e2e/<sample>_<surrounding>[_<tag>]/ holding
the flow's transcript.txt, note.md, timings.json and segments.json, plus a copy of the flow stdout.
Scoring without --tag writes E2E.md + scorecard.json; with --tag it writes E2E_<tag>.md +
scorecard_<tag>.json.
"""
import argparse
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scribe"))
sys.path.insert(0, str(ROOT / "scribe" / "flow_v2"))

import settings                                   # noqa: E402
from mt_ab import critical_items, has_item, norm_words   # noqa: E402
from notes_ab import score_one as note_score       # noqa: E402

OUT = ROOT / "New_Script_Testing" / "e2e"
SCRIPTS = ROOT / "New_Script_Testing" / "New_Script_Testing"
SPLITS = ROOT / "New_Script_Testing" / "ft_manifests_v4" / "summary.json"
FLOW = ROOT / "scribe" / "flow_v2" / "run_flow_v2.py"
AUDIO = ROOT / "New_Script_Testing" / "audio"

LINE = re.compile(r"^\[(\d+):(\d+)\]\s+([A-Za-z][A-Za-z ]*?)\s*\((ta|en)\):\s*(.*)$")


def audio_for(n, surrounding):
    """Sample 1..28 keep the audio at the top level, 29..294 under a nested synthetic folder."""
    p = AUDIO / f"sample_{n}"
    if p.is_dir():
        hits = list(p.glob(f"*{surrounding}*.wav"))
        if hits:
            return hits[0]
    hits = sorted((SCRIPTS / f"sample_{n}").rglob(f"*_{surrounding}.wav"))
    if hits:
        return hits[0]
    raise FileNotFoundError(f"no {surrounding} audio for sample {n}")


def test_ids(limit=None):
    sp = json.load(io.open(SPLITS, encoding="utf-8"))["split"]
    ids = sorted(int(k) for k, v in sp.items() if v == "test")
    return ids[:limit] if limit else ids


def reference_english(n):
    lines = []
    for raw in io.open(SCRIPTS / f"sample_{n}" / f"english_script_{n}.txt", encoding="utf-8").read().splitlines():
        if not raw.strip():
            continue
        _, _, text = raw.partition(":")
        lines.append(text.strip())
    return " ".join(lines)


def flow_env(indic_url, translate):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if indic_url:
        env["FLOW2_INDIC_URL"] = indic_url
    env["FLOW2_TRANSLATE"] = "1" if translate else "0"
    return env


def run(limit, surrounding, indic_url, translate, notes_model, no_notes, timeout, tag=""):
    cfg = settings.load()
    # run_flow_v2.py must use the flow_v2 venv (transformers 5.x): Nemotron 3's processor does not
    # load in the root venv (transformers 4.57). hybrid_b.py inside it is spawned with main_python.
    flow_py = ROOT / "scribe" / "flow_v2" / ".venv" / "Scripts" / "python.exe"
    py = str(flow_py) if flow_py.exists() else (
        cfg["main_python"] if Path(cfg["main_python"]).exists() else sys.executable)
    ids = test_ids(limit)
    OUT.mkdir(parents=True, exist_ok=True)

    for i, n in enumerate(ids):
        wav = audio_for(n, surrounding)
        out = OUT / (f"sample_{n}_{surrounding}" + (f"_{tag}" if tag else ""))
        out.mkdir(parents=True, exist_ok=True)
        cmd = [py, str(FLOW), str(wav), "--asr-mode", "hybrid", "--out", str(out)]
        if notes_model:
            cmd += ["--notes-model", notes_model]
        if no_notes:
            cmd += ["--no-notes"]

        t0 = time.perf_counter()
        r = subprocess.run(cmd, cwd=str(ROOT / "scribe"), env=flow_env(indic_url, translate),
                           capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        wall = time.perf_counter() - t0
        (out / "run.log").write_text((r.stdout or "") + "\n--- stderr ---\n" + (r.stderr or ""),
                                     encoding="utf-8")
        status = "ok" if (out / "timings.json").exists() and r.returncode == 0 else "FAILED"
        print(f"  [{i + 1}/{len(ids)}] sample {n} {surrounding}: {status} in {wall:.1f} s "
              f"(exit {r.returncode})", flush=True)
        if status != "ok":
            print((r.stdout or "")[-600:], (r.stderr or "")[-600:], flush=True)


def score(tag=""):
    import sacrebleu

    rows = []
    for d in sorted(OUT.glob("sample_*_*")):
        if tag and not d.name.endswith("_" + tag):
            continue
        t = d / "timings.json"
        if not t.exists():
            continue
        m = re.match(r"sample_(\d+)_(.+)$", d.name)
        n, surr = int(m.group(1)), m.group(2)
        tim = json.loads(t.read_text(encoding="utf-8"))
        transcript = (d / "transcript.txt").read_text(encoding="utf-8") if (d / "transcript.txt").exists() else ""
        hyp_lines, tamil_turns, tamil_left = [], 0, 0
        for line in transcript.splitlines():
            mm = LINE.match(line.strip())
            if not mm:
                continue
            _, _, role, lang, text = mm.groups()
            if lang == "ta":
                tamil_turns += 1
                if re.search(r"[\u0B80-\u0BFF]", text):     # translation off/failed for this turn
                    tamil_left += 1
            if text.strip():
                hyp_lines.append(text.strip())
        hyp = " ".join(hyp_lines)
        ref = reference_english(n)

        note = (d / "note.md").read_text(encoding="utf-8") if (d / "note.md").exists() else ""
        gold = io.open(SCRIPTS / f"sample_{n}" / f"soap_{n}.txt", encoding="utf-8").read()

        rows.append({"sample": n, "surrounding": surr,
                     "audio_s": tim.get("audio_s"),
                     "flow_total_s": tim.get("flow_total_s"),
                     "rtf": tim.get("real_time_factor"),
                     "stages": tim.get("stages_s", {}),
                     "turns": tim.get("turns"),
                     "english_turns": tim.get("english_turns"),
                     "translated_turns": tim.get("translated_turns"),
                     "tamil_turns_left": tamil_left,
                     "tamil_turns": tamil_turns,
                     "hyp": hyp, "ref": ref, "note": note, "gold": gold,
                     "note_stats": tim.get("note_stats", {}),
                     "warnings": tim.get("warnings", [])})

    if not rows:
        raise SystemExit(f"nothing to score in {OUT}")

    # translation / transcript quality (consultation level)
    bleu = sacrebleu.corpus_bleu([r["hyp"] for r in rows], [[r["ref"] for r in rows]], tokenize="13a")
    chrf = sacrebleu.corpus_chrf([r["hyp"] for r in rows], [[r["ref"] for r in rows]], word_order=2)
    tot = hit = 0
    for r in rows:
        hw = norm_words(r["hyp"])
        ht = " " + " ".join(hw) + " "
        for it in critical_items(r["ref"]):
            tot += 1
            hit += has_item(it, hw, ht)

    notes = [note_score(r["note"], r["gold"], r["hyp"]) for r in rows] if any(r["note"] for r in rows) else []
    summary = {
        "consultations": len(rows),
        "audio_s_median": round(statistics.median(r["audio_s"] for r in rows), 1),
        "flow_total_s_median": round(statistics.median(r["flow_total_s"] for r in rows), 1),
        "rtf_median": round(statistics.median(r["rtf"] for r in rows), 3),
        "transcript_bleu_vs_reference_english": round(bleu.score, 2),
        "transcript_chrf": round(chrf.score, 2),
        "critical_fact_recall": round(100 * hit / max(1, tot), 2),
        "tamil_turns_left_untranslated": sum(r["tamil_turns_left"] for r in rows),
        "tamil_turns_total": sum(r["tamil_turns"] for r in rows),
        "notes": len(notes),
    }
    if notes:
        for k in ("rouge1", "rouge2", "rougeL", "unsupported_number_lines", "invented_dose"):
            summary[f"note_{k}"] = round(statistics.mean(x[k] for x in notes), 4)
        summary["note_dose_recall"] = round(
            100 * sum(x["dose_hit"] for x in notes) / max(1, sum(x["dose_ref"] for x in notes)), 2)
    stage_keys = sorted({k for r in rows for k in r["stages"]})
    summary["stage_medians_s"] = {k: round(statistics.median(
        [r["stages"].get(k, 0.0) for r in rows]), 2) for k in stage_keys}

    (OUT / (f"scorecard_{tag}.json" if tag else "scorecard.json")).write_text(
        json.dumps({"summary": summary, "runs": rows}, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = ["# End-to-end scorecard", "",
             f"{len(rows)} consultations, fine-tuned ASR + translation + note.", "",
             "| metric | value |", "|---|---:|"]
    for k, v in summary.items():
        if not isinstance(v, dict):
            lines.append(f"| {k} | {v} |")
    lines += ["", "## Median seconds per stage", "", "| stage | s |", "|---|---:|"]
    for k, v in summary["stage_medians_s"].items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## Per consultation", "",
              "| sample | surrounding | audio s | flow s | RTF | turns | ta turns left |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['sample']} | {r['surrounding']} | {r['audio_s']} | {r['flow_total_s']} | "
                     f"{r['rtf']} | {r['turns']} | {r['tamil_turns_left']} |")
    (OUT / (f"E2E_{tag}.md" if tag else "E2E.md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print(f"\nwrote {OUT / (f'E2E_{tag}.md' if tag else 'E2E.md')}")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="run", choices=["run", "score", "all"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--surrounding", default="realistic",
                    choices=["nc_mic", "clean_room", "realistic", "busy"])
    ap.add_argument("--indic-url", default=os.environ.get("FLOW2_INDIC_URL", "http://127.0.0.1:8077"))
    ap.add_argument("--translate", action="store_true", default=True)
    ap.add_argument("--no-translate", dest="translate", action="store_false")
    ap.add_argument("--notes-model", default=None)
    ap.add_argument("--no-notes", action="store_true")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--tag", default="", help="suffix for the output folders, so runs with different "
                                              "translators/number of consults do not overwrite each other")
    a = ap.parse_args()

    if a.stage in ("run", "all"):
        run(a.limit, a.surrounding, a.indic_url, a.translate, a.notes_model, a.no_notes, a.timeout, a.tag)
    if a.stage in ("score", "all"):
        score(a.tag)


if __name__ == "__main__":
    main()
