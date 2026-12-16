#!/usr/bin/env python3
'''Keyless Gate 4 collateral/lending yield fetcher via DeFiLlama Yields API (issue #2396).

Fetches daily supply APY for stablecoin lending pools (Aave v3 and Compound v3
USDT/USDC on Ethereum), normalizes each day to
date,pool_id,project,symbol,apy_pct, and marks every date before a pool first
observation as DATA_UNAVAILABLE. Never forward-fills and never backfills zeros.

Paper-only research tool. Writes nothing unless --write is given; tests pass
--offline-fixture so they never touch the network.
'''
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / 'audit_dashboard' / 'data' / 'defillama_collateral_yield.json'
DEFILLAMA_POOLS = 'https://yields.llama.fi/pools'
DEFILLAMA_CHART = 'https://yields.llama.fi/chart/{pool_id}'
UA = {'User-Agent': 'findtorontoevents-defillama-collateral/1.0'}

TARGETS = (
    ('aave-v3', 'USDT'),
    ('aave-v3', 'USDC'),
    ('compound-v3', 'USDT'),
    ('compound-v3', 'USDC'),
)
KNOWN_POOL_IDS = {
    ('aave-v3', 'USDT'): 'f981a304-bb6c-45b8-b0c5-fd2f515ad23a',
    ('aave-v3', 'USDC'): 'aa70268e-4b52-42bf-a116-608b370f9501',
    ('compound-v3', 'USDT'): 'f4d5b566-e815-4ca2-bb07-7bcd8bc797f1',
    ('compound-v3', 'USDC'): '7da72d09-56ca-4ec5-a45f-59114353e487',
}

RETRY_STATUSES = (429, 500, 502, 503, 504)
_sleep = time.sleep


def _get_json(url, timeout=30, retries=3):
    '''GET JSON, retrying politely on 429/5xx (honors Retry-After).'''
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8', 'replace'))
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in RETRY_STATUSES or attempt >= retries:
                raise
            headers = getattr(exc, 'headers', None)
            retry_after = headers.get('Retry-After') if headers else None
            try:
                delay = float(retry_after) if retry_after else 2.0 ** attempt
            except (TypeError, ValueError):
                delay = 2.0 ** attempt
            _sleep(min(delay, 60.0))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt >= retries:
                raise
            _sleep(2.0 ** attempt)
    raise last  # pragma: no cover


def discover_pools(pools_payload):
    '''Pick the largest-TVL Ethereum pool per (project, symbol) target.'''
    rows = (pools_payload or {}).get('data') or []
    found = {}
    for project, symbol in TARGETS:
        matches = [
            p for p in rows
            if isinstance(p, dict)
            and p.get('project') == project
            and p.get('chain') == 'Ethereum'
            and str(p.get('symbol', '')).upper() == symbol
            and p.get('pool')
        ]
        if matches:
            best = max(matches, key=lambda p: float(p.get('tvlUsd') or 0.0))
            found[(project, symbol)] = {
                'pool_id': best['pool'],
                'project': project,
                'symbol': symbol,
                'chain': best.get('chain', 'Ethereum'),
                'tvl_usd': best.get('tvlUsd'),
            }
        elif (project, symbol) in KNOWN_POOL_IDS:
            found[(project, symbol)] = {
                'pool_id': KNOWN_POOL_IDS[(project, symbol)],
                'project': project,
                'symbol': symbol,
                'chain': 'Ethereum',
                'tvl_usd': None,
            }
    return found


def parse_chart(chart_payload):
    '''Return {YYYY-MM-DD: apy_pct}; malformed rows are skipped, never zeroed.'''
    raw = chart_payload.get('data') if isinstance(chart_payload, dict) else None
    by_day = {}
    for row in raw or []:
        if not isinstance(row, dict):
            continue
        ts = row.get('timestamp')
        apy = row.get('apy')
        if apy is None:
            apy = row.get('apyBase')
        if not ts or apy is None:
            continue
        try:
            day = str(ts)[:10]
            date.fromisoformat(day)
            val = float(apy)
        except (TypeError, ValueError):
            continue
        if val != val or val < 0.0 or val > 1000.0:  # NaN or implausible
            continue
        by_day[day] = round(val, 6)
    return by_day


def normalize_pool(pool, chart_payload, start_date='2021-01-01', end_date=None):
    '''Daily records for one pool; pre-observation dates are DATA_UNAVAILABLE.

    No forward-fill: gaps inside the observed span are also DATA_UNAVAILABLE.
    '''
    points = parse_chart(chart_payload)
    if not points:
        return [], {
            'first_observation': None,
            'last_observation': None,
            'n_observed': 0,
            'n_unavailable': 0,
        }
    first, last = min(points), max(points)
    stop = min(end_date, last) if end_date else last
    day = date.fromisoformat(start_date)
    stop_day = date.fromisoformat(stop)
    rows = []
    n_unavailable = 0
    while day <= stop_day:
        key = day.isoformat()
        apy = points.get(key)
        status = 'OK' if apy is not None else 'DATA_UNAVAILABLE'
        if apy is None:
            n_unavailable += 1
        rows.append({
            'date': key,
            'pool_id': pool['pool_id'],
            'project': pool['project'],
            'symbol': pool['symbol'],
            'apy_pct': apy,
            'status': status,
        })
        day += timedelta(days=1)
    return rows, {
        'first_observation': first,
        'last_observation': last,
        'n_observed': len(points),
        'n_unavailable': n_unavailable,
    }


def build_output(pools, charts, start_date='2021-01-01', end_date=None, generated_at=None):
    records = []
    pool_meta = []
    for key in sorted(pools):
        pool = pools[key]
        rows, meta = normalize_pool(pool, charts.get(pool['pool_id']), start_date, end_date)
        records.extend(rows)
        entry = dict(pool)
        entry.update(meta)
        entry['status'] = 'OK' if meta['n_observed'] else 'DATA_UNAVAILABLE'
        pool_meta.append(entry)
    observed = '; '.join(
        '%s %s %s' % (e['project'], e['symbol'], e['first_observation'] or 'DATA_UNAVAILABLE')
        for e in pool_meta
    )
    return {
        'schema': 'defillama_collateral_yield.v1',
        'issue': 2396,
        'gate': 'gate4_collateral_yield',
        'paper_only': True,
        'generated_at': generated_at or datetime.now(timezone.utc).isoformat(),
        'source': {'pools': DEFILLAMA_POOLS, 'chart': DEFILLAMA_CHART},
        'requested_window': {'start': start_date, 'end': end_date},
        'coverage_note': (
            'Per-pool DeFiLlama first observations: %s. Every requested date before a '
            'pool first observation (or inside a gap) is DATA_UNAVAILABLE, never zero '
            'or forward-filled.' % observed
        ),
        'pools': pool_meta,
        'records': records,
    }


def fetch_live(timeout=30, retries=3):
    pools_payload = None
    try:
        pools_payload = _get_json(DEFILLAMA_POOLS, timeout=timeout, retries=retries)
    except Exception as exc:  # noqa: BLE001 - known fallback IDs still usable
        print('WARN pools fetch failed: %s' % exc, file=sys.stderr)
    pools = discover_pools(pools_payload)
    charts = {}
    for key in sorted(pools):
        pool_id = pools[key]['pool_id']
        try:
            charts[pool_id] = _get_json(
                DEFILLAMA_CHART.format(pool_id=pool_id), timeout=timeout, retries=retries)
        except Exception as exc:  # noqa: BLE001 - one pool must not kill the rest
            print('WARN chart %s failed: %s' % (pool_id, exc), file=sys.stderr)
    return pools, charts


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='Fetch keyless DeFiLlama Gate 4 collateral yield (paper only).')
    ap.add_argument('--write', action='store_true',
                    help='write normalized JSON (default: dry-run summary)')
    ap.add_argument('--out', default=str(DEFAULT_OUT), help='output JSON path')
    ap.add_argument('--offline-fixture', default=None,
                    help='JSON fixture with pools/charts; never touches the network')
    ap.add_argument('--start-date', default='2021-01-01',
                    help='first requested date (Gate 4 window starts 2021-01-01)')
    ap.add_argument('--end-date', default=None, help='last requested date (default: last observation)')
    ap.add_argument('--timeout', type=int, default=30)
    ap.add_argument('--retries', type=int, default=3)
    args = ap.parse_args(argv)

    if args.offline_fixture:
        fixture = json.loads(Path(args.offline_fixture).read_text(encoding='utf-8'))
        pools = discover_pools(fixture.get('pools'))
        charts = fixture.get('charts') or {}
    else:
        pools, charts = fetch_live(timeout=args.timeout, retries=args.retries)

    out = build_output(pools, charts, start_date=args.start_date, end_date=args.end_date)
    records = out['records']
    n_ok = sum(1 for r in records if r['status'] == 'OK')
    n_un = len(records) - n_ok
    if args.write:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, indent=2) + chr(10), encoding='utf-8')
        print('wrote %s (%d records: %d OK, %d DATA_UNAVAILABLE)' % (path, len(records), n_ok, n_un))
    else:
        print('dry-run: %d records (%d OK, %d DATA_UNAVAILABLE); pass --write to save' % (len(records), n_ok, n_un))
    for entry in out['pools']:
        print('  %s %s %s first=%s last=%s observed=%d unavailable=%d' % (
            entry['project'], entry['symbol'], entry['pool_id'],
            entry['first_observation'], entry['last_observation'],
            entry['n_observed'], entry['n_unavailable']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
