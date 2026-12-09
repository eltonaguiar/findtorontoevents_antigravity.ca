#!/usr/bin/env python3
"""Resolve a box-local model role to a model name.

Ollama has no global "default model" setting, so the default on this box is
whatever `config/local_model_routing.json` says for a role. This tool is the
read side of that file: scripts call it instead of hardcoding a model name, so
promoting a different model is a one-line config change plus a gate run.

Usage
-----
    python3 tools/local_model_defaults.py                    # default role
    python3 tools/local_model_defaults.py --role heavy_code
    python3 tools/local_model_defaults.py --list             # all roles
    python3 tools/local_model_defaults.py --json             # machine readable
    python3 tools/local_model_defaults.py --check            # also verify installed

Exit codes: 0 ok, 1 unknown role, 2 config missing/invalid, 3 --check failed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO / "config" / "local_model_routing.json"


def resolve_host() -> str:
    """Turn OLLAMA_HOST (often a bare bind address) into a connectable URL."""
    host = (os.environ.get("OLLAMA_HOST", "").strip() or "127.0.0.1:11434")
    if not host.startswith("http"):
        host = "http://" + host
    host = host.replace("//0.0.0.0", "//127.0.0.1").rstrip("/")
    if host.rsplit(":", 1)[-1].isdigit() is False:
        host += ":11434"
    return host


def load_config(path: Path | None = None) -> dict:
    p = path or Path(os.environ.get("LOCAL_MODEL_ROUTING", DEFAULT_CONFIG))
    if not p.exists():
        print(f"routing config not found: {p}", file=sys.stderr)
        raise SystemExit(2)
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        print(f"routing config is not valid JSON ({p}): {e}", file=sys.stderr)
        raise SystemExit(2)


def installed_models(host: str) -> dict[str, float]:
    """name -> size in GB, from the Ollama server. Empty on any failure."""
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=10) as r:
            data = json.load(r)
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return {}
    return {m["name"]: round(m.get("size", 0) / 1e9, 2) for m in data.get("models", [])}


def get_role(cfg: dict, role: str | None) -> tuple[str, dict]:
    roles = cfg.get("roles", {})
    name = role or cfg.get("default_role")
    if not name or name not in roles:
        print(f"unknown role {name!r}; known: {', '.join(sorted(roles))}", file=sys.stderr)
        raise SystemExit(1)
    return name, roles[name]


def main() -> int:
    ap = argparse.ArgumentParser(description="Resolve a local model role to a model name.")
    ap.add_argument("--role", default=None, help="role name (defaults to config default_role)")
    ap.add_argument("--list", action="store_true", help="print every role")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--check", action="store_true", help="verify the model is installed")
    ap.add_argument("--config", default=None, help="override routing config path")
    args = ap.parse_args()

    cfg = load_config(Path(args.config) if args.config else None)
    host = resolve_host()
    sizes = installed_models(host) if args.check else {}

    if args.list:
        if args.json:
            print(json.dumps(cfg, indent=2))
            return 0
        print(f"default role: {cfg.get('default_role')}\n")
        print("| role | model | footprint | tok/s | knowledge | code | tier |")
        print("|---|---|---:|---:|---:|---:|---|")
        for name, r in cfg.get("roles", {}).items():
            m = r.get("measured", {})
            print(f"| `{name}` | `{r['model']}` | {r.get('footprint_gb')} GB | "
                  f"{m.get('tok_s')} | {m.get('knowledge')} | {m.get('code')} | {m.get('tier')} |")
        return 0

    role, spec = get_role(cfg, args.role)
    model = spec["model"]

    if args.check:
        if not sizes:
            print(f"cannot reach Ollama at {host} - installed check skipped", file=sys.stderr)
            print(model)
            return 3
        if model not in sizes and f"{model}:latest" not in sizes:
            print(f"{model} is NOT installed on {host}", file=sys.stderr)
            return 3
        size = sizes.get(model) or sizes.get(f"{model}:latest")
        print(json.dumps({"role": role, "model": model, "installed": True,
                          "size_gb": size, "host": host}, indent=2)
              if args.json else f"{model}  ({size} GB on disk, role {role})")
        return 0

    if args.json:
        print(json.dumps({"role": role, **spec, "host": host}, indent=2))
    else:
        print(model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
