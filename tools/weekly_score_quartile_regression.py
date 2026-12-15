#!/usr/bin/env python3
"""
Weekly drift check: runs tools/analyze_audit_scores_vs_pnl.py (score vs PnL on
closed picks). Intended for cron; review tools/data/score_pnl_analysis.json.

Optional: ``--with-weekly-report`` runs ``tools/generate_hf_weekly_audit_report.py``
afterward (HF action plan §6).

Exit code is the subprocess exit code from the analyzer (0 if script succeeds),
unless the report step fails when requested.

After the analyzer succeeds, the emitted JSON is read back and the top-vs-bottom
quintile mean-PnL spread is compared against a floor (``--min-spread-pp``,
default 0.5pp). A spread below the floor exits 1: a green check must mean the
score->PnL signal still exists, not merely that the analyzer ran.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_JSON = ROOT / "tools" / "data" / "score_pnl_analysis.json"
DEFAULT_MIN_SPREAD_PP = 0.5


def _spread_pp(report: dict) -> float | None:
    """Top-minus-bottom quintile mean-PnL spread for the primary slice."""
    slices = report.get("slices") or {}
    for name in ("recent_closed_all", "recent_closed_crypto"):
        block = slices.get(name) or {}
        quint = block.get("quintile_score") or {}
        val = quint.get("top_minus_bottom_mean_pnl_pp")
        if isinstance(val, (int, float)):
            return float(val)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Weekly score–PnL drift + optional HF audit JSON")
    ap.add_argument(
        "--with-weekly-report",
        action="store_true",
        help="After analyzer, write alpha_engine/data/hf_weekly_audit_report.json",
    )
    ap.add_argument(
        "--out",
        default=str(DEFAULT_OUT_JSON),
        help="Analyzer output JSON to read the spread from (default: tools/data/score_pnl_analysis.json)",
    )
    ap.add_argument(
        "--min-spread-pp",
        type=float,
        default=DEFAULT_MIN_SPREAD_PP,
        help=f"Fail if the top-vs-bottom quintile spread is below this (default: {DEFAULT_MIN_SPREAD_PP}pp)",
    )
    args = ap.parse_args()

    script = ROOT / "tools" / "analyze_audit_scores_vs_pnl.py"
    if not script.is_file():
        print("weekly_score_quartile_regression: missing analyze_audit_scores_vs_pnl.py", file=sys.stderr)
        return 1
    r = subprocess.run(
        [sys.executable, str(script), "--out", str(Path(args.out))],
        cwd=str(ROOT),
    )
    print("weekly_score_quartile_regression: see tools/data/score_pnl_analysis.json")
    if r.returncode != 0:
        return r.returncode

    out_json = Path(args.out)
    if not out_json.is_file():
        print(
            f"weekly_score_quartile_regression: analyzer produced no {out_json}",
            file=sys.stderr,
        )
        return 1
    try:
        report = json.loads(out_json.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"weekly_score_quartile_regression: cannot read {out_json}: {exc}", file=sys.stderr)
        return 1

    spread = _spread_pp(report)
    if spread is None:
        print(
            "weekly_score_quartile_regression: no quintile spread in the report "
            "(insufficient n or empty slices)",
            file=sys.stderr,
        )
        return 1
    if spread < args.min_spread_pp:
        print(
            f"::error::score quartile spread {spread:.2f}pp is below the "
            f"{args.min_spread_pp:.2f}pp floor",
            file=sys.stderr,
        )
        return 1
    print(
        f"weekly_score_quartile_regression: spread {spread:.2f}pp "
        f">= floor {args.min_spread_pp:.2f}pp"
    )
    if args.with_weekly_report:
        rep = ROOT / "tools" / "generate_hf_weekly_audit_report.py"
        if not rep.is_file():
            print("weekly_score_quartile_regression: missing generate_hf_weekly_audit_report.py", file=sys.stderr)
            return 1
        r2 = subprocess.run([sys.executable, str(rep)], cwd=str(ROOT))
        if r2.returncode != 0:
            return r2.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
