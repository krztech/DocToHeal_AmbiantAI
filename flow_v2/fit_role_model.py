"""Fit the doctor/patient content classifier used to pick the doctor's cluster.

Phase 2 showed the deployed "first speaker" rule is only 21 % accurate (the doctor rarely
speaks first), while the doctor is the longest talker in 100 % of test consultations and a
character n-gram model on the turn text is 96 % accurate. This script fits that model on the
S1 train split and saves it; `role_content.py` loads it inside the pipeline.

  .venv\\Scripts\\python.exe scribe\\flow_v2\\fit_role_model.py
"""
import io
import json
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "New_Script_Testing" / "ft_manifests_v4"
OUT = Path(__file__).resolve().parent / "models" / "role_clf.pkl"


def rows(split):
    return [json.loads(l) for l in io.open(MAN / f"{split}.jsonl", encoding="utf-8").read().splitlines()
            if l.strip()]


def main():
    train = [r for r in rows("train") if r.get("text", "").strip() and r.get("role") in ("doctor", "patient")]
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=3,
                                  max_features=200_000, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000, C=4.0, n_jobs=-1)),
    ])
    pipe.fit([r["text"] for r in train], [r["role"] for r in train])
    print("fitted on", len(train), "turns; doctor share",
          round(sum(r["role"] == "doctor" for r in train) / len(train), 3))

    for split in ("dev", "test"):
        rs = [r for r in rows(split) if r.get("text", "").strip() and r.get("role") in ("doctor", "patient")]
        pred = pipe.predict([r["text"] for r in rs])
        acc = sum(p == r["role"] for p, r in zip(pred, rs)) / len(rs)
        print(f"{split}: turn accuracy {100 * acc:.1f} % on {len(rs)} turns")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, OUT)
    print("wrote", OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
