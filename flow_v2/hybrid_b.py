"""
Flow v2, hybrid ASR, second stage (runs in the MAIN environment, which can load IndicConformer; started by run_flow_v2.py).

  .venv\\Scripts\\python.exe flow_v2\\hybrid_b.py <out folder that holds a.json>

Reads a.json (turns from Nemotron 3 with Flex's text and Latin-word share in `flex_text` / `latin_frac`), then:
  roles (optional doctor voice print) -> routing (English turns keep Flex's text) -> IndicConformer on the other turns -> note -> guard
Writes b.json with segments, transcript, note, per-step seconds, model-load seconds, Ollama's note statistics and warnings.
All switches are FLOW2_* variables in scribe/.env (see settings.py).
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import torch                                     # noqa: E402

import scribe_core as sc                         # noqa: E402
import settings                                  # noqa: E402
import speakers                                  # noqa: E402
import note_fix                                  # noqa: E402
from pipeline import notes as N                  # noqa: E402


def ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def main():
    out = Path(sys.argv[1])
    a = json.loads((out / "a.json").read_text(encoding="utf-8"))
    cfg = settings.load()
    segs, T, loads, warnings = a["segments"], {}, {}, []
    scfg = sc.Config()
    N.unload(cfg["notes"]["model"])                  # a note model left on the GPU by an earlier job would starve IndicConformer

    t = time.perf_counter()
    audio = sc.load_audio(a["audio_path"])
    T["load audio (second process)"] = time.perf_counter() - t

    # ---- doctor / roles
    doctor, match = cfg["diarization"]["doctor"], None
    ref = cfg["diarization"].get("doctor_ref")
    t = time.perf_counter()
    if ref:
        import voiceprint
        pr = voiceprint.Store(os.environ.get("VOICE_DIR", "voice_data")).get(ref)
        if pr is None:
            warnings.append(f"FLOW2_DOCTOR_REF {ref!r} is not enrolled; using the content-based doctor rule")
        else:
            match = voiceprint.match_speakers(audio, segs, pr["embedding"], scfg.voice_threshold, scfg.hf_token)
            if match["speaker"] is None and match["score"] is not None and match["score"] < scfg.voice_not_doctor_below:
                doctor = "none"
            if match["speaker"] is not None:
                for s in segs:
                    if s["spk"] in match.get("same", []):
                        s["spk"] = match["speaker"]
                doctor = str(speakers._order(segs).index(match["speaker"]))
        T["speaker identification (voice print)"] = time.perf_counter() - t
    t = time.perf_counter()
    if match is None and doctor == "first":
        # Phase 2: "first speaker" is only 21 % accurate (the doctor rarely speaks first). The
        # doctor is the cluster whose turns read most like doctor speech (98 % turn accuracy on
        # the test split). Uses Flex's text, which exists for every turn. If the model file is
        # missing, doctor stays "first" and the old rule applies.
        try:
            from role_content import doctor_cluster
            picked = doctor_cluster(segs)
        except Exception:                     # never let a role heuristic break a consultation
            picked = None
        if picked is not None:
            doctor = str(speakers._order(segs).index(picked))
            T["role choice (content model)"] = time.perf_counter() - t
            t = time.perf_counter()
    sc.label_speakers(segs, doctor if doctor in ("first", "none") else int(doctor), scfg.interruptions)
    T["role assignment"] = time.perf_counter() - t

    # ---- routing: English turns keep Flex's text, the rest go to IndicConformer.
    # FLOW2_STREAM_ASR_DONE=1 means the streaming first stage already transcribed and routed every
    # chunk, so the per-turn text is final: no re-routing and no second IndicConformer pass.
    stream_done = os.environ.get("FLOW2_STREAM_ASR_DONE", "0").strip().lower() in ("1", "true", "yes", "on")
    t = time.perf_counter()
    if stream_done:
        eng = [s.get("lang") == "en" for s in segs]
        for s in segs:
            s["text"] = (s.get("text") or "").strip()
            s["lang"] = "en" if s.get("lang") == "en" else "ta"
        idxs = []
        T["routing decision (streamed text, no second ASR)"] = time.perf_counter() - t
    else:
        lo = cfg["asr"]["english_latin_min"]
        eng = [s["latin_frac"] >= lo and bool((s.get("flex_text") or "").strip()) for s in segs]
        for s, e in zip(segs, eng):
            s["lang"] = "en" if e else "ta"
            s["text"] = s["flex_text"] if e else ""
        idxs = [i for i, e in enumerate(eng) if not e]
        T["routing decision"] = time.perf_counter() - t

    if idxs:
        # With FLOW2_INDIC_URL the fine-tuned model lives in asr_service.py (separate process,
        # warm); loading the in-process ONNX model here would waste VRAM and time for nothing.
        indic_url = (os.environ.get("FLOW2_INDIC_URL") or "").strip()
        t = time.perf_counter()
        if not indic_url:
            from transformers import AutoModel
            sc._load("indic", lambda: AutoModel.from_pretrained(sc.INDIC_REPO, trust_remote_code=True, token=scfg.hf_token), scfg)
        loads["IndicConformer load"] = time.perf_counter() - t
        sync()
        t = time.perf_counter()
        sc.run_indic(audio, segs, idxs, scfg, decoder=cfg["asr"]["indic_decoder"])
        sync()
        T["IndicConformer on Tamil turns"] = time.perf_counter() - t
    if stream_done:
        tamil_s = sum(s["end"] - s["start"] for s in segs if s.get("lang") != "en")
    else:
        tamil_s = sum(segs[i]["end"] - segs[i]["start"] for i in idxs)

    # ---- translation (FLOW2_TRANSLATE=1): Tamil turns -> English, so the transcript and the note are English.
    # The translator writes s["english"]; the original ASR text stays in s["text"] for audit.
    if os.environ.get("FLOW2_TRANSLATE", "0").strip().lower() not in ("0", "", "false", "no"):
        t = time.perf_counter()
        try:
            sc.translate_to_english(segs, scfg)
        except Exception as e:                     # noqa: BLE001
            warnings.append(f"Translation failed: {str(e)[:300]}")
        T["translation (Tamil -> English)"] = time.perf_counter() - t
        # Free the translator before Ollama loads the note model: MADLAD-3B (~6.5 GB fp16) plus a
        # 7-14B note model does not fit in 16 GB at the same time.
        for k in [k for k in sc._MODELS if k.startswith("translator-")]:
            del sc._MODELS[k]
        sc.free()
    translated = sum(1 for s in segs if s.get("lang") != "en" and (s.get("english") or "").strip())

    ordered = sorted(segs, key=lambda x: x["start"])
    transcript = "\n".join(f"[{ts(s['start'])}] {s['role']} ({s['lang']}): "
                           f"{(s.get('english') or s.get('text') or '').strip()}"
                           for s in ordered
                           if (s.get("english") or s.get("text") or "").strip()
                           and not str(s.get("text", "")).startswith("[ASR"))
    failed = sum(1 for s in segs if str(s.get("text", "")).startswith("[ASR"))
    if failed:
        warnings.append(f"{failed} turn(s) failed in IndicConformer")

    # ---- note
    note, flags, stats = None, None, {}
    nc = cfg["notes"]
    if nc["enabled"]:
        try:
            N.ready(nc["model"])
            t = time.perf_counter()
            if nc["prompt"] == "plain":
                note = N.write_note(transcript, nc["model"], nc["temperature"], nc["num_ctx"], nc["num_predict"], nc["keep_alive"])
            else:
                res = N.write_note_strict(transcript, nc["model"], nc["num_ctx"], nc["num_predict"], nc["keep_alive"])
                note = res["note"]
            T["note (Ollama, wall)"] = time.perf_counter() - t
            stats = dict(N.LAST, model=nc["model"], prompt=nc["prompt"])
            # Deterministic repair of the risky parts (drug names, doses, stopped medicines, negation).
            t = time.perf_counter()
            fx = note_fix.apply(note, transcript, ordered)
            note = fx["note"]
            stats["repairs"] = fx["fixes"]
            stats["repair_flags"] = fx["flags"]
            T["note repair"] = time.perf_counter() - t
            t = time.perf_counter()
            g = N.guard(note, transcript + "\n" + note_fix.support_text(fx["medicines"]))
            flags = {"unsupported_number_lines": len(g["unsupported_number_lines"]), "invented_dose": g["invented_dose"]}
            T["guard check"] = time.perf_counter() - t
        except Exception as e:
            warnings.append(f"Note not written: {str(e)[:300]}")

    keep = ("start", "end", "spk", "role", "aside", "lang", "text", "english", "flex_text",
            "latin_frac", "translation_review", "translation_failed", "asr_note",
            "n_chunks", "straddle")
    b = dict(segments=[{k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items() if k in keep} for s in ordered],
             transcript=transcript, note=note, flags=flags, note_stats=stats, warnings=warnings,
             stages_s={k: round(v, 3) for k, v in T.items()}, model_loads_s={k: round(v, 2) for k, v in loads.items()},
             english_turns=int(sum(eng)), translated_turns=translated, turns=len(segs),
             tamil_speech_s=round(tamil_s, 2),
             doctor_rule=doctor, voice_match=None if match is None else {"speaker": str(match["speaker"]), "score": match["score"]})
    (out / "b.json").write_text(json.dumps(b, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("hybrid_b done", {k: round(v, 1) for k, v in T.items()}, flush=True)


if __name__ == "__main__":
    main()
