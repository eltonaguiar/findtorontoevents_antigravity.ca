'''Offline tests for tools/fetch_defillama_collateral_yield.py (issue #2396).

Every test is deterministic: HTTP is mocked or replaced by a JSON fixture, so
nothing here touches the network. The behaviours pinned are the ones that
matter for Gate 4 honesty:

  * a normal daily DeFiLlama series parses to date/pool/project/symbol/apy rows;
  * dates before a pool first observation are DATA_UNAVAILABLE, never zeros,
    and gaps after it are not forward-filled either;
  * HTTP 429 (and 5xx) retries politely, other statuses do not;
  * empty or malformed payloads degrade to DATA_UNAVAILABLE without a crash.

Run: python -m pytest tests/test_fetch_defillama_collateral_yield.py -q
'''
from __future__ import annotations

import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import fetch_defillama_collateral_yield as F  # noqa: E402


class _Resp:
    status = 200
    headers = {}

    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body


def _fixture(tmp_path, pools, charts):
    path = tmp_path / 'fixture.json'
    path.write_text(json.dumps({'pools': pools, 'charts': charts}), encoding='utf-8')
    return path


def _pools_payload():
    return {'data': [
        {'pool': 'aave-usdt', 'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDT', 'tvlUsd': 100},
        {'pool': 'aave-usdc', 'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDC', 'tvlUsd': 200},
        {'pool': 'comp-usdt', 'project': 'compound-v3', 'chain': 'Ethereum', 'symbol': 'USDT', 'tvlUsd': 300},
        {'pool': 'comp-usdc', 'project': 'compound-v3', 'chain': 'Ethereum', 'symbol': 'USDC', 'tvlUsd': 400},
    ]}


def test_normal_daily_series_parsing():
    pool = {'pool_id': 'pid', 'project': 'aave-v3', 'symbol': 'USDT'}
    chart = {'data': [
        {'timestamp': '2023-02-13T23:00:00.000Z', 'apy': 2.5},
        {'timestamp': '2023-02-14T23:00:00.000Z', 'apy': 3.5, 'apyBase': 3.4},
    ]}
    rows, meta = F.normalize_pool(pool, chart, start_date='2023-02-13')
    assert [r['date'] for r in rows] == ['2023-02-13', '2023-02-14']
    assert [r['apy_pct'] for r in rows] == [2.5, 3.5]
    assert all(r['status'] == 'OK' for r in rows)
    assert set(rows[0]) == {'date', 'pool_id', 'project', 'symbol', 'apy_pct', 'status'}
    assert meta['first_observation'] == '2023-02-13'
    assert meta['last_observation'] == '2023-02-14'
    assert meta['n_observed'] == 2
    assert meta['n_unavailable'] == 0


def test_pre_2023_dates_are_data_unavailable_not_zero():
    pool = {'pool_id': 'pid', 'project': 'aave-v3', 'symbol': 'USDT'}
    chart = {'data': [
        {'timestamp': '2023-02-13T00:00:00Z', 'apy': 2.0},
        {'timestamp': '2023-02-15T00:00:00Z', 'apy': 4.0},
    ]}
    rows, _ = F.normalize_pool(pool, chart, start_date='2021-01-01')
    by_date = {r['date']: r for r in rows}

    # 2021-2022 plus 2023-01-01..2023-02-12: 773 explicit unavailable days.
    assert by_date['2021-01-01']['status'] == 'DATA_UNAVAILABLE'
    assert by_date['2022-12-31']['status'] == 'DATA_UNAVAILABLE'
    assert by_date['2023-02-12']['status'] == 'DATA_UNAVAILABLE'
    assert by_date['2023-02-13']['status'] == 'OK'
    # A gap after the first observation is unavailable too - never forward-filled.
    assert by_date['2023-02-14']['status'] == 'DATA_UNAVAILABLE'
    assert by_date['2023-02-15']['status'] == 'OK'

    unavailable = [r for r in rows if r['status'] == 'DATA_UNAVAILABLE']
    assert len(unavailable) == 774
    assert all(r['apy_pct'] is None for r in unavailable)
    assert not any(r['apy_pct'] == 0.0 for r in rows)
    assert [r['apy_pct'] for r in rows if r['status'] == 'OK'] == [2.0, 4.0]


def test_get_json_retries_on_429(monkeypatch):
    calls = []
    sleeps = []

    def fake_urlopen(req, timeout=30):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                req.full_url, 429, 'Too Many Requests', {'Retry-After': '1'}, None)
        return _Resp(json.dumps({'data': [1]}).encode())

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    monkeypatch.setattr(F, '_sleep', sleeps.append)

    assert F._get_json('https://example.test/x') == {'data': [1]}
    assert len(calls) == 2
    assert sleeps == [1.0]


def test_get_json_retries_5xx_then_gives_up(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=30):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 503, 'down', {}, None)

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    slept = []
    monkeypatch.setattr(F, '_sleep', slept.append)

    with pytest.raises(urllib.error.HTTPError):
        F._get_json('https://example.test/x', retries=2)
    assert len(calls) == 3  # first try + 2 retries
    assert slept == [1.0, 2.0]


def test_get_json_does_not_retry_404(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=30):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 404, 'Not Found', {}, None)

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    monkeypatch.setattr(F, '_sleep', lambda seconds: pytest.fail('must not retry 404'))

    with pytest.raises(urllib.error.HTTPError):
        F._get_json('https://example.test/x')
    assert len(calls) == 1


def test_parse_chart_skips_malformed_rows():
    chart = {'data': [
        'not-a-dict',
        {'timestamp': None, 'apy': 5.0},
        {'timestamp': '2023-02-13T00:00:00Z', 'apy': None, 'apyBase': None},
        {'timestamp': 'not-a-date', 'apy': 1.0},
        {'timestamp': '2023-02-13T00:00:00Z', 'apy': 'garbage'},
        {'timestamp': '2023-02-13T00:00:00Z', 'apy': 2.0},
        {'timestamp': '2023-02-14T00:00:00Z', 'apy': float('nan')},
        {'timestamp': '2023-02-15T00:00:00Z', 'apy': -1.0},
        {'timestamp': '2023-02-16T00:00:00Z', 'apyBase': 3.0},
    ]}
    assert F.parse_chart(chart) == {'2023-02-13': 2.0, '2023-02-16': 3.0}


def test_empty_payloads_degrade_to_data_unavailable():
    assert F.parse_chart({}) == {}
    assert F.parse_chart(None) == {}
    assert F.parse_chart({'data': []}) == {}
    assert F.parse_chart({'data': 'nope'}) == {}

    pool = {'pool_id': 'p', 'project': 'aave-v3', 'symbol': 'USDT'}
    rows, meta = F.normalize_pool(pool, {}, start_date='2021-01-01')
    assert rows == []
    assert meta['n_observed'] == 0

    out = F.build_output({'k': pool}, {})
    assert out['pools'][0]['status'] == 'DATA_UNAVAILABLE'
    assert out['records'] == []


def test_discover_pools_picks_largest_tvl():
    pools = {'data': [
        {'pool': 'small', 'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDT', 'tvlUsd': 10},
        {'pool': 'big', 'project': 'aave-v3', 'chain': 'Ethereum', 'symbol': 'USDT', 'tvlUsd': 99},
        {'pool': 'wrong-chain', 'project': 'aave-v3', 'chain': 'Polygon', 'symbol': 'USDT', 'tvlUsd': 1000},
    ]}
    found = F.discover_pools(pools)
    assert found[('aave-v3', 'USDT')]['pool_id'] == 'big'
    assert found[('aave-v3', 'USDC')]['pool_id'] == F.KNOWN_POOL_IDS[('aave-v3', 'USDC')]


def test_offline_fixture_write_never_hits_network(tmp_path, monkeypatch):
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda *args, **kwargs: pytest.fail('network used in offline mode'))

    fixture = _fixture(tmp_path, _pools_payload(), {
        'aave-usdt': {'data': [{'timestamp': '2023-02-13T00:00:00Z', 'apy': 2.5}]},
    })
    out_path = tmp_path / 'out' / 'defillama_collateral_yield.json'
    rc = F.main([
        '--offline-fixture', str(fixture),
        '--write', '--out', str(out_path),
        '--start-date', '2023-02-12',
    ])
    assert rc == 0
    payload = json.loads(out_path.read_text(encoding='utf-8'))
    assert payload['paper_only'] is True
    assert payload['schema'] == 'defillama_collateral_yield.v1'

    records = payload['records']
    assert records[0]['date'] == '2023-02-12'
    assert records[0]['status'] == 'DATA_UNAVAILABLE'
    assert records[0]['apy_pct'] is None
    assert records[1]['date'] == '2023-02-13'
    assert records[1]['status'] == 'OK'
    assert records[1]['apy_pct'] == 2.5
    by_symbol = {(p['project'], p['symbol']): p for p in payload['pools']}
    assert by_symbol[('aave-v3', 'USDT')]['pool_id'] == 'aave-usdt'
    assert by_symbol[('aave-v3', 'USDC')]['status'] == 'DATA_UNAVAILABLE'  # no chart in fixture
    assert 'aave-v3 USDT 2023-02-13' in payload['coverage_note']
    assert 'aave-v3 USDC DATA_UNAVAILABLE' in payload['coverage_note']


def test_coverage_note_reports_each_pool_first_observation():
    pools = {
        ('aave-v3', 'USDT'): {'pool_id': 'a', 'project': 'aave-v3', 'symbol': 'USDT'},
        ('compound-v3', 'USDC'): {'pool_id': 'c', 'project': 'compound-v3', 'symbol': 'USDC'},
    }
    charts = {
        'a': {'data': [{'timestamp': '2023-02-13T00:00:00Z', 'apy': 2.5}]},
        'c': {'data': [{'timestamp': '2022-10-06T00:00:00Z', 'apy': 3.0}]},
    }
    out = F.build_output(pools, charts, start_date='2022-10-01')
    assert 'aave-v3 USDT 2023-02-13' in out['coverage_note']
    assert 'compound-v3 USDC 2022-10-06' in out['coverage_note']
