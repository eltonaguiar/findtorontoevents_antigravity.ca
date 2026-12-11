"""Tests for the historical-constituent source and the membership PIT universe.

All offline: fixtures are written to tmp_path and the network paths are never
touched. The point of these tests is that the membership universe actually
differs from "whatever still trades" - a delisted member must be ranked while it
was a member, and must drop out once its price history ends.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import index_constituents as ic  # noqa: E402
from tools import pit_universe_check as pit  # noqa: E402


def _weeks(start, n):
    d = dt.date.fromisoformat(start)
    return [d + dt.timedelta(days=7 * i) for i in range(n)]


def _series(dates, closes, opens=None):
    opens = opens or closes
    return {"dates": list(dates), "close": list(closes), "open": list(opens)}


@pytest.fixture()
def cache(tmp_path, monkeypatch):
    """Point the module at a fixture cache instead of data/cache."""
    comp = tmp_path / "components.csv"
    comp.write_text(
        'date,tickers\n'
        '2020-01-02,"AAA,BBB"\n'
        '2020-03-02,"BBB,CCC"\n'
        '2020-06-01,"CCC"\n'
    )
    se = tmp_path / "ticker_start_end.csv"
    se.write_text(
        "ticker,start_date,end_date\n"
        "AAA,2020-01-02,2020-03-02\n"
        "BBB,2020-01-02,\n"
        "CCC,2020-03-02,\n"
    )
    man = tmp_path / "price_manifest.json"
    man.write_text(json.dumps({"AAA": {"status": "OK"}, "BBB": {"status": "OK"},
                               "CCC": {"status": "FAILED"}}))
    monkeypatch.setattr(ic, "COMPONENTS", str(comp))
    monkeypatch.setattr(ic, "START_END", str(se))
    monkeypatch.setattr(ic, "MANIFEST", str(man))
    monkeypatch.setattr(ic, "PRICES", str(tmp_path / "prices"))
    return tmp_path


def test_members_on_uses_last_snapshot_on_or_before(cache):
    snaps = ic.load_components()
    assert ic.members_on("2020-01-02", snaps) == {"AAA", "BBB"}
    assert ic.members_on("2020-02-29", snaps) == {"AAA", "BBB"}   # carried forward
    assert ic.members_on("2020-03-02", snaps) == {"BBB", "CCC"}   # boundary is inclusive
    assert ic.members_on("2020-12-31", snaps) == {"CCC"}


def test_members_on_before_first_snapshot_is_empty(cache):
    snaps = ic.load_components()
    assert ic.members_on("1999-12-31", snaps) == frozenset()


def test_intervals_read_start_and_open_end(cache):
    iv = ic.intervals()
    assert iv["AAA"] == (dt.date(2020, 1, 2), dt.date(2020, 3, 2))
    assert iv["BBB"][1] is None


def test_yahoo_symbol_and_safe_name_for_class_shares():
    assert ic.yahoo_symbol("BF.B") == "BF-B"
    assert ic.safe_name("bf.b") == "BF.B"
    assert ic.price_path("BF.B").endswith("BF.B_1d.csv")


def test_load_prices_rejects_undated_cache_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "PRICES", str(tmp_path))
    # yfinance's index was not named Date for one fetch round: the CSV had no
    # dates at all and must never be counted as priced history.
    (tmp_path / "AAA_1d.csv").write_text(
        "Adj Close,Close,High,Low,Open,Volume\n1,1,1,1,1,100\n")
    assert ic.load_prices("AAA") is None
    assert ic.file_has_dates("AAA") is False
    (tmp_path / "AAA_1d.csv").write_text(
        "Date,Open,High,Low,Close,Volume\n2020-01-02,1,2,0.5,1.5,100\n")
    bars = ic.load_prices("AAA")
    assert bars and bars[0][0] == dt.date(2020, 1, 2) and bars[0][2] == 1.5
    assert ic.file_has_dates("AAA") is True


def test_coverage_counts_only_priced_members(cache):
    rows = ic.coverage()
    assert [(str(d), total, priced) for d, total, priced, _pct in rows] == [
        ("2020-01-02", 2, 2), ("2020-03-02", 2, 1), ("2020-06-01", 1, 0)]


def test_month_ends_picks_last_trading_day_of_each_month():
    dates = _weeks("2020-01-03", 12)          # Jan 3 .. Mar 20, weekly
    ends = pit.month_ends(dates)
    assert [str(d) for d in ends] == ["2020-01-31", "2020-02-28", "2020-03-20"]


def test_membership_trades_only_ranks_members_in_force():
    dates = _weeks("2020-01-03", 26)          # Jan .. Jun, weekly
    frames = {
        "AAA": _series(dates, [10 + i for i in range(26)]),
        "BBB": _series(dates, [30 + i for i in range(26)]),
        "CCC": _series(dates, [50 + i * 0.1 for i in range(26)]),
        "OUT": _series(dates, [100 + i for i in range(26)]),   # never a member
    }
    snaps = [(dt.date(2020, 1, 31), frozenset({"AAA", "BBB"})),
             (dt.date(2020, 4, 30), frozenset({"BBB", "CCC"}))]
    trades, cov = pit.membership_trades(frames, snaps, lookback=2, top_k=1, hold=2)
    assert trades, "membership universe produced no trades"
    assert {t["symbol"] for t in trades} == {"AAA", "BBB"}
    assert "OUT" not in {t["symbol"] for t in trades}, "non-members must never be ranked"
    # The universe is fixed by the month-end SIGNAL date, not the entry date:
    # before the 2020-04-30 snapshot AAA is the stronger member, after it AAA is out.
    assert {t["symbol"] for t in trades if t["signal_ts"] <= "2020-04-30"} == {"AAA"}
    assert {t["symbol"] for t in trades if t["signal_ts"] > "2020-04-30"} == {"BBB"}
    assert all(t["entry_ts"] > t["signal_ts"] for t in trades)
    assert all(abs(t["net_pct"] - (t["gross_pct"] - 10.0 / 100.0)) < 1e-9 for t in trades)
    # coverage is reported per month-end, not inferred
    assert cov and all(total >= priced for _d, total, priced in cov)


def test_delisted_member_drops_out_once_prices_end():
    dates = _weeks("2020-01-03", 26)
    frames = {
        "GONE": _series(dates[:6], [10 + i for i in range(6)]),   # last bar 2020-02-07
        "ALIVE": _series(dates, [30 + i for i in range(26)]),
    }
    snaps = [(dt.date(2020, 1, 31), frozenset({"GONE", "ALIVE"}))]
    trades, _cov = pit.membership_trades(frames, snaps, lookback=2, top_k=1, hold=1)
    early = [t for t in trades if t["symbol"] == "GONE"]
    assert early, "delisted member must be ranked while it still traded"
    assert max(t["signal_ts"] for t in early) <= "2020-02-07"
    late = [t for t in trades if t["entry_ts"] >= "2020-03-01" and t["symbol"] == "GONE"]
    assert late == [], "a member with no prices after its last bar must not be traded"


def test_coverage_summary_measures_the_hole(cache):
    snaps = ic.load_components()
    cov = [(dt.date(2020, 1, 31), 2, 2),
           (dt.date(2020, 2, 28), 2, 1),
           (dt.date(2020, 3, 31), 2, 0)]
    out = pit.coverage_summary(cov, snaps)
    assert out["months"] == 3
    assert out["median_priced_pct"] == 50.0
    assert out["min_priced_pct"] == 0.0
    # AAA left the index and has an OK price, CCC is still a member: only the
    # gone-and-unpriced names count as delisting bias.
    assert out["delisted_missing"] == 0


class _FakeResponse:
    def __init__(self, body):
        self._body = body.encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_keyed_quota_reported_as_200_is_not_a_data_verdict(cache, monkeypatch):
    """Tiingo signals the hourly allocation as HTTP 200 + a text body.

    The first keyed run parsed that as "no bars" and wrote 141 tickers into the
    manifest as FAILED when they had simply never been asked. An error body must
    raise BudgetExhausted, and the batch must stop without recording the ticker.
    """
    import urllib.request

    quota = ("Error: You have run over your hourly request allocation. Please "
             "upgrade at https://api.tiingo.com/pricing")
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **k: _FakeResponse(quota))
    with pytest.raises(ic.BudgetExhausted):
        ic._tiingo_rows("AAA", dt.date(2019, 1, 1), dt.date(2020, 1, 1), "tok")

    rec = ic.fetch_one_keyed("AAA", token="tok", retries=0)
    assert rec["status"] == "BUDGET"
    assert not os.path.exists(ic.price_path("AAA")), "a quota refusal is not a price file"
    assert ic.load_manifest()["AAA"]["status"] == "OK", \
        "a budget refusal must not overwrite an existing record"


def test_empty_csv_is_no_bars_and_falls_back_to_the_rename(cache, monkeypatch):
    """`[]` is a real "no data" answer, and it must reach the rename fallback.

    The symbol table says ABC is COR after a 2023 ticker change, so a missing ABC
    series is priced from COR while staying filed under ABC (that is the ticker the
    membership snapshots reference).
    """
    import urllib.request
    csv_body = ("date,close,high,low,open,volume,adjClose,adjHigh,adjLow,adjOpen,adjVolume,divCash,splitFac\n"
                "2020-02-03,20,21,19,20,100,20,21,19,20,100,0,1\n")
    import types
    import json as _json
    real = ic.RENAMES
    renames = os.path.join(os.path.dirname(real), "_test_renames.json")
    with open(renames, "w") as fh:
        _json.dump({"renames": [{"from": "AAA", "to": "ZZZ", "same_entity": True}]}, fh)
    monkeypatch.setattr(ic, "RENAMES", renames)
    seen = []

    def fake(url, *a, **k):
        u = getattr(url, "full_url", url)
        seen.append(u)
        return _FakeResponse("[]" if "/AAA/" in u else csv_body)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    try:
        rec = ic.fetch_one_keyed("AAA", token="tok", retries=1)
    finally:
        os.remove(renames)
        monkeypatch.setattr(ic, "RENAMES", real)
    assert any("/AAA/" in u for u in seen) and any("/ZZZ/" in u for u in seen)
    assert rec["status"] == "OK" and rec.get("mapped_to") == "ZZZ"
    assert os.path.exists(ic.price_path("AAA")) and not os.path.exists(ic.price_path("ZZZ")), \
        "the series is filed under the historical ticker the snapshots use"


def test_alias_is_asked_instead_of_the_colliding_symbol(cache, monkeypatch):
    """A bare ticker that resolves to a foreign listing must be asked by alias.

    Tiingo has no exchange disambiguation on the daily endpoint: `BK` is Canadian
    Banc Corp (TSX) and `MMC` is an ASX shell, so both answered with no bars and
    the manifest filed the two heaviest unpriced names as FAILED - a delisting
    verdict for companies that never stopped trading. The alias names the US line
    and no rename cutoff applies (it is the same series, filed differently).
    """
    import urllib.request
    import json as _json
    real = ic.TIINGO_ALIASES
    alias_path = os.path.join(os.path.dirname(real), "_test_aliases.json")
    with open(alias_path, "w") as fh:
        _json.dump({"aliases": [{"symbol": "AAA", "tiingo": "ZZZA", "verified": "test"}]}, fh)
    monkeypatch.setattr(ic, "TIINGO_ALIASES", alias_path)
    csv_body = ("date,close,high,low,open,volume,adjClose,adjHigh,adjLow,adjOpen,adjVolume,divCash,splitFac\n"
                "2020-02-03,20,21,19,20,100,20,21,19,20,100,0,1\n")
    seen = []

    def fake(url, *a, **k):
        u = getattr(url, "full_url", url)
        seen.append(u)
        return _FakeResponse("[]" if "/AAA/" in u else csv_body)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    try:
        rec = ic.fetch_one_keyed("AAA", token="tok", retries=0)
    finally:
        os.remove(alias_path)
        monkeypatch.setattr(ic, "TIINGO_ALIASES", real)
    assert not any("/AAA/" in u for u in seen), \
        "the colliding symbol must not be asked at all"
    assert any("/ZZZA/" in u for u in seen)
    assert rec["status"] == "OK" and rec.get("mapped_to") == "ZZZA" and rec.get("alias") is True
    assert os.path.exists(ic.price_path("AAA")) and not os.path.exists(ic.price_path("ZZZA"))


def test_missing_key_is_a_config_fault_not_a_data_verdict(cache, monkeypatch):
    monkeypatch.delenv("TIINGO_API_KEY", raising=False)
    rec = ic.fetch_one_keyed("AAA", token=None, retries=0)
    assert rec["status"] == "NOKEY"
    assert "TIINGO_API_KEY" in rec["reason"]
    assert not os.path.exists(ic.price_path("AAA"))


def test_keyed_prices_are_clipped_to_the_membership_window(cache, monkeypatch):
    """A recycled ticker must not import the earlier listing's bars."""
    csv_body = "date,close,high,low,open,volume,adjClose,adjHigh,adjLow,adjOpen,adjVolume,divCash,splitFac\n" \
               "2016-05-02,10,11,9,10,100,10,11,9,10,100,0,1\n" \
               "2020-02-03,20,21,19,20,100,20,21,19,20,100,0,1\n" \
               "2020-03-02,30,31,29,30,100,30,31,29,30,100,0,1\n"
    import urllib.request
    seen = {}

    def fake(url, *a, **k):
        seen["url"] = getattr(url, "full_url", url)
        return _FakeResponse(csv_body)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    rec = ic.fetch_one_keyed("AAA", token="tok", retries=0)
    assert rec["status"] == "OK" and rec["rows"] == 2
    # AAA was a member only from 2020-01-02; the window starts one lookback before.
    assert rec["window"][0] == "2018-11-28" and rec["window"][1] == "2020-03-02"
    assert "startDate=2018-11-28" in seen["url"] and "endDate=2020-03-02" in seen["url"]
    bars = ic.load_prices("AAA")
    assert [str(b[0]) for b in bars] == ["2020-02-03", "2020-03-02"]


def test_shipped_alias_table_is_well_formed():
    """The alias file is hand-curated: a self-mapping or a missing target is a bug."""
    import json as _json
    with open(ic.TIINGO_ALIASES) as fh:
        doc = _json.load(fh)
    rows = doc["aliases"]
    assert rows, "the collision table is not empty - BK/MMC/GPS were verified"
    for rec in rows:
        assert rec["symbol"] != rec["tiingo"], rec
        assert rec["symbol"] and rec["tiingo"] and rec["verified"], rec
    aliases = ic.load_tiingo_aliases()
    assert aliases == {r["symbol"]: r["tiingo"] for r in rows}
    # A rename must not also be an alias: two mechanisms citing one ticker means
    # one of them has the wrong cutoff semantics.
    assert not (set(aliases) & set(ic.load_renames())), \
        "aliases and same-entity renames overlap: %s" % sorted(set(aliases) & set(ic.load_renames()))


def test_gate_verdict_requires_positive_mean_and_clustered_t():
    holds = {"n": 30, "mean_net_pct": 1.0, "t_clustered": 3.0}
    weak = {"n": 30, "mean_net_pct": 1.0, "t_clustered": 2.0}
    negative = {"n": 30, "mean_net_pct": -0.1, "t_clustered": 5.0}
    empty = {"n": 0, "mean_net_pct": None, "t_clustered": None}
    assert pit.gate_verdict(holds) == "HOLDS_ON_PIT_UNIVERSE"
    assert pit.gate_verdict(weak) == "UNIVERSE_DEPENDENT"
    assert pit.gate_verdict(negative) == "UNIVERSE_DEPENDENT"
    assert pit.gate_verdict(empty) == "CANNOT_MEASURE"


def test_stale_failed_only_counts_verdicts_issued_before_the_keyed_source():
    """A FAILED record with no `source` is a yfinance-era guess, not a data fact.

    BK, MMC, GPS and TMK were all filed "no rows (likely delisted)" by the retired
    fetcher and all four priced once the keyed source was asked, so the absence of
    a `source` field is what separates a stale verdict from an answer.
    """
    man = {
        "AAA": {"status": "OK", "source": "tiingo"},
        "BBB": {"status": "FAILED", "reason": "no rows (likely delisted)"},
        "CCC": {"status": "FAILED", "source": "tiingo",
                "reason": "no bars served for this symbol"},
        "DDD": {"status": "PENDING"},
        "EEE": {"status": "FAILED", "reason": "no rows (likely delisted)"},
    }
    assert ic.stale_failed(man) == ["BBB", "EEE"]


def test_stale_failed_ranked_keeps_the_largest_blocks_first(monkeypatch):
    man = {t: {"status": "FAILED", "reason": "no rows (likely delisted)"}
           for t in ("BIG", "SMALL", "OTHER")}
    monkeypatch.setattr(ic, "unpriced_ranked",
                        lambda snapshots=None, manifest=None: [("BIG", 350),
                                                               ("SMALL", 4)])
    # Ranked names first (weight order), then the rest alphabetically - a name
    # that is still an index member must not fall out of the requeue.
    assert ic.stale_failed_ranked(manifest=man) == ["BIG", "SMALL", "OTHER"]
    assert ic.stale_failed_ranked(2, manifest=man) == ["BIG", "SMALL"]


def test_empty_answer_costs_one_request_not_a_retry_storm(cache, monkeypatch):
    """A valid empty CSV is an answer. Retrying it was the hourly-quota sink.

    The ranked queue's head is long-tenured dead names, so with 3 attempts each the
    first ~15 names consumed the whole 50-request hour and the run logged
    "15/40 (0 OK)". One request per settled answer is what makes the queue advance.
    """
    calls = []
    monkeypatch.setattr(ic, "_tiingo_rows", lambda *a, **k: calls.append(a[0]) or [])
    monkeypatch.setattr(ic, "load_tiingo_aliases", lambda: {})
    monkeypatch.setattr(ic, "load_renames", lambda: {})
    rec = ic.fetch_one_keyed("ZZZZ", token="token", retries=2)
    assert rec["status"] == "FAILED" and rec["source"] == "tiingo"
    assert len(calls) == 1, "empty answer retried %d times" % len(calls)


def test_a_rename_still_gets_its_one_extra_request(cache, monkeypatch):
    """Skipping retries must not skip the rename fallback that priced BK/MMC."""
    calls = []
    monkeypatch.setattr(ic, "_tiingo_rows", lambda *a, **k: calls.append(a[0]) or [])
    monkeypatch.setattr(ic, "load_tiingo_aliases", lambda: {})
    monkeypatch.setattr(ic, "load_renames", lambda: {"OLD": "NEW"})
    rec = ic.fetch_one_keyed("OLD", token="token", retries=3)
    assert calls == ["OLD", "NEW"], calls
    assert rec["status"] == "FAILED"


def test_settled_failures_are_skipped_unless_asked(cache, monkeypatch):
    man = {"DEAD": {"status": "FAILED", "source": "tiingo",
                    "reason": "no bars served for this symbol"}}
    asked = []
    monkeypatch.setattr(ic, "load_manifest", lambda: man)
    monkeypatch.setattr(ic, "save_manifest", lambda m: None)
    monkeypatch.setattr(ic, "intervals", lambda: {})
    monkeypatch.setattr(ic, "fetch_one_keyed",
                        lambda t, **k: asked.append(t) or {"status": "OK"})
    ic.fetch_prices_keyed(tickers=["DEAD"])
    assert asked == [], "a settled failure was re-asked for free"
    ic.fetch_prices_keyed(tickers=["DEAD"], retry_failed=True)
    assert asked == ["DEAD"]
