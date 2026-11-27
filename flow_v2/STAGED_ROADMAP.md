# Staged roadmap to beat competitors (23 Oct 2026)

Built on `TARGETS_v1.md` (competitor numbers) and `TARGETS_ACHIEVABLE.md` (what fine-tuning delivers). A stage is passed only when every row of its gate is met on the gold set (stage 0). The published competitor figures come from other benchmarks (general Tamil phone conversation, English visit notes), so "match" and "beat" are only claims once the same systems are scored on OUR gold set with the same scorer (stage 3).

## Stage 0: measurement (weeks 1 to 2). No competitor claim yet.
Deliver: 8 to 10 consultations with hand transcripts, timed speaker turns, clinician reference notes, and a Tamil reader's review of the OIWER lattices; pinned scorer settings (DER with and without 0.25 s collar, BERTScore model and rescaling); definitions of BER and Focus.
Gate: a true baseline for every metric below.

## Stage 1: match the open-source baseline (weeks 2 to 5, no training)
| Component | What we do | Gate (Commit) | Published position |
|---|---|---|---|
| Diarization | pick pyannote or Nemotron by DER on the gold set; tune threshold; doctor voiceprint for roles | DER <= 12%, JER <= 20%, speaker count >= 95%, Doctor/Patient label >= 90% | generic DER 9.3 to 12.2 (DASHA): inside the published generic range |
| Speech to text | hybrid routing (Flex on English-looking turns), drug and number guard, glossary post-correction | no regression against baseline B; critical-item accuracy >= 95% correct or flagged | equals IndicConformer (19.9 OIWER on general Tamil), which is already in the mid-field |
| Notes | strict prompt, 2 to 3 retrieved example notes as few-shot, "(verify)" rule in code | ROUGE-1/2/L >= 0.42/0.18/0.38, faithfulness >= 95% with zero uncorrected critical errors, coverage >= 85% | BART-level (0.418/0.192/0.347 on ACI-Bench) |
Claim allowed: we have an open-source, on-site system comparable to open-source baselines. No claim against commercial systems.

## Stage 2: fine-tuned, mid-field of commercial systems (weeks 5 to 14)
| Component | What we do | Gate | Published position |
|---|---|---|---|
| Speech to text | fine-tune IndicConformer on about 25 h of consented Tamil consultations (reader-corrected ASR output); held-out gold set | OIWER <= 0.74 x B and not above 33 (WER <= 39, CER <= 23); critical items >= 98% | OIWER 33 sits between Microsoft (28.0) and OmniASR (43.1): better than 6 of the 14 benchmark systems, worse than 8 |
| Diarization | none unless DER > 10% | DER <= 10%, speaker count >= 97% | equals generic published level |
| Notes | none beyond few-shot tuning | ROUGE-1/2/L >= 0.47/0.20/0.42, BERTScore >= 0.70, faithfulness >= 98%, coverage >= 90% | ChatGPT-level (0.474/0.190/0.425) |
Claim allowed: better than OmniASR, GPT-4o Transcribe, AssemblyAI and Deepgram on Tamil (published figures); behind Amazon, Google, ElevenLabs, Sarvam.

## Stage 3: head-to-head on our own data (weeks 14 to 18)
Run at least two competitors (for example Gemini and one Indian vendor API, and IndicConformer without our fine-tune) on the same gold set, with the same scorer and lattices. Needs a decision on sending consented test audio to an external service.
Gate: our OIWER <= 25 and within 5 points of the best competitor on the gold set, with critical-item accuracy >= 98%.
Claim allowed: a measured ranking on clinical Tamil. This is the only stage where "close to competitors" is a measured statement.

## Stage 4: beat them where it counts (after week 18; needs more data)
Generic Tamil OIWER below 14 (Sarvam Audio's 14.2) is not a realistic goal on our data: no precedent found, and it would likely need several times the 25 h (Estimate). The credible ways to beat competitors:
| Where we can win | Target | Why it is believable |
|---|---|---|
| Medical-term accuracy (drugs, doses, numbers, negations) | >= 99% correct or flagged, measured head-to-head | general-purpose systems are not tuned on clinical terms; our guard and glossary are |
| Clinical-domain OIWER | <= 20 (the open-source general-speech level, 19.9) | fine-tuned on this domain; measure on the gold set |
| Doctor/Patient attribution | >= 98% | voiceprint, which the benchmark systems lack |
| Note quality | ROUGE-1/2/L >= 0.52/0.23/0.46 (GPT-4 level), clinician preference >= 48% against human-written notes | GPT-4 few-shot reached 50% in MEDIQA-Chat; ours must be shown on our template |
| Privacy and cost | runs on-site, no audio leaves the clinic | structural, not a score |
Claim allowed once measured: better than the compared systems on clinical Tamil terms, speaker roles and on-site privacy; at or near the leaders on general OIWER only if stage 3 shows it.

## Risks that can stop a stage
Tamil may gain less from fine-tuning than the Hindi precedent; real clinics are noisier than scripted reads; reader and clinician time for stage 0 and the 25 h is the critical path; competitor APIs may be barred for patient audio.
