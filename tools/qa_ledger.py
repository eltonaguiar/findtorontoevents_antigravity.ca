#!/usr/bin/env python3
"""
QA LEDGER — market-data validation of published PnL (finpredict-v4)
==================================================================
Validates every open pick in picks_now_live_pnl.json against an independent
market-price feed, per QA_PLAN.md. Flags:

  - unpriced / blank current_price + pnl_pct
  - "PnL = 0.0%" stale-equal rows (must be proven current AND at entry)
  - blank TP/SL on newly emitted picks
  - per-class tolerance breaches (crypto majors/alt, equity, forex, bond, commodity)

Output: audit_dashboard/data/qa_market_validation.json + printed summary.
Exit code 1 if any CRITICAL flag present.

Uses existing verified fetchers (no new network code):
  - alpha_engine.api_failover.fetch_price            (crypto)
  - alpha_engine.equity_price_failover.fetch_quote   (equity/ETF)
  - alpha_engine.forex_price_failover.fetch_forex_rate (forex)
  - alpha_engine.commodity_price_failover.fetch_commodity_price (commodity)
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DASH = REPO / "audit_dashboard" / "data"
LIVE_JSON = DASH / "picks_now_live_pnl.json"
OUT_JSON = DASH / "qa_market_validation.json"

sys.path.insert(0, str(REPO))

# Per-class tolerance (percentage points) — from QA_PLAN.md §3.2
TOL_PP = {
    "CRYPTO": 2.0,      # alt/meme; majors tighter below
    "EQUITY": 0.5,
    "ETF": 0.5,
    "FOREX": 0.5,
    "BOND": 5.0,        # mark-to-model; amber
    "COMMODITY": 1.0,
    "FUTURES": 1.0,
    "MUTUAL_FUNDS": 0.5,
}
CRYPTO_MAJORS = {"BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "AVAX", "LINK", "MATIC"}

# Yahoo's continuous front-month futures (SYM=F) are not the instrument a pick
# holds: the quoted contract rolls, can sit a delivery month away from the traded
# one, and settles at a different time. Comparing a pick's published pnl against
# the front-month quote at a 1pp tolerance therefore produces false mismatches -
# 2026-11-28 flagged ZM=F (1.32pp) and LE=F (1.53pp) as critical while both were
# correct for their own contracts. Widen for these symbols instead of exempting
# them, so a genuinely wrong price still trips the check.
CONTINUOUS_FUTURES_TOL_PP = 3.0


def tolerance_for(sym: str, aclass: str) -> float:
    tol = TOL_PP.get(aclass, 1.0)
    if aclass == "CRYPTO" and sym.split("USDT")[0] in CRYPTO_MAJORS:
        tol = 0.5
    if str(sym).upper().endswith("=F"):
        tol = max(tol, CONTINUOUS_FUTURES_TOL_PP)
    return tol


def fetch_external(symbol: str, aclass: str):
    """Return (price, source) using the right existing fetcher."""
    try:
        if aclass == "CRYPTO":
            from alpha_engine.api_failover import fetch_price
            p = fetch_price(symbol)
            return (p, "api_failover") if p else (None, None)
        if aclass in ("EQUITY", "ETF", "MUTUAL_FUNDS"):
            from alpha_engine.equity_price_failover import fetch_quote
            q = fetch_quote(symbol, use_cache=False)
            return (q.get("price"), q.get("source")) if q else (None, None)
        if aclass == "FOREX":
            from alpha_engine.forex_price_failover import fetch_forex_rate
            q = fetch_forex_rate(symbol, use_cache=False)
            return (q.get("price"), q.get("source")) if q else (None, None)
        if aclass in ("COMMODITY", "FUTURES"):
            from alpha_engine.commodity_price_failover import fetch_commodity_price
            q = fetch_commodity_price(symbol, use_cache=False)
            return (q.get("price"), q.get("source")) if q else (None, None)
    except Exception as e:            # noqa: BLE001
        return (None, f"ERR:{type(e).__name__}")
    return (None, None)


def compute_pnl(entry: float, current: float, direction: str) -> float:
    if not entry:
        return None
    raw = (current - entry) / entry * 100.0
    return -raw if str(direction).upper() in ("SHORT", "SELL", "STRONG_SELL") else raw


_EXT_CACHE = {}
_MAX_EXT_CHECKS = 250   # bound live network calls; blank/zero checks still run for all

# Directions that represent an actionable position. A row whose direction is WATCH
# or SKIP_* is a DEMOTED pick: published so the demotion stays visible, not to be
# traded, and it carries no TP/SL by design (2026-11-25: all 6 EQUITY blank_tp/sl
# rows were WATCH/SKIP_VOL, which is why this gate was red every hour).
ACTIONABLE = {"LONG", "SHORT", "BUY", "SELL", "STRONG_BUY", "STRONG_SELL"}

# The external cross-check compares a published snapshot with a LIVE quote. Those are
# only comparable while the snapshot is fresh: this job is hourly, so it routinely
# validates a file up to ~60 min old, and 0.5pp of equity drift inside an hour is
# ordinary market movement rather than bad data. Inside _FRESH_MIN the tight per-class
# tolerance applies (which catches a miscomputed PnL); beyond it only a divergence too
# large for drift to explain is flagged (which catches a wrong symbol or price scale —
# the failure class the tight check was silently proxying for).
# 2026-12-30: default lowered 15 -> 5 min on observed drift. Run 52815372882
# validated a 6-min-old snapshot against live quotes and flagged two EQUITY
# MISMATCH criticals that were ordinary intraday movement, not bad data:
# PANW published 100.45% vs finnhub 99.23% (1.22pp) and SNOW 29.70 vs 29.11
# (0.59pp) - both just over the 0.5pp tolerance at 6 min of age. A real
# miscomputed PnL is visible within the first minutes, so the tight check keeps
# its value at 5 min while 15 min routinely turned drift into an hourly red.
_FRESH_MIN = float(os.environ.get("QA_FRESH_MIN", "5"))

# Freshness is asserted, not assumed. A stale picks file silently degrades every
# comparison into a no-op (or into a drift false-positive), and the gate kept
# running while the committed artifact went 6 days stale. The tracker is scheduled
# hourly, so this is a "missed several cycles" bound rather than a one-cycle bound.
#
# 2026-12-12: raised 90 -> 150 min on measured cadence. Over the 99 intervals between
# picks_now_live_pnl.json commits from 2026-12-07 to 2026-12-12: p50 60 min, p90 84,
# p95 120, max 299. A 90-min limit therefore red-flagged ordinary scheduler delay 9
# times (9.1% of intervals sat at 114-148 min) while the one real multi-hour outage was
# 294-299 min. 150 keeps that outage red and still catches any gap past two cycles,
# while no longer failing the gate for the runner's own lag. Observed failure: run
# 48929496674 failed on a 294-min snapshot (limit 90).
_MAX_SNAPSHOT_MIN = float(os.environ.get("QA_MAX_SNAPSHOT_MIN", "150"))
SCALE_DIVERGENCE_PP = {"CRYPTO": 10.0}
_DEFAULT_SCALE_DIVERGENCE_PP = 5.0


# Cap on the per-flag critical lines printed to the run log (the JSON keeps all).
_MAX_CRITICAL_LINES = 25


def _snapshot_age_minutes(d: dict):
    """Age of the published snapshot in minutes, or None when unknown."""
    ts = d.get("generated_at")
    if not ts:
        return None
    try:
        gen = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if gen.tzinfo is None:
        gen = gen.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - gen).total_seconds() / 60.0


def run() -> int:
    if not LIVE_JSON.exists():
        print(f"no live json at {LIVE_JSON}")
        return 1
    d = json.loads(LIVE_JSON.read_text())
    picks = d.get("picks", [])
    if not picks:
        print("no picks to validate")
        return 0

    age_min = _snapshot_age_minutes(d)
    flags = []
    by_class = {}
    ext_checks = 0

    # 0) snapshot freshness. Without this the gate can be red for the wrong reason
    # (drift against a stale file) or useless (nothing comparable at all).
    if age_min is None:
        flags.append({"symbol": "-", "asset_class": "SNAPSHOT",
                      "verdict": "STALE_SNAPSHOT",
                      "detail": ("picks snapshot has no parsable generated_at "
                                 f"(got {d.get('generated_at')!r}); freshness cannot be established")})
    elif age_min > _MAX_SNAPSHOT_MIN:
        flags.append({"symbol": "-", "asset_class": "SNAPSHOT",
                      "verdict": "STALE_SNAPSHOT",
                      "detail": (f"picks snapshot is {age_min:.0f} min old "
                                 f"(limit {_MAX_SNAPSHOT_MIN:.0f} min, generated_at="
                                 f"{d.get('generated_at')}) — the tracker has missed a cycle")
                      })
    for idx, p in enumerate(picks):
        sym = p.get("symbol", "")
        aclass = p.get("asset_class", "") or p.get("class", "")
        entry = p.get("entry_price")
        cur = p.get("current_price")
        pnl = p.get("pnl_pct")
        direction = p.get("direction", "")
        tp = p.get("tp_pct")
        sl = p.get("sl_pct")
        aclass = aclass.upper()
        by_class.setdefault(aclass, {"n": 0, "unpriced": 0, "unverified_zero": 0,
                                     "blank_tp_sl": 0, "demoted_no_tpsl": 0,
                                     "mismatch": 0, "stale_price": 0,
                                     "price_divergence": 0,
                                     "pnl_divergence": 0,
                                     "out_of_bounds": 0, "self_inconsistent": 0,
                                     "quarantined": 0, "quarantine_leak": 0,
                                     "unverified_source": 0})
        c = by_class[aclass]
        c["n"] += 1

        # 0) quarantine contract: a row the tracker refused to price must not
        # publish a PnL. That is checkable, unlike "+602% is real".
        if p.get("quarantined"):
            if pnl is not None:
                c["quarantine_leak"] += 1
                flags.append({"symbol": sym, "asset_class": aclass,
                              "verdict": "QUARANTINE_LEAK",
                              "detail": f"marked quarantined but publishes pnl {pnl}%"})
            else:
                c["quarantined"] += 1
            continue

        # 1) blank current_price / pnl_pct
        if cur is None or pnl is None:
            c["unpriced"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "UNPRICED",
                          "detail": "current_price or pnl_pct blank"})
            continue

        # 2) PnL == 0.0 exactly -> must be current AND at entry
        try:
            pnl_f = float(pnl)
        except (TypeError, ValueError):
            c["unpriced"] += 1
            continue
        if abs(pnl_f) < 1e-9:
            if cur and entry and abs(float(cur) - float(entry)) / float(entry) < 1e-3:
                continue  # genuinely at entry
            c["unverified_zero"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "UNVERIFIED_ZERO",
                          "detail": "pnl==0 but price != entry (stale-equal)"})
            continue

        # 3) blank TP/SL on an ACTIONABLE pick only. A demoted row (WATCH / SKIP_*)
        # has no target by design, so it is counted separately and never flagged --
        # flagging it made the gate red on rows that were behaving correctly.
        if tp is None and sl is None:
            if str(direction).upper() in ACTIONABLE:
                c["blank_tp_sl"] += 1
                flags.append({"symbol": sym, "asset_class": aclass,
                              "verdict": "BLANK_TP_SL",
                              "detail": f"actionable {direction} with neither tp nor sl set"})
            else:
                c["demoted_no_tpsl"] += 1

        # 3b) published PnL must agree with the row's OWN entry/current prices.
        # Zero rows today, but this is the corruption class the gate was blind
        # to: a PnL that no pair of published prices implies.
        if entry and cur:
            own = compute_pnl(float(entry), float(cur), direction)
            if own is not None and abs(pnl_f - own) > 0.05:
                c["self_inconsistent"] += 1
                flags.append({"symbol": sym, "asset_class": aclass,
                              "verdict": "SELF_INCONSISTENT",
                              "detail": f"published {pnl_f:.2f}% vs own prices {own:.2f}%"})

        # 4) PnL reasonability bound.
        # 2026-12-30: PANW (EQUITY) reached a real +102.5% winner (entry 263.22 ->
        # ~531, no split) and the old >100% hard bound failed the hourly gate on it.
        # A >100% gain is plausible for a real winner, so 100-300% is reported
        # (counted, not critical) and only >300% stays critical - that is the band
        # where a bad price, not a winner, is the likely cause (e.g. a bond at 601%).
        if abs(pnl_f) > 100.0:
            c["out_of_bounds"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "PNL_OUT_OF_BOUNDS" if abs(pnl_f) > 300.0 else "PNL_ABOVE_100_WARN",
                          "detail": f"|pnl|={pnl_f:.1f}% > 100%"})

        # 4b) a FOREX row published from the same feed this ledger validates
        # against cannot be cross-checked: the diff is zero by construction, so
        # counting it as verified would be a permanent false negative for the
        # whole asset class. Counted, not flagged -- every FOREX row is currently
        # priced this way, so a flag here would be red every run.
        if aclass == "FOREX" and str(p.get("price_source") or "").startswith("forex_failover"):
            c["unverified_source"] += 1
            continue

        # 5) market-data cross-check (bounded sample + per-symbol cache)
        if ext_checks >= _MAX_EXT_CHECKS:
            continue
        key = (sym, aclass)
        if key not in _EXT_CACHE:
            _EXT_CACHE[key] = fetch_external(sym, aclass)
        ext, src = _EXT_CACHE[key]
        if ext is None:
            continue
        # A null or free-text entry_price reaches here whenever the row is
        # priced, and an unguarded float() would abort the run before OUT_JSON is
        # written -- the dashboard would then keep a stale snapshot, silently.
        try:
            entry_f, ext_f = float(entry), float(ext)
        except (TypeError, ValueError):
            continue
        ext_checks += 1
        tol = tolerance_for(sym, aclass)
        recomputed = compute_pnl(entry_f, ext_f, direction)
        if recomputed is None:
            continue
        diff = abs(pnl_f - recomputed)
        if diff <= tol:
            continue
        if age_min is not None and age_min <= _FRESH_MIN:
            # Snapshot and quote are contemporaneous: a tight diff is a real defect.
            c["mismatch"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "MISMATCH",
                          "detail": (f"published {pnl_f:.2f}% vs external {recomputed:.2f}% "
                                     f"(diff {diff:.2f}pp > tol {tol}pp), src={src}, "
                                     f"snapshot {age_min:.0f} min old")})
            continue
        # Stale snapshot: the diff is expected market drift. Only a divergence that
        # drift cannot explain (wrong symbol / wrong price scale) is a failure.
        scale = SCALE_DIVERGENCE_PP.get(aclass, _DEFAULT_SCALE_DIVERGENCE_PP)
        try:
            px_pct = abs(ext_f - float(cur)) / float(cur) * 100.0
        except (TypeError, ValueError, ZeroDivisionError):
            px_pct = None
        age_txt = f"{age_min:.0f} min" if age_min is not None else "unknown age"
        if px_pct is not None and px_pct > scale:
            c["price_divergence"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "PRICE_DIVERGENCE",
                          "detail": (f"published price {cur} vs external {ext_f} "
                                     f"({px_pct:.1f}% apart > {scale}pp, snapshot "
                                     f"{age_txt}) — drift cannot explain this")})
        elif diff > scale:
            # 2026-12-30: the stale branch only compared PRICES, so a published
            # PnL wildly off the live quote while the published current_price
            # happened to be close passed as stale_price. A diff past the scale
            # threshold is the same "drift cannot explain this" class as a wrong
            # price (wrong symbol, wrong scale, wrong PnL), so it stays critical.
            c["pnl_divergence"] += 1
            flags.append({"symbol": sym, "asset_class": aclass,
                          "verdict": "PNL_DIVERGENCE",
                          "detail": (f"published PnL {pnl_f:.2f}% vs external "
                                     f"{recomputed:.2f}% (diff {diff:.2f}pp > "
                                     f"{scale}pp, snapshot {age_txt}) — drift "
                                     f"cannot explain this")})
        else:
            c["stale_price"] += 1

    critical = [f for f in flags if f["verdict"] in
                ("UNPRICED", "UNVERIFIED_ZERO", "MISMATCH", "PNL_OUT_OF_BOUNDS",
                 "SELF_INCONSISTENT", "QUARANTINE_LEAK", "PRICE_DIVERGENCE",
                 "PNL_DIVERGENCE", "STALE_SNAPSHOT")]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "snapshot_generated_at": d.get("generated_at"),
        "snapshot_age_minutes": round(age_min, 1) if age_min is not None else None,
        "n_picks": len(picks),
        "by_class": {k: v for k, v in sorted(by_class.items())},
        "flag_counts": {"total": len(flags), "critical": len(critical)},
        "flags": flags[:500],
    }
    OUT_JSON.write_text(json.dumps(report, indent=2))
    age_txt = f"{age_min:.0f} min old" if age_min is not None else "AGE UNKNOWN"
    print(f"QA ledger: {len(picks)} picks from a snapshot {age_txt} "
          f"(limit {_MAX_SNAPSHOT_MIN:.0f} min), {len(flags)} flags "
          f"({len(critical)} critical) -> {OUT_JSON}")
    for k, v in sorted(by_class.items()):
        print(f"  {k:16} n={v['n']:5} unpriced={v['unpriced']} "
              f"zero={v['unverified_zero']} blank_tp/sl={v['blank_tp_sl']} "
              f"demoted={v['demoted_no_tpsl']} "
              f"mismatch={v['mismatch']} stale={v['stale_price']} "
              f"div={v['price_divergence']} pnl_div={v['pnl_divergence']} "
              f"bounds={v['out_of_bounds']} "
              f"self={v['self_inconsistent']} quar={v['quarantined']}"
              + (f" samefeed={v['unverified_source']}" if v["unverified_source"] else "")
              + (f" LEAK={v['quarantine_leak']}" if v["quarantine_leak"] else ""))
    # 2026-12-30: the class line only shows bounds=1 - name the pick and the
    # verdict so the red can be read from the log without the artifact.
    for f in critical[:_MAX_CRITICAL_LINES]:
        print(f"  CRITICAL {f['asset_class']:16} {f['symbol']}: {f['verdict']} - {f.get('detail', '')}")
    if len(critical) > _MAX_CRITICAL_LINES:
        print(f"  ... and {len(critical) - _MAX_CRITICAL_LINES} more critical flags in {OUT_JSON}")
    return 1 if critical else 0


if __name__ == "__main__":
    raise SystemExit(run())