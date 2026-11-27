# Reply to review questions on the 21 Oct evaluation deck

Sources: `WORK_LOG_2026-10-21.md`, `records2_test/` (per-recording timings in `out/*.json`, `metrics.json`, `REPORT.md`), `vad_order_test/`, `scribe_core.py`, `api.py`, deck `..._v3_clear.pptx`. Figures below are copied or summed from those files. Items marked **to confirm** are not recorded anywhere in the project.

## 1. Where do the 9 recordings come from, and is it 9 or 10?

**Both numbers are right, but they are two different sets of recordings, and the deck does not say so.**

- **Pool:** 15 consultations stored by the API test-store feature (`test_store`, `test_consent` in each `meta.json`), captured on 15 Oct 2026 and kept in `scribe/test_recordings/`.
- **9 recordings (accuracy and whole-flow tests):** the ones that have an `original_audio_script.txt` (`records (2).zip`, 1,574 s). Tamil scripts were supplied for these, and `records_3.zip` later added the English translation. They are `051542a1, 0991b834, 3b13b56f, 98fcb368, a66bbd5f, af40fd7e, ebdeb90a, fb33acaa, fb83fc69`.
- **10 recordings (speed test of Silero ordering, slide 3):** a different pick from the 15 stored ones (1,496 s). They are `2fe6c712, 5e534133, 665e7c01, 98fcb368, a66bbd5f, af40fd7e, eb9a9183, ebdeb90a, fb33acaa, fb83fc69`. Only 6 are also in the 9. That speed test needs audio only, so it did not need a script.
- **Not recorded in the project (to confirm):** who spoke on these recordings (real patients, staff acting out scripts, or volunteers) and who wrote the scripts. The files only show date, consent flag and anonymised doctor/patient references. Please fill this in before the next review, because "real" clinic audio versus acted audio changes how the 56% should be read.
- **Fix for the deck:** slide 1 should say "9 recordings for accuracy and flow timing (with scripts); 10 different recordings, 6 shared, for the front-end speed test". Slide 3 should carry the same sentence.

## 2. Delay per recording (whole flow)

How it was run: the flow starts after the recording ends (it is not streaming). Delay below = seconds from the end of the recording to the draft note. IndicConformer variant, models already loaded (one-off loads are in section 4). Source: `records2_test/out/*.json`.

| Recording | Audio s | Audio type | Front end (audio, diarization, language ID) | ASR (IndicConformer + Whisper English) | Normalise + MADLAD | Draft note (Qwen2.5:7b) | **Total delay s** | Delay per audio second |
|---|---|---|---|---|---|---|---|---|
| a66bbd5f | 110 | Tamil | 4.5 | 3.7 | 1.9 | 8.9 | **19.0** | 0.17 |
| fb33acaa | 121 | Tamil | 5.0 | 6.4 | 3.7 | 8.9 | **23.9** | 0.20 |
| 051542a1 | 137 | Tamil | 5.6 | 4.7 | 3.6 | 11.0 | **24.9** | 0.18 |
| ebdeb90a | 102 | English-dominant | 4.1 | 12.7 | 1.7 | 9.0 | **27.6** | 0.27 |
| af40fd7e | 198 | Tamil | 8.0 | 7.4 | 4.8 | 12.5 | **32.7** | 0.17 |
| 98fcb368 | 222 | Tamil | 8.7 | 5.2 | 12.5 | 10.6 | **37.1** | 0.17 |
| fb83fc69 | 178 | English-dominant | 7.1 | 25.3 | 0.5 | 8.8 | **41.8** | 0.23 |
| 3b13b56f | 175 | English-dominant | 7.0 | 26.8 | 0.9 | 11.0 | **45.7** | 0.26 |
| 0991b834 | 332 | Tamil | 13.3 | 13.7 | 12.9 | 11.2 | **51.1** | 0.15 |
| **All nine** | **1,574** | | **63.4** | **105.9** | **42.6** | **92.0** | **303.9** | **0.19** |

What this says in plain words:

- A 2 to 5.5 minute consultation is ready 19 to 51 seconds after it ends. That is about a fifth of the audio length on average.
- **Where the time goes (share of the 304 s):** draft note 30%, Whisper large-v3 on English turns 22%, diarization 18%, translation 14%, IndicConformer 13%, language ID 2%.
- **Qwen note** takes 9 to 12.5 s whatever the length, so it is the biggest part of the delay on short recordings (47% of the delay on the 110 s one). It is capped by `num_predict: 1500` and not tied to transcript length in these runs.
- **Whisper large-v3 is the slow ASR:** about 0.18 s per second of English audio (66.6 s for 373 s of English), against about 0.03 for IndicConformer on Tamil. English-dominant recordings are therefore the slowest per audio second (0.23 to 0.27).
- **Diarization** scales with length (4 to 12 s); embeddings are 72% of it (`profile_front_end.py`). Larger batch sizes and TF32 were tried and did not help.
- **Limits of these numbers:** one run per recording, one GPU (RTX 2000 Ada 16 GB), stages run recording by recording, so GPU contention from several users at once is not included. No streaming or partial-result test exists. Delay "against real-time situations" while the doctor is still talking has therefore **not been measured**.

Suggested first targets, as you proposed: Qwen note (30%), Whisper ASR (22%) and diarization (18%) are 70% of the delay together. Candidate ideas, not yet tested: run Qwen on the transcript as soon as the last turn is ready while the translation of earlier turns overlaps; a smaller or distilled Whisper (or send English turns to a faster engine) for English; stream the note; shorter `num_predict`. Each needs a measurement before it is called a gain.

## 3. Silero: new architecture without it, and the trade-off

**Finding (slide 3, `vad_order_test/`):** removing Silero from the flow is 11.9% faster on the front end (61.9 s against 70.3 s for 10 recordings) and gives identical speaker labels (agreement 1.00). Silero in front of diarization lowered speaker agreement to 0.89 (worst 0.57) and invented a second speaker in a one-speaker recording.

**New architecture:** audio -> diarization (pyannote already finds speech) -> language ID -> ASR -> normalise -> MADLAD -> note. Set `VAD_TRIM=false`. **Not applied yet**: `scribe_core.py:114` still defaults `VAD_TRIM` to true, and the 9-recording whole-flow runs were done with Silero off.

**What we give up by removing it** (from the ASR check on 15 recordings, 434 segments, `asr_analysis.txt`):

| | Without Silero | With Silero |
|---|---|---|
| Segments dropped | 0 | 6 (all 0.3 to 0.6 s; "Thank you.", "No.", a few `ஆ`) |
| Text identical | 396 of 434 | 396 of 434 |
| Text changed | n/a | 32 (7.5%) |
| Repetition loops | 0 | 1 |

- **Silero helped on 3 segments:** a 24 s segment that had no text got a sentence; "paracetamol 500 mg" was recovered; a wrong Tamil label became English.
- **Silero hurt on 3 segments:** a 148-word invented loop, a 13 s segment that lost all its words, and 1.1 s of lost speech.
- So the loss is mainly a small chance of short stray segments with invented text ("Thank you.") reaching the transcript, and a small chance of long silent stretches inside a segment being fed to ASR. The existing Jivi dropout guard would likely cover the empty-text cases.
- **Risks to watch:** noisy or quiet-microphone audio (not yet tested; slide 12 conditions are still to do) is where pyannote alone may let non-speech through. If we later add live streaming, a cheap VAD is normally needed to decide when a turn ended; that is a different job from the one removed here.
- **My judgements of helped/hurt were made by reading the text; a Tamil reader should confirm the 9 segments** before the change is made.

## 4. When do the models load?

Models are loaded once and kept (`CACHE_MODELS=true`, `_load()` in `scribe_core.py:124`). Cost is GPU memory of about 8 to 10 GB resident.

| Model | Loads when | One-off load s |
|---|---|---|
| Diarization (pyannote), Silero, language ID (Whisper small) | **At server start**, in `warm_up_front_end()`, called at the top of `worker()` in `api.py` (before the first job; `WARMUP=false` turns it off) | warm-up total 8.2 to 11.5 s, in parallel |
| IndicConformer (Tamil ASR) | **On the first job that has Tamil**, inside the job | 4.5 |
| Whisper large-v3 (English ASR) | **On the first job that has English**, inside the job | 3.6 |
| MADLAD-400 (translation) | **On the first job that needs translation**, inside the job | 8.9 |
| Qwen2.5:7b (note) | **On the first note request**, by Ollama (a separate process); kept for `OLLAMA_KEEP_ALIVE`, default 30 min, then unloaded | **not measured** |

- Effect: after warm-up the first job took 8.6 s on the front end (was 20.9 s). The ASR and translation models are not in the warm-up, so the first Tamil or English job still pays about 17 s of loads (4.5 + 3.6 + 8.9) on top. A job after 30 idle minutes also pays Qwen's load.
- Suggested change, not made: add IndicConformer, Whisper large-v3 and MADLAD to the start-up warm-up (about 17 s once, at server start) and set a longer Ollama keep-alive plus a start-up call to load Qwen. The memory cost is already being paid once the first job runs.
- The API service was not restarted after the warm-up change, so `[warm-up]` in the live service has not been seen (the code was syntax-checked only). Please restart and confirm.

## 5. IndicConformer at 56.3%: strategy

First, what the number means. 56.3% is Tamil words only on the six Tamil-dominant recordings (47.0% on all text, 46.3% normalised). It is high for three separate reasons, and each has a different remedy:

1. **Reference and spelling noise.** Scored again forgiving spelling, the same output scores 53.5% (lexicon) and 51.3% (fold). The scripts are colloquial and spelled freely, so some "errors" are spelling choices. The earlier "about 41%" claim was wrong; use 51 to 56%. **The scripts and `reference.draft.json` (`verified: false`) have not been checked word by word against the audio.**
2. **Spontaneous, code-mixed speech.** The same model scores 12% on clean read-aloud Tamil (slide 10) and 1 to 17% on clean synthetic speech in other Indian languages. Clinic audio is far harder. No microphone, voice or noise test has been done.
3. **A real model limit.** IndicConformer returns no confidence score, so wrong words cannot be flagged.

Proposed order (cheapest, most informative first):

1. **Get a trustworthy reference.** A Tamil reader verifies 3 to 4 recordings against audio (about 10 minutes of speech). Without this we cannot tell a 56% that is mostly spelling from one that is mostly wrong words.
2. **Run the five controlled conditions on slide 12** (baseline quiet room, microphone, speaker, noise, distance) with one script. This shows how much is audio and how much is the model.
3. **Measure what matters clinically, not only WER:** drug names, doses, durations, symptoms. The English output already keeps 54% of content words and 5 of 5 facts in the clean test; build a small clinical-fact checklist per recording and score that.
4. **Try other ASR options on the same 6 recordings** before training anything: bigger or newer Tamil/Indic models, and a Whisper large-v3 fine-tune. I have not run these; whisper-mini-ta (68.3%) already lost. Each gets the same WER, CER and time table.
5. **Fine-tune only if 1 to 4 show a model limit.** Earlier estimate in the 20 Oct log: start with 20 to 50 corrected recordings, but fine-tuning usually needs tens of hours of audio to help a model this size, so this is a larger project.
6. **Product safeguard whatever the model does:** show the doctor the draft with low-confidence and unresolved code-mix segments flagged (language ID, translation confidence 0.41 mean, 143 of 276 segments under 0.5), and let them correct before the note is final. Corrections then become the training data for step 5.

**Honest summary for the review:** IndicConformer is the best Tamil engine tested so far, but 51 to 56% word error means it cannot be used unchecked for clinical content. The next step is measurement (steps 1 to 3), not a model swap.

## Open items I could not settle from the project

- Who spoke on the recordings and who wrote the scripts (section 1).
- Qwen model load time and any live (streaming) delay (sections 2 and 4).
- Whether the 9 Silero-affected segments are helped or hurt, and which language ID model is right (Tamil reader).
- Restart the API service and confirm the warm-up line.
