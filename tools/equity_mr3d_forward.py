#!/usr/bin/env python3
"""equity_mr3d_forward.py — the execution + verdict half of pre-registration H-323.

Doc: docs/preregistration/EQUITY_MR3D_FORWARD_2026-12-14.md

This module does exactly four things and refuses to do a fifth:

1. ``screen(as_of)`` — build the entry list for a single decision date from DAILY bars only.
   Every bar it reads has ``date <= as_of``; there is no code path that reads a future bar,
   so a look-ahead in the universe is a type error rather than a discipline.
2. ``verdict(rows, cost_bp)`` — apply the frozen kill rule to CLOSED rows.
3. ``diagnostics()`` — the payoff/cost arithmetic that decided the kill rule, recomputed so a
   reader never has to trust a number that lives only in prose.
4. ``required_win_rate(b, cost_rt)`` — the friction bridge: how much win rate a given payoff
   ratio must buy back once a round-trip cost is subtracted from every trade.

What it deliberately does NOT do: promote anything. The 30-day clock is a refutation
instrument (see §7 of the doc). ``verdict`` returns KILL or SURVIVE or INSUFFICIENT and has
no PROMOTE path at all, so "it survived" can never be read downstream as "it works".

Usage::

    python3 tools/equity_mr3d_forward.py --diagnostics
    python3 tools/equity_mr3d_forward.py --screen --as-of 2026-12-14 --out state/h323/entries.json
    python3 tools/equity_mr3d_forward.py --verdict --ledger state/h323/ledger.jsonl

A missing ``--ledger`` is reported as INSUFFICIENT, never as a pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

# --------------------------------------------------------------------------- frozen constants
#: These are the pre-registered values. Changing any of them while the clock is open restarts
#: the clock at n=0 and requires a new hypothesis id (registry rule, reports/hypothesis_registry.json).
HYPOTHESIS_ID = "H-323"

MIN_MARKET_CAP_USD = 500_000_000      # $500M, per the card
MIN_PRICE = 5.00
MIN_AVG_DOLLAR_VOLUME = 20_000_000    # $20M/day, 3-day hold needs size
Z_ENTRY = -2.5                        # long when z <= -2.5
VOLUME_CONFIRM_MULT = 1.5             # volume >= 1.5x the 20-day average
Z_WINDOW = 50                         # 50-day VWAP/SD window
HOLD_DAYS = 3                         # exactly 3 trading days
EARNINGS_BLACKOUT_DAYS = 10

PF_KILL = 1.05                        # the card's kill rule
MIN_N_FOR_VERDICT = 70                # below this the clock is INSUFFICIENT, not a pass
CLOCK_DAYS = 30
CLOCK_START = "2026-12-14"            # Monday open
CLOCK_END = "2027-01-13"              # 30 calendar days from the open
LAST_ENTRY_DATE = "2027-01-08"        # must resolve inside the window at a 3-day hold

#: Round-trip cost in basis points, as the three competing repo constants.
#:   OPTIMISTIC  = tools/measured_cost_recost.py:ASSUMED 5.0 bp/side  -> 10 bp RT
#:   THEORY      = the card's 26 bp/side                            -> 52 bp RT
#:   POD         = tools/pod_equity_breakout_backtest.py 25.0 bp/side -> 50 bp RT
COST_RT_BP_OPTIMISTIC = 10.0
COST_RT_BP_THEORY = 52.0
COST_RT_BP_POD = 50.0

#: The kill is evaluated at the MOST OPTIMISTIC cost. If the strategy cannot clear PF 1.05
#: even when every trade is charged the cheapest plausible round trip, no cost assumption
#: rescues it and the kill is unarguable. (House rule: an unmeasured cost may gate a
#: rejection but may never support a promotion — so it may KILL but never PASS.)
BINDING_COST_RT_BP = COST_RT_BP_OPTIMISTIC

#: Observed payoff ratio from the crosscheck (b ~ 0.63); used only to size the gate, never
#: as a result. The verdict recomputes b from the ledger.
CROSSCHECK_PAYOFF_B = 0.63


class ScreenError(RuntimeError):
    """Raised when the screen refuses to emit — always better than emitting a bad entry list."""


# --------------------------------------------------------------------------- arithmetic core
def profit_factor(net_returns: Sequence[float]) -> float:
    """Gross profit / gross loss over net per-trade returns.

    Returns ``inf`` when there are no losing trades and ``nan`` for an empty sample; callers
    must handle both rather than letting a division error decide a verdict.
    """
    if not net_returns:
        return float("nan")
    wins = [r for r in net_returns if r > 0]
    losses = [r for r in net_returns if r < 0]
    if not losses:
        return float("inf") if wins else float("nan")
    return sum(wins) / abs(sum(losses))


def payoff_ratio(net_returns: Sequence[float]) -> float:
    """mean win / mean |loss|. Returns ``inf`` with no losses, ``nan`` with no wins."""
    wins = [r for r in net_returns if r > 0]
    losses = [abs(r) for r in net_returns if r < 0]
    if not wins or not losses:
        return float("nan") if wins else float("inf")
    return statistics.fmean(wins) / statistics.fmean(losses)


def win_rate(net_returns: Sequence[float]) -> float:
    if not net_returns:
        return float("nan")
    return sum(1 for r in net_returns if r > 0) / len(net_returns)


def required_win_rate(payoff_b: float, pf: float = PF_KILL) -> float:
    """Win rate needed to reach ``pf`` given payoff ratio ``b``: PF = p*b/(1-p) => p = pf/(pf+b)."""
    if payoff_b <= 0 or math.isnan(payoff_b):
        return float("nan")
    if math.isinf(payoff_b):
        return 0.0
    return pf / (pf + payoff_b)


def net_payoff(b_gross: float, cost_rt_frac: float, mean_win: float) -> float:
    """Payoff ratio after subtracting a round-trip cost from winners and adding it to losers.

    ``b' = (W - c) / (L + c)`` where ``L = W / b``. This is why friction hurts a
    mean-reversion book twice: it shrinks the numerator and inflates the denominator.
    """
    if b_gross <= 0 or mean_win <= 0:
        return float("nan")
    mean_loss = mean_win / b_gross
    denom = mean_loss + cost_rt_frac
    if denom <= 0:
        return float("inf")
    return (mean_win - cost_rt_frac) / denom


def trials_adjusted_sharpe_bar(n_trials: int) -> float:
    """required_oos_sharpe(N) = 1.0 + 0.15*log2(N), the registry's own trials-adjusted bar."""
    if n_trials < 1:
        raise ValueError("n_trials must be >= 1")
    return 1.0 + 0.15 * math.log2(n_trials)


def net_trade_return(entry_px: float, exit_px: float, side: str, cost_rt_frac: float) -> float:
    """Net per-trade return for one closed round trip, cost charged once (not per leg)."""
    if not (entry_px > 0 and exit_px > 0):
        raise ValueError(f"prices must be positive: entry={entry_px} exit={exit_px}")
    side = side.upper()
    if side == "LONG":
        gross = exit_px / entry_px - 1.0
    elif side == "SHORT":
        gross = entry_px / exit_px - 1.0
    else:
        raise ValueError(f"side must be LONG or SHORT, got {side!r}")
    return gross - cost_rt_frac


# --------------------------------------------------------------------------- verdict
def verdict(
    rows: Iterable[dict[str, Any]],
    cost_rt_bp: float = BINDING_COST_RT_BP,
    pf_kill: float = PF_KILL,
    min_n: int = MIN_N_FOR_VERDICT,
) -> dict[str, Any]:
    """Apply the frozen kill rule to CLOSED rows.

    Returns ``status`` in {KILL, SURVIVE, INSUFFICIENT}. There is intentionally no PROMOTE.
    """
    cost = cost_rt_bp / 10_000.0
    closed = [r for r in rows if r.get("closed_at") and r.get("entry_px") and r.get("exit_px")]
    net = [
        net_trade_return(float(r["entry_px"]), float(r["exit_px"]), str(r.get("side", "LONG")), cost)
        for r in closed
    ]
    out: dict[str, Any] = {
        "hypothesis_id": HYPOTHESIS_ID,
        "cost_rt_bp": cost_rt_bp,
        "n_closed": len(net),
        "min_n": min_n,
        "pf_kill": pf_kill,
    }
    if len(net) < min_n:
        out.update(
            status="INSUFFICIENT",
            reason=f"n_closed={len(net)} < min_n={min_n}; the clock has no verdict yet",
        )
        return out

    pf = profit_factor(net)
    out.update(
        pf=pf,
        win_rate=win_rate(net),
        payoff_b=payoff_ratio(net),
        mean_net_ret=statistics.fmean(net),
        required_win_rate_at_this_b=required_win_rate(payoff_ratio(net), pf_kill),
    )
    if math.isnan(pf):
        out.update(status="INSUFFICIENT", reason="PF undefined on this sample")
    elif pf < pf_kill and not math.isclose(pf, pf_kill, rel_tol=1e-9):
        # The isclose guard matters: a book whose true PF is exactly the threshold must not be
        # killed by float accumulation in the last bits. rel_tol=1e-9 is far tighter than any
        # economically meaningful difference (1e-9 of a 1.05 ratio is 1e-9 of PF).
        out.update(status="KILL", reason=f"net PF {pf:.4f} < kill threshold {pf_kill}")
    else:
        # Surviving the kill rule is NOT a promotion — §7 of the doc says the clock cannot
        # confirm PF>1.05 at any plausible n. Say so in the payload.
        out.update(
            status="SURVIVE",
            reason=(
                f"net PF {pf:.4f} >= {pf_kill}: survived the refutation gate. "
                "NOT a confirmation and NOT promotion-eligible (clock is a refutation "
                "instrument; see doc §7)."
            ),
        )
    return out


# --------------------------------------------------------------------------- diagnostics
def diagnostics(n_trials_family: int = 6) -> dict[str, Any]:
    """The arithmetic that fixed the kill rule, recomputed on demand."""
    b = CROSSCHECK_PAYOFF_B
    mean_win = 0.0250  # a 2.5% mean winner is the shape implied by b=0.63 on a 3-day hold
    rows = []
    for name, rt_bp in (
        ("optimistic_5bp_side", COST_RT_BP_OPTIMISTIC),
        ("pod_25bp_side", COST_RT_BP_POD),
        ("theory_26bp_side", COST_RT_BP_THEORY),
    ):
        b_net = net_payoff(b, rt_bp / 10_000.0, mean_win)
        rows.append(
            {
                "cost_case": name,
                "round_trip_bp": rt_bp,
                "payoff_gross": b,
                "payoff_net": b_net,
                "required_win_rate_for_pf_1_05": required_win_rate(b_net),
            }
        )
    return {
        "hypothesis_id": HYPOTHESIS_ID,
        "crosscheck_payoff_b": b,
        "gross_required_win_rate_for_pf_1_05": required_win_rate(b),
        "by_cost_case": rows,
        "trials_adjusted_sharpe_bar": {
            "n_trials": n_trials_family,
            "bar": trials_adjusted_sharpe_bar(n_trials_family),
        },
        "max_trades_in_clock": {
            "trading_days": 21,
            "non_overlapping_3d_windows": 7,
            "example_at_50_names_per_window": 350,
        },
        "power_note": (
            "80% power at a realistic 25-40bp per-trade edge needs on the order of 800-2000 "
            "trades; the clock can produce at most ~350 and only ~7 independent windows. "
            "The clock can refute, it cannot confirm."
        ),
    }


# --------------------------------------------------------------------------- screening
def rolling_vwap_z(closes: Sequence[float], volumes: Sequence[float], window: int = Z_WINDOW):
    """z = (close - VWAP_window) / SD_window of (close - VWAP).

    Daily bars carry no intraday VWAP, so VWAP is the volume-weighted rolling mean of the
    typical price proxied by the close — stated plainly here because it is the one place the
    signal differs from the prose. Uses only bars at or before each index: no look-ahead.
    """
    if len(closes) != len(volumes):
        raise ValueError("closes and volumes must be the same length")
    if len(closes) < window + 1:
        return []
    out: list[dict[str, float]] = []
    diffs: list[float] = []
    for i in range(window - 1, len(closes)):
        c_slice = closes[i - window + 1 : i + 1]
        v_slice = volumes[i - window + 1 : i + 1]
        v_sum = sum(v_slice)
        vwap = (sum(c * v for c, v in zip(c_slice, v_slice)) / v_sum) if v_sum > 0 else statistics.fmean(c_slice)
        diffs.append(closes[i] - vwap)
        if len(diffs) >= 2:
            sd = statistics.pstdev(diffs)
            z = (diffs[-1] / sd) if sd > 0 else 0.0
            out.append({"index": i, "close": closes[i], "vwap": vwap, "sd": sd, "z": z})
    return out


def screen(
    bars_by_symbol: dict[str, dict[str, Any]],
    as_of: str,
    *,
    earnings_dates: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Emit entries for one decision date.

    ``bars_by_symbol[symbol]`` = {"dates": [...ISO ascending...], "close": [...], "volume": [...],
    "market_cap": float}. Only bars dated on or before ``as_of`` are read — the slice is taken
    before any arithmetic, so a future bar cannot leak into the signal.
    """
    as_of_d = date.fromisoformat(as_of)
    earnings_dates = earnings_dates or {}
    entries: list[dict[str, Any]] = []

    for symbol, payload in sorted(bars_by_symbol.items()):
        dates = payload["dates"]
        closes_all = payload["close"]
        vols_all = payload["volume"]
        cap = float(payload.get("market_cap") or 0.0)

        # --- look-ahead barrier: slice first, compute second
        keep = [i for i, d in enumerate(dates) if date.fromisoformat(str(d)[:10]) <= as_of_d]
        if len(keep) < Z_WINDOW + 1:
            continue
        closes = [closes_all[i] for i in keep]
        vols = [vols_all[i] for i in keep]

        if cap < MIN_MARKET_CAP_USD:
            continue
        if closes[-1] < MIN_PRICE:
            continue
        avg_dv = statistics.fmean(c * v for c, v in zip(closes[-20:], vols[-20:]))
        if avg_dv < MIN_AVG_DOLLAR_VOLUME:
            continue

        avg_vol_20 = statistics.fmean(vols[-20:])
        if avg_vol_20 <= 0 or vols[-1] < VOLUME_CONFIRM_MULT * avg_vol_20:
            continue

        zs = rolling_vwap_z(closes, vols)
        if not zs:
            continue
        last = zs[-1]
        if last["z"] > Z_ENTRY:
            continue

        # earnings blackout, checked against the as-of date only
        blocked = False
        for e in earnings_dates.get(symbol, []):
            ed = date.fromisoformat(str(e)[:10])
            if 0 <= (ed - as_of_d).days <= EARNINGS_BLACKOUT_DAYS:
                blocked = True
                break
        if blocked:
            continue

        entries.append(
            {
                "hypothesis_id": HYPOTHESIS_ID,
                "symbol": symbol,
                "asset_class": "EQUITY",
                "side": "LONG",
                "as_of": as_of,
                "signal_close": closes[-1],
                "z": round(last["z"], 4),
                "vwap50": round(last["vwap"], 4),
                "market_cap": cap,
                "avg_dollar_volume_20d": round(avg_dv, 2),
                "volume_ratio": round(vols[-1] / avg_vol_20, 3),
                "hold_trading_days": HOLD_DAYS,
                "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            }
        )
    return entries


# --------------------------------------------------------------------------- CLI
def fetch_bars(
    tickers: Sequence[str],
    period: str = "8mo",
    caps: dict[str, float] | None = None,
    log=None,
) -> dict[str, dict[str, Any]]:
    """Download daily bars and market caps into the shape ``screen()`` expects.

    yfinance is imported lazily so the arithmetic and its tests never need network. A symbol
    with no cap is returned with ``market_cap: 0`` -- the screen's $500M filter then drops it
    honestly, and the caller can report how many were dropped for a missing cap rather than
    for being small.
    """
    import yfinance as yf  # deliberate lazy import: keep the arithmetic path offline

    caps = caps or {}
    raw = yf.download(
        list(tickers), period=period, interval="1d",
        auto_adjust=False, group_by="ticker", progress=False, threads=True,
    )
    out: dict[str, dict[str, Any]] = {}
    multi = hasattr(raw.columns, "levels") and len(raw.columns.levels) > 1

    for sym in tickers:
        try:
            sub = raw[sym] if multi else raw
        except (KeyError, IndexError):
            continue
        close_series = sub["Close"].dropna()
        if close_series.empty:
            continue
        closes = [float(v) for v in close_series.tolist()]
        vols = [float(v) for v in sub["Volume"].reindex(close_series.index).fillna(0).tolist()]
        dates = [d.strftime("%Y-%m-%d") for d in close_series.index]
        cap = caps.get(sym)
        if cap is None:
            try:
                cap = float(yf.Ticker(sym).fast_info.get("marketCap") or 0.0)
            except Exception:  # a missing cap must not abort the fetch
                cap = 0.0
        out[sym] = {"dates": dates, "close": closes, "volume": vols, "market_cap": cap}
        if log:
            log(sym, len(closes), cap)
    return out


def _load_ledger(path: str) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    ap.add_argument("--diagnostics", action="store_true")
    ap.add_argument("--verdict", action="store_true")
    ap.add_argument("--screen", action="store_true", help="emit the entry list for one decision date")
    ap.add_argument("--as-of", help="decision date, YYYY-MM-DD (a COMPLETED session)")
    ap.add_argument("--bars", help="JSON file: {symbol: {dates,close,volume,market_cap}}")
    ap.add_argument("--earnings", help="optional JSON file: {symbol: [YYYY-MM-DD, ...]}")
    ap.add_argument("--fetch", action="store_true", help="download bars with yfinance instead of --bars")
    ap.add_argument("--tickers", help="file with one symbol per line (with --fetch)")
    ap.add_argument("--caps", help="optional JSON {symbol: market_cap} (with --fetch)")
    ap.add_argument("--out", help="entry file to create; refuses to overwrite")
    ap.add_argument("--ledger")
    ap.add_argument("--cost-rt-bp", type=float, default=BINDING_COST_RT_BP)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])

    if args.diagnostics:
        print(json.dumps(diagnostics(), indent=2))
        return 0

    if args.verdict:
        rows = _load_ledger(args.ledger) if args.ledger else []
        v = verdict(rows, cost_rt_bp=args.cost_rt_bp)
        print(json.dumps(v, indent=2))
        return 0

    if args.screen:
        if not (args.as_of and args.out and (args.bars or (args.fetch and args.tickers))):
            print("--screen requires --as-of, --out and either --bars or --fetch --tickers",
                  file=sys.stderr)
            return 2
        out = Path(args.out)
        if out.exists():
            # A re-run must not silently replace Monday's universe with a post-hoc one.
            print(f"refusing to overwrite existing entry file: {out}", file=sys.stderr)
            return 4
        if args.fetch:
            tickers = [
                ln.strip() for ln in Path(args.tickers).read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
            caps = json.loads(Path(args.caps).read_text(encoding="utf-8")) if args.caps else None
            bars = fetch_bars(tickers, caps=caps)
            no_cap = sum(1 for v in bars.values() if not v.get("market_cap"))
            print(f"fetched {len(bars)}/{len(tickers)} symbols; {no_cap} without a cap figure",
                  file=sys.stderr)
        else:
            bars = json.loads(Path(args.bars).read_text(encoding="utf-8"))
        earnings = (
            json.loads(Path(args.earnings).read_text(encoding="utf-8")) if args.earnings else None
        )
        entries = screen(bars, args.as_of, earnings_dates=earnings)
        payload = {
            "hypothesis_id": HYPOTHESIS_ID,
            "as_of": args.as_of,
            "rule_version": "H-323-frozen-2026-12-13",
            "n_entries": len(entries),
            "entries": entries,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(payload, indent=2, sort_keys=True)
        out.write_text(body, encoding="utf-8", newline="\n")
        digest = hashlib.sha256(body.encode()).hexdigest()
        print(json.dumps({
            "hypothesis_id": HYPOTHESIS_ID, "as_of": args.as_of, "n_entries": len(entries),
            "out": str(out), "sha256": digest,
        }, indent=2))
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
