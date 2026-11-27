"""
Checks on the draft note. The note is ALWAYS shown to the doctor to edit; these checks only (a) highlight lines that
look unsupported, and (b) refuse a note in the two cases that are plainly invented.

  check()            lines with numbers or words that appear nowhere in the transcript (to highlight, never to block)
  should_withhold()  True only for an invented dose-like number (a medicine strength or volume that nobody said) or
                     a quote from a speaker who never spoke
  enough_to_draft()  False when the transcript is too short for a note (a greeting only): the model invents a whole
                     consultation from almost nothing

Why these limits: on 10 real consultations the word-matching check flagged about 4 lines per note whatever the
prompt, because Tamil-to-English translation is paraphrased; blocking on that count withheld 6 of 10 good notes.
"""
import os
import re

# Words the note format and ordinary paraphrase use without them being facts from the consultation.
VOCAB = set("""
chief complaint history symptoms symptom duration relevant allergies allergy discussed examination vitals vital
assessment plan advice medicines medicine medication medications mentioned consultation patient patients doctor
reports reported report states stated suggested advised recommended current present currently previous previously
episode similar earlier before since about approximately regarding following review reviewed results result
determine determined specified specification nature further steps verify unrelated interrupted interruption
recorded included include includes following based indicated indicates noted noting there their which would should
could because during after being having taking taken take please sections section table drug dose frequency
instructions instruction examination follow-up followup without within another other these those where while
occurred occurs occurring began started verify unclear wording transcript stopped prescribed ambiguous status recording
""".split())

MIN_WORDS = int(os.environ.get("NOTE_MIN_WORDS", "40"))     # transcript words needed before a note is drafted

_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty".split())}
_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90})
_UNIT = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ml|g|iu|units?)\b", re.I)
_SPEAKER_LINE = re.compile(r"^\[\d+:\d+\]\s*(Patient|Companion[^:]*|Doctor|Third party[^:]*):\s*(.*)$", re.M)
_ROLE_IN_NOTE = re.compile(r"(?m)^\W*(Patient|Companion|Third party|Doctor)\b[^:\n]{0,12}:")
_ROLE_IN_TRANSCRIPT = re.compile(r"(?m)^\[\d+:\d+\]\s*(Patient|Companion|Third party|Doctor)")


def _stem(w):
    return w[:5]


def transcript_words(transcript):
    """Number of spoken words in the English transcript (the '[00:12] Doctor:' labels are not counted)."""
    return sum(len(m.group(2).split()) for m in _SPEAKER_LINE.finditer(transcript or ""))


def enough_to_draft(transcript):
    return transcript_words(transcript) >= MIN_WORDS


def not_enough(words):
    return ("**Draft Consultation Note**\n\nNo note was drafted: the recording has too little speech "
            f"({words} words) to write a note from. Check that the whole consultation was recorded; "
            "the transcript is available.")


_LABEL = re.compile(r"^\[\d+:\d+\]\s*[A-Za-z][^:\n]{0,30}:", re.M)          # "[00:50] Doctor:" is not speech
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")                          # 10:30
_MONEY = re.compile(r"(?:(?:rs\.?|inr|usd|₹|\$)\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:rupees?|rs\b|inr|dollars?|usd|lakhs?))", re.I)


def supported_numbers(transcript):
    """Numbers the speakers actually said: digits and number words ('three days' supports '3 days',
    'one thousand two hundred' supports 1200). Speaker labels with their timestamps, clock times and amounts of
    money are removed first, so a bill of 500 rupees or a '[00:50]' label cannot make a '500 mg' or '50 mg' look said."""
    from code_mix import numerize
    src = _MONEY.sub(" ", _CLOCK.sub(" ", _LABEL.sub("", (transcript or "").lower())))
    nums = set(re.findall(r"\d+(?:\.\d+)?", numerize(src, guard=False)))
    words = set(re.findall(r"[a-z]+", src))
    for w, v in _WORDS.items():
        if w in words:
            nums.add(str(v))
    return nums


def check(note, transcript, min_words=2):
    """-> list of {"line", "words", "numbers"} for note lines that look unsupported by the transcript (to highlight)."""
    if not note:
        return []
    src = (transcript or "").lower()
    src_stems = {_stem(w) for w in re.findall(r"[a-z]{3,}", src)}
    src_nums = supported_numbers(transcript)
    vocab_stems = {_stem(v) for v in VOCAB}
    out = []
    for raw in note.splitlines():
        line = re.sub(r"[*#|`_]", " ", raw).strip(" -•\t")
        if len(line) < 12 or line.lower().startswith("note:"):
            continue
        words = sorted({w for w in re.findall(r"[a-z]{6,}", line.lower())
                        if w not in VOCAB and _stem(w) not in src_stems and _stem(w) not in vocab_stems})
        nums = sorted({n for n in re.findall(r"\d+(?:\.\d+)?", line) if n not in src_nums and not re.fullmatch(r"[1-6]", n)})
        if nums or len(words) >= min_words:
            out.append({"line": line[:160], "words": words[:8], "numbers": nums})
    return out


def invented_role(note, transcript):
    """True if the note quotes a speaker who never spoke (a 'Companion:' line when no companion is in the transcript)."""
    spoke = {m.group(1) for m in _ROLE_IN_TRANSCRIPT.finditer(transcript or "")}
    return any(m.group(1) not in spoke for m in _ROLE_IN_NOTE.finditer(note or ""))


def invented_dose(note, transcript):
    """True if the note contains a medicine strength or volume (500 mg, 10 ml ...) that nobody said."""
    src_nums = supported_numbers(transcript)
    for m in _UNIT.finditer(note or ""):
        n = re.match(r"\d+(?:\.\d+)?", m.group(0)).group(0)
        if n not in src_nums:
            return True
    return False


def should_withhold(note, transcript):
    return invented_dose(note, transcript) or invented_role(note, transcript)


def withheld():
    return ("**Draft Consultation Note**\n\nThe draft note was withheld: it contained a medicine dose or a speaker that "
            "is not in the transcript (see note_flags). Write the note from the transcript, or record again.")
