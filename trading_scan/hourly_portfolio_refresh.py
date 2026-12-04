#!/usr/bin/env python3
"""Hourly paper-portfolio refresh (mark-to-market only).

PAPER ONLY. This script NEVER places, cancels or modifies orders and talks to no
broker. It:

  (a) reads the latest picks file from ``updates/papertrade/`` (newest by the
      timestamp prefix in the filename; walks back to the newest file that
      actually carries picks),
  (b) fetches a current price per symbol (yfinance, short timeout; a symbol that
      fails, times out or has no network is skipped, never guessed),
  (c) marks each pick to market with the correct direction sign
      (LONG: +, SHORT: -),
  (d) writes a NEW timestamped file ``updates/papertrade/portfolio_<UTC-hour>.json``
      and appends one summary line to ``updates/papertrade/performance_log.jsonl``,
  (e) never overwrites a previous hour (exclusive create; if the hour file
      exists the run is a no-op).

Modes:
  --selftest   run the embedded fixture that asserts the PnL math, the
               direction signs, the summary stats and the no-overwrite guard.
  --dry-run    fetch and print, write nothing. This is also the effective
               default when no symbol could be priced (no network): the run
               degrades to a dry run instead of writing an empty portfolio.
  --offline    do not touch the network at all (implies --dry-run).

Exit codes: 0 success / no-op / dry run, 1 unexpected error.

Usage:
  python3 trading_scan/hourly_portfolio_refresh.py --selftest
  python3 trading_scan/hourly_portfolio_refresh.py --dry-run
  python3 trading_scan/hourly_portfolio_refresh.py
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PAPERTRADE_DIR = REPO_ROOT / "updates" / "papertrade"
PERFORMANCE_LOG = PAPERTRADE_DIR / "performance_log.jsonl"

PRICE_TIMEOUT_S = 8.0
PNL_ROUND = 6


# ---------------------------------------------------------------------------
# time / file discovery
# ---------------------------------------------------------------------------
def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hour_label(now: datetime) -> str:
    """UTC hour bucket, e.g. 2026-12-03T17Z."""
    return now.strftime("%Y-%m-%dT%HZ")


def parse_picks_timestamp(path: Path) -> datetime | None:
    """Parse the leading ``YYYY-MM-DDTHHMMZ`` token of a picks filename."""
    token = path.name.split("_", 1)[0]
    try:
        return datetime.strptime(token, "%Y-%m-%dT%H%MZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def select_latest_picks_file(directory: Path = PAPERTRADE_DIR) -> tuple[Path, dict[str, Any]]:
    """Newest picks file by filename timestamp.

    Squad files can legitimately carry an empty ``picks`` list (no strategy
    cleared the gates), so the newest file is preferred but the newest file with
    a non-empty picks list wins if the newest one is empty. Raises FileNotFoundError
    if nothing parses.
    """
    candidates = []
    for path in directory.glob("*_picks.json"):
        ts = parse_picks_timestamp(path)
        if ts is not None:
            candidates.append((ts, path))
    if not candidates:
        raise FileNotFoundError(f"no *_picks.json with a timestamp prefix in {directory}")
    candidates.sort(key=lambda item: item[0], reverse=True)

    fallback: tuple[Path, dict[str, Any]] | None = None
    for _ts, path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if fallback is None:
            fallback = (path, data)
        if data.get("picks"):
            return path, data
    if fallback is None:
        raise FileNotFoundError(f"no readable picks file in {directory}")
    return fallback


# ---------------------------------------------------------------------------
# PnL math
# ---------------------------------------------------------------------------
def direction_sign(direction: str | None) -> int:
    """+1 for LONG/BUY, -1 for SHORT/SELL. Anything else is an error, not a guess."""
    normalized = (direction or "").strip().upper()
    if normalized in ("LONG", "BUY"):
        return 1
    if normalized in ("SHORT", "SELL"):
        return -1
    raise ValueError(f"unknown direction: {direction!r}")


def mark_pick(pick: dict[str, Any], price: float | None) -> dict[str, Any]:
    """Mark one pick to market. pnl_quote is per-unit in the quote currency;
    pnl_pct is the signed return on the entry notional, so it is comparable
    across asset classes."""
    symbol = pick.get("symbol")
    direction = pick.get("direction")
    entry = pick.get("entry_price")
    row: dict[str, Any] = {
        "symbol": symbol,
        "asset_class": pick.get("asset_class") or "UNKNOWN",
        "direction": direction,
        "strategy": pick.get("strategy"),
        "source_system": pick.get("source_system"),
        "entry_price": entry,
        "mark_price": price,
    }
    try:
        sign = direction_sign(direction)
        entry_f = float(entry)
        if not math.isfinite(entry_f) or entry_f <= 0:
            raise ValueError("entry_price must be positive and finite")
    except (TypeError, ValueError) as exc:
        row.update(status="UNPRICED", reason=f"invalid pick: {exc}", pnl_quote=None, pnl_pct=None)
        return row
    if price is None or not math.isfinite(price) or price <= 0:
        row.update(status="UNPRICED", reason="no price", pnl_quote=None, pnl_pct=None)
        return row
    pnl_quote = (price - entry_f) * sign
    pnl_pct = pnl_quote / entry_f * 100.0
    row.update(
        status="PRICED",
        reason=None,
        pnl_quote=round(pnl_quote, PNL_ROUND),
        pnl_pct=round(pnl_pct, PNL_ROUND),
    )
    return row


def _stats(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return round(statistics.fmean(values), PNL_ROUND), round(statistics.median(values), PNL_ROUND)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summary block shared by the portfolio file and the log line."""
    priced = [r for r in rows if r["status"] == "PRICED"]
    unpriced = [r for r in rows if r["status"] != "PRICED"]
    pnls = [r["pnl_pct"] for r in priced]
    mean_pnl, median_pnl = _stats(pnls)

    by_class: dict[str, Any] = {}
    classes = sorted({r["asset_class"] for r in rows})
    for asset_class in classes:
        class_rows = [r for r in rows if r["asset_class"] == asset_class]
        class_priced = [r for r in class_rows if r["status"] == "PRICED"]
        class_mean, class_median = _stats([r["pnl_pct"] for r in class_priced])
        by_class[asset_class] = {
            "n_priced": len(class_priced),
            "n_unpriced": len(class_rows) - len(class_priced),
            "mean_pnl": class_mean,
            "median_pnl": class_median,
        }

    return {
        "n_picks": len(rows),
        "n_priced": len(priced),
        "n_unpriced": len(unpriced),
        "mean_pnl": mean_pnl,
        "median_pnl": median_pnl,
        "by_asset_class": by_class,
    }


def build_portfolio(
    picks: list[dict[str, Any]],
    prices: dict[str, float | None],
    now: datetime,
    source_picks_file: Path,
) -> dict[str, Any]:
    rows = [mark_pick(pick, prices.get(str(pick.get("symbol")))) for pick in picks]
    return {
        "generated_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hour_utc": hour_label(now),
        "source_picks_file": str(source_picks_file.relative_to(REPO_ROOT))
        if source_picks_file.is_relative_to(REPO_ROOT)
        else str(source_picks_file),
        "paper_only": True,
        "orders_placed": 0,
        "note": (
            "Paper mark-to-market only. No orders. Not evidence of edge: "
            "see updates/2026-12-03-extensive-scan-synthesis.md."
        ),
        "units": {
            "pnl_quote": "quote-currency PnL per 1 unit, signed by direction",
            "pnl_pct": "signed percent return on entry notional (mean_pnl/median_pnl use this)",
        },
        "summary": summarize(rows),
        "positions": rows,
    }


# ---------------------------------------------------------------------------
# prices
# ---------------------------------------------------------------------------
def fetch_price(symbol: str, timeout: float = PRICE_TIMEOUT_S) -> float | None:
    """Best-effort last price. Returns None on any failure (no network, bad
    symbol, timeout) so the caller can skip the pick instead of guessing."""
    try:
        import yfinance as yf
    except Exception:
        return None

    def _get() -> float | None:
        ticker = yf.Ticker(symbol)
        try:
            fast_info = ticker.fast_info
            for key in ("last_price", "lastPrice"):
                try:
                    value = fast_info[key]
                except Exception:
                    continue
                if value:
                    return float(value)
        except Exception:
            pass
        try:
            frame = ticker.history(period="1d", interval="1m", auto_adjust=False, timeout=timeout)
        except TypeError:
            frame = ticker.history(period="1d", interval="1m", auto_adjust=False)
        except Exception:
            return None
        if frame is None or frame.empty or "Close" not in frame:
            return None
        closes = frame["Close"].dropna()
        return float(closes.iloc[-1]) if len(closes) else None

    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(_get)
        try:
            return future.result(timeout=timeout)
        except (FutureTimeout, Exception):
            return None
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def fetch_prices(symbols: list[str], timeout: float = PRICE_TIMEOUT_S) -> dict[str, float | None]:
    """One fetch per unique symbol, sequential so a dead network costs at most
    one timeout per symbol and never hangs the run."""
    prices: dict[str, float | None] = {}
    for symbol in sorted(set(symbols)):
        if not symbol:
            continue
        prices[symbol] = fetch_price(symbol, timeout=timeout)
    return prices


# ---------------------------------------------------------------------------
# writes (exclusive: never overwrite a previous hour)
# ---------------------------------------------------------------------------
def portfolio_path(now: datetime, directory: Path = PAPERTRADE_DIR) -> Path:
    return directory / f"portfolio_{hour_label(now)}.json"


def write_json_exclusive(path: Path, payload: dict[str, Any]) -> bool:
    """Create ``path`` only if it does not exist. Returns False if it already
    did (the previous hour is never overwritten)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    try:
        with open(path, "x", encoding="utf-8") as handle:
            handle.write(text)
    except FileExistsError:
        return False
    return True


def append_log_line(path: Path, portfolio: dict[str, Any]) -> None:
    summary = portfolio["summary"]
    line = {
        "hour_utc": portfolio["hour_utc"],
        "generated_at_utc": portfolio["generated_at_utc"],
        "source_picks_file": portfolio["source_picks_file"],
        "n_priced": summary["n_priced"],
        "n_unpriced": summary["n_unpriced"],
        "mean_pnl": summary["mean_pnl"],
        "median_pnl": summary["median_pnl"],
        "by_asset_class": summary["by_asset_class"],
        "units": "pnl_pct (signed % of entry notional)",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line) + "\n")


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------
def run(now: datetime, dry_run: bool, offline: bool, timeout: float) -> int:
    source_path, picks_data = select_latest_picks_file()
    picks = [p for p in picks_data.get("picks", []) if isinstance(p, dict)]
    if not picks:
        print(f"no picks in {source_path}; nothing to do")
        return 0

    if offline:
        prices: dict[str, float | None] = {}
    else:
        prices = fetch_prices([str(p.get("symbol")) for p in picks], timeout=timeout)

    portfolio = build_portfolio(picks, prices, now, source_path)
    summary = portfolio["summary"]

    # No network / nothing priceable degrades to a dry run: never write an
    # empty portfolio and never log a meaningless zero.
    if summary["n_priced"] == 0:
        print(
            f"no symbol could be priced (offline or network down): dry run only, "
            f"{summary['n_unpriced']} unpriced. nothing written."
        )
        return 0

    if dry_run:
        print(json.dumps({"summary": summary, "would_write": str(portfolio_path(now))}, indent=2))
        return 0

    out_path = portfolio_path(now)
    if not write_json_exclusive(out_path, portfolio):
        print(f"{out_path} already exists for this hour; skipped (never overwrites).")
        return 0
    append_log_line(PERFORMANCE_LOG, portfolio)
    print(
        f"wrote {out_path.relative_to(REPO_ROOT)} | priced={summary['n_priced']} "
        f"unpriced={summary['n_unpriced']} mean_pnl={summary['mean_pnl']} "
        f"median_pnl={summary['median_pnl']} | no orders placed"
    )
    return 0


# ---------------------------------------------------------------------------
# selftest
# ---------------------------------------------------------------------------
SELFTEST_PICKS = [
    {"symbol": "AAA", "asset_class": "EQUITY", "direction": "LONG", "entry_price": 100.0, "strategy": "s"},
    {"symbol": "BBB", "asset_class": "CRYPTO", "direction": "SHORT", "entry_price": 100.0, "strategy": "s"},
    {"symbol": "CCC", "asset_class": "COMMODITY", "direction": "SHORT", "entry_price": 100.0, "strategy": "s"},
    {"symbol": "DDD", "asset_class": "EQUITY", "direction": "LONG", "entry_price": 200.0, "strategy": "s"},
    {"symbol": "EEE", "asset_class": "FOREX", "direction": "LONG", "entry_price": 100.0, "strategy": "s"},
]
SELFTEST_PRICES = {"AAA": 110.0, "BBB": 110.0, "CCC": 90.0, "DDD": 190.0, "EEE": None}


def _close(actual: Any, expected: float) -> bool:
    return actual is not None and math.isclose(float(actual), expected, rel_tol=0.0, abs_tol=1e-9)


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, condition: bool) -> None:
        if not condition:
            failures.append(name)

    # direction signs
    check("LONG sign", direction_sign("LONG") == 1)
    check("BUY sign", direction_sign("buy") == 1)
    check("SHORT sign", direction_sign("SHORT") == -1)
    check("SELL sign", direction_sign("Sell") == -1)
    try:
        direction_sign("SIDEWAYS")
        check("unknown direction raises", False)
    except ValueError:
        check("unknown direction raises", True)
    try:
        direction_sign(None)
        check("missing direction raises", False)
    except ValueError:
        check("missing direction raises", True)

    # per-pick PnL math (long gains, short gains, short loses, long loses)
    rows = [mark_pick(p, SELFTEST_PRICES[p["symbol"]]) for p in SELFTEST_PICKS]
    expected = [
        ("AAA", 10.0, 10.0),
        ("BBB", -10.0, -10.0),
        ("CCC", 10.0, 10.0),
        ("DDD", -10.0, -5.0),
    ]
    for row, (symbol, exp_quote, exp_pct) in zip(rows[:4], expected):
        check(f"{symbol} priced", row["status"] == "PRICED")
        check(f"{symbol} pnl_quote {row['pnl_quote']} != {exp_quote}", _close(row["pnl_quote"], exp_quote))
        check(f"{symbol} pnl_pct {row['pnl_pct']} != {exp_pct}", _close(row["pnl_pct"], exp_pct))
    check("EEE unpriced", rows[4]["status"] == "UNPRICED" and rows[4]["pnl_pct"] is None)

    # summary stats: pnls [10, -10, 10, -5] -> mean 1.25, median 2.5
    summary = summarize(rows)
    check("n_priced", summary["n_priced"] == 4)
    check("n_unpriced", summary["n_unpriced"] == 1)
    check(f"mean_pnl {summary['mean_pnl']} != 1.25", _close(summary["mean_pnl"], 1.25))
    check(f"median_pnl {summary['median_pnl']} != 2.5", _close(summary["median_pnl"], 2.5))
    equity = summary["by_asset_class"]["EQUITY"]
    check("EQUITY n_priced", equity["n_priced"] == 2)
    check("EQUITY mean", _close(equity["mean_pnl"], 2.5))
    check("EQUITY median", _close(equity["median_pnl"], 2.5))
    check("FOREX unpriced", summary["by_asset_class"]["FOREX"]["n_unpriced"] == 1)
    check("FOREX no mean", summary["by_asset_class"]["FOREX"]["mean_pnl"] is None)

    # flat marks are exactly zero, not negative zero / drift
    flat = mark_pick({"symbol": "X", "direction": "SHORT", "entry_price": 42.5}, 42.5)
    check("flat short pnl zero", _close(flat["pnl_quote"], 0.0) and _close(flat["pnl_pct"], 0.0))

    # invalid entry is unpriced, not a crash
    bad = mark_pick({"symbol": "Y", "direction": "LONG", "entry_price": 0}, 10.0)
    check("zero entry unpriced", bad["status"] == "UNPRICED")

    # no-overwrite guard (exclusive create) in a throwaway directory
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        now = datetime(2026, 12, 3, 17, 5, tzinfo=timezone.utc)
        path = portfolio_path(now, tmp_dir)
        check("hour label", path.name == "portfolio_2026-12-03T17Z.json")
        payload = build_portfolio(SELFTEST_PICKS, SELFTEST_PRICES, now, Path("updates/papertrade/x_picks.json"))
        check("first write wins", write_json_exclusive(path, payload) is True)
        sentinel = json.loads(path.read_text(encoding="utf-8"))
        check("second write refused", write_json_exclusive(path, {"summary": "DIFFERENT"}) is False)
        check("previous hour intact", json.loads(path.read_text(encoding="utf-8")) == sentinel)
        log_path = tmp_dir / "performance_log.jsonl"
        append_log_line(log_path, payload)
        append_log_line(log_path, payload)
        lines = log_path.read_text(encoding="utf-8").strip().splitlines()
        check("two log lines appended", len(lines) == 2)
        logged = json.loads(lines[-1])
        for key in ("hour_utc", "n_priced", "n_unpriced", "mean_pnl", "median_pnl", "by_asset_class"):
            check(f"log has {key}", key in logged)
        check("source picks path recorded", payload["source_picks_file"] == "updates/papertrade/x_picks.json")

    if failures:
        print(f"SELFTEST FAILED ({len(failures)}):")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("SELFTEST PASSED: direction signs, PnL math, summary stats, no-overwrite guard, log line keys")
    return 0


# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hourly paper-portfolio refresh (no orders).")
    parser.add_argument("--selftest", action="store_true", help="run the embedded PnL-math fixture")
    parser.add_argument("--dry-run", action="store_true", help="fetch and print, write nothing")
    parser.add_argument("--offline", action="store_true", help="no network; implies --dry-run")
    parser.add_argument("--timeout", type=float, default=PRICE_TIMEOUT_S, help="per-symbol price timeout (s)")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    try:
        return run(utc_now(), dry_run=args.dry_run or args.offline, offline=args.offline, timeout=args.timeout)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
