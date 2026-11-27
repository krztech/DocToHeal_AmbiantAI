"""Detailed review deck, 31 Oct 2026 update. Run with flow_v2\\.venv_docs\\Scripts\\python.exe flow_v2\\build_deck_detailed_1031.py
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
OUT = ROOT / "Tamil_Clinical_Scribe_Detailed_Review_2026-10-31.pptx"
d = Deck("Tamil Clinical Scribe · Detailed review · 31 Oct 2026 update")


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
s = d.cover("TAMIL CLINICAL SCRIBE · UPDATE OF 31 OCTOBER 2026", "Hybrid flow chosen, 25 new voices, 65 new scripts, market check",
        "Detailed review, same structure as the 26 Oct review. Fine-tuning before/after scores are not shown here.",
        [("45.1%", "WER of the hybrid flow (trial flow 63.1%)"), ("25", "new reference voices (5 doctors, 20 patients)"),
         ("37 of 65", "new scripts written"), ("23", "Indian companies at the Dubai AI Festival")])
d.notes(s, "Sources: scribe/WORK_LOG_2026-10-31.md.")

# ====================================================================================================== 2 summary
s = d.content("Summary: outcomes, risks and decisions", "The hybrid flow is chosen. Test material grew. Speech scores are still above the 39% target.", "Summary")
d.card(s, 0.5, 1.3, 2.95, 2.9, "Outcomes", ["Hybrid flow: WER 45.1% against 63.1% for the trial flow.", "25 new voices from a real Tamil dataset.", "37 of 65 new scripts written and checked.", "Fine-tuning set-up finished (30 Oct).", "Market and provider scores gathered."], bsize=10.5)
d.card(s, 3.55, 1.3, 2.95, 2.9, "Risks", ["Pooled WER 45.1 against a target of 39.", "Doctor/Patient labels about 23% right (target 90%).", "Voices are cloned, not real patients.", "Provider scores come from other people's tests."], bsize=10.5, hcolor=ORANGE)
d.card(s, 6.6, 1.3, 3.0, 2.9, "Decisions needed", ["Confirm the hybrid flow as the working design.", "Accept CC BY-SA terms for the 25 voices.", "Name a Tamil reader to check voices and scripts.", "Ask Devnagri AI and VocalLabs for a Tamil medical speech test."], bsize=10.5, hcolor=ORANGE)
d.bar(s, "Note", "Names: Current flow (live until 22 Oct), Trial flow (tested 23 Oct, not live), Hybrid flow (current flow with Flex for English words). Glossary: last slide.", y=4.4, h=0.7)
d.notes(s, "Sources: WORK_LOG_2026-10-31.md; SCORES_*.md.")

# ====================================================================================================== 3-5 flows
s = d.content("Current flow (live until 22 Oct)", "Ten steps. Small text shows known weak points.", "Flow")
d.draw_flow(s, C.CURRENT_FLOW, "FRONT END: WHO SPOKE, AND IN WHICH LANGUAGE", "TEXT AND NOTE: WHAT WAS SAID, IN ENGLISH")
d.bar(s, "Note", "Unchanged from the 26 Oct deck. Speed (RTF) 0.19.", y=4.6, h=0.5)
d.notes(s, "Source: 26 Oct detailed deck slide 3.")

s = d.content("Trial flow (tested 23 Oct, not live)", "Shape as in the 26 Oct deck. Flex handles every turn.", "Flow")
d.draw_flow(s, C.PROPOSED_FLOW, "FRONT END: WHO SPOKE AND WHAT WAS SAID", "TEXT, NOTE AND CHECKS")
d.legend(s, 5.2, 1.26)
d.bar(s, "Risk", "Speed (RTF) 0.67. On the 27 test scripts its pooled WER is 63.1%: Flex is weaker than IndicConformer on Tamil.", y=4.6, h=0.5)
d.notes(s, "Source: 26 Oct detailed deck slide 4; SCORES_nc_mic.md (Flex-only 63.1%).")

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

s = d.content("What differs between the three flows", "One row per step. Shaded cells differ from the current flow.", "Flow")
rows = [["Step", "Current flow", "Trial flow", "Hybrid flow"],
        ["Diarization", "pyannote", "Nemotron 3", "pyannote"],
        ["Speaker labelling", "Voice print", "Voice print, re-recorded", "Voice print"],
        ["Silero trim", "Optional", "Removed", "Optional"],
        ["Language ID", "Whisper small", "From Flex's own text", "Whisper small"],
        ["Speech to text", "IndicConformer + Whisper large", "Flex for every turn", "IndicConformer + Flex"],
        ["Normalisation", "English words, digits", "Also Tamil numbers to digits", "English words, digits"],
        ["Translation", "MADLAD to English", "Removed", "MADLAD to English"],
        ["Note drafting", "Qwen2.5 7B", "Qwen3 14B, strict rules", "Qwen2.5 7B"],
        ["Safety check", "Note guard", "Reads Tamil numbers", "Note guard"]]
shade = {(i, 2): "FCE9DB" for i in (1, 2, 3, 4, 5, 6, 7, 8, 9)}
shade[(5, 3)] = "DDF1F0"
d.table(s, 0.5, 1.25, [1.8, 2.45, 2.65, 2.2], rows, size=10, row_h=0.33, head_h=0.3, bold_first=True, shade=shade)
d.bar(s, "Note", "Orange: trial-flow changes not taken into the hybrid flow yet (they stay in the plan). Teal: the one hybrid change.", y=4.7, h=0.45, size=10.5)
d.notes(s, "Rows follow the step names of the 26 Oct deck.")

# ====================================================================================================== results
s = d.content("Results: why hybrid over trial", "Word errors (WER, lower is better) on 27 test scripts, noise-cancelling mic. Target 39%.", "Results")
column_chart(s, 0.5, 1.35, 4.6, 3.1, ["Current flow", "Hybrid flow", "Trial flow"], [45.2, 45.1, 63.1], ["9AA5B8", TEAL, ORANGE])
rows = [["Measure", "Hybrid", "Target", "Met?"], ["WER", "45.1%", "39%", "No"], ["CER", "18.6%", "23%", "Yes"], ["DER, JER", "within", "12%", "Yes"], ["Doctor/Patient label", "about 23%", "90%", "No"]]
d.table(s, 5.3, 1.35, [1.7, 0.95, 0.75, 0.9], rows, size=10, row_h=0.4, head_h=0.3, bold_first=True)
d.card(s, 5.3, 3.5, 4.3, 0.95, "Why Flex-only is worse", "Flex keeps English words in English letters but reads Tamil less accurately than IndicConformer. Hybrid uses each engine where it is better.", hsize=11, bsize=9.5)
d.bar(s, "Decision", "Choose the hybrid flow. It is the same as the current flow on WER (45.1 against 45.2) and does not carry the trial flow's Tamil loss.", y=4.65, h=0.55, size=10.5)
d.notes(s, "Sources: SCORES_nc_mic.md (and SCORES_nc_mic_before_hybrid.md). Strict WER: any spelling difference counts. Synthetic cloned voices.")

s = d.content("Results by surrounding", "Strict WER, 27 scripts. Hybrid helps in the busy clinic and is a little behind in quieter rooms.", "Results")
rows = [["Surrounding", "Current flow", "Hybrid flow", "Difference"],
        ["Quiet room (clean_room)", "44.6", "46.7", "+2.1 (worse)"],
        ["Noise-cancelling mic (nc_mic)", "45.2", "45.1", "-0.1 (same)"],
        ["Realistic clinic", "46.6", "46.9", "+0.3 (same)"],
        ["Busy clinic", "64.2", "59.0", "-5.2 (better)"]]
d.table(s, 0.5, 1.3, [3.0, 1.9, 1.9, 2.3], rows, size=11, row_h=0.5, head_h=0.35, bold_first=True, shade={(4, 3): "DDF1F0", (1, 3): "FCE9DB"})
d.card(s, 0.5, 3.65, 4.4, 0.95, "Not yet explained", "Hybrid DER on the quiet room is 14.2% against a 12% target.", hsize=11, bsize=10, hcolor=ORANGE)
d.card(s, 5.2, 3.65, 4.4, 0.95, "Read with care", "Cloned voices on scripted visits; a 39% target is reached only in a few quiet cells.", hsize=11, bsize=10, hcolor=ORANGE)
d.bar(s, "Risk", "No flow meets the 39% target in the busy clinic. The real-visit test set is still needed.", y=4.7, h=0.45, size=10.5)
d.notes(s, "Sources: SCORES_clean_room.md, SCORES_nc_mic.md, SCORES_realistic.md, SCORES_busy.md.")

# ====================================================================================================== plan: fine-tuning
s = d.content("Fine-tuning: what we trained and how", "The Tamil speech engine was trained further on our synthetic visits. Set-up only; scores are not in this deck.", "Plan")
rows = [["Item", "What we did"],
        ["Model", "AI4Bharat IndicConformer Tamil, 129.3 million parameters"],
        ["Method", "All weights trained further (AdamW, learning rate 3e-5, cosine schedule)"],
        ["Training data", "2.2 hours of synthetic visits: scripts 1 to 21, three surroundings"],
        ["Held back", "Scripts 22 to 24 to tune; 25 to 27 to test; busy clinic never trained on"],
        ["Run", "150 steps, 345 seconds, 10.2 GB of graphics memory"],
        ["Also done", "The fine-tuned engine was tested inside both flows (31 Oct)"]]
d.table(s, 0.5, 1.3, [1.8, 7.3], rows, size=10.5, row_h=0.43, head_h=0.3, bold_first=True)
d.bar(s, "Risk", "Synthetic voices and a short run cannot prove real-world gain. The decision to scale up waits for the four-week plan's week 4 check.", y=4.5, h=0.62, size=10.5)
d.notes(s, "Sources: WORK_LOG_2026-10-29_to_30.md, FINE_TUNING_PREP_2026-10-29.md. Before/after scores omitted on request.")

# ====================================================================================================== test material
s = d.content("Test material 1: how the 25 voices were made", "First idea failed; the second worked. Each voice is a different real speaker.", "Plan")
steps = [("1  Computer-made voices", "Parler-TTS with 25 written voice descriptions", "Only 2 distinct", ORANGE),
         ("2  Other Parler speakers", "65 non-Tamil speaker names reading Tamil", "3 to 6 distinct", ORANGE),
         ("3  Real Tamil dataset", "OpenSLR 65: 25 female + 25 male speakers", "50 real speakers", TEAL),
         ("4  Pick 25", "Cleanest 6 to 12 s clip each; most different voices kept", "5 doctors, 20 patients", TEAL)]
for i, (h, t, n, col) in enumerate(steps):
    x = 0.5 + i * 2.3
    d.rect(s, x, 1.35, 2.2, 1.7, fill="FFFFFF", line=col, lw=1.75, name="Step box")
    d.tb(s, x + 0.08, 1.4, 2.04, 0.45, h, size=11.5, bold=True, color=col)
    d.tb(s, x + 0.08, 1.88, 2.04, 0.7, t, size=10, color=GREY)
    d.tb(s, x + 0.08, 2.6, 2.04, 0.4, n, size=10.5, bold=True, color=col)
d.card(s, 0.5, 3.2, 4.45, 1.3, "Check made", "Voice prints (ECAPA) compare voices; below 0.5 means different people. The 25 reach at most 0.71 because all clips share one recording set-up. Listening check still to do.", hsize=11, bsize=9.5)
d.card(s, 5.15, 3.2, 4.45, 1.3, "Clone test (4 voices)", "IndicF5 spoke a Tamil dose sentence in each voice: speech rate 12 to 17 characters a second (accepted 7 to 22); voice match to reference 0.67 to 0.87. 21 voices still to clone.", hsize=11, bsize=9.5)
d.bar(s, "Risk", "OpenSLR 65 is CC BY-SA 4.0: credit Google and share derived material under the same licence. Consent for cloning is not stated; test audio only.", y=4.62, h=0.55, size=10)
d.notes(s, "Sources: make_synthetic_voices.py, build_openslr_voices.py, clone_test_openslr.py, voices/openslr65/report.json.")

s = d.content("Test material 2: 65 new test scripts", "Written from a table of 65 clinic scenarios; 37 done, samples 29 to 65.", "Plan")
rows = [["Samples", "Scenarios (examples)"],
        ["29 to 30", "Gout; iron deficiency in a teenage girl"],
        ["31 to 42", "Children: febrile seizure, measles, bronchiolitis, malnutrition, dog bite, neonatal jaundice, ear infection, burn, scorpion sting, type 1 diabetes, epilepsy, headache"],
        ["43 to 49", "Teens and young adults: acne treatment, typhoid, panic attack, depression, ankle sprain, heat stroke, appendicitis"],
        ["50 to 56", "Skin and emergencies: scabies, fungal infection, hepatitis A, head injury, snake bite, pesticide exposure, leptospirosis"],
        ["57 to 65", "Adults: severe high blood pressure, arthritis, chikungunya, breast lump, heavy periods, gallstone pain, hernia, piles, infertility"],
        ["66 to 93", "Not yet written (28 scripts)"]]
d.table(s, 0.5, 1.25, [1.3, 7.8], rows, size=9.5, row_h=0.46, head_h=0.3, bold_first=True, shade={(6, 0): "FCE9DB", (6, 1): "FCE9DB"})
d.bar(s, "Note", "Each script has Tamil text, English text, an expected note and a check list; 40 to 55 turns; a checker script passes all. No audio made yet.", y=4.55, h=0.6, size=10.5)
d.notes(s, "Sources: New_Script_Testing/New_Script_Testing/sample_29..65; check_script.py.")

# ====================================================================================================== outlook
s = d.content("Outlook: how paid engines score on Tamil", "Public scores from other people's tests. Lower is better. Guide only.", "Outlook")
systems = [("Sarvam Audio", 14.2, "c"), ("Saarika 2.5 (Sarvam)", 14.9, "c"), ("Gemini 3 Pro (Google)", 15.7, "c"), ("Amazon Transcribe", 19.3, "c"),
           ("IndicConformer (our Tamil engine)", 19.9, "o"), ("ElevenLabs Scribe v2", 20.4, "c"), ("Microsoft", 28.0, "c"), ("AssemblyAI", 57.4, "c"),
           ("GPT-4o Transcribe (OpenAI)", 64.2, "c"), ("Deepgram Nova 3", 67.8, "c")]
d.tb(s, 0.5, 1.2, 5.6, 0.22, "Test 1: Voice of India, phone conversations, OIWER %", size=9.5, color=GREY)
hbar_chart(s, 0.5, 1.4, 5.6, 3.15, systems, lambda r: "5FB8B3" if r[2] == "o" else "9AA5B8")
rows = [["Test 2: IndicVoices, WER %", "Tamil"], ["IndicConformer", "30.8"], ["Sarvam", "32.1"], ["Deepgram Nova 3", "35.0"], ["Shrutam-2", "42.4"], ["Soniox", "49.9"], ["Meta MMS", "84.4"]]
d.table(s, 6.3, 1.3, [2.3, 1.0], rows, size=9.5, row_h=0.29, head_h=0.3)
d.card(s, 6.3, 3.4, 3.3, 1.15, "Read with care", ["Deepgram: 67.8 in test 1, 35.0 in test 2.", "Google Speech-to-Text and Azure: no Tamil score found."], bsize=9.5, hcolor=ORANGE)
d.bar(s, "Risk", "Our 45.1% WER uses cloned scripted voices and strict spelling, so it cannot sit beside these. Test 2: Sthanika AI, 24 Sep 2026. Test 1: arXiv 2604.19151.", y=4.65, h=0.55, size=10)
d.notes(s, "Third-party write-ups (Sarvam took part in test 1). Gemini 3 Pro is a general AI model, not Google Speech-to-Text. Fair comparison needs our real-visit test set and approval to send audio out.")


s = d.content("Outlook: services tested on our own scripts", "Sarvam is far ahead of TurboScribe and Fireflies on Tamil visits. Two scripts only: a first look.", "Outlook")

cd = CategoryChartData()
cd.categories = ["Sarvam saaras:v4", "Our hybrid flow", "Our current flow", "TurboScribe", "Fireflies"]
cd.add_series("Sample 25", [24.9, 37.3, 43.8, 73.2, 75.1])
cd.add_series("Sample 26", [30.9, 44.7, 53.5, 65.6, 79.0])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.45), Inches(4.7), Inches(3.05), cd)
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
d.tb(s, 0.5, 1.2, 4.7, 0.22, "WER %, spelling-folded, noise-cancelling mic, same two scripts (lower is better)", size=9.5, color=GREY)

rows = [["Service, sample", "Strict", "Lexicon", "Folded", "CER"],
        ["Sarvam saaras:v4, 25", "26.4", "26.2", "24.9", "9.3"], ["Sarvam saaras:v4, 26", "32.7", "31.9", "30.9", "14.3"],
        ["TurboScribe, 25", "75.1", "74.7", "73.2", "52.7"], ["TurboScribe, 26", "67.3", "66.2", "65.6", "38.2"],
        ["Fireflies, 25", "76.5", "76.4", "75.1", "56.2"], ["Fireflies, 26", "80.6", "79.6", "79.0", "59.0"]]
d.table(s, 5.3, 1.3, [1.7, 0.6, 0.7, 0.65, 0.55], rows, size=9, row_h=0.3, head_h=0.3, bold_first=True)
d.card(s, 5.3, 3.5, 4.3, 1.05, "Read with care", "810 and 692 reference words; one recording each. Fireflies and TurboScribe were pasted from their web pages (Tamil setting unchecked); mostly deleted words (Fireflies sample 25: 404 of 810).", hsize=11, bsize=9, hcolor=ORANGE)
d.bar(s, "Risk", "Sarvam used its saaras:v4 API. Scored against the script text with our own scoring code, same logic for all. OIWER not computed.", y=4.65, h=0.52, size=10)
d.notes(s, "Sources: third_party_wer.json, sarvam_wer.json (New_Script_Testing/results); scoring scripts scribe/third_party_wer.py and sarvam_wer.py; our flows from SCORES_nc_mic.md (current = old section, hybrid = new section), samples 25 and 26.")

s = d.content("Outlook: Dubai AI Festival and 23 Indian companies", "The event was the Dubai AI Festival (not a summit), 26 to 27 Oct 2026, Dubai World Trade Centre. Companies on the next slide.", "Outlook")
d.card(s, 0.5, 1.3, 4.4, 3.1, "What happened", ["Third edition, organised by Dubai AI Campus (DIFC).", "A Bharat Pavilion with 23 Indian companies, opened by the Consul General of India in Dubai.", "One report credits TEPC, an Indian government export council, for the pavilion.", "One report: over 20,000 people, 100 countries, 200 exhibitors."], bsize=10.5)
d.card(s, 5.1, 1.3, 4.5, 3.1, "What the Indian companies showed", ["AI computing, GPU cloud, data centres.", "Computer vision, video analytics.", "Multilingual voice AI; language tools (Devnagri AI, VocalLabs).", "Document processing, finance bots, cybersecurity, digital identity.", "Healthcare AI (one report only)."], bsize=10.5)
d.bar(s, "Risk", "The news pages did not name the companies; the list on the next slide was supplied to us and is not checked with the companies.", y=4.55, h=0.6, size=10.5)
d.notes(s, "Sources: newsonair.gov.in 27 Oct, indiaobservers.com 28 Oct, dainikjagran English 27 Oct, emergent.sh, DIFC and DWTC pages. The 20,000/100/200 figures are from one report; another listing says 155 exhibitors.")


s = d.content("Outlook: the 23 Indian companies, by area", "Teal = voice, speech or agents. None of the 23 is a medical scribe.", "Outlook")
rows = [["Area", "Companies (description from the supplied list)"],
        ["Voice, language and agents (3)", "Devnagri AI: context-aware translation and real-time voice localisation. VocalLabs: voice recognition for telecom and call centres. Asista Software Solutions: AI agents for admin, ticketing and back office."],
        ["AI cloud and GPU (6)", "NeevCloud (sovereign GPU cloud), ESDS Software Solutions (AI factory, security), ACE Cloud (GPU instances), Cloudangles (DevOps, hybrid cloud), CloudImpl (data-streaming back ends), Leap Ahead (data and storage infrastructure)."],
        ["Documents and knowledge (3)", "Anvai (print documents to query-ready data), Createbytes (marketing automation, document processing), Ragworks.AI (private RAG for company knowledge)."],
        ["Vision, security, monitoring (4)", "Understand Tech (video analytics), SinX Solutions (threat detection), Boaient Tech Solutions (monitoring of automation), Zensible (AI governance, bias audit)."],
        ["Industry and business AI (7)", "Softlabs Group, Ainfinite AI (industrial), LevelPlane (factory sensor data), Asembl Global (logistics forecasting), Codleo Consulting (CRM), DevAssure (QA), Xenhire (recruiting), Skilldex AI (talent)."]]
d.table(s, 0.5, 1.25, [2.2, 6.9], rows, size=9, row_h=0.6, head_h=0.3, bold_first=True, shade={(1, 0): "DDF1F0", (1, 1): "DDF1F0"})
d.bar(s, "Takeaway", "Closest to our work: Devnagri AI (speech to text for Tamil and other languages) and VocalLabs (call voice). Websites are in the supplied list.", y=4.7, h=0.5, size=10)
d.notes(s, "Source: list of 23 Bharat Pavilion companies supplied by the user with each company's own one-line description; grouping is ours. Not verified with the companies.")

s = d.content("Outlook: Indian transcription and voice-agent companies", "Dubai companies are marked (Dubai); others are from public sources. Claims are the companies' own.", "Outlook")
rows = [["Company", "What they do", "Transcription model", "Note-writing model"],
        ["Devnagri AI (Dubai)", "Translation, speech to text and voice for 15+ Indian languages incl. Tamil", "Own ASR Black Bird (claims best Voice of India score; not verified)", "Not stated"],
        ["VocalLabs (Dubai)", "White-label voice agents for calls (Bangalore, founded 2024)", "Not published", "Not published"],
        ["Asista (Dubai)", "AI agents for admin work", "Not found", "Not found"],
        ["Eka Care (EkaScribe)", "Visit to note and prescription; shown at the India AI Impact Summit", "Own medical ASR Parrotlet-a", "Own language model Parrotlet"],
        ["Sarvam, Gnani", "Speech to text, voice agents", "Saarika 2.5, Saaras V4, Sarvam Audio; Gnani own models", "Not stated"],
        ["Us (Scribe)", "Tamil visit to English note", "IndicConformer (Tamil) + Flex (English)", "Qwen2.5 7B; runs on our own machine"]]
d.table(s, 0.5, 1.25, [1.6, 2.6, 2.75, 2.15], rows, size=9, row_h=0.5, head_h=0.3, bold_first=True, shade={(6, j): "DDF1F0" for j in range(4)})
d.bar(s, "Takeaway", "Public sources name the speech model more often than the note model. Our differences: Tamil focus and data kept on site.", y=4.65, h=0.5, size=10.5)
d.notes(s, "Sources: digitalhealthnews.com, developer.eka.care, Tracxn voice AI list (Gnani, Navana), mindcat.ai (Sarvam models), gnani.ai (Tamil target).")

s = d.content("Outlook: the usual scribe pipeline and ours", "Public descriptions of Indian scribes follow one recipe. Ours follows the same stages.", "Outlook")
rows = [["Stage", "Usual recipe in India", "Our hybrid flow"],
        ["Speakers", "Speaker separation for doctor and patient", "pyannote and a stored doctor voice print"],
        ["Speech to text", "Multilingual, code-mixed ASR trained on clinical speech", "IndicConformer for Tamil, Flex for English"],
        ["Medical terms", "Medical entity recognition for drugs, doses, tests", "Normalisation and a drug glossary"],
        ["Note", "Language model writes a structured note (fixed layout)", "Qwen2.5 7B writes the note; note guard checks numbers"],
        ["Review", "Clinician approves", "Clinician review always required"],
        ["Where it runs", "Cloud, or hospital servers for privacy law (DPDP)", "Our own machine; no audio leaves the site"]]
d.table(s, 0.5, 1.3, [1.7, 3.8, 3.6], rows, size=10, row_h=0.46, head_h=0.3, bold_first=True)
d.bar(s, "Note", "Source for the usual recipe: public write-ups of EkaScribe and an open-source AI scribe project; not a survey of all companies.", y=4.6, h=0.5, size=10.5)
d.notes(s, "Sources: Eka developer platform, dev.to Vivalyn Labs write-up, rdp.in on-prem GPU article, GitHub SUKOON-X/AI-Scribe.")

# ====================================================================================================== resources / decisions
s = d.content("Risks and decisions needed", "Five risks to watch; four decisions to take now.", "Resources")
d.card(s, 0.5, 1.3, 4.5, 3.1, "Risks", ["WER 45.1% against a target of 39%; worse in a busy clinic.", "Doctor/Patient label about 23% right.", "All audio is cloned and scripted.", "Voice licence (CC BY-SA) and consent not stated.", "Provider scores are not comparable with ours."], bsize=10.5, hcolor=ORANGE)
d.card(s, 5.1, 1.3, 4.5, 3.1, "Decisions needed", ["Confirm the hybrid flow as the working design.", "Accept CC BY-SA terms for the 25 voices.", "Name a Tamil reader for voices and scripts.", "Approve consented recordings for a real-visit test set."], bsize=10.5, hcolor=ORANGE)
d.bar(s, "Decision", "Next: listen to the 4 cloned voices, wire the 25 into the audio generator, finish scripts 66 to 93, then make audio.", y=4.55, h=0.55, size=10.5)
d.notes(s, "Four-week plan and weekly deliverables unchanged from the 26 Oct deck.")

# ====================================================================================================== glossary
s = d.content("Glossary: new terms", "Terms added since 26 Oct. Earlier terms: 26 Oct detailed deck, slides 20 to 22.", "Reference")
rows = [["Term", "Meaning"],
        ["Hybrid flow", "The current flow with Flex reading the English turns instead of Whisper large. IndicConformer still reads Tamil."],
        ["Flex", "Indic-Transcribe Flex: a speech engine that keeps English words in English letters."],
        ["WER, OIWER", "Share of words wrong. WER counts any spelling difference; OIWER ignores valid spelling variants. Lower is better."],
        ["Voice print (ECAPA)", "A number pattern for a voice. Two clips of the same person score high (above about 0.6)."],
        ["Parler-TTS, IndicF5", "Parler-TTS makes a voice from a written description. IndicF5 copies a voice from a short clip."],
        ["OpenSLR 65", "An open Tamil dataset from Google with 50 speakers (licence CC BY-SA 4.0)."],
        ["CC BY-SA 4.0", "Reuse freely, credit the source, and share what you build on it under the same licence."],
        ["Dubai AI Festival", "Two-day AI event, 26 to 27 Oct 2026, with a Bharat Pavilion of 23 Indian companies."]]
d.table(s, 0.5, 1.25, [2.0, 7.1], rows, size=9.5, row_h=0.42, head_h=0.3, bold_first=True)
d.notes(s, "Glossary additions only.")

d.save(OUT)
print("saved", OUT.name, "slides:", d.n)
