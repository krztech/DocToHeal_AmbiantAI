"""
Doctor voice prints: enrolment checks, embedding, storage and matching.

A voice print is ONE speaker embedding (a 256-number vector) per doctor_ref. The enrolment audio is analysed in
memory and never written to disk. Embeddings are biometric data, so they live in their own folder (VOICE_DIR, not
inside DATA_DIR), are never logged, are not touched by the consultation retention purge, and are removed only by
DELETE. Keep VOICE_DIR on an encrypted disk and out of unencrypted backups.

Embedding model: SpeechBrain ECAPA-TDNN (EMBED_REPO, Apache-2.0), loaded directly via SpeechBrain.
Enrolment and matching both use `speaker_embedding()`, so the two vectors are comparable. A print records the model
that made it; a print from a different model is ignored (treated as not enrolled) because the vectors cannot be compared.
"""
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import envfile

envfile.load()
_env = envfile.get

SR = 16000
EMBED_REPO = _env("VOICE_EMBED_REPO", "speechbrain/spkrec-ecapa-voxceleb")   # changing it invalidates stored prints: re-enrol
REF_RE = re.compile(r"dr_[0-9a-f]{24}")

# All thresholds can be overridden in .env.
MATCH_THRESHOLD = _env("VOICE_MATCH_THRESHOLD", 0.45, float)      # cosine; best cluster at/above this is the doctor
MIN_SPEECH_S = _env("VOICE_MIN_SPEECH_S", 20.0, float)            # enrolment: speech needed (silence excluded)
MIN_SNR_DB = _env("VOICE_MIN_SNR_DB", 15.0, float)                # enrolment: loud frames vs. background
MAX_CLIP_FRAC = _env("VOICE_MAX_CLIP_FRAC", 0.002, float)         # enrolment: share of samples at full scale
SAME_VOICE_SIM = _env("VOICE_SAME_SIM", 0.45, float)              # enrolment: windows closer than this are one voice
SECOND_VOICE_FRAC = _env("VOICE_SECOND_FRAC", 0.15, float)        # enrolment: second voice share that rejects
LONE_THRESHOLD = _env("VOICE_LONE_THRESHOLD", 0.30, float)       # match: bar when only one voice was found
SAME_MARGIN = _env("VOICE_SAME_MARGIN", 0.08, float)              # match: clusters this close to the best are the doctor too
FOLD_MAX_S = _env("VOICE_FOLD_MAX_SECONDS", 8.0, float)           # match: only clusters with less speech than this may be folded in
IDENTICAL_SIM = _env("VOICE_IDENTICAL_SIM", 0.90, float)          # match: clusters this alike are one voice whatever their length
CLUSTER_SAME_SIM = _env("VOICE_CLUSTER_SAME_SIM", 0.60, float)    # match: clusters this similar to the doctor's are one voice
MAX_ENROL_S = 120.0                                               # longer takes are refused, not analysed
WIN_S, HOP_S = 1.5, 0.75

_LOCK = threading.Lock()          # one embedding model, used by API threads and the worker thread
_MODEL = {}


class Unusable(Exception):
    """The enrolment take cannot be used. str(e) is a short plain sentence for the user."""


# ---------------------------------------------------------------- embedding
def _embedder(token=None):
    """-> callable: float tensor (batch, 1, samples) at 16 kHz -> numpy (batch, dim)."""
    if "m" not in _MODEL:
        import torch
        if EMBED_REPO.startswith("speechbrain/"):
            # Loaded directly: pyannote 4 passes a `token` argument that SpeechBrain's loader rejects.
            from speechbrain.inference.speaker import EncoderClassifier
            from speechbrain.utils.fetching import LocalStrategy
            clf = EncoderClassifier.from_hparams(
                source=EMBED_REPO, run_opts={"device": "cpu"}, local_strategy=LocalStrategy.COPY,
                savedir=str(Path(_env("VOICE_MODEL_DIR", str(Path(__file__).parent / "pretrained_models")))
                            / EMBED_REPO.split("/")[-1]))

            def embed(batch):
                with torch.no_grad():
                    return clf.encode_batch(batch[:, 0, :]).squeeze(1).cpu().numpy()
            _MODEL["m"] = embed
        else:
            from pyannote.audio.pipelines.speaker_verification import PretrainedSpeakerEmbedding
            _MODEL["m"] = PretrainedSpeakerEmbedding(EMBED_REPO, device=torch.device("cpu"),
                                                     token=token or _env("HF_TOKEN", None))
    return _MODEL["m"]


def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def window_embeddings(wave, windows=None, token=None):
    """Embeddings (unit length) of 1.5 s windows. `windows` = [(start_sample, end_sample)], default: all."""
    import torch
    n = int(WIN_S * SR)
    if windows is None:
        windows = [(a, a + n) for a in range(0, max(1, len(wave) - n + 1), int(HOP_S * SR))]
    if not windows:
        return np.zeros((0, 0))
    out = []
    with _LOCK:
        model = _embedder(token)
        for i in range(0, len(windows), 32):
            batch = np.stack([wave[a:b] for a, b in windows[i:i + 32]]).astype(np.float32)
            out.append(model(torch.from_numpy(batch)[:, None, :]))
    return _unit(np.concatenate(out))


def speaker_embedding(wave, token=None):
    """One unit vector for a stretch of one person's speech (mean of its window embeddings), or None if too short."""
    if len(wave) < int(1.0 * SR):
        return None
    if len(wave) < int(WIN_S * SR):
        wave = np.pad(wave, (0, int(WIN_S * SR) - len(wave)))
    emb = window_embeddings(wave, token=token)
    return _unit(emb.mean(axis=0)) if len(emb) else None


# ---------------------------------------------------------------- enrolment analysis
def _vad(wave):
    """Energy VAD -> (per-frame bool, frame length, snr_db). 30 ms frames; gaps under 0.25 s are bridged."""
    from scipy.ndimage import binary_closing, binary_opening
    f = int(0.03 * SR)
    n = len(wave) // f
    rms = np.sqrt((wave[:n * f].reshape(n, f).astype(np.float64) ** 2).mean(axis=1))
    db = 20 * np.log10(np.maximum(rms, 1e-5))
    floor, loud = np.percentile(db, 10), np.percentile(db, 95)
    snr = float(loud - floor)
    voiced = db > floor + 0.4 * snr
    voiced = binary_closing(voiced, structure=np.ones(8))
    voiced = binary_opening(voiced, structure=np.ones(4))        # drop clicks shorter than 0.12 s
    return voiced, f, snr


def analyse(wave, token=None):
    """Check an enrolment take (mono float32, 16 kHz, un-normalised) and return (unit embedding, speech_seconds).
    Raises Unusable with a short sentence saying what to fix."""
    from sklearn.cluster import AgglomerativeClustering
    if len(wave) / SR > MAX_ENROL_S:
        raise Unusable("The recording is too long. Record about 25 to 30 seconds of reading.")
    if len(wave) < SR:
        raise Unusable("The recording is empty or too short. Record about 25 to 30 seconds of reading.")
    if float(np.mean(np.abs(wave) >= 0.99)) > MAX_CLIP_FRAC:
        raise Unusable("The recording is distorted (clipped). Move the microphone back or speak more softly, then retry.")
    voiced, f, snr = _vad(wave)
    speech = float(voiced.sum() * f / SR)
    if speech < MIN_SPEECH_S:
        raise Unusable(f"Only {speech:.0f} seconds of speech were heard; at least {MIN_SPEECH_S:.0f} are needed. "
                       "Read the whole passage without long pauses.")
    if snr < MIN_SNR_DB:
        raise Unusable("There is too much background noise. Record again in a quiet room.")

    n = int(WIN_S * SR)
    wins, ok = [], np.cumsum(np.concatenate([[0], voiced]))
    for a in range(0, len(wave) - n + 1, int(HOP_S * SR)):
        fa, fb = a // f, (a + n) // f
        if fb <= len(voiced) and (ok[fb] - ok[fa]) >= 0.8 * (fb - fa):
            wins.append((a, a + n))
    if len(wins) < 8:
        raise Unusable("Not enough continuous speech was heard. Read the passage steadily without long pauses.")
    emb = window_embeddings(wave, wins, token)
    labels = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                     distance_threshold=1.0 - SAME_VOICE_SIM).fit_predict(emb)
    sizes = np.bincount(labels)
    main = int(sizes.argmax())
    others = np.delete(sizes, main)
    if others.size and others.max() >= max(4, SECOND_VOICE_FRAC * len(wins)):
        raise Unusable("More than one voice was heard. Record again with only the doctor speaking.")
    return _unit(emb[labels == main].mean(axis=0)), speech


def decode_wav(raw):
    """Bytes of a WAV -> (mono float32 at 16 kHz). Raises Unusable if it is not a readable WAV."""
    import io

    import soundfile as sf
    try:
        data, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    except Exception:
        raise Unusable("The file is not a readable WAV. Upload a 16 kHz mono WAV recording.")
    wave = data.mean(axis=1)
    if sr != SR:
        import torch
        import torchaudio
        wave = torchaudio.functional.resample(torch.from_numpy(wave), sr, SR).numpy()
    return wave.astype(np.float32)


# ---------------------------------------------------------------- storage (one small JSON file per doctor_ref)
class Store:
    def __init__(self, folder):
        self.dir = Path(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, ref):
        if not REF_RE.fullmatch(ref):
            raise ValueError("bad doctor_ref")
        return self.dir / f"{ref}.json"

    def put(self, ref, emb):
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        p = self._path(ref)
        with self._lock:
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"enrolled_at": at, "model": EMBED_REPO,
                                       "embedding": [round(float(x), 6) for x in emb]}), encoding="utf-8")
            os.replace(tmp, p)                   # replaces any previous print atomically
        return at

    def get(self, ref):
        """-> {"enrolled_at", "embedding": np.ndarray} or None (also None for a print made by another model)."""
        p = self._path(ref)
        with self._lock:
            if not p.exists():
                return None
            d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("model") != EMBED_REPO:             # different embedding space: not comparable, doctor must re-enrol
            return None
        return {"enrolled_at": d["enrolled_at"], "embedding": _unit(d["embedding"])}

    def delete(self, ref):
        with self._lock:
            self._path(ref).unlink(missing_ok=True)


# ---------------------------------------------------------------- matching
def match_speakers(audio, segs, doc_emb, threshold=None, token=None):
    """Compare every diarized speaker's voice with the doctor's print.
    -> {"speaker": best label or None, "score": best cosine, "scores": {label: cosine}}.
    Speakers with under 3 s of speech are skipped (too little to judge)."""
    threshold = MATCH_THRESHOLD if threshold is None else threshold
    by = {}
    for s in segs:
        by.setdefault(s["spk"], []).append(s)
    scores, embs = {}, {}
    for spk, items in by.items():
        pieces, total = [], 0.0
        for s in sorted(items, key=lambda x: x["end"] - x["start"], reverse=True):
            if total >= 40.0:
                break
            pieces.append(audio[int(s["start"] * SR):int(s["end"] * SR)])
            total += s["end"] - s["start"]
        if total < 3.0:
            continue
        e = speaker_embedding(np.concatenate(pieces))
        if e is not None:
            scores[spk], embs[spk] = float(e @ doc_emb), e
    if not scores:
        return {"speaker": None, "score": None, "scores": {}, "same": []}
    best = max(scores, key=scores.get)
    # A single diarized voice has nobody to be confused with, so a looser bar is enough (the enrolment was read
    # aloud, the consultation is conversation, and the two score lower than two reads of the same passage).
    lone = len(by) == 1
    bar = min(threshold, LONE_THRESHOLD) if lone else threshold
    ok = scores[best] >= bar
    # A cluster that also sounds like the doctor MAY be another piece of the doctor's voice (diarization split one
    # person in two). But two people with similar voices look exactly the same by score alone, and folding a real
    # second speaker into the doctor leaves the whole consultation under "Doctor" (seen on a real job: patient
    # 0.53 vs doctor 0.72, clusters 0.6+ alike, 'merged'). So only SMALL clusters (fragments) are folded on
    # similarity; a cluster that spoke for FOLD_MAX_S seconds or more is a person unless it is near-identical.
    speech = {spk: sum(s["end"] - s["start"] for s in items) for spk, items in by.items()}
    same = []
    for k in embs:
        if k == best or not ok:
            continue
        sim = float(embs[k] @ embs[best])
        fragment = speech[k] < FOLD_MAX_S
        close_to_print = scores[k] >= bar and scores[k] >= scores[best] - SAME_MARGIN
        if sim >= IDENTICAL_SIM or (fragment and (close_to_print or sim >= CLUSTER_SAME_SIM)):
            same.append(k)
    return {"speaker": best if ok else None, "score": scores[best], "scores": scores, "same": same if ok else []}
