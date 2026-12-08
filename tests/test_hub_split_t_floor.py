#!/usr/bin/env python3
"""Acceptance cases for the fixed IS/OOS split in tools/strategy_hub.py.

The defect these pin: `row_split()` published a trade-level t for any half with
>=2 marks and read only `entry_ts`. T-ETF-01 rendered `oos.t = -17.89` on n=2
(the two marks agree to four decimals) while the same row withheld `t_iid` on
that sample; a ledger stamped `entry_date`/`entry_utc` fell entirely into one
half, so its out-of-sample t was computed over in-sample trades.

Cases
  A floor        -- a half below 30 trades publishes no t in the payload and
                    says why; the cell prints "t withheld"
  B boundary     -- 30 trades keeps its t
  C date family  -- entry_date/entry_utc ledgers split on their real days
  D no-IS branch -- an all-post-2019 ledger still withholds a small OOS t and
                    discloses it in the title
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import strategy_hub as H  # noqa: E402


def _trade(day, net, key="entry_ts"):
    return {key: day, "exit_ts": day, "net_pct": net}


def test_two_mark_split_withholds_its_t():
    """A: T-ETF-01's case - n=2 must not publish a trade-level t."""
    cell, det = H.row_split([_trade("2026-12-03", -0.3211),
                             _trade("2026-12-03", -0.2871)])
    assert det["oos"]["n"] == 2, det
    assert det["oos"]["t"] is None, det
    assert "n=2" in det["oos"]["t_suppressed"], det
    assert "no earlier history" in cell, cell
    assert "a trade-level t is withheld" in cell, cell


def test_split_keeps_t_at_the_floor():
    """B: 30 trades on 30 dates keeps the t; 29 withholds it."""
    trades = [_trade("2026-01-%02d" % (d + 1), (d % 7) - 2.0) for d in range(30)]
    _cell, det = H.row_split(trades)
    assert det["oos"]["n"] == 30 and det["oos"]["t"] is not None, det
    _cell, det = H.row_split(trades[:-1])
    assert det["oos"]["n"] == 29 and det["oos"]["t"] is None, det
    assert "t_suppressed" in det["oos"], det


def test_split_reads_the_entry_date_family():
    """C: a date-stamped ledger is not dumped into one half."""
    trades = [_trade("2018-06-0%d" % d, 1.0 + d / 10.0, key="entry_date")
              for d in (1, 2)] + \
             [_trade("2020-06-0%d" % d, 2.0 + d / 10.0, key="entry_utc")
              for d in (1, 2)]
    _cell, det = H.row_split(trades)
    assert det["is"]["n"] == 2, det
    assert det["oos"]["n"] == 2, det
    cell, _det = H.row_split(trades)
    assert "IS +1.15" in cell and "OOS +2.15" in cell, cell


def test_all_post_2019_ledger_withholds_a_small_oos_t():
    """D: the no-IS branch has no t to print, but still says it was withheld."""
    cell, det = H.row_split([_trade("2026-12-03", -0.3211),
                             _trade("2026-12-03", -0.2871)])
    assert det["is"] == {"n": 0, "mean": None, "t": None}, det
    assert "t withheld" not in cell          # nothing to print in this branch
    assert "is withheld" in cell             # but the title discloses the floor


def main():
    cases = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    failed = 0
    for name, fn in cases:
        try:
            fn()
        except AssertionError as exc:
            failed += 1
            print("FAIL %-52s %s" % (name, exc))
        except Exception as exc:                      # noqa: BLE001
            failed += 1
            print("ERR  %-52s %s: %s" % (name, type(exc).__name__, exc))
        else:
            print("ok   %s" % name)
    print("\n%d/%d passed" % (len(cases) - failed, len(cases)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
