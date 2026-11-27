"""Pause-based chunking for the streaming path (FLOW2_STREAM=1).

The batch flow cuts turns with Nemotron, which needs the whole recording. This module cuts the audio
at pauses instead, so a chunk can be transcribed while the consultation is still running.

Rules:
  - a chunk never starts or ends inside voiced audio: cuts are only placed in a detected pause;
  - if a speaker goes on longer than max_s, one forced cut is made at the quietest 20 ms frame,
    and the chunk is flagged (`forced_cut`) so the run report can show it;
  - chunks shorter than min_s are merged into the nearest neighbour;
  - every chunk is padded a little, so an onset or a tail is not lost to the frame grid.

`assign_chunks` puts the chunk texts back onto the diarized turns at the end of the visit. The text
itself is never split; a chunk that straddles two speakers is assigned to the turn it overlaps most
and is flagged `straddle`, so the report can count how often that happens.
"""
import numpy as np

SR = 16000


def _rms_db(audio, frame):
    n = len(audio) // frame
    if n == 0:
        return np.zeros(0, np.float32)
    rms = np.sqrt((audio[:n * frame].astype(np.float32).reshape(n, frame) ** 2).mean(axis=1))
    return 20.0 * np.log10(rms + 1e-9)


def _regions(speech, hop_s):
    """Bool frame mask -> [start, end) second regions."""
    out, start = [], None
    for i, on in enumerate(speech):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append([start * hop_s, i * hop_s])
            start = None
    if start is not None:
        out.append([start * hop_s, len(speech) * hop_s])
    return out


def chunk_audio(audio, sr=SR, frame_ms=20, noise_pct=20, speech_pct=90, rel=0.35,
                min_thr_db=6.0, max_thr_db=18.0, hang_s=0.05, gap_s=0.30,
                min_s=1.2, max_s=18.0, pad_s=0.15):
    """-> list of {"start", "end", "forced_cut", "pad"} in seconds, sorted, non-overlapping.

    Threshold: the noise floor is the 20th percentile of frame loudness and the speech level the
    90th; the cut sits 35 % of the way up, clamped to 6-18 dB above the floor. That adapts to a
    quiet room and to a busy one without a trained VAD.
    """
    frame = max(1, int(sr * frame_ms / 1000))
    hop = frame / sr
    db = _rms_db(audio, frame)
    if db.size == 0:
        return []
    noise = float(np.percentile(db, noise_pct))
    loud = float(np.percentile(db, speech_pct))
    thr = noise + min(max_thr_db, max(min_thr_db, rel * (loud - noise)))

    speech = db > thr
    if hang_s > 0:                                   # hangover: keep the quiet tail of a word
        h = int(round(hang_s / hop))
        if h > 0:
            kern = np.ones(2 * h + 1, np.float32)
            speech = np.convolve(speech.astype(np.float32), kern, mode="same") > 0

    regions = _regions(speech, hop)
    # merge pauses shorter than gap_s: one utterance, not two
    merged = []
    for r in regions:
        if merged and r[0] - merged[-1][1] < gap_s:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))

    chunks, forced = [], 0
    look_back = 3.0                                 # search the quietest frame just before the cap
    for a, b in merged:
        while b - a > max_s:
            target = a + max_s
            w0 = max(a + min_s, target - look_back)
            f0, f1 = int(w0 / hop), min(len(db), int(target / hop))
            cand = f0 + int(np.argmin(db[f0:f1])) if f1 > f0 else int(target / hop)
            cut = min(cand * hop, target)            # never longer than max_s
            if cut <= a + min_s:
                cut = target
            chunks.append({"start": round(a, 3), "end": round(cut, 3), "forced_cut": True})
            forced += 1
            a = cut
        chunks.append({"start": round(a, 3), "end": round(b, 3), "forced_cut": False})

    # pad inside the silence around each chunk, then clamp to the recording
    pad = pad_s
    out = []
    for c in chunks:
        s = max(0.0, c["start"] - pad)
        e = min(len(audio) / sr, c["end"] + pad)
        # never pad into a neighbouring chunk: the gap is silence, but keep a clear seam
        if out and s < out[-1]["end"]:
            s = out[-1]["end"]
        if e - s >= min_s:
            out.append({"start": round(s, 3), "end": round(e, 3),
                        "forced_cut": c["forced_cut"], "pad_s": pad})
        elif out:                                     # too short after clamping: extend the previous one
            out[-1]["end"] = round(max(out[-1]["end"], e), 3)

    # merge anything still shorter than min_s into its neighbour
    i = 0
    while i < len(out):
        if out[i]["end"] - out[i]["start"] < min_s and len(out) > 1:
            if i > 0:
                out[i - 1]["end"] = out[i]["end"]
                out.pop(i)
            else:
                out[1]["start"] = out[0]["start"]
                out.pop(0)
            continue
        i += 1
    return out


def level_chunk(chunk, target_rms=0.08, max_gain_db=24.0, floor=1e-4):
    """Same per-segment gain as scribe_core._level_chunk, so IndicConformer sees what it sees in the
    batch flow. Applied before the ASR call, never to the stored audio."""
    x = np.asarray(chunk, dtype=np.float32)
    frame = SR // 50
    n = len(x) // frame
    if n == 0:
        return x
    rms = np.sqrt((x[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    loud = rms[rms > max(floor, rms.max() * 0.1)]
    if loud.size == 0:
        return x
    gain = min(target_rms / float(np.median(loud)), 10 ** (max_gain_db / 20))
    if gain <= 1.0:
        return x
    y = x * gain
    peak = np.abs(y).max()
    return (y * (0.97 / peak) if peak > 0.97 else y).astype(np.float32)


def pad_min(chunk, min_sec=1.0):
    need = int(min_sec * SR) - len(chunk)
    return np.pad(chunk, (0, need)) if need > 0 else chunk


def coverage(chunks, audio_s, frame_s=0.02):
    """Share of the recording that is inside a chunk, and the largest uncovered gap."""
    if not chunks:
        return {"covered_pct": 0.0, "max_gap_s": audio_s}
    covered = sum(c["end"] - c["start"] for c in chunks)
    gaps = [chunks[0]["start"]] + [chunks[i]["start"] - chunks[i - 1]["end"] for i in range(1, len(chunks))]
    gaps.append(audio_s - chunks[-1]["end"])
    return {"covered_pct": round(100 * covered / audio_s, 2), "max_gap_s": round(max(gaps), 3)}


def assign_chunks(turns, chunks):
    """Put each chunk's text on the diarized turn it overlaps most. Never splits a text.

    Sets on every turn: text, lang, flex_text, latin_frac, n_chunks, straddle.
    Returns (turns, report) where report counts chunks that could not be placed or that straddle.
    """
    import re

    def latin_share(text):
        words = (text or "").split()
        return round(sum(bool(re.search("[A-Za-z]", w)) for w in words) / len(words), 3) if words else 0.0

    for t in turns:
        t["_chunks"] = []
    unplaced = straddle = 0
    for c in chunks:
        best, best_ov = None, 0.0
        for i, t in enumerate(turns):
            ov = min(c["end"], t["end"]) - max(c["start"], t["start"])
            if ov > best_ov:
                best, best_ov = i, ov
        if best is None or best_ov <= 0:
            unplaced += 1
            continue
        t = turns[best]
        dur = max(1e-6, c["end"] - c["start"])
        if best_ov / dur < 0.75:                      # this chunk also covers another turn
            straddle += 1
            c["straddle"] = True
        t["_chunks"].append(c)

    for t in turns:
        cs = sorted(t.pop("_chunks"), key=lambda x: x["start"])
        t["text"] = " ".join((c.get("text") or "").strip() for c in cs if (c.get("text") or "").strip()).strip()
        # Keep Flex's text for the role classifier, which was fitted on it (see role_content.py), even
        # when the final text of a Tamil turn comes from IndicConformer.
        t["flex_text"] = " ".join((c.get("flex_text") or c.get("text") or "").strip()
                                  for c in cs if (c.get("flex_text") or c.get("text") or "").strip()).strip()
        t["lang"] = "en" if cs and all(c.get("lang") == "en" for c in cs) else "ta"
        t["latin_frac"] = latin_share(t["flex_text"])
        t["n_chunks"] = len(cs)
        t["straddle"] = any(bool(c.get("straddle")) for c in cs)
    return turns, {"unplaced": unplaced, "straddle": straddle}
