"""
Diarization A/B on identical audio: pyannote 3.1 vs NVIDIA Nemotron 3.

One system per process, each writing per-recording reference and hypothesis segments to
New_Script_Testing/diar_ab/<system>.jsonl; `--score` then pools every system file that exists.

  .venv\\Scripts\\python.exe scribe\\flow_v2\\diar_ab.py --system nemotron
  .venv\\Scripts\\python.exe scribe\\flow_v2\\diar_ab.py --system pyannote
  .venv\\Scripts\\python.exe scribe\\flow_v2\\diar_ab.py --system pyannote_deployed
  .venv\\Scripts\\python.exe scribe\\flow_v2\\diar_ab.py --score

Systems
  nemotron           Nemotron 3 through transformers, clean(0.25 s min turn, 0.5 s merge) as shipped.
  pyannote           pyannote/speaker-diarization-3.1, default clustering threshold, same clean().
  pyannote_deployed  the same pipeline with the deployed settings: clustering threshold 0.85,
                     voice-embedding merge at cosine 0.5 (floor 2), same clean().
Default recordings: every consultation of the S1 test split (ft_manifests_v4/test.jsonl) x 4
surroundings.  Ground truth is the exact turn timing in each sample's manifest.json.

Scoring is pyannote.metrics (DER no collar, DER 0.25 s collar, JER, and the DER components),
pooled over recordings, with a 95 % bootstrap interval resampling consultations.
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[0]          # scribe/
PROJ = ROOT.parent
sys.path.insert(0, str(PROJ / "scribe"))
sys.path.insert(0, str(HERE))

OUT = PROJ / "New_Script_Testing" / "diar_ab"
SURROUNDINGS = ("nc_mic", "clean_room", "realistic", "busy")
NEMOTRON = "nvidia/Nemotron-3-Diarization"
PYANNOTE = "pyannote/speaker-diarization-3.1"
MIN_TURN, MERGE_GAP = 0.25, 0.5


# ---------------------------------------------------------------- audio + ground truth
def load16k(path):
    import soundfile as sf
    from scipy.signal import resample_poly
    x, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != 16000:
        g = np.gcd(sr, 16000)
        x = resample_poly(x, 16000 // g, sr // g).astype("float32")
    return x


def recordings(samples, surroundings):
    from make_ft_manifest_v4 import locate
    for n in samples:
        man_path, wavs = locate(n)
        man = json.loads(Path(man_path).read_text(encoding="utf-8"))
        runs = {r["profile"]: r for r in man.get("runs", [])}
        for surr in surroundings:
            if surr not in runs or surr not in wavs:
                continue
            turns = [{"start": float(t["start"]), "end": float(t["end"]), "spk": t["speaker"]}
                     for t in runs[surr]["turns"] if float(t["end"]) > float(t["start"])]
            yield n, surr, wavs[surr], turns


# ---------------------------------------------------------------- systems
def run_nemotron(audio):
    from pipeline.diarize import Diarizer, clean
    global _NEMO
    try:
        d = _NEMO
    except NameError:
        d = _NEMO = Diarizer(NEMOTRON)
    t0 = time.perf_counter()
    segs = clean(d.raw(audio), MIN_TURN, MERGE_GAP)
    return segs, time.perf_counter() - t0


def _merge_same_voice(segs, embeddings, labels, min_sim=0.5, floor=2):
    """pyannote can split one person into two clusters; merge clusters whose embeddings are this close."""
    if embeddings is None or len(labels) < 2:
        return segs
    e = np.asarray(embeddings, dtype=np.float64)
    e = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)
    sim = e @ e.T
    parent = {l: l for l in labels}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    speech = defaultdict(float)
    for s in segs:
        speech[s["spk"]] += s["end"] - s["start"]
    groups = len(labels)
    for v, i, j in sorted(((sim[i, j], i, j) for i in range(len(labels)) for j in range(i + 1, len(labels))),
                          reverse=True):
        if groups <= floor and v < 0.90:
            break
        small = min(speech[labels[i]], speech[labels[j]]) < 8.0
        if v < (min_sim - 0.12 if small else min_sim):
            continue
        a, b = find(labels[i]), find(labels[j])
        if a != b:
            parent[b] = a
            groups -= 1
    return [dict(s, spk=find(s["spk"])) for s in segs]


def _clean(segs):
    out = []
    for s in sorted(segs, key=lambda x: x["start"]):
        prev = next((o for o in reversed(out) if o["spk"] == s["spk"]), None)
        if prev and s["start"] - prev["end"] <= MERGE_GAP:
            prev["end"] = max(prev["end"], s["end"])
        else:
            out.append(dict(s))
    return [s for s in out if s["end"] - s["start"] >= MIN_TURN]


def run_pyannote(audio, deployed=False):
    import torch
    from pyannote.audio import Pipeline
    global _PYA
    try:
        pipe = _PYA
    except NameError:
        import envfile
        envfile.load()
        pipe = _PYA = Pipeline.from_pretrained(PYANNOTE, token=envfile.get("HF_TOKEN", None)).to(torch.device("cuda"))
    if deployed and getattr(pipe, "clustering", None) is not None and hasattr(pipe.clustering, "threshold"):
        pipe.clustering.threshold = 0.85
    t0 = time.perf_counter()
    out = pipe({"waveform": torch.from_numpy(audio)[None], "sample_rate": 16000},
               min_speakers=2, max_speakers=5)
    ann = getattr(out, "speaker_diarization", out)
    segs = [{"start": float(t.start), "end": float(t.end), "spk": str(spk)}
            for t, _, spk in ann.itertracks(yield_label=True)]
    if deployed:
        segs = _merge_same_voice(segs, getattr(out, "speaker_embeddings", None), list(ann.labels()))
    segs = _clean(segs)
    return segs, time.perf_counter() - t0


# ---------------------------------------------------------------- scoring
def _annotation(segs):
    from pyannote.core import Annotation, Segment
    ann = Annotation()
    for s in segs:
        if s["end"] > s["start"]:
            ann[Segment(float(s["start"]), float(s["end"]))] = str(s["spk"])
    return ann


def _purity(ref, hyp):
    """Share of hypothesised speech whose majority reference speaker is the cluster's own majority."""
    from pyannote.core import Segment
    per = defaultdict(lambda: defaultdict(float))
    for seg, _, spk in hyp.itertracks(yield_label=True):
        for rseg, _, rspk in ref.itertracks(yield_label=True):
            inter = seg & rseg
            if inter and inter.duration > 0:
                per[spk][rspk] += inter.duration
    total = sum(sum(v.values()) for v in per.values())
    pure = sum(max(v.values()) for v in per.values() if v)
    return 100.0 * pure / total if total else None


def score_file(ref_segs, hyp_segs, with_purity=True):
    from pyannote.metrics.diarization import DiarizationErrorRate, JaccardErrorRate
    ref, hyp = _annotation(ref_segs), _annotation(hyp_segs)
    out = {}
    for name, collar in (("der", 0.0), ("der_collar", 0.25)):
        m = DiarizationErrorRate(collar=collar, skip_overlap=False)
        r = m(ref, hyp, detailed=True)
        comp = r.get("components", r)
        out[name] = 100.0 * r["diarization error rate"]
        if name == "der":
            total = comp.get("total", 0.0) or 0.0
            confusion = comp.get("confusion", comp.get("speaker error", 0.0))
            out["missed"] = 100.0 * comp.get("missed detection", 0.0) / total if total else None
            out["false_alarm"] = 100.0 * comp.get("false alarm", 0.0) / total if total else None
            out["confusion"] = 100.0 * confusion / total if total else None
            out["sec"] = {"missed": comp.get("missed detection", 0.0), "false_alarm": comp.get("false alarm", 0.0),
                          "confusion": confusion, "total": total}
    out["jer"] = 100.0 * JaccardErrorRate(collar=0.0, skip_overlap=False)(ref, hyp)
    out["true_speakers"] = len(ref.labels())
    out["found_speakers"] = len(hyp.labels())
    out["count_exact"] = int(out["true_speakers"] == out["found_speakers"])
    out["purity"] = _purity(ref, hyp) if with_purity else None
    out["ref_speech_s"] = round(sum(s["end"] - s["start"] for s in ref_segs), 2)
    return out


def _pooled(rows):
    """Pool recordings by shifting each onto its own timeline AND giving its speakers their own
    label namespace.  Without the namespace the same hypothesis label (`0`) in two recordings would
    be forced to one speaker, inflating confusion; per-recording labels make pooling exact."""
    ref, hyp = [], []
    offset = 0.0
    for i, r in enumerate(rows):
        for s in r["ref"]:
            ref.append({"start": s["start"] + offset, "end": s["end"] + offset, "spk": f"r{i}:{s['spk']}"})
        for s in r["hyp"]:
            hyp.append({"start": s["start"] + offset, "end": s["end"] + offset, "spk": f"r{i}:{s['spk']}"})
        offset += max([s["end"] for s in r["ref"]] + [s["end"] for s in r["hyp"]] + [0]) + 10.0
    return score_file(ref, hyp, with_purity=False)


def _boot_der(rows, per_file, n=1000, seed=0):
    """DER is (missed + false alarm + confusion) / total reference speech, so with per-recording
    label namespaces it is exactly additive and can be bootstrapped from component seconds."""
    by_sample = defaultdict(list)
    for r, f in zip(rows, per_file):
        by_sample[r["sample"]].append(f["sec"])
    keys = sorted(by_sample)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.choice(keys, size=len(keys), replace=True)
        secs = [s for k in pick for s in by_sample[k]]
        err = sum(s["missed"] + s["false_alarm"] + s["confusion"] for s in secs)
        tot = sum(s["total"] for s in secs)
        vals.append(100.0 * err / tot if tot else 0.0)
    return [round(float(np.percentile(vals, 2.5)), 1), round(float(np.percentile(vals, 97.5)), 1)]


def _boot_mean(by_sample_vals, n=1000, seed=0):
    """Percentile interval for the mean per-recording value (used for JER, which is not additive)."""
    keys = sorted(by_sample_vals)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.choice(keys, size=len(keys), replace=True)
        flat = [x for k in pick for x in by_sample_vals[k]]
        vals.append(float(np.mean(flat)) if flat else 0.0)
    return [round(float(np.percentile(vals, 2.5)), 1), round(float(np.percentile(vals, 97.5)), 1)]


def score_all():
    files = sorted(OUT.glob("*.jsonl"))
    if not files:
        raise SystemExit(f"no system files in {OUT}")
    systems = {}
    for p in files:
        systems[p.stem] = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    lines = ["# Diarization A/B: pyannote 3.1 vs NVIDIA Nemotron 3", "",
             "Identical audio, identical ground truth (exact manifest turn times), identical minimum turn "
             f"({MIN_TURN}s) and same-speaker merge gap ({MERGE_GAP}s). DER/JER in %, lower is better; "
             "pooled over recordings, 95% interval from 1000 bootstrap resamples of consultations.", ""]

    summary = {}
    for name, rows in systems.items():
        per_file = [score_file(r["ref"], r["hyp"]) for r in rows]
        pooled = _pooled(rows)
        der_ci = _boot_der(rows, per_file)
        jer_by_sample = defaultdict(list)
        for r, f in zip(rows, per_file):
            jer_by_sample[r["sample"]].append(f["jer"])
        jer_ci = _boot_mean(jer_by_sample)
        per_surr = {}
        for surr in SURROUNDINGS:
            sub = [r for r in rows if r["surrounding"] == surr]
            if sub:
                per_surr[surr] = _pooled(sub)
        secs = [r["seconds"] for r in rows]
        audio_s = sum(r["audio_s"] for r in rows)
        summary[name] = {
            "recordings": len(rows),
            "pooled": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in pooled.items()
                       if k != "sec"},
            "ci95": {"der": der_ci, "jer": jer_ci},
            "by_surrounding": {k: {kk: (round(vv, 2) if isinstance(vv, float) else vv)
                                   for kk, vv in v.items() if kk != "sec"} for k, v in per_surr.items()},
            "mean_purity": round(float(np.mean([f["purity"] for f in per_file if f["purity"] is not None])), 1),
            "count_exact_pct": round(100.0 * float(np.mean([f["count_exact"] for f in per_file])), 1),
            "mean_found_speakers": round(float(np.mean([f["found_speakers"] for f in per_file])), 2),
            "mean_true_speakers": round(float(np.mean([f["true_speakers"] for f in per_file])), 2),
            "mean_seconds": round(float(np.mean(secs)), 2),
            "rtf": round(sum(secs) / audio_s, 4),
            "peak_vram_gb": max(r.get("peak_vram_gb", 0) for r in rows),
            "load_s": rows[0].get("load_s"),
        }

    lines += ["## Pooled over all recordings", "",
              "| system | DER no collar | 95% CI | DER 0.25 s | JER | 95% CI | missed | false alarm | confusion | purity | speakers exact | mean s | RTF |",
              "|---|---:|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, s in summary.items():
        p = s["pooled"]
        lines.append(f"| {name} | {p['der']:.1f} | {s['ci95']['der'][0]}-{s['ci95']['der'][1]} | "
                     f"{p['der_collar']:.1f} | {p['jer']:.1f} | {s['ci95']['jer'][0]}-{s['ci95']['jer'][1]} | "
                     f"{p['missed']:.1f} | {p['false_alarm']:.1f} | {p['confusion']:.1f} | "
                     f"{s['mean_purity']:.1f} | {s['count_exact_pct']:.0f}% | {s['mean_seconds']} | {s['rtf']} |")

    lines += ["", "## DER no collar by surrounding", "",
              "| system | " + " | ".join(SURROUNDINGS) + " |", "|---|" + "---:|" * len(SURROUNDINGS)]
    for name, s in summary.items():
        vals = [f"{s['by_surrounding'].get(k, {}).get('der', float('nan')):.1f}" for k in SURROUNDINGS]
        lines.append(f"| {name} | " + " | ".join(vals) + " |")

    lines += ["", "## JER by surrounding", "",
              "| system | " + " | ".join(SURROUNDINGS) + " |", "|---|" + "---:|" * len(SURROUNDINGS)]
    for name, s in summary.items():
        vals = [f"{s['by_surrounding'].get(k, {}).get('jer', float('nan')):.1f}" for k in SURROUNDINGS]
        lines.append(f"| {name} | " + " | ".join(vals) + " |")

    lines += ["", "## Speakers found vs true (per recording)", ""]
    for name, s in summary.items():
        lines.append(f"- **{name}**: {s['mean_found_speakers']} found where {s['mean_true_speakers']} true; "
                     f"exact count on {s['count_exact_pct']:.0f}% of {s['recordings']} recordings; "
                     f"mean {s['mean_seconds']} s per recording (RTF {s['rtf']}), peak VRAM {s['peak_vram_gb']} GB.")

    (OUT / "DIAR_AB.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "diar_ab.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["nemotron", "pyannote", "pyannote_deployed"])
    ap.add_argument("--score", action="store_true")
    ap.add_argument("--samples", type=int, nargs="*")
    ap.add_argument("--surroundings", nargs="+", default=list(SURROUNDINGS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--outdir", default=str(OUT), help="where <system>.jsonl is written")
    a = ap.parse_args()
    out_dir = Path(a.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.score:
        score_all()
        return
    if not a.system:
        raise SystemExit("pick --system or --score")

    samples = a.samples or sorted({json.loads(l)["sample"] for l in
                                   (PROJ / "New_Script_Testing" / "ft_manifests_v4" / "test.jsonl")
                                   .read_text(encoding="utf-8").splitlines() if l.strip()})
    recs = list(recordings(samples, a.surroundings))
    if a.limit:
        recs = recs[:a.limit]

    import torch
    rows, t_start = [], time.perf_counter()
    for i, (n, surr, wav, gt) in enumerate(recs, 1):
        audio = load16k(wav)
        torch.cuda.reset_peak_memory_stats()
        if a.system == "nemotron":
            segs, secs = run_nemotron(audio)
        else:
            segs, secs = run_pyannote(audio, deployed=a.system == "pyannote_deployed")
        rows.append({
            "sample": n, "surrounding": surr, "system": a.system,
            "audio_s": round(len(audio) / 16000, 2), "seconds": round(secs, 3),
            "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
            "ref": gt, "hyp": [{"start": round(float(s["start"]), 3), "end": round(float(s["end"]), 3),
                                "spk": str(s["spk"])} for s in segs],
        })
        print(f"{i}/{len(recs)} sample {n} {surr} {secs:.1f}s speakers {len({s['spk'] for s in segs})}"
              f"/{len({t['spk'] for t in gt})}", flush=True)
    (out_dir / f"{a.system}.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print(f"{a.system}: {len(rows)} recordings in {time.perf_counter() - t_start:.0f}s -> {out_dir / (a.system + '.jsonl')}")


if __name__ == "__main__":
    main()
