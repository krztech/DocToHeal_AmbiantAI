"""
Build the fine-tuning pilot data: per-turn 16 kHz mono clips cut from every surrounding of the synthetic samples, plus NeMo manifests.

PILOT DESIGN (synthetic audio, 4 cloned voices): the claim to test is "fine-tuning lowers WER on voices, scripts and a surrounding
the model never trained on". So the splits hold out whole things:
  train : doctor_female + patient_female voices, scripts 1..21, surroundings clean_room + nc_mic + realistic
  dev   : same voices and surroundings, scripts 22..24 (early stopping)
  test_* (never trained or tuned on), all scripts 25..27 unless noted, every surrounding:
     test_unseen_voice   doctor_male + patient_male voices
     test_seen_voice     doctor_female + patient_female voices (unseen script)
  and the surrounding `busy` is never in train or dev, so busy rows of the test sets show transfer to an unseen surrounding.
Only roles `doctor` and `patient` are used (the nurse and relatives are background in the full recordings; their words stay inside
the clip when they overlap, which is realistic).
The text is the spoken text (`tts`); spelling/normalisation policy (FINE_TUNING_PLAN.md 3.5) is NOT applied yet.
SMOKE/PILOT ONLY: 4 voices, one TTS engine; a gain here is a direction, not a result to quote.

  .venv\\Scripts\\python.exe scribe\\make_ft_manifest.py
Output: scribe/ft/data/<surrounding>/sample_N/turn_II.wav and New_Script_Testing/ft_manifests/{train,dev,test_unseen_voice,test_seen_voice}.jsonl + summary.json
"""
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "New_Script_Testing" / "audio"
CLIPS = ROOT / "scribe" / "ft" / "data"
OUT = ROOT / "New_Script_Testing" / "ft_manifests"
SURROUNDINGS = ["clean_room", "nc_mic", "realistic", "busy"]
TRAIN_SURR = {"clean_room", "nc_mic", "realistic"}
TRAIN_SCRIPTS, DEV_SCRIPTS, TEST_SCRIPTS = range(1, 22), range(22, 25), range(25, 28)
FEMALE = {"doctor_female", "patient_female"}
MALE = {"doctor_male", "patient_male"}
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
    d = AUDIO / f"sample_{n}"
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for run in man["runs"]:
        surr = run["profile"]
        wav = next(d.glob(f"*_{surr}.wav"))
        x = load16k(wav)
        for i, t in enumerate(run["turns"]):
            if t["speaker"] not in ("doctor", "patient"):
                continue
            dur = t["end"] - t["start"]
            text = (t.get("tts") or t.get("text") or "").strip()
            if not text or dur < 0.4 or dur > 30:    # DASHA: drop under 0.4 s; segments at most 30 s
                continue
            clip = CLIPS / surr / f"sample_{n}" / f"turn_{i:02d}.wav"
            clip.parent.mkdir(parents=True, exist_ok=True)
            if not clip.exists():
                sf.write(str(clip), x[int(t["start"] * SR):int(t["end"] * SR)], SR)
            rows.append({"audio_filepath": str(clip), "duration": round(dur, 2), "text": text,
                         "voice": man["voices"][t["speaker"]], "role": t["speaker"], "lang": "ta", "consultation": f"sample_{n}",
                         "surrounding": surr, "synthetic": True})
    return rows


def main():
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 2 and sys.argv[1] == "--extra":      # extra test sets, e.g. --extra 28: every surrounding, every doctor/patient turn
        n = int(sys.argv[2])
        rows = cut_sample(n)
        (OUT / f"test_sample{n}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        print(f"test_sample{n}: {len(rows)} clips, {sum(r['duration'] for r in rows) / 3600:.2f} h, voices {sorted({r['voice'] for r in rows})}")
        return
    groups = {"train": [], "dev": [], "test_unseen_voice": [], "test_seen_voice": []}
    for n in list(TRAIN_SCRIPTS) + list(DEV_SCRIPTS) + list(TEST_SCRIPTS):
        for r in cut_sample(n):
            if n in TRAIN_SCRIPTS and r["voice"] in FEMALE and r["surrounding"] in TRAIN_SURR:
                groups["train"].append(r)
            elif n in DEV_SCRIPTS and r["voice"] in FEMALE and r["surrounding"] in TRAIN_SURR:
                groups["dev"].append(r)
            elif n in TEST_SCRIPTS:
                groups["test_unseen_voice" if r["voice"] in MALE else "test_seen_voice"].append(r)
        print("cut sample", n, flush=True)
    summary = {}
    for name, rows in groups.items():
        (OUT / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        by = {}
        for r in rows:
            by.setdefault(r["surrounding"], 0)
            by[r["surrounding"]] += r["duration"]
        summary[name] = {"turns": len(rows), "hours": round(sum(r["duration"] for r in rows) / 3600, 2),
                         "hours_by_surrounding": {k: round(v / 3600, 2) for k, v in by.items()},
                         "voices": sorted({r["voice"] for r in rows})}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
