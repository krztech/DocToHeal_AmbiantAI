"""Builds SUMMARY_FOR_TEAM.md and SUMMARY_FOR_TEAM.docx from one content list.  Run with flow_v2/.venv_docs."""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

HERE = Path(__file__).resolve().parent

C = []   # content blocks: (kind, payload)
h1 = lambda t: C.append(("h1", t))
h2 = lambda t: C.append(("h2", t))
p = lambda t: C.append(("p", t))
b = lambda items: C.append(("ul", items))
n = lambda items: C.append(("ol", items))
t = lambda head, rows, widths=None: C.append(("table", (head, rows, widths)))

C.append(("title", "Tamil Clinical Scribe: where we stand and the way forward"))
C.append(("sub", "23 October 2026. Plain-language summary for the team."))

h1("1. The short version")
b(["We built a new flow and tested it on 11 recordings. It makes fewer speech mistakes than the old flow on every one of them.",
   "It is slower today. We know why, and there is a step-by-step plan to fix it.",
   "It does not meet our targets yet. We have set targets for each phase, and each target comes with a method and a pass or fail check.",
   "To match or beat competitors we still need three things: correct texts written by a Tamil reader, notes written by a doctor, and about 25 hours of our own recordings."])

h1("2. How it worked until yesterday (the old flow)")
n(["Find who is speaking.", "Find the doctor's voice.", "Guess the language of each turn.",
   "Turn speech into text (one engine for Tamil, another for English).",
   "Put English words back where they were written in Tamil letters.", "Translate everything into English.",
   "Write the note with a smaller AI model.", "The doctor reviews the note."])
p("What went wrong: translation sometimes changed the meaning (in one test, \"any phlegm?\" became \"is it cold?\"). The language guess was sometimes wrong, so English speech came out in Tamil letters. Every extra step passed its mistakes on to the next. Speed was good.")

h1("3. The new flow, with the target for each step")
p("Lower is better for the \"word-mistake score\" (it counts real mistakes only, not valid spelling differences). \"Speed\" means processing time divided by recording length: 0.25 means a 10-minute visit is ready in 2.5 minutes.")
t(["Step", "What it does", "Our target"],
  [["1. Find who is speaking", "Marks each person's turns (a faster, newer model).", "Wrong speaker time 12% or less (aim 8 to 10%). Speakers counted correctly in 95% or more of visits."],
   ["2. Know who is the doctor", "Matches a stored voice print and labels Doctor and Patient.", "Right label 90% or more (aim 95%)."],
   ["3. Listen to every turn", "One engine writes every turn; English words stay in English letters.", "Part of step 4's score."],
   ["4. Pick the right text", "English turns keep that text; Tamil turns use the Tamil engine.", "Word-mistake score 33 or less, then 25. Medicine names, doses and numbers right or flagged: 95% or more."],
   ["5. Write the note", "A larger AI model writes it from the transcript. Only what was said, no outside advice.", "Overlap with a doctor-written note (ROUGE-1) 0.42 or more. Every statement supported by the visit: 95% or more."],
   ["6. Safety check", "Flags any number or dose that nobody said.", "No false alarms. Every flag is shown to the doctor."],
   ["7. Doctor reviews", "Final approval stays with the doctor.", "Review time 60 seconds or less (existing target)."],
   ["Whole flow speed", "", "0.35 or less first, then 0.25 or less. Old flow 0.19. New flow today 0.67."]],
  [1.6, 2.7, 2.7])
p("The flow shape is frozen. Step by step, only the known defects (section 5) are still being fixed.")

h1("4. How the new flow helps")
t(["What we measured", "Old flow", "New flow"],
  [["Word-mistake score, all 11 recordings", "47.2", "40.1 (better on all 11)"],
   ["English parts of the visits", "28.7", "16.2"],
   ["Wrong characters in the text", "31%", "22.5%"],
   ["Medicine names found in the note", "50%", "83%"],
   ["Numbers in the note that nobody said", "7", "2"],
   ["Time to find who speaks (35 minutes of audio)", "about 56 seconds", "4.5 seconds"],
   ["Translation step", "yes, adds mistakes", "removed"],
   ["Speed (lower is faster)", "0.19", "0.67, slower; plan below"]],
  [3.2, 1.6, 2.2])
p("Not better yet: speed, and numbers such as blood pressure, which are lost until the number fix is done. These are recorded as defects with a pass or fail check each.")

h1("5. Targets by phase")
p("A phase is passed only when every target in its row is met on our own test set. If a check fails we stop and fix before moving on.")
t(["Phase and time", "What we aim for", "How we get there"],
  [["Phase 0. Measure\nWeeks 1 to 2", "A test set of 8 to 10 visits with correct text, speaker times and doctor-written notes. The real starting scores written down.", "Tamil reader and doctor assigned; spelling rules agreed."],
   ["Phase 1. Fix and speed up (no new training)\nWeeks 2 to 8", "Numbers reaching the note: 80% or more (now 51%). False dose alarms: 0 (now 2). Doctor and Patient labels 90% or more. Speakers counted right 95% or more. Wrong speaker time 12% or less. Word-mistake score no worse than 40. Speed 0.35, then 0.25. Notes: overlap 0.42 or more, 95% supported.", "A converter for Tamil number words; fix the safety check; record doctors' voices again; shorter note format; facts-first notes; cheaper language choice; faster decoding. Only the shorter note format is measured so far (18 to 29% less time)."],
   ["Phase 2. Train on our own recordings\nWeeks 5 to 14", "Word-mistake score 33 or less (aim 25). Wrong characters 23% or less (aim 18%). Medicine, dose and number items 95% or more (aim 98%).", "About 25 hours of consented visits, corrected by a Tamil reader, used to train the Tamil engine. Early check after 5 hours: it must improve by at least 8%."],
   ["Phase 3. Compare with competitors\nWeeks 14 to 18", "Score 25 or less and within 5 points of the best competitor, measured on our recordings. Wrong speaker time 10% or less. Notes overlap 0.47 / 0.20 / 0.42. 98% supported.", "Run at least two competitors on the same test set. A doctor reviews 20 notes."],
   ["Phase 4. Win where it matters\nAfter week 18", "Medicine, dose and number items 99% or more. Doctor and Patient labels 98% or more. Clinical speech score 20 or less.", "A second round of training on the hardest visits; more data."]],
  [1.8, 3.1, 2.1])

h1("6. How we will match or beat competitors")
b(["The public Tamil scoreboard (14 systems, general phone calls) runs from 14.2 (best) to 67.8. The free engine under our Tamil step scores 19.9. Lower is better.",
   "On that scale our Phase 2 target of 33 is ahead of 6 of the 14 systems, 25 is ahead of 7, and 20 is ahead of 8. It is a different test from ours, so this is only a guide.",
   "Phase 3 is the fair comparison: competitors and our flow on the same recordings, scored the same way.",
   "Where we can honestly win: medicine and dose accuracy, doctor and patient labels, and privacy (audio and notes stay on our machines).",
   "Where we should not promise: beating the best general systems on general Tamil. That would need much more data than we plan to collect."])

h1("7. What we need, when, and the cost")
t(["Need", "For what", "When", "Effort (estimate)", "Cheaper or other option", "Cost"],
  [["Tamil reader", "Correct the texts of the test set, then the training recordings", "Test set: weeks 1 to 2. Training data: weeks 4 to 10", "4 to 20 hours for the test set; 50 to 100 hours for 25 hours of audio", "The computer writes a draft first (already planned). Free tools: Label Studio, ELAN", "Internal time, or a transcription vendor (needs a quote)"],
   ["Doctor", "Write or approve 8 to 10 reference notes; review 20 notes before release", "Weeks 1 to 2, week 8, weeks 16 to 18", "About 1 day, then half a day, then half a day", "An AI draft that the doctor only corrects", "Internal time"],
   ["Engineer", "All fixes, training and tests", "Weeks 1 to 18", "About one person full time", "Cut Phase 4 to shorten", "Internal time"],
   ["Recordings with patient consent", "Training data and test data", "From week 3; first 5 hours by week 5", "20 to 25 hours", "Free public Tamil data helps only a little (about 6% in a published Hindi study); not a substitute", "Public data free; ours internal"],
   ["GPU computer", "Training the Tamil engine", "Weeks 5 to 12", "Our card is expected to be enough (to be confirmed in week 2 to 3)", "Rent a cloud GPU if it is not", "Our own card: none. Cloud: per hour (needs a quote)"],
   ["Access approvals", "The Tamil model and the public Tamil dataset are gated", "Request in week 1", "About 1 hour", "None", "Free"],
   ["Licence check", "Confirm the model terms allow commercial clinical use (one model has its own licence)", "Weeks 1 to 2", "A few hours", "None", "Internal, or legal fees (needs a quote)"],
   ["Competitor systems", "Phase 3 comparison", "Weeks 14 to 16", "Audio hours times the vendor's price", "Use the published scoreboard until a budget is agreed; test free open-source engines first", "Pay per use (needs a quote); patient-audio privacy approval needed"],
   ["Software", "Training toolkit, local AI runner, scoring tools", "As needed", "None", "None", "Free (open source)"]],
  [1.0, 1.4, 1.1, 1.2, 1.5, 1.0])
p("Only three items are needed immediately: the Tamil reader, the doctor and the access requests. The competitor systems and any cloud computer can wait until their phase, and may not be needed at all.")

h1("8. Next two weeks")
n(["Assign the Tamil reader and the doctor.", "Request access to the Tamil model and the public Tamil dataset.",
   "Run the licence check.", "Build the Tamil number converter and fix the safety check.",
   "Record the doctors' voices again and re-test who-is-the-doctor.", "Start the test set."])

h1("9. Limits of what we know")
b(["All tests so far used 11 scripted recordings, not real consultations.",
   "No hand-checked texts or speaker times exist yet, so some scores are estimates from our own spelling lists.",
   "Reference notes exist for 2 recordings only.",
   "Speed fixes beyond the shorter note format are estimates until tested.",
   "The training plan uses published results from Hindi; Tamil may gain less."])

# ---------------------------------------------------------------- render markdown
md = []
for k, v in C:
    if k == "title": md += [f"# {v}", ""]
    elif k == "sub": md += [f"_{v}_", ""]
    elif k == "h1": md += [f"## {v}", ""]
    elif k == "p": md += [v, ""]
    elif k == "ul": md += [f"- {x}" for x in v] + [""]
    elif k == "ol": md += [f"{i}. {x}" for i, x in enumerate(v, 1)] + [""]
    elif k == "table":
        head, rows, _ = v
        md += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        md += ["| " + " | ".join(c.replace("\n", "<br>") for c in r) + " |" for r in rows] + [""]
(HERE / "SUMMARY_FOR_TEAM.md").write_text("\n".join(md), encoding="utf-8")

# ---------------------------------------------------------------- render docx
doc = Document()
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Pt(54)
sec.top_margin = sec.bottom_margin = Pt(50)
st = doc.styles["Normal"]
st.font.name, st.font.size = "Arial", Pt(10)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
NAVY = RGBColor(0x1F, 0x3A, 0x5F)


def shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hex_)
    tcPr.append(sh)


for k, v in C:
    if k == "title":
        para = doc.add_paragraph(); r = para.add_run(v); r.bold = True; r.font.size = Pt(18); r.font.color.rgb = NAVY
    elif k == "sub":
        para = doc.add_paragraph(); r = para.add_run(v); r.italic = True; r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    elif k == "h1":
        para = doc.add_paragraph(); para.paragraph_format.space_before = Pt(10); r = para.add_run(v); r.bold = True; r.font.size = Pt(12.5); r.font.color.rgb = NAVY
    elif k == "p":
        doc.add_paragraph(v)
    elif k in ("ul", "ol"):
        for x in v:
            doc.add_paragraph(x, style="List Bullet" if k == "ul" else "List Number")
    elif k == "table":
        head, rows, widths = v
        tb = doc.add_table(rows=1, cols=len(head))
        tb.style = "Table Grid"
        tb.autofit = False
        for i, hh in enumerate(head):
            c = tb.rows[0].cells[i]; c.text = ""
            run = c.paragraphs[0].add_run(hh); run.bold = True; run.font.size = Pt(9); run.font.color.rgb = RGBColor(255, 255, 255)
            shade(c, "1F3A5F")
        for row in rows:
            cells = tb.add_row().cells
            for i, val in enumerate(row):
                cells[i].text = ""
                lines = val.split("\n")
                run = cells[i].paragraphs[0].add_run(lines[0]); run.font.size = Pt(9)
                if i == 0 and len(lines) > 1: run.bold = True
                for extra in lines[1:]:
                    rr = cells[i].add_paragraph().add_run(extra); rr.font.size = Pt(9)
        if widths:
            for row in tb.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Pt(w * 72 * (500 / sum(widths)) / 72 * 1.0)
        doc.add_paragraph()
doc.save(HERE / "SUMMARY_FOR_TEAM.docx")
print("written")
