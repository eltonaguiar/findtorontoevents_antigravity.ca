#!/usr/bin/env python3
"""Keyless daily snapshot: DeFiLlama borrow/collateral yield history + live basis.

Issue #2396 (PREREG_crypto_basis_carry_v2) Gate 4 needs daily USDT/USDC earn
rates. DeFiLlama's public ``yields.llama.fi`` API gives free APY history per
pool, with no key:

- ``GET https://yields.llama.fi/pools``: pool list (``pool`` uuid, ``symbol``,
  ``chain``, ``project``, ``tvlUsd``, ``apy``, ...). No borrow field.
- ``GET https://yields.llama.fi/chart/<pool_id>``: ``{status, data:[{timestamp,
  tvlUsd, apy, apyBase, apyReward, il7d, apyBase7d, pricePerShare}]}``.
  About 1,400 daily rows per pool since 2023-02.

Note: the DeFiLlama series is a *supply / collateral* yield (lender APY), not
an explicitly signed borrow rate. It is a usable collateral-yield proxy for
Gate 4 and must be labelled as such in any report.

Live basis (perp price - spot price, in bp) is pulled from public endpoints:

- Binance ``api/v3/ticker/price`` vs ``fapi.binance.com/fapi/v1/premiumIndex``
- Bybit ``v5/market/tickers?category=linear``
- OKX ``v5/market/ticker?instId=BTC-USDT-SWAP``
- Deribit ``get_book_summary_by_currency`` (dated futures curve)

This tool is read-only. It makes no trades and writes nothing unless ``--out``
is given.

Usage:
    python tools/defillama_basis_snapshot.py --out reports/defillama_basis_snapshot.json
    python tools/defillama_basis_snapshot.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFILLAMA_POOLS = "https://yields.llama.fi/pools"
DEFILLAMA_CHART = "https://yields.llama.fi/chart/{pool_id}"

# Aave v3 Ethereum pools (pool uuid from yields.llama.fi/pools, symbol match).
# Picked because they are stable, deep, and cover the Gate 4 assets.
DEFAULT_POOL_IDS = [
    "7e382157-b1bc-406d-b17b-facba43b716e",  # WBTC
    "f981a304-bb6c-45b8-b0c5-fd2f515ad23a",  # USDT
    "e880e828-ca59-4ec6-8d4f-27182a4dc23d",  # WETH
    "aa70268e-4b52-42bf-a116-608b370f9501",  # USDC
]

LIVE_ENDPOINTS = {
    "binance": "https://api.binance.com/api/v3/ticker/price",
    "binance_futures_premium": "https://fapi.binance.com/fapi/v1/premiumIndex",
    "bybit": "https://api.bybit.com/v5/market/tickers?category=linear",
    "okx_btc_swap": "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT-SWAP",
    "deribit_btc": "https://www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=future",
}


def _get_json(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": "defillama-basis-snapshot/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _num(v):
    try:
        x = float(v)
        return x if x == x else None  # drop NaN
    except (TypeError, ValueError):
        return None


def summarise_pool_chart(pool_id: str, chart: dict) -> dict:
    """Reduce one DeFiLlama chart payload to a compact summary."""
    rows = chart.get("data") if isinstance(chart, dict) else chart
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    apys = [_num(r.get("apy")) for r in rows]
    apys = [a for a in apys if a is not None]
    return {
        "pool_id": pool_id,
        "rows": len(rows),
        "first": (rows[0].get("timestamp") if rows else None),
        "last": (rows[-1].get("timestamp") if rows else None),
        "apy_last": (_num(rows[-1].get("apy")) if rows else None),
        "apy_mean": (round(sum(apys) / len(apys), 4) if apys else None),
        "apy_min": (min(apys) if apys else None),
        "apy_max": (max(apys) if apys else None),
    }


def _emit_live(prices: dict[str, float], futures: dict[str, float] | None,
               label: str) -> dict:
    out = {}
    for sym in sorted(prices):
        f = (futures or {}).get(sym)
        if not (f and prices[sym]):
            continue
        basis_bp = (f / prices[sym] - 1.0) * 10000.0
        # Stale or delisted perp symbols (e.g. ANT, LIT, MATIC) show huge
        # basis vs the spot ticker. Keep them out of the headline set.
        if abs(basis_bp) > 500.0:
            continue
        out[sym] = {
            "spot": prices[sym],
            "perp": f,
            "basis_bp": round(basis_bp, 2),
            "venue": label,
        }
    return out


def _binance_premium(prem: list) -> dict[str, float]:
    out = {}
    for row in prem or []:
        sym = str(row.get("symbol", ""))
        if sym.endswith("USDT"):
            px = _num(row.get("markPrice")) or _num(row.get("indexPrice"))
            if px:
                out[sym[:-4]] = px
    return out


def _okx_swap(t: dict) -> dict[str, float]:
    rows = t.get("data") if isinstance(t, dict) else []
    if not rows:
        return {}
    inst = str(rows[0].get("instId", ""))
    px = _num(rows[0].get("last"))
    if not px:
        return {}
    return {inst.split("-")[0]: px}


def _bybit_tickers(t: dict, symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT")) -> dict[str, float]:
    rows = (t.get("result") or {}).get("list") or []
    out = {}
    for row in rows:
        sym = str(row.get("symbol", ""))
        if sym in symbols:
            px = _num(row.get("lastPrice"))
            if px:
                out[sym[:-4]] = px
    return out


def fetch_live_basis(get_json=_get_json) -> dict:
    """Fetch live basis snapshots. Each venue is independent; one failed call
    does not stop the others. Every failure is recorded in the output."""
    out = {"captured_at": datetime.now(timezone.utc).isoformat(), "venues": {}, "errors": {}}
    spot = {}
    try:
        for r in get_json(LIVE_ENDPOINTS["binance"]):
            s = str(r.get("symbol", ""))
            if s.endswith("USDT"):
                px = _num(r.get("price"))
                if px:
                    spot[s[:-4]] = px
    except Exception as exc:  # noqa: BLE001 - keep other venues alive
        out["errors"]["binance_spot"] = str(exc)
    if spot:
        try:
            prem = _binance_premium(get_json(LIVE_ENDPOINTS["binance_futures_premium"]))
            out["venues"]["binance"] = _emit_live(spot, prem, "binance-fapi-premiumIndex")
        except Exception as exc:  # noqa: BLE001
            out["errors"]["binance_futures"] = str(exc)
    try:
        by = _bybit_tickers(get_json(LIVE_ENDPOINTS["bybit"]))
        out["venues"]["bybit"] = _emit_live(spot, by, "bybit-linear")
    except Exception as exc:  # noqa: BLE001
        out["errors"]["bybit"] = str(exc)
    try:
        okx = _okx_swap(get_json(LIVE_ENDPOINTS["okx_btc_swap"]))
        out["venues"]["okx"] = _emit_live(spot, okx, "okx-swap")
    except Exception as exc:  # noqa: BLE001
        out["errors"]["okx"] = str(exc)
    return out


def fetch_defillama_yields(pool_ids=None, get_json=_get_json) -> dict:
    """Fetch DeFiLlama APY history for the selected pools."""
    pool_ids = list(pool_ids or DEFAULT_POOL_IDS)
    out = {"source": DEFILLAMA_POOLS, "pools": {}, "errors": {}}
    for pid in pool_ids:
        try:
            chart = get_json(DEFILLAMA_CHART.format(pool_id=pid))
            out["pools"][pid] = summarise_pool_chart(pid, chart)
        except Exception as exc:  # noqa: BLE001
            out["errors"][pid] = str(exc)
    return out


def build_snapshot(get_json=_get_json, pool_ids=None) -> dict:
    snap = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "DeFiLlama series is a supply/collateral APY proxy, not a signed borrow rate.",
        "defillama": fetch_defillama_yields(pool_ids, get_json=get_json),
        "live_basis": fetch_live_basis(get_json=get_json),
    }
    return snap


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=None, help="write JSON snapshot to this path")
    ap.add_argument("--dry-run", action="store_true", help="print JSON only, no file")
    args = ap.parse_args(argv)
    snap = build_snapshot()
    text = json.dumps(snap, indent=2, default=str)
    if args.out and not args.dry_run:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"wrote {p}")
    else:
        print(text)
    pools = snap["defillama"]["pools"]
    print(f"defillama_pools={len(pools)} "
          f"errors={len(snap['defillama']['errors'])} "
          f"live_venues={len(snap['live_basis']['venues'])} "
          f"live_errors={len(snap['live_basis']['errors'])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
