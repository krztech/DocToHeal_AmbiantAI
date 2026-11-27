"""
Clinical post-edit pass: prompt + deterministic safety checks (no torch, so it is unit-testable on its own).

The LLM (Qwen via Ollama) may only tidy the literal IndicTrans2 English. Its answer is accepted only if
every check below passes; otherwise the pipeline keeps the IndicTrans2 text and flags it for the doctor.
The LLM never writes to `english` or `text_norm`; see scribe_core.post_edit_translation.
"""
import re

POST_EDIT_SYSTEM_PROMPT = """You are a precise Medical Copyeditor. Your sole task is to align a literal machine translation with its original regional source text.

CRITICAL SAFETY RULES:
1. NO DIAGNOSTIC INFERENCE: Never upgrade lay terms to clinical diagnoses. Keep the speaker's exact wording. If the translation says "sugar" or "BP", keep "sugar" or "BP". Do not rewrite them to "diabetes" or "blood pressure".
2. SOURCE ALIGNMENT: Compare the [LITERAL ENGLISH TRANSLATION] against the [ORIGINAL SOURCE]. Make sure meaning, entities and clinical context match exactly. Never add a symptom, condition or instruction that is not in the source.
3. NEGATION PARITY: Negations must match. If the source says a symptom is absent (e.g. "illai"), the English MUST contain a negation ("no", "not", "never", "without"). If the source has no negation, the English MUST NOT have one.
4. PRESERVE NUMERICS & DRUGS: Keep all numbers, doses, units, drug names and timelines exactly as they appear in the literal translation.
5. WHEN UNSURE, CHANGE NOTHING: If you are not certain an edit is needed, return the literal translation unchanged.
6. NO VERBOSITY: Output only the corrected English text on one line. No notes, preambles or markdown."""

POST_EDIT_USER_PROMPT = """[GLOSSARY (REVIEWED ENTRIES ONLY)]
{glossary_list}

[ORIGINAL SOURCE]
{source}

[LITERAL ENGLISH TRANSLATION]
{literal}

Corrected English Text:"""

REJECTED_SUFFIX = " (LLM translation review failed, verify source)"

# Tamil script roots. Roots, not words, so suffixes are covered:
#   இல்ல -> இல்லை, இல்லாமல், இல்லீங்க      மாட்ட -> மாட்டேன், மாட்டார்
#   முடியா / முடியல -> முடியாது, முடியல     வேண்டா -> வேண்டாம்
# NOT 'முடி' (hair, or 'finished') and NOT 'வேண்' (வேண்டும் = "want/need", an affirmative).
TAMIL_NEGATION_ROOTS = ("இல்ல", "மாட்ட", "முடியா", "முடியல", "வேண்டா")

# Word-final negative endings on verbs (formal and spoken). Anchored to the END of a whole word, never
# loose 'ல'/'லை': தலை (head), இலை (leaf), காய்ச்சலை (fever + case ending) must not match.
#   வில்லை/வில்ல  -> வலிக்கவில்லை      ாமல் -> சாப்பிடாமல் ("without eating")
#   ாது          -> குறையாது, கூடாது   (needs >= 2 letters before it, so காது = "ear" does not match)
#   க்கல(ை)      -> வலிக்கல, படிக்கலை   (spoken past negative of -க்க verbs)
TAMIL_NEGATION_ENDINGS = (re.compile(r"\S+வில்லை?$"), re.compile(r"\S+ாமல்$"),
                          re.compile(r"\S{2,}ாது$"), re.compile(r"\S+க்கலை?$"))
# Spoken negatives that no ending rule can safely cover. Add forms here only from real recordings.
TAMIL_NEGATIVE_WORDS = frozenset({"வரல", "வரலை", "பண்ணல", "பண்ணலை", "சாப்பிடல", "சாப்பிடலை", "தெரியல", "தெரியலை"})

ENGLISH_NEGATION = (r"\bno\b", r"\bnot\b", r"\bwithout\b", r"\bnever\b", r"\bnone\b", r"\bnothing\b",
                    r"\bneither\b", r"\bnor\b", r"\bcannot\b", r"\bunable\b", r"\babsent\b",
                    r"\bdenies\b", r"\bdeny\b", r"\bnegative\b", r"n't")

_NUM = re.compile(r"\d+(?:\.\d+)?")


def has_tamil_negation(text):
    text = text or ""
    if any(root in text for root in TAMIL_NEGATION_ROOTS):
        return True
    for w in (x.strip(".,?!;:\"'()") for x in text.split()):
        if w in TAMIL_NEGATIVE_WORDS or any(p.match(w) for p in TAMIL_NEGATION_ENDINGS):
            return True
    return False


def english_negation_count(text):
    low = (text or "").lower().replace("’", "'")
    return sum(len(re.findall(p, low)) for p in ENGLISH_NEGATION)


def has_english_negation(text):
    return english_negation_count(text) > 0


def verify_negation_parity(source, literal, edited, lang="ta"):
    """True only if the edit neither dropped, invented nor merged a negation.

    Rule A compares COUNTS of English negation cues in the literal and the edit, so dropping one of two
    negations ("No pain, cannot sleep" -> "No pain, sleeps poorly") is caught. It is strict on purpose:
    "no fever and no cough" -> "no fever or cough" is rejected too. A rejection only means the pipeline
    keeps the IndicTrans2 text, so a false alarm costs a missed clean-up, never a wrong note.
    Rule B (Tamil only; the rules above are Tamil script) compares the source with the edit.
    """
    if english_negation_count(literal) != english_negation_count(edited):
        return False
    if lang == "ta" and has_tamil_negation(source) and not has_english_negation(edited):
        return False
    return True


def negation_review(source, literal, lang="ta"):
    """Flag a translation that may have lost a negation BEFORE any LLM is involved."""
    return lang == "ta" and has_tamil_negation(source) and not has_english_negation(literal)


_DOSE = re.compile(r"([A-Za-z][A-Za-z\-]{3,})\W{0,3}(\d+(?:\.\d+)?)\s*(mg|mcg|ml|g|iu|units?)?\b", re.I)
_NOT_DRUG = {"take", "give", "given", "dose", "doses", "about", "around", "after", "before", "twice", "thrice",
             "every", "once", "daily", "nearly", "since", "than", "only", "tablet", "tablets", "capsule", "capsules"}

# A reversed meaning that keeps every number and negation word. An edit may not swap one side of a pair for the other.
_OPPOSITES = [("increase", "decrease"), ("increased", "decreased"), ("increasing", "decreasing"), ("more", "less"),
              ("worse", "better"), ("worsen", "improve"), ("high", "low"), ("higher", "lower"), ("up", "down"),
              ("before", "after"), ("left", "right"), ("morning", "night"), ("morning", "evening"),
              ("start", "stop"), ("started", "stopped"), ("continue", "stop"), ("gain", "loss"), ("fast", "slow"),
              ("can", "cannot"), ("always", "never"), ("full", "empty"), ("severe", "mild"), ("sudden", "gradual"),
              ("constipation", "diarrhea"), ("hot", "cold"), ("add", "remove"), ("with", "without")]


def numbers_preserved(literal, edited):
    """The numbers of the literal translation, in the same order and the same count, and each medicine kept with its
    own dose. (A set comparison let two doses be swapped between medicines.)"""
    if _NUM.findall(literal or "") != _NUM.findall(edited or ""):
        return False
    pairs = lambda t: sorted((n.lower(), d, (u or "").lower()) for n, d, u in _DOSE.findall(t or "")
                             if n.lower() not in _NOT_DRUG)
    lit = pairs(literal)
    return not lit or all(p in pairs(edited) for p in lit)


def meaning_preserved(literal, edited):
    """False if the edit swapped a word for its opposite (increase/decrease, before/after, left/right ...)."""
    lw = set(re.findall(r"[a-z']+", (literal or "").lower()))
    ew = set(re.findall(r"[a-z']+", (edited or "").lower()))
    for a, b in _OPPOSITES:
        for x, y in ((a, b), (b, a)):
            if x in lw and y in ew and y not in lw and x not in ew:
                return False
    return True


def sane_length(literal, edited):
    """Reject an edit that pads (hallucinated content) or truncates (dropped content)."""
    n, m = len((literal or "").split()), len((edited or "").split())
    if m == 0:
        return False
    if m > int(1.5 * n) + 6:
        return False
    if n >= 4 and m < n / 2:
        return False
    return True


def reviewed_glossary(terms):
    """Glossary lines for the prompt. Only status=reviewed entries: draft ones are flags for the doctor,
    not facts the LLM may rely on."""
    rows = [f'"{t["matched"]}" -> "{t["english"]}"' for t in (terms or []) if t.get("reviewed") and t.get("exact")]
    return "\n".join(rows) if rows else "(none)"


def clean_llm_line(text):
    """Strip an echoed label, quotes and extra whitespace. Returns '' if the model returned several lines."""
    t = (text or "").strip()
    t = re.sub(r"^\s*(corrected english text|corrected|output)\s*:\s*", "", t, flags=re.I)
    lines = [x.strip() for x in t.splitlines() if x.strip()]
    if len(lines) != 1:
        return ""
    return lines[0].strip('"“” ')
