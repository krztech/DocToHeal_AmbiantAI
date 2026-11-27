# DoctoHeal consultation scribe: local setup

Pipeline: diarization (pyannote) -> who is in the room -> language routing -> medical ASR ->
code-mix recovery -> verified English -> labelled transcript -> DRAFT SOAP note.
The doctor must review every note. Do not use real patient audio until consent, security and legal steps are done.

## Models and licences (check each page before commercial use)
| Role | Model | Notes |
|---|---|---|
| Medical ASR: English, Hindi, Marathi, Kannada, Telugu | `ekacare/parrotlet-a-2.5-pro` | Health AI Developer Foundations terms (use restrictions). Max 30 s per clip. |
| ASR for the other Indian languages (Tamil, Malayalam, Bengali, Gujarati, Punjabi, Odia, Urdu...) | `ai4bharat/indic-conformer-600m-multilingual` | MIT, gated (accept conditions) |
| Language ID only | Whisper `medium` (transformers) | Whisper is NOT used to transcribe Indic speech |
| Diarization | `pyannote/speaker-diarization-3.1` | gated (accept terms) |
| Indian language to English translation | `ai4bharat/indictrans2-indic-en-dist-200M` | MIT, gated (accept conditions) |
| Draft note (written from the English version) | Ollama `qwen2.5:7b` | Apache 2.0 |

## One-time setup
1. Install Python 3.10+, ffmpeg and (for GPU) the NVIDIA driver. Create a virtualenv.
2. **NVIDIA GPU on Windows/Linux:** first install a CUDA build of PyTorch from pytorch.org (for example `pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128`). The default Windows `pip install torch` is CPU-only. Check with `python -c "import torch; print(torch.cuda.is_available())"` (should print True).
   Then: `pip install -r requirements.txt`
   Windows tip: install ffmpeg with `winget install ffmpeg` and reopen the terminal.
3. On Hugging Face, log in and accept the terms for: `pyannote/speaker-diarization-3.1`, `pyannote/segmentation-3.0`, `ai4bharat/indic-conformer-600m-multilingual`, `ai4bharat/indictrans2-indic-en-dist-200M`, and the Parrotlet / MedGemma terms.
4. Create a read token and set it: `export HF_TOKEN=hf_xxx`  (Windows: `setx HF_TOKEN hf_xxx`)
5. For notes: install Ollama, then `ollama pull qwen2.5:7b`.
Models download once, then everything runs offline.

## Run (live recording, with English shown)
```
python run_local.py --list-mics                                         # find your microphone number
python run_local.py --record 0 --languages en,ta                        # speak, press Enter to stop
python run_local.py --record 0 --languages en,hi,ta --notes ollama      # also draft the note
python run_local.py --audio consult.wav --languages en,hi,te --notes ollama
python run_local.py --audio consult.wav --languages en,hi --compare     # side-by-side Parrotlet vs IndicConformer
```
`--languages` = the languages you expect (Whisper codes: en hi mr kn te ta ml bn gu pa ...). If all are in {en, hi, mr, kn, te}, language ID is skipped and Parrotlet handles everything, code-mixed speech included.
Each non-English line is followed by an `EN:` line with the English translation. Use `--no-translate` to skip it.
Outputs go to `output/`: `recording.wav`, `transcript.txt` (original + English), `transcript_english.txt`, `segments.json`, `draft_note.md`, and `interruptions.md` when someone other than the patient spoke.

The recording is processed after you stop (not word-by-word while you speak). Typical wait: seconds to a minute or two, depending on your GPU.

## Why the English used to disagree with the audio (`code_mix.py`)
Indic ASR writes **every** word in the target script, including the English the doctor actually said.
"Metformin" came back as `மெட் ஃபார்மின்`, "dizziness" as `டிசினிஸ்`, "130 by 80" as
`ஒன் ஹண்ட்ரட் அண்ட் தேர்ட்டி பை எயிட்டி`. IndicTrans2 then translated those as if they were Tamil words, so the
note said **"Met Farm", "Disney's" and "One Hundred and Seventy-Eight"** - all real lines from an earlier
`eval_output/eval_report.md`. Three steps now sit between ASR and the note:

1. **Code-mix recovery.** Each Indic token is romanized and reduced to a consonant skeleton (Tamil script
   cannot distinguish k/g, t/d, p/b, s/z, so the skeleton collapses them), then matched against a **closed**
   clinical lexicon - drug names, units, acronyms, number words, symptoms. Nothing outside that lexicon can
   be produced, so the step cannot invent a drug name. A word is only touched if it breaks native Tamil
   phonotactics (so `வாந்தி`, real Tamil for "vomit", is left for the translator) and a near match with two
   equally close candidates is refused rather than guessed, because "after food" and "before food" are one
   edit apart. Number words become digits: `130 by 80`, `102`, `650 mg`.
   The original ASR text is **never overwritten** - the recovered version is a separate field, and the
   transcript lists every substitution on a `FIXED:` line, with `?` on the less certain ones.
2. **Clause-wise translation.** Indic ASR emits no punctuation, so a turn arrives as one long run of words
   and IndicTrans2 - a sentence model - silently dropped the second half ("இருமல் இருக்கா? Any vomiting?" came
   back as just "Do you have a cough?"). Turns are now split at Tamil clause endings, each clause is
   translated separately, and a clause that is already English is passed through untouched.
   Forms of address are removed first, so `வேர்வை இல்ல டாக்டர்` no longer becomes "It's not a doctor".
3. **Content verification.** Every number and English word in the source must appear in the translation.
   If any is missing, the clause is retranslated in hybrid mode - only the Tamil runs go through the model
   and the English stays exactly where it is. That reads more choppily but cannot lose a dose. Anything
   still missing is printed on the `EN:` line as `[missing from the English: ...]`.
   English-shaped words no lexicon entry explains (the recogniser heard "Amlodipine 5 mg" as
   `ஐம் நாட் எ பாயிண்ட் ஃபைவ்`, "I'm not a point five") are flagged `UNCLEAR:` - unrecoverable, so check the audio.

Turn it off with `--no-code-mix`. Extend the lexicon by editing `ALIASES` / `TERMS` in `code_mix.py`;
the aliases are the auditable part and are where high-value words belong.

## Who is in the room, and interruptions (`speakers.py`)
A consultation is not always two people, and the three cases are documented differently:

| Role | Who | In the note? |
|---|---|---|
| `Doctor` | the clinician | yes |
| `Patient` | the person being seen (whoever does the most non-doctor talking) | yes |
| `Companion` | a parent, spouse or attendant there throughout, answering for the patient | **yes** - they are talking about the patient |
| `Third party` | someone who walks in mid-consultation about their own treatment | **no** - reported separately |

The third case is the dangerous one. A previous patient who leans in to ask "doctor, the Metformin you
gave - before or after food?" gets an answer, and left unlabelled that answer lands in **this** patient's
prescription. A third party is identified from timings: the consultation was already under way when they
first spoke (the patient had taken two turns, or 15 s had passed), they take only a small share of the
speech or only a few seconds of it, and their turns sit in one window after which the consultation resumes.
The doctor's replies inside that window - everything up to 20 s after the walk-in's last word with no word
from the patient in between - are marked as part of the aside too.

Their turns are **excluded from the note and the decision support**, marked inline in the transcript
(`>>> INTERRUPTION 1 begins`), and written in full to `output/interruptions.md`.

**This was impossible before**: `--speakers` defaulted to `2`, which forced pyannote to exactly two
clusters, so a third voice was always merged into the doctor or the patient. The default is now `0` =
find 2 to 5 speakers. Pin `--speakers 2` only if you are certain nobody else will speak.

**Known failure mode:** a companion who says one short thing late in the consultation looks exactly like a
walk-in in the timings, and content is not a reliable way to tell them apart. That is why an aside is
reported and never deleted - read `interruptions.md` and move anything misplaced back. Tune the thresholds
in `speakers.DEFAULTS`, or disable the split with `--no-interruptions`.

## Hardware
- Recommended: NVIDIA GPU with 16 GB VRAM. Stages run one at a time and free memory between steps.
- 8-12 GB GPU: try `--engine indic` (IndicConformer + Whisper for English); expect lower medical accuracy.
- CPU only: works for testing but is slow; Parrotlet (about 5B parameters) is impractical on CPU for live use.

## Known limits
- The "first speaker is the doctor" rule is a placeholder. In production, use the logged-in doctor's session or an enrolled voice sample.
- Segments are capped at 25 s; a cut can land mid-word.
- Overlapping speech and 1-2 second replies are the weakest spots. Always keep the review screen.
- Role and interruption detection uses timings only, not voice identity. See the failure mode above.
- Code-mix recovery cannot repair a word the recogniser genuinely lost; it flags the turn instead.

## English translation: two options
1. **Best quality (IndicTrans2):** `pip install IndicTransToolkit`. On Windows this compiles C++ code, so first install the build tools:
   `winget install Microsoft.VisualStudio.2022.BuildTools --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"`
   (several GB; reopen the terminal afterwards). If pip still fails, try `pip install git+https://github.com/VarunGumma/IndicTransToolkit.git`.
2. **No compiler needed (fallback):** install Ollama and run `ollama pull qwen2.5:7b`. If IndicTransToolkit is missing, the script translates with this model and marks the lines "(LLM translation, verify)". Lower quality, especially for Tamil.
To skip translation entirely, add `--no-translate`.

## Guideline-based suggestions for the doctor (ICMR) - optional `--assist`
Adds a separate file, `clinical_suggestions.md`: conditions to consider, red flags, investigations and treatment options **taken from ICMR Standard Treatment Workflows**, each with a citation and the source excerpt. It is for the doctor only, kept apart from the SOAP note, and never saved automatically.

1. Download the ICMR STW PDFs (free) from https://www.icmr.gov.in/downloadable-books (Volumes 1 to 3) and https://stw.icmr.org.in/stws (individual workflows; newer volumes may exist). Put them in `knowledge/icmr/`.
2. Install extras: `pip install pypdf sentence-transformers`
3. Build the index once: `python build_index.py --pdfs knowledge/icmr --out knowledge/index`
   If it warns that many pages have no text, the PDFs are images and need OCR first (for example `ocrmypdf`).
4. Run with Ollama running: `python run_local.py --record 0 --languages en,ta --assist --doctor 1`

Before using this with real patients: (a) check ICMR's terms for reusing its content in a commercial product, (b) get regulatory advice, because software that suggests diagnoses or treatment may be regulated as a medical device in India, (c) have doctors evaluate the suggestions for wrong or unsafe output. Doses are copied by the model from the excerpt and can still be misquoted; always check the excerpt shown below each answer.

`--doctor N` tells the script which speaker is the doctor, as the 0-based order in which speakers first talk (`--doctor 1` = the second person to speak). The default "first speaker is the doctor" is only a placeholder.

## Tamil symptom glossary (flags, never edits)
`glossary/tamil_symptoms.csv` lists common symptoms with Tamil spoken/written forms. When a Tamil segment contains one, the transcript shows a `TERMS:` line, for example `headache (near-miss, verify: 'தலா வலி' ~ 'தலை வலி')`, and the English text passed to the note and suggestion steps carries a marker such as `[glossary: headache?]`. **The transcript itself is never changed.** Matching is deliberately strict: single words need an exact match (Tamil suffixes allowed); near-misses only apply to two-word forms like "தலை வலி" where one word is one character off. It will miss some errors (for example it does not flag "கால் அழிக்குது" for "கால் வலிக்குது"); that is intended, because loose matching produced false alarms.

**Where the data comes from (be clear about this in any review):**
- English terms and the medicines for them: ICMR Standard Treatment Workflows. Run `python link_glossary.py` after building the ICMR index to list the ICMR pages for each symptom (`glossary/icmr_links.csv`). With `--assist`, the suggestions file also lists the ICMR excerpts retrieved for every flagged symptom, with page numbers (retrieval only, no AI rewording).
- Tamil forms: ICMR is English-only, so these were **drafted by an AI assistant** and are marked `status=draft`. Before clinical use, a Tamil-speaking clinician should review every row, correct the colloquial forms, add missing ones, and set `status=reviewed` and the `reviewer` column. Reported output labels entries `[draft glossary]` until then.
- To extend the list, add rows in the same format. Good additional sources for Tamil terms: clinician review of real (consented) consultation transcripts, and published Tamil medical terminology lists. Check licences before copying any list.

## Test-set evaluation (`eval_dialogues.py`)
Runs the scripted Tamil / English / mixed dialogues (T1 pure Tamil, T2 pure English, T3 light mix, T4 heavy mix, T5 a consultation with a walk-in) through the pipeline and scores them.
1. Save your dialogue script as `test_dialogues.py` in this folder (the script only needs the `DIALOGUES` block and its helper functions; the runner supplies `Counter` and `MAX_DIALOGUES`).
2. `pip install edge-tts jiwer` (speech is generated with Edge TTS, so you need internet).
3. Quick check: `python eval_dialogues.py --max 3`
   Full run with note checks (Ollama running, `qwen2.5:7b` pulled): `python eval_dialogues.py --notes ollama`
   True language given to the pipeline, to separate ASR from language detection: `--lid oracle`
4. Read `eval_output/eval_report.md` (summary table, per-dialogue results, weakest turns) and `eval_report.json` (every turn).

What it measures: WER/CER (T1, T2 only; mixed-script turns cannot be scored fairly with WER), whether drugs, doses and numbers survive at **three** points - raw ASR, after code-mix recovery, and after translation, so you can see which stage loses a term - how close the English is in meaning to the reference (embedding similarity; below 0.70 is a review flag, not a proven error), and your SOAP checks (`must`, `must_not` hallucination traps) on both the pipeline transcript and a perfect oracle transcript. If the oracle note passes and the pipeline note fails, the problem is ASR or translation; if both fail, the note writer is the problem.

It also scores `speakers.py` on the true turn timings: how many roles are right, how many of a walk-in's turns were correctly kept out of the record, and - the error that matters - how many of the patient's own turns were wrongly excluded as a walk-in. T5's `must_not` list contains the walk-in's drug (`metformin`, `500`), so a leak into the patient's note fails the dialogue.

Limits: synthetic clean speech, the voice changes inside mixed turns, ASR roles come from the script (voice-based diarization is not tested - only the role/aside logic, from timings), and Edge TTS voices are not real patients. Use it as a regression test, then validate on real consented recordings.

## API for other apps (`api.py`)
Run the pipeline as a service so another app can call it: upload audio, poll for the result, save the doctor-approved note, delete on consent withdrawal.
`pip install -r requirements-api.txt`, set `SCRIBE_API_KEY` and `HF_TOKEN`, then `uvicorn api:app --host 127.0.0.1 --port 4011`. Full guide, endpoints and examples: **API.md**. Example client: `client_example.py`.
