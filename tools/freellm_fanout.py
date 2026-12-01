#!/usr/bin/env python3
"""Fan one prompt out to every reachable free LLM provider in parallel.

WHY THIS EXISTS
---------------
`~/freellm.txt` is a freellmapi export: 86 keys, one per platform, each record
only {platform, key, label}. No base URL, no model name — so a key alone is not
enough to call anything. This driver carries the endpoint and a model fallback
list for the providers that speak the OpenAI chat-completions schema, and skips
the rest rather than guessing.

It is a REVIEW tool, not an oracle: the point is independent disagreement on a
diagnosis, so results are written per-provider and never merged into a single
"consensus" that hides which model said what. Every reply keeps its provenance.

Usage
    python3 tools/freellm_fanout.py --prompt-file /tmp/p.txt
    python3 tools/freellm_fanout.py --prompt "..." --out-dir /tmp/out
    python3 tools/freellm_fanout.py --list
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

KEYFILE = Path(os.path.expanduser("~/freellm.txt"))
DEFAULT_OUT = Path("/tmp/freellm_out")

# provider -> (endpoint, [models to try in order], extra headers)
PROVIDERS: dict[str, tuple[str, list[str], dict]] = {
    # Model names verified 2026-12-01 against each provider's live /models endpoint.
    # Hardcoded guesses rot fast: every one of the original lists 404'd.
    "groq": (
        "https://api.groq.com/openai/v1/chat/completions",
        ["llama-3.3-70b-versatile"],
        {},  # 403 error 1010 at Cloudflare - blocked from this IP, not a key problem
    ),
    "cerebras": (
        "https://api.cerebras.ai/v1/chat/completions",
        ["gpt-oss-120b", "qwen-3.8-27b"],
        {},
    ),
    "nvidia": (
        "https://integrate.api.nvidia.com/v1/chat/completions",
        ["minimaxai/minimax-m3.1-flash", "moonshotai/kimi-k3.1-pro", "google/gemma-3-12b-it"],
        {},
    ),
    "mistral": (
        "https://api.mistral.ai/v1/chat/completions",
        ["ministral-14b-latest", "codestral-latest", "ministral-3b-latest"],
        {},
    ),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        ["stepfun/step-5", "inclusionai/ling-3.2-air"],
        {"HTTP-Referer": "https://github.com/eltonaguiar", "X-Title": "freellm-fanout"},
    ),
    "siliconflow": (
        "https://api.siliconflow.cn/v1/chat/completions",
        ["Qwen/Qwen3.8-27B"],
        {},  # 401 token invalid as of 2026-12-01
    ),
    "huggingface": (
        "https://router.huggingface.co/v1/chat/completions",
        ["Qwen/Qwen3.8-27B", "deepseek-ai/DeepSeek-V4.1-Flash-1017", "moonshotai/Kimi-K3.1-Pro"],
        {},  # 402 pre-paid credits required as of 2026-12-01
    ),
    "zhipu": (
        "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        ["glm-4.7", "glm-5", "glm-4.5-air"],
        {},
    ),
    "llm7": (
        "https://api.llm7.io/v1/chat/completions",
        ["Qwen3.8-Flash", "anthropic/claude-opus-4-6"],
        {},
    ),
    "cohere": (
        "https://api.cohere.ai/compatibility/v1/chat/completions",
        ["command-a-03-2025", "command-a-reasoning-08-2025", "c4ai-aya-expanse-32b"],
        {},
    ),
}


def load_keys() -> dict[str, str]:
    if not KEYFILE.exists():
        return {}
    data = json.loads(KEYFILE.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for rec in data.get("keys", []):
        p = (rec.get("platform") or "").strip().lower()
        k = (rec.get("key") or "").strip()
        if p and k and p not in out:
            out[p] = k
    return out


def call(provider: str, key: str, model: str, prompt: str, timeout: int = 120) -> str:
    endpoint, _, extra = PROVIDERS[provider]
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_tokens": 1400,
    }).encode()
    req = urllib.request.Request(endpoint, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {key}")
    for k, v in extra.items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode())
    # Some gateways return a null content with finish_reason=length or a tool call,
    # which used to crash the reporter on len(None). Treat it as a failed call.
    content = (payload.get("choices") or [{}])[0].get("message", {}).get("content")
    if not content:
        raise ValueError("empty content in response")
    return content


def run_one(provider: str, key: str, prompt: str) -> dict:
    last = ""
    for model in PROVIDERS[provider][1]:
        try:
            txt = call(provider, key, model, prompt)
            return {"provider": provider, "model": model, "ok": True, "text": txt}
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="ignore")[:200]
            last = f"HTTP {e.code}: {detail}"
            if e.code in (400, 404):
                continue          # model name wrong, try the next one
            break
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            break
    return {"provider": provider, "model": "", "ok": False, "error": last}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt")
    ap.add_argument("--prompt-file")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--only", nargs="*", help="restrict to these platforms")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)

    keys = load_keys()
    if not keys:
        print(f"no keys found in {KEYFILE}")
        return 2

    usable = [p for p in keys if p in PROVIDERS]
    if args.only:
        usable = [p for p in usable if p in args.only]

    if args.list:
        print(f"keys in file: {len(keys)}")
        print(f"callable (endpoint known): {len(usable)}")
        for p in sorted(usable):
            print(f"  {p:14s} models: {', '.join(PROVIDERS[p][1])}")
        missing = sorted(p for p in keys if p not in PROVIDERS)
        print(f"\nno endpoint in this driver ({len(missing)}): {', '.join(missing)}")
        return 0

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    if not prompt:
        ap.print_help()
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"fanning out to {len(usable)} provider(s): {', '.join(sorted(usable))}\n")
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_one, p, keys[p], prompt): p for p in usable}
        for fut in as_completed(futures):
            r = fut.result()
            results.append(r)
            status = (f"OK ({len(r.get('text') or '')} chars, {r['model']})"
                      if r["ok"] else f"FAIL {r['error'][:90]}")
            print(f"  {r['provider']:14s} {status}")

    ok = [r for r in results if r["ok"]]
    for r in ok:
        (out_dir / f"{r['provider']}__{r['model'].replace('/', '_')}.md").write_text(
            r["text"], encoding="utf-8")
    (out_dir / "_summary.json").write_text(json.dumps(
        [{k: v for k, v in r.items() if k != "text"} | {"chars": len(r.get("text", ""))}
         for r in results], indent=1), encoding="utf-8")

    print(f"\n{len(ok)}/{len(usable)} responded. Written to {out_dir}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
