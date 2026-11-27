# DoctoHeal Ambient AI Scribe

Local, privacy-first ambient scribe for multilingual (Indian-language and code-mixed) doctor–patient consultations. It turns a recorded consultation into a speaker-labelled transcript, a verified English version, and a **draft** SOAP note for the doctor to review.

> **Prototype.** Every note is a draft and must be reviewed by a doctor. Do not use real patient audio until consent, security and legal requirements are met.

## Pipeline

```
audio -> VAD / diarization -> who is in the room -> language routing -> medical ASR
      -> code-mix recovery -> clause-wise translation -> labelled transcript -> draft SOAP note
```

| Stage | Model / tool |
|---|---|
| Diarization | `pyannote/speaker-diarization-3.1` |
| Medical ASR (en, hi, mr, kn, te) | `ekacare/parrotlet-a-2.5-pro` |
| ASR (other Indian languages) | `ai4bharat/indic-conformer-600m-multilingual` |
| Language ID | Whisper `medium` (ID only) |
| Indic → English | IndicTrans2 / MADLAD-400 |
| Draft note | Ollama `qwen2.5:7b` |

Check each model's licence before commercial use.

## Repository layout

| Path | Purpose |
|---|---|
| `scribe_core.py`, `run_local.py` | Core pipeline and CLI (live mic or audio file) |
| `api.py`, `scribe_client.js`, `client_example.py` | FastAPI service (port 4011) and clients |
| `code_mix.py`, `note_fix.py`, `note_guard.py`, `post_edit.py` | Code-mix recovery, note repair and safety checks |
| `clinical_assist.py`, `formulary.py`, `glossary.py` | Drug check, formulary and clinical glossary |
| `voiceprint.py`, `speakers.py`, `vad.py` | Doctor voice enrolment, speaker roles, VAD |
| `eval_*.py`, `metrics.py`, `score_samples.py` | Evaluation and WER/CER metrics |
| `flow_v2/` | Next-generation processing flow (see `flow_v2/settings.py`) |
| `API.md` | Full API reference |
| `docs/LOCAL_SETUP.md` | Detailed local setup and design notes |
| `TEST_PLAN.md`, `APPROACH_AND_TIMELINE.md`, `WORK_LOG_*.md` | Planning and progress logs |

## Quick start

1. Install Python 3.10+, ffmpeg, and (for GPU) the NVIDIA driver.
2. Create a virtualenv and install a CUDA build of PyTorch first, then dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   pip install -r requirements-api.txt
   ```
3. Accept the model terms on Hugging Face (pyannote, IndicConformer, IndicTrans2, Parrotlet) and create a read token.
4. Install [Ollama](https://ollama.com) and run `ollama pull qwen2.5:7b`.
5. Configure the environment:
   ```
   copy .env.example .env
   ```
   Fill in `SCRIBE_API_KEY` and `HF_TOKEN`. **Never commit `.env`**; it is git-ignored.

## Run

```
python run_local.py --list-mics
python run_local.py --record 0 --languages en,ta --notes ollama
python run_local.py --audio consult.wav --languages en,hi,te --notes ollama
```

Outputs go to `output/` (transcript, English transcript, segments, draft note).

### API

```
run_api.bat          # Windows; reads .env, serves on 127.0.0.1:4011
```

Use a single worker (job state is in memory and the GPU is shared). Endpoints, fields and settings are documented in [`API.md`](API.md).

## Configuration

All settings are environment variables, listed with comments in `.env.example` (API key, HF token, ASR/LID models, translator, privacy defaults such as `KEEP_AUDIO` and `MAX_AUDIO_MINUTES`, and `FLOW2_*` options for flow v2).

## Testing

```
pytest
```

## Privacy and data

- Secrets (`.env`), virtualenvs, model weights, recordings, patient/test data and run outputs are excluded from version control (see `.gitignore`).
- Audio is not retained by default (`KEEP_AUDIO`).
- Do not add real patient data to this repository.

## Status

Prototype under active development. See `docs/LOCAL_SETUP.md`, `API.md` and the work logs for details.
