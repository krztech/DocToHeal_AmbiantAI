"""
Phase 4 — Tamil -> English translation A/B for the scribe pipeline.

Systems
  madlad            google/madlad400-3b-mt              (deployed default)
  indictrans1b      ai4bharat/indictrans2-indic-en-1B   (the model that produced the
                                                          "inflammation of the lining of the
                                                          vagina" error in the old report)
  indictrans200m    ai4bharat/indictrans2-indic-en-dist-200M

Evaluation is on the S1 *test* consultations only, so nothing scored here can leak into a
later LoRA fine-tune (which would use the train split).

Ground truth is the parallel script pair the consultations were generated from:
  New_Script_Testing/New_Script_Testing/sample_N/tamil_script_N.txt
  New_Script_Testing/New_Script_Testing/sample_N/english_script_N.txt
Line i of one file is the translation of line i of the other, and the speaker labels agree
(Doctor <-> டாக்டர்). This is a turn-level, oracle-source translation benchmark — it isolates
translation quality from ASR quality. The end-to-end (ASR -> translation) condition is scored
separately in Phase 6.

Stages
  --stage corpus            build the parallel corpus for a split
  --stage run --system X    translate it, write hypotheses
  --stage score             metrics for every hypothesis file present
  --stage all --system X    corpus (if missing) + run + score

Decoding: MADLAD uses beam search (--beams 3). IndicTrans2 must run greedy in this
environment: its custom remote code predates transformers 4.57, so use_cache=True raises
`'NoneType' object has no attribute 'shape'` and beam search with use_cache=False never
returns (see probe_indictrans.py). Run MADLAD with --beams 1 as well for a like-for-like
comparison, and quote the beam-3 MADLAD number as its best-case quality.

Metrics
  BLEU (13a), chrF++, TER, CER, length ratio, latency
  critical-item recall: numbers/doses, drug names, red-flag symptoms
  negation-flip rate: the single most dangerous translation error in this domain
  bootstrap 95% CI for BLEU, paired bootstrap for MADLAD vs IndicTrans2

  .venv\\Scripts\\python.exe scribe\\flow_v2\\mt_ab.py --stage all --system madlad --split test
"""
import argparse
import io
import json
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "New_Script_Testing" / "New_Script_Testing"
OUT = ROOT / "New_Script_Testing" / "mt_ab"
SPLITS = ROOT / "New_Script_Testing" / "ft_manifests_v4" / "summary.json"

SYSTEMS = {
    "madlad": "google/madlad400-3b-mt",
    "indictrans1b": "ai4bharat/indictrans2-indic-en-1B",
    "indictrans200m": "ai4bharat/indictrans2-indic-en-dist-200M",
}

# ----------------------------------------------------------------------------- corpus

NUM_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "twenty": "20",
    "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100", "once": "1", "twice": "2",
}
_UNIT = {w: int(v) for w, v in NUM_WORDS.items() if w not in ("hundred", "once", "twice")}
_TENS = {w: v for w, v in _UNIT.items() if 20 <= v <= 90}
_NUM_SEQ = set(_UNIT) | {"hundred", "point", "points"}


def _parse_int_words(seq):
    """'thirty eight' -> 38, 'one hundred two' -> 102, 'one thirty eight' -> 138."""
    if not seq:
        return None
    if len(seq) in (2, 3) and seq[0] in _UNIT and 1 <= _UNIT[seq[0]] <= 9:
        rest = _parse_int_words(seq[1:])
        if rest is not None and 10 <= rest <= 99:      # Indian English: "one thirty-eight"
            return _UNIT[seq[0]] * 100 + rest
    total = 0
    for w in seq:
        if w in _UNIT:
            total += _UNIT[w]
        elif w == "hundred":
            total = (total or 1) * 100
    return total if total else None


def _parse_num_words(seq):
    if "point" in seq or "points" in seq:
        k = seq.index("point") if "point" in seq else seq.index("points")
        ip = _parse_int_words(seq[:k])
        dp = "".join(str(_UNIT[w] % 10) for w in seq[k + 1:] if w in _UNIT)
        if ip is None or not dp:
            return None
        return f"{ip}.{dp}"
    v = _parse_int_words(seq)
    return None if v is None else str(v)


def numbers_in_text(text):
    """Digits plus spoken numbers, including compounds ('one thirty-eight' -> 138, 'point six' -> .6)."""
    toks = re.findall(r"[a-z]+|\d+(?:\.\d+)?", (text or "").lower())
    out, i = set(), 0
    while i < len(toks):
        t = toks[i]
        if re.fullmatch(r"\d+(?:\.\d+)?", t):
            out.add(t)
            i += 1
        elif t in _NUM_SEQ:
            j = i
            while j < len(toks) and toks[j] in _NUM_SEQ:
                j += 1
            v = _parse_num_words(toks[i:j])
            if v:
                out.add(v)
            i = j
        else:
            i += 1
    return out

DRUGS = [
    "paracetamol", "dolo", "saridon", "sumatriptan", "domperidone", "amoxicillin",
    "azithromycin", "metformin", "insulin", "amlodipine", "atorvastatin", "omeprazole",
    "pantoprazole", "cetirizine", "ibuprofen", "aspirin", "prednisolone", "salbutamol",
    "ors", "zinc", "iron", "folic acid", "calcium", "vitamin d", "antibiotic",
    "tablet", "syrup", "injection", "drops", "inhaler", "mg", "ml",
]

RED_FLAGS = [
    "chest pain", "breathless", "breathing difficulty", "difficulty breathing", "shortness of breath",
    "bleeding", "blood", "seizure", "fits", "convulsion", "unconscious", "fainting", "fainted",
    "vomiting", "vomited", "loose motion", "diarrhoea", "diarrhea", "rash", "swelling", "swollen",
    "fever", "temperature", "cough", "cold", "headache", "migraine", "pain", "dizziness", "giddy",
    "pregnancy", "pregnant", "periods", "sugar", "bp", "blood pressure", "thyroid", "allergy",
    "surgery", "operation", "scan", "x-ray", "test", "report", "weight loss", "appetite",
    "sleep", "urine", "stool", "baby", "child", "dose", "twice", "thrice", "daily", "days",
    "weeks", "months",
]

NEGATIONS = ["no", "not", "none", "never", "nothing", "without", "nor", "cannot", "can't",
             "don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "won't", "no one"]

LABEL_RE = re.compile(r"^([^:]{1,40}):\s*(.*)$")


def parse_script(path):
    """Return [(role, text)] for 'Doctor: ...' / 'Patient (mother): ...' style files."""
    out = []
    for line in io.open(path, encoding="utf-8").read().splitlines():
        if not line.strip():
            continue
        m = LABEL_RE.match(line.strip())
        if not m:
            raise ValueError(f"unlabelled line in {path}: {line[:60]!r}")
        label, text = m.group(1).strip(), m.group(2).strip()
        if label.lower().startswith("doctor") or label.startswith("டாக்டர்"):
            role = "doctor"
        else:
            role = "patient"
        out.append((role, text))
    return out


def split_map():
    return json.load(io.open(SPLITS, encoding="utf-8"))["split"]


def build_corpus(split):
    OUT.mkdir(parents=True, exist_ok=True)
    sp = split_map()
    ids = sorted(int(k) for k, v in sp.items() if v == split)
    rows, misaligned = [], []
    for n in ids:
        d = SCRIPTS / f"sample_{n}"
        ta = parse_script(d / f"tamil_script_{n}.txt")
        en = parse_script(d / f"english_script_{n}.txt")
        if len(ta) != len(en):
            misaligned.append((n, len(ta), len(en)))
            k = min(len(ta), len(en))
            ta, en = ta[:k], en[:k]
        for i, ((r_ta, t_ta), (r_en, t_en)) in enumerate(zip(ta, en)):
            rows.append({"sample": n, "turn": i, "role": r_ta, "role_en": r_en,
                         "ta": t_ta, "en": t_en})
    p = OUT / f"corpus_{split}.jsonl"
    with io.open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_tok = sum(len(r["ta"].split()) for r in rows)
    role_mismatch = sum(1 for r in rows if r["role"] != r["role_en"])
    print(f"corpus {split}: {len(ids)} consultations, {len(rows)} turn pairs, "
          f"{n_tok} Tamil words -> {p}")
    print(f"  role-label mismatches: {role_mismatch}; length mismatches: {misaligned or 'none'}")
    return rows


def load_corpus(split, limit=None):
    p = OUT / f"corpus_{split}.jsonl"
    if not p.exists():
        build_corpus(split)
    rows = [json.loads(l) for l in io.open(p, encoding="utf-8").read().splitlines() if l.strip()]
    return rows[:limit] if limit else rows


# ----------------------------------------------------------------------------- translate

def load_backend(system, beams):
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, T5ForConditionalGeneration

    repo = SYSTEMS[system]
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    t0 = time.time()

    if system == "madlad":
        tok = AutoTokenizer.from_pretrained(repo)
        model = T5ForConditionalGeneration.from_pretrained(repo, torch_dtype=dtype).to(dev).eval()

        def translate(texts):
            inp = tok(["<2en> " + t for t in texts], return_tensors="pt", padding=True,
                      truncation=True, max_length=256).to(dev)
            n_in = int(inp["input_ids"].shape[1])
            with torch.no_grad():
                out = model.generate(**inp, max_new_tokens=min(200, max(24, 3 * n_in)),
                                     num_beams=beams, no_repeat_ngram_size=3)
            return tok.batch_decode(out, skip_special_tokens=True)
    else:
        from IndicTransToolkit.processor import IndicProcessor
        tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)
        model = AutoModelForSeq2SeqLM.from_pretrained(repo, trust_remote_code=True,
                                                      torch_dtype=dtype).to(dev).eval()
        ip = IndicProcessor(inference=True)

        def translate(texts):
            batch = ip.preprocess_batch(list(texts), src_lang="tam_Taml", tgt_lang="eng_Latn")
            inp = tok(batch, truncation=True, padding="longest", return_tensors="pt",
                      return_attention_mask=True).to(dev)
            n_in = int(inp["input_ids"].shape[1])
            if beams != 1:
                # IndicTrans2's custom remote code predates transformers 4.57: beam search and
                # use_cache=True both break on the new cache object ('NoneType' has no .shape),
                # and beam search with use_cache=False never returns. Greedy without cache is
                # the only path that works in this environment (verified in probe_indictrans.py).
                raise SystemExit("IndicTrans2 works only with --beams 1 in this transformers build")
            with torch.no_grad():
                out = model.generate(**inp, min_length=0, max_length=min(256, max(24, 3 * n_in)),
                                     num_beams=1, num_return_sequences=1, use_cache=False,
                                     no_repeat_ngram_size=3, repetition_penalty=1.1)
            dec = tok.batch_decode(out, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            return ip.postprocess_batch(dec, lang="eng_Latn")

    print(f"loaded {repo} in {time.time() - t0:.1f}s on {dev} ({dtype})")
    return translate


def run_system(split, system, beams, batch, limit=None):
    rows = load_corpus(split, limit)
    translate = load_backend(system, beams)

    hyps, times = [], []
    t_start = time.time()
    for k in range(0, len(rows), batch):
        chunk = rows[k:k + batch]
        t0 = time.time()
        outs = translate([r["ta"] for r in chunk])
        dt = time.time() - t0
        hyps.extend(outs)
        times.extend([dt / len(chunk)] * len(chunk))
        if (k // batch) % 10 == 0:
            done = len(hyps)
            print(f"  {done}/{len(rows)}  {dt / len(chunk):.2f} s/segment  "
                  f"elapsed {(time.time() - t_start) / 60:.1f} min", flush=True)

    tag = f"{system}_b{beams}"
    p = OUT / f"hyp_{split}_{tag}.jsonl"
    with io.open(p, "w", encoding="utf-8") as f:
        for r, h, t in zip(rows, hyps, times):
            f.write(json.dumps({**r, "hyp": h, "sec": t}, ensure_ascii=False) + "\n")
    n_tok = sum(len(h.split()) for h in hyps)
    print(f"\n{tag}: {len(hyps)} segments in {(time.time() - t_start) / 60:.1f} min, "
          f"median {statistics.median(times):.2f} s/segment, {n_tok} output words -> {p}")
    return p


# ----------------------------------------------------------------------------- score

def norm_words(s):
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^a-z0-9'\s.]", " ", s)
    s = re.sub(r"\.(?!\d)", " ", s)          # sentence periods out, decimals kept
    return s.split()


def canon_number(w):
    w = w.strip(".")
    if w.isdigit():
        try:
            return str(float(w)).rstrip("0").rstrip(".") if "." in w else str(int(w))
        except ValueError:
            return w
    return NUM_WORDS.get(w, w)


def critical_items(ref):
    """Things a clinical translation must not lose."""
    low = " " + ref.lower() + " "
    items = set()

    # numbers (digits and number words) carry doses, durations and frequencies
    for w in norm_words(ref):
        c = canon_number(w)
        if c.isdigit() or (c not in (w,) and w in NUM_WORDS):
            items.add(("number", c))

    for term in DRUGS + RED_FLAGS:
        t = term.replace("-", " ")
        if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", low):
            items.add(("term", t))

    for neg in NEGATIONS:
        if re.search(r"(?<![a-z])" + re.escape(neg) + r"(?![a-z])", low):
            items.add(("neg", neg))
    return items


def has_item(item, hyp_words, hyp_text):
    kind, val = item
    if kind == "number":
        return val in {canon_number(w) for w in hyp_words}
    if kind == "term" or " " in val:
        if val.isdigit():
            return False
        return re.search(r"(?<![a-z])" + re.escape(val) + r"(?![a-z])", hyp_text) is not None
    return val in hyp_text.split()


def score_split(split, tags=None):
    import sacrebleu
    import jiwer

    files = sorted(OUT.glob(f"hyp_{split}_*.jsonl"))
    if tags:
        files = [f for f in files if any(f.stem.endswith(t) for t in tags)]
    if not files:
        raise SystemExit(f"no hypothesis files for split={split} in {OUT}")

    report = {}
    for f in files:
        tag = f.stem.replace(f"hyp_{split}_", "")
        rows = [json.loads(l) for l in io.open(f, encoding="utf-8").read().splitlines() if l.strip()]
        refs = [r["en"] for r in rows]
        hyps = [r["hyp"] for r in rows]

        bleu = sacrebleu.corpus_bleu(hyps, [refs], tokenize="13a")
        chrf = sacrebleu.corpus_chrf(hyps, [refs], word_order=2)
        ter = sacrebleu.corpus_ter(hyps, [refs])
        cer = jiwer.cer(refs, hyps)

        # critical-item retention
        tot = hit = 0
        neg_tot = neg_kept = 0
        flip = 0
        per_kind = defaultdict(lambda: [0, 0])
        for r in rows:
            hw = norm_words(r["hyp"])
            ht = " " + " ".join(hw) + " "
            for it in critical_items(r["en"]):
                ok = has_item(it, hw, ht)
                tot += 1
                hit += ok
                per_kind[it[0]][0] += 1
                per_kind[it[0]][1] += ok
                if it[0] == "neg":
                    neg_tot += 1
                    neg_kept += ok
            ref_neg = any(it[0] == "neg" for it in critical_items(r["en"]))
            hyp_neg = any(it[0] == "neg" for it in critical_items(r["hyp"]))
            if ref_neg != hyp_neg:
                flip += 1

        ratios = [len(norm_words(h)) / max(1, len(norm_words(r))) for r, h in zip(refs, hyps)]
        by_role = {}
        for role in ("doctor", "patient"):
            sel = [i for i, r in enumerate(rows) if r["role"] == role]
            if not sel:
                continue
            by_role[role] = {
                "segments": len(sel),
                "bleu": round(sacrebleu.corpus_bleu([hyps[i] for i in sel],
                                                    [[refs[i] for i in sel]]).score, 2),
                "chrf": round(sacrebleu.corpus_chrf([hyps[i] for i in sel],
                                                    [[refs[i] for i in sel]], word_order=2).score, 2),
            }

        report[tag] = {
            "segments": len(rows),
            "bleu": round(bleu.score, 2),
            "chrf": round(chrf.score, 2),
            "ter": round(ter.score, 2),
            "cer": round(100 * cer, 2),
            "critical_recall": round(100 * hit / max(1, tot), 2),
            "critical_items": tot,
            "negation_recall": round(100 * neg_kept / max(1, neg_tot), 2),
            "negation_segments": neg_tot,
            "negation_flips": flip,
            "negation_flip_rate": round(100 * flip / len(rows), 2),
            "len_ratio": round(statistics.mean(ratios), 3),
            "sec_per_segment": round(statistics.median([r["sec"] for r in rows]), 3),
            "by_kind": {k: [v[1], v[0]] for k, v in per_kind.items()},
            "by_role": by_role,
        }

    # bootstrap CI for BLEU, and paired MADLAD vs each IndicTrans2
    report["_bootstrap"] = bootstrap(files, split)

    p = OUT / f"score_{split}.json"
    with io.open(p, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in report.items() if k != "_bootstrap"},
                     indent=1, ensure_ascii=False))
    print("bootstrap:", json.dumps(report["_bootstrap"], indent=1))
    write_markdown(split, report)
    return report


def bootstrap(files, split, n=300, seed=13):
    import random
    import sacrebleu

    rng = random.Random(seed)
    data = {}
    for f in files:
        tag = f.stem.replace(f"hyp_{split}_", "")
        rows = [json.loads(l) for l in io.open(f, encoding="utf-8").read().splitlines() if l.strip()]
        data[tag] = ([r["en"] for r in rows], [r["hyp"] for r in rows])

    n_seg = len(next(iter(data.values()))[0])
    out = {}
    for tag, (refs, hyps) in data.items():
        scores = []
        for _ in range(n):
            idx = [rng.randrange(n_seg) for _ in range(n_seg)]
            scores.append(sacrebleu.corpus_bleu([hyps[i] for i in idx],
                                                [[refs[i] for i in idx]], tokenize="13a").score)
        scores.sort()
        out[tag] = {"bleu_mean": round(statistics.mean(scores), 2),
                    "ci95": [round(scores[int(0.025 * n)], 2), round(scores[int(0.975 * n) - 1], 2)]}

    if "madlad_b3" in data:
        refs, hyp_a = data["madlad_b3"]
        for tag, (_, hyp_b) in data.items():
            if tag == "madlad_b3":
                continue
            diffs = []
            for _ in range(n):
                idx = [rng.randrange(n_seg) for _ in range(n_seg)]
                r = [refs[i] for i in idx]
                a = sacrebleu.corpus_bleu([hyp_a[i] for i in idx], [r], tokenize="13a").score
                b = sacrebleu.corpus_bleu([hyp_b[i] for i in idx], [r], tokenize="13a").score
                diffs.append(a - b)
            diffs.sort()
            out[f"madlad_b3_vs_{tag}"] = {
                "delta": round(statistics.mean(diffs), 2),
                "ci95": [round(diffs[int(0.025 * n)], 2), round(diffs[int(0.975 * n) - 1], 2)],
                "madlad_better": statistics.mean(diffs) > 0,
            }
    return out


def write_markdown(split, report):
    tags = [t for t in report if t != "_bootstrap"]
    lines = [f"# Translation A/B — {split} split", "",
             f"Source: `New_Script_Testing/mt_ab/corpus_{split}.jsonl` "
             f"({report[tags[0]]['segments']} turn pairs, oracle Tamil source).", "",
             "| system | BLEU | chrF++ | TER | CER | crit. recall | neg. recall | neg. flips | "
             "len ratio | s/segment |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t in tags:
        r = report[t]
        lines.append(f"| {t} | {r['bleu']} | {r['chrf']} | {r['ter']} | {r['cer']} | "
                     f"{r['critical_recall']} | {r['negation_recall']} | "
                     f"{r['negation_flips']}/{r['segments']} | {r['len_ratio']} | "
                     f"{r['sec_per_segment']} |")
    lines += ["", "Bootstrap (300 resamples, BLEU):", "", "```",
              json.dumps(report["_bootstrap"], indent=1), "```", ""]
    for t in tags:
        r = report[t]
        lines += [f"## {t}", "", f"- by role: `{json.dumps(r['by_role'], ensure_ascii=False)}`",
                  f"- critical items by kind (kept/total): `{json.dumps(r['by_kind'])}`", ""]
    (OUT / f"MT_AB_{split}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT / f'MT_AB_{split}.md'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["corpus", "run", "score", "all"])
    ap.add_argument("--system", default="madlad", choices=list(SYSTEMS))
    ap.add_argument("--split", default="test", choices=["train", "dev", "test"])
    ap.add_argument("--beams", type=int, default=3)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()

    if a.stage in ("corpus", "all"):
        build_corpus(a.split)
    if a.stage in ("run", "all"):
        run_system(a.split, a.system, a.beams, a.batch, a.limit)
    if a.stage in ("score", "all"):
        score_split(a.split)


if __name__ == "__main__":
    main()
