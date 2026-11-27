"""
Notes from the new flow's ASR text with qwen3:14b (Ollama), two prompts, for the 9 records_3 recordings and samples 1 and 2.

  N1  the prompt pasted by the user (meeting-notes prompt, SPEAKER_n [mm:ss] lines, temperature 0.3, top_p 0.9, 2048 tokens), unchanged
  N2  the clinical-headings prompt of flow_v2/pipeline/notes.py (Doctor / Patient lines, temperature 0.1)

Output: flow_v2/output/notes/<id>/n1_meeting_prompt.md and n2_clinical_prompt.md
Run with the main environment (needs only `requests`).
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
MODEL = "qwen3:14b"

SYSTEM_PROMPT = """You are a professional meeting note-taker.
The transcript below is in {language}.
It may contain colloquial speech, code-mixed English words, and informal grammar.
Produce clean, structured English notes.
Preserve proper nouns, names, and technical terms in their original form.
Do not translate cultural idioms literally — convey the intended meaning.
Attribute decisions and action items to the correct speaker.
If the transcript is unclear or contains ASR errors, infer the most likely intended meaning and note uncertainty with [unclear]."""

USER_PROMPT = """Extract structured notes from this transcript:

1. **Summary** (2-3 sentences)
2. **Key Decisions** (bullet list, attributed to speaker)
3. **Action Items** (who → what → deadline if mentioned)
4. **Open Questions** (if any)

Transcript:
{transcript_text}"""


def ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def n1_transcript(segs):
    return "\n".join(f"SPEAKER_{s['spk']} [{ts(s['start'])}]: {s['text']}" for s in sorted(segs, key=lambda s: s["start"])
                     if (s.get("text") or "").strip() and not s["text"].startswith("[ASR"))


def chat(system, user, **opt):
    body = {"model": MODEL, "stream": False, "think": False, "keep_alive": "30m",
            "options": {"num_ctx": 8192, **opt},
            "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]}
    r = requests.post("http://localhost:11434/api/chat", json=body, timeout=1800)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


JOB = {"sample1": "145bd3379ad249f8ba9396ac7417acd9", "sample2": "6ccd0b490ec948859ac8617e0c5fcced"}
recs = [(d.name[:8], HERE / "output" / "records3" / d.name[:8]) for d in sorted((ROOT / "records3_test" / "data").iterdir())
        if (d / "original_audio_script.txt").exists()] + [(n, HERE / "output" / n) for n in JOB]
from pipeline.notes import NOTE_PROMPT

times = {}
for k, d in recs:
    out = HERE / "output" / "notes" / k
    out.mkdir(parents=True, exist_ok=True)
    segs = json.loads((d / "segments.json").read_text(encoding="utf-8"))
    t = time.perf_counter()
    n1 = chat(SYSTEM_PROMPT.format(language="Tamil"), USER_PROMPT.format(transcript_text=n1_transcript(segs)),
              temperature=0.3, top_p=0.9, num_predict=2048)
    t1 = time.perf_counter() - t
    t = time.perf_counter()
    n2 = chat(None, NOTE_PROMPT + (d / "transcript.txt").read_text(encoding="utf-8")[:24000], temperature=0.1, num_predict=1500)
    t2 = time.perf_counter() - t
    (out / "n1_meeting_prompt.md").write_text(n1, encoding="utf-8")
    (out / "n2_clinical_prompt.md").write_text(n2, encoding="utf-8")
    times[k] = {"n1_s": round(t1, 1), "n2_s": round(t2, 1)}
    print(k, times[k], flush=True)
(HERE / "output" / "notes" / "timings.json").write_text(json.dumps({"model": MODEL, "recordings": times}, indent=1), encoding="utf-8")
print("done")
