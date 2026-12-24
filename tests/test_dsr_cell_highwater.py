"""High-water mark for the DSR trial-cell measurement.

Pinned here (2026-12-24): the union of ``pf_registry.json::by_asset_class_strategy``
and ``audit3_ledger.json::cells`` is NOT monotone on live data. Across tracked
snapshots from 2026-12-23T13:07:52Z to 2026-12-24T05:12:40Z the union cell count
fell for all 8 canonical classes (CRYPTO 892 -> 885, EQUITY 81 -> 72, ETF
48 -> 39, BOND 18 -> 12, COMMODITY 16 -> 12, FOREX 33 -> 30, FUTURES 10 -> 8),
and MEME / PENNY_STOCK were 2 cells at 2026-12-23T01:23:26Z and 1 at 13:07:52Z.
A baseline of 2 was honest when filed; the later thinner book must not turn it
into OVER (or UNDER) just because cells aged out or were renamed (``_norm`` is
case/punctuation-insensitive, not rename-stable).

The fix is a tracked per-class high-water mark
(``audit_dashboard/data/dsr_cell_highwater.json``). ``measure()`` reports both
the live ``cells`` and ``effective = max(cells, highwater)``; ``audit()`` decides
on ``effective``. A genuine first-ever shortfall (no recorded high-water) still
gates as OVER.

Most tests are synthetic (explicit ``highwater=`` argument, a tmp_path sidecar
for the write path); one integration test reads the shipped sidecar and live
registry and never writes them.
"""
import json
from pathlib import Path

from alpha_engine.money_ready_verdict import NB_TRIALS_BY_CLASS
from tools.dsr_trial_baseline_report import (
    audit, load_highwater, measure, record_highwater,
)

REPO = Path(__file__).resolve().parents[1]
SIDECAR = REPO / "audit_dashboard" / "data" / "dsr_cell_highwater.json"


def _row(cls, strategy, n=1):
    return {"asset_class": cls, "strategy": strategy, "n": n}


def _by_class(rows):
    return {r["class"]: r for r in rows}


def test_thinner_synthetic_book_does_not_become_over_or_shrunk_with_highwater():
    """2 book cells -> 1 cell while highwater is 2: state stays ok, no OVER/SHRUNK."""
    hw = {"MEME": 2}
    thin = {"by_asset_class_strategy": [_row("MEME", "UNKNOWN", n=10)]}
    m = measure(thin, ledger={"cells": []}, highwater=hw)
    assert m["MEME"]["cells"] == 1          # live count still reported honestly
    assert m["MEME"]["highwater"] == 2
    assert m["MEME"]["effective"] == 2      # gated on max(cells, highwater)
    r = _by_class(audit(m))
    assert r["MEME"]["state"] == "ok"
    assert r["MEME"]["effective"] == 2
    assert r["MEME"]["state"] not in ("OVER", "SHRUNK", "UNDER")


def test_genuine_first_ever_shortfall_without_highwater_still_gates():
    """No recorded high-water and the baseline exceeds the cells -> OVER stays teeth."""
    one = {"by_asset_class_strategy": [_row("ETF", "only-one")]}
    m = measure(one, ledger={"cells": []}, highwater={})
    r = _by_class(audit(m))
    assert m["ETF"]["cells"] == 1
    assert m["ETF"]["highwater"] == 0
    assert m["ETF"]["effective"] == 1
    assert r["ETF"]["state"] == "OVER"
    assert "exceeds 1 tested strategy cells" in r["ETF"]["problems"][0]


def test_class_absent_from_sidecar_gates_on_its_own_live_cells():
    """A class absent from the sidecar gets highwater 0 and gating uses its live cells."""
    one = {"by_asset_class_strategy": []}
    m = measure(one, ledger={"cells": [_row("EQUITY", "only-one")]}, highwater={"MEME": 2})
    assert m["EQUITY"]["cells"] == 1
    assert m["EQUITY"]["highwater"] == 0
    assert m["EQUITY"]["effective"] == 1
    assert _by_class(audit(m))["EQUITY"]["state"] == "OVER"


def test_live_growth_above_highwater_effective_follows_cells():
    led = {"cells": [_row("BOND", "s%d" % i) for i in range(20)]}
    m = measure({"by_asset_class_strategy": []}, ledger=led, highwater={"BOND": 5})
    assert m["BOND"]["cells"] == 20
    assert m["BOND"]["effective"] == 20    # max(20, 5)
    assert _by_class(audit(m))["BOND"]["state"] == "ok"


def test_effective_equals_max_of_cells_and_highwater():
    m = measure({"by_asset_class_strategy": [_row("MEME", "UNKNOWN", n=10)]},
                ledger={"cells": []}, highwater={"MEME": 2, "CHEAP_STOCKS": 1})
    assert m["MEME"]["effective"] == max(m["MEME"]["cells"], m["MEME"]["highwater"]) == 2
    # class present only in the sidecar still appears (legacy label, never gated)
    assert m["CHEAP_STOCKS"]["cells"] == 0
    assert m["CHEAP_STOCKS"]["effective"] == 1
    assert _by_class(audit(m))["CHEAP_STOCKS"]["state"] == "unmeasured (nothing to deflate)"


def test_record_highwater_only_raises_and_round_trips(tmp_path):
    path = tmp_path / "hw.json"
    path.write_text(json.dumps({"schema": 1, "highwater": {"MEME": {"cells": 2}}}))
    live = {"by_asset_class_strategy": [
        _row("MEME", "UNKNOWN", n=10), _row("MEME", "academic_meme_momentum_squeeze", n=1),
        _row("PENNY_STOCK", "institutional_picks_engine", n=4),
    ]}
    m = measure(live, ledger={"cells": []}, highwater=load_highwater(path))
    raised = record_highwater(m, path)
    assert raised == {"PENNY_STOCK": 1}          # MEME unchanged at 2
    doc = json.loads(path.read_text())
    assert doc["highwater"]["MEME"]["cells"] == 2  # never lowered
    assert doc["highwater"]["PENNY_STOCK"]["cells"] == 1
    # a lower live reading cannot lower the recorded mark
    thin = measure({"by_asset_class_strategy": [_row("MEME", "UNKNOWN", n=10)]},
                   ledger={"cells": []}, highwater=load_highwater(path))
    assert record_highwater(thin, path) == {}
    assert load_highwater(path)["MEME"] == 2


def test_implicit_sidecar_applies_only_to_tracked_snapshot_shape():
    """An ad-hoc registry without generated_utc does not inherit tracked marks;
    a tracked-shape snapshot does, and the sidecar keeps a thin class ok."""
    adhoc = {"by_asset_class_strategy": [_row("ETF", "only-one")]}
    m_adhoc = measure(adhoc, ledger={"cells": []})
    assert m_adhoc["ETF"]["highwater"] == 0
    assert m_adhoc["ETF"]["effective"] == 1
    assert _by_class(audit(m_adhoc))["ETF"]["state"] == "OVER"

    tracked = {"generated_utc": "2026-12-24T05:12:40Z",
               "by_asset_class_strategy": [_row("MEME", "UNKNOWN", n=10)]}
    m_tracked = measure(tracked, ledger={"cells": []})
    assert m_tracked["MEME"]["cells"] == 1
    assert m_tracked["MEME"]["highwater"] == 2
    assert m_tracked["MEME"]["effective"] == 2
    assert _by_class(audit(m_tracked))["MEME"]["state"] == "ok"


def test_shipped_sidecar_covers_the_filed_meme_and_penny_baselines():
    """On the shipped sidecar MEME/PENNY_STOCK (2, 2) and the canonical classes gate ok."""
    assert SIDECAR.exists(), "audit_dashboard/data/dsr_cell_highwater.json is missing"
    doc = json.loads(SIDECAR.read_text())
    assert "generated_at_utc" in doc and "highwater" in doc
    reg = json.loads((REPO / "audit_dashboard" / "data" / "pf_registry.json").read_text())
    m = measure(reg)   # live registry + tracked sidecar
    rows = _by_class(audit(m))
    for cls in ("MEME", "PENNY_STOCK"):
        assert rows[cls]["state"] == "ok", rows[cls]
        assert rows[cls]["effective"] >= NB_TRIALS_BY_CLASS[cls]
    bad = [r for r in rows.values() if r["state"] in ("MISSING", "UNDER", "OVER", "SHRUNK")]
    assert not bad, bad
