#!/usr/bin/env python3
"""One-shot open-market multi-theory paper scan. No broker / no orders.

Reuses the hourly-exercise universe + cost assumptions. Extends pattern set with
pure-pandas candlesticks (no TA-Lib). Emits picks + abstentions + confluence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

# Import shared helpers from the frozen hourly exercise where possible.
from hourly_market_exercise import (  # type: ignore
    COST_BPS,
    NOTIONAL,
    market_window,
    now,
    stock_context,
    valid_quote,
)

ROOT = Path(__file__).resolve().parents[1]

# Extended liquid universes for open-market scans (paper only).
EXTENDED_UNIVERSE = {
    "EQUITY": [
        "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO",
        "JPM", "V", "MA", "XOM", "UNH", "JNJ", "WMT", "PG", "HD", "COST",
        "NFLX", "AMD", "CRM", "ORCL", "BAC", "KO", "PEP", "MRK", "ABBV",
        "LIN", "ADBE", "CSCO",
    ],
    "CRYPTO": [
        "BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD", "ADA-USD",
        "AVAX-USD", "LINK-USD", "DOT-USD", "LTC-USD", "BCH-USD", "NEAR-USD",
        "UNI-USD", "ATOM-USD", "FIL-USD",
    ],
    "FOREX": [
        "EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X", "USDCHF=X",
        "NZDUSD=X", "EURJPY=X", "GBPJPY=X", "EURGBP=X",
    ],
}
# Keep legacy name for callers that still import UNIVERSE from this module.
UNIVERSE = EXTENDED_UNIVERSE


def completed_5m(symbol: str) -> pd.DataFrame:
    ticker = yf.Ticker(symbol)
    bars = ticker.history(period="5d", interval="5m", auto_adjust=False)
    if bars.empty:
        raise ValueError(f"No 5m history for {symbol}")
    bars.index = pd.to_datetime(bars.index, utc=True)
    bars = bars.sort_index().loc[lambda b: ~b.index.duplicated(keep="last")]
    closed = bars.loc[bars.index + pd.Timedelta(minutes=5) <= pd.Timestamp(now())]
    closed = closed.dropna(subset=["Open", "High", "Low", "Close"])
    if len(closed) < 40:
        raise ValueError(f"Need >=40 completed 5m bars for {symbol}")
    last_start = closed.index[-1].to_pydatetime()
    if last_start.tzinfo is None:
        last_start = last_start.replace(tzinfo=timezone.utc)
    bar_end = last_start + timedelta(minutes=5)
    feature_age = (now() - bar_end).total_seconds()
    if not 0 <= feature_age <= 900:
        raise ValueError(f"Stale 5m features: {feature_age:.0f}s")
    return closed


def minute_quote(symbol: str) -> tuple[float, datetime]:
    ticker = yf.Ticker(symbol)
    minute = ticker.history(period="1d", interval="1m", auto_adjust=False)
    prices = minute.Close.dropna()
    if prices.empty:
        raise ValueError(f"No minute quotes for {symbol}")
    quote_at = pd.Timestamp(prices.index[-1]).to_pydatetime()
    if quote_at.tzinfo is None:
        raise ValueError("Quote lacks timezone")
    px = float(prices.iloc[-1])
    observed = now()
    valid_quote(px, quote_at, observed)
    return px, quote_at


def ema_rsi_breakout(bars: pd.DataFrame) -> dict:
    c = bars.Close
    fast = float(c.ewm(span=9, adjust=False).mean().iloc[-1])
    slow = float(c.ewm(span=21, adjust=False).mean().iloc[-1])
    delta = c.diff()
    gain = float(delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])
    loss = float((-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])
    rsi = 100 * gain / (gain + loss) if gain + loss > 0 else 50.0
    high = float(bars.High.iloc[-21:-1].max())
    low = float(bars.Low.iloc[-21:-1].min())
    last = bars.iloc[-1]
    return {
        "ema_trend": 1 if fast > slow else -1 if fast < slow else 0,
        "rsi_reversion": 1 if rsi < 30 else -1 if rsi > 70 else 0,
        "breakout": 1 if float(last.Close) > high else -1 if float(last.Close) < low else 0,
        "rsi14": rsi,
        "ema9": fast,
        "ema21": slow,
        "prior20_high": high,
        "prior20_low": low,
    }


def candle_patterns(bars: pd.DataFrame) -> dict:
    """Pure-pandas candlestick votes. Not a trained classifier."""
    o, h, l, c = bars.Open, bars.High, bars.Low, bars.Close
    last, prior = bars.iloc[-1], bars.iloc[-2]
    body = abs(float(last.Close) - float(last.Open))
    range_ = max(float(last.High) - float(last.Low), 1e-12)
    upper = float(last.High) - max(float(last.Close), float(last.Open))
    lower = min(float(last.Close), float(last.Open)) - float(last.Low)
    bullish_engulf = (
        prior.Close < prior.Open and last.Close > last.Open
        and last.Open <= prior.Close and last.Close >= prior.Open
    )
    bearish_engulf = (
        prior.Close > prior.Open and last.Close < last.Open
        and last.Open >= prior.Close and last.Close <= prior.Open
    )
    hammer = body / range_ < 0.35 and lower >= 2 * body and upper <= body
    shooting = body / range_ < 0.35 and upper >= 2 * body and lower <= body
    doji = body / range_ < 0.1
    # Three-bar simple momentum
    up3 = all(bars.Close.iloc[-i] > bars.Open.iloc[-i] for i in range(1, 4))
    dn3 = all(bars.Close.iloc[-i] < bars.Open.iloc[-i] for i in range(1, 4))
    votes = {
        "engulfing": 1 if bullish_engulf else -1 if bearish_engulf else 0,
        "hammer_shooting": 1 if hammer else -1 if shooting else 0,
        "three_bar": 1 if up3 else -1 if dn3 else 0,
        "doji_neutral": 0 if doji else None,  # abstain marker when doji
    }
    return {
        "votes": {k: v for k, v in votes.items() if v is not None},
        "flags": {
            "bullish_engulfing": bool(bullish_engulf),
            "bearish_engulfing": bool(bearish_engulf),
            "hammer": bool(hammer),
            "shooting_star": bool(shooting),
            "doji": bool(doji),
            "three_bullish": bool(up3),
            "three_bearish": bool(dn3),
        },
    }


def confluence(votes: dict) -> dict:
    """Majority vote among non-zero directional votes."""
    dirs = [v for v in votes.values() if v in (-1, 1)]
    if not dirs:
        return {"side": 0, "n_votes": 0, "agreement": 0.0, "long_votes": 0, "short_votes": 0}
    long_n = sum(1 for v in dirs if v == 1)
    short_n = sum(1 for v in dirs if v == -1)
    side = 1 if long_n > short_n else -1 if short_n > long_n else 0
    agree = max(long_n, short_n) / len(dirs)
    return {
        "side": side,
        "n_votes": len(dirs),
        "agreement": round(agree, 3),
        "long_votes": long_n,
        "short_votes": short_n,
    }


def scan_symbol(symbol: str, klass: str, out_dir: Path) -> dict:
    bars = completed_5m(symbol)
    tech = ema_rsi_breakout(bars)
    candles = candle_patterns(bars)
    px, quote_at = minute_quote(symbol)
    ticker = yf.Ticker(symbol)
    regular = None
    if klass == "EQUITY":
        regular = ticker.get_history_metadata().get("currentTradingPeriod", {}).get("regular")
    eligible = market_window(klass, now(), regular)

    context = {"status": "NOT_APPLICABLE", "analyst_bias": None, "fundamental_quality": None}
    if klass == "EQUITY":
        try:
            context = stock_context(ticker)
        except Exception as exc:
            context = {
                "status": "UNAVAILABLE",
                "analyst_bias": None,
                "fundamental_quality": None,
                "error": f"{type(exc).__name__}: {exc}",
            }

    theory_votes = {
        "ema_trend": tech["ema_trend"],
        "rsi_reversion": tech["rsi_reversion"],
        "breakout": tech["breakout"],
        **candles["votes"],
    }
    if klass == "EQUITY":
        if context.get("analyst_bias") is not None:
            theory_votes["analyst_bias"] = context["analyst_bias"]
        if context.get("fundamental_quality") is not None:
            theory_votes["fundamental_quality"] = context["fundamental_quality"]

    conf = confluence(theory_votes)
    # Stocks/crypto: long-or-cash for directional long theories; shorts abstain (no borrow).
    # FX: allow both sides (synthetic).
    actionable_side = conf["side"]
    if klass != "FOREX" and actionable_side < 0:
        actionable_side = 0
        short_policy = "ABSTAIN_NO_BORROW_ASSUMPTION"
    else:
        short_policy = "FX_SYNTHETIC_TWO_WAY" if klass == "FOREX" else "LONG_OR_CASH"

    evidence = out_dir / f"{symbol.replace('=', '_')}_5m.csv"
    bars.to_csv(evidence)

    pick = None
    if eligible and actionable_side != 0 and conf["agreement"] >= 0.5 and conf["n_votes"] >= 2:
        pick = {
            "symbol": symbol,
            "class": klass,
            "side": actionable_side,
            "entry": px,
            "notional": NOTIONAL,
            "cost_bps_rt": COST_BPS[klass],
            "theories": theory_votes,
            "confluence": conf,
            "thesis": (
                f"multi-theory confluence agreement={conf['agreement']} "
                f"votes={conf['n_votes']} long={conf['long_votes']} short={conf['short_votes']}"
            ),
            "paper_only": True,
            "hold_hint_seconds": 3600,
        }

    return {
        "symbol": symbol,
        "class": klass,
        "eligible": eligible,
        "price": px,
        "quote_at": quote_at.isoformat(),
        "observed_at": now().isoformat(),
        "tech": tech,
        "candles": candles["flags"],
        "theory_votes": theory_votes,
        "confluence": conf,
        "context": context,
        "short_policy": short_policy,
        "evidence": evidence.name,
        "pick": pick,
        "abstain_reason": (
            None if pick else
            "ineligible_session" if not eligible else
            "no_directional_confluence" if conf["side"] == 0 or conf["n_votes"] < 2 else
            "short_abstain_equity_crypto" if klass != "FOREX" and conf["side"] < 0 else
            "agreement_below_0.5"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--directory",
        default=str(ROOT / "artifacts" / "open_market_scan" /
                    datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")),
    )
    parser.add_argument(
        "--asset-class",
        action="append",
        choices=sorted(EXTENDED_UNIVERSE.keys()),
        help="Repeatable. Default: all extended classes.",
    )
    parser.add_argument("--min-agreement", type=float, default=0.5)
    parser.add_argument("--min-votes", type=int, default=2)
    parser.add_argument(
        "--require-tech-agree",
        action="store_true",
        help="For EQUITY: require at least one TA/candle vote aligned with side "
             "(filters analyst/fund-only longs).",
    )
    args = parser.parse_args()
    out = Path(args.directory)
    out.mkdir(parents=True, exist_ok=True)

    classes = args.asset_class or list(EXTENDED_UNIVERSE.keys())
    universe = {k: list(EXTENDED_UNIVERSE[k]) for k in classes}

    plan = {
        "created_at": now().isoformat(),
        "purpose": "one_shot_open_market_multi_theory_paper_scan",
        "universe": universe,
        "asset_classes": classes,
        "min_agreement": args.min_agreement,
        "min_votes": args.min_votes,
        "require_tech_agree": bool(args.require_tech_agree),
        "cost_bps_rt": COST_BPS,
        "notional": NOTIONAL,
        "rules": [
            "EMA9/21 trend",
            "RSI14 <30/>70 reversion",
            "prior-20 breakout",
            "engulfing / hammer-shooting / three-bar candles (pandas)",
            "equity analyst mean <=2.5 / >=3.5 with >=3 opinions",
            "equity revenueGrowth>0 and profitMargins>0",
            f"confluence: >={args.min_votes} directional votes and agreement>={args.min_agreement}",
            "equity/crypto shorts abstain (no borrow); FX two-way synthetic",
        ],
        "data": "yfinance only; not executable fills",
        "money": "PAPER_ONLY_NOT_MONEY_READY",
        "note": "Distinct from killed hourly cadence; no scheduler armed",
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")

    rows = []
    picks = []
    errors = []
    tech_keys = {"ema_trend", "rsi_reversion", "breakout", "engulfing",
                 "hammer_shooting", "three_bar"}
    for klass, symbols in universe.items():
        for symbol in symbols:
            try:
                row = scan_symbol(symbol, klass, out)
                # Re-apply thresholds from CLI (scan_symbol uses fixed 0.5/2).
                conf = row.get("confluence") or {}
                pick = row.get("pick")
                if pick:
                    ok = (
                        conf.get("agreement", 0) >= args.min_agreement
                        and conf.get("n_votes", 0) >= args.min_votes
                    )
                    if args.require_tech_agree and klass == "EQUITY":
                        side = pick["side"]
                        tech_ok = any(
                            pick["theories"].get(k) == side for k in tech_keys
                        )
                        ok = ok and tech_ok
                        if not tech_ok:
                            row["abstain_reason"] = "equity_no_tech_agree_with_side"
                    if not ok:
                        row["pick"] = None
                        if not row.get("abstain_reason"):
                            row["abstain_reason"] = "failed_cli_thresholds"
                        pick = None
                rows.append(row)
                if pick:
                    picks.append(pick)
                print(
                    f"{symbol:10} elig={row['eligible']} "
                    f"side={conf.get('side')} "
                    f"agree={conf.get('agreement')} "
                    f"pick={'YES' if pick else row.get('abstain_reason')}"
                )
            except Exception as exc:
                err = {
                    "symbol": symbol,
                    "class": klass,
                    "error": f"{type(exc).__name__}: {exc}",
                    "at": now().isoformat(),
                }
                errors.append(err)
                rows.append({**err, "eligible": False, "pick": None})
                print(f"{symbol:10} ERROR {exc}")

    summary = {
        "as_of": now().isoformat(),
        "n_symbols": sum(len(v) for v in universe.values()),
        "n_ok": len(rows) - len(errors),
        "n_errors": len(errors),
        "n_picks": len(picks),
        "picks": picks,
        "by_class": {
            k: {
                "symbols": len(universe[k]),
                "picks": sum(1 for p in picks if p["class"] == k),
                "eligible": sum(1 for r in rows if r.get("class") == k and r.get("eligible")),
            }
            for k in universe
        },
        "verdict": "EXPLORATORY_PAPER_SNAPSHOT_NOT_ALPHA",
        "open_markets_et_assumption": "caller verified RTH/FX weekday/crypto",
        "filters": {
            "min_agreement": args.min_agreement,
            "min_votes": args.min_votes,
            "require_tech_agree": bool(args.require_tech_agree),
        },
    }
    (out / "observations.json").write_text(json.dumps(rows, indent=2, default=str) + "\n")
    (out / "picks.json").write_text(json.dumps(picks, indent=2) + "\n")
    (out / "errors.json").write_text(json.dumps(errors, indent=2) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    # markdown report
    lines = [
        f"# Open-market theory scan — {summary['as_of']}",
        "",
        "Paper only. Not money-ready. One-shot snapshot (not the killed hourly loop).",
        "",
        f"- Symbols scanned: {summary['n_symbols']}",
        f"- Picks: {summary['n_picks']}",
        f"- Errors: {summary['n_errors']}",
        "",
        "## Picks",
        "",
    ]
    if not picks:
        lines.append("_No confluence picks — honest empty book._")
    for p in picks:
        lines.append(
            f"- **{p['side']:+d} {p['symbol']}** ({p['class']}) @ {p['entry']} "
            f"notional={p['notional']} cost_rt={p['cost_bps_rt']}bp — {p['thesis']}"
        )
        lines.append(f"  votes: `{json.dumps(p['theories'])}`")
    lines += ["", "## Abstentions / skips", ""]
    for r in rows:
        if r.get("pick"):
            continue
        reason = r.get("abstain_reason") or r.get("error") or "unknown"
        lines.append(f"- {r.get('symbol')}: {reason}")
    (out / "report.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=2))
    print("OUT", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
