"""
Evaluate the scribe on scripted Tamil / English / mixed dialogues.

  1. Reads your dialogue script (default test_dialogues.py: the DIALOGUES block you pasted).
  2. Makes audio with free Edge TTS voices (cached in eval_audio/), with the true speaker role for every turn.
  3. Runs the pipeline from the known turn boundaries (no diarization, so only ASR, language detection,
     translation, glossary and notes are measured).
  4. Scores: WER/CER (pure Tamil, pure English turns), drug/dose/number survival, translation similarity to the
     reference meaning, and the SOAP-note checks (must / must_not) on BOTH the pipeline transcript and a perfect
     "oracle" transcript, so you can tell ASR/translation errors apart from note-writing errors.

Synthetic TTS audio is much cleaner than a real clinic and the voice changes inside mixed turns, so treat the scores
as a regression test and a comparison tool, not as real-world accuracy.

Usage:
  python eval_dialogues.py --max 3                          quick run on the first 3 dialogues
  python eval_dialogues.py --notes ollama                   full run incl. note checks (Ollama + qwen2.5:7b)
  python eval_dialogues.py --lid oracle                     give the true language (isolates ASR from language ID)
"""
import argparse
import asyncio
import hashlib
import json
import os
import re
from collections import Counter, defaultdict

import numpy as np

import code_mix
import speakers
from scribe_core import SR, Config, english_text, load_audio, notes_hf, notes_ollama, ollama_ready, process_segments

VOICES = {("Doctor", "en"): "en-IN-PrabhatNeural", ("Doctor", "ta"): "ta-IN-ValluvarNeural",
          ("Patient", "en"): "en-IN-NeerjaNeural", ("Patient", "ta"): "ta-IN-PallaviNeural",
          ("Third party", "en"): "en-US-JennyNeural", ("Third party", "ta"): "ta-LK-SaranyaNeural"}


def voice(role, lang):
    """Third speaker falls back to the patient's voice: roles here come from the script, not from audio."""
    return VOICES.get((role, lang)) or VOICES[("Patient", lang)]


# ------------------------------------------------------------------ data + audio
def load_script(path, max_dialogues):
    ns = {"Counter": Counter, "MAX_DIALOGUES": max_dialogues}      # names the pasted script expects
    with open(path, encoding="utf-8") as fh:
        exec(fh.read(), ns)
    return (ns["DIALOGUES"], ns["turn_ref"], ns["turn_mixed"], ns["gold_en"],
            ns.get("is_aside", lambda t: False))


async def _tts(jobs):
    import edge_tts
    sem = asyncio.Semaphore(4)

    async def one(voice, text, path):
        async with sem:
            err = None
            for k in range(3):
                try:
                    await edge_tts.Communicate(text, voice).save(path)
                    return
                except Exception as e:
                    err = e
                    await asyncio.sleep(1 + k)
            raise RuntimeError(f"Text-to-speech failed ({voice}): {err}. Edge TTS needs internet access.")
    await asyncio.gather(*[one(*j) for j in jobs if not os.path.exists(j[2])])


def build_audio(dialogues, folder, is_aside=lambda t: False):
    os.makedirs(folder, exist_ok=True)
    plan, jobs = [], []
    for d in dialogues:
        for t in d["turns"]:
            paths = []
            for lang, text in t["pieces"]:
                v = voice(t["role"], lang)
                p = os.path.join(folder, hashlib.md5(f"{v}|{text}".encode("utf-8")).hexdigest() + ".mp3")
                jobs.append((v, text, p))
                paths.append(p)
            plan.append((d["id"], t, paths))
    print(f"Generating speech for {len(jobs)} phrases (cached in {folder}/) ...")
    asyncio.run(_tts(jobs))
    gap_piece, gap_turn = np.zeros(int(0.15 * SR), np.float32), np.zeros(int(0.8 * SR), np.float32)
    chunks, segs, pos = [], [], 0
    for did, t, paths in plan:
        parts = []
        for p in paths:
            parts += [load_audio(p), gap_piece]
        wav = np.concatenate(parts[:-1])
        start = pos / SR
        chunks.append(wav)
        pos += len(wav)
        segs.append({"start": start, "end": pos / SR, "spk": f"{did}:{t['role']}", "role": t["role"],
                     "dlg": did, "true_role": t["role"], "true_aside": bool(is_aside(t))})
        chunks.append(gap_turn)
        pos += len(gap_turn)
    return np.concatenate(chunks).astype(np.float32), segs


# ------------------------------------------------------------------ scoring helpers
def _clean(s):                      # strip punctuation only; Tamil vowel signs must stay
    return re.sub(r"\s+", " ", re.sub(r"[,.?!;:\"'()\-\u2013\u2014]", " ", s)).strip().casefold()



def numerize(text):
    """'six hundred and fifty milligrams' -> '650 milligrams' so numbers are compared fairly.

    Scoring always converts (guard off); the pipeline is more conservative. One implementation, in
    code_mix.py, so the two cannot drift apart.
    """
    return code_mix.numerize(text, guard=False)


def symptom_stems(path):
    """English symptom names from the glossary; a turn is flagged if its meaning mentions one that the English lost."""
    import csv
    stems = []
    if path and os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                for alt in row["english"].lower().split("/"):
                    alt = alt.strip()
                    stems.append((alt, alt if " " in alt else alt[:4]))
    return stems


def lost_symptoms(gloss, english, stems):
    g, e = gloss.lower(), english.lower()
    return sorted({name for name, st in stems if st in g and st not in e})

def found(alts, *texts):
    raw = " ".join(texts)
    blob = (raw + " " + numerize(raw)).casefold()

    def has(a):
        a = a.casefold()
        if a.replace(".", "").isdigit():              # a number must match whole: "50" is not in "500" or "1500"
            return re.search(rf"(?<![\d.]){re.escape(a)}(?![\d]|\.\d)", blob) is not None
        return a in blob
    return any(has(a) for a in alts)


def check_note(note, d):
    miss = [p for p in d["must"] if not re.search(p, note, re.I)]
    trap = [p for p in d["must_not"] if re.search(p, note, re.I)]
    return {"missing": miss, "hallucinated": trap, "pass": not miss and not trap}


def check_roles(segs):
    """Run the role/interruption logic on the true turn timings and score it against the script.

    The doctor is given (by appearance order) rather than guessed, so this measures only what
    speakers.py is meant to decide: who is the patient, and which turns are a walk-in's aside.
    """
    order, rows = [], []
    for s in sorted(segs, key=lambda x: x["start"]):
        if s["spk"] not in order:
            order.append(s["spk"])
    doc = next((i for i, spk in enumerate(order) if spk.endswith(":Doctor")), 0)
    probe = [{"start": s["start"], "end": s["end"], "spk": s["spk"]} for s in segs]
    speakers.assign_roles(probe, doctor=doc)
    for s, p in zip(segs, probe):
        s["aside"] = p["aside"]                       # what the pipeline would really exclude
        rows.append({"true_role": s["true_role"], "role": p["role"],
                     "true_aside": s["true_aside"], "aside": bool(p["aside"])})
    return rows


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default="test_dialogues.py")
    ap.add_argument("--max", type=int, default=None, help="only the first N dialogues")
    ap.add_argument("--engine", default="indic", choices=["indic", "auto", "parrotlet"])
    ap.add_argument("--lid", default="pipeline", choices=["pipeline", "oracle"],
                    help="pipeline = real language detection; oracle = true language given")
    ap.add_argument("--notes", default="none", choices=["none", "ollama", "hf"])
    ap.add_argument("--model", default="qwen2.5:7b", help="Ollama model for the notes, e.g. llama3.1:8b (see: ollama list)")
    ap.add_argument("--no-glossary", action="store_true")
    ap.add_argument("--post-edit", action="store_true",
                    help="also run the LLM post-edit (needs Ollama) and report raw vs edited meaning match")
    ap.add_argument("--reuse", action="store_true",
                    help="reuse the saved speech-to-text + translation results from the last run (skips the slow part)")
    ap.add_argument("--audio-cache", default="eval_audio")
    ap.add_argument("--out", default="eval_output")
    a = ap.parse_args()

    if a.notes == "ollama" or a.post_edit:
        ollama_ready(a.model)                     # fail before the slow steps if Ollama is not ready
    dialogues, turn_ref, turn_mixed, gold_en, is_aside = load_script(a.script, a.max)
    audio, segs = build_audio(dialogues, a.audio_cache, is_aside)

    role_rows = []
    for d in dialogues:                            # per dialogue: each one is its own consultation
        role_rows += check_roles([s for s in segs if s["dlg"] == d["id"]])

    flat = [(d, t) for d in dialogues for t in d["turns"]]
    if a.lid == "oracle":
        for s, (d, t) in zip(segs, flat):
            langs = {p[0] for p in t["pieces"]}
            s["lang"] = "en" if langs == {"en"} else "ta"

    cfg = Config(hf_token=os.environ.get("HF_TOKEN"), shortlist=("en", "ta"), engine=a.engine, translate=True,
                 glossary_path=None if a.no_glossary else Config.glossary_path, ollama_model=a.model,
                 post_edit=a.post_edit)
    cache = os.path.join(a.out, "segments_cache.json")
    # What the cached results depend on: the script, the audio, the options and every setting that changes the pipeline.
    # --reuse is allowed only when this matches, so a cache from other settings is never presented as this run's.
    keys = ("SOUTH_ASR", "LID_MODEL", "LID_EN_MIN_CONF", "LID_MIN_SECONDS", "INDICTRANS_REPO", "TRANSLATE_BEAMS",
            "WHISPER_EN_MODEL", "ASR_DROPOUT_GUARD", "VAD_TRIM", "OLLAMA_MODEL")
    fp = hashlib.sha256(json.dumps({
        "script": hashlib.sha256(open(a.script, "rb").read()).hexdigest(), "max": a.max, "engine": a.engine,
        "lid": a.lid, "glossary": not a.no_glossary, "post_edit": a.post_edit, "model": a.model,
        "env": {k: os.environ.get(k) for k in keys}}, sort_keys=True).encode()).hexdigest()
    saved = None
    if a.reuse and os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            blob = json.load(fh)
        saved = blob["segs"] if isinstance(blob, dict) and blob.get("fingerprint") == fp else None
        if saved is None or len(saved) != len(segs):
            print("Saved results were made with a different script or settings (or an older cache format); "
                  "running the pipeline again.")
            saved = None
    if saved:
        keep = ("start", "end", "spk", "role", "dlg", "true_role", "true_aside", "aside")
        for s, x in zip(segs, saved):
            s.update({k: v for k, v in x.items() if k not in keep})
        print(f"Reusing saved speech-to-text and translation results from {cache}")
    else:
        process_segments(audio, segs, cfg)      # models load once for the whole test set
        os.makedirs(a.out, exist_ok=True)
        with open(cache, "w", encoding="utf-8") as fh:
            json.dump({"fingerprint": fp, "segs": segs}, fh, ensure_ascii=False, default=str)

    # translation similarity (meaning) with a small embedding model
    from sentence_transformers import SentenceTransformer
    emb = SentenceTransformer("BAAI/bge-small-en-v1.5")
    hyp_en = [(s.get("english") or s.get("text") or "") for s in segs]
    gl = [t["gloss"] for _, t in flat]
    ea, eb = emb.encode(hyp_en, normalize_embeddings=True), emb.encode(gl, normalize_embeddings=True)
    sims = (ea * eb).sum(1)
    pe_lines = []
    if a.post_edit:
        # raw IndicTrans2 English vs the edit (the raw text where the edit was rejected or skipped)
        ed_en = [(s["english_edited"] if s.get("edit_status") == "accepted" else hyp_en[i]) for i, s in enumerate(segs)]
        sims_ed = (emb.encode(ed_en, normalize_embeddings=True) * eb).sum(1)
        st = Counter(s.get("edit_status") for s in segs)
        why = Counter(s.get("edit_reason") for s in segs if s.get("edit_status") == "rejected")
        pe_lines = ["", "## LLM post-edit (opt-in)",
                    f"- turns: accepted={st['accepted']} rejected={st['rejected']} skipped={st['skipped']}",
                    f"- rejection reasons: {dict(why) or 'none'}",
                    f"- meaning match, raw: {float(np.mean(sims)):.3f}   with accepted edits: {float(np.mean(sims_ed)):.3f}",
                    f"- turns where the edit lowered the match by > 0.05: {int(((sims - sims_ed) > 0.05).sum())}",
                    f"- turns where IndicTrans2 may have lost a negation: {sum(bool(s.get('negation_review')) for s in segs)}"]

    import jiwer
    stems = symptom_stems(Config.glossary_path)
    turns = []
    for i, (s, (d, t)) in enumerate(zip(segs, flat)):
        ref, hyp = turn_ref(t), s.get("text", "")
        row = {"dialogue": d["id"], "tier": d["tier"], "role": t["role"], "mixed": turn_mixed(t),
               "ref": ref, "asr": hyp, "asr_norm": s.get("text_norm", ""), "english": hyp_en[i],
               "gloss": t["gloss"], "lang": s.get("lang"), "lang_conf": s.get("lang_conf"),
               "sim": float(sims[i]), "aside": bool(s.get("aside")),
               "code_mix": s.get("code_mix") or [], "unresolved": s.get("code_mix_unresolved") or [],
               "missing_from_english": s.get("translation_review") or [],
               "lost_symptoms": lost_symptoms(t["gloss"], hyp_en[i], stems)}
        if d["tier"].startswith(("T1", "T2")):
            r, h = (_clean(numerize(ref)), _clean(numerize(hyp))) if d["tier"].startswith("T2") else (_clean(ref), _clean(hyp))
            row["wer"], row["cer"] = float(jiwer.wer(r, h)), float(jiwer.cer(r, h))
        turns.append(row)

    by_d = defaultdict(list)
    for row in turns:
        by_d[row["dialogue"]].append(row)

    results, backend = [], {"ollama": lambda t: notes_ollama(t, model=a.model), "hf": notes_hf}.get(a.notes)
    for d in dialogues:
        rows = by_d[d["id"]]
        # terms are checked on the record this dialogue produces, so a walk-in's turns do not count
        rows_rec = [r for r in rows if not r["aside"]]
        asr_blob = " ".join(r["asr"] for r in rows_rec)
        norm_blob = " ".join(r["asr_norm"] or r["asr"] for r in rows_rec)
        en_blob = " ".join(r["english"] for r in rows_rec)
        terms = [{"alts": alts, "in_asr": found(alts, asr_blob),
                  "in_norm": found(alts, norm_blob), "in_english": found(alts, norm_blob, en_blob)}
                 for alts in d["terms"]]
        res = {"id": d["id"], "tier": d["tier"], "terms": terms}
        if backend:
            dseg = [s for s in segs if s["dlg"] == d["id"]]
            print(f"Writing notes for {d['id']} ...")
            res["pipeline_note"], res["oracle_note"] = backend(english_text(dseg)), backend(gold_en(d))
            res["pipeline_check"], res["oracle_check"] = check_note(res["pipeline_note"], d), check_note(res["oracle_note"], d)
        results.append(res)

    # ------------------------------------------------------------------ report
    tiers = sorted({d["tier"] for d in dialogues})
    lines = ["# Evaluation report", f"engine={a.engine}  lid={a.lid}  notes={a.notes} ({a.model})  "
             f"glossary={'off' if a.no_glossary else 'on'}  code-mix recovery=on", "",
             "| Tier | Turns | WER | CER | Meaning match (avg) | Turns < 0.90 | Turns with a symptom word lost | Terms in raw ASR | Terms after code-mix fix | Terms after translation |"
             + (" Note passes (pipeline) | Note passes (oracle) | Hallucination traps hit |" if backend else ""),
             "|---|---|---|---|---|---|---|---|---|---|" + ("---|---|---|" if backend else "")]
    for tier in tiers:
        tr = [r for r in turns if r["tier"] == tier]
        rs = [x for x in results if x["tier"] == tier]
        w = [r["wer"] for r in tr if "wer" in r]
        c = [r["cer"] for r in tr if "cer" in r]
        nt = sum(len(x["terms"]) for x in rs)
        row = (f"| {tier} | {len(tr)} | {np.mean(w):.2f} | {np.mean(c):.2f} |" if w else f"| {tier} | {len(tr)} | n/a | n/a |")
        row += (f" {np.mean([r['sim'] for r in tr]):.2f} | {sum(r['sim'] < 0.90 for r in tr)} | {sum(bool(r['lost_symptoms']) for r in tr)} |"
                f" {pct(sum(tt['in_asr'] for x in rs for tt in x['terms']), nt)} |"
                f" {pct(sum(tt['in_norm'] for x in rs for tt in x['terms']), nt)} |"
                f" {pct(sum(tt['in_english'] for x in rs for tt in x['terms']), nt)} |")
        if backend:
            traps = sum(len(x["pipeline_check"]["hallucinated"]) for x in rs)
            row += (f" {pct(sum(x['pipeline_check']['pass'] for x in rs), len(rs))} |"
                    f" {pct(sum(x['oracle_check']['pass'] for x in rs), len(rs))} | {traps} |")
        lines.append(row)

    n_role = sum(r["true_role"] == r["role"] for r in role_rows)
    true_as = [r for r in role_rows if r["true_aside"]]
    false_as = [r for r in role_rows if not r["true_aside"]]
    lines += ["", "## Who was in the room (speakers.py, run on the true turn timings)",
              f"- roles correct: {n_role}/{len(role_rows)} turns  ({pct(n_role, len(role_rows))})",
              f"- walk-in turns correctly kept out of the record: {sum(r['aside'] for r in true_as)}"
              f"/{len(true_as)}",
              f"- patient turns wrongly excluded as a walk-in: {sum(r['aside'] for r in false_as)}"
              f"/{len(false_as)}",
              "  A wrongly excluded turn is the dangerous error here: it silently removes the "
              "patient's own words from the note. Read the T5 dialogue output if this is not 0."]

    lines += pe_lines
    lines += ["", "## Per dialogue"]
    for x in results:
        miss_terms = [t["alts"][0] for t in x["terms"] if not t["in_english"]]
        line = f"- **{x['id']}**: terms lost: {miss_terms or 'none'}"
        if backend:
            pc, oc = x["pipeline_check"], x["oracle_check"]
            line += (f" | note (pipeline): {'PASS' if pc['pass'] else 'FAIL'} missing={pc['missing']} traps={pc['hallucinated']}"
                     f" | note (oracle): {'PASS' if oc['pass'] else 'FAIL'} missing={oc['missing']} traps={oc['hallucinated']}")
        lines.append(line)

    lines += ["", "## Turns to review (meaning match < 0.90 or a symptom word lost). Read these yourself: the scores cannot see every error."]
    flagged = [r for r in turns if r["sim"] < 0.90 or r["lost_symptoms"]]
    for r in sorted(flagged, key=lambda r: r["sim"]):
        lines += [f"- {r['dialogue']} {r['role']} (lang={r['lang']}, sim={r['sim']:.2f}, symptom words lost={r['lost_symptoms'] or 'none'})"
                  + ("  [interruption: not in the note]" if r["aside"] else ""),
                  f"  - reference : {r['ref']}", f"  - ASR       : {r['asr']}"]
        if r["asr_norm"] and r["asr_norm"] != r["asr"]:
            lines.append(f"  - code-mix  : {r['asr_norm']}")
        if r["unresolved"]:
            lines.append(f"  - UNCLEAR   : {' '.join(r['unresolved'])}  (English the recogniser lost)")
        lines += [f"  - English   : {r['english']}", f"  - meaning   : {r['gloss']}"]
        if r["missing_from_english"]:
            lines.append(f"  - dropped   : {', '.join(r['missing_from_english'])}")
    os.makedirs(a.out, exist_ok=True)
    text = "\n".join(lines)
    open(os.path.join(a.out, "eval_report.md"), "w", encoding="utf-8").write(text)
    json.dump({"turns": turns, "dialogues": results, "roles": role_rows},
              open(os.path.join(a.out, "eval_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1, default=str)
    print("\n" + text + f"\n\nSaved {a.out}/eval_report.md and eval_report.json")


if __name__ == "__main__":
    main()
