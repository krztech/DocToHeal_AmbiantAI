# DoctoHeal Scribe API

Wraps the scribe pipeline as a job service so another app can use it:
**upload audio -> get a job id -> poll -> show the draft to the doctor -> save the approved note.**
One consultation takes seconds to minutes, so it is a queue, not a single request. One GPU processes one job at a time.

## Start it (Windows, in the `scribe` folder with the `.venv` active)
```
pip install -r requirements-api.txt
python -c "import secrets; print(secrets.token_urlsafe(32))"      <- copy the output as your API key
set SCRIBE_API_KEY=<that key>
set HF_TOKEN=<your hugging face token>
set OLLAMA_MODEL=llama3.1:8b                                       <- any model from `ollama list`
uvicorn api:app --host 127.0.0.1 --port 4011
```
Open http://127.0.0.1:4011/docs for the interactive docs. Use **one** uvicorn worker (do not add `--workers`): job state is in memory and the GPU is shared.
The server refuses to start without `SCRIBE_API_KEY`.

## Create the secret with Node and use it on both sides
The secret is just a long random string, so Node can generate it:
```
node -e "console.log(require('crypto').randomBytes(32).toString('base64url'))"
```
Use the **same value** in two places:
1. **Scribe API** (this server): `set SCRIBE_API_KEY=<secret>` before starting it.
2. **Your Node backend:** put it in its environment file, for example `.env`: `SCRIBE_API_KEY=<secret>` and `SCRIBE_URL=http://127.0.0.1:4011`. Keep `.env` out of Git, and never send the key to a browser or mobile app. Your Node backend calls the scribe API, and your frontend calls only your backend.
Change the secret (on both sides) if it is ever shared by accident. Port 4011: `run_api.bat` starts the API there (it stops with a message if `SCRIBE_API_KEY` is not set). If another program already uses 4011, check with `netstat -ano | findstr :4011`.

## Use it from Node (`scribe_client.js`, Node 18+)
```js
const scribe = require("./scribe_client");

const { id } = await scribe.createConsultation("consult.wav", { patientRef: "p-123", consent: true, languages: "en,ta" });
const job = await scribe.waitForResult(id);          // polls every 4 s
console.log(job.result.transcript_english, job.result.draft_note);
await scribe.approve(id, "dr-45", "final note text"); // after the doctor edits and approves
await scribe.remove(id);                              // if the patient withdraws consent
```
With Express and multer, pass the original filename (the API checks the extension): `scribe.createConsultation(req.file.path, { patientRef, consent, filename: req.file.originalname })`, then delete the temporary upload from your server.

## Endpoints
All except `/health` need the header `X-API-Key: <key>`.

| Method and path | Purpose |
|---|---|
| `GET /health` | Alive check, device, queue length |
| `POST /v1/consultations` | Upload audio and start a job (returns `202` and an `id`) |
| `GET /v1/consultations/{id}` | Status and, when done, the result |
| `PUT /v1/consultations/{id}/approval` | Save the doctor-approved note (`approved_by`, `final_note`) |
| `DELETE /v1/consultations/{id}` | Erase audio, transcript, note and approval. Add `?erase_test_recording=true` to also erase a test copy (testing-consent withdrawal) |
| `POST /v1/doctors/{ref}/voice` | Enrol a doctor's voice print from a reading (see below) |
| `GET /v1/doctors/{ref}/voice` | `200 {"enrolled": true\|false, "enrolled_at": ...}` (never 404) |
| `DELETE /v1/doctors/{ref}/voice` | Remove the print; `204`, also when it is already gone |

### Doctor voice enrolment
**Do not make up a `doctor_ref` at sign-in** (a new ref means no stored print, so the doctor is asked to record again). After login call `POST /v1/doctors/resolve` (form field `doctor_id` = the doctor's stable DoctoHeal user id). It returns `{"doctor_ref": "dr_...", "enrolled": true|false, "enrolled_at": "<ISO time>"|null}`; the same `doctor_id` always gives the same `doctor_ref`. Only if `enrolled` is `false`, ask for a recording and `POST /v1/doctors/{ref}/voice`. The ref is derived with a secret kept in `VOICE_DIR/.ref_secret`: back that file up with the prints, and do not delete it (new refs would be issued and every doctor would need to re-enrol).

`{ref}` is an opaque id, `dr_` + 24 lowercase hex characters (no names); anything else is `400`.

`POST /v1/doctors/{ref}/voice` is a multipart form with `audio` (one 16 kHz mono WAV, about 25 to 30 s of the doctor reading a passage) and `consent` (`true`, otherwise `400`). Success: `200 {"enrolled": true, "enrolled_at": "<ISO time>"}`; a new enrolment replaces the old print. A take that cannot be used gets `422 {"detail": "<one plain sentence>"}` (never audio or text content) when: under 20 s of speech, clipped audio, too much background noise, more than one voice, or a file that is not a readable WAV.

In `POST /v1/consultations`, send `doctor_ref`: after diarization every speaker is compared with the stored print (cosine similarity, best match at or above `VOICE_MATCH_THRESHOLD`) and that speaker is the Doctor, even if they speak second; the others are labelled Patient, Companion or Third party as before. If the doctor is not enrolled or nothing matches, the job still finishes using the `doctor` rule and `warnings` gets `"Doctor voice not matched; speaker roles were guessed"`. The match score is written to `audit.jsonl`, not to the result. If `doctor_ref` is omitted, behaviour is exactly as before (no warning).

### POST fields (multipart form)
| Field | Required | Meaning |
|---|---|---|
| `audio` | yes | wav, flac, ogg (mp3, m4a, webm need ffmpeg on the server). Max 200 MB by default |
| `consent` | yes | must be `true`; the request is refused otherwise. Your app must collect and store the patient's consent itself |
| `patient_ref` | yes | an opaque id from your system, 1-64 characters (letters, digits, `_`, `-`). **No names or phone numbers** |
| `languages` | no | languages expected, default `en,ta`. Codes: en hi ta te kn ml mr bn gu pa or ur |
| `engine` | no | `indic` (default, light), `auto`, `parrotlet` (heavy, needs ~10 GB GPU memory, no Tamil) |
| `speakers` | no | default `0` = detect 2 to 5 speakers. **Keep it 0** so a third person walking in can be found; pinning a number forces diarization to exactly that many voices and merges a walk-in into the doctor or the patient |
| `doctor` | no | `first` (first speaker is the doctor, a placeholder) or the 0-based order of the doctor's voice. Used when `doctor_ref` is absent or does not match |
| `doctor_ref` | no | opaque id of an enrolled doctor (`dr_` + 24 hex). The speaker whose voice matches the stored print is labelled Doctor. See "Doctor voice enrolment" |
| `translate`, `notes` | no | default `true` |
| `assist` | no | `true` adds ICMR-based suggestions for the doctor (needs the ICMR index built) |

### Status values
`queued` -> `processing` -> `done` or `failed` (`error` has the reason). While queued you also get `queue_position`.

### Result (when `status` is `done`)
```json
{
  "id": "…", "status": "done", "patient_ref": "demo-001",
  "result": {
    "segments": [
      {"start": 12.2, "end": 18.3, "speaker": "SPEAKER_01", "role": "Patient", "language": "ta",
       "language_confidence": 0.99, "code_mixed": true,
       "original_text": "டாக்டர் டிசினிஸ் வருது",
       "normalized_text": "டாக்டர் dizziness வருது",
       "english_text": "Doctor, I get dizziness",
       "translation_retried": false, "missing_from_english": [],
       "code_mix_fixes": [{"heard": "டிசினிஸ்", "english": "dizziness", "match": "alias"}],
       "code_mix_unresolved": [], "interruption": null,
       "symptom_flags": [{"term": "headache", "match": "near-miss", "heard": "தலா வலி", "reviewed_glossary": false}]}
    ],
    "transcript": "…", "transcript_english": "…",
    "interruptions": [
      {"id": 1, "start": 70.0, "end": 88.0, "speakers": ["Third party", "Doctor"],
       "lines": [{"role": "Third party", "start": 70.0, "text": "…", "english": "…"}]}
    ],
    "interruptions_report": "# Interruptions during the consultation …",
    "draft_note": "…", "decision_support": null,
    "warnings": [], "disclaimer": "Draft generated by AI for the treating doctor …",
  "timings": {"diarization": 6.3, "ASR jivi": 5.4, "draft note (Ollama)": 11.8, "total": 33.0}
  },
  "approval": null
}
```
Partial results are returned: if the note step fails, the transcript is still delivered and `warnings` explains why.

### Speakers, and what is in the note
`role` is `Doctor`, `Patient`, `Companion` (a relative or attendant present throughout) or
`Third party` (someone who walked in mid-consultation about their own treatment).

`transcript_english`, `draft_note` and `decision_support` cover **this patient only**: a third party's
turns and the doctor's replies to them are excluded, because they are about a different person. Those
turns carry `"interruption": 1` and are returned in full under `interruptions`, with a ready-to-show
Markdown version in `interruptions_report`, plus a `warnings` entry. Show them to the doctor next to the
note - the split is a timing heuristic, so a companion who spoke once, late, can land there by mistake and
the doctor needs to be able to move it back. `transcript` (the original-language one) contains everything,
with `>>> INTERRUPTION n begins` markers inline.

### Draft note (`draft_note`, `draft_note_status`, `note_flags`)
The note is written by a local LLM (Qwen2.5-7B) from the English transcript, with a short prompt: six headings, "use only what is in the transcript", "(verify)" for doubtful items. The doctor always gets to edit it. `result.draft_note_status` says what happened:
- `ok`: written; show it as an editable draft. `note_flags[]` lists lines that use numbers or words that are not in the transcript. These are **highlights for the doctor, never a reason to block**: Tamil to English translation is paraphrased, so about 4 lines per note are flagged whatever the prompt (blocking on that count withheld 6 of 10 real notes).
- `withheld`: only when the note contains a **medicine dose or volume nobody said** (a "500 mg" or "10 ml" not in the transcript, number words such as "five hundred" count as said) or **quotes a speaker who never spoke**.
- `not_drafted`: the transcript has fewer than `NOTE_MIN_WORDS` (40) words, so the model would invent a consultation from a greeting.
- `unavailable`: the note step failed; `off`: `notes=false`.
The "an unrelated person interrupted" line is added by the system, only when an interruption was detected.

A garbled transcript still produces a poor note: in a real recording the translation "Me and Taei did everything in Nino's house" became "sexual activity" in the note. The cure is a correct transcript, so the doctor must compare the note with the original text.

Notes from different consultations cannot mix: each note request is a single stateless call to Ollama (no conversation history, nothing shared between jobs).
### Drug check (`drug_flags`)
Each segment has `drug_flags`, a list of `{kind, heard, ...}` with `kind` = `near_miss` (heard "Pantacid", nearest formulary name "Pantocid"), `dose_unusual` (known drug, dose not among its listed strengths) or `unknown_drug` (a word right before a dose that is not in the formulary). **The transcript is never changed**; the result gets a warning and the doctor confirms. It runs locally against `clinic_drugs.json`. Build that file from a medicine list you downloaded with `python build_formulary.py medicines.csv`, and have a pharmacist review it. The shipped `clinic_drugs.json` (137,286 names, 13 MB, loads in about 0.5 s) was built from [junioralive/Indian-Medicine-Dataset](https://github.com/junioralive/Indian-Medicine-Dataset) (MIT licence, 253,973 products; available, allopathic rows only): brand names, generic ingredient names, forms, and strengths taken from the brand name or a single-ingredient composition. It is a public dataset, not your pharmacy stock, and it has junk and look-alike brand names. So a near-miss is only checked for a word that has a dose or "tablet/syrup/..." right after it, and the commonly stocked name is suggested. A strength missing from the list is flagged, not rejected; a pharmacist should review the list, and your own stock list should replace it when you have one. To rebuild: download `DATA/indian_medicine_data.csv` from that repo and run `python build_formulary.py indian_medicine_data.csv`.

### Why `original_text` can be in Tamil script for English speech
Each turn goes to ONE engine, chosen by a language-ID step: English to Whisper (Latin script), Tamil to the Indic engine, which writes any English it hears **phonetically in Tamil script** ("ஓகே டாக்டர்" for "Okay doctor"). That is expected for a Tamil turn with English words in it (code-mixed): `original_text` is the raw engine output, and `normalized_text` / `code_mix_fixes` show the English words put back. It is **wrong** for a turn that was entirely English; that happens when language ID is unsure (accent, noise, a very short turn). Check `language` and `language_confidence` on the segment: `language: ta` on speech that was English means misrouted, and `language_confidence: null` means the turn was too short and copied the previous language. In a measured test on TTS clips, the changes above raised English routed correctly from 69% to 97%; real accented or noisy speech will be worse, so check `language_confidence` in the metrics log and tune `LID_EN_MIN_CONF`.

### Code-mix fields
Indic ASR writes English words in the target script, which used to turn "Metformin" into "Met Farm" in
the note. `original_text` is exactly what the recogniser produced and is never edited. `normalized_text`
is the same turn with English words and digits restored, and is what the translation and the note are
built from; `code_mix_fixes` lists every substitution (`match`: `alias` exact lookup, `exact` skeleton
match, `near` one edit away - verify these). `code_mix_unresolved` holds English-sounding words that no
lexicon entry explains, usually a drug name the recogniser mangled beyond repair: check the audio.
`missing_from_english` lists numbers or English words present in the source but absent from
`english_text` - treat any non-empty value as a turn to read yourself.

## Call it
**curl (Windows: use `curl.exe`)**
```
curl.exe -X POST http://127.0.0.1:4011/v1/consultations -H "X-API-Key: YOUR_KEY" ^
  -F "audio=@consult.wav" -F "consent=true" -F "patient_ref=demo-001" -F "languages=en,ta"
curl.exe http://127.0.0.1:4011/v1/consultations/JOB_ID -H "X-API-Key: YOUR_KEY"
```
**Python:** see `client_example.py`.

**JavaScript (call this from your app's backend, not from the browser, so the key stays secret)**
```js
const form = new FormData();
form.append("audio", fileBlob, "consult.wav");
form.append("consent", "true");
form.append("patient_ref", "demo-001");
form.append("languages", "en,ta");
const { id } = await (await fetch(`${BASE}/v1/consultations`, { method: "POST", headers: { "X-API-Key": KEY }, body: form })).json();

let job;
do {
  await new Promise(r => setTimeout(r, 4000));
  job = await (await fetch(`${BASE}/v1/consultations/${id}`, { headers: { "X-API-Key": KEY } })).json();
} while (job.status === "queued" || job.status === "processing");
```
Typical flow in your app: upload -> poll -> show a review screen (original text, English text, symptom flags, draft note, audio if you kept it) -> doctor edits -> `PUT .../approval` -> store the final note in your own record.

## Metrics log and test recordings
Kept apart from the audit log and from patient data. Nothing in `metrics/` contains transcript, note, name or audio.

| File / endpoint | What it holds |
|---|---|
| `metrics/jobs.jsonl` | one line per job: **response time** (queue wait + processing), per-stage seconds, real-time factor (processing / audio length), **VRAM** (torch peak, whole-GPU peak, rise during the job), **GPU power and energy** (sampled from `nvidia-smi` every second), **cost** (electricity + hardware share, per job and per audio minute), **concurrency** at the time, and quality proxies (language confidence, translation retries, ASR errors, flags, warnings, voice-match score) |
| `metrics/http.jsonl` | every API call: route, status, milliseconds |
| `metrics/peaks.json` | all-time peaks: concurrent requests, jobs in the system, distinct clients |
| `metrics/load_tests.jsonl` | results of `load_test.py` |
| `GET /v1/metrics` | summary of all of the above (p50 / p95 / max); `?since=<ISO time>` to filter |

Honest limits: GPU memory and power are **device-wide**, so Ollama and other programs are included (`gpu_mem_delta_mb` is the rise above what was in use before the job). Power is measured for the GPU only; the rest of the machine is `SYSTEM_BASE_WATTS` x job seconds, an estimate. The default tariff and hardware cost are placeholders: set your own (below). One GPU runs one job at a time, so concurrent users queue; the maximum is measured with the load test, not assumed:

    python load_test.py --audio sample_consultation.wav --levels 1,2,4,8 --sla 180

It submits N consultations at once for each level and reports p50 / p95 response time and throughput. The largest N with p95 inside `--sla` seconds is the maximum concurrent users (written to `load_tests.jsonl`). Use a realistic recording, not a short clip.

### Accuracy (WER, CER, precision, recall)
These need the true text, so they are **not** computed at run time. They come from `eval_recordings.py` over recordings kept in `test_recordings/`:
1. Send `test_store=true` and `test_consent=true` with a consultation (the patient must agree that the recording is kept for testing; without `test_consent` the request is `400`). Or set `TEST_CAPTURE_ALL=true` on an internal test machine only.
2. The worker saves `audio`, `meta.json`, `result_snapshot.json` (the system's output) and `reference.draft.json` into `test_recordings/<id>/`. This folder is outside `DATA_DIR`, is not purged by retention, and is KEPT when the consultation is deleted (apps delete finished consultations routinely); erase it with `DELETE /v1/consultations/{id}?erase_test_recording=true` when the patient withdraws testing consent.
3. A person listens, corrects every text and role in `reference.draft.json`, sets `"verified": true` and saves it as `reference.json`. Optionally list the real drugs (`drugs`) and the words the drug check should flag (`expected_flags`).
4. `python eval_recordings.py` scores the live output; `python eval_recordings.py --rerun --label "jivi"` re-runs the pipeline on the same audio with the current `.env`, so settings (ASR engine, models, thresholds) can be compared on identical audio. Results: `metrics/accuracy_report.md/.json`, history in `metrics/accuracy.jsonl`.

**Testing a stored recording again.** `python replay_recording.py --list` shows what is stored. `python replay_recording.py <id>` runs the pipeline again on that audio with the current code and settings and prints the result next to what the live system produced at the time; `--env KEY=VALUE` (repeatable) overrides any setting for that run (for example `--env LID_EN_MIN_CONF=0.9 --env DIAR_MIN_SPEAKERS=1`), `--label` names it, `--note` also writes the draft note. Each replay is saved under `test_recordings/<id>/replays/`, so before/after runs of the same audio can be compared, and `eval_recordings.py --rerun` scores them once a `reference.json` exists.

It reports WER and CER (original language and English), word precision / recall, accuracy (1 - WER), role accuracy with Doctor-label precision / recall / F1, number (dose) precision / recall, drug name and dose recall, and drug-flag precision / recall / false alarms. A handful of recordings gives numbers that are indicative only.

**The test folder holds real patient audio.** Keep it on an encrypted disk, restrict access, and delete recordings when the test is over.

## Settings (environment variables)
| Variable | Default | Meaning |
|---|---|---|
| `SCRIBE_API_KEY` | required | the shared secret (16+ characters) |
| `HF_TOKEN` | none | Hugging Face token for the gated models |
| `OLLAMA_MODEL` | `qwen2.5:7b` | model used for notes and suggestions |
| `ICMR_INDEX_DIR` | `knowledge/index` | index built by `build_index.py` |
| `DATA_DIR` | `api_data` | where jobs, results and the audit log are stored |
| `KEEP_AUDIO` | `false` | audio is deleted as soon as processing finishes |
| `RETENTION_HOURS` | `72` | results are deleted automatically after this long |
| `MAX_UPLOAD_MB`, `MAX_QUEUE` | 200, 20 | upload size and waiting-jobs limits |
| `SCRIBE_CORS_ORIGINS` | none | comma list of allowed browser origins (leave empty if only your backend calls it) |
| `SOUTH_ASR` | `ai4bharat` | `ai4bharat` or `jivi`: who transcribes Tamil/Telugu/Kannada/Malayalam (`jiviai/audioX-south-v1`; accept its terms on Hugging Face). Other languages stay on their usual engine |
| `LID_MODEL` | `small` | Whisper size for language ID (`medium` is slower, slightly more accurate) |
| `TRANSLATE_BEAMS` | `3` | IndicTrans2 beam width; 5 is slowest |
| `DIAR_CLUSTER_THRESHOLD` | `0.85` | higher = fewer speakers (one voice stays one speaker); `0` = pyannote default |
| `DIAR_MERGE_SIM` | `0.5` | merge speakers whose voice similarity is at least this; `1.0` = off |
| `METRICS_DIR` | `metrics` | where the metrics log is written |
| `ELECTRICITY_RATE_PER_KWH`, `COST_CURRENCY` | 8.0, `INR` | **placeholder** tariff: set your own |
| `SYSTEM_BASE_WATTS` | `100` | estimated CPU + RAM + fans + PSU draw while a job runs (GPU power is measured) |
| `HARDWARE_COST_PER_HOUR` | `0` | machine price / expected useful hours; 0 = hardware not counted |
| `GPU_SAMPLE_SECONDS` | `1.0` | how often the GPU is sampled during a job |
| `TEST_RECORDINGS_DIR` | `test_recordings` | opt-in test copies of recordings (outside `DATA_DIR`, never purged by retention) |
| `TEST_CAPTURE_ALL` | `false` | keep EVERY consultation's audio in `TEST_RECORDINGS_DIR` (also failed ones, and ones deleted while queued), with no change in the app and no per-request flag. They survive `DELETE` and the 72 h purge. This is real patient audio kept without a per-patient consent flag: encrypted disk, restricted access, and a decision on who consented. Verify with `python check_recording_coverage.py` |
| `ASR_DROPOUT_GUARD` | `true` | when IndicConformer writes under 1 word per second for a turn of 8 s or more, that turn is also transcribed by Jivi and Jivi's text is kept only if it has at least 1.8x the words (flagged in `asr_note` and in `warnings`). On 190 real Tamil turns it triggered on 2 genuine dropouts (5 words for 13 s, 7 for 20 s) and nothing else; Jivi is not loaded otherwise |
| `NOTE_MIN_WORDS` | `40` | fewer transcribed words than this: no note is drafted (`not_drafted`) |
| `LID_EN_MIN_CONF` | `0.8` | a turn is sent to the English engine only if Whisper is at least this sure it is English; less sure goes to the Indic engine, which writes English in **Tamil script**. On 151 real turns (10 consultations): below 0.5 every turn was genuine Tamil; at 0.8 to 0.9 two garbled English turns (a medicine instruction among them) were fixed and none broke; between 0.5 and 0.8 Tamil and English mix, so no cutoff separates them. Set 0.9 to go back to the earlier behaviour |
| `LID_MIN_SECONDS`, `LID_SHORT_EN_CONF` | `2.0`, `0.98` | turns shorter than `LID_MIN_SECONDS` copy the speaker's previous language (original behaviour). Set `LID_MIN_SECONDS=1.0` to detect the language of 1 to 2 s turns too (English then needs `LID_SHORT_EN_CONF`). On TTS clips that raised English routed correctly from 69% to 97%, but it is **off by default** until checked on real recordings with `replay_recording.py` |
| `DIAR_MIN_SPEAKERS` | `2` | lower bound for diarization AND for the voice-merge step (`DIAR_MERGE_SIM`). A merge may combine pieces of one voice but never go below this many speakers: on a real recording with `DIAR_MERGE_SIM=0.5` and no floor, a doctor and a patient (voice similarity above 0.5) were merged into ONE speaker. 1 allows a single speaker; with an enrolled doctor the minimum is never below 2 |
| `VOICE_NOT_DOCTOR_BELOW` | `0.30` | if the best voice-match score is under this, the doctor is treated as absent and nobody is labelled Doctor (instead of guessing "first speaker") |
| `VOICE_FOLD_MAX_SECONDS`, `VOICE_IDENTICAL_SIM` | `8`, `0.90` | after a match, another speaker is folded into the doctor only if they spoke under this many seconds (a split fragment) or their voice is at least this similar. A speaker with real speech time is never folded just for sounding alike |
| `INDICTRANS_REPO` | `ai4bharat/indictrans2-indic-en-dist-200M` | Tamil/Indic to English translator. `ai4bharat/indictrans2-indic-en-1B` is the larger one (MIT, gated: accept its terms on Hugging Face with the token's account, otherwise HTTP 403). The 200M model uses about 0.4 GB of VRAM |
| `WHISPER_EN_MODEL` | `openai/whisper-large-v3` | model for turns judged English. `openai/whisper-medium` or `-small` use roughly 1.5 GB / 0.5 GB instead of about 3 GB, at some cost in accuracy (not measured on real audio) |
| `FFMPEG_PATH` | `ffmpeg` | full path to `ffmpeg.exe`. m4a and webm uploads (what browsers and phones record) are decoded with ffmpeg; WAV, FLAC, OGG and MP3 are not. A running service only sees the PATH it was started with, so after `winget install ffmpeg` restart the service, or set this to the full path |
| `EVICT_AFTER_USE` | none | comma list of models to drop from VRAM right after their stage (`diar,lid,indic,jivi,parrotlet,whisper_en,indictrans`). Frees VRAM between jobs and costs reload time on the next one. Measured (92 s mixed consultation, this process only): keep all loaded 15.7 s, 3.8 GB resident; `whisper_en,indic` 24.7 s, 0.9 GB resident; all 36 s, 0 GB resident. Peak during a job barely changes (5.3 to 4.1-5.0 GB) |
| `OLLAMA_KEEP_ALIVE` | `30m` | how long Ollama keeps the note model in VRAM after a note (about 5.6 GB for Qwen2.5-7B); shorter frees memory sooner but makes the next note slower |
| `VAD_TRIM` | `true` | Silero VAD trims each segment to its speech and skips segments with none (a warning says how many). Needs `silero-vad`; skipped if it is not installed |
| `FORMULARY_PATH` | `formulary/clinic_drugs.json` | clinic drug list for the drug check (see "Drug check"). Missing file = check off |
| `VOICE_DIR` | `voice_data` | where doctor voice prints are stored (outside `DATA_DIR`; never purged by retention) |
| `VOICE_LONE_THRESHOLD` | `0.30` | bar used instead when only one voice was found in the recording (nobody to confuse it with). Real conversations score the doctor 0.4–0.55 against a read-aloud enrolment |
| `VOICE_SAME_MARGIN` | `0.08` | other speakers scoring within this of the best match (and above the bar) are treated as the doctor's own voice split in two, not as a patient |
| `VOICE_CLUSTER_SAME_SIM` | `0.60` | speakers this similar to the doctor's speaker are merged into it |
| `VOICE_MATCH_THRESHOLD` | `0.45` | cosine similarity needed to call a speaker the enrolled doctor. Same person scored about 0.95 and a different person about 0.1 in synthetic tests; check the scores in `audit.jsonl` on real clinic audio and adjust |
| `VOICE_MIN_SPEECH_S`, `VOICE_MIN_SNR_DB`, `VOICE_MAX_CLIP_FRAC` | 20, 15, 0.002 | enrolment checks: speech seconds, speech-to-background ratio (dB), share of clipped samples |
| `VOICE_SAME_SIM`, `VOICE_SECOND_FRAC` | 0.45, 0.15 | enrolment: windows at least this similar are one voice; a second voice with at least this share of the speech rejects the take |
| `NOTE_NUM_CTX` | `8192` | Ollama context window for the note (too small silently cuts the transcript) |

These can also go in a `.env` file in `scribe/` (`KEY=value` lines); real environment variables win.

## Privacy and audit
- `api_data/audit.jsonl` records who/what/when (created, started, finished, read, approved, deleted, purged). It never contains transcript or note text.
- Transcripts and notes are stored in `DATA_DIR` while they exist. **Encrypt that disk** (for example BitLocker) and restrict access.
- `DELETE` removes everything for one consultation. Retention deletes the rest automatically.
- **Voice prints are biometric data.** Only the embedding (a vector of numbers, 192 for the default ECAPA model) and `enrolled_at` are stored, one file per `doctor_ref` in `VOICE_DIR`, which must be outside `DATA_DIR`. The enrolment audio is analysed in memory and never written to disk. Prints are exempt from `RETENTION_HOURS` and last until `DELETE /v1/doctors/{ref}/voice`. They are never logged (the audit log records only that a print was enrolled, rejected or deleted, and the match score for each consultation). Encrypt the disk that holds `VOICE_DIR` and keep that folder out of any backup that is not encrypted.

## Before real patients (this is a prototype service)
- Serve it only on a private network, behind HTTPS (a reverse proxy such as Caddy or nginx). Do not expose port 4011 to the internet.
- A single shared API key is the minimum. Replace it with DoctoHeal's real authentication, per-user access control and rate limits.
- Obtain and store patient consent in your app; the `consent` field only records that you did.
- Decision support (`assist`) may count as regulated medical-device software; get regulatory advice first, show it to doctors only, and never to patients.
- Throughput: each job loads the models again (about a minute or more of overhead), and only one job runs at a time. For many clinics you would keep the models loaded between jobs and add GPUs. This is the main engineering step after the prototype.
- Without voice enrolment the doctor is identified as "first speaker" (or the `doctor` order you pass). Enrol each doctor's voice and send `doctor_ref` (see below) to get it right when the patient speaks first.
- Tested here only with stand-ins for the AI models (auth, validation, queue, failure handling, approval, deletion, audit). The full pipeline through the API has not been run on your machine yet.

## Behaviour notes (after the fixes of 15 Oct)
- Deleting a consultation that is still processing removes its folder when the worker finishes; nothing is written back. A kept test copy can be withdrawn later with `DELETE /v1/consultations/{id}?erase_test_recording=true` even after the consultation itself is gone (ids must be 32 hex characters).
- A damaged `job.json` is renamed `job.json.corrupt` at start-up instead of stopping the service; a queued job whose audio is missing is marked failed.
- Each segment has `english_text` (exactly what the note was written from, including an accepted post-edit), `english_translation` (the translator's own output), `translation_failed` and `negation_review` (the original has a negation the English may have lost; checked on every job, not only with post_edit).
- The note is withheld for an invented dose or speaker; numbers that appear only in speaker timestamps, clock times or amounts of money no longer count as 'said'. A transcript over 24,000 characters adds a warning and a line at the top of the note.
