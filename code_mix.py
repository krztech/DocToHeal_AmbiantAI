"""
Code-mix recovery: put the English back into Indic-script ASR output, BEFORE translation.

Why this step exists
--------------------
Indic ASR writes every word in the target script, including the English words the doctor actually
said. "Metformin" comes back as "மெட் ஃபார்மின்", "dizziness" as "டிசினிஸ்", "130 by 80" as
"ஒன் ஹண்ட்ரட் அண்ட் தேர்ட்டி பை எயிட்டி". The translator then reads those as Tamil words, which is how a
consultation note ends up saying "Met Farm", "Disney's" and "One Hundred and Seventy-Eight"
(every one of those is a real line in eval_output/eval_report.md).

How a word is recovered, in order of how much it is trusted:
  1. alias  - the Indic spelling is listed in ALIASES below. Exact string lookup, no guessing.
  2. exact  - the token's consonant skeleton equals a lexicon entry's skeleton. Tamil script does not
              distinguish k/g, t/d, p/b, s/z/j, so the skeleton collapses those on purpose:
              "met faarmin" and "metformin" both reduce to MTFRMN.
  3. near   - one edit away from exactly one lexicon entry. Marked "?" in the output for the doctor.

Two gates keep native speech safe. A token is only matched if it *looks like* a loanword (it uses a
Grantha letter, ends in a consonant Tamil words never end in, or has a cluster Tamil phonotactics
forbid such as ட்ர in கண்ட்ரோல்) or its skeleton is long enough that a collision is improbable; and a
near match with two equally close candidates is refused rather than guessed, because "after food" and
"before food" are one edit apart.

Nothing outside the lexicon can ever be produced, so this step cannot invent a drug name. The ASR text
is never overwritten: the result is stored as `text_norm` beside it and every substitution is listed.

Limits: it cannot repair a word the ASR genuinely lost. "Amlodipine 5 mg" heard as "ஐம் நாட் எ பாயிண்ட்
ஃபைவ்" ("I'm not a point five") is gone before this code runs; `unresolved` flags the turn instead.
"""
import csv
import os
import re
import unicodedata

TAMIL_RANGE = (0x0B80, 0x0BFF)
DEVA_RANGE = (0x0900, 0x097F)

# ---------------------------------------------------------------- romanization
# Tamil and Devanagari code points do not overlap, so one set of tables covers both scripts.
_CONS = {
    "க": "k", "ங": "ng", "ச": "s", "ஞ": "ny", "ட": "t", "ண": "n", "த": "th", "ந": "n", "ப": "p",
    "ம": "m", "ய": "y", "ர": "r", "ல": "l", "வ": "v", "ழ": "zh", "ள": "l", "ற": "r", "ன": "n",
    "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h", "ஶ": "sh",
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
    "ञ": "ny", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
    "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r",
    "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_VOWELS = {
    "அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ii", "உ": "u", "ஊ": "uu", "எ": "e", "ஏ": "ee",
    "ஐ": "ai", "ஒ": "o", "ஓ": "oo", "ஔ": "au",
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऑ": "o",
}
_SIGNS = {
    "ா": "aa", "ி": "i", "ீ": "ii", "ு": "u", "ூ": "uu", "ெ": "e", "ே": "ee", "ை": "ai",
    "ொ": "o", "ோ": "oo", "ௌ": "au",
    "ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "े": "e", "ै": "ai",
    "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o",
}
_VIRAMA = {"்", "्"}                       # Tamil pulli, Devanagari halant
_AFTER = {"ं": "n", "ँ": "n", "ः": "h", "़": "", "ஂ": "n"}
_AYTHAM = "ஃ"                                   # ஃ : ஃப = f, ஃஜ = z


def is_indic(s):
    return any(TAMIL_RANGE[0] <= ord(c) <= TAMIL_RANGE[1] or DEVA_RANGE[0] <= ord(c) <= DEVA_RANGE[1]
               for c in s)


# Every script the API accepts a language for (te kn ml bn gu pa or ur as well as ta hi mr). is_indic() stays
# Tamil + Devanagari because the English-word recovery below only understands those two.
_FOREIGN_RANGES = ((0x0600, 0x06FF), (0x0900, 0x097F), (0x0980, 0x09FF), (0x0A00, 0x0A7F), (0x0A80, 0x0AFF),
                   (0x0B00, 0x0B7F), (0x0B80, 0x0BFF), (0x0C00, 0x0C7F), (0x0C80, 0x0CFF), (0x0D00, 0x0D7F))


def needs_translation(s):
    """True if the text has any non-Latin Indian-language script (Arabic script covers Urdu)."""
    return any(lo <= ord(c) <= hi for c in s or "" for lo, hi in _FOREIGN_RANGES)


def romanize(word):
    """Indic script -> rough Latin. Deliberately phonetic, not a standard transliteration scheme."""
    word = unicodedata.normalize("NFC", word)
    out, i, n = [], 0, len(word)
    while i < n:
        ch = word[i]
        if ch == _AYTHAM and i + 1 < n and word[i + 1] in ("ப", "ஜ"):
            cons, i = ("f" if word[i + 1] == "ப" else "z"), i + 2
        elif ch in _CONS:
            cons, i = _CONS[ch], i + 1
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
            continue
        elif ch in _SIGNS:
            out.append(_SIGNS[ch])
            i += 1
            continue
        elif ch in _VIRAMA or ch in _AFTER or ch == _AYTHAM:
            out.append(_AFTER.get(ch, ""))
            i += 1
            continue
        else:
            out.append(ch)
            i += 1
            continue
        if i < n and word[i] in _VIRAMA:              # consonant with no vowel
            out.append(cons)
            i += 1
        elif i < n and word[i] in _SIGNS:
            out.append(cons + _SIGNS[word[i]])
            i += 1
        else:
            out.append(cons + "a")                    # inherent vowel
    return "".join(out)


# ---------------------------------------------------------------- does this look like a loanword?
_FOREIGN = set("ஜஷஸஹஶ") | {_AYTHAM} | set("क़ख़ग़ज़ड़ढ़फ़")
_TA_FINAL_OK = set("மனணரலளழயங")       # the only consonants a native Tamil word ends in
_TA_STOP = set("கசடதபஜஷஸஹற")           # stops/sibilants
_TA_LIQUID = set("ரலளவய")               # a stop + one of these with no vowel between is a loan cluster
_VIR_TA = "்"


def looks_loanword(word):
    """True when the Indic spelling breaks native phonotactics, i.e. it is almost certainly English."""
    w = unicodedata.normalize("NFC", word)
    if any(c in _FOREIGN for c in w):
        return True
    if w.endswith(_VIR_TA) and len(w) >= 2 and w[-2] not in _TA_FINAL_OK:
        return True                                   # ...ட், ...க், ...ப், ...வ், ...ஸ்
    for i in range(len(w) - 2):                       # ட்ர in கண்ட்ரோல், ப்ர in ப்ராப்ளம், initial ஸ்ட
        if w[i] in _TA_STOP and w[i + 1] == _VIR_TA and w[i + 2] in _TA_LIQUID:
            return True
    if len(w) >= 2 and w[0] in _CONS and w[1] == _VIR_TA:
        return True                                   # Tamil words never start with a cluster
    return False


# ---------------------------------------------------------------- sound skeleton
_EN_FIX = {"cough": "kof", "tough": "tuf", "enough": "enuf", "through": "throo", "though": "tho",
           "weight": "wait", "height": "hait", "eight": "ait", "eighty": "aiti", "eighteen": "aitiin",
           "right": "rait", "night": "nait", "knee": "nee", "know": "no", "hour": "our",
           "honest": "onest", "wrist": "rist", "write": "rait", "syrup": "sirup"}
_DIGRAPHS = [("chh", "S"), ("tch", "S"), ("sch", "SK"), ("ch", "S"), ("sh", "S"), ("th", "T"),
             ("ph", "F"), ("gh", ""), ("ck", "K"), ("zh", "S"), ("ng", "N"), ("ny", "N"),
             ("qu", "KF"), ("wh", "F"), ("kh", "K"), ("bh", "P"), ("dh", "T"), ("jh", "S"),
             ("rh", "R"), ("ce", "S"), ("ci", "S"), ("cy", "S")]
_SINGLE = {"a": "", "e": "", "i": "", "o": "", "u": "", "y": "", "h": "",
           "b": "P", "p": "P", "f": "F", "v": "F", "w": "F",
           "c": "K", "k": "K", "g": "K", "q": "K", "x": "KS",
           "d": "T", "t": "T", "s": "S", "z": "S", "j": "S",
           "l": "L", "r": "R", "m": "M", "n": "N"}


def skeleton(text):
    """Consonant skeleton with the distinctions Tamil script cannot carry collapsed away."""
    s = "".join(_EN_FIX.get(w, w) for w in re.findall(r"[a-z]+", text.lower()))
    out, i = [], 0
    while i < len(s):
        for pat, cls in _DIGRAPHS:
            if s.startswith(pat, i):
                out.append(cls)
                i += len(pat)
                break
        else:
            out.append(_SINGLE.get(s[i], ""))
            i += 1
    return re.sub(r"(.)\1+", r"\1", "".join(out))     # 'TT' and 'SS' carry no information here


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------- the lexicon
DRUGS = """Paracetamol Acetaminophen Metformin Amlodipine Atenolol Telmisartan Losartan Enalapril
Amoxicillin Azithromycin Cefixime Ciprofloxacin Doxycycline Metronidazole Pantoprazole Omeprazole
Ranitidine Domperidone Ondansetron Sucralfate Ibuprofen Diclofenac Aspirin Atorvastatin Glimepiride
Gliclazide Insulin Levothyroxine Prednisolone Cetirizine Levocetirizine Montelukast Salbutamol
Budesonide Albendazole Hydrochlorothiazide Clopidogrel Rosuvastatin Nifedipine""".split()
TERMS = """
vitamin calcium iron multivitamin zinc antibiotic antacid painkiller
tablet tablets capsule capsules syrup injection drops ointment inhaler nebulizer sachet powder
milligram milligrams millilitre milliliter gram grams kilogram litre dose doses
pressure sugar level scan ultrasound endoscopy biopsy report reports temperature pulse weight
height oxygen saturation haemoglobin hemoglobin platelet thyroid cholesterol creatinine culture
fever cough cold headache migraine giddiness dizziness weakness tiredness fatigue
burning acidity bloating vomiting nausea constipation diarrhoea diarrhea breathlessness wheezing
swelling itching rash bleeding sweating numbness tingling infection wound injury fracture
sleep appetite allergy allergic dehydration seizure unconscious stools stool motion motions
morning afternoon evening night bedtime daily weekly once twice thrice continues continue
stop start reduce increase control normal abnormal meals rest avoid admit hospital emergency
casualty operation surgery discharge spicy oily salt water walk walking exercise diet smoking
alcohol pregnant pregnancy periods diabetes diabetic hypertension asthma problem please
""".split()
PHRASES = ["blood pressure", "sugar level", "blood sugar", "fasting sugar", "random sugar",
           "blood test", "urine test", "stool test", "body pain", "stomach pain", "chest pain",
           "back pain", "joint pain", "leg pain", "throat pain", "abdominal pain", "lipid profile",
           "burning sensation", "loose motion", "loose motions", "black stools", "blood in stool",
           "breathing problem", "blurred vision", "double vision", "side effect", "side effects",
           "sore throat", "running nose", "runny nose", "chest heaviness", "after food",
           "before food", "empty stomach", "with food", "with water", "follow up", "check up",
           "spicy food", "oily food", "family history", "oxygen saturation", "fasting blood sugar",
           "folic acid", "CT scan", "ECG report", "very dull", "once daily", "twice daily"]

NUMBERS = {
    "one": ["ஒன்", "வன்", "वन"], "two": ["டூ", "டு", "टू"], "three": ["த்ரீ", "திரீ", "थ्री"],
    "four": ["ஃபோர்", "போர்", "फोर"], "five": ["ஃபைவ்", "பைவ்", "फाइव"], "six": ["சிக்ஸ்", "सिक्स"],
    "seven": ["செவன்", "सेवन"], "eight": ["எயிட்", "ஏட்", "एट"], "nine": ["நைன்", "नाइन"],
    "ten": ["டென்", "टेन"], "eleven": ["எலவன்", "இலவன்"], "twelve": ["ட்வெல்வ்", "டுவெல்வ்"],
    "fifteen": ["ஃபிஃப்டீன்", "ஃபிப்டீன்", "பிப்டீன்"], "twenty": ["ட்வென்டி", "டுவென்டி", "ட்வெண்டி"],
    "thirty": ["தேர்ட்டி", "தர்ட்டி", "தர்டி"], "forty": ["ஃபோர்ட்டி", "போர்ட்டி", "ஃபார்ட்டி"],
    "fifty": ["ஃபிப்டி", "ஃபிஃப்டி", "பிஃப்டி", "பிப்டி", "பிப்ட்டி", "ஃபிப்ட்டி"],   # பிப்டி: seen in the T3/T5 benchmark ("six hundred and fifty") "sixty": ["சிக்ஸ்டி", "சிக்ஸ்ட்டி"],
    "seventy": ["செவண்டி", "செவன்டி", "செவென்டி"], "eighty": ["எயிட்டி", "ஏட்டி", "எய்ட்டி"],
    "ninety": ["நைன்டி", "நைண்டி", "நைனிட்டி"],
    "hundred": ["ஹண்ட்ரட்", "ஹண்ட்ரெட்", "ஹன்ட்ரெட்", "हंड्रेड"],
    "thousand": ["தவுசண்ட்", "தௌசண்ட்"], "and": ["அண்ட்", "एंड"], "by": ["பை", "बाय"],
    "point": ["பாயிண்ட்", "பாயின்ட்", "पॉइंट"],
}
ACRONYMS = {
    "BP": ["பிபி", "பி பி", "டிபி", "டி பி", "பீபீ", "बीपी", "बी पी"],
    "ECG": ["இசிஜி", "இ சி ஜி", "ஈசீஜீ", "ஈ சீ ஜீ", "ईसीजी"],
    "EEG": ["இஇஜி", "ஈஈஜீ"], "CT": ["சிடி", "சி டி"], "MRI": ["எம்ஆர்ஐ", "எம் ஆர் ஐ"],
    "X-ray": ["எக்ஸ்ரே", "எக்ஸ் ரே", "எக்ஸ்-ரே", "एक्सरे"],
    "HbA1c": ["எச்பிஏ1சி", "எச் பி ஏ ஒன் சி"], "CBC": ["சிபிசி", "சி பி சி"],
    "ORS": ["ஓஆர்எஸ்", "ஓ ஆர் எஸ்"], "USG": ["யுஎஸ்ஜி", "யு எஸ் ஜி"], "IV": ["ஐவி", "ஐ வி"],
    # ...கிராம் has no cluster and ends in ம், so it looks native to the gate above: pin it.
    "mg": ["எம்ஜி", "எம் ஜி", "மிகி", "மில்லிகிராம்", "மில்லிகிராம்ஸ்", "மில்லி கிராம்", "மிலிகிராம்"],
    "ml": ["எம்எல்", "எம் எல்", "மிலி", "மில்லிலிட்டர்", "மில்லி லிட்டர்"],
    "kg": ["கேஜி", "கே ஜி", "किलो", "கிலோ", "கிலோகிராம்"], "cm": ["சிஎம்", "சி எம்"],
}
# Spellings whose Tamil shape looks native (so the gate above rejects them) or whose skeleton is too
# short to match safely. These are the words that actually matter in a consultation, so they are
# listed explicitly rather than guessed.
ALIASES = {
    "fever": ["ஃபீவர்", "ஃபிவர்", "பீவர்", "ஃபீவர"],
    "sugar": ["சுகர்", "ஷுகர்", "சுகர"],
    "body pain": ["பாடி பெயின்", "பாடிபெயின்", "பாடி பேன்"],
    "pain": ["பெயின்", "பேன்"], "body": ["பாடி"],
    "heavy": ["ஹெவி", "ஹேவி"], "very": ["வெரி"], "dull": ["டால்"], "very dull": ["வெரி டால்"],
    "temperature": ["டெம்பரேச்சர்", "டெம்பரேச்சர", "டெம்ப்ரேச்சர்", "டெம்பரேட்சர்"],
    "vomiting": ["வாண்டிங்", "வான்டிங்", "வாமிட்டிங்", "வாமிடிங்", "வாமிட்டிங்க்"],
    "if": ["இஃப்", "இப்"], "or": ["ஓர்"], "are": ["ஆர்"], "you": ["யூ"], "taking": ["டேக்கிங்"],
    "any": ["எனி", "ஏனி"], "only": ["ஓன்லி", "ஒன்லி"], "problem": ["ப்ராப்ளம்", "பிராப்ளம்", "ப்ரப்ளம்"],
    "control": ["கண்ட்ரோல்", "கன்ட்ரோல்", "கண்ட்ரோல", "கண்ட்ரோலு"],
    "follow up": ["ஃபாலோ அப்", "ஃபாலோஅப்", "பாலோ அப்", "ஃபாலோ-அப்", "ஃபாலோ உப்"],
    "after food": ["ஆப்டர் ஃபுட்", "ஆப்டர் புட்", "அஃப்டர் ஃபுட்", "ஆஃப்டர் ஃபுட்"],
    "before food": ["பிஃபோர் ஃபுட்", "பிபோர் ஃபுட்", "பீஃபோர் ஃபுட்"],
    "empty stomach": ["எம்ப்டி ஸ்டமக்", "எம்டி ஸ்டமக்", "எம்ப்டி ஸ்டமக்கு"],
    "blood test": ["ப்ளட் டெஸ்ட்", "பிளட் டெஸ்ட்", "பிள டெஸ்ட்", "ப்லட் டெஸ்ட்", "பிளட்டெஸ்ட்"],
    "blood pressure": ["ப்ளட் ப்ரெஷர்", "பிளட் பிரஷர்"],
    "black stools": ["பிளாக் ஸ்டூல்ஸ்", "ப்ளாக் ஸ்டூல்ஸ்"],
    "tablet": ["டேப்லெட்", "டாப்லெட்", "டேப்ளெட்", "டேபிளெட்"],
    "hospital": ["ஹாஸ்பிட்டல்", "ஹாஸ்பிடல்"],
    "dizziness": ["டிசினிஸ்", "டிஸினெஸ்", "டிஸ்ஸினஸ்", "டிஸினிஸ்"],
    "breathing problem": ["பிரீதிங் ப்ராப்ளம்", "பிரீத்திங் ப்ராப்ளம்", "ப்ரீதிங் ப்ராப்ளம்"],
    "salt": ["சால்ட்"], "report": ["ரிப்போர்ட்", "ரெப்போர்ட்"], "weight": ["வெயிட்", "வேயிட்"],
    "fasting sugar": ["ஃபாஸ்டிங் சுகர்", "ஃபாஸ்டிங் ஷுகர்", "பாஸ்டிங் சுகர்"],
    "continue": ["கண்டினியூ", "கன்டினியூ"], "continues": ["கண்டினியூஸ்", "கன்டினியூஸ்"],
    "cough": ["கஃப்", "காஃப்", "கப்"], "cold": ["கோல்ட்"],
    "headache": ["ஹெட் ஏக்", "ஹெடேக்", "ஹெட்ஏக்"],
    "stomach pain": ["ஸ்டமக் பெயின்"], "chest pain": ["செஸ்ட் பெயின்", "செஸ்ட்பெயின்"],
    "chest": ["செஸ்ட்"], "stomach": ["ஸ்டமக்"], "burning": ["பர்னிங்"],
    "morning": ["மார்னிங்"], "night": ["நைட்"], "evening": ["ஈவ்னிங்"],
    "water": ["வாட்டர்"], "walking": ["வாக்கிங்"], "exercise": ["எக்ஸர்சைஸ்"],
    "sleep": ["ஸ்லீப்"], "rest": ["ரெஸ்ட்"], "normal": ["நார்மல்"], "scan": ["ஸ்கேன்"],
    "check up": ["செக் அப்", "செக்அப்"], "side effect": ["சைட் எஃபெக்ட்", "சைட்எஃபெக்ட்"],
    "meals": ["மீல்ஸ்"], "spicy": ["ஸ்பைசி"], "endoscopy": ["என்டோஸ்கோபி", "எண்டோஸ்கோபி"],
    "diabetes": ["டயாபெட்டீஸ்", "டயபீட்டிஸ்", "சுகர் வியாதி"], "dose": ["டோஸ்"],
    "admit": ["அட்மிட்"], "operation": ["ஆபரேஷன்"], "injection": ["இன்ஜெக்ஷன்"],
    "drops": ["ட்ராப்ஸ்"], "antibiotic": ["ஆன்டிபயாடிக்", "ஆண்டிபயாடிக்"],
    "Metformin": ["மெட்ஃபார்மின்", "மெட் ஃபார்மின்", "மெட்பார்மின்"],
    "Amlodipine": ["அம்லோடிபைன்", "ஆம்லோடிபைன்", "அம்லோடிபின்"],
    "Paracetamol": ["பாராசிட்டமால்", "பாராசிடமால்", "பாரசிட்டமால்", "பாராசிட்டமால்"],
    "Pantoprazole": ["பேன்டோப்ராசோல்", "பான்டோப்ரசோல்", "பேண்டோப்ராசோல்"],
    "Azithromycin": ["அசித்ரோமைசின்"], "Amoxicillin": ["அமாக்ஸிசிலின்"],
    "Insulin": ["இன்சுலின்"],
    # position words are clinically important and were missing (left was read as "oily food")
    "left": ["லெஃப்ட்", "லெப்ட்", "லெஃட்"], "right": ["ரைட்", "ரைட்டு"],
    "left side": ["லெஃப்ட் சைட்", "லெப்ட் சைட்", "லெஃப்ட்சைட்"], "right side": ["ரைட் சைட்", "ரைட்சைட்"],
    "side": ["சைட்"], "upper": ["அப்பர்", "அப்பெர்"], "lower": ["லோயர்", "லோவர்"],
    "severe": ["சிவியர்", "செவியர்", "சீவியர்"], "test": ["டெஸ்ட்"], "result": ["ரிசல்ட்"],
    "results": ["ரிசல்ட்ஸ்"], "fasting": ["ஃபாஸ்டிங்", "பாஸ்டிங்"], "half": ["ஹாஃப்", "ஹாப்"],
    "day": ["டே"], "but": ["பட்"], "so": ["ஸோ"],"check": ["செக்"],
}

# Indic words that must never be swapped for an English look-alike, however close the skeleton is.
STOP = set("""
இருக்கு இருக்கா இருக்கிறது இருக்கிறதா இல்ல இல்லை இல்லையா எனக்கு உனக்கு உங்க உங்களுக்கு நான் நீங்க நீ அவர்
என்ன எப்போ இப்போ அப்போ ஆமா ஆமாம் சரி வேண்டாம் வேணும் கூட ஆனா அல்லது ஒரு ஒண்ணு ரெண்டு மூணு நாலு அஞ்சு
வருது வருதா வந்துச்சு வந்துச்சா எடுக்கணும் எடுக்கணுமா எடுக்குது சாப்பிடுங்க சாப்பிடறேன் சாப்பிடுவேன்
பாருங்க பார்க்கலாம் குடுங்க குடுத்த கொடுத்த வாங்க பண்ண பண்றது முடியல தினமும் காலை காலையில ராத்திரி
மாசம் மாசமா வாரம் வாரமா நாள் நாளா நாளைக்கு தடவை நேரம் நேத்து இன்னைக்கு உடனே மெதுவா ரொம்ப லேசா லேசான
தொடர்ந்து குறைங்க குறைக்கணுமா சொல்லுங்க சொல்லுங்கள் வணக்கம் டாக்டர் டாக்டரே ஏதாவது எதுவும் எல்லாம்
வாந்தி வாந்து இருமல் வலி காய்ச்சல் தலைவலி சர்க்கரை ரத்த அழுத்தம் நெஞ்சு வேர்வை குழந்தை பாப்பா
है हैं नहीं मुझे आपको क्या कब अब ठीक हाँ एक दो तीन चार पाँच डॉक्टर खाना सुबह रात
""".split())


def _norm_key(s):
    return re.sub(r"[\s‌‍]+", "", unicodedata.normalize("NFC", s))


class Lexicon:
    """Closed set of English strings this module may produce, indexed for lookup."""

    def __init__(self, glossary_path=None):
        english = list(dict.fromkeys(DRUGS + TERMS + PHRASES + list(NUMBERS) + list(ACRONYMS)
                                     + list(ALIASES)))
        if glossary_path and os.path.exists(glossary_path):
            with open(glossary_path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    english += [a.strip() for a in (row.get("english") or "").split("/") if a.strip()]
        self.alias, self.skel = {}, {}
        for phrase in english:
            sk = skeleton(phrase)
            if len(sk) >= 3:
                self.skel.setdefault(sk, phrase)
        for table in (NUMBERS, ACRONYMS, ALIASES):
            for phrase, forms in table.items():
                for f in forms:
                    self.alias[_norm_key(f)] = phrase
        self.by_len = {}
        for sk, en in self.skel.items():
            self.by_len.setdefault(len(sk), []).append((sk, en))
        self._cache = {}

    def nearest(self, sk):
        """Closest entry within tolerance, or None. A tie between two entries is refused, not guessed."""
        if sk in self._cache:
            return self._cache[sk]
        budget = max(1, len(sk) // 4)
        best, best_d, ties = None, 99, 0
        for L in range(len(sk) - budget, len(sk) + budget + 1):
            for cand, en in self.by_len.get(L, ()):
                if cand[0] != sk[0]:                  # the first sound must survive
                    continue
                d = _lev(sk, cand)
                if d < best_d:
                    best, best_d, ties = en, d, 1
                elif d == best_d and en != best:
                    ties += 1
        out = best if (best_d <= budget and ties == 1) else None
        self._cache[sk] = out
        return out


_LEX = Lexicon()
_P = r"[\s.,?!;:\"'()\[\]{}<>\-–—…।॥*]"
_TOK = re.compile(rf"^({_P}*)(.*?)({_P}*)$", re.DOTALL)
_RANK = {"alias": 3, "exact": 2, "near": 1}


_SUFFIXES = ("ாகவும்", "ாகவே", "ாக", "ான", "ாய்")      # -ஆக "-ly", -ஆன "-ing/-ed": சிவியர் + ஆக = சிவியராக


def _suffix_alias(key, lex):
    """An aliased loanword with a Tamil adverb/adjective ending ("சிவியராக" = severely) is still that word."""
    for suf in _SUFFIXES:
        if key.endswith(suf) and len(key) > len(suf) + 2:
            hit = lex.alias.get(key[:-len(suf)] + "்")
            if hit:
                return hit
    return None


def recover(text, lex=None, max_window=4):
    """Indic-script English -> English.

    Returns (text, replacements, unresolved) where unresolved lists loanword-shaped tokens that no
    lexicon entry explains - usually a sign the ASR mangled an English word beyond repair.
    """
    lex = lex or _LEX
    if not text or not is_indic(text):
        return text, [], []
    toks = text.split()
    out, repl, unresolved, i = [], [], [], 0
    while i < len(toks):
        best = None                                   # (rank, n, english, how)
        for n in range(1, min(max_window, len(toks) - i) + 1):
            win = toks[i:i + n]
            cores = [_TOK.match(t).group(2) for t in win]
            if not all(c and is_indic(c) for c in cores):
                break                                 # a Latin token ends the window
            if any(_norm_key(c) in STOP for c in cores):
                break
            key = "".join(_norm_key(c) for c in cores)
            cand = None
            if key in lex.alias:
                cand = (_RANK["alias"], n, lex.alias[key], "alias")
            elif n == 1 and (sfx := _suffix_alias(key, lex)):
                cand = (_RANK["alias"], n, sfx, "alias")
            else:
                sk = skeleton("".join(romanize(c) for c in cores))
                loan = all(looks_loanword(c) for c in cores)
                # A skeleton match must never invent words: one spoken word may not become a multi-word phrase
                # ("லெஃப்ட்" = "left" collided with "oily food" and put food in the note). Phrases come only from
                # explicit aliases, or from as many spoken words as the phrase has.
                if len(sk) >= 3 and sk in lex.skel and (loan or len(sk) >= 6) and len(lex.skel[sk].split()) <= n:
                    cand = (_RANK["exact"], n, lex.skel[sk], "exact")
                elif loan and len(sk) >= 5 and (near := lex.nearest(sk)) and len(near.split()) <= n:
                    cand = (_RANK["near"], n, near, "near")
            if cand and (best is None or cand[:2] > best[:2]):
                best = cand
        if best:
            _, n, en, how = best
            out.append(_TOK.match(toks[i]).group(1) + en + _TOK.match(toks[i + n - 1]).group(3))
            repl.append({"heard": " ".join(toks[i:i + n]), "english": en, "how": how})
            i += n
        else:
            core = _TOK.match(toks[i]).group(2)
            if core and is_indic(core) and looks_loanword(core) and _norm_key(core) not in STOP:
                unresolved.append(toks[i])
            out.append(toks[i])
            i += 1
    return " ".join(out), repl, unresolved


# ---------------------------------------------------------------- numbers -> digits
_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split())}
# a number word next to one of these is a measurement, so digits are clearer and safer
MEASURES = set("""mg ml kg g gm gms gram grams milligram milligrams millilitre milliliter kilogram
kilograms kilos litre liter by degrees degree percent day days week weeks month months year years
hour hours minute minutes time times tablet tablets capsule capsules drop drops dose doses spoon
spoons teaspoon unit units cm mm""".split())


def _word(x):
    return re.sub(r"[^a-z]", "", x.lower())


def _parse_num(words, i):
    """Spoken number -> (value, index after it, found). `total` holds finished thousands, `cur` the part
    being built, so "one thousand two hundred" is 1200 (it used to become 100200)."""
    total, cur, j, used = 0, 0, i, False
    while j < len(words):
        w = _word(words[j])
        if w in _UNITS:
            cur, used = cur + _UNITS[w], True
        elif w in _TENS:
            cur = cur * 100 + _TENS[w] if 1 <= cur <= 9 else cur + _TENS[w]   # "one twenty" = 120
            used = True
        elif w in ("hundred", "hundreds"):
            cur, used = max(cur, 1) * 100, True
        elif w in ("thousand", "thousands"):
            total, cur, used = total + max(cur, 1) * 1000, 0, True
        elif w == "and" and used and j + 1 < len(words) and (
                _word(words[j + 1]) in _UNITS or _word(words[j + 1]) in _TENS):
            pass
        else:
            break
        j += 1
    return total + cur, j, used


def numerize(text, guard=True):
    """'one hundred and thirty by eighty' -> '130 by 80'.

    With guard=True a single small number word is only converted next to a measurement, so "one of
    them" stays prose while "one week" becomes "1 week".
    """
    if not text:
        return text
    words, out, i = text.split(), [], 0
    while i < len(words):
        val, j, used = _parse_num(words, i)
        if used and j > i:
            nxt = _word(words[j]) if j < len(words) else ""
            if not guard or val >= 10 or j - i >= 2 or nxt in MEASURES:
                out.append(str(val) + re.search(r"[^\w]*$", words[j - 1]).group(0))
                i = j
                continue
        out.append(words[i])
        i += 1
    return " ".join(out)


_UNIT_FIX = [(re.compile(r"\bmilli[ -]?gram(?:s|me|mes)?\b", re.I), "mg"),
             (re.compile(r"\bmilli[ -]?lit(?:re|er)s?\b", re.I), "ml"),
             (re.compile(r"\bkilo[ -]?grams?\b|\bkilos\b", re.I), "kg"),
             (re.compile(r"\bdegree(?:s)? (?:celsius|centigrade)\b", re.I), "degrees C")]


def units(text):
    """'500 milligrams' -> '500 mg', so doses read the same everywhere in the note."""
    for pat, rep in _UNIT_FIX:
        text = pat.sub(rep, text or "")
    return text


_LOADED = {}


def lexicon(glossary_path=None):
    if glossary_path not in _LOADED:
        _LOADED[glossary_path] = Lexicon(glossary_path) if glossary_path else _LEX
    return _LOADED[glossary_path]


def _dangling_numbers(text):
    """Indic tokens that sit right after '<number word> and' - a number whose last part was not recognised.

    "six hundred and பிப்டி mg" would otherwise become "600 and பிப்டி mg": a wrong dose with no warning,
    because a Tamil-spelled number word does not look like a loanword to the gate in `recover`.
    """
    words, out = text.split(), []
    for i in range(1, len(words) - 1):
        if _word(words[i]) == "and" and is_indic(words[i + 1]) and not is_indic(words[i - 1]):
            prev = _word(words[i - 1])
            if prev in _UNITS or prev in _TENS or prev in ("hundred", "thousand"):
                out.append(words[i + 1])
    return out


def normalize(text, glossary_path=None):
    """ASR text -> (text with English and digits restored, replacements, unresolved loanwords)."""
    fixed, repl, unresolved = recover(text, lexicon(glossary_path))
    unresolved = unresolved + [w for w in _dangling_numbers(fixed) if w not in unresolved]
    return units(numerize(fixed)), repl, unresolved


def describe(repl):
    if not repl:
        return ""
    s = "; ".join(f"{r['heard']} -> {r['english']}" + ("?" if r["how"] == "near" else "")
                  for r in repl)
    return s + ("   [? = close match, verify]" if any(r["how"] == "near" for r in repl) else "")
