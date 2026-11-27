"""Build the local search index from ICMR Standard Treatment Workflow PDFs.
Usage: python build_index.py --pdfs knowledge/icmr --out knowledge/index"""
import argparse

from clinical_assist import build_index

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdfs", default="knowledge/icmr", help="folder with the downloaded ICMR PDFs")
    ap.add_argument("--out", default="knowledge/index")
    a = ap.parse_args()
    build_index(a.pdfs, a.out)
