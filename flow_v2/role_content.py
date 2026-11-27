"""Pick the doctor's diarization cluster from the turn text.

Phase 2 measured three ways to decide which cluster is the doctor:
  first speaker (the deployed default)   21.4 % of test time correct
  most speech                            100 %
  character n-gram model on turn text     96.3 % (oracle text), 98.4 % turn accuracy
The doctor rarely speaks first, so "first" is the worst of the three. This module loads the
classifier fitted by `fit_role_model.py` and scores each cluster by the length-weighted mean
probability that its turns are doctor speech. It only needs the Flex text that exists before
the IndicConformer pass, so it can run at the same point as the old rule.
"""
from pathlib import Path

_MODEL = "unset"


def _load():
    global _MODEL
    if _MODEL != "unset":
        return _MODEL
    _MODEL = None
    path = Path(__file__).resolve().parent / "models" / "role_clf.pkl"
    if path.exists():
        try:
            import joblib
            _MODEL = joblib.load(path)
        except Exception:
            _MODEL = None
    return _MODEL


def doctor_cluster(segs, min_chars=8, min_prob=0.5):
    """Speaker id whose turns read most like doctor speech, or None to keep the caller's rule."""
    model = _load()
    if model is None:
        return None
    texts, owners = [], []
    for s in segs:
        t = (s.get("flex_text") or s.get("text") or "").strip()
        if len(t) >= min_chars:
            texts.append(t)
            owners.append(s["spk"])
    if not texts:
        return None
    col = list(model.classes_).index("doctor")
    probs = model.predict_proba(texts)[:, col]
    agg = {}
    for spk, text, p in zip(owners, texts, probs):
        num, den = agg.get(spk, (0.0, 0))
        agg[spk] = (num + float(p) * len(text), den + len(text))
    mean = {spk: num / den for spk, (num, den) in agg.items() if den}
    if not mean:
        return None
    best = max(mean, key=mean.get)
    return best if mean[best] >= min_prob else None
