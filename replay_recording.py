"""
Run a stored test recording through the pipeline AGAIN, with the current code and any settings you override, and
compare it with what the live system produced. This is how a bad result is investigated and how a change is judged:
the same audio, before and after.

  python replay_recording.py <job id or folder>                       replay with the current .env
  python replay_recording.py <id> --env LID_EN_MIN_CONF=0.9 --env DIAR_MIN_SPEAKERS=1 --label old-lid
  python replay_recording.py <id> --note                              also write the draft note (needs Ollama)
  python replay_recording.py --list                                   recordings available

Recordings are stored by the API when a consultation is sent with test_store=true and test_consent=true.
--env KEY=VALUE sets an environment variable BEFORE the pipeline loads, so any setting in API.md can be tried
(ASR engine, language-ID thresholds, minimum speakers, translator, ...). Each replay is saved to
<recording>/replays/<time>_<label>.json so replays can be compared later; nothing else is changed or sent anywhere.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recording", nargs="?")
    ap.add_argument("--dir", default=os.environ.get("TEST_RECORDINGS_DIR", "test_recordings"))
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--label", default="replay")
    ap.add_argument("--note", action="store_true", help="also generate the draft note with Ollama")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    root = Path(a.dir)
    if a.list or not a.recording:
        for d in sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []:
            m = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
            ref = "reference.json" if (d / "reference.json").exists() else "no reference yet"
            print(f"{d.name}  {m.get('captured_at', '?')}  {m.get('options', {}).get('languages')}  {ref}  "
                  f"replays: {len(list((d / 'replays').glob('*.json'))) if (d / 'replays').exists() else 0}")
        return
    for kv in a.env:                                   # must happen before scribe_core is imported
        k, _, v = kv.partition("=")
        os.environ[k.strip()] = v.strip()
    d = Path(a.recording) if Path(a.recording).is_dir() else next(
        (p for p in root.iterdir() if p.is_dir() and p.name.startswith(a.recording)), None)
    if not d:
        sys.exit(f"No recording starting with '{a.recording}' in {root}. Use --list.")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    audio = d / meta["audio_file"]
    o = meta["options"]

    import scribe_core as sc
    import voiceprint
    cfg = sc.Config(shortlist=tuple(o["languages"]), engine=o["engine"], translate=o["translate"],
                    num_speakers=o.get("speakers") or None, doctor=o.get("doctor", "first"),
                    post_edit=o.get("post_edit", False))
    cfg.ollama_model = sc._env("OLLAMA_MODEL", cfg.ollama_model)      # same model name as the API (.env), case included
    if o.get("doctor_ref"):
        p = voiceprint.Store(os.environ.get("VOICE_DIR", "voice_data")).get(o["doctor_ref"])
        cfg.doctor_voice = p["embedding"] if p else None
        print(f"doctor print for {o['doctor_ref'][:8]}...: {'found' if p else 'NOT FOUND (roles fall back to the doctor rule)'}")
    sc.reset_timings()
    t0 = time.perf_counter()
    segs, transcript = sc.transcribe(str(audio), cfg)
    took = time.perf_counter() - t0
    voice = sc.get_voice_match()
    en = sc.english_text(segs)
    note, note_status = None, None
    if a.note:
        res = sc.draft_note_checked(en, cfg.ollama_model, source=sc.note_source(segs))        # same safeguards as the API
        note, note_status = res["note"], res["status"]
        for w in res["warnings"]:
            print("WARNING:", w)
    rows = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "speaker": s.get("spk"), "role": s.get("role"),
             "language": s.get("lang"), "language_confidence": s.get("lang_conf"), "original_text": s.get("text", ""),
             "normalized_text": s.get("text_norm", ""), "english_text": s.get("english") or s.get("text", ""),
             "drug_flags": s.get("drug_flags") or []} for s in segs if s.get("text")]
    out = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "label": a.label, "env": a.env,
           "seconds": round(took, 1), "timings": sc.get_timings(), "voice_match": {
               k: (round(v, 3) if isinstance(v, float) else v) for k, v in (voice or {}).items() if k != "scores"} | {
               "scores": {k: round(v, 3) for k, v in ((voice or {}).get("scores") or {}).items()}},
           "segments": rows, "draft_note": note, "draft_note_status": note_status}
    (d / "replays").mkdir(exist_ok=True)
    f = d / "replays" / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}_{a.label}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    live = json.loads((d / "result_snapshot.json").read_text(encoding="utf-8"))["segments"] if (d / "result_snapshot.json").exists() else []
    print(f"\nreplayed {d.name[:8]} ({len(rows)} segments, {took:.0f}s) with env {a.env or 'as in .env'}; saved {f.name}")
    print(f"voice match: {out['voice_match']}")
    print(f"speakers: {len({r['speaker'] for r in rows})}   roles: { {r['role'] for r in rows} }")
    print("\n--- replay (this run) ---")
    for r in rows:
        print(f"[{r['start']:6.1f}-{r['end']:6.1f}] {str(r['role']):8} {str(r['language']):3} {r['original_text'][:70]}")
        print(f"{'':27}EN: {r['english_text'][:90]}")
    if live:
        print("\n--- what the live system produced at the time ---")
        for r in live:
            print(f"[{r['start']:6.1f}-{r['end']:6.1f}] {str(r['role']):8} {str(r['language']):3} {(r['original_text'] or '')[:70]}")
    base = d / "baseline_script.txt"
    if base.exists():
        import re

        from eval_recordings import error_rates, norm
        old = " ".join(re.sub(r"^\s*(Doctor|Patient|Companion[^:]*|Third party[^:]*)\s*:\s*", "", ln)
                       for ln in base.read_text(encoding="utf-8").splitlines())
        new = " ".join(r["original_text"] for r in rows)
        er = error_rates([old], [new])
        roles_old = len(re.findall(r"(?m)^\s*Patient\s*:", base.read_text(encoding="utf-8")))
        roles_new = sum(1 for r in rows if r["role"] == "Patient")
        if er:
            print(f"\nvs the baseline script (the system's earlier output; NOT ground truth): the text differs by "
                  f"{er['wer'] * 100:.1f}% of words ({er['subs']} changed, {er['dels']} removed, {er['ins']} added); "
                  f"Patient lines {roles_old} before, {roles_new} now.")
    print("\nCompare roles and languages above; save a corrected reference.json to score WER/CER with eval_recordings.py.")


if __name__ == "__main__":
    main()
