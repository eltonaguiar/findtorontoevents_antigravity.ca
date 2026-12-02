#!/usr/bin/env python3
"""Generate the 1000-cell evidence backlog.

Why this exists
---------------
Three coding agents kept stopping because the work queue was prose. A prose queue can always be
declared "exhausted" - and it was, twice ("The honest queue is finite and I've now worked the
genuinely unblocked remainder"). A queue of enumerated cells cannot be exhausted by argument: each
cell is either measured or it is not, and its state is a file on disk.

The grid is a full crossing of what we actually test, so the count is not padded filler:
  20 symbols x 10 strategy families x 5 horizons = 1000 cells.

Every cell asks the same falsifiable question: does this strategy family, on this instrument, at
this horizon, produce net-of-cost expectancy whose confidence interval excludes zero AND survives
a permutation control? Anything else is a KILL, and a KILL is a completed cell, not a failure.

Usage
-----
  python tools/gen_1000_todos.py            # writes 1000_TODOS.md + 1000_TODOS.json
  python tools/gen_1000_todos.py --claim    # print the first unclaimed cell as JSON
  python tools/gen_1000_todos.py --set SYM/STRAT/HORIZON --status done --note "..."
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD_PATH = ROOT / "1000_TODOS.md"
JSON_PATH = ROOT / "1000_TODOS.json"
# One claim file PER OWNER, not one shared ledger. Three agents work in three separate checkouts of
# this repo; if each writes the same 1000_TODOS.json they clobber each other's progress on every
# push (an agent caught exactly this mid-sweep: "pushing my stale 1000_TODOS to main would CLOBBER
# others' progress"). Per-owner files make concurrent writes disjoint by construction, and
# 1000_TODOS.json becomes a derived union that any checkout can regenerate safely.
CLAIMS_DIR = ROOT / "results" / "claims"


def load_claims() -> dict:
    """Union of every owner's claim file -> {cell_key: claim_record}."""
    out = {}
    if not CLAIMS_DIR.is_dir():
        return out
    for f in sorted(CLAIMS_DIR.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        recs = data.get("claims", data) if isinstance(data, dict) else data
        if not isinstance(recs, list):
            continue
        for r in recs:
            if isinstance(r, dict) and r.get("key"):
                out[r["key"]] = r
    return out


def append_claim(cell: dict, owner: str) -> None:
    """Append one claim to that owner's own file. Only ever touches that owner's file."""
    CLAIMS_DIR.mkdir(parents=True, exist_ok=True)
    path = CLAIMS_DIR / f"{owner}.json"
    existing = []
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            existing = d.get("claims", []) if isinstance(d, dict) else d
        except Exception:
            existing = []
    existing = [r for r in existing if r.get("key") != cell["key"]]
    existing.append({"key": cell["key"], "owner": owner,
                     "claimed_at": cell.get("claimed_at"),
                     "status": cell.get("status"), "note": cell.get("note")})
    path.write_text(json.dumps({"owner": owner, "claims": existing}, indent=1) + "\n",
                    encoding="utf-8")

# 20 instruments: 7 liquid crypto, 10 US equity/ETF, 3 FX majors.
SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "LINKUSDT",
    "SPY", "QQQ", "IWM", "AAPL", "MSFT", "NVDA", "JPM", "XLE", "GLD", "TLT",
    "EURUSD", "USDJPY", "GBPUSD",
]

# 10 strategy families already implemented somewhere in the repo's harness family.
STRATEGIES = [
    "trend_pullback", "rsi2_pullback", "vol_compression", "breakout", "donchian",
    "ma_cross", "bb_meanrev", "vwap_reversion", "momentum_12_1", "gap_fade",
]

# 5 horizons the ledger can actually score.
HORIZONS = ["15m", "1h", "4h", "1d", "1w"]

CELL_STATUSES = ["open", "claimed", "done", "killed", "blocked_no_data"]

DONE_CONDITION = (
    "Report n (closed trades), net mean bp/trade after 26bp round-turn, 95% bootstrap CI, "
    "permutation p, and DSR. Cell is DONE when a JSON artifact exists under "
    "results/cells/<symbol>_<strategy>_<horizon>.json carrying those five numbers plus git SHA. "
    "Cell is KILLED (also complete) when n<30 or CI includes 0 or permutation p>0.05. "
    "Cell is BLOCKED_NO_DATA only when the instrument has no bars at that horizon in the repo - "
    "and then the bar count must be recorded to prove it."
)


# Cells that cannot reach the n>=30 floor however much data is added - measured, not assumed:
# rsi2_pullback (RSI<7 / <10) returns 0-3 trades on daily bars, ma_cross returns 11-13 crosses in
# five years. They stay in the grid (dropping them would hide the defect) but sort last so compute
# is spent where a verdict is actually possible.
STRUCTURALLY_RARE = {(s, "1d") for s in ("rsi2_pullback", "ma_cross")}


def build_cells() -> list[dict]:
    cells = []
    # Interleave symbols instead of symbol-major order. Symbol-major exhausts one instrument's 50
    # cells before touching any other, which concentrates multiple-testing exposure on a single
    # symbol and delays every cross-sectional read. Flagged by an agent mid-sweep; this is the fix.
    for hz in HORIZONS:
        for strat in STRATEGIES:
            for sym in SYMBOLS:
                key = f"{sym}/{strat}/{hz}"
                cells.append({
                    "key": key,
                    "symbol": sym,
                    "strategy": strat,
                    "horizon": hz,
                    "status": "open",
                    "owner": None,
                    "claimed_at": None,
                    "artifact": f"results/cells/{sym}_{strat}_{hz}.json",
                    "note": None,
                })
    cells.sort(key=lambda c: (c["strategy"], c["horizon"]) in STRUCTURALLY_RARE)
    return cells


def load_state() -> dict:
    if JSON_PATH.exists():
        try:
            return json.loads(JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def write_all(cells: list[dict]) -> None:
    state = load_state()
    done = [c for c in cells if c["status"] in ("done", "killed")]
    open_ = [c for c in cells if c["status"] == "open"]
    claimed = [c for c in cells if c["status"] == "claimed"]
    blocked = [c for c in cells if c["status"] == "blocked_no_data"]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(cells),
        "grid": {"symbols": SYMBOLS, "strategies": STRATEGIES, "horizons": HORIZONS},
        "done_condition": DONE_CONDITION,
        "counts": {
            "open": len(open_), "claimed": len(claimed),
            "done_or_killed": len(done), "blocked_no_data": len(blocked),
        },
        "cells": cells,
        "carried_forward": state.get("carried_forward", {}),
    }
    JSON_PATH.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")

    lines = [
        "# 1000-TODO evidence backlog",
        "",
        f"Generated {payload['generated_at']} by `tools/gen_1000_todos.py`. "
        "Machine state: `1000_TODOS.json`. Do not hand-edit the counts - rerun the generator.",
        "",
        "**Worked {done} of {total}.** open {open_} | claimed {claimed} | blocked_no_data {blocked}".format(
            done=len(done), total=len(cells), open_=len(open_),
            claimed=len(claimed), blocked=len(blocked)),
        "",
        "## Done condition (identical for every cell)",
        "",
        DONE_CONDITION,
        "",
        "A KILL is a completed cell. Null results are the expected majority; they are the product.",
        "",
    ]
    for sym in SYMBOLS:
        rows = [c for c in cells if c["symbol"] == sym]
        n_done = sum(1 for c in rows if c["status"] in ("done", "killed"))
        lines.append(f"## {sym} - {n_done}/{len(rows)} worked")
        lines.append("")
        lines.append("| cell | status | artifact |")
        lines.append("|---|---|---|")
        for c in rows:
            mark = {"open": " ", "claimed": "~", "done": "x",
                    "killed": "x", "blocked_no_data": "-"}[c["status"]]
            lines.append(f"| [{mark}] `{c['key']}` | {c['status']} | `{c['artifact']}` |")
        lines.append("")
    MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--claim", action="store_true", help="print first unclaimed cell as JSON")
    ap.add_argument("--set", help="cell key to update")
    ap.add_argument("--status", choices=CELL_STATUSES)
    ap.add_argument("--note")
    ap.add_argument("--owner")
    a = ap.parse_args()

    cells = build_cells()
    existing = {c["key"]: c for c in load_state().get("cells", [])}
    for c in cells:
        if c["key"] in existing:
            c.update({k: v for k, v in existing[c["key"]].items()
                      if k in ("status", "owner", "claimed_at", "note")})

    if a.claim:
        owner = a.owner or "unassigned"
        union = load_claims()            # what every other owner has already taken or finished
        taken = {k for k, r in union.items() if r.get("status") != "open"}
        for c in cells:
            if c["status"] == "open" and c["key"] not in taken:
                c["status"] = "claimed"
                c["claimed_at"] = datetime.now(timezone.utc).isoformat()
                c["owner"] = owner
                append_claim(c, owner)
                print(json.dumps(c, indent=1))
                break
        else:
            print(json.dumps({"exhausted": True, "total": len(cells),
                              "already_taken": len(taken)}))
        write_all(cells)
        return 0

    if a.set:
        hits = [c for c in cells if c["key"] == a.set]
        if not hits:
            print(f"no such cell: {a.set}", file=sys.stderr)
            return 2
        hits[0]["status"] = a.status or hits[0]["status"]
        if a.note:
            hits[0]["note"] = a.note
        if a.owner:
            hits[0]["owner"] = a.owner
        append_claim(hits[0], a.owner or (load_claims().get(a.set) or {}).get("owner") or "unassigned")
        write_all(cells)
        print(json.dumps(hits[0], indent=1))
        return 0

    write_all(cells)
    print(f"wrote {MD_PATH.name} and {JSON_PATH.name}: {len(cells)} cells")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
