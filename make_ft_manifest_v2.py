"""
Fine-tuning set v2: per-turn 16 kHz mono clips cut from every surrounding of the 65 new consultations (samples 29..93, OpenSLR 65
cloned voices), plus NeMo manifests in New_Script_Testing/ft_manifests_v2/.

Splits hold out whole things (a consultation never appears in two sets):
  test_unseen_patient : every consultation whose patient voice is patient_9_male or patient_2_female (voices never trained on)
  test_unseen_script  : 6 consultations with seen voices (33, 44, 55, 66, 77, 88)
  dev                 : 4 consultations with seen voices (36, 47, 58, 69), for early checks
  train               : the other consultations, surroundings clean_room + nc_mic + realistic
  the surrounding `busy` is never in train or dev, so busy rows of the test sets show transfer to an unseen surrounding.
Optionally (--with-old) the earlier pilot train rows (scripts 1..21, 2 voices) are appended to train.
Only roles `doctor` and `patient` are used. The reference is the script text (`text`), not a normalised or spelling-folded form.

  scribe\\ft\\.venv_nemo\\Scripts\\python.exe scribe\\make_ft_manifest_v2.py [--with-old]
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "New_Script_Testing" / "New_Script_Testing"
CLIPS = ROOT / "scribe" / "ft" / "data2"
OUT = ROOT / "New_Script_Testing" / "ft_manifests_v2"
OLD_TRAIN = ROOT / "New_Script_Testing" / "ft_manifests" / "train.jsonl"
TRAIN_SURR = {"clean_room", "nc_mic", "realistic"}
HELD_PATIENTS = {"openslr65_patient_9_male", "openslr65_patient_2_female"}
TEST_SCRIPTS, DEV_SCRIPTS = {33, 44, 55, 66, 77, 88}, {36, 47, 58, 69}
SR = 16000


def load16k(path):
    x, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != SR:
        g = np.gcd(sr, SR)
        x = resample_poly(x, SR // g, sr // g).astype("float32")
    return x


def cut_sample(n):
    # Audio is in New_Script_Testing/New_Script_Testing/sample_{n}/ (note: double nested)
    d = Path(f"{SRC}/sample_{n}")
    subdirs = list(d.glob("*"))
    synthetic_dir = [s for s in subdirs if "synthetic" in s.name.lower()][0] if any("synthetic" in s.name.lower() for s in subdirs) else None
    if synthetic_dir is None:
        print(f"  WARN: No synthetic dir found for sample {n}", flush=True)
        return [], None

    man = json.loads((synthetic_dir / "manifest.json").read_text(encoding="utf-8"))

    # Get audio files from within synthetic directory - they're named like synthetic_{n}_md_mp_{surrounding}.wav
    all_wavs = [p for p in synthetic_dir.glob("*.wav")] if any(synthetic_dir.glob("*.wav")) else []
    surr_to_file = {}  # profile -> first audio file found

    for wav_file in all_wavs:
        name = wav_file.stem
        # Extract surrounding from end of filename - format is synthetic_{n}_md_mp_{surrounding}
        # e.g., synthetic_100_md_mp_busy -> surroundings = ["busy"] after rsplit by last "_"
        parts = name.rsplit("_", 1)
        if len(parts) == 2:
            candidate_surr = parts[1]
            # Map to canonical names
            surr_map = {"nc_mic": "nc_mic", "clean_room": "clean_room", "realistic": "realistic", "busy": "busy"}
            if candidate_surr in surr_map:
                surr = surr_map[candidate_surr]
                if surr not in surr_to_file:
                    surr_to_file[surr] = wav_file

    rows = []
    for run in man["runs"]:
        surr = run["profile"]
        x = load16k(next(surr_to_file.get(run["profile"], None)))
        for i, t in enumerate(run["turns"]):
            if t["speaker"] not in ("doctor", "patient"):
                continue
            dur = t["end"] - t["start"]
            text = (t.get("tts") or t.get("text") or "").strip()
            if not text or dur < 0.4 or dur > 30:
                continue
            clip = CLIPS / surr / f"sample_{n}" / f"turn_{i:02d}.wav"
            clip.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(clip), x[int(t["start"] * SR):int(t["end"] * SR)], SR)
            rows.append({"audio_filepath": str(clip), "duration": round(dur, 2), "text": text,
                         "voice": man["voices"][t["speaker"]], "role": t["speaker"], "lang": "ta", "consultation": f"sample_{n}",
                         "surrounding": surr, "synthetic": True, "patient_voice": man["voices"]["patient"]})
    return rows, man["voices"]["patient"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    groups = {"train": [], "dev": [], "test_unseen_patient": [], "test_unseen_script": []}
    split = {}
    for n in range(29, 94):
        rows, pat = cut_sample(n)
        if pat in HELD_PATIENTS:
            g = "test_unseen_patient"
        elif n in TEST_SCRIPTS:
            g = "test_unseen_script"
        elif n in DEV_SCRIPTS:
            g = "dev"
        else:
            g = "train"
        split[n] = g
        for r in rows:
            if g in ("train", "dev") and r["surrounding"] not in TRAIN_SURR:
                continue
            groups[g].append(r)
        print("cut", n, g, flush=True)
    if "--with-old" in sys.argv:
        groups["train"] += [json.loads(l) for l in OLD_TRAIN.read_text(encoding="utf-8").splitlines() if l.strip()]
    summary = {"split": split}
    for name, rows in groups.items():
        (OUT / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        by = {}
        for r in rows:
            by[r["surrounding"]] = by.get(r["surrounding"], 0) + r["duration"]
        summary[name] = {"clips": len(rows), "hours": round(sum(r["duration"] for r in rows) / 3600, 2),
                         "hours_by_surrounding": {k: round(v / 3600, 2) for k, v in by.items()},
                         "consultations": len({r["consultation"] for r in rows}), "voices": len({r["voice"] for r in rows})}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "split"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
