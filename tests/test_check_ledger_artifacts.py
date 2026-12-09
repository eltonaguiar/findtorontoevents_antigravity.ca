"""Both-ways tests for tools/check_ledger_artifacts.py.

Measured defect it guards (2026-12-09): the hub published 5 multi-leg blocks and 835
leg-priced fills while the committed all_trades.csv (written by an older run) carried
760 legs_px cells. Row counts agreed, so only a content check catches it.
"""
import csv
import json

import pytest

import tools.check_ledger_artifacts as chk


FIELDS = ["strategy_id", "symbol", "side", "entry_ts", "exit_ts", "net_pct", "legs_px"]


def _hub(tmp_path, rows):
    doc = {"generated_at": "2026-12-09T07:54:14Z", "strategies": rows}
    p = tmp_path / "strategies_hub.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def _row(sid, trades):
    return {"id": sid, "evidence": {"trades": trades}}


def _csv(tmp_path, records, fields=FIELDS):
    p = tmp_path / "all_trades.csv"
    with p.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in records:
            w.writerow({k: r.get(k, "") for k in fields})
    return str(p)


def _rec(sid, legs_px=""):
    return {"strategy_id": sid, "entry_ts": "2020-01-01", "exit_ts": "2020-01-02",
            "net_pct": "0.1", "legs_px": legs_px}


def test_matching_pair_passes(tmp_path):
    hub = _hub(tmp_path, [_row("A", [{"net_pct": 0.1}, {"net_pct": 0.2}])])
    csvp = _csv(tmp_path, [_rec("A"), _rec("A")])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 0


def test_row_count_drift_fails_naming_the_row(tmp_path):
    hub = _hub(tmp_path, [_row("A", [{"net_pct": 0.1}])])
    csvp = _csv(tmp_path, [])
    out = tmp_path / "out.json"
    assert chk.main(["--hub", hub, "--csv", csvp, "--json-out", str(out)]) == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert any("row A" in p for p in doc["problems"])


def test_legs_px_missing_on_one_row_fails(tmp_path):
    """The ETHBTC shape: hub carries per-leg prices, CSV carries none."""
    legs = [{"symbol": "BTC", "side": "LONG", "entry_px": 1.0, "exit_px": 1.1}]
    hub = _hub(tmp_path, [_row("PAIR", [{"legs": legs}, {"legs": legs}]),
                          _row("ONE", [{"net_pct": 0.3}])])
    csvp = _csv(tmp_path, [_rec("PAIR"), _rec("PAIR"), _rec("ONE")])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 1
    # supplying the cells makes the same pair pass
    csvp2 = _csv(tmp_path, [_rec("PAIR", "BTC LONG 1.0>1.1"),
                            _rec("PAIR", "BTC LONG 1.0>1.1"), _rec("ONE")])
    assert chk.main(["--hub", hub, "--csv", csvp2]) == 0


def test_string_legs_is_a_label_not_prices(tmp_path):
    """COMMODITY-GOLD-SILVER-Z60-MR publishes `legs` as prose with blended prices."""
    hub = _hub(tmp_path, [_row("GS", [{"legs": "long GLD / short SLV"}])])
    csvp = _csv(tmp_path, [_rec("GS")])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 0


def test_csv_row_absent_from_hub_fails(tmp_path):
    hub = _hub(tmp_path, [_row("A", [{"net_pct": 0.1}])])
    csvp = _csv(tmp_path, [_rec("A"), _rec("GHOST")])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 1


def test_missing_legs_px_column_fails_when_hub_has_legs(tmp_path):
    legs = [{"symbol": "BTC", "side": "LONG"}]
    hub = _hub(tmp_path, [_row("PAIR", [{"legs": legs}])])
    csvp = _csv(tmp_path, [_rec("PAIR")], fields=["strategy_id", "net_pct"])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 1


def test_declared_only_rows_are_not_drift(tmp_path):
    """Rows that embed no trades have no CSV rows either - that is not a mismatch."""
    hub = _hub(tmp_path, [_row("EMPTY", []), _row("A", [{"net_pct": 0.1}])])
    csvp = _csv(tmp_path, [_rec("A")])
    assert chk.main(["--hub", hub, "--csv", csvp]) == 0
