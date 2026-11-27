"""Builds Scribe_Tracker.xlsx.  Run with flow_v2/.venv_docs, then recalculate with the xlsx skill's recalc.py."""
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
F = "Arial"
NAVY, WHITE = "1F3A5F", "FFFFFF"
INPUT_FILL = PatternFill("solid", fgColor="FFFF99")
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
BAND = PatternFill("solid", fgColor="EEF2F7")
thin = Side(style="thin", color="BFBFBF")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
BLUE = Font(name=F, size=10, color="0000FF")
BLACK = Font(name=F, size=10)
BOLD = Font(name=F, size=10, bold=True)
HFONT = Font(name=F, size=10, bold=True, color=WHITE)
WRAP = Alignment(wrap_text=True, vertical="top")

wb = Workbook()


def header(ws, row, names, widths):
    for i, (nm, w) in enumerate(zip(names, widths), 1):
        c = ws.cell(row=row, column=i, value=nm)
        c.font, c.fill, c.border = HFONT, HEAD_FILL, BORDER
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 32


def put(ws, r, c, v, font=BLACK, fill=None, fmt=None, wrap=True):
    cell = ws.cell(row=r, column=c, value=v)
    cell.font, cell.border = font, BORDER
    cell.alignment = WRAP if wrap else Alignment(vertical="top")
    if fill:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    return cell


def status_formula(col, r):
    return (f'=IF({col}{r}="","Not measured",IF(G{r}="","No target yet",IF(F{r}="lower",'
            f'IF(AND(I{r}<>"",{col}{r}<=I{r}),"Stretch met",IF(AND(H{r}<>"",{col}{r}<=H{r}),"Plan met",IF({col}{r}<=G{r},"Commit met","Below commit"))),'
            f'IF(AND(I{r}<>"",{col}{r}>=I{r}),"Stretch met",IF(AND(H{r}<>"",{col}{r}>=H{r}),"Plan met",IF({col}{r}>=G{r},"Commit met","Below commit"))))))')


def status_colours(ws, rng):
    first = rng.split(":")[0]
    for text, colour in (("Stretch", "63BE7B"), ("Plan met", "A9D08E"), ("Commit met", "D9EAD3"), ("Below", "F4B6B6"), ("Not measured", "E7E6E6")):
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'ISNUMBER(SEARCH("{text}",{first}))'], fill=PatternFill("solid", bgColor=colour, fgColor=colour)))


# =============================================================================================== README
ws = wb.active
ws.title = "README"
ws.column_dimensions["A"].width = 3
ws.column_dimensions["B"].width = 34
ws.column_dimensions["C"].width = 95
ws["B1"] = "Tamil Clinical Scribe: tracker"
ws["B1"].font = Font(name=F, size=16, bold=True, color=NAVY)
ws["B2"] = "Created 23 October 2026. Tracks targets, tasks, resources and our position against competitors."
ws["B2"].font = Font(name=F, size=10, italic=True)
rows = [
    ("How to use", ""),
    ("1. Set the start date", "Sheet 'Phases & Tasks', yellow cell B2. Every date in the workbook moves with it."),
    ("2. Enter results", "Sheet 'Targets', column L (Current). The status columns calculate themselves."),
    ("3. Update tasks", "Sheet 'Phases & Tasks': owner, status (dropdown). The Dashboard counts them."),
    ("4. Update resources", "Sheet 'Resources': status (dropdown) and owner."),
    ("5. Log changes", "Sheet 'Log': add a row for every change, with the evidence."),
    ("Colour legend", ""),
    ("Yellow cell", "You fill this in."),
    ("Blue text", "A typed-in number (a target or a measured baseline). Change only with evidence, and say why in the Log."),
    ("Black text", "A formula or plain text. Do not overwrite."),
    ("Status meanings", ""),
    ("Not measured", "No value entered yet."),
    ("Below commit / Commit met / Plan met / Stretch met", "Where the value sits against the three levels. Commit is the level a phase must reach to pass."),
    ("Sheets", ""),
    ("Dashboard", "One-page progress by phase."),
    ("Targets", "Every metric with Commit, Plan, Stretch, today's baseline, the old flow, the current value and status. Source or basis is written beside each."),
    ("Phases & Tasks", "Task list with weeks, dates, owners, status and the pass condition for each task."),
    ("Resources", "What we need, when, whether it is really needed, cheaper options and cost notes."),
    ("Competitors", "The public Tamil scoreboard and where our targets would put us. Different test from ours: use as a guide only."),
    ("Log", "What happened and what changed."),
    ("Where the numbers come from", "Baselines: our frozen flow and old flow on 11 scripted recordings, 23 Oct 2026 (files in flow_v2/). Targets: TARGETS_v1.md, TARGETS_ACHIEVABLE.md, targets.json. Speed targets after Phase 1 are estimates until tested."),
    ("Known limits", "Scripted recordings only; no hand-checked texts yet; reference notes exist for 2 recordings; some targets are proposals with no published threshold (marked 'proposed' or 'estimate' in the Basis column)."),
]
r = 4
for k, v in rows:
    a, b = ws.cell(row=r, column=2, value=k), ws.cell(row=r, column=3, value=v)
    if v == "":
        a.font = Font(name=F, size=11, bold=True, color=NAVY)
        r += 1
        continue
    a.font, b.font = BOLD, BLACK
    a.alignment = b.alignment = WRAP
    r += 1
ws["B8"].fill = ws["C8"].fill = INPUT_FILL if False else PatternFill()
for rr in range(1, r + 1):
    if ws.cell(row=rr, column=2).value == "Yellow cell":
        ws.cell(row=rr, column=2).fill = INPUT_FILL
    if ws.cell(row=rr, column=2).value == "Blue text":
        ws.cell(row=rr, column=2).font = Font(name=F, size=10, bold=True, color="0000FF")

# =============================================================================================== Targets
T = wb.create_sheet("Targets")
cols = ["ID", "Part", "Metric (plain words)", "Technical name", "Commit due in", "Better when", "Commit", "Plan", "Stretch",
        "Baseline today (frozen flow)", "Old flow (until yesterday)", "Current (fill in)", "Status today", "Status now", "Gap to commit",
        "Basis and source", "Owner", "Last updated"]
header(T, 1, cols, [6, 12, 38, 16, 12, 10, 9, 9, 9, 14, 14, 12, 14, 14, 11, 70, 14, 12])
D = [  # id, part, metric, tech, phase, better, commit, plan, stretch, baseline, old, fmt, basis
    ("T01", "Speech", "Word-mistake score (counts real mistakes, not valid spelling differences)", "OIWER", "Phase 2", "lower", 33, 25, 20, 40.1, 47.2, "0.0",
     "0.74 x baseline (fine-tuning precedent, arXiv 2603.02813 and 2603.06373). Stretch = the free engine on the public Tamil scoreboard (19.9, arXiv 2604.19151). Baseline: 11 scripted recordings, our own spelling lists."),
    ("T02", "Speech", "Word errors, plain", "WER", "Phase 2", "lower", 39, 31, 26, 42.6, 49.5, "0.0", "OIWER plus 6 (average gap, arXiv 2603.00941)."),
    ("T03", "Speech", "Character errors (%)", "CER", "Phase 2", "lower", 23, 18, 15, 22.5, 31.1, "0.0",
     "floor(0.6 x WER) (Hindi ratio, arXiv 2603.02813; unverified for Tamil). Baseline is already inside commit on scripted reads."),
    ("T04", "Speech", "Medicine, dose, number and negation items right or flagged (%)", "critical items", "Phase 2", "higher", 95, 98, 99, None, None, "0.0",
     "Proposed. Term-level scores are argued for in arXiv 2609.05728. Baseline not measured yet."),
    ("T05", "Speech", "Numbers said in the visit that reach the note (%)", "numbers kept", "Phase 1", "higher", 80, None, None, 51, 42, "0.0",
     "Gate for the number fix. Direct-Tamil notes kept 51%, via translation 86%, old flow notes 42% (11 recordings)."),
    ("T06", "Safety", "False 'invented dose' alarms on the 2 sample notes", "guard false alarms", "Phase 1", "lower", 0, None, None, 2, None, "0",
     "Both sample notes were flagged although the doses were said; cause: Tamil number words."),
    ("T07", "Diarization", "Wrong speaker time, no forgiveness (%)", "DER", "Phase 1", "lower", 12, 10, 8, None, None, "0.0",
     "DASHA, arXiv 2603.06373: generic model 9.31 to 12.21, fine-tuned 7.76 to 8.47. Not measured on our data yet (no timed speaker labels)."),
    ("T08", "Diarization", "Wrong speaker time with 0.25 s forgiveness (%)", "DER 250 ms collar", "Phase 0", "lower", None, None, None, None, None, "0.0",
     "No clinical published value. Calibrate on the test set in Phase 0, then fill the targets."),
    ("T09", "Diarization", "Average per-speaker error (%)", "JER", "Phase 1", "lower", 20, 15, 12, None, None, "0.0", "Estimate; no clinical published value. Defined in the DIHARD III plan, arXiv 2006.05815."),
    ("T10", "Diarization", "Visits with the right number of speakers (%)", "speaker count", "Phase 1", "higher", 95, 97, 99, 90.9, 100, "0.0",
     "Estimate; vendor figures only. Frozen flow right in 10 of 11, old flow 11 of 11 (one recording was split into 3 speakers)."),
    ("T11", "Diarization", "Doctor and Patient labelled correctly (%)", "role label", "Phase 1", "higher", 90, 95, 98, None, None, "0.0",
     "Estimate. Needs the doctors' voice prints re-enrolled; swapped roles were seen in tests."),
    ("T12", "Diarization", "Boundary measure (name given in the plan)", "BER", "Phase 0", "lower", None, None, None, None, None, "0.0", "Undefined: no diarization metric called BER was found. Define it first."),
    ("T13", "Notes", "Overlap with a doctor-written note, 1-word matches", "ROUGE-1", "Phase 1", "higher", 0.42, 0.47, None, 0.421, 0.457, "0.000",
     "ACI-Bench (BART 0.418, ChatGPT 0.474, GPT-4 0.518). Baseline from samples 1 and 2 only (2 notes)."),
    ("T14", "Notes", "Overlap with a doctor-written note, 2-word matches", "ROUGE-2", "Phase 1", "higher", 0.18, 0.20, None, 0.125, 0.185, "0.000", "ACI-Bench (BART 0.192, ChatGPT 0.190, best 0.251). Baseline from 2 notes."),
    ("T15", "Notes", "Overlap with a doctor-written note, longest common run", "ROUGE-L", "Phase 1", "higher", 0.38, 0.42, None, 0.221, 0.262, "0.000", "ACI-Bench (Davinci-002 0.375, ChatGPT 0.425, GPT-4 0.460). Baseline from 2 notes."),
    ("T16", "Notes", "Meaning similarity to the doctor-written note", "BERTScore F1", "Phase 1", "higher", 0.68, 0.70, None, None, None, "0.000",
     "Provisional: one published value, 70.7 (arXiv 2305.02220). Pin the implementation before using."),
    ("T17", "Notes", "Character-level similarity to the doctor-written note", "chrF", "Phase 1", "higher", None, None, None, 0.421, 0.428, "0.000", "Track only: no clinical competitor value."),
    ("T18", "Notes", "Statements in the note supported by the visit (%)", "faithfulness", "Phase 1", "higher", 95, 98, None, None, None, "0.0",
     "Proposed; claim-by-claim check. Commit also needs zero uncorrected critical errors."),
    ("T19", "Notes", "Visit facts that appear in the note (%)", "coverage", "Phase 1", "higher", 85, 90, None, None, None, "0.0", "Proposed."),
    ("T20", "Notes", "Share of the note that is relevant (name given in the plan)", "focus", "Phase 0", "higher", None, None, None, None, None, "0.0", "Undefined: not found as a named metric. Define it first."),
    ("T21", "Notes", "Doctors preferring our note to a human-written one (% of wins)", "clinician preference", "Phase 3", "higher", 40, 48, 50, None, None, "0.0",
     "MEDIQA-Chat 2023 (arXiv 2305.02220): human-written 48%, GPT-4 few-shot 50%."),
    ("T22", "Speed", "Whole flow: processing time divided by recording length", "speed (RTF)", "Phase 1", "lower", 0.35, 0.25, 0.20, 0.666, 0.193, "0.000",
     "Commit by end of Phase 1; plan after cheaper language routing and faster decoding (estimates, not yet measured). Existing project target: below 0.25."),
    ("T23", "Speed", "Same, without the note step", "speed without note", "Phase 1", "lower", None, None, None, 0.210, 0.135, "0.000", "For information. Old flow figure from the 21 Oct report (9 recordings)."),
]
for i, d in enumerate(D, start=2):
    (tid, part, metric, tech, phase, better, cm, pl, st, base, old, fmt, basis) = d
    put(T, i, 1, tid); put(T, i, 2, part); put(T, i, 3, metric); put(T, i, 4, tech); put(T, i, 5, phase); put(T, i, 6, better)
    for col, v in ((7, cm), (8, pl), (9, st), (10, base), (11, old)):
        put(T, i, col, v, font=BLUE, fmt=fmt)
    put(T, i, 12, None, font=BLUE, fill=INPUT_FILL, fmt=fmt)
    put(T, i, 13, status_formula("J", i)); put(T, i, 14, status_formula("L", i))
    put(T, i, 15, f'=IF(G{i}="","",IF(L{i}<>"",IF(F{i}="lower",L{i}-G{i},G{i}-L{i}),IF(J{i}<>"",IF(F{i}="lower",J{i}-G{i},G{i}-J{i}),"")))', fmt=fmt)
    put(T, i, 16, basis)
    put(T, i, 17, None, fill=INPUT_FILL); put(T, i, 18, None, fill=INPUT_FILL, fmt="yyyy-mm-dd")
    T.row_dimensions[i].height = 48
last_t = len(D) + 1
T.freeze_panes = "D2"
T.auto_filter.ref = f"A1:R{last_t}"
status_colours(T, f"M2:N{last_t}")
T.cell(row=last_t + 2, column=1, value="Gap to commit: positive means still short of the commit level (uses Current if filled in, otherwise the baseline). Example of a filled row: T01 Current = 38.5 gives 'Below commit' and a gap of 5.5.").font = Font(name=F, size=9, italic=True)

# =============================================================================================== Phases & Tasks
P = wb.create_sheet("Phases & Tasks")
P["A1"] = "Plan by phase"; P["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
P["A2"] = "Start date (Monday of week 1)"; P["A2"].font = BOLD
c = P["B2"]; c.value = date(2026, 10, 26); c.number_format = "yyyy-mm-dd"; c.fill = INPUT_FILL; c.font = BLUE; c.border = BORDER
header(P, 4, ["ID", "Phase", "Task", "Owner", "From week", "To week", "Start date", "End date", "Status", "Pass condition", "Depends on", "Notes"],
       [7, 9, 62, 16, 9, 9, 12, 12, 13, 62, 12, 40])
TASKS = [
    ("P0.1", "Phase 0", "Assign a Tamil reader and a doctor to the project", 1, 1, "Both named and available for the weeks below", "", ""),
    ("P0.2", "Phase 0", "Request access to the gated Tamil model (AI4Bharat) and the public Tamil dataset (IndicVoices)", 1, 1, "Access granted (waiting time unknown)", "", "Free. Ask on day 1."),
    ("P0.3", "Phase 0", "Check the licences of every model before commercial clinical use (the Flex model has its own licence)", 1, 2, "Written yes or no per model", "", ""),
    ("P0.4", "Phase 0", "Agree the spelling rules for correct texts (Tamil words in Tamil, English medical terms in English letters, numbers as digits)", 1, 1, "One page, signed off by the reader and the doctor", "", "Needed before the first label is typed."),
    ("P0.5", "Phase 0", "Define the two missing measures: BER and Focus", 1, 1, "Written definitions", "", ""),
    ("P0.6", "Phase 0", "Build the test set: 8 to 10 visits with correct text, speaker times and doctor-written notes", 1, 2, "All items present for every visit; second reader checks 10%", "P0.1, P0.4", "About 2 hours of audio."),
    ("P0.7", "Phase 0", "Measure every metric on the test set and lock the speech targets with the rule (commit = 0.74 x baseline)", 2, 2, "Targets sheet filled; baseline column updated; Log entry", "P0.6", ""),
    ("P1.1", "Phase 1", "Convert Tamil number words to digits after speech to text", 2, 3, "At least 80% of numbers reach the note (now 51%)", "", "Biggest safety gap."),
    ("P1.2", "Phase 1", "Fix the safety check so it understands number words", 2, 3, "0 false 'invented dose' alarms on the 2 sample notes (now 2)", "P1.1", ""),
    ("P1.3", "Phase 1", "Record the doctors' voices again and re-test who-is-the-doctor with the new speaker model", 2, 3, "Doctor and Patient labels 90% or more; if not, use the older speaker model", "", "Old prints are ignored since 17 Oct."),
    ("P1.4", "Phase 1", "Find out why note writing is about 2x slower than the earlier run", 2, 2, "Cause named and written in the Log", "", ""),
    ("P1.5", "Phase 1", "Shorter note format (no Tamil copying, short bullets)", 2, 2, "Note time down 18% or more with no fall in facts found (measured: 18 to 29%)", "", "Already tested once."),
    ("P1.6", "Phase 1", "Facts-first notes: the model lists facts, code writes the note", 3, 5, "Speed 0.40 or less and no fall in numbers, drugs, terms found", "P1.1", "Estimated 60 to 70% fewer words generated."),
    ("P1.7", "Phase 1", "Re-tune the language routing threshold on the test set", 4, 4, "Word-mistake score not worse than 40.1", "P0.6", "Current 70% rule was tuned on the same 11 recordings."),
    ("P1.8", "Phase 1", "Cheaper language routing: run Flex only on turns that look English or uncertain", 5, 6, "Word-mistake score not worse than 40.1 and Flex time cut", "P1.7", "Riskiest speed step."),
    ("P1.9", "Phase 1", "Faster decoding of the Flex model", 6, 8, "Speed 0.25 or less with no loss of quality", "P1.8", "Current decoding loop is unoptimised."),
    ("P1.10", "Phase 1", "Phase 1 check against the old flow (no metric worse, or the reason accepted)", 8, 8, "Every Phase 1 target 'Commit met' on the Targets sheet", "P1.1 to P1.9", ""),
    ("P2.1", "Phase 2", "Training test: get the Tamil model running and train for one hour on the local card", 2, 3, "One full run finishes; memory and speed noted", "P0.2", "Confirms the local card is enough."),
    ("P2.2", "Phase 2", "Record consented visits (about 25 hours in total)", 3, 10, "First 5 hours by week 5; all consent forms on file", "P0.1", "Encrypted storage; names removed."),
    ("P2.3", "Phase 2", "Tamil reader corrects the computer's draft texts; second reader checks 10%", 4, 10, "Reader-to-reader difference under 5% of characters", "P0.4, P2.2", "About 50 to 100 reader-hours."),
    ("P2.4", "Phase 2", "First training run on 5 hours and an early check", 5, 6, "Word-mistake score better by 8% or more", "P2.1, P2.3", "If not: check label quality before collecting more."),
    ("P2.5", "Phase 2", "Full training on about 25 hours; repeat with 5, 10 and 25 hours to see the data curve", 8, 12, "Gain of 15% or more (aim 25%)", "P2.4", ""),
    ("P2.6", "Phase 2", "Phase 2 check on the test set", 13, 14, "Word-mistake score 33 or less (aim 25); character errors 23 or less; critical items 95% or more", "P2.5", ""),
    ("P3.1", "Phase 3", "Choose the competitors to test and get privacy approval for patient audio", 12, 13, "List and written approval", "", "Open-source engines first (free)."),
    ("P3.2", "Phase 3", "Run the competitors on the test set with the same scoring", 14, 16, "Score table for every system on our recordings", "P3.1, P2.6", ""),
    ("P3.3", "Phase 3", "Doctor reviews 20 notes; release check", 16, 18, "Score 25 or less and within 5 points of the best competitor; critical errors found = 0", "P3.2", ""),
    ("P4.1", "Phase 4", "Second training round on the hardest visits; raise medicine and dose accuracy", 19, 26, "Medicine, dose, number items 99% or more; doctor labels 98% or more", "P3.3", ""),
]
n0 = 5
for i, (tid, ph, task, w1, w2, gate, dep, note) in enumerate(TASKS, start=n0):
    put(P, i, 1, tid); put(P, i, 2, ph); put(P, i, 3, task)
    put(P, i, 4, None, fill=INPUT_FILL)
    put(P, i, 5, w1, font=BLUE); put(P, i, 6, w2, font=BLUE)
    put(P, i, 7, f"=$B$2+7*(E{i}-1)", fmt="yyyy-mm-dd"); put(P, i, 8, f"=$B$2+7*F{i}-1", fmt="yyyy-mm-dd")
    put(P, i, 9, "Not started", font=BLUE, fill=INPUT_FILL)
    put(P, i, 10, gate); put(P, i, 11, dep); put(P, i, 12, note)
    P.row_dimensions[i].height = 40
n1 = n0 + len(TASKS) - 1
dv = DataValidation(type="list", formula1='"Not started,In progress,Blocked,Done"', allow_blank=False)
P.add_data_validation(dv); dv.add(f"I{n0}:I{n1}")
for text, colour in (("Done", "A9D08E"), ("In progress", "FFE699"), ("Blocked", "F4B6B6")):
    P.conditional_formatting.add(f"I{n0}:I{n1}", FormulaRule(formula=[f'I{n0}="{text}"'], fill=PatternFill("solid", bgColor=colour, fgColor=colour)))
P.freeze_panes = "D5"
P.auto_filter.ref = f"A4:L{n1}"

# =============================================================================================== Resources
R = wb.create_sheet("Resources")
R["A1"] = "What we need, when, and the cost"; R["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
R["A2"] = "Costs: 'Internal time' means staff time, no purchase. 'Needs a quote' means a price must be obtained; no price is assumed here."; R["A2"].font = Font(name=F, size=9, italic=True)
header(R, 4, ["ID", "Resource", "What for", "Needed from week", "Needed by (date)", "Really needed?", "Effort (estimate)", "Cheaper or other option", "Cost", "Status", "Owner", "Notes"],
       [6, 24, 44, 11, 13, 16, 34, 52, 30, 14, 14, 36])
RES = [
    ("R1", "Tamil reader", "Correct the texts of the test set, then the training recordings", 1, "Must", "4 to 20 hours for the test set; 50 to 100 hours for 25 hours of audio",
     "The computer writes a draft first (already planned). Free tools: Label Studio (community edition), ELAN. A second reader is needed only for a 10% check.", "Internal time, or a transcription vendor (needs a quote)", "Test set first; training data from week 4."),
    ("R2", "Doctor", "Write or approve 8 to 10 reference notes; review 20 notes before release", 1, "Must", "About 1 day, then half a day (week 8), then half a day (weeks 16 to 18)",
     "An AI draft of the reference notes that the doctor only corrects.", "Internal time", ""),
    ("R3", "Engineer", "Number fix, safety check, faster note, routing, decoding, training, tests", 1, "Must", "About one person full time for the 18 weeks",
     "Phase 4 can be dropped to shorten the plan.", "Internal time", ""),
    ("R4", "Access approvals", "The Tamil model and the public Tamil dataset are gated", 1, "Must", "About 1 hour to request; waiting time unknown",
     "None.", "Free", "Request on day 1."),
    ("R5", "Licence check", "Confirm every model's terms allow commercial clinical use", 1, "Must", "A few hours",
     "None. Checking the licence text is free; outside legal advice, if wanted, is paid.", "Internal; legal fees if outsourced (needs a quote)", "One model (Flex) has its own licence: read it."),
    ("R6", "Recordings with patient consent", "Training data and a second test set", 3, "Must", "About 20 to 25 hours of audio; consent and secure storage process",
     "Public Tamil data is free but helped only about 6% in a published Hindi study, so it is not a substitute.", "Public data free; ours internal", "First 5 hours by week 5."),
    ("R7", "GPU computer", "Training the Tamil engine (the flow itself already runs on our card)", 5, "Check in week 3", "The local card is expected to be enough (to be confirmed by the one-hour training test)",
     "Rent a cloud GPU only if the local card is not enough.", "Our own card: none. Cloud: per hour (needs a quote)", "Do not rent anything before P2.1 is done."),
    ("R8", "Competitor systems", "Phase 3 comparison on our recordings", 14, "Can wait", "Audio hours times each vendor's price",
     "Use the published scoreboard until a budget is agreed. Test free open-source engines first.", "Pay per use (needs a quote); patient-audio privacy approval needed", "Not needed before Phase 3."),
    ("R9", "Software", "Training toolkit, local AI runner, scoring tools, annotation tool", 1, "Must", "None",
     "None needed.", "Free (open source)", ""),
]
for i, (rid, res, why, wk, need, eff, alt, cost, note) in enumerate(RES, start=5):
    put(R, i, 1, rid); put(R, i, 2, res, font=BOLD); put(R, i, 3, why)
    put(R, i, 4, wk, font=BLUE); put(R, i, 5, f"='Phases & Tasks'!$B$2+7*(D{i}-1)", fmt="yyyy-mm-dd")
    put(R, i, 6, need, font=BLUE); put(R, i, 7, eff); put(R, i, 8, alt); put(R, i, 9, cost)
    put(R, i, 10, "Not requested", font=BLUE, fill=INPUT_FILL); put(R, i, 11, None, fill=INPUT_FILL); put(R, i, 12, note)
    R.row_dimensions[i].height = 64
r1 = 4 + len(RES)
dv2 = DataValidation(type="list", formula1='"Not requested,Requested,Available,Not needed"', allow_blank=False)
R.add_data_validation(dv2); dv2.add(f"J5:J{r1}")
for text, colour in (("Available", "A9D08E"), ("Requested", "FFE699"), ("Not needed", "E7E6E6")):
    R.conditional_formatting.add(f"J5:J{r1}", FormulaRule(formula=[f'J5="{text}"'], fill=PatternFill("solid", bgColor=colour, fgColor=colour)))
R.freeze_panes = "C5"

# =============================================================================================== Competitors
C = wb.create_sheet("Competitors")
C["A1"] = "Public Tamil scoreboard (Voice of India benchmark, arXiv 2604.19151)"; C["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
C["A2"] = "General telephone conversations, human-reviewed spelling lists. A different test from ours: use as a guide only until Phase 3 scores them on our recordings."; C["A2"].font = Font(name=F, size=9, italic=True)
header(C, 4, ["System", "Type", "Tamil score (lower is better)", "", "Our level", "Score", "Systems we would be ahead of (of 14)"], [26, 18, 16, 3, 28, 10, 22])
SC = [("Sarvam Audio", "Proprietary API", 14.2), ("Saarika 2.5", "Proprietary API", 14.9), ("Gemini 3 Pro", "Proprietary API", 15.7), ("Amazon Transcribe", "Proprietary API", 19.3),
      ("Gemini 3 Flash", "Proprietary API", 19.9), ("Indic Conformer (the engine under our Tamil step)", "Open source", 19.9), ("ElevenLabs Scribe v2", "Proprietary API", 20.4),
      ("Microsoft Speech-to-Text", "Proprietary API", 28.0), ("OmniASR LLM 7B", "Open source", 43.1), ("OmniASR LLM 1B", "Open source", 49.0),
      ("GPT-4o Mini Transcribe", "Proprietary API", 51.9), ("AssemblyAI Universal", "Proprietary API", 57.4), ("GPT-4o Transcribe", "Proprietary API", 64.2), ("Deepgram Nova 3", "Proprietary API", 67.8)]
for i, (s, ty, sc) in enumerate(SC, start=5):
    put(C, i, 1, s); put(C, i, 2, ty); put(C, i, 3, sc, font=BLUE, fmt="0.0")
levels = [("Today (frozen flow)", "=Targets!J2"), ("Phase 2 commit", "=Targets!G2"), ("Phase 2 plan", "=Targets!H2"), ("Stretch", "=Targets!I2"), ("Current (from Targets, once filled in)", '=IF(Targets!L2="","",Targets!L2)')]
for i, (nm, f) in enumerate(levels, start=5):
    put(C, i, 5, nm, font=BOLD); put(C, i, 6, f, fmt="0.0")
    put(C, i, 7, f'=IF(F{i}="","",COUNTIF($C$5:$C$18,">"&F{i}))')
C["E11"] = "Reading: 'ahead of 8' at a score of 20 means 8 of the 14 listed systems score worse (higher) than that."
C["E11"].font = Font(name=F, size=9, italic=True)
C["E11"].alignment = WRAP
C.merge_cells("E11:G13")
C.row_dimensions[11].height = 24

# =============================================================================================== Log
L = wb.create_sheet("Log")
L["A1"] = "Log of work and changes"; L["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
header(L, 3, ["Date", "Area", "What happened", "Result or evidence", "File"], [12, 16, 70, 70, 36])
LOG = [
    ("Silero and normalisation timing harness built", "Two runs overlapped live consultations on the shared GPU; stopped. No clean result.", "flow_timing_test/"),
    ("Samples 1 and 2 scored against their scripts", "All-words error 59.8%; Tamil-only 47.6 to 57.3% by method", "flow_timing_test/results/"),
    ("Feasibility check of the new approach", "Qwen3-30B at 4 bits needs about 15 GB: does not fit with the other models. Flex and Nemotron 3 confirmed real.", "flow_v2/"),
    ("New flow built in its own environment", "Fixes: GPU runtime (first runs used the CPU), a decoder repeat loop, a save bug", "flow_v2/pipeline/"),
    ("DeepFilterNet tested on 9 recordings", "Raised errors on every one; left off", "flow_v2/output/dn_records3_wer.json"),
    ("Official OIWER scorer run, 11 recordings", "Old, new and new+DeepFilterNet scored with our own spelling lists", "flow_v2/OIWER_REPORT.md"),
    ("Whisper-Tamil tried", "Fast but worse than both; about 99% error on English", "flow_v2/output/whisper_ta/"),
    ("Diarization proxy check", "Speaker purity 96.1% (old) and 96.8% (new); speaker count 11 of 11 and 10 of 11; new is about 16x faster", "flow_v2/output/diar_attribution.json"),
    ("Notes compared with three prompts", "Meeting prompt worst; clinical prompt most complete; strict prompt chosen for safety", "flow_v2/NOTES_COMPARISON.md"),
    ("Hybrid speech routing", "Routing by the content of Flex's own output works; the old language detector mislabels some English turns", "flow_v2/output/routing_eval.json"),
    ("Targets researched against competitors", "Voice of India Tamil table, DASHA, DISPLACE-M, ACI-Bench, MEDIQA-Chat", "flow_v2/TARGETS_v1.md"),
    ("Achievable targets and fine-tuning plan written", "Fine-tuning gain about 0.71 to 0.76 x the error before; in-domain data gave almost all of it", "flow_v2/TARGETS_ACHIEVABLE.md, FINE_TUNING_PLAN.md"),
    ("Flow v1 frozen and timed", "Whole-flow speed 0.666; note 68.5% of the time", "flow_v2/FLOW_V1_FROZEN.md"),
    ("Frozen flow scored against the old flow", "Word-mistake score 40.1 against 47.2; better on all 11 recordings", "flow_v2/output/frozen_vs_old.json"),
    ("Does the note need translation?", "Not on clean text; but numbers and terms are kept better via translation on real speech output", "flow_v2/output/notes_input_test/scores.json"),
    ("Where note time goes", "About 15 tokens per second for the 14B model; smaller models much worse; compact prompt saves 18 to 29%", "flow_v2/output/note_speed_test/"),
    ("Correction", "The published fine-tuning gain was from Qwen3-ASR (DASHA), not IndicConformer; files fixed", "flow_v2/TARGETS_*.md"),
]
for i, (what, res, f) in enumerate(LOG, start=4):
    put(L, i, 1, date(2026, 10, 23), fmt="yyyy-mm-dd", font=BLUE); put(L, i, 2, "Work"); put(L, i, 3, what); put(L, i, 4, res); put(L, i, 5, f)
    L.row_dimensions[i].height = 32
for i in range(4 + len(LOG), 4 + len(LOG) + 15):
    for col in range(1, 6):
        put(L, i, col, None, fill=INPUT_FILL, fmt="yyyy-mm-dd" if col == 1 else None)
L.freeze_panes = "A4"

# =============================================================================================== Dashboard
Dsh = wb.create_sheet("Dashboard", 1)
Dsh["A1"] = "Dashboard"; Dsh["A1"].font = Font(name=F, size=16, bold=True, color=NAVY)
Dsh["A2"] = "Everything on this page is calculated from the other sheets."; Dsh["A2"].font = Font(name=F, size=9, italic=True)
header(Dsh, 4, ["Phase", "Weeks", "Tasks", "Done", "In progress", "Blocked", "% tasks done", "Targets due", "Targets at commit or better now"],
       [26, 12, 8, 8, 12, 9, 13, 12, 22])
PH = [("Phase 0", "1 to 2", "Measure"), ("Phase 1", "2 to 8", "Fix and speed up"), ("Phase 2", "5 to 14", "Train on our recordings"), ("Phase 3", "14 to 18", "Compare with competitors"), ("Phase 4", "after 18", "Win where it matters")]
for i, (ph, wk, nm) in enumerate(PH, start=5):
    put(Dsh, i, 1, f"{ph}: {nm}", font=BOLD); put(Dsh, i, 2, wk)
    key = f'"{ph}"'
    put(Dsh, i, 3, f"=COUNTIF('Phases & Tasks'!$B${n0}:$B${n1},{key})")
    put(Dsh, i, 4, f"=COUNTIFS('Phases & Tasks'!$B${n0}:$B${n1},{key},'Phases & Tasks'!$I${n0}:$I${n1},\"Done\")")
    put(Dsh, i, 5, f"=COUNTIFS('Phases & Tasks'!$B${n0}:$B${n1},{key},'Phases & Tasks'!$I${n0}:$I${n1},\"In progress\")")
    put(Dsh, i, 6, f"=COUNTIFS('Phases & Tasks'!$B${n0}:$B${n1},{key},'Phases & Tasks'!$I${n0}:$I${n1},\"Blocked\")")
    put(Dsh, i, 7, f'=IF(C{i}=0,"",D{i}/C{i})', fmt="0%")
    put(Dsh, i, 8, f"=COUNTIFS(Targets!$E$2:$E${last_t},{key},Targets!$G$2:$G${last_t},\"<>\")")
    put(Dsh, i, 9, "=" + "+".join(f'COUNTIFS(Targets!$E$2:$E${last_t},{key},Targets!$N$2:$N${last_t},"{s}")' for s in ("Commit met", "Plan met", "Stretch met")))
header(Dsh, 12, ["Headline measure", "Today", "Commit", "Plan", "Current", "Status now", "Old flow", "", ""], [26, 12, 8, 8, 12, 14, 13, 12, 22])
HEAD = [("Word-mistake score (OIWER)", 2), ("Speed (time / recording length)", 23), ("Speakers counted right (%)", 11), ("Notes: statements supported (%)", 19), ("Notes: ROUGE-1", 14)]
for i, (nm, tr) in enumerate(HEAD, start=13):
    put(Dsh, i, 1, nm, font=BOLD)
    fmt = D[tr - 2][11]
    put(Dsh, i, 2, f'=IF(Targets!J{tr}="","",Targets!J{tr})', fmt=fmt); put(Dsh, i, 3, f'=IF(Targets!G{tr}="","",Targets!G{tr})', fmt=fmt)
    put(Dsh, i, 4, f'=IF(Targets!H{tr}="","",Targets!H{tr})', fmt=fmt); put(Dsh, i, 5, f'=IF(Targets!L{tr}="","",Targets!L{tr})', fmt=fmt)
    put(Dsh, i, 6, f"=Targets!N{tr}"); put(Dsh, i, 7, f'=IF(Targets!K{tr}="","",Targets!K{tr})', fmt=fmt)
status_colours(Dsh, "F13:F17")

# ---- base font on every cell not already styled with a font name
for sh in wb.worksheets:
    for row in sh.iter_rows():
        for cell in row:
            if cell.font is None or cell.font.name != F:
                cell.font = Font(name=F, size=10, bold=cell.font.bold if cell.font else False)
wb.calculation.fullCalcOnLoad = True
wb.save(HERE / "Scribe_Tracker.xlsx")
print("saved")
