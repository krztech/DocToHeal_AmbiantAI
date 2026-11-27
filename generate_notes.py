"""
Generate the draft consultation note for stored test recordings and save it as notes.json next to each recording.

  python generate_notes.py <folder of recordings> [--combined all_notes.json] [--force]
  python generate_notes.py test_recordings

The note is written from result_snapshot.json (what the system heard and translated) with the same function the API
uses (scribe_core.draft_note_checked), so safeguards and wording match a live consultation. Needs Ollama running.
A recording that already has notes.json is skipped unless --force. Older hand-made note_*.txt files are kept as they
are and copied into notes.json under "previous_notes" so nothing is lost.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


def segments_for_note(snapshot):
    """Snapshot rows -> the segment shape english_text() expects."""
    return [{"start": s["start"], "end": s["end"], "role": s.get("role") or "Speaker",
             "text": s.get("original_text") or "", "english": s.get("english_text") or s.get("original_text") or ""}
            for s in snapshot.get("segments", []) if s.get("original_text")]


def build(d, sc, model):
    snap = json.loads((d / "result_snapshot.json").read_text(encoding="utf-8"))
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
    source, rows = "result_snapshot.json", segments_for_note(snap)
    replays = sorted((d / "replays").glob("*.json")) if (d / "replays").exists() else []
    if not rows and replays:                         # the live job failed; the newest replay has the transcript
        source = f"replays/{replays[-1].name}"
        rows = segments_for_note(json.loads(replays[-1].read_text(encoding="utf-8")))
    en = sc.english_text(rows)
    t0 = time.perf_counter()
    res = sc.draft_note_checked(en, model, source=sc.note_source(rows))
    return {
        "job": meta.get("job") or d.name, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source, "model": model, "seconds": round(time.perf_counter() - t0, 1),
        "languages": (meta.get("options") or {}).get("languages"),
        "transcript_english": en, "draft_note": res["note"], "draft_note_status": res["status"],
        "note_flags": res["flags"], "warnings": res["warnings"],
        "previous_notes": {p.stem: p.read_text(encoding="utf-8") for p in sorted(d.glob("note_*.txt"))},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--combined", help="also write every recording's notes into this one JSON file")
    ap.add_argument("--force", action="store_true", help="regenerate even when notes.json exists")
    a = ap.parse_args()
    import scribe_core as sc
    model = sc._env("OLLAMA_MODEL", sc.Config().ollama_model)
    root = Path(a.folder)
    allnotes = {}
    for d in sorted(p for p in root.iterdir() if p.is_dir() and (p / "result_snapshot.json").exists()):
        out = d / "notes.json"
        if out.exists() and not a.force:
            allnotes[d.name] = json.loads(out.read_text(encoding="utf-8"))
            print(f"{d.name[:8]}  already has notes.json, skipped")
            continue
        try:
            n = build(d, sc, model)
        except Exception as e:                       # one bad recording must not stop the rest
            print(f"{d.name[:8]}  FAILED: {e.__class__.__name__}: {str(e)[:200]}")
            continue
        out.write_text(json.dumps(n, ensure_ascii=False, indent=1), encoding="utf-8")
        allnotes[d.name] = n
        print(f"{d.name[:8]}  {n['draft_note_status']:<13} {n['seconds']}s  {len(n['draft_note'] or '')} chars")
    if a.combined:
        Path(a.combined).write_text(json.dumps(allnotes, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"combined file: {a.combined} ({len(allnotes)} recordings)")


if __name__ == "__main__":
    main()
