"""
Build formulary/clinic_drugs.json from a medicine list you downloaded (offline step; nothing is sent anywhere).

  python build_formulary.py indian_medicine_data.csv            (CSV, or JSON: a list of records)
  python build_formulary.py medicines.csv --name-col "Medicine Name" --out formulary/clinic_drugs.json

Made for junioralive/Indian-Medicine-Dataset (MIT): columns name, Is_discontinued, type, short_composition1/2.
  Brand   "Augmentin 625 Duo Tablet" -> key "augmentin", strengths from the NUMBER in the name ("625" = 625mg,
          because that is how doctors say it), form "Tablet".
  Generic "Amoxycillin (500mg)"      -> key "amoxycillin", strength 500mg (ingredient strengths from the
          composition columns; per-5ml liquids are skipped).
Discontinued rows and non-allopathic types are skipped. Review the output: this file decides what the guard
calls "known", and a pharmacist should check it. Where you have the clinic's own stock list, prefer that.
"""
import argparse
import csv
import json
import re
from pathlib import Path

NAME_KEYS = ("name", "medicine_name", "Medicine Name", "brand_name", "product_name", "drug_name", "Name")
COMP_KEYS = ("short_composition1", "short_composition2")
FORMS = ("tablet", "capsule", "syrup", "injection", "drops", "cream", "ointment", "gel", "suspension", "lotion",
         "inhaler", "powder", "solution", "spray", "sachet", "infusion", "respules", "kit")
LIQUID = {"syrup", "drops", "suspension", "lotion", "solution", "spray", "cream", "ointment", "gel", "infusion",
          "powder", "sachet", "respules", "kit", "inhaler"}
UNIT = re.compile(r"^(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu)?$", re.I)
ING = re.compile(r"^\s*([A-Za-z][A-Za-z\-]+)[^()]*\((\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|iu)\s*\)\s*$", re.I)


def records(path):
    p = Path(path)
    if p.suffix.lower() == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        return list(raw.values()) if isinstance(raw, dict) else raw
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def entry(out, key, canon):
    return out.setdefault(key, {"canonical_name": canon, "forms": set(), "common_strengths": set(), "n": 0})


def fmt(n, u):
    return f"{float(n):g}{(u or 'mg').lower()}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--name-col")
    ap.add_argument("--out", default="formulary/clinic_drugs.json")
    a = ap.parse_args()
    out, skipped, brands, generics = {}, 0, 0, 0
    for r in records(a.src):
        if str(r.get("Is_discontinued", "")).strip().upper() == "TRUE":
            skipped += 1
            continue
        if str(r.get("type", "allopathy")).strip().lower() not in ("allopathy", ""):
            skipped += 1
            continue
        col = a.name_col or next((k for k in NAME_KEYS if k in r), None)
        name = str(r.get(col) or "").strip() if col else ""
        toks = name.split()
        brand = re.match(r"[A-Za-z][A-Za-z\-]{3,}", name)
        if not brand:
            skipped += 1
            continue
        forms = {f for f in FORMS if re.search(rf"\b{f}s?\b", name.lower())}
        strengths = set()
        for t in toks[1:]:
            m = UNIT.match(t.strip(",()"))
            if m and 0 < float(m.group(1)) <= 5000 and (m.group(2) or not (forms & LIQUID)):
                strengths.add(fmt(m.group(1), m.group(2)))
        solo = ING.match(str(r.get(COMP_KEYS[0]) or "")) if not str(r.get(COMP_KEYS[1]) or "").strip() else None
        if solo:                       # one-ingredient product: its strength is the dose ("Pantocid 40" = pantoprazole 40mg)
            strengths.add(fmt(solo.group(2), solo.group(3)))
        for key in {brand.group(0).lower(), brand.group(0).lower().split("-")[0]}:
            if len(key) >= 4:
                e = entry(out, key, brand.group(0).title() if key == brand.group(0).lower() else key.title())
                e["forms"] |= {f.title() for f in forms}
                e["common_strengths"] |= strengths
                e["n"] += 1
        brands += 1
        for ck in COMP_KEYS:                                     # generic ingredient names and their strengths
            m = ING.match(str(r.get(ck) or ""))
            if m and len(m.group(1)) >= 4:
                entry(out, m.group(1).lower(), m.group(1).title())["common_strengths"].add(fmt(m.group(2), m.group(3)))
                generics += 1
    final = {k: {"canonical_name": v["canonical_name"], "n": v["n"], "forms": sorted(v["forms"]),
                 "common_strengths": sorted(v["common_strengths"], key=lambda s: float(re.match(r"[\d.]+", s).group()))}
             for k, v in sorted(out.items())}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(final, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(final)} drug names written to {a.out} from {brands} brand rows, {generics} ingredient entries; "
          f"{skipped} rows skipped")


if __name__ == "__main__":
    main()
