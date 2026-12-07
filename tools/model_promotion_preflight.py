#!/usr/bin/env python3
"""Pre-flight a local model before it is promoted into a routing role.

Runs the quality gate (`tools/local_model_quality_gate.py`) on the candidate and
compares the result against the thresholds stored for the role in
`config/local_model_routing.json`. Nothing here re-implements scoring: the gate
is the measurement, this is only the decision.

A model is promoted only if every threshold passes. Degeneracy, vetoes and gate
errors fail regardless of the numbers.

Usage
-----
    # measure a candidate, then judge it
    python3 tools/model_promotion_preflight.py --model granite4:micro --role small_fast

    # judge an existing gate run (no model time, useful in review)
    python3 tools/model_promotion_preflight.py --model granite4:micro \
        --gate-json reports/localmodelbench_2026-12-07/gate_v2_smart1b.json

    # what would it take to promote into heavy coding?
    python3 tools/model_promotion_preflight.py --model qwen3-coder:30b-top6 --role heavy_code

Exit codes: 0 PASS, 1 FAIL, 2 usage/config error, 3 gate could not run.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "tools" / "local_model_quality_gate.py"
CONFIG = REPO / "config" / "local_model_routing.json"

TIER_RANK = {"GARBAGE": 0, "ERROR": 0, "TOY": 1, "USABLE": 2, "BUILD-READY": 3}


def resolve_host() -> str:
    host = (os.environ.get("OLLAMA_HOST", "").strip() or "127.0.0.1:11434")
    if not host.startswith("http"):
        host = "http://" + host
    host = host.replace("//0.0.0.0", "//127.0.0.1").rstrip("/")
    if not host.rsplit(":", 1)[-1].isdigit():
        host += ":11434"
    return host


def load_role(role: str) -> dict:
    path = Path(os.environ.get("LOCAL_MODEL_ROUTING", CONFIG))
    if not path.exists():
        print(f"routing config not found: {path}", file=sys.stderr)
        raise SystemExit(2)
    cfg = json.loads(path.read_text())
    roles = cfg.get("roles", {})
    if role not in roles:
        print(f"unknown role {role!r}; known: {', '.join(sorted(roles))}", file=sys.stderr)
        raise SystemExit(2)
    return roles[role]


def model_size_gb(host: str, model: str) -> float | None:
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=10) as r:
            data = json.load(r)
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return None
    for m in data.get("models", []):
        if m.get("name") in (model, f"{model}:latest"):
            return round(m.get("size", 0) / 1e9, 2)
    return None


def run_gate(model: str, host: str, timeout_s: int) -> dict:
    """Run the gate in a subprocess; return the single-model result dict."""
    out = Path(tempfile.mkdtemp(prefix="preflight-")) / "gate.json"
    cmd = [sys.executable, str(GATE), "--models", model, "--out", str(out), "--host", host]
    print(f"running: {' '.join(cmd)}", flush=True)
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    print(f"gate finished in {time.time() - t0:.0f}s (exit {proc.returncode})", flush=True)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    if not out.exists():
        raise SystemExit(3)
    payload = json.loads(out.read_text())
    for r in payload.get("results", []):
        if r.get("model") == model:
            return r
    raise SystemExit(3)


def pick_from_json(gate_json: Path, model: str) -> dict:
    payload = json.loads(gate_json.read_text())
    for r in payload.get("results", []):
        if r.get("model") == model:
            return r
    print(f"{model} not present in {gate_json}", file=sys.stderr)
    raise SystemExit(2)


def frac(value: str | int | None) -> int:
    """'11/16' -> 11; 1 -> 1."""
    if isinstance(value, int):
        return value
    if not value:
        return 0
    return int(str(value).split("/")[0])


def judge(result: dict, thresholds: dict) -> list[dict]:
    checks = []

    def add(name, ok, got, need):
        checks.append({"check": name, "ok": bool(ok), "got": got, "need": need})

    tier = result.get("tier", "ERROR")
    add("tier", TIER_RANK.get(tier, 0) >= TIER_RANK.get(thresholds["tier_min"], 3),
        tier, f">={thresholds['tier_min']}")
    add("tok_s", (result.get("tok_s") or 0) >= thresholds["tok_s_min"],
        result.get("tok_s"), f">={thresholds['tok_s_min']}")
    add("knowledge", frac(result.get("knowledge")) >= thresholds["knowledge_min"],
        result.get("knowledge"), f">={thresholds['knowledge_min']}")
    add("code", frac(result.get("code")) >= thresholds["code_min"],
        result.get("code"), f">={thresholds['code_min']}")
    add("json", (result.get("json") or 0) >= thresholds["json_min"],
        result.get("json"), f">={thresholds['json_min']}")
    add("needle", (result.get("needle") or 0) >= thresholds["needle_min"],
        result.get("needle"), f">={thresholds['needle_min']}")

    fp = result.get("footprint_gb")
    if fp is not None and "footprint_gb_max" in thresholds:
        add("footprint_gb", fp <= thresholds["footprint_gb_max"],
            fp, f"<={thresholds['footprint_gb_max']}")

    if result.get("degeneracy"):
        add("degeneracy", False, len(result["degeneracy"]), 0)
    if result.get("vetoes"):
        add("vetoes", False, result["vetoes"], "none")
    if "error" in result:
        add("gate_error", False, result["error"], "none")
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Gate a model before promoting it into a role.")
    ap.add_argument("--model", required=True)
    ap.add_argument("--role", default="small_fast")
    ap.add_argument("--gate-json", default="", help="judge an existing gate run instead of re-running")
    ap.add_argument("--host", default=resolve_host())
    ap.add_argument("--timeout", type=int, default=3600, help="gate subprocess timeout, seconds")
    ap.add_argument("--json", default="", help="write the verdict here")
    args = ap.parse_args()

    role = load_role(args.role)
    thresholds = role["gate_thresholds"]

    if args.gate_json:
        result = pick_from_json(Path(args.gate_json), args.model)
        result.setdefault("footprint_gb", model_size_gb(args.host, args.model))
    else:
        result = run_gate(args.model, args.host, args.timeout)
        sz = model_size_gb(args.host, args.model)
        if sz is not None:
            result["footprint_gb"] = sz

    checks = judge(result, thresholds)
    passed = all(c["ok"] for c in checks)
    verdict = {
        "model": args.model,
        "role": args.role,
        "current_role_model": role["model"],
        "is_already_default": role["model"] == args.model,
        "verdict": "PASS" if passed else "FAIL",
        "checks": checks,
        "gate_result": {k: v for k, v in result.items() if k != "detail"},
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }

    print(f"\npre-flight: {args.model} -> role {args.role} "
          f"(thresholds: {thresholds['tier_min']}, {thresholds['tok_s_min']} tok/s, "
          f"knowledge >={thresholds['knowledge_min']}, code >={thresholds['code_min']})")
    print("| check | got | needs | ok |")
    print("|---|---|---|---|")
    for c in checks:
        print(f"| {c['check']} | {c['got']} | {c['need']} | {'PASS' if c['ok'] else 'FAIL'} |")
    failed = [c["check"] for c in checks if not c["ok"]]
    print(f"\n{verdict['verdict']}"
          + (f" - failed: {', '.join(failed)}" if failed else " - every threshold met"))

    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(verdict, indent=2) + "\n")
        print(f"wrote {args.json}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
