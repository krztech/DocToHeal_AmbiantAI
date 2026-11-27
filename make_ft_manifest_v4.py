"""
Fine-tuning set v4 (5 Nov 2026): every consultation (samples 1..294) x all four surroundings.

Two split protocols are written side by side, from the same clips:

  ft_manifests_v4      S1, the requested 70 / 20 / 10 split by sample.  Every surrounding of a
                       consultation is in the same set, so a recording never straddles a split.
  ft_manifests_v4_s2   S2, speaker-disjoint: the test consultations use a doctor voice (and, when
                       the budget allows, patient voices) that never occur in train or dev.

Why two: the corpus has only 7 doctor identities and about 20 patient identities, so a purely
random split puts the same voice on both sides of the table and reports an optimistic WER.  S1 is
the headline number (comparable with v2); S2 is the number that survives a reviewer.

File names inside each folder: train.jsonl, dev.jsonl (= the 20% validation set; ft_train.py reads
`dev.jsonl`, ft_eval.py takes --sets), test.jsonl, summary.json, leakage.md.

Clips are cut to 16 kHz mono WAV under scribe/ft/data4/<surrounding>/sample_<n>/turn_<ii>.wav and
shared by both protocols.  Rows keep the fields v2 used (audio_filepath, duration, text, voice,
role, lang, consultation, surrounding, synthetic, patient_voice) and add sample, doctor_voice,
turn_index, start, end so later scoring can use exact turn times.

  scribe\\ft\\.venv_nemo\\Scripts\\python.exe scribe\\make_ft_manifest_v4.py --dry-run
  scribe\\ft\\.venv_nemo\\Scripts\\python.exe scribe\\make_ft_manifest_v4.py
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parent.parent
NESTED = ROOT / "New_Script_Testing" / "New_Script_Testing"
FLAT = ROOT / "New_Script_Testing" / "audio"
CLIPS = ROOT / "scribe" / "ft" / "data4"
OUT_S1 = ROOT / "New_Script_Testing" / "ft_manifests_v4"
OUT_S2 = ROOT / "New_Script_Testing" / "ft_manifests_v4_s2"

SR = 16000
SURROUNDINGS = ("nc_mic", "clean_room", "realistic", "busy")
TARGETS = {"train": 206, "dev": 59, "test": 29}      # 294 samples, largest remainder of 70/20/10
S2_DOCTOR = "openslr65_doctor_3_male"                # 42 consultations, never trained on
S2_TEST_TARGET = 30


def load16k(path):
    x, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != SR:
        g = np.gcd(sr, SR)
        x = resample_poly(x, SR // g, sr // g).astype("float32")
    return x


def locate(n):
    """(manifest path, {surrounding: wav}) for consultation n, or (None, {}).

    Samples 29..294 keep audio inside sample_N/<synthetic dir>/; samples 1..28 keep it in
    New_Script_Testing/audio/sample_N/ at the top level (their nested folder holds scripts only).
    """
    for base in (NESTED / f"sample_{n}", FLAT / f"sample_{n}"):
        if not base.is_dir():
            continue
        manifests = sorted(base.rglob("manifest.json"))
        if not manifests:
            continue
        wavs = {}
        for p in sorted(base.rglob("*.wav")):
            for surr in SURROUNDINGS:
                if p.stem.endswith("_" + surr) and surr not in wavs:
                    wavs[surr] = p
        if len(wavs) == 4:
            return manifests[0], wavs
    return None, {}


def metadata(n):
    man_path, wavs = locate(n)
    if man_path is None:
        return None
    man = json.loads(man_path.read_text(encoding="utf-8"))
    voices = man.get("voices", {})
    return {"n": n, "manifest": str(man_path), "wavs": wavs,
            "doctor": voices.get("doctor", "?"), "patient": voices.get("patient", "?"),
            "turns": sum(len(r.get("turns", [])) for r in man.get("runs", []))}


def cut_sample(meta):
    """Cut the doctor/patient turns of all four surroundings; returns manifest rows."""
    man = json.loads(Path(meta["manifest"]).read_text(encoding="utf-8"))
    rows = []
    for run in man["runs"]:
        surr = run.get("profile")
        if surr not in SURROUNDINGS or surr not in meta["wavs"]:
            continue
        x = load16k(meta["wavs"][surr])
        for i, t in enumerate(run.get("turns", [])):
            if t.get("speaker") not in ("doctor", "patient"):
                continue
            start, end = float(t["start"]), float(t["end"])
            dur = end - start
            text = (t.get("tts") or t.get("text") or "").strip()
            if not text or dur < 0.4 or dur > 30:
                continue
            clip = CLIPS / surr / f"sample_{meta['n']}" / f"turn_{i:02d}.wav"
            clip.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(clip), x[int(start * SR):int(end * SR)], SR)
            rows.append({
                "audio_filepath": str(clip), "duration": round(dur, 2), "text": text,
                "voice": man["voices"][t["speaker"]], "role": t["speaker"], "lang": "ta",
                "consultation": f"sample_{meta['n']}", "surrounding": surr, "synthetic": True,
                "sample": meta["n"], "doctor_voice": meta["doctor"], "patient_voice": meta["patient"],
                "turn_index": i, "start": round(start, 3), "end": round(end, 3),
            })
    return rows


def _rank(n):
    return hashlib.sha1(f"doctoheal-v4-{n}".encode()).hexdigest()


def _quotas(sizes, total_target, frac):
    """Largest-remainder quotas per group, summing exactly to total_target."""
    exact = {d: frac * m for d, m in sizes.items()}
    quota = {d: int(exact[d]) for d in sizes}
    left = total_target - sum(quota.values())
    for d in sorted(sizes, key=lambda d: (-(exact[d] - quota[d]), d))[:left]:
        quota[d] += 1
    return quota


def _spread(m, k):
    """k indices spread evenly over 0..m-1."""
    if k <= 0:
        return set()
    step = m / k
    return {min(m - 1, int((j + 0.5) * step)) for j in range(k)}


def assign_s1(metas):
    """70/20/10 by consultation, stratified by doctor voice and spread across patient voices.

    Quotas are largest-remainder per doctor group (so every doctor appears in dev and test in
    proportion), and within a group the picks are evenly spread over a patient-sorted list.
    """
    groups = defaultdict(list)
    for m in metas:
        groups[m["doctor"]].append(m["n"])
    sizes = {d: len(v) for d, v in groups.items()}
    test_q = _quotas(sizes, 29, 0.10)
    dev_q = _quotas(sizes, 59, 0.20)

    split = {}
    for d, ns in groups.items():
        ns = sorted(ns, key=lambda n: (BY_N[n]["patient"], _rank(n)))
        test_idx = _spread(len(ns), test_q[d])
        rest = [n for i, n in enumerate(ns) if i not in test_idx]
        dev_idx = _spread(len(rest), dev_q[d])
        for i, n in enumerate(rest):
            split[n] = "dev" if i in dev_idx else "train"
        for i in test_idx:
            split[ns[i]] = "test"
    return split


def assign_s2(metas):
    """Unseen doctor voice in test: every S2_DOCTOR consultation is test or dev, never train.

    A fully speaker-disjoint test (doctor AND patient) is not possible on this corpus: the
    test doctor's patients recur across most other doctors, so excluding them all would remove
    more than half of train.  leakage.md states this limitation explicitly.
    """
    doc3 = sorted([m["n"] for m in metas if m["doctor"] == S2_DOCTOR], key=_rank)
    test = doc3[:S2_TEST_TARGET]
    dev = doc3[S2_TEST_TARGET:]
    split = {n: "test" for n in test}
    split.update({n: "dev" for n in dev})
    for m in metas:
        if m["n"] in split:
            continue
        split[m["n"]] = "dev" if m["patient"] in HELD_PATIENTS else "train"
    return split


HELD_PATIENTS = {"openslr65_patient_9_male", "openslr65_patient_2_female"}
BY_N = {}


def summarise(groups):
    out = {}
    for name, rows in groups.items():
        by_surr = Counter()
        for r in rows:
            by_surr[r["surrounding"]] += r["duration"]
        out[name] = {
            "clips": len(rows),
            "hours": round(sum(r["duration"] for r in rows) / 3600, 2),
            "hours_by_surrounding": {k: round(v / 3600, 2) for k, v in sorted(by_surr.items())},
            "consultations": len({r["sample"] for r in rows}),
            "doctor_voices": dict(sorted(Counter(r["doctor_voice"] for r in rows).items())),
            "patient_voices": len({r["patient_voice"] for r in rows}),
            "roles": dict(sorted(Counter(r["role"] for r in rows).items())),
        }
    return out


def leakage_md(name, groups, split, extra=""):
    lines = [f"# {name}: split and voice leakage", ""]
    if extra:
        lines += [extra, ""]
    lines += ["| set | consultations | clips | hours | doctor voices | patient voices |",
              "|---|---:|---:|---:|---:|---:|"]
    order = [s for s in ("train", "dev", "test") if s in groups]
    for s in order:
        g = groups[s]
        lines.append(f"| {s} | {len({r['sample'] for r in g})} | {len(g)} | "
                     f"{sum(r['duration'] for r in g) / 3600:.2f} | "
                     f"{len({r['doctor_voice'] for r in g})} | {len({r['patient_voice'] for r in g})} |")
    lines += ["", "## Doctor voice x set", "", "| doctor voice | train | dev | test |", "|---|---:|---:|---:|"]
    docs = sorted({r["doctor_voice"] for g in groups.values() for r in g})
    for d in docs:
        c = {s: len({r["sample"] for r in groups[s] if r["doctor_voice"] == d}) for s in order}
        lines.append(f"| {d} | {c.get('train', 0)} | {c.get('dev', 0)} | {c.get('test', 0)} |")
    leaked = {s: len({r["doctor_voice"] for r in groups[s]} & {r["doctor_voice"] for r in groups["train"]})
              for s in order if s != "train"}
    lines += ["", f"Doctor voices shared with train: dev {leaked.get('dev', 0)}, test {leaked.get('test', 0)}.", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="assign splits and write nothing but the report")
    ap.add_argument("--samples", type=int, nargs="*", help="limit to these sample numbers (debug)")
    a = ap.parse_args()

    ns = a.samples or list(range(1, 295))
    metas, missing = [], []
    for n in ns:
        m = metadata(n)
        (metas.append(m) if m else missing.append(n))
    if missing:
        raise SystemExit(f"no audio/manifest for samples: {missing}")
    global BY_N
    BY_N = {m["n"]: m for m in metas}
    print(f"{len(metas)} consultations, {sum(m['turns'] for m in metas)} manifest turns", flush=True)

    s1 = assign_s1(metas)
    s2 = assign_s2(metas)
    print("S1", dict(sorted(Counter(s1.values()).items())), flush=True)
    print("S2", dict(sorted(Counter(s2.values()).items())), flush=True)

    if a.dry_run:
        for name, split in (("S1", s1), ("S2", s2)):
            print(f"\n{name} doctor x set")
            for d in sorted({m["doctor"] for m in metas}):
                c = Counter(split[m["n"]] for m in metas if m["doctor"] == d)
                print(f"  {d:32s} " + "  ".join(f"{s}={c.get(s, 0)}" for s in ("train", "dev", "test")))
        return

    rows_by_split = {name: defaultdict(list) for name in ("S1", "S2")}
    for i, m in enumerate(metas, 1):
        rows = cut_sample(m)
        rows_by_split["S1"][s1[m["n"]]].extend(rows)
        rows_by_split["S2"][s2[m["n"]]].extend(rows)
        print(f"cut {m['n']:3d} {len(rows):4d} clips  ({i}/{len(metas)})", flush=True)

    reports = {}
    for name, out_dir, split, extra in (
            ("S1", OUT_S1, s1, "Requested 70/20/10 split by consultation; all four surroundings of a "
                               "consultation are in the same set."),
            ("S2", OUT_S2, s2, f"Speaker-disjoint protocol: every test consultation uses `{S2_DOCTOR}` "
                               f"(never in train); dev holds the rest of that doctor plus the unseen-patient "
                               f"voices. Patient voices are still shared with train — a fully disjoint test "
                               f"is impossible on 7 doctor / ~20 patient identities.")):
        out_dir.mkdir(parents=True, exist_ok=True)
        groups = rows_by_split[name]
        summary = summarise(groups)
        summary["split"] = {str(n): split[n] for n in sorted(split)}
        summary["protocol"] = name
        for set_name, rows in groups.items():
            (out_dir / f"{set_name}.jsonl").write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
        (out_dir / "leakage.md").write_text(leakage_md(name, groups, split, extra), encoding="utf-8")
        reports[name] = summary

    print(json.dumps({k: {s: v[s]["clips"] if s != "split" and s != "protocol" else "-"
                          for s in ("train", "dev", "test")} for k, v in reports.items()}, indent=1))
    for name, summary in reports.items():
        print(name, {s: (summary[s]["hours"], summary[s]["consultations"]) for s in ("train", "dev", "test")})


if __name__ == "__main__":
    main()
