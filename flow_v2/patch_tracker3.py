"""Generates build_tracker3.py from build_tracker2.py: four-week plan, one naming set. Run once with any Python 3."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
t = (HERE / "build_tracker2.py").read_text(encoding="utf-8")

# ---- 1. plan and resources: replace blocks wholesale
a = t.index("TASKS = ["); b = t.index("n0 = 5")
TASKS = '''TASKS = [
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
'''
t = t[:a] + TASKS + t[b:]

a = t.index("RES = ["); b = t.index("for i, (what, why, wk, need, amount, alt, cost, note) in enumerate(RES")
RES = '''RES = [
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
'''
t = t[:a] + RES + t[b:]

# ---- 2. targets: week 4 column and reach-by weeks
t = t.replace('"Reach by week", "Reach by date", "How we measure it", "Who", "Notes"]', '"Reach by week", "Reach by date", "How we measure it", "Who", "Notes", "By end of week 4"]')
t = t.replace("[5, 14, 34, 44, 9, 12, 12, 10, 10, 10, 13, 20, 10, 9, 12, 40, 12, 52])", "[5, 14, 34, 44, 9, 12, 12, 10, 10, 10, 13, 20, 10, 9, 12, 40, 12, 52, 48])")
PRE = '''WK4 = {0: None, 1: None, 2: None, 3: 3, 4: None, 5: 3, 6: 4, 7: 4, 8: 4, 9: 1, 10: 4, 11: 3, 12: 4, 13: 4, 14: 4, 15: 4, 16: 4, 17: 4, 18: 4, 19: 1, 20: None, 21: None, 22: None}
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
'''
marker = "for i, (area, what, mean, good, old, now, mn, goal, best, wk, how, note, fmt) in enumerate(R, start=5):"
t = t.replace(marker, PRE + marker)
t = t.replace("cell(T, i, 16, how); cell(T, i, 17, None, fill=ENTER); cell(T, i, 18, note)", 'cell(T, i, 16, how); cell(T, i, 17, None, fill=ENTER); cell(T, i, 18, note); cell(T, i, 19, S4.get(i - 5, ""))')
t = t.replace('T.auto_filter.ref = f"A4:R{last_t}"', 'T.auto_filter.ref = f"A4:S{last_t}"')

# ---- 3. summary weeks
a = t.index("PH = [("); b = t.index("for i, (ph, wk, nm) in enumerate(PH")
t = t[:a] + 'PH = [("Week 1", "26 to 30 Oct", "Prepare"), ("Week 2", "2 to 6 Nov", "Starting scores and fixes"), ("Week 3", "9 to 13 Nov", "Pilot training"), ("Week 4", "16 to 20 Nov", "Evaluate and decide"), ("After week 4", "from 23 Nov", "Only if the week 4 decision is to scale up")]\n' + t[b:]
t = t.replace('head(M, 4, ["Phase", "Weeks"', 'head(M, 4, ["Week", "Dates"')
t = t.replace('["No.", "Phase", "Task", "Who"', '["No.", "Week", "Task", "Who"')

# ---- 4. log: add the 26 Oct entry
t = t.replace("for i in range(4 + len(LOG), 4 + len(LOG) + 12):", '''_r = 4 + len(LOG)
cell(L, _r, 1, date(2026, 10, 26), font=BLUE, fmt="dd-mmm-yy"); cell(L, _r, 2, "Plan"); cell(L, _r, 3, "Reset the plan to four weeks (26 Oct to 20 Nov); one set of flow, step and score names used in both decks and here")
cell(L, _r, 4, "Fine-tuning is now a 5-hour pilot with a week 4 decision; the 25-hour run, competitor comparison and second round sit under After week 4"); cell(L, _r, 5, "Tamil_Clinical_Scribe_Detailed_Review_2026-10-26.pptx, Tamil_Clinical_Scribe_Manager_Brief_2026-10-26.pptx")
L.row_dimensions[_r].height = 34
LOG = LOG + [None]
for i in range(4 + len(LOG), 4 + len(LOG) + 12):''')

# ---- 5. naming
for old, new in (("Old flow (to 22 Oct)", "Current flow (to 22 Oct)"), ("New flow now", "Proposed flow now"), ("Old flow", "Current flow"), ("old flow", "current flow"),
                 ("New flow", "Proposed flow"), ("new flow", "proposed flow"), ("Word mistake score (OIWER)", "OIWER (word errors, spelling differences allowed)"),
                 ("Word mistake score (lower is better)", "OIWER (lower is better)"), ("Word mistake score", "OIWER"), ("word mistake score", "OIWER"),
                 ("Wrong speaker time (DER)", "Diarization error rate (DER): wrong speaker time"), ("Scribe_Tracker_v2.xlsx", "Scribe_Tracker_v3.xlsx")):
    t = t.replace(old, new)
t = t.replace('wb.save(HERE / "Scribe_Tracker_v2.xlsx")', 'wb.save(HERE / "Scribe_Tracker_v3.xlsx")')
t = t.replace("Builds Scribe_Tracker.xlsx (plain-words version).", "Builds Scribe_Tracker_v3.xlsx (four-week plan, one naming set).")
(HERE / "build_tracker3.py").write_text(t, encoding="utf-8")
print("build_tracker3.py written")
