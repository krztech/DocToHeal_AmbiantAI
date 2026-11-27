"""
Add recordings you already have (from the app, a phone, anywhere) to test_recordings/ so they can be replayed.

  python import_recording.py rec1.webm rec2.m4a --languages en,ta
  python import_recording.py rec1.webm --script rec1_generated.txt        attach the script the system produced earlier
  python import_recording.py rec1.webm --doctor-ref dr_<24 hex>           use that doctor's voice print when replaying

--script is stored as baseline_script.txt: the system's OWN earlier output. It is NOT ground truth, so it cannot say
whether the text is right; replay_recording.py uses it to show how much the output CHANGED between versions. For
accuracy a person who reads the language must correct reference.draft.json and save it as reference.json.
The audio is copied (never moved or altered). These are real patient recordings: only import ones that were recorded
with consent for testing, and keep this folder on an encrypted disk.
"""
import argparse
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

ALLOWED = {".wav", ".flac", ".ogg", ".mp3", ".m4a", ".webm", ".opus"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--dir", default=os.environ.get("TEST_RECORDINGS_DIR", "test_recordings"))
    ap.add_argument("--languages", default="en,ta")
    ap.add_argument("--engine", default="indic")
    ap.add_argument("--script", help="text file with the script the system generated for this recording (one file only)")
    ap.add_argument("--doctor-ref")
    a = ap.parse_args()
    if a.script and len(a.files) != 1:
        raise SystemExit("--script belongs to ONE recording; import them one at a time with their own --script.")
    for f in a.files:
        src = Path(f)
        if src.suffix.lower() not in ALLOWED or not src.is_file():
            raise SystemExit(f"{f}: not an audio file I can use (allowed: {sorted(ALLOWED)})")
        rid = uuid.uuid4().hex
        d = Path(a.dir) / rid
        d.mkdir(parents=True)
        name = f"audio{src.suffix.lower()}"
        shutil.copy2(src, d / name)
        (d / "meta.json").write_text(json.dumps({
            "job": rid, "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "audio_file": name,
            "patient_ref": "imported", "test_consent": "imported", "status": "imported", "source_file": src.name,
            "options": {"languages": a.languages.split(","), "engine": a.engine, "speakers": 0, "doctor": "first",
                        "doctor_ref": a.doctor_ref, "translate": True, "notes": False, "post_edit": False}},
            ensure_ascii=False), encoding="utf-8")
        (d / "result_snapshot.json").write_text(json.dumps({"segments": [], "warnings": []}), encoding="utf-8")
        draft = {"verified": False, "note": "Listen, correct every text and role, then save as reference.json.",
                 "segments": [], "drugs": [], "expected_flags": []}
        if a.script:
            shutil.copy2(a.script, d / "baseline_script.txt")
            draft["baseline_script_lines"] = [ln.strip() for ln in Path(a.script).read_text(encoding="utf-8").splitlines() if ln.strip()]
        (d / "reference.draft.json").write_text(json.dumps(draft, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"imported {src.name} -> {rid[:8]}  ({src.stat().st_size // 1024} KB){'  with baseline script' if a.script else ''}")


if __name__ == "__main__":
    main()
