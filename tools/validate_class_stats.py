#!/usr/bin/env python3
"""Validate per-asset-class statistics against the raw records they claim to summarise.

Why this exists (2026-12-06)
----------------------------
The audit dashboards publish per-class win rates, profit factors and average PnL.
Those numbers are consumed as if they were measurements. Three things were never
checked end to end:

  1. **Internal arithmetic.** `strategy_perf_by_class.json` is produced from MySQL
     (`ejaguiar1_stocks.strategy_perf_by_class`). Nothing recomputed `wins+losses==n`,
     `win_rate_pct == 100*wins/n`, or `avg_pnl_pct == total/n` from the published
     cells themselves.
  2. **Sample size.** The file's own note says "NOT edge-proven -- apply the #111
     attribution gate (alpha vs beta) + n>=30 + DSR". It publishes cells at n=5.
  3. **Coverage.** `alpha_engine/data/closed_picks.json` carries `asset_class=None`
     on the large majority of rows, so any per-class statistic derived from it
     silently drops most of the sample instead of reporting "unclassified".

This tool does not decide whether an edge is real. It answers a narrower and fully
checkable question: *do the published per-class numbers survive recomputation from
the records they are built from, and are their samples large enough to be read?*

Checks
------
  A. published-cell arithmetic (n, wins/losses, win rate, avg, total)
  B. profit-factor sentinels (>=99) and small-sample cells (n < 30)
  C. per-class recompute from the raw forward ledger (`reports/forward_observations.jsonl`)
  D. per-class recompute from `alpha_engine/data/closed_picks.json`
  E. asset-class coverage in the raw ledgers

Exit codes: 0 clean, 1 warnings, 2 hard arithmetic inconsistencies.

Usage:
    python3 tools/validate_class_stats.py
    python3 tools/validate_class_stats.py --json audit_dashboard/data/class_stats_validation.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

PERF_BY_CLASS = REPO_ROOT / "audit_dashboard" / "data" / "strategy_perf_by_class.json"
FORWARD_LEDGER = REPO_ROOT / "reports" / "forward_observations.jsonl"
CLOSED_PICKS = REPO_ROOT / "alpha_engine" / "data" / "closed_picks.json"
MONEY_READY = REPO_ROOT / "audit_dashboard" / "data" / "money_ready_verdict.json"

# The repo's own stated bar for reading a cell as evidence.
MIN_SAMPLE = 30
PF_SENTINEL = 99.0
TOLERANCE_PP = 0.05  # percentage points
CLEAN_CLASSES = ("CRYPTO", "EQUITY", "STOCKS", "FOREX", "COMMODITY", "ETF", "BOND",
                 "FUTURES", "CHEAP_STOCKS")

CRITICAL = "critical"
WARN = "warning"
INFO = "info"


def _num(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


# ── stats primitives ─────────────────────────────────────────────────────────
def summarise(pnls: List[float]) -> Dict[str, Any]:
    n = len(pnls)
    if not n:
        return {"n": 0, "wins": 0, "losses": 0, "win_rate_pct": None,
                "avg_pnl_pct": None, "total_pnl_pct": None, "profit_factor": None}
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)
    gross_win = sum(p for p in pnls if p > 0)
    gross_loss = abs(sum(p for p in pnls if p < 0))
    decided = wins + losses
    return {
        "n": n,
        "wins": wins,
        "losses": losses,
        "flats": n - decided,
        "win_rate_pct": round(100.0 * wins / decided, 4) if decided else None,
        "avg_pnl_pct": round(sum(pnls) / n, 6),
        "total_pnl_pct": round(sum(pnls), 6),
        "profit_factor": round(gross_win / gross_loss, 4) if gross_loss > 0 else None,
        "profit_factor_censored": gross_loss == 0 and gross_win > 0,
    }


# ── A. published cell arithmetic ─────────────────────────────────────────────
def check_published_cells() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    data = _load_json(PERF_BY_CLASS)
    findings: List[Dict[str, Any]] = []
    if not isinstance(data, dict):
        return {"available": False}, [{"severity": CRITICAL, "kind": "published_file_unreadable",
                                       "path": str(PERF_BY_CLASS)}]

    by_class = data.get("by_class") or {}
    per_class: Dict[str, Any] = {}
    total_cells = 0
    bad_math: List[Dict[str, Any]] = []
    small: List[Dict[str, Any]] = []
    sentinels: List[Dict[str, Any]] = []

    for asset_class, cells in by_class.items():
        cells = [c for c in (cells or []) if isinstance(c, dict)]
        total_cells += len(cells)
        agg_n = agg_w = agg_l = 0
        agg_pnl = 0.0
        for cell in cells:
            n = int(_num(cell.get("n")) or 0)
            wins = int(_num(cell.get("wins")) or 0)
            losses = int(_num(cell.get("losses")) or 0)
            wr = _num(cell.get("win_rate_pct"))
            avg = _num(cell.get("avg_pnl_pct"))
            tot = _num(cell.get("total_pnl_pct"))
            pf = _num(cell.get("profit_factor"))

            agg_n += n
            agg_w += wins
            agg_l += losses
            if tot is not None:
                agg_pnl += tot

            problem = None
            if n and wins + losses != n:
                problem = f"wins+losses={wins + losses} != n={n}"
            elif n and wr is not None and wins + losses:
                expected = 100.0 * wins / (wins + losses)
                if abs(expected - wr) > TOLERANCE_PP:
                    problem = f"win_rate_pct={wr} but wins/(wins+losses)={expected:.4f}"
            elif n and avg is not None and tot is not None:
                expected = tot / n
                if abs(expected - avg) > TOLERANCE_PP:
                    problem = f"avg_pnl_pct={avg} but total/n={expected:.6f}"
            if problem:
                bad_math.append({"class": asset_class, "strategy": cell.get("strategy"),
                                 "problem": problem})

            if n < MIN_SAMPLE:
                small.append({"class": asset_class, "strategy": cell.get("strategy"),
                              "n": n, "win_rate_pct": wr, "profit_factor": pf})
            if pf is not None and pf >= PF_SENTINEL:
                sentinels.append({"class": asset_class, "strategy": cell.get("strategy"),
                                  "n": n, "profit_factor": pf})

        per_class[asset_class] = {
            "cells": len(cells),
            "n": agg_n,
            "wins": agg_w,
            "losses": agg_l,
            "win_rate_pct": round(100.0 * agg_w / (agg_w + agg_l), 4) if (agg_w + agg_l) else None,
            "sum_total_pnl_pct": round(agg_pnl, 4),
            "sum_total_pnl_pct_note": "sum of per-cell totals, not a portfolio return",
            "cells_below_min_sample": sum(
                1 for c in cells if int(_num(c.get("n")) or 0) < MIN_SAMPLE
            ),
        }

    if bad_math:
        findings.append({
            "severity": CRITICAL,
            "kind": "published_cell_arithmetic",
            "count": len(bad_math),
            "detail": bad_math[:10],
        })
    if small:
        findings.append({
            "severity": WARN,
            "kind": "published_cells_below_min_sample",
            "count": len(small),
            "pct_of_cells": round(100.0 * len(small) / max(total_cells, 1), 2),
            "min_sample": MIN_SAMPLE,
            "note": "file's own note requires n>=30 + DSR before any money-ready claim",
            "detail": sorted(small, key=lambda x: -x["n"])[:10],
        })
    if sentinels:
        findings.append({
            "severity": WARN,
            "kind": "published_pf_sentinel",
            "count": len(sentinels),
            "note": "PF>=99 means 'no losing trades in the sample', not a measured ratio",
            "detail": sentinels[:10],
        })

    return {
        "available": True,
        "generated_at": data.get("generated_at"),
        "source": data.get("source"),
        "declared_classes": data.get("n_classes"),
        "declared_cells": data.get("n_cells"),
        "actual_classes": len(by_class),
        "actual_cells": total_cells,
        "per_class": per_class,
    }, findings


# ── C. raw forward ledger ────────────────────────────────────────────────────
def check_forward_ledger() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    findings: List[Dict[str, Any]] = []
    if not FORWARD_LEDGER.exists():
        return {"available": False}, [{"severity": CRITICAL, "kind": "forward_ledger_missing"}]

    rows: List[dict] = []
    bad_lines = 0
    with open(FORWARD_LEDGER, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad_lines += 1

    by_class: Dict[str, List[float]] = defaultdict(list)
    unclassified = 0
    unpriced = 0
    gross_mismatch: List[dict] = []

    for row in rows:
        asset_class = str(row.get("asset_class") or "").strip().upper()
        entry = _num(row.get("entry_px"))
        exit_px = _num(row.get("exit_px"))
        side = str(row.get("side") or "").upper()
        if not asset_class:
            unclassified += 1
        if entry is None or exit_px is None or entry == 0:
            unpriced += 1
            continue
        sign = 1.0 if side in ("LONG", "BUY", "") else -1.0
        gross_pct = (exit_px - entry) / entry * 100.0 * sign
        # Net of explicit costs the record already carries.
        slip = _num(row.get("slippage_bps")) or 0.0
        fees = _num(row.get("fees")) or 0.0
        net_pct = gross_pct - (slip / 100.0) - fees

        mismatch = _num(row.get("gross_mismatch_pp"))
        if mismatch is not None and abs(mismatch) > 0.5:
            gross_mismatch.append({"id": row.get("id"), "gross_mismatch_pp": mismatch})

        by_class[asset_class or "UNCLASSIFIED"].append(net_pct)

    per_class = {cls: summarise(vals) for cls, vals in sorted(by_class.items())}

    if unclassified:
        findings.append({
            "severity": WARN,
            "kind": "forward_rows_unclassified",
            "count": unclassified,
            "pct": round(100.0 * unclassified / max(len(rows), 1), 2),
        })
    if unpriced:
        findings.append({
            "severity": WARN,
            "kind": "forward_rows_unpriced",
            "count": unpriced,
            "note": "no entry_px/exit_px, so no return is computable",
        })
    if bad_lines:
        findings.append({"severity": CRITICAL, "kind": "forward_ledger_bad_lines",
                         "count": bad_lines})
    if gross_mismatch:
        findings.append({
            "severity": INFO,
            "kind": "forward_gross_mismatch",
            "count": len(gross_mismatch),
            "note": "gross_mismatch_pp > 0.5 between computed and recorded gross return",
            "detail": gross_mismatch[:10],
        })

    thin = {cls: s["n"] for cls, s in per_class.items()
            if s["n"] and s["n"] < MIN_SAMPLE}
    if thin:
        findings.append({
            "severity": WARN,
            "kind": "forward_classes_below_min_sample",
            "count": len(thin),
            "detail": thin,
        })

    return {
        "available": True,
        "rows": len(rows),
        "per_class": per_class,
        "costs": {"slippage_applied": True, "fees_applied": True},
    }, findings


# ── D. closed picks ──────────────────────────────────────────────────────────
def check_closed_picks() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    data = _load_json(CLOSED_PICKS)
    findings: List[Dict[str, Any]] = []
    if not isinstance(data, list):
        return {"available": False}, [{"severity": CRITICAL, "kind": "closed_picks_unreadable"}]

    rows = [r for r in data if isinstance(r, dict)]
    unclassified = sum(1 for r in rows if not str(r.get("asset_class") or "").strip())
    excluded = sum(1 for r in rows if r.get("excluded_from_stats"))
    null_pnl = sum(1 for r in rows if _num(r.get("pnl_pct")) is None)
    zero_pnl = sum(1 for r in rows if _num(r.get("pnl_pct")) == 0.0)

    by_class: Dict[str, List[float]] = defaultdict(list)
    for row in rows:
        if row.get("excluded_from_stats"):
            continue
        pnl = _num(row.get("pnl_pct"))
        if pnl is None:
            continue
        cls = str(row.get("asset_class") or "").strip().upper() or "UNCLASSIFIED"
        by_class[cls].append(pnl)

    per_class = {cls: summarise(vals) for cls, vals in sorted(by_class.items())}

    coverage_pct = round(100.0 * unclassified / max(len(rows), 1), 2)
    if coverage_pct >= 10:
        findings.append({
            "severity": CRITICAL if coverage_pct >= 50 else WARN,
            "kind": "closed_picks_class_coverage",
            "rows": len(rows),
            "unclassified": unclassified,
            "pct_unclassified": coverage_pct,
            "note": "any per-class statistic built from this file drops these rows "
                    "silently rather than reporting them as unclassified",
        })
    if zero_pnl:
        findings.append({
            "severity": WARN,
            "kind": "closed_picks_zero_pnl",
            "count": zero_pnl,
            "note": "exact 0.0 is usually an unmeasurable close, not a breakeven trade",
        })

    return {
        "available": True,
        "rows": len(rows),
        "unclassified": unclassified,
        "pct_unclassified": coverage_pct,
        "excluded_from_stats": excluded,
        "null_pnl": null_pnl,
        "zero_pnl": zero_pnl,
        "per_class": per_class,
    }, findings


# ── E. cross-source comparison ───────────────────────────────────────────────
def cross_check(forward: Dict[str, Any], published: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compare the two independent per-class samples. They are NOT the same data."""
    findings: List[Dict[str, Any]] = []
    if not forward.get("available") or not published.get("available"):
        return findings

    pub = published.get("per_class") or {}
    fwd = forward.get("per_class") or {}
    rows = []
    for cls in sorted(set(pub) | set(fwd)):
        p = pub.get(cls) or {}
        f = fwd.get(cls) or {}
        rows.append({
            "class": cls,
            "published_n": p.get("n"),
            "published_win_rate_pct": p.get("win_rate_pct"),
            "forward_n": f.get("n"),
            "forward_win_rate_pct": f.get("win_rate_pct"),
            "forward_avg_pnl_pct": f.get("avg_pnl_pct"),
        })
    findings.append({
        "severity": INFO,
        "kind": "published_vs_forward",
        "note": "the two samples are different populations; a gap is not by itself an error",
        "detail": rows,
    })
    return findings


def run() -> Dict[str, Any]:
    published, f_pub = check_published_cells()
    forward, f_fwd = check_forward_ledger()
    closed, f_closed = check_closed_picks()
    findings = f_pub + f_fwd + f_closed + cross_check(forward, published)

    critical = sum(1 for f in findings if f["severity"] == CRITICAL)
    warnings = sum(1 for f in findings if f["severity"] == WARN)

    return {
        "generated_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "critical": critical,
            "warnings": warnings,
            "published_cells": published.get("actual_cells"),
            "forward_rows": forward.get("rows"),
            "closed_rows": closed.get("rows"),
            "min_sample": MIN_SAMPLE,
        },
        "verdict": "CRITICAL" if critical else ("WARN" if warnings else "CLEAN"),
        "findings": findings,
        "published": published,
        "forward": forward,
        "closed": closed,
    }


def _print_report(report: Dict[str, Any]) -> None:
    s = report["summary"]
    print(f"Per-asset-class statistics validation — {report['generated_at']}")
    print(f"  published cells : {s['published_cells']}")
    print(f"  forward rows    : {s['forward_rows']}")
    print(f"  closed rows     : {s['closed_rows']}")
    print(f"  critical        : {s['critical']}   warnings: {s['warnings']}")
    print(f"  verdict         : {report['verdict']}")
    print()

    for f in report["findings"]:
        if f["severity"] == INFO:
            continue
        extra = {k: v for k, v in f.items() if k not in ("severity", "kind", "detail", "note")}
        print(f"[{f['severity'].upper()}] {f['kind']}  {json.dumps(extra, default=str)}")
        if f.get("note"):
            print(f"    note: {f['note']}")

    print("\n--- per class (forward ledger, net of slippage+fees) ---")
    print(f"{'class':<14}{'n':>6}{'WR%':>9}{'avg%':>10}{'PF':>10}{'censored':>10}")
    for cls, v in (report["forward"].get("per_class") or {}).items():
        wr = f"{v['win_rate_pct']:.1f}" if v["win_rate_pct"] is not None else "n/a"
        avg = f"{v['avg_pnl_pct']:.3f}" if v["avg_pnl_pct"] is not None else "n/a"
        pf = f"{v['profit_factor']:.2f}" if v["profit_factor"] is not None else "n/a"
        print(f"{cls:<14}{v['n']:>6}{wr:>9}{avg:>10}{pf:>10}{str(v.get('profit_factor_censored', False)):>10}")

    print("\n--- per class (published, aggregated from cells) ---")
    # Sigma is the sum of each cell's total_pnl_pct. It is NOT a portfolio return:
    # a 5-trade cell and a 2000-trade cell contribute equally. Read n and WR, not Sigma.
    print(f"{'class':<14}{'cells':>7}{'n':>7}{'WR%':>9}{'Sum totals%':>13}")
    for cls, v in (report["published"].get("per_class") or {}).items():
        wr = f"{v['win_rate_pct']:.1f}" if v["win_rate_pct"] is not None else "n/a"
        print(f"{cls:<14}{v['cells']:>7}{v['n']:>7}{wr:>9}{v['sum_total_pnl_pct']:>11}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate per-asset-class statistics")
    ap.add_argument("--json", dest="out")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    report = run()
    if not args.quiet:
        _print_report(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"\nWrote {out}")

    if report["summary"]["critical"]:
        return 2
    if report["summary"]["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
