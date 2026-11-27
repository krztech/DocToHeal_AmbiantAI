# Target values v1: set against published competitor results (23 Oct 2026)

Supersedes `TARGETS_DRAFT.md`. Each target has three levels:
- **Ship**: roughly the level of the mid-field of published systems. The product must not go to real use below this.
- **Competitive**: matches the leading published systems.
- **Stretch**: matches the best published result found.
Status: **Sourced** = the competitor number is read from the cited paper; **Derived** = computed from sourced numbers by a stated rule; **Proposed** = no published value, our decision.
A target only counts when it is measured with the protocol written beside it. Several published numbers use human-reviewed ground truth that we do not have yet (section 5).

## 1. Speech to text (Tamil conversation): the biggest gap
Competitor data: Voice of India benchmark (arXiv 2604.19151): unscripted long-form telephone conversations, Tamil 53.4 h, 14 systems, scored with OIWER over human-reviewed lattices. It is general conversation, not clinical.

| System (Tamil OIWER %) | Score | | System | Score |
|---|---|---|---|---|
| Sarvam Audio | **14.2** | | ElevenLabs Scribe v2 | 20.4 |
| Saarika 2.5 | 14.9 | | Microsoft STT | 28.0 |
| Gemini 3 Pro | 15.7 | | OmniASR LLM 7B / 1B | 43.1 / 49.0 |
| Amazon Transcribe | 19.3 | | GPT-4o Mini / GPT-4o Transcribe | 51.9 / 64.2 |
| Gemini 3 Flash | 19.9 | | AssemblyAI Universal | 57.4 |
| **IndicConformer (open source, our Tamil engine)** | **19.9** | | Deepgram Nova 3 | 67.8 |

| Metric | Ship | Competitive | Stretch | Status and rule |
|---|---|---|---|---|
| OIWER | <= 20 | <= 16 | <= 14.2 | Sourced. Ship = IndicConformer and the mid-field (19.3 to 20.4); competitive = Gemini 3 Pro (15.7); stretch = Sarvam Audio. |
| WER | <= 26 | <= 22 | <= 20 | Derived: OIWER target + about 6 points, the average gap reported by the OIWER paper (arXiv 2603.00941). |
| CER | <= 15 | <= 13 | <= 12 | Derived: DISPLACE-M's CER/WER ratio is 0.58 to 0.59 (10.59/18.15, 15.03/25.56, 11.40/19.01; arXiv 2603.02813), applied to the WER targets. Hindi ratio, unverified for Tamil. |
| Drug / dose / number / negation errors | 0 uncorrected critical errors in the final note; every uncertain item flagged | | | Proposed. WER hides these errors (MedWER, arXiv 2609.05728); our own tests show they are the main risk. |
Fine-tuning precedent for reaching these: on Hindi medical conversations the DISPLACE-M organizers' fine-tuned IndicConformer baseline went from WER 25.56% to 19.01% (arXiv 2603.02813); DASHA (arXiv 2603.06373) fine-tuned Qwen3-ASR-1.7B on about 21 h in-domain data and went from tcpWER 27.66% to 19.61%. 
So the plan needs roughly **25 h of hand-transcribed Tamil consultations** to reach the competitive band; I found no precedent that does it with less.

## 2. Diarization
Competitor data: DASHA (arXiv 2603.06373), Hinglish doctor-patient conversations, one distant microphone, DER with overlap and no collar: generic model 9.31% (eval) and 12.21% (dev); with in-domain fine-tuning 7.76% and 8.47%. Nemotron 3 model card: 6.4 to 14.5% on English meeting/call sets.
| Metric | Ship | Competitive | Stretch | Status and rule |
|---|---|---|---|---|
| DER, no collar, overlap scored | <= 12 | <= 10 | <= 8 | Sourced (DASHA: 12.21 generic dev, 9.31 generic eval, 7.76 fine-tuned eval). |
| DER, 250 ms collar | calibrate | | | Proposed: no clinical competitor figure exists. Measure it on our gold set in the same run; expect it to be below the no-collar figure. |
| JER (DIHARD III definition) | calibrate | | | Proposed: no clinical competitor figure. |
| BER | undefined | | | The metric was not found in the literature; its definition is needed before a target. |
| Speaker-count accuracy (share of files with the exact count) | >= 95% | >= 97% | >= 99% | Proposed: vendor-reported examples only (97.1%, AssemblyAI blog); counts a walk-in as a speaker. |
In-domain fine-tuning gave only 0.8 to 1.1 DER points in DASHA, so diarization should reach the competitive band with a generic model plus tuning of thresholds.

## 3. Note generation
Competitor data (English, doctor-patient visits): ACI-Bench (Scientific Data 2023, PMC10482860), test set 1, whole note:
| System | ROUGE-1 | ROUGE-2 | ROUGE-L | MEDCON |
|---|---|---|---|---|
| GPT-4 | 51.76 | 22.58 | 45.97 | 57.78 |
| Best fine-tuned BART (SAMSum, division-wise) | 53.46 | 25.08 | 48.62 | 48.23 |
| ChatGPT | 47.44 | 19.01 | 42.47 | 55.84 |
| Text-Davinci-003 | 47.07 | 22.08 | 43.11 | 57.16 |
MEDIQA-Chat 2023 (validation, subtask B, WangLab, arXiv 2305.02220): fine-tuned LED ROUGE-1 F1 61.7, BERTScore F1 70.7, BLEURT 41.5, average 57.9; GPT-4 few-shot average 60.8 and ranked first, over 9 points above the runner-up. Three physicians compared notes: ground-truth 48%, GPT-4 few-shot 50%, fine-tuned 2% wins (low agreement).

| Metric | Ship | Competitive | Stretch | Status and rule |
|---|---|---|---|---|
| ROUGE-1 / ROUGE-2 / ROUGE-L | >= 47 / 19 / 42 | >= 50 / 22 / 45 | >= 53 / 25 / 48 | Sourced (ChatGPT, GPT-4, best BART above). Valid only against OUR reference notes in the same template. |
| BERTScore F1 | >= 70 | >= 71 | >= 72 | Provisional: from the one MEDIQA-Chat figure (70.7); the implementation and baseline rescaling differ between papers (another paper reports 0.853), so the implementation must be fixed first. |
| chrF | track only | | | No clinical competitor figure. |
| Faithfulness (claims supported by the transcript) | >= 95% | >= 98% | >= 99% | Proposed. Judge: claim-level LLM check (arXiv 2604.06138 style) plus clinician spot check. No published pass level. |
| Coverage (transcript facts present in the note) | >= 85% | >= 90% | >= 95% | Proposed, same method. |
| Focus | undefined | | | Not found as a named metric; definition needed (irrelevant-content share?). |
| Clinician preference vs a human-written note | >= 40% win | >= 48% | >= 50% | Sourced anchor: MEDIQA-Chat physicians gave GPT-4 few-shot 50% against 48% for ground truth. |
Metric choice: the 21-metric study (arXiv 2305.17364) found ROUGE-1 recall and BERTScore recall tracked human-judged factuality best (aggregate 0.48 and 0.49); BLEURT 0.45; chrF not reported. Report the recall variants as primary.
Notes do not need fine-tuning to start: GPT-4 few-shot beat a fine-tuned model on MEDIQA-Chat, so retrieval of similar example notes plus the strict prompt is the first lever.

## 4. Where we are today (not comparable until section 5 is done)
- Speech: old flow 47 to 57% and hybrid design 44.3% OIWER on scripted reads with our own rule-based lattice; CER 29 to 31%. The gap to 20% is partly a measurement gap (script deviations, cautious lattice), partly real.
- Diarization: purity 96 to 97%; speaker count correct in 11 of 11 (old) and 10 of 11 (new); no DER yet.
- Notes: no reference notes, so no ROUGE or BERTScore yet; the read-through found invented and copied ASR errors.

## 5. What must exist before any target can be judged (the evaluation protocol)
1. **Gold set**: 5 to 10 real or realistic Tamil consultations, transcribed by hand by a Tamil reader, speaker turns marked with times (for DER, JER, speaker count), plus 1 reference note each written in our template by a clinician.
2. **OIWER lattices reviewed by a Tamil reader** (the benchmark's lattices were human-reviewed); our rule-based lattice is only a stand-in.
3. **Fixed scoring settings**: DER without collar and with 0.25 s collar, overlap scored (DIHARD III convention); BERTScore model and rescaling written down.
4. **Training data**: about 25 h of hand-transcribed Tamil consultations for ASR fine-tuning (precedent above).
5. **Definitions** for BER and focus.

## Sources
- Voice of India benchmark: https://arxiv.org/html/2604.19151v2
- OIWER: https://arxiv.org/abs/2603.00941
- DASHA: https://arxiv.org/html/2603.06373
- DISPLACE-M: https://arxiv.org/html/2603.02813v2
- DIHARD III plan: https://arxiv.org/pdf/2006.05815
- Nemotron 3 Diarization card: https://huggingface.co/nvidia/Nemotron-3-Diarization
- ACI-Bench: https://pmc.ncbi.nlm.nih.gov/articles/PMC10482860/
- WangLab at MEDIQA-Chat 2023: https://arxiv.org/abs/2305.02220
- Metrics for medical note generation: https://arxiv.org/abs/2305.17364
- MedWER: https://arxiv.org/pdf/2609.05728
- LLM-judge note rubric: https://arxiv.org/html/2604.06138v1
