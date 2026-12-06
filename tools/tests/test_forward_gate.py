"""Reproduction + proof of the forward-tracker gate deadlock and its fix.

Mirrors the gate logic in tools/etf_forward_tracker.py (L431 vs L439) and
tools/eq_forward_tracker.py (L398 vs L416): the regression gate compares the
FULL replay count to the frozen hub n, before filtering on forward_start.
"""
hub_n = 273
forward_start = "2026-12-06"
backtest = [{"entry_ts": "2020-01-01", "exit_ts": "2020-01-20", "net_pct": 0.5} for _ in range(hub_n)]

def gate_old(trades):
    """Current logic: gate on the full replay, filter afterwards."""
    n_ok = len(trades) == hub_n
    if not n_ok:
        return "REFUSED", 0
    fwd = [t for t in trades if t["entry_ts"] > forward_start]
    return "EMITTED", len(fwd)

def gate_new(trades):
    """Fix: gate on the backtest slice, then take entries after forward_start."""
    bt = [t for t in trades if t["entry_ts"] <= forward_start]
    n_ok = len(bt) == hub_n
    if not n_ok:
        return "REFUSED", 0
    fwd = [t for t in trades if t["entry_ts"] > forward_start]
    return "EMITTED", len(fwd)

new_trade = {"entry_ts": "2026-12-11", "exit_ts": "2026-12-17", "net_pct": 2.0}
with_forward = backtest + [new_trade]

print("no new signal      : old=%s new=%s" % (gate_old(backtest), gate_new(backtest)))
print("one forward trade  : old=%s new=%s" % (gate_old(with_forward), gate_new(with_forward)))

assert gate_old(backtest)[0] == "EMITTED"
assert gate_new(backtest)[0] == "EMITTED"
assert gate_old(with_forward)[0] == "REFUSED", "expected the bug: first forward trade refused"
assert gate_new(with_forward)[0] == "EMITTED", "fix must emit"
assert gate_new(with_forward)[1] == 1
print("PASS: old gate refuses the first forward trade; fixed gate emits exactly it")
