"""
Phase 5 — consult-note A/B: qwen2.5:7b vs qwen3:14b, scored against the doctor-written
`soap_N.txt` for each consultation.

Input is the reference English transcript (`english_script_N.txt`, roles recast to
Doctor / Patient / Companion exactly as the pipeline labels them), so this measures the note
model alone. The end-to-end condition (ASR -> translation -> note) is scored in Phase 6.

Metrics, all per consultation then averaged:
  ROUGE-1 / ROUGE-2 / ROUGE-L F1   the project's established note metric (tracker T14/T15)
  critical-fact recall             numbers, drug/dose pairs, red-flag terms, negations from the
                                   doctor's own SOAP note that survive into the generated note
  unsupported numbers              might-have-been-invented numbers, via scribe/note_guard.py
  invented dose                    note_guard.invented_dose
  structure                        which required headings the note actually contains
  time                             wall clock and Ollama tokens/s

  .venv\\Scripts\\python.exe scribe\\flow_v2\\notes_ab.py --stage all --model Qwen2.5:7b --limit 20
"""
import argparse
import io
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scribe"))
sys.path.insert(0, str(ROOT / "scribe" / "flow_v2"))

import note_guard                                    # noqa: E402
from mt_ab import critical_items, has_item, norm_words   # noqa: E402

SCRIPTS = ROOT / "New_Script_Testing" / "New_Script_Testing"
OUT = ROOT / "New_Script_Testing" / "notes_ab"
SPLITS = ROOT / "New_Script_Testing" / "ft_manifests_v4" / "summary.json"
URL = "http://localhost:11434"

HEADINGS = ["chief complaint", "history", "examination", "assessment", "plan",
            "medicine", "unclear"]

from pipeline.notes import MAX_CHARS, NOTE_PROMPT, NOTE_PROMPT_STRICT   # shipped prompts, verbatim

PROMPTS = {"deploy": NOTE_PROMPT, "strict": NOTE_PROMPT_STRICT}


# ----------------------------------------------------------------------------- inputs

def transcript_for(n, mode):
    """Reference English transcript, roles recast to the pipeline's Doctor / Patient / Companion."""
    lines = []
    for raw in io.open(SCRIPTS / f"sample_{n}" / f"english_script_{n}.txt", encoding="utf-8").read().splitlines():
        if not raw.strip():
            continue
        label, _, text = raw.partition(":")
        label = label.strip()
        if label.lower().startswith("doctor"):
            role = "Doctor"
        elif label.lower() == "patient":
            role = "Patient"
        else:
            role = "Companion"
        lines.append(f"{role}: {text.strip()}")
    if mode == "timestamped":                        # what the deployed prompt actually receives
        lines = [f"[{i * 7 // 60:02d}:{i * 7 % 60:02d}] {l}" for i, l in enumerate(lines)]
    return "\n".join(lines)


def test_samples(limit=None):
    sp = json.load(io.open(SPLITS, encoding="utf-8"))["split"]
    ids = sorted(int(k) for k, v in sp.items() if v == "test")
    return ids[:limit] if limit else ids


# ----------------------------------------------------------------------------- run

def ask(prompt, transcript, model, temperature, num_ctx=8192, num_predict=1500):
    import requests
    extra = {"think": False} if model.lower().startswith("qwen3") and "instruct" not in model.lower() else {}
    t0 = time.time()
    r = requests.post(f"{URL}/api/chat", timeout=3600, json={
        **extra, "model": model, "stream": False, "keep_alive": "30m",
        "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict},
        "messages": [{"role": "user", "content": prompt + transcript[:MAX_CHARS]}]})
    r.raise_for_status()
    j = r.json()
    wall = time.time() - t0
    return j["message"]["content"].strip(), {
        "wall_s": round(wall, 2),
        "load_s": round(j.get("load_duration", 0) / 1e9, 2),
        "prompt_tokens": j.get("prompt_eval_count", 0),
        "output_tokens": j.get("eval_count", 0),
        "generate_s": round(j.get("eval_duration", 0) / 1e9, 2),
        "tokens_per_s": round(j.get("eval_count", 0) / max(1e-9, j.get("eval_duration", 0) / 1e9), 1),
    }


def run(split, model, prompt_name, limit, temperature, mode):
    import requests
    names = [m["name"] for m in requests.get(f"{URL}/api/tags", timeout=5).json()["models"]]
    if model not in names:
        raise SystemExit(f"Ollama does not have {model}; installed: {names}")

    ids = test_samples(limit) if split == "test" else None
    if ids is None:
        sp = json.load(io.open(SPLITS, encoding="utf-8"))["split"]
        ids = sorted(int(k) for k, v in sp.items() if v == split)
        if limit:
            ids = ids[:limit]

    prompt = PROMPTS[prompt_name]
    OUT.mkdir(parents=True, exist_ok=True)
    tag = f"{model.replace(':', '-').replace('.', '')}_{prompt_name}"
    rows = []
    for i, n in enumerate(ids):
        tr = transcript_for(n, mode)
        note, stats = ask(prompt, tr, model, temperature)
        gold = io.open(SCRIPTS / f"sample_{n}" / f"soap_{n}.txt", encoding="utf-8").read()
        rows.append({"sample": n, "model": model, "prompt": prompt_name, "mode": mode,
                     "transcript_words": len(tr.split()), "note": note, "gold": gold, **stats})
        print(f"  [{i + 1}/{len(ids)}] sample {n}: {stats['output_tokens']} tok, "
              f"{stats['wall_s']} s, {stats['tokens_per_s']} tok/s", flush=True)

    p = OUT / f"notes_{split}_{tag}.jsonl"
    with io.open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n{tag}: {len(rows)} notes, median {statistics.median(r['wall_s'] for r in rows):.1f} s/note -> {p}")
    return p


# ----------------------------------------------------------------------------- score

def rouge_n(hyp, ref, n):
    """Clipped ROUGE-N F1 (word level, lowercase)."""
    h, r = norm_words(hyp), norm_words(ref)
    if len(h) < n or len(r) < n:
        return 0.0
    from collections import Counter
    hg = Counter(tuple(h[i:i + n]) for i in range(len(h) - n + 1))
    rg = Counter(tuple(r[i:i + n]) for i in range(len(r) - n + 1))
    overlap = sum(min(c, rg[g]) for g, c in hg.items())
    p = overlap / max(1, sum(hg.values()))
    rc = overlap / max(1, sum(rg.values()))
    return 0.0 if p + rc == 0 else 2 * p * rc / (p + rc)


def rouge_l(hyp, ref):
    """ROUGE-L F1 via longest common subsequence (word level)."""
    h, r = norm_words(hyp), norm_words(ref)
    if not h or not r:
        return 0.0
    prev = [0] * (len(r) + 1)
    for i in range(1, len(h) + 1):
        cur = [0]
        for j in range(1, len(r) + 1):
            cur.append(prev[j - 1] + 1 if h[i - 1] == r[j - 1] else max(prev[j], cur[j - 1]))
        prev = cur
    lcs = prev[-1]
    p, rc = lcs / len(h), lcs / len(r)
    return 0.0 if p + rc == 0 else 2 * p * rc / (p + rc)


DOSE_RE = re.compile(
    r"\b([a-z][a-z\-]{2,20})\s+(\d+(?:\.\d+)?)\s*"
    r"(mg|milligrams?|mcg|micrograms?|g|grams?|ml|millilitres?|milliliters?|iu|units?)\b", re.I)
UNIT_CANON = {"mg": "mg", "milligram": "mg", "milligrams": "mg",
              "mcg": "mcg", "microgram": "mcg", "micrograms": "mcg",
              "g": "g", "gram": "g", "grams": "g",
              "ml": "ml", "millilitre": "ml", "millilitres": "ml",
              "milliliter": "ml", "milliliters": "ml",
              "iu": "iu", "unit": "unit", "units": "unit"}


def drug_doses(text):
    """(drug, dose, unit) triples with units canonicalised: '1 gram' == '1 g', '50 milligram' == '50 mg'."""
    out = set()
    for m in DOSE_RE.finditer(text):
        num = m.group(2)
        if "." in num:
            num = num.rstrip("0").rstrip(".")
        out.add((m.group(1).lower(), num, UNIT_CANON[m.group(3).lower()]))
    return out


def score_one(note, gold, transcript):
    hw = norm_words(note)
    ht = " " + " ".join(hw) + " "
    tot = hit = 0
    for it in critical_items(gold):
        tot += 1
        hit += has_item(it, hw, ht)
    ref_neg = any(i[0] == "neg" for i in critical_items(gold))
    hyp_neg = any(i[0] == "neg" for i in critical_items(note))

    gd, nd = drug_doses(gold), drug_doses(note)
    flags = note_guard.check(note, transcript, min_words=999)
    return {
        "rouge1": rouge_n(note, gold, 1),
        "rouge2": rouge_n(note, gold, 2),
        "rougeL": rouge_l(note, gold),
        "crit_total": tot,
        "crit_hit": hit,
        "dose_ref": len(gd),
        "dose_hit": len(gd & nd),
        "dose_spurious": len(nd - gd),
        "neg_flip": int(ref_neg != hyp_neg),
        "unsupported_number_lines": len(flags),
        "invented_dose": int(note_guard.invented_dose(note, transcript)),
        "invented_role": int(note_guard.invented_role(note, transcript)),
        "headings": sum(1 for h in HEADINGS if h in note.lower()),
        "words": len(hw),
    }


def score(split, tags=None):
    files = sorted(OUT.glob(f"notes_{split}_*.jsonl"))
    if tags:
        files = [f for f in files if any(t in f.stem for t in tags)]
    if not files:
        raise SystemExit(f"no note files for {split} in {OUT}")

    report = {}
    for f in files:
        tag = f.stem.replace(f"notes_{split}_", "")
        rows = [json.loads(l) for l in io.open(f, encoding="utf-8").read().splitlines() if l.strip()]
        per, gold_floor = [], []
        for r in rows:
            tr = transcript_for(r["sample"], r.get("mode", "timestamped"))
            per.append(score_one(r["note"], r["gold"], tr))
            gold_floor.append(score_one(r["gold"], r["gold"], tr))
        agg = {}
        for k in per[0]:
            vals = [p[k] for p in per]
            agg[k] = round(statistics.mean(vals), 4 if k in ("rouge1", "rouge2", "rougeL") else 2)
        agg["notes"] = len(rows)
        agg["sec_per_note"] = round(statistics.median(r["wall_s"] for r in rows), 1)
        agg["tokens_per_s"] = round(statistics.median(r["tokens_per_s"] for r in rows), 1)
        agg["output_tokens"] = round(statistics.median(r["output_tokens"] for r in rows))
        agg["critical_recall"] = round(100 * sum(p["crit_hit"] for p in per) / max(1, sum(p["crit_total"] for p in per)), 2)
        agg["dose_recall"] = round(100 * sum(p["dose_hit"] for p in per) / max(1, sum(p["dose_ref"] for p in per)), 2)
        # the same checker run on the doctor's own note: the floor of each grounding metric
        agg["_gold_floor"] = {
            "invented_dose": round(statistics.mean(g["invented_dose"] for g in gold_floor), 3),
            "invented_role": round(statistics.mean(g["invented_role"] for g in gold_floor), 3),
            "unsupported_number_lines": round(statistics.mean(g["unsupported_number_lines"] for g in gold_floor), 2),
            "spurious_doses": round(statistics.mean(g["dose_spurious"] for g in gold_floor), 2),
        }
        report[tag] = agg

    p = OUT / f"score_{split}.json"
    with io.open(p, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)

    tags_sorted = list(report)
    lines = [f"# Consult-note A/B — {split} split", "",
             "Input: reference English transcript, roles Doctor / Patient / Companion.",
             "Gold: the doctor-written `soap_N.txt`.", "",
             "| model | ROUGE-1 | ROUGE-2 | ROUGE-L | crit. recall | dose recall | spurious doses | "
             "unsupported-number lines | invented dose | invented role | neg. flips | headings | words | s/note | tok/s |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t in tags_sorted:
        r = report[t]
        lines.append(f"| {t} | {r['rouge1']:.3f} | {r['rouge2']:.3f} | {r['rougeL']:.3f} | "
                     f"{r['critical_recall']} | {r['dose_recall']} | {r['dose_spurious']} | "
                     f"{r['unsupported_number_lines']} | {r['invented_dose']} | {r['invented_role']} | "
                     f"{r['neg_flip']} | {r['headings']}/7 | {r['words']} | {r['sec_per_note']} | "
                     f"{r['tokens_per_s']} |")
    (OUT / f"NOTES_AB_{split}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("\nchecker floor (same checks on the doctor's own note, per model table):")
    for t in tags_sorted:
        print(f"  {t}: {json.dumps(report[t]['_gold_floor'])}")
    print(f"\nwrote {OUT / f'NOTES_AB_{split}.md'}")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["run", "score", "all"])
    ap.add_argument("--model", default="Qwen2.5:7b")
    ap.add_argument("--prompt", default="deploy", choices=list(PROMPTS))
    ap.add_argument("--split", default="test")
    ap.add_argument("--mode", default="timestamped", choices=["plain", "timestamped"])
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()

    if a.stage in ("run", "all"):
        run(a.split, a.model, a.prompt, a.limit, a.temperature, a.mode)
    if a.stage in ("score", "all"):
        score(a.split)


if __name__ == "__main__":
    main()
