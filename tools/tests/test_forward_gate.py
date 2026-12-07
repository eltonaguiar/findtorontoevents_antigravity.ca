"""Reproduction + proof of the forward-tracker gate deadlock and its fix.

Mirrors the gate logic in tools/etf_forward_tracker.py (L431 vs L439) and
tools/eq_forward_tracker.py (L398 vs L416): the regression gate compared the
FULL replay count to the frozen hub n, before filtering on forward_start.

Two separate defects are covered:

1. THE DEADLOCK. Gating on the full replay means the first post-forward_start
   trade raises the count above the frozen hub n, so the gate refuses to emit
   the very trade that is the forward evidence. Fixed by gating on the
   backtest slice (`entry_ts <= forward_start`).

2. THE SPLIT. Fixing (1) is easy to get half-right: once `bt` is the backtest
   slice, reusing `bt`'s last exit as the "data end" makes every forward trade
   look still-open, because a slice that stops at forward_start can never
   contain an exit after it. The closed/open split must use the last exit of
   the FULL replay, while the regression gate keeps using the slice's end.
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


def split_using_bt_end(trades):
    """A half-fix: gate the slice, then reuse the slice's last exit."""
    bt = [t for t in trades if t["entry_ts"] <= forward_start]
    replay_end_from_bt = sorted(t["exit_ts"] for t in bt)[-1]
    fwd = [t for t in trades if t["entry_ts"] > forward_start]
    closed = [t for t in fwd if t["exit_ts"] <= replay_end_from_bt]
    return len(closed), len(fwd) - len(closed)


def split_using_data_end(trades, data_end):
    """The fix: slice end for the gate, PANEL last bar for the split."""
    fwd = [t for t in trades if t["entry_ts"] > forward_start]
    closed = [t for t in fwd if t["exit_ts"] <= data_end]
    return len(closed), len(fwd) - len(closed)


new_trade = {"entry_ts": "2026-12-11", "exit_ts": "2026-12-17", "net_pct": 2.0}
with_forward = backtest + [new_trade]

print("no new signal      : old=%s new=%s" % (gate_old(backtest), gate_new(backtest)))
print("one forward trade  : old=%s new=%s" % (gate_old(with_forward), gate_new(with_forward)))

assert gate_old(backtest)[0] == "EMITTED"
assert gate_new(backtest)[0] == "EMITTED"
assert gate_old(with_forward)[0] == "REFUSED", "expected the bug: first forward trade refused"
assert gate_new(with_forward)[0] == "EMITTED", "fix must emit"
assert gate_new(with_forward)[1] == 1

# Defect 2: the half-fix emits the trade but never counts it as closed.
data_end = "2026-12-20"  # last bar available in the price panel
assert split_using_bt_end(with_forward) == (0, 1), "half-fix should leave the trade open"
assert split_using_data_end(with_forward, data_end) == (1, 0), "fix must realise the trade"

# A trade whose exit lies past the last bar is genuinely still open. This is why
# the split cannot derive its boundary from the trades themselves.
still_open = {"entry_ts": "2026-12-11", "exit_ts": "2027-01-15", "net_pct": 0.0}
assert split_using_data_end(backtest + [still_open], data_end) == (0, 1)

# And a panel that ends before forward_start_realised exits must not invent one.
assert split_using_data_end(with_forward, "2026-12-10") == (0, 1)

print(
    "PASS: old gate refuses the first forward trade; fixed gate emits exactly it; "
    "closed/open split uses the data end"
)
