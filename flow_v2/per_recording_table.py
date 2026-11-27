"""One row per recording: old flow, new flow, new flow + DeepFilterNet. WER % against the read-aloud script.
Tamil recordings: Tamil-only symmetric (English removed from both sides); English recordings: all words."""
import json
from pathlib import Path
H = Path(__file__).resolve().parent / "output"
new, dn = (json.loads((H / f).read_text(encoding="utf-8")) for f in ("records3_wer.json", "dn_records3_wer.json"))
w = lambda c: 100 * c["e"] / c["n"]
out = []
for view in ("strict", "fold"):
    print(f"\n=== {view} spelling ===")
    print(f"{'recording':9s} {'type':3s} {'script words':>12s} | {'old':>6s} {'new':>6s} {'new+DFN':>8s} | {'DFN effect':>10s} | {'new vs old':>10s}")
    tot = {"old": [0, 0], "new": [0, 0], "dn": [0, 0]}
    for k, r in new.items():
        scope = "tamil-sym" if r["tamil_dominant"] else "all"
        o, n_, d = r[f"old|{scope}|{view}"], r[f"new|{scope}|{view}"], dn[k][f"new|{scope}|{view}"]
        for name, c in (("old", o), ("new", n_), ("dn", d)):
            tot[name][0] += c["e"]; tot[name][1] += c["n"]
        eff = w(d) - w(n_); vs = w(n_) - w(o)
        print(f"{k:9s} {'TA' if r['tamil_dominant'] else 'EN':3s} {o['n']:12d} | {w(o):6.1f} {w(n_):6.1f} {w(d):8.1f} | {eff:+10.1f} | {vs:+10.1f}")
    print(f"{'ALL 9':9s} {'':3s} {tot['old'][1]:12d} | {100*tot['old'][0]/tot['old'][1]:6.1f} {100*tot['new'][0]/tot['new'][1]:6.1f} {100*tot['dn'][0]/tot['dn'][1]:8.1f} |")
    print("(negative = lower WER = better; DFN effect = new+DFN minus new; new vs old = new minus old)")
