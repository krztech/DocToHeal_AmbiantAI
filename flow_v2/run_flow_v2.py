"""
Flow v2, one audio file in, transcript + note + timings out. The existing flow is not touched or imported (only the small,
dependency-free speakers.py is read, so Doctor / Patient / Companion / walk-in labels follow the same rule as today).

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\run_flow_v2.py <audio> [--asr-mode hybrid|flex] [--denoise] [--no-notes] [--notes-model TAG] [--runs N] [--out DIR]

Settings come from config.toml and the FLOW2_* variables in scribe/.env (settings.py lists them all); the options above override them.

ASR mode "hybrid" (default):
  load audio -> (denoise) -> diarization (Nemotron 3) -> Flex on every turn (Tamil forced; English stays in Latin letters)
  -> [second process, main environment: hybrid_b.py] roles -> routing (turn with >= 70% Latin words = English, keeps Flex's text)
  -> IndicConformer on every other turn -> note (Ollama; strict prompt + number guard)
ASR mode "flex": Flex alone on every turn -> roles -> note (the first version of flow v2).
The hybrid needs two Python environments (IndicConformer cannot load in this one), hence the second process; the GPU is freed between them.

FLOW2_STREAM=1 (hybrid only): the recording is cut inside pauses, each chunk is transcribed as it closes
(stream_a.py), then the full-recording diarization puts the chunk texts on the turns. The second stage then
translates and writes the note exactly as before. Default 0 leaves the batch flow unchanged.

Output in the --out folder (default flow_v2/output/<audio name>_<time>/):
  transcript.txt  segments.json (with flex_text and latin_frac per turn)  note.md  timings.json  a.json / b.json (hybrid hand-off files)
"""
import argparse
import gc
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))                 # only for speakers.py (pure Python, read-only use)

from pipeline import audio as A, diarize as D, notes as N, timing, transcribe as T
import settings
import speakers

SR = A.SR
_M = {"diar": None, "asr": None}


def ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def release_gpu():
    for k in ("diar", "asr"):
        if _M[k] is not None:
            _M[k].release()
            _M[k] = None
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def latin_share(text):
    import re
    words = (text or "").split()
    return round(sum(bool(re.search("[A-Za-z]", w)) for w in words) / len(words), 3) if words else 0.0


def _hybrid_b(out, cfg, want_note, notes_model, dur, warnings, loads, stream_meta=None):
    """Second stage (main environment): roles -> routing/Indic -> translation -> note -> repair."""
    out.mkdir(parents=True, exist_ok=True)
    release_gpu()                                            # Nemotron and Flex out of the GPU before IndicConformer and the note model load
    t0 = time.perf_counter()
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if notes_model:
        env["FLOW2_NOTE_MODEL"] = notes_model
    env["FLOW2_NOTES"] = "true" if want_note else "false"
    if stream_meta is not None:                              # the streaming first stage already wrote the final text
        env["FLOW2_STREAM_ASR_DONE"] = "1"
    r = subprocess.run([cfg["main_python"], str(HERE / "hybrid_b.py"), str(out)], env=env)
    wall_b = time.perf_counter() - t0
    if r.returncode != 0 or not (out / "b.json").exists():
        raise RuntimeError(f"hybrid second stage failed (exit {r.returncode}); see the console output above")
    b = json.loads((out / "b.json").read_text(encoding="utf-8"))
    stages = timing.snapshot()
    stages.update({k: v for k, v in b["stages_s"].items()})
    loads.update(b["model_loads_s"])
    total = sum(v for k, v in stages.items() if not k.startswith(" ") and k != "note (Ollama, wall)") + b["stages_s"].get("note (Ollama, wall)", 0.0)
    stages["second process wall incl. imports and model loads"] = round(wall_b, 3)
    extra = {"note_stats": b["note_stats"], "note_flags": b["flags"], "english_turns": b["english_turns"],
             "translated_turns": b.get("translated_turns"), "turns": b["turns"],
             "tamil_speech_s": b["tamil_speech_s"], "doctor_rule": b["doctor_rule"], "voice_match": b["voice_match"]}
    if stream_meta is not None:
        extra["stream"] = stream_meta
    return {"segments": b["segments"], "transcript": b["transcript"], "note": b["note"], "warnings": warnings + b["warnings"],
            "extra": extra,
            "timings": {"audio_s": round(dur, 1), "stages_s": stages, "flow_total_s": round(total, 2),
                        "real_time_factor": round(total / dur, 3), "model_loads_s": loads}}


def run(path, cfg, out, denoise, want_note, notes_model):
    timing.reset()
    loads = {}
    warnings = []
    N.unload(notes_model or cfg["notes"]["model"])               # Nemotron and Flex need the card; a note model from an earlier job must not hold it
    hybrid = cfg["asr"]["mode"] == "hybrid"

    with timing.stage("load audio"):
        audio = A.load_audio(path, cfg["audio"]["max_minutes"], cfg["audio"]["normalize_level"])
    dur = len(audio) / SR

    if denoise:
        from pipeline import denoise as DN
        with timing.stage("denoise (DeepFilterNet)"):
            audio, why = DN.denoise(audio)
        if why:
            warnings.append(why)

    if cfg["stream"]["enabled"]:
        if not hybrid:
            raise SystemExit("FLOW2_STREAM=1 needs FLOW2_ASR_MODE=hybrid (it routes Tamil chunks to FLOW2_INDIC_URL)")
        import stream_a
        sres = stream_a.run(audio, path, cfg, out, warnings)
        return _hybrid_b(out, cfg, want_note, notes_model, dur, warnings, sres["loads"], sres["stream"])

    if _M["diar"] is None:
        import torch  # noqa: F401  (before onnxruntime, see transcribe.py)
        _M["diar"] = D.Diarizer(cfg["diarization"]["repo"])
        loads["diarization model"] = round(_M["diar"].load_s, 2)
    with timing.stage("diarization (Nemotron 3)"):
        segs = D.clean(_M["diar"].raw(audio), cfg["diarization"]["min_segment_s"], cfg["diarization"]["merge_gap_s"])
    if not segs:
        raise RuntimeError("Diarization found no speech in this recording.")

    if _M["asr"] is None:
        c = cfg["transcribe"]
        _M["asr"] = T.Flex(HERE / c["model_dir"], HERE / c["archive"], c["precision"], c["provider"], c["mode"],
                           c["languages"], c["max_chunk_s"], c["max_new_tokens"])
        loads["Flex model"] = round(_M["asr"].load_s, 2)
        if _M["asr"].provider != c["provider"]:
            warnings.append(f"ASR ran on {_M['asr'].provider}, not {c['provider']}")
    with timing.stage("transcription (Flex ONNX)" + (", every turn" if hybrid else "")):
        _M["asr"].transcribe(audio, segs)

    if hybrid:
        for s in segs:                                           # hand-off to the second process (main environment)
            s["flex_text"] = s.pop("text", "")
            s["latin_frac"] = latin_share(s["flex_text"])
            s.pop("lang", None)
        out.mkdir(parents=True, exist_ok=True)
        (out / "a.json").write_text(json.dumps({"audio_path": str(Path(path).resolve()), "audio_s": round(dur, 2), "segments": segs},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
        return _hybrid_b(out, cfg, want_note, notes_model, dur, warnings, loads)

    with timing.stage("roles (speakers.py)"):
        doc = cfg["diarization"]["doctor"]
        speakers.assign_roles(segs, doc if doc == "first" else int(doc))

    lines = []
    for s in segs:
        if not (s.get("text") or "").strip():
            continue
        tag = f"{s['role']} ({s['lang']})"
        if s.get("aside"):
            tag += f" [interruption {s['aside']}]"
        lines.append(f"[{ts(s['start'])}] {tag}: {s['text']}")
    transcript = "\n".join(lines)

    note, extra = None, {}
    if want_note:
        nc = cfg["notes"]
        model = notes_model or nc["model"]
        if nc["release_gpu_first"]:
            release_gpu()
        try:
            N.ready(model)
            with timing.stage("note (Ollama, wall)"):
                if nc["prompt"] == "plain":
                    note = N.write_note(transcript, model, nc["temperature"], nc["num_ctx"], nc["num_predict"], nc["keep_alive"])
                else:
                    note = N.write_note_strict(transcript, model, nc["num_ctx"], nc["num_predict"], nc["keep_alive"])["note"]
            extra["note_stats"] = dict(N.LAST, model=model, prompt=nc["prompt"])
        except Exception as e:
            warnings.append(f"Note not written: {str(e)[:300]}")
    stages = timing.snapshot()
    total = sum(v for k, v in stages.items() if not k.startswith(" "))
    return {"segments": segs, "transcript": transcript, "note": note, "warnings": warnings, "extra": extra,
            "timings": {"audio_s": round(dur, 1), "stages_s": stages, "flow_total_s": round(total, 2),
                        "real_time_factor": round(total / dur, 3), "model_loads_s": loads}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--config", default=str(HERE / "config.toml"))
    ap.add_argument("--asr-mode", choices=["hybrid", "flex"], help="override FLOW2_ASR_MODE")
    ap.add_argument("--denoise", action="store_true", help="DeepFilterNet before diarization (overrides the setting)")
    ap.add_argument("--no-notes", action="store_true")
    ap.add_argument("--notes-model", default=None, help="Ollama tag (overrides FLOW2_NOTE_MODEL)")
    ap.add_argument("--runs", type=int, default=1, help="repeat in this process; run 1 includes model loading, later ones are warm (flex mode)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.asr_mode:
        os.environ["FLOW2_ASR_MODE"] = a.asr_mode
    cfg = settings.load(a.config)
    denoise = a.denoise or cfg["denoise"]["enabled"]
    want_note = cfg["notes"]["enabled"] and not a.no_notes
    path = Path(a.audio)
    out = Path(a.out) if a.out else HERE / "output" / f"{path.parent.name if path.stem == 'audio' else path.stem}_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)

    history = []
    for i in range(a.runs):
        t = time.perf_counter()
        res = run(path, cfg, out, denoise, want_note, a.notes_model)
        res["timings"]["run"] = i + 1
        res["timings"]["wall_incl_loads_s"] = round(time.perf_counter() - t, 2)
        history.append(dict(res["timings"]))
        print(f"run {i + 1}: flow {res['timings']['flow_total_s']}s (wall incl. model loads {res['timings']['wall_incl_loads_s']}s)", flush=True)
    res["timings"]["all_runs"] = history
    res["timings"]["settings"] = {"asr_mode": cfg["asr"]["mode"], "english_latin_min": cfg["asr"]["english_latin_min"],
                                  "denoise": denoise, "notes_model": a.notes_model or cfg["notes"]["model"], "note_prompt": cfg["notes"]["prompt"],
                                  "flex": f"{cfg['transcribe']['precision']} {cfg['transcribe']['mode']} {cfg['transcribe']['languages']}",
                                  "provider": cfg["transcribe"]["provider"], "doctor_rule": cfg["diarization"]["doctor"],
                                  "stream": cfg["stream"]}
    (out / "transcript.txt").write_text(res["transcript"], encoding="utf-8")
    (out / "segments.json").write_text(json.dumps(
        [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()} for s in res["segments"]],
        ensure_ascii=False, indent=1), encoding="utf-8")
    if res["note"]:
        (out / "note.md").write_text(res["note"], encoding="utf-8")
    (out / "timings.json").write_text(json.dumps({**res["timings"], **res["extra"], "warnings": res["warnings"]}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    for w in res["warnings"]:
        print("WARNING:", w)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
