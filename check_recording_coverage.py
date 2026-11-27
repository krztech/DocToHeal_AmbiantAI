"""
Is every consultation's audio actually being kept?  (needs TEST_CAPTURE_ALL=true on the server)

  python check_recording_coverage.py                 since the server last started with capture on
  python check_recording_coverage.py --since 2026-10-15T09:00:00Z

Reads api_data/audit.jsonl (which jobs were created / finished / deleted) and compares it with test_recordings/.
Reports: jobs with no stored audio, stored folders that are empty or damaged, disk used, and anything that needs a person.
Exit code 0 = all covered, 1 = something is missing. Prints only job ids (first 8 characters) and counts, no content.
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since")
    ap.add_argument("--data", default=os.environ.get("DATA_DIR", "api_data"))
    ap.add_argument("--dir", default=os.environ.get("TEST_RECORDINGS_DIR", "test_recordings"))
    a = ap.parse_args()
    ev = [json.loads(x) for x in (Path(a.data) / "audit.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    enabled = [e["ts"] for e in ev if e["event"] == "capture_all_enabled"]
    since = a.since or (enabled[-1] if enabled else None)
    if not since:
        raise SystemExit("The server has not logged 'capture_all_enabled': set TEST_CAPTURE_ALL=true in .env and "
                         "restart it, or pass --since.")
    since_dt = ts(since)
    created = {e["job"]: e["ts"] for e in ev if e["event"] == "created" and ts(e["ts"]) >= since_dt}
    finished = {e["job"]: e.get("status") for e in ev if e["event"] == "finished"}
    stored = {e["job"] for e in ev if e["event"] == "test_recording_stored"}
    root = Path(a.dir)
    on_disk = {d.name: d for d in root.iterdir() if d.is_dir()} if root.exists() else {}
    print(f"since {since}: {len(created)} consultations created")
    missing, damaged = [], []
    for job, when in created.items():
        d = on_disk.get(job)
        if not d:
            missing.append((job, when, finished.get(job, "never finished (deleted while queued, or the server stopped)")))
            continue
        meta = d / "meta.json"
        try:
            audio = d / json.loads(meta.read_text(encoding="utf-8"))["audio_file"]
            if not audio.exists() or audio.stat().st_size < 1000:
                damaged.append((job, "audio file missing or under 1 KB"))
        except Exception as e:
            damaged.append((job, f"meta.json unreadable ({e.__class__.__name__})"))
    ok = len(created) - len(missing) - len(damaged)
    print(f"  kept and readable : {ok}")
    print(f"  NOT kept          : {len(missing)}")
    for job, when, why in missing:
        print(f"      {job[:8]}  created {when[11:19]} UTC  status: {why}")
    print(f"  damaged           : {len(damaged)}")
    for job, why in damaged:
        print(f"      {job[:8]}  {why}")
    extra = [n for n in on_disk if n not in created]
    print(f"  older / imported recordings in the folder: {len(extra)}")
    size = sum(f.stat().st_size for f in root.rglob("*") if f.is_file()) if root.exists() else 0
    free = os.statvfs(root).f_bavail * os.statvfs(root).f_frsize if hasattr(os, "statvfs") else None
    print(f"  disk used by {root}: {size / 2**20:.1f} MB")
    if free is None:
        import shutil
        free = shutil.disk_usage(root if root.exists() else ".").free
    print(f"  free space on that disk: {free / 2**30:.1f} GB")
    print("\nRemember: these are real patient recordings kept without a per-patient consent flag. Keep the folder on an "
          "encrypted disk, restrict access, and delete recordings when testing ends.")
    raise SystemExit(1 if (missing or damaged) else 0)


if __name__ == "__main__":
    main()
