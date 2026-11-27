"""Manager brief, 2 Nov 2026 update (short). Run with flow_v2\.venv_docs\Scripts\python.exe flow_v2\build_deck_manager_1102.py
Same template and flow slide as the 31 Oct brief. No fine-tuning before/after scores (as on 31 Oct)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from deck_common import FONT, GREY, LIGHT_TEAL, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Manager_Brief_2026-11-02.pptx"

import deck_content as C
from deck_common import FONT, GREY, LIGHT_TEAL, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Manager_Brief_2026-11-02.pptx"
d = Deck("Tamil Clinical Scribe · Manager brief · 2 Nov 2026")


def style_chart(ch, size=10):
    ch.font.name, ch.font.size = FONT, Pt(size)
    ch.font.color.rgb = rgb(NAVY)

# ====================================================================================================== 1 where we stand
s = d.content("Where we stand", "Test material is complete and a second fine-tune is done. The flow is unchanged: hybrid.", "Manager brief")
for i, (v, lab) in enumerate((("65 of 65", "new test scripts finished and turned into audio (samples 29 to 93)"),
                              ("9.2 hours", "synthetic visit audio used to fine-tune the Tamil engine again"),
                              ("20 of 200", "further scripts written (samples 95 to 114); audio renders on its own"))):
    x = 0.5 + i * 3.05
    d.rect(s, x, 1.3, 2.95, 1.2, fill=NAVY, line=TEAL, lw=1.5, name="Stat card")
    d.tb(s, x + 0.1, 1.36, 2.75, 0.5, v, size=24, bold=True, color="6FE0DA", align=PP_ALIGN.CENTER, name="Stat value")
    d.tb(s, x + 0.1, 1.9, 2.75, 0.55, lab, size=11, color="C9D3E3", align=PP_ALIGN.CENTER, name="Stat label")
d.card(s, 0.5, 2.65, 2.95, 1.9, "Done since 31 Oct", ["All 65 planned scripts finished.", "25 new voices now used in the audio.", "Second fine-tune run finished.", "Whole-visit test on our own snake-bite script."], bsize=11)
d.card(s, 3.55, 2.65, 2.95, 1.9, "Risks", ["Overall word errors still near the 39% target line, not clearly under it.", "Doctor/Patient label still near 0% on the test visit.", "All audio is synthetic."], bsize=11, hcolor=ORANGE)
d.card(s, 6.6, 2.65, 3.0, 1.9, "Decision needed", ["Confirm voice licence (CC BY-SA).", "Approve a third fine-tune on the larger set."], bsize=11, hcolor=ORANGE)
d.bar(s, "Note", "Current flow = live until 22 Oct. Trial flow = tested 23 Oct. Hybrid flow = current flow with a new engine for English words. Scores before/after fine-tuning are in the work log.", y=4.7, h=0.5, size=10)
d.notes(s, "Sources: scribe/WORK_LOG_2026-11-02.md; New_Script_Testing/ft_manifests_v2/summary.json.")

# ====================================================================================================== 2 the flows
s = d.content("The flow: current, trial and hybrid", "Same step names in all three rows. Only Speech to text differs between current and hybrid.", "Manager brief")
cols = ["Diarization", "Speaker labelling", "Silero trim", "Language ID", "Speech to text", "Normalisation", "Translation", "Note drafting", "Safety check"]
cur = ["pyannote", "Voice print", "Optional", "Whisper small", "IndicConformer + Whisper", "English words, digits", "MADLAD to English", "Qwen2.5 7B", "Note guard"]
pro = [("Nemotron 3", "changed"), ("Voice print, re-recorded", "fix"), ("Removed", "removed"), ("From Flex's own text", "changed"), ("Flex for every turn", "changed"),
       ("Adds Tamil numbers to digits", "fix"), ("Removed", "removed"), ("Qwen3 14B, strict rules", "changed"), ("Reads Tamil numbers", "fix")]
hyb = [("pyannote", "same"), ("Voice print", "same"), ("Optional", "same"), ("Whisper small", "same"), ("IndicConformer for Tamil, Flex for English", "changed"),
       ("English words, digits", "same"), ("MADLAD to English", "same"), ("Qwen2.5 7B", "same"), ("Note guard", "same")]
w, x0, H = 0.98, 0.5, 0.86
rows_y = [(1.42, "CURRENT FLOW (LIVE UNTIL 22 OCT)", [(t, "same") for t in cur]),
          (2.52, "TRIAL FLOW (TESTED 23 OCT, NOT LIVE)", pro),
          (3.62, "HYBRID FLOW (CHOSEN)", hyb)]
for y, label, items in rows_y:
    d.tb(s, 0.5, y - 0.22, 5, 0.22, label, size=10, bold=True, color=TEAL)
    for i, (txt, st) in enumerate(items):
        x = x0 + i * (w + 0.0125)
        fill, line, dash = "FFFFFF", TEAL, False
        if st == "changed":
            fill = LIGHT_TEAL
        elif st == "fix":
            line = ORANGE
        elif st == "removed":
            line, dash = "8A93A6", True
        d.rect(s, x, y, w, H, fill=fill, line=line, lw=1.25, dash=dash, name="Flow box")
        d.tb(s, x + 0.02, y + 0.02, w - 0.04, 0.34, cols[i], size=9, bold=True, align=PP_ALIGN.CENTER)
        d.tb(s, x + 0.02, y + 0.38, w - 0.04, 0.52, txt, size=8.5, color=GREY if st == "removed" else NAVY, align=PP_ALIGN.CENTER)
d.bar(s, "Takeaway", "Hybrid keeps today's steps and only swaps the English speech engine (Whisper large to Flex). Load audio and Clinician review are the same in all flows.", y=4.65, h=0.55, size=10.5)
d.notes(s, "Hybrid definition: flow_v2/run_hybrid_asr.py. Current and trial rows as in the 26 Oct manager brief.")

# ====================================================================================================== 3 what was done
s = d.content("What was done: more test material, second fine-tune", "Bigger and more varied test set; the speech engine was trained again on it.", "Manager brief")
d.card(s, 0.5, 1.3, 3.0, 2.4, "Test material", ["65 scripts done: 44 for training, 4 to tune, 17 held back.", "31 voices now in use, including the 25 new ones.", "Samples 95 to 294 (200 more) started."], bsize=10.5)
d.card(s, 3.6, 1.3, 3.0, 2.4, "Second fine-tune", ["5,655 short clips, 9.2 hours, 23 voices.", "Two settings tried; a gentle one (2 passes) worked, a longer one did not.", "Took 32 minutes."], bsize=10.5)
d.card(s, 6.7, 1.3, 2.9, 2.4, "Whole-visit test", ["Our own 6-minute snake-bite script, 4 surroundings, both flows.", "Doctor/Patient label still not working."], bsize=10.5, hcolor=ORANGE)
d.card(s, 0.5, 3.8, 9.1, 0.75, "Why it matters", "More varied scripts and voices show whether the engine learns Tamil medical speech or just our voices; held-back patients and scripts check that.", hsize=12, bsize=10.5)
d.bar(s, "Risk", "Audio is still cloned, scripted speech. Real-clinic results will be worse.", y=4.65, h=0.5, size=10.5)
d.notes(s, "Sources: ft_manifests_v2/summary.json, ft_results/train_v2_e2_lr1e5.json and train_v2_e5.json, audio_logs/ft_v2.log, daemon.log.")

# ====================================================================================================== 4 next steps
s = d.content("Decisions and next steps", "Two decisions now; the rest is staff time.", "Manager brief")
d.card(s, 0.5, 1.3, 4.4, 3.1, "Decisions needed", ["Confirm the CC BY-SA terms for the 25 voices.", "Approve a third fine-tune on the larger set.", "Name a Tamil reader to check voices and scripts.", "Approve consented recordings for the real-visit test set."], hsize=13, bsize=10.5, hcolor=ORANGE)
d.card(s, 5.1, 1.3, 4.5, 3.1, "Next steps", ["Finish scripts 115 to 294; audio renders unattended.", "Fine-tune again with about 15 visits held back.", "Fix Doctor/Patient labels.", "Listen to the cloned voices."], hsize=13, bsize=10.5)
d.bar(s, "Decision", "Paid items (cloud GPU, competitor trials) still wait for the week 4 decision of the four-week plan.", y=4.55, h=0.55, size=10.5)
d.notes(s, "Four-week plan unchanged from the 26 Oct decks.")

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
