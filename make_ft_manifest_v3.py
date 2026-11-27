"""
Fine-tuning set v3 (Nov 5 2026): adds the 200 new consultations (samples 95..294, 31 distinct cloned voices) to the v2 set.

Uses an **80/20 split by total audio duration**: approximately 80% of all audio clips train, 20% is held out for validation.
This ensures robust WER estimates on unseen data without overfitting.

  scribe\\ft\\.venv_nemo\\Scripts\\python.exe scribe\\make_ft_manifest_v3.py [--with-v2]
"""
import json
import sys
from pathlib import Path

import make_ft_manifest_v2 as v2

ROOT = v2.ROOT
V2 = ROOT / "New_Script_Testing" / "ft_manifests_v2"
OUT = ROOT / "New_Script_Testing" / "ft_manifests_v3"


def read(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # Collect all new sample rows first - audio is in New_Script_Testing/New_Script_Testing/
    new_rows = []
    durations_by_sample = {}  # sample -> total duration across surroundings
    for n in range(95, 294):  # 200 samples
        rows, pat = v2.cut_sample(n)
        dur_sum = sum(r["duration"] for r in rows)
        durations_by_sample[n] = dur_sum
        new_rows.extend(rows)

    # Compute overall split point: 80% of total duration
    total_dur = sum(durations_by_sample.values())
    train_cutoff = 0.8 * total_dur
    print(f"Total audio clips in samples 95-294: {len(new_rows)}", flush=True)
    print(f"Total duration: {total_dur:.1f}s, train cutoff: {train_cutoff:.1f}s (80%)", flush=True)

    # Assign rows to train/val based on cumulative duration threshold
    train_rows = []
    val_rows = []
    cum_dur = 0.0
    for r in new_rows:
        cum_dur += r["duration"]
        if cum_dur <= train_cutoff:
            train_rows.append(r)
        else:
            val_rows.append(r)

    # Now add v2 splits for cross-validation (optional, can disable with --no-v2)
    v2_dev = read(V2 / "dev.jsonl")
    v2_unseen_patient = read(V2 / "test_unseen_patient.jsonl")
    v2_unseen_script = read(V2 / "test_unseen_script.jsonl")

    if "--with-v2" in sys.argv:
        # Append v2 dev/unseen sets to new val (for cross-validation)
        for r in v2_dev + v2_unseen_patient + v2_unseen_script:
            val_rows.append(r)
    else:
        print("--no-v2: using only the 80/20 split", flush=True)

    # Separate surrounding from sample for reporting
    summary = {"train": {"clips": 0, "hours": 0.0, "surroundings": {}},
               "val": {"clips": 0, "hours": 0.0, "surroundings": {}}}

    # Build JSONL files and compute summaries
    (OUT / "train.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in train_rows) + "\n", encoding="utf-8")
    (OUT / "val.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in val_rows) + "\n", encoding="utf-8")

    by = {"train": {}, "val": {}}
    for name in ("train", "val"):
        if "--with-v2" in sys.argv:
            for r in read(V2 / f"{name}.jsonl"):
                by[name][r["surrounding"]] = by[name].get(r["surrounding"], 0) + r["duration"]
        else:
            for r in rows if name == "train" else val_rows:
                by[name][r["surrounding"]] = by[name].get(r["surrounding"], 0) + r["duration"]

    total_hours_by_surr = {"train": {}, "val": {}}
    for name in ("train", "val"):
        by_surr = by[name]
        hours = sum(by_surr.values()) / 3600
        summary[name]["hours"] = round(hours, 2)
        summary[name]["clips"] = len(by_surr)
        total_hours_by_surr[name] = {k: round(v/3600, 2) for k, v in by_surr.items()}

    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

