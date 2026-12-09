#!/usr/bin/env python3
"""Deterministic tests for the evidence.dsr re-mint in tools/strategy_hub.py.

The defect: a hub row publishes a deflated Sharpe that is a measurement of
`evidence.trades[]`, but a later writer can republish `net_pct` (cost basis,
gap-through-stop fill correction, ledger merge) without re-minting it. 14 rows
published a DSR for a ledger the file no longer carried on 2026-12-07.

  A  the mint uses the row's own ledger and the hub convention (sr0 = bracket/sqrt(n))
  B  a repriced ledger invalidates the value, and remint_dsr_rows repairs it exactly
  C  the repair is idempotent and stamps the previous value plus the reason
  D  the published hub reproduces: no evidence.dsr disagrees with its own trades
  E  main() re-mints as the last data transform, before the page is rendered

Run: python3 -m pytest tests/test_hub_dsr_remint.py -q
"""
import inspect
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def _nets(n=180, step=0.05):
    return [((i * 37) % 101 - 50) * step / 50.0 for i in range(n)]


def _row(nets, rid="SYNTH"):
    return {"id": rid, "name": rid, "asset_class": "EQUITY", "status": "OBSERVE",
            "evidence": {"n": len(nets), "mean_net_pct": round(sum(nets) / len(nets), 4),
                         "dsr_trials": 237,
                         "trades": [{"net_pct": v} for v in nets]}}


def test_mint_uses_the_row_ledger_and_hub_convention():
    """A: sr0 depends only on (n, N); the DSR is deterministic from the trades."""
    row = _row(_nets(240))
    got = H.mint_evidence_dsr(row["evidence"], 237)
    assert got and got["n"] == 240
    ref = H.deflated_sharpe(_nets(240), 237)
    assert row["evidence"]["dsr"] == round(ref["dsr"], 4)
    assert row["evidence"]["dsr_sr0"] == round(ref["sr0"], 5)
    assert row["evidence"]["dsr_trials"] == 237
    # sr0 is the hurdle, not a property of the returns: changing the returns
    # cannot move it at fixed (n, N).
    other = _row([v * 2 for v in _nets(240)])
    H.mint_evidence_dsr(other["evidence"], 237)
    assert other["evidence"]["dsr_sr0"] == row["evidence"]["dsr_sr0"]


def test_restatement_invalidates_then_remint_repairs():
    """B: a cost restatement moves net_pct; the re-mint follows it exactly."""
    row = _row(_nets(180))
    H.mint_evidence_dsr(row["evidence"], 237)
    old = row["evidence"]["dsr"]
    for t in row["evidence"]["trades"]:
        t["net_pct"] = t["net_pct"] - 0.10          # 10 bps stricter

    changed = H.remint_dsr_rows([row], reason="unit test cost restatement")
    assert len(changed) == 1
    expected = H.deflated_sharpe([t["net_pct"] for t in row["evidence"]["trades"]], 237)
    assert row["evidence"]["dsr"] == round(expected["dsr"], 4)
    assert row["evidence"]["dsr"] != old


def test_repair_is_idempotent_and_stamped():
    """C: the second pass does nothing; the first names what it replaced."""
    row = _row(_nets(60))
    H.mint_evidence_dsr(row["evidence"], 237)
    old = row["evidence"]["dsr"]
    for t in row["evidence"]["trades"]:
        t["net_pct"] = t["net_pct"] - 0.25
    H.remint_dsr_rows([row], reason="gap-through-stop fill restatement")
    stamp = row["evidence"]["dsr_remint"]
    assert stamp["previous_dsr"] == old
    assert stamp["reason"] == "gap-through-stop fill restatement"
    assert stamp["n"] == 60 and stamp["n_trials"] == 237
    assert H.remint_dsr_rows([row], reason="again") == []


def test_published_hub_reproduces_from_its_own_ledger():
    """D: the acceptance condition on the shipped artifact."""
    path = os.path.join(ROOT, "docs", "strategy_hub", "strategies_hub.json")
    if not os.path.exists(path):
        print("skip: hub JSON not present")
        return
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    residual = []       # published DSR != DSR recomputed from the ledger beside it
    unminted = []       # ledger supports a DSR, but the row publishes none
    wrong_n = []        # published dsr_n != the trade count printed beside it
    published = []
    for row in payload.get("strategies") or []:
        ev = row.get("evidence") or {}
        nets = [float(t["net_pct"]) for t in ev.get("trades") or []
                if isinstance(t, dict) and isinstance(t.get("net_pct"), (int, float))]
        trials = ev.get("dsr_trials") or 237
        got = H.deflated_sharpe(nets, trials)
        if ev.get("dsr") is None:
            # A row with no DSR is only honest when its ledger cannot support one
            # (fewer than 10 trades, or a degenerate/zero-variance sample). A row
            # that hides a computable measurement is as wrong as one that
            # publishes a stale number.
            if got:
                unminted.append((row.get("id"), round(got["dsr"], 4),
                                 len(nets), trials))
            continue
        published.append(row.get("id"))
        if ev.get("dsr_n") != len(nets):
            wrong_n.append((row.get("id"), ev.get("dsr_n"), len(nets)))
        if not got or abs(round(got["dsr"], 4) - float(ev["dsr"])) > 2e-4:
            residual.append((row.get("id"), ev.get("dsr"),
                             round(got["dsr"], 4) if got else None))
    # The number of rows that publish a DSR is a snapshot of which rows carry a
    # ledger today, not an invariant: it fell when four rows were reclassified
    # BLOCKED_ON_DATA and rose again when they were re-measured from the ledgers
    # still committed beside them (BD-02/04/08/10 - the registry BLOCKED note is
    # superseded by trades that exist; apply_code_links says the ledger wins).
    # Pinning the count - to the intended state alone, or to a list of the two
    # states seen so far - makes a routine regeneration a red test and prints
    # only a bare integer, which costs every reader the same investigation.
    # Assert the contract instead, in both directions, and name the rows that
    # break it.
    assert published, (
        "no row in docs/strategy_hub/strategies_hub.json publishes evidence.dsr; "
        "the reproduction check would pass vacuously")
    assert unminted == [], (
        "%d row(s) carry a ledger that supports a DSR but publish none "
        "(id, recomputed dsr, n, dsr_trials): %s" % (len(unminted), unminted[:10]))
    assert wrong_n == [], (
        "%d published evidence.dsr value(s) declare a dsr_n that differs from the "
        "ledger printed beside them (id, dsr_n, len(numeric trades)): %s"
        % (len(wrong_n), wrong_n[:10]))
    assert residual == [], (
        "%d of %d published evidence.dsr value(s) do not reproduce from their own "
        "trades (id, published, recomputed): %s"
        % (len(residual), len(published), residual[:10]))
<<<<<<< HEAD
=======
    residual = []
    published = 0
    for row in payload.get("strategies") or []:
        ev = row.get("evidence") or {}
        if ev.get("dsr") is None:
            continue
        published += 1
        nets = [float(t["net_pct"]) for t in ev.get("trades") or []
                if isinstance(t, dict) and isinstance(t.get("net_pct"), (int, float))]
        got = H.deflated_sharpe(nets, ev.get("dsr_trials") or 237)
        if not got or abs(round(got["dsr"], 4) - float(ev["dsr"])) > 2e-4:
            residual.append((row.get("id"), ev.get("dsr"),
                             round(got["dsr"], 4) if got else None))
    # 224 -> 220 on 2026-12-08: four rows stop publishing a DSR because the feed they declare is not in the
    # panel, so they are BLOCKED_ON_DATA and their ledgers are no longer treated as measurable:
    #   BD-02 (needs 2y/10y yields + Fed path), BD-04 (needs 5y breakeven series),
    #   BD-08 (needs the yield curve), BD-10 (needs Fed funds futures path)
    # Their published DSRs were 0.0002 / 0.0282 / 0.0216 / 0.0004 - indistinguishable from zero - and their
    # ledger files still exist under docs/strategy_hub/ledgers/, so nothing was deleted. Sibling rows that do
    # not need those series (BD-01, BD-03) still publish. This is the expected count, not a loosened assert.
    #
    # 220 -> 225 the same day: those four ledgers came back. The block was never a data verdict - it was a
    # broken panel resolver in tools/unblock_rules.py (tlt_bars() read columns the file does not spell), so the
    # submission lost 455 measured trades. tools/remint_hub_ledger_evidence.py re-attached them plus CR-08
    # (basis_carry, 130 trades, lost to the same fallback), and all five publish a DSR that reproduces from
    # their own ledger (residual == []). See updates/2026-12-08-flat-export-hub-alignment.md.
    assert published == 225, published
    assert residual == [], residual[:10]
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main


def test_main_mints_after_the_last_ledger_transform():
    """E: the final pass exists, and runs before render()."""
    src = inspect.getsource(H.main)
    assert "remint_dsr_rows(" in src
    # The CLI handler calls the same function near the top of main(); the final
    # data pass is the LAST call, and it must sit after the last transform that
    # can republish a ledger and before the render.
    final = src.rindex("remint_dsr_rows(")
    assert final > src.index("apply_variants_provenance(rows)")
    assert final < src.index("render(rows")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all hub DSR re-mint tests passed")
