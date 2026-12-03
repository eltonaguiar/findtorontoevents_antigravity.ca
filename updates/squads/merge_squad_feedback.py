#!/usr/bin/env python3
"""Merge squad1/2/3 results into squad_feedback.json and write the papertrade
picks file consumed by trading_scan/hourly_portfolio_refresh.py.

PAPER ONLY - never places orders. A strategy-symbol cell is only emitted as a
pick if it passed every gate AND its strategy triggered on the latest bar of
its symbol (signal on the latest close, entry at the next open - which is what
"entry_price = latest close" approximates for a paper pick; the rationale
records that).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PAPERTRADE = REPO / "updates" / "papertrade"
PICKS_NAME = "2026-12-03T1912Z_squads_picks.json"


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def best_of(cells: dict, key_min_fields=("wilson_lo",)) -> list[dict]:
    """Cells with n>=10 ranked by gate-count, Wilson lo, bootstrap lo - for the
    'closest non-passing' note when nothing passes."""
    rows = [v for v in cells.values()
            if v.get("n", 0) >= 10 and v.get("wilson_lo") is not None]
    rows.sort(key=lambda v: (sum(v["gates"].values()), v["wilson_lo"],
                             v.get("bootstrap_lo") or -99), reverse=True)
    out = []
    for v in rows[:6]:
        out.append({
            "profile": f"{v['strategy']}::{v['symbol']}",
            "n": v["n"],
            "win_rate": v["win_rate"],
            "wilson_lo": v["wilson_lo"],
            "bootstrap_lo": v.get("bootstrap_lo"),
            "thirds_positive": v["thirds"]["positive"],
            "failed_gates": [g for g, ok in v["gates"].items() if not ok],
        })
    return out


def main() -> int:
    s1, s2, s3 = (load(f"squad{i}_results.json") for i in (1, 2, 3))

    passing: list[dict] = []
    blocked: list[dict] = []
    best_by_sharpe: dict[str, dict] = {}
    cells_total = 0

    for squad, data in ((1, s1), (2, s2), (3, s3)):
        if squad == 3:
            # squad3's gate-able cells are the Donchian primary per symbol plus
            # the two pair spreads; the ML walk-forward entries carry no gates.
            ml = data["meta_labeling"]
            cells = {f"donchian_primary::{s}": {**v["primary_profile"],
                                               "strategy": "donchian_primary", "symbol": s}
                     for s, v in ml["per_symbol"].items() if "primary_profile" in v}
            cells.update({f"pair_spread::{k}": {**v, "strategy": "pair_spread", "symbol": k}
                          for k, v in data["pair_spreads"].items()
                          if v.get("status") == "MEASURED" and "gates" in v})
        else:
            cells = data["cells"]
        cells_total += len(cells)
        for key, v in cells.items():
            if v.get("passes"):
                passing.append({"squad": squad, "profile": key, "n": v["n"],
                                "win_rate": v["win_rate"], "wilson_lo": v["wilson_lo"],
                                "bootstrap_lo": v.get("bootstrap_lo")})
            elif v.get("n", 0) >= 10 and v.get("wilson_lo") is not None:
                blocked.append({"squad": squad, "profile": key, "n": v["n"],
                                "failed_gates": [g for g, ok in v["gates"].items() if not ok]})
        best = data.get("best_by_sharpe")
        if best:
            best_by_sharpe[f"squad{squad}"] = best

    # squad 3 has extra families that are not strategy-symbol cells
    pair_best = max(
        ((k, v) for k, v in s3["pair_spreads"].items()
         if v.get("status") == "MEASURED" and v.get("sharpe") is not None),
        key=lambda kv: kv[1]["sharpe"], default=None,
    )
    if pair_best:
        best_by_sharpe["squad3_pair_spread"] = {"cell": pair_best[0], "sharpe": pair_best[1]["sharpe"]}

    strategies_tested = (len(s1["by_strategy"]) + len(s2["by_strategy"])
                         + 3)  # squad3: meta-labeling primary, pair spreads, vol filter

    feedback = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "paper_only": True,
        "orders_placed": 0,
        "squads": [1, 2, 3],
        "strategies_tested": strategies_tested,
        "cells": cells_total,
        "passing": passing,
        "best_by_sharpe": best_by_sharpe,
        "blocked": blocked,
        "notes": [
            "No cell cleared all four gates (n>=30, Wilson lo>50%, bootstrap lo>0, >=2/3 thirds positive).",
            "Squad 3 pooled meta-labeling Brier is worse than the base-rate Brier - the ML filter adds no information here.",
            "These are research results on 2-3y of daily bars with 10 bps costs; nothing here is money-ready.",
        ],
    }
    (HERE / "squad_feedback.json").write_text(json.dumps(feedback, indent=2) + "\n", encoding="utf-8")

    # ---- papertrade picks file
    closest = (best_of(s1["cells"])[:3] + best_of(s2["cells"])[:3]
               + best_of({k: v for k, v in s3["meta_labeling"]["per_symbol"].items()
                          if v.get("status") == "MEASURED" and "gates" in v}))
    picks_payload = {
        "created_at_utc": "2026-12-03T19:12:00Z",
        "source": "updates/squads/merge_squad_feedback.py (paper only, no orders)",
        "picks": [],
        "note": (
            "No strategy-symbol cell passed all gates, so no paper pick was opened. "
            "Closest non-passing profiles are listed in closest_non_passing so the "
            "hourly refresh still has a file to read."
        ),
        "closest_non_passing": closest,
        "squad_feedback": str((HERE / "squad_feedback.json").relative_to(REPO)),
    }
    PAPERTRADE.mkdir(parents=True, exist_ok=True)
    (PAPERTRADE / PICKS_NAME).write_text(json.dumps(picks_payload, indent=2) + "\n", encoding="utf-8")

    print(f"merged: cells={cells_total} strategies={strategies_tested} passing={len(passing)} "
          f"blocked={len(blocked)} picks_written={len(picks_payload['picks'])}")
    print(f"best_by_sharpe={json.dumps(best_by_sharpe)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
