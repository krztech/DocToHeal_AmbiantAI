"""
Guideline-grounded decision support for the TREATING DOCTOR (never shown to the patient, never auto-saved).

How it works (retrieval-augmented generation):
  1. build_index.py reads ICMR Standard Treatment Workflow PDFs you downloaded and builds a small local search index.
  2. suggest() summarises the consultation, retrieves the most relevant ICMR pages, and asks a local LLM to propose
     conditions to consider, investigations and guideline-listed treatments, citing the retrieved pages [S1], [S2]...
  3. The output always lists the source excerpts so the doctor can verify every statement.

Not a diagnosis or prescription. Not tested end-to-end by the author. Needs clinical, legal and regulatory review.
"""
import json
import os
import re

import numpy as np

EMB_MODEL = "BAAI/bge-small-en-v1.5"   # small English embedding model (MIT)
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

HEADER = (
    "# DECISION SUPPORT FOR THE TREATING DOCTOR ONLY\n"
    "Built from an automatic transcript that may contain errors. Check it against what was actually said.\n\n"
    "Not a diagnosis or a prescription. Suggestions come from retrieved ICMR text plus an AI model and may be "
    "wrong, incomplete or outdated. Verify every item against the source excerpt and clinical judgement. "
    "Check allergies, age, pregnancy, kidney/liver function, interactions and the local formulary.\n\n"
)

ASSIST_PROMPT = """You assist a licensed doctor. Use ONLY the consultation summary, the transcript and the numbered
guideline excerpts below (ICMR Standard Treatment Workflows).

Write these sections in English:
1. Conditions to consider: up to 3, with the symptoms from the transcript that support each. Cite excerpts like [S2] where they support it.
2. Red flags or questions the doctor may still want to ask or check.
3. Investigations listed in the excerpts for these conditions (cite).
4. Treatment options listed in the excerpts: drug, dose, duration EXACTLY as written in the excerpt, with the citation.
5. Non-drug advice, self-care and follow-up listed in the excerpts (cite).
6. Cautions: allergies, age, pregnancy or other factors mentioned in the transcript that affect the options.

Strict rules:
- Every investigation or treatment line MUST end with a citation like [S3]. If the excerpts do not cover a condition, write "No guideline support found in the retrieved excerpts" and do not use outside knowledge for drugs or doses.
- Never invent doses. Copy them from the excerpt. If unsure, say "see excerpt".
- Do not state a diagnosis as certain. Use wording such as "consider".
- Items marked [glossary: ...] come from a symptom word list; "?" means a possible mis-heard word. Treat as unverified.

CONSULTATION SUMMARY:
{summary}

TRANSCRIPT (English):
{transcript}

GUIDELINE EXCERPTS:
{sources}
"""


# ---------------------------------------------------------------- index
def _chunks_from_pdf(path):
    from pypdf import PdfReader
    reader = PdfReader(path)
    chunks, text_pages = [], 0
    for i, page in enumerate(reader.pages, start=1):
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r"\n{2,}", "\n", t).strip()
        if len(t) < 40:
            continue
        text_pages += 1
        for j in range(0, len(t), 1400):          # 1600-char pieces with 200-char overlap
            chunks.append({"file": os.path.basename(path), "page": i, "text": t[j:j + 1600]})
    return chunks, len(reader.pages), text_pages


def build_index(pdf_dir, index_dir):
    from sentence_transformers import SentenceTransformer
    chunks = []
    pdfs = sorted(f for f in os.listdir(pdf_dir) if f.lower().endswith(".pdf"))
    if not pdfs:
        raise SystemExit(f"No PDF files found in {pdf_dir}. Download the ICMR STW PDFs there first (see README).")
    for f in pdfs:
        c, pages, text_pages = _chunks_from_pdf(os.path.join(pdf_dir, f))
        print(f"{f}: {text_pages}/{pages} pages with text, {len(c)} chunks")
        if text_pages < 0.5 * pages:
            print("  WARNING: many pages have no extractable text (flowchart images or scans). "
                  "Run OCR on this file first (for example with ocrmypdf) or its content will be missing.")
        chunks += c
    if not chunks:
        raise SystemExit("No text could be extracted from the PDFs.")
    model = SentenceTransformer(EMB_MODEL)
    emb = model.encode([c["text"] for c in chunks], batch_size=32, normalize_embeddings=True, show_progress_bar=True)
    os.makedirs(index_dir, exist_ok=True)
    np.save(os.path.join(index_dir, "emb.npy"), emb.astype("float32"))
    with open(os.path.join(index_dir, "chunks.json"), "w", encoding="utf-8") as fh:
        json.dump(chunks, fh, ensure_ascii=False)
    print(f"Index saved in {index_dir} ({len(chunks)} chunks).")


_cache = {}


def retrieve(query, index_dir, k=6):
    from sentence_transformers import SentenceTransformer
    if index_dir not in _cache:
        with open(os.path.join(index_dir, "chunks.json"), encoding="utf-8") as fh:
            _cache[index_dir] = (np.load(os.path.join(index_dir, "emb.npy")), json.load(fh))
    if "model" not in _cache:
        _cache["model"] = SentenceTransformer(EMB_MODEL)
    emb, chunks = _cache[index_dir]
    q = _cache["model"].encode([QUERY_PREFIX + query], normalize_embeddings=True)[0]
    scores = emb @ q
    return [dict(chunks[i], score=float(scores[i])) for i in np.argsort(-scores)[:k]]


def symptom_evidence(terms, index_dir, k=2):
    """ICMR excerpts for each symptom flagged by the glossary. Pure retrieval: no AI interpretation."""
    parts = []
    for t in terms:
        hits = retrieve(f"{t} clinical features investigations treatment drugs dose", index_dir, k)
        body = "\n\n".join(f"({h['file']}, page {h['page']}, match {h['score']:.2f})\n{h['text'][:900]}" for h in hits)
        parts.append(f"### {t}\n{body}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- suggestions
def _ollama(prompt, model):
    import requests
    r = requests.post("http://localhost:11434/api/chat", timeout=900, json={
        "model": model, "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 8192},      # long prompt: do not let Ollama truncate it
        "messages": [{"role": "user", "content": prompt}]})
    if r.status_code == 404:
        raise SystemExit(f"Ollama does not have the model '{model}'. Run:  ollama pull {model}   (check with: ollama list)")
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


_CITE = re.compile(r"\[S(\d+)\]")
_DOSE_IN_LINE = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ml|g|iu|units?|%|days?|weeks?|hours?|times)\b", re.I)


def verify_answer(answer, hits):
    """Check the model's answer against what was retrieved, in code (not by asking the model again).

    - a citation [S#] must point to an excerpt that exists
    - a line in sections 3 and 4 (investigations, treatments) must carry a citation
    - a dose or duration written in a line must appear in the excerpt(s) it cites
    Failing lines get an [UNVERIFIED: reason] tag; returns (annotated answer, list of problems).
    """
    texts = {i + 1: h["text"].lower().replace(",", "") for i, h in enumerate(hits)}
    out, problems, section = [], [], 0
    for line in answer.splitlines():
        m = re.match(r"\s*(?:#+\s*)?\**\s*([1-6])[.)]", line)
        if m:
            section = int(m.group(1))
        cites = [int(c) for c in _CITE.findall(line)]
        why = []
        bad = [c for c in cites if c not in texts]
        if bad:
            why.append("cites " + ", ".join(f"[S{c}]" for c in bad) + " which was not retrieved")
        body = line.strip().lstrip("-•*0123456789.) ").strip()
        if section in (3, 4) and len(body) > 25 and not cites and not re.search(r"no guideline support|see excerpt", body, re.I):
            why.append("no citation")
        if cites and not bad:
            src = " ".join(texts[c] for c in cites)
            for d in _DOSE_IN_LINE.findall(line):
                if re.sub(r"\s+", " ", d.lower()) not in re.sub(r"\s+", " ", src) and d.lower().replace(" ", "") not in src.replace(" ", ""):
                    why.append(f"'{d}' is not in the cited excerpt")
        if why:
            problems.append((line.strip()[:120], why))
            line = line + "   [UNVERIFIED: " + "; ".join(why) + "]"
        out.append(line)
    return "\n".join(out), problems


def suggest(transcript_en, index_dir, model="qwen2.5:7b", k=6, terms=None):
    if not os.path.exists(os.path.join(index_dir, "emb.npy")):
        raise SystemExit(f"No index found in {index_dir}. Run build_index.py first (see README).")
    text = transcript_en[:6000]
    cut_note = (f"NOTE: the transcript is {len(transcript_en)} characters; only the first 6000 were used for these "
                f"suggestions.\n\n") if len(transcript_en) > 6000 else ""
    if len(text.split()) < 25 or "[ASR error" in text or "[translation" in text:
        return (HEADER + "No suggestions generated: the English consultation text is too short or contains "
                "transcription/translation errors. Fix the transcript first; suggestions built on a poor "
                "transcript would be unreliable.\n")
    summary = _ollama(
        "Summarise in 2-3 lines the patient's presenting complaints, duration, age/sex/pregnancy if stated, "
        "relevant history and allergies. Use only facts from the transcript.\n\n" + text, model)
    terms = terms or []
    hits = retrieve(summary + ((" Symptoms: " + ", ".join(terms)) if terms else ""), index_dir, k)
    sources = "\n\n".join(f"[S{i + 1}] ({h['file']}, page {h['page']})\n{h['text']}" for i, h in enumerate(hits))
    answer = _ollama(ASSIST_PROMPT.format(summary=summary, transcript=text, sources=sources), model)
    answer, problems = verify_answer(answer, hits)
    if problems:
        answer = (f"**{len(problems)} line(s) below failed the automatic citation check (tagged [UNVERIFIED]). "
                  f"Do not rely on them without reading the source excerpt.**\n\n") + answer
    extra = ""
    if terms:
        extra = ("\n\n---\n## ICMR excerpts for symptoms flagged by the glossary (retrieval only; verify)\n"
                 + symptom_evidence(terms, index_dir))
    return (HEADER + cut_note + "## Consultation summary\n" + summary + "\n\n## Suggestions\n" + answer +
            "\n\n---\n## Source excerpts (verify before use)\n" + sources + extra + "\n")
