# Achievable targets and the method to reach them (23 Oct 2026)

Principle: a target is "achievable" only if a published result shows the same kind of work delivering that change, applied to a baseline we have measured with proper ground truth.
Two kinds of number: **Commit** (conservative, we should hit it) and **Plan** (expected if the baseline is as good as we hope). **Estimate** marks anything that is my planning estimate, not a published result.

## 1. Evidence for what fine-tuning delivers
| Precedent | Before | After | Relative change |
|---|---|---|---|
| IndicConformer fine-tuned on Hindi medical conversation (DISPLACE-M organizers' Baseline-2, arXiv 2603.02813; the dev set is about 25 h, the exact training hours are not stated) | WER 25.56 / CER 15.03 / tcpWER 26.78 | 19.01 / 11.40 / 20.23 | WER x0.74, CER x0.76, tcpWER x0.76 |
| DASHA (arXiv 2603.06373) fine-tuned a DIFFERENT model, Qwen3-ASR-1.7B (not IndicConformer): about 1,800 h public Hindi, then about 21 h in-domain | tcpWER 27.66 zero-shot | 26.02 after public Hindi (only -1.64); 19.61 after in-domain data (-6.12); 19.27 after normalisation; 18.59 after GPT-4.1 correction | x0.71 overall; in-domain data gave almost all of the gain |
| Diarization, in-domain fine-tune (DASHA) | DER 9.31 (eval) / 12.21 (dev) | 7.76 / 8.47 | 0.8 to 1.1 DER points |
| Notes: GPT-4 few-shot beat a fine-tuned model on MEDIQA-Chat (arXiv 2305.02220) | fine-tuned avg 57.9 | few-shot avg 60.8 | few-shot retrieval is the first lever, not fine-tuning |
So the planning rule for speech: **expected error after fine-tuning is about 0.71 to 0.76 x the error before it**, with roughly 20 to 25 hours of in-domain data; large public data alone gave little (DASHA: 1,800 h public Hindi cut tcpWER only 6%). The cited gains are on Hindi; Tamil is unverified.

## 2. Targets
### Speech to text (measured on the gold set with reviewed lattices, section 4)
| Metric | Baseline today | Commit | Plan | Stretch |
|---|---|---|---|---|
| OIWER | 44.3 on scripts with our cautious lattice (inflated; true baseline unknown) | <= 33 (= 0.74 x 44.3) | <= 25 | <= 20 (needs more than 25 h; unverified) |
| WER | 47 to 57 | <= 39 | <= 31 | <= 26 |
| CER | 29 to 31 | <= 23 | <= 18 | <= 15 |
| Drug, dose, number, negation items | wrong values seen in tests | >= 95% correct or flagged, 0 unflagged wrong doses | >= 98% | >= 99% |
Lock rule: after the gold-set baseline B is measured (and after the no-training fixes of phase 1), set Commit = 0.74 x B_phase1 (not below 20), Plan = 0.8 x Commit. If B turns out to be about 30, Commit becomes about 22.
Why the earlier 18/25/15 set is not the commit target: it would need the baseline to be about 24 before fine-tuning, which nothing we measured supports.

### Diarization
| Metric | Commit | Plan | Stretch | Basis |
|---|---|---|---|---|
| DER, no collar, overlap scored | <= 12 | <= 10 | <= 8 | DASHA generic 9.31 to 12.21; fine-tuned 7.76 to 8.47 |
| DER with 0.25 s collar | calibrate on gold set | | | no published clinical figure; do not fix 5% in advance |
| JER | <= 20 | <= 15 | <= 12 | Estimate (no clinical figure); JER runs above DER |
| Speaker-count accuracy | >= 95% | >= 97% | >= 99% | Estimate; vendor figures only |
| Doctor / Patient label correct (new) | >= 90% | >= 95% | >= 98% | Estimate; our tests showed swapped roles, a voiceprint fixes it |
| BER | undefined | | | needs a definition |

### Notes (against reference notes in our template, written from ASR text, not clean text)
| Metric | Commit | Plan | Basis |
|---|---|---|---|
| ROUGE-1 | >= 0.42 | >= 0.47 | ACI-Bench: BART 0.418, Davinci-002 0.411, ChatGPT 0.474, GPT-4 0.518 |
| ROUGE-2 | >= 0.18 | >= 0.20 | ACI-Bench: BART 0.192, ChatGPT 0.190, Davinci-003 0.221 (best 0.251) |
| ROUGE-L | >= 0.38 | >= 0.42 | ACI-Bench: BART 0.347, Davinci-002 0.375, ChatGPT 0.425, GPT-4 0.460 |
| BERTScore F1 | >= 0.68 | >= 0.70 | one published figure, 70.7 (MEDIQA-Chat); pin the implementation first |
| chrF | track only | | no clinical figure |
| Faithfulness | >= 95%, zero uncorrected critical errors | >= 98% | Estimate; safety-driven |
| Coverage | >= 85% | >= 90% | Estimate |
| Focus | undefined | | needs a definition |
| Clinician preference vs a human-written note | >= 40% | >= 48% | MEDIQA-Chat: ground truth 48%, GPT-4 few-shot 50% |
ROUGE on ASR-derived notes will be below the figures from clean transcripts; keep Commit lower than Plan for that reason. Primary metrics: ROUGE-1 and BERTScore recall variants, which correlated best with human factuality (arXiv 2305.17364).

## 3. Method (phases, effort, gates)
Effort figures are Estimates and depend on who does the transcription.

**Phase 0: measurement (weeks 1 to 2).** Gold set: 8 to 10 consultations (about 1.5 to 2 h of audio), each with (a) a hand transcript by a Tamil reader, (b) speaker turns with times, (c) a reference note by a clinician in our template, (d) a Tamil reader's review of the OIWER lattice. Pin the scoring: DER with and without the 0.25 s collar, BERTScore model and rescaling. Gate: baseline numbers for every metric; lock the Commit values with the rule above.

**Phase 1: fixes that need no training (weeks 2 to 5).**
1. Speech: hybrid routing (old flow plus Flex on English-looking turns, 70% Latin-word rule), Silero off, DeepFilterNet off, number and drug guard.
2. Diarization: run pyannote and Nemotron on the gold set and keep the better DER; tune the clustering threshold; add the doctor voiceprint for role labels.
3. Notes: strict prompt, retrieval of 2 to 3 similar reference notes as few-shot examples, a code rule that marks any dose, drug or number not found exactly in the transcript.
Gate: re-measure; expected gains are modest (the correction steps in DASHA added only about 5%).

**Phase 2: fine-tune the Tamil ASR (weeks 5 to 14).**
1. Data: about 25 h of Tamil consultations with consent. Fastest route: current ASR output corrected by a Tamil reader instead of typing from scratch. Estimate: 2 to 4 reader-hours per audio hour when correcting, 6 to 10 typing; so about 50 to 100 reader-hours for 25 h.
2. Fine-tune IndicConformer (NeMo; the DISPLACE-M systems did this) with a held-out 10% for validation and the gold set kept completely out of training. On the 16 GB card this should need small batches with gradient accumulation (Estimate; not tested).
3. Add the drug and symptom glossary as a post-correction step; evaluate on the gold set.
Gate: compare with the 0.74 rule. If the gain is under 15% relative, collect more data before touching the model again.

**Phase 3: diarization fine-tune only if needed (weeks 14 to 18).** Only if DER is above 10% after phase 1; precedent gives 0.8 to 1.1 points.

**Phase 4: release gate.** Every Commit target met on the gold set plus a second, unseen set of 5 consultations; a clinician reviews 20 notes for critical errors.

## 4. What I cannot promise
- The Tamil gain may differ from the Hindi precedent.
- Our scripted recordings are cleaner than real clinics; real audio may be worse.
- Plan targets depend on the baseline; the Commit rule adjusts them once it is measured.
- Nothing here has been validated by a Tamil reader yet.
