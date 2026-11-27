"""
Run the flow-v2 steps up to ASR over many recordings in ONE process (models stay loaded after the first), saving each result
exactly like run_flow_v2.py does.

  flow_v2\\.venv\\Scripts\\python.exe flow_v2\\run_batch_v2.py <folder of <id>/audio.webm> <out folder> [--denoised-dir DIR]

Needs no Ollama: the note step is skipped.
"""
import json
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_flow_v2 as R

src, out = Path(sys.argv[1]), Path(sys.argv[2])
cfg = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))
pick = lambda d: next((d / n for n in ("audio.webm", "audio.wav") if (d / n).exists()), None)
dirs = sorted(d for d in src.iterdir() if d.is_dir() and pick(d))
print(f"{len(dirs)} recordings", flush=True)
for d in dirs:
    res = R.run(pick(d), cfg, False, False, None)
    o = out / d.name[:8]
    o.mkdir(parents=True, exist_ok=True)
    (o / "transcript.txt").write_text(res["transcript"], encoding="utf-8")
    (o / "segments.json").write_text(json.dumps(
        [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()} for s in res["segments"]],
        ensure_ascii=False, indent=1), encoding="utf-8")
    (o / "timings.json").write_text(json.dumps({**res["timings"], "warnings": res["warnings"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    t = res["timings"]
    print(f"{d.name[:8]} audio {t['audio_s']}s flow {t['flow_total_s']}s rtf {t['real_time_factor']} loads {t['model_loads_s']}", flush=True)
