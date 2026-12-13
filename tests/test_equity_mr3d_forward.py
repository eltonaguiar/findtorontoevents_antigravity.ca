#!/usr/bin/env python3
"""Tests for tools/equity_mr3d_forward.py — the H-323 pre-registration harness.

These pin the three decisions the pre-registration turns on, so a later edit cannot quietly
move them:

1. the kill boundary is PF < 1.05 and nothing else;
2. an insufficient sample is INSUFFICIENT, never SURVIVE and never KILL;
3. the screen reads no bar dated after the as-of date (the look-ahead barrier);
4. the friction bridge reproduces the numbers printed in the doc.

Stdlib only — no network, no yfinance, no pandas.
"""
import json
import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools import equity_mr3d_forward as m


# ------------------------------------------------------------------ arithmetic
def test_profit_factor_basic():
    # wins 0.05+0.05=0.10, losses 0.05 -> PF 2.0
    assert m.profit_factor([0.05, 0.05, -0.05]) == pytest.approx(2.0)


def test_profit_factor_no_losses_is_inf_and_empty_is_nan():
    assert math.isinf(m.profit_factor([0.01, 0.02]))
    assert math.isnan(m.profit_factor([]))


def test_required_win_rate_matches_hand_calc():
    # PF = p*b/(1-p) -> p = 1.05/(1.05+0.63)
    assert m.required_win_rate(0.63, 1.05) == pytest.approx(0.625, abs=1e-9)
    # sanity: the exact doc figure at b=0.63 is 62.50%
    assert round(m.required_win_rate(0.63) * 100, 2) == 62.50


def test_net_payoff_reproduces_doc_figures():
    """The doc prints 64.03% (10bp RT) and 70.42% (52bp RT); recompute both."""
    b, mean_win = 0.63, 0.0250
    b10 = m.net_payoff(b, 10.0 / 10_000.0, mean_win)
    b52 = m.net_payoff(b, 52.0 / 10_000.0, mean_win)
    assert round(m.required_win_rate(b10) * 100, 2) == 64.03
    assert round(m.required_win_rate(b52) * 100, 2) == 70.42


def test_net_payoff_strictly_decreases_with_cost():
    b, w = 0.63, 0.025
    seq = [m.net_payoff(b, c / 10_000.0, w) for c in (0, 10, 25, 52, 100)]
    assert all(a > bb for a, bb in zip(seq, seq[1:]))


def test_trials_adjusted_bar():
    assert m.trials_adjusted_sharpe_bar(1) == pytest.approx(1.0)
    assert round(m.trials_adjusted_sharpe_bar(6), 3) == 1.388
    assert m.trials_adjusted_sharpe_bar(4) < m.trials_adjusted_sharpe_bar(8)
    with pytest.raises(ValueError):
        m.trials_adjusted_sharpe_bar(0)


def test_net_trade_return_charges_cost_once():
    # LONG +10% gross, 52bp cost -> 9.48%
    assert m.net_trade_return(100, 110, "LONG", 0.0052) == pytest.approx(0.0948, abs=1e-9)
    # SHORT +10% gross (entry 110 -> exit 100), same cost
    assert m.net_trade_return(110, 100, "SHORT", 0.0052) == pytest.approx(0.0948, abs=1e-9)
    with pytest.raises(ValueError):
        m.net_trade_return(100, 110, "SIDEWAYS", 0.0)


# ------------------------------------------------------------------ verdict
def _rows(n, win, entry=100.0, win_pct=0.02, loss_pct=0.02):
    out = []
    for i in range(n):
        exit_px = entry * (1 + win_pct) if i < win else entry * (1 - loss_pct)
        out.append({"entry_px": entry, "exit_px": exit_px, "side": "LONG",
                    "closed_at": "2027-01-05T00:00:00Z"})
    return out


def test_verdict_insufficient_below_min_n():
    v = m.verdict(_rows(10, 8), min_n=70)
    assert v["status"] == "INSUFFICIENT"
    assert "no verdict" in v["reason"]


def test_verdict_empty_ledger_is_insufficient_not_pass():
    assert m.verdict([], min_n=70)["status"] == "INSUFFICIENT"


def test_verdict_kill_when_pf_below_threshold():
    # 60 wins / 40 losses at 1:1 -> PF 1.5 gross, but huge cost crushes it
    v = m.verdict(_rows(100, 60, win_pct=0.005, loss_pct=0.02), cost_rt_bp=500.0)
    assert v["status"] == "KILL"
    assert v["pf"] < m.PF_KILL


def test_verdict_survive_is_explicitly_not_a_promotion():
    v = m.verdict(_rows(100, 70, win_pct=0.03, loss_pct=0.01), cost_rt_bp=10.0)
    assert v["status"] == "SURVIVE"
    assert "NOT a confirmation" in v["reason"]
    assert "promotion" in v["reason"].lower()


def test_verdict_never_returns_promote():
    for rows, cost in ((_rows(200, 190, 0.05, 0.001), 0.0), (_rows(200, 10), 0.0), ([], 0.0)):
        assert m.verdict(rows, cost_rt_bp=cost)["status"] in {"KILL", "SURVIVE", "INSUFFICIENT"}


def test_kill_boundary_is_exactly_105():
    """A PF of 1.05 must survive; a hair under must kill. Pins the comparator."""
    # construct net returns with known PF: wins 1.05 total per 1.0 loss
    net = [0.0105] * 100 + [-0.01] * 100
    assert m.profit_factor(net) == pytest.approx(1.05)
    rows = [{"entry_px": 100.0, "exit_px": 100.0 + r * 100, "side": "LONG",
             "closed_at": "2027-01-05T00:00:00Z"} for r in net]
    v = m.verdict(rows, cost_rt_bp=0.0, min_n=70)
    assert v["status"] == "SURVIVE"  # >= 1.05 survives

    net2 = [0.0104] * 100 + [-0.01] * 100
    rows2 = [{"entry_px": 100.0, "exit_px": 100.0 + r * 100, "side": "LONG",
              "closed_at": "2027-01-05T00:00:00Z"} for r in net2]
    assert m.verdict(rows2, cost_rt_bp=0.0, min_n=70)["status"] == "KILL"


# ------------------------------------------------------------------ look-ahead barrier
def _series(n_days=80, base=50.0, step=0.0, vol=1_000_000):
    dates = [f"2026-{1 + (i // 28):02d}-{1 + (i % 28):02d}" for i in range(n_days)]
    closes = [base + step * i for i in range(n_days)]
    return {"dates": dates, "close": closes, "volume": [vol] * n_days, "market_cap": 1e9}


def test_screen_reads_no_bar_after_as_of():
    """A future crash bar must not create an entry the as-of date did not have.

    A mutation check showed an earlier version of this test passed even with the barrier
    removed: the future bar was priced at $1.00, so the $5.00 price floor dropped it before
    the barrier ever mattered. The future bar here is held ABOVE every filter ($8.00, huge
    volume, huge dollar volume) so that ONLY the as-of slice can exclude it. Symbol BBB has no
    signal at as_of; if BBB appears, a future bar leaked.
    """
    as_of = "2026-03-24"
    # AAA: flat then a crash inside the window -> a legitimate signal at as_of
    aaa = _series(80, base=50.0)
    aaa["dates"] = [f"2026-{1 + (i // 28):02d}-{1 + (i % 28):02d}" for i in range(80)]
    aaa["close"] = [50.0] * 79 + [10.0]
    aaa["volume"] = [1_000_000] * 79 + [3_000_000]

    # BBB: flat through as_of, then a $8 crash AFTER it. The future price clears the $5 floor,
    # so only the barrier can keep BBB out.
    bbb = _series(80, base=50.0)
    bbb["dates"] = [f"2026-{1 + (i // 28):02d}-{1 + (i % 28):02d}" for i in range(80)]
    bbb["dates"] = bbb["dates"] + ["2026-12-31"]
    bbb["close"] = list(bbb["close"]) + [8.0]
    bbb["volume"] = list(bbb["volume"]) + [50_000_000]

    entries = m.screen({"AAA": aaa, "BBB": bbb}, as_of)
    syms = {e["symbol"] for e in entries}
    assert "AAA" in syms, "fixture failure: AAA must signal at as_of"
    assert "BBB" not in syms, "a bar dated after as_of leaked into the universe"


def test_screen_respects_market_cap_floor():
    payload = _series(80)
    payload["market_cap"] = 499_000_000  # just under $500M
    assert m.screen({"AAA": payload}, payload["dates"][-1]) == []


def test_screen_respects_dollar_volume_floor():
    payload = _series(80, base=5.0, vol=1_000)  # $5k/day, far under $20M
    assert m.screen({"AAA": payload}, payload["dates"][-1]) == []


def test_screen_blocks_earnings_inside_blackout():
    payload = _series(80)
    as_of = payload["dates"][-1]
    # force a signal to exist first
    payload["close"] = [50.0] * 79 + [10.0]
    payload["volume"] = [1_000_000] * 79 + [3_000_000]  # volume confirmation must also pass
    entries = m.screen({"AAA": payload}, as_of)
    assert entries, "fixture must produce a signal before the blackout test means anything"
    from datetime import date, timedelta
    ed = (date.fromisoformat(as_of) + timedelta(days=5)).isoformat()
    blocked = m.screen({"AAA": payload}, as_of, earnings_dates={"AAA": [ed]})
    assert blocked == []


def test_rolling_vwap_z_is_finite_and_has_no_nan():
    closes = [50 + (i % 5) for i in range(80)]
    vols = [1_000_000] * 80
    zs = m.rolling_vwap_z(closes, vols)
    assert zs
    assert all(math.isfinite(p["z"]) for p in zs)


def test_rolling_vwap_z_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        m.rolling_vwap_z([1, 2, 3], [1, 2])


# ------------------------------------------------------------------ diagnostics + frozen constants
def test_diagnostics_carries_all_three_repo_cost_constants():
    d = m.diagnostics()
    by = {r["cost_case"]: r["round_trip_bp"] for r in d["by_cost_case"]}
    assert by["optimistic_5bp_side"] == m.COST_RT_BP_OPTIMISTIC
    assert by["theory_26bp_side"] == m.COST_RT_BP_THEORY
    assert by["pod_25bp_side"] == m.COST_RT_BP_POD


def test_binding_cost_is_the_most_optimistic_one():
    """The kill must be unarguable: it is evaluated at the cheapest plausible cost."""
    assert m.BINDING_COST_RT_BP == min(
        m.COST_RT_BP_OPTIMISTIC, m.COST_RT_BP_THEORY, m.COST_RT_BP_POD
    )


def test_frozen_clock_constants():
    assert m.CLOCK_START == "2026-12-14"
    assert m.CLOCK_END == "2027-01-13"
    assert m.LAST_ENTRY_DATE <= m.CLOCK_END
    assert m.HOLD_DAYS == 3
    assert m.Z_ENTRY == -2.5
    assert m.PF_KILL == 1.05
    assert m.MIN_MARKET_CAP_USD == 500_000_000


# ------------------------------------------------------------------ CLI smoke
def test_cli_diagnostics_emits_json(capsys):
    assert m.main(["x", "--diagnostics"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hypothesis_id"] == "H-323"


def test_cli_verdict_without_ledger_is_insufficient(tmp_path, capsys):
    assert m.main(["x", "--verdict"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "INSUFFICIENT"


def test_cli_verdict_reads_ledger(tmp_path, capsys):
    p = tmp_path / "ledger.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in _rows(100, 70, win_pct=0.03, loss_pct=0.01)), encoding="utf-8")
    assert m.main(["x", "--verdict", "--ledger", str(p), "--cost-rt-bp", "10"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["n_closed"] == 100
    assert out["status"] == "SURVIVE"


def test_cli_screen_writes_entries_and_sha256(tmp_path, capsys):
    import json as _json
    bars = _series(80, base=50.0)
    bars["close"] = [50.0] * 79 + [10.0]
    bars["volume"] = [1_000_000] * 79 + [3_000_000]
    bpath = tmp_path / "bars.json"
    bpath.write_text(_json.dumps({"AAA": bars}), encoding="utf-8")
    out = tmp_path / "entries.json"

    rc = m.main(["x", "--screen", "--as-of", "2026-03-24",
                 "--bars", str(bpath), "--out", str(out)])
    assert rc == 0
    printed = _json.loads(capsys.readouterr().out)
    assert printed["n_entries"] == 1
    assert len(printed["sha256"]) == 64
    payload = _json.loads(out.read_text(encoding="utf-8"))
    assert payload["entries"][0]["symbol"] == "AAA"
    assert payload["rule_version"].startswith("H-323")


def test_cli_screen_refuses_to_overwrite(tmp_path, capsys):
    """A re-run must not replace Monday's universe with a post-hoc one."""
    import json as _json
    bars = _series(80)
    bpath = tmp_path / "bars.json"
    bpath.write_text(_json.dumps({"AAA": bars}), encoding="utf-8")
    out = tmp_path / "entries.json"
    out.write_text("{}", encoding="utf-8")
    rc = m.main(["x", "--screen", "--as-of", "2026-03-24",
                 "--bars", str(bpath), "--out", str(out)])
    assert rc == 4
    assert "refusing to overwrite" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "{}", "the existing file must be untouched"


def test_cli_screen_requires_all_three_args(capsys):
    assert m.main(["x", "--screen", "--as-of", "2026-03-24"]) == 2
    assert "--screen requires" in capsys.readouterr().err


# ------------------------------------------------------------------ fetch (yfinance stubbed)
def _install_fake_yfinance(monkeypatch, symbols, caps):
    """Install a minimal fake yfinance so the fetch path is tested without network."""
    import sys as _sys
    import types

    class _FakeFrame:
        def __init__(self, pairs, volumes):
            import pandas as _pd
            self._close = _pd.Series([v for _, v in pairs],
                                     index=_pd.to_datetime([d for d, _ in pairs]))
            self._vol = _pd.Series(volumes, index=self._close.index)
            self.columns = None

        def __getitem__(self, k):
            return self._close if k == "Close" else self._vol

    class _FakeDownloaded(dict):
        @property
        def columns(self):
            class _Lv(list):
                levels = ["ticker", "field"]
            return _Lv()

    class _FakeTicker:
        def __init__(self, sym):
            self.sym = sym
            self.fast_info = {"marketCap": caps.get(sym)}

    mod = types.ModuleType("yfinance")
    mod.Ticker = _FakeTicker

    def _download(tickers, **kw):
        out = _FakeDownloaded()
        from datetime import date as _d, timedelta as _td
        base = _d(2026, 9, 1)
        for t in tickers:
            closes = [((base + _td(days=i)).isoformat(), 50.0 + i) for i in range(60)]
            out[t] = _FakeFrame(closes, [1_000_000] * 60)
        return out

    mod.download = _download
    monkeypatch.setitem(_sys.modules, "yfinance", mod)
    return mod


def test_fetch_bars_builds_screen_shape(monkeypatch):
    _install_fake_yfinance(monkeypatch, ["AAA"], {"AAA": 2e9})
    bars = m.fetch_bars(["AAA"])
    assert "AAA" in bars
    assert len(bars["AAA"]["dates"]) == 60
    assert bars["AAA"]["market_cap"] == 2e9
    assert len(bars["AAA"]["close"]) == len(bars["AAA"]["volume"]) == len(bars["AAA"]["dates"])


def test_fetch_bars_survives_missing_cap(monkeypatch):
    """A symbol without a cap must come back with 0 (and then be filtered), not abort."""
    _install_fake_yfinance(monkeypatch, ["AAA"], {})
    bars = m.fetch_bars(["AAA"])
    assert bars["AAA"]["market_cap"] == 0.0
