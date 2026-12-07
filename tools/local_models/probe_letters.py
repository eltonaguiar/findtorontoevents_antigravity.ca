#!/usr/bin/env python3
"""Probe in-distribution letter-count items (words/letters that WERE in the
training data, unlike the gate's strawberry/r) to separate "learned to count"
from "memorised the answers it saw".

Loads the base once, probes, then applies the adapter and probes the same set.
"""
import sys
import time

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

BASE = "/home/eaguiar2015/build/models/Qwen3-4B-Instruct-2507"
PROMPT = ("Answer the question directly. Give the final answer only, with no "
          "explanation and no working.\n\nQuestion: {q}\n\nAnswer:")

# (word, letter) pairs deliberately drawn from the v3 training corpus, plus the
# held-out gate item and one unseen word as controls.
ITEMS = [
    ("banana", "a"), ("banana", "n"), ("potato", "t"), ("professor", "s"),
    ("mississippi", "i"), ("refrigerator", "e"), ("academic", "a"),
    ("tomorrow", "o"), ("strawberry", "r"),
]


def count(word, ch):
    return word.count(ch)


def ask(model, tok, q):
    text = tok.apply_chat_template(
        [{"role": "user", "content": PROMPT.format(q=q)}],
        tokenize=False, add_generation_prompt=True,
    )
    enc = tok(text, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=8, do_sample=False,
                             pad_token_id=tok.eos_token_id)
    return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def run(model, tok, label):
    hits = 0
    rows = []
    for word, ch in ITEMS:
        q = f"How many times does the letter {ch} appear in the word {word}?"
        got = ask(model, tok, q)
        want = str(count(word, ch))
        ok = want in got.split()
        hits += ok
        rows.append((q, want, got, ok))
        print(f"  {'PASS' if ok else 'FAIL'} {label:<6} {word:<13} {ch}  want={want:<2} got={got!r}")
    print(f"{label}: {hits}/{len(ITEMS)} in-distribution letter items\n")
    return rows


tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, device_map="cuda")
t0 = time.time()
base_rows = run(model, tok, "base")

adapter = sys.argv[1] if len(sys.argv) > 1 else "adapter_qwen3_4b_v3_r64"
model = PeftModel.from_pretrained(model, adapter)
model.eval()
lora_rows = run(model, tok, "lora")
print(f"wall {time.time()-t0:.0f}s")

# Did the adapter change the answer at all? A memoriser changes only what it saw.
changed = sum(1 for (q, w, b, _), (_, _, l, _) in zip(base_rows, lora_rows) if b != l)
print(f"answers changed by adapter: {changed}/{len(ITEMS)}")
