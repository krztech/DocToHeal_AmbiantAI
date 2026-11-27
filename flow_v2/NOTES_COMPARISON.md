# Note comparison: previous flow note vs qwen3:14b from the new flow's ASR (23 Oct 2026)

Inputs: the new flow's Flex ASR text for the 9 `records_3` recordings and samples 1 and 2 (`flow_v2/output/...`). Model: `qwen3:14b` (Ollama, thinking off).
- **previous** = the old flow's own note (Qwen2.5:7b on the translated English): live-job note for samples 1 and 2, `note_A` for records_3.
- **N1** = the pasted meeting-notes prompt, unchanged (system + user prompt, `SPEAKER_n [mm:ss]` lines, temperature 0.3, top_p 0.9, 2048 tokens).
- **N2** = the clinical-headings prompt of `pipeline/notes.py` (Doctor / Patient lines, temperature 0.1). Same headings as the old flow's notes.
Notes are in `flow_v2/output/notes/<id>/`. Generation: `gen_notes_compare.py`. Scoring: `score_notes.py` (`output/notes/score.json`).

## Automated fact check (facts taken from the read-aloud scripts; 9 + 2 recordings pooled)
| | previous | N1 meeting prompt | N2 clinical prompt |
|---|---|---|---|
| Drug names found (9 in scripts) | 6 (67%) | 7 (78%) | 6 (67%) |
| Medical terms found (98) | 36 (37%) | 33 (34%) | **53 (54%)** |
| Numbers found: doses, vitals, ages (24) | 16 (67%) | 9 (38%) | **16 (67%)** |
| Numbers in the note that are not in the script | 7 | 5 | 8 |
| Words written | 2,183 | 2,835 | 2,875 |

Only samples 1 and 2 (and one records_3 script) contain drugs or vitals, so drug and number counts are small. Terms are matched by exact English word, so paraphrase counts as a miss.

## Read against the script (samples 1 and 2 only; the nine records_3 notes were not read)
- **Previous (old flow):** short and tidy, but it contains clear clinical errors. Sample 1: a "history of laryngotracheitis" that was never said, "no cough or runny nose" (the patient has both), BP 219/92 (script 130/84), SpO2 "298%", "history of dermatitis". Sample 2: "no family history of stomach ulcer" (the father had one and surgery), "thyroid node 50", "tea 45 times a day", "cut sugar intake to 40 items", an invented "Not discussed: eye pain, toothache". It does keep the red-flag list and the tests.
- **N1 (meeting prompt):** wrong shape for a consultation (summary, decisions, action items). No vitals and no history detail, speakers shown as "Doctor_0". Sample 2 turns advice into "skip breakfast" (the doctor said do NOT skip it). Sample 1 says fever 104 F (see below) and "Setrizone".
- **N2 (clinical prompt):** the most complete and, on sample 2, the most accurate: complaint, 2-3 am waking, water relief, diclofenac 2 months twice daily, father's ulcer with surgery, tea 4-5 a day, tests, 2-week review all correct. Still wrong or copied from the ASR: "11:00" for 101, "Dolo 651", "BTO 130/84, STO 298%", temperature 104 (the ASR heard 100.4 as 104), a gibberish history line, "loose motion" listed in the sample 1 chief complaint, "buttermilk" for ORS/tender coconut/kanji; sample 2: Thyronorm and Pantoprazole order reversed, "Dopper Din Don" for Domperidone, "Dijen jell" for Digene gel, "no jaundice" invented, CBC (sample 1) and the red-flag symptom list (sample 2) missing.

## Reading
The prompt matters more than the model: the same qwen3:14b is clinically weak with the meeting prompt and the best of the three with the clinical prompt. Errors that the new Flex ASR makes (numbers, drug names, gibberish) are copied into the note without a "(verify)" flag, even though the prompt asks for one; the old flow's errors come from its translation step instead. Neither is safe to use unreviewed.

## Addendum: strict prompt N3 (23 Oct 2026)
`NOTE_PROMPT_STRICT` in `pipeline/notes.py` (temperature 0, qwen3:14b): use only what was said, no advice or outside knowledge, copy drugs and numbers exactly with "(verify)" when odd,
negations only if said, nonsense goes under "Unclear in transcript", labels may be swapped. A guard (`note_guard`, flags only) lists note lines with numbers nobody said.
Result on 11 recordings: guard flagged 1 line (sample 1) and 3 lines (sample 2), none elsewhere, no invented dose. Fact check: terms 46% (N2 54%), numbers 71% (N2 67%), drugs 56% (N2 67%, N3 copies the ASR spelling instead of correcting it).
Read for samples 1 and 2: the invented items of N2 are gone ("no jaundice", "buttermilk") and advice stays within what the doctor said; red flags and the Thyronorm gap are kept in sample 2.
Remaining problems: ASR errors are copied without a "(verify)" ("temperature 11:00", "Dolo 651", "BTO 130/84, STO 298%", "104"); one gibberish history line is kept although also listed as unclear; "diarrhea" in sample 1's
chief complaint (denied in the transcript); sample 2 says spicy food is "avoided" (the patient eats it) and lists many valid lines under "Unclear in transcript". Notes take about 30 s (15 to 118 s).
