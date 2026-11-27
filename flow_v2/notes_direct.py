"""
Phase 7 — can the note be written straight from the Tamil transcript, without the translation stage?

The deployed path is  ASR -> translate every Tamil turn to English -> note. The shipped strict
prompt already says "It is mostly Tamil, with English medical words" and "Write the note in
English", so it is plausible the translation step is unnecessary. This feeds the **ASR source
text** (Tamil script for `ta` turns, English for `en` turns) to the same prompt and scores the
result exactly like Phase 5/6 (against the doctor's `soap_N.txt`; the English reference transcript
is used only for the note_guard grounding checks, so both paths are checked against the same text).

  .venv\\Scripts\\python.exe scribe\\flow_v2\\notes_direct.py --models qwen3:14b Qwen2.5:7b
  .venv\\Scripts\\python.exe scribe\\flow_v2\\notes_direct.py --score

Inputs are the Phase 6 segment dumps (`New_Script_Testing/e2e/sample_N_realistic/segments.json`),
so the ASR text is exactly what the pipeline heard. Runtime figures are note generation only
(Ollama, model kept warm inside the batch), not the whole flow.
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

import notes_ab                                     # noqa: E402
from pipeline.notes import MAX_CHARS, NOTE_PROMPT_STRICT   # noqa: E402

E2E = ROOT / "New_Script_Testing" / "e2e"
OUT = ROOT / "New_Script_Testing" / "notes_direct"
SCRIPTS = ROOT / "New_Script_Testing" / "New_Script_Testing"
URL = "http://localhost:11434"
SAMPLES = [9, 11, 26, 30, 45]

# Tamil input makes the model quote long stretches of the source under "Unclear in transcript",
# which is what pushed some notes to the 1,500-token cap. This variant caps that section without
# touching any of the grounding rules.
PROMPT_TIGHT = NOTE_PROMPT_STRICT.replace(
    "Write the note in English",
    "For \"Unclear in transcript\", list at most five items, each in a few English words; "
    "do not quote the Tamil transcript.\n\nWrite the note in English")
PROMPTS = {"strict": NOTE_PROMPT_STRICT, "tight": PROMPT_TIGHT}


def role_of(r):
    r = (r or "").strip()
    if r.lower().startswith("third") or r.lower().startswith("companion"):
        return "Companion"
    return r or "Unknown"


def tamil_transcript(n):
    """The deployed ASR source text, timestamped like the pipeline's transcript."""
    segs = json.loads((E2E / f"sample_{n}_realistic" / "segments.json").read_text(encoding="utf-8"))
    lines = []
    for s in segs:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        mm, ss = divmod(int(s.get("start") or 0), 60)
        lines.append(f"[{mm:02d}:{ss:02d}] {role_of(s.get('role'))}: {text}")
    return "\n".join(lines)


def ask(prompt, transcript, model, temperature=0.0, num_ctx=8192, num_predict=1500):
    import requests
    extra = {"think": False} if model.lower().startswith("qwen3") and "instruct" not in model.lower() else {}
    t0 = time.time()
    r = requests.post(f"{URL}/api/chat", timeout=3600, json={
        **extra, "model": model, "stream": False, "keep_alive": "30m",
        "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict},
        "messages": [{"role": "user", "content": prompt + transcript[:MAX_CHARS]}]})
    r.raise_for_status()
    j = r.json()
    return j["message"]["content"].strip(), {
        "wall_s": round(time.time() - t0, 2),
        "prompt_tokens": j.get("prompt_eval_count", 0),
        "output_tokens": j.get("eval_count", 0),
        "tokens_per_s": round(j.get("eval_count", 0) / max(1e-9, j.get("eval_duration", 0) / 1e9), 1),
    }


def run(models, prompt_name="strict"):
    prompt = PROMPTS[prompt_name]
    OUT.mkdir(parents=True, exist_ok=True)
    for model in models:
        rows = []
        for i, n in enumerate(SAMPLES):
            tr = tamil_transcript(n)
            note, stats = ask(prompt, tr, model)
            gold = io.open(SCRIPTS / f"sample_{n}" / f"soap_{n}.txt", encoding="utf-8").read()
            rows.append({"sample": n, "model": model, "prompt": prompt_name, "transcript_words": len(tr.split()),
                         "note": note, "gold": gold, **stats})
            print(f"  [{i + 1}/{len(SAMPLES)}] sample {n}: {stats['output_tokens']} tok, "
                  f"{stats['wall_s']} s, {stats['tokens_per_s']} tok/s", flush=True)
        tag = model.replace(":", "-").replace(".", "")
        if prompt_name != "strict":
            tag += f"-{prompt_name}"
        p = OUT / f"notes_direct_{tag}.jsonl"
        with io.open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{tag}: {len(rows)} notes, median {statistics.median(r['wall_s'] for r in rows):.1f} s/note -> {p}",
              flush=True)


def score():
    ref = {n: notes_ab.transcript_for(n, "timestamped") for n in SAMPLES}
    gold = {n: io.open(SCRIPTS / f"sample_{n}" / f"soap_{n}.txt", encoding="utf-8").read() for n in SAMPLES}
    table = {}
    for f in sorted(OUT.glob("notes_direct_*.jsonl")):
        rows = [json.loads(l) for l in io.open(f, encoding="utf-8").read().splitlines() if l.strip()]
        per = [notes_ab.score_one(r["note"], gold[r["sample"]], ref[r["sample"]]) for r in rows]
        agg = {k: round(statistics.mean(p[k] for p in per), 4 if k.startswith("rouge") else 2) for k in per[0]}
        agg["critical_recall"] = round(100 * sum(p["crit_hit"] for p in per) / max(1, sum(p["crit_total"] for p in per)), 2)
        agg["dose_recall"] = round(100 * sum(p["dose_hit"] for p in per) / max(1, sum(p["dose_ref"] for p in per)), 2)
        agg["sec_per_note"] = round(statistics.median(r["wall_s"] for r in rows), 1)
        agg["tokens_per_s"] = round(statistics.median(r["tokens_per_s"] for r in rows), 1)
        table[f.stem.replace("notes_direct_", "")] = agg

    cols = ["rouge1", "rouge2", "rougeL", "critical_recall", "dose_recall", "dose_spurious",
            "invented_dose", "unsupported_number_lines", "neg_flip", "headings", "words",
            "sec_per_note", "tokens_per_s"]
    lines = ["# Direct-from-Tamil notes (no translation stage)", "",
             f"{len(SAMPLES)} S1 test consultations, ASR source text, shipped strict prompt, "
             "gold = doctor's `soap_N.txt`.", "",
             "| input | model | " + " | ".join(cols) + " |",
             "|---|---|" + "---:|" * len(cols)]
    for tag, r in table.items():
        lines.append(f"| Tamil ASR | {tag} | " + " | ".join(str(r[c]) for c in cols) + " |")
    (OUT / "NOTES_DIRECT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "score_direct.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwrote {OUT / 'NOTES_DIRECT.md'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["qwen3:14b"])
    ap.add_argument("--prompt", default="strict", choices=list(PROMPTS))
    ap.add_argument("--score", action="store_true")
    a = ap.parse_args()
    if a.models:
        run(a.models, a.prompt)
    if a.score:
        score()


if __name__ == "__main__":
    main()
