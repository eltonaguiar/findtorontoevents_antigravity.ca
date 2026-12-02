#!/usr/bin/env python3
"""Find python scripts that can fail fatally behind a `continue-on-error: true` step.

A step with `continue-on-error: true` reports **green** when its script dies. If that
step's output is then deployed (a JSON the dashboard reads, a DB write, a committed
file), the failure is invisible and the data goes stale — the failure mode behind most
of this repo's "green but broken" workflows.

This is a *candidate* finder, not a verdict. It reads source statically and scores four
signals that make a silent fatal failure likely:

    no_default_env   os.environ["X"] — a missing secret becomes an exception
    unchecked_http   requests.* with no raise_for_status() — a 451/403 becomes data
    exit0_on_empty   sys.exit(0) after an empty result — an empty success
    swallow          `except:` / `except Exception: pass` — the error never surfaces

A script is FATAL_WHILE_GREEN when it carries a signal *and* writes to a path the rest of
the pipeline reads (audit_dashboard/data, reports/, alpha_engine/data, data/).

Usage:
    python3 tools/gha_coe_fatal_scan.py [--workflows .github/workflows] [--json out.json]

Exit codes: 0 scanned, 2 nothing found to scan.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

PY_CALL = re.compile(r"python3?\s+([\w./-]+\.py)")
# A read only: `os.environ["X"] = "1"` is a WRITE and must not count as a missing-credential
# risk (it is how outcome_resolver and gatekeeper toggle their own feature flags).
ENV_HARD = re.compile(r'os\.environ\[\s*["\']([A-Za-z_][\w]*)["\']\s*\](?!\s*=(?!=))')
HTTP_CALL = re.compile(r"requests\.(?:get|post|put|delete|head|Session|request)\b")
HTTP_CHECK = re.compile(r"raise_for_status|status_code\s*(?:!=|==|>=)|\.ok\b")
EXIT0 = re.compile(r"sys\.exit\(\s*0\s*\)")
EMPTY_TEST = re.compile(r"if\s+not\s+\w|len\([^)]*\)\s*==\s*0|==\s*0\b|no[_ ](?:picks|rows|results|data)", re.I)
SWALLOW = re.compile(r"except\s*(?:Exception|BaseException)?\s*:\s*(?:pass|continue)\b")
DEPLOYED = re.compile(r'["\'](?:audit_dashboard/data/|reports/|alpha_engine/data/|data/)')


def coe_scripts(workflows_dir: str):
    """Return {script_path: [workflow files whose CoE step runs it]}."""
    found = {}
    for path in sorted(glob.glob(os.path.join(workflows_dir, "*.yml"))):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                doc = yaml.safe_load(fh)
        except Exception:
            continue
        if not isinstance(doc, dict):
            continue
        for job in (doc.get("jobs") or {}).values():
            if not isinstance(job, dict):
                continue
            for step in job.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                if str(step.get("continue-on-error", "")).lower() not in ("true", "${{ true }}"):
                    continue
                run = step.get("run") or ""
                for script in PY_CALL.findall(run):
                    found.setdefault(script, set()).add(os.path.basename(path))
    return found


def classify(script: str):
    try:
        with open(script, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
    except OSError as exc:
        return {"script": script, "class": "UNREADABLE", "detail": str(exc)[:100]}

    # `del os.environ["X"]` looks like a bracket read to a regex but cannot raise KeyError.
    hard_env = sorted({name for line in src.splitlines()
                       if not line.lstrip().startswith("del ")
                       for name in ENV_HARD.findall(line)})
    http_calls = len(HTTP_CALL.findall(src))
    http_checks = len(HTTP_CHECK.findall(src))
    # `sys.exit(0)` after a successful run is normal; only an exit that follows an
    # emptiness check turns "nothing found" into "success".
    exit0 = 0
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if EXIT0.search(line) and any(EMPTY_TEST.search(prev) for prev in lines[max(0, i - 6):i]):
            exit0 += 1
    swallow = len(SWALLOW.findall(src))
    deployed = bool(DEPLOYED.search(src))

    # A bare `except: pass` around `stream.reconfigure()` or `ftps.quit()` proves
    # nothing, so swallow only raises a SUSPECT, never a verdict.
    strong, weak = [], []
    if hard_env:
        strong.append("no_default_env(%d: %s)" % (len(hard_env), ",".join(hard_env[:3])))
    if http_calls > http_checks:
        strong.append("unchecked_http(%d calls / %d checks)" % (http_calls, http_checks))
    if exit0:
        strong.append("exit0_on_empty(x%d)" % exit0)
    if swallow:
        weak.append("swallow(x%d)" % swallow)
    signals = strong + weak

    if not signals:
        cls = "SAFE"
    elif strong and deployed:
        cls = "FATAL_WHILE_GREEN"
    elif weak and deployed:
        cls = "SUSPECT"          # needs a human read of the except block
    elif hard_env:
        cls = "NEEDS_INPUT"
    else:
        cls = "LOW_IMPACT"
    return {"script": script, "class": cls, "signals": signals, "strong": strong,
            "deployed_output": deployed, "env_hard": hard_env[:5]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workflows", default=".github/workflows")
    ap.add_argument("--json", default="")
    args = ap.parse_args(argv)

    if yaml is None:
        print("PyYAML is required", file=sys.stderr)
        return 2
    scripts = coe_scripts(args.workflows)
    if not scripts:
        print("no continue-on-error python steps found", file=sys.stderr)
        return 2

    rows = [classify(s) for s in sorted(scripts)]

    # `python3 fred_macro.py` inside a `cd alpha_engine` step is a real file that is not
    # at the repo root. Resolve by basename before calling anything missing.
    missing = [r for r in rows if r["class"] == "UNREADABLE"]
    if missing:
        index = {}
        try:
            listed = subprocess.run(["git", "ls-files", "--", "*.py"], capture_output=True,
                                    text=True, check=True).stdout
            for line in listed.splitlines():
                index.setdefault(os.path.basename(line), []).append(line)
        except Exception:
            index = {}
        for r in list(missing):
            hits = index.get(os.path.basename(r["script"]), [])
            if len(hits) == 1:
                resolved = classify(hits[0])
                resolved["script"] = r["script"]
                resolved["resolved_to"] = hits[0]
                rows[rows.index(r)] = resolved
                missing.remove(r)
            elif hits:
                # Several files share the basename (hmm_regime.py, polymarket_scraper.py):
                # the workflow's working-directory decides which one, so this is not a finding.
                r["class"] = "AMBIGUOUS_PATH"
                r["ambiguous"] = hits[:3]
            else:
                # Referenced by a continue-on-error step and present nowhere in the repo:
                # the step can only ever fail, and reports green every time.
                r["class"] = "MISSING_FILE"
                r["detail"] = "referenced but not present anywhere in the repo"

    # Counted after basename resolution, so a resolved script lands in its real class.
    by_class = {}
    for r in rows:
        by_class[r["class"]] = by_class.get(r["class"], 0) + 1

    print("continue-on-error steps invoke %d distinct python scripts" % len(rows))
    for cls in sorted(by_class):
        print("  %-18s %d" % (cls, by_class[cls]))

    print("\nFATAL_WHILE_GREEN (signal + deployed output):")
    for r in rows:
        if r["class"] == "FATAL_WHILE_GREEN":
            print("  %-52s %s | workflows: %s" % (
                r["script"][:52], "; ".join(r["signals"])[:80],
                ",".join(sorted(scripts[r["script"]]))[:70]))

    if args.json:
        out = {"scripts": len(rows), "by_class": by_class,
               "workflows": {k: sorted(v) for k, v in scripts.items()}, "rows": rows}
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2)
        print("\nwrote %s" % args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
