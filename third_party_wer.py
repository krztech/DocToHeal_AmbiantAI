"""WER of third-party transcripts (Fireflies, TurboScribe) against the original script, with the same scoring as score_samples.py.
  .venv\Scripts\python.exe scribe\third_party_wer.py
Timestamps and speaker labels are removed before scoring."""
import json, re, sys
from pathlib import Path
sys.argv = [sys.argv[0]]
import score_samples as S
D = S.ROOT / "New_Script_Testing" / "fireflies_upload"
def clean(t):
    t = re.sub(r"^Speaker \d+:\s*\d+:\d+(:\d+)?\s*$", " ", t, flags=re.M)     # Fireflies header lines
    t = re.sub(r"\(\d+:\d+(:\d+)?\)", " ", t)                                 # TurboScribe (0:02)
    return re.sub(r"\s+", " ", t).strip()
out = {}
for n in (25, 26):
    turns, _ = S.reference(n, "nc_mic")
    for name in ("firefiles", "turboscribe"):
        txt = clean((D / f"sample_{n}_nc_mic_{name}_script.txt").read_text(encoding="utf-8"))
        out[f"{name}|{n}"] = S.score_wer(turns, [{"text": txt, "start": 0}])
        out[f"{name}|{n}|words"] = len(txt.split())
(S.ROOT / "New_Script_Testing" / "results" / "third_party_wer.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
ours = json.load(open(S.RESULTS / "scores_nc_mic_ft.json"))
for n in (25, 26):
    for k in ("all|strict", "all|fold"):
        row = {f: ours[f][str(n)]["wer"][k]["wer"] for f in ("old", "old_ft", "new", "new_b120", "new_ft")}
        row |= {nm: out[f"{nm}|{n}"][k]["wer"] for nm in ("firefiles", "turboscribe")}
        print(n, k, row)
    print(n, "CER", {f: ours[f][str(n)]["wer"]["cer"] for f in ("old", "new", "new_ft")}, {nm: out[f"{nm}|{n}"]["cer"] for nm in ("firefiles", "turboscribe")})

