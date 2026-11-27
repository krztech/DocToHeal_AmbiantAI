# DoctoHeal Scribe: scenario-based test plan

Scope: the Scribe API (`api.py`) and the pipeline behind it (diarization, language ID, ASR, code-mix recovery,
translation, speaker roles / interruptions, draft note, drug check, doctor voice print, metrics, privacy).
Source of truth for behaviour: `README.md`, `API.md`, `APPROACH_AND_TIMELINE.md`.

## 1. Objectives and what "pass" means

| # | Objective | Why it matters |
|---|---|---|
| O1 | No wrong clinical fact reaches the note unflagged (drug, dose, number, speaker) | Patient safety |
| O2 | A third party's content never lands in this patient's note | Cross-patient leakage |
| O3 | Consent, retention, deletion and audit behave exactly as documented | Privacy / legal |
| O4 | Failures degrade to partial results with a warning, never a silent wrong answer | Doctor trust |
| O5 | Service stays usable under realistic load (one GPU, one job at a time) | Operability |

Pass rule: every **P0** scenario passes; no open P1 without a written waiver; P2 results are recorded, not gating.

## 2. Environments and test data

| Item | Detail |
|---|---|
| Machine | Windows, NVIDIA GPU 16 GB (also one run on 8-12 GB), ffmpeg on PATH, Ollama with `qwen2.5:7b` |
| Config | Clean `.env` copy of `.env.example`; `SCRIBE_API_KEY` set; one uvicorn worker on port 4011 |
| Modes | A: stub models (fast, API logic only). B: real models (end-to-end) |
| Synthetic audio | `eval_dialogues.py` set T1 pure Tamil, T2 pure English, T3 light mix, T4 heavy mix, T5 walk-in |
| Real audio | `test_recordings/` and `test_recordings_pinned/` (consented only; encrypted disk). Use `replay_recording.py` for repeatable runs |
| Edge audio (create) | 3 s greeting only; 10 min consultation; silence; noise only; clipped audio; one voice playing both parts; two simultaneous voices; mp3 / m4a / webm / wav / flac / ogg; 0-byte file; renamed `.exe` |
| Doctors | Dr A enrolled (`dr_` + 24 hex), Dr B not enrolled |

Record for each run: job id, build / commit, `.env` overrides, model versions, `timings`, `warnings`, pass / fail, defect id.

## 3. Scenario catalogue

Format: **ID / Priority / Scenario** then Given / When / Then.

### A. Consultation workflows (end-to-end happy paths)

**A1 / P0 / Tamil-English consultation, doctor speaks first**
- Given Dr A enrolled, API up, 90 s Tamil + English consultation (T4 or a real recording).
- When the app uploads with `consent=true`, `patient_ref`, `languages=en,ta`, `doctor_ref`, then polls until `done`.
- Then status goes `queued -> processing -> done`; roles are Doctor and Patient; `transcript`, `transcript_english`, `draft_note`, `timings.total` present; `draft_note_status=ok`; disclaimer present; audit shows created, started, finished.

**A2 / P0 / Patient speaks first**
- Given same audio but patient opens the conversation.
- When processed with `doctor_ref=Dr A`.
- Then the voice match labels the correct speaker Doctor even though they speak second; no "Doctor voice not matched" warning. Repeat with `doctor_ref` omitted: placeholder rule applies, no warning.

**A3 / P0 / Doctor approves the note**
- Given a `done` job.
- When `PUT /approval` with `approved_by`, `final_note`; then GET.
- Then `approval` populated, audit has `approved`; approving a `queued`/`processing`/`failed` job returns `409`.

**A4 / P0 / Consent withdrawn after approval**
- When `DELETE /v1/consultations/{id}`.
- Then audio, transcript, note, approval all gone; later GET is `404`; audit has `deleted` and no transcript text.

**A5 / P1 / Pure English consultation (T2)**
- Then English routed to Whisper in Latin script; `language=en`; no Tamil-script `original_text`; no translation step needed; note produced.

**A6 / P1 / Pure Tamil consultation (T1)**
- Then every turn `language=ta`; each has `english_text`; `missing_from_english` empty or surfaced in flags.

**A7 / P1 / Other Indic languages (hi, te, kn, ml, mr, bn, gu, pa, or, ur)**
- One short consultation per language through `languages=`.
- Then correct engine route, no crash; `engine=parrotlet` with Tamil is documented as unsupported: confirm the behaviour is a clear message, not a silent bad result.

**A8 / P1 / Assist enabled (`assist=true`)**
- With ICMR index built: `decision_support` filled, citations and excerpts present, kept separate from the SOAP note.
- Without index: job still finishes with a warning (O4).

**A9 / P2 / `translate=false`, `notes=false`**
- Then no `english_text` / `draft_note`; `draft_note_status=off`; transcript still delivered.

### B. Speakers, roles and interruptions

**B1 / P0 / Walk-in mid-consultation (T5)**
- Given a previous patient interrupts to ask about Metformin before or after food.
- Then the walk-in is `Third party`; their turns and the doctor's replies in the window carry `interruption: 1`; `metformin` / `500` are absent from `transcript_english`, `draft_note`, `decision_support`; present in `interruptions` and `interruptions_report`; `warnings` has an entry; original `transcript` has inline `>>> INTERRUPTION` markers.

**B2 / P0 / Patient turns wrongly dropped as a walk-in**
- Run T1-T4 and 5 real recordings with `speakers=0`.
- Then zero of the patient's own substantive turns are tagged as interruption. (The costly error per `eval_dialogues.py`.)

**B3 / P1 / Companion present throughout**
- Parent or spouse answers for the patient from the start.
- Then role `Companion`, included in the note.

**B4 / P1 / Known failure mode: companion speaks once, late**
- Expected: may be classed as a walk-in. Pass = it is reported (not deleted) in `interruptions` so the doctor can move it back. Record the rate.

**B5 / P1 / `speakers` pinned to 2 with a walk-in**
- Documented to merge the walk-in. Confirm the API still accepts 1-6 and rejects 7 with `400`, and that the doc warning matches the behaviour.

**B6 / P1 / One voice playing both parts**
- Then no fake patient invented (merge floor / identical-voice merge); a warning or single role is returned; no crash.

**B7 / P1 / Doctor only, patient only**
- Doctor-only: no fabricated patient. Patient-only: stray tiny `Companion` is a known issue; record whether it appears and that it carries no note content.

**B8 / P2 / Overlapping speech, 1-2 s replies**
- Record role accuracy; weakest areas per README. Not gating.

### C. Language ID and ASR routing

**C1 / P0 / English dose instruction at medium confidence**
- Turn: "paracetamol 500 mg twice a day" (Whisper P(en) 0.8-0.9).
- Then routed to English engine (`LID_EN_MIN_CONF=0.8`); dose intact in `original_text`.

**C2 / P1 / Short turns (< 2 s)**
- "Okay", "Yes", "Haan".
- Then copies previous language; `language_confidence: null`. With `LID_MIN_SECONDS=1.0` replay, compare routing. Record regressions.

**C3 / P1 / Tamil turn misread as English**
- 3 s Tamil turn; check no hallucinated English sentence. If seen, retest with `LID_EN_MIN_CONF=0.9`.

**C4 / P1 / ASR dropout guard**
- Turn >= 8 s where the Indic engine writes under 1 word per second (recordings with the known 13 s and 20 s dropouts).
- Then Jivi re-transcribes; kept only if >= 1.8x words; `asr_note` and `warnings` set; Jivi not loaded otherwise.

**C5 / P1 / Noise-only, silence-only, music**
- Then VAD skips segments with a warning; no invented speech in the transcript; job `done` (empty) or `failed` with a clear reason, never a made-up note.

**C6 / P2 / Accents, speaker distance, phone mic vs headset**
- Record WER / CER against a verified `reference.json` where available.

### D. Code-mix recovery and translation

**D1 / P0 / Drug names written phonetically in Tamil**
- "மெட் ஃபார்மின்" must recover to Metformin; `code_mix_fixes` lists it; `original_text` unchanged; final English contains "Metformin", not "Met Farm".

**D2 / P0 / Numbers and doses survive every stage**
- "130 by 80", "102", "650 mg", "twice a day": check raw ASR, normalized and English (the three checkpoints `eval_dialogues.py` scores). Any loss appears in `missing_from_english` or `UNCLEAR`.

**D3 / P0 / Ambiguous near-match is refused, not guessed**
- "after food" vs "before food" one edit apart: expect no substitution and a flag.

**D4 / P1 / Real Tamil word not hijacked**
- "வாந்தி" (vomit) must be left for the translator; "வேர்வை இல்ல டாக்டர்" must not become "It's not a doctor".

**D5 / P1 / Long unpunctuated turn**
- Two-clause turn ("இருமல் இருக்கா? Any vomiting?"): both clauses appear in English.

**D6 / P1 / Translation retry**
- Force a clause that drops a number; expect `translation_retried=true` and hybrid output; if still missing, `[missing from the English: ...]`.

**D7 / P1 / Translator unavailable**
- Remove IndicTransToolkit: fallback to Ollama labelled "(LLM translation, verify)". Open item from the timeline: confirm this fails loudly, not silently.

**D8 / P1 / Tamil symptom glossary**
- "தலா வலி" yields `symptom_flags` near-miss for headache; transcript text unchanged; entries labelled draft until `status=reviewed`.

**D9 / P2 / Word-sense errors ("வாங்க" read as "buy")**
- Log findings against the review-screen requirement: the original Tamil must be visible next to the English.

### E. Draft note safety

**E1 / P0 / Invented dose is withheld**
- Force a note containing "500 mg" not in the transcript (prompt injection or mock LLM).
- Then `draft_note_status=withheld`; the transcript still delivered; reason in `warnings`.

**E2 / P0 / Quote from a speaker who never spoke**
- Same method; expect `withheld`.

**E3 / P0 / Too-short transcript**
- Greeting only (< 40 words): `not_drafted`, no invented consultation.

**E4 / P0 / Notes never mix between patients**
- Run two consultations back-to-back with distinct, unique facts.
- Then no fact from job 1 in job 2 (stateless Ollama calls).

**E5 / P1 / `note_flags` highlights**
- Normal translated note: about 4 flagged lines is expected and must not block; `draft_note_status=ok`. Regression guard for the earlier bug (6 of 10 notes withheld).

**E6 / P1 / Note step fails (Ollama stopped)**
- Then `draft_note_status=unavailable`, transcript delivered, `warnings` explains.

**E7 / P1 / Garbled English -> confidently wrong note**
- Use the "Me and Taei did everything in Nino's house" recording. Expect no "sexual activity" claim without an `(verify)` or flag. Known weak spot; record the outcome.

**E8 / P1 / Third party excluded from note**
- Covered with B1; also verify the system-added "unrelated person interrupted" line appears only when an interruption was detected.

**E9 / P2 / Long consultation vs `NOTE_NUM_CTX`**
- 20+ min transcript: confirm nothing is silently truncated from the note input.

### F. Drug check (`drug_flags`)

**F1 / P0 / Near-miss brand name**
- "Pantacid 40 mg": `near_miss` suggests the commonly stocked name; transcript unchanged.

**F2 / P0 / Unusual dose**
- Known drug, strength not in list (for example Metformin 5000 mg): `dose_unusual`; top-level warning added.

**F3 / P1 / Unknown drug before dose**
- Made-up word then "10 mg": `unknown_drug`.

**F4 / P1 / False-alarm rate**
- Run on 10 real recordings; list every flag, classify TP / FP; a word without a dose or form after it must not be near-miss flagged.

**F5 / P1 / Formulary missing**
- Rename `clinic_drugs.json`: check silently off, job completes, behaviour documented.

**F6 / P2 / Load time**
- Formulary load around 0.5 s; no per-job reload regression.

### G. Doctor voice enrolment

**G1 / P0 / Good enrolment**
- 25-30 s, 16 kHz mono WAV, `consent=true` -> `200 {enrolled:true}`; GET returns enrolled with timestamp; re-enrol replaces the print.

**G2 / P0 / Rejections (`422`, one plain sentence, no content echoed)**
- < 20 s speech; clipped audio; noisy; two voices; non-WAV. Each returns `422` with its own reason.

**G3 / P0 / Validation**
- Bad ref (`dr_xyz`, uppercase hex, names) -> `400`; `consent` absent or false -> `400`; oversize -> `413`.

**G4 / P0 / Delete**
- `DELETE` -> `204`; again -> `204`; GET -> `{enrolled:false}` (never `404`).

**G5 / P1 / No-match behaviour**
- Dr B (not enrolled) or a stranger's voice: job still finishes; warning "Doctor voice not matched; speaker roles were guessed"; if best score < `VOICE_NOT_DOCTOR_BELOW` nobody labelled Doctor.

**G6 / P1 / Threshold sweep on real audio**
- Read scores from `audit.jsonl`; confirm the same-person vs different-person gap (real data: 0.67-0.89 vs 0.19-0.59; one patient hit 0.53). Record any wrong label at `VOICE_MATCH_THRESHOLD=0.45`.

**G7 / P1 / Biometric privacy**
- Enrolment audio is not on disk; `voice_data/` holds only embedding + `enrolled_at`; retention purge does not delete prints; audit logs events and scores only.

**G8 / P2 / Re-enrol then replay**
- Replays use today's print; confirm the tool does not claim to reproduce older roles.

### H. API contract, security and validation

**H1 / P0 / Authentication**
- Missing, wrong, or empty `X-API-Key` on every `/v1/*` route -> `401`; `/health` open; server refuses to start without `SCRIBE_API_KEY` (and with a key < 16 chars).

**H2 / P0 / Consent gate**
- `consent` absent / `false` / `"yes"` -> `400`; nothing written to `DATA_DIR`.

**H3 / P0 / `patient_ref` validation**
- Accept `p-123_A`; reject empty, 65 chars, spaces, `@`, a phone number or name pattern, `../`.

**H4 / P0 / Path traversal / unknown id**
- `GET /v1/consultations/../..`, random uuid, deleted id -> `404`, no filesystem leak.

**H5 / P0 / File handling**
- Allowed types accepted; `.exe`, `.txt`, double extension, no extension -> `400`; 0-byte file; file > `MAX_UPLOAD_MB` -> `413` with no partial file left; corrupt audio -> `failed` with reason, server stays up.

**H6 / P1 / Parameter validation**
- `languages=xx`, `engine=foo`, `speakers=-1/7`, `doctor=abc`, `doctor_ref=bad` -> `400` each with the documented message.

**H7 / P1 / Queue limit**
- Submit `MAX_QUEUE+1` waiting jobs -> `429`; `queue_position` reported for waiting jobs.

**H8 / P1 / Webm / m4a without ffmpeg**
- Unset `FFMPEG_PATH`, remove ffmpeg from PATH: clear failure; restart after fixing PATH recovers (service only sees PATH at start).

**H9 / P1 / CORS**
- Empty `SCRIBE_CORS_ORIGINS`: browser origin refused; set an origin: only that one allowed.

**H10 / P2 / Metrics endpoint**
- `GET /v1/metrics` and `?since=` return p50 / p95 / max; contains no transcript, note, name, audio.

### I. Privacy, retention and audit

**I1 / P0 / `KEEP_AUDIO=false`**
- Audio removed when processing finishes (also on failure).

**I2 / P0 / Retention purge**
- Set `RETENTION_HOURS` to a short value: results purged automatically; audit has `purged`; voice prints and test recordings are not.

**I3 / P0 / Audit log content**
- Every event type present; grep `audit.jsonl` for transcript or note words -> none.

**I4 / P0 / Test recording consent**
- `test_store=true` without `test_consent` -> `400`; with both: files saved in `test_recordings/<id>/`; normal `DELETE` keeps them; `?erase_test_recording=true` removes them.

**I5 / P1 / `TEST_CAPTURE_ALL`**
- Failed jobs and jobs deleted while queued are still captured; verify with `check_recording_coverage.py`.

**I6 / P1 / Cross-job isolation**
- Two patients' jobs: no ID, text or audio crossover in `api_data/`, logs, or responses.

**I7 / P2 / At-rest check**
- Confirm BitLocker / disk encryption and folder ACLs on `api_data`, `voice_data`, `test_recordings*` (operations checklist, not code).

### J. Resilience and failure handling

**J1 / P0 / Pipeline stage failure -> partial result**
- Kill Ollama mid-job, then break the translator, then the diarizer separately: each yields the best partial result plus `warnings` (O4); the job is not stuck in `processing`.

**J2 / P1 / Server restart mid-job**
- Job state is in memory: record exactly what the client sees after restart (documented limitation); no orphan audio left behind.

**J3 / P1 / GPU out-of-memory**
- Run with other GPU programs consuming memory (about 1 GB headroom): job fails with a clear error and the next job still runs.

**J4 / P1 / Client abandons**
- Upload then disconnect, delete while queued, delete while processing: no crash, no leftover files.

**J5 / P2 / `EVICT_AFTER_USE` combinations**
- Same output with and without eviction; reload time is the only difference.

### K. Performance and capacity

**K1 / P1 / Response time and real-time factor**
- 1, 5, 10, 20 min audio: record p50 / p95 `timings`, RTF, VRAM peak, power. Check against the stated SLA (180 s used in `load_test.py`).

**K2 / P1 / Concurrency (`load_test.py --levels 1,2,4,8 --sla 180`)**
- Largest N with p95 inside the SLA is the capacity number; confirm jobs run one at a time and none are lost; `429` appears beyond `MAX_QUEUE`.

**K3 / P1 / Soak**
- 4 hours of mixed jobs: no VRAM creep, no growing queue latency, no leaked temp files, metrics files rotate sanely.

**K4 / P2 / 8-12 GB GPU and CPU-only**
- `engine=indic` works on smaller GPU; CPU-only completes but is slow (documented).

### L. Accuracy (measurement, not pass/fail until baselines are agreed)

**L1 / P1 / WER / CER**
- Needs corrected `reference.json` ("verified": true) for 5-10 real recordings; run `eval_recordings.py` and `--rerun` to compare settings (`SOUTH_ASR`, `LID_EN_MIN_CONF`, `LID_MIN_SECONDS`, `DIAR_*`).

**L2 / P1 / Clinical-entity recall**
- Drug name recall, dose recall, number precision / recall, Doctor-label F1, drug-flag precision / recall. Targets to be set by the clinical lead before the run (none exist today).

**L3 / P1 / Clinician note review**
- Tamil-speaking doctor grades 10 notes: wrong / invented / missing items, severity. Any invented medication = P0 defect.

**L4 / P2 / Regression set**
- Pin `test_recordings_pinned/` replays before each release; compare before / after for roles, flags, warnings.

### M. Existing automated suites (run first, every build)

`python -m pytest test_code_mix.py test_merge.py test_note_guard.py test_post_edit.py test_voiceprint.py test_dialogues.py`, then `python eval_dialogues.py --max 3`, then the full `python eval_dialogues.py --notes ollama` before release. Gap: none of these cover the API layer (H, I, J) or the voice-enrolment endpoints end to end; automate those in mode A with stub models.

## 4. Priority summary

| Priority | Count | Scenarios |
|---|---|---|
| P0 | 30 | A1-A4, B1-B2, C1, D1-D3, E1-E4, F1-F2, G1-G4, H1-H5, I1-I4, J1 |
| P1 | 43 | A5-A8, B3-B7, C2-C5, D4-D8, E5-E8, F3-F5, G5-G7, H6-H9, I5-I6, J2-J4, K1-K3, L1-L3 |
| P2 | 12 | A9, B8, C6, D9, E9, F6, G8, H10, I7, J5, K4, L4 |

## 5. Execution order and schedule

1. **Day 1:** section M automated suites, plus mode-A API scenarios (H, I, G3-G4, A3-A4, J1).
2. **Day 2-3:** synthetic end-to-end (A1-A8, B1, C1, D, E, F) on real models.
3. **Day 4:** real consented recordings (B2, C2-C5, E7, G6, F4), replays with `replay_recording.py`.
4. **Day 5:** performance and soak (K), then accuracy measurement (L) once references are corrected.

## 6. Entry and exit criteria

- **Entry:** build tagged; `.env` documented; models downloaded and gated terms accepted; test data prepared; GPU free of other heavy jobs.
- **Exit:** all P0 pass; P1 pass or waived; defects triaged; capacity number (K2) and accuracy baselines (L1-L2) recorded in the report; `API.md` / `README.md` corrected wherever a scenario showed they disagree with behaviour.

## 7. Defect severity

| Severity | Example |
|---|---|
| S1 | Wrong or invented drug / dose in a note without a flag; third-party content in a patient's note; data not deleted after withdrawal; auth bypass |
| S2 | Wrong role on a substantive turn; transcript lost; job stuck; flagged item missing from `warnings` |
| S3 | Wrong language route on a short turn; false drug-flag alarm; slow response beyond SLA |
| S4 | Cosmetic, doc mismatch |

## 8. Risks and out of scope

- Synthetic TTS speech is cleaner than real patients; real recordings are few (10) and have no verified references yet, so accuracy numbers are indicative only.
- Voice similarity between doctor and patient can be high (0.53 seen); labelling is fragile in some rooms.
- Out of scope: ICMR licence review, medical-device regulatory status, Hugging Face model licence audit (owned by compliance).
- Real patient audio used in testing needs consent, an encrypted disk and deletion at the end of the test.
