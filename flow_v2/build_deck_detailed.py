"""Detailed review deck (26 Oct 2026). Run with flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck_detailed.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

import deck_content as C
NL = chr(10)
from deck_common import FONT, GREY, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Detailed_Review_2026-10-26.pptx"
d = Deck("Tamil Clinical Scribe · Detailed review · 26 Oct 2026")


def style_chart(ch, size=10):
    ch.font.name, ch.font.size = FONT, Pt(size)
    ch.font.color.rgb = rgb(NAVY)


def bar_chart(s, x, y, w, h, cats, series, colours, fmt="0.0", vmax=70, size=10, legend=True, point_colours=None):
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals in series:
        cd.add_series(name, vals)
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    gf.name = "Chart"
    ch = gf.chart
    style_chart(ch, size)
    ch.has_title = False
    ch.has_legend = legend
    if legend:
        ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
    pl = ch.plots[0]
    pl.gap_width = 60
    pl.has_data_labels = True
    pl.data_labels.font.size, pl.data_labels.font.name = Pt(size), FONT
    pl.data_labels.number_format, pl.data_labels.number_format_is_linked = fmt, False
    pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    for ser, colr in zip(pl.series, colours):
        ser.format.fill.solid(); ser.format.fill.fore_color.rgb = rgb(colr)
    if point_colours:
        for idx, colr in enumerate(point_colours):
            pt = pl.series[0].points[idx]
            pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colr)
    ch.value_axis.has_major_gridlines = True
    ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
    ch.value_axis.format.line.fill.background()
    ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = vmax, 0
    ch.value_axis.tick_labels.font.size = Pt(size)
    ch.category_axis.tick_labels.font.size = Pt(size)
    return ch


# ====================================================================================================== 1 cover
s = d.cover("26 OCT 2026  ·  DETAILED REVIEW", "Tamil Clinical Scribe: flow review and four-week plan",
            "Current flow against proposed flow on 11 recordings, and a four-week plan that ends with a fine-tuning decision.",
            [("47.2 to 40.1", "OIWER, all 11 recordings; lower on every one"), ("28.7 to 16.2", "OIWER on the English parts of visits"),
             ("0.19 to 0.67", "speed (RTF): slower today; fix plan on slides 8 and 9")])
d.notes(s, "Sources: flow_v2/WORK_LOG_2026-10-23.md, FLOW_V1_FROZEN.md section 6, output/frozen_vs_old.json. OIWER is scored with our own spelling lists on scripted recordings.")

# ====================================================================================================== 2 summary
s = d.content("Summary: outcomes, risks and decisions", "The proposed flow is better on speech and notes, slower, and not yet safe on numbers.", "Summary")
d.card(s, 0.5, 1.3, 2.95, 2.75, "Key outcomes", [
    "OIWER 47.2 to 40.1; lower on all 11 recordings.",
    "English parts 28.7 to 16.2.",
    "Medicine names found in notes: 50% to 83%.",
    "Made-up numbers in notes: 7 to 2.",
    "Silero trim and translation removed."], bsize=12)
d.card(s, 3.55, 1.3, 2.95, 2.75, "Risks", [
    "Speed 0.67 against 0.19.",
    "Only 51% of spoken numbers reach the note.",
    "Doctor voice prints need recording again.",
    "All tests used scripted recordings.",
    "Tamil fine-tuning gain is unproven."], bsize=12, hcolor=ORANGE)
d.card(s, 6.6, 1.3, 3.0, 2.75, "Decisions needed", [
    "Approve the proposed flow as the working design.",
    "Name a Tamil reader and a doctor.",
    "Approve consented recordings for the test set and the pilot.",
    "Defer paid items to the week 4 decision."], bsize=12, hcolor=ORANGE)
d.bar(s, "Note", "Names used throughout: Current flow (live until 22 Oct) and Proposed flow (tested 23 Oct, not live). Glossary: slides 20 to 22.", y=4.25, h=0.6)
d.notes(s, "Sources: WORK_LOG_2026-10-23.md; SUMMARY_FOR_TEAM.md.")

# ====================================================================================================== 3 current flow
s = d.content("Current flow (live until 22 Oct)", "Ten steps. Small text shows known weak points.", "Flow")
d.draw_flow(s, C.CURRENT_FLOW, "FRONT END: WHO SPOKE, AND IN WHICH LANGUAGE", "TEXT AND NOTE: WHAT WAS SAID, IN ENGLISH")
d.bar(s, "Note", "304 s for 26 minutes of audio (RTF 0.19). The 21 Oct test showed Silero trim adds nothing; it was proposed to turn it off but not applied.", y=4.6, h=0.55)
d.notes(s, "Source: 21 Oct deck flow slide; records2_test/REPORT.md (304 s for 26 minutes); vad_order_test results (11.9% less front-end time without Silero).")

# ====================================================================================================== 4 proposed flow
s = d.content("Proposed flow (tested 23 Oct), with a target for each step", "Shape fixed for the next four weeks. Same step names as the current flow.", "Flow")
d.draw_flow(s, C.PROPOSED_FLOW, "FRONT END: WHO SPOKE AND WHAT WAS SAID", "TEXT, NOTE AND CHECKS")
d.legend(s, 5.2, 1.26)
d.bar(s, "Takeaway", "Silero trim and Translation are removed. Speed target for the whole flow: RTF 0.35 or less, then 0.25 (today 0.67).", y=4.6, h=0.55)
d.notes(s, "Targets from flow_v2/targets.json (Minimum level). Configuration: FLOW_V1_FROZEN.md. Language ID rule: a turn is English when at least 70% of Flex's words are in Latin letters.")

# ====================================================================================================== 5 what changed
s = d.content("What changed, step by step", "One row per step. The last column says why.", "Flow")
d.table(s, 0.5, 1.25, [1.45, 2.05, 2.75, 2.85], C.CHANGED_ROWS, size=9, row_h=0.33, head_h=0.28, bold_first=True)
d.bar(s, "Note", "Noise removal (DeepFilterNet) was tested and left out: it raised errors on 7 of 9 recordings. Clinician review is unchanged and required.", y=4.72, h=0.45, size=10.5)
d.notes(s, "Sources: FLOW_V1_FROZEN.md; WORK_LOG_2026-10-23.md sections 2 and 4; OIWER_REPORT.md; voiceprint audit log.")

# ====================================================================================================== 6 results
s = d.content("Results: OIWER is lower on every recording", "OIWER (lower is better), scored against the read-aloud scripts.", "Results")
bar_chart(s, 0.5, 1.3, 5.6, 3.2, C.RESULT_CATS, [("Current flow", C.RESULT_CURRENT), ("Proposed flow", C.RESULT_PROPOSED)], ("9AA5B8", TEAL))
d.card(s, 6.3, 1.35, 3.3, 0.95, "CER 31.1% to 22.5%", "Wrong characters in the text.", hsize=12)
d.card(s, 6.3, 2.4, 3.3, 0.95, "Medicine names 50% to 83%", "Found in the note, from the script.", hsize=12)
d.card(s, 6.3, 3.45, 3.3, 0.95, "Made-up numbers 7 to 2", "Across the 11 notes.", hsize=12)
d.bar(s, "Risk", "Scripted recordings and our own spelling lists: the scores compare the two flows; they are not clinical accuracy. WER drops 49.5 to 42.6.", y=4.62, h=0.55, size=10.5)
d.notes(s, "Source: flow_v2/output/frozen_vs_old.json (score_frozen.py). OIWER with a rule-based spelling list built from the scripts only. CER 22.5 vs 31.1. Notes figures from output/notes_input_test/scores.json (11 recordings).")

# ====================================================================================================== 7 behind
s = d.content("Where the proposed flow is not better yet", "Rule: no measure may be worse than the current flow unless we explain it and accept it.", "Results")
d.table(s, 0.5, 1.3, [2.7, 1.2, 1.5, 3.7], C.BEHIND_ROWS, size=10, row_h=0.5, head_h=0.3, bold_first=True, align=["l", "c", "c", "l"])
d.bar(s, "Risk", "Five measures are behind. Each has a fix in the four-week plan (slide 9) and a pass check.", y=4.5, h=0.5)
d.notes(s, "Sources: frozen_vs_old.json; voiceprint audit; notes_input_test. ROUGE-1 comes from only two notes (samples 1 and 2).")

# ====================================================================================================== 8 speed table + chart
s = d.content("Speed: where the time goes and how to bring it down", "RTF = processing seconds per second of audio. 11 recordings, 35 minutes, models loaded.", "Results")
d.table(s, 0.5, 1.3, [2.45, 0.7, 0.6, 0.6], C.TIME_ROWS, size=9.5, row_h=0.33, head_h=0.3, highlight=7, align=["l", "c", "c", "c"])
bar_chart(s, 5.0, 1.25, 4.6, 3.0, C.SPEED_CATS, [("Speed (RTF)", C.SPEED_VALS)], (TEAL,), fmt="0.00", vmax=0.8, size=9, legend=False,
          point_colours=(ORANGE, TEAL, TEAL, TEAL, TEAL, "9AA5B8"))
d.tb(s, 0.5, 4.0, 4.3, 0.55, "The note is two thirds of the time: the 14B model writes about 15 words a second. Flex runs on every turn, a quarter of the time.", size=10, color=GREY)
d.bar(s, "Takeaway", "Only step 1 (shorter note, 18 to 29% less) is measured. Steps 2 to 4 are estimates. Steps 1 and 2 fall in weeks 3 to 4; 3 and 4 come later.", y=4.62, h=0.55, size=10.5)
d.notes(s, "Source: output/final_pipeline/PIPELINE_TIMING_REPORT.md; output/note_speed_test/compact_results.json. Old flow RTF from records2_test/REPORT.md (9 recordings). Without the note: proposed 0.210, current about 0.135.")

# ====================================================================================================== 9 fixes
s = d.content("Fixes inside the proposed flow, by week", "These do not change the shape of the flow. Each has a pass check.", "Plan")
d.table(s, 0.5, 1.3, [3.4, 2.4, 2.65, 0.65], C.FIX_ROWS, size=9.5, row_h=0.42, head_h=0.3, align=["l", "l", "l", "c"])
d.bar(s, "Takeaway", "After these fixes the proposed flow keeps its speech gain and loses the number and label risks. Speed is closed in steps after week 4.", y=4.7, h=0.48, size=10.5)
d.notes(s, "Source: FLOW_V1_FROZEN.md section 4; notes_input_test (numbers kept); voiceprint audit log.")

# ====================================================================================================== 10 fine-tuning approach
s = d.content("Fine-tuning: what we train and how", "Train the Tamil speech engine first; fix the rest with rules and tuning.", "Plan")
d.table(s, 0.5, 1.28, [0.5, 2.5, 3.0, 3.1], C.FT_ROWS, size=9.5, row_h=0.36, head_h=0.28, align=["c", "l", "l", "l"])
x = 0.5
for head, lines in C.FT_METHOD:
    d.card(s, x, 3.5, 2.95, 1.7, head, lines, hsize=11.5, bsize=9)
    x += 3.075
d.notes(s, "Source: flow_v2/FINE_TUNING_PLAN.md. Published: DASHA (arXiv 2603.06373) in-domain data gave -6.12 tcpWER points against -1.64 from 1,800 hours of public Hindi; DISPLACE-M (arXiv 2603.02813) fine-tuned IndicConformer 25.56 to 19.01 WER. Recipe details are estimates to validate in the week 1 to 2 spike.")

# ====================================================================================================== 11-12 four-week plan: phases
WEEK_FILL = {"Week 1": "DDF1F0", "Week 2": "E4EAF5", "Week 3": "FCE9DB", "Week 4": "F3E9F7"}
for part, (wks, ttl, sub) in enumerate((
        (("Week 1", "Week 2"), "weeks 1 and 2", "What we hand over each week, who does it and how we know it is done. 26 Oct to 6 Nov 2026."),
        (("Week 3", "Week 4"), "weeks 3 and 4", "What we hand over each week, who does it and how we know it is done. 9 to 20 Nov 2026."))):
    s = d.content("Weekly deliverables: " + ttl, sub, "Plan")
    rows, shade = [["Week", "Deliverable", "Who", "Done when"]], {}
    for wk in wks:
        dates, focus, items = C.DELIVERABLES[wk]
        for k, (what, who, done, _tasks) in enumerate(items):
            rows.append([f"{wk}\n{dates}" if k == 0 else " ", what, who, done])
            for j in range(4):
                shade[(len(rows) - 1, j)] = WEEK_FILL[wk]
    d.table(s, 0.5, 1.25, [1.05, 3.45, 1.45, 3.15], rows, size=8.5, row_h=0.27, head_h=0.28, bold_first=True, shade=shade)
    d.bar(s, "Note", "Fine-tuning in four weeks is a pilot on about 5 hours of audio. It gives evidence and a decision, not the final accuracy." if part else
          "The test set and the number fixes come first: every later score depends on them.", y=4.78, h=0.4, size=10)
    d.notes(s, "Source: deck_content.DELIVERABLES; same rows and task numbers as sheet Weekly deliverables in Scribe_Tracker_v3.xlsx. Week checks are on slide 13.")

# ====================================================================================================== 12 timeline grid
s = d.content("Four-week timeline by workstream", "What happens in each week, across the five workstreams.", "Plan")
d.table(s, 0.5, 1.3, [1.6, 1.875, 1.875, 1.875, 1.875], [C.GRID_HEAD] + C.GRID, size=9.5, row_h=0.62, head_h=0.3, bold_first=True, shade=C.GRID_FILL)
d.bar(s, "Takeaway", "Reader time is the bottleneck: the corrected recordings in weeks 2 to 3 decide whether the pilot happens on time.", y=4.7, h=0.48, size=10.5)
d.notes(s, "Source: Scribe_Tracker_v3.xlsx sheet Plan.")

# ====================================================================================================== 13 pilot outcomes + checks
s = d.content("Fine-tuning pilot: expected outcomes and week checks", "Each check has a pass condition and a fallback.", "Plan")
rows = [["Check", "Pass if", "If it fails"]] + [[a, b, c] for a, b, c in C.GATES]
d.table(s, 0.5, 1.3, [1.3, 4.0, 3.8], rows, size=10, row_h=0.5, head_h=0.3, bold_first=True)
d.card(s, 0.5, 3.75, 4.45, 1.0, "What we will have at week 4", ["A pilot Tamil model, a before and after score table, a list of its mistakes and the real reader hours per audio hour."], bsize=10)
d.card(s, 5.15, 3.75, 4.45, 1.0, "What we will not have", ["The final accuracy. The 25 hour training needed for OIWER 33 starts only if the week 4 decision is to scale up."], bsize=10, hcolor=ORANGE)
d.notes(s, "Source: FINE_TUNING_PLAN.md section 6. The 8% pilot gain threshold and 15% full-run threshold are planning estimates from the published precedents, validated by the pilot.")

# ====================================================================================================== 14 targets
s = d.content("Targets in numbers", "Minimum and Goal are for the end of week 4. The last column is the full programme.", "Plan")
rows = [C.TARGET_HEAD] + C.TARGET_ROWS
d.table(s, 0.5, 1.3, [2.3, 0.95, 1.1, 1.7, 1.45, 1.6], rows, size=9, row_h=0.4, head_h=0.45, bold_first=True, align=["l", "c", "c", "c", "c", "c"])
d.bar(s, "Note", "- means not measured yet. The week 2 starting scores on the real-visit test set replace today's scripted-set figures; week 4 targets are re-checked then. Full list: Scribe_Tracker_v3.xlsx.", y=4.62, h=0.55, size=10)
d.notes(s, "Source: targets.json and Scribe_Tracker_v3.xlsx sheet Targets. Programme targets: Minimum OIWER 33, Goal 25, Best case 20 (about 0.74 times the starting score after 25 hours of in-domain data, from the DISPLACE-M and DASHA precedents).")

# ====================================================================================================== 15 outlook: competitors
s = d.content("Outlook after week 4: where we stand against competitors", "Public Tamil scoreboard, 14 systems, general phone calls. Lower is better. Guide only.", "Outlook")
systems = sorted(C.SYSTEMS, key=lambda r: r[1])
cd = CategoryChartData()
cd.categories = [r[0] for r in systems]
cd.add_series("OIWER", [r[1] for r in systems])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.5), Inches(1.25), Inches(6.2), Inches(3.35), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch, 9)
ch.has_title = False
ch.has_legend = False
pl = ch.plots[0]
pl.gap_width = 30
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(9), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
colour = {"c": "9AA5B8", "o": "5FB8B3", "u": ORANGE}
for idx, r in enumerate(systems):
    pt = pl.series[0].points[idx]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colour[r[2]])
ch.category_axis.reverse_order = True
ch.category_axis.tick_labels.font.size = Pt(9)
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 80, 0
d.card(s, 6.9, 1.3, 2.7, 1.25, "Systems we would beat", ["Score 33: 6 of 14", "Score 25: 7 of 14", "Score 20: 8 of 14"], hsize=12, bsize=11)
d.card(s, 6.9, 2.65, 2.7, 0.95, "Colour key", "Orange: us. Teal: open source. Grey: paid.", hsize=12, bsize=10)
d.card(s, 6.9, 3.7, 2.7, 0.9, "Where we can win", "Medicine and dose accuracy, doctor labels, privacy.", hsize=12, bsize=10)
d.bar(s, "Risk", "A different test from ours. The fair comparison needs the test set and approval to send audio out; it is not in these four weeks.", y=4.7, h=0.48, size=10)
d.notes(s, "Source: Voice of India benchmark, arXiv 2604.19151, Tamil OIWER for 14 systems on telephone conversations with human-reviewed spelling lists. Our bars are targets and one own-test score; not measured on the same data.")

# ====================================================================================================== 16 resources
s = d.content("Resources and cost", "What we need, when, and cheaper options. Mostly staff time; paid items say 'quote'; no prices assumed.", "Resources")
d.table(s, 0.5, 1.28, [1.5, 1.35, 2.4, 2.35, 1.5], C.RES_ROWS, size=8.5, row_h=0.42, head_h=0.28, bold_first=True)
d.bar(s, "Decision", "Needed now: Tamil reader, doctor, recordings with consent, access requests. A cloud GPU and competitor systems can wait for their checks.", y=4.72, h=0.46, size=10)
d.notes(s, "Source: FINE_TUNING_PLAN.md section 8; Scribe_Tracker_v3.xlsx sheet Resources. Reader hours: 2 to 4 per audio hour when correcting a draft (estimate; week 3 gives the measured figure).")

# ====================================================================================================== 17 risks + decisions
s = d.content("Risks and decisions needed", "Five risks to watch; four decisions to take now.", "Resources")
d.table(s, 0.5, 1.25, [2.6, 2.9, 3.6], C.RISKS, size=9.5, row_h=0.4, head_h=0.28, bold_first=True)
for i, txt in enumerate(C.DECISIONS):
    d.card(s, 0.5 + i * 2.3, 3.75, 2.2, 0.95, f"Decision {i + 1}", txt, hsize=10.5, bsize=8.5, hcolor=ORANGE)
d.bar(s, "Decision", "Without a named reader and consented recordings by end of week 1, the pilot slips and the week 4 decision moves.", y=4.78, h=0.4, size=10)
d.notes(s, "Source: FINE_TUNING_PLAN.md section 9; WORK_LOG_2026-10-23.md sections 6 and 7.")

# ====================================================================================================== 18 reference divider
s = d.divider("REFERENCE", "Glossary", "One list for the whole deck: flow and steps, scores and measures, models and plan terms.")

# ====================================================================================================== 19-21 glossary
s = d.content("Glossary A: flows and steps", "The same names are used on every slide.", "Reference")
d.table(s, 0.5, 1.28, [2.0, 7.1], C.GLOSS_FLOW, size=9.5, row_h=0.3, head_h=0.28, bold_first=True)

s = d.content("Glossary B: scores and measures", "'Better is' shows which direction is good.", "Reference")
d.table(s, 0.5, 1.28, [1.7, 6.5, 0.9], C.GLOSS_SCORES, size=9.5, row_h=0.3, head_h=0.28, bold_first=True, align=["l", "l", "c"])

s = d.content("Glossary C: models, tools and plan terms", "Models named in the flows, and the terms the plan uses.", "Reference")
d.table(s, 0.5, 1.28, [2.1, 7.0], C.GLOSS_MODELS, size=9.5, row_h=0.3, head_h=0.28, bold_first=True)
d.bar(s, "Note", "Targets use three levels everywhere: Minimum, Goal, Best case.", y=4.85, h=0.36, size=10)

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
