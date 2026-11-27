# DoctoHeal Scribe: approach, timeline and current state

Written 14 Oct 2026 (times are the Scribe machine's local time). Everything here comes from the audit log, the metrics
log, file timestamps and tests run in this work. Where something was measured it says so; where it is my reading or an
estimate it says that too. **Nothing here has been checked against a Tamil-speaking person's corrected transcript yet.**

---------------------------------------------------------------------------------------------------------------------

## 1. What the service does

```
 recording (wav / flac / ogg / mp3, or m4a / webm via ffmpeg)
   |
   1  load + level-normalise audio                     soundfile / ffmpeg (FFMPEG_PATH)
   2  who spoke when                                   pyannote speaker-diarization-3.1  (min 2 speakers)
   3  which speaker is the doctor                      WeSpeaker voice print vs the enrolled doctor (doctor_ref)
   4  roles: Doctor / Patient / Companion / Third party   speakers.py
   5  trim silence inside each segment                  Silero VAD
   6  language of each turn (English or Tamil)          Whisper-small
   7  speech to text                                    Tamil: IndicConformer 600M   English: Whisper-large-v3
   8  put English words back into Tamil-script text     code_mix.py (rules, no model)
   9  drug-name / dose check (flags only)               formulary/clinic_drugs.json (137k names, local)
  10  Tamil to English                                  IndicTrans2 200M
  11  draft note                                        Qwen2.5-7B through Ollama
  12  note safety checks                                note_guard.py (withholds a note that invents content)
   |
 result: segments (original + English text, role, language, flags), transcript, draft note, warnings, timings
 side outputs: metrics/ (cost, VRAM, timings), test_recordings/ (opt-in audio kept for testing), api_data/audit.jsonl
```

API: `POST /v1/consultations`, `GET /v1/consultations/{id}`, `PUT .../approval`, `DELETE .../{id}`,
`POST|GET|DELETE /v1/doctors/{ref}/voice`, `GET /v1/metrics`. Full reference: `API.md`.

---------------------------------------------------------------------------------------------------------------------

## 2. How we worked (the approach)

1. **Reproduce from the logs before changing anything.** Every real failure was first located in `audit.jsonl`,
   `metrics/jobs.jsonl` or the stored job, then fixed at its source.
2. **Measure, don't assume.** Claims (including pasted analyses from elsewhere) were checked against the logs and code
   before acting. Several did not hold up (section 5).
3. **Flag, never silently edit.** Drug names, glossary terms and note content are *flagged for the doctor*; the system
   does not rewrite what was said.
4. **Fail safe.** When the evidence is weak (no patient speech, a note that adds numbers, a voice that is not the
   doctor's) the system says so instead of guessing.
5. **Keep the old behaviour available.** New behaviour is controlled by settings in `.env`, so a change can be undone
   without editing code.
6. **Same audio, before and after.** `replay_recording.py` re-runs a stored recording with any setting changed.
7. **Privacy by default.** Patient audio is deleted after processing; voice prints and test recordings are opt-in,
   stored apart from results, never logged, and kept off any unencrypted backup. Patient text is never sent outside
   the machine (this is why an external drug-lookup API and cloud translators were not used).

---------------------------------------------------------------------------------------------------------------------

## 3. Timeline

### Before 13 Oct (3 to 12 Oct)
Reconstructed from file creation/modified times, the two saved evaluation reports and the first audit-log entries; the
dates are when files appeared, not necessarily when the idea started. A working pipeline existed by 13 Oct: diarization,
language routing, IndicConformer / Whisper speech-to-text, code-mix recovery, IndicTrans2, Qwen notes, a job API, and
evaluation scripts.

| Date | What | Evidence / outcome |
|---|---|---|
| 3 Oct | First test recording (`output/recording.wav`) | earliest file in the project |
| 6 Oct | **Local pipeline run end to end** on that recording (`segments.json`, `transcript.txt`, `transcript_english.txt`); **glossary** (`glossary.py`, `link_glossary.py`) and **guideline-assist** (`build_index.py`, `clinical_assist.py`, ICMR treatment-workflow search for the doctor) written | outputs written 09:59 to 15:25; the assist code is marked "not tested end to end" and needs clinical and legal review |
| 6 Oct | **First scripted-dialogue evaluation** (`eval_dialogues.py`, ~135 Edge-TTS clips in `eval_audio/`, Tamil / English / mixed, four tiers) with Mistral-Small for notes | pure Tamil WER 0.09, pure English WER 0.01; Tamil-English mix turns lost drug names and doses (e.g. "amlodipine 5 mg" lost in several); only 3 of 10 pipeline notes passed their checks. Synthetic audio, so a regression test, not real accuracy |
| 7 Oct | API dependencies (`requirements-api.txt`); glossary/guideline modules revised | files edited up to 16:44 |
| 8 Oct | **Job API first run** (`audit.jsonl` starts 12:16 UTC, the first job failed), `README.md` (setup and model licences), `client_example.py`, `scribe_client.js`, `.env` settings file, `run_api.bat` launcher | API and client written; settings moved into `.env` |
| 9 Oct | **Code-mix recovery** (`test_code_mix.py`), **LLM post-edit of the translation** (`post_edit.py`, opt-in, with safety checks for changed numbers and negation), speaker-role check, a fifth "interrupted / walk-in" test tier; second evaluation with Qwen2.5-7B | Tamil-English terms surviving after code-mix fix 62% to 88% (from 0% to 38% raw); roles correct 70 of 70 turns, walk-ins kept out 3 of 3; post-edit accepted 53, rejected 4 (numbers or negation changed), skipped 13, with no real gain in meaning match (0.911 to 0.913), so it stays opt-in. Pipeline notes still failed most checks (0 to 50% by tier) while notes written from a perfect transcript passed more often, which showed the weak link is speech-to-text and translation, not the note writer |
| 10 Oct | `envfile.py` (loads `.env`), `run_local.py` (record from the microphone or use a file, then transcribe, translate and draft a note) | small helper scripts only |
| 11 to 12 Oct | no new files found | gap in the record; any work in these days left no file of its own |

### 13 Oct
| What | Why | Outcome |
|---|---|---|
| **Doctor voice enrolment** (`/v1/doctors/{ref}/voice`) and `doctor_ref` matching | the doctor was guessed as "first speaker" | enrolment checks (length, clipping, noise, second voice) give readable 422 messages; the matched speaker is the Doctor even when they speak second |
| Fixed `invalid literal for int(): 'dr_...'` | the backend put the doctor id in the `doctor` field | such an id is now treated as `doctor_ref`; other bad `doctor` values give a 400 |
| First real print was weak (scored the real doctor 0.32 to 0.35) | enrolment was read-aloud, the consultation is conversation | re-enrolled; the doctor then scored 0.5 to 0.8, other people 0.17 to 0.30 |
| **Silero VAD** (trim silence per segment) | ASR invents words on silence and noise | about 0.4 s per job |
| **Drug check** from the Indian Medicine Dataset (MIT) | hear "Pantacid" for "Pantocid" | flags only, never edits; near-miss only when a dose or tablet/syrup follows (otherwise 100k brand names flag ordinary English) |

### 14 Oct
| Time | What | Why | Outcome |
|---|---|---|---|
| morning | **Metrics log**, `/v1/metrics`, **test recordings**, accuracy script, load test | wanted VRAM, cost, response time, WER/CER, concurrency | built and tested; accuracy needs human-corrected references |
| about 11:30 | **"oily food" bug** in `code_mix.py` | a skeleton collision turned "left" into "oily food" and the note repeated it | a spoken word can no longer become a multi-word phrase; added left/right/side/severe/test/result etc.; regression tests |
| 11:30 to 15:20 | **Note safety**: stricter prompt, `note_guard.py`, interruption line added by code | the note invented "exacerbated by oily foods" and an interruption that never happened | later also: no note when the patient speaks under 12 words; a note with unsupported numbers, 4+ unsupported lines or an invented speaker is withheld (a doctor-only recording had produced fever, asthma and a medicine table) |
| about 12:00 | **Language-routing change** (English cutoff 0.8, detect 1 to 2 s turns) | English speech came out in Tamil script | measured on TTS clips: English routed correctly 69% to 97%; **rolled back at 14:54** to the original settings until checked on real audio; still available as settings |
| 11:52 | *edit made by someone else:* `min_speakers` 2 to 1, and the merge step's "never below 2 speakers" guard removed | not recorded | **this caused doctor and patient to be merged into one speaker** (found on 14 Oct evening) |
| 12:15 | Voice-match rules: nobody labelled Doctor if the best score is under 0.30; a similar-sounding speaker with real speech time is never folded into the doctor | patient-only recording was labelled Doctor; a patient scoring 0.53 against the doctor was folded in | tested with real score values |
| afternoon | **ffmpeg** (`FFMPEG_PATH`), readable decode errors, unique temp files | browser `.webm` and phone `.m4a` uploads failed ("needs ffmpeg") | decoding verified on real webm/m4a |
| afternoon | **Frontend sends test recordings** (`test_store` + `test_consent`) | need real audio to measure | seven stored; **six were erased** by the app's own delete calls (my delete rule also erased the test copy) |
| 17:18 | **Delete keeps the test copy** (`?erase_test_recording=true` to remove) | the loss above | only `85469798` survived; pinned copy in `test_recordings_pinned/` |
| evening | **Speech-to-text and translation comparison** on that recording | outputs looked like junk | see section 4 |
| 18:59 | **Merge floor restored** | on the real recording diarization found 2 speakers and the merge step reduced them to 1 | now 2 speakers, sensible doctor/patient split; regression tests |
| 19:05 | Server restarted | picks up everything above | running the latest code (newest edit 18:59) |

Cost rate was set to INR 11 per kWh at the user's request (about INR 0.015 to 0.019 per consultation).

---------------------------------------------------------------------------------------------------------------------

## 4. What was measured

**Speech to text** (one real 83 s recording, four models on identical spans; my reading of Tamil, no ground truth):
- IndicConformer (now used) and Jivi mostly agree; neither is consistently right. Whisper-large-v3 is clearly worst.
- IndicConformer errors that reach the English: "ரொம்ப பையனாக" heard where "scared" was meant ("very young boy"),
  "ஹெல்தி கொடுக்குறேன்" for "எழுதி கொடுக்குறேன்" (seen in three separate transcripts: a systematic miss), "ஷெயின்" for "ஸ்ட்ரைன்".
- Jivi got "எழுதி" and "ஸ்ட்ரைன்" right but made its own errors ("போக மாட்டீங்க", "சட்டி சாப்ட்டுங்க டாப்பு").

**Translation:** IndicTrans2 200M and 1B give similar quality; the 1B (3.9 GB) was better on some lines and worse on others
and is not a clear win. Qwen 7B as a translator is **dangerous** (invented "Enalapril 5mg" and "monthly bleeding"); the code
falls back to it if the IndicTrans2 toolkit is missing, which should be made to fail loudly instead. Most English errors
are the translator faithfully translating a wrong ASR word.

**Language ID** (TTS clips): clean English identified 100%; with 10 dB noise the 0.9 cutoff catches 83%, 0.8 catches 93%.
Under 1 s, 38% of Tamil clips read as English (unreliable), so very short turns copy the previous language.

**Memory** (RTX 2000 Ada, 16 GB): scribe process peak about 4.7 to 5.3 GB; whole-GPU peak 11 to 15 GB because Ollama
(about 5.6 GB) and cached models share the card. Whisper-medium for English cuts the peak by about 1.4 GB (accuracy not
measured). `EVICT_AFTER_USE` frees models between jobs at the cost of speed. Jobs run one at a time in a queue.

**Speed and cost:** about 40 to 50 s for a 60 to 80 s consultation (diarization 5 to 10 s, ASR 6 to 18 s, translation
4 to 12 s, note about 8 s); electricity about INR 0.015 to 0.019 per consultation at INR 11/kWh.

**Tests now:** 25 of 25 end-to-end checks and 28 unit tests pass (webm upload, doctor speaking second, patient only,
doctor greeting only, corrupt file, delete behaviour, metrics, cost rate).

---------------------------------------------------------------------------------------------------------------------

## 5. Claims that were checked and did not hold

| Claim | What the evidence showed |
|---|---|
| Re-enrolling the doctor's voice broke patient/doctor separation | the voice print never affects who-spoke-when; the cause was the merge step losing its two-speaker floor |
| Removing Whisper-English brings VRAM under 9 GB | single-engine jobs still peaked at 11.1 to 11.6 GB; English would return in Tamil script |
| A second doctor causes an out-of-memory crash | jobs queue and run one at a time; the OOM risk is the roughly 1 GB left because other programs share the GPU |
| `gpu_mem_before_mb` is system RAM | it is GPU memory; system RAM is 63.7 GB |
| The 1B translator fixes the translation | similar quality, 3.9 GB, no clear gain |
| Whisper large is a better Tamil engine | clearly worse than IndicConformer or Jivi on conversational Tamil |

---------------------------------------------------------------------------------------------------------------------

## 6. Current state and known issues

Effective settings now: IndicConformer for Tamil, Whisper-large-v3 for English, IndicTrans2 200M, Qwen2.5-7B for notes,
min speakers 2, English cutoff 0.9, short turns (under 2 s) copy the previous language, VAD on, models cached, rate INR 11.

**Not solved**
1. **Tamil speech-to-text word errors** (systematic ones above). Ideas: compare IndicConformer with Jivi per word and mark
   disagreements "(verify)"; add more loanword aliases (strain, tired, feverish, tablets).
2. **Tamil to English errors** (meaning flips, wrong word senses such as "வாங்க" read as "buy"). Show the original Tamil
   next to the English in the review screen.
3. **Short English turns under 2 s can still come out in Tamil script** (the better routing is off until verified).
4. **A stray tiny "Companion"** can appear on a patient-only recording (the forced second speaker is a fragment).
5. **Draft note**: safer, but the 7B model can still invent from thin or garbled input; the check is lexical.
6. **No measured accuracy.** WER/CER need a corrected `reference.json` for each recording.

**Risks to remember**
- Voice similarity between doctor and patient (one patient scored 0.53 against the doctor's print) makes labelling fragile;
  enrol the doctor in the same room, mic and distance as real use.
- The machine's GPU is shared with Ollama; whole-GPU use can reach 15 of 16 GB.
- The license position of each model and of the drug dataset should be confirmed by whoever owns compliance
  (details in the license discussion; ffmpeg and PyAnnote's embedding model need particular care).
- Real patient audio sits in `test_recordings*/`: encrypted disk, restricted access, delete when testing ends.

---------------------------------------------------------------------------------------------------------------------

## 7. How to operate and test

| Task | Command / setting |
|---|---|
| Restart after any code or `.env` change | restart the Scribe API (a running server reads code and `.env` only at start) |
| Keep recordings for testing | frontend sends `test_store=true` and `test_consent=true`; they persist after the consultation is deleted |
| Add recordings you already have | `python import_recording.py file.webm --script generated.txt` |
| Re-run a stored recording | `python replay_recording.py <id> [--env KEY=VALUE ...] [--label name] [--note]` |
| List stored recordings | `python replay_recording.py --list` |
| Measure accuracy | correct `reference.draft.json` into `reference.json` ("verified": true), then `python eval_recordings.py [--rerun]` |
| See cost, VRAM, response times | `GET /v1/metrics` or `python metrics.py` |
| Measure concurrent users | `python load_test.py --audio sample.wav --levels 1,2,4 --sla 180` |
| Settings that matter | `LID_EN_MIN_CONF`, `LID_MIN_SECONDS`, `DIAR_MIN_SPEAKERS`, `DIAR_MERGE_SIM`, `VOICE_MATCH_THRESHOLD`, `WHISPER_EN_MODEL`, `INDICTRANS_REPO`, `EVICT_AFTER_USE`, `FFMPEG_PATH`, `ELECTRICITY_RATE_PER_KWH` (all in `API.md`) |

**Next steps, in order**
1. Collect at least 5 to 10 real consultations (now safe from deletion) and have a Tamil reader correct the references.
2. Score with `eval_recordings.py`, then compare settings on the same audio with `replay_recording.py`.
3. Decide on per-word IndicConformer / Jivi comparison, the better language routing, and the translator, using those numbers.
4. Make the Qwen translation fallback fail loudly; show original Tamil beside the English in the review screen.


---------------------------------------------------------------------------------------------------------------------

## 8. Update, 15 Oct: ten real consultations

Where this conflicts with sections 3 to 6, this section is newer. Evidence: 10 real consultations kept by
`TEST_CAPTURE_ALL` (doctor and patient, mostly Tamil with English), the live audit/metrics logs, Jivi and IndicConformer
run on the same audio. No human-corrected reference exists yet, so nothing below is an error rate.

**1. Why "notes were not generated" (my bug).** The note step withheld a note when 4 or more lines used words not in the
transcript. Translation paraphrases, so every note flagged about 4 lines whatever the prompt: **6 of 10 real notes were
withheld, 1 more was "not drafted" (everyone labelled Doctor gives zero patient words), only 3 reached the doctor.**
Now: a note is drafted whenever the transcript has 40 or more words; it is withheld only for a medicine dose nobody said
or a speaker who never spoke; flagged lines are highlights for the doctor. Result on the same 10: 10 shown, 0 withheld.
The prompt is back to a short one (six headings, "use only the transcript", "(verify)"): equal or better grounding, 2 s faster.

**2. Speaker identification works.** In 9 of 10 recordings diarization found two speakers and the doctor's voice print scored
0.67 to 0.89 against 0.19 to 0.59 for the other voice. The tenth is one voice playing both parts (nothing can separate it).
Reading the stored transcripts, roles are right for the substantive turns; errors are short turns inside another speaker's
segment and tiny noise fragments. The doctor print changes when the doctor re-enrols (one doctor re-enrolled 4 times in
an hour), so a replay uses TODAY'S print and cannot reproduce an older recording's roles; trust the live audit log.

**3. Jivi versus IndicConformer (17 minutes of Tamil, 190 turns).** Same amount of text (2.18 vs 2.12 words per second).
The two differ by 64% of words, mostly spelling: Jivi writes colloquial forms. Translated with IndicTrans2, IndicConformer's
text gave the better English in most of 12 compared turns (Jivi's "சாப்ட்டிங்க" became "What's sucking last night", its
"முதுவு" became "stomach" instead of "back"). Jivi's real strength: IndicConformer wrote almost nothing for 2 long turns
(5 words for 13 s, 7 words for 20 s; Jivi wrote 36 and 26) and Jivi never did. So IndicConformer stays the main engine
and Jivi is a safety net only (`ASR_DROPOUT_GUARD`): it runs only on a turn of 8 s or more with under 1 word per second,
and only wins if it wrote 1.8x the words. On the 190 real turns it fired exactly twice, on those two, and nowhere else.

**4. English sent to the Tamil engine** (Tamil-script gibberish such as "I start eating fish I've got kidney strong").
Language-ID P(English) over 151 real turns of 2 s or longer: below 0.5 every turn was genuinely Tamil/Tanglish (95 turns);
at 0.9 and above 42 of 43 were English; between 0.8 and 0.9 two garbled English turns sat (one was a medicine instruction:
"paracetamol 500 mg twice a day"). The cutoff `LID_EN_MIN_CONF` is now 0.8, which fixes those two and breaks none. Between 0.5
and 0.8 Tamil and English mix and no cutoff separates them (one English turn at 0.60 still goes to the Tamil engine).
Caution: in one CPU replay a 3 s Tamil turn was read as English and Whisper invented a sentence; if English hallucinations
appear on Tamil turns, set `LID_EN_MIN_CONF=0.9`.

**5. The English transcript is the weakest link and the note inherits it.** Garbled Tamil-to-English text produces a
confidently written wrong note: "Me and Taei did everything in Nino's house" became "sexual activity" with the long
prompt and "unspecified activity" with the simple one. Showing the original Tamil beside the English, and the
`note_flags` highlights, are the doctor's protection.

**6. Other fixes this round:** merge floor and "identical voice" merge (a doctor-only recording no longer gets a fake
patient), delete keeps test recordings, `draft_note_status`, ffmpeg path, replay tool uses the same Ollama model name as the API.

**Still open:** Tamil speech-to-text word errors ("ஹெல்தி" for "எழுதி"), translation word-sense errors, Tanglish turns
(English words inside Tamil) that go to the Tamil engine and come out garbled, short English turns under 2 s, and no
measured WER/CER. Next: a Tamil reader corrects `reference.draft.json` for 5 to 10 of these recordings; then score
IndicConformer, Jivi and the dropout guard with `eval_recordings.py --rerun`.


---------------------------------------------------------------------------------------------------------------------

## 9. Update, 15 Oct: scenario-based test plan written

`TEST_PLAN.md` (new, in this folder) is a scenario-based test plan built from README.md, API.md, this document and the
endpoints in `api.py`. It has 85 scenarios (30 P0, 43 P1, 12 P2) in groups A to M: consultation workflows, speakers and
interruptions, language routing, code-mix and translation, note safety, drug check, doctor voice enrolment, API and
security, privacy and retention, resilience, performance, accuracy measurement, and the existing automated suites. It also
gives test data, an execution order (about 5 days), entry and exit criteria, and defect severities.

**Status: written, not yet executed.** No scenario in it has been run, so it adds no new measurements.

**Findings from writing it**
1. The existing automated tests (`test_*.py`) cover pipeline logic, but nothing covers the API layer (auth, consent,
   validation, retention, deletion, queue limit) or the voice-enrolment endpoints end to end. Stub-model API tests are the
   first thing to automate (sections H to J of the plan).
2. The accuracy section (L) has no pass/fail targets, because no human-corrected `reference.json` exists yet (section 6,
   item 6, and section 8). A clinical lead must set targets before it can gate a release.
3. Three known weak spots are written as "record the result" scenarios rather than expected passes: a companion who speaks
   once late (B4), garbled translation becoming a wrong note (E7), and the Qwen translation fallback not failing loudly (D7).

**Next:** run section M and the stub-model API scenarios first, then synthetic and real-recording scenarios, then
performance and accuracy, as laid out in the plan.


---------------------------------------------------------------------------------------------------------------------

## 10. Update, 15 Oct: 32 of 33 review findings fixed and tested

An outside review listed 33 issues. All 33 were checked first (22 by running code, 11 by reading it); then fixed and tested.
Nothing below is an accuracy measurement: no human-corrected `reference.json` exists yet (finding 28 stays open).

**Fixed, with the test that proves it** (`test_fixes.py`, 16 tests, plus the API checks below)
| # | Fix |
|---|---|
| 3 | "one thousand two hundred mg" is now 1200 mg (was 100200) |
| 4 | speaker labels/timestamps, clock times and money no longer count as "numbers said", so a bill of 500 rupees cannot support "500 mg" |
| 5 | translation now runs for every script the API accepts (te kn ml bn gu pa or ur), not only Tamil and Hindi/Marathi |
| 6 | no IndicTransToolkit: the job fails with an install message; the LLM translator needs `ALLOW_LLM_TRANSLATION_FALLBACK=true` |
| 7 | a translator error is never passed on as English: segment flagged `translation_failed`, note input shows the original text, job warning |
| 8 | whole-number matching (500 is not found in 1500 or 5000) in the translation check and in the evaluation scripts (also 23) |
| 9 | the lost-negation check runs on every job, not only with post_edit (`negation_review`, job warning) |
| 10 | post-edit: numbers must keep order and stay with their own medicine; opposite words (increase/decrease, before/after, left/right ...) are rejected |
| 11 | one `draft_note_checked()` used by the API, `run_local.py` and `replay_recording.py` |
| 12 | transcripts over 24,000 characters add a warning and a line at the top of the note (assist: 6,000) |
| 13 | stale `draft_note.md`, `interruptions.md`, `clinical_suggestions.md` are removed when a run does not produce them |
| 2 | `TEST_CAPTURE_ALL` keeps a recording only if the request says `test_consent=true` |
| 14, 15 | delete while processing leaves no files; a test copy can be erased after the job is gone; ids are validated |
| 16 | queue limit reserves a place before the upload (12 overlapping uploads, limit 3: 3 accepted, 9 refused) |
| 17, 18 | a damaged `job.json` is set aside; a queued job with no audio is marked failed |
| 19 | the worker survives any single job's error; `/health` returns 503 if a thread is dead |
| 20 | `MAX_AUDIO_MINUTES` (default 90), checked before decoding |
| 21 | segment `english_text` is exactly what the note was written from (`english_translation` is the raw translator output) |
| 22 | approval must be filed under the consultation's own `doctor_ref`; still not authentication (shared key) |
| 24-27 | F1 is 0 not null; speech outside the reference counts; empty output/reference scored without a dummy word; `--reuse` only when script and settings match |
| 29 | `unittest discover` and `python test_code_mix.py` now run every test (was a NameError and 5 of 8) |
| 30 | metrics count a note as generated only when its status is `ok` |
| 31, 32 | both clients send every option and delete with the test-copy flag; `requirements-lock.txt` pins the tested environment; psutil and sacrebleu added |
| 33 | `clinical_assist.verify_answer` tags lines with a missing or unretrieved citation, or a dose not in the cited excerpt |
| 1 | `.gitignore`, `.env.example` and `make_code_zip.ps1` (code only). **The real keys in `.env` still have to be rotated by you.** |

**Not fixed**: 28 (needs a Tamil reader to correct references); 20 covers recording length only, not total processing time.

**Tests run:** 46 pytest tests pass; API checks with stubbed models all pass (delete while processing, consent, erase test copy,
12 overlapping uploads, over-long recording, a crashing job, wrong-doctor approval, corrupt/missing-audio restore).
**Real recordings:** all 11 stored test recordings were replayed through the real pipeline (GPU, real models) with `--note`:
11 of 11 completed, 11 notes written and none withheld, 0 translation failures, no invented dose. The lost-negation check
flagged 4 segments over the 11 recordings; reading them, at least 2 are not genuine lost negations (a word containing "இல்ல"
or a mistranslated fragment), so it over-flags slightly, which is the safe direction. Roles come from today's doctor print,
so they can differ from the live run (recording 0991b834 has no Doctor: the doctor's print did not match either voice).