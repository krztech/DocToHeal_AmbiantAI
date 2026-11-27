"""Content shared by the detailed deck and the manager deck, so names and numbers cannot drift between them.
Numbers come from flow_v2/WORK_LOG_2026-10-23.md, FLOW_V1_FROZEN.md, targets.json, FINE_TUNING_PLAN.md and the 21 Oct deck.
"""

# ---------------------------------------------------------------------------------------------- flows
# (name, description, note, state)   state: same | changed | fix | end
CURRENT_FLOW = [
    ("Load audio", "Read the recording", "", "same"),
    ("Diarization", "pyannote marks who spoke when", "", "same"),
    ("Speaker labelling", "Doctor or Patient, from a stored voice print", "Guessed if no print", "same"),
    ("Silero trim", "Cuts each turn down to speech", "Optional. 21 Oct test: turn off", "same"),
    ("Language ID", "Whisper small picks each turn's language", "Sometimes wrong for English", "same"),
    ("Speech to text", "IndicConformer for Tamil, Whisper for English", "", "same"),
    ("Normalisation", "English words and digits put back", "", "same"),
    ("Translation", "MADLAD turns the text into English", "Can change the meaning", "same"),
    ("Note drafting", "Qwen2.5 7B writes the note from the English", "", "same"),
    ("Clinician review", "A person reads the note", "Speed (RTF) 0.19", "end"),
]

PROPOSED_FLOW = [
    ("Load audio", "Read the recording", "", "same"),
    ("Diarization", "Nemotron 3 marks who spoke when", "Target: DER 12% or less", "changed"),
    ("Speaker labelling", "Doctor or Patient, from a stored voice print", "Fix: record voices again. Target: 90% right", "fix"),
    ("Speech to text", "Flex writes every turn", "Feeds Language ID", "changed"),
    ("Language ID", "English if 70% of Flex's words are in English letters", "Replaces the Whisper guess", "changed"),
    ("Speech to text", "IndicConformer rewrites the Tamil turns", "Target: OIWER 33 or less", "changed"),
    ("Normalisation", "Tamil number words turned into digits", "Fix in week 2. Target: 80% of numbers kept", "fix"),
    ("Note drafting", "Qwen3 14B writes the note from the transcript", "Target: 95% of statements supported", "changed"),
    ("Safety check", "Flags any number or dose nobody said", "Fix: no false alarms", "fix"),
    ("Clinician review", "A person approves the note", "Speed (RTF) today 0.67", "end"),
]

CHANGED_ROWS = [
    ["Step", "Current flow", "Proposed flow", "Why"],
    ["Diarization", "pyannote", "Nemotron 3", "About 16 times faster; same accuracy on our check"],
    ["Speaker labelling", "Voice print; guessed if none", "Voice print; re-record needed", "8 of 10 stored prints use a retired model"],
    ["Silero trim", "Optional", "Removed", "No gain; front end 11.9% faster without it"],
    ["Language ID", "Whisper small, per turn", "Decided from Flex's own text", "The old guess mislabelled some English turns"],
    ["Speech to text", "IndicConformer (Tamil), Whisper (English)", "Flex on every turn; IndicConformer on Tamil turns", "English parts: OIWER 28.7 down to 16.2"],
    ["Normalisation", "English words and digits", "Adds Tamil number words to digits (to build)", "Only 51% of numbers reach the note today"],
    ["Translation", "MADLAD to English", "Removed", "Qwen3 14B reads Tamil directly; needs the number fix"],
    ["Note drafting", "Qwen2.5 7B", "Qwen3 14B, strict rules", "Made-up numbers 7 down to 2; medicine names 50% up to 83%"],
    ["Safety check", "Note guard", "Same guard, must read Tamil numbers", "False alarms on both sample notes today"],
]

# ---------------------------------------------------------------------------------------------- results
RESULT_CATS = ["English parts (3)", "Tamil (6)", "Samples 1 and 2", "All 11"]
RESULT_CURRENT = (28.7, 53.3, 54.7, 47.2)
RESULT_PROPOSED = (16.2, 46.5, 53.7, 40.1)

BEHIND_ROWS = [
    ["Measure", "Current flow", "Proposed flow", "Plan"],
    ["Speed (RTF)", "0.19", "0.67", "Shorter note (measured), then facts-first note; week 3 to 4"],
    ["Visits with right speaker count", "11 of 11", "10 of 11", "Re-check with the test set; choose diarizer in week 4"],
    ["Doctor voice match, sample 1", "0.59", "0.44 (needs 0.45)", "Record voices again in week 2"],
    ["Numbers that reach the note", "42%", "51%", "Number converter in week 2: 80% or more"],
    ["Note overlap with doctor's note (ROUGE-1)", "0.457", "0.421", "Only 2 notes so far; doctor writes 8 to 10 in weeks 1 to 2"],
]

# ---------------------------------------------------------------------------------------------- speed
TIME_ROWS = [
    ["Step", "Seconds", "Share", "RTF"],
    ["Load audio", "2.3", "0.2%", "0.001"],
    ["Diarization", "4.5", "0.3%", "0.002"],
    ["Speech to text: Flex, every turn", "360.4", "25.8%", "0.172"],
    ["Speaker labelling (voice print)", "10.1", "0.7%", "0.005"],
    ["Speech to text: IndicConformer", "62.3", "4.5%", "0.030"],
    ["Note drafting (Qwen3 14B)", "956.6", "68.5%", "0.457"],
    ["Whole flow", "1,396", "100%", "0.666"],
]
SPEED_CATS = ["Proposed today", "1 Shorter note", "2 Facts-first note", "3 Cheaper routing", "4 Faster decoding", "Current flow"]
SPEED_VALS = (0.666, 0.53, 0.37, 0.28, 0.24, 0.193)

# ---------------------------------------------------------------------------------------------- fixes
FIX_ROWS = [
    ["Fix inside the proposed flow", "Evidence today", "Pass check", "Week"],
    ["Tamil number words to digits (Normalisation)", "51% of numbers reach the note", "80% or more reach the note", "2"],
    ["Safety check reads Tamil numbers", "False alarm on both sample notes", "No false alarms on the 2 samples", "2"],
    ["Record the doctors' voices again", "8 of 10 stored prints are ignored", "Doctor and Patient labels 90% or more right", "2 to 3"],
    ["Shorter note format", "Note is 68.5% of the time", "Note time down 18% or more, no facts lost", "3"],
    ["Facts-first note (model lists facts, code writes the note)", "Estimate: 60 to 70% less to generate", "RTF 0.40 or less in a prototype", "3 to 4"],
    ["Choose the diarizer (Nemotron 3 or pyannote)", "Accuracy tie; voice match fell on sample 1", "Chosen on the test set, with DER measured", "4"],
    ["Re-tune the Language ID rule (70% English letters)", "Tuned on the same 11 recordings", "OIWER not worse than 40.1 on the test set", "4"],
]

# ---------------------------------------------------------------------------------------------- fine-tuning
FT_ROWS = [
    ["Rank", "What", "Approach", "Why"],
    ["1", "Tamil speech to text (IndicConformer)", "Fine-tune on our own corrected recordings", "In published work, in-domain data gave almost all of the gain"],
    ["2", "Medicine names, doses, numbers", "Word list and number converter; no training", "Cheap, and these are the errors that matter most"],
    ["3", "Speaker labelling", "Tune thresholds on the test set", "No training needed"],
    ["4", "Diarization", "Only if DER is above 10% after tuning", "Published gain from training was about 1 point"],
    ["5", "Note model (Qwen3 14B)", "Not first; few-shot examples and strict rules", "A published few-shot GPT-4 beat a fine-tuned model"],
]

FT_METHOD = [
    ("Data", ["About 5 hours of consented visits by end of week 3 (pilot).", "A Tamil reader corrects a computer draft; a second reader checks 1 in 10.",
              "Spelling rules agreed first: Tamil in Tamil, English medical words in English letters, numbers as digits."]),
    ("Training", ["Start from the Tamil IndicConformer checkpoint; low learning rate; about 25% public Tamil mixed in.",
                  "Test whole doctors and patients not seen in training. Stop early on a held-out set."]),
    ("Check", ["Score before and after on the same test set with OIWER, WER, CER.",
               "Also score a general Tamil set, to see nothing else got worse."]),
]

GATES = [
    ("End of week 1", "Tamil checkpoint we use is confirmed trainable and the training environment loads it.", "Switch to the Qwen3-ASR option, or cut scope to number and word-list fixes only."),
    ("End of week 2", "One-hour training test finishes; starting scores measured on the real-visit test set.", "Fix memory or speed first; rent a GPU only if our card cannot do it."),
    ("End of week 3", "Pilot on about 5 hours is 8% or more better than the starting score (OIWER).", "Check label quality and spelling rules before collecting more."),
    ("End of week 4", "Result confirmed on the test set; decision paper written.", "Manager decides: scale up to 25 hours, fix the data, or stop."),
]

# ---------------------------------------------------------------------------------------------- four-week plan
# One list of weekly deliverables: used by both decks and by the Weekly deliverables sheet in Scribe_Tracker_v3.xlsx.
# week -> (dates, focus, [(deliverable, who, done when, [Plan task numbers])])
DELIVERABLES = {
    "Week 1": ("26 to 30 Oct", "Prepare", [
        ("Reader and doctor named; dataset access requested; licences checked", "Team lead, Engineer", "Both named; dataset access asked on day 1; yes/no per model", ["1.1", "1.2", "1.3"]),
        ("Spelling rules page; meaning of BER and Focus", "Tamil reader, Team lead", "One page agreed; meanings written down", ["1.4", "1.5"]),
        ("Test set: first 5 visits", "Tamil reader", "5 visits complete; 1 in 10 checked by a second person", ["1.6"]),
        ("Training environment ready", "Engineer", "Existing Tamil checkpoint loads, can be trained, and transcribes", ["1.7"]),
        ("Consented recordings started", "Team lead", "Collection running; consent forms on file", ["1.8"]),
    ]),
    "Week 2": ("2 to 6 Nov", "Starting scores and fixes", [
        ("Test set complete: 8 to 10 visits", "Tamil reader", "Every item exists for every visit", ["2.1"]),
        ("Starting scorecard on real visits; blank targets set", "Engineer, Team lead", "Both flows scored; no blank Minimum left", ["2.2", "2.3"]),
        ("Number converter and safety-check fix", "Engineer", "Numbers kept 80% or more; no false alarms", ["2.4", "2.5"]),
        ("New doctor voice prints", "Engineer", "Stored for every doctor in the test set", ["2.6"]),
        ("Training-test report; cause of slow notes", "Engineer", "One-hour run finishes; cause in the Log", ["2.7", "2.8"]),
        ("5 hours of consented recordings", "Team lead", "5 hours recorded, consent forms on file", ["2.10"]),
    ]),
    "Week 3": ("9 to 13 Nov", "Pilot training", [
        ("About 5 hours of corrected training audio", "Tamil reader", "Corrected; two readers differ on under 5%", ["3.1"]),
        ("Pilot model and before / after score table", "Engineer", "OIWER 8% or more better than the starting score", ["3.2"]),
        ("Doctor and Patient labels re-tested", "Engineer", "Labels right 90% or more", ["3.3"]),
        ("Shorter note format", "Engineer", "Note time down 18% or more", ["3.4"]),
    ]),
    "Week 4": ("16 to 20 Nov", "Evaluate and decide", [
        ("Facts-first note prototype", "Engineer", "RTF 0.40 or less; facts found not lower", ["4.1"]),
        ("Week 4 scorecard, with speed measured", "Engineer", "Every measurable score updated; RTF 0.53 or less", ["4.2", "4.6"]),
        ("List of the pilot's main mistakes", "Tamil reader", "Main error types listed", ["4.3"]),
        ("Diarizer chosen; Language ID rule re-tuned", "Engineer", "DER measured; OIWER not worse than 40.1", ["4.4", "4.5"]),
        ("Doctor review of 10 notes", "Doctor", "No wrong dose or drug; 95% supported", ["4.7"]),
        ("Decision paper and week 4 decision", "Team lead", "Paper written; decision in the Log", ["4.8", "4.9"]),
    ]),
}
# Week checks: GATES below.  Manager brief: one line per week.
MANAGER_WEEKS = [
    ("Week 1", "26 to 30 Oct", "Prepare", "Reader and doctor named; test set started (5 visits); training environment ready; recordings being collected", "Tamil checkpoint loads; 5 visits hand-checked"),
    ("Week 2", "2 to 6 Nov", "Starting scores and fixes", "Starting scorecard on real visits; number converter and safety-check fix; new voice prints; 5 hours of consented recordings", "Starting scores measured; numbers kept 80% or more; no false alarms"),
    ("Week 3", "9 to 13 Nov", "Pilot training", "About 5 hours of corrected audio; pilot model with before / after scores; shorter note format", "OIWER 8% or more better than the starting score; labels 90% or more"),
    ("Week 4", "16 to 20 Nov", "Evaluate and decide", "Week 4 scorecard; list of the pilot's mistakes; doctor review of 10 notes; decision paper", "Manager decides: scale up, fix the data, or stop"),
]

# workstream x week grid for the timeline slide
GRID_HEAD = ["Workstream", "Week 1", "Week 2", "Week 3", "Week 4"]
GRID = [
    ["Test set and scoring", "First 5 visits hand-checked", "Visits 6 to 10; starting scorecard", "Re-score with pilot model", "Final scorecard"],
    ["Fixes in the flow", "Spelling rules; licence check", "Number converter; safety check; voice prints", "Label re-check", "Diarizer choice; Language ID rule"],
    ["Fine-tuning pilot", "Access; checkpoint; environment", "One-hour training test; start correcting", "About 5 h corrected; pilot run", "Review mistakes; report"],
    ["Speed", "-", "Find why the note is slow", "Shorter note; facts-first prototype", "Measure RTF"],
    ["Reviews and decisions", "Name reader and doctor", "Week 2 check", "Week 3 check", "Doctor reviews 10 notes; manager decision"],
]
# (row, col) -> fill, to colour the grid by workstream
GRID_FILL = {}
_fill = ["DDF1F0", "E4EAF5", "FCE9DB", "EDEFF3", "F3E9F7"]
for r, f in enumerate(_fill, start=1):
    for c in range(1, 5):
        GRID_FILL[(r, c)] = f

# ---------------------------------------------------------------------------------------------- targets
TARGET_HEAD = ["Measure", "Current flow", "Proposed flow today", "End of week 4: Minimum", "End of week 4: Goal", "Full programme (after week 4)"]
TARGET_ROWS = [
    ["OIWER (lower is better)", "47.2", "40.1", "8% better than the week 2 starting score", "15% better than the starting score", "33, then 25, best case 20"],
    ["Numbers that reach the note, %", "42", "51", "80", "90", "95"],
    ["False 'made-up dose' alarms, 2 samples", "-", "2", "0", "0", "0"],
    ["Doctor and Patient labelled right, %", "-", "-", "90", "95", "98"],
    ["Diarization error rate (DER), %", "-", "-", "Measured; diarizer chosen", "12 or less", "10, then 8"],
    ["Statements supported by the visit, %", "-", "-", "Measured", "95", "98"],
    ["Speed (RTF, lower is faster)", "0.19", "0.67", "0.53", "0.40", "0.35, then 0.25"],
]

# ---------------------------------------------------------------------------------------------- resources
RES_ROWS = [
    ["Need", "When", "Effort (estimate)", "Cheaper or other way", "Cost"],
    ["Tamil reader", "Weeks 1 to 3", "About 20 to 40 hours: test set and 5 hours of training audio", "Computer drafts first; free tools (Label Studio, ELAN)", "Staff time"],
    ["Doctor", "Weeks 1 to 2, week 4", "About 1 day for notes, half a day to review 10 notes", "AI draft notes that the doctor only corrects", "Staff time"],
    ["Engineer", "Weeks 1 to 4", "One person full time", "-", "Staff time"],
    ["Consented recordings", "5 hours by end of week 2", "Consent forms and secure storage", "Public Tamil data is free but cannot replace our own", "Staff time"],
    ["Access and licences", "Ask on day 1", "A few hours", "None", "Free; legal advice only if outsourced (quote)"],
    ["GPU for training", "Week 2 test decides", "Our own card should be enough", "Rent a cloud GPU only if the test fails", "Own card: none. Cloud: per hour (quote)"],
    ["Competitor systems", "Not in these 4 weeks", "Only if scale-up is approved", "Use the public scoreboard until then", "Pay per use (quote)"],
]

RISKS = [
    ["Risk", "What could happen", "What we do"],
    ["Not enough consented recordings", "Pilot has less than 5 hours; result only a direction", "Start collection in week 1; report the hours with the result"],
    ["Tamil gains less than Hindi studies", "Pilot gain under 8%", "Check labels and spelling rules; the week 3 check decides"],
    ["Dataset access (IndicVoices) is delayed", "Public Tamil mix cannot be used", "Ask on day 1; train on our own 5 hours only if it is late"],
    ["Wrong numbers or doses in notes", "Patient safety", "Number converter, safety check and mandatory clinician review"],
    ["Results use scripted recordings", "Real visits may score worse", "Test set built from consented real visits from week 1"],
]

DECISIONS = [
    "Approve the proposed flow as the working design (not live) for the next four weeks.",
    "Name a Tamil reader (20 to 40 hours) and a doctor (about 2 days) for weeks 1 to 4.",
    "Approve use of consented clinic recordings for the test set and the pilot (5 hours).",
    "Defer paid items (cloud GPU, competitor systems) until the week 4 decision.",
]

# ---------------------------------------------------------------------------------------------- competitors (outlook)
SYSTEMS = [("Sarvam Audio", 14.2, "c"), ("Saarika 2.5", 14.9, "c"), ("Gemini 3 Pro", 15.7, "c"), ("Amazon Transcribe", 19.3, "c"), ("Gemini 3 Flash", 19.9, "c"),
           ("IndicConformer (our Tamil engine)", 19.9, "o"), ("ElevenLabs Scribe v2", 20.4, "c"), ("Microsoft", 28.0, "c"), ("Us: goal", 25.0, "u"),
           ("Us: minimum", 33.0, "u"), ("Us: proposed flow today", 40.1, "u"), ("OmniASR 7B", 43.1, "o"), ("OmniASR 1B", 49.0, "o"),
           ("GPT-4o Mini Transcribe", 51.9, "c"), ("AssemblyAI", 57.4, "c"), ("GPT-4o Transcribe", 64.2, "c"), ("Deepgram Nova 3", 67.8, "c")]

# ---------------------------------------------------------------------------------------------- glossary (one section, three slides)
GLOSS_FLOW = [
    ["Term", "Meaning"],
    ["Current flow", "The flow that was live until 22 Oct 2026."],
    ["Proposed flow", "The flow tested on 23 Oct on 11 recordings. Not live."],
    ["Diarization", "Works out who spoke when and splits the audio into speaker turns (pyannote or Nemotron 3)."],
    ["Speaker labelling", "Names each speaker Doctor or Patient, using the doctor's stored voice print."],
    ["Silero trim", "Cuts each turn down to speech (Silero VAD). Removed in the proposed flow."],
    ["Language ID", "Decides whether a turn is English or Tamil."],
    ["Speech to text", "Turns speech into text (also called ASR)."],
    ["Normalisation", "Puts English words and digits back into the text; in the proposed flow it also turns Tamil number words into digits."],
    ["Translation", "Turns the Tamil text into English (MADLAD). Removed in the proposed flow."],
    ["Note drafting", "A language model writes the clinical note from the text."],
    ["Safety check", "Flags any number or dose in the note that nobody said. It flags; it does not block."],
    ["Clinician review", "A doctor reads and approves the note. Always required."],
]
GLOSS_SCORES = [
    ["Score", "Meaning", "Better is"],
    ["OIWER", "Share of words wrong, not counting valid spelling differences. Our main speech score.", "Lower"],
    ["WER", "Word error rate: share of words wrong, missing or extra. Any spelling difference counts.", "Lower"],
    ["CER", "Character error rate: like WER, counted by letters.", "Lower"],
    ["DER", "Diarization error rate: share of time given to the wrong speaker or to nobody.", "Lower"],
    ["JER", "Error counted for each speaker, so a quiet speaker counts as much as a talkative one.", "Lower"],
    ["Speaker count", "Share of visits where the number of people found is right.", "Higher"],
    ["RTF (speed)", "Processing seconds per second of audio. 0.25 means a 10-minute visit takes 2.5 minutes.", "Lower"],
    ["ROUGE-1, 2, L", "Words, word pairs and longest word run shared with a doctor-written note.", "Higher"],
    ["BERTScore, chrF", "How close two notes are in meaning (BERTScore) and in letters (chrF).", "Higher"],
    ["Supported statements", "Share of statements in the note that the visit supports (faithfulness).", "Higher"],
    ["BER, Focus", "Meaning to be written down in week 1; no target until then.", "-"],
]
GLOSS_MODELS = [
    ["Term", "Meaning"],
    ["pyannote, Nemotron 3", "Diarization models: pyannote in the current flow, Nemotron 3 (NVIDIA) in the proposed flow."],
    ["IndicConformer", "The Tamil speech engine we already use."],
    ["Flex", "Indic-Transcribe Flex: a newer speech engine that keeps English words in English letters."],
    ["Whisper", "Speech models used in the current flow: small for Language ID, large for English."],
    ["MADLAD", "Translation model used in the current flow."],
    ["Qwen2.5 7B, Qwen3 14B", "Language models that write the note: current flow, proposed flow."],
    ["Fine-tuning", "Further training of the Tamil speech engine on our own corrected recordings."],
    ["Test set", "8 to 10 visits with hand-checked text, speaker times and doctor-written notes. Used only for scoring."],
    ["Minimum, Goal, Best case", "Minimum must be reached; Goal is what we expect; Best case is the best we can credibly aim for."],
    ["Week check", "A pass or fail test at the end of a week. If it fails, we fix before going on."],
]
