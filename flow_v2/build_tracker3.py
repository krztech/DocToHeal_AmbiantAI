"""Builds Scribe_Tracker_v3.xlsx (four-week plan, one naming set).  Run with flow_v2/.venv_docs, then recalculate through LibreOffice."""
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
F = "Arial"
NAVY = "1F2A44"
HEAD = PatternFill("solid", fgColor=NAVY)
ENTER = PatternFill("solid", fgColor="FFF8CC")
thin = Side(style="thin", color="C8CED8")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
NORMAL = Font(name=F, size=10)
BLUE = Font(name=F, size=10, color="0000FF")
BOLD = Font(name=F, size=10, bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")
wb = Workbook()


def head(ws, row, names, widths):
    for i, (n, w) in enumerate(zip(names, widths), 1):
        c = ws.cell(row=row, column=i, value=n)
        c.font, c.fill, c.border = Font(name=F, size=10, bold=True, color="FFFFFF"), HEAD, BOX
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 30


def cell(ws, r, c, v=None, font=NORMAL, fill=None, fmt=None):
    x = ws.cell(row=r, column=c, value=v)
    x.font, x.border, x.alignment = font, BOX, WRAP
    if fill:
        x.fill = fill
    if fmt:
        x.number_format = fmt
    return x


def colours(ws, rng, pairs):
    first = rng.split(":")[0]
    for text, col in pairs:
        ws.conditional_formatting.add(rng, FormulaRule(formula=[f'ISNUMBER(SEARCH("{text}",{first}))'], fill=PatternFill("solid", bgColor=col, fgColor=col)))


STATUS_COLOURS = [("Best case", "63BE7B"), ("Goal reached", "A9D08E"), ("Minimum reached", "D9EAD3"), ("Below minimum", "F4B6B6"), ("Not tested", "E7E6E6")]

# ================================================================================================ Targets
T = wb.active
T.title = "Targets"
T["A1"] = "Targets for the Tamil scribe"
T["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
T["A2"] = "Type each new result in 'Latest result'. Status works itself out. Lower or higher shows which direction is good."
T["A2"].font = Font(name=F, size=9, italic=True)
cols = ["No.", "Area", "What we measure", "What it means", "Good when", "Current flow (to 22 Oct)", "Proposed flow now", "Minimum", "Goal", "Best case",
        "Latest result (type here)", "Status", "Still to go", "Reach by week", "Reach by date", "How we measure it", "Who", "Notes", "By end of week 4"]
head(T, 4, cols, [5, 14, 34, 44, 9, 12, 12, 10, 10, 10, 13, 20, 10, 9, 12, 40, 12, 52, 48])
R = [  # area, what, meaning, good, old, now, min, goal, best, week, how, notes, fmt
    ("Speech to text", "OIWER (word errors, spelling differences allowed)", "Share of words that are wrong. A different but valid spelling is not counted as wrong.", "Lower", 47.2, 40.1, 33, 25, 20, 14,
     "Score each test visit against the hand-checked text, with the spelling list checked by the Tamil reader.",
     "Minimum is about three quarters of today's score, based on published results where training on in-domain recordings cut errors by about a quarter. Today's figure uses our own spelling list on 11 scripted recordings.", "0.0"),
    ("Speech to text", "Word error rate (WER)", "Share of words that are wrong. Any spelling difference counts as wrong.", "Lower", 49.5, 42.6, 39, 31, 26, 14,
     "Same test visits and hand-checked text.", "About 6 points above the OIWER.", "0.0"),
    ("Speech to text", "Character error rate (CER)", "Share of letters that are wrong.", "Lower", 31.1, 22.5, 23, 18, 15, 14,
     "Same test visits and hand-checked text.", "English words in English letters count as errors against Tamil-letter spellings, so this is a little high.", "0.0"),
    ("Speech to text", "Numbers kept in the note (%)", "Numbers said in the visit (doses, blood pressure, pulse) that appear in the note.", "Higher", 42, 51, 80, 90, 95, 5,
     "Re-run the 11 recordings and count numbers from the script found in the note.", "Goal and best case are our own. Via translation 86% were kept, direct Tamil 51%.", "0"),
    ("Speech to text", "Medicine, dose, number and 'no' answers right or flagged (%)", "Items that are either correct in the note or marked for the doctor to check.", "Higher", None, None, 95, 98, 99, 14,
     "Doctor checks a list of such items in the test visits.", "Our own target. Not measured yet.", "0.0"),
    ("Safety check", "False 'made-up dose' alarms on the 2 sample notes", "Times the safety check says a dose was invented when it was said.", "Lower", None, 2, 0, None, None, 4,
     "Run the two sample visits and count alarms.", "Cause: Tamil number words are not read as numbers.", "0"),
    ("Who is speaking", "Diarization error rate (DER): wrong speaker time", "Share of the recording where the wrong person, or nobody, is marked as speaking.", "Lower", None, None, 12, 10, 8, 8,
     "Compare with speaker times marked by hand on the test visits.", "Published results on doctor-patient audio: 7.8 to 12.2.", "0.0"),
    ("Who is speaking", "Wrong speaker time, ignoring 0.25 s at each turn change (DER 250 ms)", "Same as above, but the quarter second around each speaker change is not counted.", "Lower", None, None, None, None, None, 8,
     "Same hand-marked speaker times.", "No published figure. Set the numbers after the first test (task 0.8).", "0.0"),
    ("Who is speaking", "Average error per speaker (JER)", "Error counted for each speaker separately, so a quiet speaker counts as much as a talkative one.", "Lower", None, None, 20, 15, 12, 8,
     "Same hand-marked speaker times.", "Our own estimate.", "0.0"),
    ("Who is speaking", "BER", "Meaning to be confirmed with the team.", "Lower", None, None, None, None, None, 2,
     "To be decided.", "Needs a written meaning before a target is set (task 0.5).", "0.0"),
    ("Who is speaking", "Visits with the right number of speakers (%)", "Visits where the count of people found matches the people who spoke.", "Higher", 100, 90.9, 95, 97, 99, 8,
     "Count over the test visits.", "Current flow right in 11 of 11, new in 10 of 11 (one visit was split into 3).", "0.0"),
    ("Who is speaking", "Doctor and Patient labelled right (%)", "Turns given the correct Doctor or Patient label.", "Higher", None, None, 90, 95, 98, 5,
     "Compare with the labels written by hand for the test visits.", "Depends on re-recording the doctors' voices.", "0.0"),
    ("Notes", "Words shared with the doctor's note (ROUGE-1)", "How many single words our note shares with a note a doctor wrote.", "Higher", 0.457, 0.421, 0.42, 0.47, None, 8,
     "Doctor writes a note for each test visit; we score ours against it.", "Today's figures come from only 2 notes.", "0.000"),
    ("Notes", "Word pairs shared with the doctor's note (ROUGE-2)", "How many two-word pairs our note shares with the doctor's note.", "Higher", 0.185, 0.125, 0.18, 0.20, None, 8,
     "Same doctor-written notes.", "Today's figures come from only 2 notes.", "0.000"),
    ("Notes", "Longest matching run with the doctor's note (ROUGE-L)", "Length of the longest run of words in the same order in both notes.", "Higher", 0.262, 0.221, 0.38, 0.42, None, 8,
     "Same doctor-written notes.", "Today's figures come from only 2 notes in a different layout.", "0.000"),
    ("Notes", "Meaning match with the doctor's note (BERTScore)", "How close the two notes are in meaning.", "Higher", None, None, 0.68, 0.70, None, 8,
     "Same doctor-written notes. Fix the scoring settings first.", "Based on one published value (0.707).", "0.000"),
    ("Notes", "Letter match with the doctor's note (chrF)", "How close the two notes are in letters.", "Higher", 0.428, 0.421, None, None, None, 8,
     "Same doctor-written notes.", "We only record this one; no target.", "0.000"),
    ("Notes", "Statements in the note that the visit supports (%)", "Each statement is checked against what was said in the visit.", "Higher", None, None, 95, 98, None, 8,
     "Check every statement in the notes of the test visits; doctor reviews any that look wrong.", "No wrong dose or drug allowed.", "0.0"),
    ("Notes", "Visit facts that appear in the note (%)", "Facts that were said in the visit and are in the note.", "Higher", None, None, 85, 90, None, 8,
     "List the facts of each test visit and count those in the note.", "Our own target.", "0.0"),
    ("Notes", "Focus", "Meaning to be confirmed with the team.", "Higher", None, None, None, None, None, 1,
     "To be decided.", "Needs a written meaning before a target is set (task 0.5).", "0.0"),
    ("Notes", "Doctors who prefer our note to a human-written one (%)", "Share of comparisons where the doctor picks our note.", "Higher", None, None, 40, 48, 50, 18,
     "Doctor reads our note and a human-written note for 20 visits without knowing which is which.", "In a published test doctors chose a model's note 50% and the human one 48%.", "0"),
    ("Speed", "Time to finish a note (time taken divided by recording length)", "0.25 means a 10-minute visit takes 2.5 minutes.", "Lower", 0.193, 0.666, 0.35, 0.25, 0.20, 8,
     "Run the 11 recordings and add up the time of every step.", "Current flow 0.19; proposed flow today 0.67 because the note takes two thirds of the time.", "0.000"),
    ("Speed", "Same, leaving out the note step", "Time for everything except writing the note.", "Lower", 0.135, 0.210, None, None, None, None,
     "Same run.", "For information.", "0.000"),
]
WK4 = {0: None, 1: None, 2: None, 3: 3, 4: None, 5: 3, 6: 4, 7: 4, 8: 4, 9: 1, 10: 4, 11: 3, 12: 4, 13: 4, 14: 4, 15: 4, 16: 4, 17: 4, 18: 4, 19: 1, 20: None, 21: None, 22: None}
S4 = {0: "Pilot on about 5 hours: 8% better than the week 2 starting score (goal 15%). Minimum, Goal and Best case here are for the full 25-hour run after week 4.",
      1: "Measured in weeks 2 and 4; target is for after week 4.", 2: "Measured in weeks 2 and 4; target is for after week 4.",
      3: "80% or more by the end of week 3 (number converter).", 4: "Measured on the test set in week 4; target is for after week 4.",
      5: "0 by the end of week 2 or 3.", 6: "Measured in week 2; diarizer chosen in week 4.", 7: "Measured in week 2; numbers set from the result (task 2.3).",
      8: "Measured in week 2.", 9: "Meaning written in week 1.", 10: "Measured on the test set in week 2.", 11: "90% or more by the end of week 3, after voices are recorded again.",
      12: "Scored on the doctor-written notes in week 4.", 13: "Scored on the doctor-written notes in week 4.", 14: "Scored on the doctor-written notes in week 4.",
      15: "Scored on the doctor-written notes in week 4.", 16: "Scored on the doctor-written notes in week 4.", 17: "Measured in week 4; target 95.", 18: "Measured in week 4.",
      19: "Meaning written in week 1.", 20: "After week 4.", 21: "0.53 by the end of week 3 (shorter note); goal 0.40 (facts-first prototype). Minimum 0.35 after week 4.", 22: ""}
for _i, _w in WK4.items():
    R[_i] = R[_i][:9] + (_w,) + R[_i][10:]
for i, (area, what, mean, good, old, now, mn, goal, best, wk, how, note, fmt) in enumerate(R, start=5):
    cell(T, i, 1, i - 4); cell(T, i, 2, area); cell(T, i, 3, what, font=BOLD); cell(T, i, 4, mean); cell(T, i, 5, good)
    for c, v in ((6, old), (7, now), (8, mn), (9, goal), (10, best)):
        cell(T, i, c, v, font=BLUE, fmt=fmt)
    cell(T, i, 11, None, font=BLUE, fill=ENTER, fmt=fmt)
    val = f'IF(K{i}<>"",K{i},G{i})'
    cell(T, i, 12, (f'=IF(AND(K{i}="",G{i}=""),"Not tested yet",IF(H{i}="","No target yet",'
                    f'IF(E{i}="Lower",IF(AND(J{i}<>"",{val}<=J{i}),"Best case reached",IF(AND(I{i}<>"",{val}<=I{i}),"Goal reached",IF({val}<=H{i},"Minimum reached","Below minimum"))),'
                    f'IF(AND(J{i}<>"",{val}>=J{i}),"Best case reached",IF(AND(I{i}<>"",{val}>=I{i}),"Goal reached",IF({val}>=H{i},"Minimum reached","Below minimum")))))'
                    f'&IF(AND(K{i}="",G{i}<>""),IF(H{i}="",""," (today)"),""))'))
    cell(T, i, 13, f'=IF(OR(H{i}="",AND(K{i}="",G{i}="")),"",MAX(0,IF(E{i}="Lower",{val}-H{i},H{i}-{val})))', fmt=fmt)
    cell(T, i, 14, wk, font=BLUE); cell(T, i, 15, f'=IF(N{i}="","",Plan!$B$2+7*N{i}-1)', fmt="dd-mmm-yy")
    cell(T, i, 16, how); cell(T, i, 17, None, fill=ENTER); cell(T, i, 18, note); cell(T, i, 19, S4.get(i - 5, ""))
    T.row_dimensions[i].height = 62
last_t = 4 + len(R)
T.freeze_panes = "D5"
T.auto_filter.ref = f"A4:S{last_t}"
colours(T, f"L5:L{last_t}", STATUS_COLOURS)
T.cell(row=last_t + 2, column=1, value="Current flow and Proposed flow now come from the same 11 scripted recordings (23 Oct 2026). Blue numbers are typed in; change them only with a new result and add a line to the Log.").font = Font(name=F, size=9, italic=True)

# ================================================================================================ Plan
P = wb.create_sheet("Plan")
P["A1"] = "Plan"; P["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
P["A2"] = "Start date"; P["A2"].font = BOLD
c = P["B2"]; c.value = date(2026, 10, 26); c.number_format = "dd-mmm-yy"; c.fill = ENTER; c.font = BLUE; c.border = BOX
P["D2"] = "Change the start date and every date in this file moves."; P["D2"].font = Font(name=F, size=9, italic=True)
head(P, 4, ["No.", "Week", "Task", "Who", "From week", "To week", "Starts", "Ends", "Status", "Done when", "Needs first", "Notes"], [6, 11, 60, 14, 9, 9, 11, 11, 13, 56, 11, 46])
TASKS = [
    ("1.1", "Week 1", "Name the Tamil reader and the doctor for the four weeks", "Team lead", 1, 1, "Both named and free for weeks 1 to 4", "", ""),
    ("1.2", "Week 1", "Ask for access to the Tamil model (AI4Bharat) and the public Tamil dataset (IndicVoices)", "Engineer", 1, 1, "Access requested on day 1; received or chased", "", "Free. Waiting time not known."),
    ("1.3", "Week 1", "Check the licence of each model we use before clinical use (Flex has its own licence)", "Team lead", 1, 1, "A yes or no for each model, written down", "", ""),
    ("1.4", "Week 1", "Write the spelling rules for correct texts: Tamil words in Tamil, English medical words in English letters, numbers as digits", "Tamil reader", 1, 1, "One page agreed by the reader and the doctor", "", "Needed before anyone types a correct text."),
    ("1.5", "Week 1", "Write down what BER and Focus mean", "Team lead", 1, 1, "A written meaning for each", "", ""),
    ("1.6", "Week 1", "Start the test set: first 5 visits with correct text, speaker times and a note written by the doctor", "Tamil reader", 1, 1, "5 visits complete; a second person checks 1 in 10", "1.1, 1.4", ""),
    ("1.7", "Week 1", "Build the training environment and load the Tamil checkpoint; transcribe the 11 recordings with it", "Engineer", 1, 1, "Checkpoint loads and transcribes", "1.2", "If access is late, use the Qwen3-ASR option or work on the word list and number fixes meanwhile."),
    ("1.8", "Week 1", "Start collecting consented recordings", "Team lead", 1, 1, "Collection running; consent forms on file for every recording so far", "1.1", "Stored on an encrypted disk; names removed."),
    ("2.1", "Week 2", "Finish the test set: 8 to 10 visits (about 2 hours)", "Tamil reader", 2, 2, "Every item exists for every visit", "1.6", "If time is short, stay at 5 visits and say so."),
    ("2.2", "Week 2", "Score the current and proposed flow on the test set and enter the results in Targets", "Engineer", 2, 2, "'Latest result' filled for every row that can be measured", "2.1", "This is the real starting score: re-run the existing scoring scripts on the real-visit test set."),
    ("2.3", "Week 2", "Set the blank targets (DER 250 ms, BER, Focus) and re-check the week 4 targets against the starting scores", "Team lead", 2, 2, "No blank Minimum cells left; changes written in the Log", "1.5, 2.2", ""),
    ("2.4", "Week 2", "Turn Tamil number words into digits after speech to text (Normalisation)", "Engineer", 2, 2, "At least 80% of numbers reach the note (51% today)", "", "Biggest safety gap."),
    ("2.5", "Week 2", "Make the safety check read number words", "Engineer", 2, 2, "No false 'made-up dose' alarms on the 2 sample notes (2 today)", "2.4", ""),
    ("2.6", "Week 2", "Record the doctors' voices again", "Engineer", 2, 2, "New voice prints stored for every doctor in the test set", "", "Voice prints made before 17 Oct are ignored."),
    ("2.7", "Week 2", "Test that we can train the Tamil model on our own card: one hour of training", "Engineer", 2, 2, "One run finishes; memory and speed written down", "1.7", "Decides whether a rented GPU is needed."),
    ("2.8", "Week 2", "Find why note drafting is about 2 times slower than in the earlier run", "Engineer", 2, 2, "Cause written in the Log", "", ""),
    ("2.10", "Week 2", "Reach 5 hours of consented recordings", "Team lead", 2, 2, "5 hours recorded, with consent forms", "1.8", "If under 5 hours, say so; the pilot result is then only a direction."),
    ("2.9", "Week 2", "Week 2 check", "Team lead", 2, 2, "Starting scores filled; numbers kept 80% or more; no false alarms; training test finished", "2.2 to 2.8, 2.10", "If it fails, fix before starting the pilot."),
    ("3.1", "Week 3", "Tamil reader corrects the computer's draft texts for about 5 hours of recordings; a second reader checks 1 in 10", "Tamil reader", 2, 3, "About 5 hours corrected; the two readers differ on under 5% of characters", "1.4, 1.8", "Measure reader hours per audio hour."),
    ("3.2", "Week 3", "First pilot fine-tune: 5 hours of our recordings plus about 25% public Tamil", "Engineer", 3, 3, "Run finished; OIWER 8% or more better than the starting score on the test set", "2.7, 3.1", "If under 8%, check labels and spelling rules before collecting more."),
    ("3.3", "Week 3", "Re-test Doctor and Patient labels with the new voice prints", "Engineer", 3, 3, "Doctor and Patient labels right 90% or more", "2.6", ""),
    ("3.4", "Week 3", "Use the shorter note format (no Tamil copied, short bullets)", "Engineer", 3, 3, "Note time down 18% or more with no fewer facts found", "", "Already tested once: 18 to 29%."),
    ("3.5", "Week 3", "Week 3 check", "Team lead", 3, 3, "Pilot gain known; labels 90% or more; note time down", "3.2 to 3.4", ""),
    ("4.1", "Week 4", "Facts-first note prototype: the model lists the facts, code writes the note", "Engineer", 3, 4, "RTF 0.40 or less in the prototype, facts found not lower", "2.4", "Estimate: 60 to 70% less to generate."),
    ("4.2", "Week 4", "Score everything on the test set with the pilot model", "Engineer", 4, 4, "Every measurable row in Targets updated", "3.2", ""),
    ("4.3", "Week 4", "Reader reviews the pilot's mistakes", "Tamil reader", 4, 4, "A list of the main error types", "3.2", ""),
    ("4.4", "Week 4", "Choose the diarizer (Nemotron 3 or pyannote)", "Engineer", 4, 4, "Chosen on the test set, with DER measured", "2.2", ""),
    ("4.5", "Week 4", "Re-tune the English/Tamil rule (Language ID) on the test set", "Engineer", 4, 4, "OIWER not worse than 40.1", "2.1", "The 70% rule was tuned on the same 11 recordings."),
    ("4.6", "Week 4", "Measure speed (RTF) of every step", "Engineer", 4, 4, "RTF 0.53 or less (goal 0.40)", "3.4, 4.1", ""),
    ("4.7", "Week 4", "Doctor reviews 10 notes", "Doctor", 4, 4, "No wrong dose or drug found; supported statements 95% or more", "4.2", ""),
    ("4.8", "Week 4", "Write the decision paper: results, reader hours per audio hour, plan and budget for 25 hours", "Team lead", 4, 4, "Paper written", "4.2 to 4.7", ""),
    ("4.9", "Week 4", "Week 4 decision: scale up, fix the data, or stop", "Team lead", 4, 4, "Decision recorded in the Log", "4.8", ""),
    ("5.1", "After week 4", "Train on about 25 hours of corrected recordings; repeat with 5, 10 and 25 hours", "Engineer", 5, 12, "OIWER 33 or less (goal 25)", "4.9", "Only if the week 4 decision is to scale up."),
    ("5.2", "After week 4", "Score competitors on the test set with the same scoring", "Engineer", 13, 16, "Within 5 points of the best competitor", "5.1", "Needs approval for sending audio out; free engines first."),
    ("5.3", "After week 4", "Second training round on the hardest visits", "Engineer", 17, 24, "Medicine, dose, number items right 99%; labels 98%", "5.2", ""),
]
n0 = 5
for i, (no, ph, task, who, w1, w2, done, dep, note) in enumerate(TASKS, start=n0):
    cell(P, i, 1, no); cell(P, i, 2, ph); cell(P, i, 3, task); cell(P, i, 4, who, fill=ENTER)
    cell(P, i, 5, w1, font=BLUE); cell(P, i, 6, w2, font=BLUE)
    cell(P, i, 7, f"=$B$2+7*(E{i}-1)", fmt="dd-mmm-yy"); cell(P, i, 8, f"=$B$2+7*F{i}-1", fmt="dd-mmm-yy")
    cell(P, i, 9, "Not started", font=BLUE, fill=ENTER); cell(P, i, 10, done); cell(P, i, 11, dep); cell(P, i, 12, note)
    P.row_dimensions[i].height = 42
n1 = n0 + len(TASKS) - 1
dv = DataValidation(type="list", formula1='"Not started,Doing,Stuck,Done"', allow_blank=False)
P.add_data_validation(dv); dv.add(f"I{n0}:I{n1}")
for text, col in (("Done", "A9D08E"), ("Doing", "FFE699"), ("Stuck", "F4B6B6")):
    P.conditional_formatting.add(f"I{n0}:I{n1}", FormulaRule(formula=[f'I{n0}="{text}"'], fill=PatternFill("solid", bgColor=col, fgColor=col)))
P.freeze_panes = "D5"
P.auto_filter.ref = f"A4:L{n1}"

# ================================================================================================ Resources
S = wb.create_sheet("Resources")
S["A1"] = "What we need and when"; S["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
S["A2"] = "No prices are assumed. 'Quote needed' means the price has to be asked for."; S["A2"].font = Font(name=F, size=9, italic=True)
head(S, 4, ["No.", "What", "What for", "Needed from week", "Needed by", "Really needed?", "How much (estimate)", "Cheaper or other way", "Cost", "Status", "Who", "Notes"], [5, 24, 44, 10, 11, 14, 34, 52, 30, 14, 12, 36])
RES = [
    ("Tamil reader", "Correct the test set texts, then about 5 hours of training audio", 1, "Yes", "About 20 to 40 hours over weeks 1 to 3",
     "The computer writes a draft first and the reader corrects it. Free tools: Label Studio, ELAN. A second reader only checks 1 in 10.", "Staff time, or a transcription company (quote needed)", "Real hours per audio hour will be measured in week 3."),
    ("Doctor", "Write or approve 8 to 10 notes; review 10 notes in week 4", 1, "Yes", "About 1 day in weeks 1 to 2, half a day in week 4", "AI draft notes that the doctor only corrects.", "Staff time", ""),
    ("Engineer", "Fixes, training pilot, tests", 1, "Yes", "One person full time for 4 weeks", "None.", "Staff time", ""),
    ("Access approvals", "The Tamil model and the public Tamil dataset need approval", 1, "Yes", "About 1 hour to ask; waiting time not known", "None.", "Free", "Ask on day 1."),
    ("Licence check", "Make sure each model's terms allow clinical use", 1, "Yes", "A few hours", "None. Reading the licences is free; outside legal advice is paid.", "Staff time; legal fees if outsourced (quote needed)", "Read the Flex licence first."),
    ("Recordings with patient consent", "Test set and pilot training data", 1, "Yes", "About 5 hours by the end of week 2 (pilot)", "Public Tamil data is free but cannot replace our own.", "Public data free; ours is staff time", "If under 5 hours, the pilot result is only a direction."),
    ("GPU computer", "Pilot training of the Tamil model (the flow already runs on our card)", 2, "Only if our card is too small", "Our card should be enough; the one-hour test in week 2 will show", "Rent a cloud GPU only if our card falls short.", "Our card: nothing extra. Cloud: price per hour (quote needed)", "Do not rent anything before task 2.7 is done."),
    ("Competitor systems", "Score them on our own visits", 5, "Not in the 4 weeks", "Only if scale-up is approved", "Use the published scoreboard until then. Test free open-source engines first.", "Pay per use (quote needed); patient audio needs approval first", "After week 4."),
    ("Software", "Training toolkit, local AI runner, scoring tools, annotation tool", 1, "Yes", "None", "None needed.", "Free (open source)", ""),
]
for i, (what, why, wk, need, amount, alt, cost, note) in enumerate(RES, start=5):
    cell(S, i, 1, i - 4); cell(S, i, 2, what, font=BOLD); cell(S, i, 3, why); cell(S, i, 4, wk, font=BLUE)
    cell(S, i, 5, f"=Plan!$B$2+7*(D{i}-1)", fmt="dd-mmm-yy"); cell(S, i, 6, need, font=BLUE); cell(S, i, 7, amount); cell(S, i, 8, alt); cell(S, i, 9, cost)
    cell(S, i, 10, "Not asked yet", font=BLUE, fill=ENTER); cell(S, i, 11, None, fill=ENTER); cell(S, i, 12, note)
    S.row_dimensions[i].height = 62
rl = 4 + len(RES)
dv2 = DataValidation(type="list", formula1='"Not asked yet,Asked,Have it,Not needed"', allow_blank=False)
S.add_data_validation(dv2); dv2.add(f"J5:J{rl}")
for text, col in (("Have it", "A9D08E"), ("Asked", "FFE699"), ("Not needed", "E7E6E6")):
    S.conditional_formatting.add(f"J5:J{rl}", FormulaRule(formula=[f'J5="{text}"'], fill=PatternFill("solid", bgColor=col, fgColor=col)))
S.freeze_panes = "C5"

# ================================================================================================ Competitors
C = wb.create_sheet("Competitors")
C["A1"] = "Public Tamil scoreboard (Voice of India, arXiv 2604.19151)"; C["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
C["A2"] = "Scored on general phone calls, not clinic visits, so this is a guide only. Lower is better."; C["A2"].font = Font(name=F, size=9, italic=True)
head(C, 4, ["System", "Kind", "Tamil score", "", "Where we stand", "Score", "Systems we beat (of 14)"], [34, 16, 12, 3, 34, 10, 20])
SC = [("Sarvam Audio", "Paid", 14.2), ("Saarika 2.5", "Paid", 14.9), ("Gemini 3 Pro", "Paid", 15.7), ("Amazon Transcribe", "Paid", 19.3), ("Gemini 3 Flash", "Paid", 19.9),
      ("Indic Conformer (the engine we use for Tamil)", "Free", 19.9), ("ElevenLabs Scribe v2", "Paid", 20.4), ("Microsoft Speech-to-Text", "Paid", 28.0), ("OmniASR LLM 7B", "Free", 43.1),
      ("OmniASR LLM 1B", "Free", 49.0), ("GPT-4o Mini Transcribe", "Paid", 51.9), ("AssemblyAI Universal", "Paid", 57.4), ("GPT-4o Transcribe", "Paid", 64.2), ("Deepgram Nova 3", "Paid", 67.8)]
for i, (a, b, s) in enumerate(SC, start=5):
    cell(C, i, 1, a); cell(C, i, 2, b); cell(C, i, 3, s, font=BLUE, fmt="0.0")
for i, (nm, f) in enumerate([("Our proposed flow today", "=Targets!G5"), ("Our minimum", "=Targets!H5"), ("Our goal", "=Targets!I5"), ("Our best case", "=Targets!J5"),
                             ("Our latest result", '=IF(Targets!K5="","",Targets!K5)')], start=5):
    cell(C, i, 5, nm, font=BOLD); cell(C, i, 6, f, fmt="0.0"); cell(C, i, 7, f'=IF(F{i}="","",COUNTIF($C$5:$C$18,">"&F{i}))')
C["E11"] = "A score of 20 beats 8 of the 14: the 8 listed above it that score higher (worse)."
C["E11"].font = Font(name=F, size=9, italic=True); C["E11"].alignment = WRAP
C.merge_cells("E11:G13")

# ================================================================================================ Log
L = wb.create_sheet("Log")
L["A1"] = "What we did and what changed"; L["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
head(L, 3, ["Date", "Area", "What we did", "What we found", "File"], [11, 16, 66, 66, 40])
LOG = [
    ("Speech", "Ran the current flow and the proposed flow on 11 recordings (35 minutes)", "Proposed flow has fewer word mistakes on every recording (47.2 down to 40.1)", "flow_v2/output/frozen_vs_old.json"),
    ("Speech", "Tried noise removal (DeepFilterNet) on 9 recordings", "It made errors worse on 7 of 9, so it stays off", "flow_v2/output/dn_records3_wer.json"),
    ("Speech", "Tried a Tamil-only speech model (Whisper-Tamil)", "Fast, but worse than both flows and unusable for English", "flow_v2/output/whisper_ta/"),
    ("Speech", "Tested sending only English-looking turns to the new engine", "The old language guess mislabels some English turns; deciding by the engine's own text works", "flow_v2/output/routing_eval.json"),
    ("Who is speaking", "Compared the old and new speaker models without hand-marked times", "Similar accuracy on our check; new is about 16 times faster; right count in 10 of 11 against 11 of 11", "flow_v2/output/diar_attribution.json"),
    ("Notes", "Compared three note prompts with the larger note model", "Meeting-style prompt worst, clinical prompt most complete, strict prompt chosen for safety", "flow_v2/NOTES_COMPARISON.md"),
    ("Notes", "Tested whether the note needs the English translation step", "Not on clean text; on real speech output numbers and medical terms are kept better via translation", "flow_v2/output/notes_input_test/scores.json"),
    ("Speed", "Timed every step of the proposed flow", "Whole flow 0.67 (old 0.19); the note is 68.5% of the time", "flow_v2/output/final_pipeline/PIPELINE_TIMING_REPORT.md"),
    ("Speed", "Tested shorter notes and other note models", "Shorter notes save 18 to 29%; smaller models are faster but much worse", "flow_v2/output/note_speed_test/"),
    ("Targets", "Looked up published results to set targets", "Competitor scores, training gains and note scores written into Targets", "flow_v2/TARGETS_v1.md, TARGETS_ACHIEVABLE.md"),
    ("Plan", "Fixed the shape of the proposed flow and listed six fixes inside it", "Numbers, safety check, voice prints, note speed, speaker model choice, language rule", "flow_v2/FLOW_V1_FROZEN.md"),
    ("Correction", "Fixed a mix-up in our own notes", "The published training gain was from a different model (Qwen3-ASR), not IndicConformer", "flow_v2/TARGETS_*.md"),
]
for i, (area, what, found, f) in enumerate(LOG, start=4):
    cell(L, i, 1, date(2026, 10, 23), font=BLUE, fmt="dd-mmm-yy"); cell(L, i, 2, area); cell(L, i, 3, what); cell(L, i, 4, found); cell(L, i, 5, f)
    L.row_dimensions[i].height = 34
_r = 4 + len(LOG)
cell(L, _r, 1, date(2026, 10, 26), font=BLUE, fmt="dd-mmm-yy"); cell(L, _r, 2, "Plan"); cell(L, _r, 3, "Reset the plan to four weeks (26 Oct to 20 Nov); one set of flow, step and score names used in both decks and here")
cell(L, _r, 4, "Fine-tuning is now a 5-hour pilot with a week 4 decision; the 25-hour run, competitor comparison and second round sit under After week 4"); cell(L, _r, 5, "Tamil_Clinical_Scribe_Detailed_Review_2026-10-26.pptx, Tamil_Clinical_Scribe_Manager_Brief_2026-10-26.pptx")
L.row_dimensions[_r].height = 34
LOG = LOG + [None]
for i in range(4 + len(LOG), 4 + len(LOG) + 12):
    for c_ in range(1, 6):
        cell(L, i, c_, None, fill=ENTER, fmt="dd-mmm-yy" if c_ == 1 else None)
L.freeze_panes = "A4"

# ================================================================================================ Summary (first sheet)
M = wb.create_sheet("Summary", 0)
M["A1"] = "Tamil scribe: where we are"; M["A1"].font = Font(name=F, size=16, bold=True, color=NAVY)
M["A2"] = "Everything on this sheet is worked out from the other sheets."; M["A2"].font = Font(name=F, size=9, italic=True)
head(M, 4, ["Week", "Dates", "Tasks", "Done", "Doing", "Stuck", "Done so far"], [46, 11, 10, 9, 9, 22, 12])
PH = [("Week 1", "26 to 30 Oct", "Prepare"), ("Week 2", "2 to 6 Nov", "Starting scores and fixes"), ("Week 3", "9 to 13 Nov", "Pilot training"), ("Week 4", "16 to 20 Nov", "Evaluate and decide"), ("After week 4", "from 23 Nov", "Only if the week 4 decision is to scale up")]
for i, (ph, wk, nm) in enumerate(PH, start=5):
    cell(M, i, 1, f"{ph}: {nm}", font=BOLD); cell(M, i, 2, wk)
    k = f'"{ph}"'
    cell(M, i, 3, f"=COUNTIF(Plan!$B${n0}:$B${n1},{k})")
    for col, st in ((4, "Done"), (5, "Doing"), (6, "Stuck")):
        cell(M, i, col, f'=COUNTIFS(Plan!$B${n0}:$B${n1},{k},Plan!$I${n0}:$I${n1},"{st}")')
    cell(M, i, 7, f'=IF(C{i}=0,"",D{i}/C{i})', fmt="0%")
head(M, 11, ["Key numbers", "Now", "Minimum", "Goal", "Latest", "Status", "Current flow"], [46, 11, 10, 9, 9, 22, 12])
KEY = [("OIWER (lower is better)", 5), ("Time to finish a note (lower is faster)", 26), ("Visits with the right number of speakers (%)", 15),
       ("Statements in the note that the visit supports (%)", 22), ("Words shared with the doctor's note (ROUGE-1)", 17)]
for i, (nm, tr) in enumerate(KEY, start=12):
    fmt = R[tr - 5][12]
    cell(M, i, 1, nm, font=BOLD)
    cell(M, i, 2, f'=IF(Targets!G{tr}="","",Targets!G{tr})', fmt=fmt); cell(M, i, 3, f'=IF(Targets!H{tr}="","",Targets!H{tr})', fmt=fmt)
    cell(M, i, 4, f'=IF(Targets!I{tr}="","",Targets!I{tr})', fmt=fmt); cell(M, i, 5, f'=IF(Targets!K{tr}="","",Targets!K{tr})', fmt=fmt)
    cell(M, i, 6, f"=Targets!L{tr}"); cell(M, i, 7, f'=IF(Targets!F{tr}="","",Targets!F{tr})', fmt=fmt)
colours(M, "F12:F16", STATUS_COLOURS)

for sh in wb.worksheets:
    for row in sh.iter_rows():
        for c_ in row:
            if c_.font is None or c_.font.name != F:
                c_.font = Font(name=F, size=10, bold=c_.font.bold if c_.font else False)
wb.calculation.fullCalcOnLoad = True
wb.save(HERE / "Scribe_Tracker_v3.xlsx")
print("saved", len(R), "targets,", len(TASKS), "tasks,", len(RES), "resources")
