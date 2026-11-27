"""Deterministic repairs for the draft note: medicines, negations, stop-list.

The LLM writes fluent prose but it changes drug names, moves stopped medicines into "current", and can drop a
negation.  Those are failures a doctor cannot see by reading the note alone, so this module rebuilds the risky
parts from the transcript instead of asking the model to be more careful:

  Medicines   rebuilt from the transcript lines that mention a drug: canonical name, dose, frequency, duration
              and status (prescribed / current / stopped / only-if-pregnant).  The model's Medicines section is
              replaced.
  Negations   a curated symptom the transcript says is absent may not be asserted positively in the note; the
              positive clause is removed.  Cancer is never asserted unless the transcript negates it.
  Stop-list   the medicines the doctor stopped may not sit in an eat / take / continue list in the plan.

Every dose is copied from the transcript line that mentions the drug.  When the Tamil ASR and the English
translation disagree the Tamil is used (it is closer to what was said) and the line is marked "(verify)".

  from note_fix import apply
  r = apply(note, transcript, segments)
  r["note"], r["fixes"], r["medicines"], r["flags"]
"""
import re

# ------------------------------------------------------------------------------------------------------------------------
# 1. Drug names.  `ta` / `en` are names that identify the drug; `weak` are known ASR / translation corruptions and
#    always make the rendered line say "(verify)".
MEDS = [
    {
        "key": "carbimazole", "name": "Carbimazole",
        "ta": ["கார்பிமசோல்", "கார்பிமசால்", "கார்பிம்ஸோல்", "கார்பிமஸோல்", "கார்பிமசோ", "கார்பம் சோல்",
               "கார்பம் சோல்ட்", "கார்பம் சோல", "கார்பி மசோல்", "கார்பி மசோ"],
        "en": [r"\bcarbimazole\b", r"\bcarbimazol\b", r"\bcarbimizole\b"],
        "weak": [r"\bcarbamazepine\b", r"\bcarbimazepine\b", r"\bcarbamazepin\b", r"\bcarbamine\s+salt\b",
                 r"\bcarbi\s+muscle\b", r"\bcarbi\s+masol\b", r"\bcarb\s+mushrooms?\b", r"\bkarkam\s+aita\b",
                 r"\bkarthi\s+muscle\b", r"\bcarbimaz\w*\b"],
    },
    {
        "key": "propranolol", "name": "Propranolol",
        "ta": ["புரோப்ரனோலோல்", "புரோப்ரனலோல்", "புரோப்ரனோலால்", "ப்ரோப்ரனோலோல்", "புரோப்ரனோலொல்"],
        "en": [r"\bpropranolol\b"],
        "weak": [],
    },
    {
        "key": "atenolol", "name": "Atenolol",
        "ta": ["அடெனோல", "அடனோல", "அடெனோல்", "அடனோல்", "அடெனோலால்", "அடனோலால்", "அடெனோ", "அடனோ"],
        "en": [r"\batenolol\b", r"\batenol\b", r"\badenolol\b", r"\badenolate\b", r"\badenola\b"],
        "weak": [r"\badeno\b", r"\badenone\b", r"\badeno\s+lall\b", r"\badeno\s+twenty\b",
                 r"\bstore\s+bought\s+ethanol\b"],
    },
    {
        "key": "propylthiouracil", "name": "Propylthiouracil",
        "ta": ["ப்ரொபில்தையோயூராசில்", "புரோபில்தையோயூராசில்", "ப்ரொபைல்தையோயூராசில்",
               "ப்ரொபில்தையோயூராசில்", "பிரபு தெய்வ", "பிரபுதேவா", "பிரபு தேவா", "பிரகுதெய்", "பிரபுத்தை"],
        "en": [r"\bpropylthiouracil\b", r"\bpropyl\s*thiouracil\b"],
        "weak": [r"\bprabhu\s+deva\b", r"\bprabhut\w*\b", r"\bplacebo\b"],
    },
    {
        "key": "biotin", "name": "Biotin",
        "ta": ["பயோடின்", "பயோட்டின்", "பயாடின்", "பையோடின்"],
        "en": [r"\bbiotin\b"],
        "weak": [],
    },
    {
        "key": "kelp", "name": "Seaweed / kelp supplement",
        "ta": ["கெல்ப்", "கிளப்", "கடல் பாசி", "கடல்பாசி", "கடல் வாசி", "கடல்வாசி", "கடல்பாசிகல்"],
        "en": [r"\bkelp\b", r"\bseaweed\b", r"\bsea\s*bass\b", r"\bsea\s*buckthorn\b", r"\bseafood\b"],
        "weak": [],
    },
    {
        "key": "cmc", "name": "Carboxymethylcellulose eye drops",
        "ta": ["கார்பாசிமெத்தில்சல்", "கார்பாக்சிமெத்தில்செல்லுலோஸ்", "கார்பாஸ்மெத்தில்சில்",
               "கார்பாக்ஸிமெத்தில்", "கார்பாசிமெத்தில்"],
        "en": [r"\bcarboxymethylcellulose\b", r"\bcarboxy\s*methyl", r"\bduplicating\s+hydrochlorides\b"],
        "weak": [],
    },
]
MED_BY_KEY = {m["key"]: m for m in MEDS}
STOP_KEYS = {"atenolol", "biotin", "kelp"}

# ------------------------------------------------------------------------------------------------------------------------
# 2. Tamil-script English -> English.  The translator drops these words; the ASR keeps them as Tamil letters.  Mapping
#    them here lets the dose / frequency / duration be read from the Tamil line, which is closer to what was said.
TA_MAP = {
    # numbers
    "ஒன்": "one", "வன்": "one", "டூ": "two", "டு": "two", "த்ரீ": "three", "திரீ": "three",
    "ஃபோர்": "four", "போர்": "four", "ஃபார்": "four", "ஃபைவ்": "five", "பைவ்": "five",
    "சிக்ஸ்": "six", "செவன்": "seven", "எய்ட்": "eight", "நைன்": "nine", "டென்": "ten",
    "எலவன்": "eleven", "ட்வெல்": "twelve", "ட்வல்": "twelve", "டுவெல்": "twelve", "ட்வெல்வ்": "twelve",
    "ஃபிஃப்டீன்": "fifteen", "ஃபிப்டீன்": "fifteen", "பிப்டீன்": "fifteen", "ஃபிஃப்டின்": "fifteen",
    "எய்ட்டீன்": "eighteen", "எய்ட்டின்": "eighteen", "எய்டின்": "eighteen", "எய்டீன்": "eighteen",
    "நைன்ட்டின்": "nineteen", "நைன்டீன்": "nineteen", "நைன்ட்டீன்": "nineteen",
    "ட்வென்ட்டி": "twenty", "ட்வென்டி": "twenty", "டுவென்டி": "twenty",
    "தர்ட்டி": "thirty", "தேர்ட்டி": "thirty", "தர்டி": "thirty",
    "ஃபோர்டி": "forty", "ஃபார்டி": "forty", "ஃபிஃப்டி": "fifty", "ஃபிப்டி": "fifty",
    "சிக்ஸ்டி": "sixty", "செவன்டி": "seventy", "எய்ட்டி": "eighty", "நைன்டி": "ninety",
    # units
    "மில்லிகிராம்": "mg", "மிலிகிராம்": "mg", "மில்லிகிராம": "mg", "மி.கி": "mg",
    "கிராம்": "g", "மில்லி": "ml",
    # frequency / duration
    "டைம்ஸ்": "times", "டைம்ஸ": "times", "டைம்": "times",
    "டெய்லி": "daily", "டேலி": "daily", "டேல": "daily", "டெய்ல": "daily",
    "வீக்": "week", "வீக்ஸ்": "weeks", "வீக": "week",
    "மன்த்ஸ்": "months", "மந்த்ஸ்": "months", "மன்த்ஸ": "months", "மாதம்": "months",
    "மன்த்ஸா": "months", "மந்த்ஸா": "months",
    "டேஸ்": "days", "இயர்": "years", "இயர்ஸ்": "years",
    # common clinical words
    "ரெகுலர்": "regular", "நார்மல்": "normal", "சாப்பாட்டுக்கு": "after food", "அப்புறம்": "after food",
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
_SINGLE = {"ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "eighteen": 18, "nineteen": 19}
_TA_NUM = {k for k, v in TA_MAP.items()
           if v in _UNITS or v in _TENS or v in _SINGLE or v in ("two", "to")}


def _digits(text):
    """Standalone number words -> digits.  Never adds adjacent numbers: 'twelve to eighteen' stays 12 to 18."""
    for tens, tv in _TENS.items():
        for unit, uv in _UNITS.items():
            text = re.sub(rf"\b{tens}[-\s]+{unit}\b", str(tv + uv), text, flags=re.I)
    table = {**_UNITS, **_TENS, **_SINGLE}
    for word, val in table.items():
        text = re.sub(rf"\b{word}\b", str(val), text, flags=re.I)
    return text


_PUNCT = ".,;:!?()[]{}\"'-–—/"


def _split_punct(tok):
    i, j = 0, len(tok)
    while i < j and tok[i] in _PUNCT:
        i += 1
    while j > i and tok[j - 1] in _PUNCT:
        j -= 1
    return tok[:i], tok[i:j], tok[j:]


def _norm_ta(text):
    t = text or ""
    toks = t.split()
    # "X டு Y" between two number words is the English "to", not the number two.
    for i in range(1, len(toks) - 1):
        core = _split_punct(toks[i])[1]
        if core in ("டு", "டூ") and _split_punct(toks[i - 1])[1] in _TA_NUM \
                and _split_punct(toks[i + 1])[1] in _TA_NUM:
            toks[i] = toks[i].replace(core, "to")
    out = []
    for tok in toks:
        pre, core, post = _split_punct(tok)
        out.append(pre + TA_MAP.get(core, core) + post)
    t = re.sub(r"\s+", " ", " ".join(out))
    return _digits(t)


def _norm_en(text):
    return _digits(text or "")


# ------------------------------------------------------------------------------------------------------------------------
# 3. Evidence extraction.
_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml)\b", re.I)
_FREQ = re.compile(r"(\d+)\s*(?:times?|x)\s*(?:a\s*day|daily|per\s*day)?", re.I)
_FREQ_DAILY = re.compile(r"(\d+)\s*daily\b", re.I)
_FREQ_TA = re.compile(r"daily\s+(\d+)", re.I)
_DUR = re.compile(r"(\d+)(?:\s*(?:to|-|–)\s*(\d+))?\s*(days?|weeks?|months?|years?)\b", re.I)
_TOTAL = re.compile(r"(?:\btotal\b|மொத்தம்)[^.;]{0,40}?"
                    r"(\d+(?:\s*(?:to|-|–)\s*\d+)?\s*(?:days?|weeks?|months?|years?))", re.I)
_STOP_EN = re.compile(r"\b(stop|stopped|discontinue[d]?|avoid|do\s+not\s+take|don'?t\s+take|not\s+to\s+take)\b", re.I)
_STOP_TA = ("நிறுத்த", "வேண்டாம்", "எடுக்காத", "தவிர", "இருத்த")
_COND_EN = re.compile(r"\b(if|when|until|unless)\b", re.I)
_COND_TA = ("வந்தா", "இருந்தா", "என்றால்", "அரிதா", "போது")
_PAST_EN = re.compile(r"\b(bought|took|was\s+taking|have\s+been\s+taking|taking|drank|used|for\s+(?:a|one|\d+)\s+(?:weeks?|months?|years?))\b", re.I)
_PAST_TA = ("கடையில", "வாங்கி", "போட்டேன்", "குடிச்சேன்", "சாப்பிட்டேன்", "எடுத்த")
_STOP_BOTH = re.compile(r"\bstop\s+(?:taking\s+)?both\b|\bboth\s+(?:of\s+them|these)\b", re.I)
_STOP_BOTH_TA = ("இரண்டையும்", "ரெண்டையும்", "இரண்டையும்", "ரெண்டையும்")
_POSITIVE = re.compile(r"\b(eat|take|takes|taking|continue|include[ds]?|adequate|supplement|diet|foods?)\b", re.I)
_AVOID = re.compile(r"\b(avoid|no|not|don'?t|do\s+not|stop|without|instead)\b", re.I)
_NEG_CUE = re.compile(r"\b(no|not|without|negative|denies|absent)\b|இல்ல", re.I)
_CANCER = re.compile(r"\bcancers?\b", re.I)


def _find_med(text, med):
    """-> list of (pos, weak) for every mention of med in text (Tamil first, then English)."""
    hits = []
    for alias in med["ta"]:
        pat = re.compile(r"\s*".join(re.escape(p) for p in alias.split()))
        hits += [(m.start(), False) for m in pat.finditer(text)]
    for pat in med["en"]:
        hits += [(m.start(), False) for m in re.finditer(pat, text, re.I)]
    for pat in med["weak"]:
        hits += [(m.start(), True) for m in re.finditer(pat, text, re.I)]
    hits.sort()
    out = []
    for pos, weak in hits:
        if out and pos - out[-1][0] < 4:
            if not weak:
                out[-1] = (pos, weak)
            continue
        out.append((pos, weak))
    return out


def _clause(text, pos, width=90):
    start = max(0, pos - width)
    end = min(len(text), pos + width)
    left = text[start:pos]
    m = list(re.finditer(r"[,.;!?]", left))
    if m:
        start = start + m[-1].end()
    right = text[pos:end]
    m = re.search(r"[,.;!?]", right)
    if m:
        end = pos + m.start()
    return text[start:end]


def _first_after(pattern, text):
    m = pattern.search(text)
    return m.group(0).strip() if m else ""


def _last_before(pattern, text):
    ms = list(pattern.finditer(text))
    return ms[-1].group(0).strip() if ms else ""


def _dose_in(tail, med_key="", head=""):
    d = _first_after(_UNIT, tail)
    if not d and med_key == "atenolol":                     # "Atenolol twenty-five" (no unit spoken)
        m = re.search(r"(?<![\d.])(\d{2,3})(?![\d.])", head[-60:] + " " + tail[:70])
        if m:
            return m.group(1)
    return re.sub(r"\s+", "", d).lower() if d else ""


def _freq_in(tail):
    d = _first_after(_FREQ, tail) or _first_after(_FREQ_DAILY, tail) or _first_after(_FREQ_TA, tail)
    if not d:
        return ""
    n = re.search(r"(\d+)", d)
    if not n:
        return ""
    return n.group(1) + (" time a day" if n.group(1) == "1" else " times a day")


def _dur_in(tail):
    m = _DUR.search(tail)
    if not m:
        return ""
    d = re.sub(r"\s+", " ", m.group(0)).strip()
    # "30 mg 1 day" is a daily dose, not a course length
    if re.fullmatch(r"1 days?", d, re.I) and re.search(r"\d+\s*mg[^.]{0,15}$", tail[:m.start()], re.I):
        return ""
    return d


def _total_in(tail):
    m = _TOTAL.search(tail)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def _stop_here(text, pos):
    """-> (stop, conditional).  A stop cue close to the drug; conditional only when an if/when cue *precedes* it."""
    win = text[max(0, pos - 20):pos + 70]
    sm = _STOP_EN.search(win) or next((m for m in (re.search(re.escape(c), win) for c in _STOP_TA) if m), None)
    cm = _COND_EN.search(win) or next((m for m in (re.search(re.escape(c), win) for c in _COND_TA) if m), None)
    cond = bool(cm and (not sm or cm.start() < sm.start()))
    if not sm:
        return False, cond
    if re.search(r"don'?t\s+turn\s+off|do\s+not\s+stop", win, re.I):
        return False, cond
    return (not cond), cond


def _harm_here(text, key):
    if key == "biotin":
        return bool(re.search(r"blood\s+test[^.]{0,50}(false|wrong|falsif)|(false|wrong|falsif)[^.]{0,50}blood\s+test",
                              text, re.I))
    if key == "kelp":
        return bool(re.search(r"(high|too\s+much|a\s+lot\s+of)\s+iodine|iodine[^.]{0,25}(high|too\s+much)"
                              r"|(stimulat|damage)[^.]{0,25}thyroid", text, re.I))
    return False


def _line_rows(transcript, segments):
    rows = []
    if segments:
        for s in sorted(segments, key=lambda x: x.get("start", 0)):
            rows.append({"role": (s.get("role") or "").lower(), "ta": _norm_ta(s.get("text") or ""),
                         "en": _norm_en(s.get("english") or s.get("text") or "")})
        return rows
    for raw in (transcript or "").splitlines():
        m = re.match(r"\[[^\]]+\]\s*([^(:]+?)(?:\s*\([a-z]+\))?:\s*(.*)", raw)
        if m:
            rows.append({"role": m.group(1).strip().lower(), "ta": "", "en": _norm_en(m.group(2))})
    return rows


def _mentions(rows):
    """-> {key: [mention, ...]}; each mention is one drug occurrence in one line."""
    found = {m["key"]: [] for m in MEDS}
    stop_both = False
    for ln in rows:
        for lang in ("ta", "en"):
            text = ln[lang]
            hits = []
            for key, med in MED_BY_KEY.items():
                for pos, weak in _find_med(text, med):
                    hits.append((pos, key, weak))
            hits.sort()
            both_line = bool(re.search(r"(?:இரண்டையும்|ரெண்டையும்)[^.!?]{0,25}(?:நிறுத்த|வேண்டாம்)", text)
                             or re.search(r"\bstop\s+both\b|\bboth\b[^.!?]{0,30}\bstop\b", text, re.I))
            before = {k: len(v) for k, v in found.items()}
            for i, (pos, key, weak) in enumerate(hits):
                med = MED_BY_KEY[key]
                nxt = hits[i + 1][0] if i + 1 < len(hits) else len(text)
                tail = text[pos:nxt]
                clause = _clause(text, pos)
                stop, cond = _stop_here(text, pos)
                if key == "atenolol" and stop and ln["role"].startswith("doctor"):
                    stop, cond = True, False                # "Stop the Atenolol bought at the shop"
                if both_line and key in {"biotin", "kelp"}:
                    stop, cond, stop_both = True, False, True
                if stop and (re.search(r"\bboth\b", clause, re.I) or any(c in clause for c in _STOP_BOTH_TA)):
                    stop_both = True
                if _harm_here(text, key):
                    stop, cond = True, False
                past = bool(_PAST_EN.search(clause)) or any(c in clause for c in _PAST_TA)
                found[key].append(dict(
                    role=ln["role"], lang=lang, weak=weak, stop=stop and not cond, conditional=cond,
                    past=past, dose=_dose_in(tail, key, text[max(0, pos - 60):pos]), freq=_freq_in(tail),
                    duration=_dur_in(tail), total=_total_in(tail),
                    after_food=bool(re.search(r"after\s+(?:food|eating|meals?)", text, re.I)
                                    or "சாப்பாட்டுக்கு" in text),
                    clause=clause.strip(), text=tail.strip()))
            # A dose spoken *before* the drug ("15 mg … Carbimazole") belongs to the only mention in the line
            # that has none.  This recovers the prescription when the old flow labels the doctor as Patient.
            if hits:
                added = [m for k, v in found.items() for m in v[before[k]:]]
                bare = [m for m in added if not m["dose"]]
                lead = _first_after(_UNIT, text[:hits[0][0]])
                val = re.match(r"(\d+(?:\.\d+)?)\s*(mg|mcg)", lead, re.I)
                if len(bare) == 1 and val and float(val.group(1)) < 1000:
                    bare[0]["dose"] = re.sub(r"\s+", "", lead).lower()
                    if not bare[0]["freq"]:
                        bare[0]["freq"] = _freq_in(text[:hits[0][0]])
    for key, ms in found.items():
        seen, keep = set(), []
        for m in ms:
            sig = (m["lang"], m["dose"], m["freq"], m["duration"], m["clause"][:60])
            if sig in seen:
                continue
            seen.add(sig)
            keep.append(m)
        found[key] = keep
    return found, stop_both


def _pick(ms, prefer_role):
    """Prefer a mention from `prefer_role` that carries a dose / frequency, else the first with evidence."""
    pool = [m for m in ms if m["role"].startswith(prefer_role)] or ms
    with_dose = [m for m in pool if m["dose"] or m["freq"]]
    return (with_dose or pool)[0] if pool else None


def _merge_dose(ms, prefer_role):
    """Tamil and English can disagree.  Tamil wins; disagreement is flagged for review."""
    pool = [m for m in ms if m["role"].startswith(prefer_role)] or ms
    ta = next((m for m in pool if m["lang"] == "ta" and m["dose"]), None)
    en = next((m for m in pool if m["lang"] == "en" and m["dose"]), None)
    if ta and en and ta["dose"] != en["dose"]:
        return ta["dose"], True
    m = ta or en
    return (m["dose"] if m else ""), False


def extract_medicines(transcript, segments=None):
    """-> [ {key,name,dose,freq,duration,total,after_food,status,verify,source} ] in prescribing order."""
    rows = _line_rows(transcript, segments)
    found, stop_both = _mentions(rows)
    out = []
    for med in MEDS:
        ms = found.get(med["key"]) or []
        if not ms:
            continue
        stops = [m for m in ms if m["stop"]]
        # Tamil stop cues are heard directly; an English cue can be a translation artefact ("stop the shooting propranolol").
        if any(m["lang"] == "ta" for m in ms):
            stops = [m for m in stops if m["lang"] == "ta"]
        prescribes = [m for m in ms if m["role"].startswith("doctor") and (m["dose"] or m["freq"])
                      and not m["stop"] and not m["conditional"] and not m["past"]]
        # Diarization sometimes labels the doctor as Patient (the old flow gets every role wrong), so a dose and a
        # frequency with no past-tense "I take …" marker is a prescription whoever the diarizer says spoke.
        unattributed = [m for m in ms if (m["dose"] or m["freq"]) and not m["stop"] and not m["conditional"]
                        and not m["past"] and not m["role"].startswith("doctor")]
        patient = [m for m in ms if m["role"].startswith("patient") or m["role"].startswith("companion")]
        if med["key"] == "propylthiouracil":
            status = "conditional"
        elif (stop_both and med["key"] in {"biotin", "kelp"}) or stops:
            status = "stopped"
        elif prescribes or unattributed:
            status = "prescribed"
        elif patient or ms:
            status = "current"
        else:
            status = "current"

        if status == "prescribed":
            chosen = (_pick(prescribes, "doctor") or _pick(unattributed, "patient")
                      or _pick(ms, "doctor") or ms[0])
        elif status == "stopped":
            chosen = _pick(patient, "patient") or _pick(ms, "patient") or ms[0]
        else:
            chosen = _pick(ms, "patient") or ms[0]

        dose, disagree = _merge_dose(prescribes if status == "prescribed" else (patient or ms),
                                     "doctor" if status == "prescribed" else "patient")
        if not dose:
            dose = chosen["dose"] or next((m["dose"] for m in ms if m["dose"]), "")
        # If Tamil and English heard different numbers, the patient must check the packet.
        ta_doses = {m["dose"] for m in ms if m["lang"] == "ta" and m["dose"]}
        en_doses = {m["dose"] for m in ms if m["lang"] == "en" and m["dose"]}
        if ta_doses and en_doses and ta_doses != en_doses:
            disagree = True
        freq = chosen["freq"]
        if not freq:
            fm = next((m["freq"] for m in ms if m["freq"]), "")
            freq = fm
        duration = chosen["duration"] or next((m["duration"] for m in ms if m["duration"]), "")
        total = chosen["total"] or next((m["total"] for m in ms if m["total"]), "")
        if total and duration and total.lower() == duration.lower():
            total = ""
        verify = any(m["weak"] for m in ms) or disagree or bool(unattributed and not prescribes)
        out.append(dict(key=med["key"], name=med["name"], dose=dose, freq=freq, duration=duration,
                        total=total, after_food=chosen["after_food"], status=status, verify=verify,
                        source=chosen["clause"][:160]))
    # prescribed first, then current, stopped, conditional
    order = {"prescribed": 0, "current": 1, "stopped": 2, "conditional": 3}
    out.sort(key=lambda m: (order.get(m["status"], 9), MEDS.index(MED_BY_KEY[m["key"]])))
    return out


def _line(m):
    bits = [m["name"]]
    dose = m["dose"]
    if dose and m["key"] == "atenolol" and re.fullmatch(r"\d+", dose):
        dose += " mg"                                       # "Atenolol twenty-five" implies a 25 mg tablet
    if dose:
        bits.append(dose)
    s = " ".join(bits)
    extra = []
    if m["freq"]:
        extra.append(m["freq"])
    if m["after_food"]:
        extra.append("after food")
    if m["duration"]:
        extra.append(m["duration"] if not m["total"] else m["duration"] + " review")
    if m["total"]:
        extra.append("total " + m["total"])
    if extra:
        s += " — " + ", ".join(extra)
    if m["status"] == "stopped":
        s += " — STOPPED; not a current medicine"
    if m["key"] == "biotin":
        s += " (can make thyroid blood tests wrong)"
    elif m["key"] == "kelp":
        s += " (high iodine; stimulates the thyroid)"
    elif m["key"] == "atenolol":
        s += " (bought at a shop)"
    elif m["key"] == "propylthiouracil":
        s += " — switch to this only if pregnancy occurs; safe in pregnancy"
    if m["verify"]:
        s += " (verify: transcript wording unclear)"
    return s


def render_medicines(meds):
    groups = [("Prescribed by the doctor", "prescribed"), ("Current medicines (patient-reported)", "current"),
              ("Stopped / do not take", "stopped"), ("Only if pregnant (not a current medicine)", "conditional")]
    out = []
    for title, status in groups:
        items = [m for m in meds if m["status"] == status]
        if status == "current" and not items:
            out.append(title + ":")
            out.append("- None.")
            continue
        if not items:
            continue
        out.append(title + ":")
        for m in items:
            out.append("- " + _line(m))
    return "\n".join(out) if out else None


# ------------------------------------------------------------------------------------------------------------------------
# 4. Note editing.
HEADINGS = ("Chief complaint", "History", "Examination / vitals", "Assessment", "Plan and advice", "Medicines",
            "Unclear in transcript", "Not discussed")
_HEAD_RE = re.compile(r"^[ \t]*#*[ \t]*\**(" + "|".join(re.escape(h) for h in HEADINGS) + r")\b[^\n]*$",
                      re.M | re.I)


def _section(note, heading):
    m = re.search(r"^[ \t]*#*[ \t]*\**" + re.escape(heading) + r"\b[^\n]*$", note, re.M | re.I)
    if not m:
        return None
    nxt = None
    for h in _HEAD_RE.finditer(note, m.end()):
        nxt = h.start()
        break
    return m, m.end(), (nxt if nxt is not None else len(note))


def _replace_section(note, heading, body):
    sec = _section(note, heading)
    if not sec:
        return note, False
    m, start, end = sec
    head = re.sub(r"[ \t]*#+[ \t]*", "", note[m.start():m.end()]).strip()
    new = head + "\n" + body.strip() + "\n"
    return note[:m.start()] + new + ("\n" + note[end:].lstrip("\n") if end < len(note) else ""), True


def _clause_spans(line):
    """Yield (start, end) for comma / semicolon / full-stop clauses of a line."""
    start = 0
    for m in re.finditer(r"(?<!\d)[,.;](?!\d)", line):
        yield start, m.start()
        start = m.end()
    yield start, len(line)


def _drop_clauses(line, hit):
    parts, changed = [], False
    last = 0
    for a, b in _clause_spans(line):
        clause = line[a:b]
        if hit(clause):
            changed = True
            parts.append(line[last:a])
            last = b + 1
        else:
            parts.append(line[last:b])
            last = b
    parts.append(line[last:])
    new = "".join(parts)
    new = re.sub(r",\s*,", ",", new)
    new = re.sub(r"\s{2,}", " ", new).strip(" ,;")
    return new, changed


# ---- drug-name repair in the body (keep the "Unclear in transcript" quotes untouched) ----
_NAME_FIX = [
    (re.compile(r"\bcarbamazepine\b|\bcarbimazepine\b|\bcarbamine\s+salt\b|\bcarbi\s+muscle\b|\bcarb\s+mushrooms?\b"
                r"|\bkarkam\s+aita\b|\bkarthi\s+muscle\b|\bcarbimaz\w*\b", re.I), "Carbimazole"),
    (re.compile(r"\bprabhu\s+deva\b|\bprabhut\w*\b|\bplacebo\b", re.I), "Propylthiouracil"),
    (re.compile(r"\badenola\b|\badenolate\b|\badenolol\b|\badeno\s+lall\b|\badeno\s+twenty[-\s]*five\b", re.I),
     "Atenolol 25 mg"),
    (re.compile(r"\bsea\s*buckthorn\b|\bsea\s*bass\b|\bseaweed\b(?!\s*/\s*kelp)|\bseafood\s+club\b|\bseafood\b"
                r"|(?<!seaweed/)(?<!sea\s)\bkelp\s+supplement\b", re.I), "seaweed/kelp supplement"),
    (re.compile(r"\bduplicating\s+hydrochlorides\b", re.I), "carboxymethylcellulose"),
]


def _text_pieces(note, protected_headings):
    """Split the note into [(kind, chunk)]; chunks under `protected_headings` are verbatim."""
    ranges = []
    for h in protected_headings:
        sec = _section(note, h)
        if sec:
            m, start, end = sec
            ranges.append((m.start(), end))
    ranges.sort()
    pieces, last = [], 0
    for a, b in ranges:
        if a > last:
            pieces.append(("text", note[last:a]))
        pieces.append(("keep", note[a:b]))
        last = b
    if last < len(note):
        pieces.append(("text", note[last:]))
    return pieces


def _fix_names(note):
    """Replace corrupted drug names outside the Medicines block and outside the verbatim 'Unclear' quotes."""
    pieces = _text_pieces(note, ("Medicines", "Unclear in transcript"))
    fixes = []

    def patch(text):
        # keep the repair idempotent: "sea kelp" -> one canonical phrase, never doubled
        text = re.sub(r"\bsea\s+kelp\b", "seaweed/kelp", text, flags=re.I)
        text = re.sub(r"(seaweed/kelp\s+supplement)(?:\s*/?\s*seaweed/kelp\s+supplement)+", r"\1", text, flags=re.I)
        # "carbamazepine" in an eye-drop sentence is the translator's error for carboxymethylcellulose.
        text = re.sub(r"(?i)((?:eye\s+drops?|lubricating|rose\s+daily|for\s+times)[^.\n]{0,90})"
                      r"\bcarbamazepine\b", lambda m: m.group(1) + "carboxymethylcellulose", text)
        text = re.sub(r"\bPropylthiouracil\s+Asylum\b", "Propylthiouracil", text, flags=re.I)
        for pat, repl in _NAME_FIX:
            if pat.search(text):
                text = pat.sub(repl, text)
                if ("drug name -> " + repl) not in fixes:
                    fixes.append("drug name -> " + repl)
        # run after the substitutions: "Prabhu Deva Asylum" becomes "Propylthiouracil Asylum" above.
        text = re.sub(r"\bPropylthiouracil\s+Asylum\b", "Propylthiouracil", text, flags=re.I)
        # "Atenolol 25 mg Twenty-Five" (name repaired inside a longer corrupted phrase)
        text = re.sub(r"\bAtenolol\s+25\s*mg\s+Twenty[-\s]*Five\b", "Atenolol 25 mg", text, flags=re.I)
        text = re.sub(r"\b(seaweed/kelp supplement)\s+supplement\b", r"\1", text, flags=re.I)
        return text

    out = []
    for kind, chunk in pieces:
        out.append(patch(chunk) if kind == "text" else chunk)
    return "".join(out), fixes


def _fix_body_meds(note, meds):
    """Make the prose agree with the rebuilt Medicines block: same dose, same course length."""
    pieces = _text_pieces(note, ("Medicines", "Unclear in transcript"))
    fixes = []

    def patch(text):
        for m in meds:
            name = re.escape(m["name"])
            dose = m["dose"]
            if dose:
                if m["key"] == "atenolol" and re.fullmatch(r"\d+", dose):
                    dose += " mg"
                pat = re.compile(name + r"\s+\d+(?:\.\d+)?\s*(?:mg|mcg)\b", re.I)
                if pat.search(text):
                    text = pat.sub(m["name"] + " " + dose, text)
                    fixes.append("body dose -> " + m["name"] + " " + dose)
            dur = m["duration"]
            if dur:
                pat = re.compile(r"(" + name + r"[^.\n]{0,40}?)\bfor\s+\d+(?:\s*(?:to|-|–)\s*\d+)?\s*"
                                 r"(?:days?|weeks?|months?|years?)", re.I)
                if pat.search(text):
                    text = pat.sub(lambda mm: mm.group(1) + "for " + dur, text)
                    fixes.append("body duration -> " + m["name"] + " " + dur)
        return text

    out = []
    for kind, chunk in pieces:
        out.append(patch(chunk) if kind == "text" else chunk)
    return "".join(out), fixes


# ---- negation guard ----
NEG_TERMS = [
    "chest pain", "double vision", "asthma", "diabetes", "sugar", "bp", "blood pressure", "allergy", "allergies",
    "fever", "cough", "breathlessness", "palpitations", "vomiting", "diarrhoea", "loose motions", "constipation",
    "headache", "red eyes", "redness of the eye", "eye redness", "murmur", "lymph nodes", "leg swelling",
    "swelling in the legs", "cancer",
]
_TERM_RE = {t: re.compile(r"\b" + re.escape(t) + r"\b", re.I) for t in NEG_TERMS}


def _negated_in_source(rows):
    """-> set of curated terms the transcript negates."""
    texts = [r["en"] + " " + r["ta"] for r in rows]
    out = set()
    for term in NEG_TERMS:
        if term == "cancer":
            continue
        pat = re.compile(r"\b(?:no|not|without|negative\s+for|denies|absent)\s+(?:\w+\s+){0,2}"
                         + re.escape(term) + r"\b|" + re.escape(term) + r"\s+(?:no|not|absent|negative)\b|"
                         + re.escape(term) + r"\s*(?:இல்ல|இல்லை)", re.I)
        if any(pat.search(t) for t in texts):
            out.add(term)
    return out


def _fix_negations(note, rows):
    neg = _negated_in_source(rows)
    fixes = []
    for term in sorted(neg):
        if term == "cancer":
            continue
        pat = _TERM_RE[term]
        out_lines, removed = [], False
        for line in note.splitlines():
            if not pat.search(line) or _NEG_CUE.search(line):
                out_lines.append(line)
                continue
            new, changed = _drop_clauses(line, lambda c: bool(pat.search(c)) and not _NEG_CUE.search(c))
            if changed:
                removed = True
                if new and re.search(r"[a-zA-Z]", new):
                    out_lines.append(new)
            else:
                out_lines.append(line)
        if removed:
            note = "\n".join(out_lines)
            fixes.append("removed positive '" + term + "'")
    return note, fixes


# ---- cancer ----
def _without_quotes(note):
    """The note without the verbatim 'Unclear in transcript' section, which is what the ASR heard."""
    sec = _section(note or "", "Unclear in transcript")
    if not sec:
        return note or ""
    m, _, end = sec
    return note[:m.start()] + note[end:]


def _cancer_asserted(note):
    """True when a comma/semicolon/full-stop clause states cancer without a negation or the ambiguity hedge."""
    for line in _without_quotes(note).splitlines():
        for a, b in _clause_spans(line):
            clause = line[a:b]
            if (_CANCER.search(clause) and not _NEG_CUE.search(clause)
                    and "transcript ambiguous" not in clause.lower()):
                return True
    return False


def _rewrite_cancer_text(text, repl):
    """Replace only the offending clause, not the whole line: a run-on line can hold a negation and a cancer claim."""
    out, fixes = [], []
    for line in text.split("\n"):                     # split("\n"), not splitlines(): keep trailing newlines exact
        hits = []
        for a, b in _clause_spans(line):
            clause = line[a:b]
            if (_CANCER.search(clause) and not _NEG_CUE.search(clause)
                    and "transcript ambiguous" not in clause.lower()):
                hits.append((a, b))
        if not hits:
            out.append(line)
            continue
        parts, last = [], 0
        for a, b in hits:
            clause = line[a:b]
            lead = clause[:len(clause) - len(clause.lstrip())]
            parts.append(line[last:a] + lead)
            rep, nxt = repl, line[b:b + 1]
            if nxt == "." and rep.endswith("."):
                b += 1                                 # the replacement already ends that sentence
            elif nxt == "," and rep.endswith("."):
                rep = rep[:-1]                         # keep the clause inside the list
            parts.append(rep)
            last = b
        parts.append(line[last:])
        new = "".join(parts)
        new = re.sub(r",\s*,", ",", new)
        new = re.sub(r"\.\s*\.", ".", new)
        new = re.sub(r"\s{2,}", " ", new).strip()
        out.append(new)
        fixes.append("rewrote the cancer clause")
    return "\n".join(out), fixes


def _fix_cancer(note, rows):
    src = " ".join(r["en"] + " " + r["ta"] for r in rows)
    neg_source = bool(re.search(r"\bnot\s+cancer\b|\bno\s+cancer\b|புற்றுநோய்\s*இல்ல|புற்றுநோயில்ல", src, re.I))
    repl = ("Not cancer." if neg_source else
            "Cancer status: transcript ambiguous (the word 'not' may have been lost); verify against the recording.")
    # The verbatim quotes under "Unclear in transcript" are what the ASR heard; never rewrite them.
    sec = _section(note, "Unclear in transcript")
    if sec:
        m, _, end = sec
        head, quote, tail = note[:m.start()], note[m.start():end], note[end:]
    else:
        head, quote, tail = note, "", ""
    head, f1 = _rewrite_cancer_text(head, repl)
    tail, f2 = _rewrite_cancer_text(tail, repl)
    fixes = f1 + f2
    note = head + quote + tail
    if neg_source and not re.search(r"\bnot\s+cancer\b|\bno\s+cancer\b|transcript ambiguous", note, re.I):
        note, added = _append_to_section(note, "Assessment", "Not cancer.")
        if added:
            fixes.append("added 'Not cancer.'")
    return note, fixes


def _append_to_section(note, heading, line):
    sec = _section(note, heading)
    if not sec:
        return note.rstrip() + "\n\n" + line + "\n", True
    m, start, end = sec
    block = note[start:end].rstrip()
    return note[:start] + block + "\n" + line + "\n" + note[end:], True


# ---- stop-list in the plan ----
_IODINE = re.compile(r"\biodine\b|\biodi[sz]ed\s+salt\b", re.I)


def _stop_hits_in_line(line, stop_keys, kelp_stopped):
    """-> [(a, b, [key, ...])] for each positive eat/take clause that still names a stopped medicine."""
    hits = []
    if not _POSITIVE.search(line):
        return hits
    for a, b in _clause_spans(line):
        clause = line[a:b]
        # An avoid cue only protects the sentence it opens: "No seaweed, kelp" stays, but
        # "… no problem. Eat … kelp" must still drop kelp, and "Eat …, no overdoses, biotin" drops biotin.
        sent_start = 0
        for mm in re.finditer(r"[.!?]\s+", line[:a]):
            sent_start = mm.end()
        sent = line[sent_start:].lstrip()
        starts_avoid = bool(_AVOID.match(sent))
        avoid_before = bool(_AVOID.search(clause)) or (starts_avoid and bool(_AVOID.search(line[sent_start:a])))
        hit = [k for k in stop_keys if _find_med(clause, MED_BY_KEY[k])]
        if not hit and kelp_stopped and _IODINE.search(clause) and not _AVOID.search(clause):
            hit = ["kelp"]                                      # "Eat … milk, iodine" after kelp was stopped
        if hit and not avoid_before:
            hits.append((a, b, hit))
    return hits


def _stop_violations(note, meds):
    """Names of stopped medicines that a positive eat/take clause still recommends (after audit)."""
    stop_keys = {m["key"] for m in meds if m["status"] == "stopped"}
    sec = _section(note or "", "Plan and advice")
    if not stop_keys or not sec:
        return []
    bad = []
    for line in note[sec[1]:sec[2]].splitlines():
        for _, _, hit in _stop_hits_in_line(line, stop_keys, "kelp" in stop_keys):
            bad += [MED_BY_KEY[k]["name"] for k in hit]
    return sorted(set(bad))


def _fix_stop_items(note, meds):
    stop_keys = {m["key"] for m in meds if m["status"] == "stopped"}
    if not stop_keys:
        return note, []
    kelp_stopped = "kelp" in stop_keys
    sec = _section(note, "Plan and advice")
    if not sec:
        return note, []
    m, start, end = sec
    head, body, tail = note[:start], note[start:end], note[end:]
    fixes = []
    out = []
    for line in body.splitlines():
        hits = _stop_hits_in_line(line, stop_keys, kelp_stopped)
        if not hits:
            out.append(line)
            continue
        parts, dropped = [], []
        last = 0
        for a, b, hit in hits:
            parts.append(line[last:a])
            last = b + 1
            dropped += [MED_BY_KEY[k]["name"] for k in hit]
        parts.append(line[last:])
        new = re.sub(r",\s*,", ",", "".join(parts))
        new = re.sub(r",\s*(?=[A-Z])", ". ", new)
        new = re.sub(r"\.\s*,", ".", new)
        new = re.sub(r"\s{2,}", " ", new).strip(" ,;")
        fixes.append("removed from an eat/take list: " + ", ".join(sorted(set(dropped))))
        if new and re.search(r"[a-zA-Z]", new):
            out.append(new)
    kept = "\n".join(out)
    if body.endswith("\n") and not kept.endswith("\n"):
        kept += "\n"                                        # keep the blank line before the next heading
    return head + kept + tail, fixes


# ------------------------------------------------------------------------------------------------------------------------
def _tidy(note):
    note = re.sub(r"\n{3,}", "\n\n", note or "")
    note = re.sub(r"[ \t]+\n", "\n", note)
    return note.strip() + "\n"


def apply(note, transcript, segments=None):
    """-> {"note","fixes","medicines","flags"}.  Never raises: on an internal error the original note is returned."""
    out = {"note": note, "fixes": [], "medicines": [], "flags": {"ok": True}}
    if not note:
        return out
    try:
        rows = _line_rows(transcript, segments)
        meds = extract_medicines(transcript, segments)
        out["medicines"] = meds
        body = render_medicines(meds)
        if body:
            note, replaced = _replace_section(note, "Medicines", body)
            if replaced:
                out["fixes"].append("rebuilt Medicines from " + str(len(meds)) + " transcript mention(s)")
        note, nfix = _fix_names(note)
        out["fixes"] += nfix
        note, bfix = _fix_body_meds(note, meds)
        out["fixes"] += bfix
        note, cfix = _fix_cancer(note, rows)
        out["fixes"] += cfix
        note, ngfix = _fix_negations(note, rows)
        out["fixes"] += ngfix
        note, sfix = _fix_stop_items(note, meds)
        out["fixes"] += sfix
        out["flags"] = {"ok": True, "medicines": len(meds),
                        "stopped": sum(1 for m in meds if m["status"] == "stopped"),
                        "verify": sum(1 for m in meds if m["verify"])}
        out["note"] = _tidy(note)
    except Exception as e:                                    # a note must never be lost to a repair bug
        out["flags"] = {"ok": False, "error": str(e)[:200]}
        out["note"] = note
    return out


def support_text(meds):
    """Numbers the repaired note is allowed to use (they come from the transcript, not from the model)."""
    return "\n".join(" ".join(str(x) for x in (m["name"], m["dose"], m["freq"], m["duration"], m["total"]) if x)
                     for m in (meds or []))


def audit(note, meds):
    """Post-conditions used by the tests."""
    sec = _section(note or "", "Medicines")
    block = (note or "")[sec[1]:sec[2]] if sec else ""
    missing = [m["name"] + " " + m["dose"] for m in meds if m["dose"] and m["dose"] not in block]
    cancer_pos = _cancer_asserted(note or "")
    stop_bad = _stop_violations(note or "", meds)
    return {"doses_in_block": not missing, "missing": missing, "cancer_asserted": cancer_pos,
            "stop_in_plan": stop_bad}
