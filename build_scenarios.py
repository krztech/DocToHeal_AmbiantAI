"""
Make one scenario file per stored recording for stage_check.py, and optionally run them all.

  python build_scenarios.py                 write scenarios/<id>.json from test_recordings/*/reference.draft.json
  python build_scenarios.py --run           also run stage_check.py on each and write metrics/stage_summary.md

A scenario starts UNVERIFIED (verified=false): its text is the system's own output, so text stages are not scored.
A person who reads Tamil corrects "text", "english", "role", "start", "end" (and fills "drugs", "note_must"), then sets
"verified": true. An existing scenario is never overwritten (your corrections are safe); use --force to regenerate.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

CHECKLIST = [
    "Listen to the audio and fix every segment: 'text' = what was really said (Tamil script, English words as spoken),",
    "'english' = a correct English version, 'role' = Doctor / Patient / Companion / Third party.",
    "Fix 'start' / 'end' if a segment is cut wrongly or two speakers are merged; add missing speech, delete noise.",
    "Fill expect.drugs (name + dose really said) and expect.note_must (regex of facts the note must contain).",
    "Set expect.speakers to the true number of voices. Then set verified to true.",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="test_recordings")
    ap.add_argument("--out", default="scenarios")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    made, rows = 0, []
    for d in sorted(p for p in Path(a.dir).iterdir() if p.is_dir()):
        draft, snap = d / "reference.draft.json", d / "result_snapshot.json"
        if not draft.exists() or not snap.exists():
            continue
        sf = out / f"{d.name[:8]}.json"
        if not sf.exists() or a.force:
            ref = json.loads(draft.read_text(encoding="utf-8"))
            segs = ref["segments"]
            sc = {"name": f"recording {d.name[:8]}", "recording": str(d), "verified": False,
                  "review_checklist": CHECKLIST, "segments": segs,
                  "expect": {"speakers": len({s["role"] for s in segs if s.get("role") in ("Doctor", "Patient")}) or 2,
                             "min_role_accuracy": 0.9, "min_lang_accuracy": 0.9, "max_wer_original": 0.35,
                             "max_wer_english": 0.45, "drugs": [], "flags": [], "note_status": "ok",
                             "note_must": [], "note_must_not": []}}
            sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
            made += 1
        if a.run:
            rep = Path("metrics") / "stage_reports" / d.name[:8]
            r = subprocess.run([sys.executable, "stage_check.py", "--expect", str(sf), "--result", str(snap),
                                "--out", str(rep)], capture_output=True, text=True, encoding="utf-8")
            res = json.loads(Path(str(rep) + ".json").read_text(encoding="utf-8")) if Path(str(rep) + ".json").exists() else []
            ver = json.loads(sf.read_text(encoding="utf-8")).get("verified")
            rows.append((d.name[:8], ver, {x["stage"]: x["status"] for x in res}, r.returncode))
    print(f"{made} scenario file(s) written to {out}/")
    if a.run and rows:
        stages = [s for s in rows[0][2]]
        stages = [s for s in stages if s != "Timings"]
        md = ["# Stage summary (all recordings)", "",
              "PASS / FAIL = scored; skip = no verified reference; info = no pass mark.", "",
              "| Recording | Verified | " + " | ".join(s for s in stages) + " |",
              "|---|---|" + "---|" * len(stages)]
        for rid, ver, st, _ in rows:
            md.append(f"| {rid} | {'yes' if ver else 'no'} | " + " | ".join(st.get(s, "-") for s in stages) + " |")
        Path("metrics/stage_summary.md").write_text("\n".join(md), encoding="utf-8")
        print("\n".join(md))


if __name__ == "__main__":
    main()
