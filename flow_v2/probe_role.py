"""Check the role model on the ASR output of one end-to-end run (flex_text, not reference text)."""
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scribe" / "flow_v2"))

A = ROOT / "New_Script_Testing" / "e2e" / "sample_9_realistic" / "a.json"
MAN = ROOT / "New_Script_Testing" / "ft_manifests_v4" / "test.jsonl"
CLF = ROOT / "scribe" / "flow_v2" / "models" / "role_clf.pkl"

a = json.load(io.open(A, encoding="utf-8"))
segs = a["segments"]
truth = [r for r in (json.loads(l) for l in io.open(MAN, encoding="utf-8")) if r["sample"] == 9
         and r["surrounding"] == "realistic"]

overlap = []
for s in segs:
    best = max(truth, key=lambda r: max(0.0, min(s["end"], r["end"]) - max(s["start"], r["start"])))
    ov = max(0.0, min(s["end"], best["end"]) - max(s["start"], best["start"]))
    overlap.append((s, best["role"] if ov > 0.2 * (s["end"] - s["start"]) else None))

clf = joblib.load(CLF)
probs = clf.predict_proba([s["flex_text"] or "" for s, _ in overlap])[:, list(clf.classes_).index("doctor")]

print("segments", len(segs), "with matching truth", sum(1 for _, r in overlap if r))
labelled = [(s, r, p) for (s, r), p in zip(overlap, probs) if r]
acc = sum((p >= 0.5) == (r == "doctor") for _, r, p in labelled) / max(1, len(labelled))
print(f"turn-level accuracy on ASR text: {100 * acc:.1f} % ({len(labelled)} turns)")

per = defaultdict(lambda: [0.0, 0.0])
for s, _, p in zip(segs, [None] * len(segs), probs):
    per[s["spk"]][0] += p * len(s["flex_text"] or " ")
    per[s["spk"]][1] += len(s["flex_text"] or " ")
scores = {k: v[0] / max(1e-9, v[1]) for k, v in per.items()}
pick = max(scores, key=scores.get)
true_spk = defaultdict(float)
for s, r in overlap:
    if r == "doctor":
        true_spk[s["spk"]] += s["end"] - s["start"]
true_pick = max(true_spk, key=true_spk.get)
print("cluster doctor prob:", {k: round(v, 3) for k, v in scores.items()})
print("picked cluster", pick, "| truth", true_pick, "| correct:", pick == true_pick)
print("doctor speech share:", {k: round(v / sum(true_spk.values()), 2) for k, v in true_spk.items()})
