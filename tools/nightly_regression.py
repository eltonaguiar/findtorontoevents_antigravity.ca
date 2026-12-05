#!/usr/bin/env python3
"""
Nightly backtest regression suite.
For each hub row with code_path, reproduces the backtest and compares stats.
Reports drift: changed n, mean, t, PF between hub row and fresh run.

Usage: python3 tools/nightly_regression.py [--report-dir reports/regression]
Output: reports/regression/regression_<timestamp>.json
"""
import json, os, sys, subprocess, re, time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB_JSON = os.path.join(REPO, "docs/strategy_hub/strategies_hub.json")
REPORT_DIR = os.path.join(REPO, "reports", "regression")

def load_hub():
    with open(HUB_JSON) as f:
        d = json.load(f)
    rows = d if isinstance(d, list) else d.get("strategies", d.get("rows", []))
    return rows, d.get("generated_at", "?") if isinstance(d, dict) else "?"

def run_strategy(code_path, strategy_id):
    """Try to run a strategy's backtest code and capture output."""
    if not code_path or not os.path.exists(code_path):
        return None, f"code_path not found: {code_path}"

    try:
        result = subprocess.run(
            [sys.executable, code_path],
            capture_output=True, text=True, timeout=120,
            cwd=REPO
        )
        if result.returncode == 0:
            # Try to parse JSON from stdout
            stdout = result.stdout.strip()
            try:
                return json.loads(stdout), None
            except json.JSONDecodeError:
                # Look for JSON in output
                m = re.search(r'\{[^{}]*"n"[^{}]*\}', stdout)
                if m:
                    try:
                        return json.loads(m.group(0)), None
                    except:
                        pass
                return None, f"no JSON output (exit 0, {len(stdout)} bytes stdout)"
        else:
            return None, f"exit {result.returncode}: {result.stderr[:200]}"
    except subprocess.TimeoutExpired:
        return None, "timeout (120s)"
    except Exception as e:
        return None, str(e)

def extract_stats(obj):
    """Extract n, mean, t, PF from a strategy output object."""
    if not obj or not isinstance(obj, dict):
        return None
    stats = obj.get("stats") or obj.get("evidence") or obj
    return {
        "n": stats.get("n") or stats.get("trades") or 0,
        "mean": stats.get("mean_pct") or stats.get("mean_net_pct") or stats.get("mean"),
        "t": stats.get("t_stat") or stats.get("t"),
        "pf": stats.get("pf"),
    }

def compare_stats(hub_stats, run_stats):
    """Compare hub row stats to fresh run stats."""
    drift = {}
    for key in ["n", "mean", "t", "pf"]:
        h = hub_stats.get(key)
        r = run_stats.get(key) if run_stats else None
        if h is not None and r is not None:
            try:
                h_f = float(h)
                r_f = float(r)
                diff = abs(h_f - r_f)
                threshold = 0.01 if key == "n" else (0.1 if key in ("mean", "t") else 0.05)
                if diff > threshold:
                    drift[key] = {"hub": h_f, "run": r_f, "diff": diff}
            except (ValueError, TypeError):
                pass
    return drift

def main():
    rows, generated_at = load_hub()
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    results = {
        "timestamp": ts,
        "hub_generated_at": generated_at,
        "total_rows": len(rows),
        "rows_with_code_path": 0,
        "rows_run": 0,
        "rows_matched": 0,
        "rows_drifted": 0,
        "rows_failed": 0,
        "drift_details": [],
        "failures": [],
    }

    for r in rows:
        code_path = r.get("code_path")
        if not code_path:
            continue
        results["rows_with_code_path"] += 1

        # Resolve relative to repo
        if not os.path.isabs(code_path):
            code_path = os.path.join(REPO, code_path)

        sid = r.get("id", "?")
        ev = r.get("evidence") or {}
        hub_stats = {
            "n": ev.get("n", 0),
            "mean": ev.get("mean_net_pct") or ev.get("mean_pct"),
            "t": ev.get("t_stat") or ev.get("t"),
            "pf": ev.get("pf"),
        }

        run_output, error = run_strategy(code_path, sid)
        if error:
            results["rows_failed"] += 1
            results["failures"].append({"id": sid, "error": error})
            continue

        results["rows_run"] += 1
        run_stats = extract_stats(run_output)
        drift = compare_stats(hub_stats, run_stats)

        if drift:
            results["rows_drifted"] += 1
            results["drift_details"].append({
                "id": sid,
                "hub_stats": hub_stats,
                "run_stats": run_stats,
                "drift": drift,
            })
        else:
            results["rows_matched"] += 1

    # Write report
    os.makedirs(REPORT_DIR, exist_ok=True)
    report_path = os.path.join(REPORT_DIR, f"regression_{ts}.json")
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    # Summary
    print(f"Regression suite complete: {report_path}")
    print(f"  Total rows: {results['total_rows']}")
    print(f"  With code_path: {results['rows_with_code_path']}")
    print(f"  Ran successfully: {results['rows_run']}")
    print(f"  Matched (no drift): {results['rows_matched']}")
    print(f"  Drifted: {results['rows_drifted']}")
    print(f"  Failed: {results['rows_failed']}")
    if results["drift_details"]:
        print(f"  Drift details:")
        for d in results["drift_details"][:5]:
            print(f"    {d['id']}: {d['drift']}")
    if results["failures"]:
        print(f"  Failures:")
        for f in results["failures"][:5]:
            print(f"    {f['id']}: {f['error']}")

    return results

if __name__ == "__main__":
    main()
