"""
Flow v2 settings: the defaults in config.toml, overridden by FLOW2_* variables from scribe/.env (or the real environment, which wins).
Change behaviour in .env, not in the code. Every variable is optional; unset means "use config.toml / the default below".

  FLOW2_ASR_MODE          hybrid (default) | flex
                            hybrid = Nemotron turns -> Flex on every turn (Tamil forced) -> turns that are >= FLOW2_ENGLISH_LATIN_MIN Latin words
                                     keep Flex's text (English), all other turns are re-transcribed by IndicConformer (Tamil)
                            flex   = Flex alone on every turn (the first version of flow v2)
  FLOW2_ENGLISH_LATIN_MIN 0.7     share of Latin-letter words that makes a turn "English"
  FLOW2_FLEX_LANGS        ta      Flex language(s), comma list; one entry fixes the language, several = auto-detect per turn
                                  (default: ta for hybrid, config.toml's list for flex)
  FLOW2_FLEX_MODE         mixed   native | mixed | romanised          FLOW2_FLEX_PRECISION fp16|int8    FLOW2_FLEX_PROVIDER CUDAExecutionProvider|CPUExecutionProvider
  FLOW2_INDIC_DECODER     rnnt    rnnt | ctc  (IndicConformer decoder)
  FLOW2_DIAR_REPO         nvidia/Nemotron-3-Diarization     FLOW2_DIAR_MIN_SEGMENT_S 0.25     FLOW2_DIAR_MERGE_GAP_S 0.5
  FLOW2_DOCTOR            first   | 0-based speaker index  (who is the doctor)
  FLOW2_DOCTOR_REF        (empty) id of an enrolled doctor voice print in voice_data/ ; when set the doctor is found by voice, not by "first"
  FLOW2_DENOISE           false   DeepFilterNet before diarization
  FLOW2_NOTES             true    write the note
  FLOW2_NOTE_MODEL        (config.toml)   Ollama tag, e.g. qwen3:14b      FLOW2_NOTE_PROMPT strict | plain
  FLOW2_NOTE_KEEP_ALIVE   0       how long Ollama keeps the note model on the GPU after a note (0 = unload at once; "30m" keeps it, faster next note
                                  but the speech models of the next job then share the card with it)
  FLOW2_NOTE_NUM_CTX 8192  FLOW2_NOTE_NUM_PREDICT 1500  FLOW2_NOTE_TEMPERATURE 0.1 (plain prompt only; strict is always 0)
  FLOW2_MAIN_PYTHON       interpreter of the main environment that runs the hybrid's second stage (default: ../.venv)

  FLOW2_STREAM            0       1 = pause-chunked streaming ASR (default 0 keeps the batch flow exactly as it is).
                                  The recording is cut inside pauses, each chunk is transcribed as it closes, and the
                                  full-recording diarization then puts the text on the turns (and, by default,
                                  re-transcribes each Tamil turn whole). Needs FLOW2_ASR_MODE=hybrid and
                                  FLOW2_INDIC_URL (the IndicConformer service).
  FLOW2_STREAM_FINAL_ASR  1       1 = after diarization, re-transcribe every Tamil turn whole (batch ASR quality,
                                  ~15 s for a visit). 0 = keep the chunk text (pure streaming, ~4-5 points worse WER
                                  because short chunks change the transliteration, not the words).
  FLOW2_STREAM_GAP_S      0.30    pause (s) that ends an utterance (with the 0.05 s hangover, a real pause >= 0.40 s)
  FLOW2_STREAM_HANG_S     0.05    keep this much of a word's quiet tail (shorter = more cuts)
  FLOW2_STREAM_REL        0.25    VAD threshold: this share of the way from the noise floor to the speech level
  FLOW2_STREAM_MIN_S      1.2     chunks shorter than this are merged into a neighbour
  FLOW2_STREAM_MAX_S      18.0    a longer chunk is force-cut at its quietest frame (flagged in the report)
  FLOW2_STREAM_PAD_S      0.25    padding around every cut (the cut itself is inside silence)
  FLOW2_STREAM_GATE       latin   latin = Flex decodes every chunk and >= FLOW2_ENGLISH_LATIN_MIN Latin words keeps
                                  Flex's text (the batch routing rule, safe). head = Flex language head; on sample 295
                                  the head called the short English closings Tamil, so latin is the default.
"""
import os
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import envfile                                   # noqa: E402

BOOL = ("1", "true", "yes", "on")


def _get(name, default=None):
    v = os.environ.get(name)
    return default if v is None or v.strip() == "" else v.strip()


def load(config_path=None):
    envfile.load()
    cfg = tomllib.loads(Path(config_path or HERE / "config.toml").read_text(encoding="utf-8"))
    asr_mode = _get("FLOW2_ASR_MODE", "hybrid").lower()
    if asr_mode not in ("hybrid", "flex"):
        raise SystemExit(f"FLOW2_ASR_MODE must be hybrid or flex, not {asr_mode!r}")
    cfg["asr"] = {"mode": asr_mode, "english_latin_min": float(_get("FLOW2_ENGLISH_LATIN_MIN", 0.7)),
                  "indic_decoder": _get("FLOW2_INDIC_DECODER", "rnnt").lower()}
    t, d, n = cfg["transcribe"], cfg["diarization"], cfg["notes"]
    langs = _get("FLOW2_FLEX_LANGS")
    t["languages"] = [x.strip() for x in langs.split(",")] if langs else (["ta"] if asr_mode == "hybrid" else t["languages"])
    t["mode"] = _get("FLOW2_FLEX_MODE", t["mode"])
    t["precision"] = _get("FLOW2_FLEX_PRECISION", t["precision"])
    t["provider"] = _get("FLOW2_FLEX_PROVIDER", t["provider"])
    d["repo"] = _get("FLOW2_DIAR_REPO", d["repo"])
    d["min_segment_s"] = float(_get("FLOW2_DIAR_MIN_SEGMENT_S", d["min_segment_s"]))
    d["merge_gap_s"] = float(_get("FLOW2_DIAR_MERGE_GAP_S", d["merge_gap_s"]))
    d["doctor"] = _get("FLOW2_DOCTOR", d["doctor"])
    d["doctor_ref"] = _get("FLOW2_DOCTOR_REF")
    cfg["denoise"]["enabled"] = _get("FLOW2_DENOISE", str(cfg["denoise"]["enabled"])).lower() in BOOL
    n["enabled"] = _get("FLOW2_NOTES", "true").lower() in BOOL
    n["model"] = _get("FLOW2_NOTE_MODEL", n["model"])
    n["prompt"] = _get("FLOW2_NOTE_PROMPT", "strict").lower()
    n["temperature"] = float(_get("FLOW2_NOTE_TEMPERATURE", n["temperature"]))
    n["keep_alive"] = _get("FLOW2_NOTE_KEEP_ALIVE", "0")      # 0 = unload after the note: one heavy model on the GPU at a time
    n["num_ctx"] = int(_get("FLOW2_NOTE_NUM_CTX", n["num_ctx"]))
    n["num_predict"] = int(_get("FLOW2_NOTE_NUM_PREDICT", n["num_predict"]))
    cfg["main_python"] = _get("FLOW2_MAIN_PYTHON", str(HERE.parent.parent / ".venv" / "Scripts" / "python.exe"))
    st = cfg["stream"] = {"enabled": _get("FLOW2_STREAM", "0").lower() in BOOL,
                          "final_asr": _get("FLOW2_STREAM_FINAL_ASR", "1").lower() in BOOL,
                          "gap_s": float(_get("FLOW2_STREAM_GAP_S", 0.30)),
                          "hang_s": float(_get("FLOW2_STREAM_HANG_S", 0.05)),
                          "rel": float(_get("FLOW2_STREAM_REL", 0.25)),
                          "min_s": float(_get("FLOW2_STREAM_MIN_S", 1.2)),
                          "max_s": float(_get("FLOW2_STREAM_MAX_S", 18.0)),
                          "pad_s": float(_get("FLOW2_STREAM_PAD_S", 0.25)),
                          "gate": _get("FLOW2_STREAM_GATE", "latin").lower()}
    if st["gate"] not in ("latin", "head"):
        raise SystemExit(f"FLOW2_STREAM_GATE must be latin or head, not {st['gate']!r}")
    return cfg
