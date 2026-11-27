"""
Flow v2, streaming ASR, first stage (FLOW2_STREAM=1). Runs in the flow_v2 environment, like the batch first stage.

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\run_flow_v2.py <audio>      (with FLOW2_STREAM=1)

Why this exists: diarization needs the whole recording, but ASR does not. A pause is a safe cut, so the
recording is cut inside silence, each chunk is transcribed as it closes, and only the full-recording
diarization is left for the end of the visit. The batch flow is untouched and stays the scoring reference.

Every chunk is decoded twice: Flex (Tamil forced, so English stays in Latin letters) and IndicConformer
through FLOW2_INDIC_URL. The English decision is made once the diarized turn is known, with the batch
rule: a turn whose Flex text is >= FLOW2_ENGLISH_LATIN_MIN Latin words keeps Flex's text, every other
turn keeps IndicConformer's. Doing it per chunk would misroute the short Latin-heavy chunks inside a
Tamil doctor turn (lab values, drug names). The Flex language head was tested on sample 295 and called
the short English closings Tamil, so it is not the default gate (FLOW2_STREAM_GATE=head).

Writes a.json in the same shape as the batch path, plus a "stream" block with chunk statistics.
"""
import base64
import gc
import io
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from pipeline import audio as A, diarize as D, stream as S, timing, transcribe as T  # noqa: E402

SR = A.SR


def _latin_share(text):
    import re
    words = (text or "").split()
    return round(sum(bool(re.search("[A-Za-z]", w)) for w in words) / len(words), 3) if words else 0.0


def _flex_text(fx, clip):
    """Flex text for one clip, split like Flex.transcribe does when a clip is longer than max_chunk_s."""
    n = max(1, int(np.ceil(len(clip) / (fx.max_chunk * SR))))
    texts, langs, looped = [], [], False
    for part in np.array_split(clip, n):
        txt, lang, lp = fx._decode(fx._pad_short(part.astype(np.float32)),
                                   fx.languages[0] if len(fx.languages) == 1 else "auto")
        texts.append(txt)
        langs.append(lang)
        looped = looped or lp
    return " ".join(t for t in texts if t).strip(), (max(set(langs), key=langs.count) if langs else "?"), looped


def _indic(clip, url, decoder, session):
    """One clip to the local NeMo service; same body as scribe_core._run_indic_http."""
    import requests                      # noqa: F401  (session is a requests.Session)
    import soundfile as sf
    buf = io.BytesIO()
    sf.write(buf, np.asarray(clip, dtype=np.float32), SR, format="WAV", subtype="FLOAT")
    r = session.post(f"{url}/transcribe", timeout=300,
                     json={"wav_b64": base64.b64encode(buf.getvalue()).decode("ascii"), "decoder": decoder})
    r.raise_for_status()
    j = r.json()
    return str(j.get("text") or "").strip(), float(j.get("asr_s") or 0.0)


def run(audio, path, cfg, out, warnings=None):
    """-> {"stream": statistics, "loads": model-load seconds}. Writes a.json (final per-turn text)."""
    warnings = warnings if warnings is not None else []
    st = cfg["stream"]
    url = (os.environ.get("FLOW2_INDIC_URL") or "").strip().rstrip("/")
    if not url:
        raise SystemExit("FLOW2_STREAM=1 needs FLOW2_INDIC_URL (the IndicConformer service, e.g. http://127.0.0.1:8077)")
    out.mkdir(parents=True, exist_ok=True)
    dur = len(audio) / SR

    with timing.stage("stream: pause chunking"):
        chunks = S.chunk_audio(audio, SR, rel=st["rel"], hang_s=st["hang_s"], gap_s=st["gap_s"],
                               min_s=st["min_s"], max_s=st["max_s"], pad_s=st["pad_s"])
    if not chunks:
        raise RuntimeError("Pause chunking found no speech in this recording.")
    cov = S.coverage(chunks, dur)

    c = cfg["transcribe"]
    head = st["gate"] == "head"
    import torch                          # noqa: F401  (before onnxruntime, see transcribe.py)
    fx = T.Flex(HERE / c["model_dir"], HERE / c["archive"], c["precision"], c["provider"], c["mode"],
                ["ta", "en", "hi"] if head else c["languages"], c["max_chunk_s"], c["max_new_tokens"])
    loads = {"Flex model": round(fx.load_s, 2)}
    if fx.provider != c["provider"]:
        warnings.append(f"ASR ran on {fx.provider}, not {c['provider']}")

    import requests
    decoder, lo = cfg["asr"]["indic_decoder"], cfg["asr"]["english_latin_min"]
    session = requests.Session()
    n_en = n_ta = n_empty = n_err = 0
    indic_model_s = indic_wall_s = 0.0

    with timing.stage("stream: chunk ASR (during visit)"):
        for i, ch in enumerate(chunks):
            clip = audio[int(ch["start"] * SR):int(ch["end"] * SR)]
            clip = S.pad_min(S.level_chunk(clip))
            try:
                txt, lang, looped = _flex_text(fx, clip)
            except Exception as e:                       # noqa: BLE001
                txt, lang, looped = "", "?", False
                warnings.append(f"Flex failed on chunk {i} ({ch['start']:.1f}-{ch['end']:.1f}s): {str(e)[:160]}")
            ch["flex_text"] = txt
            ch["latin_frac"] = _latin_share(txt)
            ch["flex_lang"] = lang
            if bool(txt) and (lang == "en" if head else ch["latin_frac"] >= lo):
                n_en += 1                               # Latin-heavy chunk: may be English once the turn is known
            # Always transcribe with IndicConformer. The English decision belongs to the *turn*, not the
            # chunk: a 4 s chunk that reads "WBC 6,800 neutrophils normal" is Latin-heavy, but the 60 s
            # doctor turn it belongs to is Tamil and the batch rule keeps Indic's Tamil transliteration.
            t0 = time.perf_counter()
            try:
                txt, asr_s = _indic(clip, url, decoder, session)
                indic_model_s += asr_s
                ch["indic_text"] = txt
                ch["text"] = txt or ch["flex_text"]          # fall back to Flex if Indic returned nothing
                if not txt:
                    n_empty += 1
                else:
                    n_ta += 1
            except Exception as e:                       # noqa: BLE001
                ch["indic_text"], ch["text"], ch["error"] = "", ch["flex_text"], str(e)[:200]
                n_err += 1
                warnings.append(f"IndicConformer failed on chunk {i} ({ch['start']:.1f}-{ch['end']:.1f}s): {str(e)[:160]}")
            indic_wall_s += time.perf_counter() - t0
            timing.add("  stream: IndicConformer (HTTP)", time.perf_counter() - t0)
            if looped:
                ch["looped"] = True

    # Flex stays loaded across diarization: the turn-level English gate needs one whole-turn decode
    # for a borderline turn. Both models are small enough for the card; Flex is freed before the
    # final Indic pass (which runs in the ASR service process).

    with timing.stage("diarization (Nemotron 3, after stop)"):
        diar = D.Diarizer(cfg["diarization"]["repo"])
        loads["diarization model"] = round(diar.load_s, 2)
        segs = D.clean(diar.raw(audio), cfg["diarization"]["min_segment_s"], cfg["diarization"]["merge_gap_s"])
        diar.release()
    if not segs:
        raise RuntimeError("Diarization found no speech in this recording.")

    def overlap(c, t):
        return max(0.0, min(c["end"], t["end"]) - max(c["start"], t["start"]))

    # Two ways to finish the text once the diarized turns are known:
    #   final_asr=1 (default): re-transcribe every Tamil turn whole. This is the batch ASR quality (the
    #     chunks were only the during-visit draft and the English gate), and costs ~15 s for a visit.
    #   final_asr=0: keep the chunk text. A chunk that crosses a speaker change is split into turn-sized
    #     spans and re-transcribed (text cannot be split after the fact). This is the pure streaming path.
    final_asr = st["final_asr"]
    pieces, repair_spans, repair_fail, split = [], 0, 0, []
    clean = list(chunks) if final_asr else []
    if not final_asr:
        for c in chunks:
            ovs = [(overlap(c, t), i) for i, t in enumerate(segs)]
            _, best = max(ovs)
            others = [ov for ov, i in ovs if i != best and ov >= 0.35
                      and ov >= 0.20 * (segs[i]["end"] - segs[i]["start"])]
            if not others or c.get("latin_frac", 0.0) >= lo:
                clean.append(c)                          # a Latin-heavy chunk keeps its text whole (splitting would lose English)
            else:
                split.append((c, ovs))

        with timing.stage("stream: repair spans across speaker changes"):
            for c, ovs in split:
                got = False
                for ov, i in ovs:
                    if ov < 0.25:
                        continue
                    t = segs[i]
                    a, b = max(c["start"], t["start"]), min(c["end"], t["end"])
                    if b - a < 0.20:
                        continue
                    clip = S.pad_min(S.level_chunk(audio[int(a * SR):int(b * SR)]))
                    t0 = time.perf_counter()
                    try:
                        txt, asr_s = _indic(clip, url, decoder, session)
                        indic_model_s += asr_s
                        if txt:
                            pieces.append({"start": round(a, 3), "end": round(b, 3), "text": txt, "flex_text": txt,
                                           "lang": "ta", "latin_frac": 0.0, "repair": True})
                            got = True
                        repair_spans += 1
                    except Exception as e:               # noqa: BLE001
                        repair_fail += 1
                        warnings.append(f"repair span {a:.1f}-{b:.1f}s failed: {str(e)[:160]}")
                    indic_wall_s += time.perf_counter() - t0
                    timing.add("  stream: IndicConformer (HTTP)", time.perf_counter() - t0)
                if not got:                              # every span failed: keep the whole chunk's text
                    clean.append(c)

    with timing.stage("stream: assign chunks to turns"):
        segs, placed = S.assign_chunks(segs, clean + pieces)

    # ---- the batch English rule, applied once the turn is known: a turn whose Flex text is Latin-heavy
    # keeps Flex's text, every other turn keeps IndicConformer's. Doing this per chunk misroutes the
    # short Latin-heavy chunks inside a Tamil doctor turn (lab values, drug names).
    # A turn whose chunks were Latin-heavy is re-decoded whole before the decision: stitching chunk
    # texts can push a Tamil turn over the threshold ("ரொம்ப thanks doctor" + "Take care Nandini"),
    # which the whole turn does not do. At most a couple of turns a visit, so ~0.4 s each.
    n_turn_en = 0
    for t in segs:
        if final_asr and (t.get("flex_text") or "").strip() and t["latin_frac"] >= lo:
            clip = S.pad_min(S.level_chunk(audio[int(t["start"] * SR):int(t["end"] * SR)]))
            try:
                txt, _, _ = _flex_text(fx, clip)
                if txt:
                    t["flex_text"], t["latin_frac"] = txt, _latin_share(txt)
            except Exception as e:                       # noqa: BLE001
                warnings.append(f"turn Flex re-decode {t['start']:.1f}-{t['end']:.1f}s failed: {str(e)[:160]}")
        if (t.get("flex_text") or "").strip() and t["latin_frac"] >= lo:
            t["text"], t["lang"] = t["flex_text"], "en"
            n_turn_en += 1
        else:
            t["lang"] = "ta"

    del fx
    gc.collect()
    try:
        torch.cuda.empty_cache()
    except Exception:
        pass

    final_turns = final_fail = 0
    if final_asr:
        with timing.stage("stream: final turn ASR (after stop)"):
            for t in segs:
                if t["lang"] == "en" or (t["end"] - t["start"]) < 0.20:
                    continue
                clip = S.pad_min(S.level_chunk(audio[int(t["start"] * SR):int(t["end"] * SR)]))
                t0 = time.perf_counter()
                try:
                    txt, asr_s = _indic(clip, url, decoder, session)
                    indic_model_s += asr_s
                    if txt:
                        t["text"] = txt                      # turn context: the batch ASR quality
                        final_turns += 1
                except Exception as e:                       # noqa: BLE001
                    final_fail += 1
                    warnings.append(f"final turn ASR {t['start']:.1f}-{t['end']:.1f}s failed: {str(e)[:160]}")
                indic_wall_s += time.perf_counter() - t0
                timing.add("  stream: IndicConformer (HTTP)", time.perf_counter() - t0)
    session.close()

    snap = timing.snapshot()
    stats = {"enabled": True, "gate": st["gate"], "audio_s": round(dur, 2),
             "chunks": len(chunks), "chunk_s": round(sum(x["end"] - x["start"] for x in chunks), 2),
             "coverage_pct": cov["covered_pct"], "max_gap_s": cov["max_gap_s"],
             "forced_cut_chunks": sum(1 for x in chunks if x["forced_cut"]),
             "looped_chunks": sum(1 for x in chunks if x.get("looped")),
             "latin_heavy_chunks": n_en, "tamil_chunks": n_ta, "english_turns": n_turn_en,
             "empty_chunks": n_empty, "error_chunks": n_err,
             "indic_model_s": round(indic_model_s, 2), "indic_wall_s": round(indic_wall_s, 2),
             "turns": len(segs), "straddle_turns": sum(1 for s in segs if s.get("straddle")),
             "final_asr": final_asr, "final_turns": final_turns, "final_fail": final_fail,
             "split_chunks": len(split), "repair_spans": repair_spans, "repair_fail": repair_fail,
             "unplaced_chunks": placed["unplaced"], "straddle_chunks": placed["straddle"],
             "during_visit_s": round(snap.get("stream: pause chunking", 0.0)
                                     + snap.get("stream: chunk ASR (during visit)", 0.0), 2),
             "after_stop_s": round(snap.get("diarization (Nemotron 3, after stop)", 0.0)
                                   + snap.get("stream: repair spans across speaker changes", 0.0)
                                   + snap.get("stream: assign chunks to turns", 0.0)
                                   + snap.get("stream: final turn ASR (after stop)", 0.0), 2),
             "chunk_gap_s": st["gap_s"], "chunk_hang_s": st["hang_s"], "chunk_min_s": st["min_s"],
             "chunk_max_s": st["max_s"], "chunk_pad_s": st["pad_s"], "chunk_rel": st["rel"]}

    (out / "a.json").write_text(json.dumps({"audio_path": str(Path(path).resolve()), "audio_s": round(dur, 2),
                                            "segments": segs, "stream": stats, "chunks": chunks},
                                           ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"stream_a done: {len(chunks)} chunks ({n_en} latin-heavy / {n_ta} ta / {n_empty} empty / {n_err} failed), "
          f"{len(segs)} turns ({n_turn_en} en), coverage {cov['covered_pct']}%", flush=True)
    return {"stream": stats, "loads": loads}
