"""Manager brief, 31 Oct 2026 update. Run with flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck_manager_1031.py
Same template, step names and slide order as the 26 Oct manager brief; new: hybrid flow choice, provider scores, Dubai AI Festival, voices and scripts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

import deck_content as C
from deck_common import FONT, GREY, LIGHT_TEAL, NAVY, ORANGE, TEAL, Deck, rgb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Tamil_Clinical_Scribe_Manager_Brief_2026-10-31.pptx"
d = Deck("Tamil Clinical Scribe · Manager brief · 31 Oct 2026")


def style_chart(ch, size=10):
    ch.font.name, ch.font.size = FONT, Pt(size)
    ch.font.color.rgb = rgb(NAVY)


# ====================================================================================================== 1 where we stand
s = d.content("Where we stand", "We chose the hybrid flow; test material grew; the market check is done. Speech scores are still above target.", "Manager brief")
for i, (v, lab) in enumerate((("45.1 vs 63.1", "WER (word errors, lower is better): hybrid flow against the trial flow"),
                              ("25 voices", "new reference voices: 5 doctors, 20 patients (open Tamil dataset)"),
                              ("37 of 65", "new test scripts written (samples 29 to 65)"))):
    x = 0.5 + i * 3.05
    d.rect(s, x, 1.3, 2.95, 1.2, fill=NAVY, line=TEAL, lw=1.5, name="Stat card")
    d.tb(s, x + 0.1, 1.36, 2.75, 0.5, v, size=24, bold=True, color="6FE0DA", align=PP_ALIGN.CENTER, name="Stat value")
    d.tb(s, x + 0.1, 1.9, 2.75, 0.55, lab, size=11, color="C9D3E3", align=PP_ALIGN.CENTER, name="Stat label")
d.card(s, 0.5, 2.65, 2.95, 1.9, "Done since 26 Oct", ["Hybrid flow chosen over the trial flow.", "Tamil speech engine fine-tuned (set-up done).", "Public scores of paid engines gathered.", "Dubai AI Festival checked."], bsize=11)
d.card(s, 3.55, 2.65, 2.95, 1.9, "Risks", ["Pooled WER 45.1 against a target of 39.", "Doctor/Patient label right only about 23% of the time.", "All tests use synthetic (cloned) voices."], bsize=11, hcolor=ORANGE)
d.card(s, 6.6, 2.65, 3.0, 1.9, "Decision needed", ["Confirm the hybrid flow as the working design.", "Confirm the licence for the new voices (slide 8)."], bsize=11, hcolor=ORANGE)
d.bar(s, "Note", "Current flow = live until 22 Oct. Trial flow = tested 23 Oct. Hybrid flow = current flow with a new engine for English words. Glossary: detailed deck.", y=4.7, h=0.5, size=10.5)
d.notes(s, "Sources: scribe/WORK_LOG_2026-10-31.md; New_Script_Testing/results/SCORES_nc_mic.md.")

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

# ====================================================================================================== 3 why hybrid
s = d.content("Why we chose the hybrid flow", "The trial flow's Flex-for-everything engine made Tamil much worse. Hybrid keeps IndicConformer for Tamil.", "Manager brief")
cd = CategoryChartData()
cd.categories = ["Current flow", "Hybrid flow", "Trial flow"]
cd.add_series("WER", [45.2, 45.1, 63.1])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.5), Inches(4.4), Inches(3.0), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch)
ch.has_title = False
ch.has_legend = False
pl = ch.plots[0]
pl.gap_width = 60
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(11), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
for idx, colr in enumerate(("9AA5B8", TEAL, ORANGE)):
    pt = pl.series[0].points[idx]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(colr)
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 75, 0
ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
ch.value_axis.format.line.fill.background()
d.tb(s, 0.5, 1.2, 4.4, 0.2, "WER, 27 test scripts, noise-cancelling mic (lower is better; target 39)", size=9.5, color=GREY)
rows = [["Surrounding", "Current", "Hybrid"], ["Quiet room (clean_room)", "44.6", "46.7"], ["Noise-cancelling mic", "45.2", "45.1"],
        ["Realistic clinic", "46.6", "46.9"], ["Busy clinic", "64.2", "59.0"]]
d.table(s, 5.1, 1.3, [2.2, 1.1, 1.1], rows, size=10, row_h=0.4, head_h=0.3, bold_first=True)
d.card(s, 5.1, 3.4, 4.5, 1.15, "Still open", ["Quiet-room results are not better than current; busy rooms improve by 5 points.", "Doctor/Patient labels about 23% right in every flow."], bsize=10, hcolor=ORANGE)
d.bar(s, "Decision", "Use the hybrid flow as the working design. Trial-flow ideas that still hold (re-recorded voice prints, number converter, strict note rules) stay in the plan.", y=4.65, h=0.55, size=10)
d.notes(s, "Sources: SCORES_nc_mic.md, SCORES_clean_room.md, SCORES_realistic.md, SCORES_busy.md. Synthetic cloned voices; strict WER (any spelling difference counts).")

# ====================================================================================================== 4 provider scores
s = d.content("How paid engines score on Tamil", "Public benchmark scores, not our tests. Lower is better. Guide only.", "Manager brief")
systems = [("Sarvam Audio", 14.2, "c"), ("Saarika 2.5 (Sarvam)", 14.9, "c"), ("Gemini 3 Pro (Google)", 15.7, "c"), ("Amazon Transcribe", 19.3, "c"),
           ("IndicConformer (our Tamil engine)", 19.9, "o"), ("ElevenLabs Scribe v2", 20.4, "c"), ("Microsoft", 28.0, "c"), ("AssemblyAI", 57.4, "c"),
           ("GPT-4o Transcribe (OpenAI)", 64.2, "c"), ("Deepgram Nova 3", 67.8, "c")]
cd = CategoryChartData()
cd.categories = [r[0] for r in systems]
cd.add_series("OIWER", [r[1] for r in systems])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.5), Inches(1.45), Inches(5.6), Inches(3.1), cd)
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
for idx, r in enumerate(systems):
    pt = pl.series[0].points[idx]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb("5FB8B3" if r[2] == "o" else "9AA5B8")
ch.category_axis.reverse_order = True
ch.category_axis.tick_labels.font.size = Pt(9)
ch.value_axis.visible = False
ch.value_axis.has_major_gridlines = False
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 80, 0
d.tb(s, 0.5, 1.2, 5.6, 0.22, "Test 1: Voice of India, phone conversations, OIWER %", size=9.5, color=GREY)
rows = [["Test 2: IndicVoices, WER %", "Tamil"], ["IndicConformer", "30.8"], ["Sarvam", "32.1"], ["Deepgram Nova 3", "35.0"], ["Shrutam-2 (BharatGen)", "42.4"], ["Meta MMS", "84.4"]]
d.table(s, 6.3, 1.3, [2.3, 1.0], rows, size=9.5, row_h=0.3, head_h=0.3, bold_first=False)
d.card(s, 6.3, 3.2, 3.3, 1.35, "Read with care", ["Different tests, different scores: Deepgram is 67.8 in test 1 and 35.0 in test 2.", "No Tamil score found for Google Speech-to-Text or Azure alone."], bsize=9.5, hcolor=ORANGE)
d.bar(s, "Risk", "Our own WER (45.1) is on cloned scripted voices with strict spelling, so it cannot be put next to these. A fair comparison needs our real-visit test set.", y=4.65, h=0.55, size=10)
d.notes(s, "Test 1: Voice of India benchmark (arXiv 2604.19151), as in the 26 Oct deck. Test 2: Sthanika AI, 24 Sep 2026, IndicVoices valid split, standardized transcripts. Third-party write-ups; Sarvam took part in test 1.")


# ====================================================================================================== 4b tested services
s = d.content("Services we tested on our own scripts", "Sarvam is far ahead of TurboScribe and Fireflies on Tamil visits. Two scripts only: a first look, not a benchmark.", "Manager brief")

cd = CategoryChartData()
cd.categories = ["Sarvam saaras:v4", "Our hybrid flow", "Our current flow", "TurboScribe", "Fireflies"]
cd.add_series("Sample 25", [24.9, 37.3, 43.8, 73.2, 75.1])
cd.add_series("Sample 26", [30.9, 44.7, 53.5, 65.6, 79.0])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.45), Inches(5.6), Inches(3.05), cd)
gf.name = "Chart"
ch = gf.chart
style_chart(ch, 9)
ch.has_title = False
ch.has_legend, ch.legend.position, ch.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
pl = ch.plots[0]
pl.gap_width = 50
pl.has_data_labels = True
pl.data_labels.font.size, pl.data_labels.font.name = Pt(9), FONT
pl.data_labels.number_format, pl.data_labels.number_format_is_linked = "0.0", False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
for ser, colr in zip(pl.series, ("9AA5B8", TEAL)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = rgb(colr)
ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 95, 0
ch.value_axis.major_gridlines.format.line.color.rgb = rgb("E3E7ED")
ch.value_axis.format.line.fill.background()
d.tb(s, 0.5, 1.2, 5.6, 0.22, "WER %, spelling-folded, noise-cancelling mic, same two scripts (lower is better)", size=9.5, color=GREY)

rows = [["Service", "Sample 25", "Sample 26", "CER 25 / 26"], ["Sarvam saaras:v4", "24.9", "30.9", "9.3 / 14.3"], ["TurboScribe", "73.2", "65.6", "52.7 / 38.2"], ["Fireflies", "75.1", "79.0", "56.2 / 59.0"]]
d.table(s, 6.3, 1.3, [1.5, 0.65, 0.65, 0.5], rows, size=9, row_h=0.36, head_h=0.3, bold_first=True)
d.card(s, 6.3, 2.85, 3.3, 1.65, "Read with care", ["2 scripts, 1 recording each, cloned voices.", "TurboScribe and Fireflies were run by hand in their web pages; the Tamil language setting was not checked, and most of their errors are missing words.", "Sarvam used its API."], bsize=9, hcolor=ORANGE)
d.bar(s, "Note", "Our flows are the same two scripts from the 27-script run. Scores use our spelling-folded WER on the original script text.", y=4.65, h=0.52, size=10)
d.notes(s, "Sources: New_Script_Testing/results/third_party_wer.json (TurboScribe, Fireflies), sarvam_wer.json, SCORES_nc_mic.md (our flows, samples 25 and 26). Run by the parallel session; fold level.")

# ====================================================================================================== 5 Dubai AI Festival
s = d.content("Dubai AI Festival and 23 Indian companies", "The event was the Dubai AI Festival, 26 to 27 Oct 2026. The 23 company names came from the list you supplied (next slide).", "Manager brief")
d.card(s, 0.5, 1.3, 4.4, 3.2, "What happened", ["Where: Dubai World Trade Centre; third edition.", "Organiser: Dubai AI Campus (DIFC).", "India: a Bharat Pavilion with 23 companies, opened by the Consul General of India in Dubai; one report credits TEPC (government export council).", "Scale (one report): over 20,000 people, 100 countries, 200 exhibitors."], bsize=10.5)
d.card(s, 5.1, 1.3, 4.5, 3.2, "What the Indian companies showed", ["AI computing and GPU cloud, data centres.", "Computer vision and video analytics.", "Multilingual voice AI and language tools for regional languages.", "Document processing, finance bots, cybersecurity, digital identity.", "Three of the 23 work on voice or agents (next slide)."], bsize=10.5)
d.bar(s, "Note", "None of the 23 is a medical scribe. Eka Care's medical scribe was shown at the India AI Impact Summit, not in Dubai.", y=4.65, h=0.52, size=10.5)
d.notes(s, "Sources: newsonair.gov.in, indiaobservers.com, dainikjagran English, DIFC and DWTC event pages (26 to 28 Oct 2026). 'Summit' in the request = Dubai AI Festival.")


# ====================================================================================================== 5b the 23 companies
s = d.content("The 23 Indian companies, by area", "Teal = voice, speech or agents. None of the 23 is a medical scribe.", "Manager brief")
groups = [("Voice, language and agents", ["Devnagri AI: translation and real-time voice localisation", "VocalLabs: voice recognition for call centres", "Asista Software Solutions: AI agents for back-office work"], True),
          ("AI cloud and GPU", ["NeevCloud", "ESDS Software Solutions", "ACE Cloud", "Cloudangles", "CloudImpl", "Leap Ahead"], False),
          ("Documents and knowledge", ["Anvai: print documents to data", "Createbytes", "Ragworks.AI: private RAG"], False),
          ("Vision, security, monitoring", ["Understand Tech: video analytics", "SinX Solutions", "Boaient Tech Solutions", "Zensible: AI governance"], False),
          ("Industry and business AI", ["Softlabs Group (Ainfinite AI)", "LevelPlane", "Asembl Global", "Codleo Consulting", "DevAssure", "Xenhire", "Skilldex AI"], False)]
pos = [(0.5, 1.3, 4.5, 1.45), (5.1, 1.3, 4.5, 1.45), (0.5, 2.85, 3.0, 1.75), (3.6, 2.85, 3.0, 1.75), (6.7, 2.85, 2.9, 1.75)]
for (x, y, w, h), (head, items, hot) in zip(pos, groups):
    d.card(s, x, y, w, h, head + f" ({len(items)})", items if len(items) <= 4 else ", ".join(items) + ".", hsize=11, bsize=9, hcolor=TEAL if hot else GREY, fill=LIGHT_TEAL if hot else "FFFFFF")
d.bar(s, "Note", "Descriptions are from the list supplied; we have not checked them with the companies. Closest to our work: Devnagri AI (speech to text) and VocalLabs (voice).", y=4.7, h=0.5, size=10)
d.notes(s, "Source: list of 23 Bharat Pavilion companies supplied by the user, with each company's own description; grouping is ours.")

# ====================================================================================================== 6 who does transcription and models
s = d.content("Indian voice AI companies and the models they use", "Dubai companies are marked (Dubai); the others are Indian voice AI firms from public sources.", "Manager brief")
rows = [["Company", "What they do", "Model or stack named"],
        ["Devnagri AI (Dubai)", "Translation; speech to text and voice for 15+ Indian languages incl. Tamil", "Own ASR called Black Bird (claims best score on Voice of India; not verified)"],
        ["VocalLabs (Dubai)", "Voice agents for calls, white-label", "Models not published"],
        ["Asista (Dubai)", "AI agents for admin work", "Models not found"],
        ["Eka Care (EkaScribe)", "Doctor-patient visit to note and prescription", "Own medical ASR Parrotlet-a, own language model Parrotlet"],
        ["Sarvam, Gnani", "Speech to text, voice agents", "Saarika 2.5, Saaras V4, Sarvam Audio; Gnani own models"],
        ["Us (Scribe)", "Tamil visit to English note", "IndicConformer + Flex, Qwen2.5 7B, runs on our own machine"]]
d.table(s, 0.5, 1.3, [1.9, 3.3, 3.9], rows, size=9, row_h=0.46, head_h=0.3, bold_first=True, shade={(6, 0): "DDF1F0", (6, 1): "DDF1F0", (6, 2): "DDF1F0"})
d.bar(s, "Takeaway", "The common recipe: speech to text, then medical term recognition, then a language model writes the note. Our recipe is the same; our difference is Tamil and keeping data on site.", y=4.55, h=0.65, size=10.5)
d.notes(s, "Sources: devnagri launch article (martechseries) and Capterra listing, VocalLabs G2 listing, digitalhealthnews.com and developer.eka.care (Eka Care), Tracxn voice AI list (Gnani, Navana), mindcat.ai (Sarvam models), gnani.ai (Tamil target). Company claims are their own.")

# ====================================================================================================== 7 test material
s = d.content("Test material: 25 voices and 65 new scripts", "More voices and scripts make the tests closer to real clinics.", "Manager brief")
d.card(s, 0.5, 1.3, 3.0, 2.3, "25 new voices", ["5 doctors, 20 patients, male and female.", "From the open Tamil dataset OpenSLR 65 (Google, CC BY-SA 4.0).", "Cloning tested on 4; the other 21 next."], bsize=10.5)
d.card(s, 3.6, 1.3, 3.0, 2.3, "Why not computer-made voices", ["Parler-TTS has only 2 Tamil voices.", "25 caption voices gave 2 distinct ones.", "65 speakers gave only 3 to 6 distinct."], bsize=10.5, hcolor=ORANGE)
d.card(s, 6.7, 1.3, 2.9, 2.3, "New scripts", ["Samples 29 to 65 written: 37 of 65.", "Each has Tamil, English, expected note and a check list.", "Samples 66 to 93 remain."], bsize=10.5)
d.card(s, 0.5, 3.7, 9.1, 0.85, "Fine-tuning set-up (30 Oct)", "Tamil speech engine retrained on 2.2 hours of synthetic visits from 21 scripts; 22 to 27 held back for testing. Before/after scores are not in this brief.", hsize=12, bsize=10.5)
d.bar(s, "Risk", "CC BY-SA means credit the source and share anything built on it under the same licence. Voices are for test audio only; consent for cloning is not stated by the dataset.", y=4.65, h=0.55, size=10)
d.notes(s, "Sources: voices/openslr65/report.json, make_synthetic_voices.py output, New_Script_Testing/check_script.py, FINE_TUNING_PREP_2026-10-29.md.")

# ====================================================================================================== 8 next steps
s = d.content("Decisions and next steps", "Four decisions now; the rest is staff time.", "Manager brief")
d.card(s, 0.5, 1.3, 4.4, 3.1, "Decisions needed", ["Confirm the hybrid flow as the working design.", "Confirm the CC BY-SA terms for the 25 new voices.", "Name a Tamil reader to check voices and scripts.", "Approve consented recordings for the real-visit test set."], hsize=13, bsize=10.5, hcolor=ORANGE)
d.card(s, 5.1, 1.3, 4.5, 3.1, "Next steps", ["Listen to the 4 cloned test voices.", "Wire the 25 voices into the audio generator.", "Finish scripts 66 to 93, then make audio.", "Fix Doctor/Patient labels (about 23% right).", "Ask Devnagri AI and VocalLabs for a Tamil medical speech test."], hsize=13, bsize=10.5)
d.bar(s, "Decision", "Paid items (cloud GPU, competitor trials) still wait for the week 4 decision of the four-week plan.", y=4.55, h=0.55, size=10.5)
d.notes(s, "Four-week plan and weekly deliverables unchanged from the 26 Oct decks.")

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
