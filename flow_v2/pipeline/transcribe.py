"""Stage 4: Indic-Transcribe Flex (ONNX, Mvkd2k06/indic-transcribe-flex-onnx), offline.

The decoding loop follows tools/bodhan_check.py in the model repository: the encoder graph contains the mel front end
and returns cross-attention keys/values; the decoder is run once over the 10-token prompt and then one token per step
(greedy), with its self-attention cache appended to on every step. "Batch" here means offline: the whole recording is
transcribed after it has been recorded, one diarized turn at a time (the encoder graph takes one clip per call).
"""
import json
import tarfile
import time
from pathlib import Path

import numpy as np

from . import timing

SR = 16000
MODES = {"native": (False, False), "mixed": (True, False), "romanised": (False, True)}
EMPTY = np.zeros((0, 24, 8, 128), np.float32)


class Flex:
    def __init__(self, model_dir, archive, precision="fp16", provider="CUDAExecutionProvider", mode="mixed",
                 languages=("ta", "en", "hi"), max_chunk_s=28.0, max_new_tokens=512):
        import torch  # noqa: F401  (imported first: onnxruntime then finds the CUDA / cuDNN DLLs that ship with torch)
        import onnxruntime as ort
        if hasattr(ort, "preload_dlls"):
            ort.preload_dlls()
        self.mode, self.languages = mode, list(languages)
        self.max_chunk, self.max_new = max_chunk_s, max_new_tokens
        t = time.perf_counter()
        d = self._unpack(Path(model_dir), Path(archive))
        opts = ort.SessionOptions()
        # The model card: on CUDA only basic graph optimisations, extended fusions corrupt the FP16 encoder output.
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        avail = ort.get_available_providers()
        providers = [provider] if provider in avail else ["CPUExecutionProvider"]
        self.enc = ort.InferenceSession(str(d / f"encoder.{precision}.onnx"), opts, providers=providers)
        self.dec = ort.InferenceSession(str(d / f"decoder.{precision}.onnx"), opts, providers=providers)
        # onnxruntime falls back to the CPU on its own when CUDA cannot start; report what is really in use
        self.provider = self.enc.get_providers()[0]
        self.vocab = json.loads((d / "tokenizer.json").read_text(encoding="utf-8"))
        self.load_s = time.perf_counter() - t

    @staticmethod
    def _unpack(model_dir, archive):
        found = list(model_dir.rglob("tokenizer.json"))
        if found:
            return found[0].parent
        if not archive.exists():
            raise FileNotFoundError(f"ASR model not found: {archive}. Download indic-transcribe-flex-fp16.tar from "
                                    "huggingface.co/Mvkd2k06/indic-transcribe-flex-onnx")
        model_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive) as t:
            t.extractall(model_dir)
        return next(model_dir.rglob("tokenizer.json")).parent

    # ---- pieces
    def _step(self, ids, pk, pv, ck, cv):
        return self.dec.run(None, {"input_ids": np.array([ids], np.int64), "past_k": pk, "past_v": pv,
                                   "cross_k": ck, "cross_v": cv})

    def _text(self, tokens):
        n = self.vocab["special_count"]
        return "".join(self.vocab["pieces"][t] for t in tokens if t >= n).replace("▁", " ").strip()

    @staticmethod
    def _pad_short(wav):
        if len(wav) >= SR:                                  # the model's own centred 1 s padding for short clips
            return wav
        out = np.zeros(SR, np.float32)
        off = round((SR - len(wav)) / 2)
        out[off:off + len(wav)] = wav
        return out

    def _language(self, ck, cv):
        """Pick the most likely language among self.languages from the logits after the first three prompt tokens."""
        logits = self._step(self.vocab["prompts"]["hi"][:3], EMPTY, EMPTY, ck, cv)[0][0]
        lt = self.vocab["language_tokens"]
        cand = [l for l in self.languages if l in lt] or list(lt)
        return max(cand, key=lambda l: logits[lt[l]])

    def _decode(self, wav, lang):
        t0 = time.perf_counter()
        ck, cv = self.enc.run(None, {"audio": wav[None, :]})
        timing.add("  encoder", time.perf_counter() - t0)
        t1 = time.perf_counter()
        if lang == "auto" or lang not in self.vocab["prompts"]:
            lang = self._language(ck, cv)
        prompt = list(self.vocab["prompts"][lang])
        itn, rom = MODES[self.mode]
        if itn:
            prompt[6] = self.vocab["itn_id"]
        if rom:
            prompt[7] = self.vocab["romanized_id"]
        pk = pv = EMPTY
        ids, out = prompt, []
        limit = min(self.max_new, int(len(wav) / SR * 14) + 40)     # a loop that never reaches EOS cannot run away
        looped = False
        for _ in range(limit):
            logits, nk, nv = self._step(ids, pk, pv, ck, cv)
            pk, pv = np.concatenate([pk, nk]), np.concatenate([pv, nv])
            token = int(np.argmax(logits[0]))
            if token in (self.vocab["eos_id"], self.vocab["pad_id"]):
                break
            out.append(token)
            ids = [token]
            p = self._loop_period(out)
            if p:                                           # greedy decoding stuck repeating one phrase: keep one copy, stop
                out = out[:-(p * (self.LOOP_REPS - 1))]
                looped = True
                break
        timing.add("  decoder", time.perf_counter() - t1)
        return self._text(out), lang, looped

    LOOP_REPS = 6

    @classmethod
    def _loop_period(cls, out):
        """Length (1-6 tokens) of a phrase the output ends with, repeated LOOP_REPS times in a row; 0 if none."""
        for p in range(1, 7):
            n = p * cls.LOOP_REPS
            if len(out) >= n and all(out[-n + i] == out[-n + i % p] for i in range(n)):
                return p
        return 0

    # ---- public
    def transcribe(self, audio, segs):
        """Sets s["text"] and s["lang"] on every segment. A segment that fails gets an '[ASR error ...]' text, not an exception."""
        for s in segs:
            clip = audio[int(s["start"] * SR):int(s["end"] * SR)]
            n = max(1, int(np.ceil(len(clip) / (self.max_chunk * SR))))
            parts = np.array_split(clip, n)
            texts, langs, cut = [], [], False
            try:
                for p in parts:
                    txt, lang, looped = self._decode(self._pad_short(p.astype(np.float32)),
                                                     self.languages[0] if len(self.languages) == 1 else "auto")
                    texts.append(txt)
                    langs.append(lang)
                    cut = cut or looped
                if cut:
                    s["asr_note"] = "The speech model repeated a phrase here; the repeat was cut. Check the recording."
                s["text"] = " ".join(t for t in texts if t).strip()
                s["lang"] = max(set(langs), key=langs.count)
            except Exception as e:
                s["text"], s["lang"] = f"[ASR error {e.__class__.__name__}]", "?"
        return segs

    def release(self):
        del self.enc, self.dec
