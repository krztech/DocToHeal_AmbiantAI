"""One-off: 'baseline' -> 'starting score' wording in deck sources, tracker sources and Scribe_Tracker_v3.xlsx."""
from pathlib import Path
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
SUBS = [
    ("Baseline and fixes", "Starting scores and fixes"),
    ("Baseline scorecard; blank targets set", "Starting scorecard on real visits; blank targets set"),
    ("Baseline scorecard", "Starting scorecard on real visits"),
    ("baseline scorecard", "starting scorecard"),
    ("Baseline measured", "Starting scores measured"),
    ("baseline measured on the test set", "starting scores measured on the real-visit test set"),
    ("Baseline filled", "Starting scores filled"),
    ("This is the real baseline.", "This is the real starting score: re-run the existing scoring scripts on the real-visit test set."),
    ("The week 2 baseline on the test set replaces today's figures", "The week 2 starting scores on the real-visit test set replace today's scripted-set figures"),
    ("better than the week 2 baseline", "better than the week 2 starting score"),
    ("better than the baseline", "better than the starting score"),
    ("better than baseline", "better than the starting score"),
    ("against the baseline", "against the starting scores"),
    ("times the baseline", "times the starting score"),
    ("week 2 baseline", "week 2 starting score"),
]
def sub(s):
    for a, b in SUBS:
        s = s.replace(a, b)
    return s

for f in ("deck_content.py", "build_deck_detailed.py", "build_deck_manager.py", "build_tracker2.py", "patch_tracker3.py", "build_tracker3.py", "patch_weekly.py"):
    p = HERE / f; t = p.read_text(encoding="utf-8"); n = sub(t)
    if n != t:
        p.write_text(n, encoding="utf-8"); print("updated", f)

wb = load_workbook(HERE / "Scribe_Tracker_v3.xlsx")
cnt = 0
for ws in wb:
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str):
                n = sub(c.value)
                if n != c.value:
                    c.value = n; cnt += 1
P = wb["Plan"]
for r in range(5, 40):
    if str(P.cell(row=r, column=1).value) == "2.2":
        P.cell(row=r, column=3).value = "Score the current and proposed flow on the real-visit test set (re-run the existing scoring scripts) and enter the results in Targets"
        cnt += 1
wb.calculation.fullCalcOnLoad = True
wb.save(HERE / "Scribe_Tracker_v3.xlsx")
print("xlsx cells changed", cnt)
