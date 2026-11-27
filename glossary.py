"""
Tamil symptom glossary: FLAGS possible symptom words for the doctor. It NEVER rewrites the transcript.

Provenance
  - English terms are linked to ICMR Standard Treatment Workflow pages by link_glossary.py (icmr_links.csv).
  - Tamil forms come from glossary/tamil_symptoms.csv. ICMR is English-only, so these forms are DRAFT until a
    Tamil-speaking clinician reviews them and sets status=reviewed.
"""
import csv
import difflib
import re
import unicodedata


def _norm(s):
    return re.sub(r"[\s\u200c\u200d]+", "", unicodedata.normalize("NFC", s))


def load_glossary(path):
    entries = []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            forms = [f.strip() for f in row["tamil_forms"].split("|") if f.strip()]
            entries.append({"id": row["id"], "english": row["english"], "forms": forms,
                            "status": (row.get("status") or "draft").strip()})
    return entries


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _stem(w):
    """Tamil suffixes replace a word-final pulli (e.g. காய்ச்சல் + உம் = காய்ச்சலும்), so match on the stem."""
    return w[:-1] if w.endswith("\u0bcd") and len(w) >= 4 else w


def scan(text, entries):
    """
    Flag glossary symptoms in Tamil text. Never edits the text.
      exact     : the form (or its stem, so suffixes are fine) appears in the text
      near-miss : a multi-word form such as 'தலை வலி' where one word is exact and the other is ONE character off
    Single words get exact matching only: loose matching on short Tamil words gave too many false alarms.
    """
    toks = [_norm(t) for t in text.split()]
    raw = text.split()
    best = {}

    def keep(e, form, span, exact, ratio):
        cur = best.get(e["english"])
        if cur is None or (exact, ratio) > (cur["exact"], cur["ratio"]):
            best[e["english"]] = {"english": e["english"], "form": form, "matched": span, "exact": exact,
                                  "ratio": round(ratio, 2), "reviewed": e["status"] == "reviewed"}

    for e in entries:
        for form in e["forms"]:
            words = [_norm(w) for w in form.split()]
            nw = len(words)
            stem = _stem("".join(words))
            for n in sorted({max(1, nw - 1), nw, nw + 1}):
                for i in range(len(toks) - n + 1):
                    if stem in "".join(toks[i:i + n]):
                        keep(e, form, " ".join(raw[i:i + n]), True, 1.0)
            if nw >= 2:
                for i in range(len(toks) - nw + 1):
                    win = toks[i:i + nw]
                    exact_n, near_n, ok = 0, 0, True
                    for w, t in zip(words, win):
                        if _stem(w) in t:
                            exact_n += 1
                        elif len(w) >= 3 and _lev(w, t[:len(w)]) <= 1:
                            near_n += 1
                        else:
                            ok = False
                            break
                    if ok and exact_n >= 1 and near_n == 1:
                        keep(e, form, " ".join(raw[i:i + nw]), False, 1 - 1 / max(len(w) for w in words))
    return sorted(best.values(), key=lambda t: (not t["exact"], -t["ratio"]))


def describe(terms):
    return "; ".join(
        f"{t['english']} ({'exact' if t['exact'] else 'near-miss, verify'}: '{t['matched']}'"
        + ("" if t["exact"] else f" ~ '{t['form']}' {t['ratio']}")
        + (")" if t["reviewed"] else ") [draft glossary]")
        for t in terms)
