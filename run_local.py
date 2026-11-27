"""Local live-recording scribe: record -> who spoke -> transcribe -> English translation -> draft note.

Examples
  python run_local.py --record 0 --languages en,ta                 record until you press Enter
  python run_local.py --record 60 --languages en,hi,ta             record 60 seconds
  python run_local.py --audio consult.wav --languages en,te        use an existing file
  python run_local.py --list-mics                                  show microphones, then use --mic N
"""
import argparse
import os
import queue
import time

import numpy as np
import sounddevice as sd
import soundfile as sf
import torch

from scribe_core import (Config, aside_text, draft_note_checked, english_text, note_source, notes_hf, ollama_ready,
                         save_outputs, transcribe)


def record(seconds, path, device=None):
    """Record from the chosen mic at the device's own sample rate; ffmpeg converts to 16 kHz mono later."""
    try:
        info = sd.query_devices(device, "input")
    except Exception:
        raise SystemExit("No usable microphone found. Run `python run_local.py --list-mics`, pick an entry with "
                         "input channels (e.g. '2 in'), and pass it as --mic N. Also check Windows Settings > "
                         "Privacy & security > Microphone and plug in a headset/mic.")
    rate = int(info["default_samplerate"])
    ch = 2 if info["max_input_channels"] >= 2 else 1
    print(f"Using input: {info['name']} ({rate} Hz, {ch} ch)")
    q = queue.Queue()
    peak = [0.0]

    def cb(data, frames, t, status):
        q.put(data.copy())
        peak[0] = max(peak[0], float(np.abs(data).max()))

    with sd.InputStream(samplerate=rate, channels=ch, dtype="float32", device=device, callback=cb):
        t0 = time.time()
        if seconds > 0:
            print(f"Recording for {seconds:.0f}s. Speak now ...")
            sd.sleep(int(seconds * 1000))
        else:
            input("Recording ... speak now. Press Enter to stop.\n")
    chunks = []
    while not q.empty():
        chunks.append(q.get())
    audio = np.concatenate(chunks)
    sf.write(path, audio, rate)
    print(f"Recorded {time.time() - t0:.0f}s, peak level {peak[0]:.2f} -> saved {path}")
    if peak[0] < 0.02:
        print("WARNING: the recording is almost silent. Plug in a microphone, unmute it, or try another --mic N.")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", help="existing audio file")
    ap.add_argument("--record", type=float, help="seconds to record; 0 = until you press Enter")
    ap.add_argument("--mic", type=int, help="microphone device index (see --list-mics)")
    ap.add_argument("--list-mics", action="store_true")
    ap.add_argument("--languages", default="en,hi,ta", help="expected languages: en hi mr kn te ta ml bn gu pa ...")
    ap.add_argument("--engine", default="auto", choices=["auto", "parrotlet", "indic"])
    ap.add_argument("--speakers", type=int, default=0,
                    help="pin the number of speakers. Default 0 = let diarization find 2 to 5, which is "
                         "what allows a third person walking in to be detected; pinning 2 hides them")
    ap.add_argument("--max-speakers", type=int, default=5, help="upper bound when --speakers is 0")
    ap.add_argument("--no-interruptions", action="store_true",
                    help="do not separate walk-in interruptions from the patient's record")
    ap.add_argument("--no-code-mix", action="store_true",
                    help="skip recovery of English words the recogniser wrote in Indic script")
    ap.add_argument("--compare", action="store_true", help="also show IndicConformer output next to Parrotlet")
    ap.add_argument("--no-translate", action="store_true", help="skip the English translation step")
    ap.add_argument("--post-edit", action="store_true",
                    help="(experimental, needs Ollama) LLM clean-up of the English; kept only if negation, numbers and "
                         "source words pass checks. Off by default - benchmark with eval_dialogues.py first")
    ap.add_argument("--notes", default="none", choices=["none", "ollama", "hf"])
    ap.add_argument("--model", default="qwen2.5:7b", help="Ollama model for notes/suggestions, e.g. llama3.1:8b (see: ollama list)")
    ap.add_argument("--lid-model", default=Config.lid_model, help="Whisper size for language detection: small, medium or large-v3")
    ap.add_argument("--en-min-conf", type=float, default=0.9, help="English only if language detection is this sure")
    ap.add_argument("--no-glossary", action="store_true", help="skip the Tamil symptom glossary flags")
    ap.add_argument("--doctor", default="first",
                    help='who is the doctor: "first" speaker to talk, or the 0-based order of appearance (1 = second speaker)')
    ap.add_argument("--assist", action="store_true",
                    help="guideline-based suggestions for the doctor from the ICMR index (see README; needs Ollama)")
    ap.add_argument("--index", default="knowledge/index", help="folder created by build_index.py")
    ap.add_argument("--out", default="output")
    a = ap.parse_args()

    if a.list_mics:
        print(sd.query_devices())
        raise SystemExit
    if a.notes == "ollama" or a.assist or a.post_edit:
        ollama_ready(a.model)               # fail early with the fix instead of after a long run
    os.makedirs(a.out, exist_ok=True)
    if a.record is not None:
        path = record(a.record, os.path.join(a.out, "recording.wav"), a.mic)
    elif a.audio:
        path = a.audio
    else:
        ap.error("give --record or --audio")

    if a.engine == "auto":
        if not torch.cuda.is_available():
            print("NOTE: no NVIDIA GPU found. Parrotlet is very slow on CPU; consider --engine indic.")
        elif torch.cuda.get_device_properties(0).total_memory < 14e9:
            print("NOTE: GPU has under 14 GB. If Parrotlet runs out of memory, use --engine indic.")

    cfg = Config(hf_token=os.environ.get("HF_TOKEN"), num_speakers=a.speakers or None,
                 max_speakers=a.max_speakers,
                 shortlist=tuple(a.languages.split(",")), engine=a.engine,
                 compare=a.compare, translate=not a.no_translate, doctor=a.doctor,
                 lid_model=a.lid_model, en_min_conf=a.en_min_conf,
                 glossary_path=None if a.no_glossary else Config.glossary_path,
                 ollama_model=a.model, code_mix=not a.no_code_mix,
                 interruptions=not a.no_interruptions, post_edit=a.post_edit)
    segs, transcript = transcribe(path, cfg)

    print("\n================ TRANSCRIPT (original + English) ================")
    print(transcript)

    asides = aside_text(segs)
    if asides:
        print("\n================ INTERRUPTIONS (a different person: kept out of the note) ================")
        print(asides)
    roles = sorted({s["role"] for s in segs})
    print(f"\nSpeakers found: {', '.join(roles)}")
    if a.compare:
        print("\n================ ENGINE COMPARISON ================")
        for s in segs:
            if s.get("alt"):
                print(f"[{s['role']} {s['lang']}]\n  Parrotlet     : {s['text']}\n  IndicConformer: {s['alt']}")

    notes = None
    if a.notes != "none":
        src = english_text(segs)          # the LLM works best on the English version
        res = draft_note_checked(src, a.model, notes_fn=(None if a.notes == "ollama" else (lambda t, model=None: notes_hf(t))),
                                 asides=bool(asides), source=note_source(segs), segments=segs)      # same safeguards as the API
        notes = res["note"]
        print("\n================ DRAFT NOTE (doctor must review) ================")
        print(notes)
        for w in res["warnings"]:
            print("WARNING:", w)
        for f in res["flags"]:
            print(f"  CHECK: {f['line']}  (not in transcript: {', '.join(f['numbers'] + f['words'])})")
    suggestions = None
    stale = os.path.join(a.out, "clinical_suggestions.md")
    if os.path.exists(stale):                  # never leave an earlier run's suggestions beside this transcript
        os.remove(stale)
    if a.assist:
        if a.no_translate:
            print("WARNING: --assist works best on English text; remove --no-translate.")
        from clinical_assist import suggest
        terms = sorted({t["english"] for s in segs for t in s.get("terms", [])})
        suggestions = suggest(english_text(segs), a.index, model=a.model, terms=terms)
        print("\n================ DECISION SUPPORT FOR THE DOCTOR (verify everything) ================")
        print(suggestions)
        with open(os.path.join(a.out, "clinical_suggestions.md"), "w", encoding="utf-8") as fh:
            fh.write(suggestions)
    save_outputs(segs, transcript, notes, a.out)
    print(f"\nSaved in {a.out}/ : recording.wav, transcript.txt, transcript_english.txt, segments.json"
          + (", interruptions.md" if asides else "")
          + (", draft_note.md" if notes else "")
          + (", clinical_suggestions.md" if suggestions else ""))
