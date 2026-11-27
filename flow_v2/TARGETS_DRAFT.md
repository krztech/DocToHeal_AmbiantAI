# Target values for the Tamil clinical scribe: DRAFT with provenance (23 Oct 2026)

**How to read this.** Published work gives *benchmark results*, almost never *pass/fail thresholds*. Each target below therefore carries a status:
- **Anchored**: the number is within or derived from published results on similar data (cited). The target itself is still a project decision.
- **Proposed**: no published threshold exists; the value is a proposal to be confirmed after we measure our own baseline.
- **Undefined / unread**: the metric is not defined in anything found, or the source could not be read yet (the research session hit its usage limit).
Nothing here is a published clinical-safety standard.

## 1. Diarization (2 speakers: doctor and patient)
Scoring convention that every cited paper uses or that the field standard defines: DER with overlap scored. DIHARD III uses **no collar**; the NIST convention for the optional collar is 0.25 s (DIHARD III plan, arXiv 2006.05815).

| Metric | Published reference values | Proposed target | Status |
|---|---|---|---|
| DER, no collar, overlap scored | DASHA, Hindi-English doctor-patient, one distant microphone: 9.31% generic model, **7.76%** best (eval); 12.21% to 8.47% on dev (arXiv 2603.06373). DISPLACE 2023 baselines on Indian multilingual conversation: 31 to 41% (arXiv 2303.00830). Nemotron 3 card: 6.4 to 14.5% on English/meeting sets. | max <= 12%, goal <= 8% | Anchored |
| DER with 250 ms collar | No clinical value found. The collar is defined by NIST; a collar can only lower DER. | set after our baseline; expect lower than the no-collar figure | Proposed |
| JER | Defined in DIHARD III (arXiv 2006.05815): per-speaker Jaccard error, averaged with equal weight per speaker. No clinical value found; DASHA does not report it. | set after our baseline | Proposed |
| BER | **No diarization metric called "BER" was found.** Please say what it stands for (boundary error rate? something else?). | undefined | Undefined |
| Speaker-count accuracy | Defined as the share of files where the predicted speaker count equals the reference (TagSpeech, arXiv 2601.06896). Vendor examples: 97.1% (AssemblyAI blog); pyannote reports about 70% on its internal hard benchmark (pyannote blog). | >= 95% of consultations (a 2-person visit, with walk-ins flagged) | Proposed (vendor anchors only) |
Caveats: our own hand-marked ground truth does not exist yet; all DER-type targets need a hand-labelled set of consultations before they can be checked.

## 2. Speech to text (Tamil with English and Hindi words)
| Metric | Published reference values | Proposed target | Status |
|---|---|---|---|
| WER | Hindi medical field audio (DISPLACE-M, arXiv 2603.02813): zero-shot IndicConformer 25.56%, fine-tuned 19.01%, best system **18.15%**, Gemini 2.5 Pro 19.60%. DASHA (arXiv 2603.06373): WER 25.52% to 19.10% after fine-tuning; code-switched WER 28.19% to 21.58%. English psychotherapy sessions with a commercial cloud ASR: 25% (Nature npj Digital Medicine, doi 10.1038/s41746-020-0285-8); the same paper cites 18 to 63% in earlier conversational-medical ASR. Systematic review of clinical documentation ASR: 7.4 to 38.7% (PMC7647182). | max <= 25% (zero-shot published level), goal <= 20% (fine-tuned published level) | Anchored (Hindi, not Tamil) |
| OIWER | Defined by Bhogale et al. (arXiv 2603.00941, ICASSP 2026): WER against a lattice of acceptable spellings; the abstract reports an average **6.3-point** reduction in "pessimistic" error rates. No threshold published. | about 6 points below the WER target: max <= 19%, goal <= 14% | Anchored (derived from that average gap) |
| CER | DISPLACE-M: zero-shot 15.03%, fine-tuned 11.40%, best 10.59%, Gemini 2.5 Pro 10.76% (Hindi). No Tamil CER found. | max <= 12%, goal <= 10% | Proposed (Hindi anchors, Tamil unverified) |
| Medical-entity accuracy (drugs, doses, numbers, negations) | Not on your list, but WER hides these errors: MedWER (arXiv 2609.05728) and the emergency-dialogue benchmark (PMC12628192) argue for term-level scores. Our own tests show the main risk is exactly this (e.g. "Dolo 651", "STO 298%"). | add as a target; value after baseline | Proposed |
Where we stand today (scripted reads, 11 recordings, not comparable with the above): old flow about 47 to 57% depending on view, hybrid design 44.3% OIWER.
Tamil-specific clinical WER: none found yet. "ASR Under the Stethoscope" (arXiv 2512.10967) covers Kannada, Hindi and English only.

## 3. Note generation
| Metric | Published reference values | Proposed target | Status |
|---|---|---|---|
| ROUGE-1 / ROUGE-2 / ROUGE-L | ACI-Bench (arXiv 2306.02022) defines the metric set; its baseline table was **not read** (usage limit). DISPLACE-M dialogue summarization: ROUGE-L baseline 0.18, best 0.20, Gemini 2.5 Pro 0.21; topic identification ROUGE-1 / ROUGE-L best 0.46 / 0.44 (arXiv 2603.02813). One 2025 setup reports ROUGE-L about 0.17 on ACI-Bench (arXiv 2502.06666). | not set | Unread |
| BERTScore F1 | One 2025 setup: about 0.853 on ACI-Bench (arXiv 2502.06666). | not set | Unread |
| chrF | No clinical-note source found. | not set | Undefined |
| Faithfulness, coverage | LLM-judge dimensions on 1 to 5 scales with claim-level support checks, used for SOAP notes from doctor-patient conversations (arXiv 2604.06138; TalTech system paper, arXiv 2607.17230). No pass level published. The 2026 scoping analysis warns judges can overestimate quality (arXiv 2605.25273). | not set | Anchored (definitions only) |
| Focus | **No source found using "focus" as a named metric.** Please say how it is defined (irrelevant content share? conciseness?). | undefined | Undefined |
Two cautions already visible: reference-overlap scores such as ROUGE and chrF compare against a reference note, and we have none for our recordings (only the read-aloud scripts); and for the one study that compares 21 metrics (arXiv 2305.17364) only a search snippet was read: ROUGE-1 recall tracked factual correctness better than most; its correlation numbers still need to be read.

## 4. Still to read, once the usage limit resets (about 7:30 pm IST)
1. ACI-Bench baseline tables (arXiv 2306.02022) and the MEDIQA-Chat 2023 overview, to set ROUGE and BERTScore targets from real clinical-note results.
2. arXiv 2305.17364 (metric correlations with human judgement).
3. Chiu et al., "Speech recognition for medical conversations" (arXiv 1711.07274; the PDF could not be parsed).
4. A Tamil clinical WER source (SamaVaani, Voice of India, arXiv 2604.19151).
5. A real definition of "BER" and "focus" from you.

## Sources
- DIHARD III evaluation plan: https://arxiv.org/pdf/2006.05815
- DASHA, code-switched Indic doctor-patient diarization and ASR: https://arxiv.org/html/2603.06373
- DISPLACE 2023 challenge: https://arxiv.org/pdf/2303.00830
- DISPLACE-M 2026: https://arxiv.org/html/2603.02813v2
- Nemotron 3 Diarization model card: https://huggingface.co/nvidia/Nemotron-3-Diarization
- TagSpeech (speaker-count accuracy definition): https://arxiv.org/pdf/2601.06896
- OIWER: https://arxiv.org/abs/2603.00941
- ASR accuracy for psychotherapy: https://www.nature.com/articles/s41746-020-0285-8
- Speech recognition for clinical documentation 1990 to 2018, systematic review: https://pmc.ncbi.nlm.nih.gov/articles/PMC7647182/
- MedWER: https://arxiv.org/pdf/2609.05728
- Emergency medical dialogue ASR benchmark: https://pmc.ncbi.nlm.nih.gov/articles/PMC12628192/
- ACI-Bench: https://arxiv.org/pdf/2306.02022
- Automatic evaluation of healthcare LLMs: https://arxiv.org/pdf/2502.06666
- Metrics for medical note generation: https://arxiv.org/pdf/2305.17364
- Synthetic doctor-patient conversations, LLM-judge rubric: https://arxiv.org/html/2604.06138v1
- TalTech Beyond Transcription Challenge: https://arxiv.org/pdf/2607.17230
- LLM-as-a-judge in healthcare: https://arxiv.org/pdf/2605.25273
