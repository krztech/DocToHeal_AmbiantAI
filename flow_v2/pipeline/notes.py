"""Stage 6: draft consultation note with Qwen3-30B-A3B through Ollama.

Ollama (not bitsandbytes) because the model has 30.5B parameters: even at 4 bits the weights are about 15-18 GB, more than
the 16 GB card, and Ollama can keep part of the layers in system RAM. Same prompt headings as the existing flow so the
two notes can be compared line by line.
"""
import requests

NOTE_PROMPT = """You are helping a doctor write a draft consultation note from the transcript of a doctor-patient conversation. The transcript comes from speech recognition, so some words may be wrong. It is written in Tamil, with English medical words and numbers kept in English letters, and some Hindi.

Write the note IN ENGLISH with these headings:
Chief complaint
History
Examination / vitals
Assessment
Plan and advice
Medicines

Use only what is in the transcript. Write "Not discussed" under a heading that was not covered. Keep the wording close to what was said. If a word, drug or number looks doubtful, keep it and add "(verify)". Never invent a dose, a number or a diagnosis that was not said.

"Patient" is the person being seen, "Companion" is someone answering for them, and "Doctor" is the doctor.

TRANSCRIPT:
"""
MAX_CHARS = 24000
URL = "http://localhost:11434"
LAST = {}      # Ollama's own timings of the last note call (seconds / token counts), read by the callers for the timing report


def _stats(j):
    ns = lambda k: round(j.get(k, 0) / 1e9, 3)
    LAST.clear()
    LAST.update(model_load_s=ns("load_duration"), prompt_tokens=j.get("prompt_eval_count", 0), prompt_eval_s=ns("prompt_eval_duration"),
                output_tokens=j.get("eval_count", 0), generate_s=ns("eval_duration"), total_s=ns("total_duration"),
                tokens_per_s=round(j.get("eval_count", 0) / max(1e-9, j.get("eval_duration", 0) / 1e9), 1))


def ready(model):
    """Fail fast, with the fix, if Ollama is not running or the model is not installed."""
    try:
        names = [m["name"] for m in requests.get(f"{URL}/api/tags", timeout=5).json().get("models", [])]
    except Exception:
        raise RuntimeError("Ollama is not running. Start the Ollama app (or `ollama serve`) and try again.")
    if model not in names:
        raise RuntimeError(f"Ollama does not have '{model}'. Run `ollama pull {model}` or set [notes] model in config.toml "
                           f"to one of: {names or 'none installed'}")


def unload(model):
    """Free the note model's GPU memory (keep_alive 0). Best effort: the speech models need the card before and after the note."""
    try:
        requests.post(f"{URL}/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
    except Exception:
        pass


def write_note(transcript, model, temperature=0.1, num_ctx=8192, num_predict=1500, keep_alive="30m"):
    # Qwen3 "thinks" first by default, which would use the token budget; the -instruct-2507 build has no thinking mode.
    extra = {"think": False} if model.lower().startswith("qwen3") and "instruct" not in model.lower() else {}
    r = requests.post(f"{URL}/api/chat", timeout=1800, json={
        **extra, "model": model, "stream": False, "keep_alive": keep_alive,
        "options": {"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict},
        "messages": [{"role": "user", "content": NOTE_PROMPT + transcript[:MAX_CHARS]}]})
    r.raise_for_status()
    _stats(r.json())
    note = r.json()["message"]["content"].strip()
    if len(transcript) > MAX_CHARS:
        note = f"**The transcript is longer than the {MAX_CHARS} characters the note writer reads; the note covers only its first part.**\n\n" + note
    return note


# ---------------------------------------------------------------------------------------------------------------- strict version
NOTE_PROMPT_STRICT = """You write a draft note for a doctor from the TRANSCRIPT of ONE consultation. The transcript comes from automatic speech recognition. It is mostly Tamil, with English medical words and some Hindi, and it contains mistakes.

RULES
1. Use ONLY what was said in the transcript. Add nothing from your own medical knowledge: no extra diagnoses, tests, medicines, doses, warnings, lifestyle advice, follow-up or explanations. If it was not said in the transcript, it is not in the note.
2. Give no advice or suggestions of your own. "Plan and advice" lists only what the doctor told the patient to do or avoid, as the doctor said it.
3. Copy every drug name, dose, number, measurement and duration exactly as it appears in the transcript. Never correct, complete or convert one from your own knowledge. If a drug name, number or measurement looks wrong or odd for its context (an impossible value, a name that is not a real drug, a sentence that makes no sense), copy it as written and add "(verify)".
4. Write that something is absent ("no cough", "no allergy") only if the patient or the doctor said so. Keep every negation and denial exactly as said.
5. If part of the transcript is unintelligible or nonsense, do not guess what it meant and do not put it in the note; list it in a few words under "Unclear in transcript".
6. The labels Doctor / Patient come from an automatic rule and can be swapped. Decide who is the doctor from what is said (asks the questions, examines, diagnoses, prescribes); the patient reports symptoms and takes the medicines.
7. Do not mention these rules. Write nothing before or after the note.

Write the note in English with exactly these headings:
Chief complaint
History
Examination / vitals
Assessment (only what the doctor said)
Plan and advice (only what the doctor said)
Medicines (current medicines of the patient, then medicines the doctor prescribed or told the patient to avoid)
Unclear in transcript

Under a heading with nothing in the transcript, write "Not discussed".

TRANSCRIPT:
"""


def guard(note, transcript):
    """Flags only (never blocks): note lines with a number that nobody said, and whether a dose was invented."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import note_guard
    flags = [f for f in note_guard.check(note, transcript, min_words=999) if f["numbers"]]
    return {"unsupported_number_lines": flags, "invented_dose": note_guard.invented_dose(note, transcript)}


def write_note_strict(transcript, model, num_ctx=8192, num_predict=1500, keep_alive="30m"):
    """-> {"note", "flags"}. Temperature 0 so the same transcript gives the same note."""
    extra = {"think": False} if model.lower().startswith("qwen3") and "instruct" not in model.lower() else {}
    r = requests.post(f"{URL}/api/chat", timeout=1800, json={
        **extra, "model": model, "stream": False, "keep_alive": keep_alive,
        "options": {"temperature": 0, "num_ctx": num_ctx, "num_predict": num_predict},
        "messages": [{"role": "user", "content": NOTE_PROMPT_STRICT + transcript[:MAX_CHARS]}]})
    r.raise_for_status()
    _stats(r.json())
    note = r.json()["message"]["content"].strip()
    return {"note": note, "flags": guard(note, transcript)}
