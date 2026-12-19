#!/usr/bin/env python3
"""Data quality sweep for the live pick book and its forward records.

Checks the classes of defect that make a dashboard look healthy while the data
underneath is not:

  * **duplicate identity** in ``active_picks.json`` (same pick emitted twice --
    the three ``clone_hl_copy_lb_None::RENDERUSDT`` rows observed 2026-12-06)
  * **expired rows** still in the active book
  * **P/L = 0.0% outliers**: a resolved row whose recorded return is exactly
    zero is almost always "price never moved / price never fetched", not a
    breakeven trade, and it skews win rate and profit factor
  * **zero-mass profit factor**: a strategy whose resolved rows are mostly
    exactly flat displays a PF that is not a measured ratio
  * **censored profit factor** (the 99.x sentinel) presented as a measurement
  * **rows with no sample** (``decided_trades == 0``) rendered as performance
  * **stale sources**: a producer whose newest artifact is older than its budget
  * **structurally broken rows**: non-dict entries, NaN/Inf, missing entry price

Exit codes: 0 clean, 1 warnings, 2 critical.

Usage:
    python3 tools/data_quality_sweep.py
    python3 tools/data_quality_sweep.py --json audit_dashboard/data/data_quality_sweep.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

ACTIVE = REPO_ROOT / "alpha_engine" / "data" / "active_picks.json"
CLOSED = REPO_ROOT / "alpha_engine" / "data" / "closed_picks.json"
EXPIRED_ARCHIVE = REPO_ROOT / "alpha_engine" / "data" / "expired_picks_archive.json"
TRADER_PERF = REPO_ROOT / "copy_trader_intel" / "data" / "trader_performance.json"
HL_DB = REPO_ROOT / "copy_trader_intel" / "data" / "hyperliquid_trader_database.json"
SOURCE_FRESHNESS = REPO_ROOT / "copy_trader_intel" / "data" / "source_freshness.json"

# (path, label, max age in days). A producer older than this is stale.
SOURCE_BUDGETS = (
    (REPO_ROOT / "copy_trader_intel" / "data" / "okx_picks.json", "okx_picks", 2),
    (REPO_ROOT / "copy_trader_intel" / "data" / "bybit_picks.json", "bybit_picks", 2),
    (REPO_ROOT / "copy_trader_intel" / "data" / "bingx_picks.json", "bingx_picks", 2),
    (REPO_ROOT / "copy_trader_intel" / "data" / "dex_picks.json", "dex_picks", 2),
    # Static wallet roster (see wallet_strategy_profiler.load_hyperliquid_traders).
    # Budgeted at 90 days: it is a seed roster, not a live feed, but nine months
    # is stale even for a roster.
    (HL_DB, "hyperliquid_trader_database", 90),
    (REPO_ROOT / "copy_trader_intel" / "data" / "trader_trust.json", "trader_trust", 2),
)

CRITICAL = "critical"
WARN = "warning"
INFO = "info"

# Zero-mass PF guard. A profit factor is a ratio of real outcomes only when
# most resolved trades actually moved. Across this pick book 64.7% of
# resolved rows carry pnl_pct exactly 0.0, so a strategy can show PF > 2 from
# a handful of wins while its expectancy is ~0. Flag a strategy when its flat
# share is at least half and its PF excluding the flat rows is still high.
ZERO_MASS_MIN_ROWS = 30
ZERO_MASS_FLAT_SHARE = 0.5
ZERO_MASS_PF = 1.5


def _load(path: Path) -> List[dict]:
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError):
        return []
    if isinstance(data, dict):
        data = data.get("picks") or data.get("traders") or []
    return [r for r in data if isinstance(r, dict)]


def _num(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(out) or math.isinf(out):
        return None
    return out


def _ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def check_active() -> Dict[str, Any]:
    from alpha_engine.active_picks_store import infer_owner, pick_identity

    rows = _load(ACTIVE)
    findings: List[Dict[str, Any]] = []

    ids = Counter(pick_identity(r) for r in rows)
    dupes = {str(k): v for k, v in ids.items() if v > 1}
    if dupes:
        findings.append({
            "severity": CRITICAL,
            "kind": "duplicate_identity",
            "count": sum(v - 1 for v in dupes.values()),
            "detail": dupes,
        })

    try:
        from alpha_engine.prune_active_picks import is_expired
        now = datetime.now(timezone.utc)
        expired = [r for r in rows if is_expired(r, now)]
        if expired:
            findings.append({
                "severity": CRITICAL,
                "kind": "expired_rows_in_active_book",
                "count": len(expired),
                "detail": dict(Counter(infer_owner(r) for r in expired)),
            })
    except ImportError:
        pass

    no_entry = [r for r in rows if _num(r.get("entry_price") or r.get("entry")) in (None, 0.0)]
    if no_entry:
        findings.append({
            "severity": WARN,
            "kind": "missing_entry_price",
            "count": len(no_entry),
            "detail": [r.get("symbol") for r in no_entry][:10],
        })

    zero_conf = [r for r in rows if _num(r.get("confidence")) == 0.0]
    if zero_conf:
        findings.append({
            "severity": WARN,
            "kind": "zero_confidence",
            "count": len(zero_conf),
        })

    future = [
        r for r in rows
        if (_ts(r.get("created_at") or r.get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc))
        > datetime.now(timezone.utc) + timedelta(days=1)
    ]
    if future:
        findings.append({
            "severity": WARN,
            "kind": "future_timestamp",
            "count": len(future),
            "detail": [r.get("created_at") or r.get("timestamp") for r in future][:5],
        })

    return {
        "rows": len(rows),
        "owners": dict(Counter(infer_owner(r) for r in rows)),
        "findings": findings,
    }


def check_closed() -> Dict[str, Any]:
    rows = _load(CLOSED)
    findings: List[Dict[str, Any]] = []

    resolved = [
        r for r in rows
        if str(r.get("status") or "").upper()
        in ("CLOSED", "TP_HIT", "SL_HIT", "LOST", "TIME_EXIT", "EXPIRED", "WIN", "LOSS")
    ]

    zero_pl = [r for r in resolved if _num(r.get("pnl_pct")) == 0.0]
    if zero_pl:
        by_exit = Counter(str(r.get("exit_reason") or "?") for r in zero_pl)
        by_src = Counter(str(r.get("source_system") or "?") for r in zero_pl)
        findings.append({
            "severity": WARN,
            "kind": "resolved_with_zero_pl",
            "count": len(zero_pl),
            "pct_of_resolved": round(100.0 * len(zero_pl) / max(len(resolved), 1), 2),
            "by_exit_reason": dict(by_exit.most_common(8)),
            "by_source": dict(by_src.most_common(8)),
        })

    by_strategy: Dict[str, List[float]] = defaultdict(list)
    for r in resolved:
        pnl = _num(r.get("pnl_pct"))
        if pnl is None:
            continue
        key = str(r.get("strategy") or r.get("source_system") or "?")
        by_strategy[key].append(pnl)

    zero_mass = []
    for key, pnls in by_strategy.items():
        if len(pnls) < ZERO_MASS_MIN_ROWS:
            continue
        flat = sum(1 for p in pnls if p == 0.0)
        share = flat / len(pnls)
        if share < ZERO_MASS_FLAT_SHARE:
            continue
        wins = sum(p for p in pnls if p > 0)
        losses = -sum(p for p in pnls if p < 0)
        pf = (wins / losses) if losses > 0 else None
        if pf is not None and pf < ZERO_MASS_PF:
            continue
        zero_mass.append({
            "strategy": key,
            "n": len(pnls),
            "flat_share": round(share, 3),
            "pf_ex_flat": None if pf is None else round(pf, 2),
        })
    if zero_mass:
        findings.append({
            "severity": WARN,
            "kind": "zero_mass_profit_factor",
            "count": len(zero_mass),
            "note": "PF is not a measured ratio when most resolved trades are exactly "
                    "flat; audit intrabar truth before promoting any of these",
            "detail": sorted(zero_mass, key=lambda x: x["flat_share"], reverse=True)[:10],
        })

    missing_pl = [r for r in resolved if _num(r.get("pnl_pct")) is None]
    if missing_pl:
        findings.append({
            "severity": CRITICAL,
            "kind": "resolved_without_pnl",
            "count": len(missing_pl),
            "detail": [r.get("symbol") for r in missing_pl][:10],
        })

    bad_math = []
    for r in resolved:
        pnl = _num(r.get("pnl_pct"))
        if pnl is None:
            continue
        if abs(pnl) > 500:
            bad_math.append({"symbol": r.get("symbol"), "pnl_pct": pnl,
                             "exit_reason": r.get("exit_reason")})
    if bad_math:
        findings.append({
            "severity": WARN,
            "kind": "extreme_pnl_outlier",
            "count": len(bad_math),
            "detail": sorted(bad_math, key=lambda x: abs(x["pnl_pct"]), reverse=True)[:10],
        })

    ids = Counter(str(r.get("id")) for r in rows if r.get("id"))
    dupes = {k: v for k, v in ids.items() if v > 1}
    if dupes:
        findings.append({
            "severity": WARN,
            "kind": "duplicate_closed_id",
            "count": sum(v - 1 for v in dupes.values()),
            "detail": dict(list(dupes.items())[:5]),
        })

    return {
        "rows": len(rows),
        "resolved": len(resolved),
        "findings": findings,
    }


def check_trader_performance() -> Dict[str, Any]:
    data = None
    if TRADER_PERF.exists():
        try:
            data = json.loads(TRADER_PERF.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = None
    if not isinstance(data, list):
        return {"rows": 0, "findings": []}

    rows = [r for r in data if isinstance(r, dict)]
    findings: List[Dict[str, Any]] = []

    censored = [r for r in rows if r.get("profit_factor_censored")]
    if censored:
        findings.append({
            "severity": WARN,
            "kind": "censored_profit_factor",
            "count": len(censored),
            "note": "PF 99.x means 'no losing trades yet', not a measured ratio",
            "detail": [r.get("trader_name") for r in censored][:10],
        })

    no_sample = [
        r for r in rows
        if int(_num(r.get("decided_trades")) or 0) == 0
        and (abs(_num(r.get("avg_pnl_pct")) or 0) > 0 or (_num(r.get("win_rate")) or 0) > 0)
    ]
    if no_sample:
        findings.append({
            "severity": CRITICAL,
            "kind": "performance_without_resolved_trades",
            "count": len(no_sample),
            "detail": [r.get("trader_name") for r in no_sample][:10],
        })

    flat_rows = [
        r for r in rows
        if (_num(r.get("avg_pnl_pct")) == 0.0) and int(_num(r.get("closed")) or 0) == 0
    ]
    if flat_rows:
        findings.append({
            "severity": WARN,
            "kind": "pl_zero_with_no_closed_trades",
            "count": len(flat_rows),
            "note": "+0.0% P/L on a trader with 0 closed trades is an absence "
                    "of data rendered as a result",
            "detail": [r.get("trader_name") for r in flat_rows][:10],
        })

    return {"rows": len(rows), "findings": findings}


def _retired_files() -> set:
    """Basenames of sources retired in data/retired_sources.json.

    A retired source is expected to be empty or absent. Reporting it as a
    CRITICAL outage every run trains people to ignore the sweep.
    """
    path = REPO_ROOT / "copy_trader_intel" / "data" / "retired_sources.json"
    try:
        with open(path, encoding="utf-8") as fh:
            retired = (json.load(fh) or {}).get("retired") or {}
    except (OSError, json.JSONDecodeError):
        return set()
    names = set()
    for entry in retired.values():
        if not isinstance(entry, dict):
            continue
        for key in ("picks_file", "profiles_file"):
            if entry.get(key):
                names.add(Path(entry[key]).name)
    return names


def check_staleness() -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    budgets: List[Dict[str, Any]] = []
    retired = _retired_files()

    for path, label, max_days in SOURCE_BUDGETS:
        if path.name in retired:
            findings.append({
                "severity": INFO,
                "kind": "retired_source",
                "source": label,
                "note": "expected empty/stale -- see copy_trader_intel/data/retired_sources.json",
            })
            continue
        if not path.exists():
            findings.append({
                "severity": CRITICAL,
                "kind": "missing_source",
                "source": label,
                "path": str(path.relative_to(REPO_ROOT)),
            })
            continue

        newest: Optional[datetime] = None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            raw = None

        # Prefer an embedded generation timestamp; fall back to file mtime.
        candidates: List[Any] = []
        if isinstance(raw, dict):
            candidates.extend([
                raw.get("generated_at"), raw.get("last_updated"), raw.get("updated_at"),
            ])
            meta = raw.get("metadata")
            if isinstance(meta, dict):
                candidates.append(meta.get("generated_at"))
            for key in ("traders", "picks", "rows"):
                items = raw.get(key)
                if isinstance(items, list):
                    for item in items[:200]:
                        if isinstance(item, dict):
                            candidates.extend([
                                item.get("analysis_time"), item.get("created_at"),
                                item.get("timestamp"), item.get("last_updated"),
                            ])
        elif isinstance(raw, list):
            for item in raw[:200]:
                if isinstance(item, dict):
                    candidates.extend([
                        item.get("created_at"), item.get("timestamp"),
                        item.get("analysis_time"),
                    ])
        for cand in candidates:
            parsed = _ts(cand)
            if parsed and (newest is None or parsed > newest):
                newest = parsed

        size = path.stat().st_size
        if newest is None:
            newest = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            from_mtime = True
        else:
            from_mtime = False

        age_days = (now - newest).total_seconds() / 86400
        entry = {
            "source": label,
            "age_days": round(age_days, 1),
            "budget_days": max_days,
            "bytes": size,
            "timestamp_source": "mtime" if from_mtime else "embedded",
            "stale": age_days > max_days,
        }
        budgets.append(entry)

        if age_days > max_days:
            findings.append({
                "severity": CRITICAL if age_days > max_days * 3 else WARN,
                "kind": "stale_source",
                "source": label,
                "age_days": round(age_days, 1),
                "budget_days": max_days,
            })

        if size < 10:
            findings.append({
                "severity": CRITICAL,
                "kind": "empty_source",
                "source": label,
                "bytes": size,
            })

    return {"sources": budgets, "findings": findings}


def check_hl_database() -> Dict[str, Any]:
    if not HL_DB.exists():
        return {"findings": []}
    try:
        raw = json.loads(HL_DB.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"findings": [{"severity": CRITICAL, "kind": "hl_db_unreadable"}]}

    findings: List[Dict[str, Any]] = []
    traders = raw.get("traders") if isinstance(raw, dict) else None
    traders = [t for t in (traders or []) if isinstance(t, dict)]

    # This database stores `closed_trades_with_pnl`, NOT `total_trades`. An
    # earlier version of this check read `total_trades`, saw 0 everywhere, and
    # reported "89 dormant wallets (100%)" -- a false positive caused by the
    # field name, not by the data (73/89 carry closed trades).
    def _trades(t: dict) -> int:
        for field in ("closed_trades_with_pnl", "total_trades", "total_closed"):
            value = _num(t.get(field))
            if value is not None:
                return int(value)
        return 0

    # PF sentinel only means something where a PF field actually exists.
    bad_pf = [
        t for t in traders
        if ("profit_factor" in t and (_num(t.get("profit_factor")) or 0) >= 99.0
            and _trades(t) == 0)
    ]
    if bad_pf:
        findings.append({
            "severity": WARN,
            "kind": "hl_pf_sentinel_on_zero_trades",
            "count": len(bad_pf),
            "detail": [t.get("label") for t in bad_pf][:10],
        })

    dormant = [t for t in traders if _trades(t) == 0]
    if dormant:
        findings.append({
            "severity": WARN,
            "kind": "hl_dormant_wallets",
            "count": len(dormant),
            "pct": round(100.0 * len(dormant) / max(len(traders), 1), 1),
            "detail": [t.get("label") for t in dormant][:10],
        })

    generated = _ts((raw.get("metadata") or {}).get("generated_at")) if isinstance(raw, dict) else None
    if generated:
        age_days = (datetime.now(timezone.utc) - generated).total_seconds() / 86400
        findings.append({
            "severity": CRITICAL if age_days > 30 else WARN,
            "kind": "hl_db_age",
            "age_days": round(age_days, 1),
        })

    return {"traders": len(traders), "findings": findings}


def run() -> Dict[str, Any]:
    sections = {
        "active_picks": check_active(),
        "closed_picks": check_closed(),
        "trader_performance": check_trader_performance(),
        "staleness": check_staleness(),
        "hyperliquid": check_hl_database(),
    }

    all_findings: List[Dict[str, Any]] = []
    for name, section in sections.items():
        for finding in section.get("findings", []):
            all_findings.append({"section": name, **finding})

    critical = sum(1 for f in all_findings if f.get("severity") == CRITICAL)
    warnings = sum(1 for f in all_findings if f.get("severity") == WARN)

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "critical": critical,
            "warnings": warnings,
            "active_rows": sections["active_picks"]["rows"],
            "closed_rows": sections["closed_picks"]["rows"],
        },
        "findings": all_findings,
        "sections": sections,
        "verdict": "CRITICAL" if critical else ("WARN" if warnings else "CLEAN"),
    }


def _print_report(report: Dict[str, Any]) -> None:
    summary = report["summary"]
    print(f"Data quality sweep — {report['generated_at']}")
    print(f"  active rows : {summary['active_rows']}")
    print(f"  closed rows : {summary['closed_rows']}")
    print(f"  critical    : {summary['critical']}")
    print(f"  warnings    : {summary['warnings']}")
    print(f"  verdict     : {report['verdict']}")
    print()
    if not report["findings"]:
        print("No findings.")
        return
    by_sev = defaultdict(list)
    for finding in report["findings"]:
        by_sev[finding["severity"]].append(finding)
    for severity in (CRITICAL, WARN):
        for finding in by_sev.get(severity, []):
            head = f"[{severity.upper()}] {finding['section']}.{finding['kind']}"
            extra = {k: v for k, v in finding.items()
                     if k not in ("severity", "section", "kind", "detail", "note")}
            print(f"{head}  {json.dumps(extra, default=str)}")
            if finding.get("note"):
                print(f"    note: {finding['note']}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Data quality sweep for the pick book")
    ap.add_argument("--json", dest="out", help="Write the full report as JSON")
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
