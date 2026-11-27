# OIWER report: old flow, new flow, new flow + DeepFilterNet

Date: 23 Oct 2026. Recordings: the nine in `records_3.zip` (`records3_test/data`) and the two sample recordings of 22 Oct (sample 1, sample 2).
Reference for every recording: the script the speakers were given to read (`original_audio_script.txt`, `tamil_script_sampleN.txt`), speaker labels removed.

## What OIWER is
Orthographically-Informed WER (AI4Bharat; Bhogale et al., ICASSP 2026, arXiv 2603.00941; used by Vimarsha and the Open ASR Leaderboard).
Ordinary WER compares against one fixed spelling per reference word. OIWER compares against a *lattice*: for each reference word, every
spelling that counts as correct. The score is `100 x (substitutions + deletions + insertions) / reference words` along the best path
through the lattice. A different but valid spelling is not an error; a wrong word still is.

Scorer: the official `vimarsha` package (MIT, `compute_oiwer`), installed in `flow_v2/.venv_oiwer`. Script: `flow_v2/oiwer_score.py`. Raw numbers: `flow_v2/output/oiwer.json`.

## How the lattice was built (and why the score is cautious)
The published lattices are made with an LLM and checked by human annotators. None exists for our scripts. Here a lattice is built by
three fixed rules from the **reference script only**. No ASR output is used, so no system can credit itself.

| Rule | Example |
|---|---|
| Loanword: an English word known to `code_mix.py`, accepted in Tamil letters and Latin letters, with all its listed spellings | `செஸ்ட் பெயின்` = `chest pain` |
| Colloquial and standard Tamil (closed list in `records4_test/tamil_std.py`, both directions) | `இருக்கு` = `இருக்கிறது` |
| ஃ may be absent | `ஃபீவர்` = `பீவர்` |

Not covered: spoken-number words against digits (`நூத்தி ஒண்ணு` against `101`), and any Tamil spelling variant outside the rules. A human
reviewer would accept more variants, so **these OIWER values are higher (more cautious) than a reviewed-lattice OIWER would be**, and
they should not be compared with published OIWER figures. They are fair for comparing flows against each other, because every flow is
scored with the same lattice. Plain WER uses the same normalisation (lower-case, punctuation removed, Indic normaliser) and the script's own spelling only.
Scores are per recording (all text joined in time order), not per utterance.

## Results (lower is better)

| Recording | Set | Ref. words | Words with variants | OIWER old | OIWER new | OIWER new+DFN | WER old | WER new | WER new+DFN |
|---|---|---|---|---|---|---|---|---|---|
| 051542a1 | records_3 | 286 | 55 | **39.2** | 50.7 | 52.1 | 44.4 | 58.7 | 60.5 |
| 0991b834 | records_3 | 726 | 87 | **57.4** | 58.4 | 57.7 | 58.0 | 63.9 | 62.7 |
| 98fcb368 | records_3 | 511 | 85 | **49.1** | 60.3 | 60.3 | 53.6 | 68.1 | 67.7 |
| a66bbd5f | records_3 | 229 | 45 | 65.5 | **55.0** | 63.8 | 66.4 | 62.9 | 70.3 |
| af40fd7e | records_3 | 426 | 67 | **51.6** | 57.3 | 58.2 | 54.0 | 63.6 | 64.6 |
| fb33acaa | records_3 | 267 | 54 | **57.1** | 68.7 | 73.1 | 58.2 | 76.1 | 79.9 |
| 3b13b56f (English) | records_3 | 471 | 83 | 25.7 | **15.7** | 19.5 | 26.1 | 15.7 | 19.5 |
| ebdeb90a (English) | records_3 | 269 | 53 | 36.1 | **15.2** | 29.4 | 37.2 | 15.2 | 29.4 |
| fb83fc69 (English) | records_3 | 431 | 79 | 27.4 | **17.5** | 20.7 | 27.4 | 17.5 | 20.9 |
| sample 1 | sample | 325 | 71 | 63.5 | 60.1 | **58.9** | 71.5 | 64.1 | 62.6 |
| sample 2 | sample | 572 | 74 | 49.7 | **46.3** | 46.7 | 53.1 | 49.3 | 49.8 |

Pooled (reference words as weights):

| Group | OIWER old | OIWER new | OIWER new+DFN | WER old | WER new | WER new+DFN |
|---|---|---|---|---|---|---|
| records_3, 9 recordings | 45.3 | **44.8** | 47.7 | 47.0 | 49.4 | 52.1 |
| samples 1 and 2 | 54.7 | 51.3 | **51.1** | 59.8 | 54.7 | 54.4 |
| all 11 | 47.2 | **46.1** | 48.4 | 49.5 | 50.5 | 52.6 |

## How to read it
- The lattice lowers the new flow's score much more than the old flow's (records_3: new 49.4 to 44.8, old 47.0 to 45.3), because the new ASR writes
  English in Latin letters, which plain WER counted as wrong. On OIWER the two flows are level on records_3 and the new flow is ahead on the samples.
- The new flow is clearly better on the three English recordings and on both samples; the old flow is ahead on five of the six Tamil recordings
  (051542a1, 98fcb368, af40fd7e and fb33acaa clearly, by 6 to 12 points; 0991b834 by only 1 point); the new flow is ahead on a66bbd5f.
- DeepFilterNet raises the OIWER on seven of the nine records_3 recordings (lower on one, equal on one) and changes the samples by about 1 point.
- Caveats: the scripts may not have been read word for word; the lattice is rule-based and unreviewed; the number gap above remains.

## Addendum: vasista22/whisper-tamil-large-v2 as a third ASR (23 Oct 2026)
Model: Whisper large-v2 fine-tuned on Tamil (1.54 B parameters, Apache-2.0). Run by `run_whisper_ta.py` on the SAME Nemotron segments as the new flow (so only
the recogniser differs from the new flow), Tamil forced, greedy, fp16 on the GPU. Same lattice and scorer as above. Output: `output/whisper_ta/`.

| Group | OIWER old | OIWER new (Flex) | OIWER whisper-ta |
|---|---|---|---|
| 3 English-dominant recordings | 29.1 | **16.3** | ~99 |
| 6 Tamil-dominant records_3 | **53.3** | 58.5 | 64.0 |
| Samples 1 and 2 | 54.7 | **51.3** | 56.8 |
| 8 Tamil-heavy (6 + 2 samples) | **53.6** | 56.6 | 62.1 |

Per recording (best of the three, 8 Tamil-heavy): old 5, new 3, whisper-ta 0.
English turns: the model is Tamil-only, so it writes Tamil letters for English speech (e.g. "Hi Doctor, Good Morning" came out as "டாக்டர் குருமான்"). Not usable for English turns.
Speed (warm ASR, GPU): whisper-ta 122 s for 2,095 s of audio (RTF 0.058); Flex new flow RTF about 0.17; old flow ASR about 0.067 (IndicConformer + Whisper large-v3 for English, 21 Oct report).
Cleanliness: 370 segments, 0 empty, 0 repeated-phrase loops.

## Addendum 2: hybrid ASR (old flow + Flex for English), 23 Oct 2026
Script: `run_flex_all_old_segments.py` (Flex, Tamil prompt, mixed-script mode, on every turn the OLD flow segmented) and `eval_routing.py` (offline routing rules, same OIWER lattice).
First attempt: Flex only on turns the old language ID called English. No gain (English recordings 28.6 against 28.7 old), because the old flow also labels some English
turns as Tamil and writes them in Tamil letters (e.g. "ஃபார் த பாஸ்ட் த்ரீ டேஸ்"); substitutions, not deletions, are the difference (ebdeb90a: 68 against 11).
Routing by label or by English-in-Tamil-letters words found by the lexicon also misses most of those turns. Routing by Flex's own output works:

| Rule (OIWER %, lower is better) | 3 English | 6 Tamil records_3 | Samples 1+2 | All 11 | Turns replaced |
|---|---|---|---|---|---|
| Old flow, no change | 28.7 | 53.3 | 54.7 | 47.2 | 0 |
| New flow (Nemotron segments + Flex on every turn) | 16.3 | 58.5 | 51.3 | 46.1 | all |
| Flex on turns the old flow labelled English | 28.6 | 52.9 | 53.9 | 46.8 | 73 |
| Flex on every old turn | 19.6 | 61.3 | 48.0 | 47.9 | 359 |
| Label English OR Flex text at least 50% Latin words | 19.6 | 55.1 | 53.8 | 45.6 | 117 |
| **Label English OR Flex text at least 70% Latin words** | **19.6** | **52.7** | 53.8 | **44.3** | 97 |

Caveats: the 70% threshold was chosen after looking at these same 11 recordings (two thresholds tried), so it is optimistic; Flex has to be run on every turn to decide, which adds
about 0.17 real-time factor in the current unoptimised loop; the samples are still better with Flex on every turn (48.0 against 53.8).
