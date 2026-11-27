"""
Measure how many users the service can take at once, on THIS machine.

  python load_test.py --audio sample.wav --levels 1,2,4,8 [--sla 180] [--url http://127.0.0.1:4011] [--key ...]

For each level N it submits N consultations at the same moment (N doctors pressing "stop recording"), waits for all of
them, and records each one's response time (upload to done). The service runs one job at a time on the GPU, so the
last of N waits for the other N-1: response time grows roughly linearly with N. "Maximum concurrent users" is the
largest N whose slowest response (p95) is still within --sla seconds. Pick the SLA that is acceptable for a doctor
waiting for a note (the default 180 s is an example, not a recommendation).

Uses the audio you give it, so use a representative recording of realistic length, not a 5-second clip. The results are
appended to metrics/load_tests.jsonl and show up in GET /v1/metrics. Uses the real pipeline: it will fill the metrics
log with these test jobs; they are deleted from the server at the end (DELETE /v1/consultations/{id}).
"""
import argparse
import json
import os
import statistics
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

import envfile

envfile.load()


def run_one(base, key, audio, out, i, opts):
    h = {"X-API-Key": key}
    t0 = time.perf_counter()
    try:
        with open(audio, "rb") as fh:
            r = requests.post(f"{base}/v1/consultations", headers=h, timeout=120,
                              files={"audio": (Path(audio).name, fh)},
                              data={"consent": "true", "patient_ref": f"loadtest{i}", **opts})
        if r.status_code != 202:
            out[i] = {"ok": False, "why": f"HTTP {r.status_code}"}
            return
        jid, delay = r.json()["id"], 2.0
        while True:
            j = requests.get(f"{base}/v1/consultations/{jid}", headers=h, timeout=60).json()
            if j["status"] in ("done", "failed"):
                out[i] = {"ok": j["status"] == "done", "s": time.perf_counter() - t0, "id": jid,
                          "why": j.get("error")}
                return
            time.sleep(delay)
            delay = min(delay * 1.3, 10)
    except Exception as e:
        out[i] = {"ok": False, "why": e.__class__.__name__}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--levels", default="1,2,4")
    ap.add_argument("--sla", type=float, default=180.0, help="acceptable response time in seconds (p95)")
    ap.add_argument("--url", default=os.environ.get("SCRIBE_URL", "http://127.0.0.1:4011"))
    ap.add_argument("--key", default=os.environ.get("SCRIBE_API_KEY"))
    ap.add_argument("--languages", default="en,ta")
    ap.add_argument("--no-notes", action="store_true", help="skip the LLM note (measures transcription only)")
    a = ap.parse_args()
    opts = {"languages": a.languages, "notes": "false" if a.no_notes else "true"}
    levels, results, best = [int(x) for x in a.levels.split(",")], [], 0
    for n in levels:
        out, ts = {}, [threading.Thread(target=run_one, args=(a.url, a.key, a.audio, out, i, opts)) for i in range(n)]
        t0 = time.perf_counter()
        [t.start() for t in ts]
        [t.join() for t in ts]
        wall = time.perf_counter() - t0
        ok = [v["s"] for v in out.values() if v["ok"]]
        row = {"users": n, "ok": len(ok), "failed": n - len(ok), "wall_s": round(wall, 1),
               "p50_s": round(statistics.median(ok), 1) if ok else None,
               "p95_s": round(sorted(ok)[min(len(ok) - 1, int(0.95 * len(ok)))], 1) if ok else None,
               "max_s": round(max(ok), 1) if ok else None, "throughput_per_min": round(len(ok) / wall * 60, 2),
               "errors": sorted({v["why"] for v in out.values() if not v["ok"] and v.get("why")})[:3]}
        row["within_sla"] = bool(ok) and row["failed"] == 0 and row["p95_s"] <= a.sla
        results.append(row)
        print(row, flush=True)
        for v in out.values():                                   # clean up the test consultations
            if v.get("id"):
                requests.delete(f"{a.url}/v1/consultations/{v['id']}", headers={"X-API-Key": a.key}, timeout=30)
        if row["within_sla"]:
            best = n
        else:
            break                                                # higher levels will only be slower
    rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "audio": Path(a.audio).name,
           "sla_s": a.sla, "options": opts, "levels": results, "max_users_within_sla": best}
    Path("metrics").mkdir(exist_ok=True)
    with open("metrics/load_tests.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(f"\nMaximum concurrent users within {a.sla:.0f} s (p95): {best}")


if __name__ == "__main__":
    main()
