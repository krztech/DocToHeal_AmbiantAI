"""
Run the synthetic sample audio (made by tts_audio/generate_clinic.py) through the processing flow chosen in .env.

  AUDIO_SURROUNDING   which surrounding to use: clean_room | nc_mic | realistic | busy  (a comma list runs several; all = every one)
  SCRIBE_FLOW         old = current flow (run_local.py)   new = flow_v2 (run_flow_v2.py: Nemotron 3 -> Flex -> Qwen3)

  .venv\\Scripts\\python.exe scribe\\run_samples.py                       every sample, with the .env settings
  .venv\\Scripts\\python.exe scribe\\run_samples.py --samples 1 5 8        just these samples
  .venv\\Scripts\\python.exe scribe\\run_samples.py --surrounding nc_mic --flow new --notes   override .env for this run
  .venv\\Scripts\\python.exe scribe\\run_samples.py --dry-run             list what would run

Audio:   New_Script_Testing/audio/sample_<n>/synthetic_<n>_<voices>_<surrounding>.webm  (.wav with --wav)
Results: New_Script_Testing/results/<flow>/<surrounding>/sample_<n>/   (reference_transcript.txt is copied beside the output for scoring)
Each flow runs in its own interpreter (the old flow in the main .venv, flow_v2 in flow_v2/.venv), one job at a time, so only one
set of heavy models is on the GPU. The API itself still refuses SCRIBE_FLOW=new (see api.py): this runner is the way to run flow_v2.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import envfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SURROUNDINGS = ["clean_room", "nc_mic", "realistic", "busy"]
FLOW_PY = {"old": ROOT / ".venv" / "Scripts" / "python.exe", "new": HERE / "flow_v2" / ".venv" / "Scripts" / "python.exe"}


def chosen_surroundings(arg):
    val = arg or envfile.get("AUDIO_SURROUNDING", "all")
    names = [v for v in val.replace(" ", ",").split(",") if v]
    names = SURROUNDINGS if not names or "all" in names else names
    bad = [n for n in names if n not in SURROUNDINGS]
    if bad:
        sys.exit(f"AUDIO_SURROUNDING: unknown {bad}; use {SURROUNDINGS} or all")
    return names


def command(flow, audio, out, notes, model=None):
    py = str(FLOW_PY[flow])
    if flow == "new":
        cmd = [py, str(HERE / "flow_v2" / "run_flow_v2.py"), str(audio), "--out", str(out)]
        return cmd + ["--notes-model", model] if notes and model else cmd if notes else cmd + ["--no-notes"]
    cmd = [py, str(HERE / "run_local.py"), "--audio", str(audio), "--languages", "ta,en", "--out", str(out),
           "--notes", "ollama" if notes else "none"]
    return cmd + ["--model", model] if model else cmd


def main():
    envfile.load()
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, nargs="+", help="sample numbers (default all found)")
    ap.add_argument("--surrounding", help="override AUDIO_SURROUNDING")
    ap.add_argument("--flow", choices=["old", "new"], help="override SCRIBE_FLOW")
    ap.add_argument("--audio-root", default=str(ROOT / "New_Script_Testing" / "audio"))
    ap.add_argument("--results", default=str(ROOT / "New_Script_Testing" / "results"))
    ap.add_argument("--wav", action="store_true", help="use the .wav instead of the .webm (the app uploads webm)")
    ap.add_argument("--notes", action="store_true", help="also write the draft note (needs Ollama)")
    ap.add_argument("--notes-model", help="Ollama tag for the note (old flow default qwen2.5:7b; new flow: config.toml's 30B is not installed here, so pass qwen3:14b)")
    ap.add_argument("--force", action="store_true", help="rerun jobs whose result already exists")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    flow = (a.flow or envfile.get("SCRIBE_FLOW", "old")).strip().lower()
    if flow not in FLOW_PY:
        sys.exit(f"SCRIBE_FLOW must be old or new, not {flow!r}")
    if not FLOW_PY[flow].exists():
        sys.exit(f"missing interpreter for flow {flow}: {FLOW_PY[flow]}")
    surr = chosen_surroundings(a.surrounding)
    audio_root, results = Path(a.audio_root), Path(a.results)
    ext = ".wav" if a.wav else ".webm"
    samples = sorted(a.samples or [int(p.name.split("_")[1]) for p in audio_root.glob("sample_*") if p.is_dir()])
    print(f"flow={flow}  surroundings={surr}  samples={len(samples)}", flush=True)
    log = []
    for s in samples:
        for sv in surr:
            hits = sorted((audio_root / f"sample_{s}").glob(f"synthetic_{s}_*_{sv}{ext}"))
            if not hits:
                print(f"  sample {s} {sv}: no audio yet, skipped", flush=True)
                continue
            out = results / flow / sv / f"sample_{s}"
            if out.exists() and any(out.iterdir()) and not a.force:
                print(f"  sample {s} {sv}: result exists, skipped (--force to redo)", flush=True)
                continue
            if a.dry_run:
                print(f"  would run {hits[0].name} -> {out}")
                continue
            out.mkdir(parents=True, exist_ok=True)
            ref = audio_root / f"sample_{s}" / "reference_transcript.txt"
            if ref.exists():
                shutil.copy(ref, out / "reference_transcript.txt")
            t0 = time.time()
            with open(out / "run.log", "w", encoding="utf-8") as lf:               # full console output of this job, kept for the log
                r = subprocess.run(command(flow, hits[0], out, a.notes, a.notes_model), cwd=HERE, stdout=lf, stderr=subprocess.STDOUT,
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            log.append(dict(sample=s, surrounding=sv, flow=flow, audio=hits[0].name, exit=r.returncode, seconds=round(time.time() - t0, 1)))
            print(f"  sample {s} {sv}: exit {r.returncode} in {log[-1]['seconds']} s", flush=True)
    if log:
        results.mkdir(parents=True, exist_ok=True)
        (results / f"run_{flow}_{time.strftime('%Y%m%d_%H%M%S')}.json").write_text(json.dumps(log, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
