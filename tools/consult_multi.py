#!/usr/bin/env python3
"""consult_multi.py — Multi-provider AI consult tool.

Wraps 9 free/paid LLM providers behind one CLI so multi-AI fan-outs and
single-provider consults share one well-tested code path.

Providers (alphabetical):
    cerebras       Cerebras inference (free key) — fast Llama/Qwen
    cloudflare     Cloudflare Workers AI — many open-source models
    fireworks      Fireworks AI (free key) — Llama / DeepSeek / Qwen / Mixtral
    gemini_api     Google Gemini direct REST (free key) — flash + pro
    github_models  GitHub Models (free quota on github_pat tokens) — GPT-4o, o1, Llama
    groq           Groq (free key) — fastest Llama-3.3 / Mixtral / Gemma
    huggingface    HuggingFace Inference Router (free hf_ token)
    nvidia         NVIDIA NIM (free key) — DeepSeek, Kimi, GLM, Nemotron, GPT-OSS
    together       Together AI (free key) — Llama-405B, DeepSeek-V3, Qwen

Key resolution: env vars FIRST (NVIDIA_API_KEY etc.), then ~/dbpasses.txt as
a fallback parser. The dbpasses.txt file is gitignored and stays in
/home/eaguiar2015 — NEVER committed.

Usage:
    python3 tools/consult_multi.py --list
    python3 tools/consult_multi.py --probe            # live health, all providers
    python3 tools/consult_multi.py --probe nvidia,nous
    python3 tools/consult_multi.py --provider groq --model llama-3.3-70b-versatile \
        --prompt "What is 2+2?"
    python3 tools/consult_multi.py --provider nvidia --model moonshotai/kimi-k2.6 \
        --prompt-file /tmp/q.md
    python3 tools/consult_multi.py --fanout diverse5 --prompt-file /tmp/q.md \
        --out-dir /tmp/fanout_results

Fan-out presets (single prompt → all peers; aggregated to one dir):
    diverse5       1× each of nvidia/kimi, cloudflare/llama, groq/llama, gemini/pro, cerebras/llama
    fast4          groq/llama-instant, cerebras/llama, fireworks/llama, gemini/flash
    reasoning4     nvidia/kimi, gemini/pro, together/llama-405b, fireworks/deepseek
    all9           one model per provider (defaults below)

A `leakage-context block` is mandatory in prompts about asset-class or pick
performance. See .claude/skills/consult-nvidia-models/SKILL.md for the template.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Key loading
# ---------------------------------------------------------------------------
_KEYS_FILE = Path.home() / "dbpasses.txt"

# Probe prompt: short enough that a 32-token budget is a real answer even for a reasoning
# model, so "empty completion" here means the provider is broken, not that we starved it.
PROBE_PROMPT = "Reply with the single word: ok"

# PATTERNS, not label strings. ~/dbpasses.txt is a human notebook: entries get renamed
# between sessions ("TOGETHER API KEY- DEC52026 (keyid_...)",
# "GITHUB MODELS API KEY_DEC52026 - December 5 2026:", "GOOGLE GEMINI API KEY ALT2:"),
# and values carry inline commentary ("AQ.Ab8...--xy        # in kilo.jsonc (...)").
# Exact-string matching therefore reported a key as MISSING while it sat in the file:
# measured 2026-12-07 — together, deepinfra, cloudflare and github_models all resolved to
# nothing, so four providers were written off as dead accounts when they were never called.
# Each env name maps to anchored regexes, most-preferred first.
_KEY_PATTERNS = {
    # env-var name : label regexes in dbpasses.txt that precede the key
    "NVIDIA_API_KEY":     (r"^NVIDIA:$",),
    "NVIDIA_API_KEY_ALT": (r"^NVIDIA ALT KEY:$",),
    "GROQ_API_KEY":       (r"^GROQ FREE KEY:$", r"^GROQ_API_KEY$"),
    "GEMINI_API_KEY":     (r"^GOOGLE GEMINI API KEY:$",),
    "GEMINI_API_KEY_ALT": (r"^GOOGLE GEMINI API KEY ALT2:$",
                           r"^GOOGLE GEMINI API KEY ALT:$",
                           r"^GOOGLE GEMIINI API KEY ALT:$"),  # sic — file has typo
    "GITHUB_MODELS_KEY":  (r"^GITHUB MODELS API KEY.*:$",),
    "GITHUB_MODELS_KEY2": (r"^GITHUB MODELS API KEY2:$",),
    "TOGETHER_API_KEY":   (r"^TOGETHER .*API KEY.*$",),
    "TOGETHER_API_KEY_ALT": (r"^TOGETHER AI API KEY ALT:$",),
    "CEREBRAS_API_KEY":   (r"^CEREBRAS_FREE_API_KEY:$",),
    "HF_API_TOKEN":       (r"^HUGGING_FACE_TOKEN",),
    "HF_API_TOKEN_ALT":   (r"^HUGGING_FACE_TOKEN ALT",),
    "HF_API_TOKEN_ALT2":  (r"^HUGGINF_FACE TOKEN ALT2",),  # sic — file typo
    "FIREWORKS_API_KEY":  (r"^FIREWORKS FREE API KEY.*:$",),
    "FIREWORKS_API_KEY_ALT": (r"^FIREWORKS FREE API KEY ALT:$",),
    "DEEPINFRA_API_KEY":  (r"^DEEPINFRA API KEY.*:$",),
    "DEEPINFRA_API_KEY_ALT": (r"^DEEPINFRA API KEY ALT:$",),
    "NOUS_API_KEY":       (r"^NOUS API KEY.*$",),
    "NOUS_API_KEY_ALT":   (r"^NOUS API KEY ALT.*$",),
    "MISTRAL_API_KEY":    (r"^MISTRAL[ _]API[ _]KEY.*:$",),
    "MISTRAL_API_KEY_ALT": (r"^MISTRAL[ _]API[ _]KEY ALT:$",),
    "AIMLAPI_FREE_KEY":   (r"^AIMLAPI\.COM$",),
    "AIMLAPI_PAID_KEY":   (r"^AIMLAPIKEY PAID.*:$",),
    "HYPEREAL_API_KEY":   (r"^HYPEREAL CLOUD API KEY:$",),
    "HYPEREAL_API_KEY_ALT": (r"^HYPEREAL CLOUD API KEY 2:$",),
    "CF_ACCOUNT_ID":      (r"^Cloudflare account iD:$",),
    # The old "Cloudflare API key:" entry now reads "Cloudflare API key: ROTATED ON DEC 5
    # 2026" (no key on the next line at all), so the live credential is the gateway token.
    "CF_API_TOKEN":       (r"^CLOUDFLARE GATEWAY API EDIT TOKEN$",
                           r"^Cloudflare API key:$"),
    "XIAOMI_MIMO_TOKEN_PLAN": (r"^XIAOMI_MIMO_TOKEN_PLAN",),
}
_keys_cache: dict[str, str] = {}


def _sanitize_key(raw: str) -> str:
    """The credential token on a dbpasses.txt value line, with note-noise removed.

    A value line is free text. The Gemini key was stored as
        AQ.Ab8...--xy        # in kilo.jsonc (works native+openai-compat, quota <10>)
    i.e. 70 characters of commentary were part of the "key" and the URL came out as
    "...?key=AQ.Ab8...xy        " — urllib refused it ("URL can't contain control
    characters") and the provider was reported as a malformed key. Cut at '#', keep the
    first whitespace-delimited token, and drop wrapping quotes/commas left by prose.
    """
    head = raw.split("#", 1)[0]
    toks = head.split()
    if not toks:
        return ""
    return toks[0].strip("\"'`,;")


def _load_keys() -> None:
    """Populate the in-memory cache. File FIRST (canonical credential store),
    env vars only as fallback.

    Rationale: env vars in the user's shell can be stale (rotated keys
    from old sessions) and silently shadow the live values in
    ~/dbpasses.txt — that bit us 2026-05-25 when several providers
    returned HTTP 403 because stale env keys were tried instead of the
    file. The file is the authoritative source; env is the override of
    last resort.
    """
    if _keys_cache:
        return
    # File FIRST — line N is a label, the first usable token within the next 3 lines is
    # the value (a label line may also carry prose, and values may carry a '# note').
    if _KEYS_FILE.exists():
        try:
            lines = _KEYS_FILE.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for env_name, patterns in _KEY_PATTERNS.items():
            found = False
            for i, line in enumerate(lines):
                s = line.strip()
                if not s or not any(re.match(p, s, re.I) for p in patterns):
                    continue
                for j in range(i + 1, min(i + 4, len(lines))):
                    v = _sanitize_key(lines[j])
                    # A bare label line ends with ':' — that is the next entry, not this value.
                    if v and not v.endswith(":") and not re.match(r"^[A-Z][A-Z0-9 _().\-]{6,}:$", v):
                        _keys_cache[env_name] = v
                        found = True
                        break
                if found:
                    break
    # Env as fallback (only fills in missing keys)
    for k in _KEY_PATTERNS:
        if k not in _keys_cache:
            v = os.environ.get(k)
            if v:
                _keys_cache[k] = _sanitize_key(v)


def _get_key(name: str) -> Optional[str]:
    _load_keys()
    return _keys_cache.get(name)


# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------
# Each entry: callable(model, prompt, max_tokens, timeout) -> str | raises.

def _post_openai_compat(url: str, key: str, model: str, prompt: str,
                         max_tokens: int = 1500, timeout: int = 90) -> str:
    """Standard OpenAI chat-completions POST. Returns assistant content."""
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 # 2026-05-25: Groq/Cerebras/Together reject the default
                 # `Python-urllib/3.X` UA with 403. Send a real UA instead.
                 "User-Agent": "consult-multi/1.0 (curl-compat)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return _content_of(data)


def _content_of(data: dict) -> str:
    """Assistant text, tolerating the shapes current models actually return.

    2026-12-07 fan-out: gpt-oss-20b and qwen4-35b returned `message.content = null` with the
    text in `reasoning_content` / `reasoning`. The old `[0]["message"]["content"]` then wrote a
    0-byte file for groq and raised `TypeError: data must be str, not NoneType` for nous — two
    live providers reported as broken by a parser that assumed one shape. An empty completion
    is now an explicit error saying what to change, never a silent empty answer.
    """
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = msg.get("content")
    if not isinstance(content, str) or not content.strip():
        for key in ("reasoning_content", "reasoning"):
            alt = msg.get(key)
            if isinstance(alt, str) and alt.strip():
                content = alt
                break
    if not isinstance(content, str) or not content.strip():
        if isinstance(choice.get("text"), str) and choice["text"].strip():
            content = choice["text"]
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError(
            "empty completion (finish_reason=%s): raise --max-tokens, the model spent the "
            "budget on reasoning before emitting content" % choice.get("finish_reason"))
    return content


def _call_nvidia(model, prompt, max_tokens=1500, timeout=90):
    key = _get_key("NVIDIA_API_KEY") or _get_key("NVIDIA_API_KEY_ALT")
    if not key:
        raise RuntimeError("NVIDIA_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_groq(model, prompt, max_tokens=1500, timeout=90):
    key = _get_key("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.groq.com/openai/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_cerebras(model, prompt, max_tokens=1500, timeout=90):
    key = _get_key("CEREBRAS_API_KEY")
    if not key:
        raise RuntimeError("CEREBRAS_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.cerebras.ai/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_together(model, prompt, max_tokens=1500, timeout=90):
    key = _get_key("TOGETHER_API_KEY") or _get_key("TOGETHER_API_KEY_ALT")
    if not key:
        raise RuntimeError("TOGETHER_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.together.xyz/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_fireworks(model, prompt, max_tokens=1500, timeout=90):
    key = _get_key("FIREWORKS_API_KEY") or _get_key("FIREWORKS_API_KEY_ALT")
    if not key:
        raise RuntimeError("FIREWORKS_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.fireworks.ai/inference/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_github_models(model, prompt, max_tokens=1500, timeout=90):
    """GitHub Models — OpenAI-compatible. The Azure-hosted host
    (models.inference.ai.azure.com) no longer resolves and made every call a DNS error, which
    read as a dead key; models.github.ai is the live endpoint. From this network that host
    answers 200 with a non-JSON body, so the provider is still unusable here — but it now
    fails on the response, not on a stale hostname."""
    key = _get_key("GITHUB_MODELS_KEY") or _get_key("GITHUB_MODELS_KEY2")
    if not key:
        raise RuntimeError("GITHUB_MODELS_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://models.github.ai/inference/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_huggingface(model, prompt, max_tokens=1500, timeout=90):
    """HF Router — OpenAI-compatible. Each HF account has its own monthly
    free credit pool, so cycle through all 3 keys on 402 (each could be a
    separate account). 2026-05-25: legacy api-inference.huggingface.co is
    DNS-unresolvable from this network; only the router is usable."""
    keys = [k for k in (_get_key("HF_API_TOKEN"),
                         _get_key("HF_API_TOKEN_ALT"),
                         _get_key("HF_API_TOKEN_ALT2")) if k]
    if not keys:
        raise RuntimeError("no HF_API_TOKEN* in env or ~/dbpasses.txt")
    last_exc = None
    for key in keys:
        try:
            return _post_openai_compat(
                "https://router.huggingface.co/v1/chat/completions",
                key, model, prompt, max_tokens, timeout)
        except urllib.error.HTTPError as exc:
            # On 402 (payment required) and 429 (rate limit) try the next key;
            # any other status surfaces immediately.
            if exc.code in (402, 429):
                last_exc = exc
                continue
            raise
    raise last_exc or RuntimeError("all HF keys exhausted")


def _call_deepinfra(model, prompt, max_tokens=1500, timeout=90):
    """Deep Infra — OpenAI-compatible. CAUTION: provider stops free models
    when balance hits 0, so prefer the smallest free-tier models.
    2026-05-25: primary key dead (401); preferring alt."""
    key = _get_key("DEEPINFRA_API_KEY_ALT") or _get_key("DEEPINFRA_API_KEY")
    if not key:
        raise RuntimeError("DEEPINFRA_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.deepinfra.com/v1/openai/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_nous(model, prompt, max_tokens=1500, timeout=90):
    """Nous Research Portal — OpenAI-compatible. CAUTION: free models only.
    User flagged: balance=0 stops free access."""
    key = _get_key("NOUS_API_KEY") or _get_key("NOUS_API_KEY_ALT")
    if not key:
        raise RuntimeError("NOUS_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://inference-api.nousresearch.com/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_mistral(model, prompt, max_tokens=1500, timeout=90):
    """Mistral AI direct REST — OpenAI-compatible."""
    key = _get_key("MISTRAL_API_KEY") or _get_key("MISTRAL_API_KEY_ALT")
    if not key:
        raise RuntimeError("MISTRAL_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.mistral.ai/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_aimlapi(model, prompt, max_tokens=1500, timeout=90):
    """AIMLAPI.com — OpenAI-compatible gateway aggregating many providers.
    Prefer the FREE key first (the PAID key has a $20 limit that we
    should preserve for genuine paid-only models)."""
    key = _get_key("AIMLAPI_FREE_KEY") or _get_key("AIMLAPI_PAID_KEY")
    if not key:
        raise RuntimeError("AIMLAPI_FREE_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.aimlapi.com/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_hypereal(model, prompt, max_tokens=1500, timeout=90):
    """Hypereal Cloud (https://hypereal.cloud/) — OpenAI-compatible frontier-
    model proxy. Hosts Claude Opus 4.7, GPT-5.5, Gemini 3.5, Kimi K2.6, GLM 5.1,
    DeepSeek V4 Pro, Qwen3 Max, etc. NOTE: paid service, requires $2 min credit
    balance. Anthropic models route via /v1/messages (Anthropic format), not
    /v1/chat/completions. 2026-05-25: keys present but account balance=0 so
    all calls return 'insufficient_credits'."""
    key = _get_key("HYPEREAL_API_KEY") or _get_key("HYPEREAL_API_KEY_ALT")
    if not key:
        raise RuntimeError("HYPEREAL_API_KEY not in env or ~/dbpasses.txt")
    return _post_openai_compat(
        "https://api.hypereal.cloud/v1/chat/completions",
        key, model, prompt, max_tokens, timeout)


def _call_gemini_api(model, prompt, max_tokens=1500, timeout=90):
    """Google Gemini's REST API uses key in query param, not header."""
    key = _get_key("GEMINI_API_KEY") or _get_key("GEMINI_API_KEY_ALT")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not in env or ~/dbpasses.txt")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent?key={key}")
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_tokens,
                              "temperature": 0.3},
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "consult-multi/1.0 (curl-compat)"},
    )
    # Free-tier Gemini answers 503 — not 429 — when the per-minute window is spent, so a
    # fan-out lost this peer at random: measured 2026-12-08, 5/5 isolated calls succeeded at 1s
    # spacing while the same model 503'd twice as the 5th call of a fan-out. One retry after a
    # pause separates "busy for a second" from "blocked", without masking a real refusal.
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in (429, 503):
                raise
            time.sleep(3)
    cands = data.get("candidates") or []
    if not cands:
        raise RuntimeError("no candidates (blocked=%s): %s" % (
            (data.get("promptFeedback") or {}).get("blockReason"),
            json.dumps(data.get("promptFeedback") or {})[:200]))
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    if not text.strip():
        raise RuntimeError("empty completion (finishReason=%s)" % cands[0].get("finishReason"))
    return text


def _call_cloudflare(model, prompt, max_tokens=1500, timeout=90):
    """Cloudflare Workers AI — distinct API shape (no /chat/completions path)."""
    acct = _get_key("CF_ACCOUNT_ID")
    key = _get_key("CF_API_TOKEN")
    if not (acct and key):
        raise RuntimeError("CF_ACCOUNT_ID and CF_API_TOKEN required")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
    payload = json.dumps({
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, method="POST",
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("success"):
        raise RuntimeError(f"CF error: {data.get('errors')}")
    result = data.get("result") or {}
    if isinstance(result, dict):
        return result.get("response") or json.dumps(result)[:2000]
    if isinstance(result, list) and result:
        return result[0].get("response") or str(result)[:2000]
    return str(result)[:2000]


PROVIDERS = {
    # Defaults are models CONFIRMED to answer a completion, not merely to appear in the
    # provider's /v1/models listing — 2026-12-07 sweep: nvidia listed
    # google/gemma-3-12b-it and returned 404 for it, so the listing is not an entitlement
    # check. Override with --model for the full list.
    "nvidia":        (_call_nvidia,        "nvidia/nemotron-3.5-bolt-e4b"),
    "groq":          (_call_groq,          "openai/gpt-oss-20b"),
    "cerebras":      (_call_cerebras,      "gpt-oss-120b"),
    "together":      (_call_together,      "openai/gpt-oss-120b"),
    "fireworks":     (_call_fireworks,     "accounts/fireworks/models/kimi-k2p5"),
    "github_models": (_call_github_models, "gpt-4o-mini"),
    "huggingface":   (_call_huggingface,   "openai/gpt-oss-20b"),
    "gemini_api":    (_call_gemini_api,    "gemini-2.5-flash"),
    "cloudflare":    (_call_cloudflare,    "@cf/meta/llama-3.1-8b-instruct"),
    "deepinfra":     (_call_deepinfra,     "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo"),
    "nous":          (_call_nous,          "qwen/qwen4-35b-a3b"),
    "mistral":       (_call_mistral,       "mistral-small-latest"),
    "aimlapi":       (_call_aimlapi,       "alibaba/qwen4-35b-a3b"),
    "hypereal":      (_call_hypereal,      "gpt-5.5-instant"),
}

# Why a provider with a key can still fail. A DATED SNAPSHOT of the last completion sweep —
# it is not re-measured on `--list`, so treat it as the last known diagnosis and run
# `--probe` (or one real call) before believing any line here. Measured 2026-12-08: groq was
# still listed as live from the 12-07 sweep while both of its notebook keys returned 401, i.e.
# the column asserted health instead of measuring it — the exact defect this tool exists to
# avoid. Keep the diagnosis, drop the word "live" unless the date is today's.
_PROVIDER_STATUS = {
    "nvidia":        "live (completion verified)",
    "groq":          "key REVOKED upstream: 401 on both notebook entries (2026-12-08) — needs a new key, not a parser fix",
    "together":      "live (completion verified, key only parsed after the regex fix)",
    "nous":          "live (completion verified)",
    "gemini_api":    "live — but NOT via `gemini-flash-latest`: that alias returned 503 while gemini-2.5-flash answered, so the default was switched 2026-12-08 (key only sanitised after the '# note' fix)",
    "mistral":       "key valid; free tier returns 429 under load, retry later",
    "cerebras":      "account: 402 payment required (free quota gone) — key is fine",
    "huggingface":   "account: 402 pre-paid credits required for Inference Providers",
    "deepinfra":     "account: 402 positive balance required",
    "aimlapi":       "account: 403 ALL_TIME_LIMIT_EXCEEDED on the free key",
    "hypereal":      "account: 402, balance 199 of the 200-credit minimum",
    "fireworks":     "no key in ~/dbpasses.txt",
    "cloudflare":    "token is an AI-Gateway edit token; Workers-AI run may still 403",
    "github_models": "endpoint fixed to models.github.ai; answers here with a non-JSON body",
}


# ---------------------------------------------------------------------------
# Fan-out presets
# ---------------------------------------------------------------------------
FANOUTS = {
    # Presets carry ONLY providers whose default model answered a real completion in the
    # 2026-12-07 sweep. Every preset used to include at least one 402/403/404 account, so a
    # "fan-out" silently returned fewer opinions than it claimed (diverse5 was 1 of 5 live).
    #
    # 2026-12-08: groq's key was revoked upstream (401 on every notebook entry), which left
    # four live ACCOUNTS — nvidia, together, nous, gemini_api. A 5-peer preset therefore has
    # to reuse one account. The 5th slot is a DIFFERENT MODEL on that account, so an outage,
    # a balance block or a bad deploy still takes out two peers at once: these presets measure
    # model diversity, not vendor independence. Restore a fifth account by pasting a working
    # groq/mistral key, not by trusting this list.
    "diverse5": [
        ("nvidia",     "nvidia/nemotron-3.5-bolt-e4b"),
        ("nous",       "qwen/qwen4-35b-a3b"),
        ("together",   "openai/gpt-oss-120b"),
        ("gemini_api", "gemini-2.5-flash"),
        # was groq/openai/gpt-oss-20b. gemini-2.5-flash-lite is a smaller model of the same
        # vendor as the peer above; probed live 2026-12-08.
        ("gemini_api", "gemini-2.5-flash-lite"),
    ],
    "fast4": [
        # was groq/openai/gpt-oss-20b; nous/openai/gpt-oss-120b keeps four distinct accounts.
        ("nous",       "openai/gpt-oss-120b"),
        ("nvidia",     "nvidia/nemotron-3.5-bolt-e4b"),
        ("together",   "openai/gpt-oss-120b"),
        ("gemini_api", "gemini-2.5-flash"),
    ],
    "reasoning4": [
        # 2026-12-08: this preset shipped two 404s. nvidia/nemotron-3.5-ultra-550b-a55b is not
        # served on our NIM tier, and gemini-pro-latest 429s on the free key, so a "reasoning"
        # panel returned 2 of 4. Both replaced with models that answered a real completion.
        ("nvidia",     "nvidia/nemotron-3.5-bolt-e4b"),
        ("together",   "deepseek-ai/DeepSeek-V4.1-Flash"),
        ("nous",       "qwen/qwen4-35b-a3b"),
        ("gemini_api", "gemini-2.5-flash"),
    ],
    # The full panel includes quota-blocked providers — they'll record ERROR
    # entries but the run continues. Use this when you want maximum diversity
    # and don't mind partial misses.
    "all": [(name, default) for name, (_, default) in PROVIDERS.items()],
}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                  formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="List providers + default models")
    ap.add_argument("--provider", help="Single-provider call: " + ",".join(PROVIDERS))
    ap.add_argument("--model", help="Override default model for --provider")
    ap.add_argument("--prompt", help="Prompt string (use --prompt-file for longer)")
    ap.add_argument("--prompt-file", help="Path to prompt file")
    ap.add_argument("--fanout", help="Fan-out preset: " + ",".join(FANOUTS))
    ap.add_argument("--probe", nargs="?", const="all", metavar="PROVIDERS",
                    help="Live 1-line completion per provider (comma-separated, or omit for "
                         "all). The only honest source for provider health — _PROVIDER_STATUS "
                         "is a dated snapshot.")
    ap.add_argument("--out-dir", default="/tmp/consult_multi",
                     help="Where fan-out writes per-peer responses (default /tmp/consult_multi)")
    ap.add_argument("--max-tokens", type=int, default=1500)
    ap.add_argument("--timeout", type=int, default=90)
    args = ap.parse_args()

    if args.list:
        _load_keys()
        # has_key is LIVE (the key is read now); the trailing column is a DATED SNAPSHOT.
        # Do not read "live" here as a measurement of today — --probe does that.
        print(f"{'provider':<14}{'has_key':>9}  default_model")
        print(f"  (has_key is live; status is the last-known snapshot — run --probe to measure)")
        print("-" * 78)
        key_for_provider = {
            "nvidia": ("NVIDIA_API_KEY",), "groq": ("GROQ_API_KEY",),
            "cerebras": ("CEREBRAS_API_KEY",),
            "together": ("TOGETHER_API_KEY",),
            "fireworks": ("FIREWORKS_API_KEY",),
            "github_models": ("GITHUB_MODELS_KEY",),
            "huggingface": ("HF_API_TOKEN",),
            "gemini_api": ("GEMINI_API_KEY",),
            "cloudflare": ("CF_API_TOKEN", "CF_ACCOUNT_ID"),
            "deepinfra": ("DEEPINFRA_API_KEY",),
            "nous": ("NOUS_API_KEY",),
            "mistral": ("MISTRAL_API_KEY",),
            "aimlapi": ("AIMLAPI_FREE_KEY",),
            "hypereal": ("HYPEREAL_API_KEY",),
        }
        for name, (_, default) in PROVIDERS.items():
            need = key_for_provider.get(name, ())
            ok = all(_get_key(k) for k in need)
            print(f"{name:<14}{('yes' if ok else 'NO'):>9}  {default:<32} "
                  f"{_PROVIDER_STATUS.get(name, '')}")
        print()
        print("Fan-out presets:")
        for pname, peers in FANOUTS.items():
            print(f"  {pname:<12} ({len(peers)} peers): "
                  f"{', '.join(p[0] for p in peers)}")
        return 0

    # Get prompt text
    if args.prompt and args.prompt_file:
        ap.error("use --prompt OR --prompt-file, not both")
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    elif args.prompt:
        prompt = args.prompt
    else:
        if not sys.stdin.isatty():
            prompt = sys.stdin.read()
        else:
            ap.error("provide --prompt, --prompt-file, or pipe to stdin")

    if args.probe:
        names = list(PROVIDERS) if args.probe == "all" else [
            n.strip() for n in args.probe.split(",") if n.strip()]
        bad = [n for n in names if n not in PROVIDERS]
        if bad:
            ap.error(f"unknown provider(s) {bad!r}")
        print(f"# live probe · {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
        live = 0
        for name in names:
            fn, model = PROVIDERS[name]
            try:
                text = fn(model, PROBE_PROMPT, 32, 45)
                live += 1
                print(f"{name:<14} LIVE     {len(text):>4} chars  {model}")
            except Exception as exc:
                print(f"{name:<14} ERROR    {type(exc).__name__}: {str(exc)[:110]}")
        print(f"\n{live}/{len(names)} answered a real completion")
        return 0 if live == len(names) else 1

    if args.provider:
        if args.provider not in PROVIDERS:
            ap.error(f"unknown provider {args.provider!r}")
        fn, default_model = PROVIDERS[args.provider]
        model = args.model or default_model
        print(fn(model, prompt, args.max_tokens, args.timeout))
        return 0

    if args.fanout:
        if args.fanout not in FANOUTS:
            ap.error(f"unknown fanout preset {args.fanout!r}")
        out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
        peers = FANOUTS[args.fanout]
        print(f"# fan-out {args.fanout} ({len(peers)} peers) → {out}")
        answered, failed = [], []
        for provider, model in peers:
            fn, _ = PROVIDERS[provider]
            slug = f"{provider}__{model.replace('/', '_').replace('@', '')}"[:90]
            path = out / f"{slug}.md"
            print(f"\n=== {provider} · {model} ===")
            try:
                text = fn(model, prompt, args.max_tokens, args.timeout)
                path.write_text(text, encoding="utf-8")
                answered.append(provider)
                print(f"  -> {path} ({len(text)} chars)")
            except Exception as exc:
                err = f"ERROR: {type(exc).__name__}: {exc}"
                path.write_text(err, encoding="utf-8")
                failed.append(provider)
                print(f"  -> {path} ({err[:200]})")
            time.sleep(0.5)
        # The peer count in the preset is what was ASKED for; only this line is what came back.
        # A preset whose real yield is 3/5 must not read as a 5-way consensus.
        print(f"\n{len(answered)}/{len(peers)} peers answered"
              + (f" — failed: {', '.join(failed)}" if failed else ""))
        return 0

    ap.error("provide --list, --provider, or --fanout")
    return 2


if __name__ == "__main__":
    sys.exit(main())
