#!/usr/bin/env python3
"""Review mark-vs-perp >0.5% divergences for crypto basis MTM (#2396).

Paper-only, keyless. Distinguishes real fast-market / wick-dampening
dislocations from isolated data-quality suspects at the same open_time:
  * fast_market_move: |perp 1m return| > fast_move_pct (default 0.2%)
  * spot_perp_basis_spike: perp-vs-spot >0.5% while spot-vs-mark <=0.2%
    (perp wick dislocated from both spot and index/mark)
  * isolated_unexplained: neither -> candidate archive/timestamp defect

Usage:
  python3 tools/crypto_basis_divergence_review.py --symbols BTCUSDT ETHUSDT \
      --months 2021-01 --out reports/crypto_basis_divergence_2021-01.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import crypto_basis_gate_qa as qa  # noqa: E402

SCHEMA = "crypto_basis_divergence_review.v1"
DIVERGENCE_THRESHOLD = 0.005
FAST_MOVE_PCT = 0.002
SPOT_MARK_CALM_PCT = 0.002


def classify_divergences(
    perp: Dict[int, dict],
    mark: Dict[int, dict],
    spot: Dict[int, dict],
    threshold: float = DIVERGENCE_THRESHOLD,
    fast_move_pct: float = FAST_MOVE_PCT,
    spot_mark_calm_pct: float = SPOT_MARK_CALM_PCT,
) -> dict:
    flagged: List[dict] = []
    moves: List[float] = []
    aligned = 0
    for ts in sorted(perp.keys() & mark.keys()):
        p_open = perp[ts].get("open")
        p_close = perp[ts].get("close")
        m_close = mark[ts].get("close")
        if not (p_open and p_close and m_close):
            continue
        aligned += 1
        rel = abs(p_close - m_close) / m_close
        if rel <= threshold:
            continue
        ret_1m = (p_close - p_open) / p_open
        moves.append(abs(ret_1m))
        prev_bar = perp.get(ts - 60_000)
        prev_ret_1m = (
            (prev_bar["close"] - prev_bar["open"]) / prev_bar["open"]
            if prev_bar and prev_bar.get("open") and prev_bar.get("close") is not None
            else None
        )
        s_close = (spot.get(ts) or {}).get("close")
        perp_vs_spot = abs(p_close - s_close) / s_close if s_close else None
        spot_vs_mark = abs(s_close - m_close) / m_close if s_close else None

        tags = []
        if abs(ret_1m) > fast_move_pct:
            tags.append("fast_market_move")
        elif prev_ret_1m is not None and abs(prev_ret_1m) > fast_move_pct:
            tags.append("volatility_cluster_carryover")
        if (
            perp_vs_spot is not None
            and spot_vs_mark is not None
            and perp_vs_spot > threshold
            and spot_vs_mark <= spot_mark_calm_pct
        ):
            tags.append("spot_perp_basis_spike")
        flagged.append({
            "open_time": ts,
            "utc": datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat(),
            "perp_vs_mark_pct": round(rel * 100.0, 4),
            "perp_1m_ret_pct": round(ret_1m * 100.0, 4),
            "prev_perp_1m_ret_pct": round(prev_ret_1m * 100.0, 4) if prev_ret_1m is not None else None,
            "perp_vs_spot_pct": round(perp_vs_spot * 100.0, 4) if perp_vs_spot is not None else None,
            "spot_vs_mark_pct": round(spot_vs_mark * 100.0, 4) if spot_vs_mark is not None else None,
            "tags": tags,
        })

    n = len(flagged)
    n_fast = sum(
        1 for f in flagged
        if "fast_market_move" in f["tags"] or "volatility_cluster_carryover" in f["tags"]
    )
    n_basis = sum(1 for f in flagged if "spot_perp_basis_spike" in f["tags"])
    n_unexplained = sum(1 for f in flagged if not f["tags"])
    if n == 0:
        verdict = "NO_DIVERGENCE_GT_THRESHOLD"
    elif n_unexplained == 0:
        verdict = "REAL_FAST_MARKET_DISLOCATION"
    elif n >= 20 and (n_unexplained / n) <= 0.05:
        verdict = "MOSTLY_FAST_MARKET_WITH_ISOLATED_OUTLIERS"
    else:
        verdict = "DATA_QUALITY_SUSPECT"

    return {
        "aligned_minutes": aligned,
        "flagged_count": n,
        "flagged_rate_pct": qa._pct(n, aligned),
        "fast_market_count": n_fast,
        "spot_perp_basis_spike_count": n_basis,
        "isolated_unexplained_count": n_unexplained,
        "median_abs_perp_1m_move_pct": round(statistics.median(moves) * 100.0, 4) if moves else None,
        "max_perp_vs_mark_pct": max((f["perp_vs_mark_pct"] for f in flagged), default=None),
        "verdict": verdict,
        "mtm_note": (
            "Mark price dampens 1m perp wicks; marking the short perp at mark vs spot can show "
            "transient >0.5% dislocations during fast markets (tight basis stop-losses can false-trigger)."
            if verdict.startswith(("REAL_FAST_MARKET", "MOSTLY_FAST_MARKET")) else None
        ),
        "examples": flagged[:10],
    }


def run(symbols: List[str], months: List[str], interval: str = "1m") -> dict:
    rows = []
    for sym in symbols:
        for month in months:
            parsed = {}
            meta = {}
            for kind, short in (("spot_klines", "spot"), ("perp_klines", "perp"), ("mark_klines", "mark")):
                body, m = qa._fetch_bytes(qa._vision_url(kind, sym, month, interval=interval))
                meta[short] = m
                parsed[short] = qa._parse_klines(qa._read_zip_csv(body)) if body is not None else {}
            review = classify_divergences(parsed["perp"], parsed["mark"], parsed["spot"])
            rows.append({
                "symbol": sym,
                "month": month,
                "source_status": {k: v.get("status") for k, v in meta.items()},
                **review,
            })
    return {
        "schema": SCHEMA,
        "issue": 2396,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "paper_only": True,
        "keyless": True,
        "threshold_pct": DIVERGENCE_THRESHOLD * 100.0,
        "fast_move_pct": FAST_MOVE_PCT * 100.0,
        "rows": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"])
    ap.add_argument("--months", nargs="+", default=["2021-01"])
    ap.add_argument("--out", default="reports/crypto_basis_divergence_review.json")
    args = ap.parse_args()
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    rep = run(args.symbols, args.months)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    for r in rep["rows"]:
        print(
            f"{r['symbol']} {r['month']}: flagged={r['flagged_count']}/{r['aligned_minutes']} "
            f"fast={r['fast_market_count']} basis_spike={r['spot_perp_basis_spike_count']} "
            f"unexplained={r['isolated_unexplained_count']} verdict={r['verdict']}"
        )


if __name__ == "__main__":
    main()
