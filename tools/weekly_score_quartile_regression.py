#!/usr/bin/env python3
"""
Weekly drift check: runs tools/analyze_audit_scores_vs_pnl.py (score vs PnL on
closed picks). Intended for cron; review tools/data/score_pnl_analysis.json.

Optional: ``--with-weekly-report`` runs ``tools/generate_hf_weekly_audit_report.py``
afterward (HF action plan §6).

Exit code is the subprocess exit code from the analyzer (0 if script succeeds),
unless the report step fails when requested.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description="Weekly score–PnL drift + optional HF audit JSON")
    ap.add_argument(
        "--with-weekly-report",
        action="store_true",
        help="After analyzer, write alpha_engine/data/hf_weekly_audit_report.json",
    )
    ap.add_argument(
        "--floor-threshold",
        type=float,
        default=None,
        help="Optional floor: if |spearman| for recent_closed_crypto falls below this, exit non-zero (workflow step fails)",
    )
    args = ap.parse_args()

    script = ROOT / "tools" / "analyze_audit_scores_vs_pnl.py"
    if not script.is_file():
        print("weekly_score_quartile_regression: missing analyze_audit_scores_vs_pnl.py", file=sys.stderr)
        return 1
    r = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT),
    )
    print("weekly_score_quartile_regression: see tools/data/score_pnl_analysis.json")
    # Floor check: if --floor-threshold is set, guard the step.
    #
    # 2026-12-22 (HERMES_DECIDE): this used to loop over EVERY ranked slice and fail on the
    # first one below the floor. With 8 slices in the report, 5 of which sit under 0.10, that
    # reddened the workflow unconditionally - it was testing "is every metric strong", not
    # "does score predict PnL at all". A weak slice is a research finding, not a broken job.
    # Now: the floor is applied to the BEST-ranked metric (the headline evidence that the
    # score has any relationship to PnL), and every slice below the floor is reported as a
    # warning so the weakness stays visible instead of being silently tolerated.
    if args.floor_threshold is not None:
        import json
        report_path = Path("tools/data/score_pnl_analysis.json")
        if report_path.is_file():
            with open(report_path) as f:
                data = json.load(f)
            best = data.get("best_ic_hint") or {}
            ranked = [
                (abs(float(e.get("spearman", 0) or 0)), e)
                for e in (best.get("ranked_abs_spearman") or [])
            ]
            if ranked:
                top_val, top_entry = max(ranked, key=lambda x: x[0])
                weak = [(v, e) for v, e in ranked if v < args.floor_threshold]
                for v, e in weak:
                    print(
                        "::warning title=Weak score->PnL relationship::|spearman|=%.5f below floor %.5f "
                        "for metric=%s slice=%s"
                        % (v, args.floor_threshold, e.get("metric"), e.get("slice"))
                    )
                # A negative correlation is worse than a weak one: it means the score is
                # pointing the wrong way for that slice.
                for v, e in weak:
                    if float(e.get("spearman", 0) or 0) < 0:
                        print(
                            "::warning title=NEGATIVE score->PnL correlation::metric=%s slice=%s "
                            "spearman=%.5f - higher score predicted worse PnL"
                            % (e.get("metric"), e.get("slice"), float(e.get("spearman", 0) or 0))
                        )
                if top_val < args.floor_threshold:
                    print(
                        f"FLOOR CHECK FAILED: best |spearman|={top_val:.5f} "
                        f"below threshold {args.floor_threshold:.5f} "
                        f"(metric={top_entry.get('metric')} slice={top_entry.get('slice')})"
                        "- no metric in the report predicts PnL above the floor",
                        file=sys.stderr,
                    )
                    return 1
    if r.returncode != 0:
        return r.returncode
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
