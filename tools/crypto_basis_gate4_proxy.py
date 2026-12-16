#!/usr/bin/env python3
"""Keyless Gate 4 collateral-yield PROXY sensitivity for crypto basis (#2396).

Paper-only. Implements docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md:
  * Baseline collateral yield stays 0.0 bps (perp margin collateral earns nothing).
  * DeFiLlama Aave v3 daily supply APY is attached ONLY as a labeled sensitivity
    series (`proxy_onchain_supply_apy`), never credited to baseline carry PnL.
  * FRED DGS3MO daily CSV is attached as the keyless cash benchmark reference.

Usage:
  python3 tools/crypto_basis_gate4_proxy.py --out reports/crypto_basis_gate4_proxy_2026-12-16.json
"""
from __future__ import annotations

import argparse
import calendar
import csv
import io
import json
import statistics
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UA = {"User-Agent": "crypto-basis-gate4-proxy/1.0 (paper-only)"}
DEFILLAMA_POOLS = "https://yields.llama.fi/pools"
DEFILLAMA_CHART = "https://yields.llama.fi/chart"
FRED_DGS3MO = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO"
PROXY_LABEL = "proxy_onchain_supply_apy"
BASELINE_COLLATERAL_YIELD_BPS = 0.0
FULL_MONTH_MIN_COVERAGE = 0.95
SCHEMA = "crypto_basis_gate4_proxy.v1"


def _fetch_bytes(url: str, timeout: int = 60) -> Tuple[Optional[bytes], dict]:
    meta: Dict[str, Any] = {"url": url}
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            meta.update({
                "status": getattr(r, "status", 200),
                "bytes": len(body),
                "content_type": r.headers.get("Content-Type", ""),
            })
            return body, meta
    except Exception as exc:
        meta.update({"status": None, "error": str(exc)[:200]})
        return None, meta


def _fetch_json(url: str, timeout: int = 60) -> Tuple[Optional[Any], dict]:
    body, meta = _fetch_bytes(url, timeout=timeout)
    if body is None:
        return None, meta
    try:
        return json.loads(body), meta
    except Exception as exc:
        meta["json_error"] = str(exc)[:200]
        return None, meta


def discover_pool(
    pools_payload: Any,
    project: str = "aave-v3",
    chain: str = "Ethereum",
    symbol: str = "USDT",
) -> Optional[dict]:
    rows = (pools_payload or {}).get("data") or []
    matches = [
        p for p in rows
        if p.get("project") == project
        and p.get("chain") == chain
        and str(p.get("symbol", "")).upper() == symbol.upper()
        and p.get("pool")
    ]
    if not matches:
        return None
    best = max(matches, key=lambda p: float(p.get("tvlUsd") or 0.0))
    return {
        "pool": best["pool"],
        "project": best["project"],
        "chain": best["chain"],
        "symbol": str(best["symbol"]).upper(),
        "tvl_usd": best.get("tvlUsd"),
        "current_apy_pct": best.get("apy"),
    }


def parse_chart_points(chart_payload: Any) -> List[dict]:
    raw = (chart_payload or {}).get("data") or []
    by_day: Dict[str, dict] = {}
    for row in raw:
        ts = row.get("timestamp")
        apy = row.get("apy")
        if apy is None:
            apy = row.get("apyBase")
        if not ts or apy is None:
            continue
        try:
            day = str(ts)[:10]
            datetime.strptime(day, "%Y-%m-%d")
            apy_f = float(apy)
        except (TypeError, ValueError):
            continue
        if not (0.0 <= apy_f <= 1000.0):
            continue
        base = row.get("apyBase")
        by_day[day] = {
            "date": day,
            "apy_pct": apy_f,
            "apy_base_pct": float(base) if base is not None else None,
        }
    return [by_day[d] for d in sorted(by_day)]


def parse_fred_dgs3mo(csv_text: str) -> List[dict]:
    out: List[dict] = []
    reader = csv.reader(io.StringIO(csv_text))
    for row in reader:
        if len(row) < 2 or row[0].strip().upper() in ("DATE", "OBSERVATION_DATE"):
            continue
        day, val = row[0].strip(), row[1].strip()
        if val in ("", "."):
            continue
        try:
            datetime.strptime(day, "%Y-%m-%d")
            pct = float(val)
        except ValueError:
            continue
        out.append({"date": day, "apy_pct": pct})
    return sorted(out, key=lambda r: r["date"])


def apy_pct_to_bps(apy_pct: float, days: int, year_days: int = 365) -> float:
    return round((apy_pct / 100.0) * (days / year_days) * 10000.0, 4)


def monthly_sensitivity(
    points: List[dict],
    start_month: Optional[str] = None,
    end_month: Optional[str] = None,
    year_days: int = 365,
) -> List[dict]:
    buckets: Dict[str, List[float]] = {}
    for p in points:
        month = p["date"][:7]
        if start_month and month < start_month:
            continue
        if end_month and month > end_month:
            continue
        buckets.setdefault(month, []).append(float(p["apy_pct"]))

    out: List[dict] = []
    for month in sorted(buckets):
        year_i, month_i = int(month[:4]), int(month[5:7])
        dim = calendar.monthrange(year_i, month_i)[1]
        vals = buckets[month]
        n_days = len(vals)
        coverage = round(n_days / dim, 4)
        mean_apy = round(statistics.fmean(vals), 4)
        full = coverage >= FULL_MONTH_MIN_COVERAGE
        out.append({
            "month": month,
            "n_days": n_days,
            "days_in_month": dim,
            "coverage": coverage,
            "complete": full,
            "mean_apy_pct": mean_apy,
            "min_apy_pct": round(min(vals), 4),
            "max_apy_pct": round(max(vals), 4),
            "observed_days_bps": apy_pct_to_bps(mean_apy, n_days, year_days),
            "full_month_equivalent_bps": apy_pct_to_bps(mean_apy, dim, year_days) if full else None,
        })
    return out


def summarize_months(months: List[dict]) -> dict:
    full = [m for m in months if m["complete"]]
    if not full:
        return {"n_complete_months": 0, "n_partial_months": len(months)}
    return {
        "first_month": full[0]["month"],
        "last_month": full[-1]["month"],
        "n_complete_months": len(full),
        "n_partial_months": len(months) - len(full),
        "mean_apy_pct": round(statistics.fmean(m["mean_apy_pct"] for m in full), 4),
        "min_month_apy_pct": round(min(m["mean_apy_pct"] for m in full), 4),
        "max_month_apy_pct": round(max(m["mean_apy_pct"] for m in full), 4),
        "mean_full_month_bps": round(statistics.fmean(m["full_month_equivalent_bps"] for m in full), 4),
        "cumulative_full_months_bps": round(sum(m["full_month_equivalent_bps"] for m in full), 2),
    }


def build_report(
    pools_payload: Any,
    charts: Dict[str, Any],
    fred_csv: str,
    generated_at: Optional[str] = None,
) -> dict:
    proxies: Dict[str, Any] = {}
    for symbol in ("USDT", "USDC"):
        pool = discover_pool(pools_payload, symbol=symbol)
        chart = charts.get(symbol)
        if pool is None or chart is None:
            proxies[symbol] = {
                "status": "DATA_UNAVAILABLE",
                "pool": pool,
                "monthly": [],
                "summary": {"n_complete_months": 0},
            }
            continue
        points = parse_chart_points(chart)
        months = monthly_sensitivity(points)
        proxies[symbol] = {
            "status": "OK" if points else "DATA_UNAVAILABLE",
            "label": PROXY_LABEL,
            "pool": pool,
            "source_url": f"{DEFILLAMA_CHART}/{pool['pool']}",
            "first_observation": points[0]["date"] if points else None,
            "last_observation": points[-1]["date"] if points else None,
            "n_observations": len(points),
            "monthly": months,
            "summary": summarize_months(months),
        }

    fred_points = parse_fred_dgs3mo(fred_csv)
    fred_months = monthly_sensitivity(fred_points)
    available = any(v["status"] == "OK" for v in proxies.values())
    return {
        "schema": SCHEMA,
        "issue": 2396,
        "gate": "gate4_collateral_yield",
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "paper_only": True,
        "keyless": True,
        "policy": "docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md",
        "gate4_status": "PARTIAL_PROXY_ONLY" if available else "DATA_UNAVAILABLE",
        "baseline_collateral_yield_bps": BASELINE_COLLATERAL_YIELD_BPS,
        "baseline_note": "Perp margin collateral earns 0%; proxy series below is sensitivity ONLY and is never added to baseline carry PnL.",
        "proxies": proxies,
        "cash_benchmark": {
            "status": "OK" if fred_points else "DATA_UNAVAILABLE",
            "label": "cash_benchmark_risk_free",
            "series": "FRED_DGS3MO",
            "source_url": FRED_DGS3MO,
            "n_observations": len(fred_points),
            "first_observation": fred_points[0]["date"] if fred_points else None,
            "last_observation": fred_points[-1]["date"] if fred_points else None,
            "monthly": fred_months,
            "summary": summarize_months(fred_months),
        },
    }


def run(out_path: Path) -> dict:
    pools, pools_meta = _fetch_json(DEFILLAMA_POOLS, timeout=90)
    charts: Dict[str, Any] = {}
    chart_meta: Dict[str, Any] = {}
    if pools is not None:
        for symbol in ("USDT", "USDC"):
            pool = discover_pool(pools, symbol=symbol)
            if pool is not None:
                chart, meta = _fetch_json(f"{DEFILLAMA_CHART}/{pool['pool']}", timeout=60)
                chart_meta[symbol] = meta
                if chart is not None:
                    charts[symbol] = chart
    fred_body, fred_meta = _fetch_bytes(FRED_DGS3MO, timeout=60)
    fred_csv = fred_body.decode("utf-8", "replace") if fred_body is not None else ""

    report = build_report(pools, charts, fred_csv)
    report["fetch_provenance"] = {
        "pools": pools_meta,
        "charts": chart_meta,
        "fred_dgs3mo": fred_meta,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="reports/crypto_basis_gate4_proxy.json")
    args = ap.parse_args()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    rep = run(out_path)
    print(f"gate4_status={rep['gate4_status']} baseline_bps={rep['baseline_collateral_yield_bps']}")
    for sym, proxy in rep["proxies"].items():
        s = proxy["summary"]
        print(
            f"  {sym} {PROXY_LABEL}: status={proxy['status']} "
            f"complete_months={s.get('n_complete_months', 0)} "
            f"range={s.get('first_month')}..{s.get('last_month')} "
            f"mean_apy={s.get('mean_apy_pct')}% mean_bps/mo={s.get('mean_full_month_bps')}"
        )
    cash = rep["cash_benchmark"]["summary"]
    print(
        f"  FRED DGS3MO: complete_months={cash.get('n_complete_months', 0)} "
        f"range={cash.get('first_month')}..{cash.get('last_month')} "
        f"mean_apy={cash.get('mean_apy_pct')}% mean_bps/mo={cash.get('mean_full_month_bps')}"
    )


if __name__ == "__main__":
    main()
