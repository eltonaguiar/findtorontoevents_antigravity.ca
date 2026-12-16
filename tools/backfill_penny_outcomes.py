#!/usr/bin/env python3
"""Backfill PENNY_STOCK closed outcomes from the local penny report history.

The hourly outcome resolver only reads the *latest* penny report
(``findstocks/portfolio2/data/penny_picks_latest.json``). Older reports are
overwritten, so picks that never hit TP/SL before the next report was
published were never resolved and never reached ``closed_picks.json``.

This tool replays the git history of the report for the last N days:

1. Collect every commit that changed the report (``git log --all``).
2. Keep the latest commit per report date (``date`` field, or commit date).
3. Normalise each pick with the resolver's own ``_load_penny_picks`` schema
   (same id ``penny_<SYMBOL>_<YYYY-MM-DD>``, same LONG/SHORT inference).
4. Replay daily yfinance bars from the report date forward with the
   resolver's ``_fetch_yfinance_ohlc_window`` + ``_scan_ohlc_for_touch``.
5. Append resolved rows to ``alpha_engine/data/closed_picks.json``, skipping
   ids that already exist (idempotent).

Picks with no TP/SL touch in the window are left unresolved (reported as
``no_touch``). No outcome is fabricated.

Usage:
    python tools/backfill_penny_outcomes.py --days 30 --dry-run
    python tools/backfill_penny_outcomes.py --days 30
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine import outcome_resolver as R  # noqa: E402

log = logging.getLogger("backfill_penny_outcomes")

REPORT_REL = "findstocks/portfolio2/data/penny_picks_latest.json"
CLOSED_PICKS_FILE = REPO_ROOT / "alpha_engine" / "data" / "closed_picks.json"
REPORT_SUBJECT_PREFIX = "Update penny stock picks"
# Max |pnl| allowed for a gapped fill. Normal TP/SL bands are ~0.15-0.35;
# anything above this on a gap is treated as a price-scale mismatch.
MAX_GAPPED_PNL = 1.0


def _git(*args: str) -> str:
    res = subprocess.run(
        ["git", *args], cwd=str(REPO_ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr.strip()}")
    return res.stdout


def collect_reports(since_date: str) -> list[dict]:
    """Return one report per date (latest commit wins), newest first.

    Each item: {"commit", "commit_date", "report_date", "data"}.
    """
    out = _git(
        "log", "--all", f"--since={since_date}", "--format=%H|%ci|%s",
        "--", REPORT_REL,
    )
    by_date: dict[str, dict] = {}
    for line in out.splitlines():
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        commit, commit_date, subject = parts
        if not subject.startswith(REPORT_SUBJECT_PREFIX):
            continue
        raw = _git("show", f"{commit}:{REPORT_REL}")
        try:
            data = json.loads(raw)
        except Exception as exc:
            log.warning("skip %s: bad JSON (%s)", commit[:10], exc)
            continue
        if not isinstance(data, dict) or not isinstance(data.get("top_picks"), list):
            continue
        report_date = str(data.get("date") or data.get("generated_at") or "")[:10]
        if not report_date[:4].isdigit():
            report_date = commit_date[:10]
        prev = by_date.get(report_date)
        # git log is newest-first; keep the first (latest) commit per date.
        if prev is None:
            by_date[report_date] = {
                "commit": commit, "commit_date": commit_date,
                "report_date": report_date, "data": data,
            }
    return sorted(by_date.values(), key=lambda r: r["report_date"], reverse=True)


def normalise_report(report: dict) -> list[dict]:
    """Normalise one report with the resolver's own loader schema."""
    data = report["data"]
    run_date = str(data.get("date") or data.get("generated_at") or report["report_date"])
    out = []
    for p in data.get("top_picks", []):
        if not isinstance(p, dict) or not p.get("symbol"):
            continue
        entry = R._safe_float(p.get("entry_price", p.get("price", 0)))
        if entry <= 0:
            continue
        tp = R._safe_float(p.get("take_profit", p.get("targetPrice", 0)))
        sl = R._safe_float(p.get("stop_loss", p.get("stopPrice", 0)))
        pick = dict(p)
        pick["asset_class"] = "PENNY_STOCK"
        pick["category"] = "PENNY_STOCK"
        pick["entry_price"] = entry
        pick["take_profit"] = tp
        pick["stop_loss"] = sl
        if not pick.get("direction"):
            pick["direction"] = "LONG" if (tp <= 0 or tp > entry) else "SHORT"
        if not pick.get("strategy"):
            pick["strategy"] = "penny_stock_picks"
        if not pick.get("source_system"):
            pick["source_system"] = "penny_stock_picks"
        if not (pick.get("entry_date") or pick.get("entry_time") or pick.get("timestamp")):
            pick["entry_date"] = run_date[:10] if run_date[:4].isdigit() else ""
        if not pick.get("id"):
            pick["id"] = R._penny_pick_id(pick["symbol"], run_date)
        pick["_report_commit"] = report["commit"][:12]
        pick["_report_date"] = report["report_date"]
        out.append(pick)
    return out


def resolve_pick(pick: dict, fetch_bars=None, today: str | None = None) -> dict:
    """Replay one penny pick. Returns a result dict.

    ``status`` is one of: resolved, no_touch, no_bars, scale_mismatch,
    implausible, invalid.
    """
    fetch_bars = fetch_bars or R._fetch_yfinance_ohlc_window
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    symbol = pick.get("symbol", "")
    entry = R._safe_float(pick.get("entry_price"))
    tp = R._safe_float(pick.get("take_profit"))
    sl = R._safe_float(pick.get("stop_loss"))
    direction = R._infer_direction(pick)
    if entry <= 0 or (tp <= 0 and sl <= 0):
        return {"status": "invalid", "symbol": symbol, "id": pick.get("id")}

    entry_date = str(pick.get("entry_date") or pick.get("_report_date") or "")[:10]
    entry_dt = R._parse_utc_timestamp(entry_date) if entry_date else None
    bars = fetch_bars(symbol, entry_dt) or []
    if not bars:
        return {"status": "no_bars", "symbol": symbol, "id": pick.get("id")}

    hit = R._scan_ohlc_for_touch(bars, direction, tp, sl)
    if hit is None:
        return {"status": "no_touch", "symbol": symbol, "id": pick.get("id")}

    exit_price = float(hit["price"])
    if entry > 0 and exit_price > 0:
        ratio = max(exit_price / entry, entry / exit_price)
        if ratio > 10.0:
            return {"status": "scale_mismatch", "symbol": symbol,
                    "id": pick.get("id"), "ratio": round(ratio, 2)}

    pnl_pct = R.compute_pnl(entry, exit_price, direction)
    cap = R._pnl_sanity_cap_for("PENNY_STOCK")
    if abs(pnl_pct) > cap:
        return {"status": "implausible", "symbol": symbol,
                "id": pick.get("id"), "pnl": round(pnl_pct, 6)}

    # A gapped fill on a penny pick can only be a real fill if the exit is
    # close to the entry scale. A gap far beyond the TP/SL band (e.g. CYPH:
    # report price ~1.4-2.0, yfinance bars ~8-20) is a price-scale mismatch,
    # not a trade. Reject it instead of recording a fake +800% win.
    if hit.get("gapped") and abs(pnl_pct) > MAX_GAPPED_PNL:
        return {"status": "scale_mismatch", "symbol": symbol,
                "id": pick.get("id"), "pnl": round(pnl_pct, 6),
                "reason": "gapped_fill_outside_band"}

    outcome = R.classify_outcome(pnl_pct, asset_class="PENNY_STOCK")
    row = dict(pick)
    row["exit_price"] = exit_price
    row["pnl_pct"] = round(pnl_pct, 6)
    row["status"] = outcome
    try:
        from alpha_engine.charter_slippage import stamp_pick_net_pnl
        stamp_pick_net_pnl(row)
    except ImportError:
        pass
    row["exit_reason"] = hit["reason"]
    row["resolved_at"] = datetime.now(timezone.utc).isoformat()
    row["resolved_by"] = "penny_backfill"
    row["resolver_version"] = R.RESOLVER_VERSION
    row["direction"] = direction
    row["_replay_bar_date"] = hit.get("bar_date", "")
    row["_gapped"] = bool(hit.get("gapped"))
    row["_backfill"] = True
    return {"status": "resolved", "symbol": symbol, "id": row["id"], "row": row}


def run_backfill(days: int = 30, dry_run: bool = False,
                 fetch_bars=None, closed_file: Path | None = None,
                 since_date: str | None = None) -> dict:
    closed_file = closed_file or CLOSED_PICKS_FILE
    since = since_date or (
        datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    reports = collect_reports(since)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    existing: list[dict] = []
    if closed_file.exists():
        with open(closed_file, "r", encoding="utf-8") as f:
            existing = json.load(f)
    existing_ids = {p.get("id", "") for p in existing if isinstance(p, dict) and p.get("id")}

    summary = {
        "since": since, "reports": len(reports), "picks": 0,
        "resolved": 0, "tp_hits": 0, "sl_hits": 0, "no_touch": 0,
        "no_bars": 0, "scale_mismatch": 0, "implausible": 0, "invalid": 0,
        "already_closed": 0, "added": 0, "rows": [],
    }
    new_rows: list[dict] = []
    for rep in reports:
        for pick in normalise_report(rep):
            summary["picks"] += 1
            pid = pick.get("id")
            if pid in existing_ids:
                summary["already_closed"] += 1
                continue
            res = resolve_pick(pick, fetch_bars=fetch_bars, today=today)
            st = res["status"]
            if st == "resolved":
                row = res["row"]
                summary["resolved"] += 1
                if row["exit_reason"] == "TP_HIT_REPLAY":
                    summary["tp_hits"] += 1
                else:
                    summary["sl_hits"] += 1
                new_rows.append(row)
                existing_ids.add(pid)
                summary["rows"].append({
                    "id": pid, "symbol": row["symbol"],
                    "report_date": row.get("_report_date"),
                    "exit_reason": row["exit_reason"],
                    "bar_date": row.get("_replay_bar_date"),
                    "pnl_pct": row["pnl_pct"], "status": row["status"],
                })
            else:
                summary[st] = summary.get(st, 0) + 1

    summary["added"] = len(new_rows)
    if new_rows and not dry_run:
        existing.extend(new_rows)
        with open(closed_file, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, default=str)
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30,
                    help="look back this many days of report history (default 30)")
    ap.add_argument("--since", default=None,
                    help="explicit YYYY-MM-DD start date (overrides --days)")
    ap.add_argument("--dry-run", action="store_true",
                    help="replay and print the summary, do not write closed_picks.json")
    ap.add_argument("--json", action="store_true", help="print summary as JSON")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    summary = run_backfill(days=args.days, dry_run=args.dry_run,
                           since_date=args.since)
    if args.json:
        print(json.dumps(summary, indent=2, default=str))
    else:
        print(f"since={summary['since']} reports={summary['reports']} "
              f"picks={summary['picks']} resolved={summary['resolved']} "
              f"(tp={summary['tp_hits']} sl={summary['sl_hits']}) "
              f"no_touch={summary['no_touch']} no_bars={summary['no_bars']} "
              f"already_closed={summary['already_closed']} "
              f"added={summary['added']}{' (dry-run)' if args.dry_run else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
