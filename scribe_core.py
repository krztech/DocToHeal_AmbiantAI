"""
Multilingual doctor-patient consultation scribe: core pipeline.

diarize (pyannote) -> split to <=25 s -> roles (incl. walk-in interruptions) -> language routing
  -> ASR -> code-mix recovery -> clause-wise translation with content verification
  -> labelled transcript -> SOAP draft

ASR engines
  parrotlet : ekacare/parrotlet-a-2.5-pro  (medical ASR: en, hi, mr, kn, te; code-mixed; HAI-DF licence terms)
  indic     : ai4bharat/indic-conformer-600m-multilingual (22 Indian languages, MIT)
  whisper   : Whisper via transformers, used ONLY for language ID and for English when engine="indic"

Stages run one after another and free GPU memory in between, so a 16 GB GPU is enough.
NOTE: written against model cards in Oct 2026 and not run end-to-end by the author. Verify on your own audio.
"""
import contextlib
import gc
import json
import os
import re
import subprocess
import threading
import time
import unicodedata
from dataclasses import dataclass

import numpy as np
import soundfile as sf
import torch

import code_mix
import envfile
import post_edit as pe
import speakers

envfile.load()
_env = envfile.get

# Patient audio must never leave the machine: pyannote reports usage to an external server unless told not to
# (verified: it opens a connection on every diarization run). Forced off, before pyannote is imported.
os.environ["PYANNOTE_METRICS_ENABLED"] = "false"
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

SR = 16000
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# IndicConformer's TorchScript front end makes PyTorch compile a GPU kernel on the fly (NVRTC), which fails on Windows
# ("name followed by '::' must be a class or namespace name ... c10::complex<float>") and turns every Tamil segment into
# an "[ASR error". Fusion is only a speed-up, so switch it off; the results are the same.
try:
    torch._C._jit_set_texpr_fuser_enabled(False)
    torch._C._jit_override_can_fuse_on_gpu(False)
except Exception:
    pass

PARROTLET_REPO = "ekacare/parrotlet-a-2.5-pro"
INDIC_REPO = "ai4bharat/indic-conformer-600m-multilingual"
JIVI_REPO = "jiviai/audioX-south-v1"          # Whisper-based, Apache-2.0, gated on Hugging Face
JIVI_LANGS = {"ta", "te", "kn", "ml"}
PARROTLET_LANGS = {"en", "hi", "mr", "kn", "te"}
COMPARABLE = {"hi", "mr", "kn", "te"}  # languages both engines can transcribe
INDICTRANS_REPO = "ai4bharat/indictrans2-indic-en-dist-200M"   # Indian language -> English, MIT, gated
MADLAD_REPO = "google/madlad400-3b-mt"        # default translator: any language -> English via a "<2en>" prefix, Apache-2.0
LANG_CODE = {  # Whisper-style code -> IndicTrans2 (FLORES) code
    "hi": "hin_Deva", "ta": "tam_Taml", "te": "tel_Telu", "kn": "kan_Knda", "ml": "mal_Mlym",
    "mr": "mar_Deva", "bn": "ben_Beng", "gu": "guj_Gujr", "pa": "pan_Guru", "or": "ory_Orya",
    "ur": "urd_Arab", "as": "asm_Beng", "ne": "npi_Deva",
}


@dataclass
class Config:
    hf_token: str = _env("HF_TOKEN", None)
    num_speakers: int = None            # None = unknown (2-5 allowed). Pin it only if you are sure:
                                        # num_speakers=2 makes a walk-in impossible to detect.
    shortlist: tuple = ("en", "hi", "ta")   # languages you expect in this clinic
    engine: str = "auto"                # auto | parrotlet | indic
    compare: bool = False               # also run IndicConformer on Parrotlet segments for side-by-side output
    translate: bool = True              # translate non-English segments to English (IndicTrans2)
    ollama_model: str = "qwen2.5:7b"     # local LLM used for notes and the translation fallback
    lid_model: str = _env("LID_MODEL", "small")   # Whisper size for language ID (small is ~3x faster than medium)
    south_asr: str = _env("SOUTH_ASR", "ai4bharat")  # ai4bharat | jivi : who transcribes ta/te/kn/ml (set SOUTH_ASR in .env)
    cache_models: bool = _env("CACHE_MODELS", True, bool)   # keep models in memory between jobs (needs ~8-10 GB GPU)
    translate_beams: int = _env("TRANSLATE_BEAMS", 3, int)   # IndicTrans2 beam width (5 = slowest)
    cluster_threshold: float = _env("DIAR_CLUSTER_THRESHOLD", 0.85, float)  # higher = fewer speakers; 0 = pyannote default
    glossary_path: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), "glossary", "tamil_symptoms.csv")
    # Call a segment English only if Whisper is at least this sure (else prefer the Indian language, which writes
    # English in Tamil script). Measured on TTS clips: 0.9 caught 83% of English at 10 dB noise, 0.8 caught 93%.
    en_min_conf: float = _env("LID_EN_MIN_CONF", 0.8, float)   # 0.8: on 151 real segments it fixed two garbled English turns (0.81, 0.87) and broke none
    lid_min_s: float = _env("LID_MIN_SECONDS", 2.0, float)         # turns shorter than this copy the speaker's previous language (original behaviour; 1.0 tries detection from 1 s)
    lid_short_s: float = 2.0            # turns shorter than this need the stricter confidences below
    lid_short_en_conf: float = _env("LID_SHORT_EN_CONF", 0.98, float)
    doctor: str = "first"               # "first" = first speaker is the doctor, or a 0-based speaker index
    max_chunk: float = 25.0             # Parrotlet truncates audio over 30 s
    min_seg: float = 0.3
    diar_repo: str = "pyannote/speaker-diarization-3.1"
    # Indic -> English translator. A repo with "indictrans" in its name uses IndicTrans2 (e.g. ai4bharat/indictrans2-indic-en-1B);
    # anything else is loaded as a MADLAD-400 style T5 ("<2en> " prefix). Set TRANSLATOR_REPO in .env to switch back.
    translator: str = _env("TRANSLATOR_REPO", MADLAD_REPO)
    whisper_en_model: str = _env("WHISPER_EN_MODEL", "openai/whisper-large-v3")   # English turns; smaller = less VRAM
    # Models to drop from memory right after use (comma list in EVICT_AFTER_USE): diar, lid, indic, jivi, parrotlet,
    # whisper_en, translator (indictrans also accepted). Default none = keep everything loaded (fast, ~4 GB more VRAM when both ASR engines ran).
    evict_after_use: tuple = tuple(x.strip() for x in _env("EVICT_AFTER_USE", "").split(",") if x.strip())
    dropout_guard: bool = _env("ASR_DROPOUT_GUARD", True, bool)   # re-transcribe a long turn with Jivi if IndicConformer wrote almost nothing
    max_speakers: int = 5               # upper bound when num_speakers is None
    min_speakers: int = _env("DIAR_MIN_SPEAKERS", 2, int)   # original behaviour: a consultation has at least two people (1 lets pyannote return a single lump)
    merge_sim: float = _env("DIAR_MERGE_SIM", 0.6, float)   # merge speakers whose voices are at least this similar (cosine); 1.0 = off
    code_mix: bool = True               # put English back into Indic-script ASR output (see code_mix.py)
    mixed_margin: float = 0.25          # second-best language this likely -> treat the turn as code-mixed
    split_clauses: bool = True          # translate clause by clause (ASR gives no punctuation)
    interruptions: bool = True          # detect a walk-in and keep them out of this patient's note
    post_edit: bool = False             # opt-in LLM clean-up of the English, accepted only if the safety checks pass
    doctor_voice: object = None         # enrolled doctor's voice print (unit vector); None = use `doctor` as before
    vad_trim: bool = _env("VAD_TRIM", True, bool)       # Silero VAD: trim segments to speech, drop speech-free ones
    formulary_path: str = _env("FORMULARY_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                              "formulary", "clinic_drugs.json"))
    voice_threshold: float = _env("VOICE_MATCH_THRESHOLD", 0.45, float)
    voice_not_doctor_below: float = _env("VOICE_NOT_DOCTOR_BELOW", 0.30, float)   # best score under this = doctor absent   # cosine needed to call a speaker the doctor


_MODELS = {}


def _load(key, loader, cfg):
    """Load a model once and keep it for the next job (CACHE_MODELS=false to reload every time).
    Reloading five models from disk for every consultation is a large share of the run time."""
    if not cfg.cache_models:
        return loader()
    if key not in _MODELS:
        _MODELS[key] = loader()
    return _MODELS[key]


_TIMING = threading.local()


def reset_timings():
    """Start a fresh per-job record of stage durations (one worker thread = one job at a time)."""
    _TIMING.stages = {}


def get_timings():
    return {k: round(v, 2) for k, v in getattr(_TIMING, "stages", {}).items()}


@contextlib.contextmanager
def stage(name):
    t = time.perf_counter()
    try:
        yield
    finally:
        dt = time.perf_counter() - t
        if not hasattr(_TIMING, "stages"):
            _TIMING.stages = {}
        _TIMING.stages[name] = _TIMING.stages.get(name, 0.0) + dt
        print(f"[time] {name}: {dt:.1f}s", flush=True)


def free():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def evict(cfg, name):
    """Drop a cached model right after its stage when cfg.evict_after_use lists it (EVICT_AFTER_USE in .env).
    Frees VRAM for the next stage at the price of reloading the model on the next job. Off by default."""
    if name not in cfg.evict_after_use:
        return
    for k in [k for k in _MODELS if k == name or k.startswith(name + "-") or (name == "indictrans" and k.startswith("translator-"))]:
        del _MODELS[k]
    free()


def _txt(x):
    if isinstance(x, (list, tuple)):
        x = " ".join(str(i) for i in x)
    return str(x).strip()


def _pad(chunk, min_sec=1.0):
    need = int(min_sec * SR) - len(chunk)
    return np.pad(chunk, (0, need)) if need > 0 else chunk


# ---------------------------------------------------------------- audio
def load_audio(path):
    """Audio file -> 16 kHz mono float32 numpy. WAV/FLAC/OGG/MP3 load directly; m4a and webm (what browsers and
    phones record) need ffmpeg. Set FFMPEG_PATH to the full path of ffmpeg.exe if the service cannot find it on PATH
    (a service only sees the PATH it was started with, so it must be restarted after installing ffmpeg)."""
    import os
    import tempfile
    try:
        data, sr = sf.read(path, dtype="float32", always_2d=True)
    except Exception:
        ffmpeg = _env("FFMPEG_PATH", "ffmpeg")
        fd, tmp = tempfile.mkstemp(suffix=".wav", prefix="scribe_")      # one file per call, not a shared name
        os.close(fd)
        try:
            subprocess.run([ffmpeg, "-y", "-i", str(path), "-ar", str(SR), "-ac", "1", tmp],
                           check=True, capture_output=True)
            data, sr = sf.read(tmp, dtype="float32", always_2d=True)
        except FileNotFoundError:
            raise SystemExit(f"This audio format needs ffmpeg, which the service cannot find ('{ffmpeg}'). Install it "
                             "(`winget install ffmpeg`), then RESTART the service so it sees the new PATH, or set "
                             "FFMPEG_PATH to the full path of ffmpeg.exe. A .wav upload works without it.")
        except subprocess.CalledProcessError as e:
            tail = (e.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-1:] or ["unknown error"]
            raise SystemExit(f"ffmpeg could not decode this audio ({tail[0][:160]}). The recording may be empty, "
                             "cut off or damaged; record it again.")
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    max_s = _env("MAX_AUDIO_MINUTES", 90, float) * 60
    if len(data) / sr > max_s:
        raise SystemExit(f"The recording is {len(data) / sr / 60:.0f} minutes long; the limit is {max_s / 60:.0f} minutes "
                         "(MAX_AUDIO_MINUTES). Split it and upload the parts.")
    audio = data.mean(axis=1)
    if sr != SR:
        import torchaudio
        audio = torchaudio.functional.resample(torch.from_numpy(audio), sr, SR).numpy()
    return normalize_level(audio.astype(np.float32))


def normalize_level(audio, target_rms=0.08, max_gain_db=30.0, floor=1e-4):
    """Bring a quiet recording up to a usable level. ASR and diarization models are trained on normal-level
    speech; a soft voice gives garbled or empty text. Gain is set from the voiced frames only (so silence does
    not drag it down), capped so pure noise is not boosted into speech, and the peak is kept below clipping."""
    if audio.size == 0:
        return audio
    frame = SR // 50                                        # 20 ms
    n = len(audio) // frame
    if n == 0:
        return audio
    rms = np.sqrt((audio[:n * frame].reshape(n, frame) ** 2).mean(axis=1))
    loud = rms[rms > max(floor, rms.max() * 0.1)]            # voiced frames
    if loud.size == 0:
        return audio
    gain = min(target_rms / float(np.median(loud)), 10 ** (max_gain_db / 20))
    if gain <= 1.0:
        return audio
    out = audio * gain
    peak = np.abs(out).max()
    return (out * (0.97 / peak) if peak > 0.97 else out).astype(np.float32)


def _level_chunk(chunk, target_rms=0.08, max_gain_db=24.0):
    """Per-segment version: a soft-spoken patient next to a loud doctor is still too quiet after a global gain."""
    return normalize_level(chunk, target_rms, max_gain_db)


# ---------------------------------------------------------------- diarization
DIAR_IDENTICAL_SIM = _env("DIAR_IDENTICAL_SIM", 0.90, float)   # clusters this alike are one voice even below the floor


def _merge_same_voice(raw, labels, emb, min_sim, floor=2):
    """pyannote can split one person into two clusters after a pause or a change in tone. Clusters whose
    voice embeddings are this similar (cosine) are the same person: relabel them to one speaker.
    Never merges below `floor` speakers: a doctor and a patient with similar voices are still two people (on a real
    recording this merge turned 2 speakers into 1 and put every line under "Doctor").
    """
    if emb is None or len(labels) < 2 or min_sim >= 1.0:
        return raw
    e = np.asarray(emb, dtype=np.float64)
    e = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)
    sim = e @ e.T
    parent = {l: l for l in labels}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    speech = {l: 0.0 for l in labels}
    for s, t, spk in raw:
        speech[spk] += t - s
    pairs = sorted(((sim[i, j], i, j) for i in range(len(labels)) for j in range(i + 1, len(labels))),
                   reverse=True)
    groups = len(labels)
    for v, i, j in pairs:
        if groups <= 1 or (groups <= floor and v < DIAR_IDENTICAL_SIM):
            break      # stop at the floor, unless the next pair is practically the same voice (one person split in two)
        # a cluster with only a few seconds of speech is far more likely a fragment of someone
        # already heard (a pause, a cough, a softer tone) than a new person, so it needs less proof
        small = min(speech[labels[i]], speech[labels[j]]) < 8.0
        if v < (min_sim - 0.12 if small else min_sim):
            continue
        a, b = find(labels[i]), find(labels[j])
        if a != b:
            parent[b] = a
            groups -= 1
    return [(s, t, find(spk)) for s, t, spk in raw]


def diarize(audio, cfg):
    from pyannote.audio import Pipeline

    def load():
        try:
            p = Pipeline.from_pretrained(cfg.diar_repo, token=cfg.hf_token)
        except TypeError:  # older pyannote
            p = Pipeline.from_pretrained(cfg.diar_repo, use_auth_token=cfg.hf_token)
        if p is None:
            raise RuntimeError("Diarization model not available: accept the pyannote terms on Hugging Face and check HF_TOKEN.")
        return p.to(torch.device(DEVICE))
    pipe = _load("diar", load, cfg)
    clu = getattr(pipe, "clustering", None)
    if cfg.cluster_threshold and not cfg.num_speakers and hasattr(clu, "threshold"):
        clu.threshold = cfg.cluster_threshold      # looser clustering: one voice stays one speaker
    # A pinned num_speakers forces pyannote to that many clusters, so a third voice is merged into the
    # doctor or the patient and a walk-in can never be found. Leave it None unless you are certain.
    # With min_speakers=1 pyannote may call a doctor and a patient with similar voices ONE speaker (a real job
    # came back as 70.5 s + 2.2 s, everything under "Doctor"). A consultation with an enrolled doctor has at
    # least two people, so require two; the doctor's voice print then decides which one is the doctor, and if
    # nobody matches it, nobody is labelled Doctor. Without a print, one voice is still allowed.
    min_sp = max(cfg.min_speakers, 2) if cfg.doctor_voice is not None else cfg.min_speakers
    kw = ({"num_speakers": cfg.num_speakers} if cfg.num_speakers
          else {"min_speakers": min_sp, "max_speakers": max(2, cfg.max_speakers)})
    out = pipe({"waveform": torch.from_numpy(audio)[None], "sample_rate": SR}, **kw)
    ann = getattr(out, "speaker_diarization", out)  # pyannote 4.x wraps the result
    raw = sorted((t.start, t.end, s) for t, _, s in ann.itertracks(yield_label=True))
    if not cfg.num_speakers:
        raw = _merge_same_voice(raw, ann.labels(), getattr(out, "speaker_embeddings", None), cfg.merge_sim, min_sp)
    del pipe
    free()
    evict(cfg, "diar")
    turns = []
    for s, e, spk in raw:
        if turns and turns[-1][2] == spk and s - turns[-1][1] < 1.0:
            turns[-1][1] = e
        else:
            turns.append([s, e, spk])
    return turns


def split_turns(turns, cfg):
    segs = []
    for s, e, spk in turns:
        if e - s < cfg.min_seg:
            continue
        n = int(np.ceil((e - s) / cfg.max_chunk))
        step = (e - s) / n
        for i in range(n):
            segs.append({"start": s + i * step, "end": s + (i + 1) * step, "spk": spk})
    return segs


def label_speakers(segs, doctor="first", interruptions=True):
    """Doctor / Patient / Companion / Third party, and mark walk-in asides. See speakers.py."""
    roles = speakers.assign_roles(segs, doctor)
    if not interruptions:
        for s in segs:
            s["aside"] = None
    return roles


# ---------------------------------------------------------------- language ID (Whisper, ID only)
def detect_languages(audio, segs, cfg):
    """Whisper (via transformers) used only to pick the most likely language among cfg.shortlist."""
    if len(cfg.shortlist) == 1:              # one expected language: no model needed
        for s in segs:
            s["lang"], s["lang_conf"] = cfg.shortlist[0], 1.0
        return
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    repo = f"openai/whisper-{cfg.lid_model}"
    dtype = torch.float16 if DEVICE == "cuda" else torch.float32
    proc, model = _load(f"lid-{repo}", lambda: (
        WhisperProcessor.from_pretrained(repo),
        WhisperForConditionalGeneration.from_pretrained(repo, torch_dtype=dtype).to(DEVICE).eval()), cfg)
    lang_ids = {l: proc.tokenizer.convert_tokens_to_ids(f"<|{l}|>") for l in cfg.shortlist}
    start = torch.tensor([[model.generation_config.decoder_start_token_id]], device=DEVICE)
    todo = []
    for s in segs:
        if s["end"] - s["start"] < cfg.lid_min_s:      # too short for reliable detection (<1 s: 38% of Tamil read as English)
            s["lang"] = None
        elif len(cfg.shortlist) == 1:        # nothing to choose between
            s["lang"], s["lang_conf"] = cfg.shortlist[0], 1.0
        else:
            todo.append(s)
    bs = 8
    all_probs = {}
    for k in range(0, len(todo), bs):
        batch = todo[k:k + bs]
        chunks = [_level_chunk(audio[int(s["start"] * SR):int(s["end"] * SR)][:30 * SR]) for s in batch]
        feats = proc(chunks, sampling_rate=SR, return_tensors="pt").input_features.to(DEVICE, dtype)
        with torch.no_grad():
            logits = model(input_features=feats, decoder_input_ids=start.expand(len(batch), -1)).logits[:, -1]
        for s, row in zip(batch, logits):
            p = torch.softmax(torch.stack([row[lang_ids[l]] for l in cfg.shortlist]).float(), dim=0).tolist()
            all_probs[id(s)] = dict(zip(cfg.shortlist, p))
    for s in todo:
        probs = all_probs[id(s)]
        best = max(probs, key=probs.get)
        if s["end"] - s["start"] < cfg.lid_short_s:
            # 1-2 s turns used to inherit the speaker's language, so "Okay doctor" came out in Tamil script.
            # Accept the detection only when it is very sure (English >= lid_short_en_conf, other >= 0.9).
            ok = probs["en"] >= cfg.lid_short_en_conf if best == "en" else probs[best] >= 0.9
            s["lang"], s["lang_conf"] = (best, probs[best]) if ok else (None, None)
            continue
        non_en = [l for l in cfg.shortlist if l != "en"]
        if best == "en" and non_en:
            runner = max(non_en, key=probs.get)
            # A code-mixed turn ("Salt குறைக்கணுமா டாக்டர்?") splits the vote. Whisper-English would
            # transcribe the Tamil half as nonsense, so send the whole turn to the Indic engine and let
            # code_mix.py recover the English words from its output.
            if probs["en"] < cfg.en_min_conf or probs[runner] >= cfg.mixed_margin:
                s["mixed"] = probs[runner] >= cfg.mixed_margin
                best = runner
        s["lang"], s["lang_conf"] = best, probs[best]
    del model
    free()
    evict(cfg, "lid")
    last = {}
    for s in segs:                            # short segments inherit the speaker's language
        if s["lang"]:
            last[s["spk"]] = s["lang"]
    carry = {}
    for s in segs:
        if s["lang"]:
            carry[s["spk"]] = s["lang"]
        else:
            s["lang"] = carry.get(s["spk"]) or last.get(s["spk"]) or cfg.shortlist[0]


# ---------------------------------------------------------------- ASR engines
def _chunk(audio, s):
    return _pad(_level_chunk(audio[int(s["start"] * SR):int(s["end"] * SR)]))


def run_parrotlet(audio, segs, idxs, cfg):
    from transformers import AutoModel
    model = _load("parrotlet", lambda: AutoModel.from_pretrained(
        PARROTLET_REPO, trust_remote_code=True, device_map="auto", token=cfg.hf_token), cfg)
    for i in idxs:
        try:
            segs[i]["text"] = _txt(model.transcribe(_chunk(audio, segs[i]), SR))
        except Exception as e:
            segs[i]["text"] = f"[ASR error: {e}]"
    del model
    free()


def run_indic(audio, segs, idxs, cfg, key="text", decoder="rnnt"):
    # FLOW2_INDIC_URL points at scribe/ft/asr_service.py, which serves a fine-tuned NeMo .nemo
    # checkpoint. The in-process path below loads the stock ONNX/transformers IndicConformer, which
    # cannot load a .nemo, so the two runtimes are kept apart like this.
    url = (os.environ.get("FLOW2_INDIC_URL") or "").strip()
    if url:
        return _run_indic_http(audio, segs, idxs, key, decoder, url.rstrip("/"))
    from transformers import AutoModel
    model = _load("indic", lambda: AutoModel.from_pretrained(INDIC_REPO, trust_remote_code=True,
                                                             token=cfg.hf_token), cfg)
    for i in idxs:
        s = segs[i]
        try:
            wav = torch.from_numpy(_chunk(audio, s))[None]
            s[key] = _txt(model(wav, s["lang"], decoder))
        except Exception as e:
            s[key] = f"[ASR error: {e}]"
    del model
    free()


def _run_indic_http(audio, segs, idxs, key, decoder, url):
    """Transcribe turns on the local NeMo service (one clip per request: batching changes the
    shorter clip's features in this fork, see asr_audit.py)."""
    import base64
    import io as _io

    import requests
    import soundfile as _sf

    total = 0.0
    for i in idxs:
        s = segs[i]
        try:
            buf = _io.BytesIO()
            _sf.write(buf, np.asarray(_chunk(audio, s), dtype="float32"), SR, format="WAV",
                      subtype="FLOAT")
            r = requests.post(f"{url}/transcribe", timeout=300,
                              json={"wav_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
                                    "decoder": decoder})
            r.raise_for_status()
            j = r.json()
            total += float(j.get("asr_s") or 0.0)
            s[key] = _txt(j["text"])
        except Exception as e:                       # noqa: BLE001
            s[key] = f"[ASR error: {e}]"
    if segs:
        segs[0].setdefault("asr_note", f"{len(idxs)} turns via {url}, {total:.2f} s model time")


def run_jivi(audio, segs, idxs, cfg):
    """Jivi AudioX-South (Whisper-based; Tamil, Telugu, Kannada, Malayalam). Batched, longest-first."""
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    dtype = torch.float16 if DEVICE == "cuda" else torch.float32
    def load():
        m = WhisperForConditionalGeneration.from_pretrained(JIVI_REPO, torch_dtype=dtype, token=cfg.hf_token
                                                            ).to(DEVICE).eval()
        m.config.forced_decoder_ids = None
        return WhisperProcessor.from_pretrained(JIVI_REPO, token=cfg.hf_token), m
    proc, model = _load("jivi", load, cfg)
    order = sorted(idxs, key=lambda i: segs[i]["end"] - segs[i]["start"], reverse=True)
    bs = 8 if DEVICE == "cuda" else 1
    for lang in sorted({segs[i]["lang"] for i in order}):          # one language per batch
        group = [i for i in order if segs[i]["lang"] == lang]
        for k in range(0, len(group), bs):
            batch = group[k:k + bs]
            try:
                feats = proc([_chunk(audio, segs[i]) for i in batch], sampling_rate=SR,
                             return_tensors="pt").input_features.to(DEVICE, dtype)
                with torch.no_grad():
                    ids = model.generate(feats, task="transcribe", language=lang, num_beams=1,
                                         max_new_tokens=220)
                for i, t in zip(batch, proc.batch_decode(ids, skip_special_tokens=True)):
                    segs[i]["text"] = _txt(t)
            except Exception as e:
                for i in batch:
                    segs[i]["text"] = f"[ASR error: {e}]"
    del model
    free()


def run_whisper_en(audio, segs, idxs, cfg):
    from transformers import pipeline
    name = cfg.whisper_en_model if DEVICE == "cuda" else "openai/whisper-small"
    asr = _load(f"whisper_en-{name}", lambda: pipeline(
        "automatic-speech-recognition", model=name, chunk_length_s=30,
        torch_dtype=torch.float16 if DEVICE == "cuda" else torch.float32,
        device=0 if DEVICE == "cuda" else -1), cfg)
    for i in idxs:
        out = asr({"raw": _chunk(audio, segs[i]), "sampling_rate": SR},
                  generate_kwargs={"language": "english", "task": "transcribe"})
        segs[i]["text"] = out["text"].strip()
    del asr
    free()


# ---------------------------------------------------------------- pipeline
def ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def normalize_code_mix(segs, cfg):
    """Recover the English words the ASR wrote in Indic script. Never overwrites `text`.

    Sets `text_norm` (what the translator and the note generator read), `code_mix` (every
    substitution, for the doctor to check) and `code_mix_unresolved` (English-shaped words no lexicon
    entry explains, i.e. the ASR probably mangled a drug name).
    """
    gl = cfg.glossary_path if cfg.glossary_path and os.path.exists(cfg.glossary_path) else None
    for s in segs:
        txt = s.get("text", "")
        if not txt or txt.startswith("[ASR error"):
            s["text_norm"] = txt
            continue
        if not cfg.code_mix:
            s["text_norm"] = code_mix.units(txt)
            continue
        s["text_norm"], s["code_mix"], s["code_mix_unresolved"] = code_mix.normalize(txt, gl)


def _src(s):
    """Text the translator and note writer read. NFC only (canonical, lossless): it joins a Tamil vowel sign that an ASR
    engine emitted as two code points. NFKC is not used, it can change meaning and both translators' tokenizers already
    apply it. On the 1,413 Tamil strings tested (typed scripts, IndicConformer output, stored snapshots) NFC changes none."""
    return unicodedata.normalize("NFC", s.get("text_norm") or s.get("text", ""))


def translate_with_ollama(segs, cfg, model=None):
    """Fallback translator: needs Ollama running with the model pulled. Less accurate than IndicTrans2."""
    import requests
    model = model or cfg.ollama_model
    for s in segs:
        txt = _src(s)
        if not txt or txt.startswith("[ASR error") or s["lang"] == "en" or not code_mix.needs_translation(txt):
            s["english"] = _finish_english(txt)
            continue
        prompt = (f"Translate this {s['lang']} text from a doctor-patient consultation into English. "
                  f"Some words are already in English; keep those, and keep every drug name, dose and "
                  f"number exactly as written. Do not add anything. Output only the translation."
                  f"\n\n{txt}")
        try:
            r = requests.post("http://localhost:11434/api/chat", timeout=300, json={
                "model": model, "stream": False, "options": {"temperature": 0},
                "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            out = _finish_english(r.json()["message"]["content"].strip())
            s["english"] = out + "  (LLM translation, verify)"
            s["translation_review"] = _missing(txt, out)
        except Exception as e:
            s["english"] = f"[translation unavailable: install IndicTransToolkit or start Ollama ({e.__class__.__name__})]"
            s["translation_failed"] = True


VOCATIVES = {"டாக்டர்", "டாக்டரே", "டாக்டர", "डॉक्टर", "doctor", "dr", "sir", "madam", "ma'am"}
FILLERS = {"ஆ", "ஏ", "ம்", "ம்ம்", "அ", "உம்", "ஊ", "अ", "आ", "उम", "हम्म"}   # leading hesitation sounds

# Tamil clause-final endings. Indic ASR emits no punctuation, so a turn arrives as one long run of
# words; IndicTrans2 is a sentence model and silently drops the second half ("இருமல் இருக்கா? Any
# vomiting?" came back as just "Do you have a cough?"). Splitting here is what makes both survive.
CLAUSE_END = ("க்கா", "ச்சா", "ுமா", "ங்களா", "ாமா", "ுதா", "ிறதா", "ல்லையா", "ந்தா", "ட்டா",
              "ுங்க", "ுங்கள்", "ிறது", "ருக்கு", "ில்லை", "ேன்", "ோம்", "ாங்க", "ச்சு", "ुंगा", "ा है")


def _strip_vocatives(words):
    """'வேர்வை இல்ல டாக்டர்' must not become 'It is not a doctor'. A form of address carries no content."""
    return [w for w in words if w.strip(".,?!").casefold() not in VOCATIVES]


def split_clauses(text, enabled=True):
    parts = [p.strip() for p in re.split(r"(?<=[.?!।])\s+", text) if p.strip()]
    if not enabled:
        return parts or [text]
    out = []
    for part in parts or [text]:
        words, cur = part.split(), []
        if len(words) < 4:
            out.append(part)
            continue
        for i, w in enumerate(words):
            cur.append(w)
            core = w.strip(".,?!")
            if i < len(words) - 1 and any(core.endswith(e) for e in CLAUSE_END):
                out.append(" ".join(cur))
                cur = []
        if cur:
            out.append(" ".join(cur))
    clauses = [" ".join(_strip_vocatives(c.split())) for c in out if c.strip()]
    clauses = [c for c in clauses if c.strip()]          # a clause that was only "doctor" adds nothing
    return clauses or [text]


def _protected(text):
    """Numbers and English words in the source: these must survive translation unchanged."""
    items = set(re.findall(r"\d+(?:\.\d+)?", text))
    items |= {w for w in re.findall(r"[A-Za-z][A-Za-z'\-]{2,}", text)
              if w.casefold() not in VOCATIVES}
    return items


def _missing(src, out):
    """Numbers and English words of the source that are absent from the output. Numbers must match as whole
    numbers (500 is not "found" inside 1500 or 5000)."""
    low = (out or "").casefold()

    def present(x):
        if x[:1].isdigit():
            return re.search(rf"(?<![\d.]){re.escape(x)}(?![\d]|\.\d)", low) is not None
        return x.casefold() in low
    return sorted(x for x in _protected(src) if not present(x))


def translation_failed(english):
    """The English field holds an error message or a placeholder, not a translation."""
    return (english or "").lstrip().startswith(("[translation", "[ASR error"))


def final_english(s):
    """The English of one segment exactly as the transcript and the note see it (an accepted post-edit counts).
    The API returns this same text per segment, so segments and note cannot disagree."""
    return (s["english_edited"] if s.get("edit_status") == "accepted" else s.get("english")) or s.get("text", "")


def _finish_english(text):
    """Tidy the English a note is written from: 'One Hundred and Two' -> '102', 'milligrams' -> 'mg'."""
    if not text:
        return text
    out = code_mix.units(code_mix.numerize(text.strip()))
    out = re.sub(r"\s+", " ", re.sub(r"\s+([.,?!])", r"\1", out)).strip()
    return out[:1].upper() + out[1:] if out else out


def hybrid_translate(clause, gen):
    """Translate only the Indic runs; leave the English runs exactly where they are.

    Choppier than a whole-sentence translation, but a dose or a drug name cannot be lost, so this is
    the fallback used whenever the fluent attempt drops content. `gen` takes Indic text, returns English.
    """
    runs, cur, cur_indic = [], [], None
    for tok in clause.split():
        ind = code_mix.needs_translation(tok)
        if cur and ind != cur_indic:
            runs.append((cur_indic, " ".join(cur)))
            cur = []
        cur_indic = ind
        cur.append(tok)
    if cur:
        runs.append((cur_indic, " ".join(cur)))
    out = [gen(chunk) if ind else chunk for ind, chunk in runs]
    return " ".join(x for x in out if x and not x.startswith("[translation error")).strip()


def strip_fillers(clause):
    words = clause.split()
    while words and words[0] in FILLERS:
        words = words[1:]
    return " ".join(words) or clause


def translate_clause(clause, gen):
    """One clause -> (English, needs_review). Prefers the fluent translation, falls back to hybrid."""
    if not code_mix.needs_translation(clause):
        return clause, False                        # already English: never round-trip it
    clause = strip_fillers(clause)
    fluent = gen(clause)
    bad = _bad_translation(clause, fluent)
    lost = _missing(clause, fluent)
    if not bad and not lost:
        return fluent, False
    alt = hybrid_translate(clause, gen)
    if alt and not _bad_translation(clause, alt) and len(_missing(clause, alt)) <= len(lost):
        return alt, True
    if not bad:
        return fluent, True
    return "[translation failed - read the original text]", True


def translate_segment(txt, gen, split=True):
    """A whole turn -> (English, needs_review), one clause at a time."""
    outs, review = [], False
    for clause in split_clauses(txt, split):
        o, r = translate_clause(clause, gen)
        outs.append(o)
        review = review or r
    joined = " ".join(o.strip() for o in outs if o.strip())
    return re.sub(r"\s+([.,?!])", r"\1", joined).strip(), review


def _bad_translation(src, out):
    """Detect degenerate seq2seq output such as 'Ahhhhhhhh...' or endless repetition."""
    if not out or not out.strip():
        return True
    if out.lstrip().startswith("[translation"):      # an error message from gen(), never a translation
        return True
    if re.search(r"(.)\1{7,}", out):
        return True
    words = out.split()
    if any(len(w) > 30 for w in words):
        return True
    if len(words) > 4 * max(3, len(src.split())) + 10:
        return True
    if len(words) >= 6 and len(set(words)) / len(words) < 0.4:
        return True
    return False


def _indictrans_backend(repo, cfg):
    """IndicTrans2 (opt-in): returns (gen, gen_batch, model), or (None, None, None) to use the Ollama fallback."""
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    try:
        try:
            from IndicTransToolkit.processor import IndicProcessor
        except ImportError:
            from IndicTransToolkit import IndicProcessor
    except ImportError:
        # The LLM translator is less validated and has invented doses and symptoms in tests, so it is opt-in.
        if not _env("ALLOW_LLM_TRANSLATION_FALLBACK", False, bool):
            raise SystemExit("IndicTransToolkit is not installed, so Tamil/Indic speech cannot be translated safely. "
                             "Install it (see README), or set ALLOW_LLM_TRANSLATION_FALLBACK=true to accept the "
                             "less accurate local LLM translator (every line is then marked 'verify').")
        print("IndicTransToolkit is not installed -> using the local LLM (Ollama) for translation (lower quality).")
        return None, None, None
    dtype = torch.float16 if DEVICE == "cuda" else torch.float32
    tok, model, ip = _load(f"translator-{repo}", lambda: (
        AutoTokenizer.from_pretrained(repo, trust_remote_code=True, token=cfg.hf_token),
        AutoModelForSeq2SeqLM.from_pretrained(repo, trust_remote_code=True,
                                              torch_dtype=dtype, token=cfg.hf_token).to(DEVICE).eval(),
        IndicProcessor(inference=True)), cfg)
    if cfg.translate_beams and cfg.translate_beams > 1:
        print(f"{repo}: beam search is not usable in this stack -> decoding greedily "
              f"(ignoring translate_beams={cfg.translate_beams})", flush=True)

    def gen(text, src):
        batch = ip.preprocess_batch([text], src_lang=src, tgt_lang="eng_Latn")
        inp = tok(batch, truncation=True, padding="longest", return_tensors="pt",
                  return_attention_mask=True).to(DEVICE)
        n_in = int(inp["input_ids"].shape[1])
        err = "[translation error]"
        # IndicTrans2's custom remote code is only stable with greedy decoding and use_cache=False on
        # transformers 4.57: the cache path raises "'NoneType' object has no attribute 'shape'", and
        # beam search without the cache hangs. Do not "optimise" these two settings.
        for use_cache in (False,):            # some transformers versions break with the cache
            try:
                with torch.no_grad():
                    out = model.generate(**inp, use_cache=use_cache, min_length=0,
                                         max_length=min(256, max(24, 3 * n_in)),   # length tied to the input
                                         num_beams=1, num_return_sequences=1,
                                         no_repeat_ngram_size=3, repetition_penalty=1.1)
                dec = tok.batch_decode(out, skip_special_tokens=True, clean_up_tokenization_spaces=True)
                return ip.postprocess_batch(dec, lang="eng_Latn")[0]
            except Exception as e:
                err = f"[translation error: {e}]"
        return err

    def gen_batch(texts, src):
        """Translate many clauses in one forward pass; same settings as gen()."""
        try:
            batch = ip.preprocess_batch(texts, src_lang=src, tgt_lang="eng_Latn")
            inp = tok(batch, truncation=True, padding="longest", return_tensors="pt",
                      return_attention_mask=True).to(DEVICE)
            n_in = int(inp["input_ids"].shape[1])
            with torch.no_grad():
                out = model.generate(**inp, use_cache=False, min_length=0,   # see gen(): greedy + no cache only
                                     max_length=min(256, max(24, 3 * n_in)),
                                     num_beams=1, num_return_sequences=1,
                                     no_repeat_ngram_size=3, repetition_penalty=1.1)
            dec = tok.batch_decode(out, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            return ip.postprocess_batch(dec, lang="eng_Latn")
        except Exception:
            return [gen(t, src) for t in texts]
    return gen, gen_batch, model


def _madlad_backend(repo, cfg):
    """MADLAD-400 (T5): returns (gen, gen_batch, model). The language is implied by the source text, the target is the
    "<2en>" prefix, so no per-language code is needed."""
    from transformers import AutoTokenizer, T5ForConditionalGeneration
    dtype = torch.float16 if DEVICE == "cuda" else torch.float32
    tok, model = _load(f"translator-{repo}", lambda: (
        AutoTokenizer.from_pretrained(repo, token=cfg.hf_token),
        T5ForConditionalGeneration.from_pretrained(repo, torch_dtype=dtype, token=cfg.hf_token).to(DEVICE).eval()), cfg)

    def run(texts, use_cache=True):
        inp = tok(["<2en> " + t for t in texts], return_tensors="pt", padding=True, truncation=True,
                  max_length=256).to(DEVICE)
        n_in = int(inp["input_ids"].shape[1])
        with torch.no_grad():
            out = model.generate(**inp, use_cache=use_cache, max_new_tokens=min(200, max(24, 3 * n_in)),
                                 num_beams=cfg.translate_beams, no_repeat_ngram_size=3)
        return tok.batch_decode(out, skip_special_tokens=True)

    def gen(text, src):
        err = "[translation error]"
        for use_cache in (True, False):       # some transformers versions break with the cache
            try:
                return run([text], use_cache)[0]
            except Exception as e:
                err = f"[translation error: {e}]"
        return err

    def gen_batch(texts, src):
        try:
            return run(texts)
        except Exception:
            return [gen(t, src) for t in texts]
    return gen, gen_batch, model


def translate_to_english(segs, cfg):
    repo = cfg.translator or MADLAD_REPO
    if "indictrans" not in repo.lower():
        gen, gen_batch, model = _madlad_backend(repo, cfg)
    else:
        gen, gen_batch, model = _indictrans_backend(repo, cfg)
        if gen is None:
            return translate_with_ollama(segs, cfg)

    cache = {}

    def cached(text, src):
        hit = cache.get((src, text))
        return hit if hit is not None else gen(text, src)

    pending = {}                                  # src -> clauses, so each batch is one language
    for s in segs:
        txt = _src(s)
        src = LANG_CODE.get(s.get("lang"))
        if txt and not txt.startswith("[ASR error") and src and s["lang"] != "en" and code_mix.needs_translation(txt):
            for c in split_clauses(txt, cfg.split_clauses):
                if code_mix.needs_translation(c):
                    pending.setdefault(src, set()).add(strip_fillers(c))
    for src, clauses in pending.items():
        ordered = sorted(clauses, key=len)
        for k in range(0, len(ordered), 16):
            part = ordered[k:k + 16]
            for t, o in zip(part, gen_batch(part, src)):
                cache[(src, t)] = o

    for s in segs:
        txt = _src(s)
        if not txt or txt.startswith("[ASR error"):
            s["english"] = txt
            continue
        if s["lang"] == "en" or not code_mix.needs_translation(txt):
            s["english"] = _finish_english(txt)     # code-mix recovery already left it in English
            continue
        src = LANG_CODE.get(s["lang"])
        if not src:
            s["english"] = "(no translation available for this language)"
            continue
        out, s["translation_retry"] = translate_segment(txt, lambda t: cached(t, src), cfg.split_clauses)
        s["english"] = _finish_english(out)
        s["translation_review"] = _missing(txt, s["english"])
        s["translation_failed"] = translation_failed(s["english"])
    del model
    free()


def _ollama_post_edit(source, literal, terms, cfg):
    import requests
    user = pe.POST_EDIT_USER_PROMPT.format(glossary_list=pe.reviewed_glossary(terms), source=source, literal=literal)
    r = requests.post("http://localhost:11434/api/chat", timeout=300, json={
        "model": cfg.ollama_model, "stream": False,
        "options": {"temperature": 0.0, "top_p": 0.1, "num_ctx": 8192},
        "messages": [{"role": "system", "content": pe.POST_EDIT_SYSTEM_PROMPT},
                     {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["message"]["content"]


def post_edit_translation(segs, cfg):
    """Optional LLM clean-up of the English. Writes ONLY s["english_edited"] and s["edit_status"].

    `english` (IndicTrans2) and `text_norm` (code-mix-normalized source) are never touched.
    edit_status: off | skipped | accepted | rejected. english_text() uses the edit only when accepted.
    """
    for s in segs:
        raw = s.get("english") or ""
        s["english_edited"], s["edit_status"] = raw, "off"
        src = _src(s)
        # Always on, with or without the LLM: a Tamil negation that the translation lost is the most dangerous
        # silent error, and this check is free (flag only, nothing is edited).
        if raw and not translation_failed(raw) and s.get("lang") not in (None, "en") and code_mix.needs_translation(src):
            raw_plain = _finish_english(re.sub(r"\s*\(LLM translation, verify\)$", "", raw))
            if pe.negation_review(src, raw_plain, s.get("lang")):
                s["negation_review"] = True
        if not cfg.post_edit:
            continue
        if not raw or raw.startswith("[") or s.get("lang") == "en" or not code_mix.needs_translation(src or ""):
            s["edit_status"] = "skipped"             # already English, or nothing usable to edit
            continue
        raw_n = _finish_english(re.sub(r"\s*\(LLM translation, verify\)$", "", raw))
        if pe.negation_review(src, raw_n, s.get("lang")):
            s["negation_review"] = True              # IndicTrans2 itself may have lost a negation
        try:
            out = pe.clean_llm_line(_ollama_post_edit(src, raw_n, s.get("terms"), cfg))
        except Exception as e:
            s["edit_status"], s["edit_reason"] = "rejected", f"LLM unavailable ({e.__class__.__name__})"
            s["english_edited"] = raw + pe.REJECTED_SUFFIX
            continue
        out = _finish_english(out)                   # same normalization on both sides before comparing
        reason = None
        if not out or code_mix.needs_translation(out):
            reason = "empty, multi-line or still in Indic script"
        elif not pe.verify_negation_parity(src, raw_n, out, s.get("lang")):
            reason = "negation changed"
        elif not pe.numbers_preserved(raw_n, out):
            reason = "numbers changed"
        elif not pe.meaning_preserved(raw_n, out):
            reason = "a word was swapped for its opposite"
        elif not pe.sane_length(raw_n, out):
            reason = "length changed too much"
        elif set(_missing(src, out)) - set(_missing(src, raw_n)):
            reason = "dropped a source word or number"
        if reason:
            s["edit_status"], s["edit_reason"] = "rejected", reason
            s["english_edited"] = raw + pe.REJECTED_SUFFIX
        else:
            s["edit_status"], s["english_edited"] = "accepted", out


def _term_note(s):
    t = s.get("terms") or []
    if not t:
        return ""
    return "  [glossary: " + ", ".join(x["english"] + ("" if x["exact"] else "?") for x in t) + "]"


def english_text(segs, include_aside=False):
    """English-only transcript: the input the note is written from.

    A walk-in's question and the doctor's answer to it are about someone else, so by default they are
    left out of this patient's note and reported separately by `aside_text`.
    """
    def en(s):      # a post-edit counts only when it passed every safety check
        e = final_english(s)
        if translation_failed(e) and s.get("text") and not s["text"].startswith("[ASR error"):
            # never hand an error message to the note writer as if it were speech
            return f"[could not be translated; original {s.get('lang')} text follows] {s['text']}"
        return e
    return "\n".join(f"[{ts(s['start'])}] {s['role']}: {en(s)}{_term_note(s)}"
                     for s in segs if s.get("text") and (include_aside or not s.get("aside")))


ORIGINAL_MARK = "(original"      # starts the extra line note_source() adds under a translated turn


def _needs_original(s):
    """The English of this turn is shaky: failed, machine-guessed, rejected edit, or something lost in translation."""
    e = s.get("english") or ""
    return bool(translation_failed(e) or s.get("translation_review") or s.get("negation_review")
                or s.get("edit_status") == "rejected" or e.endswith("(LLM translation, verify)"))


def note_source(segs, include_aside=False, mode=None):
    """What the note writer reads. NOTE_INPUT in .env picks it:
      english  (default)  the English transcript, exactly english_text()
      both                every translated turn also carries its original text on a second line
      flagged             only turns whose English is shaky (see _needs_original) carry the original
    The English line is always there; the original is added under it. Guard checks still use english_text()."""
    mode = (mode or _env("NOTE_INPUT", "english") or "english").strip().lower()
    if mode not in ("both", "flagged"):
        return english_text(segs, include_aside)
    out = []
    for s in segs:
        if not s.get("text") or (s.get("aside") and not include_aside):
            continue
        e = final_english(s)
        if translation_failed(e) and s.get("text") and not s["text"].startswith("[ASR error"):
            e = f"[could not be translated; original {s.get('lang')} text follows] {s['text']}"
        line = f"[{ts(s['start'])}] {s['role']}: {e}{_term_note(s)}"
        if s["text"] != e and not s["text"].startswith("[ASR error") and (mode == "both" or _needs_original(s)):
            line += f"\n    {ORIGINAL_MARK} {s.get('lang') or 'source'}: {s['text']})"
        out.append(line)
    return "\n".join(out)


def aside_text(segs):
    """The interruptions, kept apart from the patient's record. Empty string when there were none."""
    groups = speakers.interruptions(segs)
    if not groups:
        return ""
    out = ["# Interruptions during the consultation",
           "",
           "Someone other than the patient spoke to the doctor while this consultation was in progress.",
           "These lines are about a DIFFERENT person, so they were left out of the patient's note.",
           "Check that the split is right before relying on either document.", ""]
    for g in groups:
        out.append(f"## Interruption {g['id']}  [{ts(g['start'])} - {ts(g['end'])}]  "
                   f"speakers: {', '.join(x for x in g['speakers'] if x)}")
        for line in g["lines"]:
            out.append(f"- [{ts(line['start'])}] {line['role']}: {line['english']}")
            if line["english"] != line["text"]:
                out.append(f"      heard: {line['text']}")
        out.append("")
    return "\n".join(out)


def warm_up_front_end(cfg):
    """Load the front-end models (diarization, Silero VAD, language ID) in parallel and push a few seconds of noise
    through each, so the first real job does not pay for imports, disk reads and CUDA start-up (about 14 s of a
    22 s first job on the test machine). Needs CACHE_MODELS (the models must stay loaded) and is off with WARMUP=false.
    Never raises: a model that fails here is simply loaded by the first job, as before."""
    if not cfg.cache_models or not _env("WARMUP", True, bool):
        return {}
    import vad
    noise = (np.random.RandomState(0).randn(SR * 6) * 0.05).astype(np.float32)
    seg = [{"start": 0.0, "end": 5.0, "spk": 0}]
    steps = {"diarization": lambda: diarize(noise, cfg),
             "silero vad": lambda: vad.trim_segments(noise, [dict(s) for s in seg]),
             "language id": lambda: detect_languages(noise, [dict(s) for s in seg], cfg)}
    done = {}

    def run(name, fn):
        t = time.perf_counter()
        try:
            fn()
        except BaseException as e:
            print(f"[warm-up] {name} skipped ({e.__class__.__name__})", flush=True)
        done[name] = round(time.perf_counter() - t, 2)
    threads = [threading.Thread(target=run, args=kv, daemon=True) for kv in steps.items()]
    t = time.perf_counter()
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    print(f"[warm-up] front-end models ready in {time.perf_counter() - t:.1f}s {done}", flush=True)
    return done


def transcribe(audio_path, cfg):
    with stage("load audio"):
        audio = load_audio(audio_path)
    print(f"[time] audio length: {len(audio) / SR:.0f}s", flush=True)
    with stage("diarization"):
        segs = split_turns(diarize(audio, cfg), cfg)
    doctor = cfg.doctor
    _TIMING.voice = None
    if cfg.doctor_voice is not None:
        # Never fails the job: any problem here falls back to the "first speaker / chosen order" rule.
        try:
            import voiceprint
            with stage("doctor voice match"):
                m = voiceprint.match_speakers(audio, segs, cfg.doctor_voice, cfg.voice_threshold, cfg.hf_token)
            _TIMING.voice = m
            if m["speaker"] is None and m["score"] is not None and m["score"] < cfg.voice_not_doctor_below:
                # Every voice that could be scored is clearly not this doctor (real data: other people scored
                # 0.17-0.30, the doctor 0.5-0.8). Guessing "first speaker = Doctor" would put the patient's
                # words under Doctor, so nobody is labelled Doctor.
                doctor = "none"
                m["doctor_absent"] = True
            if m["speaker"] is not None:
                for s in segs:                      # other pieces of the doctor's voice are not a second person
                    if s["spk"] in m.get("same", []):
                        s["spk"] = m["speaker"]
                doctor = str(speakers._order(segs).index(m["speaker"]))
        except Exception as e:
            _TIMING.voice = {"speaker": None, "score": None, "scores": {}, "error": e.__class__.__name__}
    label_speakers(segs, doctor, cfg.interruptions)
    _TIMING.vad_dropped = 0
    _TIMING.dropouts_filled = 0
    if cfg.vad_trim:
        import vad
        with stage("VAD trim"):
            segs, _TIMING.vad_dropped = vad.trim_segments(audio, segs)
    return process_segments(audio, segs, cfg)


def get_dropouts_filled():
    return getattr(_TIMING, "dropouts_filled", 0)


def get_vad_dropped():
    """Segments removed for containing no speech, for the job just run on this thread."""
    return getattr(_TIMING, "vad_dropped", 0)


def get_voice_match():
    """Result of the doctor voice match for the job just run on this thread, or None if none was attempted."""
    return getattr(_TIMING, "voice", None)


def fill_dropouts(audio, segs, cfg):
    """IndicConformer sometimes writes almost nothing for a long turn (2 of 190 real segments: 5 words for 13 s, 7 words
    for 20 s; Jivi wrote 36 and 26). For those turns ask Jivi as well and keep its text only if it has at least 1.8x
    the words. Jivi is not used for anything else: its colloquial spelling translates worse than IndicConformer's."""
    cand = [i for i, s in enumerate(segs) if s.get("engine") == "indic" and s["end"] - s["start"] >= 8
            and len((s.get("text") or "").split()) / (s["end"] - s["start"]) < 1.0]
    if not cand:
        return 0
    old = {i: segs[i].get("text", "") for i in cand}
    used = 0
    try:
        with stage("ASR dropout check (Jivi)"):
            run_jivi(audio, segs, cand, cfg)
        for i in cand:
            new = segs[i].get("text") or ""
            if not new.startswith("[ASR error") and len(new.split()) >= 1.8 * max(1, len(old[i].split())):
                segs[i]["asr_note"] = "The first speech model wrote very little for this turn; a second model was used."
                used += 1
            else:
                segs[i]["text"] = old[i]
    except BaseException as e:                       # never fail the job for a safety net
        for i in cand:
            segs[i]["text"] = old[i]
        print(f"[dropout check] skipped ({e.__class__.__name__})", flush=True)
    for k in [k for k in _MODELS if k == "jivi" or k.startswith("jivi-")]:
        del _MODELS[k]                               # always free it again: about 3 GB of VRAM
    free()
    return used

def process_segments(audio, segs, cfg):
    """Everything after diarization. segs need start, end, spk, role (and optionally a preset 'lang')."""
    engine = cfg.engine
    outside = sorted(set(cfg.shortlist) - PARROTLET_LANGS)
    if outside and engine != "indic":
        # Parrotlet cannot do these languages, and mixing engines inside one consultation changes the
        # transcription style from turn to turn. One engine for the whole encounter.
        print(f"Expected languages {outside} are outside Parrotlet's set -> using the Indic engine for the whole encounter.")
        engine = "indic"
    if engine == "auto" and set(cfg.shortlist) <= PARROTLET_LANGS:
        engine = "parrotlet"                  # one model covers everything
        print("All expected languages are covered by Parrotlet -> using it for all segments.")
    if engine != "parrotlet" or cfg.compare or cfg.translate:   # translation needs to know the language
        if not all(x.get("lang") for x in segs):               # skip when languages are already known
            with stage("language ID"):
                detect_languages(audio, segs, cfg)
    else:
        for s in segs:
            s["lang"] = "auto"

    for s in segs:
        if engine == "parrotlet":
            s["engine"] = "parrotlet"
        elif engine == "indic":
            s["engine"] = "whisper_en" if s["lang"] == "en" else "indic"
        else:
            s["engine"] = "parrotlet" if s["lang"] in PARROTLET_LANGS else "indic"

    if cfg.south_asr == "jivi":                  # switch in .env: SOUTH_ASR=jivi
        for s in segs:
            if s["engine"] == "indic" and s["lang"] in JIVI_LANGS:
                s["engine"] = "jivi"

    for name, fn in (("parrotlet", run_parrotlet), ("indic", run_indic), ("jivi", run_jivi),
                     ("whisper_en", run_whisper_en)):
        idxs = [i for i, s in enumerate(segs) if s["engine"] == name]
        if idxs:
            print(f"{name}: {len(idxs)} segments")
            with stage(f"ASR {name}"):
                fn(audio, segs, idxs, cfg)
            evict(cfg, name)

    if cfg.dropout_guard:
        _TIMING.dropouts_filled = fill_dropouts(audio, segs, cfg)

    if cfg.compare:
        idxs = [i for i, s in enumerate(segs) if s["engine"] == "parrotlet" and s["lang"] in COMPARABLE]
        if idxs:
            run_indic(audio, segs, idxs, cfg, key="alt")

    if cfg.glossary_path and os.path.exists(cfg.glossary_path):
        from glossary import load_glossary, scan
        gl = load_glossary(cfg.glossary_path)
        for s in segs:
            if s.get("lang") == "ta" and s.get("text"):
                s["terms"] = scan(s["text"], gl)      # flags only; the transcript is never edited

    if cfg.code_mix:
        print("recovering English words written in Indic script ...")
    normalize_code_mix(segs, cfg)

    if cfg.formulary_path and os.path.exists(cfg.formulary_path):    # flags only; the text is never edited
        import formulary
        fm = formulary.cached(cfg.formulary_path)
        for s in segs:
            s["drug_flags"] = formulary.scan(_src(s), fm) if s.get("text") else []

    if cfg.translate:
        print("translating to English ...")
        with stage("translation"):
            translate_to_english(segs, cfg)
        evict(cfg, "translator")
        evict(cfg, "indictrans")        # legacy name in EVICT_AFTER_USE
        if cfg.post_edit:
            print("post-editing the English (checked: negation, numbers, source words) ...")
        with stage("post-edit"):
            post_edit_translation(segs, cfg)

    lines, aside_open = [], None
    for s in segs:
        if not s.get("text"):
            continue
        if s.get("aside") != aside_open:
            aside_open = s.get("aside")
            lines.append(f">>> INTERRUPTION {aside_open} begins - another person, NOT this patient"
                         if aside_open else ">>> back to this patient")
        flag = "?" if s.get("lang_conf") is not None and s["lang_conf"] < 0.9 else ""
        mix = "+en" if s.get("mixed") else ""
        lines.append(f"[{ts(s['start'])}] {s['role']} ({s['lang']}{mix}{flag}): {s['text']}")
        if s.get("code_mix"):
            lines.append(f"            FIXED: {code_mix.describe(s['code_mix'])}")
        if s.get("code_mix_unresolved"):
            lines.append("            UNCLEAR: " + " ".join(s["code_mix_unresolved"])
                         + "   [sounds like English the recogniser lost - check the audio]")
        if cfg.translate and s.get("english") != s.get("text"):
            lines.append(f"            EN: {s.get('english', '')}"
                         + ("   [auto-retried: check]" if s.get("translation_retry") else "")
                         + (f"   [missing from the English: {', '.join(s['translation_review'])}]"
                            if s.get("translation_review") else ""))
        if s.get("edit_status") == "accepted" and s["english_edited"] != s.get("english"):
            lines.append(f"            EN (edited): {s['english_edited']}")
        elif s.get("edit_status") == "rejected":
            lines.append(f"            [LLM edit rejected: {s.get('edit_reason')}; showing the IndicTrans2 English]")
        if s.get("negation_review"):
            lines.append("            [CHECK: the Tamil has a negation but the English does not - possible lost 'no'/'not']")
        if s.get("drug_flags"):
            import formulary
            lines.append(f"            DRUG CHECK: {formulary.describe(s['drug_flags'])}   [confirm with the doctor]")
        if s.get("terms"):
            from glossary import describe
            lines.append(f"            TERMS: {describe(s['terms'])}")
    return segs, "\n".join(lines)


# ---------------------------------------------------------------- notes
NOTE_PROMPT = """You are helping a doctor write a draft consultation note from the transcript of a doctor-patient conversation. The transcript comes from speech recognition and machine translation, so some words may be wrong.

Write a short note with these headings:
Chief complaint
History
Examination / vitals
Assessment
Plan and advice
Medicines

Use only what is in the transcript. Write "Not discussed" under a heading that was not covered. Keep the wording close to what was said. If a word, drug or number looks doubtful, keep it and add "(verify)".

"Patient" is the person being seen, "Companion" is someone answering for them, and "Doctor" is the doctor.

TRANSCRIPT:
"""

NOTE_ORIGINAL_HINT = """Some turns have a second line "(original <language>: ...)" with the words as recognised before translation. The English line is the main text. Use the original line only to resolve a doubtful word, drug, dose or negation in the English; if they disagree and you cannot tell which is right, keep the English and add "(verify)". Never write the original text in the note.

"""


def _note_prompt(transcript):
    """NOTE_PROMPT, with the explanation of the original lines only when the transcript has them."""
    if ORIGINAL_MARK not in transcript:
        return NOTE_PROMPT
    head, tail = NOTE_PROMPT.rsplit("TRANSCRIPT:\n", 1)
    return head + NOTE_ORIGINAL_HINT + "TRANSCRIPT:\n" + tail


def ollama_ready(model="qwen2.5:7b"):
    """Fail fast, with the fix, if Ollama is not running or the model is not installed."""
    import requests
    try:
        names = [m["name"] for m in requests.get("http://localhost:11434/api/tags", timeout=5).json().get("models", [])]
    except Exception:
        raise SystemExit("Ollama is not running. Start the Ollama app (or run `ollama serve`) and try again.")
    if model not in names:
        raise SystemExit(f"Ollama does not have the model '{model}'.\nEither run:  ollama pull {model}\n"
                         f"or use one you already have with  --model NAME.  Installed models: {names or 'none'}")


def notes_ollama(transcript, model="qwen2.5:7b"):
    import requests
    # Qwen3 "thinks" first by default; that reasoning would eat num_predict and leave a cut-off or empty note.
    extra = {"think": False} if model.lower().startswith("qwen3") else {}
    r = requests.post("http://localhost:11434/api/chat", timeout=900, json={
        **extra, "model": model, "stream": False, "keep_alive": _env("OLLAMA_KEEP_ALIVE", "30m"),
        # num_ctx: Ollama's small default window silently cuts the start of a long transcript, which
        # drops the chief complaint. num_predict leaves room for the full six-section note.
        "options": {"temperature": 0.1, "num_ctx": _env("NOTE_NUM_CTX", 8192, int), "num_predict": 1500},
        "messages": [{"role": "user", "content": _note_prompt(transcript) + transcript[:NOTE_MAX_CHARS]}]})
    if r.status_code == 404:
        raise SystemExit(f"Ollama does not have the model '{model}'. Run:  ollama pull {model}   (check with: ollama list)")
    r.raise_for_status()
    return r.json()["message"]["content"]


NOTE_MAX_CHARS = 24000


def draft_note_checked(en, model, notes_fn=None, asides=False, enabled=True, source=None, segments=None):
    """The one place a draft note is produced, used by the API, run_local.py and replay_recording.py, so the safeguards
    (too little speech, unsupported dose or speaker, truncation notice) apply everywhere.

    `en` is the English transcript and is what the guards check the note against. `source` (default: `en`) is what
    the note writer reads; note_source() makes it carry the original text too when NOTE_INPUT asks for that.

    -> {"note", "status" (off|ok|not_drafted|withheld|unavailable), "flags", "warnings"}
    """
    import note_guard
    out = {"note": None, "status": "off" if not enabled else "ok", "flags": [], "warnings": []}
    if not enabled:
        return out
    words = note_guard.transcript_words(en)
    if words < note_guard.MIN_WORDS:
        out.update(status="not_drafted", note=note_guard.not_enough(words))
        out["warnings"].append(f"No draft note was written: only {words} words were transcribed, too little for a note.")
        return out
    try:
        if notes_fn is None:
            ollama_ready(model)
        source = source or en
        out["note"] = (notes_fn or notes_ollama)(source, model=model)
        if asides and out["note"]:
            out["note"] += "\n\nNote: an unrelated person interrupted; their question is not recorded here."
        if out["note"]:
            # Deterministic repair of the risky parts (drug names, doses, stopped medicines, negation).
            try:
                import note_fix
                fx = note_fix.apply(out["note"], en, segments)
                out["note"] = fx["note"]
                out["repairs"] = fx["fixes"]
                guard_src = en + "\n" + note_fix.support_text(fx["medicines"])
            except Exception as e:                          # a repair bug must not lose the note
                out["warnings"].append(f"Note repair skipped: {str(e)[:200]}")
        else:
            guard_src = en
    except (Exception, SystemExit) as e:
        out.update(status="unavailable", note=None)
        out["warnings"].append(f"Draft note unavailable: {str(e)[:200]}")
        return out
    if len(source) > NOTE_MAX_CHARS:
        cut = f"The transcript ({len(source)} characters) is longer than the {NOTE_MAX_CHARS} the note writer reads, so the note covers only its first part."
        out["warnings"].append(cut + " Write the rest of the note yourself.")
        out["note"] = f"**{cut}**\n\n" + out["note"]
    out["flags"] = note_guard.check(out["note"], guard_src)
    if note_guard.should_withhold(out["note"], guard_src):
        out.update(status="withheld", note=note_guard.withheld())
        out["warnings"].append("The draft note was withheld because it contained a medicine dose or a speaker that is "
                               "not in the transcript (see 'note_flags'). The transcript is unchanged.")
    elif out["flags"]:
        out["warnings"].append(f"{len(out['flags'])} line(s) of the draft note use numbers or words that are not in the "
                               f"transcript (the speech may have been mistranslated); see 'note_flags'. Check them "
                               f"against the recording before approving.")
    return out


def notes_hf(transcript, repo="Qwen/Qwen2.5-7B-Instruct"):
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    free()
    tok = AutoTokenizer.from_pretrained(repo)
    llm = AutoModelForCausalLM.from_pretrained(
        repo, device_map="auto",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16))
    ids = tok.apply_chat_template([{"role": "user", "content": _note_prompt(transcript) + transcript[:12000]}],
                                  add_generation_prompt=True, return_tensors="pt").to(llm.device)
    gen = llm.generate(ids, max_new_tokens=800, do_sample=False)
    out = tok.decode(gen[0][ids.shape[1]:], skip_special_tokens=True)
    del llm
    free()
    return out


def save_outputs(segs, transcript, notes, out_dir="."):
    import os
    os.makedirs(out_dir, exist_ok=True)
    open(f"{out_dir}/transcript.txt", "w", encoding="utf-8").write(transcript)
    open(f"{out_dir}/transcript_english.txt", "w", encoding="utf-8").write(english_text(segs))
    json.dump(segs, open(f"{out_dir}/segments.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    asides = aside_text(segs)
    # A file from an earlier run must never sit beside this run's transcript: write it, or remove it.
    for name, content in (("interruptions.md", asides),
                          ("draft_note.md", "# DRAFT note: requires doctor review and approval\n\n" + notes if notes else "")):
        path = f"{out_dir}/{name}"
        if content:
            open(path, "w", encoding="utf-8").write(content)
        elif os.path.exists(path):
            os.remove(path)
    return bool(asides)
