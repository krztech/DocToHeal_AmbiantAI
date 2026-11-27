"""Manager brief: 5 slides (26 Oct 2026). Run with flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck_manager.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

import deck_content as C
from deck_common import FONT, GREY, LIGHT_TEAL, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Manager_Brief_2026-10-26.pptx"
d = Deck("Tamil Clinical Scribe · Manager brief · 26 Oct 2026")

# ====================================================================================================== 1 where we stand
s = d.content("Where we stand", "The proposed flow is better on speech and notes, slower, and needs fixes before it can go live.", "Manager brief")
for i, (v, lab) in enumerate((("47.2 to 40.1", "OIWER (word errors): lower on all 11 test recordings"),
                              ("28.7 to 16.2", "OIWER on the English parts of visits"),
                              ("0.19 to 0.67", "speed (RTF): slower; fix plan in weeks 3 to 4"))):
    x = 0.5 + i * 3.05
    d.rect(s, x, 1.3, 2.95, 1.2, fill=NAVY, line=TEAL, lw=1.5, name="Stat card")
    d.tb(s, x + 0.1, 1.36, 2.75, 0.5, v, size=24, bold=True, color="6FE0DA", align=PP_ALIGN.CENTER, name="Stat value")
    d.tb(s, x + 0.1, 1.9, 2.75, 0.55, lab, size=11, color="C9D3E3", align=PP_ALIGN.CENTER, name="Stat label")
d.card(s, 0.5, 2.65, 2.95, 1.9, "Outcomes", ["Medicine names in notes: 50% to 83%.", "Made-up numbers in notes: 7 to 2.", "Silero trim and translation removed."], bsize=11)
d.card(s, 3.55, 2.65, 2.95, 1.9, "Risks", ["Only 51% of spoken numbers reach the note.", "Doctor voice prints need re-recording.", "Tests used scripted recordings."], bsize=11, hcolor=ORANGE)
d.card(s, 6.6, 2.65, 3.0, 1.9, "Decision needed", ["Approve a four-week plan that ends with a fine-tuning decision (slides 4 and 5)."], bsize=11, hcolor=ORANGE)
d.bar(s, "Note", "Current flow = live until 22 Oct. Proposed flow = tested 23 Oct, not live. OIWER and RTF: lower is better. Glossary: detailed deck, slides 20 to 22.", y=4.7, h=0.5, size=10.5)
d.notes(s, "Sources: WORK_LOG_2026-10-23.md; frozen_vs_old.json; PIPELINE_TIMING_REPORT.md.")

# ====================================================================================================== 2 flow: current vs proposed
s = d.content("The flow: current and proposed", "Same step names in both rows. Shaded steps changed; orange steps are being fixed.", "Manager brief")
cols = ["Diarization", "Speaker labelling", "Silero trim", "Language ID", "Speech to text", "Normalisation", "Translation", "Note drafting", "Safety check"]
cur = ["pyannote", "Voice print", "Optional", "Whisper small", "IndicConformer + Whisper", "English words, digits", "MADLAD to English", "Qwen2.5 7B", "Note guard"]
pro = [("Nemotron 3", "changed"), ("Voice print, re-recorded", "fix"), ("Removed", "removed"), ("From Flex's own text", "changed"), ("Flex + IndicConformer", "changed"),
       ("Adds Tamil numbers to digits", "fix"), ("Removed", "removed"), ("Qwen3 14B, strict rules", "changed"), ("Reads Tamil numbers", "fix")]
w, gap, x0 = 0.98, 0.0, 0.5
d.tb(s, 0.5, 1.22, 3, 0.22, "CURRENT FLOW (LIVE UNTIL 22 OCT)", size=10, bold=True, color=TEAL)
d.tb(s, 0.5, 2.82, 4, 0.22, "PROPOSED FLOW (TESTED 23 OCT, NOT LIVE)", size=10, bold=True, color=TEAL)
for i, name in enumerate(cols):
    x = x0 + i * (w + 0.0125)
    d.rect(s, x, 1.45, w, 1.2, fill="FFFFFF", line=TEAL, lw=1.25, name="Flow box")
    d.tb(s, x + 0.02, 1.48, w - 0.04, 0.45, name, size=9.5, bold=True, align=PP_ALIGN.CENTER)
    d.tb(s, x + 0.02, 1.95, w - 0.04, 0.65, cur[i], size=9, color=GREY, align=PP_ALIGN.CENTER)
    txt, st = pro[i]
    fill, line, dash = ("FFFFFF", TEAL, False)
    if st == "changed":
        fill = LIGHT_TEAL
    elif st == "fix":
        line = ORANGE
    elif st == "removed":
        line, dash = "8A93A6", True
    d.rect(s, x, 3.05, w, 1.2, fill=fill, line=line, lw=1.25, dash=dash, name="Flow box")
    d.tb(s, x + 0.02, 3.08, w - 0.04, 0.45, name, size=9.5, bold=True, align=PP_ALIGN.CENTER)
    d.tb(s, x + 0.02, 3.55, w - 0.04, 0.65, txt, size=9, color=GREY if st == "removed" else NAVY, align=PP_ALIGN.CENTER)
d.bar(s, "Takeaway", "Both flows start with Load audio and end with Clinician review (a person approves every note). Speed (RTF): current 0.19, proposed 0.67. Targets per step: detailed deck, slide 4.", y=4.45, h=0.65, size=10.5)
d.notes(s, "Source: 21 Oct deck flow slide and FLOW_V1_FROZEN.md. Full step-by-step table: detailed deck slide 5.")

# ====================================================================================================== 3 results and risks
s = d.content("Results and risks", "Better on every recording for OIWER; five measures still behind.", "Manager brief")
cd = CategoryChartData()
cd.categories = C.RESULT_CATS
cd.add_series("Current flow", C.RESULT_CURRENT)
cd.add_series("Proposed flow", C.RESULT_PROPOSED)
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.5), Inches(5.0), Inches(3.0), cd)
gf.name = "Chart"
ch = gf.chart
ch.font.name, ch.font.size = FONT, Pt(10)
ch.font.color.rgb = rgb(NAVY)
ch.has_title = False
ch.has_legend, ch.legend.position, ch.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
pl = ch.plots[0]
pl.gap_width = 60
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(10), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
for ser, colr in zip(pl.series, ("9AA5B8", TEAL)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = rgb(colr)
ch.value_axis.has_major_gridlines = True
ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
ch.value_axis.format.line.fill.background()
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 70, 0
d.tb(s, 0.5, 1.2, 5, 0.2, "OIWER by recording group (lower is better)", size=9.5, color=GREY)
rows = [["Risk", "What we do"],
        ["Speed 0.67 against 0.19", "Shorter note, then facts-first note (weeks 3 to 4)"],
        ["Only 51% of numbers reach the note", "Number converter in week 2: 80% or more"],
        ["Voice match fell below its limit on one sample", "Record doctors' voices again in week 2"],
        ["Only scripted recordings tested", "Build the test set from consented real visits"]]
d.table(s, 5.7, 1.3, [1.95, 1.95], rows, size=9.5, row_h=0.72, head_h=0.3, bold_first=True)
d.bar(s, "Risk", "OIWER uses our own spelling lists on scripted recordings: it compares the flows; it is not clinical accuracy.", y=4.65, h=0.52, size=10.5)
d.notes(s, "Sources: frozen_vs_old.json; detailed deck slides 6 to 9.")

# ====================================================================================================== 4 four-week plan
s = d.content("Four-week plan: 26 Oct to 20 Nov", "What we deliver each week, and the result that lets us move on. The plan ends with a decision on scaling up fine-tuning.", "Manager brief")
rows = [["Week", "What we deliver", "Passed when"]] + [[f"{wk}: {focus}\n{dates}", deliv, ok] for wk, dates, focus, deliv, ok in C.MANAGER_WEEKS]
shade = {(i, j): f for i, f in enumerate(["DDF1F0", "E4EAF5", "FCE9DB", "F3E9F7"], start=1) for j in range(3)}
d.table(s, 0.5, 1.3, [1.9, 4.5, 2.7], rows, size=10.5, row_h=0.7, head_h=0.3, bold_first=True, shade=shade)
d.bar(s, "Takeaway", "After week 4 we have a pilot Tamil model, before and after scores and real reader hours per audio hour; not the final accuracy. Weekly deliverables with owners: detailed deck slides 11 to 12.", y=4.5, h=0.65, size=10.5)
d.notes(s, "Source: FINE_TUNING_PLAN.md; Scribe_Tracker_v3.xlsx sheet Plan.")

# ====================================================================================================== 5 decisions and resources
s = d.content("Decisions and resources", "Four decisions now. Almost everything is staff time; paid items wait for week 4.", "Manager brief")
d.card(s, 0.5, 1.3, 4.0, 3.1, "Decisions needed", C.DECISIONS, hsize=13, bsize=10.5, hcolor=ORANGE)
rows = [["Need", "When", "Cost"],
        ["Tamil reader, 20 to 40 hours", "Weeks 1 to 3", "Staff time"],
        ["Doctor, about 2 days", "Weeks 1, 2 and 4", "Staff time"],
        ["Engineer, full time", "Weeks 1 to 4", "Staff time"],
        ["5 hours of consented recordings", "By end of week 2", "Staff time"],
        ["Model access and licence check", "Day 1", "Free"],
        ["Cloud GPU (only if our card fails)", "After week 2 test", "Quote needed"],
        ["Competitor systems", "After week 4", "Quote needed"]]
d.table(s, 4.7, 1.3, [2.6, 1.3, 1.0], rows, size=9.5, row_h=0.4, head_h=0.3, bold_first=False)
d.bar(s, "Decision", "After week 4 only if the decision is to scale up: train on about 25 hours, then compare with competitors. That is a separate plan.", y=4.55, h=0.6, size=10.5)
d.notes(s, "Source: detailed deck slides 17 and 18; Scribe_Tracker_v3.xlsx sheet Resources. No prices are assumed.")

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
