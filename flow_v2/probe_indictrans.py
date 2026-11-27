"""Check which generate() flags work with IndicTrans2's legacy custom remote code."""
import io
import json
import sys
import time

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from IndicTransToolkit.processor import IndicProcessor

repo = sys.argv[1] if len(sys.argv) > 1 else "ai4bharat/indictrans2-indic-en-1B"
t0 = time.time()
tok = AutoTokenizer.from_pretrained(repo, trust_remote_code=True)
model = AutoModelForSeq2SeqLM.from_pretrained(repo, trust_remote_code=True,
                                              torch_dtype=torch.float16).to("cuda").eval()
ip = IndicProcessor(inference=True)
print(f"loaded in {time.time() - t0:.1f}s", flush=True)

rows = [json.loads(l) for l in io.open("New_Script_Testing/mt_ab/corpus_test.jsonl",
                                       encoding="utf-8").read().splitlines()][:2]
batch = ip.preprocess_batch([r["ta"] for r in rows], src_lang="tam_Taml", tgt_lang="eng_Latn")
inp = tok(batch, truncation=True, padding="longest", return_tensors="pt",
          return_attention_mask=True).to("cuda")
print("input ids", tuple(inp["input_ids"].shape), flush=True)

for beams, use_cache in ((1, True), (1, False), (3, False)):
    t = time.time()
    try:
        with torch.no_grad():
            out = model.generate(**inp, num_beams=beams, use_cache=use_cache, max_length=48,
                                 no_repeat_ngram_size=3, repetition_penalty=1.1)
        dec = tok.batch_decode(out, skip_special_tokens=True, clean_up_tokenization_spaces=True)
        print(f"beams={beams} use_cache={use_cache} OK ({time.time() - t:.1f}s) -> "
              f"{ip.postprocess_batch(dec, lang='eng_Latn')[0][:120]}", flush=True)
    except Exception as e:
        print(f"beams={beams} use_cache={use_cache} FAIL {type(e).__name__}: {str(e)[:120]}", flush=True)
