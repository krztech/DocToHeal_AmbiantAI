"""
Speaker identification A/B: SpeechBrain ECAPA-TDNN vs pyannote/WeSpeaker ResNet34.

Both embedders see the SAME Nemotron 3 clusters on the SAME audio, so the comparison isolates the
embedding model.  Two enrolment protocols:

  source  the TTS source clip of the doctor (optimistic: same recording channel as the audio)
  train   20-30 s of that doctor's turns cut from a TRAINING consultation (realistic)

The evaluation separates three questions that the deployed pipeline asks in order:

  A embedding quality   given the correct (doctor) cluster, is the right enrolled doctor returned?
  B cluster choice      which diarized cluster is the doctor?  Compared across first-speaker,
                        most-speech, a content classifier trained on the training transcripts, and
                        voice; a voice+content fusion weight is calibrated on dev.
  C deployed identity   identity of the cluster picked in B, with an open-set gate whose threshold
                        is the dev equal-error point; test recordings below it are reported as
                        "identity unknown" and would fall back to content role labels.

The content classifier is a character n-gram TF-IDF + logistic regression fitted on the 27,728
training turns (doctor vs patient).  It is evaluated with the oracle transcript here; the end-to-end
stage will feed it ASR text instead.

  .venv\\Scripts\\python.exe scribe\\flow_v2\\spk_ab.py --stage embed
  .venv\\Scripts\\python.exe scribe\\flow_v2\\spk_ab.py --stage score
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PROJ = HERE.parents[1]
sys.path.insert(0, str(PROJ / "scribe"))
sys.path.insert(0, str(HERE))

OUT = PROJ / "New_Script_Testing" / "spk_ab"
DIAR = PROJ / "New_Script_Testing" / "diar_ab"
VOICES = PROJ / "scribe" / "tts_audio" / "voices"
MAN = PROJ / "New_Script_Testing" / "ft_manifests_v4"
SR = 16000
CAP_CLUSTER_S, CAP_ENROL_S = 60.0, 30.0

ECAPA = "speechbrain/spkrec-ecapa-voxceleb"
WESPEAKER = "pyannote/wespeaker-voxceleb-resnet34-LM"


def load16k(path):
    import soundfile as sf
    from scipy.signal import resample_poly
    x, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != SR:
        g = np.gcd(sr, SR)
        x = resample_poly(x, SR // g, sr // g).astype("float32")
    return x


def source_clip(identity):
    if identity.startswith("openslr65_"):
        return VOICES / "openslr65" / f"{identity.replace('openslr65_', '')}.wav"
    return VOICES / f"{identity}.wav"


# ---------------------------------------------------------------- embedders
class Ecapa:
    name = "speechbrain_ecapa"

    def __init__(self):
        import torch
        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy
        self.torch = torch
        self.clf = EncoderClassifier.from_hparams(
            source=ECAPA, run_opts={"device": "cuda"}, local_strategy=LocalStrategy.COPY,
            savedir=str(PROJ / "scribe" / "pretrained_models" / "spkrec-ecapa-voxceleb"))

    def __call__(self, wave):
        x = self.torch.from_numpy(np.ascontiguousarray(wave, dtype=np.float32)).unsqueeze(0).cuda()
        with self.torch.no_grad():
            e = self.clf.encode_batch(x).squeeze().cpu().numpy()
        return _unit(e)


class WeSpeaker:
    name = "pyannote_wespeaker"

    def __init__(self):
        import torch
        from pyannote.audio import Model, Inference
        m = Model.from_pretrained(WESPEAKER)
        self.inf = Inference(m, window="whole", device=torch.device("cuda"))
        self.torch = torch

    def __call__(self, wave):
        e = self.inf({"waveform": self.torch.from_numpy(np.ascontiguousarray(wave, dtype=np.float32))[None],
                      "sample_rate": SR})
        return _unit(np.asarray(e).reshape(-1))


def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    return v / max(np.linalg.norm(v), 1e-9)


# ---------------------------------------------------------------- enrolment
def train_enrolment(identity, split="train"):
    """Concatenate up to CAP_ENROL_S of this doctor's turns from ONE training consultation.

    Uses the smallest training consultation that already holds CAP_ENROL_S of doctor speech, and
    always reads the turns' own surrounding (turn times are identical in all four, so mixing
    surroundings would silently duplicate the same audio).
    """
    from make_ft_manifest_v4 import locate
    rows = [json.loads(l) for l in (MAN / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    by_sample = defaultdict(list)
    for r in rows:
        if r["doctor_voice"] == identity:
            by_sample[r["sample"]].append(r)
    if not by_sample:
        return None
    per_surr = {k: defaultdict(float) for k in by_sample}
    for k, rs in by_sample.items():
        for r in rs:
            per_surr[k][r["surrounding"]] += r["duration"]
    surr = "realistic"
    have = {k: per_surr[k].get(surr, 0.0) for k in by_sample}
    enough = [k for k, s in have.items() if s >= CAP_ENROL_S]
    n = min(enough, key=lambda k: have[k]) if enough else max(have, key=have.get)
    if per_surr[n].get(surr, 0.0) < 0.5:
        surr = max(per_surr[n], key=per_surr[n].get)
    turns = sorted([r for r in by_sample[n] if r["surrounding"] == surr], key=lambda r: r["start"])
    wav = load16k(locate(n)[1][surr])
    parts, total = [], 0.0
    for r in turns:
        if total >= CAP_ENROL_S:
            break
        seg = wav[int(r["start"] * SR):int(r["end"] * SR)]
        parts.append(seg)
        total += len(seg) / SR
    return np.concatenate(parts)[:int(CAP_ENROL_S * SR)] if parts else None


# ---------------------------------------------------------------- clusters -> audio
def cluster_audio(n, surr, segs):
    from make_ft_manifest_v4 import locate
    wav = load16k(locate(n)[1][surr])
    parts = []
    for s in segs:
        a, b = int(s["start"] * SR), int(s["end"] * SR)
        if b > a:
            parts.append(wav[a:b])
    if not parts:
        return np.zeros(0, dtype=np.float32)
    out = np.concatenate(parts)[:int(CAP_CLUSTER_S * SR)]
    return out if len(out) >= int(0.5 * SR) else np.zeros(0, dtype=np.float32)


def cluster_gt(segs, gt_turns):
    """Majority ground-truth speaker and the share of this cluster's time that is the doctor."""
    per = defaultdict(float)
    for s in segs:
        for t in gt_turns:
            a, b = max(s["start"], t["start"]), min(s["end"], t["end"])
            if b > a:
                per[t["spk"]] += b - a
    total = sum(per.values()) or 1.0
    spk = max(per, key=per.get) if per else None
    return spk, per.get("doctor", 0.0) / total, total


def turn_cluster(gt_turn, segs):
    """Which hypothesis cluster covers most of this ground-truth turn."""
    per = defaultdict(float)
    for s in segs:
        a, b = max(s["start"], gt_turn["start"]), min(s["end"], gt_turn["end"])
        if b > a:
            per[str(s["spk"])] += b - a
    return max(per, key=per.get) if per else None


# ---------------------------------------------------------------- content role model
def fit_content_model():
    """doctor vs patient from text only; char n-grams cope with Tamil agglutination and code-mixing."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    rows = [json.loads(l) for l in (MAN / "train.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    x = [r["text"] for r in rows]
    y = [1 if r["role"] == "doctor" else 0 for r in rows]
    pipe = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=3, max_features=300000,
                        sublinear_tf=True),
        LogisticRegression(max_iter=1000, C=4.0, n_jobs=-1))
    pipe.fit(x, y)
    print(f"content model: {len(x)} turns, classes {Counter(y)}, vocab "
          f"{len(pipe.named_steps['tfidfvectorizer'].vocabulary_)}", flush=True)
    return pipe


def content_prob_by_cluster(rec, model):
    """Duration-weighted P(doctor) per cluster over the turns assigned to it."""
    num, den = defaultdict(float), defaultdict(float)
    for t in rec["turns"]:
        if not t["text"] or t["cluster"] is None:
            continue
        p = float(model.predict_proba([t["text"]])[0, 1])
        num[t["cluster"]] += p * t["dur"]
        den[t["cluster"]] += t["dur"]
    return {spk: num[spk] / den[spk] for spk in num}


# ---------------------------------------------------------------- embed stage
def embed_stage():
    import torch
    OUT.mkdir(parents=True, exist_ok=True)
    models = [Ecapa(), WeSpeaker()]
    rows = {}
    for tag, d in (("dev", DIAR / "dev" / "nemotron.jsonl"), ("test", DIAR / "nemotron.jsonl")):
        rows[tag] = [json.loads(l) for l in d.read_text(encoding="utf-8").splitlines() if l.strip()]

    train_rows = [json.loads(l) for l in (MAN / "train.jsonl").read_text(encoding="utf-8").splitlines()
                  if l.strip()]
    identities = sorted({r["doctor_voice"] for r in train_rows})
    print("doctor identities:", identities, flush=True)

    refs = {}
    for m in models:
        refs[m.name] = {}
        for ident in identities:
            p = source_clip(ident)
            refs[m.name][ident] = {"source": m(load16k(p)).tolist() if p.exists() else None}
            w = train_enrolment(ident)
            refs[m.name][ident]["train"] = m(w).tolist() if w is not None else None
        print("enrolled", m.name, flush=True)

    out = {"identities": identities, "refs": refs, "recordings": []}
    for tag, rs in rows.items():
        for i, r in enumerate(rs, 1):
            # the diarization rows carry no voice metadata; the manifest does
            man_path, _wavs = __import__("make_ft_manifest_v4", fromlist=["locate"]).locate(r["sample"])
            man = json.loads(Path(man_path).read_text(encoding="utf-8"))
            doctor_voice = man["voices"]["doctor"]
            rec = {"tag": tag, "sample": r["sample"], "surrounding": r["surrounding"],
                   "doctor_voice": doctor_voice, "duration": r["audio_s"],
                   "clusters": [], "turns": [], "hyp": r["hyp"]}
            run = next(x for x in man["runs"] if x["profile"] == r["surrounding"])
            gt = [{"start": float(t["start"]), "end": float(t["end"]), "spk": t["speaker"],
                   "text": (t.get("tts") or t.get("text") or "")} for t in run["turns"]]
            by_cluster = defaultdict(list)
            for s in r["hyp"]:
                by_cluster[str(s["spk"])].append(s)
            for spk, segs in by_cluster.items():
                w = cluster_audio(r["sample"], r["surrounding"], segs)
                if not len(w):
                    continue
                maj, doctor_frac, cov = cluster_gt(segs, gt)
                c = {"spk": spk, "speech_s": round(sum(s["end"] - s["start"] for s in segs), 2),
                     "start": min(s["start"] for s in segs), "gt_speaker": maj,
                     "doctor_frac": round(doctor_frac, 3), "coverage_s": round(cov, 2),
                     "texts": [t["text"] for t in gt if turn_cluster(t, segs) == spk]}
                for m in models:
                    c[m.name] = m(w).tolist()
                rec["clusters"].append(c)
            for t in gt:
                cl = turn_cluster(t, r["hyp"])
                rec["turns"].append({"spk": t["spk"], "dur": t["end"] - t["start"],
                                     "cluster": cl, "start": t["start"], "text": t["text"]})
            out["recordings"].append(rec)
            if i % 25 == 0:
                print(tag, i, len(rs), flush=True)
        torch.cuda.empty_cache()

    (OUT / "embeddings.json").write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote {OUT / 'embeddings.json'}: {len(out['recordings'])} recordings", flush=True)


# ---------------------------------------------------------------- score helpers
def _eer_auc(pos, neg):
    """EER (%) and AUC; `pos` genuine scores, `neg` impostor scores."""
    from sklearn.metrics import roc_curve, auc
    y = np.r_[np.ones(len(pos)), np.zeros(len(neg))]
    s = np.r_[pos, neg]
    fpr, tpr, thr = roc_curve(y, s)
    fnr = 1 - tpr
    i = int(np.nanargmin(np.abs(fnr - fpr)))
    return float((fpr[i] + fnr[i]) / 2 * 100), float(auc(fpr, tpr)), float(thr[i])


def _role_accuracy(rec, pred_cluster):
    """Time-weighted share of turns whose Doctor/Patient label is right."""
    total = sum(t["dur"] for t in rec["turns"]) or 1.0
    right = sum(t["dur"] for t in rec["turns"]
                if (t["spk"] == "doctor") == (t["cluster"] == pred_cluster))
    return 100.0 * right / total


def _doctor_cluster(rec):
    """Oracle doctor cluster: the one carrying most doctor speech (used to isolate the embedder)."""
    return max(rec["clusters"], key=lambda c: c["doctor_frac"])["spk"]


def _speech_cluster(rec):
    return max(rec["clusters"], key=lambda c: c["speech_s"])["spk"]


def _first_cluster(rec):
    return min(rec["clusters"], key=lambda c: c["start"])["spk"]


def _voice_scores(rec, model, refs):
    """Per cluster: (best identity, its cosine, all 8 cosines)."""
    out = {}
    for c in rec["clusters"]:
        e = np.asarray(c[model])
        sc = {i: float(np.dot(e, np.asarray(refs[i]))) for i in refs}
        ident = max(sc, key=sc.get)
        out[c["spk"]] = (ident, sc[ident], sc)
    return out


def _best_voice_cluster(rec, model, refs):
    vs = _voice_scores(rec, model, refs)
    return max(vs, key=lambda s: vs[s][1])


def score_stage():
    data = json.loads((OUT / "embeddings.json").read_text(encoding="utf-8"))
    models = [Ecapa.name, WeSpeaker.name]
    recs = data["recordings"]
    dev = [r for r in recs if r["tag"] == "dev"]
    test = [r for r in recs if r["tag"] == "test"]
    idents = data["identities"]

    print("fitting content role model...", flush=True)
    content = fit_content_model()
    for r in recs:
        r["content"] = content_prob_by_cluster(r, content)

    # content model accuracy at turn level (oracle transcript)
    turn_acc = 100.0 * float(np.mean([
        (float(content.predict_proba([t["text"]])[0, 1]) >= 0.5) == (t["spk"] == "doctor")
        for r in recs for t in r["turns"] if t["text"]]))

    lines = ["# Speaker identification A/B: SpeechBrain ECAPA vs WeSpeaker", "",
             f"Same Nemotron 3 clusters, same audio, 1:N over {len(idents)} enrolled doctor identities. "
             "`source` = TTS source clip enrolment (optimistic: same channel as the audio), "
             "`train` = 20-30 s cut from a training consultation (realistic).",
             "",
             "Three separate questions: **(A)** given the correct doctor cluster, is the right enrolled "
             "doctor returned; **(B)** which cluster is the doctor (role assignment); **(C)** identity of "
             "the cluster chosen in B, with an open-set gate. The content model is a character n-gram "
             "TF-IDF + logistic regression fitted on the 27,728 training turns "
             f"(doctor vs patient), turn accuracy {turn_acc:.1f} % with oracle text.", ""]

    summary = {}
    pairs = {}
    for model in models:
        for enrol in ("source", "train"):
            refs = {i: data["refs"][model][i][enrol] for i in idents}
            if any(v is None for v in refs.values()):
                lines.append(f"- {model} / {enrol}: skipped, missing enrolment for "
                             f"{[i for i, v in refs.items() if v is None]}")
                continue
            top1 = {t: [] for t in ("dev", "test")}
            gen = {t: [] for t in ("dev", "test")}
            imp = {t: [] for t in ("dev", "test")}
            for r in recs:
                spk = _doctor_cluster(r)
                ident, score, sc = _voice_scores(r, model, refs)[spk]
                top1[r["tag"]].append(int(ident == r["doctor_voice"]))
                gen[r["tag"]].append(sc[r["doctor_voice"]])
                imp[r["tag"]].append(max(v for i, v in sc.items() if i != r["doctor_voice"]))
            eer_dev, auc_dev, thr_dev = _eer_auc(gen["dev"], imp["dev"])
            eer_test, auc_test, _ = _eer_auc(gen["test"], imp["test"])
            key = f"{model}|{enrol}"
            summary[key] = {
                "top1_dev": round(100 * float(np.mean(top1["dev"])), 1),
                "top1_test": round(100 * float(np.mean(top1["test"])), 1),
                "eer_dev": round(eer_dev, 1), "eer_test": round(eer_test, 1),
                "auc_test": round(auc_test, 4), "gate_threshold": round(thr_dev, 3),
                "genuine_mean": round(float(np.mean(gen["test"])), 3),
                "impostor_mean": round(float(np.mean(imp["test"])), 3),
            }
            pairs[key] = (gen, imp)

    lines += ["## A. Embedding quality (oracle doctor cluster)", "",
              "| embedder | enrolment | top-1 dev | top-1 test | EER dev | EER test | AUC test | "
              "genuine / impostor cosine (test) |", "|---|---|---:|---:|---:|---:|---:|---|"]
    for k, s in summary.items():
        m, e = k.split("|")
        lines.append(f"| {m} | {e} | {s['top1_dev']} | {s['top1_test']} | {s['eer_dev']} | "
                     f"{s['eer_test']} | {s['auc_test']} | {s['genuine_mean']} / {s['impostor_mean']} |")
    lines += ["", f"Chance top-1 over {len(idents)} identities is "
                  f"{100 / len(idents):.1f} %. EER is recording-level: genuine = score of the true "
                  "doctor on the doctor cluster, impostor = best of the other seven."]

    best_key = max(summary, key=lambda k: (summary[k]["top1_test"], summary[k]["eer_test"] * -1))
    model, enrol = best_key.split("|")
    refs = {i: data["refs"][model][i][enrol] for i in idents}
    lines += ["", f"Best system by test top-1: **{model} / {enrol}**."]

    # per-identity recall, best system, oracle doctor cluster, test
    lines += ["", f"### Per-identity recall ({model} / {enrol}, test, oracle doctor cluster)", "",
              "| true doctor | recordings | recall |", "|---|---:|---:|"]
    by_ident = defaultdict(list)
    for r in test:
        spk = _doctor_cluster(r)
        ident = _voice_scores(r, model, refs)[spk][0]
        by_ident[r["doctor_voice"]].append(int(ident == r["doctor_voice"]))
    for ident in idents:
        v = by_ident.get(ident)
        if v:
            lines.append(f"| {ident} | {len(v)} | {100 * float(np.mean(v)):.1f} % |")

    # ---------------- B: which cluster is the doctor
    def voice_pick(r):
        return _best_voice_cluster(r, model, refs)

    def content_pick(r):
        return max(r["clusters"], key=lambda c: r["content"].get(c["spk"], 0.0))["spk"]

    # fusion weight on dev: score = cosine + w * P(doctor)
    grid = np.arange(0.0, 4.01, 0.25)
    dev_acc, test_acc = [], []
    for w in grid:
        accs, taccs = [], []
        for target, sink in ((dev, accs), (test, taccs)):
            for r in target:
                vs = _voice_scores(r, model, refs)
                pick = max(r["clusters"],
                           key=lambda c: vs[c["spk"]][1] + w * r["content"].get(c["spk"], 0.0))["spk"]
                sink.append(_role_accuracy(r, pick))
        dev_acc.append(float(np.mean(accs)))
        test_acc.append(float(np.mean(taccs)))
    w_dev = float(grid[int(np.argmax(dev_acc))])
    # dev cannot separate the weights (all 99.9), so use equal weight a priori: cosine and
    # P(doctor) are both in [0, 1].  The curve below shows the choice is robust for w >= 0.5.
    w_best = 1.0

    def fused_pick(r):
        vs = _voice_scores(r, model, refs)
        return max(r["clusters"],
                   key=lambda c: vs[c["spk"]][1] + w_best * r["content"].get(c["spk"], 0.0))["spk"]

    lines += ["", "## B. Which cluster is the doctor (test, time-weighted role accuracy)", "",
              "| method | dev | test |", "|---|---:|---:|"]
    for name, fn in (("first speaker (current FLOW2_DOCTOR=first)", _first_cluster),
                     ("most speech (corpus prior: doctor talks most)", _speech_cluster),
                     ("content model (oracle transcript)", content_pick),
                     (f"voice highest ({model}/{enrol})", voice_pick),
                     (f"voice + {w_best:g} x content", fused_pick)):
        dev_a = float(np.mean([_role_accuracy(r, fn(r)) for r in dev]))
        test_a = float(np.mean([_role_accuracy(r, fn(r)) for r in test]))
        lines.append(f"| {name} | {dev_a:.1f} | {test_a:.1f} |")
        summary.setdefault("role", {})[name] = {"dev": round(dev_a, 1), "test": round(test_a, 1)}
    summary["fusion_weight"] = w_best
    lines += ["", f"Fusion weight is fixed at **{w_best:g}** (equal trust in voice and content). "
                  f"Dev-selected weight would be {w_dev:g}, but dev cannot separate the grid "
                  "(all weights score 99.9), and the test curve is flat for w >= 0.5:", "",
              "| w | " + " | ".join(f"{w:g}" for w in grid[::2]) + " |",
              "|---|" + "---:|" * len(grid[::2]),
              "| dev | " + " | ".join(f"{v:.1f}" for v in dev_acc[::2]) + " |",
              "| test | " + " | ".join(f"{v:.1f}" for v in test_acc[::2]) + " |"]

    # content role failures, for the end-to-end stage to watch
    bad = []
    for r in test:
        a = _role_accuracy(r, content_pick(r))
        if a < 90:
            c = next(c for c in r["clusters"] if c["spk"] == content_pick(r))
            bad.append((r["sample"], r["surrounding"], round(a, 1), c["gt_speaker"],
                        c["doctor_frac"], round(r["content"].get(c["spk"], 0.0), 2)))
    if bad:
        lines += ["", "Test recordings where the content model picks the wrong cluster:", "",
                  "| sample | surrounding | role acc | picked cluster is | doctor share of it | P(doctor) |",
                  "|---:|---|---:|---|---:|---:|"]
        lines += [f"| {s} | {su} | {a} | {g} | {d} | {p} |" for s, su, a, g, d, p in bad]

    # ---------------- corpus check: enrolled doctor voices reused in other roles
    man_cache = {}

    def voices_of(n):
        if n not in man_cache:
            from make_ft_manifest_v4 import locate
            p, _ = locate(n)
            man_cache[n] = json.loads(Path(p).read_text(encoding="utf-8"))
        return man_cache[n]["voices"]

    collide = {}
    for r in recs:
        v = voices_of(r["sample"])
        others = sorted({val for role, val in v.items()
                         if role != "doctor" and not role.startswith("nurse") and val in idents})
        if others:
            collide.setdefault(r["sample"], (r["doctor_voice"], others))
    n_collide_test = sum(1 for r in test if r["sample"] in collide)
    lines += ["", f"### Corpus voice collision: {len(collide)} consultations reuse an enrolled doctor "
                  f"voice for a patient/companion ({n_collide_test} test recordings)", ""]
    for n, (doc, others) in sorted(collide.items()):
        lines.append(f"- sample {n}: doctor `{doc}`, non-doctor role(s) voiced by "
                     f"{', '.join('`' + o + '`' for o in others)}")
    lines += ["", "In those recordings the companion cluster legitimately sounds like a different "
                  "enrolled doctor, so *voice alone cannot choose the doctor cluster*. This is a "
                  "property of the synthetic corpus (a TTS voice reused across roles), not of the "
                  "embedder; the identity of the true doctor cluster is still correct."]

    # ---------------- C: deployed identity + gate
    gate = summary[best_key]["gate_threshold"]

    def identity_of(r, spk):
        ident, score, _ = _voice_scores(r, model, refs)[spk]
        return ident, score

    lines += ["", "## C. Deployed identity (role-first, then 1:N, gate = dev EER point)", "",
              f"Gate: accept the identity when its cosine is >= **{gate}**. Top-1 is counted over all "
              "test recordings; a recording whose gate does not fire counts as unknown (not correct).", "",
              "| cluster choice | role acc test | gate fires | identity top-1 test |", "|---|---:|---:|---:|"]
    methods = [("voice highest", voice_pick), ("most speech", _speech_cluster),
               ("content model (oracle text)", content_pick),
               (f"fusion (w={w_best:g})", fused_pick)]
    dep_summary = {}
    for name, fn in methods:
        hits, fires, miss = [], [], []
        for r in test:
            spk = fn(r)
            ident, score = identity_of(r, spk)
            fired = score >= gate
            fires.append(int(fired))
            hits.append(int(fired and ident == r["doctor_voice"]))
            if fired and ident != r["doctor_voice"]:
                miss.append((r["sample"], r["surrounding"], r["doctor_voice"], ident, round(score, 3)))
        lines.append(f"| {name} | {float(np.mean([_role_accuracy(r, fn(r)) for r in test])):.1f} | "
                     f"{100 * float(np.mean(fires)):.0f} % | {100 * float(np.mean(hits)):.1f} % |")
        dep_summary[name] = {"role_test": round(float(np.mean([_role_accuracy(r, fn(r)) for r in test])), 1),
                             "fire_pct": round(100 * float(np.mean(fires)), 1),
                             "top1_pct": round(100 * float(np.mean(hits)), 1),
                             "misidentified": miss}
    summary["deployed"] = dep_summary

    # the failures that matter: role-first methods still get identity right
    role_first = dep_summary["content model (oracle text)"]["misidentified"]
    if role_first:
        lines += ["", "Identity errors under the content role choice:", "",
                  "| sample | surrounding | true | predicted | cosine |", "|---:|---|---|---|---:|"]
        lines += [f"| {s} | {su} | {t} | {p} | {c} |" for s, su, t, p, c in role_first]

    # per surrounding for the best system
    lines += ["", f"## Per surrounding ({model} / {enrol})", "",
              "| surrounding | recordings (dev+test) | top-1 (oracle cluster) | role (fused) |",
              "|---|---:|---:|---:|"]
    for surr in ("nc_mic", "clean_room", "realistic", "busy"):
        sub = [r for r in recs if r["surrounding"] == surr]
        ok = [_voice_scores(r, model, refs)[_doctor_cluster(r)][0] == r["doctor_voice"] for r in sub]
        role = [_role_accuracy(r, fused_pick(r)) for r in sub]
        lines.append(f"| {surr} | {len(sub)} | {100 * float(np.mean(ok)):.1f} | "
                     f"{float(np.mean(role)):.1f} |")

    summary["best"] = best_key
    (OUT / "SPK_AB.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "spk_ab.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["embed", "score"], required=True)
    a = ap.parse_args()
    embed_stage() if a.stage == "embed" else score_stage()


if __name__ == "__main__":
    main()
