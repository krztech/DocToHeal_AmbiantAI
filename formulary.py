"""
Formulary guard: FLAGS drug names and doses that do not match the clinic's drug list. It NEVER edits the transcript
(same rule as glossary.py): a fuzzy matcher that silently changes Pantocid to Pantacid is a patient-safety risk.
Entirely local; transcript text is never sent anywhere.

File: clinic_drugs.json (build it with build_formulary.py), keyed by lower-case brand/generic name:
  {"pantocid": {"canonical_name": "Pantocid", "forms": ["Tablet"], "common_strengths": ["20mg", "40mg"]}, ...}

Flags (one dict each, in `kind`):
  near_miss     "heard 'pantacid', nearest formulary name 'Pantocid'"   -> doctor to confirm
  unknown_drug  a word right before a dose ("... xyzol 500 mg") that is not in the formulary
  dose_unusual  a known drug with a dose that is not among its listed strengths
"""
import difflib
import json
import re

WORD = re.compile(r"[A-Za-z][A-Za-z\-]{2,}")
DOSE = re.compile(r"\s*[-:]?\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu)\b", re.I)
FORM_AFTER = re.compile(r"\s+(tablets?|tabs?|capsules?|caps?|syrup|inj|injection|drops|cream|ointment|gel)\b", re.I)
SKIP = {"tablet", "tablets", "capsule", "syrup", "injection", "drops", "cream", "ointment", "dose", "doses", "daily",
        "twice", "once", "thrice", "after", "before", "food", "morning", "night", "days", "day", "weeks", "week",
        "take", "taking", "took", "pain", "fever", "cough", "cold", "sugar", "with", "without", "and", "the",
        "for", "per", "total", "about", "around", "only", "every", "each", "dosage", "medicine", "tablet-"}
_CACHE = {}


def load(path):
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    fm = {}
    for key, v in raw.items():
        if key.startswith("_"):                  # "_comment_" style notes
            continue
        name = (v.get("canonical_name") or key).strip()
        fm[key.strip().lower()] = {"name": name, "forms": v.get("forms", []), "n": int(v.get("n", 1)),
                                   "strengths": {_norm_dose(x) for x in v.get("common_strengths", []) if x}}
    return fm


def cached(path):
    if path not in _CACHE:
        _CACHE[path] = load(path)
    return _CACHE[path]


def _norm_dose(x):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-zµ]+)\s*", str(x).lower())
    return f"{float(m.group(1)):g}{m.group(2)}" if m else str(x).strip().lower().replace(" ", "")


_IDX = {}


def _candidates(fm, w):
    """Names starting with the same letter and within 2 letters of the same length (keeps 100k+ lists fast)."""
    idx = _IDX.get(id(fm))
    if idx is None:
        idx = _IDX[id(fm)] = {}
        for n in fm:
            idx.setdefault((n[0], len(n)), []).append(n)
    return [n for L in range(len(w) - 2, len(w) + 3) for n in idx.get((w[0], L), ())]


def scan(text, fm):
    """-> list of flags for one segment's text. Empty when everything checks out."""
    out, seen = [], set()
    for m in WORD.finditer(text or ""):
        w = m.group(0).lower().strip("-")
        if w in SKIP or w in seen:
            continue
        dose = DOSE.match(text, m.end())
        d = f"{float(dose.group(1)):g}{dose.group(2).lower()}" if dose else None
        if w in fm:
            e = fm[w]
            if d and e["strengths"] and d not in e["strengths"]:
                seen.add(w)
                out.append({"kind": "dose_unusual", "heard": m.group(0), "drug": e["name"], "dose": d,
                            "expected": sorted(e["strengths"])})
            continue
        # Only a word that sits like a drug (dose or "tablet/syrup/..." right after it) is compared: a 100k-name
        # brand list contains look-alikes of ordinary words, and "hospital" must not be flagged as a drug.
        if len(w) >= 6 and (d or FORM_AFTER.match(text, m.end())):
            near = difflib.get_close_matches(w, _candidates(fm, w), n=5, cutoff=0.85)
            if near:
                best = max(near, key=lambda n: fm[n]["n"])        # the commonly stocked name, not an obscure one
                seen.add(w)
                out.append({"kind": "near_miss", "heard": m.group(0), "nearest": fm[best]["name"], "dose": d})
                continue
        if d and len(w) >= 4:
            seen.add(w)
            out.append({"kind": "unknown_drug", "heard": m.group(0), "dose": d})
    return out


def describe(flags):
    parts = []
    for f in flags:
        if f["kind"] == "near_miss":
            parts.append(f"heard '{f['heard']}', nearest formulary name '{f['nearest']}'")
        elif f["kind"] == "dose_unusual":
            parts.append(f"{f['drug']} {f['dose']} is not a listed strength ({', '.join(f['expected'])})")
        else:
            parts.append(f"'{f['heard']} {f['dose']}' is not in the formulary")
    return "; ".join(parts)
