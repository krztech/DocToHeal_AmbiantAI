# Fine-tuning plan (23 Oct 2026)

Goal: move the Commit targets in `targets.json` (speech first) with the least data and effort that evidence supports.
Labels: **Sourced** = from a paper or model card cited here; **Estimate** = my engineering default or planning figure, not reported by any paper. The two ASR fine-tuning papers do NOT report learning rate, batch size, epochs, GPU or augmentation, so the training recipe below is entirely an Estimate to be validated by the spike.

## 1. What to fine-tune, ranked by expected impact
| Rank | Component | Fine-tune? | Why |
|---|---|---|---|
| 1 | Tamil ASR (IndicConformer) | **Yes** | In-domain data gave almost all of the published gain: DASHA, tcpWER 27.66 to 26.02 after about 1,800 h public Hindi, then to 19.61 after about 21 h in-domain (arXiv 2603.06373); DISPLACE-M fine-tuned IndicConformer WER 25.56 to 19.01 (arXiv 2603.02813). |
| 2 | Clinical vocabulary (drugs, doses, numbers) | Post-correction, not training | glossary and number guard; DASHA's text normalisation added 0.34 and LLM correction 0.68 tcpWER points. |
| 3 | Speaker identification (ECAPA voiceprint) | **Tune thresholds only** | calibrate false-match and missed-doctor rates on the gold set; no training. |
| 4 | Diarization | Only if DER > 10% after tuning | DASHA's in-domain fine-tune gained only 0.8 to 1.1 DER points. |
| 5 | Language routing (70% Latin rule) | Tune the threshold on the gold set | cheap; no training. |
| 6 | Notes LLM (Qwen3:14b) | **Not first** | GPT-4 few-shot beat a fine-tuned model in MEDIQA-Chat (arXiv 2305.02220). Trigger for QLoRA: ROUGE below Commit after few-shot retrieval and the strict prompt. |
| - | Flex (English and mixed-script) | No | already strong on English (OIWER 16 against 29 on the three English recordings). |

## 2. Spike first (week 1 to 2): can we fine-tune what we run?
Facts found: the per-language AI4Bharat checkpoints (pattern `ai4bharat/indicconformer_stt_<lang>_hybrid_ctc_rnnt_large`, Tamil name not verified) are hybrid CTC-RNNT models with a Conformer-Large encoder of about 120M parameters; they need AI4Bharat's NeMo fork (branch `nemo-v2`) because stock NeMo cannot load them; the Hugging Face repos are gated. We currently run the 600M multilingual package, which may not be the fine-tunable one. Sourced: NVIDIA NeMo Curator docs and the model cards.
Spike tasks (about 2 days each, Estimate):
1. Obtain the Tamil checkpoint (accept the gate), install the fork in its own environment, transcribe the 11 scripted recordings, and compare with the 600M model on the same audio.
2. Run a 1-hour toy fine-tune on the 16 GB card to confirm memory, speed and that the loss falls.
3. Decide the base: **Option A** Tamil IndicConformer (small, same family as today, precedent exists); **Option B** Qwen3-ASR-1.7B as DASHA did (needs LoRA on 16 GB; a second stage on in-domain data; larger but heavier). Start with A; B is the challenger only if A misses its gate.
Gate: base chosen, one run completed end to end, baseline numbers on the gold set.

## 3. Data (the part that decides success)
**3.1 What we need (Estimate from the precedents):** about 20 to 25 h of consented Tamil consultation audio, transcribed, plus the 8 to 10 consultation gold set kept apart.
**3.2 Public data is only a guard, not the driver.** DASHA: 1,800 h public Hindi improved tcpWER by 1.64 points; the 21 h in-domain data by 6.12. Use public Tamil (for example IndicVoices, CC-BY-4.0, gated; Tamil hours unconfirmed) only as 20 to 30% of each training batch (Estimate) to prevent forgetting.
**3.3 Collecting:** record real consultations with the existing consent flow (`test_consent` is already in the API); keep them on the encrypted disk; remove patient names and phone numbers from transcripts.
**3.4 Annotation workflow (cheapest):**
1. Segment with the diarizer (segments of at most 30 s, as in DASHA, which also discards segments under 0.4 s when decoding).
2. Pre-fill each segment with the best current ASR text (the hybrid output).
3. A Tamil reader corrects it. Estimate: 2 to 4 reader-hours per audio hour when correcting, 6 to 10 typing from scratch, so about 50 to 100 reader-hours for 25 h.
4. Quality control: a second reader re-checks 10% of segments; track disagreement as CER between readers (aim under 5%, Estimate).
**3.5 Spelling policy (decide before the first label):** Tamil words in Tamil script; English medical terms in Latin letters; numbers as digits; no punctuation; one Unicode normalisation applied to labels and outputs (DASHA applied it to both and gained 0.34 points). Without one policy the model learns inconsistent targets and OIWER lattices cannot be written.
**3.6 Splits (no leakage):** split by consultation AND hold out whole doctors and patients: gold test set (never trained on, never tuned on), dev set 10% (early stopping), train the rest. Aim for at least 5 doctors and 20 patients in training (Estimate) so the model does not memorise a few voices.

## 4. Training recipe (Estimates to validate in the spike)
1. Start from the Tamil checkpoint; continue training with a low learning rate (try 1e-5 to 5e-5 for the encoder, 1e-4 for the decoder heads), AdamW, warm-up 5%, bf16 on the RTX 2000 Ada, gradient accumulation to an effective batch of about 32 min of audio.
2. Augment: SpecAugment, speed perturbation 0.9/1.0/1.1, noise and room-reverb mixing to imitate a clinic. Papers do not report augmentation, so this is our default.
3. Stage 1 (optional, short): public Tamil + 25% in-domain. Stage 2: in-domain with 25% public mixed in.
4. 10 to 20 epochs with early stopping on dev OIWER; average the last 5 checkpoints (DASHA: -0.29 points).
5. Keep the hybrid CTC and RNNT heads; evaluate both and keep the better on dev.
6. Guard against forgetting: score a held-out general Tamil test (public set) before and after; stop if general error rises by more than 10% relative.

## 5. The experiment ladder (report every rung, as DASHA did)
Zero-shot -> + public Tamil mix -> + in-domain -> + checkpoint averaging -> + normalisation -> + glossary and number post-correction -> + routing threshold tuning. Each rung is scored on the gold set with OIWER, WER, CER and the critical-item accuracy.
Also run a **data-size curve** (5 h, 10 h, 25 h of in-domain data): neither paper reports one, and it tells us whether more data is worth collecting.

## 6. Gates and decisions
| After | Pass | If not |
|---|---|---|
| Spike | base chosen, end-to-end run done | switch to Option B or reduce scope to post-correction only |
| 5 h of in-domain data | relative OIWER gain >= 8% | check label quality and spelling policy before collecting more |
| 25 h | relative gain >= 15% (target about 25%) and OIWER <= Commit | add data from the worst consultations; do not change the model first |
| Final | all Commit speech targets and critical-item accuracy >= 95% on the gold set and a second unseen set | stay at Stage 1 claims |

## 7. Timeline (Estimate)
| Weeks | Work |
|---|---|
| 1 to 2 | Stage 0 gold set; spike |
| 2 to 8 | collect and annotate; first 5 h at week 4 for an early check |
| 6 to 12 | training runs and the experiment ladder |
| 12 to 14 | final evaluation; decide Stage 2 claim; plan diarization or notes fine-tuning only if their triggers fired |

## 8. Resources
Compute: the local 16 GB GPU is expected to be enough for a 120M-encoder Conformer with small batches (Estimate; the spike confirms). People: one Tamil reader for annotation (about 50 to 100 hours) and one clinician for reference notes and spot checks.

## 9. Risks
Tamil may gain less than the Hindi precedents; gated models and dataset terms must be accepted and attributed (CC-BY-4.0); label noise from a single reader; too few distinct speakers; patient data handling; the 600M multilingual package may not be fine-tunable, in which case the per-language checkpoint may start from a different baseline than today's.
