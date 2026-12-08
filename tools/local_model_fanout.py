#!/usr/bin/env python3
"""Fan one arbitrary prompt out to N installed Ollama models, keep every answer on disk.

Why this exists: ``tools/consult_multi.py`` wraps nine *cloud* providers, and
``tools/local_gguf_ollama_consult.py`` runs the money-ready prompt over GGUF paths, so
neither can send an arbitrary prompt to the local fleet. This is that missing piece.
No API keys, no quota, sequential load (``keep_alive=0``) so a 12GB box does not thrash.

It is a review *aid*, not an oracle. Every finding still needs checking by hand. The
first three questions put to the fleet in this repo split exactly along that line: two
models independently flagged a real crash path in a CI gate (fixed), they raised two
false ones (already-guarded code), and both answered a market-data convention question
confidently and wrongly -- in direct contradiction of a correction already in the ledger.

Usage:
    python3 tools/local_model_fanout.py --list
    python3 tools/local_model_fanout.py --prompt-file p.txt --models qwen3:4b,granite4:micro
    python3 tools/local_model_fanout.py --prompt-file p.txt --all --out-dir reports/fanout
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def resolve_host(raw=None):
    """A connectable base URL from OLLAMA_HOST-style text.

    OLLAMA_HOST is often a *bind* address: this box exports 0.0.0.0, which nothing can
    connect to, and it carries no port. Take the daemon's default port, scheme when
    missing, and translate wildcard binds to loopback -- otherwise every run dies with
    "no models reachable" while `ollama` works fine by hand.
    """
    raw = (raw if raw is not None else os.environ.get("OLLAMA_HOST") or "").strip()
    if not raw:
        return "http://127.0.0.1:11434"
    if "://" not in raw:
        raw = "http://" + raw
    try:
        parts = urllib.parse.urlsplit(raw)
        host = parts.hostname or "127.0.0.1"
        port = parts.port or 11434
    except ValueError:
        # "http://::" -- a bare IPv6 wildcard that urlsplit cannot parse (?). Keep the
        # text as the host and the daemon's default port rather than dying on startup.
        host, port = raw.split("://", 1)[1], 11434
    if host in ("0.0.0.0", "::", "[::]"):
        host = "127.0.0.1"
    elif ":" in host and not host.startswith("["):
        host = "[%s]" % host        # IPv6 literals need brackets before a port
    return "http://%s:%d" % (host, port)


HOST = resolve_host()


def _post(path, payload, timeout):
    req = urllib.request.Request(
        HOST + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        return json.loads(fh.read().decode("utf-8"))


def installed(timeout=10):
    """Names of models this Ollama actually has, or [] when it is not answering."""
    try:
        req = urllib.request.Request(HOST + "/api/tags")
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            tags = json.loads(fh.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return []
    return [m.get("name", "") for m in tags.get("models") or [] if m.get("name")]


def ask(model, prompt, timeout, num_predict, keep_alive):
    t0 = time.time()
    try:
        out = _post("/api/generate", {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": keep_alive,
            "options": {"temperature": 0, "num_predict": num_predict},
        }, timeout)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {"model": model, "ok": False, "error": str(exc)[:300],
                "elapsed_s": round(time.time() - t0, 1), "response": ""}
    text = out.get("response") or ""
    if not text.strip() and out.get("thinking"):
        # qwen3's thinking variants can spend the whole budget before answering; surface
        # the trace rather than pretending the model said nothing.
        text = "[thinking only]\n" + out["thinking"]
    return {"model": model, "ok": True, "elapsed_s": round(time.time() - t0, 1),
            "eval_count": out.get("eval_count"), "done_reason": out.get("done_reason"),
            "response": text}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fan one prompt out to installed Ollama models.")
    ap.add_argument("--prompt", help="prompt text")
    ap.add_argument("--prompt-file", help="read the prompt from this file")
    ap.add_argument("--models", help="comma-separated model names")
    ap.add_argument("--all", action="store_true", help="every installed model")
    ap.add_argument("--list", action="store_true", help="print installed models and exit")
    ap.add_argument("--out-dir", default="reports/local_model_fanout")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--num-predict", type=int, default=700)
    ap.add_argument("--keep-alive", default="0", help='"0" unloads after each answer')
    ap.add_argument("--host", help="override OLLAMA_HOST, e.g. http://127.0.0.1:11434")
    args = ap.parse_args(argv)

    global HOST
    if args.host:
        HOST = resolve_host(args.host)

    have = installed()
    if args.list:
        print("%d model(s) on %s" % (len(have), HOST))
        for m in have:
            print("  " + m)
        return 0 if have else 2
    if not have:
        print("no Ollama models reachable at %s (is the daemon up?)" % HOST, file=sys.stderr)
        return 2

    prompt = args.prompt
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as fh:
            prompt = fh.read()
    if not prompt:
        ap.error("pass --prompt or --prompt-file")
    models = have if args.all else [m.strip() for m in (args.models or "").split(",") if m.strip()]
    if not models:
        ap.error("pass --models or --all (see --list)")
    missing = [m for m in models if m not in have]
    if missing:
        print("not installed, skipping: %s" % ", ".join(missing), file=sys.stderr)
        models = [m for m in models if m in have]
    if not models:
        return 2

    os.makedirs(args.out_dir, exist_ok=True)
    manifest = {"host": HOST, "prompt_chars": len(prompt), "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "models": []}
    for model in models:
        res = ask(model, prompt, args.timeout, args.num_predict, args.keep_alive)
        res["prompt_sha256_chars"] = len(prompt)
        manifest["models"].append({k: v for k, v in res.items() if k != "response"})
        slug = model.replace("/", "_").replace(":", "_")
        with open(os.path.join(args.out_dir, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write("# %s\n\n%s\n\n---\n\n" % (model, res["response"] or res.get("error", "")))
        print("%-40s ok=%s %6.1fs %s" % (model, res["ok"], res["elapsed_s"],
                                         (res.get("error") or "")[:80]))
    with open(os.path.join(args.out_dir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print("wrote %d answer(s) to %s" % (len(manifest["models"]), args.out_dir))
    return 0 if all(m["ok"] for m in manifest["models"]) else 1


if __name__ == "__main__":
    sys.exit(main())
