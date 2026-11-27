"""Shared template for the detailed deck and the manager deck (26 Oct 2026).

One look for every slide: accent stripe, title, one-line takeaway under the title, section tag top right,
body, one labelled bar at the bottom (Takeaway / Risk / Decision / Note), footer with page number.

One naming set, used in both decks and in Scribe_Tracker_v3.xlsx:
  Flows   : "Current flow" (live until 22 Oct)  and  "Proposed flow" (tested 23 Oct, not live).
  Steps   : Load audio, Diarization, Speaker labelling, Silero trim, Language ID, Speech to text, Normalisation,
            Translation, Note drafting, Safety check, Clinician review.
  Scores  : OIWER, WER, CER, DER, JER, RTF (speed), ROUGE.
  Levels  : Minimum, Goal, Best case.
"""
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

NAVY, TEAL, MINT, GREY, PALE, PEACH, ORANGE, CARD = "1F2A44", "0E8F8A", "6FE0DA", "5B6577", "C9D3E3", "FCE9DB", "E8833A", "2B3A5C"
LIGHT_TEAL = "DDF1F0"
FONT = "Calibri"
rgb = lambda h: RGBColor.from_string(h)

BAR_COLOURS = {"Takeaway": TEAL, "Risk": ORANGE, "Decision": ORANGE, "Note": GREY}


class Deck:
    def __init__(self, foot):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(10), Inches(5.625)
        self.layout = self.prs.slide_layouts[6]
        self.foot = foot
        self.n = 0

    # ------------------------------------------------------------------ primitives
    def _new(self, dark=False):
        s = self.prs.slides.add_slide(self.layout)
        for ph in list(s.placeholders):
            ph._element.getparent().remove(ph._element)
        if dark:
            s.background.fill.solid()
            s.background.fill.fore_color.rgb = rgb(NAVY)
        self.n += 1
        return s

    def rect(self, s, x, y, w, h, fill=None, line=None, lw=1.25, dash=False, name=None):
        r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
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

    def tb(self, s, x, y, w, h, paras, size=11, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, name=None, space=0):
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

    def stripe(self, s, w=0.18):
        self.rect(s, 0, 0, w, 5.625, fill=TEAL, line=TEAL, name="Accent stripe")

    def notes(self, s, text):
        s.notes_slide.notes_text_frame.text = text

    # ------------------------------------------------------------------ slide types
    def cover(self, eyebrow, title, subtitle, stats):
        s = self._new(dark=True)
        self.stripe(s, 0.3)
        self.tb(s, 0.8, 0.6, 8.5, 0.3, eyebrow, size=12, bold=True, color=MINT, name="Eyebrow")
        self.tb(s, 0.8, 1.0, 8.6, 1.3, title, size=32, bold=True, color="FFFFFF", name="Title")
        self.tb(s, 0.8, 2.4, 8.4, 0.9, subtitle, size=15, color=PALE, name="Subtitle")
        w = 8.4 / len(stats) - 0.15
        for i, (v, lab) in enumerate(stats):
            x = 0.8 + i * (w + 0.15)
            self.rect(s, x, 3.5, w, 1.3, fill=CARD, line=TEAL, lw=1.5, name="Stat card")
            self.tb(s, x + 0.1, 3.6, w - 0.2, 0.6, v, size=24, bold=True, color=MINT, align=PP_ALIGN.CENTER, name="Stat value")
            self.tb(s, x + 0.1, 4.21, w - 0.2, 0.55, lab, size=12, color=PALE, align=PP_ALIGN.CENTER, name="Stat label")
        return s

    def divider(self, eyebrow, title, subtitle):
        s = self._new(dark=True)
        self.stripe(s, 0.3)
        self.tb(s, 0.8, 1.6, 8.5, 0.3, eyebrow, size=12, bold=True, color=MINT, name="Eyebrow")
        self.tb(s, 0.8, 2.0, 8.6, 0.9, title, size=34, bold=True, color="FFFFFF", name="Title")
        self.tb(s, 0.8, 3.0, 8.4, 0.9, subtitle, size=15, color=PALE, name="Subtitle")
        return s

    def content(self, title, subtitle="", tag=""):
        s = self._new()
        self.stripe(s)
        self.tb(s, 0.5, 0.28, 8.2, 0.55, title, size=24, bold=True, name="Title")
        if subtitle:
            self.tb(s, 0.5, 0.88, 9.1, 0.3, subtitle, size=12.5, color=GREY, name="Subtitle")
        if tag:
            self.tb(s, 7.4, 0.1, 2.2, 0.22, tag.upper(), size=9, bold=True, color=TEAL, align=PP_ALIGN.RIGHT, name="Section tag")
        self.tb(s, 0.5, 5.3, 6.0, 0.22, self.foot, size=9, color=GREY, name="Footer")
        self.tb(s, 8.8, 5.3, 0.8, 0.22, str(self.n), size=9, color=GREY, align=PP_ALIGN.RIGHT, name="Page number")
        return s

    def bar(self, s, label, text, y=4.7, h=0.5, size=11):
        col = BAR_COLOURS.get(label, TEAL)
        self.rect(s, 0.5, y, 9.1, h, fill=PEACH if col == ORANGE else LIGHT_TEAL, name="Bottom bar")
        self.tb(s, 0.65, y + 0.04, 8.8, h - 0.08, [[(label + ": ", {"bold": True, "color": col}), (text, {})]], size=size,
                anchor=MSO_ANCHOR.MIDDLE, name="Bottom bar text")

    def card(self, s, x, y, w, h, head, body, hsize=13, bsize=10.5, hcolor=TEAL, fill="FFFFFF"):
        self.rect(s, x, y, w, h, fill=fill, line=hcolor, name="Card")
        self.tb(s, x + 0.12, y + 0.07, w - 0.24, 0.3, head, size=hsize, bold=True, color=hcolor, name="Card head")
        if isinstance(body, list) and len(body) > 1:
            body = ["• " + b if b else b for b in body]
        self.tb(s, x + 0.12, y + 0.4, w - 0.24, h - 0.46, body, size=bsize, name="Card body", space=4)

    # ------------------------------------------------------------------ table
    @staticmethod
    def _border(cell, color="D9DEE6", w=6350):
        tcPr = cell._tc.get_or_add_tcPr()
        for old in [c for c in tcPr if c.tag in (qn("a:lnL"), qn("a:lnR"), qn("a:lnT"), qn("a:lnB"))]:
            tcPr.remove(old)
        for i, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
            ln = etree.Element(qn(tag), w=str(w), cap="flat", cmpd="sng", algn="ctr")
            sf = etree.SubElement(ln, qn("a:solidFill"))
            etree.SubElement(sf, qn("a:srgbClr"), val=color)
            etree.SubElement(ln, qn("a:prstDash"), val="solid")
            tcPr.insert(i, ln)

    def table(self, s, x, y, widths, rows, size=10, row_h=0.3, head_h=0.32, bold_first=False, highlight=None, align=None, shade=None):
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
                for k, line in enumerate(str(rows[i][j]).split("\n")):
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
                if i == 0:
                    c.fill.fore_color.rgb = rgb(NAVY)
                elif highlight is not None and i == highlight:
                    c.fill.fore_color.rgb = rgb(LIGHT_TEAL)
                elif shade and (i, j) in shade:
                    c.fill.fore_color.rgb = rgb(shade[(i, j)])
                else:
                    c.fill.fore_color.rgb = rgb("FFFFFF")
                self._border(c)
        return shape

    # ------------------------------------------------------------------ flow diagram
    def seg(self, s, x1, y1, x2, y2, head=False):
        cn = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        cn.line.color.rgb = rgb(TEAL)
        cn.line.width = Pt(1.5)
        if head:
            etree.SubElement(cn.line._get_or_add_ln(), qn("a:tailEnd"), type="triangle")

    def flow_box(self, s, x, y, num, name, desc, note="", state="same", w=1.6, h=1.3):
        """state: same (white), changed (teal tint), fix (orange outline), removed (grey dashed), end (grey dashed)."""
        fill, line, dash = "FFFFFF", TEAL, False
        if state == "changed":
            fill = LIGHT_TEAL
        elif state == "fix":
            line = ORANGE
        elif state in ("removed", "end"):
            line, dash = "8A93A6", True
        self.rect(s, x, y, w, h, fill=fill, line=line, lw=1.5, dash=dash, name="Flow box")
        self.tb(s, x + 0.05, y + 0.04, w - 0.1, 0.28, f"{num}  {name}" if num else name, size=11.5, bold=True, name="Box head")
        self.tb(s, x + 0.05, y + 0.32, w - 0.1, 0.5, desc, size=9.5, color=GREY, name="Box text")
        if note:
            self.tb(s, x + 0.05, y + 0.8, w - 0.1, 0.48, note, size=9.5, bold=True, color=ORANGE if state == "fix" else TEAL, name="Box note")

    def draw_flow(self, s, boxes, label1, label2):
        """boxes: list of up to 10 tuples (name, desc, note, state); numbered 1..n. Row 1 = first five, row 2 = rest."""
        xs = [0.5, 2.37, 4.24, 6.11, 7.98]
        y1, y2 = 1.5, 3.1
        self.tb(s, 0.5, 1.26, 6, 0.22, label1, size=10, bold=True, color=TEAL)
        self.tb(s, 1.45, 2.88, 6, 0.22, label2, size=10, bold=True, color=TEAL)
        for i, (name, desc, note, state) in enumerate(boxes):
            row, col = divmod(i, 5)
            self.flow_box(s, xs[col], y1 if row == 0 else y2, i + 1 if state not in ("end",) else "", name, desc, note, state)
        n1 = min(5, len(boxes))
        for i in range(n1 - 1):
            self.seg(s, xs[i] + 1.6, y1 + 0.65, xs[i + 1], y1 + 0.65, head=True)
        for i in range(max(0, len(boxes) - 5) - 1):
            self.seg(s, xs[i] + 1.6, y2 + 0.65, xs[i + 1], y2 + 0.65, head=True)
        if len(boxes) > 5:  # elbow from end of row 1 to start of row 2
            self.seg(s, xs[4] + 0.8, y1 + 1.3, xs[4] + 0.8, 2.82)
            self.seg(s, xs[4] + 0.8, 2.82, 1.3, 2.82)
            self.seg(s, 1.3, 2.82, 1.3, y2, head=True)
        return y2

    def legend(self, s, x, y):
        items = [("FFFFFF", TEAL, False, "Same as before"), (LIGHT_TEAL, TEAL, False, "Changed"), ("FFFFFF", ORANGE, False, "Fix in the plan")]
        for fill, line, dash, text in items:
            self.rect(s, x, y + 0.04, 0.16, 0.14, fill=fill, line=line, lw=1.5)
            self.tb(s, x + 0.2, y - 0.01, 1.3, 0.22, text, size=9, color=GREY)
            x += 1.45

    def save(self, path):
        self.prs.save(str(path))
