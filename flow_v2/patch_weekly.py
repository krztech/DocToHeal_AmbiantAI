"""Adds the 'Weekly deliverables' sheet to Scribe_Tracker_v3.xlsx from deck_content.DELIVERABLES (same rows as slides 11-12).
Status of each deliverable is worked out from the Plan sheet.  Run with flow_v2/.venv_docs, then recalculate through LibreOffice."""
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import deck_content as C

HERE = Path(__file__).resolve().parent
PATH = HERE / "Scribe_Tracker_v3.xlsx"
F, NAVY = "Arial", "1F2A44"
thin = Side(style="thin", color="C8CED8")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
WRAP = Alignment(wrap_text=True, vertical="top")
WEEK_FILL = {"Week 1": "DDF1F0", "Week 2": "E4EAF5", "Week 3": "FCE9DB", "Week 4": "F3E9F7"}

wb = load_workbook(PATH)
if "Weekly deliverables" in wb.sheetnames:
    del wb["Weekly deliverables"]
P = wb["Plan"]
row_of = {str(P.cell(row=r, column=1).value): r for r in range(5, P.max_row + 1) if P.cell(row=r, column=1).value is not None}

W = wb.create_sheet("Weekly deliverables", 1)
W["A1"] = "Weekly deliverables"; W["A1"].font = Font(name=F, size=14, bold=True, color=NAVY)
W["A2"] = "What we hand over each week. Status works itself out from the Plan sheet: set the task status there. Dates follow the start date on the Plan sheet."
W["A2"].font = Font(name=F, size=9, italic=True)
heads = ["Ref", "Deliverable", "Who", "Done when", "Plan tasks", "Due (Friday)", "Status", "If the week check fails"]
widths = [7, 52, 22, 52, 14, 12, 13, 46]
for i, (h, w) in enumerate(zip(heads, widths), 1):
    c = W.cell(row=4, column=i, value=h)
    c.font, c.fill, c.border = Font(name=F, size=10, bold=True, color="FFFFFF"), PatternFill("solid", fgColor=NAVY), BOX
    c.alignment = Alignment(wrap_text=True, vertical="center")
    W.column_dimensions[get_column_letter(i)].width = w
W.row_dimensions[4].height = 28


def put(r, c, v, bold=False, fill=None, fmt=None, color="000000"):
    x = W.cell(row=r, column=c, value=v)
    x.font, x.border, x.alignment = Font(name=F, size=10, bold=bold, color=color), BOX, WRAP
    if fill:
        x.fill = PatternFill("solid", fgColor=fill)
    if fmt:
        x.number_format = fmt
    return x


def status(tasks):
    cells = [f"Plan!$I${row_of[t]}" for t in tasks]
    done = ",".join(f'{c}="Done"' for c in cells)
    stuck = ",".join(f'{c}="Stuck"' for c in cells)
    going = ",".join(f'OR({c}="Done",{c}="Doing")' for c in cells)
    return f'=IF(AND({done}),"Done",IF(OR({stuck}),"Stuck",IF(OR({going}),"Doing","Not started")))'


CHECK = {"Week 1": ("1.A", None), "Week 2": ("2.9", ["2.9"]), "Week 3": ("3.5", ["3.5"]), "Week 4": ("4.9", ["4.9"])}
r = 5
first_rows = []
for k, (wk, (dates, focus, items)) in enumerate(C.DELIVERABLES.items(), start=1):
    fill = WEEK_FILL[wk]
    hr = r
    for c in range(1, 9):
        put(hr, c, None, fill=fill)
    r += 1
    r0 = r
    for n, (what, who, done, tasks) in enumerate(items, start=1):
        put(r, 1, f"D{k}.{n}", fill=fill); put(r, 2, what, bold=True); put(r, 3, who); put(r, 4, done)
        put(r, 5, ", ".join(tasks)); put(r, 6, f"=Plan!$B$2+7*{k - 1}+4", fmt="dd-mmm-yy"); put(r, 7, status(tasks)); put(r, 8, None)
        r += 1
    # week check row, from GATES
    gate = C.GATES[k - 1]
    put(r, 1, f"D{k}.C", fill=fill); put(r, 2, f"Week {k} check", bold=True); put(r, 3, "Team lead"); put(r, 4, "Pass if: " + gate[1])
    put(r, 5, ", ".join(CHECK[wk][1]) if CHECK[wk][1] else "-")
    put(r, 6, f"=Plan!$B$2+7*{k - 1}+4", fmt="dd-mmm-yy")
    put(r, 7, status(CHECK[wk][1]) if CHECK[wk][1] else f'=IF(COUNTIF(G{r0}:G{r - 1},"Done")={len(items)},"Done","Not started")')
    put(r, 8, gate[2])
    r1 = r
    W.merge_cells(start_row=hr, start_column=1, end_row=hr, end_column=8)
    W.cell(row=hr, column=1).value = (f'="{wk}: {focus}  ("&TEXT(Plan!$B$2+7*{k - 1},"d mmm")&" to "&TEXT(Plan!$B$2+7*{k - 1}+4,"d mmm")&")   -   "'
                                      f'&COUNTIF(G{r0}:G{r1 - 1},"Done")&" of {len(items)} deliverables done"')
    W.cell(row=hr, column=1).font = Font(name=F, size=11, bold=True, color=NAVY)
    W.row_dimensions[hr].height = 22
    r += 2
last = r - 2
for text, col in (("Done", "A9D08E"), ("Doing", "FFE699"), ("Stuck", "F4B6B6")):
    W.conditional_formatting.add(f"G5:G{last}", FormulaRule(formula=[f'G5="{text}"'], fill=PatternFill("solid", bgColor=col, fgColor=col)))
W.freeze_panes = "C5"
wb.calculation.fullCalcOnLoad = True
wb.save(PATH)
print("saved; last row", last)
