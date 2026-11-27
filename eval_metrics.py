"""
Feasibility metrics for the scribe: speed, GPU memory, accuracy per model, review time, data boundary.

  Technical    RTF (processing time / audio length), peak GPU memory
  Per model    WER, CER, accuracy, entity precision/recall/F1: Jivi, IndicConformer, Whisper, Parrotlet
               (speech-to-text) and IndicTrans2 (translation: chrF, BLEU, meaning match, entities)
  Clinical     drug / dose / symptom recall and precision, number precision and recall, with an optional
               formulary map (--formulary drugs.txt, one drug name per line)
  Operational  review-and-edit time, read from approved jobs in api_data/ (needs real doctor use)
  Legal        offline check: Hugging Face offline flags + any non-loopback network connection is recorded

Same caveat as eval_dialogues.py: the audio is synthetic (Edge TTS), cleaner than a real clinic. Use these numbers to
compare models and catch regressions, not as real-world accuracy. Real clinic audio with human transcripts is needed
before any claim about clinical safety.

Usage:
  python eval_metrics.py --max 4 --no-notes          quick run
  python eval_metrics.py --formulary formulary.txt   full run, notes via Ollama, clinic drug list applied
"""
import os
import sys

if "--online" not in sys.argv:                       # legal pillar: models load from the local cache only
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

import argparse
import difflib
import glob
import json
import re
import statistics
import subprocess
import threading
import time
from collections import Counter
from datetime import datetime

import numpy as np
import psutil
import torch

import eval_dialogues as ed
import scribe_core as sc

TARGET_RTF, TARGET_VRAM_MB, TARGET_REVIEW_S, MIN_REVIEWS = 0.25, 12 * 1024, 60.0, 20
LOOPBACK = ("127.", "::1", "0.0.0.0", "::")


# ------------------------------------------------------------------ monitors
class GpuSampler:
    """Peak GPU memory used on the whole card (nvidia-smi), so ONNX, Ollama and torch are all counted."""

    def __init__(self):
        self.peak, self.base, self._stop = 0.0, self.read(), threading.Event()

    @staticmethod
    def read():
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=5).stdout
            return float(out.strip().splitlines()[0])
        except Exception:
            return 0.0

    def __enter__(self):
        self.peak = self.base
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def _run(self):
        while not self._stop.is_set():
            self.peak = max(self.peak, self.read())
            self._stop.wait(0.3)

    def __exit__(self, *a):
        self._stop.set()
        self._t.join()
        self.peak = max(self.peak, self.read())


class NetWatch:
    """Records every non-loopback connection this process (or a child) opens while it runs."""

    def __init__(self):
        self.remote, self._stop = set(), threading.Event()

    def _scan(self):
        me = psutil.Process()
        for p in [me] + me.children(recursive=True):
            try:
                conns = p.net_connections(kind="inet") if hasattr(p, "net_connections") else p.connections("inet")
            except (psutil.Error, OSError):
                continue
            for c in conns:
                if c.raddr and not c.raddr.ip.startswith(LOOPBACK):
                    self.remote.add(f"{c.raddr.ip}:{c.raddr.port}")

    def _run(self):
        while not self._stop.is_set():
            self._scan()
            self._stop.wait(0.25)

    def __enter__(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self._t.join()


# ------------------------------------------------------------------ text scoring
def _alt_in(alt, blob):
    alt = alt.casefold()
    if alt.isascii():
        return re.search(rf"(?<![0-9A-Za-z]){re.escape(alt)}(?![0-9A-Za-z])", blob) is not None
    return alt in blob


def _has(alts, text):
    blob = (text + " " + ed.numerize(text)).casefold()
    return any(_alt_in(a, blob) for a in alts)


def numbers(text):
    return Counter(re.findall(r"\d+(?:\.\d+)?", ed.numerize(text)))


def apply_formulary(text, names, cutoff=0.84):
    """Snap near-miss drug spellings ('Pantacid') to the clinic's list. Conservative: long words, high cutoff."""
    if not names:
        return text
    low = {n.casefold(): n for n in names}

    def fix(m):
        w = m.group(0)
        if len(w) < 5 or w.casefold() in low:
            return w
        hit = difflib.get_close_matches(w.casefold(), list(low), n=1, cutoff=cutoff)
        return low[hit[0]] if hit else w
    return re.sub(r"[A-Za-z]+", fix, text)


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None     # 0.0 when everything was wrong, not None
    return p, r, f


def entity_counts(items, groups, errors=None):
    """items = [(ref_text, hyp_text, dialogue_terms)]. A term group counts once per dialogue.
    `errors`, if given, collects ('FP'|'FN', term) so a low score can be traced to the actual words."""
    tp = fp = fn = 0
    for ref, hyp, terms in items:
        gold = {tuple(g) for g in terms if _has(g, ref)}                 # terms that must survive (recall)
        said = {tuple(g) for g in groups if _has(g, ref)}                # any known term the speaker actually said
        got = {tuple(g) for g in groups if _has(g, hyp)}
        tp, fp, fn = tp + len(gold & got), fp + len(got - said), fn + len(gold - got)   # FP = a term nobody said
        if errors is not None:
            errors += [("FP", g[0]) for g in got - said] + [("FN", g[0]) for g in gold - got]
    return tp, fp, fn


def number_counts(pairs):
    tp = fp = fn = 0
    for ref, hyp in pairs:
        r, h = numbers(ref), numbers(hyp)
        tp += sum((r & h).values())
        fp += sum((h - r).values())
        fn += sum((r - h).values())
    return tp, fp, fn


def fmt(x, pct=True):
    if x is None:
        return "n/a"
    return f"{100 * x:.1f}%" if pct else f"{x:.2f}"


# ------------------------------------------------------------------ model runs
def unload(*keys):
    for k in keys:
        sc._MODELS.pop(k, None)
    sc.free()


def ollama_vram_mb():
    """GPU memory held by models Ollama already has loaded (it is in the idle baseline, so add it back)."""
    try:
        import requests
        r = requests.get("http://localhost:11434/api/ps", timeout=3).json()
        return sum(m.get("size_vram", 0) for m in r.get("models", [])) / 2**20
    except Exception:
        return 0.0


def timed(fn, *args, **kw):
    """-> (seconds, peak torch memory MB, peak card memory MB) for one call, with the model already loaded."""
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    with GpuSampler() as g:
        t = time.perf_counter()
        fn(*args, **kw)
        dt = time.perf_counter() - t
    tm = torch.cuda.max_memory_allocated() / 2**20 if torch.cuda.is_available() else 0.0
    return dt, tm, g.peak


def clean_hyp(s):
    t = s.get("text_norm") or s.get("text") or ""
    return "" if t.startswith("[ASR error") else t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="test_dialogues.py")
    ap.add_argument("--max", type=int, default=None, help="only the first N dialogues")
    ap.add_argument("--engines", default="jivi,indic,whisper_en,parrotlet")
    ap.add_argument("--no-notes", action="store_true", help="skip note generation timing (no Ollama needed)")
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--formulary", help="text file, one drug name per line (clinic master list)")
    ap.add_argument("--online", action="store_true", help="allow network access (disables the offline check)")
    ap.add_argument("--audio-cache", default="eval_audio")
    ap.add_argument("--api-data", default="api_data")
    ap.add_argument("--out", default="metrics_output")
    a = ap.parse_args()
    engines = [e.strip() for e in a.engines.split(",") if e.strip()]
    formulary = ([l.strip() for l in open(a.formulary, encoding="utf-8") if l.strip()]
                 if a.formulary else None)
    if not a.no_notes:
        sc.ollama_ready(a.model)

    dialogues, turn_ref, turn_mixed, gold_en, is_aside = ed.load_script(a.script, a.max)
    audio, segs = ed.build_audio(dialogues, a.audio_cache, is_aside)       # TTS (may need internet) happens here
    flat = [(d, t) for d in dialogues for t in d["turns"]]
    for s, (d, t) in zip(segs, flat):
        s.update(tier=d["tier"], dlg=d["id"], ref=turn_ref(t), gloss=t["gloss"],
                 lang="en" if {p[0] for p in t["pieces"]} == {"en"} else "ta")
    audio_s = len(audio) / sc.SR
    groups = [tuple(g) for d in dialogues for g in d["terms"]]
    groups = list(dict.fromkeys(groups))
    cfg = sc.Config(shortlist=("en", "ta"), engine="indic", translate=True, ollama_model=a.model)
    report, asr_rows, tr_rows = {}, [], []

    from sentence_transformers import SentenceTransformer
    import jiwer
    import sacrebleu
    emb = SentenceTransformer("BAAI/bge-small-en-v1.5")

    runners = {"jivi": ("ta", sc.run_jivi, "jivi"), "indic": ("ta", sc.run_indic, "indic"),
               "whisper_en": ("en", sc.run_whisper_en, "whisper_en"), "parrotlet": ("en", sc.run_parrotlet, "parrotlet")}

    with NetWatch() as net:
        # ---------------- 1. each speech-to-text model on identical turns (true language given)
        for name in engines:
            lang, fn, key = runners[name]
            idx = [i for i, s in enumerate(segs) if s["lang"] == lang]
            work = [dict(s) for s in segs]
            row = {"model": name, "lang": lang, "turns": len(idx)}
            try:
                t0 = time.perf_counter()
                fn(audio, work, idx[:1], cfg)                                  # first call loads + caches the model
                row["load_s"] = time.perf_counter() - t0
                dt, tmem, cmem = timed(fn, audio, work, idx, cfg)
                speech = sum(work[i]["end"] - work[i]["start"] for i in idx)
                row.update(infer_s=dt, rtf=dt / speech, torch_mb=tmem, card_mb=cmem)
            except Exception as e:
                row["error"] = str(e)[:200]
                asr_rows.append(row)
                unload(key)
                continue
            sc.normalize_code_mix([work[i] for i in idx], cfg)                 # English words back in Latin script
            refs, hyps, items, pairs = [], [], [], []
            for i in idx:
                s = work[i]
                r = ed._clean(ed.numerize(s["ref"])) if s["tier"][:2] != "T1" else ed._clean(s["ref"])
                h = clean_hyp(s)
                h = ed._clean(ed.numerize(h)) if s["tier"][:2] != "T1" else ed._clean(h)
                if formulary and lang == "en":
                    h = apply_formulary(h, formulary)
                refs.append(r), hyps.append(h)
            for d in dialogues:
                ii = [i for i in idx if work[i]["dlg"] == d["id"]]
                if ii:
                    items.append((" ".join(work[i]["ref"] for i in ii),
                                  " ".join(clean_hyp(work[i]) for i in ii), d["terms"]))
                    pairs.append((items[-1][0], items[-1][1]))
            wer, cer = jiwer.wer(refs, hyps), jiwer.cer(refs, hyps)
            exact = sum(r == h for r, h in zip(refs, hyps)) / len(refs)
            errs = []
            ent = prf(*entity_counts(items, groups, errs))
            num = prf(*number_counts(pairs))
            row["ent_errors"] = {f"{k} {t}": n for (k, t), n in Counter(errs).items()}
            row.update(wer=wer, cer=cer, word_acc=max(0.0, 1 - wer), char_acc=max(0.0, 1 - cer), exact=exact,
                       ent_p=ent[0], ent_r=ent[1], ent_f=ent[2], num_p=num[0], num_r=num[1])
            by_tier = {}
            for i, r, h in zip(idx, refs, hyps):
                by_tier.setdefault(work[i]["tier"], ([], []))
                by_tier[work[i]["tier"]][0].append(r), by_tier[work[i]["tier"]][1].append(h)
            row["tiers"] = {t: (jiwer.wer(*v), jiwer.cer(*v), len(v[0])) for t, v in sorted(by_tier.items())}
            asr_rows.append(row)

            # ---------------- 2. IndicTrans2 on this model's Tamil output (end to end)
            if lang == "ta":
                tw = [work[i] for i in idx]
                dt, tmem, cmem = timed(sc.translate_to_english, tw[:1], cfg)   # load + warm
                dt, tmem, cmem = timed(sc.translate_to_english, tw, cfg)
                tr_rows.append(score_translation(f"IndicTrans2 after {name}", tw, dialogues, groups, dt, tmem, cmem,
                                                 emb, sacrebleu, formulary))
            unload(key)

        # IndicTrans2 alone: perfect Tamil text in, so only translation errors are counted
        tam = [dict(s) for s in segs if s["lang"] == "ta"]
        for s in tam:
            s["text"] = s["text_norm"] = s["ref"]
        sc.translate_to_english(tam[:1], cfg)
        dt, tmem, cmem = timed(sc.translate_to_english, tam, cfg)
        tr_rows.append(score_translation("IndicTrans2 on perfect text", tam, dialogues, groups, dt, tmem, cmem,
                                         emb, sacrebleu, formulary))
        unload("indictrans")

        # ---------------- 3. whole pipeline: speed, GPU memory, note time (models stay loaded, as in the API)
        full = [dict(s) for s in segs]
        for s in full:
            s.pop("lang", None)
        pipe = {"ollama_resident_mb": ollama_vram_mb()}
        with GpuSampler() as g:
            t0 = time.perf_counter()
            sc.diarize(audio, cfg)
            pipe["diarization"] = time.perf_counter() - t0
            sc.process_segments(audio, [dict(s) for s in full], cfg)           # cold: loads every model
            sc.reset_timings()
            t0 = time.perf_counter()
            done, _ = sc.process_segments(audio, full, cfg)                    # warm: what a real job costs
            pipe["segments_to_english"] = time.perf_counter() - t0
            pipe["stages"] = sc.get_timings()
            if not a.no_notes:
                t0 = time.perf_counter()
                for d in dialogues:
                    sc.notes_ollama(sc.english_text([s for s in done if s["dlg"] == d["id"]]), model=a.model)
                pipe["notes"] = time.perf_counter() - t0
        pipe["card_peak_mb"], pipe["card_base_mb"] = g.peak, g.base
        pipe["total_s"] = pipe["diarization"] + pipe["segments_to_english"] + pipe.get("notes", 0.0)
        pipe["rtf"] = pipe["total_s"] / audio_s
        pipe["rtf_no_notes"] = (pipe["diarization"] + pipe["segments_to_english"]) / audio_s

    # ---------------- 4. review and edit time from real approvals
    reviews = []
    for p in glob.glob(os.path.join(a.api_data, "*", "job.json")):
        try:
            j = json.load(open(p, encoding="utf-8"))
            if j.get("approval") and j.get("finished_at"):
                dt = (datetime.fromisoformat(j["approval"]["approved_at"]) -
                      datetime.fromisoformat(j["finished_at"])).total_seconds()
                draft = (j.get("result") or {}).get("draft_note") or ""
                kept = difflib.SequenceMatcher(None, draft, j["approval"]["final_note"]).ratio()
                reviews.append((dt, kept))
        except Exception:
            continue

    write_report(a, asr_rows, tr_rows, pipe, reviews, net.remote, audio_s, len(segs), bool(formulary))


def score_translation(label, tw, dialogues, groups, dt, tmem, cmem, emb, sacrebleu, formulary):
    hyp = [(s.get("english") or "") for s in tw]
    if formulary:
        hyp = [apply_formulary(h, formulary) for h in hyp]
    gl = [s["gloss"] for s in tw]
    bleu, chrf = sacrebleu.corpus_bleu(hyp, [gl]).score, sacrebleu.corpus_chrf(hyp, [gl]).score
    sim = float((emb.encode(hyp, normalize_embeddings=True) * emb.encode(gl, normalize_embeddings=True)).sum(1).mean())
    items, pairs = [], []
    for d in dialogues:
        ii = [k for k, s in enumerate(tw) if s["dlg"] == d["id"]]
        if ii:
            items.append((" ".join(tw[k]["ref"] for k in ii) + " " + " ".join(tw[k]["gloss"] for k in ii),
                          " ".join(hyp[k] for k in ii), d["terms"]))
            pairs.append((" ".join(tw[k]["gloss"] for k in ii), " ".join(hyp[k] for k in ii)))
    ent, num = prf(*entity_counts(items, groups)), prf(*number_counts(pairs))
    speech = sum(s["end"] - s["start"] for s in tw)
    return {"label": label, "turns": len(tw), "bleu": bleu, "chrf": chrf, "meaning": sim, "ent_p": ent[0],
            "ent_r": ent[1], "ent_f": ent[2], "num_p": num[0], "num_r": num[1], "rtf": dt / speech,
            "torch_mb": tmem, "card_mb": cmem}


def verdict(ok):
    return "NOT MEASURED" if ok is None else ("PASS" if ok else "FAIL")


def write_report(a, asr_rows, tr_rows, pipe, reviews, remote, audio_s, n_turns, has_formulary):
    best_tr = max((r for r in tr_rows if "after" in r["label"]), key=lambda r: r["ent_r"] or 0, default=None)
    ent_r = best_tr["ent_r"] if best_tr else None
    clin = None if (not has_formulary or ent_r is None) else ent_r >= 1.0
    # The card is shared with Windows apps (browser, Teams ...). Count only what this system adds: growth over the
    # idle baseline, plus whatever Ollama already held at the start (it is inside that baseline).
    peak = pipe["card_peak_mb"] - pipe["card_base_mb"] + pipe["ollama_resident_mb"]
    ok_net = not remote and os.environ.get("HF_HUB_OFFLINE") == "1"
    med = statistics.median(r[0] for r in reviews) if len(reviews) >= MIN_REVIEWS else None
    L = ["# Feasibility metrics", f"{n_turns} synthetic turns, {audio_s:.0f} s of audio. Synthetic speech: compare models, "
         "do not read these as real-clinic accuracy.", "",
         "| Pillar | Metric | Target | Result | Verdict |", "|---|---|---|---|---|",
         f"| Technical | Real-time factor (diarization + speech-to-text + translation" +
         ("" if a.no_notes else " + note") + f") | < {TARGET_RTF} | {pipe['rtf']:.3f} "
         f"(without note: {pipe['rtf_no_notes']:.3f}) | {verdict(pipe['rtf'] < TARGET_RTF)} |",
         f"| Technical | Peak GPU memory added by this system" + ("" if not a.no_notes else " (note model not included)") +
         f" | < {TARGET_VRAM_MB / 1024:.0f} GB | {peak / 1024:.1f} GB (card peak {pipe['card_peak_mb'] / 1024:.1f} GB, "
         f"other apps already using {pipe['card_base_mb'] / 1024:.1f} GB) | {verdict(peak < TARGET_VRAM_MB)} |",
         f"| Clinical | Drug / dose / symptom recall after translation, formulary applied | 100% | "
         f"{fmt(ent_r)} (best path) | {verdict(clin)}" + ("" if has_formulary else " (give --formulary)") + " |",
         f"| Operational | Median review-and-edit time | < {TARGET_REVIEW_S:.0f} s | " +
         (f"{med:.0f} s over {len(reviews)} notes" if med is not None else f"{len(reviews)} approved notes, need {MIN_REVIEWS}") +
         f" | {verdict(None if med is None else med < TARGET_REVIEW_S)} |",
         f"| Legal | Data boundary | 100% local | offline flags {'on' if os.environ.get('HF_HUB_OFFLINE') == '1' else 'OFF'}; "
         f"external connections: {', '.join(sorted(remote)) or 'none seen'} | {verdict(ok_net)} |", "",
         "## Speech-to-text, per model (true language given, so only recognition is scored)",
         "| Model | Turns | WER | CER | Word acc | Char acc | Exact turns | Entity P | Entity R | Entity F1 | Number P | Number R "
         "| RTF (inference) | Load s | Torch MB | Card MB |", "|" + "---|" * 16]
    for r in asr_rows:
        if "error" in r:
            L.append(f"| {r['model']} | {r['turns']} | unavailable: {r['error']} |" + " |" * 13)
            continue
        L.append(f"| {r['model']} | {r['turns']} | {fmt(r['wer'])} | {fmt(r['cer'])} | {fmt(r['word_acc'])} | "
                 f"{fmt(r['char_acc'])} | {fmt(r['exact'])} | {fmt(r['ent_p'])} | {fmt(r['ent_r'])} | {fmt(r['ent_f'])} | "
                 f"{fmt(r['num_p'])} | {fmt(r['num_r'])} | {r['rtf']:.3f} | {r['load_s']:.1f} | {r['torch_mb']:.0f} | "
                 f"{r['card_mb']:.0f} |")
    L += ["", "WER/CER by tier (T1 pure Tamil, T2 pure English, T3/T4 mixed after English-word recovery):"]
    for r in asr_rows:
        if "tiers" in r:
            L.append(f"- {r['model']}: " + "; ".join(f"{t[:2]} WER {fmt(w)} CER {fmt(c)} (n={n})"
                                                     for t, (w, c, n) in r["tiers"].items()))
    for r in asr_rows:
        if r.get("ent_errors"):
            L.append(f"- terms wrong or missing, {r['model']} (FP = a term that was not said, FN = a term that was lost): "
                     + ", ".join(f"{k} x{n}" for k, n in r["ent_errors"].items()))
    L += ["", "## IndicTrans2 (Tamil to English; references are the English meaning of each turn)",
          "| Input | Turns | chrF | BLEU | Meaning match | Entity P | Entity R | Entity F1 | Number P | Number R | RTF | Card MB |",
          "|" + "---|" * 12]
    for r in tr_rows:
        L.append(f"| {r['label']} | {r['turns']} | {r['chrf']:.1f} | {r['bleu']:.1f} | {r['meaning']:.2f} | {fmt(r['ent_p'])} | "
                 f"{fmt(r['ent_r'])} | {fmt(r['ent_f'])} | {fmt(r['num_p'])} | {fmt(r['num_r'])} | {r['rtf']:.3f} | {r['card_mb']:.0f} |")
    L += ["", "## Whole pipeline (warm models, as the API runs them)",
          f"- diarization {pipe['diarization']:.1f} s; speech-to-text + translation {pipe['segments_to_english']:.1f} s"
          + (f"; note generation {pipe['notes']:.1f} s" if "notes" in pipe else "")
          + f"; audio {audio_s:.0f} s (includes 0.8 s gaps between turns)",
          f"- stages: {pipe['stages']}"]
    if reviews:
        L += ["", "## Review and edit", f"- {len(reviews)} approved notes; median time from note ready to approval "
              f"{statistics.median(r[0] for r in reviews):.0f} s (includes any idle time); median share of the draft kept "
              f"{100 * statistics.median(r[1] for r in reviews):.0f}%"]
    L += ["", "## How to read this",
          "- Entity P/R: drug, dose, symptom and number terms from test_dialogues.py (substring/word match, a small lexicon). "
          "Precision drops when a wrong term appears (for example 560 for 650). Recall drops when a term is lost.",
          "- 100% entity recall on this small synthetic set is not evidence of clinical safety; it needs real recordings "
          "and a larger sample, and drug names should be checked against the clinic formulary before they are trusted.",
          "- Accuracy = 1 - error rate, floored at 0. WER/CER are corpus-level (all turns pooled).",
          "- Review time here is note-ready to approval and includes idle time; log it in the client for a precise figure."]
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "metrics_report.md"), "w", encoding="utf-8").write("\n".join(L))
    json.dump({"asr": asr_rows, "translation": tr_rows, "pipeline": pipe, "reviews": reviews,
               "external_connections": sorted(remote)}, open(os.path.join(a.out, "metrics_report.json"), "w",
                                                              encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print("\n".join(L) + f"\n\nSaved {a.out}/metrics_report.md and metrics_report.json")


if __name__ == "__main__":
    main()
