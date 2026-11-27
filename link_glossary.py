"""Link each glossary symptom to the ICMR pages that discuss it (provenance + medication reference for reviewers).
Needs the ICMR index (see README). Usage: python link_glossary.py --index knowledge/index --out glossary/icmr_links.csv"""
import argparse
import csv

from clinical_assist import retrieve
from glossary import load_glossary

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--glossary", default="glossary/tamil_symptoms.csv")
    ap.add_argument("--index", default="knowledge/index")
    ap.add_argument("--out", default="glossary/icmr_links.csv")
    ap.add_argument("--k", type=int, default=3)
    a = ap.parse_args()
    with open(a.out, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["english", "rank", "icmr_file", "page", "score", "snippet", "reviewer_confirms_relevant"])
        for e in load_glossary(a.glossary):
            for rank, h in enumerate(retrieve(f"{e['english']} clinical features management treatment", a.index, a.k), 1):
                w.writerow([e["english"], rank, h["file"], h["page"], f"{h['score']:.2f}",
                            h["text"][:200].replace("\n", " "), ""])
    print("Wrote", a.out, "- give this to your clinical reviewer together with tamil_symptoms.csv")
