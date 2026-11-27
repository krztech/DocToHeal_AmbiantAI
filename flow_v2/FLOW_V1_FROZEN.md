# Flow v1: frozen configuration (23 Oct 2026)

This is the flow that was run and timed in `output/final_pipeline/` (scripts `pipe_a.py`, `pipe_b.py`, `pipe_report.py`). The architecture is fixed. Items in section 4 are defects to fix INSIDE this flow; none of them changes its shape.

## 1. Architecture (in order)
1. Load audio, 16 kHz mono (ffmpeg for webm/mp4/m4a). No level normalisation in the Nemotron/Flex process; `scribe_core.load_audio` (with level normalisation) in the IndicConformer process.
2. Diarization: `nvidia/Nemotron-3-Diarization` through transformers (min turn 0.25 s, same-speaker gap merge 0.5 s). pyannote remains the fallback (decision open, section 4).
3. Flex pass on every turn: Indic-Transcribe Flex FP16 ONNX on CUDA, Tamil prompt, mixed-script mode, turns over 28 s cut in equal parts, decoder token limit 512, repetition guard (6 repeats of a 1 to 6 token phrase stop the turn and flag it).
4. Speaker identification: SpeechBrain ECAPA-TDNN voice print (`voiceprint.py`, thresholds 0.45 / lone 0.30 / not-doctor-below 0.30 / same-margin 0.08), then `speakers.assign_roles` as in `scribe_core.transcribe`; first-speaker rule only when no usable print.
5. Routing: a turn is English when its Flex text has at least 70% Latin-letter words; it keeps the Flex text. Every other turn goes to IndicConformer.
6. IndicConformer: `ai4bharat/indic-conformer-600m-multilingual`, RNNT decoder, language `ta`, via `scribe_core.run_indic`.
7. Note: `qwen3:14b` on Ollama (thinking off), strict prompt `NOTE_PROMPT_STRICT`, temperature 0, context 8192, up to 1500 new tokens, input = the role-labelled transcript (no translation).
8. Guard (`note_guard`, flags only): numbers not in the transcript, invented dose.
9. Doctor review and approval (existing API).
Left out by decision: Silero VAD, DeepFilterNet, MADLAD translation as note input, Whisper large-v3 for English.

## 2. Environments (software versions as run)
Part A (Nemotron, Flex): `flow_v2/.venv`, Python 3.11, torch 2.11.0+cu128, transformers 5.21.0.dev0, onnxruntime-gpu 1.24.4.
Part B (voice print, IndicConformer, notes): main `.venv`; Ollama with `qwen3:14b`. GPU RTX 2000 Ada 16 GB.

## 3. Measured timing (warm, 11 recordings, 2,095 s of audio): `output/final_pipeline/PIPELINE_TIMING_REPORT.md`
| Process | Seconds | Share | RTF |
|---|---|---|---|
| load audio | 2.3 | 0.2% | 0.0011 |
| diarization | 4.5 | 0.3% | 0.0021 |
| Flex pass on every turn | 360.4 | 25.8% | 0.172 |
| speaker identification | 10.1 | 0.7% | 0.0048 |
| role assignment, routing | under 0.01 | 0% | ~0 |
| IndicConformer (Tamil turns) | 62.3 | 4.5% | 0.030 |
| note (qwen3:14b) | 956.6 | 68.5% | 0.457 |
| guard | 0.02 | 0% | ~0 |
| **Total (single process)** | **1,396.2** | 100% | **0.666** |
Without the note: 439.6 s, RTF 0.210 (existing target below 0.25). RTF = processing seconds / audio seconds; the per-model RTFs divide by speech seconds (as `eval_metrics.py` does).

## 4. Known defects inside the frozen flow (to fix, not to redesign)
| # | Defect | Evidence | Fix, gate |
|---|---|---|---|
| 1 | Spoken numbers stay as Tamil words in the Tamil route; vitals and doses are lost in the note | numbers found 0.51 direct against 0.86 via translation; sample 2 transcript has none of 10, 50, 78, 80, 120 | Tamil number-word to digits normaliser after ASR; re-test must find at least 80% of the script's numbers |
| 2 | Guard false alarm for the same reason | both samples flagged "invented dose" although the doses were said | guard reads Tamil number words (or the normalised transcript); no false alarm on the two samples |
| 3 | Voice prints enrolled before 17 Oct are ignored | 8 of 10 stored prints use the retired pyannote/wespeaker model | re-enrol; voice match re-tested with the chosen diarizer (sample 1 scored 0.44 with Nemotron against 0.594 live with pyannote) |
| 4 | Note step is 68.5% of the time | RTF 0.457 for the note alone; about 2x slower than the earlier strict-prompt run on the same recordings | find the cause (input length, GPU memory sharing), then set a seconds-per-recording target |
| 5 | Diarizer not final: Nemotron or pyannote | accuracy tie on a proxy; Nemotron about 16x faster; voice-match drop above | decide on DER and voice-match results on the gold set |
| 6 | Routing threshold 70% tuned on the same 11 recordings | eval_routing.py | re-tune on the gold set |
| 7 | Lower medical-term recall than via translation | terms found 0.38 against 0.54 | check term recovery (glossary / code-mix step) after fix 1 |
| 8 | Role labels wrong when no usable print and the patient speaks first | a66bbd5f and others | fixed by defect 3 |

## 5. Not part of the freeze
Targets (`targets.json`), the fine-tuning plan (`FINE_TUNING_PLAN.md`) and the gold set are separate; they judge this flow, they do not change it.

## 6. Output of the frozen flow against the old flow (scored 23 Oct 2026; `score_frozen.py`, `output/frozen_vs_old.json`)
The frozen flow's own transcripts (Nemotron segments, Flex routing, IndicConformer on the Tamil turns), same OIWER lattice as before. This replaces the earlier 44.3 figure, which came from the old flow's segmentation.
| Group | OIWER old | OIWER frozen | WER old | WER frozen |
|---|---|---|---|---|
| 3 English recordings | 28.7 | **16.2** | 29.1 | **16.2** |
| 6 Tamil recordings (records_3) | 53.3 | **46.5** | 55.6 | **49.0** |
| Samples 1 and 2 | 54.7 | **53.7** | 59.8 | **59.4** |
| All 11 | 47.2 | **40.1** | 49.5 | **42.6** |
Per recording: OIWER is lower (better) than the old flow on all 11 (from -0.3 on sample 1 to -21.6 on ebdeb90a). Plain WER is higher on one recording only: sample 1, +1.2.
Not met by the frozen flow against the old flow: speed (RTF 0.666 against 0.193), speaker count (10 of 11 against 11 of 11), reference-overlap of the notes on samples 1 and 2 (n=2), and the sample 1 voice match with Nemotron (0.44 against 0.594).
Still above the commit target: OIWER 40.1 against 33.
