"""Detailed review deck, 2 Nov 2026 update. Run with flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck_detailed_1031.py
Same template, section tags and step names as the 26 Oct detailed review. No fine-tuning before/after scores (by request)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_LEGEND_POSITION
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.util import Inches, Pt

import deck_content as C
from deck_common import FONT, GREY, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Detailed_Review_2026-11-02.pptx"
d = Deck("Tamil Clinical Scribe · Detailed review · 2 Nov 2026 update")


def style_chart(ch, size=10):
    ch.font.name, ch.font.size = FONT, Pt(size)
    ch.font.color.rgb = rgb(NAVY)


def column_chart(s, x, y, w, h, cats, vals, colours, vmax=75, size=10):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("v", vals)
    gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    gf.name = "Chart"
    ch = gf.chart
    style_chart(ch, size)
    ch.has_title = False
    ch.has_legend = False
    pl = ch.plots[0]
    pl.gap_width = 60
    pl.has_data_labels = True
    pl.data_labels.font.size, pl.data_labels.font.name = Pt(11), FONT
    pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
    pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    for i, c in enumerate(colours):
        pt = pl.series[0].points[i]
        pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(c)
    ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = vmax, 0
    ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
    ch.value_axis.format.line.fill.background()


def hbar_chart(s, x, y, w, h, rows, colour_of, vmax=80):
    cd = CategoryChartData()
    cd.categories = [r[0] for r in rows]
    cd.add_series("v", [r[1] for r in rows])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd)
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
    for i, r in enumerate(rows):
        pt = pl.series[0].points[i]
        pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colour_of(r))
    ch.category_axis.reverse_order = True
    ch.category_axis.tick_labels.font.size = Pt(9)
    ch.value_axis.visible = False
    ch.value_axis.has_major_gridlines = False
    ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = vmax, 0



# ====================================================================================================== 1 cover
s = d.cover("TAMIL CLINICAL SCRIBE · UPDATE OF 2 NOVEMBER 2026", "Test material complete, second fine-tune, 200 more scripts started",
        "Short detailed review, same structure as the 26 and 31 Oct reviews. Fine-tuning before/after scores are not shown here.",
        [("65 of 65", "new test scripts finished and turned into audio"), ("9.2 h", "audio used for the second fine-tune"),
         ("31", "voices in use (25 new ones included)"), ("20 of 200", "further scripts written")])
d.notes(s, "Sources: scribe/WORK_LOG_2026-11-02.md.")

# ====================================================================================================== 2 summary
s = d.content("Summary: outcomes, risks and decisions", "Test material is complete and the Tamil engine was fine-tuned again. The flow is unchanged.", "Summary")
d.card(s, 0.5, 1.3, 2.95, 2.9, "Outcomes", ["All 65 planned scripts done, with audio.", "25 new voices used in the audio generator.", "Second fine-tune finished (32 minutes).", "Whole-visit test on our own script (sample 94).", "Scripts 95 to 114 written; renders run unattended."], bsize=10.5)
d.card(s, 3.55, 1.3, 2.95, 2.9, "Risks", ["Overall word errors near the 39% target, not clearly under it.", "Doctor/Patient label still near 0% on the test visit.", "Audio is cloned and scripted.", "A longer fine-tune made results worse."], bsize=10.5, hcolor=ORANGE)
d.card(s, 6.6, 1.3, 3.0, 2.9, "Decisions needed", ["Accept CC BY-SA terms for the 25 voices.", "Approve a third fine-tune on the larger set.", "Name a Tamil reader for voices and scripts.", "Approve consented recordings for a real-visit test set."], bsize=10.5, hcolor=ORANGE)
d.bar(s, "Note", "Names: Current flow (live until 22 Oct), Trial flow (tested 23 Oct, not live), Hybrid flow (current flow with Flex for English words).", y=4.4, h=0.7)
d.notes(s, "Sources: WORK_LOG_2026-11-02.md.")

# ====================================================================================================== 3 flow
hybrid = [("Load audio", "Read the recording", "", "same"),
          ("Diarization", "pyannote marks who spoke when", "", "same"),
          ("Speaker labelling", "Doctor or Patient, from a stored voice print", "Guessed if no print", "same"),
          ("Silero trim", "Cuts each turn down to speech", "Optional", "same"),
          ("Language ID", "Whisper small picks each turn's language", "", "same"),
          ("Speech to text", "IndicConformer for Tamil, Flex for English", "New: Flex replaces Whisper large", "changed"),
          ("Normalisation", "English words and digits put back", "", "same"),
          ("Translation", "MADLAD turns the text into English", "", "same"),
          ("Note drafting", "Qwen2.5 7B writes the note from the English", "", "same"),
          ("Clinician review", "A person reads the note", "", "end")]
s = d.content("Hybrid flow (chosen)", "The current flow with one change: Flex reads the English turns instead of Whisper large.", "Flow")
d.draw_flow(s, hybrid, "FRONT END: WHO SPOKE, AND IN WHICH LANGUAGE", "TEXT AND NOTE: WHAT WAS SAID, IN ENGLISH")
d.legend(s, 5.2, 1.26)
d.bar(s, "Takeaway", "Every other step stays as in the current flow, so the risk is small. The hybrid flow was tested on the same 27 scripts in four surroundings.", y=4.6, h=0.55, size=10.5)
d.notes(s, "Definition: flow_v2/run_hybrid_asr.py (old flow's segments and Tamil text; English-labelled turns re-transcribed by Indic-Transcribe Flex).")

# ====================================================================================================== 4 fine-tuning
s = d.content("Fine-tuning, second round: what we trained and how", "Same Tamil engine, trained on a bigger and more varied set. Set-up only; scores are not in this deck.", "Plan")
rows = [["Item", "What we did"],
        ["Training data", "44 visits, 5,655 short clips, 9.2 hours, 23 voices (earlier round: 2.2 hours)"],
        ["Held back", "4 visits to tune; 11 visits with unseen patients and 6 with unseen scripts to test; busy clinic never trained on"],
        ["Run 1", "5 passes, learning rate 3e-5, 880 steps, 91 minutes. Worse than the untrained engine on held-back clips"],
        ["Run 2 (used)", "2 passes, learning rate 1e-5, 352 steps, 32 minutes, 17.8 GB of graphics memory"],
        ["Whole-visit test", "Sample 94 (our snake-bite script, about 6 minutes), both flows, 4 surroundings"],
        ["Next round", "Continue from run 2, 2 passes at 1e-5 or lower, add new samples, hold out about 15 visits"]]
d.table(s, 0.5, 1.3, [1.8, 7.3], rows, size=10, row_h=0.45, head_h=0.3, bold_first=True)
d.bar(s, "Risk", "A longer run with a higher learning rate overfits our synthetic voices. Keep rounds short and test on unseen patients and scripts.", y=4.55, h=0.55, size=10.5)
d.notes(s, "Sources: ft_manifests_v2/summary.json, ft_results/train_v2_e5.json, train_v2_e2_lr1e5.json. Before/after scores in WORK_LOG_2026-11-02.md only.")

# ====================================================================================================== 5 test material
s = d.content("Test material: 65 scripts done, 200 more started", "Scripts, voices and overnight rendering.", "Plan")
d.card(s, 0.5, 1.3, 3.0, 2.5, "Scripts", ["Samples 29 to 93 (65) finished, each with Tamil, English, note and check list.", "Sample 94 is our own snake-bite script.", "Samples 95 to 294 from a pasted table of 200 scenarios; 20 written."], bsize=10)
d.card(s, 3.6, 1.3, 3.0, 2.5, "Voices", ["31 voices in the pool: 25 new (5 doctors, 20 patients) plus earlier doctors, patients and 2 guests.", "Companions (teacher, neighbour, babysitter) get a voice of the right gender."], bsize=10)
d.card(s, 6.7, 1.3, 2.9, 2.5, "Audio rendering", ["A background queue renders each sample in 4 surroundings once its script passes the checker.", "6 to 10 minutes per sample; restarts after a power cut."], bsize=10)
d.bar(s, "Risk", "Rendering is the slow step: about 200 samples at 6 to 10 minutes each is a day or more of machine time.", y=4.0, h=0.6, size=10.5)
d.notes(s, "Sources: New_Script_Testing/scenarios_95_294.tsv, render_daemon.sh, audio_logs/daemon.log, generate_clinic.py --voice-pool all.")

# ====================================================================================================== 6 decisions
s = d.content("Risks and decisions needed", "Four risks to watch; four decisions to take now.", "Resources")
d.card(s, 0.5, 1.3, 4.5, 3.1, "Risks", ["Overall word errors near the 39% target, worse in a busy clinic.", "Doctor/Patient label near 0% on the test visit.", "All audio is cloned and scripted.", "Voice licence (CC BY-SA) and consent not stated."], bsize=10.5, hcolor=ORANGE)
d.card(s, 5.1, 1.3, 4.5, 3.1, "Decisions needed", ["Accept CC BY-SA terms for the 25 voices.", "Approve a third fine-tune on the larger set.", "Name a Tamil reader for voices and scripts.", "Approve consented recordings for a real-visit test set."], bsize=10.5, hcolor=ORANGE)
d.bar(s, "Decision", "Next: finish scripts 115 to 294, fine-tune again, fix Doctor/Patient labels, listen to the cloned voices.", y=4.55, h=0.55, size=10.5)
d.notes(s, "Four-week plan unchanged from the 26 Oct deck.")

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
