"""Offline tests for tools/crypto_basis_gate_qa.py (#2396). No network."""  
import io 
import zipfile 
 
from tools.crypto_basis_gate_qa import ( 
    _parse_funding, 
    _parse_klines, 
    _pct, 
    _sharpe, 
    _dsr, 
    gate2, 
) 
 
MINUTE_MS = 60_000 
 
def _klines(ts_list, close=100.0): 
    return {ts: {'open_time': ts, 'close': close} for ts in ts_list} 
 
def _series(ts_list, mark_close=100.0): 
    return { 
        'spot': _klines(ts_list), 
        'perp': _klines(ts_list), 
        'mark': _klines(ts_list, mark_close), 
    } 
 
def test_read_zip_csv_roundtrip(): 
    buf = io.BytesIO() 
    with zipfile.ZipFile(buf, 'w') as z: 
        z.writestr('data.csv', 'a,b\n1,2\n') 
    from tools.crypto_basis_gate_qa import _read_zip_csv 
    assert _read_zip_csv(buf.getvalue()) == [['a', 'b'], ['1', '2']] 

def test_parse_klines_skips_header_and_bad_rows(): 
    rows = [ 
        ['open_time', 'open', 'high', 'low', 'close', 'volume'], 
        ['1000', '1', '2', '0.5', '1.5', '10'], 
        ['bad', '1', '2', '0.5', '1.5', '10'], 
        ['2000', '1', '2', '0.5', '1.7', '11'], 
    ] 
    out = _parse_klines(rows) 
    assert set(out) == {1000, 2000} 
    assert out[2000]['close'] == 1.7 
 
def test_parse_funding_dedupes_and_sorts(): 
    rows = [ 
        ['calc_time', 'funding_interval_hours', 'last_funding_rate'], 
        ['2000', '8', '0.0002'], 
        ['1000', '8', '0.0001'], 
        ['2000', '8', '0.0002'], 
    ] 
    out = _parse_funding(rows) 
    assert [r['funding_time'] for r in out] == [1000, 2000] 

def test_gate2_passes_on_complete_grid_and_flags_divergence(): 
    ts = list(range(0, 60 * MINUTE_MS, MINUTE_MS)) 
    ok = gate2({('BTCUSDT', '2024-01'): _series(ts)}) 
    assert ok['pass'] is True 
    assert ok['series'][0]['coverage_intersection_pct'] == 100.0 
    flagged = gate2({('BTCUSDT', '2024-01'): _series(ts, mark_close=101.0)}) 
    row = flagged['series'][0] 
    assert row['pass_alignment_join'] is True 
    assert row['pass_mark_divergence_lt_0_5pct'] is False 
    assert row['flag_gt_0_5pct_misaligned_rows'] == 60 
 
def test_gate2_fails_when_mark_series_missing(): 
    ts = list(range(0, 60 * MINUTE_MS, MINUTE_MS)) 
    data = _series(ts) 
    data['mark'] = {} 
    assert gate2({('BTCUSDT', '2024-01'): data})['pass'] is False 
 
def test_helpers(): 
    assert _pct(0, 0) == 0.0 
    assert _pct(1, 4) == 25.0 
    assert _sharpe([1.0, 1.0, 1.0]) == 0.0 
    assert _dsr(2.0, n=50, n_trials=100) <= _dsr(2.0, n=50, n_trials=10) 

