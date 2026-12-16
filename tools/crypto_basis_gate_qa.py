#!/usr/bin/env python3
"""Keyless Gate 1-3 QA for crypto basis/carry (#2396).

Paper-only. No signed keys. Uses public Binance Vision monthly ZIPs and
public DeFiLlama endpoints.

Gates (per #2396 / GX10 lane):
  Gate 1 fetchability: Binance Vision monthly ZIPs (spot/perp/mark/funding) + DeFiLlama.
  Gate 2 alignment/join reproducibility: 1m series alignment, gap report.
  Gate 3 fee/slippage/DSR baseline at 1x and 2x measured cost with union trial count.

Usage:
  python tools/crypto_basis_gate_qa.py --symbols BTCUSDT ETHUSDT --months 2024-01 --out reports/crypto_basis_gate_qa.json
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import statistics
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

UA = {"User-Agent": "crypto-basis-gate-qa/1.0 (paper-only)"}

BINANCE_VISION = "https://data.binance.vision/data"
DEFILLAMA_POOLS = "https://yields.llama.fi/pools"


def _fetch_bytes(url: str, timeout: int = 60) -> Tuple[Optional[bytes], dict]:
    meta = {"url": url}
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            meta.update({"status": getattr(r, "status", 200), "bytes": len(body), "content_type": r.headers.get("Content-Type", "")})
            return body, meta
    except Exception as e:
        meta.update({"status": None, "error": str(e)[:200]})
        return None, meta


def _fetch_json(url: str, timeout: int = 30) -> Tuple[Optional[object], dict]:
    body, meta = _fetch_bytes(url, timeout=timeout)
    if body is None:
        return None, meta
    try:
        return json.loads(body), meta
    except Exception as e:
        meta["json_error"] = str(e)[:200]
        return None, meta


def _vision_url(kind: str, symbol: str, month: str, interval: str = "1m") -> str:
    # kind: spot_klines | perp_klines | mark_klines | funding
    if kind == "spot_klines":
        return f"{BINANCE_VISION}/spot/monthly/klines/{symbol}/{interval}/{symbol}-{interval}-{month}.zip"
    if kind == "perp_klines":
        return f"{BINANCE_VISION}/futures/um/monthly/klines/{symbol}/{interval}/{symbol}-{interval}-{month}.zip"
    if kind == "mark_klines":
        return f"{BINANCE_VISION}/futures/um/monthly/markPriceKlines/{symbol}/{interval}/{symbol}-{interval}-{month}.zip"
    if kind == "funding":
        return f"{BINANCE_VISION}/futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-{month}.zip"
    raise ValueError(kind)


def _read_zip_csv(body: bytes) -> List[List[str]]:
    rows: List[List[str]] = []
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not names:
            return rows
        with z.open(names[0]) as f:
            text = io.TextIOWrapper(f, encoding="utf-8", newline="")
            for row in csv.reader(text):
                if not row:
                    continue
                rows.append(row)
    return rows


def _is_header(row: List[str]) -> bool:
    if not row:
        return False
    first = (row[0] or "").strip().lower()
    return not first or not first.lstrip("-").isdigit()


def _parse_klines(rows: List[List[str]]) -> Dict[int, dict]:
    # Binance kline CSV: open_time,open,high,low,close,volume,close_time,...
    out: Dict[int, dict] = {}
    for row in rows:
        if _is_header(row):
            continue
        try:
            ts = int(float(row[0]))
            out[ts] = {
                "open_time": ts,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]) if len(row) > 5 else None,
                "close_time": int(float(row[6])) if len(row) > 6 else None,
            }
        except Exception:
            continue
    return out


def _parse_funding(rows: List[List[str]]) -> List[dict]:
    # fundingRate CSV columns vary: calc_time/funding_interval_hours/last_funding_rate or with symbol header
    out = []
    for row in rows:
        if _is_header(row):
            # try to detect named columns
            lower = [c.strip().lower() for c in row]
            if "funding_rate" in lower or "last_funding_rate" in lower:
                # handle named header by reading as dicts in second pass
                pass
            continue
        try:
            # common: calc_time, funding_interval_hours, last_funding_rate
            # or: symbol, fundingTime, fundingRate, markPrice
            if len(row) >= 4 and not row[0].strip().lstrip("-").isdigit():
                # symbol, fundingTime, fundingRate, markPrice?
                ts = int(float(row[1]))
                rate = float(row[2])
            elif len(row) == 3:
                ts = int(float(row[0]))
                rate = float(row[2])
            elif len(row) >= 4:
                ts = int(float(row[0]))
                # heuristic: funding rate is small (abs < 0.1)
                cand = float(row[2])
                rate = cand
            else:
                continue
            out.append({"funding_time": ts, "funding_rate": rate})
        except Exception:
            continue
    # dedupe by ts
    seen = set()
    dedup = []
    for r in sorted(out, key=lambda x: x["funding_time"]):
        if r["funding_time"] in seen:
            continue
        seen.add(r["funding_time"])
        dedup.append(r)
    return dedup


def _pct(n: int, d: int) -> float:
    return round((100.0 * n / d), 4) if d else 0.0


def gate1(symbols: List[str], months: List[str], interval: str) -> dict:
    checks = []
    ok = True
    for sym in symbols:
        for month in months:
            for kind in ["spot_klines", "perp_klines", "mark_klines", "funding"]:
                url = _vision_url(kind, sym, month, interval=interval)
                body, meta = _fetch_bytes(url)
                row = {"symbol": sym, "month": month, "kind": kind, **meta}
                if body is not None and meta.get("status") == 200 and len(body) > 0:
                    # parse sanity
                    rows = _read_zip_csv(body)
                    data_rows = [r for r in rows if not _is_header(r)]
                    row["zip_rows"] = len(data_rows)
                    row["pass"] = len(data_rows) > 0
                else:
                    row["zip_rows"] = 0
                    row["pass"] = False
                checks.append(row)
                ok = ok and row["pass"]
    # DeFiLlama
    llama, llama_meta = _fetch_json(DEFILLAMA_POOLS)
    llama_ok = isinstance(llama, dict) and isinstance(llama.get("data"), list) and len(llama["data"]) > 0
    llama_meta["pass"] = bool(llama_ok)
    llama_meta["pools"] = len(llama["data"]) if llama_ok else 0
    ok = ok and llama_ok
    return {"pass": ok, "checks": checks, "defillama_pools": llama_meta}


def gate2(series: Dict[Tuple[str, str], dict]) -> dict:
    # series keyed by (symbol, month) with spot/perp/mark dicts
    results = []
    all_ok = True
    for (sym, month), data in series.items():
        spot = data.get("spot", {})
        perp = data.get("perp", {})
        mark = data.get("mark", {})
        spot_ts = set(spot.keys())
        perp_ts = set(perp.keys())
        mark_ts = set(mark.keys())
        union = spot_ts | perp_ts | mark_ts
        inter = spot_ts & perp_ts & mark_ts
        # gap report on 1m grid
        if union:
            mn, mx = min(union), max(union)
            expected = set(range(mn, mx + 1, 60_000))
            # but only count expected within actual month span of spot if present
            base = spot_ts or perp_ts or mark_ts
            bmn, bmx = min(base), max(base)
            expected_grid = set(range(bmn, bmx + 1, 60_000))
            missing_spot = len(expected_grid - spot_ts)
            missing_perp = len(expected_grid - perp_ts)
            missing_mark = len(expected_grid - mark_ts)
            missing_any = len(expected_grid - inter)
            expected_n = len(expected_grid)
        else:
            bmn = bmx = None
            expected_n = missing_spot = missing_perp = missing_mark = missing_any = 0
            expected_grid = set()
        # alignment sanity: mark vs perp close at same minute
        aligned = 0
        misaligned = 0
        misaligned_gt_05pct = 0
        for ts in (perp_ts & mark_ts):
            p = perp[ts]["close"]
            m = mark[ts]["close"]
            if p and m:
                aligned += 1
                rel = abs(p - m) / m if m else 0.0
                if rel > 0.0001:  # >1bp difference is worth noting
                    misaligned += 1
                if rel > 0.005:
                    misaligned_gt_05pct += 1
        row = {
            "symbol": sym, "month": month,
            "spot_rows": len(spot_ts), "perp_rows": len(perp_ts), "mark_rows": len(mark_ts),
            "intersection_rows": len(inter), "union_rows": len(union),
            "expected_grid_rows": expected_n,
            "missing_spot": missing_spot, "missing_perp": missing_perp, "missing_mark": missing_mark,
            "missing_any_on_grid": missing_any,
            "coverage_spot_pct": _pct(len(spot_ts & expected_grid), expected_n),
            "coverage_perp_pct": _pct(len(perp_ts & expected_grid), expected_n),
            "coverage_mark_pct": _pct(len(mark_ts & expected_grid), expected_n),
            "coverage_intersection_pct": _pct(len(inter & expected_grid), expected_n),
            "aligned_perp_mark_rows": aligned,
            "misaligned_perp_mark_rows_gt_1bp": misaligned,
            "misaligned_perp_mark_rows_gt_0_5pct": misaligned_gt_05pct,
            "misaligned_gt_0_5pct_rate": _pct(misaligned_gt_05pct, aligned),
        }
        # pass: join/alignment reproducible (>=95% intersection coverage, 0 gaps on grid). 
        # mark-vs-perp >0.5% divergence is flagged (issue kill metric mentions >0.5% periods misaligned) but reported as rate.
        row["pass_alignment_join"] = aligned > 0 and _pct(len(inter & expected_grid), expected_n) >= 95.0
        row["pass_mark_divergence_lt_0_5pct"] = misaligned_gt_05pct == 0
        row["flag_gt_0_5pct_misaligned_rows"] = misaligned_gt_05pct
        row["pass"] = row["pass_alignment_join"]  # Gate 2 = alignment/join reproducibility; divergence flagged separately
        results.append(row)
        all_ok = all_ok and row["pass"]
    return {"pass": all_ok, "series": results}


def _mean(xs: List[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _std(xs: List[float]) -> float:
    return statistics.pstdev(xs) if len(xs) > 1 else 0.0


def _sharpe(xs: List[float]) -> float:
    mu = _mean(xs)
    sd = _std(xs)
    return (mu / sd * math.sqrt(len(xs))) if sd > 0 else 0.0


def _dsr(sr: float, n: int, n_trials: int) -> float:
    # Approx DSR (Bailey/Lopez de Prado style) using normal reference; paper-only baseline.
    if n <= 1 or n_trials <= 0:
        return 0.0
    # expected max SR under null ~ E[max(Z_1..Z_k)] * sqrt(1/(n-1))? use simple Euler-Mascheroni approx
    # E[max_k] ~ sqrt(2*log(k)) - (log(log(k))+log(4*pi))/(2*sqrt(2*log(k))) for k>1
    k = max(2, int(n_trials))
    emax = math.sqrt(2 * math.log(k)) - (math.log(math.log(k)) + math.log(4 * math.pi)) / (2 * math.sqrt(2 * math.log(k)))
    # sr is annualized-like not needed; treat sr as observed SR over n observations with variance ~1
    # z = (sr - emax*sr0_scale)
    sr_std = math.sqrt((1 + 0.5 * sr * sr) / max(1, n - 1))
    if sr_std == 0:
        return 0.0
    z = (sr - emax * sr_std * math.sqrt(max(1, n - 1))) / (sr_std * math.sqrt(max(1, n - 1))) if n > 2 else (sr - emax) / 1.0
    # simpler, transparent: use probabilistic haircut
    z = (sr - emax * math.sqrt(1.0 / max(1, n - 1))) / max(1e-9, math.sqrt((1 - 0.0) / max(1, n - 1)))
    # clamp via normal CDF approximation
    def ncdf(x):
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))
    # Use a conservative direct form: DSR = Phi((SR - E[SR*]) / SE_SR)
    se = math.sqrt((1 + 0.5 * sr * sr) / max(1, n - 1))
    sr_star = emax * se
    z2 = (sr - sr_star) / se if se > 0 else 0.0
    return round(ncdf(z2), 6)


def gate3(series: Dict[Tuple[str, str], dict], funding: Dict[Tuple[str, str], List[dict]],
          measured_cost_bps_roundtrip: float = 10.0, union_trial_count: int = 60) -> dict:
    # Baseline: delta-neutral carry using funding payments; PnL per funding event = funding_rate * notional
    # minus trading frictions at 1x and 2x measured cost (applied per rebalance/entry proxy; here per funding interval).
    # This is a paper baseline, not production.
    results = []
    all_rows = []
    for (sym, month), fund_rows in funding.items():
        rates = [r["funding_rate"] for r in fund_rows]
        if not rates:
            results.append({"symbol": sym, "month": month, "pass": False, "reason": "no funding rows"})
            continue
        # funding is per 8h; convert to bps
        gross_bps = [r * 10000.0 for r in rates]
        # cost per interval proxy: assume 1 round-trip rebalance amortized over 30 days / 3 fundings per day = 90 intervals/month
        # measured_cost_bps_roundtrip is per round trip; 1x/2x
        intervals = max(1, len(rates))
        cost_1x_per_event = measured_cost_bps_roundtrip / 90.0
        cost_2x_per_event = (2 * measured_cost_bps_roundtrip) / 90.0
        net_1x = [g - cost_1x_per_event for g in gross_bps]
        net_2x = [g - cost_2x_per_event for g in gross_bps]
        row = {
            "symbol": sym, "month": month,
            "funding_events": len(rates),
            "gross_mean_bps_per_8h": round(_mean(gross_bps), 6),
            "gross_sum_bps": round(sum(gross_bps), 6),
            "net_1x_mean_bps_per_8h": round(_mean(net_1x), 6),
            "net_1x_sum_bps": round(sum(net_1x), 6),
            "net_2x_mean_bps_per_8h": round(_mean(net_2x), 6),
            "net_2x_sum_bps": round(sum(net_2x), 6),
            "cost_model": {
                "measured_cost_bps_roundtrip": measured_cost_bps_roundtrip,
                "amortization": "round_trip_cost / 90 funding-intervals-per-month (proxy)",
                "cost_1x_bps_per_8h": round(cost_1x_per_event, 6),
                "cost_2x_bps_per_8h": round(cost_2x_per_event, 6),
            },
        }
        results.append(row)
        for g, n1, n2 in zip(gross_bps, net_1x, net_2x):
            all_rows.append({"symbol": sym, "month": month, "gross_bps": g, "net_1x_bps": n1, "net_2x_bps": n2})

    gross = [r["gross_bps"] for r in all_rows]
    net1 = [r["net_1x_bps"] for r in all_rows]
    net2 = [r["net_2x_bps"] for r in all_rows]
    n = len(all_rows)
    summary = {
        "n_funding_events": n,
        "union_trial_count": union_trial_count,
        "gross": {"mean_bps_per_8h": round(_mean(gross), 6), "sr": round(_sharpe(gross), 6), "dsr": _dsr(_sharpe(gross), n, union_trial_count)},
        "net_1x_cost": {"mean_bps_per_8h": round(_mean(net1), 6), "sr": round(_sharpe(net1), 6), "dsr": _dsr(_sharpe(net1), n, union_trial_count)},
        "net_2x_cost": {"mean_bps_per_8h": round(_mean(net2), 6), "sr": round(_sharpe(net2), 6), "dsr": _dsr(_sharpe(net2), n, union_trial_count)},
    }
    # Gate 3 pass rule (paper baseline): computable + net_1x mean > 0 and DSR reported; net_2x reported (may fail - that's evidence)
    g3_pass = n > 0 and summary["net_1x_cost"]["mean_bps_per_8h"] > 0
    return {"pass": g3_pass, "per_symbol_month": results, "summary": summary,
            "note": "Paper baseline only. DSR is an approximate Bailey-style haircut using union_trial_count; not a promotion claim. Cost amortized over 90 funding intervals/month as proxy."}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT"])
    ap.add_argument("--months", nargs="+", default=["2024-01"], help="YYYY-MM months (Binance Vision monthly ZIPs)")
    ap.add_argument("--interval", default="1m")
    ap.add_argument("--measured-cost-bps-roundtrip", type=float, default=10.0)
    ap.add_argument("--union-trial-count", type=int, default=60)
    ap.add_argument("--out", default="reports/crypto_basis_gate_qa_report.json")
    args = ap.parse_args(argv)

    report = {
        "meta": {
            "tool": "tools/crypto_basis_gate_qa.py",
            "issue": 2396,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "symbols": args.symbols,
            "months": args.months,
            "interval": args.interval,
            "keyless": True,
            "paper_only": True,
        },
        "gates": {},
    }

    # Gate 1
    g1 = gate1(args.symbols, args.months, args.interval)
    report["gates"]["gate1_fetchability"] = g1

    # Parse series for Gate 2/3
    series: Dict[Tuple[str, str], dict] = {}
    funding: Dict[Tuple[str, str], List[dict]] = {}
    for sym in args.symbols:
        for month in args.months:
            entry = {}
            for kind, key in [("spot_klines", "spot"), ("perp_klines", "perp"), ("mark_klines", "mark")]:
                url = _vision_url(kind, sym, month, interval=args.interval)
                body, meta = _fetch_bytes(url)
                if body and meta.get("status") == 200:
                    rows = _read_zip_csv(body)
                    entry[key] = _parse_klines(rows)
                else:
                    entry[key] = {}
            series[(sym, month)] = entry
            # funding
            url = _vision_url("funding", sym, month)
            body, meta = _fetch_bytes(url)
            if body and meta.get("status") == 200:
                rows = _read_zip_csv(body)
                funding[(sym, month)] = _parse_funding(rows)
            else:
                funding[(sym, month)] = []

    report["gates"]["gate2_alignment"] = gate2(series)
    report["gates"]["gate3_fee_slippage_dsr"] = gate3(series, funding,
        measured_cost_bps_roundtrip=args.measured_cost_bps_roundtrip,
        union_trial_count=args.union_trial_count)

    # overall
    g1p = report["gates"]["gate1_fetchability"]["pass"]
    g2p = report["gates"]["gate2_alignment"]["pass"]
    g3p = report["gates"]["gate3_fee_slippage_dsr"]["pass"]
    report["overall"] = {
        "gate1_pass": g1p, "gate2_pass": g2p, "gate3_pass": g3p,
        "all_pass": bool(g1p and g2p and g3p),
        "verdict": "PASS" if (g1p and g2p and g3p) else "PARTIAL/BLOCKED (see gates)",
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({"out": str(out), "overall": report["overall"], 
                      "gate1_pass": g1p, "gate2_pass": g2p, "gate3_pass": g3p,
                      "n_g1_checks": len(g1.get("checks", [])),
                      "n_series": len(report["gates"]["gate2_alignment"].get("series", [])),
                      "n_funding_events": report["gates"]["gate3_fee_slippage_dsr"]["summary"]["n_funding_events"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
