"""
Compare measured results with targets.json, and re-lock the speech targets when a new baseline is measured.

  python flow_v2/check_targets.py check [measured.json]
      measured.json: {"oiwer": 44.3, "cer": 31.1, ...}  (flat metric -> value; extra key "_note" is ignored)
  python flow_v2/check_targets.py relock --baseline-oiwer B [--stage "stage 0"] [--evidence "text"] [--write]
      without --write it only prints the new speech targets; with --write it updates targets.json, bumps the version and logs history

Reading a result: below ship / commit met / plan met / stretch met, and the distance to the commit level.
"""
import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGETS = HERE / "targets.json"


def level(spec, v):
    lower = spec["better"] == "lower"
    hit = lambda t: t is not None and (v <= t if lower else v >= t)
    if hit(spec["stretch"]):
        return "stretch met"
    if hit(spec["plan"]):
        return "plan met"
    if hit(spec["commit"]):
        return "commit met"
    return "BELOW COMMIT" if spec["commit"] is not None else "no target set"


def check(path):
    t = json.loads(TARGETS.read_text(encoding="utf-8"))
    m = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
    print(f"targets version {t['version']}")
    print(f"{'metric':18s} {'part':12s} {'measured':>9s} {'commit':>8s} {'plan':>7s} {'stretch':>8s}  result")
    miss = 0
    for k, s in t["metrics"].items():
        v = m.get(k)
        f = lambda x: "-" if x is None else f"{x:g}"
        if v is None:
            res = "not measured"
        else:
            res = level(s, v)
            if s["commit"] is not None:
                gap = (v - s["commit"]) if s["better"] == "lower" else (s["commit"] - v)
                res += f" (gap to commit {gap:+g})" if gap > 0 else ""
            miss += res.startswith("BELOW")
        print(f"{k:18s} {s['part']:12s} {f(v):>9s} {f(s['commit']):>8s} {f(s['plan']):>7s} {f(s['stretch']):>8s}  {res}")
    print(f"\n{miss} metric(s) below commit")


def relock(b, write, stage, evidence):
    t = json.loads(TARGETS.read_text(encoding="utf-8"))
    commit = max(20, round(0.74 * b))
    plan = max(20, round(0.75 * commit))
    stretch = 20
    new = {"oiwer": (commit, plan, stretch)}
    new["wer"] = tuple(x + 6 for x in new["oiwer"])
    new["cer"] = tuple(math.floor(0.6 * x) for x in new["wer"])
    print(f"baseline OIWER B = {b}")
    for k, (c, p, s) in new.items():
        old = t["metrics"][k]
        print(f"  {k:6s} commit {old['commit']} -> {c}   plan {old['plan']} -> {p}   stretch {old['stretch']} -> {s}")
    if not write:
        print("(dry run; add --write to apply)")
        return
    for k, (c, p, s) in new.items():
        t["metrics"][k].update(commit=c, plan=p, stretch=s)
    n = len(t["history"])
    t["version"] = f"0.{n + 1}"
    t["status"] = f"revised at {stage}; see history"
    t["history"].append({"version": t["version"], "date": str(date.today()), "stage": stage,
                         "change": f"speech targets re-locked from baseline OIWER {b}", "evidence": evidence})
    TARGETS.write_text(json.dumps(t, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"written: targets.json version {t['version']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("measured", nargs="?")
    r = sub.add_parser("relock")
    r.add_argument("--baseline-oiwer", type=float, required=True)
    r.add_argument("--stage", default="stage 0")
    r.add_argument("--evidence", default="")
    r.add_argument("--write", action="store_true")
    a = ap.parse_args()
    check(a.measured) if a.cmd == "check" else relock(a.baseline_oiwer, a.write, a.stage, a.evidence)
