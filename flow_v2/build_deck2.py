"""
Appends the 23 Oct update (slides 15 to 30) to a COPY of the 21 Oct deck, in the same visual style.
The 14 earlier slides are not touched; the original deck files are not modified.

  flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck.py
"""
import copy
import shutil
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_23_Oct_2026_Update.pptx"
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
LAYOUT = prs.slide_layouts[6]

NAVY, TEAL, MINT, GREY, PALE, PEACH, ORANGE, CARD = "1F2A44", "0E8F8A", "6FE0DA", "5B6577", "C9D3E3", "FCE9DB", "E8833A", "2B3A5C"
FONT = "Calibri"
FOOT = "Tamil Clinical Scribe · Update · 23 Oct 2026"
rgb = lambda h: RGBColor.from_string(h)


def new_slide(dark=False):
    s = prs.slides.add_slide(LAYOUT)
    for ph in list(s.placeholders):
        ph._element.getparent().remove(ph._element)
    if dark:
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(NAVY)
    return s


def rect(s, x, y, w, h, fill=None, line=None, lw=1.25, shape=MSO_SHAPE.RECTANGLE, dash=False, name=None):
    r = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        r.fill.solid(); r.fill.fore_color.rgb = rgb(fill)
    else:
        r.fill.background()
    if line:
        r.line.color.rgb = rgb(line); r.line.width = Pt(lw)
        if dash:
            r.line.dash_style = 4
    else:
        r.line.fill.background()
    r.shadow.inherit = False
    if name:
        r.name = name
    return r


def tb(s, x, y, w, h, paras, size=11, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, name=None, space=0):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        if space and i:
            para.space_before = Pt(space)
        runs = p if isinstance(p, list) else [(p, {})]
        for text, o in runs:
            r = para.add_run()
            r.text = text
            f = r.font
            f.name, f.size, f.bold = FONT, Pt(o.get("size", size)), o.get("bold", bold)
            f.color.rgb = rgb(o.get("color", color))
    if name:
        box.name = name
    return box


def stripe(s, w=0.18):
    rect(s, 0, 0, w, 5.625, fill=TEAL, line=TEAL, name="Accent stripe")


def content_slide(title, subtitle=None):
    s = new_slide()
    stripe(s)
    tb(s, 0.5, 0.28, 9.1, 0.55, title, size=25, bold=True, name="Title")
    if subtitle:
        tb(s, 0.5, 0.91, 9.1, 0.3, subtitle, size=13, color=GREY, name="Subtitle")
    tb(s, 0.5, 5.28, 5.0, 0.22, FOOT, size=9, color=GREY, name="Footer")
    return s


def card(s, x, y, w, h, head, body, hsize=13, bsize=10.5):
    rect(s, x, y, w, h, fill="FFFFFF", line=TEAL, name="Card")
    tb(s, x + 0.14, y + 0.08, w - 0.28, 0.3, head, size=hsize, bold=True, color=TEAL, name="Card head")
    tb(s, x + 0.14, y + 0.42, w - 0.28, h - 0.5, body, size=bsize, name="Card body", space=3)


def callout(s, x, y, w, h, lead, text, size=11):
    rect(s, x, y, w, h, fill=PEACH, name="Callout")
    tb(s, x + 0.15, y + 0.08, w - 0.3, h - 0.16, [[(lead + " ", {"bold": True, "color": ORANGE}), (text, {})]], size=size,
       anchor=MSO_ANCHOR.MIDDLE, name="Callout text")


def border(cell, color="D9DEE6", w=6350):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in [c for c in tcPr if c.tag in (qn("a:lnL"), qn("a:lnR"), qn("a:lnT"), qn("a:lnB"))]:
        tcPr.remove(old)
    for i, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = etree.Element(qn(tag), w=str(w), cap="flat", cmpd="sng", algn="ctr")
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr"), val=color)
        etree.SubElement(ln, qn("a:prstDash"), val="solid")
        tcPr.insert(i, ln)


def table(s, x, y, widths, rows, size=10, row_h=0.3, head_h=0.32, bold_first=False, highlight=None, align=None):
    n, m = len(rows), len(rows[0])
    shape = s.shapes.add_table(n, m, Inches(x), Inches(y), Inches(sum(widths)), Inches(head_h + row_h * (n - 1)))
    shape.name = "Table"
    t = shape.table
    t.first_row = True
    t.horz_banding = False
    for j, w in enumerate(widths):
        t.columns[j].width = Inches(w)
    for i in range(n):
        t.rows[i].height = Inches(head_h if i == 0 else row_h)
        for j in range(m):
            c = t.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.07)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            lines = str(rows[i][j]).split("\n")
            for k, line in enumerate(lines):
                p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                if align and align[j] == "c":
                    p.alignment = PP_ALIGN.CENTER
                r = p.add_run()
                r.text = line
                f = r.font
                f.name, f.size = FONT, Pt(size)
                if i == 0:
                    f.bold, f.color.rgb = True, rgb("FFFFFF")
                else:
                    f.bold = (bold_first and j == 0) or (highlight is not None and i == highlight)
                    f.color.rgb = rgb(NAVY)
            c.fill.solid()
            c.fill.fore_color.rgb = rgb(NAVY if i == 0 else ("DDF1F0" if (highlight is not None and i == highlight) else "FFFFFF"))
            border(c)
    return shape


def arrow(s, x1, y1, x2, y2):
    cn = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.line.color.rgb = rgb(TEAL)
    cn.line.width = Pt(1.5)
    ln = cn.line._get_or_add_ln()
    etree.SubElement(ln, qn("a:tailEnd"), type="triangle")
    return cn


def notes(s, text):
    s.notes_slide.notes_text_frame.text = text


def style_chart(ch, size=10):
    ch.font.name, ch.font.size = FONT, Pt(size)
    ch.font.color.rgb = rgb(NAVY)


# ===================================================================================================== 1 cover
s = new_slide(dark=True)
stripe(s, 0.3)
tb(s, 0.8, 0.6, 8.5, 0.3, "23 OCT 2026", size=12, bold=True, color=MINT, name="Eyebrow")
tb(s, 0.8, 1.0, 8.6, 1.3, "New flow tested and fixed in shape; targets and plan set", size=34, bold=True, color="FFFFFF", name="Title")
tb(s, 0.8, 2.4, 8.4, 0.9, "Eleven scripted recordings (35 minutes) run through the old flow and the new one. Slide 3 shows the flow used until 22 Oct.",
   size=15, color=PALE, name="Subtitle")
for i, (v, lab) in enumerate((("47.2 to 40.1", "word-mistake score, all 11 recordings; better on every one"),
                              ("28.7 to 16.2", "word-mistake score on the English parts of the visits"),
                              ("0.19 to 0.67", "speed ratio: slower today; fix plan on slide 8"))):
    x = 0.8 + i * 3.0
    rect(s, x, 3.5, 2.7, 1.3, fill=CARD, line=TEAL, lw=1.5, name="Stat card")
    tb(s, x + 0.1, 3.6, 2.5, 0.6, v, size=24, bold=True, color=MINT, align=PP_ALIGN.CENTER, name="Stat value")
    tb(s, x + 0.1, 4.21, 2.5, 0.55, lab, size=12, color=PALE, align=PP_ALIGN.CENTER, name="Stat label")
notes(s, "Sources: flow_v2/FLOW_V1_FROZEN.md section 6, output/frozen_vs_old.json, output/final_pipeline/PIPELINE_TIMING_REPORT.md. Word-mistake score = OIWER, lower is better, scored with our own spelling lists.")

# ===================================================================================================== 2 short version
s = content_slide("The short version", "What the 23 Oct work settled, in four points.")
card(s, 0.5, 1.4, 4.45, 1.55, "What we did", ["Built a new flow, ran it on 11 recordings, scored it against the old flow, and fixed its shape.",
                                              "Nothing in the live service was changed."], bsize=11.5)
card(s, 5.15, 1.4, 4.45, 1.55, "What we found", ["Speech mistakes fall on all 11 recordings (47.2 to 40.1).",
                                                 "Medicine names found in notes rise from 50% to 83%."], bsize=11.5)
card(s, 0.5, 3.1, 4.45, 1.55, "What is not better yet", ["Speed: 0.67 against 0.19.",
                                                         "Numbers such as blood pressure can be lost, and doctor and patient labels need fixing."], bsize=11.5)
card(s, 5.15, 3.1, 4.45, 1.55, "What we need", ["A Tamil reader, a doctor and about 25 hours of our own recordings.",
                                                "Details and costs on slides 14 and 15."], bsize=11.5)
callout(s, 0.5, 4.75, 9.1, 0.42, "Rule:", "no measure may be worse than the old flow unless we can explain why and accept it.", size=11)
notes(s, "Sources: WORK_LOG_2026-10-23.md; SUMMARY_FOR_TEAM.docx.")

# ===================================================================================================== 3 flow until 22 Oct
s = content_slide("The flow used until 22 Oct 2026", "Nine steps and a doctor check. Small text shows known weak points.")
tb(s, 0.5, 1.27, 6, 0.22, "FRONT END: WHO SPOKE, AND IN WHICH LANGUAGE", size=10.5, bold=True, color=TEAL)
xs = [0.5, 2.37, 4.24, 6.11, 7.98]
old1 = [("1  Load audio", "Read the recording", ""),
        ("2  Who speaks", "pyannote marks each person's turns", ""),
        ("3  Label speakers", "Doctor or patient, from a stored voice print", "Guessed if no print"),
        ("4  Cut to speech", "Silero trims each turn to speech", "Optional. 21 Oct study: turn off"),
        ("5  Language guess", "Whisper small picks each turn's language", "Sometimes wrong for English")]
old2 = [("6  Speech to text", "IndicConformer for Tamil, Whisper for English", ""),
        ("7  Tidy the text", "English words and digits put back", ""),
        ("8  Translate", "MADLAD turns the text into English", "Can change the meaning"),
        ("9  Draft note", "Qwen 7B writes the note from the English", "")]


def flow_box(x, y, head, desc, target, dashed=False):
    rect(s, x, y, 1.6, 1.3, fill="FFFFFF", line=TEAL if not dashed else "8A93A6", lw=1.5, dash=dashed, name="Flow box")
    tb(s, x + 0.05, y + 0.04, 1.5, 0.28, head, size=12, bold=True, name="Box head")
    tb(s, x + 0.05, y + 0.32, 1.5, 0.5, desc, size=10, color=GREY, name="Box text")
    if target:
        tb(s, x + 0.05, y + 0.8, 1.5, 0.48, target, size=10, bold=True, color=TEAL, name="Box target")


def seg(x1, y1, x2, y2, head=False):
    cn = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.line.color.rgb = rgb(TEAL)
    cn.line.width = Pt(1.5)
    if head:
        etree.SubElement(cn.line._get_or_add_ln(), qn("a:tailEnd"), type="triangle")


for x, (h, d, t_) in zip(xs, old1):
    flow_box(x, 1.5, h, d, t_)
for i in range(4):
    seg(xs[i] + 1.6, 2.15, xs[i + 1], 2.15, head=True)
tb(s, 1.5, 2.9, 6, 0.22, "TEXT AND NOTE: WHAT WAS SAID, IN ENGLISH", size=10.5, bold=True, color=TEAL)
for x, (h, d, t_) in zip(xs[:4], old2):
    flow_box(x, 3.13, h, d, t_)
for i in range(3):
    seg(xs[i] + 1.6, 3.78, xs[i + 1], 3.78, head=True)
rect(s, 7.98, 3.13, 1.6, 1.3, fill="FFFFFF", line="8A93A6", lw=1.5, dash=True, name="Flow box")
tb(s, 8.03, 3.17, 1.5, 0.28, "Doctor checks", size=12, bold=True)
tb(s, 8.03, 3.45, 1.5, 0.95, ["A person reads the note.", "Speed 0.19: 304 s for 26 min of audio"], size=10, color=GREY)
seg(xs[3] + 1.6, 3.78, xs[4], 3.78, head=True)
seg(xs[4] + 0.8, 2.8, xs[4] + 0.8, 2.86)
seg(xs[4] + 0.8, 2.86, 1.3, 2.86)
seg(1.3, 2.86, 1.3, 3.13, head=True)
callout(s, 0.5, 4.55, 9.1, 0.62, "Used until 22 Oct.", "One change was proposed on 21 Oct but not applied: turn Silero off, since it showed no clear gain and added about 12% to the front end.", size=11)
notes(s, "Source: the 21 Oct deck (flow architecture slide), records2_test/REPORT.md (304 s for 26 minutes), vad_order_test results. Speaker roles come from the voice print when a current one exists.")

# ===================================================================================================== 4 new flow architecture
s = content_slide("The new flow, with a target for each step", "Fixed shape. Small text shows what each step must reach. Speed target for the whole flow is in the last box.")
tb(s, 0.5, 1.27, 6, 0.22, "WHO SPOKE AND WHAT WAS SAID", size=10.5, bold=True, color=TEAL)
row1 = [("1  Load audio", "Read the recording", ""),
        ("2  Who speaks", "Nemotron 3 marks each person's turns", "Target: wrong speaker time 12% or less"),
        ("3  Doctor's voice", "Voice print gives Doctor and Patient labels", "Target: right label 90% or more"),
        ("4  Hear each turn", "Flex writes each turn", "Feeds step 5"),
        ("5  Pick the text", "English: keep Flex's text. Tamil: step 6", "Scored in step 6")]
row2 = [("6  Tamil text", "IndicConformer writes the Tamil turns", "Target: word-mistake score 33 or less, then 25"),
        ("7  Write the note", "Qwen 14B; only what was said", "Target: overlap 0.42 or more; 95% supported"),
        ("8  Safety check", "Flags any number or dose nobody said", "Target: no false alarms"),
        ("9  Doctor reviews", "A person approves the note", "Target: 60 seconds or less")]
for x, (h, d, t_) in zip(xs, row1):
    flow_box(x, 1.5, h, d, t_)
for i in range(4):
    seg(xs[i] + 1.6, 2.15, xs[i + 1], 2.15, head=True)
tb(s, 1.5, 2.9, 6, 0.22, "TEXT, NOTE AND CHECKS", size=10.5, bold=True, color=TEAL)
for x, (h, d, t_) in zip(xs[:4], row2):
    flow_box(x, 3.13, h, d, t_)
for i in range(3):
    seg(xs[i] + 1.6, 3.78, xs[i + 1], 3.78, head=True)
rect(s, 7.98, 3.13, 1.6, 1.3, fill="FFFFFF", line="8A93A6", lw=1.5, dash=True, name="Flow box")
tb(s, 8.03, 3.17, 1.5, 0.28, "Whole flow", size=12, bold=True)
tb(s, 8.03, 3.45, 1.5, 0.95, ["Speed target:", "0.35 or less first, then 0.25", "(old flow 0.19, new today 0.67)"], size=10, bold=True, color=TEAL)
seg(xs[3] + 1.6, 3.78, xs[4], 3.78, head=True)
seg(xs[4] + 0.8, 2.8, xs[4] + 0.8, 2.86)
seg(xs[4] + 0.8, 2.86, 1.3, 2.86)
seg(1.3, 2.86, 1.3, 3.13, head=True)
callout(s, 0.5, 4.55, 9.1, 0.62, "Fixed:", "the shape is not changing. Six fixes are being worked inside it (slide 9). Silero, noise removal and translation are left out (slide 5).", size=11)
notes(s, "Targets from flow_v2/targets.json (Minimum level). Configuration: flow_v2/FLOW_V1_FROZEN.md. Step 5 rule: a turn is English when at least 70% of Flex's words are in Latin letters.")

# ===================================================================================================== 5 what changed
s = content_slide("What changed from the old flow", "One line per step. The last column says why.")
rows = [["Step", "Until 22 Oct", "New flow", "Why"],
        ["Who is speaking", "pyannote", "Nemotron 3", "About 16 times faster; same accuracy on our check"],
        ["Language guess", "Whisper small, turn by turn", "None: the speech engine's own output decides", "The old guess mislabelled some English turns"],
        ["Cut to speech (Silero)", "Optional", "Off", "No gain, adds time"],
        ["Speech to text", "IndicConformer for Tamil, Whisper for English", "Flex on every turn; IndicConformer for Tamil turns", "English parts 28.7 down to 16.2"],
        ["Noise removal", "None", "Tested, left off", "Raised errors on 7 of 9 recordings"],
        ["Translation to English", "MADLAD", "Removed", "Fewer translation errors; numbers need a fix (slide 9)"],
        ["Note", "Qwen 7B from the English text", "Qwen 14B from the transcript, strict rules", "Fewer made-up numbers (7 down to 2)"]]
table(s, 0.5, 1.35, [1.7, 2.3, 2.7, 2.4], rows, size=10, row_h=0.4, head_h=0.32, bold_first=True)
callout(s, 0.5, 4.68, 9.1, 0.5, "Still open:", "who-is-the-doctor depends on stored voice prints; most older ones are now ignored (slide 9).", size=11)
notes(s, "Sources: flow_v2/FLOW_V1_FROZEN.md; WORK_LOG_2026-10-23.md sections 2 and 4; OIWER_REPORT.md.")

# ===================================================================================================== 6 results
s = content_slide("Results: fewer speech mistakes on every recording", "Word-mistake score (lower is better). Scored against the read-aloud scripts.")
cd = CategoryChartData()
cd.categories = ["English parts (3)", "Tamil (6)", "Samples 1 and 2", "All 11"]
cd.add_series("Old flow", (28.7, 53.3, 54.7, 47.2))
cd.add_series("New flow", (16.2, 46.5, 53.7, 40.1))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.35), Inches(5.6), Inches(3.1), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch, 10.5)
ch.has_legend, ch.legend.position, ch.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
for ser, colr in zip(ch.plots[0].series, ("9AA5B8", TEAL)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = rgb(colr)
pl = ch.plots[0]
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(10.5), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
pl.gap_width = 70
ch.value_axis.has_major_gridlines = True
ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
ch.value_axis.format.line.fill.background()
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 70, 0
ch.value_axis.tick_labels.font.size = Pt(10)
ch.category_axis.tick_labels.font.size = Pt(10.5)
card(s, 6.3, 1.4, 3.3, 0.95, "Wrong characters: 31% to 22.5%", "Character errors in the text.", hsize=12, bsize=10.5)
card(s, 6.3, 2.45, 3.3, 0.95, "Medicine names in notes: 50% to 83%", "Found in the note, from the script.", hsize=12, bsize=10.5)
card(s, 6.3, 3.5, 3.3, 0.95, "Made-up numbers in notes: 7 to 2", "Across the 11 notes.", hsize=12, bsize=10.5)
callout(s, 0.5, 4.55, 9.1, 0.62, "Read with care:", "scripted recordings and our own spelling lists, so the numbers compare the flows; they are not clinical accuracy. Plain word errors drop 49.5 to 42.6.", size=11)
notes(s, "Source: flow_v2/output/frozen_vs_old.json (score_frozen.py), OIWER with a rule-based spelling list built from the scripts only. Per recording the new flow is lower on all 11. Character errors from the CER check (22.5 new, 31.1 old). Notes figures from output/notes_input_test/scores.json (11 recordings).")

# ===================================================================================================== 7 speed where
s = content_slide("Speed: where the time goes", "11 recordings, 35 minutes of audio, models already loaded. RTF = processing seconds per second of audio.")
rows = [["Process", "Seconds", "Share", "RTF"],
        ["Load audio", "2.3", "0.2%", "0.001"],
        ["Who speaks (diarization)", "4.5", "0.3%", "0.002"],
        ["Flex on every turn", "360.4", "25.8%", "0.172"],
        ["Voice print", "10.1", "0.7%", "0.005"],
        ["IndicConformer (Tamil turns)", "62.3", "4.5%", "0.030"],
        ["Note (Qwen 14B)", "956.6", "68.5%", "0.457"],
        ["Whole flow", "1,396", "100%", "0.666"]]
table(s, 0.5, 1.4, [2.6, 0.85, 0.75, 0.75], rows, size=11, row_h=0.36, head_h=0.34, highlight=7, align=["l", "c", "c", "c"])
card(s, 5.7, 1.4, 3.9, 1.0, "The note is two thirds of the time", "The 14B model writes about 15 pieces of text a second, so long notes are slow.", hsize=12.5, bsize=10.5)
card(s, 5.7, 2.5, 3.9, 1.0, "Flex runs on every turn", "It must, to decide each turn's language. That is a quarter of the time.", hsize=12.5, bsize=10.5)
card(s, 5.7, 3.6, 3.9, 0.95, "Old flow: 0.19", "304 seconds for 26 minutes. Without the note: 0.21 new, 0.135 old.", hsize=12.5, bsize=10.5)
callout(s, 0.5, 4.7, 9.1, 0.47, "Existing target:", "RTF below 0.25. Today the flow meets it only without the note step.", size=11)
notes(s, "Source: flow_v2/output/final_pipeline/PIPELINE_TIMING_REPORT.md. RTF = total processing seconds divided by audio seconds (as in eval_metrics.py). Old flow figures from records2_test/REPORT.md (9 recordings, 1,574 s), a different recording set.")

# ===================================================================================================== 8 speed plan
s = content_slide("Plan to bring the speed down", "Whole-flow speed after each step. Only step 1 is measured; the rest are estimates until tested.")
cd = CategoryChartData()
cd.categories = ["Today", "1 Shorter note", "2 Facts-first note", "3 Cheaper routing", "4 Faster decoding", "Old flow"]
cd.add_series("Speed (RTF)", (0.666, 0.53, 0.37, 0.28, 0.24, 0.193))
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.35), Inches(5.7), Inches(3.2), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch, 10)
ch.has_title = False
ch.has_legend = False
pl = ch.plots[0]
pl.gap_width = 60
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(10.5), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.00", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
for idx, colr in enumerate((ORANGE, TEAL, TEAL, TEAL, TEAL, "9AA5B8")):
    pt = pl.series[0].points[idx]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colr)
ch.value_axis.has_major_gridlines = True
ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
ch.value_axis.format.line.fill.background()
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 0.8, 0
ch.value_axis.tick_labels.font.size = Pt(10)
ch.category_axis.tick_labels.font.size = Pt(9.5)
card(s, 6.4, 1.4, 3.2, 0.95, "1 Shorter note", "Measured: note time down 18 to 29%.", hsize=12, bsize=10.5)
card(s, 6.4, 2.45, 3.2, 0.95, "2 Facts-first note", "The model lists facts; code writes the note. Estimated 60 to 70% less to generate.", hsize=12, bsize=10.5)
card(s, 6.4, 3.5, 3.2, 1.05, "3 and 4", "Run Flex only where needed (risky) and speed up its decoding. Both estimated.", hsize=12, bsize=10.5)
callout(s, 0.5, 4.65, 9.1, 0.52, "Check:", "each step must keep the word-mistake score at 40.1 or better and keep the facts found in the note.", size=11)
notes(s, "Measured: strict-prompt note test, output/note_speed_test/compact_results.json (225 s to 160 s over 4 notes). Steps 2 to 4 are estimates from the token and time breakdown, not tested. Old flow 0.193 from records2_test/REPORT.md.")

# ===================================================================================================== 9 known fixes
s = content_slide("Known fixes inside the new flow", "These do not change the shape. Each has a pass check.")
rows = [["Problem", "Evidence", "Pass check"],
        ["Spoken numbers stay as Tamil words, so vitals and doses can be lost", "Numbers kept: 51% direct, 86% via translation", "80% or more of numbers reach the note"],
        ["Safety check raises false 'invented dose' alarms", "Both sample notes flagged wrongly", "No false alarms on the two samples"],
        ["Older doctor voice prints are ignored", "8 of 10 stored prints use a retired model", "Re-record; labels right 90% or more"],
        ["Note step is slow", "0.457 of the 0.666 total", "Cause found, then a seconds target"],
        ["Speaker model not final (Nemotron or pyannote)", "Accuracy tie; voice match fell on sample 1 (0.44)", "Decided on the test set"],
        ["Language rule tuned on the same recordings", "70% Latin-letter rule", "Re-tuned on the test set"]]
table(s, 0.5, 1.35, [3.6, 3.0, 2.5], rows, size=10, row_h=0.44, head_h=0.32)
callout(s, 0.5, 4.7, 9.1, 0.48, "Also behind the old flow:", "speakers counted right in 10 of 11 (old 11 of 11), and speed (slides 7, 8).", size=11)
notes(s, "Source: flow_v2/FLOW_V1_FROZEN.md section 4; notes_input_test (numbers kept); voiceprint audit log.")

# ===================================================================================================== 10 targets by phase
s = content_slide("Targets by phase", "A phase is passed only when every target in its row is met on our own test set.")
rows = [["Phase and weeks", "What we aim for", "How we get there"],
        ["0  Get ready\nWeeks 1 to 2", "A test set of 8 to 10 visits with correct text, speaker times and doctor-written notes. Real starting scores.", "Tamil reader and doctor named; spelling rules agreed"],
        ["1  Fix and speed up\nWeeks 2 to 8", "Numbers kept 80% or more. No false alarms. Doctor labels 90%. Speakers right 95%. Wrong speaker time 12% or less. Score no worse than 40. Speed 0.35, then 0.25.", "Number converter; safety fix; new voice prints; shorter and facts-first notes; cheaper routing"],
        ["2  Train on our recordings\nWeeks 5 to 14", "Word-mistake score 33 or less (goal 25). Characters wrong 23% or less. Key items right 95%.", "About 25 hours of consented visits, corrected by a Tamil reader. Early check after 5 hours"],
        ["3  Compare with competitors\nWeeks 14 to 18", "Score 25 or less and within 5 points of the best competitor on our recordings.", "Run two or more competitors on the same test set"],
        ["4  Improve further\nAfter week 18", "Key items 99%. Doctor labels 98%. Clinical speech score 20 or less.", "Second training round on the hardest visits"]]
table(s, 0.5, 1.4, [1.9, 4.5, 2.7], rows, size=10, row_h=0.62, head_h=0.32, bold_first=True)
tb(s, 0.5, 4.95, 9.1, 0.3, "If a check fails we stop and fix before moving on. Phase 2 needs the data on slide 14.", size=11, color=GREY)
notes(s, "Source: flow_v2/STAGED_ROADMAP.md, FINE_TUNING_PLAN.md, targets.json. Week numbers count from the start date in Scribe_Tracker_v2.xlsx (sheet Plan).")

# ===================================================================================================== 11 targets numbers
s = content_slide("The targets in numbers", "Minimum is what a phase must reach. Goal is what we expect. Best case is the best we can credibly aim for.")
rows = [["Area", "Measure", "Today", "Minimum", "Goal", "Best case"],
        ["Speech", "Word-mistake score (lower is better)", "40.1", "33", "25", "20"],
        ["Speech", "Plain word errors, %", "42.6", "39", "31", "26"],
        ["Speech", "Wrong characters, %", "22.5", "23", "18", "15"],
        ["Speech", "Numbers that reach the note, %", "51", "80", "90", "95"],
        ["Speech", "Medicine, dose, number items right or flagged, %", "-", "95", "98", "99"],
        ["Speakers", "Wrong speaker time, %", "-", "12", "10", "8"],
        ["Speakers", "Visits with right speaker count, %", "90.9", "95", "97", "99"],
        ["Speakers", "Doctor and Patient labelled right, %", "-", "90", "95", "98"],
        ["Notes", "Overlap with doctor's note (ROUGE-1)", "0.42*", "0.42", "0.47", "-"],
        ["Notes", "Statements supported by the visit, %", "-", "95", "98", "-"],
        ["Speed", "Time per second of audio (lower is faster)", "0.67", "0.35", "0.25", "0.20"]]
table(s, 0.5, 1.4, [1.0, 4.3, 0.95, 0.95, 0.95, 0.95], rows, size=10, row_h=0.285, head_h=0.3, bold_first=True, align=["l", "l", "c", "c", "c", "c"])
tb(s, 0.5, 4.95, 9.1, 0.3, "- means not measured or no target yet. *From two notes only. Full list with how each is measured: Scribe_Tracker_v2.xlsx, sheet Targets.", size=10, color=GREY)
notes(s, "Source: flow_v2/targets.json and Scribe_Tracker_v2.xlsx. Today = new flow on 11 scripted recordings. Speech minimums use about three quarters of today's score; they are re-checked after the test set is measured (Phase 0). Goal and best case for numbers kept are our own.")

# ===================================================================================================== 12 competitors chart
s = content_slide("Where we stand against competitors", "Public Tamil scoreboard: 14 systems on general phone calls. Lower is better.")
systems = [("Sarvam Audio", 14.2, "c"), ("Saarika 2.5", 14.9, "c"), ("Gemini 3 Pro", 15.7, "c"), ("Amazon Transcribe", 19.3, "c"), ("Gemini 3 Flash", 19.9, "c"),
           ("Indic Conformer (our Tamil engine)", 19.9, "o"), ("ElevenLabs Scribe v2", 20.4, "c"), ("Microsoft", 28.0, "c"), ("Us: goal", 25.0, "u"),
           ("Us: minimum", 33.0, "u"), ("Us: today (own test)", 40.1, "u"), ("OmniASR 7B", 43.1, "o"), ("OmniASR 1B", 49.0, "o"), ("GPT-4o Mini Transcribe", 51.9, "c"),
           ("AssemblyAI", 57.4, "c"), ("GPT-4o Transcribe", 64.2, "c"), ("Deepgram Nova 3", 67.8, "c")]
systems.sort(key=lambda r: r[1])
cd = CategoryChartData()
cd.categories = [r[0] for r in systems]
cd.add_series("Score", [r[1] for r in systems])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.5), Inches(1.3), Inches(6.2), Inches(3.9), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch, 9.5)
ch.has_title = False
ch.has_legend = False
pl = ch.plots[0]
pl.gap_width = 35
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(9.5), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
colour = {"c": "9AA5B8", "o": "5FB8B3", "u": ORANGE}
for idx, r in enumerate(systems):
    pt = pl.series[0].points[idx]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colour[r[2]])
ch.category_axis.reverse_order = True
ch.category_axis.tick_labels.font.size = Pt(9.5)
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 80, 0
card(s, 6.9, 1.4, 2.7, 1.45, "Systems we would beat", ["Score 33: 6 of 14", "Score 25: 7 of 14", "Score 20: 8 of 14"], hsize=12, bsize=11)
card(s, 6.9, 2.95, 2.7, 1.2, "Colour key", "Orange bars are us. Teal bars are open-source engines. Grey are paid systems.", hsize=12, bsize=10.5)
callout(s, 6.9, 4.25, 2.7, 0.95, "Guide only:", "a different test from ours. The fair comparison is Phase 3.", size=10.5)
notes(s, "Source: Voice of India benchmark, arXiv 2604.19151, Tamil scores for 14 systems (scored with human-reviewed spelling lists on telephone conversations). Our bars are targets and one own-test score; they are not measured on the same data.")

# ===================================================================================================== 13 beat
s = content_slide("How we match or beat competitors", "What we can honestly claim at each phase.")
card(s, 0.5, 1.4, 2.2, 2.2, "Phase 1", ["Open-source, on-site system comparable to open-source baselines.", "", "No claim against commercial systems yet."], hsize=13, bsize=10.5)
card(s, 2.85, 1.4, 2.2, 2.2, "Phase 2", ["After training on our own recordings: score 33, then 25.", "", "Ahead of 6 to 7 of the 14 listed systems, on the public scale."], hsize=13, bsize=10.5)
card(s, 5.2, 1.4, 2.2, 2.2, "Phase 3", ["Competitors scored on our recordings, same method.", "", "The first fair ranking on clinical Tamil."], hsize=13, bsize=10.5)
card(s, 7.55, 1.4, 2.05, 2.2, "Phase 4", ["Win on medicine names, doctor labels and privacy.", "", "General Tamil only if the data allows."], hsize=13, bsize=10.5)
callout(s, 0.5, 3.8, 9.1, 0.6, "Where we can win:", "medicine and dose accuracy, doctor and patient labels, and privacy (audio and notes stay on our machines).", size=11)
callout(s, 0.5, 4.52, 9.1, 0.6, "Do not promise:", "beating the best general systems on general Tamil; it would need far more data than we plan to collect.", size=11)
notes(s, "Source: flow_v2/STAGED_ROADMAP.md, TARGETS_v1.md, Voice of India benchmark (arXiv 2604.19151).")

# ===================================================================================================== 14 people and data
s = content_slide("What we need: people and data", "When it is needed, the effort (estimates), cheaper options and cost.")
rows = [["Need", "When", "Effort (estimate)", "Cheaper or other option", "Cost"],
        ["Tamil reader", "Test set weeks 1 to 2; training data weeks 4 to 10", "4 to 20 h for the test set; 50 to 100 h for 25 h of audio", "The computer writes a draft first. Free tools: Label Studio, ELAN", "Staff time, or a company (quote needed)"],
        ["Doctor", "Weeks 1 to 2, 8, 16 to 18", "About 1 day, then half a day twice", "An AI draft of the notes that the doctor only corrects", "Staff time"],
        ["Engineer", "Weeks 1 to 18", "About one person full time", "Drop Phase 4 to shorten", "Staff time"],
        ["Recordings with patient consent", "From week 3; 5 hours by week 5", "20 to 25 hours; consent and secure storage", "Public Tamil data is free but gave only about 6% in a Hindi study", "Public: free. Ours: staff time"]]
table(s, 0.5, 1.35, [1.5, 1.8, 2.0, 2.3, 1.5], rows, size=10, row_h=0.68, head_h=0.32, bold_first=True)
callout(s, 0.5, 4.68, 9.1, 0.5, "Needed now:", "the Tamil reader, the doctor and the access requests (next slide). The rest can wait for its phase.", size=11)
notes(s, "Source: flow_v2/FINE_TUNING_PLAN.md and Scribe_Tracker_v2.xlsx sheet Resources. Hour figures are estimates (2 to 4 reader-hours per audio hour when correcting a draft, 6 to 10 typing from scratch). No prices are assumed anywhere.")

# ===================================================================================================== 15 computers etc
s = content_slide("What we need: computers, access, tools and competitors", "Most of it is free. Paid items say so; no prices are assumed.")
rows = [["Need", "When", "Really needed?", "Cheaper or other option", "Cost"],
        ["Access approvals (Tamil model, public Tamil dataset)", "Ask in week 1", "Yes", "None", "Free"],
        ["Licence check of every model", "Weeks 1 to 2", "Yes", "None (one model has its own licence)", "Staff time; legal fees if outsourced (quote)"],
        ["GPU computer for training", "Weeks 5 to 12", "Only if our card is too small", "Our own card first; rent a cloud GPU only if it falls short", "Own card: none. Cloud: per hour (quote)"],
        ["Competitor systems for the comparison", "Weeks 14 to 16", "Can wait", "Use the public scoreboard until a budget is agreed; test free engines first", "Pay per use (quote); privacy approval"],
        ["Software (training, local AI, scoring)", "As needed", "Yes", "None needed", "Free (open source)"]]
table(s, 0.5, 1.35, [2.3, 1.2, 1.1, 2.7, 1.8], rows, size=10, row_h=0.56, head_h=0.32, bold_first=True)
callout(s, 0.5, 4.72, 9.1, 0.46, "Check before paying:", "a cloud GPU and competitor systems may not be needed; the week 2 to 3 training test decides the first.", size=11)
notes(s, "Source: Scribe_Tracker_v2.xlsx sheet Resources. Cost classes only (free, staff time, quote needed). Competitor tests need approval before any patient audio leaves our machines.")

# ===================================================================================================== 16 next two weeks
s = content_slide("Next two weeks, and what we do not know yet", "")
card(s, 0.5, 1.2, 4.45, 3.1, "Next two weeks", [
    "1. Name the Tamil reader and the doctor.",
    "2. Ask for access to the Tamil model and the public Tamil dataset.",
    "3. Run the licence check.",
    "4. Build the Tamil number converter and fix the safety check.",
    "5. Record the doctors' voices again and re-test who-is-the-doctor.",
    "6. Start the test set."], hsize=14, bsize=12.5)
card(s, 5.15, 1.2, 4.45, 3.1, "What we do not know yet", [
    "All tests used 11 scripted recordings, not real consultations.",
    "No hand-checked texts or speaker times yet.",
    "Reference notes exist for 2 recordings only.",
    "Speed steps after the shorter note are estimates.",
    "The training plan uses Hindi results; Tamil may gain less."], hsize=14, bsize=12.5)
callout(s, 0.5, 4.5, 9.1, 0.5, "Tracker:", "Scribe_Tracker_v2.xlsx follows every target, task, resource and date.", size=11)
notes(s, "Source: WORK_LOG_2026-10-23.md sections 6 and 7; SUMMARY_FOR_TEAM.docx.")

# ===================================================================================================== 17 glossary
s = content_slide("Glossary: terms in this update", "Plain-language meanings. 'Better is' shows which direction is good.")
rows = [["Term", "Meaning", "Better is"],
        ["Word-mistake score (OIWER)", "Share of words wrong, not counting valid spelling differences. Scored with our own spelling lists.", "Lower"],
        ["Speed (RTF)", "Processing seconds per second of audio. 0.25 means a 10-minute visit takes 2.5 minutes.", "Lower"],
        ["Wrong speaker time (DER)", "Share of time given to the wrong speaker, or to nobody.", "Lower"],
        ["Voice print", "A stored voice sample of the doctor, used to tell Doctor from Patient.", "-"],
        ["IndicConformer", "The Tamil speech engine we already use.", "-"],
        ["Flex", "A newer speech engine that keeps English words in English letters.", "-"],
        ["ROUGE-1", "How many words a note shares with a doctor-written note.", "Higher"],
        ["Supported statements", "Share of statements in the note that the visit supports.", "Higher"],
        ["Test set", "A few visits with correct text and doctor-written notes, used only for scoring.", "-"]]
table(s, 0.5, 1.35, [2.3, 5.9, 0.9], rows, size=10, row_h=0.36, head_h=0.3, bold_first=True, align=["l", "l", "c"])
notes(s, "Plain-language glossary for the terms used in this update.")

prs.save(str(OUT))
print("saved", OUT.name, "slides:", len(prs.slides))
