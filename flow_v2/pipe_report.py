"""
Combine part A and part B timings of the new-approach pipeline into one report: seconds per step per recording, totals, and RTF.

  python flow_v2/pipe_report.py          -> flow_v2/output/final_pipeline/PIPELINE_TIMING_REPORT.md and timing_table.json

RTF definitions (the first two are the ones the existing code uses, scribe/eval_metrics.py):
  pipeline RTF   = total processing seconds / audio seconds                 (eval_metrics.py line 348; the target there is < 0.25)
  per-model RTF  = that model's seconds / the speech seconds it was given   (eval_metrics.py line 270: speech = summed segment length)
  RTF per step   = step seconds / audio seconds                              (the same as the first, applied to one step)
  RTFx           = 1 / RTF (how many times faster than real time; NVIDIA model cards use this)
"Total as run" adds every measured step. "Total single process" removes the duplicate audio load that exists only because the pipeline
runs in two Python environments here (flow_v2 for Nemotron/Flex, the main one for IndicConformer, voice print and the LLM).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "output" / "final_pipeline"
STEPS = [  # (label, source, key)
    ("load audio", "a", "load audio (flow_v2 process)"),
    ("diarization (Nemotron 3)", "a", "diarization (Nemotron 3)"),
    ("Flex pass on every turn", "a", "Flex pass on every turn"),
    ("speaker identification (voice print)", "b", "speaker identification (voice print)"),
    ("role assignment", "b", "role assignment"),
    ("routing decision", "b", "routing decision"),
    ("IndicConformer on Tamil turns", "b", "IndicConformer on Tamil turns"),
    ("note (qwen3:14b, strict prompt)", "b", "note (qwen3:14b, strict prompt)"),
    ("guard check", "b", "guard check"),
]
DUP = "load audio (main process, duplicate)"
rows = {}
for d in sorted(p for p in OUT.iterdir() if p.is_dir() and (p / "b.json").exists()):
    b = json.loads((d / "b.json").read_text(encoding="utf-8"))
    tm = {**b["timings_s"], **b["timings_main_s"]}
    rows[d.name] = {"audio_s": b["audio_s"], "speech_s": b["speech_s"], "tamil_speech_s": b["tamil_speech_s"], "turns": b["turns"],
                    "english_turns": b["english_turns"], "t": tm, "voice_match": b.get("voice_match"), "doctor_rule": b.get("doctor_rule"),
                    "flags": b.get("flags")}
for r in rows.values():
    r["total_as_run"] = sum(r["t"].values())
    r["total_single"] = r["total_as_run"] - r["t"][DUP]
    r["total_no_note"] = r["total_single"] - r["t"]["note (qwen3:14b, strict prompt)"] - r["t"]["guard check"]
    r["asr_indic_rtf_speech"] = r["t"]["IndicConformer on Tamil turns"] / r["tamil_speech_s"] if r["tamil_speech_s"] else None
    r["flex_rtf_speech"] = r["t"]["Flex pass on every turn"] / r["speech_s"]
S = lambda k: sum(r[k] for r in rows.values())
audio, speech = S("audio_s"), S("speech_s")
tot = {"audio_s": audio, "speech_s": speech, "tamil_speech_s": S("tamil_speech_s"),
       "total_as_run": S("total_as_run"), "total_single": S("total_single"), "total_no_note": S("total_no_note")}
step_tot = {lab: sum(r["t"][key] for r in rows.values()) for lab, _, key in STEPS}
step_tot[DUP] = sum(r["t"][DUP] for r in rows.values())
loads = {**json.loads((OUT / "a_loads.json").read_text(encoding="utf-8")), **json.loads((OUT / "b_loads.json").read_text(encoding="utf-8"))}

L = []
w = L.append
w("# Timing of the new-approach pipeline per process (23 Oct 2026)")
w("")
w(f"{len(rows)} recordings, {audio:.0f} s of audio ({audio / 60:.1f} min), {speech:.0f} s of speech found by diarization. GPU: RTX 2000 Ada 16 GB. Models were loaded and warmed up first; "
  "every number below is a warm-job time. Pipeline: audio, diarization (Nemotron 3), Flex on every turn, speaker identification (SpeechBrain voice print) and roles, "
  "routing (English if Flex text has at least 70% Latin-letter words), IndicConformer on the other turns, note by qwen3:14b with the strict prompt, guard.")
w("")
w("## 1. Seconds per process per recording")
w("")
hdr = ["Recording", "Audio s"] + [lab for lab, _, _ in STEPS] + ["Dup. load", "Total as run", "Total single process"]
w("| " + " | ".join(hdr) + " |")
w("|" + "---|" * len(hdr))
for k, r in rows.items():
    cells = [k, f"{r['audio_s']:.0f}"] + [f"{r['t'][key]:.2f}" for _, _, key in STEPS] + [f"{r['t'][DUP]:.2f}", f"{r['total_as_run']:.1f}", f"**{r['total_single']:.1f}**"]
    w("| " + " | ".join(cells) + " |")
cells = ["**All**", f"{audio:.0f}"] + [f"**{step_tot[lab]:.1f}**" for lab, _, _ in STEPS] + [f"**{step_tot[DUP]:.1f}**", f"**{tot['total_as_run']:.1f}**", f"**{tot['total_single']:.1f}**"]
w("| " + " | ".join(cells) + " |")
w("")
w("## 2. Share of the time and RTF per step (all recordings)")
w("")
w("| Process | Seconds | Share of single-process total | RTF (step s / audio s) | RTFx |")
w("|---|---|---|---|---|")
for lab, _, _ in STEPS:
    s = step_tot[lab]
    rtfx = f"{audio / s:.1f}" if s > 0.0005 else "n/a (under 1 ms)"
    w(f"| {lab} | {s:.2f} | {100 * s / tot['total_single']:.2f}% | {s / audio:.5f} | {rtfx} |")
w(f"| **Total, single process** | **{tot['total_single']:.1f}** | 100% | **{tot['total_single'] / audio:.4f}** | **{audio / tot['total_single']:.1f}** |")
w(f"| Total as run (with the duplicate load of {step_tot[DUP]:.1f} s) | {tot['total_as_run']:.1f} | | {tot['total_as_run'] / audio:.4f} | |")
w(f"| Total without the note and guard | {tot['total_no_note']:.1f} | | {tot['total_no_note'] / audio:.4f} | {audio / tot['total_no_note']:.1f} |")
w("")
w("## 3. RTF per recording")
w("")
w("| Recording | Audio s | Speech s | Total single s | Pipeline RTF (total / audio) | RTF without note | Flex pass RTF (/ speech) | IndicConformer RTF (/ Tamil speech) |")
w("|---|---|---|---|---|---|---|---|")
for k, r in rows.items():
    ic = f"{r['asr_indic_rtf_speech']:.3f}" if r["asr_indic_rtf_speech"] is not None else "-"
    w(f"| {k} | {r['audio_s']:.0f} | {r['speech_s']:.0f} | {r['total_single']:.1f} | {r['total_single'] / r['audio_s']:.3f} | {r['total_no_note'] / r['audio_s']:.3f} | {r['flex_rtf_speech']:.3f} | {ic} |")
w(f"| **All** | {audio:.0f} | {speech:.0f} | {tot['total_single']:.1f} | **{tot['total_single'] / audio:.3f}** | {tot['total_no_note'] / audio:.3f} | {step_tot['Flex pass on every turn'] / speech:.3f} | {step_tot['IndicConformer on Tamil turns'] / tot['tamil_speech_s']:.3f} |")
w("")
w("## 4. One-time costs (not in any recording's time)")
w("")
for k, v in loads.items():
    w(f"- {k}: {v:.1f} s")
w("")
w("## 5. How RTF is calculated")
w("")
w("- **Pipeline RTF** = total processing seconds / audio seconds. 1.0 means processing takes as long as the audio; below 1.0 it is faster than real time. "
  "The existing evaluation code (`eval_metrics.py`) defines it exactly this way (`rtf = total_s / audio_s`, total = diarization + speech-to-text + translation + note) and sets a target of **RTF < 0.25**.")
w("- **Per-model RTF** in the existing code divides the model's seconds by the speech seconds it was given (the summed length of the diarized turns), not by the whole recording. "
  "That is why the columns above that divide by speech seconds are larger than the same step divided by audio seconds: silence and pauses are excluded from the denominator.")
w("- **RTF per step** = that step's seconds / audio seconds; the step RTFs add up to the pipeline RTF.")
w("- **RTFx** = 1 / RTF (some model cards, for example the Nemotron 3 card, quote it: RTFx 4385 means 4,385 times faster than real time).")
w("- Totals use the sum of the per-recording seconds and the sum of the audio seconds (a weighted mean), not the average of the per-recording RTFs.")
w("- GPU steps are timed after `cuda.synchronize()`, so asynchronous work is included; times are wall-clock.")
w("- The earlier numbers in this project (for example 0.17 for the Flex ASR) used total audio seconds as the denominator, like the pipeline RTF here.")
w("")
w("## 6. What the voice print did")
w("")
for k, r in rows.items():
    vm = r["voice_match"]
    w(f"- {k}: " + ("no print stored for its doctor_ref; first-speaker rule used" if vm is None else f"matched speaker {vm['speaker']} (score {vm['score']:.2f}); doctor index {r['doctor_rule']}") +
      f"; routed {r['english_turns']} of {r['turns']} turns to English; guard: {r['flags']['unsupported_number_lines']} line(s) with unsupported numbers, invented dose {r['flags']['invented_dose']}.")
(OUT / "PIPELINE_TIMING_REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
(OUT / "timing_table.json").write_text(json.dumps({"rows": rows, "totals": tot, "step_totals": step_tot, "loads": loads}, indent=1, default=str), encoding="utf-8")
print("\n".join(L))
