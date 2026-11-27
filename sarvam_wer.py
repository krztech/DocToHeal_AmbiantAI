"""Sarvam speech-to-text on samples 25 and 26 (nc_mic): the REST call takes up to 30 s of audio, so the recording is cut at the
true turn boundaries into pieces of at most 28 s, each sent separately, and the texts joined. Scored like score_samples.py.
  .venv\Scripts\python.exe scribe\sarvam_wer.py [--model saaras:v4]"""
import io, json, re, sys, time, argparse
import numpy as np, requests, soundfile as sf
ap = argparse.ArgumentParser(); ap.add_argument("--model", default="saaras:v4"); ap.add_argument("--samples", type=int, nargs="+", default=[25, 26])
A = ap.parse_args(); sys.argv = [sys.argv[0]]
import score_samples as S
KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in (S.HERE / ".env").read_text(encoding="utf-8").splitlines() if l.startswith("sarvam="))
out = {}
for n in A.samples:
    turns, _ = S.reference(n, "nc_mic")
    wav = next((S.AUDIO / f"sample_{n}").glob("*_nc_mic.wav"))
    x, sr = sf.read(str(wav), dtype="float32"); x = x.mean(axis=1) if x.ndim > 1 else x
    groups, cur = [], None                                   # pieces <= 28 s, cut only between turns
    for t in turns:
        if cur and t["end"] - cur[0] <= 28: cur[1] = t["end"]
        else: cur = [t["start"], t["end"]]; groups.append(cur)
    texts = []
    for a, b in groups:
        buf = io.BytesIO(); sf.write(buf, x[int(a * sr):int(b * sr)], sr, format="WAV", subtype="PCM_16"); buf.seek(0)
        for attempt in range(3):
            r = requests.post("https://api.sarvam.ai/speech-to-text", headers={"api-subscription-key": KEY},
                              files={"file": ("a.wav", buf, "audio/wav")}, data={"model": A.model, "language_code": "ta-IN", "mode": "transcribe"}, timeout=120)
            if r.status_code == 200: break
            time.sleep(3); buf.seek(0)
        if r.status_code != 200: print(n, "ERROR", r.status_code, r.text[:300]); break
        texts.append(r.json().get("transcript", ""))
    txt = " ".join(texts)
    (S.ROOT / "New_Script_Testing" / "fireflies_upload" / f"sample_{n}_nc_mic_sarvam_script.txt").write_text(txt, encoding="utf-8")
    sc = S.score_wer(turns, [{"text": txt, "start": 0}])
    out[str(n)] = sc
    print(n, "pieces", len(groups), "words", len(txt.split()), "WER strict", sc["all|strict"]["wer"], "folded", sc["all|fold"]["wer"], "CER", sc["cer"], flush=True)
(S.ROOT / "New_Script_Testing" / "results" / "sarvam_wer.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
