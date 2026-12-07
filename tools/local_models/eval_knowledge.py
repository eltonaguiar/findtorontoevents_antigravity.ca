#!/usr/bin/env python3
"""Score the gate's 16 knowledge items against either an HF model or an
OpenAI-compatible endpoint (llama-server), using the gate's own matcher.

    # HF baseline / adapter
    python3 eval_knowledge.py --hf Qwen/Qwen3-4B-Instruct-2507
    python3 eval_knowledge.py --hf Qwen/Qwen3-4B-Instruct-2507 --adapter adapter_qwen3_4b_arith

    # GGUF served by llama-server
    python3 eval_knowledge.py --base-url http://127.0.0.1:8081/v1 --model qwen3-4b-lora

Exit 0 always; the point is the printed table.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, "/tmp/wt-review/tools")
import local_model_quality_gate as gate  # noqa: E402
from local_model_quality_gate import (  # noqa: E402
    CODE_TESTS, KNOWLEDGE, KNOWLEDGE_PREFIX, KNOWLEDGE_SUFFIX, answer_matches,
    extract_code, final_answer, norm, run_code_test,
)


def ask_openai(base_url, model, prompt, n=64):
    body = {"model": model, "temperature": 0, "max_tokens": n,
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.load(r)
    text = d["choices"][0]["message"]["content"] or ""
    usage = d.get("usage") or {}
    return text, {"wall_s": round(time.time() - t0, 2),
                  "completion_tokens": usage.get("completion_tokens")}


def chat_ids(tok, msgs, add_generation_prompt, enable_thinking=False):
    """apply_chat_template returns list, dict, or tokenizers.Encoding depending
    on the transformers major version; normalise to a plain list of ids."""
    enc = tok.apply_chat_template(msgs, tokenize=True,
                                  add_generation_prompt=add_generation_prompt,
                                  enable_thinking=enable_thinking)
    if hasattr(enc, "input_ids"):        # BatchEncoding (transformers 5.x)
        v = enc.input_ids
    elif isinstance(enc, dict):
        v = enc["input_ids"]
    elif hasattr(enc, "ids"):            # tokenizers.Encoding
        v = enc.ids
    else:
        v = enc
    if hasattr(v, "tolist"):
        v = v.tolist()
    if v and isinstance(v[0], (list, tuple)):
        v = v[0]
    return [int(x) for x in v]


def ask_hf(model, tok, prompt, n=64):
    import torch
    msgs = [{"role": "user", "content": prompt}]
    ids_list = chat_ids(tok, msgs, True)
    ids = torch.tensor([ids_list], device=model.device)
    t0 = time.time()
    with torch.no_grad():
        out = model.generate(ids, max_new_tokens=n, do_sample=False,
                             pad_token_id=tok.pad_token_id or tok.eos_token_id)
    text = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True)
    return text, {"wall_s": round(time.time() - t0, 2),
                  "completion_tokens": int(out.shape[1] - ids.shape[1])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hf")
    ap.add_argument("--adapter")
    ap.add_argument("--base-url")
    ap.add_argument("--model", default="local")
    ap.add_argument("--label", default="")
    ap.add_argument("--out")
    ap.add_argument("--code", action="store_true",
                    help="also run the gate's 8 executed code tasks (27 asserts)")
    ap.add_argument("--gate", action="store_true",
                    help="run the FULL gate v2 (composite + tier) by shimming its transport")
    args = ap.parse_args()

    asker = None
    if args.hf:
        from transformers import AutoModelForCausalLM, AutoTokenizer
        import torch
        tok = AutoTokenizer.from_pretrained(args.hf)
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        model = AutoModelForCausalLM.from_pretrained(
            args.hf, dtype=torch.bfloat16,
            device_map="cuda" if torch.cuda.is_available() else "cpu")
        if args.adapter:
            from peft import PeftModel
            model = PeftModel.from_pretrained(model, args.adapter)
        model.eval()
        asker = lambda p, n=64: ask_hf(model, tok, p, n)  # noqa: E731
        label = args.label or (args.hf + ("+" + args.adapter if args.adapter else ""))
    else:
        asker = lambda p, n=64: ask_openai(args.base_url, args.model, p, n)  # noqa: E731
        label = args.label or f"{args.model}@{args.base_url}"

    if args.gate:
        # Replace the gate's Ollama transport with ours, then let the gate do its
        # own scoring, weighting and tiering - no second implementation.
        def _shim(_host, _model, prompt, num_predict=384, num_ctx=8192, seed=42,
                  think=False, timeout=900):
            text, meta = asker(prompt, num_predict)
            toks = meta.get("completion_tokens") or 0
            return text, {"tok_s": toks / max(1e-6, meta["wall_s"]),
                          "eval_count": toks, "wall_s": meta["wall_s"],
                          "truncated": False, "thinking_chars": 0,
                          "answer_chars": len(text)}

        gate.generate = _shim
        r = gate.gate_one("shim", args.model)
        r["label"] = label
        print(json.dumps({k: r[k] for k in ("label", "tier", "composite", "tok_s",
                                           "knowledge", "code", "json", "format",
                                           "needle", "degeneracy", "vetoes")}, indent=2))
        if args.out:
            with open(args.out, "w") as f:
                json.dump(r, f, indent=2)
        return 0

    hits, rows, toks = 0, [], []
    t0 = time.time()
    for q, accepted, note in KNOWLEDGE:
        text, meta = asker(KNOWLEDGE_PREFIX + q + KNOWLEDGE_SUFFIX)
        got = final_answer(text)
        ok = answer_matches(got, accepted)
        hits += int(ok)
        toks.append(meta["completion_tokens"] or 0)
        rows.append({"q": q, "ok": ok, "got": got[:60], "expected": accepted,
                     "note": note, **meta})
        print(f"  {'PASS' if ok else 'FAIL'} {q[:62]:64} got={got[:24]!r}", flush=True)

    wall = time.time() - t0
    code = None
    if args.code:
        passed = total = 0
        for t in CODE_TESTS:
            text, _meta = asker(t["prompt"], 900)
            body = extract_code(text)
            ok, n, err = run_code_test(body, t["main"], t["tests"])
            passed += ok
            total += n
            print(f"  code {t['name']:14} {ok}/{n}" + ("" if not err else f"  {err[:70]}"),
                  flush=True)
        code = f"{passed}/{total}"

    print(f"\n{label}: knowledge {hits}/{len(KNOWLEDGE)}" + (f"  code {code}" if code else "") +
          f"  {sum(toks) / max(1, len(toks)):.1f} tok/answer  "
          f"{wall / len(KNOWLEDGE):.2f} s/answer  wall {wall:.0f}s")
    if args.out:
        with open(args.out, "w") as f:
            json.dump({"label": label, "knowledge": f"{hits}/{len(KNOWLEDGE)}",
                       "hits": hits, "code": code, "items": rows}, f, indent=2)


if __name__ == "__main__":
    main()
