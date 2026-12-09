#!/usr/bin/env python3
"""Flag sweep: does llama.cpp -ncmoe / -fa / -t beat the default at equal quality?

Drives Ollama's bundled llama-server (llama.cpp) directly against the GGUF blobs in
/usr/share/ollama so we can set flags Ollama's API does not expose.

Per variant we:
  1. boot llama-server with the variant flags,
  2. warm up (2 x 32 tokens),
  3. measure decode tok/s (median of 3 x 220 tokens, temp 0) and prompt tok/s
     on a ~4k-token prompt,
  4. optionally score a fixed 16-question answer-key quiz (quality control).

Usage:
  python3 flag_sweep.py --model coder30 --variants base fa_on_t8 --n-predict 48
  python3 flag_sweep.py --model both --out /tmp/flag_sweep.json
"""
import argparse
import json
import os
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request

BIN = "/usr/local/lib/ollama/llama-server"
BLOB_DIR = "/usr/share/ollama/.ollama/models/blobs"

MODELS = {
    # 30B-A3B MoE, 48 layers
    "coder30": ("sha256-1194192cf2a187eb02722edcc3f77b11d21f537048ce04b67ccf8ba78863006a",
                "qwen3-coder:30b"),
    # 35B-A3B MoE
    "qwen35": ("sha256-900dde62fb7ebe8a5a25e35d5b7633f403f226a310965fed51d50f5238ba145a",
               "qwen3.5:35b-a3b"),
    # 30B-A3B MoE (qwen3)
    "qwen30": ("sha256-58574f2e94b99fb9e4391408b57e5aeaaaec10f6384e9a699fc2cb43a5c8eabf",
               "qwen3:30b-a3b"),
    # 20B MoE, 24 layers, MXFP4 experts
    "gptoss20": ("sha256-8ecb5d4ad6172c63f9cbf1a07a04e525985a8a11a6e516da02b674c4010de716",
                 "gpt-oss:20b"),
    # small dense model, used as a speculative draft
    "qwen3_4b": ("sha256-3e4cb14174460404e7a233e531675303b2fbf7749c02f91864fe311ab6344e4f",
                 "qwen3:4b"),
}

# Every variant shares these; only the flagged knobs change.
COMMON = ["--host", "127.0.0.1"]


def kv_args(kv):
    """q8_0 V-cache requires flash attention; f16 lets us test -fa off fairly."""
    return ["-ctk", kv, "-ctv", kv]

# Ollama ships a dynamic-backend llama.cpp build; the CUDA backend must be pointed
# at explicitly (a *file*, not a directory) or it silently runs CPU-only.
ENV = dict(os.environ)
OLLAMA_LIB = "/usr/local/lib/ollama"
ENV["LD_LIBRARY_PATH"] = f"{OLLAMA_LIB}:{OLLAMA_LIB}/cuda_v13:" + ENV.get("LD_LIBRARY_PATH", "")
ENV["GGML_BACKEND_PATH"] = f"{OLLAMA_LIB}/cuda_v13/libggml-cuda.so"

VARIANTS = {
    # control: what llama.cpp/ollama pick on their own
    "base": ["-fa", "auto"],
    # flash attention explicitly on, default thread count
    "fa_on": ["-fa", "on"],
    # flash attention on, 8 threads
    "fa_on_t8": ["-fa", "on", "-t", "8"],
    # flash attention on, all 20 cores
    "fa_on_t20": ["-fa", "on", "-t", "20"],
    # flash attention off (only valid with f16 KV cache)
    "fa_off_t8": ["-fa", "off", "-t", "8"],
    # f16 KV: isolates flash attention from the KV quantization change
    "fa_on_f16_t8": ["-fa", "on", "-t", "8"],
    "fa_off_f16_t8": ["-fa", "off", "-t", "8"],
    # user's candidate: 30 layers of MoE experts on CPU, FA on, 8 threads
    "ncmoe30_t8": ["-fa", "on", "-t", "8", "-ncmoe", "30"],
    # MoE offload with default threads, to separate the two effects
    "ncmoe30_fa_on": ["-fa", "on", "-ncmoe", "30"],
    # even split of the 48 layers
    "ncmoe24_t8": ["-fa", "on", "-t", "8", "-ncmoe", "24"],
    # thread curve for the CPU-side experts (10 X925 big + 10 A725 little cores)
    "ncmoe30_t4": ["-fa", "on", "-t", "4", "-ncmoe", "30"],
    "ncmoe30_t10": ["-fa", "on", "-t", "10", "-ncmoe", "30"],
    "ncmoe30_t12": ["-fa", "on", "-t", "12", "-ncmoe", "30"],
    "ncmoe30_t16": ["-fa", "on", "-t", "16", "-ncmoe", "30"],
    # gpu-resident control at the same thread counts
    "fa_on_t4": ["-fa", "on", "-t", "4"],
    # gpt-oss:20b has only 24 layers, so half-offload is -ncmoe 12
    "ncmoe12_t8": ["-fa", "on", "-t", "8", "-ncmoe", "12"],
    # speculative decoding: flags come from --draft, nothing extra here
    "spec": [],
    # --- expert-count sweep (200 tok/s hunt): pure runtime metadata override, no file change.
    # Fewer active experts = fewer bytes read per token, which is the only real lever on a
    # bandwidth-bound MoE. moe8 is the control (should reproduce base).
    "moe8": ["-fa", "on", "-t", "8", "--override-kv", "qwen3moe.expert_used_count=int:8"],
    "moe6": ["-fa", "on", "-t", "8", "--override-kv", "qwen3moe.expert_used_count=int:6"],
    "moe4": ["-fa", "on", "-t", "8", "--override-kv", "qwen3moe.expert_used_count=int:4"],
    "moe2": ["-fa", "on", "-t", "8", "--override-kv", "qwen3moe.expert_used_count=int:2"],
    # CPU-only decode: the unified-memory ceiling test (GB10 has one pool, not two)
    "cpuonly": ["-fa", "on", "-t", "8"],
}

QUIZ = [
    ("What is 17 * 23? Reply with the number only.", "391"),
    ("What is 2^10? Reply with the number only.", "1024"),
    ("What is 18% of 250? Reply with the number only.", "45"),
    ("What is the sum of the digits of 987654? Reply with the number only.", "39"),
    ("A bat and a ball cost $1.10 together. The bat costs $1.00 more than the ball. "
     "How much does the ball cost, in cents? Reply with the number only.", "5"),
    ("If 5 machines take 5 minutes to make 5 widgets, how many minutes would 100 machines "
     "take to make 100 widgets? Reply with the number only.", "5"),
    ("How many prime numbers are there between 20 and 40 (exclusive)? Reply with the number only.", "4"),
    ("Is 91 a prime number? Reply yes or no.", "no"),
    ("What is the next number in the sequence 2, 6, 12, 20, 30, ? Reply with the number only.", "42"),
    ("If today is Tuesday, what day of the week is it 100 days from now? Reply with the day only.", "thursday"),
    ("Which is larger, 7/8 or 11/13? Reply with the fraction only.", "7/8"),
    ("How many times does the letter e appear in the word 'defenseless'? Reply with the number only.", "4"),
    ("Reverse the string 'blade'. Reply with the reversed string only.", "edalb"),
    ("All zogs are blicks. No blicks are rims. Are any zogs rims? Reply yes or no.", "no"),
    ("How many distinct anagrams does the string 'aab' have? Reply with the number only.", "3"),
    ("What is the 10th Fibonacci number, starting 1, 1, 2, 3, ...? Reply with the number only.", "55"),
]


def port_free(port, timeout=0.4):
    with socket.socket() as s:
        s.settimeout(timeout)
        return s.connect_ex(("127.0.0.1", port)) != 0


def wait_port_free(port, deadline=30):
    end = time.time() + deadline
    while time.time() < end:
        if port_free(port):
            return True
        time.sleep(0.5)
    return False


def http_json(url, payload=None, timeout=600):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def start_server(model_key, variant, port, log_path, kv="q8_0", ctx=8192, draft=None,
                 spec_type=None, ngl=99, gguf=None):
    blob = gguf or os.path.join(BLOB_DIR, MODELS[model_key][0])
    cmd = ([BIN, "-m", blob, "--port", str(port), "--jinja", "-c", str(ctx),
            "-ngl", str(ngl)]
           + COMMON + kv_args(kv) + VARIANTS[variant])
    if draft:
        cmd += ["-md", os.path.join(BLOB_DIR, MODELS[draft][0]), "-fa", "on"]
    if spec_type:
        # this build silently disables speculation without an explicit --spec-type
        cmd += ["--spec-type", spec_type]
    log = open(log_path, "wb")
    proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=ENV)
    deadline = time.time() + 300
    while time.time() < deadline:
        if proc.poll() is not None:
            log.close()
            tail = open(log_path, "rb").read()[-3000:].decode(errors="replace")
            raise RuntimeError(f"server exited rc={proc.returncode}\n{tail}")
        try:
            http_json(f"http://127.0.0.1:{port}/health", timeout=3)
            return proc, log
        except Exception:
            time.sleep(1.0)
    proc.kill()
    log.close()
    raise RuntimeError("server did not become healthy in 300s")


def stop_server(proc, log, port):
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)
    log.close()
    wait_port_free(port)


def apply_template(port, messages):
    try:
        r = http_json(f"http://127.0.0.1:{port}/apply-template",
                      {"messages": messages}, timeout=60)
        if isinstance(r, dict) and r.get("prompt"):
            return r["prompt"]
    except Exception:
        pass
    return "\n".join(m["content"] for m in messages) + "\n"


def complete(port, prompt, n_predict, temperature=0.0, seed=42):
    return http_json(f"http://127.0.0.1:{port}/completion", {
        "prompt": prompt,
        "n_predict": n_predict,
        "temperature": temperature,
        "top_k": 1,
        "seed": seed,
        "cache_prompt": False,
        "stream": False,
    })


FILLER = (
    "The audit dashboard tracks every generated pick from emission through resolution. "
    "Each pick carries a strategy key, an asset class, an entry, a take profit, a stop "
    "loss and a horizon. A resolver walks the open book every few minutes, checks the "
    "latest bar for a touch of either bracket, and records the exit with the reason. "
    "Picks that never touch a bracket fall back to a time exit at the horizon boundary. "
)


# --- executed code-quality test: the model must produce runnable Python that passes asserts.
# A 16-item arithmetic quiz is too coarse to notice expert pruning damage; this is not.
CODE_TESTS = [
    ("Write a Python function `def norm(nums):` that returns each number divided by the "
     "maximum of the list. Reply with code only, no markdown fences, no explanation.",
     "assert norm([1.0, 2.0, 4.0]) == [0.25, 0.5, 1.0]"),
    ("Write a Python function `def runs(s):` that returns a list of (char, count) "
     "run-length pairs for s. Reply with code only, no fences.",
     "assert runs('aaabbc') == [('a', 3), ('b', 2), ('c', 1)]"),
    ("Write a Python function `def depth(s):` that returns the maximum nesting depth of "
     "parentheses in s, ignoring all other characters. Reply with code only.",
     "assert depth('(a(b)c)') == 2"),
    ("Write a Python function `def topk(d, k):` that returns the k keys with the largest "
     "values, sorted by value descending then key ascending. Reply with code only.",
     "assert topk({'a': 1, 'b': 3, 'c': 3, 'd': 2}, 2) == ['b', 'c']"),
]


def _clean_code(src):
    lines = (src or "").strip().splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines)


def run_code_test(src, checks):
    code = _clean_code(src)
    if "def " not in code:
        return 0, "no function definition in reply"
    prog = code + "\n\n" + checks + "\nprint('OK')\n"
    try:
        p = subprocess.run([sys.executable, "-c", prog], capture_output=True, timeout=15)
    except subprocess.TimeoutExpired:
        return 0, "timeout"
    if p.returncode == 0 and b"OK" in p.stdout:
        return 1, ""
    return 0, (p.stderr.decode(errors="replace") or p.stdout.decode(errors="replace"))[-300:]


def run_variant(model_key, variant, port, args):
    log_path = f"/tmp/flag_sweep_{model_key}_{variant}.log"
    print(f"[{model_key}/{variant}] starting", flush=True)
    t0 = time.time()
    proc, log = start_server(model_key, variant, port, log_path, args.kv,
                             args.ctx, args.draft, args.spec_type, args.ngl, args.gguf)
    load_s = time.time() - t0
    try:
        # --- warmup
        p = apply_template(port, [{"role": "user", "content": "Say hello."}])
        complete(port, p, 32)

        # --- decode speed (short prompt, 220 tokens)
        prompt = apply_template(port, [
            {"role": "system", "content": "You are a precise assistant."},
            {"role": "user", "content": "Write a compact technical paragraph about "
                                        "walk-forward validation and why it beats a "
                                        "single in-sample backtest."},
        ])
        tps, samples = [], []
        for i in range(3):
            r = complete(port, prompt, args.n_predict, seed=42 + i)
            t = r.get("timings", {})
            samples.append(t.get("predicted_per_second", 0.0))
            tps = t
            if i == 0:
                first_text = r.get("content", "")[:120]
        decode = statistics.median(samples)

        # --- prompt speed on a long prompt (default ~1k tokens, raise for depth tests)
        long_prompt = apply_template(port, [
            {"role": "user",
             "content": FILLER * args.filler + "\nSummarise the resolver loop above in one sentence."},
        ])
        pp = complete(port, long_prompt, 1)
        ppt = pp.get("timings", {})

        # --- quality control (same quiz, temp 0)
        correct, detail = 0, []
        if args.quiz:
            for q, want in QUIZ:
                qp = apply_template(port, [{"role": "user", "content": q}])
                r = complete(port, qp, args.quiz_tokens, temperature=0.0)
                ans = (r.get("content") or "").strip()
                norm = ans.lower().replace(",", "").replace("$", "")
                ok = want in norm
                correct += ok
                detail.append({"q": q[:40], "want": want, "got": ans[:120], "ok": ok})

        # --- executed code test (real capability, not multiple-choice luck)
        code_pass, code_detail = 0, []
        if args.code_test:
            for cp_prompt, cp_checks in CODE_TESTS:
                cp = apply_template(port, [{"role": "user", "content": cp_prompt}])
                r = complete(port, cp, args.code_tokens, temperature=0.0)
                src = (r.get("content") or "").strip()
                ok, err = run_code_test(src, cp_checks)
                code_pass += ok
                code_detail.append({"ok": bool(ok), "err": err[:200], "src": src[:400]})

        n_ctx = tps.get("n_prompt", 0)
        rec = {
            "model": MODELS[model_key][1],
            "variant": variant,
            "flags": ["-kv", args.kv] + VARIANTS[variant]
                     + (["--spec-type", args.spec_type] if args.spec_type else [])
                     + (["-md", args.draft] if args.draft else []),
            "load_s": round(load_s, 1),
            "decode_tps": round(decode, 2),
            "decode_samples": [round(x, 2) for x in samples],
            "first_text": first_text,
            "prompt_tokens": ppt.get("prompt_n", 0),
            "prefill_tps": round(ppt.get("prompt_per_second", 0.0), 2),
            "quiz": f"{correct}/{len(QUIZ)}" if args.quiz else None,
            "quiz_detail": detail,
            "code": f"{code_pass}/{len(CODE_TESTS)}" if args.code_test else None,
            "code_detail": code_detail,
            "n_expert_used": tps.get("n_expert_used"),
            "model_path": args.gguf or MODELS[model_key][0],
            "ngl": args.ngl,
        }
        print(json.dumps({k: rec[k] for k in
                          ("variant", "decode_tps", "prefill_tps", "quiz", "code",
                           "load_s")}), flush=True)
        return rec
    finally:
        stop_server(proc, log, port)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="coder30",
                    help="coder30 | qwen35 | qwen30 | both | all")
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS))
    ap.add_argument("--port", type=int, default=8117)
    ap.add_argument("--n-predict", type=int, default=220)
    ap.add_argument("--kv", default="q8_0", choices=["q8_0", "f16"],
                    help="KV cache type (q8_0 matches Ollama; f16 needed for -fa off)")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--filler", type=int, default=12,
                    help="repeat count for the long prompt (12 ~= 1k tokens, 200 ~= 17k)")
    ap.add_argument("--draft", default=None,
                    help="model key to use as a speculative-decoding draft (e.g. qwen3_4b)")
    ap.add_argument("--spec-type", default=None,
                    help="draft-simple | ngram-simple | draft-mtp ... (required to enable speculation)")
    ap.add_argument("--quiz", action="store_true")
    ap.add_argument("--quiz-tokens", type=int, default=200)
    ap.add_argument("--code-test", action="store_true",
                    help="run 4 executed Python tasks (real quality gate)")
    ap.add_argument("--code-tokens", type=int, default=300)
    ap.add_argument("--ngl", type=int, default=99, help="GPU layers (0 = CPU only)")
    ap.add_argument("--gguf", default=None,
                    help="path to a derived GGUF copy (original blob is never modified)")
    ap.add_argument("--out", default="/tmp/flag_sweep.json")
    args = ap.parse_args()

    if args.model == "both":
        models = ["coder30", "qwen35"]
    elif args.model == "all":
        models = ["coder30", "qwen35", "qwen30", "gptoss20"]
    else:
        models = [args.model]

    for m in models:
        if m not in MODELS:
            sys.exit(f"unknown model {m}")

    results = []
    for m in models:
        for v in args.variants:
            if v not in VARIANTS:
                sys.exit(f"unknown variant {v}")
            try:
                results.append(run_variant(m, v, args.port, args))
            except Exception as e:
                print(f"[{m}/{v}] FAILED: {e}", flush=True)
                results.append({"model": MODELS[m][1], "variant": v, "error": str(e)})
            with open(args.out, "w") as f:
                json.dump(results, f, indent=2)

    print(f"\nwrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
