# Fine-tuning preparation (29 Oct 2026)

Builds on `FINE_TUNING_PLAN.md` (23 Oct). Decision of 29 Oct: test on all surroundings first; fine-tune later, after more doctor and patient voices are added.

## Goal set by the user (29 Oct)
Check whether fine-tuning improves the model **across surroundings** (nc_mic, clean_room, realistic, busy). New scripts and new doctor/patient voices will be provided later; nothing is trained until they arrive. The surrounding baselines being run now are the "before" numbers.
How to use it: keep every surrounding as its own test column; train on a mix of surroundings; hold out one whole surrounding (for example `busy`) from training to see whether the gain carries to conditions the model never heard; report gain per surrounding, not one pooled figure.

## Where we stand
- Baseline on `nc_mic` (synthetic, 4 voices): WER Current 45.2 / Hybrid 45.1 / Flex-only 63.1 against Commit 39 (`New_Script_Testing/results/SCORES_nc_mic.md`). Realistic, busy and clean_room runs are in progress (`New_Script_Testing/run_all_surroundings.ps1`).
- Training data in hand: 1.61 h train, 0.22 h dev, 0.25 h test, all from 4 cloned voices -> `New_Script_Testing/ft_manifests/` (built by `scribe/make_ft_manifest.py`). **Smoke test only**; not evidence of any gain.

## Blockers to clear before real training
1. **Doctor/Patient label rule** ("first speaker is the doctor") is right in about 24% of scripts. Fix first (voiceprint role assignment), or the labels in training and scoring are wrong.
2. **Spelling policy** (plan section 3.5): Tamil script for Tamil, Latin for English medical terms, digits for numbers, no punctuation, one Unicode normalisation. Decide before the first real label. The synthetic reference scripts do not follow one policy (colloquial spellings, spelled-out numbers), so they need normalising before use as labels.
3. **Spike** (plan section 2): get the gated Tamil IndicConformer checkpoint (accept the Hugging Face gate), install AI4Bharat's NeMo fork (`nemo-v2`) in its own environment, confirm the 600M package we run is or is not the fine-tunable one. Needs the GPU, so after the surrounding runs finish.
   **Checked 29 Oct (web, not yet installed):** `ai4bharat/indicconformer_stt_ta_hybrid_ctc_rnnt_large` exists; MIT; about 120M parameters (Conformer-Large, 17 blocks, dim 512, hybrid CTC-RNNT); gated by accepting a contact-sharing form on Hugging Face (needs the user's account); install = `git clone https://github.com/AI4Bharat/NeMo.git && cd NeMo && git checkout nemo-v2 && bash reinstall.sh`; no fine-tuning recipe on the card; the card's example loads `..._hybrid_rnnt_large` (different from the repo name), so confirm the ID on download. We run `indic-conformer-600m-multilingual` (cached locally), which is a different model, so the 120M Tamil model needs its own zero-shot baseline on the same audio before any gain is claimed.
   **Downloaded 29 Oct:** access granted (token in `scribe/.env`); checkpoint at `scribe/ft/checkpoints/indicconformer_ta_120m/indicconformer_stt_ta_hybrid_rnnt_large.nemo` (523 MB). The repo's file name is `..._hybrid_rnnt_large.nemo`, which settles the ID question. Not yet installed or run: NeMo fork environment, zero-shot baseline.
   **NeMo environment working (30 Oct):** `scribe/ft/.venv_nemo` (Python 3.10, torch 2.11+cu128, AI4Bharat NeMo `nemo-v2`, built by `scribe/ft/install_nemo.bat`). Fixes needed on Windows: drop `triton` from the fork's requirements; pin `pytorch-lightning==2.4.0`, `pyarrow<21`, `numpy==1.26.4` (pip warns that pyannote needs numpy 2; pyannote is not used in this environment). Checkpoint loads (`EncDecHybridRNNTCTCBPEModel`, 129.3M parameters) and transcribes on the GPU with CTC and RNNT decoders (0.61 GB for inference). Keep this environment separate from the main `.venv`.
4. **Gold set**: 8 to 10 real consultations, never trained or tuned on.

## Data to collect (voices to add)
| Item | Minimum | Notes |
|---|---|---|
| Doctors | 5 (we have 2 cloned) | different ages, genders, accents; consent form each |
| Patients | 20 (we have 2 cloned) | include relatives and the patient-speaks-first pattern |
| Hours | 5 h pilot (gate: 8% relative gain), then 20-25 h | real consultations preferred over synthetic |
| Surroundings | record in clinic conditions | synthetic nc_mic is the best case |
| Per voice (for cloning, if synthetic is extended) | 30-60 s clean consented reference | store with consent record; patient_male is the weakest voice now |

New synthetic voices help testing and light augmentation only. A held-out voice set (whole doctors and patients not in training) is required for the test split.

## Steps when voices arrive
1. Add reference voices to `scribe/tts_audio/voices/` (`make_voices.py`), or record real consultations with the consent flow.
2. Pre-fill labels with the hybrid output; Tamil reader corrects (2-4 reader-hours per audio hour); second reader re-checks 10% (target CER between readers under 5%).
3. Rebuild manifests with `make_ft_manifest.py` (change it to split by voice, not only by consultation, once there are 5+ doctors).
4. Train per plan section 4 (low LR, SpecAugment, speed 0.9/1.0/1.1, noise/reverb mix, 20-30% public Tamil), early stop on dev, average last 5 checkpoints.
5. Score on gold set with `score_samples.py`; run the ladder (plan section 5) and the 5/10/25 h data-size curve.

## Open questions for the user
- Who provides the Tamil reader (50-100 h) and the clinician for reference notes?
- How many extra scripts or recorded consultations are expected, and by when?
- Is IndicVoices (gated, CC-BY-4.0) acceptable as the public Tamil mix?

## Pilot result (30 Oct): toy fine-tune of the Tamil 120M model
Scripts: `scribe/make_ft_manifest.py` (clips + manifests), `scribe/ft/ft_train.py`, `scribe/ft/ft_eval.py`; results in `New_Script_Testing/ft_results/` (`baseline.json`, `toy.json`, `*_hyp.jsonl`, `train_toy.json`).
Setup: train = female voices, scripts 1-21, clean_room + nc_mic + realistic (2.22 h, 1305 clips); 150 optimizer steps (batch 4 x accum 8, lr 3e-5, bf16, about 3.7 epochs), 345 s, peak GPU 10.2 GB. Windows fixes: UTF-8 mode for NeMo manifests, torchaudio RNNT loss instead of numba (no nvvm.dll), in-loop validation and training WER logging switched off (fork bugs).
Per-clip WER % (punctuation removed, no spelling folding), RNNT decoder, baseline -> toy:
| Test set | all | busy (never trained on) |
|---|---|---|
| dev (seen voices, seen surroundings) | 18.1 -> 11.5 | n/a |
| test_unseen_voice (patient_male, unseen scripts) | 20.1 -> 14.4 | 25.9 -> 22.6 |
| test_seen_voice (doctor_female, unseen scripts) | 24.6 -> 17.2 | 37.0 -> 28.2 |
Caveats: gains may partly be the model learning the scripts' spelling style and medical vocabulary rather than acoustics (spelling policy not applied); all voices are cloned from the same 4 references through one TTS engine; per-clip WER is not comparable with the whole-recording WER of the flows (about 45%).

## Sample 28 with guest voices (30 Oct): before and after the toy fine-tune
New script (`sample_28`), voices never trained on (doctor `guest_male_3`, patient `guest_male_1`, cut from real recordings), 188 clips / 0.29 h, `New_Script_Testing/ft_manifests/test_sample28.jsonl`; results `ft_results/baseline_s28.json`, `toy_s28.json`. Per-clip WER %, RNNT decoder, untrained -> fine-tuned: all 22.2 -> 17.4; clean_room 18.4 -> 13.0; nc_mic 19.1 -> 13.3; realistic 19.6 -> 15.2; busy 31.6 -> 28.0 (CTC: 23.3 -> 19.5). One script and two voices only; not listened to.
