#!/usr/bin/env python3
"""Fail loudly when the `local-balanced-tuned` alias is not actually serving.

The alias has two independent failure modes that a plain `/health` on :4000 does
not catch:

  1. `llama-server-8081` is down -> LiteLLM answers 500/connection error.
  2. `:8081` is up but the `--lora` stack did not load -> the base model answers
     `17 * 23` with something other than 391, and the alias silently loses the
     tuning it exists for.

This probes both, writes a machine-readable state file, and exits non-zero so a
systemd timer leaves a failed unit behind (visible via
`systemctl --user --failed`) instead of a silent degrade.

    python3 tools/local_models/check_local_alias.py
    python3 tools/local_models/check_local_alias.py --json
    python3 tools/local_models/check_local_alias.py --state-file /tmp/x.json

Exit codes: 0 healthy, 1 unhealthy, 2 cannot read the master key.
The key is read from LITELLM_MASTER_KEY or the litellm-4000 drop-in; it is never
printed or written to the state file.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PROBE_URL = "http://127.0.0.1:8081/health"
PROXY_URL = "http://127.0.0.1:4000/v1/chat/completions"
MODEL = "local-balanced-tuned"
QUESTION = "17 * 23"
EXPECT = "391"
DEFAULT_DROPINS = Path.home() / ".config/systemd/user/litellm-4000.service.d"
STATE_DEFAULT = Path("/tmp/local_balanced_tuned_health.json")


def _get(url: str, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4096).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(4096).decode("utf-8", "replace")
    except Exception as e:  # connection refused, timeout, DNS, ...
        return 0, f"{type(e).__name__}: {e}"


def find_master_key() -> str | None:
    key = os.environ.get("LITELLM_MASTER_KEY", "").strip()
    if key:
        return key
    if not DEFAULT_DROPINS.is_dir():
        return None
    # 10-master-key.conf holds `Environment=LITELLM_MASTER_KEY=sk-...`
    for conf in sorted(DEFAULT_DROPINS.glob("*.conf")):
        try:
            text = conf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r"LITELLM_MASTER_KEY=(\S+)", text)
        if m:
            return m.group(1).strip().strip('"')
    return None


def ask() -> tuple[bool, str, str]:
    """Return (ok, detail, raw_answer)."""
    key = find_master_key()
    if not key:
        return False, "no master key (LITELLM_MASTER_KEY unset, no drop-in found)", ""
    body = json.dumps(
        {
            "model": MODEL,
            "messages": [{"role": "user", "content": QUESTION}],
            "max_tokens": 8,
            "temperature": 0,
        }
    ).encode()
    req = urllib.request.Request(
        PROXY_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            payload = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        snippet = e.read(300).decode("utf-8", "replace")
        return False, f"HTTP {e.code} from :4000: {snippet}", ""
    except Exception as e:
        return False, f"{type(e).__name__}: {e}", ""

    try:
        answer = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return False, f"unexpected response shape: {str(payload)[:200]}", ""
    answer = (answer or "").strip()
    if EXPECT in answer:
        return True, f"{QUESTION} -> {answer!r}", answer
    return False, f"{QUESTION} expected {EXPECT!r}, got {answer!r} (adapters missing?)", answer


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--json", action="store_true")
    p.add_argument("--state-file", default=str(STATE_DEFAULT))
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    result: dict[str, object] = {"ts": int(time.time()), "model": MODEL, "checks": {}}
    checks = result["checks"]

    started = time.time()
    status, _ = _get(PROBE_URL)
    checks["llama_server_8081"] = {
        "ok": status == 200,
        "detail": f"/health -> {status}" if status else "unreachable",
        "ms": int((time.time() - started) * 1000),
    }

    if checks["llama_server_8081"]["ok"]:
        ok, detail, answer = ask()
        checks["alias_answer"] = {"ok": ok, "detail": detail, "answer": answer}
    else:
        checks["alias_answer"] = {
            "ok": False,
            "detail": "skipped: :8081 is down, so :4000 has no tuned backend",
            "answer": "",
        }

    result["ok"] = all(c["ok"] for c in checks.values())
    result["summary"] = "healthy" if result["ok"] else "UNHEALTHY"

    try:
        Path(args.state_file).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except OSError as e:
        if not args.quiet:
            print(f"warn: could not write state file {args.state_file}: {e}", file=sys.stderr)

    if args.json:
        print(json.dumps(result, indent=2))
    elif not args.quiet:
        print(f"local-balanced-tuned: {result['summary']}")
        for name, c in checks.items():
            print(f"  [{'ok' if c['ok'] else 'FAIL'}] {name}: {c['detail']}")
        print(f"  state: {args.state_file}")

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
