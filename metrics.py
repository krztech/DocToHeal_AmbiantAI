"""
Operational metrics log, kept SEPARATE from the audit log (api_data/audit.jsonl) and from patient data.

  metrics/jobs.jsonl   one line per consultation job: response time, per-stage timings, queue wait, real-time factor,
                       VRAM (torch peak + whole-GPU peak), GPU power and energy, cost (electricity + hardware),
                       concurrency at the time, and quality PROXIES that need no reference text (language confidence,
                       translation retries, ASR errors, flags, warnings, voice-match score ...).
  metrics/http.jsonl   one line per API request: route, status, milliseconds.
  metrics/peaks.json   all-time peaks: concurrent requests, jobs in the system, distinct clients.
  metrics/load_tests.jsonl  written by load_test.py (measured maximum concurrent users).

No transcript, note, name or audio content is ever written here. Accuracy numbers that need the true text (WER, CER,
role accuracy, drug precision/recall) are NOT computed at run time: they come from eval_recordings.py over the
separately stored test recordings (see TEST_RECORDINGS_DIR in API.md).

Cost model (all rates are YOUR numbers, set them in .env; the defaults are placeholders):
  electricity = (GPU energy measured from nvidia-smi + SYSTEM_BASE_WATTS x job seconds) x ELECTRICITY_RATE_PER_KWH
  hardware    = HARDWARE_COST_PER_HOUR x job seconds / 3600   (machine price / expected useful hours)
"""
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import envfile

envfile.load()
_env = envfile.get

METRICS_DIR = Path(_env("METRICS_DIR", "metrics"))
RATE = _env("ELECTRICITY_RATE_PER_KWH", 8.0, float)            # per kWh, in CURRENCY (placeholder: set your tariff)
CURRENCY = _env("COST_CURRENCY", "INR")
BASE_W = _env("SYSTEM_BASE_WATTS", 100.0, float)               # CPU + RAM + fans + PSU losses while a job runs (estimate)
HW_PER_HOUR = _env("HARDWARE_COST_PER_HOUR", 0.0, float)       # machine cost / useful hours; 0 = not counted
SAMPLE_S = _env("GPU_SAMPLE_SECONDS", 1.0, float)

_LOCK = threading.Lock()
METRICS_DIR.mkdir(parents=True, exist_ok=True)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append(name, rec):
    with _LOCK, open(METRICS_DIR / name, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": now(), **rec}, ensure_ascii=False, default=str) + "\n")


# ---------------------------------------------------------------- GPU sampling (nvidia-smi; no extra dependency)
def _smi():
    """-> (mem_used_mb, mem_total_mb, util_pct, power_w) for GPU 0, or None if nvidia-smi is unavailable."""
    try:
        flags = 0x08000000 if sys.platform == "win32" else 0          # no console window flash
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu,power.draw",
                              "--format=csv,noheader,nounits", "-i", "0"], capture_output=True, text=True,
                             timeout=5, creationflags=flags).stdout.strip().splitlines()[0]
        v = [float(x) for x in out.split(",")]
        return v[0], v[1], v[2], v[3]
    except Exception:
        return None


class GpuSampler:
    """Samples the whole GPU while one job runs. Memory is device-wide, so it includes Ollama and other programs;
    `gpu_mem_delta_mb` is the rise above what was in use before the job started."""

    def __init__(self):
        self.samples, self._stop, self._t = [], threading.Event(), None

    def start(self):
        self.base = _smi()
        self.t0 = time.perf_counter()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
        except Exception:
            pass
        if self.base:
            self.samples.append((0.0, *self.base))
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        return self

    def _run(self):
        while not self._stop.wait(SAMPLE_S):
            s = _smi()
            if s:
                self.samples.append((time.perf_counter() - self.t0, *s))

    def stop(self):
        self._stop.set()
        if self._t:
            self._t.join(timeout=3)
        wall = time.perf_counter() - self.t0
        out = {"wall_s": round(wall, 2), "gpu_sampled": bool(self.samples)}
        try:
            import torch
            if torch.cuda.is_available():
                out["torch_peak_allocated_mb"] = round(torch.cuda.max_memory_allocated() / 2**20)
                out["torch_peak_reserved_mb"] = round(torch.cuda.max_memory_reserved() / 2**20)
        except Exception:
            pass
        if self.samples:
            s = self.samples
            t, mem, util, pw = [x[0] for x in s], [x[1] for x in s], [x[3] for x in s], [x[4] for x in s]
            wh = 0.0
            for i in range(1, len(s)):                       # trapezoid: watts x seconds -> watt-hours
                wh += (pw[i] + pw[i - 1]) / 2 * (t[i] - t[i - 1]) / 3600
            if len(s) == 1:
                wh = pw[0] * wall / 3600
            out.update(gpu_mem_total_mb=round(s[0][2]), gpu_mem_before_mb=round(mem[0]), gpu_mem_peak_mb=round(max(mem)),
                       gpu_mem_delta_mb=round(max(mem) - mem[0]), gpu_util_avg_pct=round(statistics.mean(util), 1),
                       gpu_power_avg_w=round(statistics.mean(pw), 1), gpu_power_peak_w=round(max(pw), 1),
                       gpu_energy_wh=round(wh, 3), gpu_samples=len(s))
        return out


def cost(wall_s, gpu_wh):
    """Electricity (GPU measured + system baseline) and hardware share for a job of `wall_s` seconds."""
    sys_wh = BASE_W * wall_s / 3600
    kwh = ((gpu_wh or 0.0) + sys_wh) / 1000
    elec, hw = kwh * RATE, HW_PER_HOUR * wall_s / 3600
    return {"currency": CURRENCY, "energy_kwh": round(kwh, 5), "electricity": round(elec, 4),
            "hardware": round(hw, 4), "total": round(elec + hw, 4),
            "assumptions": {"rate_per_kwh": RATE, "system_base_w": BASE_W, "hardware_per_hour": HW_PER_HOUR}}


# ---------------------------------------------------------------- concurrency
class Concurrency:
    """Counts what is happening at the same time: in-flight HTTP requests, jobs in the system (queued + running),
    and distinct clients with a job in the system. Peaks are persisted to metrics/peaks.json."""

    def __init__(self):
        self.lock = threading.Lock()
        self.requests = 0
        self.jobs = {}                      # job id -> client id
        f = METRICS_DIR / "peaks.json"
        try:
            self.peaks = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            self.peaks = {"requests": 0, "jobs_in_system": 0, "clients": 0, "since": now()}
        self._window = {"requests": 0, "jobs_in_system": 0}

    def _bump(self):
        c = len(set(self.jobs.values()))
        cur = {"requests": self.requests, "jobs_in_system": len(self.jobs), "clients": c}
        changed = False
        for k, v in cur.items():
            if v > self.peaks.get(k, 0):
                self.peaks[k], changed = v, True
        for k in self._window:
            self._window[k] = max(self._window[k], cur[k])
        if changed:
            self.peaks["updated"] = now()
            (METRICS_DIR / "peaks.json").write_text(json.dumps(self.peaks), encoding="utf-8")

    def request_start(self):
        with self.lock:
            self.requests += 1
            self._bump()

    def request_end(self):
        with self.lock:
            self.requests = max(0, self.requests - 1)

    def job_start(self, job_id, client):
        with self.lock:
            self.jobs[job_id] = client or "?"
            self._bump()

    def job_end(self, job_id):
        with self.lock:
            self.jobs.pop(job_id, None)

    def snapshot(self):
        with self.lock:
            return {"requests_now": self.requests, "jobs_in_system_now": len(self.jobs)}

    def window_peak(self, reset=False):
        """Peaks since the last reset (the worker resets at each job start, so it is 'during this job')."""
        with self.lock:
            out = dict(self._window)
            if reset:
                self._window = {"requests": self.requests, "jobs_in_system": len(self.jobs)}
            return out


CONC = Concurrency()


# ---------------------------------------------------------------- per-job record
def quality_proxies(result, voice=None, vad_dropped=0):
    """Signals that need no reference text. Low language confidence, many retries or ASR errors mean 'look closer'."""
    segs = (result or {}).get("segments", [])
    n = len(segs) or 1
    conf = [s["language_confidence"] for s in segs if s.get("language_confidence") is not None]
    words_o = sum(len((s.get("original_text") or "").split()) for s in segs)
    words_e = sum(len((s.get("english_text") or "").split()) for s in segs)
    roles = {}
    for s in segs:
        roles[s.get("role")] = roles.get(s.get("role"), 0) + 1
    q = {"segments": len(segs), "speakers": len({s.get("speaker") for s in segs}), "roles": roles,
         "words_original": words_o, "words_english": words_e,
         "lang_conf_mean": round(statistics.mean(conf), 3) if conf else None,
         "lang_conf_low_share": round(sum(c < 0.9 for c in conf) / len(conf), 3) if conf else None,
         "code_mixed_share": round(sum(bool(s.get("code_mixed")) for s in segs) / n, 3),
         "translation_retry_share": round(sum(bool(s.get("translation_retried")) for s in segs) / n, 3),
         "missing_from_english": sum(len(s.get("missing_from_english") or []) for s in segs),
         "code_mix_unresolved": sum(len(s.get("code_mix_unresolved") or []) for s in segs),
         "asr_errors": sum((s.get("original_text") or "").startswith("[ASR error") for s in segs),
         "empty_segments": sum(not (s.get("original_text") or "").strip() for s in segs),
         "drug_flags": sum(len(s.get("drug_flags") or []) for s in segs),
         "symptom_flags": sum(len(s.get("symptom_flags") or []) for s in segs),
         "interruptions": len((result or {}).get("interruptions") or []),
         "warnings": len((result or {}).get("warnings") or []),
         "note_generated": (result or {}).get("draft_note_status") == "ok",      # not a withheld / not-drafted message
         "note_status": (result or {}).get("draft_note_status"),
         "note_flags": len((result or {}).get("note_flags") or []), "vad_dropped_segments": vad_dropped}
    if voice is not None:
        q["voice_match"] = {"matched": voice.get("speaker") is not None,
                            "best_score": None if voice.get("score") is None else round(voice["score"], 3),
                            "scores": {k: round(v, 3) for k, v in (voice.get("scores") or {}).items()}}
    return q


def record_job(job, gpu, audio_s, queue_wait_s, peak_window, voice=None, vad_dropped=0):
    res = job.get("result") or {}
    wall = gpu.get("wall_s") or 0.0
    rec = {"type": "job", "job": job["id"], "status": job["status"],
           "error": (job.get("error") or "")[:120] if job["status"] == "failed" else None,
           "audio_s": round(audio_s, 2) if audio_s else None, "wall_s": wall,
           "queue_wait_s": round(queue_wait_s, 2) if queue_wait_s is not None else None,
           "response_s": round(wall + (queue_wait_s or 0), 2),
           "rtf": round(wall / audio_s, 3) if audio_s else None,          # < 1.0 = faster than real time
           "stages": res.get("timings"), "gpu": gpu, "cost": cost(wall, gpu.get("gpu_energy_wh")),
           "concurrency": {**peak_window, **CONC.snapshot()},
           "options": {k: job["options"].get(k) for k in ("languages", "engine", "translate", "notes", "assist",
                                                           "post_edit", "speakers")},
           "quality": quality_proxies(res, voice, vad_dropped)}
    if audio_s:
        rec["cost"]["per_audio_minute"] = round(rec["cost"]["total"] / (audio_s / 60), 4)
    append("jobs.jsonl", rec)
    return rec


# ---------------------------------------------------------------- reading it back
def _read(name):
    f = METRICS_DIR / name
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def _pct(v, p):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo), 3)


def _stat(v):
    v = [x for x in v if x is not None]
    return {"n": len(v), "mean": round(statistics.mean(v), 3) if v else None, "p50": _pct(v, 50), "p95": _pct(v, 95),
            "max": round(max(v), 3) if v else None}


def summarize(since=None):
    jobs = [j for j in _read("jobs.jsonl") if j.get("type") == "job" and (not since or j["ts"] >= since)]
    done = [j for j in jobs if j["status"] == "done"]
    http = [h for h in _read("http.jsonl") if not since or h["ts"] >= since]
    g = lambda path, rows=done: [_dig(j, path) for j in rows]
    by_route = {}
    for h in http:
        by_route.setdefault(f"{h['method']} {h['route']}", []).append(h["ms"])
    q = lambda k: [j["quality"].get(k) for j in done]
    loads = _read("load_tests.jsonl")
    return {
        "generated": now(), "jobs": {"total": len(jobs), "done": len(done), "failed": len(jobs) - len(done)},
        "response_time_s": _stat(g("response_s")), "processing_time_s": _stat(g("wall_s")),
        "queue_wait_s": _stat(g("queue_wait_s")), "real_time_factor": _stat(g("rtf")),
        "audio_s": _stat(g("audio_s")),
        "stage_mean_s": {k: round(statistics.mean(v), 2) for k in sorted({k for j in done for k in (j.get("stages") or {})})
                         if (v := [j["stages"][k] for j in done if k in (j.get("stages") or {})])},
        "vram_mb": {"torch_peak_allocated": _stat(g("gpu.torch_peak_allocated_mb")),
                    "gpu_peak_device_wide": _stat(g("gpu.gpu_mem_peak_mb")),
                    "gpu_rise_during_job": _stat(g("gpu.gpu_mem_delta_mb")),
                    "gpu_total": next((j["gpu"].get("gpu_mem_total_mb") for j in done if j["gpu"].get("gpu_mem_total_mb")), None)},
        "gpu_power_w": {"avg": _stat(g("gpu.gpu_power_avg_w")), "peak": _stat(g("gpu.gpu_power_peak_w"))},
        "cost": {"currency": CURRENCY, "per_job": _stat(g("cost.total")), "per_audio_minute": _stat(g("cost.per_audio_minute")),
                 "total": round(sum(x for x in g("cost.total") if x), 4), "energy_kwh_total": round(sum(x for x in g("cost.energy_kwh") if x), 4),
                 "assumptions": {"rate_per_kwh": RATE, "system_base_w": BASE_W, "hardware_per_hour": HW_PER_HOUR}},
        "concurrency": {"all_time_peaks": CONC.peaks, "now": CONC.snapshot(),
                        "measured_max_users": [{k: l.get(k) for k in ("ts", "max_users_within_sla", "sla_s", "levels")} for l in loads[-3:]]},
        "quality_proxies": {"lang_conf_mean": _stat(q("lang_conf_mean")), "translation_retry_share": _stat(q("translation_retry_share")),
                            "asr_errors_per_job": _stat(q("asr_errors")), "code_mix_unresolved_per_job": _stat(q("code_mix_unresolved")),
                            "drug_flags_per_job": _stat(q("drug_flags")), "warnings_per_job": _stat(q("warnings")),
                            "voice_match_rate": _rate([(j["quality"].get("voice_match") or {}).get("matched") for j in done])},
        "http_ms": {k: _stat(v) for k, v in sorted(by_route.items())},
    }


def _rate(v):
    v = [x for x in v if x is not None]
    return {"n": len(v), "matched": round(sum(bool(x) for x in v) / len(v), 3) if v else None}


def _dig(d, path):
    for k in path.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=1, ensure_ascii=False))
