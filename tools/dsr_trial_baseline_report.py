"""Report the per-class trial-count baseline the DSR gate deflates by.

``alpha_engine.money_ready_verdict.NB_TRIALS_BY_CLASS`` holds the number of
independent trials each asset class was searched over. Deflating by 1 applies no
multiple-testing correction, so a baseline must be >= 2 and must not exceed the
number of strategy cells the class was actually tested on (over-counting is as
dishonest as under-counting).

Method: count distinct strategy cells per class in the canonical registry view
``by_asset_class_strategy_policy_clean_net`` (the same book the verdict reads).
``cells_ge_20`` is the count of cells with n >= MIN_N_STRATEGY, the old
source-system-style floor.

The view is a *rolling window*: when a slow class's older trades age out, its
cells disappear from the view even though those cells were searched. The search
space is a historical fact, so the over-count check compares the baseline against
``reports/dsr_trial_cells_snapshot.json`` -- the largest count ever observed in a
committed registry refresh -- and only falls back to today's window for a class
the snapshot has never seen. ``--write-cells-snapshot`` refreshes it monotonically
(counts can only grow), which is what keeps this gate from re-breaking on every
audit-dashboard refresh.

Usage:
    python3 tools/dsr_trial_baseline_report.py
    python3 tools/dsr_trial_baseline_report.py --json --strict
    python3 tools/dsr_trial_baseline_report.py --write-cells-snapshot
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for _p in (str(REPO), str(REPO / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from alpha_engine.money_ready_verdict import (  # noqa: E402
    CANONICAL_ASSET_CLASSES, NB_TRIALS_BY_CLASS,
)

REGISTRY = REPO / "audit_dashboard" / "data" / "pf_registry.json"
SNAPSHOT = REPO / "reports" / "dsr_trial_cells_snapshot.json"
KEY = "by_asset_class_strategy_policy_clean_net"
MIN_N = 20


def measure(registry: dict) -> dict[str, dict]:
    """class -> {cells, cells_ge_20}. Every tested cell is a trial."""
    out: dict[str, dict] = {}
    for row in registry.get(KEY) or []:
        if not isinstance(row, dict):
            continue
        cls = str(row.get("asset_class") or "").upper()
        if not cls:
            continue
        bucket = out.setdefault(cls, {"cells": 0, "cells_ge_20": 0})
        bucket["cells"] += 1
        try:
            n = int(row.get("n") or 0)
        except (TypeError, ValueError):
            n = 0
        if n >= MIN_N:
            bucket["cells_ge_20"] += 1
    return out


def load_snapshot(path=None) -> dict[str, int]:
    """class -> the largest cell count ever observed in a committed refresh."""
    p = Path(path or SNAPSHOT)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cells = doc.get("cells") if isinstance(doc, dict) else None
    out: dict[str, int] = {}
    for cls, val in (cells or {}).items():
        try:
            out[str(cls).upper()] = int(val)
        except (TypeError, ValueError):
            continue
    return out


def merge_snapshot(measured: dict[str, dict],
                   snapshot: dict[str, int] | None) -> dict[str, int]:
    """Per-class max of the live window and every count recorded before it.

    Monotonic by construction: a class's searched-cell count never shrinks just
    because its older trades rolled out of the registry window.
    """
    out = {str(k).upper(): int(v) for k, v in (snapshot or {}).items()}
    for cls, bucket in measured.items():
        try:
            cells = int((bucket or {}).get("cells") or 0)
        except (TypeError, ValueError):
            cells = 0
        out[str(cls).upper()] = max(out.get(str(cls).upper(), 0), cells)
    return out


def write_snapshot(cells: dict[str, int], path=None) -> Path:
    """Rewrite the snapshot. Counts are merged upward, never lowered."""
    p = Path(path or SNAPSHOT)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": ("max strategy cells ever observed per class in "
                   "audit_dashboard/data/pf_registry.json:"
                   "by_asset_class_strategy_policy_clean_net"),
        "monotonic": True,
        "note": ("Refresh with `python3 tools/dsr_trial_baseline_report.py "
                 "--write-cells-snapshot`. A class's searched-cell count does not "
                 "shrink when its older trades roll out of the rolling window."),
        "cells": dict(sorted(cells.items())),
    }
    p.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return p


def audit(measured: dict[str, dict],
          snapshot: dict[str, int] | None = None) -> list[dict]:
    rows: list[dict] = []
    snapshot = {str(k).upper(): int(v) for k, v in (snapshot or {}).items()}
    for cls in sorted(set(CANONICAL_ASSET_CLASSES) | set(measured)
                      | set(NB_TRIALS_BY_CLASS)):
        live = int(measured.get(cls, {}).get("cells", 0))
        # The search space is historical; today's window is only a lower bound.
        cells = max(live, snapshot.get(cls, 0))
        mapped = NB_TRIALS_BY_CLASS.get(cls)
        problems: list[str] = []
        if cells < 2 and mapped is None:
            problems = []          # nothing was tested: skipping DSR is correct
            state = "unmeasured (nothing to deflate)"
        elif mapped is None:
            problems.append("class has tested cells but no baseline -- DSR skips it")
            state = "MISSING"
        elif mapped < 2:
            problems.append(f"baseline {mapped} applies no correction")
            state = "UNDER"
        elif mapped > cells:
            problems.append(f"baseline {mapped} exceeds {cells} tested cells")
            state = "OVER"
        else:
            state = "ok"
        rows.append({"class": cls, "mapped": mapped, "cells": cells,
                     "cells_live": live,
                     "cells_ge_20": int(measured.get(cls, {}).get("cells_ge_20", 0)),
                     "state": state, "problems": problems})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--registry", default=str(REGISTRY))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 when any class is MISSING/UNDER/OVER")
    ap.add_argument("--cells-snapshot", default=str(SNAPSHOT),
                    help="max-ever cell counts per class (default: reports/)")
    ap.add_argument("--write-cells-snapshot", action="store_true",
                    help="merge today's window into the snapshot and rewrite it")
    args = ap.parse_args(argv)
    try:
        with open(args.registry, encoding="utf-8") as f:
            registry = json.load(f)
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot read {args.registry}: {exc}", file=sys.stderr)
        return 2
    measured = measure(registry)
    merged = merge_snapshot(measured, load_snapshot(args.cells_snapshot))
    if args.write_cells_snapshot:
        write_snapshot(merged, args.cells_snapshot)
    rows = audit(measured, merged)
    if args.json:
        print(json.dumps(rows, indent=1))
    else:
        print(f"{'class':<14}{'mapped':>7}{'cells':>7}{'>=20':>6}  state")
        for r in rows:
            print(f"{r['class']:<14}{str(r['mapped']):>7}{r['cells']:>7}"
                  f"{r['cells_ge_20']:>6}  {r['state']}"
                  + (f" -- {'; '.join(r['problems'])}" if r["problems"] else ""))
    bad = [r for r in rows if r["state"] in ("MISSING", "UNDER", "OVER")]
    if args.strict and bad:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
